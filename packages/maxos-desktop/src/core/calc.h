// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QObject>
#include <QQmlEngine>
#include <QVariant>
#include <QtQml/qqmlregistration.h>

/* Works out what people type: "3*(4+5)", "20% of 80", "5 km in miles" */
class Calc : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON

public:
	using QObject::QObject;
	/* Returns ok, value, text (grouped, for display) and plain (for copying) */
	Q_INVOKABLE QVariantMap evaluate(const QString &text, bool degrees = true) const { return work(text, degrees); }
	Q_INVOKABLE QString format(double value) const { return show(value, true); }
	/* Units of a kind for the calculator's converter: length, weight ... */
	Q_INVOKABLE QStringList kinds() const;
	Q_INVOKABLE QVariantList units(const QString &kind) const; // id, name
	Q_INVOKABLE double convert(double value, const QString &from, const QString &to) const;

	static QVariantMap work(const QString &text, bool degrees = true);
	static QString show(long double value, bool grouped);
	/* Is it worth offering an answer for this search text? */
	static bool looksLikeMath(const QString &text);
};
