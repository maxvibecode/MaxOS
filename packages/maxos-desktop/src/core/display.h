// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "qml.h"
#include "qwayland-ext-idle-notify-v1.h"
#include "qwayland-wlr-gamma-control-unstable-v1.h"
#include "qwayland-wlr-output-management-unstable-v1.h"
#include "qwayland-wlr-output-power-management-unstable-v1.h"

#include <QHash>
#include <QObject>
#include <QPointer>
#include <QTimer>
#include <QVariant>
#include <QtWaylandClient/QWaylandClientExtension>

/* Resolution, scale and arrangement of the displays */
class Displays : public QWaylandClientExtensionTemplate<Displays>, public QtWayland::zwlr_output_manager_v1
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	/* Each: name, title, internal, enabled, x, y, width, height, refresh (Hz), scale,
	 * turn (0 to 7), adaptive, modes [{ width, height, refresh, preferred }], millimeters */
	Q_PROPERTY(QVariantList list READ list NOTIFY changed)

public:
	static Displays *instance();
	static Displays *create(QQmlEngine *, QJSEngine *);
	QVariantList list() const { return m_list; }
	/* Same format as the list. Remembered for this set of displays when keep is true. */
	Q_INVOKABLE void apply(const QVariantList &displays, bool keep = true);
	Q_INVOKABLE void project(const QString &mode); // internal, mirror, extend or external
	/* Scale that gives text its usual size on a display like this */
	Q_INVOKABLE static double fittingScale(int width, int height, int millimeters);
	/* Set displays up as remembered; only the shell does this */
	void manage();
	/* With another display the built-in one goes off below a closed lid, and nothing else happens.
	 * Without one, or when that one is taken away, shut() says so. */
	Q_INVOKABLE void setLid(bool closed, bool tell = true);

signals:
	void changed();
	void applied(bool ok);
	void shut();

protected:
	void zwlr_output_manager_v1_head(struct ::zwlr_output_head_v1 *head) override;
	void zwlr_output_manager_v1_done(uint32_t serial) override;

private:
	Displays();
	class Head;
	class Mode;
	class Configuration;
	friend class Head;
	QString setKey() const;
	QList<Head *> m_heads;
	QVariantList m_list;
	uint32_t m_serial = 0;
	bool m_managed = false, m_lid = false;
	QString m_lastKey;
};

/* Warmer colors in the evening */
class NightLight : public QWaylandClientExtensionTemplate<NightLight>, public QtWayland::zwlr_gamma_control_manager_v1
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(bool on READ on WRITE setOn NOTIFY changed) // right now
	Q_PROPERTY(bool available READ available NOTIFY changed)

public:
	static NightLight *instance();
	static NightLight *create(QQmlEngine *, QJSEngine *);
	bool on() const { return m_on; }
	void setOn(bool on);
	bool available() const { return isActive(); }
	void start();

signals:
	void changed();

private:
	NightLight();
	class Control;
	void plan();
	void send();
	bool m_on = false, m_wanted = false;
	QHash<QString, Control *> m_controls;
	QTimer m_plan, m_step;
	double m_now = 0; // 0 for normal colors, 1 for full warmth
};

/* Turns displays off, locks and sleeps when nobody is there */
class Idle : public QWaylandClientExtensionTemplate<Idle>, public QtWayland::ext_idle_notifier_v1
{
	Q_OBJECT
public:
	static Idle *instance();
	void start();
	void rest(); // displays off now
	void keepAwake(bool on); // a film or a game is running

private:
	Idle();
	class Notice;
	class Switch;
	void plan();
	void screens(bool on);
	void hint(bool idle);
	QList<Notice *> m_notices;
	QHash<QString, Switch *> m_switches;
	QTimer m_plan;
	bool m_awake = false, m_hint = false;
};

/* The protocol that switches displays off and on */
class DisplayPower : public QWaylandClientExtensionTemplate<DisplayPower>, public QtWayland::zwlr_output_power_manager_v1
{
	Q_OBJECT
public:
	DisplayPower() : QWaylandClientExtensionTemplate(1) { initialize(); }
};
