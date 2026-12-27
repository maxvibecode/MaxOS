// SPDX-License-Identifier: GPL-3.0-or-later
/* Tells Qt programs the fonts, colors, icons and dialogs of the MaxOS desktop */
#include "theme.h"

#include <QCoreApplication>
#include <QDir>
#include <QStandardPaths>
#include <QThread>
#include <QFont>
#include <QPalette>
#include <qpa/qplatformtheme.h>
#include <qpa/qplatformthemefactory_p.h>
#include <qpa/qplatformthemeplugin.h>
#include <qpa/qwindowsysteminterface.h>
#include <memory>
#include <optional>

QPalette maxosPalette(const Theme *t)
{
	/* Widgets paint on top of the window, so mix see-through colors into it */
	auto over = [t](const QColor &c) {
		const QColor b = t->solid();
		const qreal a = c.alphaF();
		return QColor::fromRgbF(c.redF() * a + b.redF() * (1 - a), c.greenF() * a + b.greenF() * (1 - a), c.blueF() * a + b.blueF() * (1 - a));
	};
	QPalette p;
	const QColor window = t->solid(), text = t->text(), button = over(t->cardHover()), field = over(t->field());
	p.setColor(QPalette::Window, window);
	p.setColor(QPalette::WindowText, text);
	p.setColor(QPalette::Base, field);
	p.setColor(QPalette::AlternateBase, over(t->card()));
	p.setColor(QPalette::Text, text);
	p.setColor(QPalette::PlaceholderText, over(t->textFaint()));
	p.setColor(QPalette::Button, button);
	p.setColor(QPalette::ButtonText, text);
	p.setColor(QPalette::BrightText, t->danger());
	p.setColor(QPalette::Highlight, t->accent());
	p.setColor(QPalette::HighlightedText, t->onAccent());
	p.setColor(QPalette::Accent, t->accent());
	p.setColor(QPalette::Link, t->accent());
	p.setColor(QPalette::LinkVisited, t->accent2());
	p.setColor(QPalette::ToolTipBase, over(t->cardHover()));
	p.setColor(QPalette::ToolTipText, text);
	p.setColor(QPalette::Light, button.lighter(130));
	p.setColor(QPalette::Midlight, button.lighter(112));
	p.setColor(QPalette::Mid, over(t->line()));
	p.setColor(QPalette::Dark, window.darker(150));
	p.setColor(QPalette::Shadow, Qt::black);
	const QColor faint = over(t->textFaint());
	for (auto role : { QPalette::WindowText, QPalette::Text, QPalette::ButtonText, QPalette::HighlightedText })
		p.setColor(QPalette::Disabled, role, faint);
	p.setColor(QPalette::Disabled, QPalette::Highlight, over(t->card()));
	return p;
}

class MaxTheme : public QObject, public QPlatformTheme
{
public:
	/* Qt's part for the desktop's dialogs loads the theme of the desktop below itself. If that was
	 * this one again, the two would ask each other for a dialog forever. */
	inline static bool below = false;

	MaxTheme()
	{
		update();
		QObject::connect(Theme::instance(), &Theme::changed, this, [this] {
			update();
			QWindowSystemInterface::handleThemeChange();
		});
	}
	bool usePlatformNativeDialog(DialogType type) const override
	{
		return type == FileDialog && portal() && portal()->usePlatformNativeDialog(type);
	}
	QPlatformDialogHelper *createPlatformDialogHelper(DialogType type) const override
	{
		if (type != FileDialog || !portal())
			return nullptr;
		/* Before a program's first dialog the portal's version is still on its way: it waits in the
		 * queue of this program. Without it Qt would show its own dialog. */
		QPlatformDialogHelper *helper = portal()->createPlatformDialogHelper(type);
		for (int i = 0; !helper && i < 40; i++) {
			QThread::msleep(i ? 5 : 0);
			QCoreApplication::sendPostedEvents(nullptr, QEvent::MetaCall);
			helper = portal()->createPlatformDialogHelper(type);
		}
		return helper;
	}
	Qt::ColorScheme colorScheme() const override { return Theme::instance()->dark() ? Qt::ColorScheme::Dark : Qt::ColorScheme::Light; }
	const QPalette *palette(Palette type) const override { return type == SystemPalette ? &m_palette : type == ItemViewPalette ? &m_views : nullptr; }
	const QFont *font(Font type) const override
	{
		return type == FixedFont ? &*m_mono : type == TitleBarFont || type == HeaderViewFont || type == DockWidgetTitleFont ? &*m_strong
			: type == SystemFont ? &*m_font : nullptr;
	}
	QVariant themeHint(ThemeHint hint) const override
	{
		switch (hint) {
		case StyleNames:
			return QStringList { "maxos", "Fusion" };
		case SystemIconThemeName:
			return Theme::instance()->iconTheme();
		case SystemIconFallbackThemeName:
			return QStringLiteral("hicolor");
		case IconThemeSearchPaths: {
			QStringList paths { QDir::homePath() + "/.icons" };
			for (const QString &dir : QStandardPaths::standardLocations(QStandardPaths::GenericDataLocation))
				paths << dir + "/icons";
			return paths;
		}
		case IconFallbackSearchPaths:
			return QStringList { "/usr/share/pixmaps" };
		case IconPixmapSizes:
			return QVariant::fromValue(QList<int> { 16, 22, 24, 32, 48, 64, 128, 256 });
		case ToolButtonStyle:
			return Qt::ToolButtonIconOnly;
		case ToolBarIconSize:
			return 20;
		case DialogButtonBoxLayout:
			return 0; // like on Windows: the main button first, all on the right
		case DialogButtonBoxButtonsHaveIcons:
			return false;
		case KeyboardScheme:
			return int(WindowsKeyboardScheme);
		case UseFullScreenForPopupMenu:
			return true;
		case MouseCursorTheme:
			return Theme::instance()->cursorTheme();
		case MouseCursorSize:
			return QSize(Theme::instance()->cursorSize(), Theme::instance()->cursorSize());
		case UiEffects:
			return int(HoverEffect);
		default:
			return QPlatformTheme::themeHint(hint);
		}
	}

private:
	void update()
	{
		const Theme *t = Theme::instance();
		m_palette = maxosPalette(t);
		/* A chosen row is only tinted, so its text keeps its color, also in windows without the keyboard */
		m_views = m_palette;
		const QColor accent = t->accent(), window = t->solid();
		const QColor tint = QColor::fromRgbF(accent.redF() * 0.3 + window.redF() * 0.7, accent.greenF() * 0.3 + window.greenF() * 0.7, accent.blueF() * 0.3 + window.blueF() * 0.7);
		for (auto group : { QPalette::Active, QPalette::Inactive }) {
			m_views.setColor(group, QPalette::Highlight, tint);
			m_views.setColor(group, QPalette::HighlightedText, t->text());
		}
		m_font.emplace(t->font());
		m_font->setPointSizeF(t->fontSize() * 0.75);
		m_strong.emplace(*m_font);
		m_strong->setWeight(QFont::DemiBold);
		m_mono.emplace(t->monoFont());
		m_mono->setStyleHint(QFont::Monospace);
		m_mono->setPointSizeF(t->monoSize() * 0.75);
	}
	/* The desktop's own dialog for opening and saving files */
	QPlatformTheme *portal() const
	{
		if (!m_asked) {
			m_asked = true;
			below = true;
			m_portal.reset(QPlatformThemeFactory::create("xdgdesktopportal"));
			below = false;
		}
		return m_portal.get();
	}

	QPalette m_palette, m_views;
	/* An empty QFont would ask Qt for the font of the program. That is this theme's, which isn't
	 * there yet, so Qt would settle for another one and never ask again. */
	std::optional<QFont> m_font, m_strong, m_mono;
	mutable bool m_asked = false;
	mutable std::unique_ptr<QPlatformTheme> m_portal;
};

class MaxThemePlugin : public QPlatformThemePlugin
{
	Q_OBJECT
	Q_PLUGIN_METADATA(IID QPlatformThemeFactoryInterface_iid FILE "keys.json")
public:
	QPlatformTheme *create(const QString &key, const QStringList &) override
	{
		return key.compare(QLatin1String("maxos"), Qt::CaseInsensitive) == 0 && !MaxTheme::below ? new MaxTheme : nullptr;
	}
};

#include "theme.moc"
