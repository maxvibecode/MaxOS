// SPDX-License-Identifier: GPL-2.0-only
/*
 * MaxOS glass: configuration, rounded window contents and glass panels.
 * Window frames are drawn in ssd/ssd-glass.c, animations in anim.c.
 */
#define _POSIX_C_SOURCE 200809L
#include "glass.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <wlr/types/wlr_output_layout.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/util/log.h>
#include "common/lab-scene-rect.h"
#include "common/graphic-helpers.h"
#include "common/macros.h"
#include "common/mem.h"
#include "common/parse-bool.h"
#include "common/scene-helpers.h"
#include "config/rcxml.h"
#include "labwc.h"
#include "output.h"
#include "ssd.h"
#include "theme.h"
#include "view.h"
#include "workspaces.h"

void
glass_config_init(struct glass_config *config)
{
	*config = (struct glass_config){
		.blur = GLASS_BLUR_FULL,
		.passes = 3,
		.radius = 5,
		.noise = 0.02f,
		.brightness = 0.9f,
		.contrast = 0.95f,
		.saturation = 1.2f,
		.shadow_size = 40,
		.shadow_offset = 12,
		.shadow_opacity = { 0.28f, 0.5f },
		.outline = { { .07f, .07f, .07f, .07f }, { .13f, .13f, .13f, .13f } },
		.animations = true,
		.speed = 1.0f,
		.swipe = true,
	};
}

/* #RRGGBBAA to premultiplied color */
static void
parse_color(const char *value, float color[4])
{
	unsigned int rgba;
	if (value[0] != '#' || strlen(value) != 9 || sscanf(value + 1, "%8x", &rgba) != 1) {
		wlr_log(WLR_ERROR, "Not a #RRGGBBAA color: %s", value);
		return;
	}
	color[3] = (rgba & 0xff) / 255.0f;
	color[0] = (rgba >> 24) / 255.0f * color[3];
	color[1] = (rgba >> 16 & 0xff) / 255.0f * color[3];
	color[2] = (rgba >> 8 & 0xff) / 255.0f * color[3];
}

static float
number(const char *value, float low, float high)
{
	float n = strtof(value, NULL);
	return n < low ? low : n > high ? high : n;
}

bool
glass_config_entry(struct glass_config *c, const char *name, const char *value)
{
	if (!strcasecmp(name, "blur")) {
		c->blur = !strcasecmp(value, "full") ? GLASS_BLUR_FULL
			: !strcasecmp(value, "wallpaper") ? GLASS_BLUR_WALLPAPER
			: GLASS_BLUR_OFF;
	} else if (!strcasecmp(name, "passes")) {
		c->passes = (int)number(value, 1, 6);
	} else if (!strcasecmp(name, "radius")) {
		c->radius = number(value, 1, 20);
	} else if (!strcasecmp(name, "noise")) {
		c->noise = number(value, 0, 0.2f);
	} else if (!strcasecmp(name, "brightness")) {
		c->brightness = number(value, 0.2f, 2);
	} else if (!strcasecmp(name, "contrast")) {
		c->contrast = number(value, 0.2f, 2);
	} else if (!strcasecmp(name, "saturation")) {
		c->saturation = number(value, 0, 3);
	} else if (!strcasecmp(name, "shadowSize")) {
		c->shadow_size = (int)number(value, 0, 100);
	} else if (!strcasecmp(name, "shadowOffset")) {
		c->shadow_offset = (int)number(value, -50, 50);
	} else if (!strcasecmp(name, "shadowOpacity")) {
		c->shadow_opacity[1] = number(value, 0, 1);
	} else if (!strcasecmp(name, "inactiveShadowOpacity")) {
		c->shadow_opacity[0] = number(value, 0, 1);
	} else if (!strcasecmp(name, "outline")) {
		parse_color(value, c->outline[1]);
	} else if (!strcasecmp(name, "inactiveOutline")) {
		parse_color(value, c->outline[0]);
	} else if (!strcasecmp(name, "animations")) {
		set_bool(value, &c->animations);
	} else if (!strcasecmp(name, "animationSpeed")) {
		c->speed = number(value, 0.1f, 10);
	} else if (!strcasecmp(name, "swipe")) {
		set_bool(value, &c->swipe);
	} else if (!strcasecmp(name, "bar")) { /* "bottom 60 8" */
		c->bar_edge = value[0];
		if (sscanf(value, "%*s %d %d", &c->bar_room, &c->bar_air) != 2) {
			c->bar_air = 0;
		}
	} else {
		return false;
	}
	return true;
}

struct wlr_box
glass_maximized_area(struct output *output)
{
	const struct glass_config *c = &rc.glass;
	struct wlr_box all, box = output_usable_area_in_layout_coords(output);
	wlr_output_layout_get_box(server.output_layout, output->wlr_output, &all);
	int left = box.x - all.x, top = box.y - all.y;
	int right = all.width - box.width - left, bottom = all.height - box.height - top;

	/* Not when something else is at this edge, such as the on-screen keyboard */
	if (c->bar_edge == 'b' && bottom == c->bar_room) {
		box.height += c->bar_air;
	} else if (c->bar_edge == 't' && top == c->bar_room) {
		box.y -= c->bar_air;
		box.height += c->bar_air;
	} else if (c->bar_edge == 'l' && left == c->bar_room) {
		box.x -= c->bar_air;
		box.width += c->bar_air;
	} else if (c->bar_edge == 'r' && right == c->bar_room) {
		box.width += c->bar_air;
	}
	return box;
}

int
glass_view_radius(struct view *view)
{
	if (view->fullscreen || view->maximized == VIEW_AXIS_BOTH) {
		return 0;
	}
	if (view_is_tiled_and_notify_tiled(view) && rc.gap <= 0) {
		return 0;
	}
	return MAX(rc.corner_radius, 0);
}

#if MAXWM_GLASS

/*
 * With the blur "wallpaper" every display has one blurred copy of its wallpaper,
 * shared by all panels and windows. A live blur doesn't need it.
 */
static void
update_backdrop(struct output *output)
{
	if (rc.glass.blur != GLASS_BLUR_WALLPAPER || !output_is_usable(output)) {
		glass_output_destroyed(output);
		return;
	}
	if (!output->backdrop) {
		output->backdrop = wlr_scene_optimized_blur_create(&server.scene->tree, 0, 0);
		die_if_null(output->backdrop);
		/* Below the icons on the desktop and everything else */
		wlr_scene_node_place_above(&output->backdrop->node, &output->layer_tree[0]->node);
	}
	struct wlr_box box;
	wlr_output_layout_get_box(server.output_layout, output->wlr_output, &box);
	wlr_scene_node_set_position(&output->backdrop->node, box.x, box.y);
	wlr_scene_optimized_blur_set_size(output->backdrop, box.width, box.height);
}

void
glass_output_destroyed(struct output *output)
{
	if (output->backdrop) {
		wlr_scene_node_destroy(&output->backdrop->node);
		output->backdrop = NULL;
	}
}

void
glass_wallpaper_changed(struct output *output)
{
	if (output->backdrop) {
		wlr_scene_optimized_blur_mark_dirty(output->backdrop);
	}
}

void
glass_reconfigure(void)
{
	struct glass_config *c = &rc.glass;
	bool enabled = c->blur != GLASS_BLUR_OFF;
	wlr_scene_set_blur_data(server.scene, enabled ? c->passes : 0, c->radius,
		c->noise, c->brightness, c->contrast, c->saturation);
	struct output *output;
	wl_list_for_each(output, &server.outputs, link) {
		update_backdrop(output);
	}
}

void
glass_init(void)
{
	anim_init();
	glass_reconfigure();
}

void
glass_output_changed(struct output *output)
{
	update_backdrop(output);
	glass_wallpaper_changed(output); /* the size in pixels can differ all the same */
}

struct round_context {
	int width, height;
	struct fx_corner_radii corners;
};

static bool
near(double a, double b)
{
	return a - b < 1.5 && b - a < 1.5;
}

/*
 * Round only the corners of a client's buffers that lie in the corners of the
 * window, so video overlays and embedded browser views keep their shape.
 */
static void
round_buffer(struct wlr_scene_buffer *buffer, int sx, int sy, void *data)
{
	struct round_context *ctx = data;
	double right = sx + (buffer->dst_width ? buffer->dst_width : buffer->WLR_PRIVATE.buffer_width);
	double bottom = sy + (buffer->dst_height ? buffer->dst_height : buffer->WLR_PRIVATE.buffer_height);
	bool at_left = near(sx, 0), at_top = near(sy, 0);
	bool at_right = near(right, ctx->width), at_bottom = near(bottom, ctx->height);

	struct fx_corner_radii radii = corner_radii_new(
		at_left && at_top ? ctx->corners.top_left : 0,
		at_right && at_top ? ctx->corners.top_right : 0,
		at_right && at_bottom ? ctx->corners.bottom_right : 0,
		at_left && at_bottom ? ctx->corners.bottom_left : 0);
	if (!fx_corner_radii_eq(radii, buffer->corners)) {
		wlr_scene_buffer_set_corner_radii(buffer, radii);
	}
}

static void
round_view(struct view *view)
{
	if (!view->content_tree || !view->ssd || view->shaded) {
		return;
	}
	int inner = MAX(glass_view_radius(view) - rc.theme->border_width, 0);
	struct round_context ctx = {
		.width = view->current.width,
		.height = view->current.height,
		.corners = view_titlebar_visible(view)
			? corner_radii_bottom(inner) : corner_radii_all(inner),
	};
	wlr_scene_node_for_each_buffer(&view->content_tree->node, round_buffer, &ctx);
}

void
glass_frame(struct output *output)
{
	anim_tick(output);

	struct view *view;
	for_each_view(view, &server.views, LAB_VIEW_CRITERIA_CURRENT_WORKSPACE) {
		if (view->mapped && !view->minimized && view_on_output(view, output)) {
			round_view(view);
		}
	}
}

/* --- Glass panels, requested by the desktop shell and MaxOS apps ----------- */

struct glass_panels {
	struct wlr_scene_tree *tree;
	struct wl_listener destroy;
};

static void
handle_tree_destroy(struct wl_listener *listener, void *data)
{
	struct glass_panels *panels = wl_container_of(listener, panels, destroy);
	wl_list_remove(&panels->destroy.link);
	wl_list_init(&panels->destroy.link);
	panels->tree = NULL;
}

struct glass_panels *
glass_panels_create(struct wlr_scene_tree *parent)
{
	struct glass_panels *panels = znew(*panels);
	panels->tree = lab_wlr_scene_tree_create(parent);
	wlr_scene_node_lower_to_bottom(&panels->tree->node);
	panels->destroy.notify = handle_tree_destroy;
	wl_signal_add(&panels->tree->node.events.destroy, &panels->destroy);
	return panels;
}

void
glass_panels_destroy(struct glass_panels *panels)
{
	if (!panels) {
		return;
	}
	if (panels->tree) {
		wlr_scene_node_destroy(&panels->tree->node);
	}
	free(panels);
}

void
glass_panels_set(struct glass_panels *panels, const int32_t *values, int count)
{
	if (!panels->tree) {
		return;
	}
	struct wlr_scene_node *node, *next;
	wl_list_for_each_safe(node, next, &panels->tree->children, link) {
		wlr_scene_node_destroy(node);
	}

	for (int i = 0; i + 7 <= count; i += 7) {
		const int32_t *v = &values[i];
		int x = v[0], y = v[1], w = v[2], h = v[3], radius = v[4];
		int shadow = v[5], strength = v[6];
		if (w <= 0 || h <= 0 || w > 32768 || h > 32768) {
			continue;
		}
		radius = MAX(0, MIN(radius, MIN(w, h) / 2));

		if (shadow > 0 && rc.glass.shadow_opacity[1] > 0) {
			shadow = MIN(shadow, 100);
			int drop = shadow / 4;
			float color[4] = { 0, 0, 0, rc.glass.shadow_opacity[1] * 0.8f };
			struct wlr_scene_shadow *soft = wlr_scene_shadow_create(panels->tree,
				w + 2 * shadow, h + 2 * shadow, radius, shadow, color);
			die_if_null(soft);
			wlr_scene_node_set_position(&soft->node, x - shadow, y - shadow + drop);
			wlr_scene_shadow_set_clipped_region(soft, (struct clipped_region){
				.area = { shadow, shadow - drop, w, h },
				.corners = corner_radii_all(radius),
			});
		}
		if (strength > 0 && rc.glass.blur != GLASS_BLUR_OFF) {
			struct wlr_scene_blur *blur = wlr_scene_blur_create(panels->tree, w, h);
			die_if_null(blur);
			wlr_scene_node_set_position(&blur->node, x, y);
			wlr_scene_blur_set_corner_radii(blur, corner_radii_all(radius));
			wlr_scene_blur_set_strength(blur, MIN(strength, 100) / 100.0f);
			wlr_scene_blur_set_should_only_blur_bottom_layer(blur,
				rc.glass.blur == GLASS_BLUR_WALLPAPER);
		}
	}
}

struct wlr_scene_tree *
glass_sheet_create(struct wlr_scene_tree *parent, int width, int height, int radius,
		const float *fill, const float *border, int border_width, bool panel)
{
	struct wlr_scene_tree *tree = lab_wlr_scene_tree_create(parent);
	if (panel) {
		struct glass_panels *panels = glass_panels_create(tree);
		int32_t values[] = { 0, 0, width, height, radius, rc.glass.shadow_size, 100 };
		glass_panels_set(panels, values, ARRAY_SIZE(values));
		/* The panels live as long as the tree, only the handle goes */
		wl_list_remove(&panels->destroy.link);
		free(panels);
	}
	struct wlr_scene_rect *sheet = lab_wlr_scene_rect_create(tree, width, height, fill);
	wlr_scene_rect_set_corner_radius(sheet, radius);
	if (border_width > 0) {
		struct wlr_scene_rect *ring = lab_wlr_scene_rect_create(tree, width, height, border);
		wlr_scene_rect_set_corner_radius(ring, radius);
		wlr_scene_rect_set_clipped_region(ring, (struct clipped_region){
			.area = { border_width, border_width,
				MAX(width - 2 * border_width, 0), MAX(height - 2 * border_width, 0) },
			.corners = corner_radii_all(MAX(radius - border_width, 0)),
		});
	}
	return tree;
}

void
glass_round_buffer(struct wlr_scene_buffer *buffer, int radius)
{
	wlr_scene_buffer_set_corner_radii(buffer, corner_radii_all(radius));
}

#else /* !MAXWM_GLASS */

struct wlr_scene_tree *
glass_sheet_create(struct wlr_scene_tree *parent, int width, int height, int radius,
		const float *fill, const float *border, int border_width, bool panel)
{
	struct lab_scene_rect_options options = {
		.border_colors = (float *[1]) { (float *)border },
		.nr_borders = 1,
		.border_width = border_width,
		.bg_color = (float *)fill,
		.width = width,
		.height = height,
	};
	return lab_scene_rect_create(parent, &options)->tree;
}

void glass_round_buffer(struct wlr_scene_buffer *buffer, int radius) {}

struct glass_panels {
	char unused;
};

void glass_init(void) {}
void glass_reconfigure(void) {}
void glass_frame(struct output *output) {}
void glass_output_changed(struct output *output) {}
void glass_output_destroyed(struct output *output) {}
void glass_wallpaper_changed(struct output *output) {}

struct glass_panels *
glass_panels_create(struct wlr_scene_tree *parent)
{
	return znew(struct glass_panels);
}

void
glass_panels_set(struct glass_panels *panels, const int32_t *values, int count)
{
}

void
glass_panels_destroy(struct glass_panels *panels)
{
	free(panels);
}

#endif /* MAXWM_GLASS */
