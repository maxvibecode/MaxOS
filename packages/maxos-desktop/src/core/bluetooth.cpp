// SPDX-License-Identifier: GPL-3.0-or-later
#include "system.h"

#include <BluezQt/Adapter>
#include <BluezQt/Agent>
#include <BluezQt/Device>
#include <BluezQt/InitManagerJob>
#include <BluezQt/Manager>
#include <BluezQt/PendingCall>
#include <QDBusConnection>
#include <QDBusObjectPath>
#include <QDBusServiceWatcher>
#include <QFileInfo>
#include <QQmlEngine>

/* Debian leaves out the header of this class, so ask it as a plain QObject */
static int batteryOf(const BluezQt::Device &device)
{
	const auto battery = device.battery();
	return battery ? reinterpret_cast<QObject *>(battery.data())->property("percentage").toInt() : -1;
}

Bluetooth *Bluetooth::instance()
{
	static Bluetooth *bluetooth = new Bluetooth;
	return bluetooth;
}

Bluetooth *Bluetooth::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

/* Answers questions while pairing */
class Bluetooth::Agent : public BluezQt::Agent
{
public:
	explicit Agent(Bluetooth *b) : BluezQt::Agent(b), q(b) {}
	QDBusObjectPath objectPath() const override { return QDBusObjectPath("/org/maxos/BluetoothAgent"); }
	Capability capability() const override { return DisplayYesNo; }

	void requestPinCode(BluezQt::DevicePtr device, const BluezQt::Request<QString> &request) override
	{
		m_pin = request;
		m_kind = Pin;
		emit q->codeAsked(device->name(), {}, true);
	}
	void requestPasskey(BluezQt::DevicePtr device, const BluezQt::Request<quint32> &request) override
	{
		m_key = request;
		m_kind = Key;
		emit q->codeAsked(device->name(), {}, true);
	}
	void displayPinCode(BluezQt::DevicePtr device, const QString &code) override
	{
		m_kind = Nothing;
		emit q->codeAsked(device->name(), code, false);
	}
	void displayPasskey(BluezQt::DevicePtr device, const QString &code, const QString &) override
	{
		m_kind = Nothing;
		emit q->codeAsked(device->name(), code, false);
	}
	void requestConfirmation(BluezQt::DevicePtr device, const QString &code, const BluezQt::Request<> &request) override
	{
		m_confirm = request;
		m_kind = Confirm;
		emit q->codeAsked(device->name(), code, false);
	}
	void requestAuthorization(BluezQt::DevicePtr, const BluezQt::Request<> &request) override { request.accept(); }
	void authorizeService(BluezQt::DevicePtr, const QString &, const BluezQt::Request<> &request) override { request.accept(); }

	void answer(bool yes, const QString &code)
	{
		const Kind kind = m_kind;
		m_kind = Nothing;
		if (kind == Pin)
			yes ? m_pin.accept(code) : m_pin.reject();
		else if (kind == Key)
			yes ? m_key.accept(code.toUInt()) : m_key.reject();
		else if (kind == Confirm)
			yes ? m_confirm.accept() : m_confirm.reject();
	}

private:
	enum Kind { Nothing, Pin, Key, Confirm } m_kind = Nothing;
	Bluetooth *q;
	BluezQt::Request<QString> m_pin;
	BluezQt::Request<quint32> m_key;
	BluezQt::Request<> m_confirm;
};

Bluetooth::Bluetooth()
{
	m_manager = new BluezQt::Manager(this);
	m_changed.setSingleShot(true);
	m_changed.setInterval(60);
	connect(&m_changed, &QTimer::timeout, this, &Bluetooth::changed);
	/* Do not wake the Bluetooth service on computers without Bluetooth. When an adapter is plugged in
	 * later, the system starts the service. */
	if (QFileInfo::exists("/sys/class/bluetooth")) {
		begin();
		return;
	}
	auto *service = new QDBusServiceWatcher("org.bluez", QDBusConnection::systemBus(), QDBusServiceWatcher::WatchForRegistration, this);
	connect(service, &QDBusServiceWatcher::serviceRegistered, this, [this, service] {
		service->deleteLater();
		begin();
	});
}

void Bluetooth::begin()
{
	auto *job = m_manager->init();
	connect(job, &BluezQt::InitManagerJob::result, this, [this](BluezQt::InitManagerJob *j) {
		m_ready = !j->error();
		m_changed.start();
		if (!m_ready)
			return;
		m_agent = new Agent(this);
		m_manager->registerAgent(m_agent);
		m_manager->requestDefaultAgent(m_agent);
	});
	job->start();
	auto later = [this] { if (!m_changed.isActive()) m_changed.start(); };
	connect(m_manager, &BluezQt::Manager::adapterAdded, this, later);
	connect(m_manager, &BluezQt::Manager::adapterRemoved, this, later);
	connect(m_manager, &BluezQt::Manager::adapterChanged, this, later);
	connect(m_manager, &BluezQt::Manager::deviceAdded, this, later);
	connect(m_manager, &BluezQt::Manager::deviceRemoved, this, later);
	connect(m_manager, &BluezQt::Manager::deviceChanged, this, later);
	connect(m_manager, &BluezQt::Manager::bluetoothBlockedChanged, this, later);
}

bool Bluetooth::available() const { return m_ready && !m_manager->adapters().isEmpty(); }
bool Bluetooth::on() const { return m_ready && !m_manager->isBluetoothBlocked() && m_manager->usableAdapter(); }
bool Bluetooth::scanning() const { return on() && m_manager->usableAdapter()->isDiscovering(); }

void Bluetooth::setOn(bool on)
{
	if (!m_ready)
		return;
	if (on)
		m_manager->setBluetoothBlocked(false);
	for (const auto &adapter : m_manager->adapters())
		adapter->setPowered(on);
	if (!on)
		m_manager->setBluetoothBlocked(true);
}

void Bluetooth::setScanning(bool scanning)
{
	if (!on())
		return;
	auto adapter = m_manager->usableAdapter();
	scanning ? adapter->startDiscovery() : adapter->stopDiscovery();
}

QVariantList Bluetooth::devices() const
{
	QVariantList list;
	if (!on())
		return list;
	auto devices = m_manager->usableAdapter()->devices();
	std::sort(devices.begin(), devices.end(), [](const auto &a, const auto &b) {
		if (a->isConnected() != b->isConnected())
			return a->isConnected();
		if (a->isPaired() != b->isPaired())
			return a->isPaired();
		return a->rssi() > b->rssi();
	});
	for (const auto &d : std::as_const(devices)) {
		/* Nameless ones are beacons and passing phones */
		if (!d->isPaired() && (d->remoteName().isEmpty() || d->remoteName() == d->address()))
			continue;
		const QString icon = d->icon();
		list << QVariantMap {
			{ "address", d->address() }, { "name", d->name() }, { "paired", d->isPaired() }, { "connected", d->isConnected() },
			{ "battery", batteryOf(*d) },
			{ "kind", icon.contains("head") || icon.contains("audio") ? "headphones" : icon.contains("mouse") ? "mouse"
				: icon.contains("keyboard") ? "keyboard" : icon.contains("phone") ? "phone" : icon.contains("gaming") ? "gamepad"
				: icon.contains("printer") ? "printer" : "bluetooth" },
		};
	}
	return list;
}

QString Bluetooth::connectedName() const
{
	for (const QVariant &d : devices())
		if (d.toMap()["connected"].toBool())
			return d.toMap()["name"].toString();
	return {};
}

BluezQt::DevicePtr Bluetooth::device(const QString &address) const
{
	return m_ready ? m_manager->deviceForAddress(address) : BluezQt::DevicePtr();
}

void Bluetooth::connectTo(const QString &address)
{
	auto d = device(address);
	if (!d)
		return;
	auto finish = [this, d](BluezQt::PendingCall *call) {
		if (call->error() && call->error() != BluezQt::PendingCall::AlreadyConnected)
			emit failed(d->name(), call->errorText());
		m_changed.start();
	};
	if (d->isPaired()) {
		connect(d->connectToDevice(), &BluezQt::PendingCall::finished, this, finish);
		return;
	}
	connect(d->pair(), &BluezQt::PendingCall::finished, this, [this, d, finish](BluezQt::PendingCall *call) {
		if (call->error() && call->error() != BluezQt::PendingCall::AlreadyExists) {
			finish(call);
			return;
		}
		d->setTrusted(true);
		connect(d->connectToDevice(), &BluezQt::PendingCall::finished, this, finish);
	});
}

void Bluetooth::disconnectFrom(const QString &address)
{
	if (auto d = device(address))
		d->disconnectFromDevice();
}

void Bluetooth::remove(const QString &address)
{
	if (auto d = device(address))
		d->adapter()->removeDevice(d);
}

void Bluetooth::answer(bool accepted, const QString &code)
{
	if (m_agent)
		m_agent->answer(accepted, code);
}
