// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "qwayland-maxos-shell-v1.h"
#include <QRect>
#include "qml.h"
#include <QtWaylandClient/QWaylandClientExtension>

struct zwlr_foreign_toplevel_handle_v1;
Q_DECLARE_OPAQUE_POINTER(::zwlr_foreign_toplevel_handle_v1 *)

/* The private link to the window manager, see protocols/maxos-shell-v1.xml */
class ShellLink : public QWaylandClientExtensionTemplate<ShellLink>, public QtWayland::maxos_shell_manager_v1
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QString keyboardLayout MEMBER m_layout NOTIFY keyboardLayoutChanged)
	Q_PROPERTY(int keyboardLayouts MEMBER m_layouts NOTIFY keyboardLayoutChanged)
	Q_PROPERTY(int keyboardLayoutIndex MEMBER m_layoutIndex NOTIFY keyboardLayoutChanged)

public:
	static ShellLink *instance();
	static ShellLink *create(QQmlEngine *, QJSEngine *);

	/* Start receiving the shell's events */
	void listen();
	/* Places are fractions of the free area, 0 to 1 */
	Q_INVOKABLE void snap(qreal x, qreal y, qreal width, qreal height);
	Q_INVOKABLE void snapActive(qreal x, qreal y, qreal width, qreal height);
	Q_INVOKABLE void setKeyboardLayout(int index);
	/* Virtual desktops: ask where all windows are, and move one */
	void listWindows();
	/* Answered with windowPlace for each visible window */
	void listPlaces();
	void moveWindow(struct ::zwlr_foreign_toplevel_handle_v1 *window, int index);
	/* While snapped() is sent: windows that are already part of the layout */
	const QList<struct ::zwlr_foreign_toplevel_handle_v1 *> &beside() const { return m_beside; }

signals:
	void action(const QString &name);
	void snapMenu(const QString &output, const QRect &button);
	void snapMenuCancelled();
	/* FREE is empty when no place is left */
	void snapped(const QString &output, const QRectF &free);
	void keyboardLayoutChanged();
	void outsidePressed();
	/* On a computer without a keyboard: somebody tapped into a text field, or left it */
	void textWanted(bool wanted);
	void windowPlace(const QString &output, const QRect &place);
	void windowWorkspace(struct ::zwlr_foreign_toplevel_handle_v1 *window, int index);
	void windowProcess(struct ::zwlr_foreign_toplevel_handle_v1 *window, int pid);
	void windowIcon(struct ::zwlr_foreign_toplevel_handle_v1 *window, const QImage &picture);
	/* A window in the background wants to be noticed */
	void windowAttention(struct ::zwlr_foreign_toplevel_handle_v1 *window, bool on);

private:
	ShellLink();
	class Events;
	Events *m_events = nullptr;
	QString m_layout;
	int m_layouts = 0, m_layoutIndex = 0;
	QList<struct ::zwlr_foreign_toplevel_handle_v1 *> m_beside;
};

/* Asks the window manager to bring a window of this program to the front. Qt only asks for programs
   that the person has used already. */
class QWindow;
void bringForward(QWindow *window);
