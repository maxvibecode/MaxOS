// SPDX-License-Identifier: GPL-3.0-or-later
#include "apply.h"
#include "prefs.h"
#include "shortcuts.h"
#include "theme.h"

#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QProcess>
#include <QSaveFile>
#include <QSettings>
#include <QStandardPaths>
#include <algorithm>
#include <csignal>

using Files = QList<QPair<QString, QByteArray>>;

static QString rgba(const QColor &c)
{
	return QString("#%1%2%3%4").arg(c.red(), 2, 16, QChar('0')).arg(c.green(), 2, 16, QChar('0'))
		.arg(c.blue(), 2, 16, QChar('0')).arg(c.alpha(), 2, 16, QChar('0'));
}

static QString rgb(const QColor &c)
{
	return c.name(QColor::HexRgb);
}

/* What a translucent color looks like on an opaque one */
static QColor over(const QColor &top, const QColor &base)
{
	const qreal a = top.alphaF();
	return QColor::fromRgbF(top.redF() * a + base.redF() * (1 - a), top.greenF() * a + base.greenF() * (1 - a),
		top.blueF() * a + base.blueF() * (1 - a));
}

static QString yes(bool on)
{
	return on ? QStringLiteral("yes") : QStringLiteral("no");
}

static bool writeFile(const QString &path, const QByteArray &data)
{
	QFile old(path);
	if (old.open(QIODevice::ReadOnly) && old.readAll() == data)
		return false;
	old.close();
	QDir().mkpath(QFileInfo(path).path());
	QSaveFile file(path);
	return file.open(QIODevice::WriteOnly) && file.write(data) == data.size() && file.commit();
}

/* --- Window manager --------------------------------------------------------- */

static QString font(const char *place, const QString &name, int pixels, const char *weight)
{
	/* The window manager wants points at 96 dpi */
	return QString("    <font place=\"%1\"><name>%2</name><size>%3</size><weight>%4</weight></font>\n")
		.arg(QLatin1String(place), name.toHtmlEscaped()).arg(qRound(pixels * 0.75)).arg(QLatin1String(weight));
}

static QString device(const QString &category, const QVariantMap &s, bool touchpad)
{
	QString x = QString("    <device category=\"%1\">\n").arg(category);
	auto put = [&](const char *tag, const QString &value) {
		x += QString("      <%1>%2</%1>\n").arg(QLatin1String(tag), value);
	};
	put("pointerSpeed", QString::number(std::clamp(s.value("speed", 0.0).toDouble(), -1.0, 1.0), 'f', 2));
	put("accelProfile", s.value("acceleration", true).toBool() ? "adaptive" : "flat");
	put("naturalScroll", yes(s.value("natural", touchpad).toBool()));
	put("leftHanded", yes(s.value("leftHanded", false).toBool()));
	put("scrollFactor", QString::number(std::clamp(s.value("scroll", 1.0).toDouble(), 0.1, 10.0), 'f', 2));
	if (touchpad) {
		put("tap", yes(s.value("tap", true).toBool()));
		put("tapAndDrag", yes(s.value("tapDrag", true).toBool()));
		put("disableWhileTyping", yes(s.value("offWhileTyping", true).toBool()));
		put("clickMethod", s.value("rightClick", "clickfinger").toString() == "corner" ? "buttonAreas" : "clickfinger");
		put("scrollMethod", s.value("edgeScroll", false).toBool() ? "edge" : "twofinger");
		put("sendEventsMode", s.value("on", true).toBool() ? (s.value("offWithMouse", false).toBool() ? "disabledOnExternalMouse" : "yes") : "no");
	} else {
		put("middleEmulation", yes(s.value("middle", false).toBool()));
	}
	return x + "    </device>\n";
}

static QByteArray windowManagerConfig(const Theme *t, const Prefs *p)
{
	const QJsonObject d = t->document();
	const QJsonObject glass = d["glass"].toObject(), titlebar = d["titlebar"].toObject(), shadow = d["shadow"].toObject();
	const bool left = titlebar["buttons"].toString() == "left";
	QString blur = "off";
	if (t->effects() || t->waits())
		blur = glass["blur"].toString() == "full" || (glass["blur"].toString() == "auto" && t->profile() == "full") ? "full" : "wallpaper";
	const qreal strength = t->blur() / 100.;

	QString x = "<?xml version=\"1.0\"?>\n<!-- Written by the MaxOS desktop. Change things in Settings; edits here are lost. -->\n<labwc_config>\n";
	x += "  <core><gap>0</gap><xwaylandPersistence>no</xwaylandPersistence><allowTearing>"
		+ yes(p->get("display.tearing", false).toBool()) + "</allowTearing><adaptiveSync>"
		+ (p->get("display.adaptiveSync", true).toBool() ? "fullscreen" : "no") + "</adaptiveSync>"
		"<primarySelection>" + yes(p->get("mouse.middlePaste", true).toBool()) + "</primarySelection></core>\n";
	x += "  <placement><policy>" + p->get("windows.placement", "cascade").toString().toHtmlEscaped() + "</policy></placement>\n";
	x += "  <theme>\n    <name>MaxOS</name>\n    <icon>" + t->iconTheme().toHtmlEscaped() + "</icon>\n    <fallbackAppIcon>org.maxos.App</fallbackAppIcon>\n";
	x += QString("    <titlebar><layout>%1</layout><showTitle>yes</showTitle></titlebar>\n").arg(left ? "close,iconify,max:icon" : "icon:iconify,max,close");
	x += QString("    <cornerRadius>%1</cornerRadius>\n    <keepBorder>yes</keepBorder>\n").arg(t->radius());
	x += QString("    <dropShadows>%1</dropShadows>\n").arg(yes(t->shadow() > 0));
	for (const char *place : { "ActiveWindow", "InactiveWindow" })
		x += font(place, t->font(), t->fontSize(), "medium");
	for (const char *place : { "MenuHeader", "MenuItem", "OnScreenDisplay" })
		x += font(place, t->font(), t->fontSize(), "normal");
	x += "  </theme>\n  <glass>\n";
	x += "    <blur>" + blur + "</blur>\n";
	x += QString("    <passes>3</passes>\n    <radius>%1</radius>\n").arg(1.5 + strength * 4.5, 0, 'f', 1);
	x += QString("    <saturation>%1</saturation>\n").arg(glass["saturation"].toDouble(1.4), 0, 'f', 2);
	x += QString("    <noise>%1</noise>\n").arg(glass["noise"].toDouble(0.015), 0, 'f', 3);
	x += QString("    <brightness>%1</brightness>\n    <contrast>%2</contrast>\n").arg(t->dark() ? "0.86" : "1.06", t->dark() ? "0.94" : "0.92");
	x += QString("    <shadowSize>%1</shadowSize>\n    <shadowOffset>%2</shadowOffset>\n").arg(t->shadow()).arg(t->shadow() * 3 / 10);
	const qreal dark = std::clamp(shadow["opacity"].toDouble(0.5), 0.0, 1.0);
	x += QString("    <shadowOpacity>%1</shadowOpacity>\n    <inactiveShadowOpacity>%2</inactiveShadowOpacity>\n").arg(dark, 0, 'f', 2).arg(dark * 0.55, 0, 'f', 2);
	x += QString("    <outline>%1</outline>\n    <inactiveOutline>%2</inactiveOutline>\n")
		.arg(t->dark() ? "#ffffff2b" : "#00000030", t->dark() ? "#ffffff17" : "#0000001f");
	x += QString("    <animations>%1</animations>\n    <animationSpeed>%2</animationSpeed>\n    <swipe>%3</swipe>\n").arg(yes(t->animations())).arg(t->speed(), 0, 'f', 2)
		.arg(yes(p->get("touchpad.gestures", true).toBool()));
	const int air = t->barFloating() ? 8 : 0; // see Taskbar.qml
	x += QString("    <bar>%1 %2 %3</bar>\n  </glass>\n").arg(t->barPosition()).arg(t->barSize() + air).arg(air);

	x += QString("  <windowSwitcher preview=\"no\" outlines=\"no\"><osd show=\"yes\" style=\"thumbnail\" output=\"focused\" thumbnailLabelFormat=\"%T\"/></windowSwitcher>\n");
	x += "  <resistance><screenEdgeStrength>12</screenEdgeStrength><windowEdgeStrength>8</windowEdgeStrength></resistance>\n";
	x += "  <resize><cornerRange>14</cornerRange></resize>\n";
	x += QString("  <focus><followMouse>%1</followMouse><raiseOnFocus>%2</raiseOnFocus></focus>\n")
		.arg(yes(p->get("windows.focusFollowsMouse", false).toBool()), yes(p->get("windows.raiseOnFocus", false).toBool()));
	const bool snap = p->get("windows.snap", true).toBool();
	x += QString("  <snapping><range inner=\"%1\" outer=\"%1\"/><cornerRange>70</cornerRange><overlay enabled=\"yes\"><delay inner=\"300\" outer=\"0\"/></overlay><topMaximize>yes</topMaximize></snapping>\n").arg(snap ? 12 : 0);

	x += "  <desktops><popupTime>0</popupTime><names>";
	const QStringList names = p->get("desktops", QStringList { QObject::tr("Desktop 1"), QObject::tr("Desktop 2"), QObject::tr("Desktop 3"), QObject::tr("Desktop 4") }).toStringList();
	for (const QString &n : names)
		x += "<name>" + n.toHtmlEscaped() + "</name>";
	x += "</names></desktops>\n";

	/* Shortcuts */
	x += QString("  <keyboard>\n    <repeatRate>%1</repeatRate>\n    <repeatDelay>%2</repeatDelay>\n    <numlock>%3</numlock>\n    <layoutScope>%4</layoutScope>\n")
		.arg(std::clamp(p->get("keyboard.rate", 30).toInt(), 1, 100)).arg(std::clamp(p->get("keyboard.delay", 400).toInt(), 100, 2000))
		.arg(p->get("keyboard.numlock", true).toBool() ? "on" : "off", p->get("keyboard.layoutPerWindow", false).toBool() ? "window" : "global");
	const Shortcuts *keys = Shortcuts::instance();
	auto bind = [&](const QString &combination, const QString &actions, const char *extra = "") {
		if (!combination.isEmpty())
			x += QString("    <keybind key=\"%1\"%2>%3</keybind>\n").arg(combination.toHtmlEscaped(), QLatin1String(extra), actions);
	};
	for (const Shortcut &s : Shortcuts::defaults()) {
		if (!keys->works(s))
			continue;
		const QString combination = keys->keys(QString::fromLatin1(s.id));
		const bool alone = s.release && combination == "Super_L";
		bind(combination, QString::fromLatin1(s.actions), alone ? " onRelease=\"yes\"" : QByteArray(s.id) == "lock" ? " overrideInhibition=\"yes\"" : "");
		if (alone)
			bind("Super_R", QString::fromLatin1(s.actions), " onRelease=\"yes\"");
	}
	for (int n = 1; n <= 9 && keys->on(); n++)
		bind(QString("W-%1").arg(n), QString("<action name=\"ShellAction\" to=\"task:%1\"/>").arg(n));
	for (const QJsonValue &v : keys->on() ? d["ownShortcuts"].toArray() : QJsonArray()) {
		const QJsonObject o = v.toObject();
		bind(o["keys"].toString(), QString("<action name=\"ShellAction\" to=\"command:%1\"/>").arg(o["command"].toString().toHtmlEscaped()));
	}
	x += "  </keyboard>\n";

	x += QString("  <mouse>\n    <doubleClickTime>%1</doubleClickTime>\n    <default/>\n").arg(std::clamp(p->get("mouse.doubleClick", 400).toInt(), 100, 1500));
	x += "    <context name=\"Root\"><mousebind button=\"Left\" action=\"Press\"/><mousebind button=\"Right\" action=\"Press\"/><mousebind button=\"Middle\" action=\"Press\"/></context>\n";
	x += "    <context name=\"Title\"><mousebind button=\"Middle\" action=\"Press\"><action name=\"Lower\"/></mousebind></context>\n  </mouse>\n";
	x += "  <libinput>\n" + device("default", p->get("mouse").toMap(), false) + device("non-touch", p->get("mouse").toMap(), false)
		+ device("touchpad", p->get("touchpad").toMap(), true) + "  </libinput>\n";

	/* Programs that draw a second title bar if we let them */
	x += "  <windowRules>\n"
		"    <windowRule identifier=\"maxos-*\" serverDecoration=\"yes\"/>\n"
		"    <windowRule identifier=\"org.maxos.*\" serverDecoration=\"yes\"/>\n"
		"    <windowRule identifier=\"steam_app_*\" ignoreConfigureRequest=\"no\" allowAlwaysOnTop=\"yes\"/>\n"
		"    <windowRule identifier=\"*.exe\" allowAlwaysOnTop=\"yes\" iconPriority=\"client\"/>\n"
		"  </windowRules>\n";
	x += "</labwc_config>\n";
	return x.toUtf8();
}

static QByteArray windowMenu()
{
	auto item = [](const QString &label, const char *action, const char *more = "") {
		return QString("    <item label=\"%1\"><action name=\"%2\"%3/></item>\n").arg(label.toHtmlEscaped(), QLatin1String(action), QLatin1String(more));
	};
	QString x = "<?xml version=\"1.0\"?>\n<openbox_menu>\n  <menu id=\"client-menu\">\n";
	x += item(QObject::tr("Restore"), "UnSnap") + item(QObject::tr("Minimize"), "Iconify") + item(QObject::tr("Maximize"), "Maximize");
	x += item(QObject::tr("Full screen"), "ToggleFullscreen") + "    <separator/>\n";
	x += item(QObject::tr("Always on top"), "ToggleAlwaysOnTop") + item(QObject::tr("On all desktops"), "ToggleOmnipresent");
	x += "    <menu id=\"client-send-to-menu\" label=\"" + QObject::tr("Move to desktop").toHtmlEscaped() + "\"/>\n    <separator/>\n";
	x += item(QObject::tr("Close"), "Close") + "  </menu>\n  <menu id=\"root-menu\"/>\n</openbox_menu>\n";
	return x.toUtf8();
}

static QByteArray button(int w, int h, const QString &name, const QColor &ink, const QColor &back, qreal radius)
{
	QString x = QString("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"%1\" height=\"%2\" viewBox=\"0 0 %1 %2\">").arg(w).arg(h);
	if (back.alpha() > 0)
		x += QString("<rect x=\"3\" y=\"4\" width=\"%1\" height=\"%2\" rx=\"%3\" fill=\"%4\" fill-opacity=\"%5\"/>")
			.arg(w - 6).arg(h - 8).arg(std::min<qreal>(radius, (h - 8) / 2.)).arg(rgb(back)).arg(back.alphaF(), 0, 'f', 3);
	const qreal cx = w / 2., cy = h / 2.;
	QString shape;
	if (name == "iconify")
		shape = "<path d=\"M-5 .5H5\"/>";
	else if (name == "max")
		shape = "<rect x=\"-4.5\" y=\"-4.5\" width=\"9\" height=\"9\" rx=\"2\"/>";
	else if (name == "max_toggled")
		shape = "<rect x=\"-5\" y=\"-2.5\" width=\"7.5\" height=\"7.5\" rx=\"1.6\"/><path d=\"M-2.3-4.4A1.7 1.7 0 0 1-.9-5H3a2 2 0 0 1 2 2V.9a1.7 1.7 0 0 1-.6 1.4\"/>";
	else if (name == "close")
		shape = "<path d=\"M-4.5-4.5l9 9M4.5-4.5l-9 9\"/>";
	x += QString("<g transform=\"translate(%1 %2)\" fill=\"none\" stroke=\"%3\" stroke-width=\"1.25\" stroke-linecap=\"round\" stroke-linejoin=\"round\">%4</g></svg>\n")
		.arg(cx).arg(cy).arg(rgb(ink), shape);
	return x.toUtf8();
}

static Files titlebars(const Theme *t, const QString &dir)
{
	Files out;
	const QJsonObject d = t->document();
	const QJsonObject titlebar = d["titlebar"].toObject();
	const int h = std::clamp(titlebar["height"].toInt(34), 24, 60), w = h + 10;
	const QColor base = t->solid(), back = t->window();
	const QColor ink = t->text(), faint = over(t->textDim(), base);
	const QColor menu = over(t->card(), base), chosen = over(t->cardHover(), menu), line = over(t->line(), base);
	const QColor clear(0, 0, 0, 0);

	const QString align = titlebar["align"].toString("left");
	QString r;
	auto put = [&](const char *key, const QString &value) { r += QLatin1String(key) + ": " + value + "\n"; };
	put("border.width", "1");
	put("window.titlebar.padding.width", "4");
	put("window.titlebar.padding.height", "0");
	for (const char *state : { "active", "inactive" }) {
		const QByteArray s = QByteArray("window.") + state;
		put(s + ".title.bg.color", rgba(back));
		put(s + ".border.color", rgba(line));
		put(s + ".label.text.color", rgb(qstrcmp(state, "active") ? faint : ink));
	}
	put("window.label.text.justify", align);
	put("window.button.width", QString::number(w));
	put("window.button.height", QString::number(h));
	put("window.button.spacing", "0");
	put("window.button.hover.bg.color", "#00000000");
	put("menu.overlap.x", "0");
	put("menu.width.min", "200");
	put("menu.width.max", "360");
	put("menu.border.width", "1");
	put("menu.border.color", rgb(line));
	put("menu.items.bg.color", rgb(menu));
	put("menu.items.text.color", rgb(ink));
	put("menu.items.active.bg.color", rgb(chosen));
	put("menu.items.active.text.color", rgb(ink));
	put("menu.items.padding.x", "14");
	put("menu.items.padding.y", "8");
	put("menu.separator.width", "1");
	put("menu.separator.padding.width", "0");
	put("menu.separator.padding.height", "4");
	put("menu.separator.color", rgb(line));
	const QColor panel = t->effects() ? t->glassMenu() : base;
	put("osd.bg.color", rgba(panel));
	put("osd.border.color", rgba(t->line()));
	put("osd.border.width", "1");
	put("osd.label.text.color", rgb(ink));
	put("magnifier.border.color", rgb(t->accent()));
	put("magnifier.border.width", "2");
	put("osd.window-switcher.style-thumbnail.width.max", "80%");
	put("osd.window-switcher.style-thumbnail.padding", "14");
	put("osd.window-switcher.style-thumbnail.item.width", "286");
	put("osd.window-switcher.style-thumbnail.item.height", "212");
	put("osd.window-switcher.style-thumbnail.item.padding", "10");
	put("osd.window-switcher.style-thumbnail.item.active.border.width", "2");
	put("osd.window-switcher.style-thumbnail.item.active.border.color", rgb(t->accent()));
	put("osd.window-switcher.style-thumbnail.item.active.bg.color", rgba(t->cardHover()));
	put("osd.window-switcher.style-thumbnail.item.icon.size", "20");
	put("osd.workspace-switcher.boxes.width", "34");
	put("osd.workspace-switcher.boxes.height", "10");
	put("osd.workspace-switcher.boxes.border.width", "1");
	const QColor accent = t->accent();
	for (const char *kind : { "region", "edge" }) {
		const QByteArray s = QByteArray("snapping.overlay.") + kind;
		put(s + ".bg.color", rgba(t->alpha(accent, 0.24)));
		put(s + ".border.width", "2");
		put(s + ".border.color", rgba(t->alpha(accent, 0.8)));
	}
	out << qMakePair(dir + "/themerc", r.toUtf8());

	const qreal radius = t->radiusS() + 1;
	for (const char *name : { "iconify", "max", "max_toggled", "close" }) {
		const bool close = !qstrcmp(name, "close");
		for (const bool active : { true, false }) {
			const QString end = active ? "-active.svg" : "-inactive.svg";
			out << qMakePair(dir + "/" + name + end, button(w, h, name, active ? ink : faint, clear, 0));
			out << qMakePair(dir + "/" + name + "_hover" + end, button(w, h, name, close ? QColor(Qt::white) : ink,
				close ? QColor("#e5405e") : t->cardHover().alpha() < 30 ? t->alpha(t->text(), 0.14) : t->cardHover(), radius));
		}
	}
	return out;
}

/* Read at sign-in and again whenever the window manager reads its settings */
static QByteArray environment(const Theme *t, const Prefs *p)
{
	QString x;
	auto put = [&](const char *key, const QString &value) { x += QLatin1String(key) + "=" + value + "\n"; };
	put("XCURSOR_THEME", t->cursorTheme());
	put("XCURSOR_SIZE", QString::number(t->cursorSize()));
	QStringList layouts, variants;
	for (const QVariant &v : p->get("keyboard.layouts").toList()) {
		/* "de" or "de(nodeadkeys)" */
		const QString l = v.toString();
		layouts << l.section('(', 0, 0);
		variants << l.section('(', 1).chopped(l.contains('(') ? 1 : 0);
	}
	if (!layouts.isEmpty()) {
		put("XKB_DEFAULT_LAYOUT", layouts.join(','));
		put("XKB_DEFAULT_VARIANT", variants.join(','));
	}
	QStringList options = p->get("keyboard.options").toStringList();
	put("XKB_DEFAULT_OPTIONS", options.join(','));
	return x.toUtf8();
}

/* --- Other programs --------------------------------------------------------- */

static QByteArray gtkColors(const Theme *t)
{
	const QColor base = t->solid(), text = t->text();
	const QColor view = t->dark() ? over(QColor(0, 0, 0, 56), base) : QColor(Qt::white);
	const QColor side = over(t->alpha(text, 0.03), base), raised = over(t->card(), base), popup = over(t->alpha(text, 0.07), base);
	QString x = "/* Written by the MaxOS desktop from your theme. Put your own rules into gtk.css. */\n";
	auto put = [&](const char *name, const QColor &c) {
		x += QString("@define-color %1 rgba(%2,%3,%4,%5);\n").arg(QLatin1String(name)).arg(c.red()).arg(c.green()).arg(c.blue()).arg(c.alphaF(), 0, 'f', 3);
	};
	put("accent_color", t->accent());
	put("accent_bg_color", t->accent());
	put("accent_fg_color", t->onAccent());
	put("destructive_bg_color", QColor("#d9405f"));
	put("destructive_fg_color", Qt::white);
	put("destructive_color", t->danger());
	put("success_color", t->good());
	put("warning_color", t->warn());
	put("error_color", t->danger());
	put("window_bg_color", base);
	put("window_fg_color", text);
	put("view_bg_color", view);
	put("view_fg_color", text);
	put("headerbar_bg_color", side);
	put("headerbar_fg_color", text);
	put("headerbar_backdrop_color", base);
	put("headerbar_border_color", t->line());
	put("headerbar_shade_color", QColor(0, 0, 0, t->dark() ? 60 : 18));
	put("sidebar_bg_color", side);
	put("sidebar_fg_color", text);
	put("sidebar_backdrop_color", base);
	put("secondary_sidebar_bg_color", side);
	put("secondary_sidebar_fg_color", text);
	put("card_bg_color", t->card());
	put("card_fg_color", text);
	put("dialog_bg_color", raised);
	put("dialog_fg_color", text);
	put("popover_bg_color", popup);
	put("popover_fg_color", text);
	put("theme_selected_bg_color", t->accent());
	put("theme_selected_fg_color", t->onAccent());
	const int r = t->radius();
	x += QString("window.csd, .csd decoration, decoration { border-radius: %1px; }\n").arg(r);
	x += QString("headerbar { min-height: 38px; }\nbutton { border-radius: %1px; }\n").arg(t->radiusM());
	return x.toUtf8();
}

static QByteArray gtkSettings(const Theme *t, bool four)
{
	QString x = "[Settings]\n";
	if (!four)
		x += QString("gtk-theme-name=%1\n").arg(t->dark() ? "adw-gtk3-dark" : "adw-gtk3");
	x += QString("gtk-application-prefer-dark-theme=%1\n").arg(t->dark() ? "1" : "0");
	x += "gtk-icon-theme-name=" + t->iconTheme() + "\n";
	x += "gtk-cursor-theme-name=" + t->cursorTheme() + "\n";
	x += QString("gtk-cursor-theme-size=%1\n").arg(t->cursorSize());
	x += QString("gtk-font-name=%1 %2\n").arg(t->font()).arg(qRound(t->fontSize() * 0.75));
	x += QString("gtk-enable-animations=%1\n").arg(t->animations() ? "1" : "0");
	x += "gtk-decoration-layout=" + QString(t->document()["titlebar"].toObject()["buttons"].toString() == "left" ? "close,minimize,maximize:" : ":minimize,maximize,close") + "\n";
	x += "gtk-xft-antialias=1\ngtk-xft-hinting=1\ngtk-xft-hintstyle=hintslight\n";
	return x.toUtf8();
}

/* Sixteen terminal colors that fit the theme's background */
static QStringList terminalColors(const Theme *t)
{
	if (t->dark())
		return { "#3b4058", "#ff6b7a", "#6be0a2", "#ffcb6b", rgb(t->accent()), rgb(t->accent2()), "#64d8e8", "#d5daea",
			"#6d748f", "#ff919c", "#93f0bd", "#ffdd9a", "#a3bfff", "#d0b2ff", "#97ecf5", "#ffffff" };
	return { "#2b2f3d", "#c4243b", "#11805a", "#946000", "#2f5bd8", "#8340c8", "#0b7c91", "#5d6478",
		"#6d748f", "#de3b52", "#199a6e", "#b07404", "#4a74ee", "#9b59dd", "#1497ad", "#161923" };
}

static QByteArray terminalScheme(const Theme *t)
{
	QString x = "[General]\nDescription=MaxOS\nOpacity=1\n\n";
	auto put = [&](const QString &name, const QColor &c) {
		x += QString("[%1]\nColor=%2,%3,%4\n\n").arg(name).arg(c.red()).arg(c.green()).arg(c.blue());
	};
	const QStringList colors = terminalColors(t);
	put("Background", t->solid());
	put("BackgroundIntense", t->solid());
	put("Foreground", t->text());
	put("ForegroundIntense", t->text());
	for (int i = 0; i < 8; i++) {
		put(QString("Color%1").arg(i), colors[i]);
		put(QString("Color%1Intense").arg(i), colors[i + 8]);
	}
	return x.toUtf8();
}

static void tellGtk(const Theme *t)
{
	/* One dconf transaction. GTK and other programs follow it at once. */
	static QByteArray last;
	auto quoted = [](QString s) { return "'" + s.replace('\\', "\\\\").replace('\'', "\\'") + "'"; };
	/* GNOME knows nine accent colors. Pick the nearest for programs that only know those. */
	static const QList<QPair<QString, QColor>> known {
		{ "blue", "#3584e4" }, { "teal", "#2190a4" }, { "green", "#3a944a" }, { "yellow", "#c88800" }, { "orange", "#ed5b00" },
		{ "red", "#e62d42" }, { "pink", "#d56199" }, { "purple", "#9141ac" }, { "slate", "#6f8396" },
	};
	QString accent;
	int best = INT_MAX;
	for (const auto &[name, c] : known) {
		const int hue = std::abs(c.hslHue() - t->accent().hslHue());
		const int distance = std::min(hue, 360 - hue) * 3 + std::abs(c.hslSaturation() - t->accent().hslSaturation());
		if (distance < best) {
			best = distance;
			accent = name;
		}
	}
	QString x = "[org/gnome/desktop/interface]\n";
	x += "color-scheme=" + quoted(t->dark() ? "prefer-dark" : "prefer-light") + "\n";
	x += "accent-color=" + quoted(accent) + "\n";
	x += "gtk-theme=" + quoted(t->dark() ? "adw-gtk3-dark" : "adw-gtk3") + "\n";
	x += "icon-theme=" + quoted(t->iconTheme()) + "\n";
	x += "cursor-theme=" + quoted(t->cursorTheme()) + "\n";
	x += QString("cursor-size=%1\n").arg(t->cursorSize());
	x += "font-name=" + quoted(QString("%1 %2").arg(t->font()).arg(qRound(t->fontSize() * 0.75))) + "\n";
	x += "document-font-name=" + quoted(QString("%1 %2").arg(t->font()).arg(qRound(t->fontSize() * 0.75))) + "\n";
	x += "monospace-font-name=" + quoted(QString("%1 %2").arg(t->monoFont()).arg(qRound(t->monoSize() * 0.75))) + "\n";
	x += QString("enable-animations=%1\nclock-format=%2\n").arg(t->animations() ? "true" : "false", quoted(t->clock24() ? "24h" : "12h"));
	x += "\n[org/gnome/desktop/wm/preferences]\nbutton-layout=" + quoted(
		t->document()["titlebar"].toObject()["buttons"].toString() == "left" ? "close,minimize,maximize:" : ":minimize,maximize,close") + "\n";
	const QByteArray data = x.toUtf8();
	const QString stamp = Theme::configDir() + "/gtk-settings";
	if (data == last || !writeFile(stamp, data)) {
		last = data;
		return;
	}
	last = data;
	auto *load = new QProcess(qApp);
	QObject::connect(load, &QProcess::finished, load, &QObject::deleteLater);
	QObject::connect(load, &QProcess::errorOccurred, load, &QObject::deleteLater);
	load->setStandardInputFile(stamp);
	load->start("dconf", { "load", "/" });
}

/* Programs with colors of their own: the terminal, the text editor and the picture viewer */
/* What Windows programs know about colors comes from their registry. maxos-wine hands
 * them this file before it starts the next one. */
static QByteArray windowsLook(const Theme *t)
{
	auto plain = [](const QColor &c) { return QString("\"%1 %2 %3\"").arg(c.red()).arg(c.green()).arg(c.blue()); };
	auto number = [](int a, int b, int c) { return QString("dword:ff%1%2%3").arg(a, 2, 16, QChar('0')).arg(b, 2, 16, QChar('0')).arg(c, 2, 16, QChar('0')); };
	const QColor a = t->accent();
	const QString light = t->dark() ? "dword:00000000" : "dword:00000001", personal = "[HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\";
	QString x = "Windows Registry Editor Version 5.00\n\n; Written by the MaxOS desktop from your theme\n[HKEY_CURRENT_USER\\Control Panel\\Colors]\n";
	for (const char *name : { "Hilight", "MenuHilight" })
		x += QString("\"%1\"=%2\n").arg(QLatin1String(name), plain(a));
	x += QString("\"HilightText\"=%1\n\"HotTrackingColor\"=%2\n\n").arg(plain(t->onAccent()), plain(t->dark() ? a.darker(165) : a));
	x += personal + QString("CurrentVersion\\Themes\\Personalize]\n\"AppsUseLightTheme\"=%1\n\"SystemUsesLightTheme\"=%1\n\n").arg(light);
	x += personal + QString("DWM]\n\"AccentColor\"=%1\n\"ColorizationColor\"=%2\n\n").arg(number(a.blue(), a.green(), a.red()), number(a.red(), a.green(), a.blue()));
	x += personal + QString("CurrentVersion\\Explorer\\Accent]\n\"AccentColorMenu\"=%1\n").arg(number(a.blue(), a.green(), a.red()));
	return x.toLatin1();
}

static void otherApps(const Theme *t, const QString &config)
{
	writeFile(Theme::configDir() + "/windows.reg", windowsLook(t));
	auto put = [](QSettings &s, const QString &key, const QVariant &value) {
		if (s.value(key).toString() != value.toString())
			s.setValue(key, value);
	};
	writeFile(config + "/qterminal.org/color-schemes/MaxOS.colorscheme", terminalScheme(t));
	QSettings terminal(config + "/qterminal.org/qterminal.ini", QSettings::IniFormat);
	put(terminal, "colorScheme", "MaxOS");
	put(terminal, "fontFamily", t->monoFont());
	put(terminal, "fontSize", qRound(t->monoSize() * 0.75));
	put(terminal, "TerminalTransparency", qRound(100 - t->window().alphaF() * 100));
	QSettings editor(config + "/featherpad/fp.conf", QSettings::NativeFormat);
	put(editor, "text/darkColorScheme", t->dark());
	QSettings pictures(config + "/lximage-qt/settings.conf", QSettings::NativeFormat);
	put(pictures, "bgColor", t->solid().name());
	put(pictures, "fullScreenBgColor", "#000000");
}

/* --------------------------------------------------------------------------- */

static Files windowManagerFiles(const QString &config, const QString &themes)
{
	const Theme *t = Theme::instance();
	const Prefs *p = Prefs::instance();
	Files files {
		{ config + "/rc.xml", windowManagerConfig(t, p) },
		{ config + "/menu.xml", windowMenu() },
		{ config + "/environment", environment(t, p) },
	};
	return files + titlebars(t, themes + "/MaxOS/labwc");
}

SystemLook *SystemLook::instance()
{
	static SystemLook *look = new SystemLook(QCoreApplication::instance());
	return look;
}

bool SystemLook::writeDefaults(const QString &dir)
{
	for (const auto &[path, data] : windowManagerFiles(dir + "/wm", dir + "/themes"))
		writeFile(path, data);
	return QFile::exists(dir + "/wm/rc.xml");
}

void SystemLook::start()
{
	m_timer.setSingleShot(true);
	m_timer.setInterval(120);
	connect(&m_timer, &QTimer::timeout, this, &SystemLook::write);
	connect(Theme::instance(), &Theme::changed, &m_timer, qOverload<>(&QTimer::start));
	connect(Prefs::instance(), &Prefs::changed, &m_timer, qOverload<>(&QTimer::start));
	QTimer::singleShot(600, this, &SystemLook::write);
}

void SystemLook::write()
{
	const Theme *t = Theme::instance();
	const QString config = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
	const QString data = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation);
	bool changed = false;
	for (const auto &[path, contents] : windowManagerFiles(Theme::configDir() + "/wm", data + "/themes"))
		changed |= writeFile(path, contents);
	const int wm = qEnvironmentVariableIntValue("LABWC_PID");
	if (changed && wm > 1)
		kill(wm, SIGHUP);

	const QByteArray colors = gtkColors(t);
	for (const QString &version : { QStringLiteral("3"), QStringLiteral("4") }) {
		const QString dir = config + "/gtk-" + version + ".0";
		writeFile(dir + "/maxos.css", colors);
		writeFile(dir + "/settings.ini", gtkSettings(t, version == "4"));
		/* People may have rules of their own there */
		QFile css(dir + "/gtk.css");
		QByteArray rules;
		if (css.open(QIODevice::ReadOnly))
			rules = css.readAll();
		css.close();
		if (!rules.contains("maxos.css"))
			writeFile(dir + "/gtk.css", "@import url(\"maxos.css\");\n" + rules);
	}
	otherApps(t, config);
	tellGtk(t);
}
