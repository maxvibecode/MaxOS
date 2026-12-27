// SPDX-License-Identifier: GPL-2.0-only
/*
 * Which windows may come to the front by themselves. One that asks for it does
 * when that follows from something the person just did, such as a double-click on
 * a document that the running browser opens. Otherwise its button in the taskbar
 * asks for attention, so that no window takes the keyboard while somebody types.
 */
#define _POSIX_C_SOURCE 200809L
#include "attention.h"
#include <time.h>
#include <xkbcommon/xkbcommon.h>
#include "labwc.h"
#include "maxos-shell.h"
#include "view.h"

#define FOLLOWS_MSEC 8000 /* a slow computer takes a few seconds to open a document */

static int64_t acted; /* when the person last clicked, or finished something with a key */

static int64_t
now_msec(void)
{
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

void
attention_pressed(void)
{
	acted = now_msec();
}

void
attention_key(uint32_t sym, bool with_shortcut)
{
	if (with_shortcut || sym == XKB_KEY_Return || sym == XKB_KEY_KP_Enter) {
		acted = now_msec();
	} else if (xkb_keysym_to_utf32(sym) >= ' ') {
		acted = 0; /* typing */
	}
}

static pid_t
process(struct view *view)
{
	return view->impl->get_pid ? view->impl->get_pid(view) : 0;
}

bool
attention_front(struct view *view)
{
	struct view *active = server.active_view;
	/* A game, a film or a presentation stays undisturbed */
	bool covered = active && active != view && active->fullscreen
		&& process(active) != process(view);
	if (acted && !covered && now_msec() - acted <= FOLLOWS_MSEC) {
		return true;
	}
	attention_wanted(view, true);
	return false;
}

void
attention_wanted(struct view *view, bool on)
{
	if (!on || view != server.active_view) {
		maxos_shell_view_attention(view, on);
	}
}
