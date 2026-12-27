// SPDX-License-Identifier: GPL-3.0-or-later
#include "windows.h"
#include "apps.h"
#include "prefs.h"
#include "shelllink.h"

#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QGuiApplication>
#include <QPainter>
#include <QPainterPath>
#include <QQmlEngine>
#include <QQuickWindow>
#include <QSGImageNode>
#include <QScreen>
#include <QStandardPaths>
#include <QtWaylandClient/private/qwaylanddisplay_p.h>
#include <QtWaylandClient/private/qwaylandintegration_p.h>
#include <QtWaylandClient/private/qwaylandscreen_p.h>
#include <QtWaylandClient/private/qwaylandshmbackingstore_p.h>
#include <qpa/qplatformwindow_p.h>

/* --- Windows ---------------------------------------------------------------- */

AppWindow::AppWindow(Windows *windows, struct ::zwlr_foreign_toplevel_handle_v1 *handle, quint64 number)
	: QObject(windows), QtWayland::zwlr_foreign_toplevel_handle_v1(handle), m_windows(windows), m_number(number)
{
}

AppWindow::~AppWindow()
{
	destroy();
}

QString AppWindow::app() const
{
	const App *app = Apps::instance()->match(m_appId);
	return app ? app->id : m_appId;
}

QString AppWindow::appName() const
{
	const App *app = Apps::instance()->match(m_appId);
	return app ? app->name : m_title.isEmpty() ? m_appId : m_title;
}

QString AppWindow::icon() const
{
	const App *app = Apps::instance()->match(m_appId);
	if (app && !app->icon.isEmpty())
		return app->icon;
	if (!m_picture.isEmpty())
		return m_picture;
	return m_appId.isEmpty() ? QStringLiteral("org.maxos.App") : m_appId;
}

/* Setups and other programs without an entry in the Start menu bring their icon with the window.
 * Everything that shows icons takes file names, so it becomes a file for this session. */
void AppWindow::setPicture(const QImage &picture)
{
	const QString folder = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation) + "/maxos/icons";
	const QByteArrayView pixels(picture.constBits(), picture.sizeInBytes());
	const QString path = folder + '/' + QString::fromLatin1(QCryptographicHash::hash(pixels, QCryptographicHash::Sha1).toHex().left(20)) + ".png";
	if (!QFile::exists(path) && (!QDir().mkpath(folder) || !picture.save(path, "PNG", 80)))
		return;
	m_picture = path;
}

void AppWindow::focus()
{
	auto *wayland = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
	if (m_minimized)
		unset_minimized();
	if (wayland)
		activate(wayland->lastInputSeat() ? wayland->lastInputSeat() : wayland->seat());
}

void AppWindow::minimize(bool on)
{
	on ? set_minimized() : unset_minimized();
}

void AppWindow::maximize(bool on)
{
	on ? set_maximized() : unset_maximized();
}

void AppWindow::moveTo(int workspace)
{
	ShellLink::instance()->moveWindow(object(), workspace);
}

void AppWindow::setFullscreen(bool on)
{
	on ? set_fullscreen(nullptr) : unset_fullscreen();
}

void AppWindow::setButton(QQuickItem *item)
{
	if (!item || !item->window())
		return;
	auto *window = item->window()->nativeInterface<QNativeInterface::Private::QWaylandWindow>();
	if (!window || !window->surface())
		return;
	const QRect r = item->mapRectToScene(item->boundingRect()).toRect();
	set_rectangle(window->surface(), r.x(), r.y(), r.width(), r.height());
}

static QString outputName(struct ::wl_output *output)
{
	for (QScreen *screen : QGuiApplication::screens()) {
		auto *s = screen->nativeInterface<QNativeInterface::QWaylandScreen>(); // none while no display is there and Qt has a stand-in
		if (s && s->output() == output)
			return screen->name();
	}
	return {};
}

void AppWindow::zwlr_foreign_toplevel_handle_v1_output_enter(struct ::wl_output *output)
{
	if (output && !m_places.contains(output))
		m_places << output;
	namePlaces();
}

/* A display that has just come back tells about its windows before Qt knows its name */
bool AppWindow::namePlaces()
{
	QStringList names;
	for (struct ::wl_output *output : std::as_const(m_places))
		if (const QString name = outputName(output); !name.isEmpty() && !names.contains(name))
			names << name;
	if (names == m_outputs)
		return false;
	m_outputs = names;
	return true;
}

void AppWindow::zwlr_foreign_toplevel_handle_v1_output_leave(struct ::wl_output *output)
{
	m_places.removeAll(output);
	namePlaces();
}

void AppWindow::zwlr_foreign_toplevel_handle_v1_state(wl_array *array)
{
	const bool wasActive = m_active;
	m_active = m_minimized = m_maximized = m_fullscreen = false;
	const auto *states = static_cast<const uint32_t *>(array->data);
	for (size_t i = 0; i < array->size / sizeof(uint32_t); i++) {
		switch (states[i]) {
		case state_activated: m_active = true; break;
		case state_minimized: m_minimized = true; break;
		case state_maximized: m_maximized = true; break;
		case state_fullscreen: m_fullscreen = true; break;
		}
	}
	if (m_active && !wasActive)
		m_lastUsed = m_windows->nextUse();
	m_attention = m_attention && !m_active;
}

void AppWindow::zwlr_foreign_toplevel_handle_v1_done()
{
	if (!m_ready) {
		m_ready = true;
		if (!m_lastUsed)
			m_lastUsed = m_windows->nextUse();
		m_windows->appear(this);
	}
	emit changed();
	m_windows->update();
}

void AppWindow::zwlr_foreign_toplevel_handle_v1_closed()
{
	m_windows->vanish(this);
	deleteLater();
}

Windows *Windows::instance()
{
	static Windows *windows = new Windows;
	return windows;
}

Windows *Windows::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Windows::Windows() : QWaylandClientExtensionTemplate(3)
{
	m_changed.setSingleShot(true);
	m_changed.setInterval(0);
	connect(&m_changed, &QTimer::timeout, this, &Windows::changed);
	connect(Apps::instance(), &Apps::changed, &m_changed, qOverload<>(&QTimer::start));
	auto named = [this] {
		for (AppWindow *w : std::as_const(m_all))
			if (w->namePlaces())
				emit w->changed();
	};
	connect(qGuiApp, &QGuiApplication::screenAdded, this, named, Qt::QueuedConnection);
	connect(qGuiApp, &QGuiApplication::screenRemoved, this, named, Qt::QueuedConnection);
	connect(ShellLink::instance(), &ShellLink::windowWorkspace, this, [this](struct ::zwlr_foreign_toplevel_handle_v1 *handle, int index) {
		for (AppWindow *w : std::as_const(m_all))
			if (w->object() == handle) {
				w->setWorkspace(index);
				emit w->changed();
				update();
			}
	});
	connect(ShellLink::instance(), &ShellLink::windowProcess, this, [this](struct ::zwlr_foreign_toplevel_handle_v1 *handle, int pid) {
		for (AppWindow *w : std::as_const(m_all))
			if (w->object() == handle)
				w->setProcess(pid);
	});
	connect(ShellLink::instance(), &ShellLink::windowIcon, this, [this](struct ::zwlr_foreign_toplevel_handle_v1 *handle, const QImage &picture) {
		for (AppWindow *w : std::as_const(m_all))
			if (w->object() == handle) {
				w->setPicture(picture);
				emit w->changed();
				update();
			}
	});
	connect(ShellLink::instance(), &ShellLink::windowAttention, this, [this](struct ::zwlr_foreign_toplevel_handle_v1 *handle, bool on) {
		for (AppWindow *w : std::as_const(m_all))
			if (w->object() == handle) {
				w->setAttention(on);
				emit w->changed();
				update();
			}
	});
	connect(Workspaces::instance(), &Workspaces::changed, this, &Windows::update);
	initialize();
	ShellLink::instance()->listWindows();
}

void Windows::zwlr_foreign_toplevel_manager_v1_toplevel(struct ::zwlr_foreign_toplevel_handle_v1 *handle)
{
	auto *window = new AppWindow(this, handle, m_count++);
	QQmlEngine::setObjectOwnership(window, QQmlEngine::CppOwnership);
	m_all << window;
}

void Windows::appear(AppWindow *window)
{
	m_windows << window;
	emit opened(window);
}

void Windows::vanish(AppWindow *window)
{
	m_all.removeAll(window);
	m_windows.removeAll(window);
	emit closed(window);
	update();
}

void Windows::update()
{
	m_changed.start();
}

QList<AppWindow *> Windows::list() const
{
	QList<AppWindow *> list = m_windows;
	std::stable_sort(list.begin(), list.end(), [](AppWindow *a, AppWindow *b) { return a->lastUsed() > b->lastUsed(); });
	return list;
}

AppWindow *Windows::active() const
{
	for (AppWindow *w : m_windows)
		if (w->isActive() && !w->isMinimized())
			return w;
	return nullptr;
}

QList<AppWindow *> Windows::children(const AppWindow *window) const
{
	QList<AppWindow *> out;
	for (AppWindow *w : m_windows)
		if (w != window && w->parentHandle() == window->object())
			out << w;
	return out;
}

bool AppWindow::inFront() const
{
	if (m_active)
		return !m_minimized;
	const QList<AppWindow *> dialogs = m_windows->children(this);
	return std::any_of(dialogs.begin(), dialogs.end(), [](const AppWindow *w) { return w->inFront(); });
}

QVariantList Windows::beside() const
{
	QVariantList out;
	for (AppWindow *w : list())
		if (ShellLink::instance()->beside().contains(w->object()))
			out << QVariant::fromValue(w);
	return out;
}

QList<AppWindow *> Windows::shownHere() const
{
	QList<AppWindow *> shown;
	const int here = Workspaces::instance()->current();
	for (AppWindow *w : list())
		if (!w->isMinimized() && (w->workspace() < 0 || w->workspace() == here))
			shown << w;
	return shown;
}

bool Windows::showDesktop(bool on)
{
	const bool shown = !shownHere().isEmpty();
	const bool away = std::any_of(m_hidden.cbegin(), m_hidden.cend(), [](const QPointer<AppWindow> &w) { return !w.isNull(); });
	if (on ? !shown : shown || !away)
		return false;
	toggleDesktop();
	return true;
}

void Windows::toggleDesktop()
{
	const QList<AppWindow *> shown = shownHere();
	if (!shown.isEmpty()) {
		m_hidden.clear();
		for (AppWindow *w : std::as_const(shown)) {
			m_hidden << w;
			w->minimize(true);
		}
		return;
	}
	for (int i = m_hidden.size() - 1; i >= 0; i--)
		if (m_hidden[i])
			i == 0 ? m_hidden[i]->focus() : m_hidden[i]->minimize(false);
	m_hidden.clear();
}

/* --- Taskbar buttons -------------------------------------------------------- */

Tasks::Tasks(QObject *parent) : QAbstractListModel(parent)
{
	connect(Windows::instance(), &Windows::changed, this, &Tasks::rebuild);
	connect(Prefs::instance(), &Prefs::changed, this, &Tasks::rebuild);
	connect(this, &Tasks::displayChanged, this, &Tasks::rebuild);
	rebuild();
}

void Tasks::setDisplay(const QString &display)
{
	if (display != m_display) {
		m_display = display;
		emit displayChanged();
	}
}

int Tasks::rowCount(const QModelIndex &parent) const
{
	return parent.isValid() ? 0 : m_entries.size();
}

enum { AppRole = Qt::UserRole, NameRole, IconRole, PinnedRole, WindowsRole, ActiveRole, OpenRole };

QHash<int, QByteArray> Tasks::roleNames() const
{
	return { { AppRole, "app" }, { NameRole, "name" }, { IconRole, "icon" }, { PinnedRole, "pinned" },
		{ WindowsRole, "windows" }, { ActiveRole, "active" }, { OpenRole, "open" } };
}

QVariant Tasks::data(const QModelIndex &index, int role) const
{
	if (!index.isValid() || index.row() >= m_entries.size())
		return {};
	const Entry &e = m_entries[index.row()];
	switch (role) {
	case AppRole: return e.app;
	case NameRole: return e.name;
	case IconRole: return e.icon;
	case PinnedRole: return e.pinned;
	case OpenRole: return int(e.windows.size());
	case WindowsRole: {
		QList<QObject *> list;
		for (const auto &w : e.windows)
			if (w)
				list << w;
		return QVariant::fromValue(list);
	}
	case ActiveRole:
		for (const auto &w : e.windows)
			if (w && w->inFront())
				return true;
		return false;
	}
	return {};
}

void Tasks::rebuild()
{
	QList<Entry> wanted;
	const QStringList pins = Prefs::instance()->get("taskbar.pinned").toStringList();
	for (const QString &id : pins) {
		if (const App *app = Apps::instance()->find(id))
			wanted << Entry { app->id, app->name, app->icon, true, {} };
	}
	/* Keep the order of running programs as they are now */
	QStringList order;
	for (const Entry &e : std::as_const(m_entries))
		if (!e.pinned && !pins.contains(e.app))
			order << e.app;
	for (const QString &app : std::as_const(order))
		wanted << Entry { app, {}, {}, false, {} };

	QList<AppWindow *> windows = Windows::instance()->list();
	std::sort(windows.begin(), windows.end(), [](AppWindow *a, AppWindow *b) { return a->number() < b->number(); });
	const bool allDesktops = Prefs::instance()->get("taskbar.allDesktops", false).toBool();
	const int here = Workspaces::instance()->current();
	for (AppWindow *w : std::as_const(windows)) {
		if (!allDesktops && w->workspace() >= 0 && w->workspace() != here && !w->attention())
			continue;
		if (w->isChild() || (!m_display.isEmpty() && !w->property("displays").toStringList().contains(m_display)
				&& !w->isMinimized()))
			continue;
		const QString app = w->app();
		auto it = std::find_if(wanted.begin(), wanted.end(), [&](const Entry &e) { return e.app == app; });
		if (it == wanted.end()) {
			wanted << Entry { app, {}, {}, false, {} };
			it = wanted.end() - 1;
		}
		if (it->name.isEmpty()) {
			it->name = w->appName();
			it->icon = w->icon();
		}
		it->windows << w;
	}
	wanted.removeIf([](const Entry &e) { return !e.pinned && e.windows.isEmpty(); });

	/* Tell views only what is different, so buttons can animate */
	const int before = m_entries.size();
	for (int i = m_entries.size() - 1; i >= 0; i--) {
		const bool stays = std::any_of(wanted.begin(), wanted.end(), [&](const Entry &e) { return e.app == m_entries[i].app; });
		if (!stays) {
			beginRemoveRows({}, i, i);
			m_entries.removeAt(i);
			endRemoveRows();
		}
	}
	for (int i = 0; i < wanted.size(); i++) {
		int at = -1;
		for (int j = i; j < m_entries.size(); j++)
			if (m_entries[j].app == wanted[i].app)
				at = j;
		if (at < 0) {
			beginInsertRows({}, i, i);
			m_entries.insert(i, wanted[i]);
			endInsertRows();
			continue;
		}
		if (at != i) {
			beginMoveRows({}, at, at, {}, i);
			m_entries.move(at, i);
			endMoveRows();
		}
		m_entries[i] = wanted[i];
		emit dataChanged(index(i), index(i));
	}
	if (before != m_entries.size())
		emit countChanged();
}

void Tasks::savePins()
{
	QStringList pins;
	for (const Entry &e : std::as_const(m_entries))
		if (e.pinned)
			pins << e.app;
	Prefs::instance()->set("taskbar.pinned", pins);
}

void Tasks::move(int from, int to)
{
	if (from == to || from < 0 || to < 0 || from >= m_entries.size() || to >= m_entries.size())
		return;
	beginMoveRows({}, from, from, {}, to > from ? to + 1 : to);
	m_entries.move(from, to);
	endMoveRows();
	savePins();
}

bool Tasks::pinned(const QString &app) const
{
	return Prefs::instance()->get("taskbar.pinned").toStringList().contains(app);
}

void Tasks::pin(const QString &app, bool on)
{
	QStringList pins = Prefs::instance()->get("taskbar.pinned").toStringList();
	pins.removeAll(app);
	if (on)
		pins << app;
	Prefs::instance()->set("taskbar.pinned", pins);
}

/* --- Virtual desktops ------------------------------------------------------- */

class Workspaces::Space : public QtWayland::ext_workspace_handle_v1
{
public:
	Space(Workspaces *spaces, struct ::ext_workspace_handle_v1 *handle)
		: QtWayland::ext_workspace_handle_v1(handle), q(spaces) {}
	QString name;
	bool active = false;

protected:
	void ext_workspace_handle_v1_name(const QString &n) override { name = n; }
	void ext_workspace_handle_v1_state(uint32_t state) override { active = state & state_active; }
	void ext_workspace_handle_v1_removed() override
	{
		q->m_spaces.removeAll(this);
		destroy();
		delete this;
	}

private:
	Workspaces *q;
};

Workspaces *Workspaces::instance()
{
	static Workspaces *spaces = new Workspaces;
	return spaces;
}

Workspaces *Workspaces::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Workspaces::Workspaces() : QWaylandClientExtensionTemplate(1)
{
	initialize();
}

void Workspaces::ext_workspace_manager_v1_workspace(struct ::ext_workspace_handle_v1 *workspace)
{
	m_spaces << new Space(this, workspace);
}

void Workspaces::ext_workspace_manager_v1_done()
{
	emit changed();
}

QStringList Workspaces::names() const
{
	QStringList names;
	for (const Space *s : m_spaces)
		names << s->name;
	return names;
}

int Workspaces::current() const
{
	for (int i = 0; i < m_spaces.size(); i++)
		if (m_spaces[i]->active)
			return i;
	return 0;
}

void Workspaces::activate(int index)
{
	if (index < 0 || index >= m_spaces.size())
		return;
	m_spaces[index]->activate();
	commit();
}

/* --- Window pictures -------------------------------------------------------- */

/* The capture protocol uses a second list of windows. Both lists come from the
 * same place in the window manager, so the n-th window is the same in both. */
class ToplevelHandle : public QtWayland::ext_foreign_toplevel_handle_v1
{
public:
	ToplevelHandle(ToplevelList *list, struct ::ext_foreign_toplevel_handle_v1 *handle, quint64 n)
		: QtWayland::ext_foreign_toplevel_handle_v1(handle), number(n), q(list) {}
	quint64 number;
	QString title, identifier;

protected:
	void ext_foreign_toplevel_handle_v1_title(const QString &t) override { title = t; }
	void ext_foreign_toplevel_handle_v1_identifier(const QString &i) override { identifier = i; }
	void ext_foreign_toplevel_handle_v1_closed() override;

private:
	ToplevelList *q;
};

class ToplevelList : public QWaylandClientExtensionTemplate<ToplevelList>, public QtWayland::ext_foreign_toplevel_list_v1
{
public:
	static ToplevelList *instance()
	{
		static ToplevelList *list = new ToplevelList;
		return list;
	}
	ToplevelHandle *find(quint64 number) const
	{
		for (ToplevelHandle *h : handles)
			if (h->number == number)
				return h;
		return nullptr;
	}
	QList<ToplevelHandle *> handles;

protected:
	void ext_foreign_toplevel_list_v1_toplevel(struct ::ext_foreign_toplevel_handle_v1 *handle) override
	{
		handles << new ToplevelHandle(this, handle, m_count++);
	}

private:
	ToplevelList() : QWaylandClientExtensionTemplate(1) { initialize(); }
	quint64 m_count = 0;
};

void ToplevelHandle::ext_foreign_toplevel_handle_v1_closed()
{
	q->handles.removeAll(this);
	destroy();
	delete this;
}

AppWindow *Windows::shared(const QString &identifier) const
{
	for (const ToplevelHandle *h : ToplevelList::instance()->handles)
		if (h->identifier == identifier)
			for (AppWindow *w : m_all)
				if (w->number() == h->number)
					return w;
	return nullptr;
}

class CaptureSources : public QWaylandClientExtensionTemplate<CaptureSources>,
	public QtWayland::ext_foreign_toplevel_image_capture_source_manager_v1
{
public:
	CaptureSources() : QWaylandClientExtensionTemplate(1) { initialize(); }
};

class CaptureManager : public QWaylandClientExtensionTemplate<CaptureManager>,
	public QtWayland::ext_image_copy_capture_manager_v1
{
public:
	CaptureManager() : QWaylandClientExtensionTemplate(1) { initialize(); }
};

/* Called at start, so that both lists begin counting together */
static CaptureManager *captureManager()
{
	static CaptureManager *manager = new CaptureManager;
	return manager;
}

static CaptureSources *captureSources()
{
	static CaptureSources *sources = new CaptureSources;
	return sources;
}

class OutputSources : public QWaylandClientExtensionTemplate<OutputSources>,
	public QtWayland::ext_output_image_capture_source_manager_v1
{
public:
	OutputSources() : QWaylandClientExtensionTemplate(1) { initialize(); }
};

/* A single picture; deletes itself when it is done */
class OnePicture : public QtWayland::ext_image_copy_capture_session_v1, public QtWayland::ext_image_copy_capture_frame_v1
{
public:
	OnePicture(struct ::ext_image_capture_source_v1 *source, bool pointer, std::function<void(QImage)> done)
		: m_source(source), m_done(done)
	{
		QtWayland::ext_image_copy_capture_session_v1::init(captureManager()->create_session(source,
			pointer ? QtWayland::ext_image_copy_capture_manager_v1::options_paint_cursors : 0));
	}
	~OnePicture() override
	{
		if (m_asked)
			QtWayland::ext_image_copy_capture_frame_v1::destroy();
		QtWayland::ext_image_copy_capture_session_v1::destroy();
		ext_image_capture_source_v1_destroy(m_source);
		delete m_buffer;
	}

protected:
	void ext_image_copy_capture_session_v1_buffer_size(uint32_t w, uint32_t h) override { m_size = QSize(w, h); }
	void ext_image_copy_capture_session_v1_done() override
	{
		if (m_asked || m_size.isEmpty())
			return;
		m_asked = true;
		m_buffer = new QtWaylandClient::QWaylandShmBuffer(QtWaylandClient::QWaylandIntegration::instance()->display(),
			m_size, QImage::Format_ARGB32_Premultiplied);
		QtWayland::ext_image_copy_capture_frame_v1::init(create_frame());
		attach_buffer(m_buffer->buffer());
		damage_buffer(0, 0, m_size.width(), m_size.height());
		capture();
	}
	void ext_image_copy_capture_session_v1_stopped() override { finish({}); }
	void ext_image_copy_capture_frame_v1_transform(uint32_t transform) override { m_transform = transform; }
	void ext_image_copy_capture_frame_v1_ready() override { finish(m_buffer->image()->copy()); }
	void ext_image_copy_capture_frame_v1_failed(uint32_t) override { finish({}); }

private:
	void finish(QImage image)
	{
		if (!image.isNull() && m_transform) {
			/* The display is turned: turn the picture back */
			QTransform turn;
			turn.rotate((m_transform & 3) * 90);
			if (m_transform & 4)
				turn.scale(-1, 1);
			image = image.transformed(turn);
		}
		/* Not from inside our own event */
		QTimer::singleShot(0, qApp, [this, image] {
			m_done(image);
			delete this;
		});
	}
	struct ::ext_image_capture_source_v1 *m_source;
	std::function<void(QImage)> m_done;
	QtWaylandClient::QWaylandShmBuffer *m_buffer = nullptr;
	QSize m_size;
	uint32_t m_transform = 0;
	bool m_asked = false;
};

void takePicture(QScreen *screen, bool pointer, std::function<void(QImage)> done)
{
	static OutputSources *sources = new OutputSources;
	auto *display = screen ? screen->nativeInterface<QNativeInterface::QWaylandScreen>() : nullptr;
	if (!display || !sources->isActive() || !captureManager()->isActive())
		done({});
	else
		new OnePicture(sources->create_source(display->output()), pointer, done);
}

void takePicture(AppWindow *window, std::function<void(QImage)> done)
{
	ToplevelHandle *handle = window ? ToplevelList::instance()->find(window->number()) : nullptr;
	if (!handle || !captureSources()->isActive() || !captureManager()->isActive())
		done({});
	else
		new OnePicture(captureSources()->create_source(handle->object()), false, done);
}

void prepareWindowPictures()
{
	ToplevelList::instance();
	Windows::instance();
}

class WindowPicture::Capture : public QtWayland::ext_image_copy_capture_session_v1
{
	/* One picture. The protocol wants a new object for each. */
	class Frame : public QtWayland::ext_image_copy_capture_frame_v1
	{
	public:
		Frame(Capture *capture, struct ::ext_image_copy_capture_frame_v1 *object)
			: QtWayland::ext_image_copy_capture_frame_v1(object), q(capture) {}
		~Frame() override { destroy(); }

	protected:
		void ext_image_copy_capture_frame_v1_ready() override { q->finished(true); }
		void ext_image_copy_capture_frame_v1_failed(uint32_t) override { q->finished(false); }

	private:
		Capture *q;
	};

public:
	Capture(WindowPicture *item, struct ::ext_image_copy_capture_session_v1 *session, struct ::ext_image_capture_source_v1 *source)
		: QtWayland::ext_image_copy_capture_session_v1(session), q(item), m_source(source)
	{
		m_next.setSingleShot(true);
		QObject::connect(&m_next, &QTimer::timeout, q, [this] { request(); });
	}
	~Capture() override
	{
		delete m_frame;
		destroy();
		ext_image_capture_source_v1_destroy(m_source);
		delete m_buffer;
	}

protected:
	void ext_image_copy_capture_session_v1_buffer_size(uint32_t w, uint32_t h) override { m_size = QSize(w, h); }
	void ext_image_copy_capture_session_v1_done() override { request(); }

private:
	void finished(bool good)
	{
		if (good && m_buffer)
			q->take(*m_buffer->image());
		delete m_frame;
		m_frame = nullptr;
		m_next.start(good ? 120 : 500); // about eight pictures a second are enough
	}
	void request()
	{
		if (m_size.isEmpty() || m_frame)
			return;
		if (!m_buffer || m_buffer->size() != m_size) {
			delete m_buffer;
			auto *display = ShellLink::instance()->integration()->display();
			m_buffer = new QtWaylandClient::QWaylandShmBuffer(display, m_size, QImage::Format_ARGB32_Premultiplied);
		}
		m_frame = new Frame(this, create_frame());
		m_frame->attach_buffer(m_buffer->buffer());
		m_frame->damage_buffer(0, 0, m_size.width(), m_size.height());
		m_frame->capture();
	}

	WindowPicture *q;
	struct ::ext_image_capture_source_v1 *m_source;
	QtWaylandClient::QWaylandShmBuffer *m_buffer = nullptr;
	Frame *m_frame = nullptr;
	QSize m_size;
	QTimer m_next;
};

WindowPicture::WindowPicture(QQuickItem *parent) : QQuickItem(parent)
{
	setFlag(ItemHasContents);
}

WindowPicture::~WindowPicture()
{
	stop();
}

void WindowPicture::setAppWindow(AppWindow *window)
{
	if (window == m_window)
		return;
	stop();
	m_window = window;
	m_picture = {};
	emit windowChanged();
	emit pictureChanged();
	start();
}

void WindowPicture::start()
{
	if (m_capture || !m_window || !window() || !isVisible())
		return;
	ToplevelHandle *handle = ToplevelList::instance()->find(m_window->number());
	if (!captureSources()->isActive() || !captureManager()->isActive() || !handle)
		return;
	auto *source = captureSources()->create_source(handle->object());
	m_capture = new Capture(this, captureManager()->create_session(source, 0), source);
}

void WindowPicture::stop()
{
	delete m_capture;
	m_capture = nullptr;
}

void WindowPicture::itemChange(ItemChange change, const ItemChangeData &data)
{
	if (change == ItemVisibleHasChanged || change == ItemSceneChange) {
		if (isVisible() && window())
			QMetaObject::invokeMethod(this, [this] { start(); }, Qt::QueuedConnection);
		else
			stop();
	}
	QQuickItem::itemChange(change, data);
}

void WindowPicture::take(const QImage &frame)
{
	const QSize before = m_size;
	m_size = frame.size();
	const qreal dpr = window() ? window()->effectiveDevicePixelRatio() : 1;
	const QSize room = (size() * dpr).toSize();
	if (room.isEmpty())
		return;
	QImage small = frame.scaled(room, Qt::KeepAspectRatio, Qt::SmoothTransformation)
		.convertToFormat(QImage::Format_ARGB32_Premultiplied);
	if (m_radius > 0) {
		QImage round(small.size(), QImage::Format_ARGB32_Premultiplied);
		round.fill(Qt::transparent);
		QPainter p(&round);
		p.setRenderHint(QPainter::Antialiasing);
		QPainterPath path;
		path.addRoundedRect(round.rect(), m_radius * dpr, m_radius * dpr);
		p.setClipPath(path);
		p.drawImage(0, 0, small);
		p.end();
		small = round;
	}
	const bool first = m_picture.isNull();
	m_picture = small;
	m_dirty = true;
	if (first || before != m_size)
		emit pictureChanged();
	update();
}

QSGNode *WindowPicture::updatePaintNode(QSGNode *old, UpdatePaintNodeData *)
{
	auto *node = static_cast<QSGImageNode *>(old);
	if (m_picture.isNull() || width() < 1 || height() < 1) {
		delete node;
		return nullptr;
	}
	if (m_dirty || !node) {
		if (!node) {
			node = window()->createImageNode();
			node->setOwnsTexture(true);
		}
		node->setTexture(window()->createTextureFromImage(m_picture, QQuickWindow::TextureHasAlphaChannel));
		m_dirty = false;
	}
	const QSizeF size = QSizeF(m_picture.size()) / window()->effectiveDevicePixelRatio();
	node->setRect(QRectF(QPointF(qRound((width() - size.width()) / 2), qRound((height() - size.height()) / 2)), size));
	node->setSourceRect(QRectF(QPointF(0, 0), m_picture.size()));
	return node;
}
