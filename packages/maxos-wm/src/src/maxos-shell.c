// SPDX-License-Identifier: GPL-2.0-only
/*
 * Server side of maxos-shell-v1: glass panels for the desktop shell and MaxOS
 * apps, shortcuts, snap layouts and the keyboard layout.
 */
#define _GNU_SOURCE
#include "maxos-shell.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wlr/types/wlr_compositor.h>
#include <wlr/types/wlr_foreign_toplevel_management_v1.h>
#include <wlr/interfaces/wlr_keyboard.h>
#include <wlr/types/wlr_keyboard_group.h>
#include <wlr/types/wlr_output_layout.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/types/wlr_xdg_shell.h>
#include <wlr/util/log.h>
#include "attention.h"
#include "buffer.h"
#include "common/macros.h"
#include "common/mem.h"
#include "config/rcxml.h"
#include "foreign-toplevel/foreign.h"
#include "input/keyboard.h"
#include "labwc.h"
#include "maxos-shell-v1-protocol.h"
#include "node.h"
#include "output.h"
#include "regions.h"
#include "ssd.h"
#include "ssd-internal.h"
#include "theme.h"
#include "view.h"
#include "workspaces.h"

#define FULL REGION_FINE /* the whole free area of an output */

struct glass_surface {
	struct wl_list link;
	struct wlr_surface *surface; /* NULL after it was destroyed */
	struct wl_array pending, current; /* int32_t */
	bool changed;
	enum glass_animation animation;
	struct glass_panels *panels;
	struct wlr_scene_tree *tree; /* what the panels were made for */
	struct wl_listener tree_destroy;
	struct wl_listener commit;
	struct wl_listener destroy;
};

static struct wl_global *global;
static struct wl_list shells; /* wl_resource */
static struct wl_list glass_surfaces; /* struct glass_surface.link */

/* Window the snap layouts are shown for */
static struct view *snap_view;
static struct ssd_button *snap_button;
static bool snap_menu_open;
static struct wl_event_source *snap_timer;

static uint32_t layout_index = UINT32_MAX;
static const struct xkb_keymap *layout_keymap;

/* --- Glass panels ----------------------------------------------------------- */

static void
drop_panels(struct glass_surface *glass)
{
	glass_panels_destroy(glass->panels);
	glass->panels = NULL;
	glass->tree = NULL;
	wl_list_remove(&glass->tree_destroy.link);
	wl_list_init(&glass->tree_destroy.link);
}

static void
handle_tree_destroy(struct wl_listener *listener, void *data)
{
	struct glass_surface *glass = wl_container_of(listener, glass, tree_destroy);
	drop_panels(glass);
}

static void
apply_panels(struct glass_surface *glass)
{
	struct wlr_scene_tree *tree = glass->surface->data;
	if (glass->tree && glass->tree != tree) {
		drop_panels(glass);
	}
	if (!tree || !glass->current.size) {
		drop_panels(glass);
		return;
	}
	if (!glass->panels) {
		glass->panels = glass_panels_create(tree);
		glass->tree = tree;
		wl_signal_add(&tree->node.events.destroy, &glass->tree_destroy);
	}

	/* The window's own shadow lies outside its geometry */
	struct wlr_xdg_surface *xdg = wlr_xdg_surface_try_from_wlr_surface(glass->surface);
	int dx = xdg ? -xdg->geometry.x : 0, dy = xdg ? -xdg->geometry.y : 0;
	int count = glass->current.size / sizeof(int32_t);
	int32_t *values = glass->current.data;
	if (!dx && !dy) {
		glass_panels_set(glass->panels, values, count);
		return;
	}
	int32_t *moved = znew_n(*moved, count);
	for (int i = 0; i < count; i++) {
		moved[i] = values[i] + (i % 7 == 0 ? dx : i % 7 == 1 ? dy : 0);
	}
	glass_panels_set(glass->panels, moved, count);
	free(moved);
}

static void
handle_glass_commit(struct wl_listener *listener, void *data)
{
	struct glass_surface *glass = wl_container_of(listener, glass, commit);
	if (!glass->surface->mapped) {
		drop_panels(glass);
		return;
	}
	bool fresh = !glass->panels && glass->current.size;
	if (!glass->changed && !fresh) {
		return;
	}
	if (glass->changed) {
		wl_array_release(&glass->current);
		glass->current = glass->pending;
		wl_array_init(&glass->pending);
		glass->changed = false;
	}
	apply_panels(glass);
}

static void
handle_glass_surface_destroy(struct wl_listener *listener, void *data)
{
	struct glass_surface *glass = wl_container_of(listener, glass, destroy);
	drop_panels(glass);
	wl_list_remove(&glass->commit.link);
	wl_list_remove(&glass->destroy.link);
	wl_list_init(&glass->commit.link);
	wl_list_init(&glass->destroy.link);
	glass->surface = NULL;
}

static void
handle_glass_resource_destroy(struct wl_resource *resource)
{
	struct glass_surface *glass = wl_resource_get_user_data(resource);
	drop_panels(glass);
	wl_list_remove(&glass->commit.link);
	wl_list_remove(&glass->destroy.link);
	wl_list_remove(&glass->link);
	wl_array_release(&glass->pending);
	wl_array_release(&glass->current);
	free(glass);
}

static void
handle_destroy(struct wl_client *client, struct wl_resource *resource)
{
	wl_resource_destroy(resource);
}

static void
handle_set_panels(struct wl_client *client, struct wl_resource *resource, struct wl_array *panels)
{
	struct glass_surface *glass = wl_resource_get_user_data(resource);
	size_t size = panels->size - panels->size % (7 * sizeof(int32_t));
	size = MIN(size, 64 * 7 * sizeof(int32_t));
	glass->pending.size = 0;
	if (size) {
		void *copy = wl_array_add(&glass->pending, size);
		if (!copy) {
			wl_resource_post_no_memory(resource);
			return;
		}
		memcpy(copy, panels->data, size);
	}
	glass->changed = true;
}

static void
handle_set_animation(struct wl_client *client, struct wl_resource *resource, uint32_t kind)
{
	struct glass_surface *glass = wl_resource_get_user_data(resource);
	glass->animation = kind <= GLASS_ANIM_SCALE ? kind : GLASS_ANIM_NONE;
}

static const struct maxos_glass_v1_interface glass_impl = {
	.destroy = handle_destroy,
	.set_panels = handle_set_panels,
	.set_animation = handle_set_animation,
};

static void
handle_get_glass(struct wl_client *client, struct wl_resource *manager,
		uint32_t id, struct wl_resource *surface_resource)
{
	struct wl_resource *resource = wl_resource_create(client,
		&maxos_glass_v1_interface, wl_resource_get_version(manager), id);
	if (!resource) {
		wl_client_post_no_memory(client);
		return;
	}
	struct glass_surface *glass = znew(*glass);
	glass->surface = wlr_surface_from_resource(surface_resource);
	wl_array_init(&glass->pending);
	wl_array_init(&glass->current);
	glass->tree_destroy.notify = handle_tree_destroy;
	wl_list_init(&glass->tree_destroy.link);
	glass->commit.notify = handle_glass_commit;
	wl_signal_add(&glass->surface->events.commit, &glass->commit);
	glass->destroy.notify = handle_glass_surface_destroy;
	wl_signal_add(&glass->surface->events.destroy, &glass->destroy);
	wl_list_insert(&glass_surfaces, &glass->link);
	wl_resource_set_implementation(resource, &glass_impl, glass, handle_glass_resource_destroy);
}

enum glass_animation
maxos_shell_surface_animation(struct wlr_surface *surface)
{
	struct glass_surface *glass;
	wl_list_for_each(glass, &glass_surfaces, link) {
		if (glass->surface == surface) {
			return glass->animation;
		}
	}
	return GLASS_ANIM_NONE;
}

/* --- Shortcuts and snap layouts --------------------------------------------- */

void
maxos_shell_pressed(struct wlr_surface *surface)
{
	struct wl_client *client = surface ? wl_resource_get_client(surface->resource) : NULL;
	struct wl_resource *resource;
	attention_pressed();
	wl_resource_for_each(resource, &shells) {
		if (wl_resource_get_client(resource) != client) {
			maxos_shell_v1_send_outside_pressed(resource);
		}
	}
}

void
maxos_shell_text(bool wanted)
{
	struct wl_resource *resource;
	wl_resource_for_each(resource, &shells) {
		if (wl_resource_get_version(resource) >= MAXOS_SHELL_V1_TEXT_WANTED_SINCE_VERSION) {
			maxos_shell_v1_send_text_wanted(resource, wanted);
		}
	}
}

bool
maxos_shell_action(const char *name)
{
	struct wl_resource *resource;
	wl_resource_for_each(resource, &shells) {
		maxos_shell_v1_send_action(resource, name);
	}
	return !wl_list_empty(&shells);
}

static int
handle_snap_timer(void *data)
{
	struct view *view = snap_view;
	if (!snap_button || !view || !output_is_usable(view->output)
			|| server.input_mode != LAB_INPUT_STATE_PASSTHROUGH) {
		return 0;
	}
	int x, y;
	wlr_scene_node_coords(snap_button->node, &x, &y);
	struct wlr_box screen;
	wlr_output_layout_get_box(server.output_layout, view->output->wlr_output, &screen);
	struct wl_resource *resource;
	wl_resource_for_each(resource, &shells) {
		maxos_shell_v1_send_snap_menu(resource, view->output->wlr_output->name,
			x - screen.x, y - screen.y,
			rc.theme->window_button_width, rc.theme->window_button_height);
	}
	snap_menu_open = true;
	return 0;
}

void
maxos_shell_button_hovered(struct ssd_button *button)
{
	if (button && button->type != LAB_NODE_BUTTON_MAXIMIZE) {
		button = NULL;
	}
	if (button == snap_button || wl_list_empty(&shells)) {
		return;
	}
	snap_button = button;
	if (button) {
		struct view *view = node_view_from_node(button->node);
		if (snap_menu_open && view == snap_view) {
			return;
		}
		snap_view = view;
		if (!snap_timer) {
			snap_timer = wl_event_loop_add_timer(server.wl_event_loop,
				handle_snap_timer, NULL);
		}
		wl_event_source_timer_update(snap_timer, 450);
		return;
	}
	if (snap_timer) {
		wl_event_source_timer_update(snap_timer, 0);
	}
	if (snap_menu_open) {
		snap_menu_open = false;
		struct wl_resource *resource;
		wl_resource_for_each(resource, &shells) {
			maxos_shell_v1_send_snap_menu_cancel(resource);
		}
	}
}

void
maxos_shell_view_destroyed(struct view *view)
{
	if (view == snap_view) {
		snap_view = NULL;
		snap_button = NULL;
	}
}

static void
snap(struct view *view, int32_t x, int32_t y, int32_t width, int32_t height, bool tell)
{
	if (!view || !view->mapped || !output_is_usable(view->output)
			|| x < 0 || y < 0 || width <= 0 || height <= 0
			|| x + width > FULL || y + height > FULL) {
		return;
	}
	if (view->fullscreen) {
		view_set_fullscreen(view, false);
	}
	if (width == FULL && height == FULL) {
		if (view_can_maximize(view)) {
			view_maximize(view, VIEW_AXIS_BOTH);
		}
		return;
	}
	const int half = FULL / 2;
	if (x % half == 0 && y % half == 0 && width % half == 0 && height % half == 0) {
		/* A half or a quarter, so that Win and an arrow key can go on from here */
		enum lab_edge edge = LAB_EDGE_NONE;
		if (width == half) {
			edge |= x ? LAB_EDGE_RIGHT : LAB_EDGE_LEFT;
		}
		if (height == half) {
			edge |= y ? LAB_EDGE_BOTTOM : LAB_EDGE_TOP;
		}
		view_snap_to_edge(view, edge, /*across_outputs*/ false, /*combine*/ false);
	} else {
		char name[64];
		snprintf(name, sizeof(name), REGION_FINE_PREFIX "%d,%d,%d,%d", x, y, width, height);
		struct region *region = regions_from_name(name, view->output);
		if (!region) {
			return;
		}
		view_snap_to_region(view, region);
	}
	if (tell) {
		maxos_shell_view_snapped(view);
	}
}

static void
handle_snap(struct wl_client *client, struct wl_resource *resource,
		int32_t x, int32_t y, int32_t width, int32_t height)
{
	struct view *view = snap_view;
	snap(view, x, y, width, height, /* tell */ true);
	if (view && view->mapped) {
		desktop_focus_view(view, /* raise */ true);
	}
}

static void
handle_snap_active(struct wl_client *client, struct wl_resource *resource,
		int32_t x, int32_t y, int32_t width, int32_t height)
{
	snap(server.active_view, x, y, width, height, /* tell */ false);
}

/* Where a snapped window belongs, in parts of FULL. False if it isn't snapped. */
static bool
snapped_place(struct view *view, struct wlr_box *place)
{
	const int half = FULL / 2;
	*place = (struct wlr_box){ 0, 0, FULL, FULL };
	if (view->tiled_region) {
		return sscanf(view->tiled_region->name, REGION_FINE_PREFIX "%d,%d,%d,%d",
			&place->x, &place->y, &place->width, &place->height) == 4;
	}
	if (view->tiled & (LAB_EDGE_LEFT | LAB_EDGE_RIGHT)) {
		place->x = view->tiled & LAB_EDGE_RIGHT ? half : 0;
		place->width = half;
	}
	if (view->tiled & (LAB_EDGE_TOP | LAB_EDGE_BOTTOM)) {
		place->y = view->tiled & LAB_EDGE_BOTTOM ? half : 0;
		place->height = half;
	}
	return view->tiled;
}

/* Whether a window that isn't snapped lies over this one */
static bool
is_covered(struct view *view)
{
	struct view *above;
	struct wlr_box place, both;
	for_each_view(above, &server.views, LAB_VIEW_CRITERIA_CURRENT_WORKSPACE) {
		if (above == view) {
			break;
		}
		if (above->mapped && !above->minimized && !snapped_place(above, &place)
				&& wlr_box_intersection(&both, &above->current, &view->current)) {
			return true;
		}
	}
	return false;
}

static void
send_beside(struct view *view)
{
	struct wlr_foreign_toplevel_handle_v1 *handle =
		foreign_toplevel_handle(view->foreign_toplevel);
	struct wl_resource *shell, *resource;
	if (!handle) {
		return;
	}
	wl_resource_for_each(shell, &shells) {
		if (wl_resource_get_version(shell) < MAXOS_SHELL_V1_WINDOW_BESIDE_SINCE_VERSION) {
			continue;
		}
		wl_resource_for_each(resource, &handle->resources) {
			if (wl_resource_get_client(resource) == wl_resource_get_client(shell)) {
				maxos_shell_v1_send_window_beside(shell, resource);
			}
		}
	}
}

/* Tell the shell which area next to a snapped window is still free */
void
maxos_shell_view_snapped(struct view *view)
{
	struct wlr_box place, rest = { 0 };
	if (wl_list_empty(&shells) || !view->output || !snapped_place(view, &place)) {
		return;
	}
	if (place.height == FULL && place.width < FULL) {
		if (place.x == 0 || place.x + place.width == FULL) {
			rest = (struct wlr_box){ place.x ? 0 : place.width, 0, FULL - place.width, FULL };
		}
	} else if (place.height < FULL) {
		if (place.y == 0 || place.y + place.height == FULL) {
			rest = (struct wlr_box){ place.x, place.y ? 0 : place.height, place.width, FULL - place.height };
		}
	}

	/* Windows that were snapped before and can still be seen belong to the same layout */
	struct view *other;
	for_each_view(other, &server.views, LAB_VIEW_CRITERIA_CURRENT_WORKSPACE) {
		struct wlr_box theirs, both;
		if (other == view || !other->mapped || other->minimized || other->output != view->output
				|| !snapped_place(other, &theirs)
				|| wlr_box_intersection(&both, &place, &theirs)
				|| is_covered(other)) {
			continue;
		}
		if (wlr_box_intersection(&both, &rest, &theirs)) {
			rest = (struct wlr_box){ 0 };
		}
		send_beside(other);
	}
	struct wl_resource *resource;
	wl_resource_for_each(resource, &shells) {
		maxos_shell_v1_send_snapped(resource, view->output->wlr_output->name,
			rest.x, rest.y, rest.width, rest.height);
	}
}

/* --- Virtual desktops ------------------------------------------------------- */

/* The taskbar shows a window's own icon when it doesn't know the program */
static void
send_icon(struct wl_resource *shell, struct view *view)
{
	struct wlr_foreign_toplevel_handle_v1 *handle =
		foreign_toplevel_handle(view->foreign_toplevel);
	struct lab_data_buffer **buffer, *best = NULL;
	wl_array_for_each(buffer, &view->icon.buffers) {
		/* the smallest one that is large enough, otherwise the largest */
		uint32_t size = (*buffer)->logical_width;
		uint32_t have = best ? best->logical_width : 0;
		if ((*buffer)->data && size == (*buffer)->logical_height
				&& size * 4 <= (*buffer)->stride && size <= 512
				&& (have < 48 ? size > have : size >= 48 && size < have)) {
			best = *buffer;
		}
	}
	if (!handle || !best) {
		return;
	}
	size_t length = best->stride * best->logical_height;
	int fd = memfd_create("maxos-icon", MFD_CLOEXEC);
	if (fd < 0) {
		return;
	}
	if (write(fd, best->data, length) == (ssize_t)length) {
		struct wl_resource *resource;
		wl_resource_for_each(resource, &handle->resources) {
			if (wl_resource_get_client(resource) == wl_resource_get_client(shell)) {
				maxos_shell_v1_send_window_icon(shell, resource, fd,
					best->logical_width, best->logical_height, best->stride);
			}
		}
	}
	close(fd);
}

void
maxos_shell_view_icon(struct view *view)
{
	struct wl_resource *resource;
	wl_resource_for_each(resource, &shells) {
		send_icon(resource, view);
	}
}

static void
send_workspace(struct wl_resource *shell, struct view *view)
{
	struct wlr_foreign_toplevel_handle_v1 *handle =
		foreign_toplevel_handle(view->foreign_toplevel);
	if (!handle) {
		return;
	}
	uint32_t index = 0;
	struct workspace *workspace;
	wl_list_for_each(workspace, &server.workspaces.all, link) {
		if (workspace == view->workspace) {
			break;
		}
		index++;
	}
	pid_t pid = view->impl->get_pid ? view->impl->get_pid(view) : 0;
	struct wl_resource *resource;
	wl_resource_for_each(resource, &handle->resources) {
		if (wl_resource_get_client(resource) == wl_resource_get_client(shell)) {
			maxos_shell_v1_send_window_workspace(shell, resource, index);
			if (pid > 0) {
				maxos_shell_v1_send_window_process(shell, resource, pid);
			}
		}
	}
}

void
maxos_shell_view_workspace(struct view *view)
{
	struct wl_resource *resource;
	wl_resource_for_each(resource, &shells) {
		send_workspace(resource, view);
		send_icon(resource, view);
	}
}

void
maxos_shell_view_attention(struct view *view, bool on)
{
	struct wlr_foreign_toplevel_handle_v1 *handle =
		foreign_toplevel_handle(view->foreign_toplevel);
	struct wl_resource *shell, *resource;
	if (!handle) {
		return;
	}
	wl_resource_for_each(shell, &shells) {
		if (wl_resource_get_version(shell) < MAXOS_SHELL_V1_WINDOW_ATTENTION_SINCE_VERSION) {
			continue;
		}
		wl_resource_for_each(resource, &handle->resources) {
			if (wl_resource_get_client(resource) == wl_resource_get_client(shell)) {
				maxos_shell_v1_send_window_attention(shell, resource, on);
			}
		}
	}
}

static void
handle_list_places(struct wl_client *client, struct wl_resource *resource)
{
	struct view *view;
	for_each_view(view, &server.views, LAB_VIEW_CRITERIA_CURRENT_WORKSPACE) {
		if (!view->mapped || view->minimized || !output_is_usable(view->output)) {
			continue;
		}
		struct border edge = ssd_get_margin(view->ssd);
		struct wlr_box at = {
			.x = view->current.x - edge.left,
			.y = view->current.y - edge.top,
			.width = view->current.width + edge.left + edge.right,
			.height = view_effective_height(view, false) + edge.top + edge.bottom,
		};
		double x = at.x, y = at.y;
		wlr_output_layout_output_coords(server.output_layout, view->output->wlr_output, &x, &y);
		maxos_shell_v1_send_window_place(resource, view->output->wlr_output->name, x, y, at.width, at.height);
	}
}

static void
handle_list_windows(struct wl_client *client, struct wl_resource *resource)
{
	struct view *view;
	wl_list_for_each(view, &server.views, link) {
		send_workspace(resource, view);
		send_icon(resource, view);
	}
}

static void
handle_move_window(struct wl_client *client, struct wl_resource *resource,
		struct wl_resource *window, uint32_t index)
{
	struct wlr_foreign_toplevel_handle_v1 *handle = wl_resource_get_user_data(window);
	struct workspace *workspace, *target = NULL;
	wl_list_for_each(workspace, &server.workspaces.all, link) {
		if (index-- == 0) {
			target = workspace;
			break;
		}
	}
	struct view *view;
	wl_list_for_each(view, &server.views, link) {
		if (handle && target && foreign_toplevel_handle(view->foreign_toplevel) == handle) {
			view_move_to_workspace(view, target);
			if (view == server.active_view && target != server.workspaces.current) {
				desktop_focus_topmost_view();
			}
			cursor_update_focus();
			return;
		}
	}
}

/* --- Keyboard layout -------------------------------------------------------- */

static void
send_layout(struct wl_resource *only)
{
	struct wlr_keyboard *keyboard = &server.seat.keyboard_group->keyboard;
	if (!keyboard->keymap) {
		return;
	}
	uint32_t index = keyboard->modifiers.group;
	const char *name = xkb_keymap_layout_get_name(keyboard->keymap, index);
	struct wl_resource *resource;
	wl_resource_for_each(resource, &shells) {
		if (!only || resource == only) {
			maxos_shell_v1_send_keyboard_layout(resource, index,
				xkb_keymap_num_layouts(keyboard->keymap), name ? name : "");
		}
	}
}

void
maxos_shell_keyboard_layout_changed(void)
{
	struct wlr_keyboard *keyboard = &server.seat.keyboard_group->keyboard;
	if (keyboard->modifiers.group != layout_index || keyboard->keymap != layout_keymap) {
		layout_index = keyboard->modifiers.group;
		layout_keymap = keyboard->keymap;
		send_layout(NULL);
	}
}

static void
handle_set_keyboard_layout(struct wl_client *client, struct wl_resource *resource, uint32_t index)
{
	struct wlr_keyboard *keyboard = &server.seat.keyboard_group->keyboard;
	if (keyboard->keymap && index < xkb_keymap_num_layouts(keyboard->keymap)) {
		/* Through the real keyboards: they tell the whole group at every Shift or Win key */
		keyboard_update_layout(&server.seat, index);
		maxos_shell_keyboard_layout_changed();
	}
}

static const struct maxos_shell_v1_interface shell_impl = {
	.destroy = handle_destroy,
	.snap = handle_snap,
	.snap_active = handle_snap_active,
	.set_keyboard_layout = handle_set_keyboard_layout,
	.list_windows = handle_list_windows,
	.move_window = handle_move_window,
	.list_places = handle_list_places,
};

static void
handle_shell_resource_destroy(struct wl_resource *resource)
{
	wl_list_remove(wl_resource_get_link(resource));
}

static void
handle_get_shell(struct wl_client *client, struct wl_resource *manager, uint32_t id)
{
	struct wl_resource *resource = wl_resource_create(client,
		&maxos_shell_v1_interface, wl_resource_get_version(manager), id);
	if (!resource) {
		wl_client_post_no_memory(client);
		return;
	}
	wl_resource_set_implementation(resource, &shell_impl, NULL, handle_shell_resource_destroy);
	wl_list_insert(&shells, wl_resource_get_link(resource));
	send_layout(resource);
}

static const struct maxos_shell_manager_v1_interface manager_impl = {
	.destroy = handle_destroy,
	.get_glass = handle_get_glass,
	.get_shell = handle_get_shell,
};

static void
handle_bind(struct wl_client *client, void *data, uint32_t version, uint32_t id)
{
	struct wl_resource *resource = wl_resource_create(client,
		&maxos_shell_manager_v1_interface, version, id);
	if (!resource) {
		wl_client_post_no_memory(client);
		return;
	}
	wl_resource_set_implementation(resource, &manager_impl, NULL, NULL);
}

void
maxos_shell_init(void)
{
	wl_list_init(&shells);
	wl_list_init(&glass_surfaces);
	global = wl_global_create(server.wl_display, &maxos_shell_manager_v1_interface,
		2, NULL, handle_bind);
	die_if_null(global);
}
