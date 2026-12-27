// SPDX-License-Identifier: GPL-3.0-or-later
#include "panel.h"
#include "prefs.h"
#include "shelllink.h"

#include <LayerShellQt/window.h>
#include <QQmlEngine>
#include <QPointer>
#include <QGuiApplication>
#include <QTimer>
#include <malloc.h>
#include <qpa/qplatformwindow_p.h>

using WaylandWindow = QNativeInterface::Private::QWaylandWindow;

Screens::Screens(QObject *parent) : QObject(parent)
{
	connect(qGuiApp, &QGuiApplication::screenAdded, this, [this](QScreen *s) {
		connect(s, &QScreen::geometryChanged, this, &Screens::sort);
		sort();
	});
	for (QScreen *s : QGuiApplication::screens())
		connect(s, &QScreen::geometryChanged, this, &Screens::sort);
	connect(qGuiApp, &QGuiApplication::screenRemoved, this, &Screens::sort);
	connect(Prefs::instance(), &Prefs::changed, this, &Screens::sort);
	sort();
}

/* The main display comes first: the chosen one, or else the one in the top left */
void Screens::sort()
{
	const QString main = Prefs::instance()->get("display.main").toString();
	QList<QScreen *> found;
	for (QScreen *s : QGuiApplication::screens())
		if (!s->size().isEmpty()) // Qt keeps a placeholder while no display is connected
			found << s;
	std::stable_sort(found.begin(), found.end(), [&](const QScreen *a, const QScreen *b) {
		if ((a->name() == main) != (b->name() == main))
			return a->name() == main;
		return a->geometry().topLeft().manhattanLength() < b->geometry().topLeft().manhattanLength();
	});
	if (found != m_list) {
		m_list = found;
		emit changed();
	}
}

QScreen *Screens::first() const
{
	return m_list.isEmpty() ? QGuiApplication::primaryScreen() : m_list.first();
}

Panel::Panel(QWindow *parent) : QQuickWindow(parent)
{
	setColor(Qt::transparent);
	setFlags(Qt::FramelessWindowHint);
	connect(this, &Panel::placeChanged, this, &Panel::place);
	connect(this, &QQuickWindow::afterAnimating, this, &Panel::sendGlass);
	connect(this, &QQuickWindow::frameSwapped, this, [this] {
		m_drawn = true;
		emit drawnChanged();
	}, Qt::SingleShotConnection);
}

static QPointer<QQmlEngine> engine;

Panel::~Panel()
{
	surfaceGone();
	/* What it needed goes back to the system, not only to this program */
	static QTimer *tidy = nullptr;
	if (!tidy && qApp && !QCoreApplication::closingDown()) {
		tidy = new QTimer(qApp);
		tidy->setSingleShot(true);
		tidy->setInterval(1000);
		QObject::connect(tidy, &QTimer::timeout, [] {
			if (engine) {
				engine->collectGarbage();
				engine->trimComponentCache();
			}
			malloc_trim(0);
		});
	}
	if (tidy && !QCoreApplication::closingDown())
		tidy->start();
}

void Panel::componentComplete()
{
	engine = qmlEngine(this);
	m_complete = true;
	apply();
}

void Panel::setShown(bool shown)
{
	if (shown == m_shown)
		return;
	m_shown = shown;
	emit shownChanged();
	if (m_complete)
		apply();
}

void Panel::setDisplay(QScreen *screen)
{
	if (screen && screen != this->screen()) {
		const bool visible = isVisible();
		if (visible)
			hide();
		setScreen(screen);
		setPosition(screen->geometry().topLeft());
		if (visible)
			show();
		emit displayChanged();
		emit placeChanged();
	}
}

void Panel::setTouchable(const QRect &part)
{
	if (part == m_touchable)
		return;
	m_touchable = part;
	setMask(part);
	requestUpdate(); // it takes effect with the next picture
	emit touchableChanged();
}

QPointF Panel::onDisplay(QQuickItem *item, qreal x, qreal y) const
{
	const QSize room = screen()->size();
	const qreal left = m_edges & LeftEdge ? m_left : m_edges & RightEdge ? room.width() - width() - m_right : (room.width() - width()) / 2;
	const qreal top = m_edges & TopEdge ? m_top : m_edges & BottomEdge ? room.height() - height() - m_bottom : (room.height() - height()) / 2;
	return item->mapToScene(QPointF(x, y)) + QPointF(left, top);
}

void Panel::place()
{
	if (!m_complete || !m_connected)
		return;
	auto *layer = LayerShellQt::Window::get(this);
	LayerShellQt::Window::Anchors anchors;
	if (m_edges & TopEdge)
		anchors |= LayerShellQt::Window::AnchorTop;
	if (m_edges & BottomEdge)
		anchors |= LayerShellQt::Window::AnchorBottom;
	if (m_edges & LeftEdge)
		anchors |= LayerShellQt::Window::AnchorLeft;
	if (m_edges & RightEdge)
		anchors |= LayerShellQt::Window::AnchorRight;
	layer->setAnchors(anchors);
	layer->setLayer(LayerShellQt::Window::Layer(m_layer));
	layer->setMargins(QMargins(m_left, m_top, m_right, m_bottom));
	layer->setExclusiveZone(m_reserve);
	layer->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivity(m_keyboard));
	layer->setScope(m_scope);
	requestUpdate();
}

void Panel::apply()
{
	/* Qt moves a new window to the display that its position is on, whatever its screen is */
	if (m_shown && !isVisible())
		setPosition(screen()->geometry().topLeft());
	if (m_shown && !m_connected) {
		LayerShellQt::Window::get(this)->setCloseOnDismissed(false);
		create(); // the native window exists only from here on
		if (auto *window = nativeInterface<WaylandWindow>()) {
			connect(window, &WaylandWindow::surfaceCreated, this, &Panel::surfaceCreated);
			connect(window, &WaylandWindow::surfaceDestroyed, this, &Panel::surfaceGone);
			if (window->surface())
				surfaceCreated();
		}
		m_connected = true;
		place();
	}
	if (m_shown != isVisible())
		setVisible(m_shown);
	if (!m_shown)
		releaseResources();
}

bool Panel::event(QEvent *event)
{
	/* The window manager can close a panel, for example with its display */
	if (event->type() == QEvent::Close) {
		event->ignore();
		return true;
	}
	const bool comes = event->type() == QEvent::Enter || event->type() == QEvent::TouchBegin;
	if ((comes && !m_pointed) || (event->type() == QEvent::Leave && m_pointed)) {
		m_pointed = comes;
		emit pointedChanged();
	}
	return QQuickWindow::event(event);
}

void Panel::surfaceCreated()
{
	auto *window = nativeInterface<WaylandWindow>();
	auto *link = ShellLink::instance();
	if (!window || !window->surface() || !link->isActive() || m_glass)
		return;
	m_glass = link->get_glass(window->surface());
	maxos_glass_v1_set_animation(m_glass, m_appear);
	m_sent.clear();
	sendGlass();
}

void Panel::surfaceGone()
{
	if (m_glass)
		maxos_glass_v1_destroy(m_glass);
	m_glass = nullptr;
}

static void collect(QQuickItem *item, QList<qint32> &out)
{
	if (!item->isVisible() || item->opacity() < 0.01)
		return;
	if (auto *glass = qobject_cast<Glass *>(item)) {
		const QRectF r = glass->mapRectToScene(QRectF(0, 0, glass->width(), glass->height()));
		/* The radius in the window manager's settings already holds the strength of the blur.
		   At full strength it can use the wallpaper it has blurred before. */
		if (r.width() >= 1 && r.height() >= 1)
			out << qRound(r.x()) << qRound(r.y()) << qRound(r.width()) << qRound(r.height())
				<< glass->m_radius << glass->m_shadow << (glass->m_strength > 0 ? 100 : 0);
		return; /* glass inside glass is only drawn once */
	}
	for (QQuickItem *child : item->childItems())
		collect(child, out);
}

void Panel::sendGlass()
{
	if (!m_glass)
		return;
	QList<qint32> panels;
	collect(contentItem(), panels);
	if (panels == m_sent)
		return;
	m_sent = panels;
	wl_array array;
	array.size = array.alloc = panels.size() * sizeof(qint32);
	array.data = panels.data();
	maxos_glass_v1_set_panels(m_glass, &array);
	requestUpdate();
}
