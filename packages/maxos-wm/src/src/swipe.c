// SPDX-License-Identifier: GPL-2.0-only
/*
 * Swiping with three or four fingers on a touchpad, as people know it from
 * Windows: up for all windows, down for the desktop, sideways through the
 * windows with three fingers and through the desktops with four. Programs
 * don't get these swipes, unless Settings switches them off here.
 */
#include "swipe.h"
#include <math.h>
#include "config/rcxml.h"
#include "cycle.h"
#include "labwc.h"
#include "maxos-shell.h"
#include "session-lock.h"
#include "workspaces.h"

/* How far the fingers go until something happens. 10 is about a millimetre, less when they are fast. */
#define FAR_ENOUGH 90.0
#define ONE_WINDOW 260.0

static struct {
	uint32_t fingers; /* 0 when no swipe is ours */
	double x, y; /* since the last thing that happened */
	bool done, cycling;
} swipe;

bool
swipe_begin(uint32_t fingers)
{
	swipe.fingers = 0;
	if (fingers < 3 || !rc.glass.swipe || server.session_lock_manager->locked
			|| server.input_mode != LAB_INPUT_STATE_PASSTHROUGH) {
		return false;
	}
	swipe.fingers = fingers;
	swipe.x = swipe.y = 0;
	swipe.done = swipe.cycling = false;
	return true;
}

static void
next_window(bool forward)
{
	enum lab_cycle_dir dir = forward ? LAB_CYCLE_DIR_FORWARD : LAB_CYCLE_DIR_BACKWARD;
	if (server.input_mode == LAB_INPUT_STATE_CYCLE) {
		cycle_step(dir);
	} else if (!swipe.cycling) {
		cycle_begin(dir, (struct cycle_filter) {
			.workspace = rc.window_switcher.workspace_filter,
			.output = CYCLE_OUTPUT_ALL,
			.app_id = CYCLE_APP_ID_ALL,
		});
	}
	swipe.cycling = true;
}

static void
next_desktop(bool right)
{
	struct workspace *target = workspaces_find(server.workspaces.current,
		right ? "right" : "left", /* wrap */ false);
	if (target) {
		workspaces_switch_to(target, /* update_focus */ true);
	}
}

bool
swipe_update(double dx, double dy)
{
	if (!swipe.fingers) {
		return false;
	}
	swipe.x += dx;
	swipe.y += dy;
	if (swipe.done) {
		return true;
	}
	if (swipe.cycling) {
		if (fabs(swipe.x) >= ONE_WINDOW) {
			next_window(swipe.x > 0);
			swipe.x = 0;
		}
	} else if (fmax(fabs(swipe.x), fabs(swipe.y)) >= FAR_ENOUGH) {
		if (fabs(swipe.y) > fabs(swipe.x)) {
			maxos_shell_action(swipe.y < 0 ? "swipe:up" : "swipe:down");
			swipe.done = true;
		} else if (swipe.fingers == 3) {
			next_window(swipe.x > 0);
			swipe.x = 0;
		} else {
			/* The desktops follow the fingers */
			next_desktop(swipe.x < 0);
			swipe.done = true;
		}
	}
	return true;
}

bool
swipe_end(bool cancelled)
{
	if (!swipe.fingers) {
		return false;
	}
	swipe.fingers = 0;
	if (swipe.cycling && server.input_mode == LAB_INPUT_STATE_CYCLE) {
		cycle_finish(/* switch_focus */ !cancelled);
	}
	return true;
}
