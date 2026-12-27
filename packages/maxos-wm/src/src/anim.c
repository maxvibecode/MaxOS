// SPDX-License-Identifier: GPL-2.0-only
/*
 * Window animations. Each one draws the window into a picture, hides the real
 * window for a moment, and moves, scales and fades the picture instead. The
 * program behind the window never notices, so nothing has to redraw.
 */
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <drm_fourcc.h>
#include <math.h>
#include <stdlib.h>
#include <time.h>
#include <wlr/render/allocator.h>
#include <wlr/render/drm_format_set.h>
#include <wlr/render/pass.h>
#include <wlr/render/swapchain.h>
#include <wlr/render/wlr_renderer.h>
#include <wlr/types/wlr_buffer.h>
#include <wlr/types/wlr_compositor.h>
#include <wlr/types/wlr_output.h>
#include <wlr/types/wlr_output_layout.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/util/log.h>
#include <wlr/util/transform.h>
#include "common/macros.h"
#include "common/mem.h"
#include "common/scene-helpers.h"
#include "config/rcxml.h"
#include "glass.h"
#include "labwc.h"
#include "output.h"
#include "ssd.h"
#include "ssd-internal.h"
#include "theme.h"
#include "view.h"
#include "workspaces.h"

#if MAXWM_GLASS

/* One piece of a picture and where it was when the picture was taken */
struct piece {
	struct wlr_scene_node *node;
	int x, y, width, height;
	int radius;
	float sigma;
	struct clipped_region clip;
	float color[4];
	struct fx_corner_radii corners;
};

struct picture {
	struct wlr_scene_tree *tree;
	struct wl_array pieces; /* struct piece */
	struct wlr_box box; /* the frame, in layout coordinates */
	int parent_x, parent_y;
	struct wl_listener destroy;
};

enum anim_kind {
	ANIM_PICTURE,
	ANIM_WORKSPACE,
};

struct anim {
	struct wl_list link;
	enum anim_kind kind;
	int64_t start; /* 0 until first drawn */
	int64_t created;
	int duration;
	float (*ease)(float);

	struct picture *picture;
	struct view *view; /* hidden until the end, may be NULL */
	struct wlr_scene_tree *live; /* the same for a panel */
	struct wl_listener live_destroy;
	struct wlr_box from, to;
	float alpha_from, alpha_to;
	bool fade_glass; /* also fade shadow and blur */

	struct workspace *old_workspace, *new_workspace;
	int distance;
};

/* A panel that will slide in with the next frame */
struct pending_tree {
	struct wl_list link;
	struct wlr_scene_tree *tree;
	int width, height;
	enum glass_animation kind;
	struct wl_listener destroy;
};

static struct wl_list anims; /* struct anim.link, front is newest */
static struct wl_list pending_trees; /* struct pending_tree.link */
static bool ready;
static struct wl_event_source *watchdog;

static int64_t
now_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static float
ease_out(float t)
{
	float u = 1 - t;
	return 1 - u * u * u * u;
}

static float
ease_in(float t)
{
	return t * t;
}

static float
ease_in_out(float t)
{
	return t < 0.5f ? 4 * t * t * t : 1 - powf(-2 * t + 2, 3) / 2;
}

static bool
never_accepts_input(struct wlr_scene_buffer *buffer, double *sx, double *sy)
{
	return false;
}

static void
schedule_frames(void)
{
	struct output *output;
	wl_list_for_each(output, &server.outputs, link) {
		if (output_is_usable(output)) {
			wlr_output_schedule_frame(output->wlr_output);
		}
	}
}

/* --- Taking pictures -------------------------------------------------------- */

/* Textures made for one picture because the scene had not drawn them yet */
struct loose_texture {
	struct wlr_scene_buffer *owner;
	struct wlr_texture *texture;
};

static struct wl_array loose_textures; /* struct loose_texture */

static struct wlr_texture *
buffer_texture(struct wlr_scene_buffer *buffer)
{
	struct wlr_client_buffer *client =
		buffer->buffer ? wlr_client_buffer_get(buffer->buffer) : NULL;
	if (client || buffer->WLR_PRIVATE.texture || !buffer->buffer) {
		return client ? client->texture : buffer->WLR_PRIVATE.texture;
	}
	struct loose_texture *loose;
	wl_array_for_each(loose, &loose_textures) {
		if (loose->owner == buffer) {
			return loose->texture;
		}
	}
	struct wlr_texture *texture = wlr_texture_from_buffer(server.renderer, buffer->buffer);
	if (texture) {
		loose = wl_array_add(&loose_textures, sizeof(*loose));
		die_if_null(loose);
		*loose = (struct loose_texture){ .owner = buffer, .texture = texture };
	}
	return texture;
}

static void
drop_loose_textures(void)
{
	struct loose_texture *loose;
	wl_array_for_each(loose, &loose_textures) {
		wlr_texture_destroy(loose->texture);
	}
	loose_textures.size = 0;
}

/*
 * wlroots hides the tree of a surface before we hear that it closed. Show it
 * again while the last picture is taken, without telling the scene.
 */
struct revived {
	struct wlr_scene_node *nodes[8];
	int count;
};

static void
revive(struct wlr_scene_node *node, struct revived *list)
{
	if (!node->enabled && list->count < (int)ARRAY_SIZE(list->nodes)) {
		node->enabled = true;
		list->nodes[list->count++] = node;
	}
}

static void
revive_children(struct wlr_scene_tree *tree, struct revived *list)
{
	struct wlr_scene_node *node;
	wl_list_for_each(node, &tree->children, link) {
		if (node->type == WLR_SCENE_NODE_TREE) {
			revive(node, list);
		}
	}
}

static void
bury(struct revived *list)
{
	for (int i = 0; i < list->count; i++) {
		list->nodes[i]->enabled = false;
	}
}

static bool
is_outline(struct wlr_scene_rect *rect)
{
	return !wlr_box_empty(&rect->clipped_region.area);
}

/* Smallest box around everything that is_drawable() below NODE */
static void
measure(struct wlr_scene_node *node, int x, int y, struct wlr_box *bounds)
{
	if (!node->enabled) {
		return;
	}
	x += node->x;
	y += node->y;
	struct wlr_box box = { .x = x, .y = y };
	switch (node->type) {
	case WLR_SCENE_NODE_TREE: {
		struct wlr_scene_node *child;
		wl_list_for_each(child, &wlr_scene_tree_from_node(node)->children, link) {
			measure(child, x, y, bounds);
		}
		return;
	}
	case WLR_SCENE_NODE_BUFFER: {
		struct wlr_scene_buffer *buffer = wlr_scene_buffer_from_node(node);
		if (!buffer_texture(buffer)) {
			return;
		}
		box.width = buffer->dst_width ? buffer->dst_width : buffer->WLR_PRIVATE.buffer_width;
		box.height = buffer->dst_height ? buffer->dst_height : buffer->WLR_PRIVATE.buffer_height;
		break;
	}
	case WLR_SCENE_NODE_RECT: {
		struct wlr_scene_rect *rect = wlr_scene_rect_from_node(node);
		if (rect->color[3] == 0 || is_outline(rect)) {
			return;
		}
		box.width = rect->width;
		box.height = rect->height;
		break;
	}
	default:
		return;
	}
	if (wlr_box_empty(&box)) {
		return;
	}
	if (wlr_box_empty(bounds)) {
		*bounds = box;
		return;
	}
	int right = MAX(bounds->x + bounds->width, box.x + box.width);
	int bottom = MAX(bounds->y + bounds->height, box.y + box.height);
	bounds->x = MIN(bounds->x, box.x);
	bounds->y = MIN(bounds->y, box.y);
	bounds->width = right - bounds->x;
	bounds->height = bottom - bounds->y;
}

static void
draw(struct wlr_render_pass *pass, struct wlr_scene_node *node, double x, double y, float scale)
{
	if (!node->enabled) {
		return;
	}
	x += node->x;
	y += node->y;
	switch (node->type) {
	case WLR_SCENE_NODE_TREE: {
		struct wlr_scene_node *child;
		wl_list_for_each(child, &wlr_scene_tree_from_node(node)->children, link) {
			draw(pass, child, x, y, scale);
		}
		break;
	}
	case WLR_SCENE_NODE_BUFFER: {
		struct wlr_scene_buffer *buffer = wlr_scene_buffer_from_node(node);
		struct wlr_texture *texture = buffer_texture(buffer);
		if (!texture) {
			break;
		}
		int width = buffer->dst_width ? buffer->dst_width : buffer->WLR_PRIVATE.buffer_width;
		int height = buffer->dst_height ? buffer->dst_height : buffer->WLR_PRIVATE.buffer_height;
		struct wlr_box box = {
			.x = (int)round(x * scale),
			.y = (int)round(y * scale),
		};
		box.width = (int)round((x + width) * scale) - box.x;
		box.height = (int)round((y + height) * scale) - box.y;
		wlr_render_pass_add_texture(pass, &(struct wlr_render_texture_options){
			.texture = texture,
			.src_box = buffer->src_box,
			.dst_box = box,
			.alpha = &buffer->opacity,
			.transform = wlr_output_transform_invert(buffer->transform),
			.filter_mode = buffer->filter_mode,
		});
		break;
	}
	case WLR_SCENE_NODE_RECT: {
		struct wlr_scene_rect *rect = wlr_scene_rect_from_node(node);
		if (rect->color[3] == 0 || is_outline(rect)) {
			break;
		}
		wlr_render_pass_add_rect(pass, &(struct wlr_render_rect_options){
			.box = {
				.x = (int)round(x * scale),
				.y = (int)round(y * scale),
				.width = (int)round(rect->width * scale),
				.height = (int)round(rect->height * scale),
			},
			.color = { rect->color[0], rect->color[1], rect->color[2], rect->color[3] },
		});
		break;
	}
	default:
		break;
	}
}

static struct piece *
add_piece(struct picture *picture, struct wlr_scene_node *node, int x, int y, int width, int height)
{
	struct piece *piece = wl_array_add(&picture->pieces, sizeof(*piece));
	die_if_null(piece);
	*piece = (struct piece){
		.node = node, .x = x, .y = y, .width = width, .height = height,
	};
	return piece;
}

/* Copy shadow and blur (OUTLINES false) or the window outline (true) */
static void
copy_effects(struct picture *picture, struct wlr_scene_node *node, int x, int y, bool outlines)
{
	if (!node->enabled) {
		return;
	}
	x += node->x;
	y += node->y;
	if (node->type == WLR_SCENE_NODE_TREE) {
		struct wlr_scene_node *child;
		wl_list_for_each(child, &wlr_scene_tree_from_node(node)->children, link) {
			copy_effects(picture, child, x, y, outlines);
		}
	} else if (node->type == WLR_SCENE_NODE_SHADOW && !outlines) {
		struct wlr_scene_shadow *from = wlr_scene_shadow_from_node(node);
		struct wlr_scene_shadow *copy = wlr_scene_shadow_create(picture->tree,
			from->width, from->height, from->corner_radius, from->blur_sigma, from->color);
		die_if_null(copy);
		wlr_scene_shadow_set_clipped_region(copy, from->clipped_region);
		struct piece *piece = add_piece(picture, &copy->node, x, y, from->width, from->height);
		piece->radius = from->corner_radius;
		piece->sigma = from->blur_sigma;
		piece->clip = from->clipped_region;
		for (int i = 0; i < 4; i++) {
			piece->color[i] = from->color[i];
		}
	} else if (node->type == WLR_SCENE_NODE_BLUR && !outlines) {
		struct wlr_scene_blur *from = wlr_scene_blur_from_node(node);
		struct wlr_scene_blur *copy = wlr_scene_blur_create(picture->tree,
			from->width, from->height);
		die_if_null(copy);
		wlr_scene_blur_set_corner_radii(copy, from->corners);
		wlr_scene_blur_set_strength(copy, from->strength);
		wlr_scene_blur_set_should_only_blur_bottom_layer(copy, from->should_only_blur_bottom_layer);
		struct piece *piece = add_piece(picture, &copy->node, x, y, from->width, from->height);
		piece->corners = from->corners;
	} else if (node->type == WLR_SCENE_NODE_RECT && outlines) {
		struct wlr_scene_rect *from = wlr_scene_rect_from_node(node);
		if (from->color[3] == 0 || !is_outline(from)) {
			return;
		}
		struct wlr_scene_rect *copy = wlr_scene_rect_create(picture->tree,
			from->width, from->height, from->color);
		die_if_null(copy);
		copy->accepts_input = false;
		wlr_scene_rect_set_corner_radii(copy, from->corners);
		wlr_scene_rect_set_clipped_region(copy, from->clipped_region);
		struct piece *piece = add_piece(picture, &copy->node, x, y, from->width, from->height);
		piece->corners = from->corners;
		piece->clip = from->clipped_region;
		for (int i = 0; i < 4; i++) {
			piece->color[i] = from->color[i];
		}
	}
}

static void
handle_picture_tree_destroy(struct wl_listener *listener, void *data)
{
	struct picture *picture = wl_container_of(listener, picture, destroy);
	wl_list_remove(&picture->destroy.link);
	picture->tree = NULL;
}

static void
picture_destroy(struct picture *picture)
{
	if (!picture) {
		return;
	}
	if (picture->tree) {
		wlr_scene_node_destroy(&picture->tree->node);
	}
	wl_array_release(&picture->pieces);
	free(picture);
}

static float
output_scale_at(int x, int y)
{
	struct wlr_output *output = wlr_output_layout_output_at(server.output_layout, x, y);
	return output ? output->scale : 1;
}

/*
 * Draw everything below SOURCE into a new picture right above it. BOX is the
 * part people see as the window, in layout coordinates.
 */
static struct picture *
picture_take(struct wlr_scene_tree *source, struct wlr_box box, int radius)
{
	struct wlr_scene_tree *parent = source->node.parent;
	struct wlr_box bounds = {0};
	int source_x, source_y, parent_x, parent_y;
	bool was_enabled = source->node.enabled;
	source->node.enabled = true;
	wlr_scene_node_coords(&source->node, &source_x, &source_y);
	wlr_scene_node_coords(&parent->node, &parent_x, &parent_y);
	measure(&source->node, parent_x, parent_y, &bounds);
	source->node.enabled = was_enabled;

	struct output *output = output_from_wlr_output(wlr_output_layout_output_at(
		server.output_layout, box.x + box.width / 2, box.y + box.height / 2));
	if (wlr_box_empty(&bounds) || wlr_box_empty(&box) || !output_is_usable(output)
			|| !output->wlr_output->swapchain) {
		drop_loose_textures();
		return NULL;
	}
	float scale = output_scale_at(box.x + box.width / 2, box.y + box.height / 2);
	int width = (int)ceilf(bounds.width * scale), height = (int)ceilf(bounds.height * scale);
	if (width > 8192 || height > 8192) {
		drop_loose_textures();
		return NULL;
	}

	/* Same memory layout as the screen, but with transparency */
	struct wlr_drm_format format = output->wlr_output->swapchain->format;
	format.format = DRM_FORMAT_ARGB8888;
	struct wlr_buffer *buffer = wlr_allocator_create_buffer(
		server.allocator, width, height, &format);
	if (!buffer) {
		drop_loose_textures();
		return NULL;
	}
	struct wlr_render_pass *pass =
		wlr_renderer_begin_buffer_pass(server.renderer, buffer, NULL);
	if (!pass) {
		drop_loose_textures();
		wlr_buffer_drop(buffer);
		return NULL;
	}
	wlr_render_pass_add_rect(pass, &(struct wlr_render_rect_options){
		.box = { .width = width, .height = height },
		.color = { 0, 0, 0, 0 },
		.blend_mode = WLR_RENDER_BLEND_MODE_NONE,
	});
	source->node.enabled = true;
	draw(pass, &source->node, parent_x - bounds.x, parent_y - bounds.y, scale);
	source->node.enabled = was_enabled;
	bool drawn = wlr_render_pass_submit(pass);
	drop_loose_textures();
	if (!drawn) {
		wlr_buffer_drop(buffer);
		return NULL;
	}

	struct picture *picture = znew(*picture);
	wl_array_init(&picture->pieces);
	picture->box = box;
	picture->parent_x = parent_x;
	picture->parent_y = parent_y;
	picture->tree = lab_wlr_scene_tree_create(parent);
	picture->destroy.notify = handle_picture_tree_destroy;
	wl_signal_add(&picture->tree->node.events.destroy, &picture->destroy);
	wlr_scene_node_place_above(&picture->tree->node, &source->node);

	/* Pieces are positioned relative to the frame's top left corner */
	int dx = parent_x - box.x, dy = parent_y - box.y;
	source->node.enabled = true;
	copy_effects(picture, &source->node, dx, dy, /* outlines */ false);
	struct wlr_scene_buffer *content = wlr_scene_buffer_create(picture->tree, buffer);
	die_if_null(content);
	content->point_accepts_input = never_accepts_input;
	wlr_buffer_drop(buffer);
	struct piece *piece = add_piece(picture, &content->node, bounds.x - box.x,
		bounds.y - box.y, bounds.width, bounds.height);
	piece->corners = corner_radii_all(radius);
	copy_effects(picture, &source->node, dx, dy, /* outlines */ true);
	source->node.enabled = was_enabled;
	return picture;
}

static int
scaled(int value, float scale)
{
	return (int)lroundf(value * scale);
}

static void
picture_place(struct picture *picture, struct wlr_box box, float alpha, float glass_alpha)
{
	if (!picture->tree) {
		return;
	}
	float sx = (float)box.width / picture->box.width;
	float sy = (float)box.height / picture->box.height;
	float s = MIN(sx, sy);
	wlr_scene_node_set_position(&picture->tree->node,
		box.x - picture->parent_x, box.y - picture->parent_y);

	struct piece *piece;
	wl_array_for_each(piece, &picture->pieces) {
		int x = scaled(piece->x, sx), y = scaled(piece->y, sy);
		int width = MAX(scaled(piece->x + piece->width, sx) - x, 1);
		int height = MAX(scaled(piece->y + piece->height, sy) - y, 1);
		struct clipped_region clip = {
			.area = {
				scaled(piece->clip.area.x, sx), scaled(piece->clip.area.y, sy),
				scaled(piece->clip.area.width, sx), scaled(piece->clip.area.height, sy),
			},
			.corners = corner_radii_all(scaled(piece->clip.corners.top_left, s)),
		};
		wlr_scene_node_set_position(piece->node, x, y);
		switch (piece->node->type) {
		case WLR_SCENE_NODE_BUFFER: {
			struct wlr_scene_buffer *buffer = wlr_scene_buffer_from_node(piece->node);
			wlr_scene_buffer_set_dest_size(buffer, width, height);
			wlr_scene_buffer_set_opacity(buffer, alpha);
			wlr_scene_buffer_set_corner_radius(buffer, scaled(piece->corners.top_left, s));
			break;
		}
		case WLR_SCENE_NODE_SHADOW: {
			struct wlr_scene_shadow *shadow = wlr_scene_shadow_from_node(piece->node);
			float color[4] = { piece->color[0], piece->color[1], piece->color[2],
				piece->color[3] * glass_alpha };
			wlr_scene_shadow_set_size(shadow, width, height);
			wlr_scene_shadow_set_color(shadow, color);
			wlr_scene_shadow_set_blur_sigma(shadow, piece->sigma * s);
			wlr_scene_shadow_set_corner_radius(shadow, scaled(piece->radius, s));
			wlr_scene_shadow_set_clipped_region(shadow, clip);
			break;
		}
		case WLR_SCENE_NODE_BLUR: {
			struct wlr_scene_blur *blur = wlr_scene_blur_from_node(piece->node);
			wlr_scene_blur_set_size(blur, width, height);
			wlr_scene_blur_set_corner_radius(blur, scaled(piece->corners.top_left, s));
			wlr_scene_blur_set_alpha(blur, glass_alpha);
			break;
		}
		case WLR_SCENE_NODE_RECT: {
			struct wlr_scene_rect *rect = wlr_scene_rect_from_node(piece->node);
			float color[4];
			for (int i = 0; i < 4; i++) {
				color[i] = piece->color[i] * glass_alpha;
			}
			wlr_scene_rect_set_size(rect, width, height);
			wlr_scene_rect_set_color(rect, color);
			wlr_scene_rect_set_corner_radius(rect, scaled(piece->corners.top_left, s));
			wlr_scene_rect_set_clipped_region(rect, clip);
			break;
		}
		default:
			break;
		}
	}
}

/* --- Running animations ----------------------------------------------------- */

static void
show_children(struct wlr_scene_tree *tree, bool shown)
{
	struct wlr_scene_node *node;
	wl_list_for_each(node, &tree->children, link) {
		wlr_scene_node_set_enabled(node, shown);
	}
}

static void
show_view(struct view *view, bool shown)
{
	if (view->content_tree) {
		wlr_scene_node_set_enabled(&view->content_tree->node, shown && !view->shaded);
	}
	if (view->ssd) {
		wlr_scene_node_set_enabled(&view->ssd->tree->node, shown);
	}
}

static void
finish(struct anim *anim)
{
	wl_list_remove(&anim->link);
	if (anim->kind == ANIM_WORKSPACE) {
		wlr_scene_node_set_position(&anim->old_workspace->tree->node, 0, 0);
		wlr_scene_node_set_position(&anim->new_workspace->tree->node, 0, 0);
		if (anim->old_workspace != server.workspaces.current) {
			wlr_scene_node_set_enabled(&anim->old_workspace->tree->node, false);
		}
	}
	if (anim->view) {
		show_view(anim->view, true);
	}
	if (anim->live) {
		show_children(anim->live, true);
	}
	wl_list_remove(&anim->live_destroy.link);
	picture_destroy(anim->picture);
	free(anim);
	cursor_update_focus();
}

static void
handle_live_destroy(struct wl_listener *listener, void *data)
{
	struct anim *anim = wl_container_of(listener, anim, live_destroy);
	wl_list_remove(&anim->live_destroy.link);
	wl_list_init(&anim->live_destroy.link);
	anim->live = NULL;
}

static float
mix(float a, float b, float t)
{
	return a + (b - a) * t;
}

static void
apply(struct anim *anim, float progress)
{
	float t = anim->ease(progress);
	if (anim->kind == ANIM_WORKSPACE) {
		int moved = (int)lroundf(anim->distance * t);
		wlr_scene_node_set_position(&anim->old_workspace->tree->node, -moved, 0);
		wlr_scene_node_set_position(&anim->new_workspace->tree->node,
			anim->distance - moved, 0);
		return;
	}
	struct wlr_box box = {
		.x = (int)lroundf(mix(anim->from.x, anim->to.x, t)),
		.y = (int)lroundf(mix(anim->from.y, anim->to.y, t)),
		.width = MAX((int)lroundf(mix(anim->from.width, anim->to.width, t)), 1),
		.height = MAX((int)lroundf(mix(anim->from.height, anim->to.height, t)), 1),
	};
	float alpha = mix(anim->alpha_from, anim->alpha_to, t);
	picture_place(anim->picture, box, alpha, anim->fade_glass ? alpha : 1);
}

static void
send_frame_done(struct wlr_scene_buffer *buffer, int sx, int sy, void *data)
{
	struct wlr_scene_surface *surface = wlr_scene_surface_try_from_buffer(buffer);
	if (surface) {
		wlr_surface_send_frame_done(surface->surface, data);
	}
}

static void start_pending(void);

/* Called before each frame of any output */
void
anim_tick(struct output *output)
{
	if (!ready) {
		return;
	}
	start_pending();
	if (wl_list_empty(&anims)) {
		return;
	}
	int64_t now = now_ms();
	struct timespec when = { .tv_sec = now / 1000, .tv_nsec = (now % 1000) * 1000000 };
	struct anim *anim, *next;
	wl_list_for_each_safe(anim, next, &anims, link) {
		if (!anim->start) {
			anim->start = now;
		}
		float progress = (float)(now - anim->start) / anim->duration;
		if (progress >= 1) {
			finish(anim);
			continue;
		}
		apply(anim, progress);
		/* Let the hidden window go on drawing */
		struct wlr_scene_tree *hidden = anim->view ? anim->view->content_tree : anim->live;
		if (hidden) {
			bool was_enabled = hidden->node.enabled;
			struct revived revived = {0};
			hidden->node.enabled = true;
			revive_children(hidden, &revived);
			wlr_scene_node_for_each_buffer(&hidden->node, send_frame_done, &when);
			bury(&revived);
			hidden->node.enabled = was_enabled;
		}
	}
	if (!wl_list_empty(&anims)) {
		wlr_output_schedule_frame(output->wlr_output);
	}
}

/* If the screen is off no frames are drawn: don't leave windows hidden */
static int
handle_watchdog(void *data)
{
	int64_t now = now_ms();
	struct anim *anim, *next;
	bool left = false;
	wl_list_for_each_safe(anim, next, &anims, link) {
		if (now - anim->created > anim->duration + 800) {
			finish(anim);
		} else {
			left = true;
		}
	}
	struct view *view;
	wl_list_for_each(view, &server.views, link) {
		if (view->anim_before && now - view->anim_before_time > 500) {
			anim_view_forget(view);
		} else if (view->anim_before) {
			left = true;
		}
	}
	if (left) {
		wl_event_source_timer_update(watchdog, 500);
	}
	return 0;
}

static void
arm_watchdog(int ms)
{
	if (!watchdog) {
		watchdog = wl_event_loop_add_timer(server.wl_event_loop, handle_watchdog, NULL);
	}
	wl_event_source_timer_update(watchdog, ms);
}

static struct anim *
start(enum anim_kind kind, int duration, float (*ease)(float))
{
	struct anim *anim = znew(*anim);
	anim->kind = kind;
	anim->duration = MAX((int)(duration / rc.glass.speed), 1);
	anim->ease = ease;
	anim->created = now_ms();
	anim->live_destroy.notify = handle_live_destroy;
	wl_list_init(&anim->live_destroy.link);
	wl_list_insert(&anims, &anim->link);
	arm_watchdog(anim->duration + 1000);
	schedule_frames();
	return anim;
}

static bool
enabled(void)
{
	return ready && rc.glass.animations;
}

void
anim_init(void)
{
	wl_list_init(&anims);
	wl_list_init(&pending_trees);
	wl_array_init(&loose_textures);
	ready = true;
}

/* Settle everything at once, for example before the configuration changes */
void
anim_finish_all(void)
{
	if (!ready) {
		return;
	}
	struct anim *anim, *next;
	wl_list_for_each_safe(anim, next, &anims, link) {
		finish(anim);
	}
	struct view *view;
	wl_list_for_each(view, &server.views, link) {
		view->anim_pending = ANIM_PENDING_NONE;
		anim_view_forget(view);
	}
}

bool
anim_running(void)
{
	return ready && !wl_list_empty(&anims);
}

static void
finish_view(struct view *view)
{
	if (!ready) {
		return;
	}
	struct anim *anim, *next;
	wl_list_for_each_safe(anim, next, &anims, link) {
		if (anim->view == view) {
			finish(anim);
		}
	}
}

static struct wlr_box
view_frame(struct view *view)
{
	struct border margin = ssd_get_margin(view->ssd);
	return (struct wlr_box){
		.x = view->current.x - margin.left,
		.y = view->current.y - margin.top,
		.width = view->current.width + margin.left + margin.right,
		.height = view_effective_height(view, false) + margin.top + margin.bottom,
	};
}

static struct picture *
view_picture(struct view *view)
{
	int radius = view->ssd ? MAX(glass_view_radius(view) - rc.theme->border_width, 0) : 0;
	struct revived revived = {0};
	if (view->content_tree) {
		revive(&view->content_tree->node, &revived);
		revive_children(view->content_tree, &revived);
	}
	struct picture *picture = picture_take(view->scene_tree, view_frame(view), radius);
	bury(&revived);
	return picture;
}

static struct wlr_box
shrink(struct wlr_box box, float scale)
{
	int width = (int)lroundf(box.width * scale), height = (int)lroundf(box.height * scale);
	return (struct wlr_box){
		.x = box.x + (box.width - width) / 2,
		.y = box.y + (box.height - height) / 2,
		.width = MAX(width, 1),
		.height = MAX(height, 1),
	};
}

static bool
can_animate(struct view *view)
{
	return enabled() && view->mapped && !view->fullscreen
		&& view->workspace == server.workspaces.current
		&& view->current.width > 0 && view->current.height > 0;
}

static void
open_now(struct view *view)
{
	if (!can_animate(view) || view->minimized) {
		return;
	}
	finish_view(view);
	struct picture *picture = view_picture(view);
	if (!picture) {
		return;
	}
	struct anim *anim = start(ANIM_PICTURE, 210, ease_out);
	anim->picture = picture;
	anim->view = view;
	anim->from = shrink(picture->box, 0.92f);
	anim->to = picture->box;
	anim->alpha_from = 0;
	anim->alpha_to = 1;
	anim->fade_glass = true;
	show_view(view, false);
	apply(anim, 0);
}

/* The contents only arrive after the window has appeared, so wait for them */
void
anim_view_open(struct view *view)
{
	if (enabled()) {
		view->anim_pending = ANIM_PENDING_OPEN;
		schedule_frames();
	}
}

void
anim_view_close(struct view *view)
{
	bool was_pending = view->anim_pending == ANIM_PENDING_OPEN;
	view->anim_pending = ANIM_PENDING_NONE;
	anim_view_forget(view);
	finish_view(view);
	if (!enabled() || was_pending || view->minimized || view->fullscreen
			|| !view->scene_tree->node.enabled
			|| view->workspace != server.workspaces.current) {
		return;
	}
	struct picture *picture = view_picture(view);
	if (!picture) {
		return;
	}
	struct anim *anim = start(ANIM_PICTURE, 150, ease_in);
	anim->picture = picture;
	anim->from = picture->box;
	anim->to = shrink(picture->box, 0.94f);
	anim->alpha_from = 1;
	anim->alpha_to = 0;
	anim->fade_glass = true;
	apply(anim, 0);
}

static void
minimize_now(struct view *view, bool minimized)
{
	if (!can_animate(view)) {
		return;
	}
	finish_view(view);
	struct picture *picture = view_picture(view);
	if (!picture) {
		return;
	}

	/* Fly to the taskbar button, or to the bottom of the screen */
	struct wlr_box window = picture->box, target = view->taskbar_box;
	if (wlr_box_empty(&target)) {
		struct wlr_box screen;
		wlr_output_layout_get_box(server.output_layout,
			view->output ? view->output->wlr_output : NULL, &screen);
		target = (struct wlr_box){
			screen.x + screen.width / 2 - 20, screen.y + screen.height - 40, 40, 40
		};
	}
	float ratio = MIN((float)target.width / window.width, (float)target.height / window.height);
	ratio = MAX(ratio, 0.08f);
	int width = MAX((int)(window.width * ratio), 1), height = MAX((int)(window.height * ratio), 1);
	struct wlr_box small = {
		.x = target.x + (target.width - width) / 2,
		.y = target.y + (target.height - height) / 2,
		.width = width,
		.height = height,
	};

	struct anim *anim = start(ANIM_PICTURE, 240, minimized ? ease_in_out : ease_out);
	anim->picture = picture;
	anim->fade_glass = true;
	anim->from = minimized ? window : small;
	anim->to = minimized ? small : window;
	anim->alpha_from = minimized ? 1 : 0;
	anim->alpha_to = minimized ? 0 : 1;
	if (!minimized) {
		anim->view = view;
		show_view(view, false);
	}
	apply(anim, 0);
}

/* Call before the window disappears, or after it is visible again */
void
anim_view_minimize(struct view *view, bool minimized)
{
	if (!enabled()) {
		return;
	}
	if (minimized) {
		view->anim_pending = ANIM_PENDING_NONE;
		minimize_now(view, true);
	} else {
		view->anim_pending = ANIM_PENDING_RESTORE;
		schedule_frames();
	}
}

/* Remember what the window looks like before it is maximized or snapped */
void
anim_view_prepare_geometry(struct view *view)
{
	if (view->anim_before && now_ms() - view->anim_before_time < 50) {
		return;
	}
	anim_view_forget(view);
	if (!can_animate(view) || view->minimized || view->anim_pending
			|| server.input_mode == LAB_INPUT_STATE_RESIZE) {
		return;
	}
	finish_view(view);
	view->anim_before = view_picture(view);
	if (view->anim_before) {
		wlr_scene_node_set_enabled(&view->anim_before->tree->node, false);
		view->anim_before_time = now_ms();
		arm_watchdog(600);
	}
}

void
anim_view_forget(struct view *view)
{
	if (view->anim_before) {
		picture_destroy(view->anim_before);
		view->anim_before = NULL;
	}
}

/* The window moved or changed size: is it where it was sent? */
void
anim_view_geometry(struct view *view)
{
	struct picture *before = view->anim_before;
	if (!before) {
		return;
	}
	struct wlr_box frame = view_frame(view);
	if (now_ms() - view->anim_before_time > 500 || !before->tree) {
		anim_view_forget(view);
	} else if (frame.width == before->box.width && frame.height == before->box.height
			&& (view->current.width != view->pending.width
				|| view->current.height != view->pending.height)) {
		/* Moved already, but the program has yet to draw the new size */
	} else if (!wlr_box_equal(&frame, &before->box)) {
		view->anim_pending = ANIM_PENDING_MORPH;
		schedule_frames();
	}
}

/* The window has reached its new place: morph from the old picture to it */
static void
morph_now(struct view *view)
{
	struct picture *before = view->anim_before;
	view->anim_before = NULL;
	if (!before) {
		return;
	}
	struct picture *after = can_animate(view) && before->tree ? view_picture(view) : NULL;
	if (!after) {
		picture_destroy(before);
		return;
	}
	struct anim *grow = start(ANIM_PICTURE, 230, ease_out);
	grow->picture = after;
	grow->view = view;
	grow->from = before->box;
	grow->to = after->box;
	grow->alpha_from = grow->alpha_to = 1;

	struct anim *fade = start(ANIM_PICTURE, 230, ease_out);
	fade->picture = before;
	fade->from = before->box;
	fade->to = after->box;
	fade->alpha_from = 1;
	fade->alpha_to = 0;
	fade->fade_glass = true;
	wlr_scene_node_place_above(&before->tree->node, &after->tree->node);
	wlr_scene_node_set_enabled(&before->tree->node, true);

	show_view(view, false);
	apply(grow, 0);
	apply(fade, 0);
}

void
anim_view_destroyed(struct view *view)
{
	view->anim_pending = ANIM_PENDING_NONE;
	anim_view_forget(view);
	finish_view(view);
}

void
anim_workspace(struct workspace *from, struct workspace *to)
{
	if (!enabled() || from == to) {
		return;
	}
	struct anim *anim, *next;
	wl_list_for_each_safe(anim, next, &anims, link) {
		if (anim->kind == ANIM_WORKSPACE) {
			finish(anim);
		}
	}

	bool forward = false;
	struct workspace *workspace;
	wl_list_for_each(workspace, &server.workspaces.all, link) {
		if (workspace == from) {
			forward = true;
			break;
		} else if (workspace == to) {
			break;
		}
	}
	struct wlr_box screens;
	wlr_output_layout_get_box(server.output_layout, NULL, &screens);
	anim = start(ANIM_WORKSPACE, 300, ease_out);
	anim->old_workspace = from;
	anim->new_workspace = to;
	anim->distance = (screens.width + 60) * (forward ? 1 : -1);
	wlr_scene_node_set_enabled(&from->tree->node, true);
	apply(anim, 0);
}

static struct wlr_box
slide(struct wlr_box box, enum glass_animation kind)
{
	const int far = 28;
	switch (kind) {
	case GLASS_ANIM_SLIDE_UP:
		box.y += far;
		break;
	case GLASS_ANIM_SLIDE_DOWN:
		box.y -= far;
		break;
	case GLASS_ANIM_SLIDE_LEFT:
		box.x += far;
		break;
	case GLASS_ANIM_SLIDE_RIGHT:
		box.x -= far;
		break;
	case GLASS_ANIM_SCALE:
		return shrink(box, 0.96f);
	default:
		break;
	}
	return box;
}

static void
animate_tree(struct wlr_scene_tree *tree, int width, int height,
		enum glass_animation kind, bool show)
{
	if (!enabled() || kind == GLASS_ANIM_NONE || width <= 0 || height <= 0) {
		return;
	}
	struct anim *anim, *next;
	wl_list_for_each_safe(anim, next, &anims, link) {
		if (anim->live == tree) {
			finish(anim);
		}
	}
	int x, y;
	wlr_scene_node_coords(&tree->node, &x, &y);
	struct revived revived = {0};
	revive_children(tree, &revived);
	struct picture *picture = picture_take(tree, (struct wlr_box){ x, y, width, height }, 0);
	bury(&revived);
	if (!picture) {
		return;
	}
	anim = start(ANIM_PICTURE, show ? 200 : 130, show ? ease_out : ease_in);
	anim->picture = picture;
	anim->fade_glass = true;
	struct wlr_box away = slide(picture->box, kind);
	anim->from = show ? away : picture->box;
	anim->to = show ? picture->box : away;
	anim->alpha_from = show ? 0 : 1;
	anim->alpha_to = show ? 1 : 0;
	if (show) {
		anim->live = tree;
		wl_signal_add(&tree->node.events.destroy, &anim->live_destroy);
		show_children(tree, false);
	}
	apply(anim, 0);
}

static void
pending_tree_destroy(struct pending_tree *pending)
{
	wl_list_remove(&pending->destroy.link);
	wl_list_remove(&pending->link);
	free(pending);
}

static void
handle_pending_tree_destroy(struct wl_listener *listener, void *data)
{
	struct pending_tree *pending = wl_container_of(listener, pending, destroy);
	pending_tree_destroy(pending);
}

void
anim_tree_show(struct wlr_scene_tree *tree, int width, int height, enum glass_animation kind)
{
	if (!enabled() || kind == GLASS_ANIM_NONE) {
		return;
	}
	struct pending_tree *pending = znew(*pending);
	pending->tree = tree;
	pending->width = width;
	pending->height = height;
	pending->kind = kind;
	pending->destroy.notify = handle_pending_tree_destroy;
	wl_signal_add(&tree->node.events.destroy, &pending->destroy);
	wl_list_insert(&pending_trees, &pending->link);
	schedule_frames();
}

void
anim_tree_hide(struct wlr_scene_tree *tree, int width, int height, enum glass_animation kind)
{
	if (!ready) {
		return;
	}
	struct pending_tree *pending, *next;
	wl_list_for_each_safe(pending, next, &pending_trees, link) {
		if (pending->tree == tree) {
			pending_tree_destroy(pending);
			return;
		}
	}
	animate_tree(tree, width, height, kind, false);
}

static void
start_pending(void)
{
	struct view *view;
	wl_list_for_each(view, &server.views, link) {
		enum anim_pending pending = view->anim_pending;
		view->anim_pending = ANIM_PENDING_NONE;
		if (pending == ANIM_PENDING_OPEN) {
			open_now(view);
		} else if (pending == ANIM_PENDING_RESTORE) {
			minimize_now(view, false);
		} else if (pending == ANIM_PENDING_MORPH) {
			morph_now(view);
		}
	}
	struct pending_tree *pending, *next;
	wl_list_for_each_safe(pending, next, &pending_trees, link) {
		animate_tree(pending->tree, pending->width, pending->height, pending->kind, true);
		pending_tree_destroy(pending);
	}
}

#else /* !MAXWM_GLASS */

void anim_view_open(struct view *view) {}
void anim_view_close(struct view *view) {}
void anim_view_minimize(struct view *view, bool minimized) {}
void anim_view_prepare_geometry(struct view *view) {}
void anim_view_geometry(struct view *view) {}
void anim_view_forget(struct view *view) {}
void anim_view_destroyed(struct view *view) {}
void anim_workspace(struct workspace *from, struct workspace *to) {}
void anim_tree_show(struct wlr_scene_tree *tree, int w, int h, enum glass_animation kind) {}
void anim_tree_hide(struct wlr_scene_tree *tree, int w, int h, enum glass_animation kind) {}
void anim_finish_all(void) {}
void anim_init(void) {}

bool
anim_running(void)
{
	return false;
}

#endif /* MAXWM_GLASS */
