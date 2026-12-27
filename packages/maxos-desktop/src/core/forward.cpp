// SPDX-License-Identifier: GPL-3.0-or-later
#include "shelllink.h"

#include "qwayland-xdg-activation-v1.h"
#include <QGuiApplication>
#include <QPointer>
#include <QWindow>
#include <qpa/qplatformwindow_p.h>

class Activation : public QWaylandClientExtensionTemplate<Activation>, public QtWayland::xdg_activation_v1
{
public:
	Activation() : QWaylandClientExtensionTemplate(1) { initialize(); }
};

class Ticket : public QtWayland::xdg_activation_token_v1
{
public:
	Ticket(Activation *to, QWindow *window) : QtWayland::xdg_activation_token_v1(to->get_activation_token()), m_to(to), m_window(window)
	{
		auto *app = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
		if (app && app->seat())
			set_serial(0, app->seat()); // no input of its own: the window manager decides
		commit();
	}

protected:
	void xdg_activation_token_v1_done(const QString &token) override
	{
		auto *native = m_window ? m_window->nativeInterface<QNativeInterface::Private::QWaylandWindow>() : nullptr;
		if (native && native->surface())
			m_to->activate(token, native->surface());
		destroy();
		delete this;
	}

private:
	Activation *m_to;
	QPointer<QWindow> m_window;
};

void bringForward(QWindow *window)
{
	static auto *activation = new Activation;
	if (activation->isActive())
		new Ticket(activation, window);
	else
		window->requestActivate();
}
