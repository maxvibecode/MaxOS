// SPDX-License-Identifier: GPL-3.0-or-later
#include "polkit.h"
#include "apps.h"

#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMetaType>
#include <QDBusReply>
#include <QFileInfo>
#include <QLocale>
#include <QQmlEngine>
#include <pwd.h>
#include <unistd.h>

static const char *polkit = "org.freedesktop.PolicyKit1";
static const char *path = "/org/maxos/AuthenticationAgent";

QDBusArgument &operator<<(QDBusArgument &a, const Identity &i)
{
	a.beginStructure();
	a << i.kind << i.details;
	a.endStructure();
	return a;
}

const QDBusArgument &operator>>(const QDBusArgument &a, Identity &i)
{
	a.beginStructure();
	a >> i.kind >> i.details;
	a.endStructure();
	return a;
}

AuthAgent *AuthAgent::instance()
{
	static AuthAgent *agent = new AuthAgent;
	return agent;
}

AuthAgent *AuthAgent::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

AuthAgent::AuthAgent()
{
	qDBusRegisterMetaType<Identity>();
	qDBusRegisterMetaType<QList<Identity>>();
	qDBusRegisterMetaType<QMap<QString, QString>>();
}

void AuthAgent::start()
{
	auto bus = QDBusConnection::systemBus();
	const QString session = qEnvironmentVariable("XDG_SESSION_ID");
	if (session.isEmpty() || !bus.registerObject(path, this, QDBusConnection::ExportScriptableSlots))
		return;
	QDBusMessage call = QDBusMessage::createMethodCall(polkit, "/org/freedesktop/PolicyKit1/Authority",
		"org.freedesktop.PolicyKit1.Authority", "RegisterAuthenticationAgent");
	call << QVariant::fromValue(Identity { "unix-session", { { "session-id", session } } }) << QLocale::system().name() << QString(path);
	bus.asyncCall(call);
}

bool AuthAgent::fromPolkit() const
{
	const QDBusReply<QString> owner = connection().interface()->serviceOwner(polkit);
	return owner.isValid() && owner.value() == QDBusContext::message().service();
}

void AuthAgent::BeginAuthentication(const QString &action, const QString &message, const QString &icon,
	const QMap<QString, QString> &details, const QString &cookie, const QList<Identity> &identities)
{
	if (!fromPolkit()) {
		sendErrorReply("org.freedesktop.PolicyKit1.Error.Failed", "Only for polkit");
		return;
	}
	setDelayedReply(true);
	Request request { QDBusContext::message(), action, message, icon, details.value("program"), cookie, {} };
	for (const Identity &i : identities) {
		if (i.kind != "unix-user")
			continue;
		if (const passwd *user = getpwuid(i.details.value("uid").toUInt()))
			request.users << QString::fromLocal8Bit(user->pw_name);
	}
	/* The person who is here comes first */
	const passwd *me = getpwuid(getuid());
	const QString name = me ? QString::fromLocal8Bit(me->pw_name) : QString();
	if (request.users.removeAll(name))
		request.users.prepend(name);
	if (request.users.size() > 1)
		request.users.removeAll("root");
	m_queue << request;
	if (m_queue.size() == 1)
		next();
}

void AuthAgent::CancelAuthentication(const QString &cookie)
{
	if (!fromPolkit())
		return;
	for (int i = 0; i < m_queue.size(); i++) {
		if (m_queue[i].cookie != cookie)
			continue;
		if (i == 0) {
			cancel();
		} else {
			QDBusConnection::systemBus().send(m_queue[i].call.createErrorReply("org.freedesktop.PolicyKit1.Error.Cancelled", {}));
			m_queue.removeAt(i);
		}
		return;
	}
}

void AuthAgent::next()
{
	if (m_queue.isEmpty()) {
		m_active = false;
		emit changed();
		return;
	}
	const Request &r = m_queue.first();
	m_message = r.message;
	m_action = r.action;
	m_program = r.program;
	m_icon = r.icon;
	m_users = r.users;
	m_user = r.users.value(0);
	m_error.clear();
	m_prompt.clear();
	m_tries = 0;
	m_active = true;
	emit changed();
	check();
}

void AuthAgent::setUser(const QString &user)
{
	if (user == m_user || !m_users.contains(user))
		return;
	m_user = user;
	m_error.clear();
	check();
}

/* Polkit's helper has the rights to check a password; it tells the result to polkit itself */
void AuthAgent::check()
{
	if (m_helper) {
		m_helper->disconnect(this);
		m_helper->kill();
		m_helper->deleteLater();
	}
	m_helper = new QProcess(this);
	m_busy = false;
	connect(m_helper, &QProcess::readyReadStandardOutput, this, &AuthAgent::read);
	connect(m_helper, &QProcess::errorOccurred, this, [this] { finish(false); });
	m_helper->start("/usr/lib/polkit-1/polkit-agent-helper-1", { m_user });
	m_helper->write(m_queue.first().cookie.toUtf8() + "\n");
	emit changed();
}

void AuthAgent::read()
{
	while (m_helper && m_helper->canReadLine()) {
		const QString line = QString::fromUtf8(m_helper->readLine()).trimmed();
		const QString text = line.section(' ', 1).replace("\\n", " ").replace("\\\"", "\"");
		if (line.startsWith("PAM_PROMPT_ECHO")) {
			m_prompt = text;
			m_echo = line.startsWith("PAM_PROMPT_ECHO_ON");
			m_busy = false;
			emit changed();
		} else if (line.startsWith("PAM_ERROR_MSG") || line.startsWith("PAM_TEXT_INFO")) {
			m_error = text;
			emit changed();
		} else if (line == "SUCCESS") {
			finish(true);
			return;
		} else if (line == "FAILURE") {
			if (++m_tries >= 5) {
				finish(false);
				return;
			}
			m_error = tr("That was not the right password.");
			check();
			return;
		}
	}
}

void AuthAgent::answer(const QString &text)
{
	if (!m_helper || m_busy)
		return;
	m_busy = true;
	m_error.clear();
	emit changed();
	m_helper->write(text.toUtf8() + "\n");
}

void AuthAgent::cancel()
{
	finish(false);
}

void AuthAgent::finish(bool good)
{
	if (m_queue.isEmpty())
		return;
	if (m_helper) {
		m_helper->disconnect(this);
		if (!good)
			m_helper->kill();
		m_helper->deleteLater();
		m_helper = nullptr;
	}
	m_busy = false;
	const Request request = m_queue.takeFirst();
	/* Without a good password polkit answers "not allowed" by itself */
	QDBusConnection::systemBus().send(good ? request.call.createReply()
		: request.call.createErrorReply("org.freedesktop.PolicyKit1.Error.Cancelled", "Cancelled"));
	next();
}
