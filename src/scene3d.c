/*
 * scene3d.c - a table as a 3D scene (scene3d.h): --3d.
 *
 * The game runs as ever and is all there is of a simulation: this reads
 * where its things are and says where they stand in the scene, as motion.c
 * does for a flat picture. Nothing here writes into the game, and nothing
 * here draws (gl3d.c).
 *
 * What stands on the table, and what it looks like, is built once from your
 * copy (tools/table3d.py) into work/3d/tableN.e3d, or tableN-hd.e3d with the
 * page upscaled. The page's colours are palette entries, so the table's own
 * fades and dimming come through.
 *
 * A lamp is two pictures the game puts on its page. The page's pixels where
 * lamps are, are read as they are; the ball's own picture, which passes over
 * them there, is left out. A few of those pairs are not lamps: a ball lying
 * in a hole, a slingshot's rubber, a drop target. The file says which, and
 * they are shapes here.
 *
 * The file: "EP3D", version 1, the length of what follows inflated and its
 * Adler-32 (32 bits each), then deflated, little-endian:
 *   table, w, h, scale, lamps, meshes, flippers, balls in holes, ramps, 0 (16 bits each)
 *   the page with each lamp's second picture, that with the first, and the
 *     light on the floor (w*h bytes each)
 *   the lamps: x, y, w, h (16 bits each)
 *   the floor, the tops and the ramps' floors, for each of the two pages:
 *     four bytes a pixel at the scale (scene3d.h's tex); the fourth, on the
 *     second page's floor: 255 where a lamp is and it is the page's own
 *     there, so anything else the game draws on it is shown as it is
 *   the flippers: x, y, rest, sweep (floats); the plunger: four floats
 *   the balls in holes: lamp, when (16 bits), x, y, z (floats)
 *   the ramps: four floats, n (32 bits; its top bit: four more, the lead's box), n times x, y, z
 *   the meshes: part, layer, entry, lamp, when, shine, and two of nothing (bytes),
 *     roughness, metal, coat (floats), vertices, triangles (32 bits), then
 *     eight floats a vertex and three 32-bit numbers a triangle
 */
#include "scene3d.h"
#include "motion.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define STBIDEF static
#define STB_IMAGE_STATIC
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_NO_STDIO
#ifdef __GNUC__
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#endif
#include "stb_image.h"                /* its inflate, as in hd.c */
#ifdef __GNUC__
#pragma GCC diagnostic pop
#endif

/* ---- the file ---------------------------------------------------------------- */

typedef struct { const uint8_t *p, *end; int bad; } In;

static const uint8_t *take(In *in, size_t n)
{
    static const uint8_t none[64];
    if (in->bad || (size_t)(in->end - in->p) < n) { in->bad = 1; return none; }
    const uint8_t *p = in->p;
    in->p += n;
    return p;
}
static int u16(In *in) { const uint8_t *p = take(in, 2); return p[0] | p[1] << 8; }
static uint32_t le32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint32_t u32(In *in) { return le32(take(in, 4)); }
static float f32(In *in)
{
    const uint32_t u = u32(in);
    float f;
    memcpy(&f, &u, 4);
    if (!(f > -1e5f && f < 1e5f)) { in->bad = 1; return 0; }
    return f;
}

static Scene3d *bad(Scene3d *s, uint8_t *raw, const char **why, const char *what)
{
    if (why) *why = what;
    if (s) { s->raw = raw; scene3d_close(s); }
    else free(raw);
    return NULL;
}

Scene3d *scene3d_open(const uint8_t *file, size_t len, const char **why)
{
    static const char damaged[] = "a damaged 3D table";
    if (len < 16 || memcmp(file, "EP3D", 4)) return bad(NULL, NULL, why, "not a 3D table");
    if (le32(file + 4) != 1) return bad(NULL, NULL, why, "a 3D table of another version: build it again (tools/table3d.py)");
    const uint32_t want = le32(file + 8);
    int got = 0;
    uint8_t *raw = want < 256u << 20 && len < 256u << 20
        ? (uint8_t *)stbi_zlib_decode_malloc_guesssize((const char *)file + 16, (int)(len - 16), (int)want, &got) : NULL;
    if (!raw || (uint32_t)got != want) return bad(NULL, raw, why, damaged);
    uint32_t a = 1, b = 0;
    for (uint32_t i = 0; i < want; ) {
        const uint32_t stop = want - i > 5552 ? i + 5552 : want;
        for (; i < stop; i++) { a += raw[i]; b += a; }
        a %= 65521; b %= 65521;
    }
    if ((b << 16 | a) != le32(file + 12)) return bad(NULL, raw, why, damaged);
    In in = { raw, raw + want, 0 };
    Scene3d *s = calloc(1, sizeof *s);
    if (!s) return bad(NULL, raw, why, "no memory");
    s->table = u16(&in); s->w = u16(&in); s->h = u16(&in); s->s = u16(&in);
    s->nlamps = u16(&in); s->nmesh = u16(&in); s->nflip = u16(&in); s->nhole = u16(&in); s->nramp = u16(&in); u16(&in);
    if (in.bad || s->w < 8 || s->w > 320 || s->h < 8 || s->h > 400 || s->s < 1 || s->s > 8 || s->nlamps > WATCH_LAMPS
        || s->nmesh < 1 || s->nmesh > 256 || s->nflip > S3_FLIPS || s->nhole > S3_BALLS || s->nramp > S3_RAMPMAX)
        return bad(s, raw, why, damaged);
    const size_t area = (size_t)s->w * s->h, big = area * s->s * s->s * 4;
    s->page[0] = take(&in, area); s->page[1] = take(&in, area); s->ao = take(&in, area);
    s->lamp = calloc((size_t)s->nlamps + 1, sizeof *s->lamp);
    s->mesh = calloc((size_t)s->nmesh, sizeof *s->mesh);
    s->flip = calloc((size_t)s->nflip + 1, sizeof *s->flip);
    s->hole = calloc((size_t)s->nhole + 1, sizeof *s->hole);
    if (!s->lamp || !s->mesh || !s->flip || !s->hole) return bad(s, raw, why, "no memory");
    for (int i = 0; i < s->nlamps; i++) {
        for (int k = 0; k < 4; k++) s->lamp[i][k] = (uint16_t)u16(&in);
        if (s->lamp[i][0] + s->lamp[i][2] > s->w || s->lamp[i][1] + s->lamp[i][3] > s->h) return bad(s, raw, why, damaged);
    }
    for (int k = 0; k < 2; k++) for (int l = 0; l < S3_LAYERS; l++) s->tex[k][l] = take(&in, big);
    for (int i = 0; i < s->nflip; i++) for (int k = 0; k < 4; k++) s->flip[i][k] = f32(&in);
    for (int k = 0; k < 4; k++) s->plunger[k] = f32(&in);
    for (int i = 0; i < s->nhole; i++) {
        s->hole[i].lamp = u16(&in); s->hole[i].when = u16(&in);
        for (int k = 0; k < 3; k++) s->hole[i].at[k] = f32(&in);
        if (s->hole[i].lamp >= s->nlamps) return bad(s, raw, why, damaged);
    }
    for (int i = 0; i < s->nramp; i++) {
        S3Ramp *r = &s->ramp[i];
        for (int k = 0; k < 4; k++) r->enter[k] = f32(&in);
        uint32_t n = u32(&in);
        for (int k = 0; k < 4; k++) r->lead[k] = n & 0x80000000u ? f32(&in) : 0;
        n &= 0x7FFFFFFFu;
        if (in.bad || n < 2 || n > 10000) return bad(s, raw, why, damaged);
        float *p = malloc(n * 12);
        if (!p) return bad(s, raw, why, "no memory");
        r->p = p; r->n = (int)n;
        for (uint32_t k = 0; k < 3 * n; k++) p[k] = f32(&in);
    }
    const uint8_t *const at = in.p;                     /* the meshes: counted, then read */
    for (int pass = 0; pass < 2; pass++) {
        in.p = at;
        uint32_t nv = 0, ni = 0;
        for (int i = 0; i < s->nmesh; i++) {
            S3Mesh *m = &s->mesh[i];
            const uint8_t *b5 = take(&in, 8);
            m->part = b5[0]; m->layer = b5[1]; m->entry = b5[2]; m->lamp = b5[3]; m->when = b5[4]; m->shine = b5[5];
            m->rough = f32(&in); m->metal = f32(&in); m->coat = f32(&in);
            const uint32_t v = u32(&in), f = u32(&in);
            if (in.bad || v > 4000000 || f > 4000000 || (m->layer >= S3_LAYERS && m->layer != S3_NONE)
                || (m->lamp != 255 && m->lamp >= s->nlamps)
                || (m->part != S3_FIXED && m->part != S3_PLUNGER && (m->part < S3_FLIP || m->part >= S3_FLIP + s->nflip)))
                return bad(s, raw, why, damaged);
            m->first = ni; m->count = 3 * f;
            if (!pass) { take(&in, 32 * (size_t)v); take(&in, 12 * (size_t)f); if (in.bad) return bad(s, raw, why, damaged); }
            else {
                for (uint32_t k = 0; k < 8 * v; k++) s->v[8 * (size_t)nv + k] = f32(&in);
                for (uint32_t k = 0; k < 3 * f; k++) {
                    const uint32_t q = u32(&in);
                    if (q >= v) return bad(s, raw, why, damaged);
                    s->idx[ni + k] = nv + q;
                }
            }
            nv += v; ni += 3 * f;
        }
        if (!pass) {
            s->nv = nv; s->ni = ni;
            s->v = malloc(32 * (size_t)nv + 4); s->idx = malloc(4 * (size_t)ni + 4);
            if (!s->v || !s->idx) return bad(s, raw, why, "no memory");
        }
    }
    if (in.bad || in.p != in.end) return bad(s, raw, why, damaged);
    s->raw = raw;
    return s;
}

void scene3d_close(Scene3d *s)
{
    if (!s) return;
    for (int i = 0; i < S3_RAMPMAX; i++) free((void *)s->ramp[i].p);
    free(s->lamp); free(s->mesh); free(s->flip); free(s->hole); free(s->v); free(s->idx); free(s->raw);
    free(s);
}

/* ---- how high a ball is ---------------------------------------------------------- */

float scene3d_ramp_z(const Scene3d *s, int ramp, float x, float y, float *off)
{
    const S3Ramp *r = &s->ramp[ramp];
    float best = 1e9f, z = 0;
    for (int i = 0; i + 1 < r->n; i++) {
        const float *a = r->p + 3 * i, *b = a + 3;
        const float dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy;
        float t = l > 0 ? ((x - a[0]) * dx + (y - a[1]) * dy) / l : 0;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        const float ex = x - a[0] - t * dx, ey = y - a[1] - t * dy, d = ex * ex + ey * ey;
        if (d < best) { best = d; z = a[2] + t * (b[2] - a[2]); }
    }
    if (off) *off = sqrtf(best);
    return z;
}

/* A ball is 27 mm and 15 pixels: 9.8 m/s2 is this many pixels/s2 */
#define FALL 5400.0f
#define ASTRAY 10.0f                  /* pixels off its ramp's middle, */
#define LEVEL 4.0f                    /* and another's floor within this of its own: a junction, no crossing over it */

void scene3d_height(const Scene3d *s, S3Height *t, float x, float y, int on_ramps, float dt)
{
    if (on_ramps && s->nramp) {
        if (t->ramp < 0) {                              /* it got on one here: that one's door, else the nearest */
            float best = 1e9f;
            for (int i = 0; i < s->nramp; i++) {
                const float *e = s->ramp[i].enter;
                float d;
                scene3d_ramp_z(s, i, x, y, &d);
                if (!(x >= e[0] && y >= e[1] && x <= e[2] && y <= e[3])) d += 1000;
                if (d < best) { best = d; t->ramp = i; }
            }
        }
        float off;
        t->z = scene3d_ramp_z(s, t->ramp, x, y, &off);
        for (int i = 0; i < s->nramp && off > ASTRAY; i++) {   /* where two meet it may leave by the other (table 2) */
            float d;
            const float z = scene3d_ramp_z(s, i, x, y, &d);
            if (d < off && fabsf(z - t->z) < LEVEL) { t->ramp = i; t->z = z; off = d; }
        }
        t->vz = 0;
        return;
    }
    t->ramp = -1;
    for (int i = 0; i < s->nramp; i++) {                /* up a raised floor, not yet (or no longer) on the ramps */
        const float *e = s->ramp[i].lead;
        float off;
        if (!(x >= e[0] && y >= e[1] && x < e[2] && y < e[3])) continue;
        const float z = scene3d_ramp_z(s, i, x, y, &off);
        if (off > ASTRAY) continue;
        t->z = z; t->vz = 0;
        return;
    }
    if (t->z <= 0) { t->z = t->vz = 0; return; }
    t->vz -= FALL * dt;
    t->z += t->vz * dt;
    if (t->z <= 0) t->z = t->vz = 0;
}

/* ---- the lamps' pixels -------------------------------------------------------------- */

void scene3d_see_first(const Scene3d *s, uint8_t *seen)
{
    for (size_t o = 0; o < (size_t)s->w * s->h; o++) { seen[2 * o] = s->page[1][o]; seen[2 * o + 1] = S3_SEEN_FIRST; }
}

static int covered(const int (*box)[4], int n, int x, int y)
{
    for (int k = 0; k < n; k++)
        if (x >= box[k][0] && x < box[k][0] + box[k][2] && y >= box[k][1] && y < box[k][1] + box[k][3]) return 1;
    return 0;
}

/* in another lamp than the i-th too: the texts on the monitor */
static int shared(const Scene3d *s, int i, int x, int y)
{
    for (int k = 0; k < s->nlamps; k++) {
        const uint16_t *l = s->lamp[k];
        if (k != i && x >= l[0] && x < l[0] + l[2] && y >= l[1] && y < l[1] + l[3]) return 1;
    }
    return 0;
}

int scene3d_see(const Scene3d *s, const uint8_t *page, const int (*box)[4], int n, uint8_t *seen, uint8_t *lamp)
{
    int changed = 0;
    for (int i = 0; i < s->nlamps; i++) {
        const uint16_t *l = s->lamp[i];
        int first = 0, second = 0;
        for (int y = l[1]; y < l[1] + l[3]; y++)
            for (int x = l[0]; x < l[0] + l[2]; x++) {
                if (covered(box, n, x, y)) continue;
                const size_t o = (size_t)y * s->w + x;
                const uint8_t v = page[o];
                const uint8_t a = s->page[0][o], b = s->page[1][o];
                if (a != b) { first += v == b; second += v == a; }
                else if (v == a) { seen[2 * o] = v; continue; }     /* goes with the lamp, below */
                const uint8_t which = v == b ? S3_SEEN_FIRST : v == a ? S3_SEEN_SECOND : S3_SEEN_ITSELF;
                if (seen[2 * o] != v || seen[2 * o + 1] != which) { seen[2 * o] = v; seen[2 * o + 1] = which; changed = 1; }
            }
        if (first > 2 * second) lamp[i] = 1;
        else if (second > 2 * first) lamp[i] = 0;
        const uint8_t which = lamp[i] ? S3_SEEN_FIRST : S3_SEEN_SECOND;
        for (int y = l[1]; y < l[1] + l[3]; y++)
            for (int x = l[0]; x < l[0] + l[2]; x++) {
                const size_t o = (size_t)y * s->w + x;
                const uint8_t v = s->page[lamp[i]][o];
                if (s->page[0][o] == s->page[1][o] ? seen[2 * o] == v && seen[2 * o + 1] != which
                    : first + second && (seen[2 * o] != v || seen[2 * o + 1] != which) && covered(box, n, x, y) && !shared(s, i, x, y)) {
                    seen[2 * o] = v; seen[2 * o + 1] = which; changed = 1;   /* under a ball: as the rest of its lamp */
                }
            }
    }
    return changed;
}

/* ---- the running table ----------------------------------------------------------- */

static int wanted, want_hd;
static Scene3d *cur;
static Scene3d *kept;                 /* a table that has ended, its last picture still shown */
static int holding;
static S3Height high[S3_BALLS];
static uint64_t stepped_at;
static uint8_t seen[2 * 320 * 400], lamps[WATCH_LAMPS];
static unsigned seen_n;
static int pulled = -1;

void scene3d_wanted(int hd) { wanted = 1; want_hd = hd; }
void scene3d_plunger(int pos) { pulled = pos; }

static Scene3d *load(const char *dir, const char *under, int n, const char *kind, char *path, size_t room, const char **why)
{
    snprintf(path, room, "%s/%s/table%d%s.e3d", dir, under, n, kind);
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    const long len = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = len > 0 && len < 256L << 20 ? malloc((size_t)len) : NULL;
    Scene3d *s = NULL;
    *why = "it could not be read";
    if (buf && fread(buf, 1, (size_t)len, f) == (size_t)len) s = scene3d_open(buf, (size_t)len, why);
    fclose(f);
    free(buf);
    if (s && s->table != n) { *why = "another table's"; scene3d_close(s); s = NULL; }
    if (!s) fprintf(stderr, "[3d] %s: %s\n", path, *why);
    return s;
}

void scene3d_table(const LiftedImage *img)
{
    if (holding && cur && !kept) kept = cur;
    else scene3d_close(cur);
    cur = NULL;
    for (int i = 0; i < S3_BALLS; i++) high[i] = (S3Height){ -1, 0, 0 };
    stepped_at = 0;
    if (!wanted || !img || strncmp(img->name, "ep", 2)) return;
    const int n = atoi(img->name + 2);
    if (n < 1 || n > 13) return;
    char path[600] = "";
    const char *why = NULL;
    for (int k = want_hd ? 0 : 1; k < 2 && !cur; k++) {   /* the save folder's first (a cabinet's, built elsewhere) */
        cur = load(g_opt.savedir ? g_opt.savedir : "saves", "3d", n, k ? "" : "-hd", path, sizeof path, &why);
        if (!cur) cur = load("work", "3d", n, k ? "" : "-hd", path, sizeof path, &why);
    }
    if (!cur) {
        fprintf(stderr, "[3d] no 3D scene for table %d (tools/table3d.py %d): the game's own picture\n", n, n);
        return;
    }
    fprintf(stderr, "[3d] table %d: %s, %u triangles, page %dx%d\n", n, path, cur->ni / 3, cur->w * cur->s, cur->h * cur->s);
    scene3d_see_first(cur, seen);
    memset(lamps, 1, sizeof lamps);
    seen_n++;
}

static int rd16(const uint8_t *ds, unsigned a) { return ds[a & 0xFFFF] | ds[(a + 1) & 0xFFFF] << 8; }

/* A ball's x, y are its picture's corner */
#define MID_X 7.5f
#define MID_Y 7.0f

void scene3d_step(const WatchMap *m, const uint8_t *ds)
{
    if (!cur) return;
    const uint64_t t = emu_us();
    const float dt = stepped_at && t > stepped_at && t - stepped_at < 50000 ? (t - stepped_at) / 1e6f : 0;
    stepped_at = t;
    for (int i = 0; i < m->slots && i < S3_BALLS; i++) {
        if (rd16(ds, m->active + 2u * i) != 1) { high[i] = (S3Height){ -1, 0, 0 }; continue; }
        scene3d_height(cur, &high[i], (int16_t)rd16(ds, m->x + 2u * i) + MID_X, (int16_t)rd16(ds, m->y + 2u * i) + MID_Y,
                       m->layer && ds[(uint16_t)(m->layer - WATCH_LAYERS + 2 * i)] == 1, dt);
    }
}

void scene3d_hold(Pose3d *p, int on)
{
    static uint8_t its[sizeof seen];
    if (on) {
        if (p->seen == seen) { memcpy(its, seen, sizeof its); p->seen = its; }
    } else { scene3d_close(kept); kept = NULL; }
    holding = on;
}

#define FLIP_STATES 9                 /* a flipper's place in the game: this at rest, 0 fully up */

const Scene3d *scene3d_now(Pose3d *p)
{
    static uint8_t page[320 * 400];
    int w, h;
    uint32_t ds, cs;
    if (!cur || !vga_page_bytes(page, &w, &h, p->pal, 0) || w != cur->w || h != cur->h) return NULL;
    memset(p->flip, 0, sizeof p->flip);
    p->nballs = 0;
    p->pull = 0;
    int box[2 * MOTION_BALLS][4], n = 0;
    const WatchMap *m = watch_table(&ds, &cs);
    if (m) {
        const uint8_t *d = g_cpu.mem + ds;
        for (int i = 0; i < cur->nflip; i++) {
            const int at = rd16(d, i & 1 ? m->flip_r : m->flip_l);
            p->flip[i] = cur->flip[i][2] + cur->flip[i][3] * (at > FLIP_STATES ? 0 : FLIP_STATES - at) / FLIP_STATES;
        }
        if (m->pull) p->pull = (float)((int16_t)rd16(d, m->pull) >> m->pull_shift);
        BallAt b[MOTION_BALLS];
        const int nb = motion_places(b, MOTION_BALLS);
        for (int i = 0; i < nb; i++) {
            const float *z = b[i].slot >= 0 && b[i].slot < S3_BALLS ? &high[b[i].slot].z : NULL;
            float *o = p->ball[p->nballs++];
            o[0] = b[i].x / 128.0f + MID_X; o[1] = b[i].y / 128.0f + MID_Y;
            o[2] = (z ? high[b[i].slot].ramp >= 0 ? scene3d_ramp_z(cur, high[b[i].slot].ramp, o[0], o[1], NULL) : *z : 0) + S3_BALL_R;
        }
        n = motion_boxes(box, 2 * MOTION_BALLS);
        for (int i = 0; !*m->ball_fn && i < m->slots && i < S3_BALLS && n < 2 * MOTION_BALLS; i++) {
            if (rd16(d, m->active + 2u * i) != 1) continue;     /* Enigma paints its marble into the page: */
            const int x = (int16_t)rd16(d, m->x + 2u * i), y = (int16_t)rd16(d, m->y + 2u * i);     /* by the game's */
            float *o = p->ball[p->nballs++];                    /* own places, and its pixels not the floor's */
            o[0] = x + MID_X; o[1] = y + MID_Y; o[2] = high[i].z + S3_BALL_R;
            box[n][0] = x - 2; box[n][1] = y - 2; box[n][2] = box[n][3] = 19; n++;
        }
    }
    if (pulled >= 0 && pulled * cur->plunger[3] / 1000 > p->pull) p->pull = pulled * cur->plunger[3] / 1000;
    p->pull = p->pull < 0 ? 0 : p->pull > cur->plunger[3] ? cur->plunger[3] : p->pull;
    seen_n += (unsigned)scene3d_see(cur, page, (const int (*)[4])box, n, seen, lamps);
    memcpy(p->lamp, lamps, sizeof lamps);
    for (int i = 0; i < cur->nhole; i++)
        if (lamps[cur->hole[i].lamp] == cur->hole[i].when) memcpy(p->ball[p->nballs++], cur->hole[i].at, 12);
    p->seen = seen;
    p->seen_n = seen_n;
    return cur;
}
