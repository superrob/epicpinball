/*
 * hd.c - a table's page at four times its size.
 *
 * Nothing is upscaled here. tools/hd_tables.py does that once, from your
 * copy of the game, and leaves work/hd/tableN.hd (one in the save folder's
 * hd/ is taken first): the table's page with
 * every lamp out and with every lamp lit, each as the game has it (a byte a
 * pixel) and four times the size. This shows them.
 *
 * The rule, which keeps the picture the game's: an HD pixel is shown only
 * where the page's byte in video memory is the byte it was made from. A
 * pixel as the lamps-out page has it shows that page's HD; one as the lit
 * page has it, the lit page's; a flipper on its way, as the picture of it
 * the page is most like (the file has each); the plunger and the ball, which
 * move over the page, as below; anything else -- a message the table writes
 * on itself -- shows as the game drew it, each pixel four times. So with HD
 * pages that are only the game's pixels
 * four times (hd_tables.py --scaler nearest) the picture is the game's own,
 * byte for byte, whatever it does: that is the test (tests/selftest.c,
 * tools/conformance.py).
 *
 * The plunger is one picture (a spring, a rod) that the game moves down its
 * window a pixel at a time, over the lane. The file has the window with it
 * pulled right back, and the picture with how much of each HD pixel is its
 * own; the page says how far down it is (the place every pixel fits best),
 * and it is laid over the lane there. With a cabinet's plunger (hd_plunger)
 * it is laid where the sensor is instead, in HD pixels: the game draws it
 * only while a ball waits in the lane, and a pixel a frame. And further: a
 * sensor pulled right back takes it all the way down its window, where the
 * game's own full pull stops short on most tables (the file says how far,
 * and has the lane to there). Only what is drawn: the launch is plunger.c's,
 * as strong as ever. That is the one place the picture is not the game's,
 * and only while the sensor is pulled.
 *
 * The ball is found on the page: its picture, as the table's program has
 * it, at a place where enough of it is there and is not the page's own. Its
 * HD picture is laid over what is under it (a pixel of it that something
 * else is drawn over is left to that).
 *
 * The game changes its palette in play: table 1 dims between balls, every
 * table fades in. An HD pixel is not a colour but a mix of two palette
 * entries (the weight in eighths), so it goes through the palette as it is
 * and fades with the table. Only what changed is redrawn, and the host is
 * told where (hd_changed), so it uploads that much: the pixels whose bytes
 * changed, and when the palette did, the parts of the page that use the
 * entries that changed (a lamp's flashing colour is a few cells; a fade is
 * every entry and the whole picture, some 4 ms a frame while it lasts).
 *
 * With --fps (motion.c) the ball is not shown where the page has it but
 * where it is at that moment: the game moves it three times for each picture
 * it draws, and finer than a pixel. The balls the game drew are given
 * (hd_balls): the page's own are left out of the picture, as what is under
 * them, and the HD ball laid at its place in HD pixels, less the pixels the
 * game's own rule hides there (the collision map's covering colours: a ramp
 * over the ball). What a laid ball is over is drawn again before the next
 * picture. A ball at the place the page has it is the picture without --fps;
 * and where the page is between two of the game's pictures (the old ball
 * wiped, the new one half drawn) the ball is whole all the same.
 *
 * A lamp's rectangle is lit when more of it is as its lit picture than as
 * its unlit one. That only chooses between the two HD pages where both
 * have the same byte; where they differ the byte itself says which.
 */
#include "hd.h"
#include "machine.h"
#include "motion.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* stb_image's inflate, a copy of our own: backbox.c has the pictures' */
#define STB_IMAGE_STATIC
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_NO_STDIO
#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#endif
#include "stb_image.h"
#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif

#define CELL 16                       /* the grid changes are kept on, in page pixels */
#define STEPS 8                       /* a mix's weight, in these */
#define PARTS 15                      /* flippers a table can have here, and pictures of one */
#define MARKS 5                       /* pixels of the ball it is looked for by */
#define BALLS 8                       /* on the page at once */
#define PULL_FROM 20                  /* a cabinet's plunger is pulled from here, of 1000: under it, it is at rest */
#define PULL_BAND 100                 /* and to here the game takes it to be at rest (plunger.c's BAND) */

/* A flipper: where it is on the page, which pixels are its own (and the two
 * round them), and each picture of it on its way: the page there, and that
 * four times the size */
typedef struct {
    int x, y, w, h, n, now;           /* now: the picture the page shows, from 1; 0 at rest */
    uint8_t *mask, *ref[PARTS];
    uint16_t *code[PARTS];
} Part;

/* The plunger: its window on the page; the window with it pulled right back
 * (under), and with it at rest (pic: solid says which pixels are its own);
 * those two at the scale, and how much of each HD pixel of the second is the
 * plunger's (of 255) */
typedef struct {
    int x, y, w, h, max, full;        /* the furthest the game pulls it, and a cabinet's plunger, in page pixels */
    uint8_t *under, *pic, *solid, *alpha;
    uint16_t *ucode, *code;
    int now;                          /* how far down the page has it; -1: as the table's own page */
    int show;                         /* how far down it is drawn, in HD pixels; -1: not by this */
} Lane;

/* The ball: its picture (0 where it has none, and a pixel of that all
 * round), that at the scale, and how much of each HD pixel is the ball's */
typedef struct {
    int w, h, n;                      /* n: pixels of its own */
    uint8_t *pic, *alpha, *any;       /* any: a pixel some of whose HD pixels are */
    uint16_t *code;
    int mark[MARKS][2];
} Ball;

struct Hd {
    int w, h, s;                      /* the page, and the scale */
    int nlamps;
    uint8_t *base, *lit;              /* the page with the lamps out, and lit */
    uint16_t *lamps;                  /* x, y, w, h each */
    uint32_t nmix;
    uint8_t *mix;                     /* entry, entry, weight of the second, 0 */
    uint16_t *code[2];                /* (w*s) x (h*s) each: which mix */

    uint32_t *rgb, lut[256];          /* the mixes and the entries through the palette as it is */
    uint8_t pal[768];
    int vivid, drawn;
    uint8_t *inlit;                   /* in a lit lamp's rectangle */
    uint32_t *shown;                  /* each page pixel as drawn: which page << 8, 0x200 | the game's byte, 0x400 | a
                                       * flipper's picture, 0x8000 | the plunger that far down; and << 16 the ball's
                                       * pixel over it, from 1 */
    int rows;                         /* rows under the page */
    uint32_t *under;                  /* as last drawn */
    uint32_t *out;
    int cw, ch, all;                  /* the grid of changes */
    uint8_t *cell;
    uint32_t *uses;                   /* each cell of the page: the palette entries its pixels can show, 256 bits */
    int nparts;
    Part part[PARTS];
    uint8_t *inpart;                  /* each page pixel: the flipper it is one of, from 1 */
    Lane *lane;
    Ball *ball;
    uint16_t *onball;                 /* each page pixel: the pixel of a ball's picture that is over it, from 1 */
    uint8_t *isball;                  /* and that the page has the ball's own byte there */
    int pull;                         /* a cabinet's plunger: 0 to 1000 pulled, or -1 */
    uint32_t lane_uses[8], ball_uses[8];   /* the palette entries each can show */

    /* --fps: the balls the game drew, laid where they are now */
    int motion;                       /* on: the page's own balls are left out */
    HdBall given[2][BALLS];           /* those of the frame drawn last, and of the one before */
    int ngiven[2], set;               /* set: the one of the two the page has */
    uint8_t there[BALLS];             /* of that one: the page has this ball */
    const uint8_t *cover;             /* the collision map, the page's size */
    uint32_t *relaid;                 /* the page pixels a laid ball is over: drawn again first */
    int nrelaid, maxrelaid;
    uint8_t *last;                    /* what the picture was last worked out from: the page, */
    HdBall last_given[2][BALLS];      /* the balls */
    int last_n[2], last_pull, scanned;   /* and the plunger */
    unsigned long counts[4];
};

static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }
static uint32_t rd32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }

void hd_close(Hd *h)
{
    if (!h) return;
    free(h->base); free(h->lit); free(h->lamps); free(h->mix); free(h->code[0]); free(h->code[1]);
    free(h->rgb); free(h->inlit); free(h->shown); free(h->under); free(h->out); free(h->cell); free(h->uses);
    for (int i = 0; i < PARTS; i++) {
        free(h->part[i].mask);
        for (int k = 0; k < PARTS; k++) { free(h->part[i].ref[k]); free(h->part[i].code[k]); }
    }
    free(h->inpart); free(h->onball); free(h->isball); free(h->relaid); free(h->last);
    if (h->lane) {
        free(h->lane->under); free(h->lane->pic); free(h->lane->solid); free(h->lane->alpha);
        free(h->lane->ucode); free(h->lane->code);
        free(h->lane);
    }
    if (h->ball) {
        free(h->ball->pic); free(h->ball->alpha); free(h->ball->any); free(h->ball->code);
        free(h->ball);
    }
    free(h);
}

static Hd *bad(Hd *h, char *raw, const char **why, const char *what)
{
    hd_close(h); free(raw);
    if (why) *why = what;
    return NULL;
}

/* An HD picture's pixels: which mix each is */
static uint16_t *codes(const Hd *h, const uint8_t **p, const uint8_t *end, size_t n)
{
    if ((size_t)(end - *p) < 2 * n) return NULL;
    uint16_t *c = malloc(2 * n + 2);
    for (size_t i = 0; c && i < n; i++, *p += 2)
        if ((c[i] = rd16(*p)) >= h->nmix) { free(c); return NULL; }
    return c;
}

static uint8_t *bytes(const uint8_t **p, const uint8_t *end, size_t n)
{
    if ((size_t)(end - *p) < n) return NULL;
    uint8_t *b = malloc(n + 1);
    if (b) memcpy(b, *p, n);
    *p += n;
    return b;
}

/* "EPHD", version 4, the length of what follows inflated; then deflated:
 * w, h, scale, lamps (16 bits each), mixes (32); the lamps-out page and the
 * lit one, w*h bytes each; the lamps' rectangles; the mixes, four bytes
 * each; the two HD pages, 16 bits a pixel; the flippers (16 bits), each x,
 * y, w, h, pictures (16 bits each), its mask (w*h bytes), and each picture
 * as the page there (w*h bytes) and that at the scale (16 bits a pixel);
 * the plungers (16 bits: 0 or 1), x, y, w, h, the game's furthest pull and
 * a cabinet's (16 bits each), the window pulled back, at rest, and which pixels of that are the
 * plunger's (w*h bytes each), the first two at the scale (16 bits a pixel)
 * and how much of each of the second's HD pixels is its own (a byte); the
 * balls (0 or 1), w, h, the picture (w*h bytes), that at the scale and how
 * much of each HD pixel is its own. Little-endian. */
Hd *hd_open(const uint8_t *file, size_t len, const char **why)
{
    if (len < 12 || memcmp(file, "EPHD", 4)) return bad(NULL, NULL, why, "not an HD page");
    if (rd32(file + 4) != 4) return bad(NULL, NULL, why, "an HD page of another version: build it again (tools/hd_tables.py)");
    const uint32_t want = rd32(file + 8);
    int got = 0;
    char *raw = want < 64u << 20 ? stbi_zlib_decode_malloc_guesssize((const char *)file + 12, (int)(len - 12), (int)want, &got) : NULL;
    if (!raw || (uint32_t)got != want || want < 12) return bad(NULL, raw, why, "a damaged HD page");
    const uint8_t *p = (const uint8_t *)raw;
    Hd *h = calloc(1, sizeof *h);
    if (!h) return bad(NULL, raw, why, "no memory");
    h->w = rd16(p); h->h = rd16(p + 2); h->s = rd16(p + 4); h->nlamps = rd16(p + 6); h->nmix = rd32(p + 8);
    p += 12;
    const size_t page = (size_t)h->w * h->h, big = page * h->s * h->s;
    const uint8_t *const end = (const uint8_t *)raw + want;
    if (h->w < 8 || h->w > 320 || h->h < 8 || h->h > 400 || h->s < 1 || h->s > 8 || !h->nmix || h->nmix > 0xFFFF
        || want < 12 + 2 * page + 8u * h->nlamps + 4u * h->nmix + 4 * big + 2)
        return bad(h, raw, why, "a damaged HD page");
    h->base = malloc(page); h->lit = malloc(page); h->lamps = malloc(8u * h->nlamps + 1); h->mix = malloc(4u * h->nmix);
    h->code[0] = malloc(2 * big); h->code[1] = malloc(2 * big);
    h->rgb = malloc(4u * h->nmix); h->inlit = malloc(page); h->shown = malloc(4 * page); h->inpart = calloc(page, 1);
    h->onball = calloc(page, 2); h->isball = calloc(page, 1); h->last = malloc(page);
    h->cw = (h->w + CELL - 1) / CELL;
    h->pull = -1;
    if (!h->base || !h->lit || !h->lamps || !h->mix || !h->code[0] || !h->code[1] || !h->rgb || !h->inlit || !h->shown || !h->inpart
        || !h->onball || !h->isball || !h->last)
        return bad(h, raw, why, "no memory");
    memcpy(h->base, p, page); p += page;
    memcpy(h->lit, p, page); p += page;
    for (int i = 0; i < h->nlamps * 4; i++, p += 2) h->lamps[i] = rd16(p);
    memcpy(h->mix, p, 4u * h->nmix); p += 4u * h->nmix;
    for (int k = 0; k < 2; k++)
        for (size_t i = 0; i < big; i++, p += 2)
            if ((h->code[k][i] = rd16(p)) >= h->nmix) return bad(h, raw, why, "a damaged HD page");
    for (int i = 0; i < h->nlamps; i++) {
        const uint16_t *l = h->lamps + 4 * i;
        if (l[0] + l[2] > h->w || l[1] + l[3] > h->h) return bad(h, raw, why, "a damaged HD page");
    }
    for (uint32_t i = 0; i < h->nmix; i++) if (h->mix[4 * i + 2] > STEPS) return bad(h, raw, why, "a damaged HD page");
    h->nparts = rd16(p); p += 2;
    if (h->nparts > PARTS) return bad(h, raw, why, "a damaged HD page");
    for (int g = 0; g < h->nparts; g++) {
        Part *t = &h->part[g];
        if (end - p < 10) return bad(h, raw, why, "a damaged HD page");
        t->x = rd16(p); t->y = rd16(p + 2); t->w = rd16(p + 4); t->h = rd16(p + 6); t->n = rd16(p + 8);
        p += 10;
        const size_t area = (size_t)t->w * t->h, hd = area * h->s * h->s;
        if (!t->w || !t->h || t->x + t->w > h->w || t->y + t->h > h->h || t->n < 1 || t->n > PARTS
            || (size_t)(end - p) < area + t->n * (area + 2 * hd))
            return bad(h, raw, why, "a damaged HD page");
        if (!(t->mask = malloc(area))) return bad(h, raw, why, "no memory");
        memcpy(t->mask, p, area); p += area;
        for (int k = 0; k < t->n; k++) {
            t->ref[k] = malloc(area); t->code[k] = malloc(2 * hd);
            if (!t->ref[k] || !t->code[k]) return bad(h, raw, why, "no memory");
            memcpy(t->ref[k], p, area); p += area;
            for (size_t i = 0; i < hd; i++, p += 2)
                if ((t->code[k][i] = rd16(p)) >= h->nmix) return bad(h, raw, why, "a damaged HD page");
        }
        for (int y = 0; y < t->h; y++)
            for (int x = 0; x < t->w; x++)
                if (t->mask[y * t->w + x]) h->inpart[(size_t)(t->y + y) * h->w + t->x + x] = (uint8_t)(g + 1);
    }
    if (end - p < 2 || rd16(p) > 1) return bad(h, raw, why, "a damaged HD page");
    if (rd16(p)) {                                      /* the plunger */
        Lane *l = h->lane = calloc(1, sizeof *l);
        if (!l || end - p < 14) return bad(h, raw, why, "a damaged HD page");
        l->x = rd16(p + 2); l->y = rd16(p + 4); l->w = rd16(p + 6); l->h = rd16(p + 8); l->max = rd16(p + 10); l->full = rd16(p + 12);
        p += 14;
        if (!l->w || !l->h || l->x + l->w > h->w || l->y + l->h > h->h || l->max >= l->h || l->full < l->max || l->full > l->h
            || l->full * h->s >= 0x8000)
            return bad(h, raw, why, "a damaged HD page");
        const size_t area = (size_t)l->w * l->h, hd = area * h->s * h->s;
        l->under = bytes(&p, end, area); l->pic = bytes(&p, end, area); l->solid = bytes(&p, end, area);
        l->ucode = codes(h, &p, end, hd); l->code = codes(h, &p, end, hd); l->alpha = bytes(&p, end, hd);
        if (!l->under || !l->pic || !l->solid || !l->ucode || !l->code || !l->alpha) return bad(h, raw, why, "a damaged HD page");
        l->now = l->show = -1;
    } else p += 2;
    if (end - p < 2 || rd16(p) > 1) return bad(h, raw, why, "a damaged HD page");
    if (rd16(p)) {                                      /* the ball */
        Ball *b = h->ball = calloc(1, sizeof *b);
        if (!b || end - p < 6) return bad(h, raw, why, "a damaged HD page");
        b->w = rd16(p + 2); b->h = rd16(p + 4);
        p += 6;
        if (b->w < 3 || b->h < 3 || b->w > 40 || b->h > 40) return bad(h, raw, why, "a damaged HD page");
        const size_t area = (size_t)b->w * b->h, hd = area * h->s * h->s;
        b->pic = bytes(&p, end, area); b->code = codes(h, &p, end, hd); b->alpha = bytes(&p, end, hd);
        b->any = calloc(area, 1);
        if (!b->pic || !b->code || !b->alpha || !b->any) return bad(h, raw, why, "a damaged HD page");
        for (int y = 0; y < b->h; y++)
            for (int x = 0; x < b->w; x++) {
                b->n += b->pic[y * b->w + x] != 0;
                for (int j = 0; j < h->s; j++)
                    for (int i = 0; i < h->s; i++)
                        if (b->alpha[(size_t)(y * h->s + j) * b->w * h->s + x * h->s + i]) b->any[y * b->w + x] = 1;
            }
        if (!b->n) return bad(h, raw, why, "a damaged HD page");
        h->maxrelaid = BALLS * (b->w + 1) * (b->h + 1);
        if (!(h->relaid = malloc(4 * (size_t)h->maxrelaid))) return bad(h, raw, why, "no memory");
        /* looked for by its middle and four pixels round it, each the pixel of its own nearest there */
        static const int at[MARKS][2] = { { 2, 2 }, { 1, 1 }, { 3, 1 }, { 1, 3 }, { 3, 3 } };
        for (int k = 0; k < MARKS; k++) {
            const int cx = at[k][0] * b->w / 4, cy = at[k][1] * b->h / 4;
            int best = -1;
            for (int y = 0; y < b->h; y++)
                for (int x = 0; x < b->w; x++) {
                    const int d = (x - cx) * (x - cx) + (y - cy) * (y - cy);
                    if (b->pic[y * b->w + x] && (best < 0 || d < best)) { best = d; b->mark[k][0] = x; b->mark[k][1] = y; }
                }
        }
    } else p += 2;
    if (p != end) return bad(h, raw, why, "a damaged HD page");
    free(raw);
    h->uses = calloc((size_t)h->cw * ((h->h + CELL - 1) / CELL), 8 * sizeof *h->uses);
    if (!h->uses) return bad(h, NULL, why, "no memory");
    #define USES(x, y, e) (h->uses[(((y) / CELL) * h->cw + (x) / CELL) * 8 + ((e) >> 5)] |= 1u << ((e) & 31))
    for (int y = 0; y < h->h; y++)
        for (int x = 0; x < h->w; x++) {
            USES(x, y, h->base[y * h->w + x]); USES(x, y, h->lit[y * h->w + x]);
            for (int k = 0; k < 2; k++)
                for (int j = 0; j < h->s; j++)
                    for (int i = 0; i < h->s; i++) {
                        const uint8_t *m = h->mix + 4 * h->code[k][(size_t)(y * h->s + j) * h->w * h->s + x * h->s + i];
                        USES(x, y, m[0]); USES(x, y, m[1]);
                    }
        }
    for (int g = 0; g < h->nparts; g++) {              /* and what a flipper on its way can */
        const Part *t = &h->part[g];
        for (int k = 0; k < t->n; k++)
            for (int y = 0; y < t->h; y++)
                for (int x = 0; x < t->w; x++) {
                    USES(t->x + x, t->y + y, t->ref[k][y * t->w + x]);
                    for (int j = 0; j < h->s; j++)
                        for (int i = 0; i < h->s; i++) {
                            const uint8_t *m = h->mix + 4 * t->code[k][(size_t)(y * h->s + j) * t->w * h->s + x * h->s + i];
                            USES(t->x + x, t->y + y, m[0]); USES(t->x + x, t->y + y, m[1]);
                        }
                }
    }
    #undef USES
    #define USES(set, e) ((set)[(e) >> 5] |= 1u << ((e) & 31))
    if (h->lane) {
        const Lane *l = h->lane;
        for (size_t i = 0; i < (size_t)l->w * l->h; i++) { USES(h->lane_uses, l->under[i]); USES(h->lane_uses, l->pic[i]); }
        for (size_t i = 0; i < (size_t)l->w * l->h * h->s * h->s; i++)
            for (int k = 0; k < 2; k++) {
                const uint8_t *m = h->mix + 4 * (k ? l->code : l->ucode)[i];
                USES(h->lane_uses, m[0]); USES(h->lane_uses, m[1]);
            }
    }
    if (h->ball)
        for (size_t i = 0; i < (size_t)h->ball->w * h->ball->h * h->s * h->s; i++) {
            const uint8_t *m = h->mix + 4 * h->ball->code[i];
            USES(h->ball_uses, m[0]); USES(h->ball_uses, m[1]);
        }
    #undef USES
    h->rows = -1;
    return h;
}

int hd_page_w(const Hd *h) { return h->w; }
int hd_page_h(const Hd *h) { return h->h; }
int hd_scale(const Hd *h) { return h->s; }

/* The presenter's vivid look (present.c), on one colour */
static uint32_t look(int r, int g, int b, int vivid)
{
    if (!vivid) return 0xFF000000u | (uint32_t)r << 16 | (uint32_t)g << 8 | (uint32_t)b;
    const float c[3] = { r / 255.f, g / 255.f, b / 255.f };
    const float l = c[0] * 0.299f + c[1] * 0.587f + c[2] * 0.114f;
    uint32_t o = 0xFF000000u;
    for (int k = 0; k < 3; k++) {
        const float v = ((l + (c[k] - l) * 1.3f) - 0.5f) * 1.08f + 0.5f;
        o |= (uint32_t)(v < 0 ? 0 : v > 1 ? 255 : v * 255 + 0.5f) << (16 - 8 * k);
    }
    return o;
}

static void block(Hd *h, int x, int y, uint32_t c)
{
    const int W = h->w * h->s;
    uint32_t *o = h->out + (size_t)y * h->s * W + x * h->s;
    for (int j = 0; j < h->s; j++, o += W)
        for (int i = 0; i < h->s; i++) o[i] = c;
}

/* `top` over `under`, a of 255 of it */
static uint32_t over(uint32_t under, uint32_t top, int a)
{
    if (a >= 255) return top;
    uint32_t o = 0xFF000000u;
    for (int k = 0; k < 24; k += 8)
        o |= (((under >> k & 255) * (255 - a) + (top >> k & 255) * a + 127) / 255) << k;
    return o;
}

/* The byte the page has at x, y of the plunger's window with it s pixels down */
static uint8_t lane_byte(const Lane *l, int x, int y, int s)
{
    return y >= s && l->solid[(y - s) * l->w + x] ? l->pic[(y - s) * l->w + x] : l->under[y * l->w + x];
}

/* How far down the page has the plunger, and how far down it is drawn */
static void lane_find(Hd *h, const uint8_t *page)
{
    Lane *l = h->lane;
    int most = 0;
    l->now = -1;
    for (int y = 0; y < l->h; y++)
        for (int x = 0; x < l->w; x++)
            most += page[(size_t)(l->y + y) * h->w + l->x + x] == h->base[(size_t)(l->y + y) * h->w + l->x + x];
    for (int s = 0; s <= l->max; s++) {
        int same = 0;
        for (int y = 0; y < l->h; y++)
            for (int x = 0; x < l->w; x++)
                same += page[(size_t)(l->y + y) * h->w + l->x + x] == lane_byte(l, x, y, s);
        if (same > most || (l->now < 0 && same == most)) { most = same; l->now = s; }
    }
    l->show = l->now >= 0 ? l->now * h->s : -1;
    if (h->pull > 0) {                                  /* a cabinet's: there. In its rest band, where the game takes it to */
        const int there = (h->pull * l->full * h->s + 500) / 1000;  /* be at rest, not above a pull of the keyboard's */
        if (h->pull > PULL_BAND || there > l->show) l->show = there;
    }
}

/* How much of the ball's picture the page has with its corner at bx, by:
 * pixels that are not the page's own, nor a ball's already found */
static int ball_there(const Hd *h, const uint8_t *page, int bx, int by)
{
    const Ball *b = h->ball;
    int same = 0;
    for (int j = by < 0 ? -by : 0; j < b->h && by + j < h->h; j++)
        for (int i = bx < 0 ? -bx : 0; i < b->w && bx + i < h->w; i++) {
            const size_t q = (size_t)(by + j) * h->w + bx + i;
            same += b->pic[j * b->w + i] && page[q] == b->pic[j * b->w + i] && page[q] != h->base[q] && !h->isball[q];
        }
    return same;
}

/* The balls on the page: the ball's picture wherever a quarter of it or
 * more is there, looked for at each pixel not the page's own that could be
 * one of its marks. The places most of it is at first: what is left of a
 * place beside one of those is not another ball. */
static void balls_find(Hd *h, const uint8_t *page)
{
    const Ball *b = h->ball;
    struct { int x, y, same; } at[4 * BALLS];
    int n = 0;
    const int need = b->n / 4 > 24 ? b->n / 4 : b->n < 24 ? b->n : 24;
    memset(h->onball, 0, 2 * (size_t)h->w * h->h);
    memset(h->isball, 0, (size_t)h->w * h->h);
    for (int y = 0; y < h->h; y++)
        for (int x = 0; x < h->w; x++) {
            const uint8_t v = page[(size_t)y * h->w + x];
            if (v == h->base[(size_t)y * h->w + x] || v == h->lit[(size_t)y * h->w + x]) continue;
            for (int k = 0; k < MARKS; k++) {
                if (v != b->pic[b->mark[k][1] * b->w + b->mark[k][0]]) continue;
                const int bx = x - b->mark[k][0], by = y - b->mark[k][1];
                int known = 0;
                for (int i = 0; i < n; i++) known |= at[i].x == bx && at[i].y == by;
                if (known) continue;
                const int same = ball_there(h, page, bx, by);
                if (same < need) continue;
                int worst = 0;                              /* kept: those most of it is at */
                if (n < 4 * BALLS) worst = n++;
                else {
                    for (int i = 1; i < n; i++) if (at[i].same < at[worst].same) worst = i;
                    if (at[worst].same >= same) continue;
                }
                at[worst].x = bx; at[worst].y = by; at[worst].same = same;
            }
        }
    for (int found = 0; found < BALLS; found++) {
        int best = -1;
        for (int i = 0; i < n; i++) if (at[i].same >= need && (best < 0 || at[i].same > at[best].same)) best = i;
        if (best < 0) break;
        const int bx = at[best].x, by = at[best].y;
        at[best].same = 0;
        if (ball_there(h, page, bx, by) < need) { found--; continue; }     /* what a ball found before it left of it */
        for (int j = by < 0 ? -by : 0; j < b->h && by + j < h->h; j++)
            for (int i = bx < 0 ? -bx : 0; i < b->w && bx + i < h->w; i++) {
                const size_t q = (size_t)(by + j) * h->w + bx + i;
                const int own = b->pic[j * b->w + i] && page[q] == b->pic[j * b->w + i];
                if (own) h->isball[q] = 1;              /* a pixel of it something is drawn over is left to that */
                if (b->any[j * b->w + i] && !h->onball[q] && (own || !b->pic[j * b->w + i]))
                    h->onball[q] = (uint16_t)(1 + j * b->w + i);
            }
    }
}

/* --fps: is a ball hidden at this page pixel, by the game's rule */
static int covered(const Hd *h, const HdBall *g, size_t q)
{
    return h->cover && h->cover[q] > g->lo && h->cover[q] <= g->hi;
}

/* A ball the game drew with its picture's corner at g->x, g->y (the file's
 * has a pixel's margin round that): how many of its own pixels that nothing
 * covers the page has as its picture has them (hit), and has otherwise.
 * mark: those are the ball's own on the page. counts: and counted */
static void ball_fit(Hd *h, const uint8_t *page, const HdBall *g, int *hit, int *miss, int mark, unsigned long *counts)
{
    const Ball *b = h->ball;
    *hit = *miss = 0;
    for (int j = 0; j < b->h; j++)
        for (int i = 0; i < b->w; i++) {
            const uint8_t v = b->pic[j * b->w + i];
            const int x = g->x - 1 + i, y = g->y - 1 + j;
            if (!v || x < 0 || y < 0 || x >= h->w || y >= h->h) continue;
            const size_t q = (size_t)y * h->w + x;
            if (covered(h, g, q)) {
                if (counts) counts[page[q] == h->cover[q] ? 2 : 3]++;
                continue;
            }
            if (page[q] == v) { ++*hit; if (mark) h->isball[q] = 1; }
            else ++*miss;
        }
    if (counts) { counts[0] += (unsigned long)*hit; counts[1] += (unsigned long)*miss; }
}

/* The balls given: which of the two frames' the page has (the one more of
 * whose pixels are there), and of that one's, which are on the page: most
 * of what nothing covers is, or all of it is covered */
static void balls_given(Hd *h, const uint8_t *page)
{
    int most = -1, hit, miss;
    memset(h->isball, 0, (size_t)h->w * h->h);
    h->set = 0;
    for (int s = 0; s < 2; s++) {
        int sum = 0;
        for (int k = 0; k < h->ngiven[s]; k++) { ball_fit(h, page, &h->given[s][k], &hit, &miss, 0, NULL); sum += hit; }
        if (sum > most) { most = sum; h->set = s; }
    }
    for (int k = 0; k < h->ngiven[h->set]; k++) {
        ball_fit(h, page, &h->given[h->set][k], &hit, &miss, 0, NULL);
        h->there[k] = hit > miss || !(hit + miss);
        ball_fit(h, page, &h->given[h->set][k], &hit, &miss, 1, h->there[k] ? h->counts : NULL);   /* what there is of it */
    }
}

static int floor_div(int a, int b) { return a >= 0 ? a / b : -((-a + b - 1) / b); }

/* A given ball's HD picture over the picture, its corner at g->qx, g->qy
 * HD pixels, less what the game's rule hides there */
static void ball_lay(Hd *h, const HdBall *g)
{
    const Ball *b = h->ball;
    const int S = h->s, W = h->w * S, BW = b->w * S, BH = b->h * S;
    const int X0 = g->qx - S, Y0 = g->qy - S;           /* its picture's, with the margin */
    for (int py = floor_div(Y0, S); py <= floor_div(Y0 + BH - 1, S); py++)
        for (int px = floor_div(X0, S); px <= floor_div(X0 + BW - 1, S); px++) {
            if (px < 0 || py < 0 || px >= h->w || py >= h->h) continue;
            const size_t q = (size_t)py * h->w + px;
            if (covered(h, g, q)) continue;
            int any = 0;
            for (int j = 0; j < S; j++)
                for (int i = 0; i < S; i++) {
                    const int sx = px * S + i - X0, sy = py * S + j - Y0;
                    if (sx < 0 || sy < 0 || sx >= BW || sy >= BH || !b->alpha[(size_t)sy * BW + sx]) continue;
                    uint32_t *o = h->out + (size_t)(py * S + j) * W + px * S + i;
                    *o = over(*o, h->rgb[b->code[(size_t)sy * BW + sx]], b->alpha[(size_t)sy * BW + sx]);
                    any = 1;
                }
            if (!any || h->nrelaid == h->maxrelaid) continue;
            h->relaid[h->nrelaid++] = (uint32_t)q;
            h->cell[(py / CELL) * h->cw + px / CELL] = 1;
        }
}

/* A page pixel at the scale, as `key` says (shown's): into c, s*s of them */
static void pixel(const Hd *h, int x, int y, uint32_t key, uint32_t *c)
{
    const int S = h->s, W = h->w * S;
    if (key & 0x8000) {                                 /* the plunger, that far down its window */
        const Lane *l = h->lane;
        const int LW = l->w * S, down = key & 0x7FFF;
        for (int j = 0; j < S; j++)
            for (int i = 0; i < S; i++) {
                const int X = (x - l->x) * S + i, Y = (y - l->y) * S + j;
                uint32_t v = h->rgb[l->ucode[(size_t)Y * LW + X]];
                if (Y >= down && l->alpha[(size_t)(Y - down) * LW + X])
                    v = over(v, h->rgb[l->code[(size_t)(Y - down) * LW + X]], l->alpha[(size_t)(Y - down) * LW + X]);
                c[j * S + i] = v;
            }
    } else if (key & 0x400) {                           /* a flipper's picture, there */
        const Part *t = &h->part[key >> 4 & 15];
        const uint16_t *m = t->code[(key & 15) - 1] + (size_t)(y - t->y) * S * t->w * S + (x - t->x) * S;
        for (int j = 0; j < S; j++, m += t->w * S)
            for (int i = 0; i < S; i++) c[j * S + i] = h->rgb[m[i]];
    } else if (key & 0x200) {                           /* the game's own pixel */
        for (int i = 0; i < S * S; i++) c[i] = h->lut[key & 255];
    } else {
        const uint16_t *m = h->code[key >> 8 & 1] + (size_t)y * S * W + x * S;
        for (int j = 0; j < S; j++, m += W)
            for (int i = 0; i < S; i++) c[j * S + i] = h->rgb[m[i]];
    }
    if (key >> 16) {                                    /* and the ball over it */
        const Ball *b = h->ball;
        const int at = (int)(key >> 16) - 1, bx = at % b->w * S, by = at / b->w * S;
        for (int j = 0; j < S; j++)
            for (int i = 0; i < S; i++) {
                const size_t q = (size_t)(by + j) * b->w * S + bx + i;
                if (b->alpha[q]) c[j * S + i] = over(c[j * S + i], h->rgb[b->code[q]], b->alpha[q]);
            }
    }
}

void hd_draw(Hd *h, const uint8_t *page, const uint8_t *pal, int vivid, const uint32_t *under, int rows,
             const uint32_t **px, int *w, int *ht)
{
    const int W = h->w * h->s, S = h->s;
    const size_t n = (size_t)h->w * h->h;
    if (rows < 0 || !under) rows = 0;
    if (rows != h->rows) {                              /* the view changed: a picture of another size */
        free(h->out); free(h->under); free(h->cell);
        h->rows = rows;
        h->ch = (h->h + rows + CELL - 1) / CELL;
        h->out = malloc(4 * (size_t)W * (h->h + rows) * S);
        h->under = malloc(4 * (size_t)h->w * rows + 4);
        h->cell = calloc((size_t)h->cw * h->ch, 1);
        if (!h->out || !h->under || !h->cell) fatal("hd: no memory for a %dx%d picture", W, (h->h + rows) * S);
        h->drawn = 0;
    }
    if (!h->drawn || vivid != h->vivid || memcmp(pal, h->pal, sizeof h->pal)) {
        uint32_t ch[8] = { 0 };                         /* the entries that changed */
        int nch = 0;
        for (int i = 0; i < 256; i++)
            if (memcmp(pal + 3 * i, h->pal + 3 * i, 3)) { ch[i >> 5] |= 1u << (i & 31); nch++; }
        const int few = h->drawn && vivid == h->vivid && nch <= 32;
        memcpy(h->pal, pal, sizeof h->pal);
        h->vivid = vivid;
        for (int i = 0; i < 256; i++) h->lut[i] = look(pal[i * 3], pal[i * 3 + 1], pal[i * 3 + 2], vivid);
        for (uint32_t i = 0; i < h->nmix; i++) {
            const uint8_t *m = h->mix + 4 * i, *a = pal + 3 * m[0], *b = pal + 3 * m[1];
            const int wb = m[2], wa = STEPS - wb;
            h->rgb[i] = look((a[0] * wa + b[0] * wb + STEPS / 2) / STEPS, (a[1] * wa + b[1] * wb + STEPS / 2) / STEPS,
                             (a[2] * wa + b[2] * wb + STEPS / 2) / STEPS, vivid);
        }
        if (few) {                                      /* the cells that can show one of them, and the game's own pixels of them */
            int lane = 0, ball = 0;                     /* the plunger and the ball can */
            for (int i = 0; i < 8; i++) { lane |= (h->lane_uses[i] & ch[i]) != 0; ball |= (h->ball_uses[i] & ch[i]) != 0; }
            for (int y = 0; y < h->h; y++)
                for (int x = 0; x < h->w; x++) {
                    const uint32_t *u = h->uses + ((y / CELL) * h->cw + x / CELL) * 8;
                    const uint32_t k = h->shown[(size_t)y * h->w + x];
                    if ((k >> 16 && ball)
                        || (k & 0x8000 ? (uint32_t)lane
                            : (k & 0x600) == 0x200 ? ch[(k & 255) >> 5] >> (k & 31) & 1
                                  : (u[0] & ch[0]) | (u[1] & ch[1]) | (u[2] & ch[2]) | (u[3] & ch[3])
                                    | (u[4] & ch[4]) | (u[5] & ch[5]) | (u[6] & ch[6]) | (u[7] & ch[7])))
                        h->shown[(size_t)y * h->w + x] = 0xFFFFFFFFu;
                }
        } else {
            memset(h->shown, 0xFF, 4 * n);              /* every pixel again */
            for (size_t i = 0; i < (size_t)h->w * rows; i++) h->under[i] = ~under[i];
            h->all = 1;
        }
        h->drawn = 1;
        h->scanned = 0;
    }

    for (int k = 0; k < h->nrelaid; k++) {             /* --fps: what a ball was laid over, as it is without it */
        const uint32_t q = h->relaid[k];
        const int x = (int)(q % (uint32_t)h->w), y = (int)(q / (uint32_t)h->w);
        h->cell[(y / CELL) * h->cw + x / CELL] = 1;
        if (h->shown[q] == 0xFFFFFFFFu) continue;       /* drawn again below anyway */
        uint32_t c[64], *o = h->out + (size_t)y * S * W + x * S;
        pixel(h, x, y, h->shown[q], c);
        for (int j = 0; j < S; j++, o += W) memcpy(o, c + j * S, 4 * (size_t)S);
    }
    h->nrelaid = 0;

    /* --fps shows more pictures than the game draws: the page, the balls it
     * has and the plunger as they were the last time are the same picture
     * under the balls, and only those are laid again */
    int same = h->motion && h->scanned && h->pull == h->last_pull && !memcmp(page, h->last, n);
    for (int s = 0; s < 2 && same; s++) {
        same = h->ngiven[s] == h->last_n[s];
        for (int k = 0; k < h->ngiven[s] && same; k++) {
            const HdBall *a = &h->given[s][k], *b = &h->last_given[s][k];
            same = a->x == b->x && a->y == b->y && a->lo == b->lo && a->hi == b->hi;      /* where it is laid is not the page's */
        }
    }
    if (same) goto under;
    if (h->motion) {
        memcpy(h->last, page, n);
        memcpy(h->last_given, h->given, sizeof h->given);
        memcpy(h->last_n, h->ngiven, sizeof h->ngiven);
        h->last_pull = h->pull;
        h->scanned = 1;
    }

    /* which lamps are lit */
    memset(h->inlit, 0, n);
    for (int k = 0; k < h->nlamps; k++) {
        const uint16_t *l = h->lamps + 4 * k;
        int on = 0, off = 0;
        for (int y = l[1]; y < l[1] + l[3]; y++) {
            const size_t r = (size_t)y * h->w;
            for (int x = l[0]; x < l[0] + l[2]; x++) {
                const uint8_t v = page[r + x], a = h->base[r + x], b = h->lit[r + x];
                if (a != b) { on += v == b; off += v == a; }
            }
        }
        if (on > off)
            for (int y = l[1]; y < l[1] + l[3]; y++) memset(h->inlit + (size_t)y * h->w + l[0], 1, l[2]);
    }

    /* which picture each flipper is: the one most of its pixels are as (at rest, the page's own) */
    for (int g = 0; g < h->nparts; g++) {
        Part *t = &h->part[g];
        int best = 0, most = 0, moved = 0;
        for (int y = 0; y < t->h; y++)
            for (int x = 0; x < t->w; x++)
                if (t->mask[y * t->w + x]) {
                    const int same = page[(size_t)(t->y + y) * h->w + t->x + x] == h->base[(size_t)(t->y + y) * h->w + t->x + x];
                    most += same; moved += !same;
                }
        for (int k = 0; moved && k < t->n; k++) {
            int same = 0;
            for (int y = 0; y < t->h; y++)
                for (int x = 0; x < t->w; x++)
                    same += t->mask[y * t->w + x] && page[(size_t)(t->y + y) * h->w + t->x + x] == t->ref[k][y * t->w + x];
            if (same > most) { most = same; best = k + 1; }
        }
        t->now = best;
    }

    Lane *const l = h->lane;
    if (l) lane_find(h, page);
    if (h->ball && h->motion) balls_given(h, page);
    else if (h->ball) balls_find(h, page);

    for (int y = 0; y < h->h; y++) {
        const size_t r = (size_t)y * h->w;
        for (int x = 0; x < h->w; x++) {
            const uint8_t v = page[r + x];
            const Part *t = h->inpart[r + x] ? &h->part[h->inpart[r + x] - 1] : NULL;
            const int at = t && t->now ? (y - t->y) * t->w + x - t->x : 0;
            const int lx = x - (l ? l->x : 0), ly = y - (l ? l->y : 0);
            const int inlane = l && l->show >= 0 && lx >= 0 && lx < l->w && ly >= 0 && ly < l->h;
            const uint32_t flipper = t && t->now ? 0x400u | (uint32_t)(h->inpart[r + x] - 1) << 4 | (uint32_t)t->now : 0;
            uint32_t key;
            if (h->isball[r + x])                           /* the ball's own: what is under it there, and it over that */
                key = inlane ? 0x8000u | (uint32_t)l->show : flipper ? flipper : (uint32_t)h->inlit[r + x] << 8;
            else if (inlane && v == (l->now >= 0 ? lane_byte(l, lx, ly, l->now) : h->base[r + x]))
                key = 0x8000u | (uint32_t)l->show;
            else
                key = flipper && v == t->ref[t->now - 1][at] ? flipper
                    : v == h->base[r + x] ? (uint32_t)(h->inlit[r + x] && v == h->lit[r + x]) << 8
                    : v == h->lit[r + x] ? 0x100u : 0x200u | v;
            key |= (uint32_t)h->onball[r + x] << 16;
            if (key == h->shown[r + x]) continue;
            h->shown[r + x] = key;
            h->cell[(y / CELL) * h->cw + x / CELL] = 1;
            uint32_t c[64], *o = h->out + (size_t)y * S * W + x * S;
            pixel(h, x, y, key, c);
            for (int j = 0; j < S; j++, o += W) memcpy(o, c + j * S, 4 * (size_t)S);
        }
    }
under:
    for (int y = 0; y < rows; y++)                     /* under the page: as it is */
        for (int x = 0; x < h->w; x++) {
            const uint32_t v = under[(size_t)y * h->w + x];
            if (v == h->under[(size_t)y * h->w + x]) continue;
            h->under[(size_t)y * h->w + x] = v;
            h->cell[((h->h + y) / CELL) * h->cw + x / CELL] = 1;
            block(h, x, h->h + y, v);
        }
    if (h->motion) {                                   /* --fps: the balls, where they are now */
        int told = 0;
        for (int s = 0; s < 2; s++)
            for (int k = 0; k < h->ngiven[s]; k++)
                if (h->given[s][k].lay) { ball_lay(h, &h->given[s][k]); told = 1; }
        for (int k = 0; !told && k < h->ngiven[h->set]; k++)
            if (h->there[k]) ball_lay(h, &h->given[h->set][k]);
    }
    *px = h->out; *w = W; *ht = (h->h + rows) * S;
}

void hd_balls(Hd *h, const HdBall *a, int na, const HdBall *b, int nb, const uint8_t *cover)
{
    const int on = na >= 0 && h->ball;
    if (on != h->motion) {                              /* from one way to the other: every pixel again */
        h->motion = on;
        h->drawn = 0;
        h->nrelaid = 0;
        memset(h->onball, 0, 2 * (size_t)h->w * h->h);
        memset(h->isball, 0, (size_t)h->w * h->h);
    }
    if (!on) return;
    h->ngiven[0] = na > BALLS ? BALLS : na;
    h->ngiven[1] = nb < 0 ? 0 : nb > BALLS ? BALLS : nb;
    if (h->ngiven[0]) memcpy(h->given[0], a, (size_t)h->ngiven[0] * sizeof *a);
    if (h->ngiven[1]) memcpy(h->given[1], b, (size_t)h->ngiven[1] * sizeof *b);
    h->cover = cover;
}

void hd_ball_counts(const Hd *h, unsigned long counts[4]) { memcpy(counts, h->counts, sizeof h->counts); }

void hd_pull(Hd *h, int pos) { h->pull = pos < 0 ? -1 : pos > 1000 ? 1000 : pos; }

int hd_rects(Hd *h, int *rects, int max)
{
    if (!h->cell) return -1;
    const int W = h->w * h->s, H = (h->h + h->rows) * h->s, side = CELL * h->s;
    int n = 0, all = h->all, cells = 0;
    for (int i = 0; i < h->cw * h->ch; i++) cells += h->cell[i];
    if (cells * 3 > h->cw * h->ch) all = 1;             /* that much of it: one upload is quicker than a hundred */
    for (int y = 0; y < h->ch; y++)
        for (int x = 0; x < h->cw; x++) {
            if (!h->cell[y * h->cw + x]) continue;
            int x1 = x;
            while (x1 < h->cw && h->cell[y * h->cw + x1]) h->cell[y * h->cw + x1++] = 0;
            if (n >= max) { all = 1; x = x1 - 1; continue; }
            int *r = rects + 4 * n++;
            r[0] = x * side; r[1] = y * side;
            r[2] = (x1 * side > W ? W : x1 * side) - r[0];
            r[3] = ((y + 1) * side > H ? H : (y + 1) * side) - r[1];
            x = x1 - 1;
        }
    h->all = 0;
    return all ? -1 : n;
}

/* ---- the table that is running ----------------------------------------------------- */

static int wanted;
static Hd *cur;
static int have;                      /* cur's picture is of the frame last composed */
static int pulled = -1;               /* a cabinet's plunger, as last read */

void hd_wanted(void) { wanted = 1; }
void hd_plunger(int pos) { pulled = pos; }

void hd_table(const LiftedImage *img)
{
    if (cur && cur->motion)                             /* testing: how well the page's balls were as told */
        trace("[fps] balls' pixels as the game draws them: %lu, not: %lu; covered ones the map's colour: %lu, not: %lu\n",
              cur->counts[0], cur->counts[1], cur->counts[2], cur->counts[3]);
    motion_table();
    hd_close(cur);
    cur = NULL;
    have = 0;
    if (!wanted || !img || strncmp(img->name, "ep", 2)) return;
    const int n = atoi(img->name + 2);
    if (n < 1 || n > 13) return;
    char path[600];                                     /* one put in the save folder (a cabinet's, built elsewhere) first */
    snprintf(path, sizeof path, "%s/hd/table%d.hd", g_opt.savedir ? g_opt.savedir : "saves", n);
    FILE *f = fopen(path, "rb");
    if (!f) {
        snprintf(path, sizeof path, "work/hd/table%d.hd", n);
        f = fopen(path, "rb");
    }
    if (!f) {
        fprintf(stderr, "[hd] no HD page for table %d (%s: tools/hd_tables.py %d makes it): the game's own picture\n", n, path, n);
        return;
    }
    fseek(f, 0, SEEK_END);
    const long len = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = len > 0 && len < 64L << 20 ? malloc((size_t)len) : NULL;
    const char *why = "it could not be read";
    if (buf && fread(buf, 1, (size_t)len, f) == (size_t)len) cur = hd_open(buf, (size_t)len, &why);
    fclose(f);
    free(buf);
    if (!cur) fprintf(stderr, "[hd] %s: %s. The game's own picture\n", path, why);
    else fprintf(stderr, "[hd] table %d: %s, %dx%d\n", n, path, cur->w * cur->s, cur->h * cur->s);
}

int hd_frame(const uint32_t *low, int lw, int lh, int whole, int vivid)
{
    static uint8_t page[320 * 400], pal[768];
    const uint32_t *px;
    int pw, ph, w, h;
    have = 0;
    if (!cur || !vga_page_bytes(page, &pw, &ph, pal, whole)) return 0;
    if (pw != cur->w || ph != cur->h || lw != pw || lh < ph) return 0;
    hd_pull(cur, pulled >= PULL_FROM ? pulled : -1);
    {   /* --fps: the balls the game drew, where they are at this moment */
        HdBall a[BALLS], b[BALLS];
        int na = -1, nb = 0;
        const uint8_t *cover = NULL;
        if (!motion_balls(cur->s, a, &na, b, &nb, BALLS, &cover)) na = -1;
        hd_balls(cur, a, na, b, nb, cover);
    }
    hd_draw(cur, page, pal, vivid, low + (size_t)ph * lw, lh - ph, &px, &w, &h);
    return have = 1;
}

const uint32_t *hd_picture(int *w, int *h)
{
    if (!cur || !have || !cur->out) return NULL;
    *w = cur->w * cur->s; *h = (cur->h + cur->rows) * cur->s;
    return cur->out;
}

uint32_t *hd_over(int x0, int y0, int x1, int y1) { return cur && have ? hd_over_in(cur, x0, y0, x1, y1) : NULL; }

uint32_t *hd_over_in(Hd *h, int x0, int y0, int x1, int y1)
{
    if (!h->out || !h->cell) return NULL;
    const int S = h->s, rows = h->h + h->rows;
    int px0 = x0 / S, py0 = y0 / S, px1 = (x1 + S - 1) / S, py1 = (y1 + S - 1) / S;   /* in the page's pixels */
    if (px0 < 0) px0 = 0;
    if (py0 < 0) py0 = 0;
    if (px1 > h->w) px1 = h->w;
    if (py1 > rows) py1 = rows;
    for (int y = py0; y < py1; y++)
        for (int x = px0; x < px1; x++) {
            if (y < h->h) h->shown[(size_t)y * h->w + x] = 0xFFFFFFFFu;            /* not what is there now */
            else h->under[(size_t)(y - h->h) * h->w + x] ^= 0xFFFFFFFFu;
            h->cell[(y / CELL) * h->cw + x / CELL] = 1;
        }
    h->scanned = 0;                                     /* --fps: not the same picture as before, whatever the page */
    return h->out;
}

int hd_changed(int *rects, int max) { return cur ? hd_rects(cur, rects, max) : -1; }
