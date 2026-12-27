// SPDX-License-Identifier: GPL-3.0-or-later
#include "theme.h"
#include "prefs.h"

#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QImage>
#include <QImageReader>
#include <QBuffer>
#include <QJsonArray>
#include <QJsonDocument>
#ifndef THEME_WITHOUT_QML // the style for other Qt programs has no use for it
#include <QQmlEngine>
#endif
#include <QSaveFile>
#include <QStandardPaths>
#include <QRegularExpression>
#include <QLocale>
#include <algorithm>
#include <cmath>
#include <sys/sysinfo.h>

static QJsonObject readJson(const QString &path)
{
	QFile file(path);
	if (!file.open(QIODevice::ReadOnly))
		return {};
	return QJsonDocument::fromJson(file.readAll()).object();
}

static bool writeJson(const QString &path, const QJsonObject &object)
{
	QDir().mkpath(QFileInfo(path).path());
	QSaveFile file(path);
	return file.open(QIODevice::WriteOnly)
		&& file.write(QJsonDocument(object).toJson()) >= 0 && file.commit();
}

static QJsonObject merge(QJsonObject base, const QJsonObject &over)
{
	for (auto it = over.begin(); it != over.end(); ++it) {
		if (it->isObject() && base.value(it.key()).isObject())
			base[it.key()] = merge(base.value(it.key()).toObject(), it->toObject());
		else
			base[it.key()] = it.value();
	}
	return base;
}

QString Theme::configDir()
{
	return QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation) + "/maxos";
}

QString Theme::dataDir()
{
	const QByteArray dir = qgetenv("MAXOS_DATA_DIR");
	return dir.isEmpty() ? QStringLiteral("/usr/share/maxos") : QString::fromLocal8Bit(dir);
}

QJsonObject Theme::defaults()
{
	static const QJsonObject builtin = QJsonDocument::fromJson(R"json({
		"format": 1,
		"name": "MaxOS Dark",
		"mode": "dark",
		"colors": { "accent": "#7aa2ff", "accent2": "#b48cff", "base": "", "text": "" },
		"glass": { "blur": "auto", "opacity": 0.58, "strength": 100, "saturation": 1.4, "noise": 0.015 },
		"corners": 12,
		"shadow": { "size": 40, "opacity": 0.5 },
		"fonts": { "ui": "Inter", "size": 13, "mono": "JetBrains Mono", "monoSize": 13 },
		"icons": "MaxOS",
		"cursor": { "name": "MaxOS", "size": 24 },
		"sounds": "MaxOS",
		"wallpaper": { "file": "aurora", "mode": "fill" },
		"taskbar": { "position": "bottom", "size": 52, "align": "center", "floating": true, "labels": false,
			"autohide": false, "seconds": false },
		"start": { "layout": "grid", "columns": 6, "recent": true },
		"titlebar": { "buttons": "right", "align": "left", "height": 34 },
		"animations": { "enabled": true, "speed": 1.0 },
		"shortcuts": {}
	})json").object();
	return builtin;
}

Theme *Theme::instance()
{
	static Theme *theme = new Theme(QCoreApplication::instance());
	return theme;
}

#ifndef THEME_WITHOUT_QML
Theme *Theme::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}
#endif

Theme::Theme(QObject *parent) : QObject(parent)
{
	m_reload.setSingleShot(true);
	m_reload.setInterval(40);
	connect(&m_reload, &QTimer::timeout, this, [this] {
		reload();
		watch();
	});
	reload();
	/* The Qt plugins of MaxOS get here before the program has an event loop, and a watcher
	   made that early never notices anything */
	QMetaObject::invokeMethod(this, &Theme::watch, Qt::QueuedConnection);
}

void Theme::watch()
{
	if (!m_watcher) {
		m_watcher = new QFileSystemWatcher(this);
		connect(m_watcher, &QFileSystemWatcher::directoryChanged, &m_reload, qOverload<>(&QTimer::start));
		connect(m_watcher, &QFileSystemWatcher::fileChanged, &m_reload, qOverload<>(&QTimer::start));
	}
	/* Files are replaced when they change, so the folder is watched as well */
	QDir().mkpath(configDir());
	for (const QString &path : { configDir(), configDir() + "/theme.json", configDir() + "/settings.json" }) {
		if (QFileInfo::exists(path) && !m_watcher->files().contains(path) && !m_watcher->directories().contains(path))
			m_watcher->addPath(path);
	}
}

void Theme::reload()
{
	QJsonObject user = readJson(configDir() + "/theme.json");
	if (user.isEmpty())
		user = readJson(dataDir() + "/themes/default.maxtheme");
	QJsonObject document = merge(defaults(), user);
	const QString previousProfile = m_profile;
	QString profile = profileSetting();
	if (profile == "auto" || profile.isEmpty())
		profile = detectProfile();
	if (document == m_document && profile == previousProfile)
		return;
	m_document = document;
	m_profile = profile;
	derive();
	emit changed();
}

QString Theme::profileSetting() const
{
	/* The boot menu's safe graphics entry forces Lite mode */
	const QByteArray forced = qgetenv("MAXOS_PROFILE");
	if (!forced.isEmpty())
		return QString::fromLatin1(forced);
	return readJson(configDir() + "/settings.json").value("profile").toString("auto");
}

/*
 * maxos-hardware writes what it found out about the graphics card and memory at
 * every start. Without that file, decide by memory alone.
 */
QString Theme::detectProfile()
{
	QFile file("/run/maxos/profile");
	if (file.open(QIODevice::ReadOnly)) {
		const QString found = QString::fromLatin1(file.readAll()).trimmed();
		if (found == "lite" || found == "balanced" || found == "full")
			return found;
	}
	struct sysinfo info;
	const bool small = sysinfo(&info) == 0 && quint64(info.totalram) * info.mem_unit < 3500ull << 20;
	return small ? "lite" : "balanced";
}

void Theme::setProfile(const QString &profile)
{
	const QString path = configDir() + "/settings.json";
	QJsonObject settings = readJson(path);
	settings["profile"] = profile;
	writeJson(path, settings);
	reload();
}

static QColor blend(const QColor &a, const QColor &b, qreal t)
{
	return QColor::fromRgbF(a.redF() + (b.redF() - a.redF()) * t, a.greenF() + (b.greenF() - a.greenF()) * t,
		a.blueF() + (b.blueF() - a.blueF()) * t);
}

static qreal luminance(const QColor &c)
{
	auto linear = [](qreal v) { return v <= 0.03928 ? v / 12.92 : std::pow((v + 0.055) / 1.055, 2.4); };
	return 0.2126 * linear(c.redF()) + 0.7152 * linear(c.greenF()) + 0.0722 * linear(c.blueF());
}

static qreal contrast(const QColor &a, const QColor &b)
{
	const qreal la = luminance(a) + 0.05, lb = luminance(b) + 0.05;
	return la > lb ? la / lb : lb / la;
}

/* The small window manager of the Lite profile can't blur. After a change of the profile it stays until
 * the next sign-in, and nobody could read anything on glass without blur. */
static bool canBlur()
{
	static const bool can = [] {
		QFile name("/proc/" + qEnvironmentVariable("LABWC_PID") + "/comm");
		return !name.open(QIODevice::ReadOnly) || name.readAll().trimmed() != "maxwm-lite";
	}();
	return can;
}

void Theme::derive()
{
	const QJsonObject d = m_document;
	const QJsonObject colors = d["colors"].toObject(), glass = d["glass"].toObject();
	const QJsonObject fonts = d["fonts"].toObject(), bar = d["taskbar"].toObject();
	const QJsonObject start = d["start"].toObject(), animations = d["animations"].toObject();

	m_dark = d["mode"].toString() != "light";
	const bool glassy = m_profile != "lite" && glass["blur"].toString() != "off";
	m_effects = glassy && canBlur();
	m_waits = glassy && !m_effects;

	auto color = [&](const char *name, const QColor &fallback) {
		const QColor c(colors[QLatin1String(name)].toString());
		return c.isValid() ? c : fallback;
	};
	m_accent = color("accent", "#7aa2ff");
	m_accent2 = color("accent2", "#b48cff");
	m_solid = color("base", m_dark ? QColor("#12141c") : QColor("#f3f5fa"));
	m_text = color("text", m_dark ? QColor("#f2f4fb") : QColor("#161923"));
	m_onAccent = contrast(m_accent, "#0c0f18") > contrast(m_accent, "#ffffff") ? QColor("#0c0f18") : QColor("#ffffff");
	/* An accent that is too close to the background would be invisible as text */
	for (int i = 0; i < 12 && contrast(m_accent, m_solid) < 3.6; i++)
		m_accent = blend(m_accent, m_text, 0.12);

	/*
	 * Text has to stay readable over any wallpaper. Find the thinnest tint that
	 * keeps a contrast of 4.5:1 over the worst case behind the glass: white under
	 * dark glass or black under light glass, softened by the blur's brightness.
	 */
	const QColor worst = m_dark ? QColor("#dcdcdc") : QColor("#282828");
	qreal opacity = std::clamp(glass["opacity"].toDouble(0.58), 0.0, 1.0);
	while (opacity < 1 && contrast(m_text, blend(worst, m_solid, opacity)) < 4.5)
		opacity += 0.01;
	if (!m_effects)
		opacity = 1;
	auto tint = [](QColor c, qreal a) { c.setAlphaF(std::min(a, 1.0)); return c; };
	m_glass = tint(m_solid, opacity);
	m_glassMenu = tint(m_solid, m_effects ? std::min(opacity + 0.12, 0.96) : 1);
	m_window = tint(m_solid, m_effects ? std::min(opacity + 0.16, 0.96) : 1);

	const QColor over = m_dark ? QColor(Qt::white) : QColor(Qt::black);
	m_textDim = tint(m_text, m_dark ? 0.70 : 0.68);
	m_textFaint = tint(m_text, 0.42);
	m_card = tint(over, m_dark ? 0.055 : 0.045);
	m_cardHover = tint(over, m_dark ? 0.10 : 0.08);
	m_cardPressed = tint(over, m_dark ? 0.035 : 0.12);
	m_line = tint(over, m_dark ? 0.10 : 0.10);
	m_shine = tint(Qt::white, m_dark ? 0.16 : 0.7);
	m_field = m_dark ? tint(Qt::black, 0.26) : tint(Qt::white, 0.75);
	m_danger = m_dark ? QColor("#ff6b7a") : QColor("#d1293d");
	m_good = m_dark ? QColor("#5ddba0") : QColor("#12805c");
	m_warn = m_dark ? QColor("#ffc36b") : QColor("#9a6200");

	m_radius = std::clamp(d["corners"].toInt(12), 0, 28);
	m_radiusM = qRound(m_radius * 0.72);
	m_radiusS = qRound(m_radius * 0.5);
	m_shadow = m_effects ? std::clamp(d["shadow"].toObject()["size"].toInt(40), 0, 100) : 0;
	m_blur = m_effects ? std::clamp(glass["strength"].toInt(100), 0, 100) : 0;

	m_font = fonts["ui"].toString("Inter");
	m_monoFont = fonts["mono"].toString("JetBrains Mono");
	m_fontSize = std::clamp(fonts["size"].toInt(13), 9, 28);
	m_monoSize = std::clamp(fonts["monoSize"].toInt(13), 8, 40);
	m_animations = m_profile != "lite" && animations["enabled"].toBool(true);
	m_speed = std::clamp(animations["speed"].toDouble(1), 0.1, 10.0);
	m_iconTheme = d["icons"].toString("MaxOS");
	if (m_iconTheme == "MaxOS" && !m_dark)
		m_iconTheme = "MaxOS-Light"; // dark symbols for light windows
	m_cursorTheme = d["cursor"].toObject()["name"].toString("MaxOS");
	m_cursorSize = std::clamp(d["cursor"].toObject()["size"].toInt(24), 16, 128);
	m_soundTheme = d["sounds"].toString();
	m_wallpaper = d["wallpaper"].toObject()["file"].toString();
	m_wallpaperMode = d["wallpaper"].toObject()["mode"].toString("fill");

	m_barPosition = bar["position"].toString("bottom");
	m_barSize = std::clamp(bar["size"].toInt(52), 32, 96);
	m_barAlign = bar["align"].toString("center");
	m_barFloating = bar["floating"].toBool(true);
	m_barLabels = bar["labels"].toBool(false);
	m_barAutoHide = bar["autohide"].toBool(false);
	m_barSeconds = bar["seconds"].toBool(false);
	/* Like the language does it, until the person picks one */
	static const bool usual = !QLocale::system().timeFormat(QLocale::ShortFormat).remove(QRegularExpression("'[^']*'")).contains('a', Qt::CaseInsensitive);
	m_clock24 = bar["clock24"].toBool(usual);
	m_startLayout = start["layout"].toString("grid");
	m_startColumns = std::clamp(start["columns"].toInt(6), 3, 10);
	m_startRecent = start["recent"].toBool(true);
}

int Theme::ms(int duration) const
{
	return m_animations ? qRound(duration / m_speed) : 0;
}

QColor Theme::alpha(const QColor &color, qreal opacity) const
{
	QColor c = color;
	c.setAlphaF(std::clamp(opacity, 0.0, 1.0));
	return c;
}

QVariant Theme::value(const QString &path) const
{
	QJsonValue v = m_document;
	for (const QString &key : path.split('.'))
		v = v.toObject().value(key);
	return v.toVariant();
}

static QJsonValue withValue(const QJsonValue &object, const QStringList &path, const QJsonValue &value)
{
	if (path.isEmpty())
		return value;
	QJsonObject o = object.toObject();
	o[path.first()] = withValue(o.value(path.first()), path.mid(1), value);
	return o;
}

void Theme::set(const QString &path, const QVariant &value)
{
	QVariant v = value;
	if (v.typeId() == QMetaType::QColor)
		v = v.value<QColor>().name();
#ifdef THEME_WITHOUT_QML
	const QJsonValue json = QJsonValue::fromVariant(v);
#else
	const QJsonValue json = Prefs::json(v);
#endif
	write(withValue(m_document, path.split('.'), json).toObject());
}

void Theme::write(const QJsonObject &document)
{
	writeJson(configDir() + "/theme.json", document);
	reload();
}

QVariantList Theme::available() const
{
	QVariantList list;
	const QString own = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + "/maxos/themes";
	for (const QString &dir : { dataDir() + "/themes", own }) {
		for (const QFileInfo &info : QDir(dir).entryInfoList({ "*.maxtheme" }, QDir::Files, QDir::Name)) {
			if (info.fileName() == "default.maxtheme")
				continue;
			const QJsonObject t = merge(defaults(), readJson(info.filePath()));
			const QJsonObject colors = t["colors"].toObject();
			list << QVariantMap {
				{ "name", t["name"].toString(info.completeBaseName()) },
				{ "path", info.filePath() },
				{ "builtin", dir != own },
				{ "dark", t["mode"].toString() != "light" },
				{ "accent", colors["accent"].toString() },
				{ "accent2", colors["accent2"].toString() },
				{ "base", colors["base"].toString() },
				{ "corners", t["corners"].toInt() },
				{ "wallpaper", t["wallpaper"].toObject()["file"].toString() },
				{ "current", t["name"] == m_document["name"] },
			};
		}
	}
	/* The standard looks first, the one for special needs last */
	auto rank = [](const QVariant &v) {
		const QString name = v.toMap()["name"].toString();
		return !v.toMap()["builtin"].toBool() ? 0 : name.startsWith("MaxOS") ? 1 : name == "High contrast" ? 3 : 2;
	};
	std::stable_sort(list.begin(), list.end(), [&rank](const QVariant &a, const QVariant &b) { return rank(a) < rank(b); });
	return list;
}

/* Themes come from other people. Their texts end up in the settings of the window manager and of
 * many programs, so none of them may end a line or a text there and begin something new. */
static bool harmless(const QJsonValue &value)
{
	const QString text = value.toString();
	if (std::any_of(text.begin(), text.end(), [](QChar c) { return c.unicode() < 32 || QStringView(u"\"<>\\").contains(c); }))
		return false;
	const QJsonArray list = value.toArray();
	const QJsonObject parts = value.toObject();
	if (!std::all_of(list.begin(), list.end(), [](const QJsonValue &v) { return harmless(v); }))
		return false;
	for (auto it = parts.begin(); it != parts.end(); ++it)
		if (!harmless(it.key()) || !harmless(it.value()))
			return false;
	return true;
}

static QJsonObject readTheme(const QString &path)
{
	const QJsonObject t = readJson(path);
	QJsonObject checked = t;
	checked.remove("ownShortcuts"); // commands may have such characters, but nobody gets them without being asked
	return t["format"].toInt() >= 1 && harmless(checked) ? t : QJsonObject();
}

QVariantMap Theme::inside(const QString &path) const
{
	const QJsonObject t = readTheme(path);
	if (t.isEmpty())
		return {};
	QVariantList commands;
	for (const QJsonValue &v : t["ownShortcuts"].toArray())
		commands << v.toObject().toVariantMap();
	return { { "name", t["name"].toString(QFileInfo(path).completeBaseName()) }, { "commands", commands } };
}

bool Theme::apply(const QString &path, bool commands)
{
	QJsonObject t = readTheme(path);
	if (t.isEmpty())
		return false;

	/* Unpack the picture that came with a shared theme */
	QJsonObject wallpaper = t["wallpaper"].toObject();
	const QByteArray data = QByteArray::fromBase64(wallpaper.take("data").toString().toLatin1());
	if (!data.isEmpty()) {
		QBuffer buffer;
		buffer.setData(data);
		QImageReader reader(&buffer);
		if (!reader.canRead())
			return false;
		const QString dir = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + "/maxos/wallpapers";
		QDir().mkpath(dir);
		const QString file = dir + "/" + QString::fromLatin1(QCryptographicHash::hash(data, QCryptographicHash::Sha1).toHex().left(12))
			+ "." + QString::fromLatin1(reader.format());
		QSaveFile out(file);
		if (!out.open(QIODevice::WriteOnly) || out.write(data) < 0 || !out.commit())
			return false;
		wallpaper["file"] = file;
		t["wallpaper"] = wallpaper;
	}
	/* Shortcuts are only replaced if the theme brings its own */
	if (t["shortcuts"].toObject().isEmpty())
		t["shortcuts"] = m_document["shortcuts"];
	/* Those that start programs stay as they are. The ones in the file only come along if wanted. */
	QJsonArray own = commands ? t["ownShortcuts"].toArray() : QJsonArray();
	const QJsonArray taken = own;
	for (const QJsonValue &mine : m_document["ownShortcuts"].toArray())
		if (std::none_of(taken.begin(), taken.end(), [&mine](const QJsonValue &v) { return v["keys"] == mine["keys"]; }))
			own << mine;
	t["ownShortcuts"] = own;
	write(merge(defaults(), t));
	return true;
}

bool Theme::save(const QString &path, const QString &name) const
{
	QJsonObject t = m_document;
	t["name"] = name;
	QJsonObject wallpaper = t["wallpaper"].toObject();
	const QString file = wallpaper["file"].toString();
	/* Pictures that come with MaxOS are on every computer already */
	if (!file.isEmpty() && !file.startsWith(dataDir() + "/")) {
		QFile picture(file);
		if (picture.open(QIODevice::ReadOnly))
			wallpaper["data"] = QString::fromLatin1(picture.readAll().toBase64());
		wallpaper["file"] = QFileInfo(file).fileName().remove(QRegularExpression("[\\x00-\\x1f\"<>\\\\]"));
		t["wallpaper"] = wallpaper;
	}
	return writeJson(path, t);
}
