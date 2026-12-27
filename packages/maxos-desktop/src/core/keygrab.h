// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QQuickItem>
#include <QtWaylandClient/QWaylandClientExtension>
#include "qml.h"
#include "qwayland-keyboard-shortcuts-inhibit-unstable-v1.h"

/* While active, the window gets every key, even Win and Alt+Tab */
class KeyGrab : public QQuickItem
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(bool active MEMBER m_active WRITE setActive NOTIFY changed)

public:
	using QQuickItem::QQuickItem;
	~KeyGrab() override;
	void setActive(bool active);

signals:
	void changed();

private:
	bool m_active = false;
	::zwp_keyboard_shortcuts_inhibitor_v1 *m_grab = nullptr;
};
