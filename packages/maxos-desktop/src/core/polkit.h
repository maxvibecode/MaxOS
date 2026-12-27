// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDBusContext>
#include <QDBusMessage>
#include <QObject>
#include <QProcess>
#include <QVariantMap>
#include "qml.h"

struct Identity
{
	QString kind;
	QVariantMap details;
};
Q_DECLARE_METATYPE(Identity)

/*
 * Asks for a password when something needs administrator rights. The password goes
 * straight to polkit's own checker; nothing here decides if it is right.
 */
class AuthAgent : public QObject, protected QDBusContext
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_CLASSINFO("D-Bus Interface", "org.freedesktop.PolicyKit1.AuthenticationAgent")
	Q_PROPERTY(bool active MEMBER m_active NOTIFY changed)
	Q_PROPERTY(bool busy MEMBER m_busy NOTIFY changed)
	Q_PROPERTY(QString message MEMBER m_message NOTIFY changed)
	Q_PROPERTY(QString icon MEMBER m_icon NOTIFY changed)
	Q_PROPERTY(QString action MEMBER m_action NOTIFY changed)
	Q_PROPERTY(QString program MEMBER m_program NOTIFY changed)
	Q_PROPERTY(QString prompt MEMBER m_prompt NOTIFY changed)
	Q_PROPERTY(bool visibleAnswer MEMBER m_echo NOTIFY changed)
	Q_PROPERTY(QString error MEMBER m_error NOTIFY changed)
	Q_PROPERTY(QStringList users MEMBER m_users NOTIFY changed)
	Q_PROPERTY(QString user MEMBER m_user WRITE setUser NOTIFY changed)

public:
	static AuthAgent *instance();
	static AuthAgent *create(QQmlEngine *, QJSEngine *);
	void start();
	void setUser(const QString &user);
	Q_INVOKABLE void answer(const QString &text);
	Q_INVOKABLE void cancel();

public slots:
	Q_SCRIPTABLE void BeginAuthentication(const QString &action, const QString &message, const QString &icon,
		const QMap<QString, QString> &details, const QString &cookie, const QList<Identity> &identities);
	Q_SCRIPTABLE void CancelAuthentication(const QString &cookie);

signals:
	void changed();

private:
	AuthAgent();
	struct Request
	{
		QDBusMessage call;
		QString action, message, icon, program, cookie;
		QStringList users;
	};
	bool fromPolkit() const;
	void next();
	void check();
	void read();
	void finish(bool good);
	QList<Request> m_queue;
	QProcess *m_helper = nullptr;
	QString m_message, m_icon, m_action, m_program, m_prompt, m_error, m_user;
	QStringList m_users;
	bool m_active = false, m_busy = false, m_echo = false;
	int m_tries = 0;
};
