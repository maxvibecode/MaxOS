// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDBusContext>
#include <QElapsedTimer>
#include <QHash>
#include <QObject>
#include <QVariant>
#include "qml.h"

/* The music or video that is playing, in any program (MPRIS) */
class Media : public QObject, protected QDBusContext
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(bool available READ available NOTIFY changed)
	Q_PROPERTY(bool playing READ playing NOTIFY changed)
	Q_PROPERTY(QString title READ title NOTIFY changed)
	Q_PROPERTY(QString artist READ artist NOTIFY changed)
	Q_PROPERTY(QString cover READ cover NOTIFY changed)

public:
	static Media *instance();
	static Media *create(QQmlEngine *, QJSEngine *);
	bool available() const { return !current().title.isEmpty(); }
	bool playing() const { return current().playing; }
	QString title() const { return current().title; }
	QString artist() const { return current().artist; }
	QString cover() const { return current().cover; }
	Q_INVOKABLE void toggle() { call("PlayPause"); }
	Q_INVOKABLE void next() { call("Next"); }
	Q_INVOKABLE void previous() { call("Previous"); }
	Q_INVOKABLE void stop() { call("Stop"); }

signals:
	void changed();

private slots:
	void ownerChanged(const QString &name, const QString &before, const QString &after);
	void propertiesChanged(const QString &interface, const QVariantMap &values, const QStringList &);

private:
	struct Player
	{
		QString title, artist, cover, name;
		bool playing = false;
		quint64 used = 0;
	};
	Media();
	void add(const QString &service);
	void take(const QString &owner, const QVariantMap &values);
	void call(const char *method);
	Player current() const;
	QString currentService() const;
	QHash<QString, Player> m_players; // by unique bus name
	quint64 m_count = 0;
};

/* Short sounds of the desktop */
class Sounds : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON

public:
	using QObject::QObject;
	Q_INVOKABLE void play(const QString &name);
	Q_INVOKABLE static QString find(const QString &name);

private:
	QElapsedTimer m_last;
	QString m_lastName;
};
