/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_SWIPE_H
#define LABWC_SWIPE_H

#include <stdbool.h>
#include <stdint.h>

/* All three say whether the swipe is ours. If not, the program under the pointer gets it. */
bool swipe_begin(uint32_t fingers);
bool swipe_update(double dx, double dy);
bool swipe_end(bool cancelled);

#endif /* LABWC_SWIPE_H */
