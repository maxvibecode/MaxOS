// SPDX-License-Identifier: GPL-3.0-or-later
#include "secrets.h"

#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusMetaType>
#include <QDBusObjectPath>
#include <QDBusReply>

struct Secret {
	QDBusObjectPath session;
	QByteArray parameters, value;
	QString type;
};
Q_DECLARE_METATYPE(Secret)
using Names = QMap<QString, QString>;

static QDBusArgument &operator<<(QDBusArgument &a, const Secret &s)
{
	a.beginStructure();
	a << s.session << s.parameters << s.value << s.type;
	a.endStructure();
	return a;
}

static const QDBusArgument &operator>>(const QDBusArgument &a, Secret &s)
{
	a.beginStructure();
	a >> s.session >> s.parameters >> s.value >> s.type;
	a.endStructure();
	return a;
}

static const QString service = QStringLiteral("org.freedesktop.secrets"), start = QStringLiteral("/org/freedesktop/secrets");

static QDBusMessage call(const QString &path, const char *interface, const char *method, const QVariantList &arguments)
{
	QDBusMessage m = QDBusMessage::createMethodCall(service, path, "org.freedesktop.Secret." + QString::fromLatin1(interface), QString::fromLatin1(method));
	m.setArguments(arguments);
	return QDBusConnection::sessionBus().call(m, QDBus::Block, 5000);
}

// The bus is private to the person, so the secret can go over it as it is
static QDBusObjectPath session()
{
	static const bool known = [] {
		qDBusRegisterMetaType<Secret>();
		qDBusRegisterMetaType<Names>();
		return true;
	}();
	Q_UNUSED(known)
	static QDBusObjectPath open;
	if (open.path().isEmpty()) {
		const QDBusMessage answer = call(start, "Service", "OpenSession", { "plain", QVariant::fromValue(QDBusVariant("")) });
		if (answer.type() == QDBusMessage::ReplyMessage && answer.arguments().size() > 1)
			open = answer.arguments().at(1).value<QDBusObjectPath>();
	}
	return open;
}

static Names mark(const QString &what)
{
	return { { "application", "MaxOS" }, { "what", what } };
}

static QList<QDBusObjectPath> find(const QString &what)
{
	const QDBusMessage answer = call(start, "Service", "SearchItems", { QVariant::fromValue(mark(what)) });
	if (answer.arguments().size() < 2)
		return {};
	QList<QDBusObjectPath> open = qdbus_cast<QList<QDBusObjectPath>>(answer.arguments().at(0));
	const QList<QDBusObjectPath> locked = qdbus_cast<QList<QDBusObjectPath>>(answer.arguments().at(1));
	if (open.isEmpty() && !locked.isEmpty())
		open = qdbus_cast<QList<QDBusObjectPath>>(call(start, "Service", "Unlock", { QVariant::fromValue(locked) }).arguments().value(0));
	return open;
}

QString Secrets::get(const QString &what)
{
	const QDBusObjectPath here = session();
	if (here.path().isEmpty())
		return {};
	for (const QDBusObjectPath &item : find(what)) {
		const QDBusMessage answer = call(item.path(), "Item", "GetSecret", { QVariant::fromValue(here) });
		if (answer.type() == QDBusMessage::ReplyMessage && !answer.arguments().isEmpty())
			return QString::fromUtf8(qdbus_cast<Secret>(answer.arguments().at(0)).value);
	}
	return {};
}

bool Secrets::keep(const QString &what, const QString &label, const QString &secret)
{
	const QDBusObjectPath here = session();
	if (here.path().isEmpty())
		return false;
	const QVariantMap about { { "org.freedesktop.Secret.Item.Label", label }, { "org.freedesktop.Secret.Item.Attributes", QVariant::fromValue(mark(what)) } };
	const QDBusMessage answer = call(start + "/aliases/default", "Collection", "CreateItem",
		{ about, QVariant::fromValue(Secret { here, {}, secret.toUtf8(), "text/plain; charset=utf8" }), true });
	return answer.type() == QDBusMessage::ReplyMessage;
}

void Secrets::forget(const QString &what)
{
	for (const QDBusObjectPath &item : find(what))
		call(item.path(), "Item", "Delete", {});
}
