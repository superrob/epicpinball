/*
 * machine.h - the DOS machine under the lifted game: shared state between
 * src/*.c. The generated code never includes this; it sees lifted.h only.
 */
#pragma once
#include "lifted.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef _WIN32                        /* Linux: the few MSVC names the machine uses */
#include <strings.h>
#include <sys/stat.h>
#define _stricmp strcasecmp
#define _strnicmp strncasecmp
#define _mkdir(d) mkdir(d, 0777)
typedef struct { long left, top, right, bottom; } RECT;   /* Win32's, for the presenter */
#endif

extern CPU g_cpu;
extern uint16_t g_psp_seg;           /* the running program (dos.c) */

typedef struct {
    const char *datadir;      /* the game's files (read) */
    const char *savedir;      /* where CONFIG and saved games go (read+write) */
    int headless;             /* no window: render offscreen */
    const char *record;       /* --record out.mp4 */
    double seconds;           /* stop after this long (0 = never) */
    const char *keys;         /* scripted input: "ms:key,ms:key" */
    const char *shots;        /* --shot-at "ms:file.bmp,..." */
    const char *wav;          /* --wav out.wav: the audio, no ffmpeg needed */
    int mute;
    int trace;                /* RECOMP_TRACE-ish logging of DOS calls */
    const char *args;         /* game command line tail */
    int window;               /* window size, multiples of 320x240 */
    int fullscreen;
    const char *scale;        /* --scale MODE: sharp | smooth | crt | nearest | integer */
    const char *look;         /* --look natural | vivid */
    const char *bars;         /* --bars blur | black */
    int whole;                /* --whole-table */
    int classic;              /* --classic: the game's own picture, no remaster */
    int present_w, present_h; /* --present WxH: --shot-at frames through the presenter */
    int realtime;             /* headless, but on the wall clock */
    int cabinet;              /* --cabinet: the playfield and the scoreboard, a window each */
    const char *rotate;       /* --rotate 0|90|180|270 */
    const char *display;      /* --playfield-display N */
    const char *score_window; /* --score-window X,Y,W,H */
    const char *feedback_log; /* --feedback-log FILE: table events */
    const char *switch_log;   /* --switch-log FILE, testing: each switch colour the ball is handled on, and where */
    const char *plunger_trace;/* --plunger-trace "ms:percent,...": a scripted sensor */
    const char *nudge_trace;  /* --nudge-trace "ms:x,y,...": a scripted accelerometer */
    int dof;                  /* --dof: cabinet outputs through dof/'s helper */
    int stretch;              /* --stretch: with --cabinet, the playfield fills its display */
    int dmd;                  /* --dmd: a 128x32 DMD of the table in a window, its messages off the playfield */
    int dmd_device;           /* --dmd-device: the same on a real DMD, through dmd/'s helper */
    int ssf;                  /* --ssf: 7.1, the board's sounds on the cabinet's exciters */
    const char *ssf_volumes;  /* --ssf-volumes FX,ROLL: over [ssf]'s */
    int setup;                /* --setup: SETUP.EXE, the sound-card menu, in PINBALL's place */
    int table;                /* --table N: straight to table N's game, out when it is quit; 0 none */
    int autoplay;             /* --autoplay, testing: flips, launches and starts games itself */
    int backbox;              /* --backbox: with --cabinet, a backbox screen: the table's art, flashing */
    const char *backbox_display;   /* --backbox-display N: its display */
    const char *dmd_display;  /* --dmd-display N: with --cabinet --dmd, the DMD filling a display of its own */
    int hd;                   /* --hd: a table's page at four times its size, from work/hd/ (tools/hd_tables.py) */
    int fps;                  /* --fps: with --hd, as many pictures a second as the display shows, the balls where they are in each (motion.c) */
    int fps_rate;             /* --fps-rate N: that many instead */
    int scene;                /* --3d: a table as a 3D scene, from work/3d/ (tools/table3d.py) */
    const char *room_light;   /* --room-light N: its room's light, in percent */
    const char *camera;       /* --camera N: the desktop camera's degrees above the playfield */
    const char *eye;          /* --eye UP,BACK: with --cabinet, where the player's eyes are, in percent of the table's length */
    int shot_pages;           /* --shot-pages: with each --shot-at, NAME-page.bmp, the table's page as its own bytes */
} Options;
extern Options g_opt;

/* The remaster's picture (host.c keeps it in epicpinball.ini, present.c draws it) */
enum { PRESENT_SHARP, PRESENT_SMOOTH, PRESENT_CRT, PRESENT_NEAREST, PRESENT_INTEGER, PRESENT_MODES };
typedef struct {
    int mode;                 /* PRESENT_* */
    int look;                 /* 0 natural, 1 vivid */
    int bars;                 /* beside the picture: 0 black, 1 a blur of it */
    int whole;                /* the whole table, no scrolling (vga_compose_table) */
    int rot;                  /* --cabinet: quarter turns clockwise */
    int stretch;              /* --cabinet: the playfield fills its window, out of shape */
} Present;
extern int g_audio_smooth;    /* audio.c: interpolate the DSP's samples (else hold them) */

uint64_t host_us(void);
void     trace(const char *fmt, ...);
void     fatal(const char *fmt, ...);

/* dos.c */
void dos_boot(CPU *cpu);
void dos_exit(int code);              /* longjmps back to main */
void dos_quit(int code);              /* the host leaving: every program running ends, not only the innermost */
uint16_t bios_stub_seg(void);
int  bios_builtin(CPU *cpu, unsigned num);   /* the BIOS/DOS behind an unhooked vector */
void bios_key_push(uint8_t scan, uint8_t ascii);

/* images.c: which lifted program or driver owns an address */
void images_placed(const char *file, const uint8_t *raw, uint32_t rawlen, uint16_t seg, uint32_t len);
void images_gone(uint16_t seg);
void (*images_lookup(uint16_t seg, uint16_t off))(CPU *);
const LiftedImage *images_at(uint16_t seg);
uint16_t images_lifted_at(const char *file);      /* its load segment, 0 if not lifted */
void images_miss(const char *how, uint16_t seg, uint16_t off);

/* machine.c: PIC, PIT, keyboard controller, speaker, IRQ delivery */
void machine_init(void);
void kbd_scancode(uint8_t sc);        /* from the host: one byte of a make/break */
int  machine_port_in(uint16_t port, uint8_t *v);
int  machine_port_out(uint16_t port, uint8_t v);
void call_vector(CPU *cpu, unsigned vec);    /* run whatever is in the IVT, as INT would */
uint64_t pit_now(void);
uint64_t emu_us(void);                /* see machine.c: wall clock, or deterministic */
void machine_port_wait(unsigned us);  /* a polled port read costs emulated time */
void machine_paused(uint64_t us);     /* wall-clock time the guest did not see */
void machine_fast(int on);            /* --table: emulated time as fast as it goes, or the clock again */
int  machine_is_fast(void);
void machine_report(void);               /* emulated time in PIT ticks (1.193182 MHz) */
#define PIT_HZ 1193182.0

/* vga.c */
void vga_init(void);
void vga_start(void);
void vga_set_mode(int m);
int  vga_mode(void);
int  vga_port_in(uint16_t port, uint8_t *v);
int  vga_port_out(uint16_t port, uint8_t v);
void vga_dac_set(int i, uint8_t r, uint8_t g, uint8_t b);
void vga_dac_get(int i, uint8_t *r, uint8_t *g, uint8_t *b);
uint8_t vga_vram_peek(uint32_t i);    /* vram[(address << 2) | plane] */
void vga_vram_poke(uint32_t i, uint8_t v);
void vga_compose(uint32_t *out, int *w, int *h);
int  vga_compose_table(uint32_t *out, int *w, int *h);   /* the whole table, or 0 */
int  vga_table_up(void);              /* a table is on screen (Mode X 240), not a menu */
int  vga_compose_playfield(uint32_t *out, int *w, int *h);   /* --cabinet's playfield: 1 if it is a table */
int  vga_compose_score(uint32_t *out, int *w, int *h);   /* --cabinet's scoreboard, or 0 */
int  vga_page_bytes(uint8_t *out, int *w, int *h, uint8_t *pal, int whole);   /* the front page's own bytes and the DAC, or 0 */
int  vga_bar_row(void);               /* the last vga_compose(_table)'s row of video address 0 (the bar), or -1 */
#define FRAME_PIXELS (640 * 480)      /* what any of them may write */
extern int g_tick_hold, g_recomp_tick_budget;

/* audio.c: Sound Blaster DSP + 8237 DMA, PC speaker */
void audio_init(void);
void audio_advance(uint64_t pit_ticks);    /* render up to this emulated time */
int  audio_port_in(uint16_t port, uint8_t *v);
int  audio_port_out(uint16_t port, uint8_t v);
void audio_speaker(int gate, uint16_t divisor);
void audio_driver(const char *file, const uint8_t *d, uint32_t len);   /* a MASI driver was loaded */
int  audio_dma_read8(int ch, uint8_t *b);       /* a byte through DMA channel 0-3; 0 if it is not running */
int  audio_dma_read16(int ch, uint16_t *w);     /* a word through channel 4-7 */
/* gus.c: a Gravis Ultrasound, when its driver is loaded */
void gus_configure(int on, uint16_t base, int irq, int dma);
int  gus_port_in(uint16_t port, uint8_t *v);
int  gus_port_out(uint16_t port, uint8_t v);
void gus_sample(int *l, int *r);
int  gus_irq_pending(void);
int  gus_irq_line(void);
void gus_irq_ack(void);
/* pas.c: a Pro Audio Spectrum, when its driver is loaded, and MVSOUND.SYS */
void pas_configure(int on, uint16_t base);
int  pas_port_in(uint16_t port, uint8_t *v);
int  pas_port_out(uint16_t port, uint8_t v);
void pas_sample(int *l, int *r);
int  pas_mvsound(CPU *c);                       /* its INT 2Fh calls; 1 if it was one */
void audio_shutdown(void);

/* host.c: window or offscreen, input, presentation, recording */
void host_init(void);
void host_frame(void);                /* present + pump, at most once per refresh */
void host_audio(const int16_t *stereo, int frames);
void host_audio_ssf(const int16_t *front, const int16_t *exciters, int frames);   /* --ssf: + 4 exciters a frame */
void host_shutdown(void);
#define AUDIO_RATE 44100
