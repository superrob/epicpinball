/*
 * motion.h - the balls between the game's pictures (motion.c): --fps.
 */
#pragma once
#include "hd.h"
#include "watch.h"

/* --fps: pictures a second to show (FPS_DISPLAY: as many as the display
 * shows). Before the game starts. */
#define FPS_DISPLAY (-1)
void motion_wanted(int fps);
int  motion_on(void);
/* How many pictures a second to show, on a display that shows `display_hz`
 * (0: not known). 70, the game's own, without --fps, and never fewer. */
int  motion_fps(int display_hz);

void motion_table(void);                                   /* a program starts or ends: nothing is known */
void motion_step(const WatchMap *m, const uint8_t *ds);    /* a physics step begins (watch.c) */
void motion_drawn(const WatchMap *m, const uint8_t *ds, int x, int y);   /* the game draws a ball, its picture's corner there (watch.c) */

/* The balls the game has drawn, for hd.c to lay where they are now, at
 * `scale` HD pixels to one of the page's: those of the frame it drew last
 * (a) and of the one before (b), since which of the two pages is on screen
 * is hd.c's to tell; and the table's collision map (320 wide, from the
 * page's first row; NULL: nothing covers a ball). 0 with --fps off, no table
 * followed, or a map with no `ball` line (tools/feedback_map.py). */
int  motion_balls(int scale, HdBall *a, int *na, HdBall *b, int *nb, int max, const uint8_t **cover);

/* --3d: the balls the game shows, where they are at this moment (in 128ths of
 * a pixel, the picture's corner), whether --fps is on or not: motion_track
 * before the game starts. And where on its two pages the game has drawn them
 * (x, y, w, h, a pixel round each). */
#define MOTION_BALLS 8
typedef struct { int slot, x, y; } BallAt;
void motion_track(void);
int  motion_places(BallAt *o, int max);
int  motion_boxes(int (*box)[4], int max);

/* ---- the same without a game, for tests ---------------------------------------- */

/* Where a ball is shown between the place it had before a step (b0, of 128
 * to a pixel) and the one it has after it (b1): `since` microseconds after
 * the step began, of the `lasts` it is shown for */
int  motion_between(int b0, int b1, uint64_t since, uint64_t lasts);
/* An HD place for `at` (of 128 to a page pixel): `was`, the one last shown,
 * while it is within an HD pixel of that (a ball at rest wobbles by a part
 * of a pixel, and its picture must not); else the nearest */
int  motion_settle(int at, int scale, int was, int known);
