/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_FRAMEBUFFER_H
#define LABWC_FRAMEBUFFER_H

/* Draw to the picture memory set up by the firmware when there is no graphics driver */
void framebuffer_prepare(void);
void framebuffer_init(void);

#endif /* LABWC_FRAMEBUFFER_H */
