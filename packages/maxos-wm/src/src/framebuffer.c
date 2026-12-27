// SPDX-License-Identifier: GPL-2.0-only
/*
 * The desktop on a computer whose graphics card has no driver, or was started with
 * "safe graphics". The firmware has then set up one plain picture in memory
 * (/dev/fb0). Everything is drawn into ordinary memory, as in the simple window manager
 * always, and the parts that changed are copied there.
 */
#include "framebuffer.h"
#include <drm_fourcc.h>
#include <fcntl.h>
#include <glob.h>
#include <linux/fb.h>
#include <pixman.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wlr/backend/headless.h>
#include <wlr/backend/session.h>
#include <wlr/interfaces/wlr_output.h>
#include <wlr/types/wlr_buffer.h>
#include <wlr/types/wlr_output.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/util/log.h>
#include "labwc.h"
#include "output.h"

#define DEVICE "/dev/fb0"

static struct {
	bool wanted;
	bool whole; /* the next copy takes everything */
	pixman_image_t *screen;
	struct wlr_output *output;
	struct wl_listener commit, destroy, active;
} fb;

/* Before the backend is made: leave out the part that looks for a graphics card */
void
framebuffer_prepare(void)
{
	glob_t cards;
	bool card = glob("/dev/dri/card*", 0, NULL, &cards) == 0;
	globfree(&cards);
	if (card || getenv("WLR_BACKENDS") || getenv("WAYLAND_DISPLAY")
			|| getenv("DISPLAY") || access(DEVICE, F_OK) != 0) {
		return;
	}
	fb.wanted = true;
	setenv("WLR_BACKENDS", "libinput", 1);
	setenv("WLR_LIBINPUT_NO_DEVICES", "1", 1);
}

static void
handle_commit(struct wl_listener *listener, void *data)
{
	struct wlr_output_event_commit *event = data;
	const struct wlr_output_state *state = event->state;
	if (!(state->committed & WLR_OUTPUT_STATE_BUFFER) || !state->buffer) {
		if (!fb.output->enabled) {
			pixman_color_t black = {.alpha = 0xffff};
			pixman_box32_t all = {0, 0, pixman_image_get_width(fb.screen),
				pixman_image_get_height(fb.screen)};
			pixman_image_fill_boxes(PIXMAN_OP_SRC, fb.screen, &black, 1, &all);
			fb.whole = true;
		}
		return;
	}
	void *pixels;
	uint32_t format;
	size_t stride;
	if (!wlr_buffer_begin_data_ptr_access(state->buffer,
			WLR_BUFFER_DATA_PTR_ACCESS_READ, &pixels, &format, &stride)) {
		return;
	}
	if (format == DRM_FORMAT_XRGB8888 || format == DRM_FORMAT_ARGB8888) {
		int width = state->buffer->width, height = state->buffer->height;
		pixman_image_t *drawn = pixman_image_create_bits_no_clear(
			PIXMAN_x8r8g8b8, width, height, pixels, stride);
		bool all = fb.whole || !(state->committed & WLR_OUTPUT_STATE_DAMAGE);
		pixman_image_set_clip_region32(fb.screen,
			all ? NULL : (pixman_region32_t *)&state->damage);
		pixman_image_composite32(PIXMAN_OP_SRC, drawn, NULL, fb.screen,
			0, 0, 0, 0, 0, 0, width, height);
		pixman_image_set_clip_region32(fb.screen, NULL);
		pixman_image_unref(drawn);
		fb.whole = false;
	}
	wlr_buffer_end_data_ptr_access(state->buffer);
}

static void
handle_destroy(struct wl_listener *listener, void *data)
{
	wl_list_remove(&fb.commit.link);
	wl_list_remove(&fb.destroy.link);
	fb.output = NULL;
}

/* Another person's screen was here in between: show everything again */
static void
handle_active(struct wl_listener *listener, void *data)
{
	struct output *output = fb.output ? fb.output->data : NULL;
	if (server.session->active && output && output->scene_output) {
		fb.whole = true;
		wlr_damage_ring_add_whole(&output->scene_output->damage_ring);
		wlr_output_schedule_frame(fb.output);
	}
}

static pixman_format_code_t
screen_format(const struct fb_var_screeninfo *about)
{
	switch (about->bits_per_pixel) {
	case 32:
		return about->red.offset > about->blue.offset
			? PIXMAN_x8r8g8b8 : PIXMAN_x8b8g8r8;
	case 24:
		return about->red.offset > about->blue.offset
			? PIXMAN_r8g8b8 : PIXMAN_b8g8r8;
	case 16:
		return about->green.length == 6 ? PIXMAN_r5g6b5 : PIXMAN_x1r5g5b5;
	default:
		return 0;
	}
}

/* Before the backend is started: add the display */
void
framebuffer_init(void)
{
	if (!fb.wanted) {
		return;
	}
	unsetenv("WLR_BACKENDS");
	unsetenv("WLR_LIBINPUT_NO_DEVICES");
	int fd = open(DEVICE, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		wlr_log_errno(WLR_ERROR, "can't open " DEVICE);
		return;
	}
	struct fb_var_screeninfo about = {0};
	struct fb_fix_screeninfo memory = {0};
	void *pixels = MAP_FAILED;
	if (ioctl(fd, FBIOGET_VSCREENINFO, &about) == 0
			&& ioctl(fd, FBIOGET_FSCREENINFO, &memory) == 0
			&& screen_format(&about)) {
		pixels = mmap(NULL, memory.smem_len, PROT_READ | PROT_WRITE,
			MAP_SHARED, fd, 0);
	}
	close(fd);
	if (pixels == MAP_FAILED) {
		wlr_log(WLR_ERROR, DEVICE " can't be used (%u bits)", about.bits_per_pixel);
		return;
	}
	char *first = (char *)pixels + about.yoffset * memory.line_length
		+ about.xoffset * about.bits_per_pixel / 8;
	fb.screen = pixman_image_create_bits_no_clear(screen_format(&about),
		about.xres, about.yres, (uint32_t *)first, memory.line_length);
	fb.output = wlr_headless_add_output(server.headless.backend, about.xres, about.yres);
	if (!fb.screen || !fb.output) {
		return;
	}
	wlr_output_set_name(fb.output, "Screen-1");
	wlr_output_set_description(fb.output, "Simple graphics");
	fb.whole = true;
	fb.commit.notify = handle_commit;
	wl_signal_add(&fb.output->events.commit, &fb.commit);
	fb.destroy.notify = handle_destroy;
	wl_signal_add(&fb.output->events.destroy, &fb.destroy);
	if (server.session) {
		fb.active.notify = handle_active;
		wl_signal_add(&server.session->events.active, &fb.active);
	}
	wlr_log(WLR_INFO, "Drawing to " DEVICE ", %ux%u, %u bits",
		about.xres, about.yres, about.bits_per_pixel);
}
