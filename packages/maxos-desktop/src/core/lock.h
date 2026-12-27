// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QFileSystemWatcher>
#include <QQmlParserStatus>
#include <QQuickWindow>
#include <QScreen>
#include "qml.h"

/*
 * Locks the session. While it is locked the window manager shows nothing but our
 * windows, and it stays locked even if this program should end unexpectedly.
 */
class Locker : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(bool locked MEMBER m_locked NOTIFY changed)

public:
	static Locker *instance();
	static Locker *create(QQmlEngine *, QJSEngine *);
	Q_INVOKABLE bool lock();
	Q_INVOKABLE void unlock();

signals:
	void changed();
	void refused(); // another lock screen is there already

private:
	friend class LockLink;
	Locker() = default;
	bool m_locked = false;
};

/*
 * Messages that came while the screen was locked. The lock screen is a program of its own,
 * so the desktop writes them into a file, if this person wants to see them there.
 */
class Waiting : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QVariantList list MEMBER m_list NOTIFY changed)

public:
	static Waiting *create(QQmlEngine *, QJSEngine *) { return new Waiting; }
	static QString path();

signals:
	void changed();

private:
	Waiting();
	void read();
	QFileSystemWatcher m_watch;
	QVariantList m_list;
};

/* A window on the lock screen, one for each display */
class LockWindow : public QQuickWindow, public QQmlParserStatus
{
	Q_OBJECT
	QML_ELEMENT
	Q_INTERFACES(QQmlParserStatus)
	Q_PROPERTY(QScreen *display READ screen WRITE setDisplay NOTIFY displayChanged)

public:
	explicit LockWindow(QWindow *parent = nullptr);
	void setDisplay(QScreen *screen);
	void classBegin() override {}
	void componentComplete() override;

signals:
	void displayChanged();
};
