// SPDX-License-Identifier: GPL-3.0-or-later
#include "media.h"
#include "theme.h"

#include <QCoreApplication>
#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QFileInfo>
#include <QProcess>
#include <QQmlEngine>
#include <QUrl>

static const QString prefix = QStringLiteral("org.mpris.MediaPlayer2.");
static const QString path = QStringLiteral("/org/mpris/MediaPlayer2");
static const QString player = QStringLiteral("org.mpris.MediaPlayer2.Player");

Media *Media::instance()
{
	static Media *media = new Media;
	return media;
}

Media *Media::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Media::Media()
{
	auto bus = QDBusConnection::sessionBus();
	if (!bus.isConnected())
		return;
	connect(bus.interface(), &QDBusConnectionInterface::serviceOwnerChanged, this, &Media::ownerChanged);
	bus.connect({}, path, "org.freedesktop.DBus.Properties", "PropertiesChanged", this,
		SLOT(propertiesChanged(QString, QVariantMap, QStringList)));
	auto *names = new QDBusPendingCallWatcher(bus.interface()->asyncCall("ListNames"), this);
	connect(names, &QDBusPendingCallWatcher::finished, this, [this, names] {
		names->deleteLater();
		const QDBusPendingReply<QStringList> reply = *names;
		for (const QString &name : reply.value())
			if (name.startsWith(prefix))
				add(name);
	});
}

void Media::add(const QString &service)
{
	auto call = QDBusMessage::createMethodCall(service, path, "org.freedesktop.DBus.Properties", "GetAll");
	call << player;
	auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(call), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher] {
		watcher->deleteLater();
		const QDBusPendingReply<QVariantMap> reply = *watcher;
		if (reply.isValid())
			take(reply.reply().service(), reply.value());
	});
}

void Media::ownerChanged(const QString &name, const QString &before, const QString &after)
{
	if (!name.startsWith(prefix))
		return;
	if (!before.isEmpty() && m_players.remove(before))
		emit changed();
	if (!after.isEmpty())
		add(name);
}

void Media::propertiesChanged(const QString &interface, const QVariantMap &values, const QStringList &)
{
	if (interface == player)
		take(message().service(), values);
}

void Media::take(const QString &owner, const QVariantMap &values)
{
	if (owner.isEmpty())
		return;
	Player &p = m_players[owner];
	if (values.contains("PlaybackStatus")) {
		const bool playing = values["PlaybackStatus"].toString() == "Playing";
		if (playing && !p.playing)
			p.used = ++m_count;
		p.playing = playing;
	}
	if (values.contains("Metadata")) {
		const QVariantMap data = qdbus_cast<QVariantMap>(values["Metadata"]);
		p.title = data["xesam:title"].toString();
		p.artist = data["xesam:artist"].toStringList().join(", ");
		if (p.artist.isEmpty())
			p.artist = data["xesam:album"].toString();
		const QUrl art(data["mpris:artUrl"].toString());
		p.cover = art.isLocalFile() ? art.toLocalFile() : QString();
		if (p.title.isEmpty())
			p.title = QUrl(data["xesam:url"].toString()).fileName();
	}
	emit changed();
}

QString Media::currentService() const
{
	QString best;
	for (auto it = m_players.begin(); it != m_players.end(); ++it) {
		if (it->title.isEmpty())
			continue;
		const Player b = m_players.value(best);
		if (best.isEmpty() || it->playing > b.playing || (it->playing == b.playing && it->used > b.used))
			best = it.key();
	}
	return best;
}

Media::Player Media::current() const
{
	return m_players.value(currentService());
}

void Media::call(const char *method)
{
	const QString service = currentService();
	if (!service.isEmpty())
		QDBusConnection::sessionBus().asyncCall(QDBusMessage::createMethodCall(service, path, player, method));
}

QString Sounds::find(const QString &name)
{
	const QString theme = Theme::instance()->soundTheme();
	for (const QString &t : { theme, QStringLiteral("MaxOS"), QStringLiteral("freedesktop") }) {
		for (const QString &root : { Theme::dataDir() + "/sounds/", QStringLiteral("/usr/share/sounds/") }) {
			const QString file = root + t + "/stereo/" + name + ".oga";
			if (!t.isEmpty() && QFileInfo::exists(file))
				return file;
		}
	}
	return {};
}

void Sounds::play(const QString &name)
{
	/* Holding a volume key would start dozens of players */
	if (name == m_lastName && m_last.isValid() && m_last.elapsed() < 150)
		return;
	m_last.start();
	m_lastName = name;
	const QString file = find(name);
	if (!file.isEmpty())
		QProcess::startDetached("pw-play", { "--media-role", "Notification", file });
}
