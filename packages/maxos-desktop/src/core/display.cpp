// SPDX-License-Identifier: GPL-3.0-or-later
#include "display.h"
#include "prefs.h"
#include "system.h"

#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDateTime>
#include <QGuiApplication>
#include <QQmlEngine>
#include <QScreen>
#include <QtWaylandClient/private/qwaylandscreen_p.h>
#include <cmath>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

static struct ::wl_output *outputOf(QScreen *screen)
{
	auto *s = screen->nativeInterface<QNativeInterface::QWaylandScreen>(); // none while no display is there and Qt has a stand-in
	return s ? s->output() : nullptr;
}

/* --- Displays --------------------------------------------------------------- */

class Displays::Mode : public QtWayland::zwlr_output_mode_v1
{
public:
	Mode(struct ::zwlr_output_mode_v1 *mode) : QtWayland::zwlr_output_mode_v1(mode) {}
	int width = 0, height = 0, refresh = 0;
	bool best = false, gone = false;

protected:
	void zwlr_output_mode_v1_size(int32_t w, int32_t h) override { width = w; height = h; }
	void zwlr_output_mode_v1_refresh(int32_t r) override { refresh = r; }
	void zwlr_output_mode_v1_preferred() override { best = true; }
	void zwlr_output_mode_v1_finished() override { gone = true; }
};

class Displays::Head : public QtWayland::zwlr_output_head_v1
{
public:
	Head(Displays *displays, struct ::zwlr_output_head_v1 *head) : QtWayland::zwlr_output_head_v1(head), q(displays) {}
	~Head() override { qDeleteAll(modes); }
	QString name, title, make, model, serial;
	int x = 0, y = 0, transform = 0, mmWidth = 0, mmHeight = 0;
	bool on = false, adaptive = false;
	double scale = 1;
	QList<Mode *> modes;
	struct ::zwlr_output_mode_v1 *current = nullptr;

	Mode *mode() const
	{
		for (Mode *m : modes)
			if (m->object() == current)
				return m;
		return nullptr;
	}
	Mode *best() const
	{
		Mode *found = nullptr;
		for (Mode *m : modes)
			if (!m->gone && (!found || m->best > found->best || (m->best == found->best && !found->best && m->width * m->height > found->width * found->height)))
				found = m;
		return found;
	}
	bool internal() const
	{
		static const QString pretended = qEnvironmentVariable("MAXOS_TEST_BUILTIN");
		return name.startsWith("eDP") || name.startsWith("LVDS") || name.startsWith("DSI") || (!pretended.isEmpty() && name == pretended);
	}

protected:
	void zwlr_output_head_v1_name(const QString &v) override { name = v; }
	void zwlr_output_head_v1_description(const QString &v) override { title = v; }
	void zwlr_output_head_v1_make(const QString &v) override { make = v; }
	void zwlr_output_head_v1_model(const QString &v) override { model = v; }
	void zwlr_output_head_v1_serial_number(const QString &v) override { serial = v; }
	void zwlr_output_head_v1_physical_size(int32_t w, int32_t h) override { mmWidth = w; mmHeight = h; }
	void zwlr_output_head_v1_mode(struct ::zwlr_output_mode_v1 *mode) override { modes << new Mode(mode); }
	void zwlr_output_head_v1_enabled(int32_t v) override { on = v; }
	void zwlr_output_head_v1_current_mode(struct ::zwlr_output_mode_v1 *mode) override { current = mode; }
	void zwlr_output_head_v1_position(int32_t vx, int32_t vy) override { x = vx; y = vy; }
	void zwlr_output_head_v1_transform(int32_t v) override { transform = v; }
	void zwlr_output_head_v1_scale(wl_fixed_t v) override { scale = wl_fixed_to_double(v); }
	void zwlr_output_head_v1_adaptive_sync(uint32_t v) override { adaptive = v; }
	void zwlr_output_head_v1_finished() override
	{
		q->m_heads.removeAll(this);
		delete this;
	}

private:
	Displays *q;
};

class Displays::Configuration : public QtWayland::zwlr_output_configuration_v1
{
public:
	Configuration(Displays *displays, struct ::zwlr_output_configuration_v1 *c)
		: QtWayland::zwlr_output_configuration_v1(c), q(displays) {}

protected:
	void zwlr_output_configuration_v1_succeeded() override { finish(true); }
	void zwlr_output_configuration_v1_failed() override { finish(false); }
	void zwlr_output_configuration_v1_cancelled() override { finish(false); }

private:
	void finish(bool ok)
	{
		emit q->applied(ok);
		destroy();
		delete this;
	}
	Displays *q;
};

Displays *Displays::instance()
{
	static Displays *displays = new Displays;
	return displays;
}

Displays *Displays::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Displays::Displays() : QWaylandClientExtensionTemplate(4)
{
	initialize();
}

void Displays::zwlr_output_manager_v1_head(struct ::zwlr_output_head_v1 *head)
{
	m_heads << new Head(this, head);
}

double Displays::fittingScale(int width, int height, int millimeters)
{
	/* Virtual machines and projectors report nonsense: leave those alone */
	if (millimeters < 100 || width <= 0 || height <= 0)
		return height >= 2100 ? 1.5 : 1;
	const double dpi = std::hypot(width, height) / (millimeters / 25.4);
	/* Laptops are looked at from closer than large screens */
	const double wanted = dpi / (millimeters < 460 ? 118 : 100);
	return qBound(1.0, std::floor(wanted * 4 + 0.35) / 4, 3.0);
}

/* The same displays get the same setup back */
QString Displays::setKey() const
{
	QStringList names;
	for (const Head *h : m_heads)
		names << h->name + "|" + h->make + "|" + h->model + "|" + h->serial;
	names.sort();
	return QCryptographicHash::hash(names.join("\n").toUtf8(), QCryptographicHash::Sha1).toHex().left(12);
}

void Displays::zwlr_output_manager_v1_done(uint32_t serial)
{
	m_serial = serial;
	m_list.clear();
	for (Head *h : std::as_const(m_heads)) {
		const Mode *mode = h->mode() ? h->mode() : h->best();
		QVariantList modes;
		for (const Mode *m : std::as_const(h->modes))
			if (!m->gone)
				modes << QVariantMap { { "width", m->width }, { "height", m->height }, { "refresh", m->refresh / 1000.0 }, { "preferred", m->best } };
		QString title = (h->make + " " + h->model).trimmed();
		if (h->internal())
			title = tr("Built-in display");
		else if (title.isEmpty() || title.contains("Unknown"))
			title = tr("Display %1").arg(m_list.size() + 1);
		m_list << QVariantMap { { "name", h->name }, { "title", title }, { "internal", h->internal() }, { "enabled", h->on },
			{ "x", h->x }, { "y", h->y }, { "width", mode ? mode->width : 1920 }, { "height", mode ? mode->height : 1080 },
			{ "refresh", mode ? mode->refresh / 1000.0 : 60 }, { "scale", h->scale }, { "turn", h->transform },
			{ "adaptive", h->adaptive }, { "modes", modes }, { "millimeters", int(std::hypot(h->mmWidth, h->mmHeight)) } };
	}
	emit changed();
	if (m_managed && setKey() != m_lastKey) {
		manage();
		if (m_lid && std::all_of(m_heads.begin(), m_heads.end(), [](const Head *h) { return h->internal(); }))
			emit shut();
	}
}

void Displays::setLid(bool closed, bool tell)
{
	if (closed == m_lid)
		return;
	m_lid = closed;
	/* The panels of a few laptops have a name like any other display. A single one is the built-in one. */
	const bool other = m_list.size() > 1 && std::any_of(m_list.begin(), m_list.end(), [](const QVariant &d) {
		return !d.toMap()["internal"].toBool() && d.toMap()["enabled"].toBool();
	});
	if (other)
		manage();
	else if (closed && tell)
		emit shut();
}

void Displays::manage()
{
	m_managed = true;
	if (m_heads.isEmpty())
		return;
	m_lastKey = setKey();
	const QVariantList saved = Prefs::instance()->get("displays." + m_lastKey).toList();
	if (!saved.isEmpty()) {
		apply(saved, false);
		return;
	}
	/* New displays: best mode, readable size, side by side */
	QVariantList list = m_list;
	bool differs = false;
	double x = 0;
	for (QVariant &v : list) {
		QVariantMap d = v.toMap();
		const double scale = fittingScale(d["width"].toInt(), d["height"].toInt(), d["millimeters"].toInt());
		differs |= scale != d["scale"].toDouble() || !d["enabled"].toBool() || m_lid;
		d["enabled"] = true;
		d["scale"] = scale;
		d["x"] = qRound(x);
		d["y"] = 0;
		x += d["width"].toInt() / scale;
		v = d;
	}
	if (differs)
		apply(list, false);
}

void Displays::apply(const QVariantList &wanted, bool keep)
{
	if (!isActive() || !m_serial)
		return;
	auto *configuration = new Configuration(this, create_configuration(m_serial));
	bool any = false, other = false;
	for (const Head *h : std::as_const(m_heads))
		for (const QVariant &v : wanted)
			other |= !h->internal() && v.toMap()["name"].toString() == h->name && v.toMap()["enabled"].toBool();
	for (Head *h : std::as_const(m_heads)) {
		QVariantMap d;
		for (const QVariant &v : wanted)
			if (v.toMap()["name"].toString() == h->name)
				d = v.toMap();
		if (d.isEmpty() || !d["enabled"].toBool() || (m_lid && other && h->internal())) {
			configuration->disable_head(h->object());
			continue;
		}
		any = true;
		QtWayland::zwlr_output_configuration_head_v1 head(configuration->enable_head(h->object()));
		Mode *mode = nullptr;
		for (Mode *m : std::as_const(h->modes)) {
			if (m->gone || m->width != d["width"].toInt() || m->height != d["height"].toInt())
				continue;
			if (!mode || std::abs(m->refresh / 1000.0 - d["refresh"].toDouble()) < std::abs(mode->refresh / 1000.0 - d["refresh"].toDouble()))
				mode = m;
		}
		if (mode)
			head.set_mode(mode->object());
		else if (h->modes.isEmpty())
			head.set_custom_mode(d["width"].toInt(), d["height"].toInt(), qRound(d["refresh"].toDouble() * 1000));
		else if (h->best())
			head.set_mode(h->best()->object());
		head.set_position(d["x"].toInt(), d["y"].toInt());
		head.set_transform(d["turn"].toInt());
		head.set_scale(wl_fixed_from_double(d["scale"].toDouble()));
		if (QWaylandClientExtension::version() >= 4 && d.contains("adaptive"))
			head.set_adaptive_sync(d["adaptive"].toBool());
	}
	if (!any) {
		configuration->destroy();
		delete configuration;
		emit applied(false);
		return;
	}
	configuration->apply();
	if (keep) {
		QVariantList slim;
		for (const QVariant &v : wanted) {
			QVariantMap d = v.toMap();
			d.remove("modes");
			if (m_lid && d["internal"].toBool())
				d["enabled"] = true; // it is only off as long as the lid is closed
			slim << d;
		}
		Prefs::instance()->set("displays." + setKey(), slim);
	}
}

void Displays::project(const QString &mode)
{
	QVariantList list = m_list;
	if (list.size() < 2)
		return;
	/* The built-in display is the first one; without one, the first in the list */
	std::stable_sort(list.begin(), list.end(), [](const QVariant &a, const QVariant &b) {
		return a.toMap()["internal"].toBool() > b.toMap()["internal"].toBool();
	});
	double x = 0;
	QSize shared;
	if (mode == "mirror") {
		/* The largest size that all displays know */
		for (const QVariant &m : list[0].toMap()["modes"].toList()) {
			const QSize size(m.toMap()["width"].toInt(), m.toMap()["height"].toInt());
			bool all = true;
			for (const QVariant &d : std::as_const(list)) {
				bool has = false;
				for (const QVariant &o : d.toMap()["modes"].toList())
					has |= o.toMap()["width"].toInt() == size.width() && o.toMap()["height"].toInt() == size.height();
				all &= has;
			}
			if (all && size.width() * size.height() > shared.width() * shared.height())
				shared = size;
		}
	}
	for (int i = 0; i < list.size(); i++) {
		QVariantMap d = list[i].toMap();
		d["enabled"] = mode == "extend" || mode == "mirror" || (mode == "internal") == (i == 0);
		d["y"] = 0;
		d["x"] = mode == "mirror" ? 0 : qRound(x);
		if (mode == "mirror" && !shared.isEmpty()) {
			d["width"] = shared.width();
			d["height"] = shared.height();
			d["scale"] = list[0].toMap()["scale"];
		}
		if (d["enabled"].toBool())
			x += d["width"].toInt() / d["scale"].toDouble();
		list[i] = d;
	}
	apply(list);
}

/* --- Night light ------------------------------------------------------------ */

class NightLight::Control : public QtWayland::zwlr_gamma_control_v1
{
public:
	Control(struct ::zwlr_gamma_control_v1 *control, NightLight *light) : QtWayland::zwlr_gamma_control_v1(control), q(light) {}
	~Control() override { destroy(); }
	uint32_t size = 0;
	bool failed = false;

protected:
	void zwlr_gamma_control_v1_gamma_size(uint32_t s) override
	{
		size = s;
		q->send();
	}
	void zwlr_gamma_control_v1_failed() override { failed = true; }

private:
	NightLight *q;
};

NightLight *NightLight::instance()
{
	static NightLight *light = new NightLight;
	return light;
}

NightLight *NightLight::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

NightLight::NightLight() : QWaylandClientExtensionTemplate(1)
{
	m_plan.setInterval(60000);
	m_step.setInterval(40);
	connect(&m_plan, &QTimer::timeout, this, &NightLight::plan);
	connect(&m_step, &QTimer::timeout, this, [this] {
		const double goal = m_on ? 1 : 0;
		m_now += qBound(-0.04, goal - m_now, 0.04);
		if (std::abs(goal - m_now) < 0.001) {
			m_now = goal;
			m_step.stop();
		}
		send();
	});
	initialize();
}

void NightLight::start()
{
	connect(Prefs::instance(), &Prefs::changed, this, [this] {
		plan();
		if (m_on)
			send();
	});
	connect(qGuiApp, &QGuiApplication::screenAdded, this, [this] { if (m_on) send(); });
	connect(qGuiApp, &QGuiApplication::screenRemoved, this, [this](QScreen *s) { delete m_controls.take(s->name()); });
	plan();
}

void NightLight::setOn(bool on)
{
	/* Holds until the schedule changes its mind */
	if (on == m_on)
		return;
	m_on = on;
	m_step.start();
	emit changed();
	if (Prefs::instance()->get("nightlight.schedule", false).toBool() == false)
		Prefs::instance()->set("nightlight.on", on);
}

void NightLight::plan()
{
	const auto prefs = Prefs::instance();
	bool wanted;
	if (prefs->get("nightlight.schedule", false).toBool()) {
		const QTime from = QTime::fromString(prefs->get("nightlight.from", "20:00").toString(), "HH:mm");
		const QTime to = QTime::fromString(prefs->get("nightlight.to", "07:00").toString(), "HH:mm");
		const QTime now = QTime::currentTime();
		wanted = from <= to ? now >= from && now < to : now >= from || now < to;
		m_plan.start();
	} else {
		wanted = prefs->get("nightlight.on", false).toBool();
		m_plan.stop();
	}
	if (wanted != m_wanted) {
		m_wanted = wanted;
		if (m_on != wanted) {
			m_on = wanted;
			m_step.start();
			emit changed();
		}
	}
}

/* Color of a glowing body, for the range that matters here (Tanner Helland's fit) */
static void whitePoint(double kelvin, double &r, double &g, double &b)
{
	const double t = kelvin / 100;
	r = t <= 66 ? 1 : qBound(0.0, 329.698727446 * std::pow(t - 60, -0.1332047592) / 255, 1.0);
	g = t <= 66 ? qBound(0.0, (99.4708025861 * std::log(t) - 161.1195681661) / 255, 1.0)
		: qBound(0.0, 288.1221695283 * std::pow(t - 60, -0.0755148492) / 255, 1.0);
	b = t >= 66 ? 1 : t <= 19 ? 0 : qBound(0.0, (138.5177312231 * std::log(t - 10) - 305.0447927307) / 255, 1.0);
}

void NightLight::send()
{
	if (!isActive())
		return;
	if (m_now == 0 && !m_on) {
		/* Giving the control back restores the display's own colors */
		qDeleteAll(m_controls);
		m_controls.clear();
		return;
	}
	const double warmth = qBound(0.0, Prefs::instance()->get("nightlight.warmth", 55).toDouble() / 100, 1.0);
	double r, g, b;
	whitePoint(6500 - m_now * (900 + warmth * 3600), r, g, b);
	for (QScreen *screen : QGuiApplication::screens()) {
		Control *&control = m_controls[screen->name()];
		if (!control) {
			struct ::wl_output *output = outputOf(screen);
			if (!output)
				continue;
			control = new Control(get_gamma_control(output), this);
			continue; // the size comes first
		}
		if (!control->size || control->failed)
			continue;
		const size_t bytes = control->size * 3 * sizeof(quint16);
		const int fd = memfd_create("maxos-gamma", MFD_CLOEXEC);
		if (fd < 0)
			return;
		if (ftruncate(fd, bytes) == 0) {
			auto *ramp = static_cast<quint16 *>(mmap(nullptr, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0));
			if (ramp != MAP_FAILED) {
				for (uint32_t i = 0; i < control->size; i++) {
					const double v = 65535.0 * i / (control->size - 1);
					ramp[i] = v * r;
					ramp[i + control->size] = v * g;
					ramp[i + control->size * 2] = v * b;
				}
				munmap(ramp, bytes);
				control->set_gamma(fd);
			}
		}
		close(fd);
	}
}

/* --- Nobody there ------------------------------------------------------------ */

class Idle::Notice : public QtWayland::ext_idle_notification_v1
{
public:
	Notice(struct ::ext_idle_notification_v1 *notice, std::function<void()> away, std::function<void()> back)
		: QtWayland::ext_idle_notification_v1(notice), m_away(away), m_back(back) {}
	~Notice() override { destroy(); }

protected:
	void ext_idle_notification_v1_idled() override { m_away(); }
	void ext_idle_notification_v1_resumed() override { if (m_back) m_back(); }

private:
	std::function<void()> m_away, m_back;
};

class Idle::Switch : public QtWayland::zwlr_output_power_v1
{
public:
	Switch(struct ::zwlr_output_power_v1 *power) : QtWayland::zwlr_output_power_v1(power) {}
	~Switch() override { destroy(); }
};

Idle *Idle::instance()
{
	static Idle *idle = new Idle;
	return idle;
}

Idle::Idle() : QWaylandClientExtensionTemplate(1)
{
	m_plan.setSingleShot(true);
	m_plan.setInterval(200);
	connect(&m_plan, &QTimer::timeout, this, &Idle::plan);
	initialize();
}

void Idle::start()
{
	connect(Prefs::instance(), &Prefs::changed, &m_plan, qOverload<>(&QTimer::start));
	/* Plugged in and on battery have their own times */
	static bool battery = Power::instance()->property("onBattery").toBool();
	connect(Power::instance(), &Power::changed, this, [this] {
		const bool now = Power::instance()->property("onBattery").toBool();
		if (now != battery) {
			battery = now;
			m_plan.start();
		}
	});
	plan();
}

void Idle::screens(bool on)
{
	static DisplayPower *power = new DisplayPower;
	if (!power->isActive())
		return;
	for (QScreen *screen : QGuiApplication::screens()) {
		if (struct ::wl_output *output = outputOf(screen)) {
			Switch s(power->get_output_power(output));
			s.set_mode(on ? Switch::mode_on : Switch::mode_off);
		}
	}
}

void Idle::rest()
{
	auto *wayland = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
	if (!isActive() || !wayland || !wayland->seat())
		return;
	m_notices << new Notice(get_idle_notification(600, wayland->seat()), [this] { screens(false); },
		[this] { screens(true); m_plan.start(); });
}

void Idle::keepAwake(bool on)
{
	if (m_awake == on)
		return;
	m_awake = on;
	m_plan.start();
}

void Idle::plan()
{
	if (!isActive())
		return;
	qDeleteAll(m_notices);
	m_notices.clear();
	hint(false);
	if (m_awake)
		return;
	auto *wayland = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
	if (!wayland || !wayland->seat())
		return;
	const auto prefs = Prefs::instance();
	const bool battery = Power::instance()->property("onBattery").toBool();
	const QString kind = battery ? "power.battery." : "power.plugged.";
	const int off = prefs->get(kind + "screen", battery ? 5 : 10).toInt();
	const int sleep = prefs->get(kind + "sleep", battery ? 15 : 0).toInt();
	const bool lock = prefs->get("power.lock", true).toBool() && !Session::instance()->property("live").toBool();
	auto after = [&](int seconds, std::function<void()> away, std::function<void()> back = {}) {
		m_notices << new Notice(get_idle_notification(seconds * 1000, wayland->seat()), away, back);
	};
	if (off > 0) {
		after(off * 60, [this] { screens(false); }, [this] { screens(true); });
		/* A short grace time, so moving the mouse in time brings everything back */
		if (lock)
			after(off * 60 + 15, [] { Session::instance()->lock(); });
	}
	if (sleep > 0)
		after(sleep * 60, [] { if (Session::instance()->property("canSuspend").toBool()) Session::instance()->suspend(); });
	after(300, [this] { hint(true); }, [this] { hint(false); });
}

/* Tells the system that nobody is there. An update that may restart the computer at night waits for it. */
void Idle::hint(bool idle)
{
	if (m_hint == idle)
		return;
	m_hint = idle;
	QDBusMessage call = QDBusMessage::createMethodCall("org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
		"org.freedesktop.login1.Session", "SetIdleHint");
	call << idle;
	QDBusConnection::systemBus().asyncCall(call);
}
