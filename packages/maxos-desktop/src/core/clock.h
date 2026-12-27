// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QDateTime>
#include <QObject>
#include <QtQml/qqmlregistration.h>

/* What time it is, to the minute or to the second. It also moves at once when somebody sets the
 * clock or another time zone, and when the computer wakes up. */
class Clock : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QDateTime now READ now NOTIFY ticked)
	Q_PROPERTY(bool seconds READ seconds WRITE setSeconds NOTIFY secondsChanged)
public:
	explicit Clock(QObject *parent = nullptr);
	~Clock() override;
	QDateTime now() const { return m_now; }
	bool seconds() const { return m_seconds; }
	void setSeconds(bool on);
signals:
	void ticked();
	void secondsChanged();
private slots:
	void tick();
private:
	int m_timer;
	bool m_seconds = false;
	QDateTime m_now;
};
