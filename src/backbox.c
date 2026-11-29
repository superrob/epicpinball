/*
 * backbox.c - what a cabinet's backbox screen shows (--backbox).
 *
 * Epic Pinball has no backglass: its tables are their playfields. So the art
 * is each table's own centrepiece -- table 1's android and its SUPER ANDROID,
 * table 13's lion and AFRICAN SAFARI -- cut from the table's page in video
 * memory once it has been drawn and has settled (faded in), without the
 * messages the table writes over it (dmd.c lifts them off), and grown from
 * the part that matters to the window's shape. In PINBALL's menus it is the
 * Epic Pinball title, the band at the top of the main menu, captured the
 * first time that menu is up (where it counts its frames: pin.map's
 * menu_frames, as --table finds it). With --table PINBALL is only passed
 * through, so between games the table's art stays.
 *
 * A picture wins over the cut: your own, saves/backbox/table1.png ..
 * table13.png and title.png (PNG, JPG or BMP), else a backglass
 * tools/backbox_art.py drew from your copy of the table (work/backbox/: so
 * far table 1's). Each is made no bigger than 1920x1200 when it is read (a
 * flash relights every pixel of it, on the game's thread).
 *
 * It flashes with the table's events (feedback.h, a second sink beside
 * DOF's): brighter on a jackpot, a ramp, a skill shot; a slow pulse through
 * multiball; dark while tilted. Emulated time, so a headless run is the same
 * every time.
 */
#include "machine.h"
#include "backbox.h"
#include "feedback.h"
#include "autostart.h"
#include "watch.h"
#include "dmd.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#define STBI_ONLY_BMP
#define STBI_FAILURE_USERMSG
#include "stb_image.h"

#define TABLES 13
#define PAGE_W 320
#define PAGE_MAX 480
#define TITLE_ROWS 81                /* PINBALL's main menu: the title over rows 0-80, its menu box below */
#define SETTLE 30                    /* ticks (about 0.4 s) the picture holds still before it is taken */
#define OWN_W 1920                   /* a picture, at most */
#define OWN_H 1200

/* Each table's centrepiece in its page (320 x 400, or 395 for 9-13): what
 * the crop is grown from */
static const struct { int x0, y0, x1, y1; } focus[TABLES] = {
    { 60, 170, 290, 345 },   /*  1 Android: the android, SUPER ANDROID */
    { 30, 215, 300, 375 },   /*  2 Pot of Gold: the leprechaun, the angel, the pot */
    { 40, 130, 290, 320 },   /*  3 Excalibur: the sword, the stars */
    { 30, 120, 290, 320 },   /*  4 Crash and Burn: the car, the trophy, the flags */
    { 20, 135, 300, 305 },   /*  5 Magic: MAGIC, the aces */
    { 30, 160, 300, 320 },   /*  6 Jungle Pinball: JILL OF THE JUNGLE, the tree */
    { 20, 150, 280, 320 },   /*  7 Deep Sea: the shark, the diver */
    { 40, 100, 280, 300 },   /*  8 Enigma: its marble and rails (ENIGMA is a message) */
    { 30, 130, 290, 380 },   /*  9 Cyborgirl: the heroine */
    { 20, 150, 300, 330 },   /* 10 Pangaea: the dinosaur, the volcanoes */
    { 20, 185, 300, 365 },   /* 11 Space Journey: SPACE JOURNEY, the planets */
    { 30, 100, 290, 300 },   /* 12 Toy Factory: the train, the toys */
    { 60, 195, 320, 375 },   /* 13 African Safari: the lion, AFRICAN SAFARI */
};

static int wanted;

/* the pictures: each table's page as captured, the title band, your own */
static uint32_t *art[TABLES + 1];
static int art_h[TABLES + 1];
static uint32_t title[PAGE_W * TITLE_ROWS];
static int have_title;
typedef struct { int tried; uint32_t *px; int w, h; } Own;
static Own own[TABLES + 1];          /* 0 the title's, 1-13 the tables' */

/* what is on: the table running (0 none), the last one shown */
static int running, last;
static MenusMap menus;
static uint32_t menus_at;            /* linear: PINBALL's first code segment; 0 no map */
static uint16_t frames_seen;
static double menu_ms = -1e9;        /* the main menu last counted a frame */

/* settling: the picture's brightness over the last ticks */
static uint32_t scratch[FRAME_PIXELS];
static double last_lum;
static int still;

/* the flashes (emulated ms) */
#define PULSES 4
static struct { double t0; int n; } pulse[PULSES];
static int multiball;
static double tilt_ms = -1e9, drain_ms = -1e9;

/* what was last handed out */
static uint32_t *base, *out;
static int base_w, base_h, base_cap;
static struct { int what; double aspect; int q_glow, q_dim; } made = { -1, 0, -1, -1 };

static double now_ms(void) { return pit_now() * 1000.0 / PIT_HZ; }

int backbox_crop(int n, int w, int h, double aspect, int *x0, int *y0, int *x1, int *y1)
{
    if (n < 1 || n > TABLES || w <= 0 || h <= 0 || aspect <= 0) return 0;
    const double fx0 = focus[n - 1].x0, fy0 = focus[n - 1].y0;
    const double fx1 = focus[n - 1].x1 < w ? focus[n - 1].x1 : w, fy1 = focus[n - 1].y1 < h ? focus[n - 1].y1 : h;
    double cw = fx1 - fx0, ch = fy1 - fy0;
    const double cx = (fx0 + fx1) / 2, cy = (fy0 + fy1) / 2;
    if (cw / ch < aspect) cw = ch * aspect;  /* wider than the centrepiece: more of the table beside it */
    else ch = cw / aspect;                   /* taller: more above and below */
    if (cw > w) { cw = w; ch = cw / aspect; }
    if (ch > h) { ch = h; cw = ch * aspect; }
    double x = cx - cw / 2, y = cy - ch / 2;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (x > w - cw) x = w - cw;
    if (y > h - ch) y = h - ch;
    *x0 = (int)lround(x); *y0 = (int)lround(y);
    *x1 = (int)lround(x + cw); *y1 = (int)lround(y + ch);
    if (*x1 > w) *x1 = w;
    if (*y1 > h) *y1 = h;
    return *x1 > *x0 && *y1 > *y0;
}

/* ---- events ---------------------------------------------------------------- */

static void flash(int n)
{
    int k = 0;
    for (int i = 1; i < PULSES; i++) if (pulse[i].t0 < pulse[k].t0) k = i;   /* the oldest makes room */
    pulse[k].t0 = now_ms();
    pulse[k].n = n;
}

static void ev_table(const char *name, const char *bumpers, const char *features)
{
    (void)name; (void)bumpers; (void)features;
    memset(pulse, 0, sizeof pulse);
    for (int i = 0; i < PULSES; i++) pulse[i].t0 = -1e9;
    multiball = 0;
    tilt_ms = drain_ms = -1e9;
}

static void ev_event(FbEvent e, int on)
{
    if (e == FB_MULTIBALL) { multiball = on; return; }
    if (!on) return;
    switch (e) {
    case FB_SUPER_JACKPOT: flash(5); break;
    case FB_JACKPOT: flash(3); break;
    case FB_AWARD: case FB_SKILL_SHOT: case FB_RAMP_1: case FB_RAMP_2: case FB_RAMP_3:
    case FB_LANES_LIT: case FB_TARGETS_DOWN: case FB_KNOCKER: case FB_GAME_START:
        flash(1); break;
    case FB_TILT: tilt_ms = now_ms(); break;
    case FB_DRAIN: drain_ms = now_ms(); break;
    case FB_BALL_RELEASE: tilt_ms = -1e9; break;    /* the next ball: tilt is over */
    default: break;
    }
}

static void ev_all_off(void) { multiball = 0; }

static const FbSink sink = { ev_table, ev_event, ev_all_off };

/* How much brighter (0..1) and how dark (1 none .. 0) the picture is now */
static void glow_now(double *glow, double *dim)
{
    const double t = now_ms();
    double g = 0;
    for (int i = 0; i < PULSES; i++)
        for (int k = 0; k < pulse[i].n; k++) {
            const double dt = t - pulse[i].t0 - k * 250.0;
            if (dt >= 0 && dt < 350) { const double v = 0.8 * (1 - dt / 350); if (v > g) g = v; }
        }
    if (multiball) g += 0.25 * (0.5 - 0.5 * cos(2 * M_PI * fmod(t, 900.0) / 900.0));
    if (g > 1) g = 1;
    double d = 1;
    if (t - tilt_ms < 8000) d = 0.3;                /* until the next ball, or 8 s */
    else if (t - drain_ms < 400) d = 0.5 + 0.5 * (t - drain_ms) / 400;
    *glow = g; *dim = d;
}

/* ---- the pictures ---------------------------------------------------------- */

void backbox_wanted(void)
{
    wanted = 1;
    watch_wanted();                  /* the events come from what watch.c follows */
    feedback_also(&sink);
    ev_table(NULL, NULL, NULL);
}

int backbox_on(void) { return wanted; }

void backbox_pinball(const LiftedImage *img, uint16_t load_seg)
{
    if (!wanted) return;
    const char *why = "";
    if (!autostart_map_load(img, &menus, &why)) {
        fprintf(stderr, "[backbox] %s: no Epic Pinball title in the menus (run tools/feedback_map.py)\n", why);
        return;
    }
    menus_at = (uint32_t)load_seg * 16;
    frames_seen = (uint16_t)(g_cpu.mem[menus_at + menus.menu_frames] | g_cpu.mem[menus_at + menus.menu_frames + 1] << 8);
}

void backbox_table(const LiftedImage *img)
{
    if (!wanted) return;
    int n = 0;
    if (img && !strncmp(img->name, "ep", 2)) n = atoi(img->name + 2);
    if (n < 1 || n > TABLES) n = 0;
    running = n;
    if (n) last = n;
    still = 0; last_lum = -1;
}

/* A picture for the backbox, read once: yours, saves/backbox/<name>.png (or
 * .jpg, .jpeg, .bmp), else what tools/backbox_art.py drew from your copy of
 * the table, work/backbox/<name>.png */
static const Own *own_of(int k)
{
    Own *o = &own[k];
    if (o->tried) return o->px ? o : NULL;
    o->tried = 1;
    static const char *const ext[] = { "png", "jpg", "jpeg", "bmp" };
    char name[16], path[600];
    if (k) snprintf(name, sizeof name, "table%d", k);
    else snprintf(name, sizeof name, "title");
    for (int i = 0; i < 5; i++) {
        if (i < 4) snprintf(path, sizeof path, "%s/backbox/%s.%s", g_opt.savedir, name, ext[i]);
        else snprintf(path, sizeof path, "work/backbox/%s.png", name);
        FILE *f = fopen(path, "rb");
        if (!f) continue;
        int w, h, c;
        unsigned char *p = stbi_load_from_file(f, &w, &h, &c, 4);
        fclose(f);
        if (!p) { fprintf(stderr, "[backbox] %s: %s\n", path, stbi_failure_reason()); continue; }
        /* no bigger than OWN_W x OWN_H: each of its pixels the average of those it covers */
        double z = 1;
        if (w > OWN_W) z = (double)OWN_W / w;
        if (h * z > OWN_H) z = (double)OWN_H / h;
        const int nw = z < 1 ? (int)(w * z) : w, nh = z < 1 ? (int)(h * z) : h;
        o->px = malloc((size_t)nw * nh * 4);
        if (!o->px || nw < 1 || nh < 1) { free(o->px); o->px = NULL; stbi_image_free(p); return NULL; }
        for (int y = 0; y < nh; y++)
            for (int x = 0; x < nw; x++) {
                const int sx0 = (int)((long long)x * w / nw), sx1 = (int)((long long)(x + 1) * w / nw);
                const int sy0 = (int)((long long)y * h / nh), sy1 = (int)((long long)(y + 1) * h / nh);
                unsigned r = 0, g = 0, b = 0, n = 0;
                for (int sy = sy0; sy < sy1; sy++)
                    for (int sx = sx0; sx < sx1; sx++) {
                        const unsigned char *q = p + ((size_t)sy * w + sx) * 4;
                        r += q[0]; g += q[1]; b += q[2]; n++;
                    }
                o->px[y * nw + x] = 0xFF000000u | (r / n) << 16 | (g / n) << 8 | (b / n);
            }
        stbi_image_free(p);
        o->w = nw; o->h = nh;
        fprintf(stderr, "[backbox] %s: %dx%d%s, in place of the %s\n", path, w, h,
                nw != w ? " (shown from 1920x1200 at most)" : "", k ? "table's art" : "title");
        return o;
    }
    return NULL;
}

/* The average brightness (0-255) of part of a picture, every other pixel */
static double lum(const uint32_t *p, int stride, int x0, int y0, int x1, int y1)
{
    double s = 0; int n = 0;
    for (int y = y0; y < y1; y += 2)
        for (int x = x0; x < x1; x += 2) {
            const uint32_t c = p[y * stride + x];
            s += ((c >> 16 & 0xFF) * 3 + (c >> 8 & 0xFF) * 6 + (c & 0xFF)) / 10.0;
            n++;
        }
    return n ? s / n : 0;
}

/* Taken once it is drawn and has held still (a fade is over) */
static int settled(double l)
{
    if (l < 12) { still = 0; last_lum = l; return 0; }
    if (last_lum >= 0 && fabs(l - last_lum) <= 0.01 * l) still++;
    else still = 0;
    last_lum = l;
    return still >= SETTLE;
}

void backbox_tick(void)
{
    if (!wanted) return;
    if (menus_at) {
        const uint16_t f = (uint16_t)(g_cpu.mem[menus_at + menus.menu_frames] | g_cpu.mem[menus_at + menus.menu_frames + 1] << 8);
        if (f != frames_seen) { frames_seen = f; if (!running) menu_ms = now_ms(); }
    }
    if (running && !art[running]) {
        int w, h;
        dmd_hide(DMD_HIDE_ALL);      /* the table's messages are not its art (PRESS SPACE TO BEGIN) */
        const int up = vga_compose_playfield(scratch, &w, &h);
        dmd_hide(0);
        if (!up || w != PAGE_W || h > PAGE_MAX) return;
        const int n = running;
        if (!settled(lum(scratch, w, focus[n - 1].x0, focus[n - 1].y0, focus[n - 1].x1 < w ? focus[n - 1].x1 : w,
                         focus[n - 1].y1 < h ? focus[n - 1].y1 : h)))
            return;
        art[n] = malloc((size_t)w * h * 4);
        if (!art[n]) return;
        memcpy(art[n], scratch, (size_t)w * h * 4);
        art_h[n] = h;
        trace("[backbox] table %d: its art taken from its page (320x%d) at %.0f ms\n", n, h, now_ms());
    } else if (!running && !have_title && now_ms() - menu_ms < 300) {
        int w, h;
        vga_compose(scratch, &w, &h);
        if (w != PAGE_W || h != 200) return;
        if (!settled(lum(scratch, w, 0, 0, w, TITLE_ROWS))) return;
        memcpy(title, scratch, sizeof title);
        have_title = 1;
        trace("[backbox] the title taken from PINBALL's main menu at %.0f ms\n", now_ms());
    }
}

/* ---- the picture handed out ----------------------------------------------- */

static int grow(int w, int h)
{
    if ((size_t)w * h <= (size_t)base_cap) return 1;
    free(base); free(out);
    base = malloc((size_t)w * h * 4);
    out = malloc((size_t)w * h * 4);
    base_cap = base && out ? w * h : 0;
    return base_cap != 0;
}

/* A picture fitted inside a canvas of the window's shape, the rest `fill` */
static int fit(const uint32_t *src, int sw, int sh, double aspect, uint32_t fill)
{
    int w = sw, h = sh;
    if ((double)sw / sh < aspect) w = (int)lround(sh * aspect);
    else h = (int)lround(sw / aspect);
    if (!grow(w, h)) return 0;
    for (int i = 0; i < w * h; i++) base[i] = fill;
    const int ox = (w - sw) / 2, oy = (h - sh) / 2;
    for (int y = 0; y < sh; y++) memcpy(base + (size_t)(y + oy) * w + ox, src + (size_t)y * sw, (size_t)sw * 4);
    base_w = w; base_h = h;
    return 1;
}

/* What to show: 0 black, -1 the title, 1-13 a table. A table's art while
 * it runs; in PINBALL's menus the title, once there is one. With --table,
 * PINBALL is only passed through: between games the table's art stays. */
static int showing(void)
{
    const int title_ok = have_title || own_of(0) != NULL;
    if (running) return art[running] || own_of(running) ? running : 0;
    const int art_ok = last && (art[last] || own_of(last));
    if (g_auto_on && art_ok) return last;
    if (title_ok) return -1;
    return art_ok ? last : 0;                    /* no map, no title: the last table's */
}

static int make_base(int what, double aspect)
{
    static const uint32_t black[16 * 9] = { 0 };
    const Own *o = what >= 0 ? own_of(what) : own_of(0);
    if (what && o) return fit(o->px, o->w, o->h, aspect, 0xFF000000u);
    if (what == -1) return fit(title, PAGE_W, TITLE_ROWS, aspect, title[0]);   /* the band's own ground round it */
    if (what > 0) {
        int x0, y0, x1, y1;
        if (!backbox_crop(what, PAGE_W, art_h[what], aspect, &x0, &y0, &x1, &y1)) return 0;
        const int w = x1 - x0, h = y1 - y0;
        if (!grow(w, h)) return 0;
        for (int y = 0; y < h; y++) memcpy(base + (size_t)y * w, art[what] + (size_t)(y0 + y) * PAGE_W + x0, (size_t)w * 4);
        base_w = w; base_h = h;
        trace("[backbox] table %d: its art, %d,%d-%d,%d of its page, for a window of %.3f\n", what, x0, y0, x1, y1, aspect);
        return 1;
    }
    return fit(black, 16, 9, aspect, 0xFF000000u);
}

/* A channel's value lit: brighter by g (its own colour, and a little white:
 * black stays dark, so a picture glows rather than fogs), darker by d */
static void lit_table(uint8_t lut[256], double g, double d)
{
    for (int c = 0; c < 256; c++) {
        const double v = (c * (1 + g * 1.3) + (255 - c) * g * 0.1) * d;
        lut[c] = (uint8_t)(v > 255 ? 255 : v);
    }
}

int backbox_picture(double aspect, const uint32_t **px, int *w, int *h)
{
    if (aspect <= 0) aspect = 16.0 / 9;
    const int what = showing();
    int changed = 0;
    if (what != made.what || fabs(aspect - made.aspect) > 1e-6 || !base_cap) {
        if (!make_base(what, aspect)) { *px = NULL; *w = *h = 0; return 0; }
        made.what = what; made.aspect = aspect; made.q_glow = made.q_dim = -1;
        changed = 1;
    }
    double g, d;
    glow_now(&g, &d);
    const int qg = (int)lround(g * 64), qd = (int)lround(d * 64);
    if (changed || qg != made.q_glow || qd != made.q_dim) {
        const int n = base_w * base_h;
        if (!qg && qd == 64) memcpy(out, base, (size_t)n * 4);
        else {
            uint8_t lut[256];
            lit_table(lut, qg / 64.0, qd / 64.0);
            for (int i = 0; i < n; i++) {
                const uint32_t c = base[i];
                out[i] = 0xFF000000u | (uint32_t)lut[c >> 16 & 0xFF] << 16 | (uint32_t)lut[c >> 8 & 0xFF] << 8 | lut[c & 0xFF];
            }
        }
        made.q_glow = qg; made.q_dim = qd;
        changed = 1;
    }
    *px = out; *w = base_w; *h = base_h;
    return changed;
}
