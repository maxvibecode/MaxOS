// SPDX-License-Identifier: GPL-3.0-or-later
#include "system.h"

#include <NetworkManagerQt/ActiveConnection>
#include <NetworkManagerQt/ConnectionSettings>
#include <NetworkManagerQt/Ipv4Setting>
#include <NetworkManagerQt/Security8021xSetting>
#include <NetworkManagerQt/Settings>
#include <NetworkManagerQt/Utils>
#include <NetworkManagerQt/WiredDevice>
#include <NetworkManagerQt/WirelessSecuritySetting>
#include <NetworkManagerQt/WirelessSetting>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QProcess>
#include <QQmlEngine>
#include <QUuid>

namespace NM = NetworkManager;

Network *Network::instance()
{
	static Network *network = new Network;
	return network;
}

Network *Network::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Network::Network()
{
	m_changed.setSingleShot(true);
	m_changed.setInterval(60);
	connect(&m_changed, &QTimer::timeout, this, &Network::changed);
	auto later = [this] { if (!m_changed.isActive()) m_changed.start(); };
	auto *n = NM::notifier();
	connect(n, &NM::Notifier::statusChanged, this, later);
	connect(n, &NM::Notifier::connectivityChanged, this, later);
	connect(n, &NM::Notifier::wirelessEnabledChanged, this, later);
	connect(n, &NM::Notifier::wirelessHardwareEnabledChanged, this, later);
	connect(n, &NM::Notifier::networkingEnabledChanged, this, later);
	connect(n, &NM::Notifier::primaryConnectionChanged, this, later);
	connect(n, &NM::Notifier::activatingConnectionChanged, this, later);
	connect(n, &NM::Notifier::activeConnectionsChanged, this, later);
	connect(n, &NM::Notifier::serviceAppeared, this, later);
	connect(n, &NM::Notifier::serviceDisappeared, this, later);
	connect(n, &NM::Notifier::deviceRemoved, this, later);
	connect(n, &NM::Notifier::deviceAdded, this, &Network::watchDevice);
	connect(NM::settingsNotifier(), &NM::SettingsNotifier::connectionAdded, this, later);
	connect(NM::settingsNotifier(), &NM::SettingsNotifier::connectionRemoved, this, later);
	for (const NM::Device::Ptr &device : NM::networkInterfaces())
		watchDevice(device->uni());
}

void Network::watchDevice(const QString &path)
{
	auto later = [this] { if (!m_changed.isActive()) m_changed.start(); };
	later();
	const NM::Device::Ptr device = NM::findNetworkInterface(path);
	if (!device)
		return;
	const bool wireless = device->type() == NM::Device::Wifi;
	connect(device.data(), &NM::Device::stateChanged, this,
		[this, later, wireless](NM::Device::State state, NM::Device::State, NM::Device::StateChangeReason reason) {
			later();
			if (m_joining.isEmpty() || !wireless)
				return;
			if (state == NM::Device::Activated) {
				const QString ssid = m_joining;
				setJoining({});
				emit joined(ssid);
			} else if (state == NM::Device::Failed || (state == NM::Device::NeedAuth && reason == NM::Device::AuthSupplicantDisconnectReason)) {
				const bool password = reason == NM::Device::NoSecretsReason || reason == NM::Device::AuthSupplicantDisconnectReason
					|| reason == NM::Device::AuthSupplicantFailedReason || reason == NM::Device::AuthSupplicantTimeoutReason;
				/* What a refused password can look like as well, see supplicantChanged() */
				const bool unsure = m_typed && reason == NM::Device::SsidNotFound;
				fail(password ? tr("The password is not right.") : unsure ? tr("The password is not right, or the network is too far away.")
					: tr("The network did not answer. Move closer and try again."), password || unsure);
			}
		});
	if (wireless) {
		auto wifi = device.objectCast<NM::WirelessDevice>();
		connect(wifi.data(), &NM::WirelessDevice::networkAppeared, this, later);
		connect(wifi.data(), &NM::WirelessDevice::networkDisappeared, this, later);
		connect(wifi.data(), &NM::WirelessDevice::activeAccessPointChanged, this, later);
		for (const auto &network : wifi->networks())
			connect(network.data(), &NM::WirelessNetwork::signalStrengthChanged, this, later);
	}
}

/* NetworkManager goes on trying for 25 seconds with a password that was refused, and with WPA3 it then says that
   the network is gone. The service below it knows at once, so that is asked while a new password is tried. */
void Network::setJoining(const QString &ssid, bool typed)
{
	if (typed != m_typed) {
		auto bus = QDBusConnection::systemBus();
		const QString service = "fi.w1.wpa_supplicant1", properties = "org.freedesktop.DBus.Properties", signal = "PropertiesChanged";
		const char *slot = SLOT(supplicantChanged(QString,QVariantMap,QStringList));
		if (typed)
			bus.connect(service, {}, properties, signal, this, slot);
		else
			bus.disconnect(service, {}, properties, signal, this, slot);
	}
	m_typed = typed;
	m_joining = ssid;
	if (ssid.isEmpty())
		m_profile.clear();
	emit joiningChanged();
	m_changed.start();
}

void Network::supplicantChanged(const QString &, const QVariantMap &properties, const QStringList &)
{
	/* 1 and 15: the other side can't confirm the password. Other numbers are a normal part of the talk. */
	const int code = properties.value("AuthStatusCode").toInt();
	if (m_typed && !m_joining.isEmpty() && (code == 1 || code == 15))
		fail(tr("The password is not right."), true);
}

void Network::dropProfile()
{
	if (m_profile.isEmpty())
		forget(m_joining);
	else
		QDBusConnection::systemBus().asyncCall(QDBusMessage::createMethodCall("org.freedesktop.NetworkManager", m_profile,
			"org.freedesktop.NetworkManager.Settings.Connection", "Delete"));
}

void Network::fail(const QString &reason, bool password)
{
	const QString ssid = m_joining;
	/* Nothing is kept that never worked */
	if (m_typed || password)
		dropProfile();
	setJoining({});
	emit failed(ssid, reason, password);
}

void Network::cancel()
{
	if (m_joining.isEmpty())
		return;
	if (m_typed)
		dropProfile();
	else
		leave();
	setJoining({});
}

NM::WirelessDevice::Ptr Network::wifi() const
{
	for (const NM::Device::Ptr &device : NM::networkInterfaces())
		if (device->type() == NM::Device::Wifi && device->managed())
			return device.objectCast<NM::WirelessDevice>();
	return {};
}

bool Network::available() const { return NM::status() != NM::Unknown; }
bool Network::hasWifi() const { return !wifi().isNull(); }
bool Network::wifiOn() const { return NM::isWirelessEnabled() && NM::isWirelessHardwareEnabled(); }
void Network::setWifiOn(bool on) { NM::setWirelessEnabled(on); }
bool Network::online() const { return NM::connectivity() == NM::Full || NM::connectivity() == NM::UnknownConnectivity; }
bool Network::portal() const { return NM::connectivity() == NM::Portal; }
bool Network::airplane() const { return NM::status() == NM::Asleep || !NM::isNetworkingEnabled(); }

void Network::setAirplane(bool on)
{
	NM::setNetworkingEnabled(!on);
	Bluetooth::instance()->setOn(!on);
}

QString Network::kind() const
{
	const auto active = NM::primaryConnection();
	if (!active)
		return "none";
	switch (active->type()) {
	case NM::ConnectionSettings::Wireless: return "wifi";
	case NM::ConnectionSettings::Gsm:
	case NM::ConnectionSettings::Cdma: return "mobile";
	default: return "wired";
	}
}

QString Network::name() const
{
	const auto active = NM::primaryConnection();
	if (!active)
		return {};
	if (kind() == "wired")
		return tr("Wired network");
	return active->id();
}

QString Network::wifiName() const
{
	const auto device = wifi();
	const auto point = device && device->state() == NM::Device::Activated ? device->activeAccessPoint() : NM::AccessPoint::Ptr();
	return point ? point->ssid() : QString();
}

int Network::strength() const
{
	const auto device = wifi();
	const auto point = device ? device->activeAccessPoint() : NM::AccessPoint::Ptr();
	return point ? point->signalStrength() : 0;
}

bool Network::connecting() const
{
	return NM::activatingConnection() || !m_joining.isEmpty();
}

static NM::Connection::Ptr knownConnection(const NM::WirelessDevice::Ptr &device, const QString &ssid)
{
	if (!device)
		return {};
	for (const auto &connection : device->availableConnections()) {
		const auto settings = connection->settings();
		const auto wireless = settings->setting(NM::Setting::Wireless).dynamicCast<NM::WirelessSetting>();
		if (wireless && QString::fromUtf8(wireless->ssid()) == ssid && wireless->mode() != NM::WirelessSetting::Ap)
			return connection;
	}
	return {};
}

QVariantList Network::networks() const
{
	QVariantList list;
	const auto device = wifi();
	if (!device || !wifiOn())
		return list;
	const auto active = device->activeAccessPoint();
	const QString current = active && device->state() == NM::Device::Activated ? active->ssid() : QString();
	QList<NM::WirelessNetwork::Ptr> networks = device->networks();
	std::sort(networks.begin(), networks.end(), [&](const auto &a, const auto &b) {
		if ((a->ssid() == current) != (b->ssid() == current))
			return a->ssid() == current;
		/* In steps, or the list would never stand still */
		const int near = (a->signalStrength() + 10) / 20, other = (b->signalStrength() + 10) / 20;
		return near != other ? near > other : a->ssid().localeAwareCompare(b->ssid()) < 0;
	});
	for (const auto &network : std::as_const(networks)) {
		const auto point = network->referenceAccessPoint();
		if (network->ssid().isEmpty() || !point)
			continue;
		const bool secure = point->capabilities().testFlag(NM::AccessPoint::Privacy) || point->wpaFlags() || point->rsnFlags();
		const bool enterprise = point->rsnFlags().testFlag(NM::AccessPoint::KeyMgmt8021x)
			|| point->wpaFlags().testFlag(NM::AccessPoint::KeyMgmt8021x);
		list << QVariantMap {
			{ "name", network->ssid() }, { "strength", network->signalStrength() }, { "secure", secure },
			{ "enterprise", enterprise }, { "active", network->ssid() == current },
			{ "known", !knownConnection(device, network->ssid()).isNull() },
			{ "band", point->frequency() > 5900 ? "6 GHz" : point->frequency() > 4900 ? "5 GHz" : "2.4 GHz" },
		};
	}
	return list;
}

void Network::scan()
{
	if (const auto device = wifi())
		device->requestScan();
}

void Network::join(const QString &ssid, const QString &password, const QString &user)
{
	const auto device = wifi();
	if (!device)
		return;
	NM::AccessPoint::Ptr point;
	for (const auto &network : device->networks())
		if (network->ssid() == ssid)
			point = network->referenceAccessPoint();
	setJoining(ssid, !password.isEmpty());
	if (const auto known = knownConnection(device, ssid); known && password.isEmpty()) {
		NM::activateConnection(known->path(), device->uni(), point ? point->uni() : QString());
		return;
	}
	if (!password.isEmpty())
		if (const auto known = knownConnection(device, ssid))
			known->remove();

	NM::ConnectionSettings settings(NM::ConnectionSettings::Wireless);
	settings.setId(ssid);
	settings.setUuid(NM::ConnectionSettings::createNewUuid());
	auto wireless = settings.setting(NM::Setting::Wireless).dynamicCast<NM::WirelessSetting>();
	wireless->setSsid(ssid.toUtf8());
	wireless->setHidden(!point);
	wireless->setInitialized(true);
	const bool enterprise = !user.isEmpty();
	const bool secure = !password.isEmpty() || enterprise;
	if (secure) {
		wireless->setSecurity("802-11-wireless-security");
		auto security = settings.setting(NM::Setting::WirelessSecurity).dynamicCast<NM::WirelessSecuritySetting>();
		if (enterprise) {
			security->setKeyMgmt(NM::WirelessSecuritySetting::WpaEap);
			auto eap = settings.setting(NM::Setting::Security8021x).dynamicCast<NM::Security8021xSetting>();
			eap->setEapMethods({ NM::Security8021xSetting::EapMethodPeap });
			eap->setPhase2AuthMethod(NM::Security8021xSetting::AuthMethodMschapv2);
			eap->setIdentity(user);
			eap->setPassword(password);
			eap->setInitialized(true);
		} else {
			const bool sae = point && point->rsnFlags().testFlag(NM::AccessPoint::KeyMgmtSAE)
				&& !point->rsnFlags().testFlag(NM::AccessPoint::KeyMgmtPsk);
			const bool wep = point && !point->wpaFlags() && !point->rsnFlags()
				&& point->capabilities().testFlag(NM::AccessPoint::Privacy);
			if (wep) {
				security->setKeyMgmt(NM::WirelessSecuritySetting::Wep);
				security->setWepKey0(password);
			} else {
				security->setKeyMgmt(sae ? NM::WirelessSecuritySetting::SAE : NM::WirelessSecuritySetting::WpaPsk);
				security->setPsk(password);
			}
		}
		security->setInitialized(true);
	}
	auto *watcher = new QDBusPendingCallWatcher(
		NM::addAndActivateConnection(settings.toMap(), device->uni(), point ? point->uni() : QString()), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, ssid](QDBusPendingCallWatcher *w) {
		const QDBusPendingReply<QDBusObjectPath, QDBusObjectPath> reply = *w;
		if (reply.isError()) {
			setJoining({});
			emit failed(ssid, reply.error().message(), false);
		} else if (m_joining == ssid) {
			m_profile = reply.argumentAt<0>().path();
		}
		w->deleteLater();
	});
}

void Network::joinHidden(const QString &ssid, const QString &password)
{
	join(ssid, password);
}

void Network::leave()
{
	if (const auto device = wifi())
		device->disconnectInterface();
}

void Network::forget(const QString &ssid)
{
	if (const auto known = knownConnection(wifi(), ssid))
		known->remove();
	m_changed.start();
}

QVariantList Network::vpns() const
{
	QVariantList list;
	for (const auto &connection : NM::listConnections()) {
		const auto settings = connection->settings();
		if (settings->connectionType() != NM::ConnectionSettings::Vpn && settings->connectionType() != NM::ConnectionSettings::WireGuard)
			continue;
		bool active = false;
		for (const auto &a : NM::activeConnections())
			active |= a->uuid() == settings->uuid() && a->state() == NM::ActiveConnection::Activated;
		list << QVariantMap { { "uuid", settings->uuid() }, { "name", settings->id() }, { "active", active } };
	}
	return list;
}

void Network::setVpn(const QString &uuid, bool on)
{
	if (on) {
		if (const auto connection = NM::findConnectionByUuid(uuid))
			NM::activateConnection(connection->path(), {}, {});
		return;
	}
	for (const auto &a : NM::activeConnections())
		if (a->uuid() == uuid)
			NM::deactivateConnection(a->path());
}

QVariantMap Network::details() const
{
	QVariantMap d;
	const auto active = NM::primaryConnection();
	if (!active)
		return d;
	const auto config = active->ipV4Config();
	if (!config.addresses().isEmpty()) {
		const auto a = config.addresses().first();
		d["address"] = a.ip().toString();
		d["prefix"] = a.prefixLength();
	}
	d["gateway"] = config.gateway();
	QStringList dns;
	for (const auto &server : config.nameservers())
		dns << server.toString();
	d["dns"] = dns;
	const auto config6 = active->ipV6Config();
	if (!config6.addresses().isEmpty())
		d["address6"] = config6.addresses().first().ip().toString();
	for (const QString &path : active->devices()) {
		const auto device = NM::findNetworkInterface(path);
		if (!device)
			continue;
		d["device"] = device->interfaceName();
		if (device->type() == NM::Device::Ethernet) {
			d["speed"] = device.objectCast<NM::WiredDevice>()->bitRate() / 1000;
			d["mac"] = device.objectCast<NM::WiredDevice>()->hardwareAddress();
		} else if (device->type() == NM::Device::Wifi) {
			d["speed"] = device.objectCast<NM::WirelessDevice>()->bitRate() / 1000;
			d["mac"] = device.objectCast<NM::WirelessDevice>()->hardwareAddress();
		}
	}
	return d;
}

bool Network::hotspot(bool on, const QString &name, const QString &password)
{
	const auto device = wifi();
	if (!device)
		return false;
	if (!on) {
		QProcess::startDetached("nmcli", { "connection", "down", "MaxOS hotspot" });
		return true;
	}
	return QProcess::startDetached("nmcli", { "device", "wifi", "hotspot", "ifname", device->interfaceName(),
		"con-name", "MaxOS hotspot", "ssid", name, "password", password });
}
