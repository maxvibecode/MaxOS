// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QObject>
#include <QVariant>
#include "qml.h"

struct Shortcut
{
	const char *id, *group, *title;
	const char *keys; // in the window manager's spelling: W, A, S and C are Win, Alt, Shift and Ctrl
	const char *actions; // for the window manager
	bool fixed; // special keys that cannot be changed
	bool release = false; // when the key goes up, so other combinations keep working
};

/*
 * Every keyboard shortcut of the desktop. The defaults are here, changes are
 * part of the theme file, and the window manager gets the result.
 */
class Shortcuts : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	/* id, group, title, keys, shown, changed, fixed, works, custom, command */
	Q_PROPERTY(QVariantList list READ list NOTIFY changed)
	/* Settings can switch all of them off */
	Q_PROPERTY(bool on READ on NOTIFY changed)

public:
	static Shortcuts *instance();
	static Shortcuts *create(QQmlEngine *, QJSEngine *);
	static const QList<Shortcut> &defaults();

	QVariantList list() const;
	bool on() const;
	bool works(const Shortcut &s) const;
	QString keys(const QString &id) const;
	/* "Win + Shift + S", and nothing if the keys do nothing */
	Q_INVOKABLE QString shown(const QString &keys) const;
	Q_INVOKABLE QString shownFor(const QString &id) const;
	/* What a key press is called in a shortcut. Empty while only modifiers are down. */
	Q_INVOKABLE QString fromKey(int key, int modifiers, const QString &text) const;
	/* Name of the shortcut that uses these keys already */
	Q_INVOKABLE QString usedBy(const QString &keys, const QString &except) const;
	Q_INVOKABLE void set(const QString &id, const QString &keys);
	Q_INVOKABLE void reset(const QString &id);
	Q_INVOKABLE void resetAll();
	Q_INVOKABLE void addCustom(const QString &name, const QString &command, const QString &keys);
	Q_INVOKABLE void removeCustom(int index);

signals:
	void changed();

private:
	explicit Shortcuts(QObject *parent);
};
