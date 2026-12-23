/*
 * gl3d.h - the 3D table drawn with OpenGL 3.3 (gl3d.c).
 */
#pragma once
#include "scene3d.h"

/* What is laid flat over it: the scoreboard, w x h, NULL none */
typedef struct { const uint32_t *px; int w, h; } Gl3dFlat;

/* How it is looked at. A cabinet's display lies where the table would: the
 * picture is what a player over its foot sees through it, the floor in the
 * page's own shape and what stands on it leaning away from them. */
typedef struct {
    int vivid;
    float room;                                    /* the room's light: 1 as built, less and the lamps do more */
    int held;                                      /* a cabinet's game is over: dimmed */
    int cabinet, turn, stretch;                    /* turn: quarter turns clockwise; stretch: it fills the display, out of shape */
    float up, back;                                /* a cabinet's eyes: over the display, and in front of the table's foot, in lengths of the table */
    const uint32_t *hud;                           /* laid in the upper right corner: GL3D_HUD square, premultiplied; NULL none */
    float tilt;                                    /* the desktop's camera: degrees above the playfield, GL3D_TILT_MIN to _MAX */
} Gl3dHow;
#define GL3D_TILT 44                               /* as built */
#define GL3D_TILT_MIN 25
#define GL3D_TILT_MAX 90
#define GL3D_HUD 128

/* Into `window` (an SDL_Window *, on Windows an HWND) from here on; 0 and says
 * why when it cannot. With SDL the window's own renderer is made first
 * (present_prepare): the two take turns, each in a context of its own. On
 * Windows a child window over it is drawn into, and Direct3D keeps the window
 * (present.c, present_blt). */
int  gl3d_open(void *window);
int  gl3d_draw(const Scene3d *s, const Pose3d *p, const Gl3dFlat *board, const Gl3dHow *how);   /* a picture, shown; 0: could not */
/* The same into memory, w x h, with no window and no display; 0: could not */
int  gl3d_shot(const Scene3d *s, const Pose3d *p, const Gl3dFlat *board, const Gl3dHow *how, int w, int h, uint32_t *out);
void gl3d_hide(void);                              /* the window is to show a flat picture again */
void gl3d_close(void);
