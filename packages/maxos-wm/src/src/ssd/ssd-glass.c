// SPDX-License-Identifier: GPL-2.0-only
/*
 * Glass window frames: one blurred panel behind the whole window, a hairline
 * outline and a soft shadow. Replaces ssd-border.c and ssd-shadow.c.
 */
#include <assert.h>
#include <wlr/types/wlr_scene.h>
#include "common/macros.h"
#include "common/mem.h"
#include "common/scene-helpers.h"
#include "config/rcxml.h"
#include "glass.h"
#include "ssd.h"
#include "ssd-internal.h"
#include "theme.h"
#include "view.h"

static bool
is_hidden(struct view *view)
{
	return view->fullscreen || view->current.width <= 0 || view->current.height <= 0;
}

/* Position and size of the whole frame relative to the window's contents */
static struct wlr_box
frame_box(struct ssd *ssd)
{
	struct view *view = ssd->view;
	int border = view->maximized == VIEW_AXIS_BOTH ? 0 : rc.theme->border_width;
	return (struct wlr_box){
		.x = -border,
		.y = -ssd->titlebar.height - border,
		.width = view->current.width + 2 * border,
		.height = view_effective_height(view, /* use_pending */ false)
			+ ssd->titlebar.height + 2 * border,
	};
}

void
ssd_border_create(struct ssd *ssd)
{
	assert(!ssd->border.tree);
	ssd->border.tree = lab_wlr_scene_tree_create(ssd->tree);

	enum ssd_active_state active;
	FOR_EACH_ACTIVE_STATE(active) {
		struct ssd_border_subtree *subtree = &ssd->border.subtrees[active];
		subtree->tree = lab_wlr_scene_tree_create(ssd->border.tree);
		wlr_scene_node_set_enabled(&subtree->tree->node, active);
		subtree->top = lab_wlr_scene_rect_create(subtree->tree, 0, 0,
			rc.glass.outline[active]);
	}
	ssd_border_update(ssd);
}

void
ssd_border_update(struct ssd *ssd)
{
	struct view *view = ssd->view;
	bool visible = !is_hidden(view) && view->maximized != VIEW_AXIS_BOTH;
	if (ssd->border.tree->node.enabled != visible) {
		wlr_scene_node_set_enabled(&ssd->border.tree->node, visible);
		ssd->margin = ssd_thickness(view);
	}
	if (!visible) {
		return;
	}

	struct wlr_box box = frame_box(ssd);
	int border = rc.theme->border_width;
	int radius = glass_view_radius(view);
	wlr_scene_node_set_position(&ssd->border.tree->node, box.x, box.y);

	enum ssd_active_state active;
	FOR_EACH_ACTIVE_STATE(active) {
		struct wlr_scene_rect *ring = ssd->border.subtrees[active].top;
		wlr_scene_rect_set_size(ring, box.width, box.height);
		wlr_scene_rect_set_corner_radius(ring, radius);
		wlr_scene_rect_set_clipped_region(ring, (struct clipped_region){
			.area = {
				border, border,
				MAX(box.width - 2 * border, 0),
				MAX(box.height - 2 * border, 0),
			},
			.corners = corner_radii_all(MAX(radius - border, 0)),
		});
	}
}

void
ssd_border_destroy(struct ssd *ssd)
{
	assert(ssd->border.tree);
	wlr_scene_node_destroy(&ssd->border.tree->node);
	ssd->border = (struct ssd_border_scene){0};
}

void
ssd_shadow_create(struct ssd *ssd)
{
	assert(!ssd->shadow.tree);
	ssd->shadow.tree = lab_wlr_scene_tree_create(ssd->tree);
	int size = rc.glass.shadow_size;

	enum ssd_active_state active;
	FOR_EACH_ACTIVE_STATE(active) {
		struct ssd_shadow_subtree *subtree = &ssd->shadow.subtrees[active];
		subtree->tree = lab_wlr_scene_tree_create(ssd->shadow.tree);
		wlr_scene_node_set_enabled(&subtree->tree->node, active);
		if (rc.shadows_enabled && size > 0 && rc.glass.shadow_opacity[active] > 0) {
			float color[4] = { 0, 0, 0, rc.glass.shadow_opacity[active] };
			subtree->soft = wlr_scene_shadow_create(subtree->tree, 0, 0,
				rc.corner_radius, size, color);
			die_if_null(subtree->soft);
		}
	}

	if (rc.glass.blur != GLASS_BLUR_OFF) {
		ssd->shadow.blur = wlr_scene_blur_create(ssd->shadow.tree, 0, 0);
		die_if_null(ssd->shadow.blur);
		wlr_scene_blur_set_should_only_blur_bottom_layer(ssd->shadow.blur,
			rc.glass.blur == GLASS_BLUR_WALLPAPER);
	}
	ssd_shadow_update(ssd);
}

void
ssd_shadow_update(struct ssd *ssd)
{
	struct view *view = ssd->view;
	bool visible = !is_hidden(view);
	wlr_scene_node_set_enabled(&ssd->shadow.tree->node, visible);
	if (!visible) {
		return;
	}

	struct wlr_box box = frame_box(ssd);
	int radius = glass_view_radius(view);
	int size = rc.glass.shadow_size, offset = rc.glass.shadow_offset;
	bool cast = view->maximized != VIEW_AXIS_BOTH
		&& (rc.shadows_on_tiled || !view_is_tiled_and_notify_tiled(view));
	wlr_scene_node_set_position(&ssd->shadow.tree->node, box.x, box.y);

	enum ssd_active_state active;
	FOR_EACH_ACTIVE_STATE(active) {
		struct wlr_scene_shadow *soft = ssd->shadow.subtrees[active].soft;
		if (!soft) {
			continue;
		}
		wlr_scene_node_set_enabled(&soft->node, cast);
		wlr_scene_node_set_position(&soft->node, -size, -size + offset);
		wlr_scene_shadow_set_size(soft, box.width + 2 * size, box.height + 2 * size);
		wlr_scene_shadow_set_corner_radius(soft, radius);
		/* The shadow must not darken the glass it lies behind */
		wlr_scene_shadow_set_clipped_region(soft, (struct clipped_region){
			.area = { size, size - offset, box.width, box.height },
			.corners = corner_radii_all(radius),
		});
	}
	if (ssd->shadow.blur) {
		wlr_scene_blur_set_size(ssd->shadow.blur, box.width, box.height);
		wlr_scene_blur_set_corner_radii(ssd->shadow.blur, corner_radii_all(radius));
	}
}

void
ssd_shadow_destroy(struct ssd *ssd)
{
	assert(ssd->shadow.tree);
	wlr_scene_node_destroy(&ssd->shadow.tree->node);
	ssd->shadow = (struct ssd_shadow_scene){0};
}
