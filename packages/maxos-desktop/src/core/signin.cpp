// SPDX-License-Identifier: GPL-3.0-or-later
#include "signin.h"

#include <QFutureWatcher>
#include <QJsonArray>
#include <QJsonDocument>
#include <QtConcurrentRun>
#include <cstdlib>
#include <cstring>
#include <pwd.h>
#include <security/pam_appl.h>
#include <unistd.h>

struct Talk
{
	QByteArray password, message;
};

static int answer(int count, const pam_message **messages, pam_response **replies, void *data)
{
	auto *talk = static_cast<Talk *>(data);
	auto *list = static_cast<pam_response *>(calloc(count, sizeof(pam_response)));
	if (!list)
		return PAM_BUF_ERR;
	for (int i = 0; i < count; i++) {
		if (messages[i]->msg_style == PAM_PROMPT_ECHO_OFF)
			list[i].resp = strdup(talk->password.constData());
		else if (messages[i]->msg_style == PAM_ERROR_MSG || messages[i]->msg_style == PAM_TEXT_INFO)
			talk->message = messages[i]->msg;
	}
	*replies = list;
	return PAM_SUCCESS;
}

void Password::check(const QString &password)
{
	if (m_busy)
		return;
	m_busy = true;
	emit busyChanged();
	const passwd *user = getpwuid(getuid());
	const QByteArray name = user ? user->pw_name : "", service = m_service.toUtf8(), secret = password.toUtf8();
	QtConcurrent::run([name, service, secret]() -> std::pair<int, QString> {
		Talk talk { secret, {} };
		const pam_conv conversation { answer, &talk };
		pam_handle_t *pam = nullptr;
		int result = pam_start(service.constData(), name.constData(), &conversation, &pam);
		if (result == PAM_SUCCESS)
			result = pam_authenticate(pam, 0);
		if (result == PAM_SUCCESS)
			pam_setcred(pam, PAM_REFRESH_CRED); // keeps network sign-ins and keyrings fresh
		if (pam)
			pam_end(pam, result);
		explicit_bzero(talk.password.data(), talk.password.size());
		return { result, QString::fromUtf8(talk.message) };
	}).then(this, [this](const std::pair<int, QString> &result) {
		m_busy = false;
		emit busyChanged();
		if (result.first == PAM_SUCCESS)
			emit accepted();
		else
			emit refused(result.second);
	});
}

/* --- greetd ----------------------------------------------------------------- */

SignIn::SignIn(QObject *parent) : QObject(parent)
{
	connect(&m_socket, &QLocalSocket::connected, this, [this] {
		send({ { "type", "create_session" }, { "username", m_user } });
	});
	connect(&m_socket, &QLocalSocket::readyRead, this, &SignIn::read);
	connect(&m_socket, &QLocalSocket::errorOccurred, this, [this] {
		if (m_busy && !m_starting)
			fail(tr("The sign-in service does not answer."));
	});
}

void SignIn::setBusy(bool busy)
{
	if (busy == m_busy)
		return;
	m_busy = busy;
	emit busyChanged();
}

void SignIn::start(const QString &user, const QString &password, const QStringList &command)
{
	if (m_busy)
		return;
	setBusy(true);
	m_user = user;
	m_password = password;
	m_command = command;
	m_note.clear();
	m_starting = false;
	m_buffer.clear();
	m_socket.abort();
	m_socket.connectToServer(qEnvironmentVariable("GREETD_SOCK"));
}

void SignIn::send(const QJsonObject &message)
{
	const QByteArray data = QJsonDocument(message).toJson(QJsonDocument::Compact);
	const quint32 size = data.size();
	m_socket.write(reinterpret_cast<const char *>(&size), sizeof size);
	m_socket.write(data);
	m_socket.flush();
}

void SignIn::fail(const QString &message)
{
	if (m_socket.state() == QLocalSocket::ConnectedState)
		send({ { "type", "cancel_session" } });
	m_socket.disconnectFromServer();
	m_password.fill(u' ');
	setBusy(false);
	emit refused(message);
}

void SignIn::read()
{
	m_buffer += m_socket.readAll();
	while (m_busy && m_buffer.size() >= 4) {
		quint32 size;
		memcpy(&size, m_buffer.constData(), 4);
		if (m_buffer.size() < qsizetype(size) + 4)
			return;
		const QJsonObject reply = QJsonDocument::fromJson(m_buffer.mid(4, size)).object();
		m_buffer.remove(0, size + 4);
		const QString type = reply["type"].toString();
		if (type == "auth_message") {
			const QString kind = reply["auth_message_type"].toString();
			if (kind == "secret" || kind == "visible") {
				send({ { "type", "post_auth_message_response" }, { "response", m_password } });
			} else {
				m_note = reply["auth_message"].toString();
				send({ { "type", "post_auth_message_response" }, { "response", QJsonValue::Null } });
			}
		} else if (type == "success") {
			if (m_starting) {
				setBusy(false);
				emit accepted();
				return;
			}
			m_starting = true;
			send({ { "type", "start_session" }, { "cmd", QJsonArray::fromStringList(m_command) }, { "env", QJsonArray() } });
		} else {
			fail(reply["error_type"].toString() == "auth_error" ? m_note : reply["description"].toString());
		}
	}
}
