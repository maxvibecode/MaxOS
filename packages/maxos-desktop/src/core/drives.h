// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QObject>
#include <QTimer>
#include <QVariant>
#include "qml.h"

/* Drives in use, with their space, and the people who use this computer */
class Drives : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	/* path, name, device, type, total, free (bytes), system, removable */
	Q_PROPERTY(QVariantList list READ list NOTIFY changed)

public:
	static Drives *create(QQmlEngine *, QJSEngine *);
	QVariantList list() const;
	Q_INVOKABLE static QString size(double bytes); // "12.4 GB"
	Q_INVOKABLE void refresh() { emit changed(); }

signals:
	void changed();

private:
	Drives() = default;
};

class People : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	/* name, fullName, admin, picture, me, uid */
	Q_PROPERTY(QVariantList list READ list NOTIFY changed)

public:
	static People *create(QQmlEngine *, QJSEngine *);
	QVariantList list() const;
	Q_INVOKABLE void refresh() { emit changed(); }
	/* A valid short name made from a full one */
	Q_INVOKABLE static QString shortName(const QString &fullName);
	/* Makes a square 256 pixel picture out of any picture; the new file or empty */
	Q_INVOKABLE static QString squarePicture(const QString &file);

signals:
	void changed();

private:
	People() = default;
};
