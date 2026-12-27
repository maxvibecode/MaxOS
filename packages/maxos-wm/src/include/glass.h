/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_GLASS_H
#define LABWC_GLASS_H

/*
 * MaxOS glass: blurred backgrounds, rounded corners, soft shadows and window
 * animations. The lite build (MAXWM_GLASS == 0) has none of it, and the
 * functions below do nothing.
 */

#include "config.h"
#include <stdbool.h>
#include <stdint.h>
#include <wlr/util/box.h>

struct output;
struct ssd;
struct view;
struct workspace;
struct wlr_scene_buffer;
struct wlr_scene_tree;
struct wlr_surface;

enum glass_blur {
	GLASS_BLUR_OFF = 0,
	GLASS_BLUR_WALLPAPER, /* a cached blur of the wallpaper: cheap */
	GLASS_BLUR_FULL, /* a live blur of everything behind */
};

struct glass_config {
	enum glass_blur blur;
	int passes;
	float radius, noise, brightness, contrast, saturation;
	int shadow_size, shadow_offset;
	float shadow_opacity[2]; /* inactive, active */
	float outline[2][4]; /* inactive, active */
	bool animations;
	float speed;
	bool swipe; /* three and four fingers on the touchpad, see swipe.h */
	char bar_edge; /* the taskbar is at the (b)ottom, (t)op, (l)eft or (r)ight */
	int bar_room, bar_air; /* what it reserves there, and how much of that is only air */
};

/* enum maxos_glass_v1_animation */
enum glass_animation {
	GLASS_ANIM_NONE = 0,
	GLASS_ANIM_FADE,
	GLASS_ANIM_SLIDE_UP,
	GLASS_ANIM_SLIDE_DOWN,
	GLASS_ANIM_SLIDE_LEFT,
	GLASS_ANIM_SLIDE_RIGHT,
	GLASS_ANIM_SCALE,
};

void glass_config_init(struct glass_config *config);
bool glass_config_entry(struct glass_config *config, const char *name, const char *value);

void glass_init(void);
void glass_reconfigure(void);

/* A taskbar that floats moves to its edge under a maximized window. The window fills that room. */
struct wlr_box glass_maximized_area(struct output *output);

/* Called for every output just before it is drawn */
void glass_frame(struct output *output);
void glass_output_changed(struct output *output);
void glass_output_destroyed(struct output *output);
void glass_wallpaper_changed(struct output *output);

/* Corner radius of the window's frame right now, 0 when it fills an area */
int glass_view_radius(struct view *view);

struct glass_panels;
/* A finished rectangle with a border and round corners, as glass if PANEL is set */
struct wlr_scene_tree *glass_sheet_create(struct wlr_scene_tree *parent,
	int width, int height, int radius, const float *fill,
	const float *border, int border_width, bool panel);
void glass_round_buffer(struct wlr_scene_buffer *buffer, int radius);

struct glass_panels *glass_panels_create(struct wlr_scene_tree *parent);
void glass_panels_set(struct glass_panels *panels, const int32_t *values, int count);
void glass_panels_destroy(struct glass_panels *panels);

/* Animations. Each takes a picture of the window and moves that. */
enum anim_pending {
	ANIM_PENDING_NONE = 0,
	ANIM_PENDING_OPEN,
	ANIM_PENDING_RESTORE,
	ANIM_PENDING_MORPH,
};

void anim_init(void);
void anim_tick(struct output *output);
void anim_finish_all(void);
void anim_view_open(struct view *view);
void anim_view_close(struct view *view);
void anim_view_minimize(struct view *view, bool minimized);
void anim_view_prepare_geometry(struct view *view);
void anim_view_geometry(struct view *view);
void anim_view_forget(struct view *view);
void anim_view_destroyed(struct view *view);
void anim_workspace(struct workspace *from, struct workspace *to);
void anim_tree_show(struct wlr_scene_tree *tree, int width, int height, enum glass_animation kind);
void anim_tree_hide(struct wlr_scene_tree *tree, int width, int height, enum glass_animation kind);
bool anim_running(void);

#endif /* LABWC_GLASS_H */
