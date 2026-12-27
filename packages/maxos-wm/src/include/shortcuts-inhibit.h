/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_SHORTCUTS_INHIBIT_H
#define LABWC_SHORTCUTS_INHIBIT_H
#include <stdbool.h>

void shortcuts_inhibit_init(void);

/* True while the window in use wants all keys for itself */
bool shortcuts_inhibited(void);

#endif /* LABWC_SHORTCUTS_INHIBIT_H */
