/*
 * backbox.h - a cabinet's backbox screen (backbox.c): each table's own art,
 * the Epic Pinball title in PINBALL's menus, flashing with the table's events.
 */
#pragma once
#include "lifted.h"
#include <stdint.h>

void backbox_wanted(void);            /* --backbox */
int  backbox_on(void);

void backbox_pinball(const LiftedImage *img, uint16_t load_seg);   /* PINBALL is placed: where its main menu counts */
void backbox_table(const LiftedImage *img);   /* a program starts (a table: its art), or NULL when it ends */
void backbox_tick(void);              /* each shown frame: the title and the tables' art captured, when due */

/* The picture for a window of this shape (width / height), at the art's own
 * resolution: 1 if it changed since the last call */
int  backbox_picture(double aspect, const uint32_t **px, int *w, int *h);

/* The pure part, for the self-test: the part of a w x h page the art of
 * table n (1-13) is, at this shape. 0 if n is not a table */
int  backbox_crop(int n, int w, int h, double aspect, int *x0, int *y0, int *x1, int *y1);
