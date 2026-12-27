// SPDX-License-Identifier: GPL-3.0-or-later
/*
 * maxos-tray: shows the tray icons of Windows programs and older X11 programs in the taskbar.
 *
 * They dock a small window into "the system tray" (freedesktop's System Tray and XEMBED
 * protocols). This program is that tray. It keeps every icon window out of sight, reads its
 * picture and offers it as a StatusNotifierItem, which the taskbar understands. Clicks go the
 * other way. The window manager starts it together with Xwayland and it ends with it.
 */
#include <errno.h>
#include <poll.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <systemd/sd-bus.h>
#include <time.h>
#include <unistd.h>
#include <xcb/composite.h>
#include <xcb/damage.h>
#include <xcb/xcb.h>
#include <xcb/xfixes.h>

#define SIZE 32
#define AWAY -200

struct icon {
	struct icon *next;
	xcb_window_t window, box; /* the program's window and the box it sits in */
	xcb_damage_damage_t damage;
	sd_bus *bus; /* one connection each: the taskbar removes an icon when its connection ends */
	bool registered, shown;
	int width, height;
	uint32_t *pixels; /* ARGB, first byte is alpha, as StatusNotifierItem wants it */
	char title[160];
	uint64_t read_at, home_at; /* when to read the picture again, when to put the box away */
	int w, h; /* of the window */
};

static xcb_connection_t *x;
static xcb_screen_t *screen;
static xcb_window_t tray;
static xcb_visualid_t visual;
static xcb_colormap_t colors;
static uint8_t damage_event;
static struct icon *icons;
static bool debug;

static struct { xcb_atom_t selection, opcode, orientation, visual, manager, xembed, xembed_info, name, utf8, type, tooltip; } atoms;

static uint64_t now(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000ull + t.tv_nsec / 1000000;
}

static xcb_atom_t atom(const char *name)
{
	xcb_intern_atom_reply_t *r = xcb_intern_atom_reply(x, xcb_intern_atom(x, 0, strlen(name), name), NULL);
	xcb_atom_t a = r ? r->atom : XCB_ATOM_NONE;
	free(r);
	return a;
}

/* --- what the taskbar asks --------------------------------------------------- */

static int get_text(sd_bus *b, const char *path, const char *interface, const char *property, sd_bus_message *reply, void *data, sd_bus_error *error)
{
	struct icon *i = data;
	const char *text = "";
	(void)b, (void)path, (void)interface, (void)error;
	if (!strcmp(property, "Category"))
		text = "ApplicationStatus";
	else if (!strcmp(property, "Id") || !strcmp(property, "Title"))
		text = i->title;
	else if (!strcmp(property, "Status"))
		text = "Active";
	return sd_bus_message_append(reply, "s", text);
}

static int get_picture(sd_bus *b, const char *path, const char *interface, const char *property, sd_bus_message *reply, void *data, sd_bus_error *error)
{
	struct icon *i = data;
	(void)b, (void)path, (void)interface, (void)property, (void)error;
	int r = sd_bus_message_open_container(reply, 'a', "(iiay)");
	if (r >= 0 && i->pixels) {
		r = sd_bus_message_open_container(reply, 'r', "iiay");
		if (r >= 0)
			r = sd_bus_message_append(reply, "ii", i->width, i->height);
		if (r >= 0)
			r = sd_bus_message_append_array(reply, 'y', i->pixels, 4 * (size_t)i->width * i->height);
		if (r >= 0)
			r = sd_bus_message_close_container(reply);
	}
	return r < 0 ? r : sd_bus_message_close_container(reply);
}

static int get_tip(sd_bus *b, const char *path, const char *interface, const char *property, sd_bus_message *reply, void *data, sd_bus_error *error)
{
	struct icon *i = data;
	(void)b, (void)path, (void)interface, (void)property, (void)error;
	return sd_bus_message_append(reply, "(sa(iiay)ss)", "", 0, i->title, "");
}

static int get_no(sd_bus *b, const char *path, const char *interface, const char *property, sd_bus_message *reply, void *data, sd_bus_error *error)
{
	(void)b, (void)path, (void)interface, (void)property, (void)data, (void)error;
	return sd_bus_message_append(reply, "b", 0);
}

/* The program looks where the pointer is and opens its menu there, so its window has to be there too */
static void press(struct icon *i, int button, int px, int py)
{
	xcb_configure_window(x, i->box, XCB_CONFIG_WINDOW_X | XCB_CONFIG_WINDOW_Y | XCB_CONFIG_WINDOW_STACK_MODE, (uint32_t[]) { px, py, XCB_STACK_MODE_ABOVE });
	xcb_configure_notify_event_t moved = { .response_type = XCB_CONFIGURE_NOTIFY, .event = i->window, .window = i->window, .x = px, .y = py, .width = i->w, .height = i->h };
	xcb_send_event(x, 0, i->window, XCB_EVENT_MASK_STRUCTURE_NOTIFY, (char *)&moved);
	xcb_button_press_event_t e = { .response_type = XCB_BUTTON_PRESS, .detail = button, .time = (uint32_t)now(), .root = screen->root, .event = i->window,
		.root_x = px, .root_y = py, .event_x = 0, .event_y = 0, .same_screen = 1 };
	xcb_send_event(x, 0, i->window, XCB_EVENT_MASK_BUTTON_PRESS, (char *)&e);
	e.response_type = XCB_BUTTON_RELEASE;
	e.time += 20;
	e.state = button <= 5 ? XCB_BUTTON_MASK_1 << (button - 1) : 0;
	xcb_send_event(x, 0, i->window, XCB_EVENT_MASK_BUTTON_RELEASE, (char *)&e);
	xcb_flush(x);
	i->home_at = now() + 400;
}

static int click(sd_bus_message *m, void *data, sd_bus_error *error)
{
	int px = 0, py = 0;
	const char *what = sd_bus_message_get_member(m);
	(void)error;
	int r = sd_bus_message_read(m, "ii", &px, &py);
	if (r < 0)
		return r;
	press(data, !strcmp(what, "Activate") ? 1 : !strcmp(what, "ContextMenu") ? 3 : 2, px, py);
	return sd_bus_reply_method_return(m, "");
}

static int scroll(sd_bus_message *m, void *data, sd_bus_error *error)
{
	struct icon *i = data;
	int amount = 0;
	const char *direction = "";
	(void)error;
	int r = sd_bus_message_read(m, "is", &amount, &direction);
	if (r < 0)
		return r;
	press(i, amount > 0 ? 4 : 5, AWAY, AWAY);
	return sd_bus_reply_method_return(m, "");
}

static const sd_bus_vtable item[] = {
	SD_BUS_VTABLE_START(0),
	SD_BUS_PROPERTY("Category", "s", get_text, 0, 0),
	SD_BUS_PROPERTY("Id", "s", get_text, 0, 0),
	SD_BUS_PROPERTY("Title", "s", get_text, 0, 0),
	SD_BUS_PROPERTY("Status", "s", get_text, 0, 0),
	SD_BUS_PROPERTY("IconName", "s", get_text, 0, 0),
	SD_BUS_PROPERTY("IconPixmap", "a(iiay)", get_picture, 0, 0),
	SD_BUS_PROPERTY("ToolTip", "(sa(iiay)ss)", get_tip, 0, 0),
	SD_BUS_PROPERTY("ItemIsMenu", "b", get_no, 0, 0),
	SD_BUS_METHOD("Activate", "ii", "", click, SD_BUS_VTABLE_UNPRIVILEGED),
	SD_BUS_METHOD("SecondaryActivate", "ii", "", click, SD_BUS_VTABLE_UNPRIVILEGED),
	SD_BUS_METHOD("ContextMenu", "ii", "", click, SD_BUS_VTABLE_UNPRIVILEGED),
	SD_BUS_METHOD("Scroll", "is", "", scroll, SD_BUS_VTABLE_UNPRIVILEGED),
	SD_BUS_SIGNAL("NewIcon", "", 0),
	SD_BUS_SIGNAL("NewTitle", "", 0),
	SD_BUS_SIGNAL("NewToolTip", "", 0),
	SD_BUS_SIGNAL("NewStatus", "s", 0),
	SD_BUS_VTABLE_END
};

/* --- the icon windows -------------------------------------------------------- */

static void read_title(struct icon *i)
{
	char text[sizeof i->title] = "";
	const struct { xcb_atom_t property, type; } where[] = { { atoms.name, atoms.utf8 }, { XCB_ATOM_WM_NAME, XCB_ATOM_ANY } };
	for (int n = 0; n < 2 && !text[0]; n++) {
		xcb_get_property_reply_t *r = xcb_get_property_reply(x, xcb_get_property(x, 0, i->window, where[n].property, where[n].type, 0, sizeof text / 4 - 1), NULL);
		if (r && r->format == 8) {
			int length = xcb_get_property_value_length(r);
			if (length > (int)sizeof text - 1)
				length = sizeof text - 1;
			memcpy(text, xcb_get_property_value(r), length);
			text[length] = 0;
		}
		free(r);
	}
	if (strcmp(text, i->title)) {
		strcpy(i->title, text);
		if (i->registered) {
			sd_bus_emit_signal(i->bus, "/StatusNotifierItem", "org.kde.StatusNotifierItem", "NewTitle", "");
			sd_bus_emit_signal(i->bus, "/StatusNotifierItem", "org.kde.StatusNotifierItem", "NewToolTip", "");
		}
	}
}

/* Copies the picture of the icon window, without the empty border around it */
static void read_picture(struct icon *i)
{
	xcb_get_geometry_reply_t *g = xcb_get_geometry_reply(x, xcb_get_geometry(x, i->window), NULL);
	if (!g)
		return;
	const int w = g->width, h = g->height, depth = g->depth;
	free(g);
	if (w < 4 || h < 4 || w > 256 || h > 256 || (depth != 24 && depth != 32))
		return;
	const xcb_pixmap_t copy = xcb_generate_id(x);
	xcb_composite_name_window_pixmap(x, i->window, copy);
	xcb_get_image_reply_t *image = xcb_get_image_reply(x, xcb_get_image(x, XCB_IMAGE_FORMAT_Z_PIXMAP, copy, 0, 0, w, h, ~0u), NULL);
	xcb_free_pixmap(x, copy);
	if (!image || xcb_get_image_data_length(image) < 4 * w * h) {
		free(image);
		return;
	}
	const uint32_t *from = (const uint32_t *)xcb_get_image_data(image);
	bool any = false;
	int left = w, top = h, right = 0, bottom = 0;
	for (int p = 0; p < w * h; p++)
		any |= from[p] >> 24;
	const bool solid = depth == 24 || !any;
	bool drawn = false;
	for (int p = 0; p < w * h; p++) {
		drawn |= (from[p] & 0xffffff) != 0;
		if (solid || from[p] >> 24) {
			if (p % w < left) left = p % w;
			if (p % w > right) right = p % w;
			if (p / w < top) top = p / w;
			if (p / w > bottom) bottom = p / w;
		}
	}
	if (!drawn && !any) { /* nothing painted yet */
		free(image);
		i->read_at = now() + 300;
		return;
	}
	/* a square around the picture, so that it isn't stretched */
	int side = right - left > bottom - top ? right - left + 1 : bottom - top + 1;
	uint32_t *to = calloc((size_t)side * side, 4);
	if (!to) {
		free(image);
		return;
	}
	const int dx = (side - (right - left + 1)) / 2, dy = (side - (bottom - top + 1)) / 2;
	for (int py = top; py <= bottom; py++) {
		for (int px = left; px <= right; px++) {
			const uint32_t c = from[py * w + px];
			uint32_t a = solid ? 255 : c >> 24, r = c >> 16 & 255, gr = c >> 8 & 255, bl = c & 255;
			if (!solid && a && a < 255) { /* the picture has its colors multiplied with alpha */
				r = r * 255 / a > 255 ? 255 : r * 255 / a;
				gr = gr * 255 / a > 255 ? 255 : gr * 255 / a;
				bl = bl * 255 / a > 255 ? 255 : bl * 255 / a;
			}
			const uint8_t bytes[4] = { a, r, gr, bl };
			memcpy(&to[(py - top + dy) * side + px - left + dx], bytes, 4);
		}
	}
	free(image);
	if (i->pixels && i->width == side && !memcmp(i->pixels, to, 4 * (size_t)side * side)) {
		free(to);
		return;
	}
	free(i->pixels);
	i->pixels = to;
	i->width = i->height = side;
	if (debug)
		fprintf(stderr, "icon %x: %dx%d of %dx%d, depth %d, \"%s\"\n", i->window, side, side, w, h, depth, i->title);
	if (i->registered)
		sd_bus_emit_signal(i->bus, "/StatusNotifierItem", "org.kde.StatusNotifierItem", "NewIcon", "");
}

static void show(struct icon *i)
{
	if (i->registered || !i->pixels)
		return;
	if (!i->bus && sd_bus_open_user(&i->bus) < 0)
		return;
	if (sd_bus_add_object_vtable(i->bus, NULL, "/StatusNotifierItem", "org.kde.StatusNotifierItem", item, i) < 0)
		return;
	i->registered = sd_bus_call_method_async(i->bus, NULL, "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher",
		"RegisterStatusNotifierItem", NULL, NULL, "s", "/StatusNotifierItem") >= 0;
}

static void hide(struct icon *i)
{
	i->bus = sd_bus_flush_close_unref(i->bus);
	i->registered = false;
}

static bool wants_to_show(xcb_window_t w)
{
	bool yes = true;
	xcb_get_property_reply_t *r = xcb_get_property_reply(x, xcb_get_property(x, 0, w, atoms.xembed_info, atoms.xembed_info, 0, 2), NULL);
	if (r && r->format == 32 && xcb_get_property_value_length(r) >= 8)
		yes = ((uint32_t *)xcb_get_property_value(r))[1] & 1;
	free(r);
	return yes;
}

static void dock(xcb_window_t w)
{
	for (struct icon *i = icons; i; i = i->next)
		if (i->window == w)
			return;
	struct icon *i = calloc(1, sizeof *i);
	if (!i)
		return;
	i->window = w;
	i->box = xcb_generate_id(x);
	/* one invisible pixel, far away until somebody clicks */
	xcb_create_window(x, 32, i->box, screen->root, AWAY, AWAY, 1, 1, 0, XCB_WINDOW_CLASS_INPUT_OUTPUT, visual,
		XCB_CW_BACK_PIXEL | XCB_CW_BORDER_PIXEL | XCB_CW_OVERRIDE_REDIRECT | XCB_CW_EVENT_MASK | XCB_CW_COLORMAP,
		(uint32_t[]) { 0, 0, 1, XCB_EVENT_MASK_SUBSTRUCTURE_NOTIFY, colors });
	xcb_change_property(x, XCB_PROP_MODE_REPLACE, i->box, atoms.type, XCB_ATOM_ATOM, 32, 1, &atoms.tooltip); /* never gets the keyboard */
	xcb_composite_redirect_subwindows(x, i->box, XCB_COMPOSITE_REDIRECT_MANUAL);
	xcb_change_window_attributes(x, w, XCB_CW_EVENT_MASK, (uint32_t[]) { XCB_EVENT_MASK_STRUCTURE_NOTIFY | XCB_EVENT_MASK_PROPERTY_CHANGE });
	xcb_change_save_set(x, XCB_SET_MODE_INSERT, w);
	xcb_reparent_window(x, w, i->box, 0, 0);
	/* Windows programs come with the right size and paint badly after a change; others wait for one */
	xcb_get_geometry_reply_t *g = xcb_get_geometry_reply(x, xcb_get_geometry(x, w), NULL);
	i->w = g ? g->width : 0;
	i->h = g ? g->height : 0;
	free(g);
	if (i->w < 16 || i->h < 16 || i->w > 64 || i->h > 64) {
		i->w = i->h = SIZE;
		xcb_configure_window(x, w, XCB_CONFIG_WINDOW_WIDTH | XCB_CONFIG_WINDOW_HEIGHT, (uint32_t[]) { SIZE, SIZE });
	}
	i->damage = xcb_generate_id(x);
	xcb_damage_create(x, i->damage, w, XCB_DAMAGE_REPORT_LEVEL_NON_EMPTY);
	xcb_client_message_event_t e = { .response_type = XCB_CLIENT_MESSAGE, .format = 32, .window = w, .type = atoms.xembed, .data.data32 = { (uint32_t)now(), 0, 0, i->box, 0 } };
	xcb_send_event(x, 0, w, XCB_EVENT_MASK_NO_EVENT, (char *)&e);
	xcb_map_window(x, i->box);
	i->shown = wants_to_show(w);
	if (i->shown)
		xcb_map_window(x, w);
	read_title(i);
	i->read_at = now() + 120;
	i->next = icons;
	icons = i;
	xcb_flush(x);
}

static void drop(xcb_window_t w)
{
	for (struct icon **p = &icons; *p; p = &(*p)->next) {
		struct icon *i = *p;
		if (i->window != w)
			continue;
		*p = i->next;
		hide(i);
		xcb_destroy_window(x, i->box);
		xcb_flush(x);
		free(i->pixels);
		free(i);
		return;
	}
}

static struct icon *find(xcb_window_t w)
{
	struct icon *i = icons;
	while (i && i->window != w)
		i = i->next;
	return i;
}

static void handle(xcb_generic_event_t *event)
{
	const uint8_t type = event->response_type & 0x7f;
	if (type == damage_event + XCB_DAMAGE_NOTIFY) {
		struct icon *i = find(((xcb_damage_notify_event_t *)event)->drawable);
		if (i) {
			xcb_damage_subtract(x, i->damage, XCB_NONE, XCB_NONE);
			if (!i->read_at)
				i->read_at = now() + 60; /* wait until it is painted completely */
		}
	} else if (type == XCB_CLIENT_MESSAGE) {
		xcb_client_message_event_t *e = (void *)event;
		if (e->type == atoms.opcode && e->data.data32[1] == 0)
			dock(e->data.data32[2]);
	} else if (type == XCB_DESTROY_NOTIFY) {
		drop(((xcb_destroy_notify_event_t *)event)->window);
	} else if (type == XCB_REPARENT_NOTIFY) {
		xcb_reparent_notify_event_t *e = (void *)event;
		struct icon *i = find(e->window);
		if (i && e->parent != i->box)
			drop(e->window);
	} else if (type == XCB_PROPERTY_NOTIFY) {
		xcb_property_notify_event_t *e = (void *)event;
		struct icon *i = find(e->window);
		if (i && (e->atom == atoms.name || e->atom == XCB_ATOM_WM_NAME)) {
			read_title(i);
		} else if (i && e->atom == atoms.xembed_info) {
			const bool wanted = wants_to_show(e->window);
			if (wanted && !i->shown) {
				xcb_map_window(x, e->window);
				i->read_at = now() + 120;
			} else if (!wanted && i->shown) {
				xcb_unmap_window(x, e->window);
				hide(i);
			}
			i->shown = wanted;
		}
	} else if (type == XCB_SELECTION_CLEAR) {
		exit(0); /* another tray took over */
	}
}

int main(void)
{
	int number = 0;
	debug = getenv("MAXOS_TRAY_DEBUG");
	x = xcb_connect(NULL, &number);
	if (xcb_connection_has_error(x))
		return 1;
	xcb_screen_iterator_t s = xcb_setup_roots_iterator(xcb_get_setup(x));
	while (number-- > 0)
		xcb_screen_next(&s);
	screen = s.data;
	const xcb_query_extension_reply_t *damage = xcb_get_extension_data(x, &xcb_damage_id), *composite = xcb_get_extension_data(x, &xcb_composite_id);
	if (!damage || !damage->present || !composite || !composite->present)
		return 1;
	damage_event = damage->first_event;
	free(xcb_damage_query_version_reply(x, xcb_damage_query_version(x, 1, 1), NULL));
	free(xcb_composite_query_version_reply(x, xcb_composite_query_version(x, 0, 4), NULL));
	/* Xwayland ends when no program needs it any more; this one doesn't count */
	const xcb_query_extension_reply_t *fixes = xcb_get_extension_data(x, &xcb_xfixes_id);
	if (fixes && fixes->present) {
		free(xcb_xfixes_query_version_reply(x, xcb_xfixes_query_version(x, 6, 0), NULL));
		xcb_xfixes_set_client_disconnect_mode(x, XCB_XFIXES_CLIENT_DISCONNECT_FLAGS_TERMINATE);
	}

	atoms.selection = atom("_NET_SYSTEM_TRAY_S0");
	atoms.opcode = atom("_NET_SYSTEM_TRAY_OPCODE");
	atoms.orientation = atom("_NET_SYSTEM_TRAY_ORIENTATION");
	atoms.visual = atom("_NET_SYSTEM_TRAY_VISUAL");
	atoms.manager = atom("MANAGER");
	atoms.xembed = atom("_XEMBED");
	atoms.xembed_info = atom("_XEMBED_INFO");
	atoms.name = atom("_NET_WM_NAME");
	atoms.utf8 = atom("UTF8_STRING");
	atoms.type = atom("_NET_WM_WINDOW_TYPE");
	atoms.tooltip = atom("_NET_WM_WINDOW_TYPE_TOOLTIP");

	/* Icons with soft edges need a visual with transparency */
	for (xcb_depth_iterator_t d = xcb_screen_allowed_depths_iterator(screen); d.rem && !visual; xcb_depth_next(&d))
		if (d.data->depth == 32)
			for (xcb_visualtype_iterator_t v = xcb_depth_visuals_iterator(d.data); v.rem && !visual; xcb_visualtype_next(&v))
				if (v.data->_class == XCB_VISUAL_CLASS_TRUE_COLOR && v.data->red_mask == 0xff0000)
					visual = v.data->visual_id;
	if (!visual)
		return 1;
	colors = xcb_generate_id(x);
	xcb_create_colormap(x, XCB_COLORMAP_ALLOC_NONE, colors, screen->root, visual);

	tray = xcb_generate_id(x);
	xcb_create_window(x, XCB_COPY_FROM_PARENT, tray, screen->root, AWAY, AWAY, 1, 1, 0, XCB_WINDOW_CLASS_INPUT_OUTPUT, screen->root_visual,
		XCB_CW_OVERRIDE_REDIRECT | XCB_CW_EVENT_MASK, (uint32_t[]) { 1, XCB_EVENT_MASK_STRUCTURE_NOTIFY });
	xcb_change_property(x, XCB_PROP_MODE_REPLACE, tray, atoms.orientation, XCB_ATOM_CARDINAL, 32, 1, (uint32_t[]) { 0 });
	xcb_change_property(x, XCB_PROP_MODE_REPLACE, tray, atoms.visual, XCB_ATOM_VISUALID, 32, 1, &visual);
	xcb_set_selection_owner(x, tray, atoms.selection, XCB_CURRENT_TIME);
	xcb_get_selection_owner_reply_t *owner = xcb_get_selection_owner_reply(x, xcb_get_selection_owner(x, atoms.selection), NULL);
	if (!owner || owner->owner != tray)
		return 0;
	free(owner);
	xcb_client_message_event_t here = { .response_type = XCB_CLIENT_MESSAGE, .format = 32, .window = screen->root, .type = atoms.manager, .data.data32 = { XCB_CURRENT_TIME, atoms.selection, tray, 0, 0 } };
	xcb_send_event(x, 0, screen->root, XCB_EVENT_MASK_STRUCTURE_NOTIFY, (char *)&here);
	xcb_flush(x);

	for (;;) {
		xcb_generic_event_t *event;
		while ((event = xcb_poll_for_event(x))) {
			handle(event);
			free(event);
		}
		if (xcb_connection_has_error(x))
			return 0; /* Xwayland ended */
		const uint64_t time = now();
		int wait = -1, count = 1;
		struct pollfd fds[64] = { { .fd = xcb_get_file_descriptor(x), .events = POLLIN } };
		for (struct icon *i = icons; i; i = i->next) {
			if (i->read_at && i->read_at <= time) {
				i->read_at = 0;
				if (i->shown) {
					read_picture(i);
					show(i);
				}
			}
			if (i->home_at && i->home_at <= time) {
				i->home_at = 0;
				xcb_configure_window(x, i->box, XCB_CONFIG_WINDOW_X | XCB_CONFIG_WINDOW_Y, (uint32_t[]) { AWAY, AWAY });
			}
			for (int n = 0; n < 2; n++) {
				const uint64_t at = n ? i->home_at : i->read_at;
				if (at && (wait < 0 || (int64_t)(at - time) < wait))
					wait = at > time ? (int)(at - time) : 0;
			}
			if (i->bus) {
				while (sd_bus_process(i->bus, NULL) > 0)
					;
				if (count < 64) {
					fds[count].fd = sd_bus_get_fd(i->bus);
					fds[count++].events = sd_bus_get_events(i->bus);
				}
			}
		}
		xcb_flush(x);
		if ((event = xcb_poll_for_queued_event(x))) { /* replies above may have brought events along */
			handle(event);
			free(event);
			continue;
		}
		if (poll(fds, count, wait) < 0 && errno != EINTR)
			return 1;
	}
}
