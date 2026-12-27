// SPDX-License-Identifier: GPL-3.0-or-later
#include "clock.h"
#include <QDBusConnection>
#include <QSocketNotifier>
#include <sys/timerfd.h>
#include <unistd.h>

Clock::Clock(QObject *parent) : QObject(parent), m_timer(timerfd_create(CLOCK_REALTIME, TFD_NONBLOCK | TFD_CLOEXEC))
{
	if (m_timer >= 0)
		connect(new QSocketNotifier(m_timer, QSocketNotifier::Read, this), &QSocketNotifier::activated, this, &Clock::tick);
	QDBusConnection::systemBus().connect(QString(), "/org/freedesktop/timedate1", "org.freedesktop.DBus.Properties",
		"PropertiesChanged", this, SLOT(tick()));
	tick();
}

Clock::~Clock()
{
	if (m_timer >= 0)
		close(m_timer);
}

void Clock::setSeconds(bool on)
{
	if (on == m_seconds)
		return;
	m_seconds = on;
	emit secondsChanged();
	tick();
}

void Clock::tick()
{
	uint64_t times;
	if (read(m_timer, &times, sizeof times) < 0) {
		/* The clock was set, or this wasn't about the timer at all */
	}
	m_now = QDateTime::currentDateTime();
	const qint64 now = m_now.toSecsSinceEpoch(), step = m_seconds ? 1 : 60;
	itimerspec next {};
	next.it_value.tv_sec = now - now % step + step;
	timerfd_settime(m_timer, TFD_TIMER_ABSTIME | TFD_TIMER_CANCEL_ON_SET, &next, nullptr);
	emit ticked();
}
