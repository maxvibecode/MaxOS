// SPDX-License-Identifier: GPL-3.0-or-later
#include "keygrab.h"

#include <QGuiApplication>
#include <QQuickWindow>
#include <qpa/qplatformnativeinterface.h>

class GrabManager : public QWaylandClientExtensionTemplate<GrabManager>, public QtWayland::zwp_keyboard_shortcuts_inhibit_manager_v1
{
public:
	GrabManager() : QWaylandClientExtensionTemplate(1) { initialize(); }
};

KeyGrab::~KeyGrab()
{
	setActive(false);
}

void KeyGrab::setActive(bool active)
{
	if (active == m_active)
		return;
	m_active = active;
	static GrabManager *manager = new GrabManager;
	if (active && window() && manager->isActive()) {
		auto *native = QGuiApplication::platformNativeInterface();
		auto *surface = static_cast<::wl_surface *>(native->nativeResourceForWindow("surface", window()));
		auto *seat = static_cast<::wl_seat *>(native->nativeResourceForIntegration("wl_seat"));
		if (surface && seat)
			m_grab = manager->inhibit_shortcuts(surface, seat);
	} else if (!active && m_grab) {
		zwp_keyboard_shortcuts_inhibitor_v1_destroy(m_grab);
		m_grab = nullptr;
	}
	emit changed();
}
