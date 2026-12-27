// SPDX-License-Identifier: GPL-3.0-or-later
#include "shortcuts.h"
#include "prefs.h"
#include "theme.h"

#include <QCoreApplication>
#include <QHash>
#include <QJsonArray>
#include <QQmlEngine>
#include <QRegularExpression>

#define SHELL(name) "<action name=\"ShellAction\" to=\"" name "\"/>"
#define ACTION(name) "<action name=\"" name "\"/>"

const QList<Shortcut> &Shortcuts::defaults()
{
	static const char *const desktop = QT_TR_NOOP("Desktop");
	static const char *const windows = QT_TR_NOOP("Windows");
	static const char *const spaces = QT_TR_NOOP("Virtual desktops");
	static const char *const pictures = QT_TR_NOOP("Screenshots");
	static const char *const access = QT_TR_NOOP("Zoom");
	static const char *const media = QT_TR_NOOP("Sound, light and media");
	static const QList<Shortcut> list = {
		{ "start", desktop, QT_TR_NOOP("Open the Start menu"), "Super_L", SHELL("start"), false, true },
		{ "search", desktop, QT_TR_NOOP("Search"), "W-s", SHELL("search"), false },
		{ "quick", desktop, QT_TR_NOOP("Quick settings"), "W-a", SHELL("quick"), false },
		{ "center", desktop, QT_TR_NOOP("Notifications and calendar"), "W-n", SHELL("center"), false },
		{ "files", desktop, QT_TR_NOOP("Files"), "W-e", SHELL("open:org.maxos.Files"), false },
		{ "settings", desktop, QT_TR_NOOP("Settings"), "W-i", SHELL("settings"), false },
		{ "terminal", desktop, QT_TR_NOOP("Terminal"), "C-A-t", SHELL("open:org.maxos.Terminal"), false },
		{ "taskmanager", desktop, QT_TR_NOOP("Task Manager"), "C-S-Escape", SHELL("open:org.maxos.TaskManager"), false },
		{ "run", desktop, QT_TR_NOOP("Run"), "W-r", SHELL("run"), false },
		{ "clipboard", desktop, QT_TR_NOOP("Clipboard history"), "W-v", SHELL("clipboard"), false },
		{ "emoji", desktop, QT_TR_NOOP("Emoji and symbols"), "W-period", SHELL("emoji"), false },
		{ "project", desktop, QT_TR_NOOP("Displays and projectors"), "W-p", SHELL("project"), false },
		{ "lock", desktop, QT_TR_NOOP("Lock the computer"), "W-l", SHELL("lock"), false },
		{ "desktop", desktop, QT_TR_NOOP("Show the desktop"), "W-d", SHELL("desktop"), false },
		{ "tools", desktop, QT_TR_NOOP("Tools menu"), "W-x", SHELL("tools"), false },
		{ "layout", desktop, QT_TR_NOOP("Next keyboard layout"), "W-space", SHELL("layout"), false },
		{ "power", desktop, QT_TR_NOOP("Power and security screen"), "C-A-Delete", SHELL("power"), false },
		{ "keys", desktop, QT_TR_NOOP("Show all shortcuts"), "W-F1", SHELL("keys"), false },

		{ "next", windows, QT_TR_NOOP("Switch between windows"), "A-Tab", ACTION("NextWindow"), false },
		{ "previous", windows, QT_TR_NOOP("Switch backwards"), "A-S-Tab", ACTION("PreviousWindow"), false },
		{ "close", windows, QT_TR_NOOP("Close window"), "A-F4", ACTION("Close"), false },
		{ "left", windows, QT_TR_NOOP("Snap to the left"), "W-Left", "<action name=\"SnapToEdge\" direction=\"left\" combine=\"yes\"/>", false },
		{ "right", windows, QT_TR_NOOP("Snap to the right"), "W-Right", "<action name=\"SnapToEdge\" direction=\"right\" combine=\"yes\"/>", false },
		{ "up", windows, QT_TR_NOOP("Maximize, or snap to the top"), "W-Up",
			"<action name=\"If\"><query tiled=\"any\" maximized=\"none\"/>"
			"<then><action name=\"SnapToEdge\" direction=\"up\" combine=\"yes\"/></then>"
			"<else><action name=\"Maximize\"/></else></action>", false },
		{ "down", windows, QT_TR_NOOP("Restore, minimize or snap to the bottom"), "W-Down",
			"<action name=\"If\"><query maximized=\"both\"/><then><action name=\"UnMaximize\"/></then>"
			"<else><action name=\"If\"><query tiled=\"any\"/>"
			"<then><action name=\"SnapToEdge\" direction=\"down\" combine=\"yes\"/></then>"
			"<else><action name=\"Iconify\"/></else></action></else></action>", false },
		{ "layouts", windows, QT_TR_NOOP("Snap layouts"), "W-z", SHELL("snap"), false },
		{ "fullscreen", windows, QT_TR_NOOP("Full screen"), "W-S-Return", ACTION("ToggleFullscreen"), false },
		{ "minimize", windows, QT_TR_NOOP("Minimize all windows"), "W-m", SHELL("desktop"), false },
		{ "ontop", windows, QT_TR_NOOP("Always on top"), "W-C-t", ACTION("ToggleAlwaysOnTop"), false },
		{ "menu", windows, QT_TR_NOOP("Window menu"), "A-space", "<action name=\"ShowMenu\" menu=\"client-menu\" atCursor=\"no\"/>", false },
		{ "moveleft", windows, QT_TR_NOOP("Move to the display on the left"), "W-S-Left", "<action name=\"MoveToOutput\" direction=\"left\" wrap=\"yes\"/>", false },
		{ "moveright", windows, QT_TR_NOOP("Move to the display on the right"), "W-S-Right", "<action name=\"MoveToOutput\" direction=\"right\" wrap=\"yes\"/>", false },

		{ "tasks", spaces, QT_TR_NOOP("Task view"), "W-Tab", SHELL("tasks"), false },
		{ "deskleft", spaces, QT_TR_NOOP("Previous desktop"), "W-C-Left", "<action name=\"GoToDesktop\" to=\"left\" wrap=\"no\"/>", false },
		{ "deskright", spaces, QT_TR_NOOP("Next desktop"), "W-C-Right", "<action name=\"GoToDesktop\" to=\"right\" wrap=\"no\"/>", false },
		{ "senddeskleft", spaces, QT_TR_NOOP("Window to previous desktop"), "W-C-S-Left", "<action name=\"SendToDesktop\" to=\"left\" follow=\"yes\" wrap=\"no\"/>", false },
		{ "senddeskright", spaces, QT_TR_NOOP("Window to next desktop"), "W-C-S-Right", "<action name=\"SendToDesktop\" to=\"right\" follow=\"yes\" wrap=\"no\"/>", false },
		{ "newdesk", spaces, QT_TR_NOOP("New desktop"), "W-C-d", SHELL("newdesktop"), false },
		{ "closedesk", spaces, QT_TR_NOOP("Remove desktop"), "W-C-F4", SHELL("closedesktop"), false },

		{ "shotarea", pictures, QT_TR_NOOP("Choose what to capture"), "W-S-s", SHELL("screenshot:area"), false },
		{ "shotprint", pictures, QT_TR_NOOP("Choose what to capture (Print key)"), "Print", SHELL("screenshot:area"), false },
		{ "shotscreen", pictures, QT_TR_NOOP("Save the whole screen as a picture"), "W-Print", SHELL("screenshot:screen"), false },
		{ "shotwindow", pictures, QT_TR_NOOP("Save the current window as a picture"), "A-Print", SHELL("screenshot:window"), false },

		{ "zoomin", access, QT_TR_NOOP("Zoom in"), "W-equal", ACTION("ZoomIn"), false },
		{ "zoomout", access, QT_TR_NOOP("Zoom out"), "W-minus", ACTION("ZoomOut"), false },
		{ "zoomoff", access, QT_TR_NOOP("Turn the magnifier on or off"), "W-Escape", ACTION("ToggleMagnify"), false },

		{ "volup", media, QT_TR_NOOP("Louder"), "XF86AudioRaiseVolume", SHELL("volume:up"), true },
		{ "voldown", media, QT_TR_NOOP("Quieter"), "XF86AudioLowerVolume", SHELL("volume:down"), true },
		{ "mute", media, QT_TR_NOOP("Sound on or off"), "XF86AudioMute", SHELL("volume:mute"), true },
		{ "mic", media, QT_TR_NOOP("Microphone on or off"), "XF86AudioMicMute", SHELL("volume:mic"), true },
		{ "lightup", media, QT_TR_NOOP("Brighter"), "XF86MonBrightnessUp", SHELL("brightness:up"), true },
		{ "lightdown", media, QT_TR_NOOP("Darker"), "XF86MonBrightnessDown", SHELL("brightness:down"), true },
		{ "play", media, QT_TR_NOOP("Play or pause"), "XF86AudioPlay", SHELL("media:toggle"), true },
		{ "pause", media, QT_TR_NOOP("Pause"), "XF86AudioPause", SHELL("media:toggle"), true },
		{ "nexttrack", media, QT_TR_NOOP("Next track"), "XF86AudioNext", SHELL("media:next"), true },
		{ "prevtrack", media, QT_TR_NOOP("Previous track"), "XF86AudioPrev", SHELL("media:previous"), true },
		{ "calculator", media, QT_TR_NOOP("Calculator key"), "XF86Calculator", SHELL("open:org.maxos.Calculator"), true },
		{ "homepage", media, QT_TR_NOOP("Browser key"), "XF86HomePage", SHELL("web"), true },
		{ "explorer", media, QT_TR_NOOP("Files key"), "XF86Explorer", SHELL("open:org.maxos.Files"), true },
		{ "display", media, QT_TR_NOOP("Display key"), "XF86Display", SHELL("project"), true },
		{ "powerkey", media, QT_TR_NOOP("Power button"), "XF86PowerOff", SHELL("powerkey"), true },
		{ "sleepkey", media, QT_TR_NOOP("Sleep key"), "XF86Sleep", SHELL("sleep"), true },
	};
	return list;
}

Shortcuts *Shortcuts::instance()
{
	static Shortcuts *shortcuts = new Shortcuts(QCoreApplication::instance());
	return shortcuts;
}

Shortcuts *Shortcuts::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Shortcuts::Shortcuts(QObject *parent) : QObject(parent)
{
	connect(Theme::instance(), &Theme::changed, this, &Shortcuts::changed);
	connect(Prefs::instance(), &Prefs::changed, this, &Shortcuts::changed);
}

bool Shortcuts::on() const
{
	return Prefs::instance()->get("keyboard.shortcuts", true).toBool();
}

bool Shortcuts::works(const Shortcut &s) const
{
	/* What always stays: special keys, and the way out of a program that hangs and fills the screen */
	return on() || s.fixed || QByteArray(s.id) == "power";
}

QString Shortcuts::keys(const QString &id) const
{
	const QJsonValue own = Theme::instance()->document()["shortcuts"].toObject().value(id);
	if (own.isString())
		return own.toString();
	for (const Shortcut &s : defaults())
		if (id == QLatin1String(s.id))
			return QString::fromLatin1(s.keys);
	return {};
}

QVariantList Shortcuts::list() const
{
	QVariantList out;
	const QJsonObject own = Theme::instance()->document()["shortcuts"].toObject();
	for (const Shortcut &s : defaults()) {
		const QString k = keys(QString::fromLatin1(s.id));
		out << QVariantMap {
			{ "id", s.id }, { "group", tr(s.group) }, { "title", tr(s.title) }, { "keys", k }, { "shown", shown(k) },
			{ "changed", own.contains(QLatin1String(s.id)) }, { "fixed", s.fixed }, { "works", works(s) }, { "custom", false },
		};
	}
	int n = 0;
	for (const QJsonValue &v : Theme::instance()->document()["ownShortcuts"].toArray()) {
		const QJsonObject o = v.toObject();
		out << QVariantMap {
			{ "id", QString("own%1").arg(n) }, { "index", n }, { "group", tr("Your own") }, { "title", o["name"].toString() },
			{ "keys", o["keys"].toString() }, { "shown", shown(o["keys"].toString()) }, { "changed", false }, { "fixed", false }, { "works", on() },
			{ "custom", true }, { "command", o["command"].toString() },
		};
		n++;
	}
	return out;
}

QString Shortcuts::shownFor(const QString &id) const
{
	for (const Shortcut &s : defaults())
		if (id == QLatin1String(s.id) && works(s))
			return shown(keys(id));
	return {};
}

QString Shortcuts::shown(const QString &keys) const
{
	static const QHash<QString, QString> names {
		{ "W", tr("Win") }, { "C", tr("Ctrl") }, { "A", tr("Alt") }, { "S", tr("Shift") }, { "Super_L", tr("Win") },
		{ "period", "." }, { "comma", "," }, { "equal", "+" }, { "plus", "+" }, { "minus", "-" }, { "slash", "/" }, { "backslash", "\\" },
		{ "semicolon", ";" }, { "apostrophe", "'" }, { "grave", "`" }, { "bracketleft", "[" }, { "bracketright", "]" },
		{ "space", tr("Space") }, { "Return", tr("Enter") }, { "Escape", tr("Esc") }, { "Delete", tr("Del") }, { "BackSpace", tr("Backspace") },
		{ "Prior", tr("Page Up") }, { "Next", tr("Page Down") }, { "Print", tr("Print") }, { "Left", "←" }, { "Right", "→" }, { "Up", "↑" }, { "Down", "↓" },
	};
	QStringList parts;
	const QStringList given = keys.split('-', Qt::SkipEmptyParts);
	for (int i = 0; i < given.size(); i++) {
		const QString &k = given[i];
		if (i < given.size() - 1 || names.contains(k))
			parts << names.value(k, k);
		else if (k.startsWith("XF86"))
			parts << QString(k.mid(4)).replace(QRegularExpression("(?<=[a-z])(?=[A-Z])"), " ");
		else
			parts << (k.size() == 1 ? k.toUpper() : k);
	}
	return parts.join(" + ");
}

QString Shortcuts::fromKey(int key, int modifiers, const QString &) const
{
	static const QHash<int, QString> names {
		{ Qt::Key_Left, "Left" }, { Qt::Key_Right, "Right" }, { Qt::Key_Up, "Up" }, { Qt::Key_Down, "Down" }, { Qt::Key_Home, "Home" },
		{ Qt::Key_End, "End" }, { Qt::Key_PageUp, "Prior" }, { Qt::Key_PageDown, "Next" }, { Qt::Key_Insert, "Insert" },
		{ Qt::Key_Delete, "Delete" }, { Qt::Key_Backspace, "BackSpace" }, { Qt::Key_Tab, "Tab" }, { Qt::Key_Backtab, "Tab" },
		{ Qt::Key_Return, "Return" }, { Qt::Key_Enter, "KP_Enter" }, { Qt::Key_Escape, "Escape" }, { Qt::Key_Space, "space" },
		{ Qt::Key_Print, "Print" }, { Qt::Key_Period, "period" }, { Qt::Key_Comma, "comma" }, { Qt::Key_Slash, "slash" },
		{ Qt::Key_Backslash, "backslash" }, { Qt::Key_Semicolon, "semicolon" }, { Qt::Key_Apostrophe, "apostrophe" },
		{ Qt::Key_QuoteLeft, "grave" }, { Qt::Key_BracketLeft, "bracketleft" }, { Qt::Key_BracketRight, "bracketright" },
		{ Qt::Key_Minus, "minus" }, { Qt::Key_Equal, "equal" }, { Qt::Key_Plus, "plus" }, { Qt::Key_Pause, "Pause" }, { Qt::Key_Menu, "Menu" },
	};
	QString name;
	if ((key >= Qt::Key_A && key <= Qt::Key_Z) || (key >= Qt::Key_0 && key <= Qt::Key_9))
		name = QChar(key).toLower();
	else if (key >= Qt::Key_F1 && key <= Qt::Key_F24)
		name = QString("F%1").arg(key - Qt::Key_F1 + 1);
	else
		name = names.value(key);
	if (name.isEmpty())
		return {};
	QString out;
	if (modifiers & Qt::MetaModifier)
		out += "W-";
	if (modifiers & Qt::ControlModifier)
		out += "C-";
	if (modifiers & Qt::AltModifier)
		out += "A-";
	if (modifiers & Qt::ShiftModifier)
		out += "S-";
	/* A plain letter would make typing impossible */
	const bool alone = out.isEmpty() || out == "S-";
	if (alone && !name.startsWith('F') && name != "Print" && name != "Pause")
		return {};
	return out + name;
}

static QString sorted(const QString &keys)
{
	QStringList parts = keys.split('-');
	const QString key = parts.takeLast();
	parts.sort();
	return parts.join('-') + "-" + key.toLower();
}

QString Shortcuts::usedBy(const QString &keys, const QString &except) const
{
	for (const QVariant &v : list()) {
		const QVariantMap s = v.toMap();
		if (s["id"].toString() != except && !keys.isEmpty() && sorted(s["keys"].toString()) == sorted(keys))
			return s["title"].toString();
	}
	return {};
}

void Shortcuts::set(const QString &id, const QString &keys)
{
	if (id.startsWith("own")) {
		QJsonArray own = Theme::instance()->document()["ownShortcuts"].toArray();
		const int n = id.mid(3).toInt();
		if (n < own.size()) {
			QJsonObject o = own[n].toObject();
			o["keys"] = keys;
			own[n] = o;
			Theme::instance()->set("ownShortcuts", own.toVariantList());
		}
		return;
	}
	QJsonObject all = Theme::instance()->document()["shortcuts"].toObject();
	/* Keys only do one thing: whoever had them before lets go */
	if (!keys.isEmpty())
		for (const Shortcut &s : defaults())
			if (id != QLatin1String(s.id) && !s.fixed && sorted(this->keys(QString::fromLatin1(s.id))) == sorted(keys))
				all[QLatin1String(s.id)] = "";
	all[id] = keys;
	Theme::instance()->set("shortcuts", all.toVariantMap());
}

void Shortcuts::reset(const QString &id)
{
	QJsonObject all = Theme::instance()->document()["shortcuts"].toObject();
	all.remove(id);
	Theme::instance()->set("shortcuts", all.toVariantMap());
}

void Shortcuts::resetAll()
{
	Theme::instance()->set("shortcuts", QVariantMap());
	Theme::instance()->set("ownShortcuts", QVariantList());
}

void Shortcuts::addCustom(const QString &name, const QString &command, const QString &keys)
{
	QJsonArray own = Theme::instance()->document()["ownShortcuts"].toArray();
	own << QJsonObject { { "name", name }, { "command", command }, { "keys", keys } };
	Theme::instance()->set("ownShortcuts", own.toVariantList());
}

void Shortcuts::removeCustom(int index)
{
	QJsonArray own = Theme::instance()->document()["ownShortcuts"].toArray();
	if (index >= 0 && index < own.size())
		own.removeAt(index);
	Theme::instance()->set("ownShortcuts", own.toVariantList());
}
