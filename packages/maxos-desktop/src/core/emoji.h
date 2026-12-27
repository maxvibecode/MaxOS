// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QObject>
#include <QStringList>
#include <QVariant>
#include "qml.h"

/* Emoji by group or name. The list is read when it is needed and not kept. */
class Emoji : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
public:
	/* Group is 0 to 8, or -1 for every one that fits the words */
	Q_INVOKABLE QVariantList find(int group, const QString &words = {}) const; // { text, name }
};
