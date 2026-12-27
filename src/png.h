/*
 * png.h - screenshots as PNG (png.c), for the game and the settings tool.
 * The same picture always gives the same bytes: nothing of the time or the
 * machine goes into a file. 0: not written.
 */
#pragma once
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* px: four bytes a pixel, blue, green, red and one that is not kept; rows top
 * first, `pitch` bytes apart. Written as RGB. */
int png_write_bgrx(const char *path, const void *px, int w, int h, size_t pitch);

/* A byte a pixel, pal its 256 colours (r, g, b): written with that palette */
int png_write_pal(const char *path, const uint8_t *px, int w, int h, const uint8_t *pal);

/* A picture's file name: `path` without a ".png" or ".bmp" at its end, then
 * `suffix` and ".png" */
void png_name(char *out, size_t size, const char *path, const char *suffix);

#ifdef __cplusplus
}
#endif
