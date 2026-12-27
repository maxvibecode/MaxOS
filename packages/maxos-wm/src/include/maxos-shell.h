/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_MAXOS_SHELL_H
#define LABWC_MAXOS_SHELL_H

/* Server side of maxos-shell-v1, see protocols/maxos-shell-v1.xml */

#include "glass.h"

struct ssd_button;
struct view;
struct wlr_surface;

void maxos_shell_init(void);
void maxos_shell_finish(void);

/* Pass a shortcut to the desktop shell. False if no shell is listening. */
bool maxos_shell_action(const char *name);

/* The pointer moved to another title bar button (NULL: to none) */
void maxos_shell_button_hovered(struct ssd_button *button);
void maxos_shell_view_destroyed(struct view *view);
void maxos_shell_view_snapped(struct view *view);
void maxos_shell_keyboard_layout_changed(void);

/* The window is new or went to another virtual desktop */
void maxos_shell_view_workspace(struct view *view);
void maxos_shell_view_icon(struct view *view);

/* The window's button in the taskbar asks for attention */
void maxos_shell_view_attention(struct view *view, bool on);

/* A mouse button or finger was pressed on SURFACE (NULL: on something else) */
void maxos_shell_pressed(struct wlr_surface *surface);

/* On a computer without a keyboard: somebody tapped into a text field, or left it */
void maxos_shell_text(bool wanted);

/* How a surface asked to appear and disappear */
enum glass_animation maxos_shell_surface_animation(struct wlr_surface *surface);

/* The surface was put into the scene below TREE */
void maxos_shell_surface_attach(struct wlr_surface *surface, struct wlr_scene_tree *tree);

#endif /* LABWC_MAXOS_SHELL_H */
