// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDBusContext>
#include <QDBusServiceWatcher>
#include <QHash>
#include <QObject>
#include <QPointer>
#include <QTimer>
#include "qml.h"

class AppWindow;

/* What MaxOS does while someone plays: the game gets the processor and the disk first, the
 * computer runs at full power while it is plugged in, and the screen stays on even when only
 * a controller moves. Works for games from everywhere, because it goes by the window. */
class Games : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QString playing READ playing NOTIFY changed) // name of the game, or nothing

public:
	static Games *instance();
	static Games *create(QQmlEngine *, QJSEngine *);
	void start();
	QString playing() const { return m_name; }

signals:
	void changed();

private:
	Games() = default;
	static bool isGame(const AppWindow *window);
	void look();
	void begin(AppWindow *window);
	void end();
	void weigh(int weight);
	void power(bool on);
	QPointer<AppWindow> m_game;
	QString m_name, m_unit;
	uint m_cookie = 0;
	QTimer m_away;
	bool m_playing = false;
};

/* org.freedesktop.ScreenSaver and org.freedesktop.PowerManagement.Inhibit: programs that play
 * a film or show slides ask here that the screen stays on. */
class Awake : public QObject, protected QDBusContext
{
	Q_OBJECT
public:
	static Awake *instance();
	void start();
	uint add(const QString &who, const QString &why, const QString &client);
	void drop(uint cookie, const QString &client);
	QStringList reasons() const;

private:
	Awake() = default;
	struct Hold { QString who, why, client; };
	void tell();
	QHash<uint, Hold> m_holds;
	QDBusServiceWatcher m_clients;
	uint m_next = 1;
};

class ScreenSaverService : public QObject, protected QDBusContext
{
	Q_OBJECT
	Q_CLASSINFO("D-Bus Interface", "org.freedesktop.ScreenSaver")
public:
	ScreenSaverService();
signals:
	Q_SCRIPTABLE void ActiveChanged(bool active);
public slots:
	Q_SCRIPTABLE uint Inhibit(const QString &application, const QString &reason);
	Q_SCRIPTABLE void UnInhibit(uint cookie);
	Q_SCRIPTABLE void Lock();
	Q_SCRIPTABLE bool GetActive();
	Q_SCRIPTABLE void SimulateUserActivity() {}
};

class PowerInhibitService : public QObject, protected QDBusContext
{
	Q_OBJECT
	Q_CLASSINFO("D-Bus Interface", "org.freedesktop.PowerManagement.Inhibit")
public slots:
	Q_SCRIPTABLE uint Inhibit(const QString &application, const QString &reason);
	Q_SCRIPTABLE void UnInhibit(uint cookie);
	Q_SCRIPTABLE bool HasInhibit();
};
