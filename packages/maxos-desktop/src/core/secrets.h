// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QObject>
#include "qml.h"

/* Passwords in the keyring of the person, which opens with their own password at sign-in */
class Secrets : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON

public:
	using QObject::QObject;
	Q_INVOKABLE QString get(const QString &what); // empty when there is none
	Q_INVOKABLE bool keep(const QString &what, const QString &label, const QString &secret);
	Q_INVOKABLE void forget(const QString &what);
};
