/*
 * scene3d.h - a table as a 3D scene (scene3d.c): --3d, from the files
 * tools/table3d.py builds of your copy of the game. No graphics here: gl3d.c
 * draws it.
 */
#pragma once
#include "watch.h"
#include <stddef.h>

enum { S3_FLOOR, S3_TOPS, S3_RAMPS, S3_LAYERS, S3_NONE = 255 };   /* a mesh's texture; NONE: one palette entry all over */
enum { S3_FIXED, S3_FLIP, S3_PLUNGER = 9 };                       /* what moves a mesh; S3_FLIP + n: flipper n */
#define S3_FLIPS 4
#define S3_RAMPMAX 8
#define S3_BALLS 8
#define S3_BALL_R 7.5f

typedef struct {
    uint8_t part, layer, entry, lamp, when;        /* lamp: there only while that lamp's picture is `when` (255: always) */
    uint8_t shine;                                 /* one colour only: in percent brighter than it, and alight so much */
    float rough, metal, coat;
    uint32_t first, count;                         /* of the indices */
} S3Mesh;

/* Where a ball gets on it (x0, y0, x1, y1); its middle, x, y, z each; and where a ball is on its raised floor
 * before the game says it is on the ramps (x0, y0, x1, y1; all 0: nowhere) */
typedef struct { float enter[4]; int n; const float *p; float lead[4]; } S3Ramp;

/* Lengths are the page's pixels: x right, y down the page, z up from the floor */
typedef struct {
    int table, w, h, s;                            /* the page; its layers are s times that */
    const uint8_t *page[2], *ao;                   /* the page with each lamp's second picture, and its first; the light that reaches the floor */
    const uint8_t *tex[2][S3_LAYERS];              /* the same two: two palette entries, the second's weight (of 8), and on the floor 255 where there is any */
    int nlamps, nmesh, nflip, nhole, nramp;
    uint16_t (*lamp)[4];                           /* x, y, w, h */
    S3Mesh *mesh;
    float (*flip)[4];                              /* its pivot; its angle at rest and how far it turns, from how it is built */
    float plunger[4];                              /* its tip and its other end (y); the game's furthest pull and a cabinet's */
    struct { int lamp, when; float at[3]; } *hole; /* a ball in a hole, which the game draws as a lamp */
    S3Ramp ramp[S3_RAMPMAX];
    float *v;                                      /* place, normal, x and y on the page */
    uint32_t *idx, nv, ni;
    uint8_t *raw;
} Scene3d;

/* How everything stands at one moment */
typedef struct {
    float flip[S3_FLIPS], pull;                    /* angles; how far the plunger is pulled, in pixels */
    int nballs;
    float ball[2 * S3_BALLS][3];                   /* their middles */
    uint8_t lamp[WATCH_LAMPS];                     /* which picture: 1 its first */
    uint8_t pal[768];
    const uint8_t *seen;                           /* the page now: a byte of it, and S3_SEEN_*, each pixel */
    unsigned seen_n;                               /* another number: another picture */
} Pose3d;

Scene3d *scene3d_open(const uint8_t *file, size_t len, const char **why);   /* a tableN.e3d; NULL and why */
void     scene3d_close(Scene3d *s);

/* A ball's way up and down: call for each step the game takes. The game says
 * only whether it is on the ramps; which one is told by where it got on, and
 * how high by where on that one it is. Off it, it falls. */
typedef struct { int ramp; float z, vz; } S3Height;           /* ramp: -1 none; z: of what it lies on */
void  scene3d_height(const Scene3d *s, S3Height *t, float x, float y, int on_ramps, float dt);
float scene3d_ramp_z(const Scene3d *s, int ramp, float x, float y, float *off);   /* and how far from its middle */

/* The page now, without what passes over it: the lamps' pixels go into
 * `seen` (two bytes each); those in the n boxes (x, y, w, h) go with the rest
 * of their lamp, where some of it can be told. A pixel
 * is of the one page or the other by the byte the game's page has, else that
 * byte itself; one that is the same byte on both (a wire that crosses a lamp:
 * under it the scene has the lamp) goes with its lamp. -> 1 if any changed;
 * lamp[]: each one's picture, as it was where that cannot be told */
enum { S3_SEEN_SECOND, S3_SEEN_FIRST, S3_SEEN_ITSELF };
void  scene3d_see_first(const Scene3d *s, uint8_t *seen);      /* to begin with: the first picture of each */
int   scene3d_see(const Scene3d *s, const uint8_t *page, const int (*box)[4], int n, uint8_t *seen, uint8_t *lamp);

/* ---- the running table ----------------------------------------------------------- */

void scene3d_wanted(int hd);                       /* --3d; hd: the upscaled scene if there is one */
void scene3d_table(const LiftedImage *img);        /* a program starts, or NULL when it ends */
void scene3d_step(const WatchMap *m, const uint8_t *ds);      /* a physics step begins (watch.c) */
void scene3d_plunger(int pos);                     /* a cabinet's: 0 to 1000, -1 none */
const Scene3d *scene3d_now(Pose3d *p);             /* the table on screen as it stands, or NULL: none, or it has no scene */
void scene3d_hold(Pose3d *p, int on);              /* what scene3d_now last gave stays good, whatever starts or ends, until it is let go */
