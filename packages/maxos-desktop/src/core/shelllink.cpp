// SPDX-License-Identifier: GPL-3.0-or-later
#include "shelllink.h"

#include <QFile>
#include <QImage>
#include <QQmlEngine>
#include <unistd.h>

static int part(qreal v)
{
	return qRound(v * 10000);
}

class ShellLink::Events : public QtWayland::maxos_shell_v1
{
public:
	Events(ShellLink *link, struct ::maxos_shell_v1 *object) : QtWayland::maxos_shell_v1(object), q(link) {}

protected:
	void maxos_shell_v1_action(const QString &name) override { emit q->action(name); }
	void maxos_shell_v1_snap_menu(const QString &output, int32_t x, int32_t y, int32_t w, int32_t h) override
	{
		emit q->snapMenu(output, QRect(x, y, w, h));
	}
	void maxos_shell_v1_snap_menu_cancel() override { emit q->snapMenuCancelled(); }
	void maxos_shell_v1_snapped(const QString &output, int32_t x, int32_t y, int32_t w, int32_t h) override
	{
		emit q->snapped(output, QRectF(x / 10000., y / 10000., w / 10000., h / 10000.));
		q->m_beside.clear();
	}
	void maxos_shell_v1_keyboard_layout(uint32_t index, uint32_t count, const QString &name) override
	{
		q->m_layoutIndex = index;
		q->m_layouts = count;
		q->m_layout = name;
		emit q->keyboardLayoutChanged();
	}
	void maxos_shell_v1_outside_pressed() override { emit q->outsidePressed(); }
	void maxos_shell_v1_text_wanted(uint32_t wanted) override { emit q->textWanted(wanted); }
	void maxos_shell_v1_window_place(const QString &output, int32_t x, int32_t y, int32_t width, int32_t height) override
	{
		emit q->windowPlace(output, QRect(x, y, width, height));
	}
	void maxos_shell_v1_window_workspace(struct ::zwlr_foreign_toplevel_handle_v1 *window, uint32_t index) override
	{
		emit q->windowWorkspace(window, index);
	}
	void maxos_shell_v1_window_process(struct ::zwlr_foreign_toplevel_handle_v1 *window, uint32_t pid) override
	{
		emit q->windowProcess(window, pid);
	}
	void maxos_shell_v1_window_icon(struct ::zwlr_foreign_toplevel_handle_v1 *window, int32_t fd, uint32_t width, uint32_t height, uint32_t stride) override
	{
		QImage picture;
		QFile file;
		if (width && width <= 512 && height && height <= 512 && stride >= width * 4 && file.open(fd, QIODevice::ReadOnly)) {
			const qint64 length = qint64(stride) * height;
			if (uchar *pixels = file.size() >= length ? file.map(0, length) : nullptr)
				picture = QImage(pixels, int(width), int(height), int(stride), QImage::Format_ARGB32_Premultiplied).copy();
		}
		file.close();
		::close(fd);
		if (!picture.isNull())
			emit q->windowIcon(window, picture);
	}
	void maxos_shell_v1_window_attention(struct ::zwlr_foreign_toplevel_handle_v1 *window, uint32_t on) override
	{
		emit q->windowAttention(window, on);
	}
	void maxos_shell_v1_window_beside(struct ::zwlr_foreign_toplevel_handle_v1 *window) override { q->m_beside << window; }

private:
	ShellLink *q;
};

ShellLink *ShellLink::instance()
{
	static ShellLink *link = new ShellLink;
	return link;
}

ShellLink *ShellLink::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

ShellLink::ShellLink() : QWaylandClientExtensionTemplate(2)
{
	initialize();
}

void ShellLink::listen()
{
	if (!m_events && isActive())
		m_events = new Events(this, get_shell());
}

void ShellLink::snap(qreal x, qreal y, qreal w, qreal h)
{
	if (m_events)
		m_events->snap(part(x), part(y), part(w), part(h));
}

void ShellLink::snapActive(qreal x, qreal y, qreal w, qreal h)
{
	if (m_events)
		m_events->snap_active(part(x), part(y), part(w), part(h));
}

void ShellLink::listWindows()
{
	if (m_events)
		m_events->list_windows();
}

void ShellLink::listPlaces()
{
	if (m_events)
		m_events->list_places();
}

void ShellLink::moveWindow(struct ::zwlr_foreign_toplevel_handle_v1 *window, int index)
{
	if (m_events)
		m_events->move_window(window, index);
}

void ShellLink::setKeyboardLayout(int index)
{
	if (m_events)
		m_events->set_keyboard_layout(index);
}
