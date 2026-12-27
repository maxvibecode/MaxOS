// SPDX-License-Identifier: GPL-3.0-or-later
#include "system.h"
#include "display.h"
#include "prefs.h"
#include "theme.h"

#include <QCoreApplication>
#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusInterface>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDBusReply>
#include <QDBusUnixFileDescriptor>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QProcess>
#include <QQmlEngine>
#include <QSysInfo>
#include <QTimer>
#include <csignal>
#include <pwd.h>
#include <unistd.h>

#define SINGLETON(type) \
	type *type::instance() \
	{ \
		static type *object = new type; \
		return object; \
	} \
	type *type::create(QQmlEngine *, QJSEngine *) \
	{ \
		QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership); \
		return instance(); \
	}

SINGLETON(Session)
SINGLETON(Power)

static const char *login = "org.freedesktop.login1";
static const char *loginPath = "/org/freedesktop/login1";
static const char *loginManager = "org.freedesktop.login1.Manager";

static void callLogin(const char *method, const QVariantList &args)
{
	QDBusMessage call = QDBusMessage::createMethodCall(login, loginPath, loginManager, method);
	call.setArguments(args);
	call.setInteractiveAuthorizationAllowed(true);
	QDBusConnection::systemBus().asyncCall(call);
}

Session::Session()
{
	const passwd *user = getpwuid(getuid());
	m_user = user ? QString::fromLocal8Bit(user->pw_name) : QString();
	m_live = QFileInfo::exists("/run/live/medium");
	auto bus = QDBusConnection::systemBus();
	bus.connect(login, loginPath, loginManager, "PrepareForSleep", this, SLOT(prepareForSleep(bool)));
	for (const char *method : { "CanSuspend", "CanHibernate" }) {
		auto *watcher = new QDBusPendingCallWatcher(
			bus.asyncCall(QDBusMessage::createMethodCall(login, loginPath, loginManager, method)), this);
		const bool suspend = QLatin1String(method) == "CanSuspend";
		connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, suspend](QDBusPendingCallWatcher *w) {
			const QDBusPendingReply<QString> reply = *w;
			(suspend ? m_canSuspend : m_canHibernate) = reply.isValid() && (reply.value() == "yes" || reply.value() == "challenge");
			w->deleteLater();
			emit changed();
		});
	}
}

QString Session::fullName() const
{
	const passwd *user = getpwuid(getuid());
	const QString name = user ? QString::fromUtf8(user->pw_gecos).section(',', 0, 0) : QString();
	return name.isEmpty() ? m_user : name;
}

QString Session::picture() const
{
	for (const QString &path : { QDir::homePath() + "/.face", "/var/lib/AccountsService/icons/" + m_user })
		if (QFileInfo::exists(path))
			return path;
	return {};
}

QString Session::hostName() const
{
	return QSysInfo::machineHostName();
}

QVariantMap Session::signedIn()
{
	if (!m_watches) {
		m_watches = true;
		auto bus = QDBusConnection::systemBus();
		for (const char *signal : { "SessionNew", "SessionRemoved" })
			bus.connect(login, loginPath, loginManager, signal, this, SLOT(sessionsMoved()));
		sessionsMoved();
	}
	return m_signedIn;
}

/* People at this computer's own display: name to session */
static QVariantMap people(const QDBusMessage &reply)
{
	QVariantMap found;
	const QDBusArgument list = reply.arguments().value(0).value<QDBusArgument>();
	if (reply.type() != QDBusMessage::ReplyMessage || list.currentType() != QDBusArgument::ArrayType)
		return found;
	list.beginArray();
	while (!list.atEnd()) { // session, number of the person, name, seat, path
		QString id, name, seat;
		uint uid = 0;
		QDBusObjectPath path;
		list.beginStructure();
		list >> id >> uid >> name >> seat >> path;
		list.endStructure();
		if (uid >= 1000 && uid < 60000 && seat == "seat0")
			found.insert(name, id);
	}
	list.endArray();
	return found;
}

/* What others have open would be lost, so that is a question first */
void Session::unlessOthers(const QString &button, const std::function<void()> &go)
{
	QStringList names;
	const QVariantMap now = people(QDBusConnection::systemBus().call(QDBusMessage::createMethodCall(login, loginPath, loginManager, "ListSessions"), QDBus::Block, 2000));
	for (auto it = now.constBegin(); it != now.constEnd(); ++it)
		if (it.key() != m_user) {
			const passwd *user = getpwnam(qPrintable(it.key()));
			const QString name = user ? QString::fromUtf8(user->pw_gecos).section(',', 0, 0) : QString();
			names << (name.isEmpty() ? it.key() : name);
		}
	if (names.isEmpty())
		return go();
	auto *ask = new QProcess(this);
	connect(ask, &QProcess::finished, this, [ask, go] {
		ask->deleteLater();
		if (ask->readAllStandardOutput().startsWith("go"))
			go();
	});
	ask->start("maxos-dialog", { "--icon", "ui:users", "--danger", "--title", tr("%1 is still signed in").arg(names.join(", ")),
		"--text", tr("What is open there and not saved gets lost."), "--button", "go:" + button, "--button", "no:" + tr("Cancel") });
}

void Session::sessionsMoved()
{
	auto bus = QDBusConnection::systemBus();
	auto *all = new QDBusPendingCallWatcher(bus.asyncCall(QDBusMessage::createMethodCall(login, loginPath, loginManager, "ListSessions")), this);
	connect(all, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *w) {
		w->deleteLater();
		if (w->isError())
			return;
		const QVariantMap found = people(w->reply());
		if (found != m_signedIn) {
			m_signedIn = found;
			emit signedInChanged();
		}
	});
}

void Session::activate(const QString &session)
{
	callLogin("ActivateSession", { session });
}

void Session::showSignIn()
{
	QDBusMessage call = QDBusMessage::createMethodCall("org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", "StartUnit");
	call << "maxos-switch.service" << "replace";
	QDBusConnection::systemBus().asyncCall(call);
}

void Session::switchPerson()
{
	m_switch = true;
	lock();
	m_switch = false;
}

void Session::lock()
{
	static QProcess *screen = nullptr;
	static QElapsedTimer age;
	static int quick = 0;
	if (screen)
		return;
	screen = new QProcess(this);
	screen->setProcessChannelMode(QProcess::ForwardedChannels);
	age.start();
	auto over = [this](bool good) {
		screen->deleteLater();
		screen = nullptr;
		/* If it broke, the session is still locked: bring the lock screen back */
		if (good)
			setLocked(false);
		quick = good || age.elapsed() > 10000 ? 0 : quick + 1;
		if (!good && quick < 5)
			QTimer::singleShot(200, this, [this] { lock(); });
	};
	connect(screen, &QProcess::finished, this, [over](int code, QProcess::ExitStatus status) {
		over(status == QProcess::NormalExit && (code == 0 || code == 3));
	});
	connect(screen, &QProcess::errorOccurred, this, [over](QProcess::ProcessError error) {
		if (error == QProcess::FailedToStart)
			over(true);
	});
	screen->start("maxos-lock", m_switch ? QStringList { "--switch" } : QStringList());
	setLocked(true);
}

/* Other programs want to know this as well, so that password managers can lock themselves too */
void Session::setLocked(bool on)
{
	if (m_locked == on)
		return;
	m_locked = on;
	if (!m_path.isEmpty()) {
		QDBusMessage call = QDBusMessage::createMethodCall(login, m_path, "org.freedesktop.login1.Session", "SetLockedHint");
		call << on;
		QDBusConnection::systemBus().asyncCall(call);
	}
	emit lockedChanged(on);
}

void Session::screensOff()
{
	Idle::instance()->rest();
}

/* The lock screen has to be there before the computer sleeps */
static QDBusUnixFileDescriptor sleepDelay;

static void delaySleep()
{
	QDBusMessage call = QDBusMessage::createMethodCall(login, loginPath, loginManager, "Inhibit");
	call << QString("sleep") << QString("MaxOS") << QString("Locks the screen first") << QString("delay");
	auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(call), Session::instance());
	QObject::connect(watcher, &QDBusPendingCallWatcher::finished, watcher, [](QDBusPendingCallWatcher *w) {
		const QDBusPendingReply<QDBusUnixFileDescriptor> reply = *w;
		if (reply.isValid())
			sleepDelay = reply.value();
		w->deleteLater();
	});
}

void Session::prepareForSleep(bool sleep)
{
	if (!m_manages)
		return;
	if (sleep) {
		emit aboutToSleep();
		if (Prefs::instance()->get("power.lock", true).toBool() && !m_live)
			lock();
		QTimer::singleShot(700, this, [] { sleepDelay = {}; });
	} else {
		delaySleep();
	}
}

void Session::logOut()
{
	const int pid = qEnvironmentVariableIntValue("LABWC_PID");
	if (pid > 1)
		kill(pid, SIGTERM);
}

void Session::shutDown()
{
	unlessOthers(tr("Shut down anyway"), [] { callLogin("PowerOff", { true }); });
}

void Session::restart(bool toFirmware)
{
	unlessOthers(tr("Restart anyway"), [toFirmware] {
		if (toFirmware)
			callLogin("SetRebootToFirmwareSetup", { true });
		callLogin("Reboot", { true });
	});
}

void Session::suspend()
{
	callLogin("Suspend", { true });
}

void Session::hibernate()
{
	callLogin("Hibernate", { true });
}

/*
 * The desktop decides what the power button and the lid do. As long as the shell
 * runs, the login service leaves them alone; without it, its own rules apply.
 */
void Session::manage()
{
	QDBusMessage call = QDBusMessage::createMethodCall(login, loginPath, loginManager, "Inhibit");
	call << QString("handle-power-key:handle-suspend-key:handle-lid-switch") << QString("MaxOS")
		<< QString("The desktop does what is chosen in Settings") << QString("block");
	auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(call), this);
	m_manages = true;
	delaySleep();
	/* "loginctl lock-session" and other programs can ask for the lock screen */
	QDBusMessage find = QDBusMessage::createMethodCall(login, loginPath, loginManager, "GetSession");
	find << qEnvironmentVariable("XDG_SESSION_ID");
	auto *found = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(find), this);
	connect(found, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *w) {
		const QDBusPendingReply<QDBusObjectPath> reply = *w;
		if (reply.isValid()) {
			m_path = reply.value().path();
			QDBusConnection::systemBus().connect(login, m_path, "org.freedesktop.login1.Session", "Lock", this, SLOT(lockAsked()));
			/* If this program was started again while the screen was locked, the end of the lock screen tells when it is open */
			QDBusMessage get = QDBusMessage::createMethodCall(login, m_path, "org.freedesktop.DBus.Properties", "Get");
			get << "org.freedesktop.login1.Session" << "LockedHint";
			if (QDBusConnection::systemBus().call(get, QDBus::Block, 1000).arguments().value(0).value<QDBusVariant>().variant().toBool() && !m_locked) {
				m_locked = true;
				emit lockedChanged(true);
				auto *look = new QTimer(this);
				connect(look, &QTimer::timeout, this, [this, look] {
					QProcess find;
					find.start("pgrep", { "-u", QString::number(getuid()), "-x", "maxos-lock" });
					if (find.waitForFinished(1000) && find.exitCode() == 1) {
						setLocked(false);
						look->deleteLater();
					}
				});
				look->start(1000);
			}
		}
		w->deleteLater();
	});
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [](QDBusPendingCallWatcher *w) {
		const QDBusPendingReply<QDBusUnixFileDescriptor> reply = *w;
		static QDBusUnixFileDescriptor hold; // released when the shell ends
		if (reply.isValid())
			hold = reply.value();
		w->deleteLater();
	});
	/* The login service knows the lid, also of laptops whose battery is gone */
	auto bus = QDBusConnection::systemBus();
	bus.connect(login, loginPath, "org.freedesktop.DBus.Properties", "PropertiesChanged", this, SLOT(lidChanged(QString,QVariantMap,QStringList)));
	QDBusMessage ask = QDBusMessage::createMethodCall(login, loginPath, "org.freedesktop.DBus.Properties", "Get");
	ask << QString(loginManager) << QString("LidClosed");
	auto *answer = new QDBusPendingCallWatcher(bus.asyncCall(ask), this);
	connect(answer, &QDBusPendingCallWatcher::finished, this, [](QDBusPendingCallWatcher *w) {
		/* Started with the lid closed, for example on a desk with a large display */
		const QDBusPendingReply<QDBusVariant> reply = *w;
		if (reply.isValid() && reply.value().variant().toBool())
			Displays::instance()->setLid(true, false);
		w->deleteLater();
	});
}

void Session::lidChanged(const QString &, const QVariantMap &properties, const QStringList &)
{
	if (properties.contains("LidClosed"))
		emit lid(properties["LidClosed"].toBool());
}

/* --- Battery, brightness, power mode ---------------------------------------- */

static const char *upower = "org.freedesktop.UPower";
static const char *displayDevice = "/org/freedesktop/UPower/devices/DisplayDevice";
static const char *properties = "org.freedesktop.DBus.Properties";
static const char *profiles = "org.freedesktop.UPower.PowerProfiles";
static const char *profilesPath = "/org/freedesktop/UPower/PowerProfiles";

static int readInt(const QString &path)
{
	QFile file(path);
	return file.open(QIODevice::ReadOnly) ? file.readAll().trimmed().toInt() : 0;
}

Power::Power()
{
	const QDir backlights("/sys/class/backlight");
	for (const QString &name : backlights.entryList(QDir::Dirs | QDir::NoDotAndDotDot)) {
		m_backlight = name;
		m_maxBrightness = readInt(backlights.filePath(name) + "/max_brightness");
		m_brightness = readInt(backlights.filePath(name) + "/brightness");
	}
	/* Computers without a battery never start the battery service */
	bool battery = false;
	const QDir supplies("/sys/class/power_supply");
	for (const QString &name : supplies.entryList(QDir::Dirs | QDir::NoDotAndDotDot)) {
		QFile type(supplies.filePath(name) + "/type"), scope(supplies.filePath(name) + "/scope");
		if (type.open(QIODevice::ReadOnly) && type.readAll().trimmed() == "Battery"
				&& !(scope.open(QIODevice::ReadOnly) && scope.readAll().trimmed() == "Device"))
			battery = true;
	}
	if (!battery && qEnvironmentVariableIsEmpty("MAXOS_TEST_BATTERY"))
		return;
	auto bus = QDBusConnection::systemBus();
	bus.connect(upower, displayDevice, properties, "PropertiesChanged", this,
		SLOT(batteryChanged(QString,QVariantMap,QStringList)));
	QDBusMessage call = QDBusMessage::createMethodCall(upower, displayDevice, properties, "GetAll");
	call << QString("org.freedesktop.UPower.Device");
	auto *watcher = new QDBusPendingCallWatcher(bus.asyncCall(call), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *w) {
		const QDBusPendingReply<QVariantMap> reply = *w;
		if (reply.isValid())
			readBattery(reply.value());
		w->deleteLater();
	});
	if (!qEnvironmentVariableIsEmpty("MAXOS_TEST_BATTERY"))
		readBattery({ { "IsPresent", true }, { "Percentage", 82.0 }, { "State", 2u }, { "TimeToEmpty", qint64(15300) } });
}

void Power::batteryChanged(const QString &, const QVariantMap &changedProperties, const QStringList &)
{
	readBattery(changedProperties);
}

void Power::readBattery(const QVariantMap &p)
{
	if (p.contains("IsPresent"))
		m_hasBattery = p["IsPresent"].toBool();
	if (p.contains("Percentage"))
		m_level = qRound(p["Percentage"].toDouble());
	if (p.contains("State")) {
		const uint state = p["State"].toUInt();
		m_charging = state == 1 || state == 5;
		m_full = state == 4;
		m_onBattery = m_hasBattery && (state == 2 || state == 3 || state == 6);
	}
	const char *time = m_charging ? "TimeToFull" : "TimeToEmpty";
	if (p.contains(time))
		m_minutes = p[time].toLongLong() / 60;
	if (m_charging || m_full)
		m_warned = 101;
	/* Once for each of these, and only once when several are passed together */
	const int limit = m_level <= 5 ? 5 : m_level <= 10 ? 10 : m_level <= 20 ? 20 : 101;
	if (m_onBattery && limit < m_warned) {
		m_warned = limit;
		emit low(m_level);
	}
	emit changed();
}

void Power::setBrightness(int percent)
{
	if (!m_maxBrightness)
		return;
	percent = qBound(1, percent, 100);
	m_brightness = qMax(1, m_maxBrightness * percent / 100);
	QDBusMessage call = QDBusMessage::createMethodCall(login, "/org/freedesktop/login1/session/auto",
		"org.freedesktop.login1.Session", "SetBrightness");
	call << QString("backlight") << m_backlight << uint(m_brightness);
	QDBusConnection::systemBus().asyncCall(call);
	emit brightnessChanged();
}

void Power::loadModes()
{
	QDBusMessage call = QDBusMessage::createMethodCall(profiles, profilesPath, properties, "GetAll");
	call << QString(profiles);
	auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(call), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *w) {
		const QDBusPendingReply<QVariantMap> reply = *w;
		w->deleteLater();
		if (!reply.isValid())
			return;
		m_mode = reply.value()["ActiveProfile"].toString();
		m_modes.clear();
		QList<QVariantMap> list;
		reply.value()["Profiles"].value<QDBusArgument>() >> list;
		for (const QVariantMap &p : std::as_const(list))
			m_modes << p["Profile"].toString();
		emit modeChanged();
	});
}

void Power::setMode(const QString &mode)
{
	QDBusMessage call = QDBusMessage::createMethodCall(profiles, profilesPath, properties, "Set");
	call << QString(profiles) << QString("ActiveProfile") << QVariant::fromValue(QDBusVariant(mode));
	QDBusConnection::systemBus().asyncCall(call);
	m_mode = mode;
	emit modeChanged();
}
