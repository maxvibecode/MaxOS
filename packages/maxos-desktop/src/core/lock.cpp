// SPDX-License-Identifier: GPL-3.0-or-later
#include "lock.h"
#include "qwayland-ext-session-lock-v1.h"

#include <QDir>
#include <QGuiApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QPointer>
#include <QTimer>
#include <QQmlEngine>
#include <QtWaylandClient/private/qwaylanddisplay_p.h>
#include <QtWaylandClient/private/qwaylandscreen_p.h>
#include <QtWaylandClient/private/qwaylandshellintegration_p.h>
#include <QtWaylandClient/private/qwaylandshellsurface_p.h>
#include <QtWaylandClient/private/qwaylandshmbackingstore_p.h>
#include <QtWaylandClient/private/qwaylandwindow_p.h>
#include <wayland-client.h>

using namespace QtWaylandClient;

/* The running lock */
class LockLink : public QtWayland::ext_session_lock_v1
{
public:
	explicit LockLink(struct ::ext_session_lock_v1 *object) : QtWayland::ext_session_lock_v1(object) {}
	bool locked = false;

protected:
	void ext_session_lock_v1_locked() override
	{
		locked = true;
		Locker::instance()->m_locked = true;
		emit Locker::instance()->changed();
	}
	void ext_session_lock_v1_finished() override
	{
		if (!locked)
			emit Locker::instance()->refused();
	}
};

static LockLink *running = nullptr;

class LockSurface : public QWaylandShellSurface, public QtWayland::ext_session_lock_surface_v1
{
public:
	explicit LockSurface(QWaylandWindow *window)
		: QWaylandShellSurface(window),
		  QtWayland::ext_session_lock_surface_v1(running->get_lock_surface(window->wlSurface(), window->waylandScreen()->output()))
	{
		/*
		 * Qt commits the new surface before it has painted anything. A lock surface
		 * must not do that: it has to know its size and show something first.
		 */
		window->display()->forceRoundTrip();
		if (m_size.isEmpty())
			m_size = window->window()->size();
		auto *first = new QWaylandShmBuffer(window->display(), m_size, QImage::Format_RGB32);
		first->image()->fill(window->window()->requestedFormat().hasAlpha() ? QColor(12, 14, 20) : Qt::black);
		wl_surface_attach(window->wlSurface(), first->buffer(), 0, 0);
		wl_surface_damage(window->wlSurface(), 0, 0, m_size.width(), m_size.height());
		m_made = true;
		QPointer<QWindow> guard = window->window();
		QTimer::singleShot(0, qApp, [this, guard] {
			if (guard && guard->handle()) {
				applyConfigure();
				this->window()->sendRecursiveExposeEvent();
			}
		});
		QTimer::singleShot(3000, qApp, [first] { delete first; });
	}
	~LockSurface() override { destroy(); }
	bool isExposed() const override { return m_ready; }
	void applyConfigure() override { window()->resizeFromApplyConfigure(m_size); }

protected:
	void ext_session_lock_surface_v1_configure(uint32_t serial, uint32_t width, uint32_t height) override
	{
		ack_configure(serial);
		m_size = QSize(width, height);
		m_ready = true;
		if (m_made)
			window()->applyConfigureWhenPossible();
	}

private:
	QSize m_size;
	bool m_ready = false, m_made = false;
};

class LockShell : public QWaylandShellIntegrationTemplate<LockShell>, public QtWayland::ext_session_lock_manager_v1
{
public:
	LockShell() : QWaylandShellIntegrationTemplate(1) {}
	QWaylandShellSurface *createShellSurface(QWaylandWindow *window) override { return new LockSurface(window); }
};

static LockShell *shell = nullptr;

Locker *Locker::instance()
{
	static Locker *locker = new Locker;
	return locker;
}

Locker *Locker::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

bool Locker::lock()
{
	if (running)
		return true;
	shell = new LockShell;
	if (!shell->initialize(nullptr))
		return false;
	running = new LockLink(shell->lock());
	return true;
}

void Locker::unlock()
{
	if (!running || !m_locked)
		return;
	running->unlock_and_destroy();
	m_locked = false;
	if (auto *wayland = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>())
		wl_display_roundtrip(wayland->display());
	emit changed();
}

QString Waiting::path()
{
	const QString folder = qEnvironmentVariable("XDG_RUNTIME_DIR") + "/maxos-lock";
	QDir().mkpath(folder);
	return folder + "/messages.json";
}

Waiting::Waiting()
{
	m_watch.addPath(QFileInfo(path()).path());
	connect(&m_watch, &QFileSystemWatcher::directoryChanged, this, &Waiting::read);
	read();
}

void Waiting::read()
{
	QFile file(path());
	const QVariantList list = file.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(file.readAll()).array().toVariantList() : QVariantList();
	if (list != m_list) {
		m_list = list;
		emit changed();
	}
}

LockWindow::LockWindow(QWindow *parent) : QQuickWindow(parent)
{
	setFlags(Qt::FramelessWindowHint);
}

void LockWindow::setDisplay(QScreen *screen)
{
	if (screen && screen != QQuickWindow::screen()) {
		setScreen(screen);
		emit displayChanged();
	}
}

void LockWindow::componentComplete()
{
	if (!running)
		return;
	if (screen())
		resize(screen()->size());
	create();
	if (auto *window = dynamic_cast<QWaylandWindow *>(handle()))
		window->setShellIntegration(shell);
	setVisible(true);
}
