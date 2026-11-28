/*
 * feedback.c - table events, to the log and to whoever drives outputs.
 *
 * The log (--feedback-log) has everything, the demo included, a line each:
 *
 *   ms table event on x y a b felt|muted
 *
 * so a scripted run can be checked against what the game did. The sinks (DOF's,
 * the backbox's) get only what a player should feel. An off is never held back.
 */
#include "feedback.h"
#include <stdio.h>
#include <string.h>

static const char *const names[FB_EVENTS] = {
    "flipper_left", "flipper_right", "sling_left", "sling_right",
    "bumper_1", "bumper_2", "bumper_3",
    "launch", "ball_release", "drain", "nudge", "tilt", "knocker",
    "ball_ready", "multiball", "game_start", "game_over",
    "bumper_4", "bumper_5", "bumper_6",
    "hole_1", "hole_2", "hole_3", "hole_4", "hole_5", "ball_held", "kickback",
    "target_1", "target_2", "target_3", "targets_down",
    "rollover_1", "rollover_2", "rollover_3", "rollover_4", "rollover_5", "rollover_6",
    "lanes_lit", "skill_shot", "ramp_1", "ramp_2", "ramp_3",
    "jackpot", "super_jackpot", "award",
    "switch_1", "switch_2", "switch_3", "switch_4", "switch_5", "switch_6", "switch_7", "switch_8",
    "switch_9", "switch_10", "switch_11", "switch_12", "switch_13", "switch_14", "switch_15", "switch_16",
    "switch_17", "switch_18", "switch_19", "switch_20", "switch_21", "switch_22", "switch_23", "switch_24",
    [FB_TABLE_START] = "table_start", [FB_TABLE_END] = "table_end", [FB_TABLE_LOST] = "table_lost",
};
static char lamp_name[FB_LAMPS][10];

/* lamp_1 to lamp_96, made the first time a name is asked for */
static const char *name_of(int e)
{
    if (!*lamp_name[0])
        for (int i = 0; i < FB_LAMPS; i++) snprintf(lamp_name[i], sizeof lamp_name[i], "lamp_%d", i + 1);
    return e >= FB_LAMP_1 && e <= FB_LAMP_96 ? lamp_name[e - FB_LAMP_1] : names[e];
}

static FILE *log_file;
static const FbSink *sinks[2];   /* DOF's (feedback_sink), the backbox's (feedback_also) */
static char table[16];
static int muted;

const char *feedback_name(FbEvent e) { return (unsigned)e < FB_EVENTS ? name_of(e) : "?"; }

int feedback_by_name(const char *name)
{
    for (int i = 0; i < FB_OUTPUTS; i++) if (!strcmp(name, name_of(i))) return i;
    return -1;
}

int feedback_log(const char *path)
{
    log_file = fopen(path, "w");
    return log_file != NULL;
}

void feedback_sink(const FbSink *sink) { sinks[0] = sink; }
void feedback_also(const FbSink *sink) { sinks[1] = sink; }

void feedback_table(double ms, const char *name, const char *bumpers, const char *features)
{
    muted = 0;
    if (!name && *table) feedback_event(ms, FB_TABLE_END, 1, (FbDetail){ 0, 0, 0, 0 });
    for (int i = 0; i < 2; i++)
        if (sinks[i]) {
            sinks[i]->all_off();
            sinks[i]->table(name, name ? bumpers : NULL, name ? features : NULL);
        }
    snprintf(table, sizeof table, "%s", name ? name : "");
    if (name) feedback_event(ms, FB_TABLE_START, 1, (FbDetail){ 0, 0, 0, 0 });
    if (log_file) fflush(log_file);
}

void feedback_mute(int on)
{
    if (on == muted) return;
    muted = on;
    for (int i = 0; on && i < 2; i++) if (sinks[i]) sinks[i]->all_off();
}

void feedback_event(double ms, FbEvent e, int on, FbDetail d)
{
    if (log_file)
        fprintf(log_file, "%.2f %s %s %d %d %d %d %d %s\n", ms, *table ? table : "-",
                feedback_name(e), on, d.x, d.y, d.a, d.b, muted ? "muted" : "felt");
    for (int i = 0; i < 2; i++)
        if (sinks[i] && e < FB_OUTPUTS && (!on || !muted)) sinks[i]->event(e, on);
}

void feedback_all_off(void)
{
    for (int i = 0; i < 2; i++) if (sinks[i]) sinks[i]->all_off();
}

void feedback_close(void)
{
    for (int i = 0; i < 2; i++)
        if (sinks[i]) {
            sinks[i]->all_off();
            sinks[i]->table(NULL, NULL, NULL);
            sinks[i] = NULL;
        }
    if (log_file) { fclose(log_file); log_file = NULL; }
}
