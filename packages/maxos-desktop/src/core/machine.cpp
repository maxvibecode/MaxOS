// SPDX-License-Identifier: GPL-3.0-or-later
#include "machine.h"
#include "apps.h"
#include "theme.h"

#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusInterface>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QLocale>
#include <QMimeDatabase>
#include <QQmlEngine>
#include <QRegularExpression>
#include <QSaveFile>
#include <QSettings>
#include <QStandardPaths>
#include <QTimeZone>
#include <algorithm>
#include <cmath>
#include <sys/sysinfo.h>
#include <sys/utsname.h>

#define SINGLETON(type) \
	type *type::instance() { static type *object = new type; return object; } \
	type *type::create(QQmlEngine *, QJSEngine *) \
	{ \
		QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership); \
		return instance(); \
	}

static QString readText(const QString &path)
{
	QFile file(path);
	return file.open(QIODevice::ReadOnly) ? QString::fromUtf8(file.readAll()).trimmed() : QString();
}

/* --- SysInfo ---------------------------------------------------------------- */

SINGLETON(SysInfo)

static QString pciName(const QString &vendor, const QString &device)
{
	QFile file("/usr/share/misc/pci.ids");
	if (!file.open(QIODevice::ReadOnly))
		return {};
	const QByteArray v = vendor.mid(2).toLatin1().toLower(), d = "\t" + device.mid(2).toLatin1().toLower() + "  ";
	bool inside = false;
	QString maker;
	while (!file.atEnd()) {
		const QByteArray line = file.readLine();
		if (line.startsWith('#') || line.size() < 6)
			continue;
		if (line[0] != '\t') {
			if (inside)
				break;
			inside = line.startsWith(v + "  ");
			if (inside)
				maker = QString::fromUtf8(line.mid(6)).trimmed();
		} else if (inside && line.startsWith(d)) {
			QString name = QString::fromUtf8(line.mid(7)).trimmed();
			/* "Navi 31 [Radeon RX 7900 XT]" is best known by the part in brackets */
			const QRegularExpressionMatch m = QRegularExpression("\\[(.+)\\]").match(name);
			if (m.hasMatch())
				name = m.captured(1);
			maker = maker.contains("NVIDIA") ? "NVIDIA" : maker.contains("Advanced Micro") ? "AMD" : maker.contains("Intel") ? "Intel" : maker;
			return maker + " " + name;
		}
	}
	return {};
}

SysInfo::SysInfo()
{
	QHash<QString, QString> release;
	for (const QString &line : readText("/etc/os-release").split('\n'))
		release[line.section('=', 0, 0)] = line.section('=', 1).remove('"');
	m_os = release.value("NAME", "MaxOS");
	m_version = release.value("VERSION_ID", "1.0");
	m_base = release.value("MAXOS_BASE", "Debian " + readText("/etc/debian_version"));

	const QString dmi = "/sys/class/dmi/id/";
	QString vendor = readText(dmi + "sys_vendor"), product = readText(dmi + "product_name");
	if (vendor.contains("O.E.M") || product.contains("O.E.M") || product == "System Product Name") {
		vendor = readText(dmi + "board_vendor");
		product = readText(dmi + "board_name");
	}
	m_model = product.startsWith(vendor.section(' ', 0, 0)) ? product : (vendor + " " + product).trimmed();
	const int chassis = readText(dmi + "chassis_type").toInt();
	m_laptop = chassis == 8 || chassis == 9 || chassis == 10 || chassis == 14 || chassis == 31 || chassis == 32;

	for (const QString &line : readText("/proc/cpuinfo").split('\n')) {
		if (line.startsWith("model name")) {
			m_cores++;
			m_cpu = line.section(':', 1).trimmed();
		}
	}
	m_cpu.remove(QRegularExpression("\\((R|TM|r|tm)\\)| CPU| Processor| \\d+-Core|  +| @.*$| with Radeon.*$"));

	for (const QString &card : QDir("/sys/class/drm").entryList({ "card?" })) {
		const QString device = "/sys/class/drm/" + card + "/device/";
		const QString name = pciName(readText(device + "vendor"), readText(device + "device"));
		if (!name.isEmpty())
			m_gpus << name;
	}
	struct sysinfo info;
	if (sysinfo(&info) == 0)
		m_memory = quint64(info.totalram) * info.mem_unit / 1073741824.;
	/* Built-in graphics and the kernel take a part: show what was bought */
	const qreal sizes[] = { 1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384, 512 };
	for (qreal s : sizes)
		if (m_memory <= s && m_memory > s * 0.85) {
			m_memory = s;
			break;
		}
	struct utsname u;
	if (uname(&u) == 0)
		m_kernel = QString::fromLatin1(u.release);

	if (QDir("/sys/firmware/efi").exists()) {
		QFile state("/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c");
		if (state.open(QIODevice::ReadOnly)) {
			const QByteArray data = state.readAll();
			m_secureBoot = data.size() >= 5 && data[4] == 1;
		}
		m_firmware = m_secureBoot ? "UEFI, Secure Boot on" : "UEFI, Secure Boot off";
	} else {
		m_firmware = "BIOS";
	}
	for (const QString &d : QDir("/sys/class/block").entryList({ "dm-*" }))
		m_encrypted |= readText("/sys/class/block/" + d + "/dm/uuid").startsWith("CRYPT-LUKS");
	m_touchpad = readText("/proc/bus/input/devices").contains(QRegularExpression("Name=.*(touchpad|trackpad)", QRegularExpression::CaseInsensitiveOption));
}

QString SysInfo::uptime() const
{
	const int minutes = int(readText("/proc/uptime").section(' ', 0, 0).toDouble() / 60);
	const int days = minutes / 1440, hours = minutes / 60 % 24;
	if (days)
		return tr("%n day(s)", nullptr, days) + ", " + tr("%n hour(s)", nullptr, hours);
	if (hours)
		return tr("%n hour(s)", nullptr, hours) + ", " + tr("%n minute(s)", nullptr, minutes % 60);
	return tr("%n minute(s)", nullptr, minutes);
}

QVariantMap SysInfo::memoryNow() const
{
	QHash<QString, qint64> kb;
	for (const QString &line : readText("/proc/meminfo").split('\n'))
		kb[line.section(':', 0, 0)] = line.section(':', 1).trimmed().section(' ', 0, 0).toLongLong();
	const int total = kb["MemTotal"] / 1024, available = kb["MemAvailable"] / 1024;
	return { { "total", total }, { "used", total - available }, { "free", int(kb["MemFree"] / 1024) }, { "available", available } };
}

void SysInfo::rename(const QString &name)
{
	QString host = name.toLower().normalized(QString::NormalizationForm_D);
	host.replace(QRegularExpression("[^a-z0-9]+"), "-").remove(QRegularExpression("^-+|-+$"));
	auto send = [this](const char *method, const QString &value) {
		auto call = QDBusMessage::createMethodCall("org.freedesktop.hostname1", "/org/freedesktop/hostname1", "org.freedesktop.hostname1", method);
		call << value << true;
		call.setInteractiveAuthorizationAllowed(true);
		auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(call), this);
		connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher] {
			watcher->deleteLater();
			if (watcher->isError())
				emit failed(watcher->error().message());
			Session::instance()->refresh();
		});
	};
	send("SetPrettyHostname", name.trimmed());
	send("SetStaticHostname", host.isEmpty() ? QStringLiteral("maxos") : host.left(63));
}

/* --- Region ----------------------------------------------------------------- */

SINGLETON(Region)

static const char timeService[] = "org.freedesktop.timedate1";

Region::Region()
{
	QDBusConnection::systemBus().connect(timeService, "/org/freedesktop/timedate1", "org.freedesktop.DBus.Properties", "PropertiesChanged",
		this, SIGNAL(changed()));
}

QString Region::timezone() const
{
	const QString link = QFileInfo("/etc/localtime").symLinkTarget();
	return link.section("zoneinfo/", 1);
}

bool Region::ntp() const
{
	QDBusInterface time(timeService, "/org/freedesktop/timedate1", timeService, QDBusConnection::systemBus());
	return time.property("NTP").toBool();
}

void Region::call(const char *method, const QVariantList &arguments)
{
	auto call = QDBusMessage::createMethodCall(timeService, "/org/freedesktop/timedate1", timeService, method);
	call.setArguments(arguments);
	call.setInteractiveAuthorizationAllowed(true);
	auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(call), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher] {
		watcher->deleteLater();
		if (watcher->isError())
			emit failed(watcher->error().message());
		emit changed();
	});
}

void Region::setTimezone(const QString &zone)
{
	call("SetTimezone", { zone, true });
}

void Region::setNtp(bool on)
{
	call("SetNTP", { on, true });
}

void Region::setTime(const QDateTime &time)
{
	call("SetTime", { qlonglong(time.toSecsSinceEpoch()) * 1000000, false, true });
}

QVariantList Region::timezones() const
{
	QVariantList out;
	const QDateTime now = QDateTime::currentDateTimeUtc();
	QList<QPair<int, QVariantMap>> all;
	for (const QByteArray &id : QTimeZone::availableTimeZoneIds()) {
		const QString name = QString::fromLatin1(id);
		if (!name.contains('/') || name.startsWith("Etc/") || name.startsWith("SystemV") || name.startsWith("US/") || name.startsWith("posix")
			|| name.startsWith("right/") || name.startsWith("Canada/") || name.startsWith("Brazil/") || name.startsWith("Mexico/") || name.startsWith("Chile/"))
			continue;
		const int offset = QTimeZone(id).offsetFromUtc(now) / 60;
		const QString note = QString("UTC%1%2:%3").arg(offset < 0 ? "−" : "+").arg(std::abs(offset) / 60, 2, 10, QChar('0')).arg(std::abs(offset) % 60, 2, 10, QChar('0'));
		all << qMakePair(offset, QVariantMap { { "value", name }, { "text", name.section('/', -1).replace('_', ' ') + "  ·  " + name.section('/', 0, 0) }, { "note", note } });
	}
	std::stable_sort(all.begin(), all.end(), [](const auto &a, const auto &b) { return a.second["text"].toString() < b.second["text"].toString(); });
	for (const auto &z : std::as_const(all))
		out << z.second;
	return out;
}

static QString localeFile()
{
	return Theme::configDir() + "/locale";
}

QString Region::language() const
{
	const QString own = QSettings(localeFile(), QSettings::IniFormat).value("LANG").toString();
	return own.isEmpty() ? QString::fromLocal8Bit(qgetenv("LANG")) : own;
}

QString Region::formats() const
{
	const QString own = QSettings(localeFile(), QSettings::IniFormat).value("LC_TIME").toString();
	return own.isEmpty() ? language() : own;
}

void Region::setLanguage(const QString &language, const QString &formats)
{
	/* The session script reads this at the next sign-in */
	QByteArray text = "LANG=" + language.toUtf8() + "\n";
	if (formats != language)
		for (const char *key : { "LC_TIME", "LC_NUMERIC", "LC_MONETARY", "LC_MEASUREMENT", "LC_PAPER" })
			text += QByteArray(key) + "=" + formats.toUtf8() + "\n";
	QSaveFile file(localeFile());
	if (file.open(QIODevice::WriteOnly)) {
		file.write(text);
		file.commit();
	}
	emit changed();
}

QVariantList Region::languages() const
{
	QVariantList out;
	QFile file("/usr/share/i18n/SUPPORTED");
	if (!file.open(QIODevice::ReadOnly))
		return out;
	while (!file.atEnd()) {
		const QString code = QString::fromLatin1(file.readLine()).section(' ', 0, 0);
		if (!code.endsWith(".UTF-8") || code.startsWith("C."))
			continue;
		const QLocale locale(code.section('.', 0, 0));
		if (locale.language() == QLocale::C || locale.name() != code.section('.', 0, 0))
			continue;
		/* Qt says "American English" and "Schweizer Hochdeutsch"; the country follows anyway */
		static const QHash<QString, QString> plain { { "en", "English" }, { "es", "Español" }, { "fr", "Français" }, { "pt", "Português" },
			{ "de", "Deutsch" }, { "nl", "Nederlands" } };
		QString own = plain.value(code.section('_', 0, 0), locale.nativeLanguageName());
		if (own.isEmpty())
			own = QLocale::languageToString(locale.language());
		own[0] = own[0].toUpper();
		const QString land = locale.nativeTerritoryName();
		out << QVariantMap { { "value", code }, { "text", land.isEmpty() ? own : own + " (" + land + ")" },
			{ "english", QLocale::languageToString(locale.language()) + " " + QLocale::territoryToString(locale.territory()) },
			{ "main", QLocale(locale.language()).territory() == locale.territory() ? 1 : 0 } }; // Germany for German
	}
	std::sort(out.begin(), out.end(), [](const QVariant &a, const QVariant &b) {
		return QString::localeAwareCompare(a.toMap()["text"].toString(), b.toMap()["text"].toString()) < 0;
	});
	return out;
}

bool Region::installed(const QString &language) const
{
	/* setlocale would change this program, newlocale only looks */
	const locale_t l = newlocale(LC_ALL_MASK, language.toLocal8Bit().constData(), nullptr);
	if (l)
		freelocale(l);
	return l;
}

QString Region::example(const QString &formats) const
{
	const QLocale l(formats.section('.', 0, 0));
	const QDateTime now = QDateTime::currentDateTime();
	return l.toString(now.date(), QLocale::ShortFormat) + "   " + l.toString(now.time(), QLocale::ShortFormat) + "   " + l.toString(12345.67, 'f', 2);
}

QVariantList Region::keyboards() const
{
	QVariantList out;
	QFile file("/usr/share/X11/xkb/rules/evdev.lst");
	if (!file.open(QIODevice::ReadOnly))
		return out;
	QString part;
	while (!file.atEnd()) {
		const QString line = QString::fromUtf8(file.readLine()).trimmed();
		if (line.startsWith('!')) {
			part = line.mid(1).trimmed();
		} else if (part == "layout" && !line.isEmpty()) {
			const QString id = line.section(' ', 0, 0), name = line.section(' ', 1).trimmed();
			if (id != "custom")
				out << QVariantMap { { "value", id }, { "text", name } };
		} else if (part == "variant" && !line.isEmpty()) {
			/* "nodeadkeys      de: German (no dead keys)" */
			const QString id = line.section(' ', 0, 0), rest = line.section(' ', 1).trimmed();
			out << QVariantMap { { "value", rest.section(':', 0, 0) + "(" + id + ")" }, { "text", rest.section(':', 1).trimmed() } };
		}
	}
	std::sort(out.begin(), out.end(), [](const QVariant &a, const QVariant &b) { return a.toMap()["text"].toString() < b.toMap()["text"].toString(); });
	return out;
}

QString Region::day(const QDateTime &date)
{
	static const QString format = [] {
		/* "dddd, MMMM d, yyyy", "dddd, d 'de' MMMM 'de' yyyy", "yyyy年M月d日dddd", "yyyy. MMMM d., dddd" */
		const QString full = QLocale::system().dateFormat(QLocale::LongFormat);
		QString f = full;
		f.remove(QRegularExpression("^y+[^Md]*")).remove(QRegularExpression("[\\s,]*('[^']*'\\s*)?y+(\\s*'[^']*'\\.?)?\\s*$"));
		return f.contains('y') || !f.contains('d') ? full : f;
	}();
	return QLocale::system().toString(date.date(), format);
}

QString Region::zoneFor(const QString &language)
{
	const QString land = language.section('.', 0, 0).section('@', 0, 0).section('_', 1);
	static const QHash<QString, QString> usual { { "US", "America/New_York" }, { "CA", "America/Toronto" }, { "AU", "Australia/Sydney" },
		{ "BR", "America/Sao_Paulo" }, { "RU", "Europe/Moscow" }, { "MX", "America/Mexico_City" }, { "ES", "Europe/Madrid" },
		{ "PT", "Europe/Lisbon" }, { "CN", "Asia/Shanghai" }, { "ID", "Asia/Jakarta" }, { "CL", "America/Santiago" },
		{ "AR", "America/Argentina/Buenos_Aires" }, { "UA", "Europe/Kyiv" }, { "KZ", "Asia/Almaty" }, { "NZ", "Pacific/Auckland" } };
	if (usual.contains(land))
		return usual[land];
	/* "DE	+5230+01322	Europe/Berlin	most of Germany" */
	QFile file("/usr/share/zoneinfo/zone.tab");
	if (!land.isEmpty() && file.open(QIODevice::ReadOnly))
		while (!file.atEnd()) {
			const QString line = QString::fromUtf8(file.readLine()).trimmed();
			if (line.startsWith(land + '\t'))
				return line.section('\t', 2, 2);
		}
	return {};
}

QString Region::keyboardFor(const QString &language)
{
	const QString code = language.section('.', 0, 0).section('@', 0, 0), land = code.section('_', 1), tongue = code.section('_', 0, 0);
	static const QHash<QString, QString> whole { { "en_GB", "gb" }, { "en_IE", "ie" }, { "en_CA", "us" }, { "fr_CA", "ca" }, { "de_CH", "ch" }, { "fr_CH", "ch(fr)" },
		{ "it_CH", "ch" }, { "de_AT", "at" }, { "nl_BE", "be" }, { "fr_BE", "be" }, { "nl_NL", "us(intl)" }, { "pt_BR", "br" }, { "es_ES", "es" }, { "ca_ES", "es(cat)" }, { "eu_ES", "es" }, { "gl_ES", "es" } };
	static const QHash<QString, QString> tongues { { "en", "us" }, { "es", "latam" }, { "ar", "ara" }, { "ja", "jp" }, { "ko", "kr" }, { "zh", "us" }, { "el", "gr" }, { "uk", "ua" },
		{ "cs", "cz" }, { "sv", "se" }, { "da", "dk" }, { "nb", "no" }, { "nn", "no" }, { "et", "ee" }, { "he", "il" }, { "fa", "ir" }, { "sl", "si" }, { "sr", "rs" }, { "ka", "ge" },
		{ "hy", "am" }, { "be", "by" }, { "kk", "kz" }, { "vi", "vn" }, { "hi", "in" }, { "bn", "bd" }, { "ta", "in(tam_tamilnet)" }, { "sq", "al" }, { "ms", "us" }, { "id", "us" } };
	if (whole.contains(code))
		return whole[code];
	if (tongues.contains(tongue))
		return tongues[tongue];
	const auto known = instance()->keyboards();
	for (const QString &guess : { tongue, land.toLower() })
		for (const QVariant &k : known)
			if (k.toMap()["value"].toString() == guess)
				return guess;
	return "us";
}

QString Region::keyboardName(const QString &value) const
{
	for (const QVariant &k : keyboards())
		if (k.toMap()["value"].toString() == value)
			return k.toMap()["text"].toString();
	return value;
}

/* --- Autostart -------------------------------------------------------------- */

SINGLETON(Autostart)

static QString ownAutostart()
{
	return QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation) + "/autostart";
}

static QHash<QString, QString> desktopEntry(const QString &path)
{
	QHash<QString, QString> out;
	bool inside = false;
	for (const QString &line : readText(path).split('\n')) {
		if (line.startsWith('['))
			inside = line == "[Desktop Entry]";
		else if (inside && line.contains('='))
			out[line.section('=', 0, 0).trimmed()] = line.section('=', 1).trimmed();
	}
	return out;
}

QVariantList Autostart::list() const
{
	QMap<QString, QVariantMap> found;
	for (const QString &dir : { QStringLiteral("/etc/xdg/autostart"), ownAutostart() }) {
		for (const QFileInfo &info : QDir(dir).entryInfoList({ "*.desktop" }, QDir::Files)) {
			const auto e = desktopEntry(info.filePath());
			const QString id = info.completeBaseName();
			const QString only = e.value("OnlyShowIn"), notIn = e.value("NotShowIn");
			if ((!only.isEmpty() && !only.contains("MaxOS")) || notIn.contains("MaxOS")) {
				found.remove(id);
				continue;
			}
			/* Parts of the system are not for people to switch off */
			if (e.value("NoDisplay") == "true" && dir.startsWith("/etc"))
				continue;
			const bool on = e.value("Hidden") != "true" && e.value("X-GNOME-Autostart-enabled") != "false";
			if (found.contains(id) && e.value("Name").isEmpty()) {
				found[id]["on"] = on;
				continue;
			}
			found[id] = { { "id", id }, { "name", e.value("Name", id) }, { "note", e.value("Comment", e.value("Exec")) },
				{ "icon", e.value("Icon", "org.maxos.App") }, { "on", on }, { "own", dir.startsWith("/etc") ? false : !QFile::exists("/etc/xdg/autostart/" + info.fileName()) } };
		}
	}
	QVariantList out;
	for (const QVariantMap &m : std::as_const(found))
		out << m;
	return out;
}

void Autostart::set(const QString &id, bool on)
{
	const QString own = ownAutostart() + "/" + id + ".desktop", system = "/etc/xdg/autostart/" + id + ".desktop";
	QDir().mkpath(ownAutostart());
	QStringList lines = readText(QFile::exists(own) ? own : system).split('\n');
	lines.removeIf([](const QString &l) { return l.startsWith("Hidden=") || l.startsWith("X-GNOME-Autostart-enabled="); });
	const int head = lines.indexOf("[Desktop Entry]");
	lines.insert(head + 1, on ? "Hidden=false" : "Hidden=true");
	QSaveFile file(own);
	if (file.open(QIODevice::WriteOnly)) {
		file.write(lines.join('\n').toUtf8() + "\n");
		file.commit();
	}
	emit changed();
}

void Autostart::add(const QString &appId)
{
	const App *app = Apps::instance()->find(appId);
	if (!app)
		return;
	QDir().mkpath(ownAutostart());
	QFile::copy(app->path, ownAutostart() + "/" + appId + ".desktop");
	set(appId, true);
}

void Autostart::addCommand(const QString &name, const QString &command)
{
	QDir().mkpath(ownAutostart());
	QString id = name.toLower();
	id.replace(QRegularExpression("[^a-z0-9]+"), "-");
	QSaveFile file(ownAutostart() + "/" + (id.isEmpty() ? QStringLiteral("command") : id) + ".desktop");
	if (file.open(QIODevice::WriteOnly)) {
		file.write(QString("[Desktop Entry]\nType=Application\nName=%1\nExec=%2\nIcon=org.maxos.App\n").arg(name, command).toUtf8());
		file.commit();
	}
	emit changed();
}

void Autostart::remove(const QString &id)
{
	QFile::remove(ownAutostart() + "/" + id + ".desktop");
	emit changed();
}

/* --- Defaults --------------------------------------------------------------- */

SINGLETON(Defaults)

struct Kind
{
	const char *id, *title, *icon;
	QStringList mimes; // the first one decides which programs are offered
};

static const QList<Kind> &allKinds()
{
	static const QList<Kind> kinds = {
		{ "browser", QT_TRANSLATE_NOOP("Defaults", "Web browser"), "ui:globe", { "x-scheme-handler/https", "x-scheme-handler/http", "text/html", "application/xhtml+xml" } },
		{ "mail", QT_TRANSLATE_NOOP("Defaults", "Mail"), "ui:mail", { "x-scheme-handler/mailto" } },
		{ "files", QT_TRANSLATE_NOOP("Defaults", "Folders"), "ui:folder", { "inode/directory" } },
		{ "photos", QT_TRANSLATE_NOOP("Defaults", "Photos"), "ui:image", { "image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/tiff", "image/svg+xml", "image/avif", "image/heic" } },
		{ "music", QT_TRANSLATE_NOOP("Defaults", "Music"), "ui:music", { "audio/mpeg", "audio/flac", "audio/ogg", "audio/x-wav", "audio/mp4", "audio/x-opus+ogg", "audio/aac" } },
		{ "video", QT_TRANSLATE_NOOP("Defaults", "Video"), "ui:video", { "video/mp4", "video/x-matroska", "video/webm", "video/quicktime", "video/x-msvideo", "video/mpeg", "video/ogg" } },
		{ "documents", QT_TRANSLATE_NOOP("Defaults", "PDF documents"), "ui:document", { "application/pdf" } },
		{ "text", QT_TRANSLATE_NOOP("Defaults", "Text files"), "ui:text", { "text/plain" } },
		{ "archives", QT_TRANSLATE_NOOP("Defaults", "Archives"), "ui:archive", { "application/zip", "application/x-7z-compressed", "application/x-compressed-tar", "application/x-xz-compressed-tar", "application/x-tar", "application/vnd.rar" } },
	};
	return kinds;
}

QString Defaults::defaultFor(const QString &mime) const
{
	const QString config = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
	QStringList files { config + "/mimeapps.list", "/etc/xdg/mimeapps.list" };
	for (const QString &d : QStandardPaths::standardLocations(QStandardPaths::GenericDataLocation))
		files << d + "/applications/maxos-mimeapps.list" << d + "/applications/mimeapps.list";
	for (const QString &path : files) {
		bool inside = false;
		for (const QString &line : readText(path).split('\n')) {
			if (line.startsWith('['))
				inside = line == "[Default Applications]";
			else if (inside && line.section('=', 0, 0) == mime)
				for (QString id : line.section('=', 1).split(';', Qt::SkipEmptyParts)) {
					id.remove(QRegularExpression("\\.desktop$"));
					if (Apps::instance()->find(id))
						return id;
				}
		}
	}
	const QVariantList apps = appsFor(mime);
	return apps.isEmpty() ? QString() : apps.first().toMap()["id"].toString();
}

QVariantList Defaults::appsFor(const QString &mime) const
{
	/* Programs for the type itself come first, then those for its more general types */
	const QMimeType type = QMimeDatabase().mimeTypeForName(mime);
	const QStringList parents = type.isValid() ? type.allAncestors() : QStringList();
	QVariantList exact, related;
	for (const QVariant &v : Apps::instance()->list()) {
		const QVariantMap m = v.toMap();
		const App *app = Apps::instance()->find(m["id"].toString());
		if (!app)
			continue;
		const bool fits = app->mimeTypes.contains(mime);
		bool near = false;
		for (const QString &p : parents)
			near |= p != "application/octet-stream" && app->mimeTypes.contains(p);
		if (fits || near)
			(fits ? exact : related) << QVariantMap { { "id", app->id }, { "name", app->name }, { "icon", app->icon }, { "recommended", fits } };
	}
	return exact + related;
}

void Defaults::setFor(const QString &mime, const QString &appId)
{
	const QString path = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation) + "/mimeapps.list";
	QStringList lines = readText(path).split('\n');
	int head = lines.indexOf("[Default Applications]");
	if (head < 0) {
		lines << "[Default Applications]";
		head = lines.size() - 1;
	}
	int end = head + 1;
	while (end < lines.size() && !lines[end].startsWith('[')) {
		if (lines[end].section('=', 0, 0) == mime)
			lines.removeAt(end);
		else
			end++;
	}
	lines.insert(head + 1, mime + "=" + appId + ".desktop");
	QSaveFile file(path);
	if (file.open(QIODevice::WriteOnly)) {
		file.write(lines.join('\n').trimmed().toUtf8() + "\n");
		file.commit();
	}
	m_revision++;
	emit changed();
}

QVariantList Defaults::kinds() const
{
	QVariantList out;
	for (const Kind &k : allKinds()) {
		const QString current = defaultFor(k.mimes.first());
		const App *now = Apps::instance()->find(current);
		QVariantList options;
		for (const QVariant &v : appsFor(k.mimes.first()))
			if (v.toMap()["recommended"].toBool()) {
				options << QVariantMap { { "value", v.toMap()["id"] }, { "text", v.toMap()["name"] } };
				if (v.toMap()["id"] == current)
					now = nullptr;
			}
		if (now) // Firefox shows PDF documents without telling the system
			options.prepend(QVariantMap { { "value", current }, { "text", now->name } });
		out << QVariantMap { { "id", k.id }, { "title", tr(k.title) }, { "icon", k.icon }, { "current", current }, { "options", options } };
	}
	return out;
}

void Defaults::set(const QString &kind, const QString &appId)
{
	const App *app = Apps::instance()->find(appId);
	for (const Kind &k : allKinds())
		if (kind == QLatin1String(k.id))
			for (const QString &mime : k.mimes)
				if (mime == k.mimes.first() || (app && app->mimeTypes.contains(mime)))
					setFor(mime, appId);
}

QString Defaults::typeOf(const QString &file) const
{
	return QMimeDatabase().mimeTypeForFile(file).name();
}

QString Defaults::typeName(const QString &mime) const
{
	const QMimeType type = QMimeDatabase().mimeTypeForName(mime);
	return type.isValid() && !type.comment().isEmpty() ? type.comment() : mime;
}
