/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_ATTENTION_H
#define LABWC_ATTENTION_H

#include <stdbool.h>
#include <stdint.h>

struct view;

/* The person clicked or touched something */
void attention_pressed(void);

/* The person pressed a key: SYM without modifiers, WITH_SHORTCUT if Ctrl, Alt or Super was held */
void attention_key(uint32_t sym, bool with_shortcut);

/* A window asks to come to the front. False: it stays where it is and its taskbar button asks for attention. */
bool attention_front(struct view *view);

/* A window asks for attention, or doesn't need it any more */
void attention_wanted(struct view *view, bool on);

#endif /* LABWC_ATTENTION_H */
