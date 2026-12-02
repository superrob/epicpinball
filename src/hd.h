/*
 * hd.h - a table's page at four times its size (hd.c), from the HD pages
 * tools/hd_tables.py builds of your copy of the game.
 */
#pragma once
#include "lifted.h"
#include <stddef.h>
#include <stdint.h>

void hd_wanted(void);                         /* --hd */
void hd_table(const LiftedImage *img);        /* a program starts (a table: its HD page is read), or NULL when it ends */
/* A cabinet's plunger, each time it is read: 0 at rest to 1000 pulled back,
 * -1 when there is none. The HD plunger is drawn there, not where the game
 * has it: the game moves it only while a ball waits, a pixel a frame, and
 * on most tables not all the way down. */
void hd_plunger(int pos);

/* The HD picture of a frame the host composed: low is lw x lh, the table's
 * page from its first row and under it whatever more the view has (the
 * whole table's scoreboard). whole: the page is the whole table's
 * (vga_compose_table), else --cabinet's. 0 when there is none: no --hd, no
 * HD page for this table, or the frame is not its page. */
int  hd_frame(const uint32_t *low, int lw, int lh, int whole, int vivid);

/* That picture, while it is there: gone (NULL) when its table ends, so a
 * window repainted after that gets the game's frame, not freed memory */
const uint32_t *hd_picture(int *w, int *h);

/* To draw something over that picture (the nudge indicator) in its pixels
 * x0..x1, y0..y1 (end not included): the picture, NULL when there is none.
 * Those pixels count as changed now, and are drawn again from the page the
 * next time. */
uint32_t *hd_over(int x0, int y0, int x1, int y1);

/* The parts of that picture that changed since this was last asked, x, y,
 * w, h each: how many (at most max), or -1 for all of it */
int  hd_changed(int *rects, int max);

/* ---- the same without a game, for tests ---------------------------------------- */

typedef struct Hd Hd;

Hd  *hd_open(const uint8_t *file, size_t len, const char **why);   /* a tableN.hd; NULL and why */
void hd_close(Hd *h);
int  hd_page_w(const Hd *h);
int  hd_page_h(const Hd *h);
int  hd_scale(const Hd *h);

/* The picture of this page (page_w x page_h bytes, as video memory has
 * them) through this palette (256 x r, g, b), with `rows` more rows of
 * colours under it, each pixel as it is */
void hd_draw(Hd *h, const uint8_t *page, const uint8_t *pal, int vivid, const uint32_t *under, int rows,
             const uint32_t **px, int *w, int *ht);
int  hd_rects(Hd *h, int *rects, int max);    /* hd_changed, of this one */
uint32_t *hd_over_in(Hd *h, int x0, int y0, int x1, int y1);   /* hd_over, of this one: after hd_draw */
void hd_pull(Hd *h, int pos);                 /* hd_plunger, of this one: before hd_draw */

/* --fps (motion.c): a ball the game drew, and where to lay its HD picture.
 * x, y: its picture's corner on the page, as the game has it. qx, qy: that
 * corner now, in HD pixels. A pixel of it is hidden where the cover map's
 * byte is over lo, up to hi (the game's rule for a ball under a ramp). lay:
 * lay it whatever the page has (the game drew it a moment ago, and the page
 * may be between two pictures). */
typedef struct { int x, y, qx, qy; uint8_t lo, hi, lay; } HdBall;

/* Before hd_draw: the balls of the frame the game drew last (a) and of the
 * one before (b) -- the page says which it has -- and the cover map (the
 * page's size, or NULL). The page's own balls are left out of the picture
 * and the ones marked `lay` laid; with none marked, those the page has. na
 * < 0: off, the balls are found on the page and shown where it has them. */
void hd_balls(Hd *h, const HdBall *a, int na, const HdBall *b, int nb, const uint8_t *cover);
/* Since it was opened, of the balls given: pixels of theirs the page had as
 * told, and had otherwise; covered pixels where the page has the cover
 * map's own colour, and where not */
void hd_ball_counts(const Hd *h, unsigned long counts[4]);
