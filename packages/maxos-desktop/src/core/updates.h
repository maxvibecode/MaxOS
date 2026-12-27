// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QFileSystemWatcher>
#include <QObject>
#include <QTimer>
#include <QVariantMap>
#include "qml.h"

/* What the update service (maxos-update) is doing. It writes two files: one for the desktop, which
 * only changes when people should notice something, and one that changes all the time while it
 * works. Only Settings reads that one, and only while its page is open. */
class Updates : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(bool ready READ ready NOTIFY changed) // an update waits for the next start
	Q_PROPERTY(QVariantMap state READ state NOTIFY stateChanged)
	Q_PROPERTY(bool follow READ follow WRITE setFollow NOTIFY followChanged)

public:
	static Updates *instance();
	static Updates *create(QQmlEngine *, QJSEngine *);
	bool ready() const { return m_ready; }
	QVariantMap state() const { return m_state; }
	bool follow() const { return m_follow; }
	void setFollow(bool on);
	/* News that this person has not seen yet: { kind, id, time } or nothing */
	Q_INVOKABLE QVariantMap unseen();

signals:
	void changed();
	void stateChanged();
	void followChanged();

private:
	Updates();
	void look();
	void read();
	QFileSystemWatcher m_watcher;
	QTimer m_news, m_steps;
	QVariantMap m_last, m_state;
	bool m_ready = false, m_follow = false;
};
