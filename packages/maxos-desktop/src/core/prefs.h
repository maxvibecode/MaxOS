// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QFileSystemWatcher>
#include <QJsonObject>
#include <QObject>
#include <QTimer>
#include <QVariant>
#include "qml.h"

/* Everything a person can set that is not part of the look: ~/.config/maxos/settings.json */
class Prefs : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	/* Use in bindings: (Prefs.revision, Prefs.get("a.b", false)) */
	Q_PROPERTY(int revision READ revision NOTIFY changed)

public:
	static Prefs *instance();
	static Prefs *create(QQmlEngine *, QJSEngine *);

	int revision() const { return m_revision; }
	Q_INVOKABLE QVariant get(const QString &path, const QVariant &fallback = {}) const;
	Q_INVOKABLE void set(const QString &path, const QVariant &value);
	static QJsonValue json(const QVariant &value);

signals:
	void changed();

private:
	explicit Prefs(QObject *parent);
	void reload();

	QJsonObject m_document;
	QFileSystemWatcher m_watcher;
	QTimer m_timer;
	int m_revision = 0;
};
