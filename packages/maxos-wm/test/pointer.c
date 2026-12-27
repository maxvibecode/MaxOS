/* SPDX-License-Identifier: GPL-2.0-only
 * Moves and clicks the mouse in a window manager under test.
 *   pointer [WxH] move X Y | click [left|right|middle] | right | middle | double | press | release | drag X Y | wheel N | wait MS ...
 */
#include <linux/input-event-codes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include "pointer-client-protocol.h"

static struct zwlr_virtual_pointer_manager_v1 *manager;
static struct wl_seat *seat;

static void global(void *data, struct wl_registry *r, uint32_t name, const char *interface, uint32_t version)
{
	if (!strcmp(interface, zwlr_virtual_pointer_manager_v1_interface.name))
		manager = wl_registry_bind(r, name, &zwlr_virtual_pointer_manager_v1_interface, 1);
	else if (!strcmp(interface, wl_seat_interface.name))
		seat = wl_registry_bind(r, name, &wl_seat_interface, 1);
}
static void gone(void *data, struct wl_registry *r, uint32_t name) {}
static const struct wl_registry_listener listener = { global, gone };

static uint32_t now(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

int main(int argc, char **argv)
{
	struct wl_display *display = wl_display_connect(NULL);
	if (!display)
		return 1;
	struct wl_registry *registry = wl_display_get_registry(display);
	wl_registry_add_listener(registry, &listener, NULL);
	wl_display_roundtrip(display);
	if (!manager || !seat)
		return 2;
	struct zwlr_virtual_pointer_v1 *p = zwlr_virtual_pointer_manager_v1_create_virtual_pointer(manager, seat);
	int w = 1920, h = 1080, x = 0, y = 0, i = 1;
	if (argc > 1 && sscanf(argv[1], "%dx%d", &w, &h) == 2)
		i++;
	/* The position survives between runs so that a drag can be split up */
	const char *file = "/tmp/pointer-position";
	FILE *f = fopen(file, "r");
	if (f) {
		if (fscanf(f, "%d %d", &x, &y) != 2)
			x = y = 0;
		fclose(f);
	}
	for (; i < argc; i++) {
		const char *what = argv[i];
		if ((!strcmp(what, "move") || !strcmp(what, "drag")) && i + 2 < argc) {
			int tx = atoi(argv[++i]), ty = atoi(argv[++i]), steps = 12;
			if (what[0] == 'd') {
				zwlr_virtual_pointer_v1_button(p, now(), BTN_LEFT, 1);
				zwlr_virtual_pointer_v1_frame(p);
				wl_display_roundtrip(display);
			}
			for (int s = 1; s <= steps; s++) {
				zwlr_virtual_pointer_v1_motion_absolute(p, now(), x + (tx - x) * s / steps, y + (ty - y) * s / steps, w, h);
				zwlr_virtual_pointer_v1_frame(p);
				wl_display_roundtrip(display);
				usleep(8000);
			}
			x = tx, y = ty;
			if (what[0] == 'd') {
				zwlr_virtual_pointer_v1_button(p, now(), BTN_LEFT, 0);
				zwlr_virtual_pointer_v1_frame(p);
			}
		} else if (!strcmp(what, "click") || !strcmp(what, "double") || !strcmp(what, "right") || !strcmp(what, "middle")) {
			int button = BTN_LEFT, times = what[0] == 'd' ? 2 : 1;
			if (what[0] == 'r' || what[0] == 'm')
				button = what[0] == 'r' ? BTN_RIGHT : BTN_MIDDLE;
			else if (i + 1 < argc && !strcmp(argv[i + 1], "right"))
				button = BTN_RIGHT, i++;
			else if (i + 1 < argc && !strcmp(argv[i + 1], "middle"))
				button = BTN_MIDDLE, i++;
			else if (i + 1 < argc && !strcmp(argv[i + 1], "left"))
				i++;
			while (times--) {
				zwlr_virtual_pointer_v1_button(p, now(), button, 1);
				zwlr_virtual_pointer_v1_frame(p);
				wl_display_roundtrip(display);
				usleep(40000);
				zwlr_virtual_pointer_v1_button(p, now(), button, 0);
				zwlr_virtual_pointer_v1_frame(p);
				wl_display_roundtrip(display);
				usleep(40000);
			}
		} else if (!strcmp(what, "press") || !strcmp(what, "release")) {
			zwlr_virtual_pointer_v1_button(p, now(), BTN_LEFT, what[0] == 'p');
			zwlr_virtual_pointer_v1_frame(p);
		} else if (!strcmp(what, "wheel") && i + 1 < argc) {
			int n = atoi(argv[++i]);
			for (int s = 0; s < abs(n); s++) {
				zwlr_virtual_pointer_v1_axis_source(p, WL_POINTER_AXIS_SOURCE_WHEEL);
				zwlr_virtual_pointer_v1_axis_discrete(p, now(), 0, wl_fixed_from_int(n > 0 ? 15 : -15), n > 0 ? 1 : -1);
				zwlr_virtual_pointer_v1_frame(p);
				wl_display_roundtrip(display);
				usleep(30000);
			}
		} else if (!strcmp(what, "wait") && i + 1 < argc) {
			usleep(atoi(argv[++i]) * 1000);
		} else {
			fprintf(stderr, "pointer: what is \"%s\"?\n", what);
			return 2;
		}
		wl_display_roundtrip(display);
	}
	f = fopen(file, "w");
	if (f) {
		fprintf(f, "%d %d\n", x, y);
		fclose(f);
	}
	zwlr_virtual_pointer_v1_destroy(p);
	wl_display_roundtrip(display);
	return 0;
}
