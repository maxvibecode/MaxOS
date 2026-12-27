// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QObject>
#include <QVariantList>
#include <QtQml/qqmlregistration.h>

struct xkb_compose_state;

/* What the keys of a keyboard layout write, for keyboards on the screen */
class KeyMap : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(bool keyboard READ keyboard CONSTANT) // there is a real one
	Q_PROPERTY(bool touchscreen READ touchscreen CONSTANT)
public:
	explicit KeyMap(QObject *parent = nullptr);
	~KeyMap() override;
	bool keyboard() const { return m_keyboard; }
	bool touchscreen() const { return m_touchscreen; }
	/* The four rows of the layout "de" or "de(nodeadkeys)"; with "" the one at this place in the computer's list.
	 * Each key is { text, sym } with four entries: alone, with Shift, with AltGr, with both. */
	Q_INVOKABLE QVariantList rows(const QString &layout, int number = 0) const;
	/* The text a key adds. An accent gives nothing yet; it goes onto the letter that follows. */
	Q_INVOKABLE QString type(uint sym);
	Q_INVOKABLE void forget(); // the accent that waits
private:
	bool m_keyboard = false, m_touchscreen = false;
	xkb_compose_state *m_compose = nullptr;
};
