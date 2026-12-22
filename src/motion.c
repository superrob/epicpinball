/*
 * motion.c - the balls between the game's pictures (motion.h): --fps.
 *
 * A table draws 70 pictures a second, but it moves its balls three times
 * for each: the physics step runs off a timer of its own, some 5 ms apart
 * (5.3, 5.3 and 3.6 ms, in step with the retrace), and keeps each ball's
 * place to 1/128 of a pixel (a running sum the step adds the speed to; the
 * ball's x, y are its whole pixels). So there is nothing to make up between
 * two pictures: the ball's own places are there, three to a picture and
 * finer than a pixel. With --fps the host shows more pictures a second than
 * the game draws, and in each the HD ball (hd.c) is laid where the ball is
 * at that moment.
 *
 * Between two steps the ball is shown on its way from the place it had
 * before the last step to the place it has now, over as long as the gap
 * between steps is at that point of the frame (measured: the gap three steps
 * before). So it is never anywhere it has not been, and one step (under
 * 6 ms) behind the game; a ball that jumps (a new ball, a kick out of a
 * hole) jumps.
 *
 * Only a ball the game draws is shown: it draws each with a blitter nothing
 * else uses (the map's `ball` line), and not at all while the ball is not
 * to be seen (in a hole). Each call says where, and the game's layer byte
 * on which layer -- that decides which colours of the collision map cover
 * the ball (a ramp over it), by the game's own rule, which hd.c follows at
 * the place the ball is laid.
 *
 * The game has two pages and draws each frame on the one it has just put on
 * screen: for a moment that page still has the ball of two frames back, then
 * none, then the new one, a plane at a time. (A VGA shows the new page only
 * from the next retrace, so a monitor never showed this; the host's picture
 * is video memory as it is.) So the balls of the last two frames are kept:
 * hd.c tells by the page which it has, and leaves those pixels out; and a
 * ball drawn within the last two frames is laid whatever the page has at
 * that moment. Once the game has drawn none for longer (paused), a ball is
 * laid if the page has it.
 *
 * Nothing here writes into the game.
 */
#include "motion.h"
#include <stdlib.h>
#include <string.h>

#define SLOTS 8
#define STEP_US 4762                  /* a third of a frame: until the gaps are measured */

static int wanted, tracked, fps;       /* tracked: the balls are followed, --fps or not (--3d) */

typedef struct { int x, y, on; } Place;                   /* of 128 to a pixel; on: the slot's flag */
typedef struct { int n; uint64_t at; struct { int slot, x, y, layer; } b[SLOTS]; } Drawn;
#define FRESH_US 30000                /* drawn within two frames */

static Place before[SLOTS];           /* each ball before the step last taken */
static uint64_t stepped_at;           /* when that step began */
static uint64_t gap[3], lasts;        /* the gaps after the last three steps; how long this one's move is shown for */
static unsigned steps;
static uint64_t first_step;           /* testing: the game's own pace, with more pictures shown */
static Drawn drawn[2];                /* the balls of the frame drawn last ([now]) and the one before */
static int now, last_slot;
static uint64_t drawn_at;
static struct { int x, y, known; } laid[SLOTS];           /* where each was last laid, in HD pixels */
static int said;                      /* this table's map has no `ball` line: said once */

static int rd16(const uint8_t *ds, unsigned a) { return ds[a & 0xFFFF] | ds[(a + 1) & 0xFFFF] << 8; }

void motion_wanted(int f) { wanted = 1; fps = f; }
int motion_on(void) { return wanted; }
void motion_track(void) { tracked = 1; }

int motion_fps(int display_hz)
{
    if (!wanted) return 70;
    int f = fps == FPS_DISPLAY ? display_hz : fps;
    return f < 70 ? 70 : f > 1000 ? 1000 : f;            /* never fewer than the game draws; a display that does not say: those */
}

void motion_table(void)
{
    if ((wanted || tracked) && steps > 1)
        trace("[fps] the game took %u steps in %.2f s: %.1f a second\n", steps, (stepped_at - first_step) / 1e6,
              (steps - 1) / ((stepped_at - first_step) / 1e6));
    memset(before, 0, sizeof before);
    memset(drawn, 0, sizeof drawn);
    memset(laid, 0, sizeof laid);
    memset(gap, 0, sizeof gap);
    stepped_at = drawn_at = 0;
    steps = 0;
    lasts = STEP_US;
    now = 0; last_slot = -1;
    said = 0;
}

static Place place(const WatchMap *m, const uint8_t *ds, int i)
{
    Place p;
    p.on = rd16(ds, m->active + 2u * i);
    p.x = (int16_t)rd16(ds, m->x + 2u * i) * 128 + (int16_t)rd16(ds, m->frac_x + 2u * i);
    p.y = (int16_t)rd16(ds, m->y + 2u * i) * 128 + (int16_t)rd16(ds, m->frac_y + 2u * i);
    return p;
}

static int slots(const WatchMap *m) { return m->slots < SLOTS ? m->slots : SLOTS; }

void motion_step(const WatchMap *m, const uint8_t *ds)
{
    if ((!wanted && !tracked) || !*m->ball_fn) return;
    const uint64_t t = emu_us();
    if (steps && t - stepped_at < 1000) return;         /* steps back to back (the game catching up): one move */
    if (steps) gap[(steps - 1) % 3] = t - stepped_at;   /* the gap after the step before this one */
    lasts = steps >= 4 ? gap[steps % 3] : STEP_US;      /* this one's: as it was at this point of the last frame */
    if (lasts < 2000 || lasts > 8000) lasts = STEP_US;
    for (int i = 0; i < slots(m); i++) before[i] = place(m, ds, i);
    if (!steps) first_step = t;
    stepped_at = t;
    steps++;
}

void motion_drawn(const WatchMap *m, const uint8_t *ds, int x, int y)
{
    if ((!wanted && !tracked) || !*m->ball_fn) return;
    const uint64_t t = emu_us();
    if (t - drawn_at > 3000 || t < drawn_at) {          /* a new frame's first */
        now ^= 1;
        drawn[now].n = 0;
        last_slot = -1;
    }
    drawn_at = t;
    Drawn *d = &drawn[now];
    d->at = t;
    if (d->n == SLOTS) return;
    int slot = -1;                                      /* whose it is: the next ball that is there */
    for (int i = last_slot + 1; i < slots(m) && slot < 0; i++)
        if (rd16(ds, m->active + 2u * i) && (int16_t)rd16(ds, m->x + 2u * i) == x && (int16_t)rd16(ds, m->y + 2u * i) == y)
            slot = i;
    if (slot >= 0) last_slot = slot;
    d->b[d->n].slot = slot; d->b[d->n].x = x; d->b[d->n].y = y;
    d->b[d->n].layer = ds[m->ball_layer] == 1;
    d->n++;
}

int motion_between(int b0, int b1, uint64_t since, uint64_t dur)
{
    if (!dur || since >= dur) return b1;
    return b0 + (int)((int64_t)(b1 - b0) * (int64_t)since / (int64_t)dur);
}

int motion_settle(int at, int scale, int was, int known)
{
    const int fine = at * scale;                        /* of 128 to an HD pixel */
    if (known && abs(fine - was * 128) < 128) return was;
    return fine >= 0 ? (fine + 64) / 128 : -((-fine + 64) / 128);
}

/* Where the ball in a slot is at this moment, in 128ths of a pixel */
static void at_now(const WatchMap *m, const uint8_t *d, int s, uint64_t since, int *x, int *y)
{
    const Place p = place(m, d, s), *p0 = &before[s];
    const int moved = p0->on && abs(p.x - p0->x) <= 8 * 128 && abs(p.y - p0->y) <= 8 * 128;   /* not put there */
    *x = moved ? motion_between(p0->x, p.x, since, lasts) : p.x;
    *y = moved ? motion_between(p0->y, p.y, since, lasts) : p.y;
}

int motion_places(BallAt *o, int max)
{
    uint32_t ds, cs;
    const WatchMap *m = watch_table(&ds, &cs);
    if (!m || !*m->ball_fn) return 0;
    const uint8_t *d = g_cpu.mem + ds;
    const uint64_t t = emu_us(), since = t >= stepped_at ? t - stepped_at : 0;
    int told[SLOTS] = { 0 }, n = 0;
    for (int f = 0; f < 2; f++) {
        const Drawn *dr = &drawn[f ? now ^ 1 : now];
        /* drawn within two frames of the step last taken: the game may stand still since (paused), and it is there yet */
        if (!dr->n || (stepped_at > dr->at && stepped_at - dr->at >= FRESH_US) || (f && drawn[now].at > dr->at + FRESH_US)) continue;
        for (int i = 0; i < dr->n && n < max; i++) {
            const int s = dr->b[i].slot;
            if (s < 0 || told[s] || rd16(d, m->active + 2u * s) == 0) continue;
            told[s] = 1;
            o[n].slot = s;
            at_now(m, d, s, since, &o[n].x, &o[n].y);
            n++;
        }
    }
    return n;
}

int motion_boxes(int (*box)[4], int max)
{
    int n = 0;
    for (int f = 0; f < 2; f++)
        for (int i = 0; i < drawn[f].n && n < max; i++, n++) {
            box[n][0] = drawn[f].b[i].x - 1; box[n][1] = drawn[f].b[i].y - 1;
            box[n][2] = box[n][3] = 18;
        }
    return n;
}

int motion_balls(int scale, HdBall *a, int *na, HdBall *b, int *nb, int max, const uint8_t **cover)
{
    uint32_t ds, cs;
    const WatchMap *m = wanted ? watch_table(&ds, &cs) : NULL;
    if (m && !*m->ball_fn && !said) {                   /* a map from before --fps, or Enigma's */
        said = 1;
        fprintf(stderr, "[fps] %s's map does not say how its ball is drawn (tools/feedback_map.py writes it): "
                        "the ball where the game's picture has it\n", m->name);
    }
    if (!m || !*m->ball_fn) return 0;
    const uint8_t *d = g_cpu.mem + ds;
    const uint32_t map = (uint32_t)rd16(d, m->map) * 16;
    *cover = map && map + 320u * 400u <= 0x100000u ? g_cpu.mem + map : NULL;
    const uint64_t t = emu_us(), since = t >= stepped_at ? t - stepped_at : 0;
    int seen[SLOTS] = { 0 }, told[SLOTS] = { 0 };
    for (int f = 0; f < 2; f++) {
        const Drawn *dr = &drawn[f ? now ^ 1 : now];
        const int fresh = dr->n && t >= dr->at && t - dr->at < FRESH_US;
        HdBall *o = f ? b : a;
        int n = 0;
        for (int i = 0; i < dr->n && n < max; i++, n++) {
            const int s = dr->b[i].slot;
            o[n].x = dr->b[i].x; o[n].y = dr->b[i].y;
            o[n].lo = m->cover[dr->b[i].layer][0]; o[n].hi = m->cover[dr->b[i].layer][1];
            o[n].qx = dr->b[i].x * scale; o[n].qy = dr->b[i].y * scale;      /* where it was drawn, if no more is known */
            o[n].lay = (uint8_t)fresh;
            if (s < 0) {                                /* no slot's: once, by its place */
                for (int k = 0; f && k < *na; k++) if (a[k].x == o[n].x && a[k].y == o[n].y) o[n].lay = 0;
                continue;
            }
            const Place p = place(m, d, s);
            if (!p.on || told[s]) o[n].lay = 0;         /* gone since; or the newer frame has it */
            if (o[n].lay) told[s] = 1;
            if (!p.on) continue;
            int x, y;
            at_now(m, d, s, since, &x, &y);
            if (!seen[s]) {                             /* the same place in both frames' lists */
                laid[s].x = motion_settle(x, scale, laid[s].x, laid[s].known);
                laid[s].y = motion_settle(y, scale, laid[s].y, laid[s].known);
                laid[s].known = seen[s] = 1;
            }
            o[n].qx = laid[s].x; o[n].qy = laid[s].y;
        }
        *(f ? nb : na) = n;
    }
    for (int s = 0; s < SLOTS; s++) if (!seen[s]) laid[s].known = 0;
    return 1;
}
