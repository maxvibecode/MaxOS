/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_REST_H
#define LABWC_REST_H

/*
 * Called after every picture. When no more follow for a while, memory that is
 * only good for the next pictures goes back to the system.
 */
void rest_frame(void);

#endif /* LABWC_REST_H */
