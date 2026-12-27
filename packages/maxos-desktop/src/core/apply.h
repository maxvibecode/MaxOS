// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QHash>
#include <QObject>
#include <QTimer>

/*
 * Carries the look and the settings over to everything that is not drawn by
 * MaxOS itself: window title bars, shortcuts, GTK and Qt programs, the terminal.
 * Only the desktop shell does this.
 */
class SystemLook : public QObject
{
	Q_OBJECT
public:
	static SystemLook *instance();
	void start();

	/* The defaults for new users, written while the package is built:
	 * DIR/wm for the window manager, DIR/themes/MaxOS for its title bars */
	static bool writeDefaults(const QString &dir);

private:
	explicit SystemLook(QObject *parent) : QObject(parent) {}
	void write();
	QTimer m_timer;
};
