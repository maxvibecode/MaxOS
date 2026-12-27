/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_SPLASH_H
#define LABWC_SPLASH_H

struct output;

/* Cover a new display with the start picture, until splash_end() */
void splash_show(struct output *output);
void splash_end(void);
void splash_output_destroyed(struct output *output);

#endif /* LABWC_SPLASH_H */
