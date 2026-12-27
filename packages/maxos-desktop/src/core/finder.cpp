// SPDX-License-Identifier: GPL-3.0-or-later
#include "finder.h"
#include "apps.h"
#include "calc.h"

#include <QDir>
#include <QDirIterator>
#include <QFile>
#include <QFileInfo>
#include <QLocale>
#include <QMimeDatabase>
#include <QQmlEngine>
#include <QStandardPaths>
#include <QUrl>
#include <QXmlStreamReader>
#include <QtConcurrent>
#include <algorithm>
#include <malloc.h>

Finder *Finder::instance()
{
	static Finder *finder = new Finder;
	return finder;
}

Finder *Finder::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Finder::Finder()
{
	m_wait.setSingleShot(true);
	m_wait.setInterval(90);
	connect(&m_wait, &QTimer::timeout, this, &Finder::searchFiles);
	/* The list of files is only kept while someone searches */
	m_forget.setSingleShot(true);
	m_forget.setInterval(30000);
	connect(&m_forget, &QTimer::timeout, this, [this] {
		m_index.clear();
		m_files.clear();
		malloc_trim(0);
	});
}

struct Page
{
	const char *id, *group, *title, *icon, *words;
};

static const Page pages[] = {
	{ "display", "System", QT_TRANSLATE_NOOP("Finder", "Display"), "ui:monitor", "screen monitor resolution scale size refresh rate hz rotate arrange night light brightness hdr second" },
	{ "sound", "System", QT_TRANSLATE_NOOP("Finder", "Sound"), "ui:volume-3", "volume speaker headphones microphone input output audio mute mixer" },
	{ "notifications", "System", QT_TRANSLATE_NOOP("Finder", "Notifications"), "ui:bell", "messages alerts do not disturb focus quiet popup banner" },
	{ "power", "System", QT_TRANSLATE_NOOP("Finder", "Power and battery"), "ui:battery", "sleep suspend hibernate screen off battery saver lid button energy plan" },
	{ "performance", "System", QT_TRANSLATE_NOOP("Finder", "Performance"), "ui:gauge", "lite balanced full profile speed memory ram slow fast effects" },
	{ "games", "System", QT_TRANSLATE_NOOP("Finder", "Games"), "ui:gamepad", "gaming mode directx vulkan steam epic gog fps frame rate controller gamepad graphics card" },
	{ "drivers", "System", QT_TRANSLATE_NOOP("Finder", "Drivers"), "ui:gpu", "device manager graphics card nvidia amd intel wifi broadcom hardware secure boot" },
	{ "storage", "System", QT_TRANSLATE_NOOP("Finder", "Storage"), "ui:disk", "disk space drive free clean up cleanup temporary files usage trash" },
	{ "multitasking", "System", QT_TRANSLATE_NOOP("Finder", "Windows and desktops"), "ui:windows", "snap multitasking virtual desktops workspaces alt tab window management title bar buttons" },
	{ "about", "System", QT_TRANSLATE_NOOP("Finder", "About"), "ui:info", "computer name device specifications version processor memory system info rename" },
	{ "network", "Devices and network", QT_TRANSLATE_NOOP("Finder", "Network"), "ui:globe", "internet wifi wi-fi ethernet vpn proxy hotspot airplane mode ip address dns lan wlan" },
	{ "sharing", "Devices and network", QT_TRANSLATE_NOOP("Finder", "Sharing"), "ui:share", "share folder network files smb samba windows computer name ssh remote terminal server homegroup nearby" },
	{ "bluetooth", "Devices and network", QT_TRANSLATE_NOOP("Finder", "Bluetooth"), "ui:bluetooth", "wireless headphones mouse keyboard pair device add" },
	{ "printers", "Devices and network", QT_TRANSLATE_NOOP("Finder", "Printers and scanners"), "ui:printer", "print scan paper cups queue" },
	{ "mouse", "Devices and network", QT_TRANSLATE_NOOP("Finder", "Mouse and touchpad"), "ui:mouse", "pointer speed scroll natural tap click acceleration gestures left handed double click trackpad" },
	{ "keyboard", "Devices and network", QT_TRANSLATE_NOOP("Finder", "Keyboard"), "ui:keyboard", "layout language input repeat delay num lock typing caps" },
	{ "shortcuts", "Devices and network", QT_TRANSLATE_NOOP("Finder", "Shortcuts"), "ui:keyboard", "keys hotkeys key bindings combination windows key turn off disable" },
	{ "themes", "Look and feel", QT_TRANSLATE_NOOP("Finder", "Themes"), "ui:sparkles", "personalization personalize style appearance look share theme file" },
	{ "wallpaper", "Look and feel", QT_TRANSLATE_NOOP("Finder", "Wallpaper"), "ui:wallpaper", "background desktop picture image slideshow" },
	{ "colors", "Look and feel", QT_TRANSLATE_NOOP("Finder", "Colors and glass"), "ui:palette", "dark light mode accent color colour transparency blur effects glass corners rounded shadow" },
	{ "taskbar", "Look and feel", QT_TRANSLATE_NOOP("Finder", "Taskbar"), "ui:taskbar", "bar panel position size autohide auto hide clock tray icons center left labels" },
	{ "start", "Look and feel", QT_TRANSLATE_NOOP("Finder", "Start menu"), "ui:apps", "pinned layout recent columns list" },
	{ "fonts", "Look and feel", QT_TRANSLATE_NOOP("Finder", "Fonts and icons"), "ui:font", "text size typeface icon theme cursor pointer bigger" },
	{ "animations", "Look and feel", QT_TRANSLATE_NOOP("Finder", "Animations and sounds"), "ui:sparkles", "motion speed sound scheme effects startup sound" },
	{ "apps", "Apps", QT_TRANSLATE_NOOP("Finder", "Installed apps"), "ui:apps", "programs uninstall remove software features add" },
	{ "defaults", "Apps", QT_TRANSLATE_NOOP("Finder", "Default apps"), "ui:star", "browser open with file type association mail player" },
	{ "startup", "Apps", QT_TRANSLATE_NOOP("Finder", "Startup apps"), "ui:bolt", "autostart login start automatically boot" },
	{ "windows", "Apps", QT_TRANSLATE_NOOP("Finder", "Windows apps"), "ui:windows-app", "wine proton exe msi virtual machine compatibility directx" },
	{ "accounts", "Accounts and time", QT_TRANSLATE_NOOP("Finder", "Accounts"), "ui:user", "user password picture name sign-in login people family administrator pin automatic" },
	{ "time", "Accounts and time", QT_TRANSLATE_NOOP("Finder", "Date and time"), "ui:clock", "clock timezone time zone 24 hour calendar" },
	{ "language", "Accounts and time", QT_TRANSLATE_NOOP("Finder", "Language and region"), "ui:language", "locale format currency country translation" },
	{ "accessibility", "Accounts and time", QT_TRANSLATE_NOOP("Finder", "Accessibility"), "ui:accessibility", "ease of access magnifier zoom contrast screen reader narrator sticky keys large text on-screen keyboard vision hearing" },
	{ "update", "Safety", QT_TRANSLATE_NOOP("Finder", "Updates"), "ui:update", "upgrade patch new version system update check" },
	{ "restore", "Safety", QT_TRANSLATE_NOOP("Finder", "Restore points"), "ui:history", "snapshot undo rollback recovery backup reset go back" },
	{ "security", "Safety", QT_TRANSLATE_NOOP("Finder", "Privacy and security"), "ui:shield", "firewall encryption secure boot antivirus defender location camera microphone permissions" },
};

QVariantList Finder::settings(const QString &input) const
{
	const QString text = input.trimmed().toLower();
	QList<QPair<int, const Page *>> found;
	for (const Page &p : pages) {
		int score = 1;
		if (!text.isEmpty()) {
			const QString title = tr(p.title).toLower();
			const QString words = " " + QString::fromLatin1(p.words);
			score = title == text ? 100 : title.startsWith(text) ? 90 : title.contains(" " + text) ? 70
				: words.contains(" " + text) ? 50 : 0;
			/* "turn off blur": every longer word has to fit somewhere */
			if (!score && text.contains(' ')) {
				int hits = 0, wanted = 0;
				for (const QString &w : text.split(' ', Qt::SkipEmptyParts)) {
					if (w.size() < 4)
						continue;
					wanted++;
					hits += (" " + title + words).contains(" " + w);
				}
				score = wanted && hits == wanted ? 40 : 0;
			}
		}
		if (score)
			found << qMakePair(score, &p);
	}
	if (!text.isEmpty())
		std::stable_sort(found.begin(), found.end(), [](const auto &a, const auto &b) { return a.first > b.first; });
	QVariantList out;
	for (const auto &f : std::as_const(found))
		out << QVariantMap { { "page", f.second->id }, { "title", tr(f.second->title) }, { "icon", f.second->icon },
			{ "group", tr(f.second->group) }, { "score", f.first } };
	return out;
}

void Finder::setQuery(const QString &query)
{
	if (query == m_query)
		return;
	m_query = query;
	emit queryChanged();
	const QString text = query.trimmed();
	m_quick.clear();
	m_last.clear();
	m_run++;
	if (text.isEmpty()) {
		m_files.clear();
		m_wait.stop();
		emit changed();
		return;
	}

	QVariantList first, apps, settings;
	if (Calc::looksLikeMath(text)) {
		const QVariantMap answer = Calc::work(text);
		if (answer["ok"].toBool())
			first << QVariantMap { { "kind", "math" }, { "id", answer["plain"] }, { "text", "= " + answer["text"].toString() },
				{ "note", tr("Press Enter to copy") }, { "icon", "org.maxos.Calculator" }, { "group", tr("Answer") } };
	}
	for (const QVariant &v : Apps::instance()->search(text, 8)) {
		const QVariantMap a = v.toMap();
		apps << QVariantMap { { "kind", "app" }, { "id", a["id"] }, { "text", a["name"] }, { "note", a["comment"] },
			{ "icon", a["icon"] }, { "group", tr("Apps") } };
	}
	int best = 0;
	for (const QVariant &v : this->settings(text)) {
		const QVariantMap s = v.toMap();
		if (settings.size() >= 4)
			break;
		best = std::max(best, s["score"].toInt());
		settings << QVariantMap { { "kind", "setting" }, { "id", s["page"] }, { "text", s["title"] }, { "note", tr("Settings") },
			{ "icon", s["icon"] }, { "group", tr("Settings") } };
	}
	m_quick = first;
	/* A setting that fits the words exactly goes above programs that only mention them */
	const bool settingFirst = best >= 90 && (apps.isEmpty()
		|| !apps.first().toMap()["text"].toString().startsWith(text, Qt::CaseInsensitive));
	m_quick += settingFirst ? settings + apps : apps + settings;

	const bool address = !text.contains(' ') && (text.startsWith("http://") || text.startsWith("https://")
		|| (text.contains('.') && !text.contains('/') && !text.endsWith('.') && text.section('.', -1).size() >= 2 && !text.contains('\\')
			&& !text.section('.', -1).contains(QRegularExpression("[^a-zA-Z]"))));
	if (address && !QFileInfo::exists(text))
		m_last << QVariantMap { { "kind", "web" }, { "id", text.contains("://") ? text : "https://" + text }, { "text", text },
			{ "note", tr("Open this address") }, { "icon", "ui:globe" }, { "group", tr("Web") } };
	const QString command = text.section(' ', 0, 0);
	const bool path = text.startsWith('/') || text.startsWith('~') || text.contains(QRegularExpression("^[A-Za-z]:\\\\"));
	if (path || !QStandardPaths::findExecutable(command).isEmpty())
		m_last << QVariantMap { { "kind", "run" }, { "id", text }, { "text", text }, { "note", path ? tr("Open") : tr("Run this command") },
			{ "icon", "ui:terminal" }, { "group", tr("Run") } };
	if (!address)
		m_last << QVariantMap { { "kind", "web" }, { "id", "https://duckduckgo.com/?q=" + QString::fromUtf8(QUrl::toPercentEncoding(text)) },
			{ "text", tr("Search the web for “%1”").arg(text) }, { "note", "DuckDuckGo" }, { "icon", "ui:search" }, { "group", tr("Web") } };
	if (text.size() < 2)
		m_files.clear();
	else
		m_wait.start();
	emit changed();
}

/* Paths below DIR, one per line, without hidden and generated folders and without shortcuts to
 * programs, which are found as programs */
static void collect(const QString &dir, int depth, QByteArray &out, int &left)
{
	QDirIterator it(dir, QDir::AllEntries | QDir::NoDotAndDotDot | QDir::NoSymLinks);
	QStringList deeper;
	while (it.hasNext() && left > 0) {
		it.next();
		const QFileInfo info = it.fileInfo();
		if (info.fileName().contains('\n') || info.fileName().endsWith(".desktop"))
			continue;
		left--;
		out += info.filePath().toUtf8();
		if (info.isDir()) {
			out += '/';
			if (depth < 9 && info.fileName() != "node_modules" && info.fileName() != "__pycache__")
				deeper << info.filePath();
		}
		out += '\n';
	}
	for (const QString &d : std::as_const(deeper))
		if (left > 0)
			collect(d, depth + 1, out, left);
}

void Finder::searchFiles()
{
	if (m_busy) {
		m_wait.start();
		return;
	}
	m_busy = true;
	const int run = m_run;
	const QString text = m_query.trimmed().toLower();
	const auto index = m_index;
	struct Found
	{
		QSharedPointer<QByteArray> index;
		QVariantList files;
	};
	QtConcurrent::run([text, index]() -> Found {
		auto list = index;
		if (!list) {
			list = QSharedPointer<QByteArray>::create();
			int left = 200000;
			collect(QDir::homePath(), 0, *list, left);
			list->squeeze();
		}
		QList<QPair<int, QString>> hits;
		const char *at = list->constData(), *end = at + list->size();
		while (at < end) {
			const char *stop = static_cast<const char *>(memchr(at, '\n', end - at));
			if (!stop)
				break;
			const char *tail = stop > at && stop[-1] == '/' ? stop - 1 : stop;
			const char *name = tail;
			while (name > at && name[-1] != '/')
				name--;
			const QString n = QString::fromUtf8(name, tail - name).toLower();
			const int pos = n.indexOf(text);
			if (pos >= 0) {
				int score = pos == 0 ? 50 : !n[pos - 1].isLetterOrNumber() ? 35 : 15;
				if (n == text || n.section('.', 0, 0) == text)
					score += 40;
				score -= int(std::count(at, stop, '/')) + std::min<int>(20, n.size() / 5);
				hits << qMakePair(score, QString::fromUtf8(at, stop - at));
			}
			at = stop + 1;
		}
		std::partial_sort(hits.begin(), hits.begin() + std::min<qsizetype>(8, hits.size()), hits.end(),
			[](const auto &a, const auto &b) { return a.first != b.first ? a.first > b.first : a.second < b.second; });
		Found found { list, {} };
		for (const auto &h : hits.mid(0, 8)) {
			QString path = h.second;
			if (path.endsWith('/'))
				path.chop(1);
			const QFileInfo info(path);
			if (!info.exists())
				continue;
			QString folder = info.path();
			if (folder.startsWith(QDir::homePath()))
				folder = "~" + folder.mid(QDir::homePath().size());
			found.files << QVariantMap { { "kind", "file" }, { "id", path }, { "text", info.fileName() }, { "note", folder },
				{ "icon", fileIcon(path) }, { "group", tr("Files") } };
		}
		return found;
	}).then(this, [this, run](const Found &found) {
		m_busy = false;
		m_index = found.index;
		m_forget.start();
		if (run != m_run)
			return;
		m_files = found.files;
		emit changed();
	});
}

QString Finder::fileIcon(const QString &path)
{
	const QFileInfo info(path);
	if (info.isDir()) {
		static const QList<QPair<QStandardPaths::StandardLocation, const char *>> places = {
			{ QStandardPaths::DesktopLocation, "user-desktop" }, { QStandardPaths::DocumentsLocation, "folder-documents" },
			{ QStandardPaths::DownloadLocation, "folder-download" }, { QStandardPaths::MusicLocation, "folder-music" },
			{ QStandardPaths::PicturesLocation, "folder-pictures" }, { QStandardPaths::MoviesLocation, "folder-videos" },
		};
		for (const auto &p : places)
			if (QStandardPaths::writableLocation(p.first) == path && path != QDir::homePath())
				return p.second;
		return path == QDir::homePath() ? "user-home" : "folder";
	}
	static QMimeDatabase types;
	const QMimeType type = types.mimeTypeForFile(info, QMimeDatabase::MatchExtension);
	return type.isDefault() ? types.mimeTypeForFile(info).iconName() : type.iconName();
}

QString Finder::ago(const QDateTime &time)
{
	const qint64 s = time.secsTo(QDateTime::currentDateTime());
	if (s < 60)
		return tr("Just now");
	if (s < 3600)
		return tr("%n minute(s) ago", nullptr, int(s / 60));
	const qint64 days = time.date().daysTo(QDate::currentDate());
	if (days == 0)
		return tr("Today, %1").arg(QLocale().toString(time.time(), QLocale::ShortFormat));
	if (days == 1)
		return tr("Yesterday");
	if (days < 7)
		return QLocale().toString(time.date(), "dddd");
	return QLocale().toString(time.date(), QLocale::ShortFormat);
}

/* --- Recent files ----------------------------------------------------------- */

Recents *Recents::instance()
{
	static Recents *recents = new Recents;
	return recents;
}

Recents *Recents::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

static QString recentsPath()
{
	return QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + "/recently-used.xbel";
}

void Recents::refresh()
{
	const QDateTime changedAt = QFileInfo(recentsPath()).lastModified();
	if (changedAt.isValid() && changedAt == m_read) {
		/* Only the "5 minutes ago" texts are out of date */
		for (QVariant &v : m_files) {
			QVariantMap f = v.toMap();
			f["when"] = Finder::ago(f["time"].toDateTime());
			v = f;
		}
		emit changed();
		return;
	}
	m_read = changedAt;
	QFile file(recentsPath());
	QList<QPair<QDateTime, QString>> found;
	if (file.open(QIODevice::ReadOnly)) {
		QXmlStreamReader xml(&file);
		while (!xml.atEnd()) {
			if (xml.readNext() != QXmlStreamReader::StartElement || xml.name() != u"bookmark")
				continue;
			const auto a = xml.attributes();
			const QUrl url(a.value("href").toString());
			if (!url.isLocalFile())
				continue;
			const QDateTime time = std::max(QDateTime::fromString(a.value("modified").toString(), Qt::ISODate),
				QDateTime::fromString(a.value("visited").toString(), Qt::ISODate));
			found << qMakePair(time, url.toLocalFile());
		}
	}
	std::sort(found.begin(), found.end(), [](const auto &a, const auto &b) { return a.first > b.first; });
	m_files.clear();
	for (const auto &f : std::as_const(found)) {
		const QFileInfo info(f.second);
		if (m_files.size() >= 12)
			break;
		if (!info.isFile() || info.fileName().startsWith('.') || f.second.startsWith("/tmp/"))
			continue;
		m_files << QVariantMap { { "name", info.fileName() }, { "path", f.second }, { "icon", Finder::fileIcon(f.second) },
			{ "when", Finder::ago(f.first.toLocalTime()) }, { "time", f.first.toLocalTime() } };
	}
	emit changed();
}

void Recents::clear()
{
	QFile::remove(recentsPath());
	m_read = {};
	m_files.clear();
	emit changed();
}
