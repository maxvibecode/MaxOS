// SPDX-License-Identifier: GPL-3.0-or-later
#include "consent.h"
#include "look.h"
#include "theme.h"

#include <QDBusAbstractAdaptor>
#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusObjectPath>
#include <QDBusServiceWatcher>
#include <QProcess>
#include <QQmlEngine>
#include <QUrl>

static const char *screenPortal = "org.freedesktop.impl.portal.desktop.wlr";

/* What the portal calls. The answer goes out later, when the person has decided. */
class AccessPortal : public QDBusAbstractAdaptor
{
	Q_OBJECT
	Q_CLASSINFO("D-Bus Interface", "org.freedesktop.impl.portal.Access")
public:
	explicit AccessPortal(QObject *parent) : QDBusAbstractAdaptor(parent) {}
public slots:
	uint AccessDialog(const QDBusObjectPath &handle, const QString &app, const QString &, const QString &title,
		const QString &subtitle, const QString &body, const QVariantMap &options, const QDBusMessage &message, QVariantMap &)
	{
		message.setDelayedReply(true);
		Consent::instance()->ask({ { { "app", app }, { "icon", options.value("icon") }, { "title", title }, { "text", subtitle },
			{ "details", body }, { "yes", options.value("grant_label") }, { "no", options.value("deny_label") } },
			handle.path(), message, {} });
		return 2;
	}
};

class WallpaperPortal : public QDBusAbstractAdaptor
{
	Q_OBJECT
	Q_CLASSINFO("D-Bus Interface", "org.freedesktop.impl.portal.Wallpaper")
public:
	explicit WallpaperPortal(QObject *parent) : QDBusAbstractAdaptor(parent) {}
public slots:
	uint SetWallpaperURI(const QDBusObjectPath &handle, const QString &app, const QString &, const QString &address,
		const QVariantMap &options, const QDBusMessage &message)
	{
		const QString file = QUrl(address).toLocalFile();
		const auto use = [file] {
			const QString own = Look::instance()->addWallpaper(file);
			if (!own.isEmpty())
				Theme::instance()->set("wallpaper.file", own);
		};
		if (!options.value("show-preview").toBool()) {
			use(); // the portal has asked already
			return 0;
		}
		message.setDelayedReply(true);
		Consent::instance()->ask({ { { "app", app }, { "icon", "wallpaper" }, { "title", tr("Use this picture as your wallpaper?") },
			{ "yes", tr("Use it") }, { "no", tr("Cancel") }, { "picture", file } }, handle.path(), message, use });
		return 2;
	}
};

class AskedRequest : public QObject
{
	Q_OBJECT
	Q_CLASSINFO("D-Bus Interface", "org.freedesktop.impl.portal.Request")
public:
	AskedRequest(const QString &handle, QObject *parent) : QObject(parent), m_handle(handle) { setObjectName(handle); }
public slots:
	Q_SCRIPTABLE void Close() { Consent::instance()->withdraw(m_handle); }
private:
	QString m_handle;
};

Consent *Consent::instance()
{
	static Consent *consent = new Consent;
	return consent;
}

Consent *Consent::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

void Consent::start()
{
	auto bus = QDBusConnection::sessionBus();
	auto *portal = new QObject(this);
	new AccessPortal(portal);
	new WallpaperPortal(portal);
	bus.registerObject("/org/freedesktop/portal/desktop", portal, QDBusConnection::ExportAdaptors);
	bus.registerService("org.freedesktop.impl.portal.desktop.maxos");
	auto *watcher = new QDBusServiceWatcher(screenPortal, bus, QDBusServiceWatcher::WatchForUnregistration, this);
	connect(watcher, &QDBusServiceWatcher::serviceUnregistered, this, [this] { setSharing(false); });
}

void Consent::ask(const Question &question)
{
	QDBusConnection::sessionBus().registerObject(question.handle, new AskedRequest(question.handle, this),
		QDBusConnection::ExportScriptableSlots);
	m_questions << question;
	if (m_questions.size() == 1)
		emit changed();
}

/* 0: yes, 1: no, 2: the question was taken back */
void Consent::finish(uint code)
{
	const Question q = m_questions.takeFirst();
	QVariantList reply { code };
	if (q.call.member() == "AccessDialog")
		reply << QVariantMap();
	QDBusConnection::sessionBus().send(q.call.createReply(reply));
	if (QObject *request = findChild<QObject *>(q.handle, Qt::FindDirectChildrenOnly))
		request->deleteLater();
	if (code == 0 && q.agreed)
		q.agreed();
	emit changed();
}

void Consent::answer(bool yes)
{
	if (active())
		finish(yes ? 0 : 1);
}

void Consent::withdraw(const QString &handle)
{
	for (int i = 0; i < m_questions.size(); i++) {
		if (m_questions[i].handle != handle)
			continue;
		m_questions.move(i, 0);
		finish(2);
		return;
	}
}

void Consent::setSharing(bool on)
{
	if (m_sharing == on)
		return;
	m_sharing = on;
	emit sharingChanged();
}

/* The program that hands out the pictures ends, and starts again when somebody asks */
void Consent::stopSharing()
{
	QProcess::startDetached("systemctl", { "--user", "stop", "xdg-desktop-portal-wlr.service" });
}

static QDBusMessage store(const char *method, const QVariantList &arguments)
{
	QDBusMessage call = QDBusMessage::createMethodCall("org.freedesktop.impl.portal.PermissionStore",
		"/org/freedesktop/impl/portal/PermissionStore", "org.freedesktop.impl.portal.PermissionStore", method);
	call.setArguments(arguments);
	return QDBusConnection::sessionBus().call(call, QDBus::Block, 3000);
}

QVariantList Consent::answers() const
{
	QVariantList out;
	for (const auto &[table, id] : { std::pair("devices", "camera"), std::pair("devices", "microphone"), std::pair("screenshot", "screenshot"),
			std::pair("background", "background"), std::pair("wallpaper", "wallpaper") }) {
		const QDBusMessage reply = store("Lookup", { table, id });
		if (reply.type() != QDBusMessage::ReplyMessage || reply.arguments().isEmpty())
			continue;
		const auto found = qdbus_cast<QMap<QString, QStringList>>(reply.arguments().first().value<QDBusArgument>());
		for (auto it = found.begin(); it != found.end(); ++it)
			if (it->value(0) == "yes" || it->value(0) == "no")
				out << QVariantMap { { "table", table }, { "id", id }, { "app", it.key() }, { "on", it->first() == "yes" } };
	}
	return out;
}

void Consent::change(const QVariantMap &answer, bool on)
{
	store("SetPermission", { answer["table"], true, answer["id"], answer["app"], QStringList { on ? "yes" : "no" } });
}

#include "consent.moc"
