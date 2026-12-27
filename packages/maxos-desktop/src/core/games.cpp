// SPDX-License-Identifier: GPL-3.0-or-later
#include "games.h"

#include "apps.h"
#include "display.h"
#include "prefs.h"
#include "system.h"
#include "windows.h"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDir>
#include <QFile>
#include <QProcess>
#include <QQmlEngine>
#include <QRegularExpression>

static const char *profiles = "org.freedesktop.UPower.PowerProfiles";
static const char *profilesPath = "/org/freedesktop/UPower/PowerProfiles";

Games *Games::instance()
{
	static Games *games = new Games;
	return games;
}

Games *Games::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

void Games::start()
{
	/* Changing to another window for a moment is not the end of a game */
	m_away.setSingleShot(true);
	m_away.setInterval(20000);
	connect(&m_away, &QTimer::timeout, this, &Games::end);
	connect(Windows::instance(), &Windows::changed, this, &Games::look);
	connect(Power::instance(), &Power::changed, this, [this] { if (m_playing) power(true); });
}

/* A window that fills the screen and belongs to a game: by its entry in the Start menu, or
 * because Steam or Windows programs started it. Films and browsers fill the screen as well,
 * and they are none. */
bool Games::isGame(const AppWindow *window)
{
	if (!window || !window->property("fullscreen").toBool())
		return false;
	const QString id = window->windowId();
	if (const App *app = Apps::instance()->match(id)) {
		if (app->categories.contains("Game"))
			return true;
		for (const char *other : { "Video", "AudioVideo", "Player", "WebBrowser", "Presentation", "Viewer", "RemoteAccess" })
			if (app->categories.contains(other))
				return false;
		return app->fast;
	}
	return id.startsWith("steam_app_") || id == "gamescope" || id.endsWith(".exe", Qt::CaseInsensitive);
}

void Games::look()
{
	AppWindow *front = Windows::instance()->active();
	if (isGame(front)) {
		m_away.stop();
		if (front != m_game || !m_playing) {
			end();
			begin(front);
		}
	} else if (m_playing && !m_game) {
		end();
	} else if (m_playing && !m_away.isActive()) {
		m_away.start();
	}
}

void Games::begin(AppWindow *window)
{
	m_game = window;
	m_playing = true;
	m_name = window->appName().isEmpty() ? window->title() : window->appName();
	/* Every program runs in its own unit; the one of the window gets a bigger share */
	QFile file(QString("/proc/%1/cgroup").arg(window->process()));
	if (window->process() > 0 && file.open(QIODevice::ReadOnly)) {
		const QStringList parts = QString::fromUtf8(file.readAll()).trimmed().section("::", 1).split('/');
		for (const QString &part : parts)
			if (part.startsWith("app-") && (part.endsWith(".scope") || part.endsWith(".service")))
				m_unit = part;
	}
	weigh(1000);
	power(true);
	/* maxos-update stops its work while this process runs */
	QFile playing(qEnvironmentVariable("XDG_RUNTIME_DIR") + "/maxos-playing");
	if (window->process() > 0 && playing.open(QIODevice::WriteOnly))
		playing.write(QByteArray::number(window->process()));
	m_cookie = Awake::instance()->add(m_name, tr("A game is running"), {});
	emit changed();
}

void Games::end()
{
	m_away.stop();
	if (!m_playing)
		return;
	m_playing = false;
	weigh(100);
	power(false);
	QFile::remove(qEnvironmentVariable("XDG_RUNTIME_DIR") + "/maxos-playing");
	Awake::instance()->drop(m_cookie, {});
	m_game = nullptr;
	m_unit.clear();
	m_name.clear();
	emit changed();
}

void Games::weigh(int weight)
{
	if (m_unit.isEmpty() || !Prefs::instance()->get("games.priority", true).toBool())
		return;
	const QString value = QString::number(weight);
	QProcess::startDetached("busctl", { "--user", "call", "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
		"org.freedesktop.systemd1.Manager", "SetUnitProperties", "sba(sv)", m_unit, "true", "2",
		"CPUWeight", "t", value, "IOWeight", "t", value });
}

/* The hold ends by itself when the desktop goes away, so the computer never stays at full power */
void Games::power(bool on)
{
	static uint hold = 0;
	static bool asked = false;
	const bool battery = Power::instance()->property("onBattery").toBool();
	const bool wanted = on && !battery && Prefs::instance()->get("games.power", true).toBool();
	auto bus = QDBusConnection::systemBus();
	if (!wanted) {
		if (hold) {
			QDBusMessage call = QDBusMessage::createMethodCall(profiles, profilesPath, profiles, "ReleaseProfile");
			call << hold;
			bus.asyncCall(call);
			hold = 0;
		}
		return;
	}
	if (hold || asked)
		return;
	asked = true;
	QDBusMessage call = QDBusMessage::createMethodCall(profiles, profilesPath, profiles, "HoldProfile");
	call << QString("performance") << m_name << QString("org.maxos.Shell");
	auto *watcher = new QDBusPendingCallWatcher(bus.asyncCall(call), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *w) {
		const QDBusPendingReply<uint> reply = *w;
		w->deleteLater();
		asked = false;
		/* Many computers have no faster mode: then there is nothing to hold */
		if (reply.isValid())
			hold = reply.value();
		if (!m_playing)
			power(false);
	});
}

/* --- Programs that keep the screen on ---------------------------------------- */

Awake *Awake::instance()
{
	static Awake *awake = new Awake;
	return awake;
}

void Awake::start()
{
	auto bus = QDBusConnection::sessionBus();
	auto *saver = new ScreenSaverService;
	auto *power = new PowerInhibitService;
	m_clients.setConnection(bus);
	m_clients.setWatchMode(QDBusServiceWatcher::WatchForUnregistration);
	/* A program that crashed doesn't keep the screen on forever */
	connect(&m_clients, &QDBusServiceWatcher::serviceUnregistered, this, [this](const QString &client) {
		m_holds.removeIf([&](auto it) { return it->client == client; });
		m_clients.removeWatchedService(client);
		tell();
	});
	for (const char *path : { "/org/freedesktop/ScreenSaver", "/ScreenSaver" })
		bus.registerObject(path, saver, QDBusConnection::ExportScriptableSlots | QDBusConnection::ExportScriptableSignals);
	bus.registerService("org.freedesktop.ScreenSaver");
	bus.registerObject("/org/freedesktop/PowerManagement/Inhibit", power, QDBusConnection::ExportScriptableSlots);
	bus.registerService("org.freedesktop.PowerManagement");
}

uint Awake::add(const QString &who, const QString &why, const QString &client)
{
	const uint cookie = m_next++;
	m_holds[cookie] = { who, why, client };
	if (!client.isEmpty() && !m_clients.watchedServices().contains(client))
		m_clients.addWatchedService(client);
	tell();
	return cookie;
}

void Awake::drop(uint cookie, const QString &client)
{
	/* Only the program that asked can take it back */
	if (auto it = m_holds.find(cookie); it != m_holds.end() && it->client == client)
		m_holds.erase(it);
	tell();
}

QStringList Awake::reasons() const
{
	QStringList out;
	for (const Hold &h : m_holds)
		out << (h.why.isEmpty() ? h.who : h.who + ": " + h.why);
	return out;
}

void Awake::tell()
{
	Idle::instance()->keepAwake(!m_holds.isEmpty());
}

uint ScreenSaverService::Inhibit(const QString &application, const QString &reason)
{
	return Awake::instance()->add(application, reason, message().service());
}

void ScreenSaverService::UnInhibit(uint cookie) { Awake::instance()->drop(cookie, message().service()); }
void ScreenSaverService::Lock() { Session::instance()->lock(); }
bool ScreenSaverService::GetActive() { return Session::instance()->locked(); }
ScreenSaverService::ScreenSaverService() { connect(Session::instance(), &Session::lockedChanged, this, &ScreenSaverService::ActiveChanged); }

uint PowerInhibitService::Inhibit(const QString &application, const QString &reason)
{
	return Awake::instance()->add(application, reason, message().service());
}

void PowerInhibitService::UnInhibit(uint cookie) { Awake::instance()->drop(cookie, message().service()); }
bool PowerInhibitService::HasInhibit() { return !Awake::instance()->reasons().isEmpty(); }
