// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QAbstractListModel>
#include <QDBusArgument>
#include <QDBusContext>
#include <QDateTime>
#include <QImage>
#include <QTimer>
#include "qml.h"

/* The notification service for all programs, and the list of what arrived */
class Notifications : public QAbstractListModel, protected QDBusContext
{
	Q_OBJECT
	Q_CLASSINFO("D-Bus Interface", "org.freedesktop.Notifications")
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(int count READ rowCount NOTIFY countChanged)
	Q_PROPERTY(int unseen MEMBER m_unseen NOTIFY countChanged)
	Q_PROPERTY(bool quiet READ quiet WRITE setQuiet NOTIFY quietChanged)

public:
	static Notifications *instance();
	static Notifications *create(QQmlEngine *, QJSEngine *);
	bool start(); // false if another service is running

	int rowCount(const QModelIndex &parent = {}) const override;
	QVariant data(const QModelIndex &index, int role) const override;
	QHash<int, QByteArray> roleNames() const override;

	bool quiet() const;
	void setQuiet(bool quiet);
	Q_INVOKABLE void dismiss(uint id);
	Q_INVOKABLE QStringList titles() const;
	Q_INVOKABLE void clear();
	Q_INVOKABLE void activate(uint id, const QString &action = "default");
	Q_INVOKABLE void hidePopup(uint id);
	Q_INVOKABLE void holdPopup(uint id, bool hold);
	Q_INVOKABLE void markSeen();
	/* A message from MaxOS itself. One that REPLACES an earlier one takes its place, and an urgent one stays until it is closed. */
	Q_INVOKABLE uint tell(const QString &title, const QString &text, const QString &icon = {}, const QVariantList &actions = {},
		const QString &picture = {}, uint replaces = 0, bool urgent = false);

public slots:
	Q_SCRIPTABLE uint Notify(const QString &app, uint replaces, const QString &icon, const QString &summary,
		const QString &body, const QStringList &actions, const QVariantMap &hints, int timeout);
	Q_SCRIPTABLE void CloseNotification(uint id);
	Q_SCRIPTABLE QStringList GetCapabilities();
	Q_SCRIPTABLE void GetServerInformation();

signals:
	Q_SCRIPTABLE void NotificationClosed(uint id, uint reason);
	Q_SCRIPTABLE void ActionInvoked(uint id, const QString &action);
	Q_SCRIPTABLE void ActivationToken(uint id, const QString &token);
	void countChanged();
	void quietChanged();
	void arrived(uint id, bool important, const QString &sound);
	void ownAction(const QString &action);

private:
	struct Note
	{
		uint id;
		QString app, appIcon, title, body, desktop;
		QImage image;
		QStringList actions; // key, label, key, label ...
		QDateTime time;
		int urgency = 1;
		bool popup = true, transient = false, own = false, resident = false;
		qint64 hideAt = 0;
		int progress = -1;
	};
	Notifications();
	int find(uint id) const;
	void close(uint id, uint reason);
	void changedAt(int row);
	void tick();
	void share();
	QList<Note> m_notes; // newest first
	QDateTime m_lockedAt;
	QTimer m_share;
	QTimer m_tick;
	uint m_next = 1;
	uint m_held = 0;
	int m_unseen = 0;
};
