// SPDX-License-Identifier: GPL-2.0-only
/*
 * Lets a window have all keys while it is in use: remote desktops, virtual
 * machines and the place in Settings where a new shortcut is pressed.
 * Shortcuts with the ToggleKeybinds action keep working, as a way out.
 */
#include "shortcuts-inhibit.h"
#include <stdlib.h>
#include <wlr/types/wlr_keyboard_shortcuts_inhibit_v1.h>
#include <wlr/types/wlr_seat.h>
#include "common/mem.h"
#include "labwc.h"

struct wish {
	struct wlr_keyboard_shortcuts_inhibitor_v1 *inhibitor;
	struct wl_listener destroy;
	struct wl_list link;
};

static struct wl_list wishes;
static struct wl_listener new_inhibitor;
static struct wl_listener manager_destroy;

static void
handle_destroy(struct wl_listener *listener, void *data)
{
	struct wish *wish = wl_container_of(listener, wish, destroy);
	wl_list_remove(&wish->destroy.link);
	wl_list_remove(&wish->link);
	free(wish);
}

static void
handle_new_inhibitor(struct wl_listener *listener, void *data)
{
	struct wish *wish = znew(*wish);
	wish->inhibitor = data;
	wish->destroy.notify = handle_destroy;
	wl_signal_add(&wish->inhibitor->events.destroy, &wish->destroy);
	wl_list_insert(&wishes, &wish->link);
	wlr_keyboard_shortcuts_inhibitor_v1_activate(wish->inhibitor);
}

static void
handle_manager_destroy(struct wl_listener *listener, void *data)
{
	wl_list_remove(&new_inhibitor.link);
	wl_list_remove(&manager_destroy.link);
}

void
shortcuts_inhibit_init(void)
{
	wl_list_init(&wishes);
	struct wlr_keyboard_shortcuts_inhibit_manager_v1 *manager =
		wlr_keyboard_shortcuts_inhibit_v1_create(server.wl_display);
	new_inhibitor.notify = handle_new_inhibitor;
	wl_signal_add(&manager->events.new_inhibitor, &new_inhibitor);
	manager_destroy.notify = handle_manager_destroy;
	wl_signal_add(&manager->events.destroy, &manager_destroy);
}

bool
shortcuts_inhibited(void)
{
	struct wlr_surface *focused = server.seat.wlr_seat->keyboard_state.focused_surface;
	struct wish *wish;
	wl_list_for_each(wish, &wishes, link) {
		if (focused && wish->inhibitor->surface == focused) {
			return true;
		}
	}
	return false;
}
