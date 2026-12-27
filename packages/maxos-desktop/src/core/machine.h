// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDateTime>
#include <QObject>
#include <QVariant>
#include "qml.h"
#include "system.h"

/* What this computer is made of */
class SysInfo : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(SysInfo)
	Q_PROPERTY(QString os MEMBER m_os CONSTANT)
	Q_PROPERTY(QString version MEMBER m_version CONSTANT)
	Q_PROPERTY(QString base MEMBER m_base CONSTANT)
	Q_PROPERTY(QString model MEMBER m_model CONSTANT)
	Q_PROPERTY(QString cpu MEMBER m_cpu CONSTANT)
	Q_PROPERTY(int cores MEMBER m_cores CONSTANT)
	Q_PROPERTY(QStringList gpus MEMBER m_gpus CONSTANT)
	Q_PROPERTY(qreal memory MEMBER m_memory CONSTANT) // GB
	Q_PROPERTY(QString kernel MEMBER m_kernel CONSTANT)
	Q_PROPERTY(QString firmware MEMBER m_firmware CONSTANT) // UEFI, UEFI with Secure Boot, BIOS
	Q_PROPERTY(bool secureBoot MEMBER m_secureBoot CONSTANT)
	Q_PROPERTY(bool encrypted MEMBER m_encrypted CONSTANT)
	Q_PROPERTY(bool touchpad MEMBER m_touchpad CONSTANT)
	Q_PROPERTY(bool laptop MEMBER m_laptop CONSTANT)

public:
	Q_INVOKABLE QString uptime() const;
	Q_INVOKABLE QVariantMap memoryNow() const; // total, used, free in MB, like "free -m"
	Q_INVOKABLE void rename(const QString &name);

signals:
	void failed(const QString &message);

private:
	SysInfo();
	QString m_os, m_version, m_base, m_model, m_cpu, m_kernel, m_firmware;
	QStringList m_gpus;
	int m_cores = 0;
	qreal m_memory = 0;
	bool m_secureBoot = false, m_encrypted = false, m_touchpad = false, m_laptop = false;
};

/* Time, languages and keyboards */
class Region : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(Region)
	Q_PROPERTY(QString timezone READ timezone NOTIFY changed)
	Q_PROPERTY(bool ntp READ ntp NOTIFY changed)
	Q_PROPERTY(QString language READ language NOTIFY changed)
	Q_PROPERTY(QString formats READ formats NOTIFY changed)

public:
	QString timezone() const;
	bool ntp() const;
	QString language() const;
	QString formats() const;
	Q_INVOKABLE QVariantList timezones() const; // value, text, note
	Q_INVOKABLE QVariantList languages() const; // value, text, english
	Q_INVOKABLE QVariantList keyboards() const; // value, text
	Q_INVOKABLE QString keyboardName(const QString &value) const;
	Q_INVOKABLE static QString day(const QDateTime &date); // weekday, day and month, the way the language orders them
	Q_INVOKABLE static QString zoneFor(const QString &language); // de_DE.UTF-8: Europe/Berlin
	Q_INVOKABLE static QString keyboardFor(const QString &language); // de_DE.UTF-8: de
	Q_INVOKABLE void setTimezone(const QString &zone);
	Q_INVOKABLE void setNtp(bool on);
	Q_INVOKABLE void setTime(const QDateTime &time);
	/* For this person. The language files have to exist, see maxos-admin locale. */
	Q_INVOKABLE void setLanguage(const QString &language, const QString &formats);
	Q_INVOKABLE bool installed(const QString &language) const;
	Q_INVOKABLE QString example(const QString &formats) const;

signals:
	void changed();
	void failed(const QString &message);

private:
	Region();
	void call(const char *method, const QVariantList &arguments);
};

/* Programs that start when someone signs in */
class Autostart : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(Autostart)
	Q_PROPERTY(QVariantList list READ list NOTIFY changed) // id, name, note, icon, on, own

public:
	QVariantList list() const;
	Q_INVOKABLE void set(const QString &id, bool on);
	Q_INVOKABLE void add(const QString &appId);
	Q_INVOKABLE void addCommand(const QString &name, const QString &command);
	Q_INVOKABLE void remove(const QString &id);

signals:
	void changed();

private:
	Autostart() = default;
};

/* Which program opens what */
class Defaults : public QObject
{
	Q_OBJECT
	MAXOS_SINGLETON(Defaults)
	Q_PROPERTY(int revision MEMBER m_revision NOTIFY changed)

public:
	Q_INVOKABLE QVariantList kinds() const; // id, title, icon, current, options [{ value, text }]
	Q_INVOKABLE void set(const QString &kind, const QString &appId);
	/* For one file type */
	Q_INVOKABLE QVariantList appsFor(const QString &mime) const; // id, name, icon, recommended
	Q_INVOKABLE QString defaultFor(const QString &mime) const;
	Q_INVOKABLE void setFor(const QString &mime, const QString &appId);
	Q_INVOKABLE QString typeOf(const QString &file) const;
	Q_INVOKABLE QString typeName(const QString &mime) const;

signals:
	void changed();

private:
	Defaults() = default;
	int m_revision = 0;
};
