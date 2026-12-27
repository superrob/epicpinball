# Conformance

```
py tools/conformance.py            # needs your game data in original/ and a build
py tools/conformance.py --update   # record the current count as the new baseline
py tools/conformance.py --keep     # leave the frames, audio and logs in work/conformance/
```

Current figure (2026-12-22, Linux): **206/206.** The whole run takes under two minutes:
headless time is deterministic and runs far faster than real time
([architecture](architecture.md#time)). On Linux what a run writes (about
1.3 GB) is held in memory, in `/dev/shm`, and dropped at the end; with less
than 3 GB to spare, on Windows and macOS, or with `--keep`, the frames, audio
and logs stay in `work/conformance/` to explain any FAIL. On macOS (Apple Silicon, 2026-12-22):
193/193 of 206, the HD checks run with `work/hd/venv/bin/python`; the 13
`--3d` checks are skipped there.

It runs `build\Release\epicpinball.exe` on Windows, `build-linux/epicpinball`
on Linux and `build-macos/epicpinball` on macOS (`python3 tools/conformance.py`), or whatever `EPIC_EXE` names. The
two builds' frames matched bit for bit when last compared (2026-10-22): the
lifted C and the machine are the same code under either compiler. The 11 cabinet checks and the 8 backbox
checks are Linux only; Windows prints them as skipped and does not count them against the baseline. The 18
HD checks need numpy and Pillow for `tools/hd_tables.py` and are skipped the same way without them; the 13 `--3d` checks need those too, Linux, and OpenGL 3.3. The
feedback checks are written for both but have only been run on Linux, so the
baseline of 206 is unproven on Windows. They need `work/feedback`, which the
harness makes first (`tools/feedback_map.py`).

## What it checks, and why that is the ground truth

There is no reference build to diff frames against — the original only runs
under DOSBox — so the checks are things the original visibly does, run headless
with scripted keys (`--keys`) and fixed-time frame grabs (`--shot-at`). Each
table is reached the way a player reaches it: BEGIN, down the list, ENTER, PLAY
GAME, then SPACE to start, the plunger every few seconds, and both flippers.

| Check | Fails when |
|---|---|
| lift *image*: every instruction form handled (16 images) | `tools/lift.py` met an instruction lift16 emitted as `UNHANDLED` |
| boot: clean exit, no dispatch misses | the process crashed, or the guest reached an address with no lifted function |
| boot: SETUP check answered, sound drivers placed | PINBALL did not get past its SETUP check, or never loaded the MASI mixer and SB driver |
| boot: menu on screen | 22 s in (past the notice and the intro), the frame is not a graphics picture with the menu drawn |
| table *n*: clean exit, PINBALL ran EP*n*.EXE, no dispatch misses (×13) | the menu did not EXEC the table chosen, or anything along the way missed |
| table *n*: 320×240 playfield with 32+ colours | the table is not in its Mode X 320×240 view, or it is drawn in a handful of colours |
| table *n*: scoreboard in the split screen | the rows below line compare are dark: the split is wrong or the dot matrix was not drawn |
| table *n*: the view moves in play | no frame of play (one a second) differs from the one 12 s in by over 2% of the playfield — no ball, no scrolling |
| table *n*: SB16 stereo stream started | the SB driver never started an SB16 stereo auto-init transfer |
| table *n*: audio | the WAV the run wrote is near silent |
| remaster table 1, 9: whole table is the page the screen scrolls over | `--whole-table`'s frame does not contain, row for row, the playfield the game showed at the same moment: the wrong page, or offset ([remaster](remaster.md#the-whole-table)) |
| remaster table 1, 9: scoreboard under the whole table | the whole-table frame's last rows are dark |
| remaster table 1, 9: presenter letterboxes it at 1280x720 | `--present 1280x720` did not draw the picture where a square-pixel table belongs (no Direct3D 11, or the shader is wrong) |
| remaster table 1, 9: a dark blur of the picture beside it | the bars are black, or as bright as the picture |
| cabinet menu: on the playfield, the scoreboard black, and --stretch leaves it in shape | `--cabinet` with no table up changed the menu, or showed something on the scoreboard, or `--stretch` stretched the menu |
| cabinet table 1, 9: the playfield is the front page, no scoreboard | it is not 320×399 (394) rows that start exactly at one page's first row (read through `EPIC_VRAM0`, past the composer) and hold the view the game shows |
| cabinet table 1, 9: the scoreboard is the rows under the split | it is not, pixel for pixel, the game's split rows at the same moment |
| cabinet table 1, 9: both the same with the scoreboard hidden (Enter) | Enter took the scoreboard off the cabinet's second screen, or put part of it on the playfield |
| cabinet table 1, 9: --rotate 90 presents the same picture, turned | a pixel of `--present 1280x720 --rotate 90` differs from `--present 720x1280` turned |
| cabinet table 1, 9: --stretch fills the display with it, turned too | `--stretch --present 1080x1920` left an edge black or is under 95% the playfield sampled to fill (nearest), or `--rotate 90` of it is not the same picture turned |
| feedback table 1, 9: a flipper event for each press unless tilted, within 20 ms | a press was missed, doubled or late |
| feedback table 1, 9: ball release, launch and bumpers are felt | the map or the watcher no longer sees the game's events |
| feedback table 1, 9: watching changes no pixel and no sample | `--feedback-log` altered the run: the watcher is no longer read-only |
| plunger table 1, 9: a sensor at rest changes no pixel and no sample | the plunger wrote to the table with nobody touching it |
| plunger table 1, 9: a full pull launches as hard as Space | a scripted sensor's release and a held Space give different strengths |
| backbox: the Epic Pinball title in the main menu and the table list | `--backbox`'s picture in the menu is not the menu's own top 81 rows, centred at 16:9, or the list shows anything else |
| backbox: table 1, 9 is its own art, from its page (or the backglass drawn from it) | under 85% of it matches the part of the playfield shot the run names (the lamps may have changed since it was taken); or, where `tools/backbox_art.py` has drawn `work/backbox/tableN.png`, that is not what is shown, whole at 1920×1080 |
| backbox: tables 1 and 9 differ | both tables showed the same picture |
| backbox: a picture of your own takes the art's place | `saves/backbox/table1.bmp` (32×18, red and blue halves) is not what is shown |
| backbox: lanes lit flashes it; back as it was within a second; a tilt darkens it | at table 1's lanes lit (40.16 s) it is not over 1.5× as bright, a second later not back within 2%, after its tilt not under half |
| hd: table 1, 9, --cabinet's playfield; table 9, the whole table: with pages of its own pixels, the game's own picture four times the size | `tools/hd_tables.py --scaler nearest` built the table's HD page into the run's save folder, and a `--hd` shot is not the same run's shot without it, each pixel four times, byte for byte, in any of 61 frames of a game, 24 of them through a pull of the plunger and 24 through one press of a flipper: `src/hd.c` showed an HD pixel where the page was not as it was made from, or went through the palette wrongly |
| hd: table 1 dimmed between balls was among those frames | the scripted game never dimmed, so the palette's part went untested |
| hd: table 9's flipper at rest, on its way and up was among those frames | the frames through the press show fewer than four different pictures of the table's foot, so the flipper's pictures went untested |
| hd: table 9's plunger at rest, on its way back and pulled was among those frames | the frames through the pull show fewer than four different pictures of the plunger's window, so the plunger went untested |
| hd: a cabinet's plunger at rest changes no pixel of it | with a scripted sensor at rest (`--plunger-trace`), a shot with or without `--hd` is not the one without the sensor |
| hd: a cabinet's plunger pulled with the ball in play: the game's picture is as it was, the HD plunger is pulled back, and nothing else differs | the game's own shot changed (it should not move its plunger: no ball waits); or the `--hd` shot is the game's in the plunger's window (the HD plunger did not follow the sensor), or differs from it anywhere else |
| hd: pulled with a ball waiting: the HD plunger is there before the game's, and nothing else differs | 60 ms into the pull the `--hd` shot is the game's in the plunger's window, or differs outside it; or the game's own plunger never moved, so no ball was waiting and this tested nothing |
| fps: table 1, 9: the game is the same game with it | with `--fps` the run's sound is not, sample for sample, the `--hd` run's: something reached the game |
| fps: table 1, 9: the picture is --hd's but for the ball, which is elsewhere in some frames | a shot differs from `--hd`'s over more than 140 HD pixels each way (a ball and how far it goes in a frame), or fewer than five shots differ at all |
| fps: table 1, 9: the game's balls are on the page where and as its blitter and collision map say | of the balls' pixels the host expected on the page, a tenth or more were otherwise: the place, the picture or the covering colours are wrong |
| fps: every table's map but Enigma's says how its ball is drawn | `tools/feedback_map.py` wrote a map without a `ball` line, or Enigma's with one |
| fps: without --hd it says so, and the picture is the game's own | `--fps` alone stopped the game, said nothing, or changed the picture's size |
| hd: a damaged HD page is refused, and the game shows its own picture | a file that is not an HD page was shown, or stopped the game |
| determinism: two runs, identical frames | the same script twice gave different frames — time leaked into the run |

## Without the game

The data is not redistributable, so on a machine without `original\PINBALL.EXE`
or without a build the harness prints

```
SKIP: no game data in original/ or no build -- conformance needs your own copy (README, Getting Started)
```

and exits 0. A count below `tests/conformance_baseline.json` exits 1.
