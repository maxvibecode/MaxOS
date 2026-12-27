// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "qwayland-ext-foreign-toplevel-list-v1.h"
#include "qwayland-ext-image-capture-source-v1.h"
#include "qwayland-ext-image-copy-capture-v1.h"
#include "qwayland-ext-workspace-v1.h"
#include "qwayland-wlr-foreign-toplevel-management-unstable-v1.h"

#include <QAbstractListModel>
#include <QElapsedTimer>
#include <QImage>
#include <functional>
#include <QPointer>
#include <QQuickItem>
#include <QTimer>
#include "qml.h"
#include <QtWaylandClient/QWaylandClientExtension>

class Windows;
class ToplevelList;

/* A window of any program */
class AppWindow : public QObject, public QtWayland::zwlr_foreign_toplevel_handle_v1
{
	Q_OBJECT
	QML_ELEMENT
	QML_UNCREATABLE("Comes from Windows")
	Q_PROPERTY(QString title MEMBER m_title NOTIFY changed)
	Q_PROPERTY(QString windowId MEMBER m_appId NOTIFY changed)
	Q_PROPERTY(QString app READ app NOTIFY changed)
	Q_PROPERTY(QString appName READ appName NOTIFY changed)
	Q_PROPERTY(QString icon READ icon NOTIFY changed)
	Q_PROPERTY(bool active MEMBER m_active NOTIFY changed)
	Q_PROPERTY(bool inFront READ inFront NOTIFY changed)
	Q_PROPERTY(bool minimized MEMBER m_minimized NOTIFY changed)
	Q_PROPERTY(bool maximized MEMBER m_maximized NOTIFY changed)
	Q_PROPERTY(bool fullscreen MEMBER m_fullscreen NOTIFY changed)
	Q_PROPERTY(bool attention READ attention NOTIFY changed) // it wants to be noticed
	Q_PROPERTY(QStringList displays MEMBER m_outputs NOTIFY changed)
	Q_PROPERTY(int workspace MEMBER m_workspace NOTIFY changed) // -1 while unknown

public:
	AppWindow(Windows *windows, struct ::zwlr_foreign_toplevel_handle_v1 *handle, quint64 number);
	~AppWindow() override;

	QString app() const;
	QString appName() const;
	QString icon() const;
	QString title() const { return m_title; }
	QString windowId() const { return m_appId; }
	bool isActive() const { return m_active; }
	bool isMinimized() const { return m_minimized; }
	bool ready() const { return m_ready; }
	bool isChild() const { return m_parent; }
	const struct ::zwlr_foreign_toplevel_handle_v1 *parentHandle() const { return m_parent; }
	/* This window or a dialog that belongs to it has the keyboard */
	bool inFront() const;
	quint64 number() const { return m_number; }
	quint64 lastUsed() const { return m_lastUsed; }

	Q_INVOKABLE void focus();
	Q_INVOKABLE void minimize(bool on = true);
	Q_INVOKABLE void maximize(bool on = true);
	Q_INVOKABLE void setFullscreen(bool on = true);
	Q_INVOKABLE void closeWindow() { close(); }
	Q_INVOKABLE void moveTo(int workspace);
	void setWorkspace(int workspace) { m_workspace = workspace; }
	bool namePlaces(); // true if it is on other displays now
	int workspace() const { return m_workspace; }
	void setProcess(int pid) { m_process = pid; }
	int process() const { return m_process; } // 0 while unknown
	void setPicture(const QImage &picture);
	bool attention() const { return m_attention; }
	void setAttention(bool on) { m_attention = on && !m_active; }
	/* Where the window's button is, for the minimize animation */
	Q_INVOKABLE void setButton(QQuickItem *item);

signals:
	void changed();

protected:
	void zwlr_foreign_toplevel_handle_v1_title(const QString &title) override { m_title = title; }
	void zwlr_foreign_toplevel_handle_v1_app_id(const QString &id) override { m_appId = id; }
	void zwlr_foreign_toplevel_handle_v1_output_enter(struct ::wl_output *output) override;
	void zwlr_foreign_toplevel_handle_v1_output_leave(struct ::wl_output *output) override;
	void zwlr_foreign_toplevel_handle_v1_state(wl_array *state) override;
	void zwlr_foreign_toplevel_handle_v1_done() override;
	void zwlr_foreign_toplevel_handle_v1_closed() override;
	void zwlr_foreign_toplevel_handle_v1_parent(struct ::zwlr_foreign_toplevel_handle_v1 *parent) override
	{
		m_parent = parent;
	}

private:
	Windows *m_windows;
	QString m_title, m_appId, m_picture;
	QStringList m_outputs;
	QList<struct ::wl_output *> m_places;
	bool m_active = false, m_minimized = false, m_maximized = false, m_fullscreen = false;
	bool m_ready = false, m_attention = false;
	struct ::zwlr_foreign_toplevel_handle_v1 *m_parent = nullptr;
	quint64 m_number, m_lastUsed = 0;
	int m_workspace = -1, m_process = 0;
};

class Windows : public QWaylandClientExtensionTemplate<Windows>, public QtWayland::zwlr_foreign_toplevel_manager_v1
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QList<AppWindow *> list READ list NOTIFY changed) // newest focus first
	Q_PROPERTY(AppWindow *active READ active NOTIFY changed)

public:
	static Windows *instance();
	static Windows *create(QQmlEngine *, QJSEngine *);
	QList<AppWindow *> list() const;
	AppWindow *active() const;
	/* Dialogs of this window */
	QList<AppWindow *> children(const AppWindow *window) const;
	/* Hide everything, or bring it back */
	/* While ShellLink.snapped is sent: the windows that are already part of the layout */
	Q_INVOKABLE QVariantList beside() const;
	Q_INVOKABLE void toggleDesktop();
	/* Puts the windows of this desktop away, or brings them back. False when there was nothing to do. */
	Q_INVOKABLE bool showDesktop(bool on);
	/* The window with this name in the list for screen sharing */
	Q_INVOKABLE AppWindow *shared(const QString &identifier) const;

	quint64 nextUse() { return ++m_use; }
	void appear(AppWindow *window);
	void vanish(AppWindow *window);
	void update();

signals:
	void changed();
	void opened(AppWindow *window);
	void closed(AppWindow *window);

protected:
	void zwlr_foreign_toplevel_manager_v1_toplevel(struct ::zwlr_foreign_toplevel_handle_v1 *toplevel) override;

private:
	Windows();
	QList<AppWindow *> m_windows, m_all; // the second one with those that have no title yet
	QList<QPointer<AppWindow>> m_hidden;
	QList<AppWindow *> shownHere() const;
	QTimer m_changed;
	quint64 m_count = 0, m_use = 0;
};

/* The taskbar's buttons: pinned programs, then other running ones */
class Tasks : public QAbstractListModel
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QString display MEMBER m_display WRITE setDisplay NOTIFY displayChanged) // only windows there, or all
	Q_PROPERTY(int count READ rowCount NOTIFY countChanged)

public:
	explicit Tasks(QObject *parent = nullptr);
	int rowCount(const QModelIndex &parent = {}) const override;
	QVariant data(const QModelIndex &index, int role) const override;
	QHash<int, QByteArray> roleNames() const override;
	void setDisplay(const QString &display);

	Q_INVOKABLE void move(int from, int to);
	Q_INVOKABLE void pin(const QString &app, bool on);
	Q_INVOKABLE bool pinned(const QString &app) const;

signals:
	void displayChanged();
	void countChanged();

private:
	struct Entry
	{
		QString app, name, icon;
		bool pinned = false;
		QList<QPointer<AppWindow>> windows;
		bool operator==(const Entry &) const = default;
	};
	void rebuild();
	void savePins();
	QList<Entry> m_entries;
	QString m_display;
};

class Workspaces : public QWaylandClientExtensionTemplate<Workspaces>, public QtWayland::ext_workspace_manager_v1
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QStringList names READ names NOTIFY changed)
	Q_PROPERTY(int current READ current NOTIFY changed)

public:
	static Workspaces *instance();
	static Workspaces *create(QQmlEngine *, QJSEngine *);
	QStringList names() const;
	int current() const;
	Q_INVOKABLE void activate(int index);

signals:
	void changed();

protected:
	void ext_workspace_manager_v1_workspace(struct ::ext_workspace_handle_v1 *workspace) override;
	void ext_workspace_manager_v1_done() override;

private:
	Workspaces();
	class Space;
	QList<Space *> m_spaces;
};

/* A small moving picture of a window */
class WindowPicture : public QQuickItem
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(AppWindow *window READ appWindow WRITE setAppWindow NOTIFY windowChanged)
	Q_PROPERTY(bool available READ available NOTIFY pictureChanged)
	Q_PROPERTY(qreal ratio READ ratio NOTIFY pictureChanged)
	Q_PROPERTY(int radius MEMBER m_radius NOTIFY windowChanged)

public:
	explicit WindowPicture(QQuickItem *parent = nullptr);
	~WindowPicture() override;
	AppWindow *appWindow() const { return m_window; }
	void setAppWindow(AppWindow *window);
	bool available() const { return !m_picture.isNull(); }
	qreal ratio() const { return m_size.isEmpty() ? 16. / 10 : qreal(m_size.width()) / m_size.height(); }

signals:
	void windowChanged();
	void pictureChanged();

protected:
	QSGNode *updatePaintNode(QSGNode *node, UpdatePaintNodeData *) override;
	void itemChange(ItemChange change, const ItemChangeData &data) override;

private:
	class Capture;
	void start();
	void stop();
	void take(const QImage &frame);

	QPointer<AppWindow> m_window;
	Capture *m_capture = nullptr;
	QImage m_picture;
	QSize m_size;
	int m_radius = 0;
	bool m_dirty = false;
};

/* Picture of a whole display or of one window; empty when that is not possible */
void takePicture(QScreen *screen, bool pointer, std::function<void(QImage)> done);
void takePicture(AppWindow *window, std::function<void(QImage)> done);
