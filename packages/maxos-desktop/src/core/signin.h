// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QJsonObject>
#include <QLocalSocket>
#include <QObject>
#include <QStringList>
#include "qml.h"

/* Checks the password of the person who is signed in, for the lock screen */
class Password : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(bool busy MEMBER m_busy NOTIFY busyChanged)
	Q_PROPERTY(QString service MEMBER m_service NOTIFY busyChanged)

public:
	using QObject::QObject;
	Q_INVOKABLE void check(const QString &password);

signals:
	void busyChanged();
	void accepted();
	void refused(const QString &message);

private:
	bool m_busy = false;
	QString m_service = "maxos-lock";
};

/* Talks to greetd, the service that starts sessions, for the sign-in screen */
class SignIn : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(bool busy MEMBER m_busy NOTIFY busyChanged)

public:
	explicit SignIn(QObject *parent = nullptr);
	Q_INVOKABLE void start(const QString &user, const QString &password, const QStringList &command);

signals:
	void busyChanged();
	void accepted(); // the session starts when this program ends
	void refused(const QString &message);

private:
	void send(const QJsonObject &message);
	void read();
	void fail(const QString &message);
	void setBusy(bool busy);
	QLocalSocket m_socket;
	QByteArray m_buffer;
	QString m_user, m_password, m_note;
	QStringList m_command;
	bool m_busy = false, m_starting = false;
};
