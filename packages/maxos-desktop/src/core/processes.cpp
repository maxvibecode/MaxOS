// SPDX-License-Identifier: GPL-3.0-or-later
#include "processes.h"
#include "apps.h"
#include "drives.h"
#include "windows.h"

#include <QDir>
#include <QFile>
#include <QPainter>
#include <QPainterPath>
#include <QProcess>
#include <QQmlEngine>
#include <QRegularExpression>
#include <cmath>
#include <csignal>
#include <pwd.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

static QByteArray slurp(const QString &path)
{
	QFile file(path);
	return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}

static QString speed(double bytes)
{
	return QCoreApplication::translate("Meter", "%1/s").arg(Drives::size(bytes));
}

/* --- The whole computer ------------------------------------------------------ */

Meter *Meter::instance()
{
	static Meter *meter = new Meter;
	return meter;
}

Meter *Meter::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Meter::Meter()
{
	m_timer.setInterval(1000);
	connect(&m_timer, &QTimer::timeout, this, &Meter::sample);
	for (const QString &name : QDir("/sys/class/hwmon").entryList(QDir::Dirs | QDir::NoDotAndDotDot)) {
		const QString dir = "/sys/class/hwmon/" + name + "/";
		if (QList<QByteArray> { "k10temp", "coretemp", "zenpower", "cpu_thermal" }.contains(slurp(dir + "name").trimmed()))
			m_temperature = dir + "temp1_input";
	}
}

void Meter::setActive(bool active)
{
	if (active == m_active)
		return;
	m_active = active;
	if (active) {
		m_clock.start();
		sample();
		QTimer::singleShot(250, this, &Meter::sample); // the first difference comes soon
		m_timer.start();
	} else {
		m_timer.stop();
	}
	emit activeChanged();
}

void Meter::push(QList<qreal> &history, qreal value)
{
	history << value;
	if (history.size() > 61)
		history.removeFirst();
}

Meter::Series &Meter::series(const QString &id, const QString &kind, const QString &name)
{
	for (Series &s : m_series)
		if (s.id == id) {
			s.seen = true;
			return s;
		}
	/* Kinds stay together, in this order */
	static const QStringList order { "cpu", "memory", "disk", "net", "gpu" };
	int at = 0;
	while (at < m_series.size() && order.indexOf(m_series[at].kind) <= order.indexOf(kind))
		at++;
	Series s;
	s.id = id;
	s.kind = kind;
	s.name = name;
	s.seen = true;
	m_series.insert(at, s);
	return m_series[at];
}

static QVariantMap fact(const QString &label, const QString &value)
{
	return { { "label", label }, { "value", value } };
}

void Meter::sample()
{
	const double seconds = qMax(0.05, m_clock.restart() / 1000.);
	for (Series &s : m_series)
		s.seen = false;
	sampleCpu();
	sampleMemory();
	sampleDisks(seconds);
	sampleNetwork(seconds);
	sampleGraphics();
	m_series.removeIf([](const Series &s) { return !s.seen; });
	emit sampled();
}

void Meter::sampleCpu()
{
	Series &s = series("cpu", "cpu", tr("Processor"));
	const QList<QByteArray> lines = slurp("/proc/stat").split('\n');
	QList<std::pair<quint64, quint64>> times; // busy, all
	for (const QByteArray &line : lines) {
		if (!line.startsWith("cpu"))
			break;
		const QList<QByteArray> f = line.simplified().split(' ');
		quint64 all = 0;
		for (int i = 1; i < qMin(9, int(f.size())); i++)
			all += f[i].toULongLong();
		times << std::make_pair(all - f.value(4).toULongLong() - f.value(5).toULongLong(), all);
	}
	QList<qreal> use;
	for (int i = 0; i < times.size(); i++) {
		const quint64 all = i < m_coreTimes.size() ? times[i].second - m_coreTimes[i].second : 0;
		use << (all ? qreal(times[i].first - m_coreTimes[i].first) / all : 0);
	}
	const bool first = m_coreTimes.isEmpty();
	m_coreTimes = times;
	if (use.isEmpty())
		return;
	s.value = m_cpu = qBound(0., use.takeFirst(), 1.);
	m_cores = use;
	if (!first)
		push(s.history, s.value);
	if (s.detail.isEmpty()) {
		const QString info = QString::fromUtf8(slurp("/proc/cpuinfo"));
		static const QRegularExpression model("model name\\s*:\\s*(.+)");
		s.detail = model.match(info).captured(1).remove(QRegularExpression("\\((R|TM|tm)\\)| CPU| Processor| \\d+-Core")).section(" @", 0, 0).simplified();
	}
	double clock = 0;
	int cores = 0;
	for (int i = 0; i < use.size(); i++) {
		const double khz = slurp(QString("/sys/devices/system/cpu/cpu%1/cpufreq/scaling_cur_freq").arg(i)).trimmed().toDouble();
		if (khz > 0) {
			clock += khz;
			cores++;
		}
	}
	const double up = slurp("/proc/uptime").split(' ').first().toDouble();
	s.text = QString("%1 %").arg(qRound(s.value * 100));
	s.facts = { fact(tr("In use"), s.text) };
	if (cores)
		s.facts << fact(tr("Speed"), tr("%1 GHz").arg(clock / cores / 1e6, 0, 'f', 2));
	s.facts << fact(tr("Threads of the processor"), QString::number(use.size()))
		<< fact(tr("Load"), QString::fromLatin1(slurp("/proc/loadavg")).section(' ', 0, 2));
	if (!m_temperature.isEmpty())
		s.facts << fact(tr("Temperature"), tr("%1 °C").arg(qRound(slurp(m_temperature).trimmed().toDouble() / 1000)));
	s.facts << fact(tr("Running since"), QString("%1:%2:%3").arg(int(up / 3600)).arg(int(up / 60) % 60, 2, 10, QChar('0')).arg(int(up) % 60, 2, 10, QChar('0')));
}

void Meter::sampleMemory()
{
	Series &s = series("memory", "memory", tr("Memory"));
	QHash<QByteArray, double> v;
	for (const QByteArray &line : slurp("/proc/meminfo").split('\n')) {
		const int colon = line.indexOf(':');
		if (colon > 0)
			v[line.left(colon)] = line.mid(colon + 1).simplified().split(' ').first().toDouble() * 1024;
	}
	const double total = v["MemTotal"], used = total - v["MemAvailable"];
	s.value = m_memory = total ? used / total : 0;
	push(s.history, s.value);
	s.detail = Drives::size(total);
	s.text = tr("%1 of %2").arg(Drives::size(used), Drives::size(total));
	s.facts = { fact(tr("In use"), Drives::size(used)), fact(tr("Available"), Drives::size(v["MemAvailable"])),
		fact(tr("Keeps files ready"), Drives::size(v["Cached"] + v["Buffers"] - v["Shmem"])) };
	const QList<QByteArray> zram = slurp("/sys/block/zram0/mm_stat").simplified().split(' ');
	if (v["SwapTotal"] > 0)
		s.facts << fact(tr("Moved out"), Drives::size(v["SwapTotal"] - v["SwapFree"]));
	if (zram.size() > 2 && zram[0].toDouble() > 1e6)
		s.facts << fact(tr("Compressed"), tr("%1 into %2").arg(Drives::size(zram[0].toDouble()), Drives::size(zram[2].toDouble())));
}

void Meter::sampleDisks(double seconds)
{
	double sum = 0;
	for (const QByteArray &line : slurp("/proc/diskstats").split('\n')) {
		const QList<QByteArray> f = line.simplified().split(' ');
		const QString name = f.value(2);
		if (f.size() < 14 || !QFileInfo::exists("/sys/block/" + name) || name.startsWith("loop") || name.startsWith("zram")
				|| name.startsWith("dm-") || name.startsWith("ram") || name.startsWith("sr") || name.startsWith("md"))
			continue;
		Series &s = series("disk:" + name, "disk", name);
		if (s.fresh) {
			const QString model = QString::fromLatin1(slurp("/sys/block/" + name + "/device/model")).trimmed();
			s.name = slurp("/sys/block/" + name + "/removable").trimmed() == "1" ? tr("Removable drive")
				: slurp("/sys/block/" + name + "/queue/rotational").trimmed() == "1" ? tr("Hard disk") : tr("SSD");
			s.detail = model.isEmpty() ? name : model;
		}
		const quint64 read = f[5].toULongLong() * 512, written = f[9].toULongLong() * 512, busy = f[12].toULongLong();
		if (!s.fresh) {
			const double in = (read - s.last[0]) / seconds, out = (written - s.last[1]) / seconds;
			s.value = qBound(0., (busy - s.last[2]) / 1000. / seconds, 1.);
			push(s.history, s.value);
			sum += in + out;
			s.text = QString("%1 %").arg(qRound(s.value * 100));
			s.facts = { fact(tr("Active"), s.text), fact(tr("Reading"), speed(in)), fact(tr("Writing"), speed(out)),
				fact(tr("Size"), Drives::size(slurp("/sys/block/" + name + "/size").trimmed().toDouble() * 512)),
				fact(tr("Device"), "/dev/" + name) };
		}
		s.fresh = false;
		s.last[0] = read;
		s.last[1] = written;
		s.last[2] = busy;
	}
	m_disk = sum;
}

void Meter::sampleNetwork(double seconds)
{
	for (const QByteArray &line : slurp("/proc/net/dev").split('\n')) {
		const int colon = line.indexOf(':');
		const QString name = QString::fromLatin1(line.left(colon)).trimmed();
		if (colon < 0 || !QFileInfo::exists("/sys/class/net/" + name + "/device"))
			continue;
		if (slurp("/sys/class/net/" + name + "/operstate").trimmed() == "down")
			continue;
		const QList<QByteArray> f = line.mid(colon + 1).simplified().split(' ');
		const bool wifi = QFileInfo::exists("/sys/class/net/" + name + "/wireless");
		Series &s = series("net:" + name, "net", wifi ? tr("Wi-Fi") : tr("Cable network"));
		const quint64 down = f.value(0).toULongLong(), up = f.value(8).toULongLong();
		if (!s.fresh) {
			const double in = (down - s.last[0]) / seconds, out = (up - s.last[1]) / seconds;
			push(s.history, in);
			push(s.history2, out);
			double top = 20000;
			for (const qreal v : std::as_const(s.history))
				top = qMax(top, v);
			for (const qreal v : std::as_const(s.history2))
				top = qMax(top, v);
			s.top = top * 1.15;
			s.value = qMin(1., in / s.top);
			s.text = QString("↓ %1  ↑ %2").arg(speed(in), speed(out));
			s.facts = { fact(tr("Receiving"), speed(in)), fact(tr("Sending"), speed(out)), fact(tr("Received"), Drives::size(down)),
				fact(tr("Sent"), Drives::size(up)) };
			const int link = slurp("/sys/class/net/" + name + "/speed").trimmed().toInt();
			if (link > 0)
				s.facts << fact(tr("Link"), link >= 1000 ? tr("%1 Gbit/s").arg(link / 1000.) : tr("%1 Mbit/s").arg(link));
			s.facts << fact(tr("Device"), name);
		}
		s.detail = name;
		s.fresh = false;
		s.last[0] = down;
		s.last[1] = up;
	}
}

void Meter::sampleGraphics()
{
	for (const QString &card : QDir("/sys/class/drm").entryList({ "card?" }, QDir::Dirs)) {
		const QString dir = "/sys/class/drm/" + card + "/device/";
		const QByteArray vendor = slurp(dir + "vendor").trimmed();
		const QString driver = QFileInfo(QFile::symLinkTarget(dir + "driver")).fileName();
		if (vendor == "0x10de" && driver == "nvidia") {
			/* NVIDIA tells its load only through its own tool */
			static QProcess *tool = nullptr;
			static QStringList last;
			if (!tool) {
				tool = new QProcess(this);
				tool->start("nvidia-smi", { "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits", "-l", "1" });
			}
			while (tool->canReadLine())
				last = QString::fromUtf8(tool->readLine()).trimmed().split(", ");
			if (last.size() >= 5) {
				Series &s = series("gpu:" + card, "gpu", tr("Graphics"));
				s.detail = last[0];
				s.value = last[1].toDouble() / 100;
				push(s.history, s.value);
				s.text = last[1] + " %";
				s.facts = { fact(tr("In use"), s.text), fact(tr("Its memory"), tr("%1 of %2").arg(Drives::size(last[2].toDouble() * 1048576), Drives::size(last[3].toDouble() * 1048576))),
					fact(tr("Temperature"), tr("%1 °C").arg(last[4])) };
			}
			continue;
		}
		const QByteArray busy = slurp(dir + "gpu_busy_percent").trimmed();
		if (busy.isEmpty())
			continue;
		Series &s = series("gpu:" + card, "gpu", tr("Graphics"));
		s.detail = vendor == "0x1002" ? "AMD" : driver;
		s.value = busy.toDouble() / 100;
		push(s.history, s.value);
		s.text = QString("%1 %").arg(busy.toInt());
		s.facts = { fact(tr("In use"), s.text) };
		const double total = slurp(dir + "mem_info_vram_total").trimmed().toDouble();
		if (total > 0)
			s.facts << fact(tr("Its memory"), tr("%1 of %2").arg(Drives::size(slurp(dir + "mem_info_vram_used").trimmed().toDouble()), Drives::size(total)));
		s.facts << fact(tr("Driver"), driver);
	}
}

QVariantList Meter::list() const
{
	QVariantList list;
	for (const Series &s : m_series)
		list << QVariantMap { { "id", s.id }, { "kind", s.kind }, { "name", s.name }, { "detail", s.detail }, { "value", s.value }, { "text", s.text },
			{ "history", QVariant::fromValue(s.history) }, { "history2", QVariant::fromValue(s.history2) }, { "top", s.top }, { "facts", s.facts } };
	return list;
}

/* --- Programs ---------------------------------------------------------------- */

Processes *Processes::instance()
{
	static Processes *processes = new Processes;
	return processes;
}

Processes *Processes::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Processes::Processes()
{
	Windows::instance();
	connect(Meter::instance(), &Meter::sampled, this, &Processes::sample);
	connect(this, &Processes::orderChanged, this, &Processes::build);
}

void Processes::sample()
{
	const double seconds = m_clock.isValid() ? qMax(0.05, m_clock.restart() / 1000.) : (m_clock.start(), 0);
	quint64 ticks = 0;
	const QList<QByteArray> cpu = slurp("/proc/stat").split('\n').first().simplified().split(' ');
	for (int i = 1; i < qMin(9, int(cpu.size())); i++)
		ticks += cpu[i].toULongLong();
	const quint64 span = m_cpuTicks ? ticks - m_cpuTicks : 0;
	m_cpuTicks = ticks;
	static const long page = sysconf(_SC_PAGESIZE);
	const uint me = getuid();
	for (Process &p : m_processes)
		p.seen = false;
	m_total = m_threads = 0;
	const bool lookForGraphics = m_round++ % 5 == 0;

	for (const QString &entry : QDir("/proc").entryList({ "[0-9]*" }, QDir::Dirs)) {
		const int pid = entry.toInt();
		const QString dir = "/proc/" + entry + "/";
		const QByteArray stat = slurp(dir + "stat");
		const int open = stat.indexOf('('), shut = stat.lastIndexOf(')');
		if (open < 0 || shut < 0)
			continue;
		const QList<QByteArray> f = stat.mid(shut + 2).split(' ');
		const int parent = f.value(1).toInt();
		if (pid == 2 || parent == 2)
			continue; // threads of the kernel
		const quint64 started = f.value(19).toULongLong();
		Process &p = m_processes[pid];
		if (p.pid != pid || p.started != started) {
			p = {};
			p.pid = pid;
			p.started = started;
			struct stat info;
			if (::stat(qPrintable(dir), &info) == 0)
				p.uid = info.st_uid;
			const passwd *user = getpwuid(p.uid);
			p.user = user ? QString::fromLocal8Bit(user->pw_name) : QString::number(p.uid);
		}
		if (p.command.isEmpty() || m_round % 10 == 1) {
			p.name = QString::fromUtf8(stat.mid(open + 1, shut - open - 1));
			QByteArray command = slurp(dir + "cmdline");
			const QString first = QString::fromUtf8(command.left(command.indexOf('\0')));
			command.replace('\0', ' ');
			p.command = QString::fromUtf8(command).trimmed();
			p.exe = QFile::symLinkTarget(dir + "exe").remove(" (deleted)");
			/* The kernel cuts names after 15 letters */
			const QString full = QFileInfo(first).fileName();
			if (p.name.size() == 15 && full.startsWith(p.name))
				p.name = full;
		}
		p.seen = true;
		p.parent = parent;
		p.state = f.value(0).isEmpty() ? 'S' : f.value(0).at(0);
		p.nice = f.value(16).toInt();
		p.threads = f.value(17).toInt();
		const quint64 used = f.value(11).toULongLong() + f.value(12).toULongLong();
		p.cpu = span && p.ticks ? qMin(1., double(used - p.ticks) / span) : 0;
		p.ticks = used;
		const QList<QByteArray> m = slurp(dir + "statm").split(' ');
		p.memory = qMax(0ll, (m.value(1).toLongLong() - m.value(2).toLongLong()) * page);
		if (p.uid == me) {
			quint64 io = 0;
			for (const QByteArray &line : slurp(dir + "io").split('\n'))
				if (line.startsWith("read_bytes:") || line.startsWith("write_bytes:"))
					io += line.mid(line.indexOf(':') + 1).trimmed().toULongLong();
			p.disk = p.io && seconds > 0 && io >= p.io ? (io - p.io) / seconds : 0;
			p.io = io;
			if (lookForGraphics) {
				p.gpuFiles.clear();
				for (const QString &fd : QDir(dir + "fd").entryList(QDir::Files | QDir::System))
					if (QFile::symLinkTarget(dir + "fd/" + fd).startsWith("/dev/dri/"))
						p.gpuFiles << fd.toInt();
			}
			quint64 time = 0;
			QSet<QByteArray> clients;
			for (const int fd : std::as_const(p.gpuFiles)) {
				QByteArray client;
				quint64 engine = 0;
				for (const QByteArray &line : slurp(dir + "fdinfo/" + QString::number(fd)).split('\n')) {
					if (line.startsWith("drm-client-id:"))
						client = line.mid(14).trimmed();
					else if (line.startsWith("drm-engine-") && !line.startsWith("drm-engine-capacity"))
						engine += line.mid(line.indexOf(':') + 1).trimmed().split(' ').first().toULongLong();
				}
				/* The same client can be open more than once */
				if (engine && !clients.contains(client)) {
					clients << client;
					time += engine;
				}
			}
			if (time)
				m_hasGraphics = true;
			p.gpu = p.gpuTime && time >= p.gpuTime && seconds > 0 ? qMin(1., (time - p.gpuTime) / 1e9 / seconds) : 0;
			p.gpuTime = time;
		}
		m_total++;
		m_threads += p.threads;
	}
	m_processes.removeIf([](const std::pair<const int &, Process &> &p) { return !p.second.seen; });
	build();
}

void Processes::build()
{
	/* Whose helper is it? Everything between a program and the session belongs to the program. */
	static const QSet<QString> ends { "systemd", "maxwm", "maxwm-lite", "labwc", "maxos-shell", "greetd", "session-start", "maxos-session", "init", "sshd", "login" };
	QHash<int, int> roots;
	auto rootOf = [&](int pid) {
		int at = pid;
		for (int i = 0; i < 40; i++) {
			const auto p = m_processes.constFind(at);
			if (p == m_processes.constEnd())
				break;
			const auto up = m_processes.constFind(p->parent);
			if (p->parent <= 1 || up == m_processes.constEnd() || ends.contains(up->name))
				break;
			at = p->parent;
		}
		return at;
	};
	QSet<QString> windowed;
	QHash<int, QString> owners; // the program behind each window
	for (AppWindow *w : Windows::instance()->list()) {
		windowed << w->app();
		if (w->process() > 0 && !w->app().isEmpty())
			owners.insert(rootOf(w->process()), w->app());
	}
	/* Names that say something, for what runs in the background */
	static const QSet<QString> desktop { "maxos-session", "session-start", "maxwm", "maxwm-lite", "maxos-shell" };
	static const QHash<QString, QString> titles {
		{ "pipewire", tr("Sound") }, { "pipewire-pulse", tr("Sound of older programs") }, { "wireplumber", tr("Sound devices") },
		{ "Xwayland", tr("Windows of older programs") }, { "gnome-keyring-daemon", tr("Saved passwords") }, { "dbus-daemon", tr("Messages between programs") },
		{ "NetworkManager", tr("Network") }, { "systemd-resolved", tr("Names in the network") }, { "systemd-journald", tr("System log") },
		{ "systemd-udevd", tr("Devices") }, { "systemd-logind", tr("Sign-in") }, { "greetd", tr("Sign-in screen") }, { "polkitd", tr("Permissions") },
		{ "bluetoothd", tr("Bluetooth") }, { "cupsd", tr("Printing") }, { "wpa_supplicant", tr("Wi-Fi") }, { "udisksd", tr("Drives") }, { "upowerd", tr("Battery") },
		{ "maxos-lock", tr("Lock screen") }, { "systemd", tr("Services") }, { "(sd-pam)", tr("Sign-in") }, { "dconf-service", tr("Settings of apps") },
		{ "xdg-desktop-portal", tr("Permissions of apps") }, { "xdg-desktop-portal-lxqt", tr("Open and save windows") }, { "xdg-permission-store", tr("Saved permissions") },
		{ "xdg-document-portal", tr("Files for apps") }, { "systemd-timesyncd", tr("Clock") }, { "qemu-ga", tr("Link to the host computer") },
	};
	auto titleOf = [&](const Process &p) { // a script counts, not the program that reads it
		if (p.name != "sh" && p.name != "bash" && p.name != "dash" && p.name != "python3")
			return p.name;
		const QList<QByteArray> words = slurp("/proc/" + QString::number(p.pid) + "/cmdline").split('\0');
		const QString script = QFileInfo(QString::fromUtf8(words.value(1))).fileName();
		if (script.startsWith('-')) /* sh -c "...": the last word says most */
			return QFileInfo(QString::fromUtf8(words.value(2)).trimmed().section(' ', -1)).fileName();
		return script.isEmpty() ? p.name : script;
	};
	struct Group
	{
		QString name, icon, app;
		QList<int> pids;
		bool isApp = false;
	};
	QHash<QString, Group> groups;
	static QHash<QString, QString> known; // program file or name to app id
	static int revision = -1;
	if (revision != Apps::instance()->revision()) {
		revision = Apps::instance()->revision();
		known.clear();
	}
	auto appOf = [&](const Process &p) {
		const QString what = p.name + "|" + p.exe;
		auto it = known.constFind(what);
		if (it == known.constEnd()) {
			const App *app = Apps::instance()->match(p.name);
			if (!app)
				app = Apps::instance()->match(QFileInfo(p.exe).fileName());
			it = known.insert(what, app ? app->id : QString());
		}
		return *it;
	};
	for (const Process &p : std::as_const(m_processes)) {
		const int root = rootOf(p.pid);
		roots[p.pid] = root;
		const Process &r = m_processes[root];
		const QString app = owners.contains(root) ? owners.value(root) : appOf(r);
		const QString title = app.isEmpty() ? titleOf(r) : QString();
		const bool ours = desktop.contains(title);
		const QString key = !app.isEmpty() ? "app:" + app : "name:" + (ours ? "desktop" : title) + ":" + QString::number(r.uid);
		Group &g = groups[key];
		if (g.pids.isEmpty()) {
			const App *entry = app.isEmpty() ? nullptr : Apps::instance()->find(app);
			g.app = app;
			g.name = entry ? entry->name : ours ? tr("MaxOS desktop") : titles.contains(title) ? titles.value(title) + " (" + title + ")" : title;
			g.icon = entry ? entry->icon : ours ? "ui:monitor" : r.uid == 0 ? "ui:settings" : "ui:package";
			g.isApp = !app.isEmpty() && windowed.contains(app);
		}
		g.pids << p.pid;
	}
	m_groups.clear();
	auto rowFor = [&](const Process &p, int level) {
		Row r;
		r.key = "pid:" + QString::number(p.pid);
		r.name = p.name;
		r.icon = level ? QString() : p.uid == 0 ? "ui:settings" : "ui:package";
		const QString app = appOf(p);
		if (const App *entry = app.isEmpty() ? nullptr : Apps::instance()->find(app); entry && !level) {
			r.icon = entry->icon;
			r.app = app;
		}
		r.pid = p.pid;
		r.user = p.user;
		r.level = level;
		r.threads = p.threads;
		r.state = p.state == 'T' ? tr("Paused") : p.state == 'Z' ? tr("Ended") : QString();
		r.cpu = p.cpu;
		r.memory = p.memory;
		r.disk = p.disk;
		r.gpu = p.gpu;
		return r;
	};
	auto before = [this](const Row &a, const Row &b) {
		auto order = [&](auto x, auto y) { return m_down ? x > y : x < y; };
		if (m_sort == "cpu" && qRound(a.cpu * 1000) != qRound(b.cpu * 1000))
			return order(a.cpu, b.cpu);
		if (m_sort == "disk" && a.disk != b.disk)
			return order(a.disk, b.disk);
		if (m_sort == "gpu" && a.gpu != b.gpu)
			return order(a.gpu, b.gpu);
		if (m_sort == "name") {
			const int c = QString::localeAwareCompare(a.name.toLower(), b.name.toLower());
			if (c)
				return m_down ? c > 0 : c < 0;
		} else if (a.memory != b.memory) {
			return m_sort == "memory" ? order(a.memory, b.memory) : a.memory > b.memory;
		}
		return a.pid < b.pid;
	};
	auto fits = [this](const Row &r, const QString &more) {
		return m_filter.isEmpty() || r.name.contains(m_filter, Qt::CaseInsensitive) || QString::number(r.pid) == m_filter
			|| more.contains(m_filter, Qt::CaseInsensitive);
	};
	QList<Row> rows;
	if (m_everything) {
		for (const Process &p : std::as_const(m_processes)) {
			const Row r = rowFor(p, 0);
			if (fits(r, p.command))
				rows << r;
		}
		std::sort(rows.begin(), rows.end(), before);
	} else {
		QList<Row> apps, others;
		for (auto it = groups.constBegin(); it != groups.constEnd(); ++it) {
			Row r;
			r.key = it.key();
			r.name = it->name;
			r.icon = it->icon;
			r.app = it->app;
			r.isApp = it->isApp;
			r.count = it->pids.size();
			r.open = m_open.contains(r.key);
			QString names;
			for (const int pid : it->pids) {
				const Process &p = m_processes[pid];
				r.cpu += p.cpu;
				r.memory += p.memory;
				r.disk += p.disk;
				r.gpu += p.gpu;
				r.threads += p.threads;
				names += p.name + " ";
				if (!r.pid || pid == roots[pid]) {
					r.pid = pid;
					r.user = p.user;
				}
			}
			m_groups[r.key] = it->pids;
			if (fits(r, names))
				(r.isApp ? apps : others) << r;
		}
		auto add = [&](QList<Row> &list, const QString &title) {
			if (list.isEmpty())
				return;
			Row head;
			head.section = true;
			head.key = "section:" + title;
			head.name = title;
			head.count = list.size();
			rows << head;
			std::sort(list.begin(), list.end(), before);
			for (const Row &r : std::as_const(list)) {
				rows << r;
				if (!r.open || r.count < 2)
					continue;
				QList<Row> parts;
				for (const int pid : std::as_const(m_groups[r.key]))
					parts << rowFor(m_processes[pid], 1);
				std::sort(parts.begin(), parts.end(), before);
				rows << parts;
			}
		};
		add(apps, tr("Apps"));
		add(others, tr("In the background"));
	}
	/* Rows stay where they are and get new contents: nothing jumps or flickers */
	const int had = m_rows.size(), has = rows.size();
	if (has > had) {
		beginInsertRows({}, had, has - 1);
		m_rows = rows;
		endInsertRows();
	} else if (has < had) {
		beginRemoveRows({}, has, had - 1);
		m_rows = rows;
		endRemoveRows();
	} else {
		m_rows = rows;
	}
	if (const int same = qMin(had, has))
		emit dataChanged(index(0), index(same - 1));
	emit sampled();
}

enum { KeyRole = Qt::UserRole, NameRole, IconRole, PidRole, CountRole, LevelRole, OpenRole, SectionRole, CpuRole, MemoryRole, MemoryTextRole,
	DiskRole, DiskTextRole, GpuRole, UserRole, StateRole };

QHash<int, QByteArray> Processes::roleNames() const
{
	return { { KeyRole, "key" }, { NameRole, "name" }, { IconRole, "icon" }, { PidRole, "pid" }, { CountRole, "parts" }, { LevelRole, "level" },
		{ OpenRole, "open" }, { SectionRole, "section" }, { CpuRole, "cpu" }, { MemoryRole, "memory" }, { MemoryTextRole, "memoryText" },
		{ DiskRole, "disk" }, { DiskTextRole, "diskText" }, { GpuRole, "gpu" }, { UserRole, "user" }, { StateRole, "status" } };
}

int Processes::rowCount(const QModelIndex &parent) const
{
	return parent.isValid() ? 0 : m_rows.size();
}

QVariant Processes::data(const QModelIndex &index, int role) const
{
	if (!index.isValid() || index.row() >= m_rows.size())
		return {};
	const Row &r = m_rows[index.row()];
	switch (role) {
	case KeyRole: return r.key;
	case NameRole: return r.name;
	case IconRole: return r.icon;
	case PidRole: return r.pid;
	case CountRole: return r.count;
	case LevelRole: return r.level;
	case OpenRole: return r.open;
	case SectionRole: return r.section;
	case CpuRole: return r.cpu;
	case MemoryRole: return double(r.memory);
	case MemoryTextRole: return Drives::size(r.memory);
	case DiskRole: return r.disk;
	case DiskTextRole: return r.disk < 1 ? tr("0") : speed(r.disk);
	case GpuRole: return r.gpu;
	case UserRole: return r.user;
	case StateRole: return r.state;
	}
	return {};
}

void Processes::toggle(const QString &key)
{
	if (!m_open.remove(key))
		m_open << key;
	build();
}

QList<int> Processes::pids(const QString &key) const
{
	return key.startsWith("pid:") ? QList<int> { key.mid(4).toInt() } : m_groups.value(key);
}

void Processes::end(const QString &key, bool force)
{
	const QList<int> list = pids(key);
	bool allowed = true;
	QString name;
	for (const int pid : list) {
		name = m_processes.value(pid).name;
		if (pid > 1 && kill(pid, force ? SIGKILL : SIGTERM) && errno == EPERM)
			allowed = false;
	}
	if (!allowed)
		emit refused(name);
	else
		QTimer::singleShot(300, this, &Processes::sample);
	/* Programs that do not listen are ended for good after a while */
	if (allowed && !force) {
		QHash<int, quint64> same;
		for (const int pid : list)
			same[pid] = m_processes.value(pid).started;
		QTimer::singleShot(4000, this, [this, same] {
			for (auto it = same.constBegin(); it != same.constEnd(); ++it)
				if (m_processes.contains(it.key()) && m_processes[it.key()].started == it.value())
					kill(it.key(), SIGKILL);
		});
	}
}

void Processes::setPriority(const QString &key, int nice)
{
	bool allowed = true;
	for (const int pid : pids(key))
		if (setpriority(PRIO_PROCESS, pid, nice))
			allowed = false;
	if (!allowed)
		emit refused({});
}

QVariantMap Processes::details(const QString &key) const
{
	const QList<int> list = pids(key);
	if (list.isEmpty())
		return {};
	int pid = list.first();
	for (const int p : list)
		if (!list.contains(m_processes.value(p).parent))
			pid = p;
	const Process p = m_processes.value(pid);
	return { { "pid", p.pid }, { "name", p.name }, { "command", p.command }, { "file", p.exe }, { "user", p.user }, { "threads", p.threads },
		{ "nice", p.nice }, { "mine", p.uid == getuid() } };
}

/* --- Graph ------------------------------------------------------------------- */

Graph::Graph(QQuickItem *parent) : QQuickPaintedItem(parent)
{
	setAntialiasing(true);
	connect(this, &Graph::changed, this, [this] { update(); });
}

void Graph::paint(QPainter *p)
{
	const qreal w = width(), h = height();
	p->setRenderHint(QPainter::Antialiasing);
	if (m_grid.alpha() > 0) {
		p->setPen(QPen(m_grid, 1));
		for (int i = 1; i < 4; i++)
			p->drawLine(QPointF(0, std::round(h * i / 4) + 0.5), QPointF(w, std::round(h * i / 4) + 0.5));
		for (int i = 1; i < 6; i++)
			p->drawLine(QPointF(std::round(w * i / 6) + 0.5, 0), QPointF(std::round(w * i / 6) + 0.5, h));
	}
	auto line = [&](const QList<qreal> &values) {
		QPainterPath path;
		for (int i = 0; i < values.size(); i++) {
			const qreal x = w - (values.size() - 1 - i) * w / (m_points - 1);
			const qreal y = h - 1.5 - qBound(0., values[i] / (m_top > 0 ? m_top : 1), 1.) * (h - 3);
			i ? path.lineTo(x, y) : path.moveTo(x, y);
		}
		return path;
	};
	if (m_values.size() > 1) {
		const QPainterPath path = line(m_values);
		QPainterPath area = path;
		area.lineTo(w, h);
		area.lineTo(path.elementAt(0).x, h);
		area.closeSubpath();
		QLinearGradient fill(0, 0, 0, h);
		QColor c = m_color;
		c.setAlphaF(0.36);
		fill.setColorAt(0, c);
		c.setAlphaF(0.05);
		fill.setColorAt(1, c);
		p->fillPath(area, fill);
		p->setPen(QPen(m_color, 1.8, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
		p->drawPath(path);
	}
	if (m_second.size() > 1) {
		p->setPen(QPen(m_color, 1.4, Qt::DashLine));
		p->drawPath(line(m_second));
	}
}
