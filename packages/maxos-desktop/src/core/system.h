// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <functional>
#include <NetworkManagerQt/Manager>
#include <NetworkManagerQt/WirelessDevice>
#include <QDBusVariant>
#include <QObject>
#include <QPointer>
#include <QTimer>
#include <QVariant>
#include "qml.h"

namespace BluezQt { class Manager; class Agent; class Device; }
namespace PulseAudioQt { class Context; class Sink; class Source; class VolumeObject; }

#define MAXOS_SINGLETON(type) \
	QML_ELEMENT \
	QML_SINGLETON \
public: \
	static type *instance(); \
	static type *create(QQmlEngine *, QJSEngine *); \
private:

/* The signed-in person and the computer's on, off and sleep states */
class Session : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(Session)
	Q_PROPERTY(QString userName MEMBER m_user CONSTANT)
	Q_PROPERTY(QString fullName READ fullName NOTIFY changed)
	Q_PROPERTY(QString picture READ picture NOTIFY changed)
	Q_PROPERTY(QString hostName READ hostName NOTIFY changed)
	Q_PROPERTY(bool live MEMBER m_live CONSTANT) // running from the flash drive
	Q_PROPERTY(bool canSuspend MEMBER m_canSuspend NOTIFY changed)
	Q_PROPERTY(bool canHibernate MEMBER m_canHibernate NOTIFY changed)
	Q_PROPERTY(QVariantMap signedIn READ signedIn NOTIFY signedInChanged) // user name to session, on this computer's own display

public:
	QString fullName() const;
	QVariantMap signedIn();
	/* Locks this session and shows the sign-in screen, everything stays open */
	Q_INVOKABLE void switchPerson();
	/* What the lock screen does for that once it is up */
	Q_INVOKABLE void showSignIn();
	Q_INVOKABLE void activate(const QString &session);
	/* A sign-in screen beside running sessions; it goes when nobody needs it */
	Q_INVOKABLE bool extra() const { return qEnvironmentVariableIntValue("XDG_VTNR") > 1; }
	QString picture() const;
	QString hostName() const;
	Q_INVOKABLE void lock();
	Q_INVOKABLE void screensOff(); // until someone touches the mouse or a key
	Q_INVOKABLE void logOut();
	Q_INVOKABLE void shutDown();
	Q_INVOKABLE void restart(bool toFirmware = false);
	Q_INVOKABLE void suspend();
	Q_INVOKABLE void hibernate();
	Q_INVOKABLE void refresh() { emit changed(); }
	/* Power button and lid; only the shell does this */
	void manage();
	bool locked() const { return m_locked; }

signals:
	void changed();
	void aboutToSleep();
	void lid(bool closed);
	void lockedChanged(bool locked);
	void signedInChanged();

private slots:
	void sessionsMoved();
	void prepareForSleep(bool sleep);
	void lockAsked() { lock(); }
	void lidChanged(const QString &, const QVariantMap &properties, const QStringList &);

private:
	Session();
	void setLocked(bool on);
	void unlessOthers(const QString &button, const std::function<void()> &go);
	QString m_user, m_path; // the second one is its place in the login service
	QVariantMap m_signedIn;
	bool m_watches = false, m_switch = false;
	bool m_manages = false, m_locked = false;
	bool m_live = false, m_canSuspend = false, m_canHibernate = false;
};

class Power : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(Power)
	Q_PROPERTY(bool hasBattery MEMBER m_hasBattery NOTIFY changed)
	Q_PROPERTY(int level MEMBER m_level NOTIFY changed)
	Q_PROPERTY(bool charging MEMBER m_charging NOTIFY changed)
	Q_PROPERTY(bool full MEMBER m_full NOTIFY changed)
	Q_PROPERTY(bool onBattery MEMBER m_onBattery NOTIFY changed) // the cable is out
	Q_PROPERTY(int minutes MEMBER m_minutes NOTIFY changed) // until empty or full
	Q_PROPERTY(bool hasBrightness READ hasBrightness NOTIFY brightnessChanged)
	Q_PROPERTY(int brightness READ brightness WRITE setBrightness NOTIFY brightnessChanged)
	Q_PROPERTY(QStringList modes MEMBER m_modes NOTIFY modeChanged)
	Q_PROPERTY(QString mode MEMBER m_mode WRITE setMode NOTIFY modeChanged)

public:
	bool hasBrightness() const { return m_maxBrightness > 0; }
	int brightness() const { return m_maxBrightness ? qRound(100.0 * m_brightness / m_maxBrightness) : 100; }
	void setBrightness(int percent);
	void setMode(const QString &mode);
	/* The service that knows the modes only starts when someone asks */
	Q_INVOKABLE void loadModes();

signals:
	void changed();
	void brightnessChanged();
	void modeChanged();
	void low(int level);

private slots:
	void batteryChanged(const QString &, const QVariantMap &properties, const QStringList &);

private:
	Power();
	void readBattery(const QVariantMap &properties);
	bool m_hasBattery = false, m_charging = false, m_full = false, m_onBattery = false;
	int m_level = 100, m_minutes = 0, m_warned = 101;
	QString m_backlight, m_mode;
	QStringList m_modes;
	int m_brightness = 0, m_maxBrightness = 0;
};

class Audio : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(Audio)
	Q_PROPERTY(bool available READ available NOTIFY changed)
	Q_PROPERTY(int volume READ volume WRITE setVolume NOTIFY changed)
	Q_PROPERTY(bool muted READ muted WRITE setMuted NOTIFY changed)
	Q_PROPERTY(int micVolume READ micVolume WRITE setMicVolume NOTIFY changed)
	Q_PROPERTY(bool micMuted READ micMuted WRITE setMicMuted NOTIFY changed)
	Q_PROPERTY(bool micInUse READ micInUse NOTIFY changed)
	Q_PROPERTY(QVariantList outputs READ outputs NOTIFY changed)
	Q_PROPERTY(QString monitor READ monitor NOTIFY changed) // the source that hears what is played
	Q_PROPERTY(QVariantList inputs READ inputs NOTIFY changed)
	Q_PROPERTY(QVariantList streams READ streams NOTIFY changed)

public:
	bool available() const { return sink(); }
	int volume() const;
	void setVolume(int percent);
	bool muted() const;
	void setMuted(bool muted);
	int micVolume() const;
	void setMicVolume(int percent);
	bool micMuted() const;
	void setMicMuted(bool muted);
	bool micInUse() const;
	QString monitor() const;
	QVariantList outputs() const;
	QVariantList inputs() const;
	QVariantList streams() const;
	Q_INVOKABLE void setOutput(int index);
	Q_INVOKABLE void setInput(int index);
	Q_INVOKABLE void setStreamVolume(int index, int percent);
	Q_INVOKABLE void setStreamMuted(int index, bool muted);

signals:
	void changed();
	/* Someone changed the volume by key or wheel: show it */
	void adjusted();

private:
	Audio();
	PulseAudioQt::Sink *sink() const;
	PulseAudioQt::Source *source() const;
	void watch(PulseAudioQt::VolumeObject *object);
	PulseAudioQt::Context *m_context;
	QTimer m_changed;
};

class Network : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(Network)
	Q_PROPERTY(bool available READ available NOTIFY changed)
	Q_PROPERTY(QString kind READ kind NOTIFY changed) // wifi, wired, mobile or none
	Q_PROPERTY(QString name READ name NOTIFY changed)
	Q_PROPERTY(QString wifiName READ wifiName NOTIFY changed) // connected to, even while a cable does the work
	Q_PROPERTY(int strength READ strength NOTIFY changed)
	Q_PROPERTY(bool connecting READ connecting NOTIFY changed)
	Q_PROPERTY(bool online READ online NOTIFY changed)
	Q_PROPERTY(bool portal READ portal NOTIFY changed) // a sign-in page is in the way
	Q_PROPERTY(bool hasWifi READ hasWifi NOTIFY changed)
	Q_PROPERTY(bool wifiOn READ wifiOn WRITE setWifiOn NOTIFY changed)
	Q_PROPERTY(bool airplane READ airplane WRITE setAirplane NOTIFY changed)
	Q_PROPERTY(QVariantList networks READ networks NOTIFY changed)
	Q_PROPERTY(QString joining MEMBER m_joining NOTIFY joiningChanged) // the Wi-Fi network that is being connected
	Q_PROPERTY(QVariantList vpns READ vpns NOTIFY changed)
	Q_PROPERTY(QVariantMap details READ details NOTIFY changed)

public:
	bool available() const;
	QString kind() const;
	QString name() const;
	QString wifiName() const;
	int strength() const;
	bool connecting() const;
	bool online() const;
	bool portal() const;
	bool hasWifi() const;
	bool wifiOn() const;
	void setWifiOn(bool on);
	bool airplane() const;
	void setAirplane(bool on);
	QVariantList networks() const;
	QVariantList vpns() const;
	QVariantMap details() const;
	Q_INVOKABLE void scan();
	Q_INVOKABLE void join(const QString &ssid, const QString &password = {}, const QString &user = {});
	Q_INVOKABLE void joinHidden(const QString &ssid, const QString &password);
	Q_INVOKABLE void cancel();
	Q_INVOKABLE void leave();
	Q_INVOKABLE void forget(const QString &ssid);
	Q_INVOKABLE void setVpn(const QString &uuid, bool on);
	Q_INVOKABLE bool hotspot(bool on, const QString &name = {}, const QString &password = {});

signals:
	void changed();
	void joiningChanged();
	void failed(const QString &ssid, const QString &reason, bool wrongPassword);
	void joined(const QString &ssid);

private slots:
	void supplicantChanged(const QString &, const QVariantMap &properties, const QStringList &);

private:
	Network();
	void setJoining(const QString &ssid, bool typed = false);
	void dropProfile();
	void fail(const QString &reason, bool password);
	NetworkManager::WirelessDevice::Ptr wifi() const;
	void watchDevice(const QString &path);
	QTimer m_changed;
	QString m_joining;
	QString m_profile; // of the network that is being connected, when it is new
	bool m_typed = false; // with a password that was typed just now
};

class Bluetooth : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(Bluetooth)
	Q_PROPERTY(bool available READ available NOTIFY changed)
	Q_PROPERTY(bool on READ on WRITE setOn NOTIFY changed)
	Q_PROPERTY(bool scanning READ scanning WRITE setScanning NOTIFY changed)
	Q_PROPERTY(QVariantList devices READ devices NOTIFY changed)
	Q_PROPERTY(QString connectedName READ connectedName NOTIFY changed)

public:
	bool available() const;
	bool on() const;
	void setOn(bool on);
	bool scanning() const;
	void setScanning(bool on);
	QVariantList devices() const;
	QString connectedName() const;
	Q_INVOKABLE void connectTo(const QString &address);
	Q_INVOKABLE void disconnectFrom(const QString &address);
	Q_INVOKABLE void remove(const QString &address);
	/* Answer to codeAsked: empty means no */
	Q_INVOKABLE void answer(bool accepted, const QString &code = {});

signals:
	void changed();
	void failed(const QString &name, const QString &reason);
	void codeAsked(const QString &name, const QString &code, bool typeIn);

private:
	Bluetooth();
	void begin();
	QSharedPointer<BluezQt::Device> device(const QString &address) const;
	class Agent;
	BluezQt::Manager *m_manager;
	Agent *m_agent = nullptr;
	QTimer m_changed;
	bool m_ready = false;
};
