// SPDX-License-Identifier: GPL-3.0-or-later
#include "apps.h"
#include "prefs.h"
#include "theme.h"

#include <QCoreApplication>
#include <QDateTime>
#include <QDir>
#include <QDirIterator>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocale>
#include <QProcess>
#include <QQmlEngine>
#include <QRandomGenerator>
#include <QSaveFile>
#include <QStandardPaths>
#include <QUrl>
#include <algorithm>

Apps *Apps::instance()
{
	static Apps *apps = new Apps(QCoreApplication::instance());
	return apps;
}

Apps *Apps::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

static QString usesPath()
{
	return QStandardPaths::writableLocation(QStandardPaths::GenericStateLocation) + "/maxos/apps.json";
}

Apps::Apps(QObject *parent) : QObject(parent)
{
	QFile file(usesPath());
	if (file.open(QIODevice::ReadOnly)) {
		const QJsonObject o = QJsonDocument::fromJson(file.readAll()).object();
		const QJsonObject uses = o["uses"].toObject(), seen = o["seen"].toObject();
		for (auto it = uses.begin(); it != uses.end(); ++it)
			m_uses[it.key()] = it->toInt();
		for (auto it = seen.begin(); it != seen.end(); ++it)
			m_seen[it.key()] = qint64(it->toDouble());
	}
	m_timer.setSingleShot(true);
	m_timer.setInterval(500);
	connect(&m_timer, &QTimer::timeout, this, &Apps::scan);
	connect(&m_watcher, &QFileSystemWatcher::directoryChanged, &m_timer, qOverload<>(&QTimer::start));
	scan();
}

/* .desktop files escape some characters in strings */
static QString unescape(const QString &s)
{
	QString out;
	out.reserve(s.size());
	for (int i = 0; i < s.size(); i++) {
		if (s[i] != '\\' || i + 1 >= s.size()) {
			out += s[i];
			continue;
		}
		switch (s[++i].unicode()) {
		case 's': out += ' '; break;
		case 'n': out += '\n'; break;
		case 't': out += '\t'; break;
		case 'r': out += '\r'; break;
		case '\\': out += '\\'; break;
		default: out += '\\'; out += s[i];
		}
	}
	return out;
}

static bool readApp(const QString &path, App &app, const QStringList &languages)
{
	QFile file(path);
	if (!file.open(QIODevice::ReadOnly))
		return false;
	QHash<QString, QHash<QString, QString>> groups;
	QString group;
	for (const QByteArray &raw : file.readAll().split('\n')) {
		const QString line = QString::fromUtf8(raw).trimmed();
		if (line.isEmpty() || line[0] == '#')
			continue;
		if (line[0] == '[') {
			group = line.mid(1, line.indexOf(']') - 1);
			continue;
		}
		const int eq = line.indexOf('=');
		if (eq > 0)
			groups[group][line.left(eq).trimmed()] = line.mid(eq + 1).trimmed();
	}
	const auto entry = groups.value("Desktop Entry");
	if (entry.value("Type", "Application") != "Application" || entry.value("Hidden") == "true")
		return false;
	auto localized = [&](const QHash<QString, QString> &g, const QString &key) {
		for (const QString &language : languages) {
			const auto it = g.constFind(key + "[" + language + "]");
			if (it != g.constEnd())
				return unescape(*it);
		}
		return unescape(g.value(key));
	};
	auto splitList = [](const QString &s) { return s.split(';', Qt::SkipEmptyParts); };

	const QStringList desktops = qEnvironmentVariable("XDG_CURRENT_DESKTOP", "MaxOS").split(':');
	auto names = [&](const QString &key) {
		for (const QString &d : splitList(entry.value(key)))
			if (desktops.contains(d))
				return true;
		return false;
	};
	app.hidden = entry.value("NoDisplay") == "true" || (entry.contains("OnlyShowIn") && !names("OnlyShowIn"))
		|| names("NotShowIn");
	const QString tryExec = entry.value("TryExec");
	if (!tryExec.isEmpty() && QStandardPaths::findExecutable(tryExec).isEmpty())
		return false;
	app.path = path;
	app.name = localized(entry, "Name");
	if (app.name == "Firefox ESR") // how long a version gets repairs is nothing to read in the Start menu
		app.name = "Firefox";
	app.untranslatedName = unescape(entry.value("Name"));
	app.genericName = localized(entry, "GenericName");
	app.comment = localized(entry, "Comment");
	app.icon = localized(entry, "Icon");
	app.exec = unescape(entry.value("Exec"));
	app.workDir = unescape(entry.value("Path"));
	app.wmClass = entry.value("StartupWMClass");
	app.terminal = entry.value("Terminal") == "true";
	app.dbus = entry.value("DBusActivatable") == "true";
	app.categories = splitList(entry.value("Categories"));
	app.fast = entry.value("PrefersNonDefaultGPU") == "true" || entry.value("X-KDE-RunOnDiscreteGpu") == "true";
	app.keywords = splitList(localized(entry, "Keywords"));
	app.mimeTypes = splitList(entry.value("MimeType"));
	for (const QString &id : splitList(entry.value("Actions"))) {
		const auto g = groups.value("Desktop Action " + id);
		if (g.contains("Name") && g.contains("Exec"))
			app.actions << AppAction { id, localized(g, "Name"), localized(g, "Icon"), unescape(g.value("Exec")) };
	}
	return !app.name.isEmpty() && (!app.exec.isEmpty() || app.dbus);
}

void Apps::scan()
{
	QStringList languages;
	const QString name = QLocale().name(); // de_DE
	languages << name << name.section('_', 0, 0);

	QHash<QString, App> apps;
	QSet<QString> taken; // also ids that an earlier folder hides
	QStringList dirs;
	QStringList roots = QStandardPaths::standardLocations(QStandardPaths::ApplicationsLocation);
	for (const QString &extra : { QStringLiteral("/var/lib/flatpak/exports/share/applications"),
			QDir::homePath() + "/.local/share/flatpak/exports/share/applications" })
		if (!roots.contains(extra))
			roots << extra;
	QDir().mkpath(QStandardPaths::writableLocation(QStandardPaths::ApplicationsLocation));
	for (const QString &root : std::as_const(roots)) {
		if (!QDir(root).exists()) {
			/* it appears with the first program: watch the folder it will be made in */
			QString above = root;
			do
				above = above.section('/', 0, -2);
			while (!above.isEmpty() && !QDir(above).exists());
			if (above.count('/') > 1 && !dirs.contains(above))
				dirs << above;
			continue;
		}
		dirs << root;
		QDirIterator it(root, { "*.desktop" }, QDir::Files, QDirIterator::Subdirectories | QDirIterator::FollowSymlinks);
		while (it.hasNext()) {
			const QString path = it.next();
			const QString dir = QFileInfo(path).path();
			if (!dirs.contains(dir))
				dirs << dir;
			QString id = path.mid(root.size() + 1);
			id.chop(8);
			id.replace('/', '-');
			if (taken.contains(id))
				continue; // an earlier folder has priority
			taken.insert(id);
			App app;
			app.id = id;
			if (readApp(path, app, languages))
				apps[id] = app;
		}
	}
	const QStringList watched = m_watcher.directories();
	for (const QString &dir : std::as_const(dirs))
		if (!watched.contains(dir))
			m_watcher.addPath(dir);

	/* Remember when a program first appeared, to mark new ones */
	const bool first = m_seen.isEmpty();
	const qint64 now = QDateTime::currentSecsSinceEpoch();
	for (auto it = apps.begin(); it != apps.end(); ++it)
		if (!m_seen.contains(it.key()))
			m_seen[it.key()] = first ? 0 : now;
	m_apps = apps;
	m_revision++;
	emit changed();
}

const App *Apps::find(const QString &id) const
{
	auto it = m_apps.constFind(id);
	return it == m_apps.constEnd() ? nullptr : &*it;
}

const App *Apps::match(const QString &windowId) const
{
	if (windowId.isEmpty())
		return nullptr;
	if (const App *app = find(windowId))
		return app;
	const App *second = nullptr;
	const QString wanted = windowId.toLower();
	for (auto it = m_apps.constBegin(); it != m_apps.constEnd(); ++it) {
		if (!it->wmClass.isEmpty() && it->wmClass.toLower() == wanted)
			return &*it;
		const QString id = it.key().toLower();
		if (id == wanted)
			return &*it;
		/* org.gnome.Calculator for "calculator", firefox-esr for "firefox" */
		if (second && (!second->hidden || it->hidden))
			continue; /* what is in the Start menu goes before helpers that start the same program */
		if (id.section('.', -1) == wanted || id.section('-', 0, 0) == wanted || id == wanted.section('.', -1)
				|| it->exec.section(' ', 0, 0).section('/', -1).toLower() == wanted)
			second = &*it;
	}
	return second;
}

static QString groupOf(const App &app)
{
	static const QList<QPair<QString, QStringList>> groups = {
		{ "Games", { "Game" } },
		{ "Internet", { "Network", "WebBrowser", "Email" } },
		{ "Office", { "Office" } },
		{ "Photo and video", { "Graphics", "AudioVideo", "Audio", "Video" } },
		{ "Development", { "Development" } },
		{ "Settings", { "Settings" } },
		{ "System", { "System" } },
	};
	for (const auto &group : groups)
		for (const QString &category : group.second)
			if (app.categories.contains(category))
				return group.first;
	return "Tools";
}

QVariantMap Apps::describe(const App &app) const
{
	QVariantList actions;
	for (const AppAction &a : app.actions)
		actions << QVariantMap { { "id", a.id }, { "name", a.name }, { "icon", a.icon } };
	const QChar first = app.name.isEmpty() ? QChar('#') : app.name[0].toUpper();
	const bool windows = app.categories.contains("X-Windows") || app.categories.contains("Wine") || app.exec.startsWith("maxos-wine ");
	const char *source = windows ? "windows" : app.path.contains("/flatpak/") ? "flatpak" : app.id.startsWith("appimage-") ? "appimage" : "system";
	const qint64 seen = m_seen.value(app.id);
	return {
		{ "id", app.id }, { "name", app.name }, { "comment", app.comment.isEmpty() ? app.genericName : app.comment },
		{ "icon", app.icon }, { "actions", actions }, { "group", groupOf(app) }, { "path", app.path },
		{ "letter", first.isLetter() ? QString(first.decomposition().isEmpty() ? first : first.decomposition()[0]) : QString("#") },
		{ "isNew", seen > 0 && !m_uses.contains(app.id) && QDateTime::currentSecsSinceEpoch() - seen < 3 * 86400 },
		{ "windows", windows }, { "source", source },
	};
}

QVariantList Apps::list() const
{
	QList<const App *> apps;
	for (const App &app : m_apps)
		if (!app.hidden)
			apps << &app;
	std::sort(apps.begin(), apps.end(), [](const App *a, const App *b) {
		return QString::localeAwareCompare(a->name, b->name) < 0;
	});
	QVariantList out;
	for (const App *app : std::as_const(apps))
		out << describe(*app);
	return out;
}

bool Apps::has(const QString &program)
{
	return !QStandardPaths::findExecutable(program).isEmpty();
}

QVariantMap Apps::info(const QString &id) const
{
	const App *app = find(id);
	return app ? describe(*app) : QVariantMap();
}

/* How well TEXT fits WORDS: 0 for not at all */
static int score(const QString &words, const QString &text)
{
	if (words.isEmpty())
		return 0;
	const QString w = words.toLower();
	if (w == text)
		return 100;
	if (w.startsWith(text))
		return 80;
	const int at = w.indexOf(text);
	if (at > 0 && !w[at - 1].isLetterOrNumber())
		return 60;
	if (at > 0 && text.size() > 2)
		return 30;
	/* Initials: "tm" finds Task Manager */
	if (text.size() > 1) {
		QString initials;
		for (int i = 0; i < w.size(); i++)
			if (w[i].isLetterOrNumber() && (i == 0 || !w[i - 1].isLetterOrNumber()))
				initials += w[i];
		if (initials.startsWith(text))
			return 40;
	}
	return 0;
}

QVariantList Apps::search(const QString &input, int limit) const
{
	const QString text = input.trimmed().toLower();
	if (text.isEmpty())
		return {};
	QList<QPair<int, const App *>> found;
	for (const App &app : m_apps) {
		if (app.hidden)
			continue;
		int best = std::max(score(app.name, text), score(app.untranslatedName, text));
		best = std::max(best, score(app.genericName, text) * 7 / 10);
		for (const QString &k : app.keywords)
			best = std::max(best, score(k, text) * 7 / 10);
		best = std::max(best, score(app.exec.section(' ', 0, 0).section('/', -1), text) * 6 / 10);
		if (best == 0 && text.size() > 3 && app.comment.toLower().contains(text))
			best = 12;
		if (best > 0)
			found << qMakePair(best + std::min(m_uses.value(app.id), 15), &app);
	}
	std::sort(found.begin(), found.end(), [](const auto &a, const auto &b) {
		return a.first != b.first ? a.first > b.first : QString::localeAwareCompare(a.second->name, b.second->name) < 0;
	});
	QVariantList out;
	for (const auto &f : std::as_const(found)) {
		if (out.size() >= limit)
			break;
		out << describe(*f.second);
	}
	return out;
}

QStringList Apps::frequent(int limit) const
{
	QStringList ids;
	for (auto it = m_uses.begin(); it != m_uses.end(); ++it)
		if (const App *app = find(it.key()); app && !app->hidden)
			ids << it.key();
	std::sort(ids.begin(), ids.end(), [this](const QString &a, const QString &b) { return m_uses[a] > m_uses[b]; });
	return ids.mid(0, limit);
}

QStringList Apps::parseExec(const App &app, const QString &exec, const QStringList &files)
{
	/* Split like the desktop entry specification asks: only double quotes */
	QStringList words;
	QString word;
	bool quoted = false, any = false;
	for (int i = 0; i < exec.size(); i++) {
		const QChar c = exec[i];
		if (c == '\\' && i + 1 < exec.size() && quoted) {
			word += exec[++i];
		} else if (c == '"') {
			quoted = !quoted;
			any = true;
		} else if (c.isSpace() && !quoted) {
			if (any || !word.isEmpty())
				words << word;
			word.clear();
			any = false;
		} else {
			word += c;
		}
	}
	if (any || !word.isEmpty())
		words << word;

	QStringList out;
	QStringList urls, paths;
	for (const QString &f : files) {
		const QUrl url = f.contains("://") ? QUrl(f) : QUrl::fromLocalFile(f);
		urls << url.toString(QUrl::FullyEncoded);
		paths << (url.isLocalFile() ? url.toLocalFile() : url.toString());
	}
	for (const QString &w : std::as_const(words)) {
		if (w == "%f" || w == "%u") {
			const QStringList &from = w == "%f" ? paths : urls;
			if (!from.isEmpty())
				out << from.first();
		} else if (w == "%F") {
			out << paths;
		} else if (w == "%U") {
			out << urls;
		} else if (w == "%i") {
			if (!app.icon.isEmpty())
				out << "--icon" << app.icon;
		} else if (w == "%c") {
			out << app.name;
		} else if (w == "%k") {
			out << app.path;
		} else {
			QString t = w;
			t.replace("%f", paths.value(0)).replace("%u", urls.value(0)).replace("%%", "%");
			out << t;
		}
	}
	return out;
}

/* Every program gets its own systemd scope, so that one program running out of memory
 * never takes the desktop with it. The scope is there before the program starts, and
 * its name tells the portal who is asking for something. */
static QStringList inScope(const QString &id, const QStringList &command)
{
	QByteArray name;
	for (const char c : id.toUtf8())
		name += isalnum(uchar(c)) || c == '_' || c == '.' ? QByteArray(1, c) : "\\x" + QByteArray(1, c).toHex();
	return QStringList { "systemd-run", "--user", "--scope", "--quiet", "--collect", "--slice=app.slice", "--expand-environment=no",
		QString("--unit=app-maxos-%1-%2.scope").arg(name).arg(QRandomGenerator::global()->generate(), 0, 16), "--" } + command;
}

static bool start(const QString &id, const QStringList &command, const QString &directory)
{
	if (command.isEmpty() || QStandardPaths::findExecutable(command.first()).isEmpty())
		return false;
	const QStringList whole = inScope(id, command);
	QProcess process;
	process.setProgram(whole.first());
	process.setArguments(whole.mid(1));
	process.setWorkingDirectory(directory.isEmpty() ? QDir::homePath() : directory);
	QProcessEnvironment env = QProcessEnvironment::systemEnvironment();
	/* These are for the shell itself, not for the programs it starts */
	for (const char *name : { "QT_QUICK_BACKEND", "MALLOC_ARENA_MAX", "MAXOS_DATA_DIR", "QML_DISABLE_DISTANCEFIELD", "QT_NO_XDG_DESKTOP_PORTAL" })
		env.remove(name);
	process.setProcessEnvironment(env);
	return process.startDetached();
}

bool Apps::severalCards()
{
	static const bool several = QDir("/dev/dri").entryList({ "renderD*" }, QDir::System).size() > 1;
	return several;
}

bool Apps::launch(const QString &id, const QString &action, const QStringList &files, bool fast)
{
	const App *app = find(id);
	if (!app)
		return false;
	QString exec = app->exec;
	for (const AppAction &a : app->actions)
		if (a.id == action)
			exec = a.exec;
	QStringList command = parseExec(*app, exec, files);
	if (app->terminal)
		command = QStringList { "maxos-terminal", "-e" } + command;
	else if ((severalCards() || Prefs::instance()->get("games.overlay", false).toBool())
			&& (fast || app->fast || app->categories.contains("Game")))
		command.prepend("maxos-game");
	remember(id);
	const bool ok = start(id, command, app->workDir);
	emit launched(id);
	return ok;
}

void Apps::remember(const QString &id)
{
	m_uses[id]++;
	/* Old habits fade: halve everything now and then */
	if (m_uses[id] > 200)
		for (auto it = m_uses.begin(); it != m_uses.end(); ++it)
			*it = (*it + 1) / 2;
	QJsonObject uses, seen;
	for (auto it = m_uses.begin(); it != m_uses.end(); ++it)
		uses[it.key()] = *it;
	for (auto it = m_seen.begin(); it != m_seen.end(); ++it)
		seen[it.key()] = double(*it);
	QDir().mkpath(QFileInfo(usesPath()).path());
	QSaveFile file(usesPath());
	if (file.open(QIODevice::WriteOnly)) {
		file.write(QJsonDocument(QJsonObject { { "uses", uses }, { "seen", seen } }).toJson(QJsonDocument::Compact));
		file.commit();
	}
}

void Apps::open(const QString &target)
{
	start("open", { "xdg-open", target }, {});
}

void Apps::run(const QStringList &command, const QString &directory)
{
	start(command.value(0).section('/', -1), command, directory);
}

/* The Run box: a program, a file, a folder, an address or any terminal command */
bool Apps::runLine(const QString &input)
{
	const QString line = input.trimmed();
	if (line.isEmpty())
		return false;
	/* maxos-open knows Windows paths and names such as "control" and "notepad" */
	return start("run", { "maxos-open", "--run", line }, {});
}
