/*
 * png.c - screenshots as PNG (png.h): lossless, and a fraction of a BMP's size
 * on these pictures. No library: deflate with its fixed codes and a short
 * search for repeats. Rows are unfiltered: flat pixel art repeats as it is,
 * and tools/conformance.py reads them with the standard library alone.
 */
#include "png.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- deflate ---------------------------------------------------------------- */

#define WINDOW 32768
#define HASHES 32768
#define TRIES 32               /* earlier places looked at for the longest repeat */

typedef struct { uint8_t *p; size_t n; uint32_t acc; int nacc; } Out;

static void bits(Out *o, uint32_t v, int n)            /* the lowest first */
{
    o->acc |= v << o->nacc;
    for (o->nacc += n; o->nacc >= 8; o->nacc -= 8, o->acc >>= 8) o->p[o->n++] = (uint8_t)o->acc;
}

static void code(Out *o, uint32_t c, int n)            /* a Huffman code: the highest first */
{
    uint32_t r = 0;
    for (int i = 0; i < n; i++) r |= ((c >> i) & 1) << (n - 1 - i);
    bits(o, r, n);
}

static void symbol(Out *o, int s)                      /* a literal, the end (256) or a length's code */
{
    if (s < 144) code(o, 0x30 + s, 8);
    else if (s < 256) code(o, 0x190 + s - 144, 9);
    else if (s < 280) code(o, s - 256, 7);
    else code(o, 0xC0 + s - 280, 8);
}

static void repeat(Out *o, int len, int back)
{
    static const uint16_t len_at[29] = { 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
                                         35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258 };
    static const uint8_t len_more[29] = { 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0 };
    static const uint16_t far_at[30] = { 1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769,
                                         1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577 };
    static const uint8_t far_more[30] = { 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13 };
    int l = 28, d = 29;
    while (len_at[l] > len) l--;
    while (far_at[d] > back) d--;
    symbol(o, 257 + l);
    bits(o, (uint32_t)(len - len_at[l]), len_more[l]);
    code(o, (uint32_t)d, 5);
    bits(o, (uint32_t)(back - far_at[d]), far_more[d]);
}

static uint32_t adler(const uint8_t *p, size_t n)
{
    uint32_t a = 1, b = 0;
    for (size_t i = 0; i < n; ) {
        const size_t stop = n - i > 5552 ? i + 5552 : n;
        for (; i < stop; i++) { a += p[i]; b += a; }
        a %= 65521; b %= 65521;
    }
    return b << 16 | a;
}

static void big(uint8_t *p, uint32_t v) { p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v; }

/* `in` as a zlib stream; NULL: no memory */
static uint8_t *pack(const uint8_t *in, size_t n, size_t *len)
{
    Out o = { malloc(n + n / 8 + 64), 0, 0, 0 };
    int32_t *head = malloc((HASHES + WINDOW) * sizeof *head), *prev = head + HASHES;
    if (!o.p || !head) { free(o.p); free(head); return NULL; }
    memset(head, 0xFF, HASHES * sizeof *head);
    o.p[o.n++] = 0x78; o.p[o.n++] = 0x01;
    bits(&o, 1, 1); bits(&o, 1, 2);                    /* one block, the last, of the fixed codes */
    #define HASH(i) ((((uint32_t)in[i] | (uint32_t)in[(i) + 1] << 8 | (uint32_t)in[(i) + 2] << 16) * 2654435761u) >> 17)
    #define SEEN(i) do { const uint32_t h_ = HASH(i); prev[(i) % WINDOW] = head[h_]; head[h_] = (int32_t)(i); } while (0)
    for (size_t i = 0; i < n; ) {
        int best = 0, back = 0;
        if (i + 2 < n) {
            const int most = n - i < 258 ? (int)(n - i) : 258;
            int32_t j = head[HASH(i)];
            for (int t = 0; t < TRIES && j >= 0 && i - (size_t)j < WINDOW; t++, j = prev[j % WINDOW]) {
                if (in[j + best] != in[i + best]) continue;
                int k = 0;
                while (k < most && in[j + k] == in[i + k]) k++;
                if (k > best) { best = k; back = (int)(i - (size_t)j); if (k == most) break; }
            }
            SEEN(i);
        }
        if (best < 3) { symbol(&o, in[i++]); continue; }
        repeat(&o, best, back);
        for (size_t end = i + (size_t)best, k = i + 1; k < end && k + 2 < n; k++) SEEN(k);
        i += (size_t)best;
    }
    #undef SEEN
    #undef HASH
    symbol(&o, 256);
    bits(&o, 0, 7);                                    /* what is left of the last byte */
    big(o.p + o.n, adler(in, n));
    free(head);
    *len = o.n + 4;
    return o.p;
}

/* ---- the file --------------------------------------------------------------- */

static uint32_t crc(uint32_t c, const uint8_t *p, size_t n)
{
    static uint32_t of[256];
    if (!of[1])
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t v = i;
            for (int k = 0; k < 8; k++) v = v & 1 ? 0xEDB88320u ^ v >> 1 : v >> 1;
            of[i] = v;
        }
    while (n--) c = of[(c ^ *p++) & 255] ^ c >> 8;
    return c;
}

static void chunk(FILE *f, const char *name, const uint8_t *data, size_t n)
{
    uint8_t h[8], t[4];
    big(h, (uint32_t)n);
    memcpy(h + 4, name, 4);
    big(t, crc(crc(0xFFFFFFFFu, h + 4, 4), data, n) ^ 0xFFFFFFFFu);
    fwrite(h, 1, 8, f);
    if (n) fwrite(data, 1, n, f);
    fwrite(t, 1, 4, f);
}

/* rows: h of them, each a filter byte of 0 and its pixels */
static int put(const char *path, const uint8_t *rows, size_t n, int w, int h, int kind, const uint8_t *pal)
{
    size_t len;
    uint8_t *z = pack(rows, n, &len);
    FILE *f = z ? fopen(path, "wb") : NULL;
    if (!f) { free(z); return 0; }
    uint8_t ih[13] = { 0, 0, 0, 0, 0, 0, 0, 0, 8, 0, 0, 0, 0 };   /* 8 bits; deflate, no interlace */
    big(ih, (uint32_t)w); big(ih + 4, (uint32_t)h);
    ih[9] = (uint8_t)kind;
    fwrite("\x89PNG\r\n\x1a\n", 1, 8, f);
    chunk(f, "IHDR", ih, sizeof ih);
    if (pal) chunk(f, "PLTE", pal, 768);
    chunk(f, "IDAT", z, len);
    chunk(f, "IEND", NULL, 0);
    free(z);
    const int ok = !ferror(f);
    return fclose(f) == 0 && ok;
}

int png_write_bgrx(const char *path, const void *px, int w, int h, size_t pitch)
{
    if (w <= 0 || h <= 0) return 0;
    const size_t row = 1 + (size_t)w * 3, n = row * (size_t)h;
    uint8_t *rows = malloc(n);
    if (!rows) return 0;
    for (int y = 0; y < h; y++) {
        const uint8_t *s = (const uint8_t *)px + (size_t)y * pitch;
        uint8_t *d = rows + (size_t)y * row;
        *d++ = 0;
        for (int x = 0; x < w; x++, s += 4, d += 3) { d[0] = s[2]; d[1] = s[1]; d[2] = s[0]; }
    }
    const int ok = put(path, rows, n, w, h, 2, NULL);
    free(rows);
    return ok;
}

int png_write_pal(const char *path, const uint8_t *px, int w, int h, const uint8_t *pal)
{
    if (w <= 0 || h <= 0) return 0;
    const size_t row = 1 + (size_t)w, n = row * (size_t)h;
    uint8_t *rows = malloc(n);
    if (!rows) return 0;
    for (int y = 0; y < h; y++) {
        rows[(size_t)y * row] = 0;
        memcpy(rows + (size_t)y * row + 1, px + (size_t)y * w, (size_t)w);
    }
    const int ok = put(path, rows, n, w, h, 3, pal);
    free(rows);
    return ok;
}

void png_name(char *out, size_t size, const char *path, const char *suffix)
{
    size_t n = strlen(path);
    if (n >= 4 && path[n - 4] == '.') {
        char e[4] = { 0 };
        for (int i = 0; i < 3; i++) e[i] = (char)(path[n - 3 + i] | 0x20);
        if (!strcmp(e, "png") || !strcmp(e, "bmp")) n -= 4;
    }
    snprintf(out, size, "%.*s%s.png", (int)n, path, suffix);
}
