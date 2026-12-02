/*
 * displays.h - how --cabinet numbers the displays, the same in the game
 * (host.c) and the settings tool (config/main.cpp): left to right, then top
 * to bottom, by where each is on the desktop.
 *
 * Not the order SDL lists them in: that is the video driver's, and differs
 * between X11 (XWayland, which the game prefers in a cabinet, as it can
 * place windows) and Wayland (the tool's), and under Wayland can change from
 * one boot to the next. Where a display is stays the same. (Windows numbers
 * them its own way, the main display first: host.c's displays_list.)
 */
#pragma once

/* order[k]: which of the n displays (x[i], y[i] their top left corners) is
 * number k */
static inline void display_order(const int *x, const int *y, int n, int *order)
{
    for (int i = 0; i < n; i++) order[i] = i;
    for (int i = 1; i < n; i++)
        for (int j = i; j > 0; j--) {
            const int a = order[j - 1], b = order[j];
            if (x[b] > x[a] || (x[b] == x[a] && y[b] >= y[a])) break;
            order[j - 1] = b; order[j] = a;
        }
}
