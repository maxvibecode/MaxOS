// SPDX-License-Identifier: GPL-2.0-only
/*
 * What the window manager gives back when the screen stands still: spare screen
 * buffers and the working buffers for glass effects. Each is as large as the
 * screen (8 MB in Full HD, 33 MB in 4K) and quick to make again. A game in full
 * screen gets the memory too, because its pictures don't use these buffers.
 */
#define _POSIX_C_SOURCE 200809L
#include "rest.h"
#include <malloc.h>
#include <stdint.h>
#include <time.h>
#include <wlr/render/swapchain.h>
#include <wlr/types/wlr_output.h>
#include "labwc.h"
#include "output.h"

#if MAXWM_GLASS
#include <scenefx/render/fx_renderer/fx_offscreen_buffers.h>
#endif

#define REST_MSEC 2000

static struct wl_event_source *timer;
static bool waiting;

/* Pictures get memory of their own, which goes straight back to the system when they are freed */
__attribute__((constructor)) static void
tune_memory(void)
{
	mallopt(M_MMAP_THRESHOLD, 256 * 1024);
	mallopt(M_TRIM_THRESHOLD, 256 * 1024);
	mallopt(M_ARENA_MAX, 2);
}

static int
handle_rest(void *data)
{
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	int64_t before = (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000 - REST_MSEC;

	waiting = false;
	struct output *output;
	wl_list_for_each(output, &server.outputs, link) {
		if (output->wlr_output->swapchain) {
			waiting |= wlr_swapchain_trim(output->wlr_output->swapchain, before);
		}
#if MAXWM_GLASS
		waiting |= fx_offscreen_buffers_trim(output->wlr_output, before);
#endif
	}
	if (waiting) {
		wl_event_source_timer_update(timer, REST_MSEC);
	} else {
		malloc_trim(0);
	}
	return 0;
}

void
rest_frame(void)
{
	if (waiting) {
		return;
	}
	if (!timer) {
		timer = wl_event_loop_add_timer(server.wl_event_loop, handle_rest, NULL);
	}
	waiting = timer && wl_event_source_timer_update(timer, REST_MSEC + 100) == 0;
}
