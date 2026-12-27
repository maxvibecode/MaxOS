// SPDX-License-Identifier: GPL-2.0-only
/*
 * The picture between the start screen (Plymouth) and the desktop. The displays begin
 * with the same logo on the same dark ground, so the change from one to the other can't
 * be seen. It goes when the first thing appears on the screen.
 */
#include "splash.h"
#include <wlr/types/wlr_output.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/util/log.h>
#include "common/macros.h"
#include "common/scene-helpers.h"
#include "img/img.h"
#include "output.h"
#include "scaled-buffer/scaled-img-buffer.h"

#define LOGO "/usr/share/plymouth/themes/maxos/logo.png"
#define STRIPS 16

static struct wlr_scene_tree *splashes[8];
static bool over;

void
splash_show(struct output *output)
{
	if (over) {
		return;
	}
	struct wlr_scene_tree **splash = NULL;
	for (size_t i = 0; i < ARRAY_SIZE(splashes) && !splash; i++) {
		if (!splashes[i]) {
			splash = &splashes[i];
		}
	}
	/* The mode is only set with the first commit, which comes after this */
	int width = output->wlr_output->width;
	int height = output->wlr_output->height;
	const struct wlr_output_state *pending = &output->pending;
	if (pending->committed & WLR_OUTPUT_STATE_MODE) {
		if (pending->mode) {
			width = pending->mode->width;
			height = pending->mode->height;
		} else {
			width = pending->custom_mode.width;
			height = pending->custom_mode.height;
		}
	}
	float scale = output->wlr_output->scale;
	if (!splash || width < 1 || height < 1) {
		return;
	}
	*splash = lab_wlr_scene_tree_create(output->layer_tree[0]);

	/* The same colors as in maxos.script */
	int bottom = 0;
	for (int i = 0; i < STRIPS; i++) {
		float part = (i + 0.5f) / STRIPS;
		float color[4] = {
			0.031f + part * (0.020f - 0.031f),
			0.039f + part * (0.024f - 0.039f),
			0.090f + part * (0.055f - 0.090f),
			1,
		};
		int top = bottom;
		bottom = height / scale * (i + 1) / STRIPS + 1;
		struct wlr_scene_rect *strip = lab_wlr_scene_rect_create(*splash,
			width / scale + 1, bottom - top, color);
		wlr_scene_node_set_position(&strip->node, 0, top);
	}

	struct lab_img *logo = lab_img_load(LAB_IMG_PNG, LOGO, NULL);
	if (logo) {
		float size = MIN(width / 1920.0f, height / 1080.0f);
		size = size < 0.62f ? 0.62f : MIN(size, 2.0f);
		int side = 150 * size / scale;
		struct scaled_img_buffer *picture =
			scaled_img_buffer_create(*splash, logo, side, side);
		wlr_scene_node_set_position(&picture->scene_buffer->node,
			width / scale / 2 - side / 2, height / scale * 0.42f - side / 2);
		lab_img_destroy(logo);
	}
}

void
splash_end(void)
{
	if (over) {
		return;
	}
	over = true;
	for (size_t i = 0; i < ARRAY_SIZE(splashes); i++) {
		if (splashes[i]) {
			wlr_scene_node_destroy(&splashes[i]->node);
			splashes[i] = NULL;
		}
	}
}

void
splash_output_destroyed(struct output *output)
{
	for (size_t i = 0; i < ARRAY_SIZE(splashes); i++) {
		if (splashes[i] && splashes[i]->node.parent == output->layer_tree[0]) {
			splashes[i] = NULL;
		}
	}
}
