# The remaster

Everything here sits around the game's own code and changes nothing it does:
the tables, their physics and their timing are the recompiled originals. The
pieces follow the other pcrecomp recomps: the presenter is the Gunman
Chronicles recomp's, the blurred bars and the settings menu are Red Alert 2's,
`controller.ini` is Gunman's. `--classic` turns all of it off.

| Key | |
|---|---|
| **F5** | with `--cabinet`: stretch the table to fill its display, or back ([below](#cabinet-mode)) |
| **F6** | with `--cabinet`: turn the playfield ([below](#cabinet-mode)) |
| **F7** | whole table, or the game's scrolling view |
| **F8** | with `--3d`: the room's light ([3D tables](3d.md)) |
| **F9** | colour: natural, vivid |
| **F10**, right-click | the settings menu |
| **F11**, **Alt+Enter** | fullscreen (borderless, on the window's monitor) |
| **F12** | scaling: sharp → smooth → CRT → nearest → integer |
| **PrtSc** | screenshot of what is on screen, to `screenshots\` |

The game never uses F7–F12 or the mouse, so taking them costs it nothing. Nor
does it use F5 and F6 in play (in the menus, like any key, they end the intro),
and only cabinet mode takes those.

## The whole table

![The whole of Super Android in a 16:9 window](screenshots/whole-table.png)

Epic Pinball's tables are taller than the screen. The game draws each one
whole into video memory and scrolls by moving the CRTC's start address, so a
320×240 monitor sees 221 rows (211 on tables 9–13) of a table of nearly 400, with the dot-matrix
scoreboard under them (the line-compare split, see
[architecture](architecture.md)).

Video memory holds the table twice, in two pages that share what the
scoreboard leaves of the 64 KB plane, for flicker-free page flipping:

| | scoreboard | page 1 | page 2 | apart |
|---|---|---|---|---|
| tables 1–8 | 19 rows shown, 20 kept | offset 1600 | offset 33600 | 400 rows |
| tables 9–13 | 29 rows shown, 30 kept | offset 2400 | offset 34000 | 395 rows |

The second page runs to the end of the 64 KB plane, which makes a page 399
rows on tables 1–8 and 394 on 9–13. The start address says which page is in
front; `vga_compose_table` (src/vga.c) draws that page from its first row and
the scoreboard under it, 320×418 or 320×423. Enter slides the scoreboard
away by moving the split; the pages don't move, so their places come from
its full height, and with it gone the screen shows as usual. The ball is in the page wherever
it is on the table, because the game draws it there before it flips. Nothing
is redrawn or guessed: it is the game's own picture, more of it.

The layout comes from the start addresses every table actually writes
(logged over a scripted game on all thirteen) and is derived from the CRTC
registers at run time, so no table has a constant of its own. Menus, the
intro and anything that is not a table in Mode X 240 with a split show as
usual.

## Cabinet mode

```sh
./epicpinball.sh --cabinet
```

For a virtual pinball machine, on Linux or Windows. Two windows, neither with decorations:

**The playfield** fills a display. It is the table's front page alone, 320×399
(tables 9–13: 320×394) in square pixels: no scoreboard, whatever the game is
doing with its own. **F6** turns it 90° clockwise, round to upright again,
with everything in it: menus, intro, scanlines, bars. Turned on a 16:9 screen
the table fills the height and about 70% of the length. **F5** stretches it to
every pixel of the display, out of its shape, and back; turned or not, with
the scaling and the CRT look as they are. Only a table is stretched: the menus,
before a table and after leaving one, keep their shape, and so does the
scoreboard. F5 stretching works on a real cabinet.

**The scoreboard** is the rows the game keeps at the top of video memory,
320×19 (tables 9–13: 320×29), in their own shape with black round them. The
game goes on drawing them when Enter hides its scoreboard, so this window
stays live. It is black when no table is up. Drag it to move it, drag an edge
to resize it; right-click is still the settings.

For exciters, `--ssf` puts the board's sounds on them, placed on the table
([ssf](ssf.md)).

With a DMD (`--dmd` or `--dmd-device`, [dmd](dmd.md)) there is no scoreboard
window: the DMD shows it, `--dmd` in a window of its own placed the same way
(`dmd_window` in `[cabinet]`).

Messages are where the game puts them: on the playfield for tables 1–8, in
the scoreboard for 9–13. Those about keys a cabinet has not got are left
out: the help screens before a game (USE UP/DOWN ARROW KEYS TO VIEW ALL OF
THE PLAYFIELD, USE SHIFT KEYS TO CONTROL THE FLIPPERS, PRESS ENTER TO REMOVE
THE SCORE BOARD), PRESS SPACE TO BEGIN, and the PRESS ENTER under the bonus.
The gameplay tips between the help screens stay. On 9-13 the scoreboard is
blank while one of them would be up ([dmd](dmd.md#messages-a-cabinet-does-not-show)).

To set a machine up:

1. Start it once. It lists the displays:
   `[cabinet] display 1: DP-2 1280x390 at 1920,0`.
2. If the playfield is on the wrong one, find its number there and set
   `playfield_display` in `saves/epicpinball.ini` (or pass
   `--playfield-display N` each time). On Linux the displays are numbered
   by where they are on the desktop, left to right, then top to bottom, as
   the settings tool numbers them, whichever video driver lists them: SDL's
   own order is the driver's (X11, which a cabinet run prefers, and Wayland
   list them differently, and Wayland's can change between boots). On
   Windows the main display is first, then the same. Numbers change when a
   display is moved or plugged in elsewhere.
3. Press F6 until the table reads from the front of the machine.
4. Drag and resize the scoreboard into place, or pass
   `--score-window X,Y,W,H`. With one display it starts at the top, over the
   playfield; with more, in the middle of another.

```ini
[cabinet]
rotation=90           ; 0, 90, 180, 270: F6 writes it
stretch=0             ; 1: a table fills its display; F5 writes it
playfield_display=0
score_window=1920,0,1280,116
dmd_window=1920,0,1024,256  ; with --dmd: the DMD window's place
backbox_display=-1    ; with --backbox: its display; -1 the first that is not the playfield's
backbox_look=sharp    ; its scaling: sharp, smooth, crt, nearest, integer
eye_height=100        ; with --3d: the player's eyes over the display, percent of the table's length (3d.md)
eye_distance=60       ; and in front of its foot
; hide_messages=USE UP/DOWN ARROW KEYS TO|PRESS SPACE TO BEGIN   ; replaces the list; empty: hide none
```

F5, F6 and dragging are remembered there. `--stretch`, `--rotate`,
`--playfield-display` and `--score-window` win for their run and
are not written. Cabinet runs leave the ordinary window's settings alone
(`whole_table`, `fullscreen`, `window`), and F7, F11 and Alt+Enter do nothing
in one. The keys and the pad work whichever window has the focus, and closing
either quits. F6 is a keyboard key: `controller.ini` presses the game's keys
and cannot press it.

### The backbox

```sh
./epicpinball.sh --cabinet --backbox
```

A third window, filling the backbox's display (by default the first that is
neither the playfield's nor the DMD's; `--backbox-display N` or
`backbox_display`). It shows:

- **In PINBALL's menus:** the Epic Pinball title, the band at the top of the
  main menu, taken the first time that menu is up. Black before (the intro).
- **On a table:** the table's own art. Epic Pinball has no backglass, so it is
  the centrepiece of the table's playfield (table 1's android and its SUPER
  ANDROID, table 13's lion and AFRICAN SAFARI), taken from the table's page
  once it has been drawn and has faded in, without the messages the table
  writes over it. The part kept is chosen per table and grows to the
  window's shape: on a 16:9 screen it is the playfield's full width. Table 8
  (Enigma) has little more than its marble there. Leaving the table brings
  the title back; with `--table`, PINBALL is only passed through, so between
  games the table's art stays. Black while a table is first drawn (about a
  second after its game can be played, with `--table`).
- **A backglass drawn from the table**, in place of the cut, where
  `tools/backbox_art.py` has made one. It runs the game headless to show the
  table, then builds the picture from that frame, so it is made from your
  copy and stays in `work/backbox/tableN.png`, never in the repository. All
  thirteen tables have one: each table's own figures cut from its playfield
  at whole-pixel scale (5x to 10x, every pixel sharp), over the playfield
  round them out of focus, with the table's name: its own lettering where
  the playfield has it (Space Journey, Toy Factory, African Safari, Enigma's
  dot matrix), redrawn large in its style where it has none. Where the
  table's rails, plates or lettering cross a figure, the figure's own pixels
  either side fill the gap; a few parts are made anew (the android's wires
  are drawn; Cyborgirl's hair where the table's headset sat is her own
  curls from beside her brow, quarter-turned and slid whole pixels along
  her head by `tools/backbox_crown.js`, which needs Node and the
  [codixel](https://github.com/mankidev/codixel) skill's core, `CODIXEL=` or
  `~/.claude/skills/codixel`; without them that crown is drawn). Table 1, for one: the
  android with its cables, vial and wires at 7x, SUPER ANDROID and its LINK /
  I.Q. / VIRUS panel. Needs numpy, Pillow, pycairo and `rsvg-convert`
  (librsvg).

  ```sh
  python3 tools/backbox_art.py      # every table it has art for; or: tools/backbox_art.py 1
  ```

  It needs numpy, Pillow, pycairo and librsvg's `rsvg-convert`. Setup and the
  rebuild scripts offer to run it, and `python3 tools/assets.py --backbox`
  does at any time.
- **Your own picture** wins over both: `saves/backbox/table1.png` to
  `table13.png`, and `title.png` for the menus (PNG, JPG or BMP), fitted to
  the screen with black round it. The settings tool's *Your own pictures...*
  opens that folder.

Pictures are read up to 1920x1200 (larger ones are averaged down to it) and
shown with `backbox_look`, sharp by default: each pixel whole, as the game's.

It flashes with the table's events, the same ones DOF gets (so the table's
feedback map, `tools/feedback_map.py`, has to be there; the demo's never):

| Event | The backbox |
|---|---|
| a ramp, lanes lit, a skill shot, an award, a bank of targets down, the knocker, a game started | brightens and fades in 0.35 s |
| jackpot, super jackpot | three pulses, five |
| multiball | a slow pulse while it lasts |
| tilt | dark until the next ball (8 s at most) |
| a drain | dims for 0.4 s |

The scoreboard (or DMD) window goes on top of it, at the backbox's foot as a
DMD under a backglass, unless it has been placed. In a three-screen cabinet
with a DMD monitor, `--dmd-display N` (`[cabinet] dmd_display`) has the DMD
fill that display instead; a scoreboard is still placed by hand. On Wayland (`SDL_VIDEODRIVER=wayland`)
the scoreboard cannot be placed: it opens where the compositor puts it.

With one display there is no backbox, and a line says so. A headless run's
`--shot-at` writes `NAME-backbox.png` beside the playfield, 16:9 or at
`--present`'s shape.

Solenoids and an analog plunger are set up separately:
[cabinet feedback](cabinet-feedback.md).

It has run on a real cabinet under KDE: the playfield on one display and the
scoreboard placed on the second. Other desktops are tested on virtual displays
only.

- **Wayland** does not let a program place a window, so cabinet mode uses
  X11 (XWayland) when there is one. `SDL_VIDEODRIVER=wayland` overrides that:
  the playfield still fills its display, and the scoreboard, which cannot be
  placed there, fills another, in its own shape. With only one display it
  goes where the compositor puts it, which may be behind the playfield.
- **Moving the focus** from one window to the other lets go of held keys
  (SDL does this), so a click on the scoreboard with the plunger held back
  launches the ball.
- `--trace` logs any frame that took over 1 ms to put on screen
  (`[present] slow`). Two windows are drawn on the game's thread, and the
  retrace it waits for lasts 1.4 ms.

## HD tables

Setup and the rebuild scripts offer to build these, and `python3 tools/assets.py --hd`
does it at any time, fetching what it needs into `work/hd/`. By hand:

```sh
work/hd/venv/bin/python tools/hd_tables.py     # once: work/hd/table1.hd .. table13.hd (but Enigma's)
./epicpinball.sh --cabinet --hd                # or: --whole-table --hd
```

Real-ESRGAN runs on the graphics card, through its authors' Vulkan program,
which Setup fetches into `work/hd/ncnn/` (about 50 MB; by hand,
`python3 tools/gpu_upscale.py`). There is one for Linux and Windows on x86-64
and one for macOS; so far it has been tried on Linux, the Windows one only
under Wine. The builder reads every table's pictures from
the game first, upscales them all in one run and builds the tables from them,
and needs no PyTorch then. Where there is no such card, the program does not
work on it or is slower than the CPU, the CPU does it with PyTorch, as `--cpu`
makes it. The two give pictures that differ very slightly.

`--hd` (or `hd=1` under `[modes]`) shows a table's page at four times its
size, 1280 pixels across, in `--cabinet`'s playfield and in the whole table
(F7). It is off unless asked for, and it needs the HD pages built first, on
your machine, from your copy of the game: they are made from the game, so
none is in the repository. A table without one shows the game's own picture,
and a line says so.

**Nothing is upscaled while the game runs.** `tools/hd_tables.py` does it
once, and `src/hd.c` only shows the result. The tool takes, all from the
game itself:

- the table's page as the game draws it at the table's start, before a ball
  is served, as its bytes (`--shot-pages` writes them: an 8-bit picture with
  the palette as it is);
- every lamp's lit and unlit picture, from the table's sprite table (the one
  `tools/feedback_map.py` finds for the lamp events), which makes two pages:
  every lamp out, every lamp lit;
- the palette of play: each entry as most of eight frames of a game have
  it, so not a lamp's flash nor a fade;
- each flipper on its way: a game is started and each flipper key held, the
  ball still in its lane, and the page taken every 7 ms. A flipper has
  three pictures besides the one at rest, two on its way and one up (some
  another on its way down); tables 4 and 12 have a third flipper, higher up;
- the plunger: Space is held for three seconds with a ball waiting, and the
  page taken every 10 ms. On every table it is one picture (a coil spring
  in a window, a rod on tables 5 and 6) that the game moves down a pixel at
  a time, 12 to 25 pixels, over the lane. The tool keeps it as that: the
  picture, which of its pixels are its own, and the lane with it pulled
  right back. Every page taken is checked to be that picture moved, to the
  byte, and a table whose plunger were not would keep the game's own;
- the ball: its picture as the table's program has it, 15 by 14 pixels
  (found by looking for each round picture of that size in the program on
  a page with a ball in the lane). Tables 7 and 9 start with a ball already
  in the lane, so their page is taken with it gone.

Each of the two pages goes through the scaler whole, so a lit lamp is
upscaled where it sits and meets what is round it without a seam. A
flipper's pictures go through it with the page 32 pixels round them. The
plunger and the ball move over the page, so each goes through it twice, on
black and on white: what differs between the two says how much of each HD
pixel is the plunger's or the ball's own, and the game lays it over the HD
page by that much, so its edge is smooth on whatever is under it.

| `--scaler` | |
|---|---|
| `realesrgan` (the default) | Real-ESRGAN's anime model (`RealESRGAN_x4plus_anime_6B`, Xintao Wang, BSD 3-Clause). It redraws: figures, rails and large lettering come out as clean line art. It also repaints: a dithered texture (table 8's marble, the lion's fur) becomes smooth paint, and lettering a few pixels high is misread ("16X" as "I6X"). |
| `xbr` | ffmpeg's xBR: edges smoothed and nothing more. Needs only ffmpeg. |
| `nearest` | each pixel four times, the game's own picture: for the tests below. |

Lettering the model misreads takes xBR's picture instead, in rectangles
listed per table at the top of the tool (`GENTLE`); so far only table 9's
are listed, and the other tables' small lettering is as the model left it.
So do seven tables' plungers (`GENTLE_PLUNGER`: tables 1 to 4, 9, 10 and
13), in play and as the table's own page has them before a game: a coil
spring six pixels wide comes out of the model as white hooks on black, its
grey gone. The rods of tables 5 and 6 and the springs of 7, 11
and 12 are the model's.

Real-ESRGAN needs a Python with torch and spandrel, and the model file
(about 250 MB to download, 1.1 GB installed; the top of the tool has the
three commands). It runs on the CPU, some three seconds a page, a quarter of
a minute a table with the rest. The model is checked by its SHA-256 and
loaded as weights only: nothing in the file is run.

**A mix of palette entries, not a colour.** The game changes its palette in
play: every table fades in, table 1 dims between balls, lamps flash by one
entry. An HD page of colours would stay lit through all of it. So each HD
pixel is kept as two of the palette entries round the pixel it came from
(its own and its eight neighbours') and a weight in eighths, the nearest
those can come to the scaler's colour. The game shows it through the palette
as it is, and it fades and flashes with the table. It also keeps the scaler
to the table's own colours: the model's brightened wires and new outlines
are pulled back to what the artist had there.

**The rule that keeps the picture the game's.** An HD pixel is shown only
where the page's byte in video memory is the byte it was made from. A pixel
as the lamps-out page has it shows that page's HD; one as the lit page has
it, the lit page's; a flipper's pixels, when it is off its rest, the HD of
whichever of its pictures the page is most like; anything else shows as the
game drew it, each pixel four times.

The plunger and the ball keep to it too. The page says how far down the
plunger is (the place its picture fits most of the window), and its HD
picture is laid over the HD lane that far down, on the pixels of the window
the page has as that. The ball is looked for on the page: its picture,
wherever a quarter of it or more is there and is not the table's own. Its
HD picture is laid over what is under it there; a pixel of it that
something is drawn over (a ramp it rolls under) is left to that.

So these stay the game's own pixels on an HD table, and look it:

- what a table writes on its own playfield (table 1's NO BONUS, the line
  along the bottom of table 7);
- parts a table moves or draws again in play: a disc and a ring at the top
  of table 4, thin lines by the flippers on tables 2 and 5, four small
  pieces near the top of table 6;
- a ball less than a quarter of which shows.

Over a scripted 30-second game on each table that was 0.2% to 1.5% of the
picture in a frame, 2.5% at most (table 4), counted before the flippers,
the plunger and the ball were added, so with all three among it. The ball
itself, followed through 200 frames of play on tables 1, 4 and 9: 97%, 99%
and 100% of its pixels on the page were shown in HD.

**A cabinet's plunger moves the HD one.** The game draws its plunger pulled
only while a ball waits in the lane, and moves it a pixel a frame, so it
trails a hand by up to a third of a second
([cabinet-feedback.md](cabinet-feedback.md#the-plunger)). With `--hd` and a
plunger sensor set up, the HD plunger is drawn where the sensor is instead,
every frame, to a quarter of the game's pixel: with a ball waiting or
without, before the game's own has got there, and through its bounce when
it is let go.

It also goes all the way down. The game's own full pull stops part way on
most tables, with 8 to 33 rows of the plunger still showing; only tables 9,
11 and 12 take it nearly out of its window (1 to 3 rows left). A cabinet's
plunger pulled right back takes the HD one down until three rows show, on
every table: 27 to 42 pixels where the game goes 12 to 25. So the sensor's
whole range is the plunger's whole travel on screen. Only what is drawn
changes: the launch is as strong as the same pull gave before (`plunger.c`
is untouched). The game never shows the lane that far down, so the tool
makes it from the lane the game does show, moved down whole (each pixel
the plunger covers at the game's full pull is the lane's as many rows above
it), and checks that the game's own pulls still come out to the byte.

This is the one place `--hd` shows something the game did not
draw, only in the plunger's window, and only while the sensor is off its
rest (2% or more). Up to 10%, where the game takes the sensor to be at
rest, a pull of the keyboard's that is further back shows instead. The game
itself is told nothing more than before: the launch is as without `--hd`. Without `--hd`, and with the keyboard, the
plunger is where the game draws it.

**Enigma (table 8) is left out.** Its marble moves by changing the palette:
64 entries, 86% of the page, some 17 times a second. An HD page follows
that, but each change redraws and uploads all of it, 3 to 20 ms a time
(measured), and the model turns the marble's grain into smooth paint
besides. The tool does not build it, and the game shows its own picture
there (`--animated 8` builds it all the same). Tables 5 and 6 move a few
entries on 3% of their pages, which costs nothing that shows.

Only what changed is redrawn and sent to the GPU: the pixels whose bytes
changed, and on a palette change the parts of the page that use the entries
that changed. Measured in a window here (the whole table in a 960x720
window, an RTX 4090, `--autoplay`; not yet a cabinet's fullscreen
playfield), frames took no longer with `--hd` than without. Table 1: after
the first frame (over 100 ms either way), 59 frames over a millisecond in
40 seconds and none over two, against 102 in 45 seconds without. Table 6:
31 against 30 in 30 seconds. A fade of the whole palette redraws all of
it, about 4 ms a frame while it lasts. Those were counted before the
plunger and the ball were added. Finding them on the page takes about a
tenth of a millisecond a frame more (0.26 to 0.37 ms for a frame's drawing,
table 1, timed alone); with them, 40 seconds of table 1 in that window had
19 frames over a millisecond and none over 1.3 after the first.

What `--hd` leaves alone:

- the scrolling view (the game's 320x240): the game's own picture;
- the menus, the scoreboard and the DMD;
- `--record`, always the game's own picture, and `--classic`;

The nudge indicator is drawn over the HD picture, and the pixels under it
are drawn again from the page the next time, so it moves over the table
without leaving a trail.

Vivid colours and the blur beside the picture are as without it; the CRT
look keeps the game's rows, not four times as many.

For a cabinet where the tool was not run, copy `work/hd/*.hd` into its save
folder's `hd/`: a page there is taken first. Each is two to three megabytes.

On Windows it builds and shows the same picture headless (under Wine); the
Direct3D presenter's part (the changed parts uploaded, the CRT rows) has not
been run yet, there or on a cabinet.

## The display's frame rate

```sh
./epicpinball.sh --cabinet --hd --fps             # as many pictures a second as the display shows
./epicpinball.sh --cabinet --hd --fps-rate 120    # or that many (70 to 1000)
```

The game draws 70 pictures a second, and with `--fps` it still does: its
timer, its physics and its sound are untouched, and nothing is written into
it. What changes is how often the host shows a picture, and where the ball
is in each.

**The ball's places are the game's own.** A table moves its balls three
times for each picture it draws: the physics step runs off a timer of its
own, 5.3, 5.3 and 3.6 ms apart, in step with the retrace (210 steps a
second, measured). And it keeps each ball's place to 1/128 of a pixel: a
running sum the step adds the speed to, of which the ball's x and y are the
whole pixels. So nothing is made up between two pictures. `src/motion.c`
reads each ball's place as the host draws, and `src/hd.c` lays the HD ball
there, to an HD pixel (a quarter of the game's).

- **Between two steps** the ball is shown on its way from the place it had
  before the last step to the place it has now, over as long as the gap
  between steps is at that point of the frame. It is never anywhere it has
  not been, and one step (under 6 ms) behind the game. A ball that is put
  somewhere (a new ball, a kick out of a hole) jumps there.
- **At rest** its fraction of a pixel wobbles a little; the HD ball stays
  where it is until the ball is a whole HD pixel from there.
- **Under a ramp** the game leaves out the ball's pixels where its collision
  map has a covering colour, a set of colours for each of the ball's two
  layers. The host reads the same map and follows the same rule at the
  place the ball is laid.
- **Only a ball the game draws is shown.** The game draws each ball with a
  routine nothing else uses, and not at all while a ball is out of sight (in
  a hole). That call is what the host watches.

**A side gain.** The game has two pages and draws each frame on the one it
has just put on screen. For a moment that page still has the ball of two
frames back, then none, then the new one a plane at a time. A VGA shows a
new page only from the next retrace, so a monitor never showed this; the
host's picture is video memory as it is, and without `--fps` a picture now
and then catches the page in between. With `--fps` the ball is laid from the
game's state, whole, whatever the page has at that moment.

**What stays at 70:** the flippers (the game has three pictures of each),
the lamps, the scoreboard, the DMD, the backbox and the reading of the
pad. A picture between two of the game's is the playfield's HD picture and
nothing else. On a display that shows 70 pictures a second or fewer, 70 are
shown as ever, with the ball at its own place in each.

**What it needs:**

- `--hd` and the table's HD page. Enigma has none, so it shows the game's 70.
- The table's map with a `ball` line: `tools/feedback_map.py` writes it
  (`build-linux.sh` and `setup.sh` run that tool). A map from before has
  none; the game says so (`[fps]`) and shows the ball where the page has it,
  as without `--fps`.

The pictures are paced by the clock at the display's rate, not locked to its
retrace: the game runs on the same thread and has its own retrace to catch.
A picture whose page and palette are as they were for the last one only has
its balls laid again. And these pictures take at most a fifth of the game's
time: one that took long (a slow GPU, or none) is followed by none for four
times as long, so the game keeps its pace and fewer pictures are shown.
`--trace` says how many were shown and how many left out.

Measured in a window here (the whole table at twice its size, an RTX 4090,
`--autoplay`, 9 seconds of play, `--fps-rate 240`): the game kept its pace
with 240 pictures a second as with 70. On Linux it took 207 steps a second
either way; the Windows build under Wine, through Direct3D, 210 either way.
Some 150 pictures a second were shown between the game's 70. One of those
took over a millisecond 51 times in 1,353 on Linux (1.9 ms at most) and 28
times in 1,423 under Wine (1.2 ms). Without a GPU it does not hold: on SDL's
software renderer every picture takes 4 to 5 ms, and the game took 145 steps
a second with `--fps` against 206 without. `--trace` prints the steps a
second when the table ends: about 210 is the game at its pace.

`fps = 1` in `[modes]` turns it on in every run with a window (the settings
tool calls it *Motion interpolation*); `--no-fps` leaves it out for a run. The motion has been judged
by eye on a 240 Hz desktop screen, and looks right; so it does on a real
cabinet (Linux, KDE on Wayland, an RTX 2080, the playfield 2560x1440 at
180 Hz, table 1, with the backbox and a ZeDMD), where a picture between
took about 1.1 ms (nine in ten under 1.2 ms). Not yet: Windows itself
(the Windows build's headless pictures are the Linux build's, and it ran
in a window under Wine).

## The presenter

![The scrolling view, sharp-bilinear, with the blur beside it](screenshots/presenter.png)

`src/present.c` scales the frame on the GPU with Direct3D 11 (WARP when there
is no GPU), into a window of any size:

- **sharp** (the default): sharp-bilinear. Whole pixels stay crisp and only
  their edges blend, so the picture neither blurs nor shimmers at any size.
- **smooth**: bilinear.
- **CRT**: scanlines and an aperture grille, faded in from 1.5× (below that
  they beat against the screen's pixels).
- **nearest**, **integer** (nearest at whole multiples only).
- **Vivid**: a little more saturation and contrast.
- **Beside the picture**: a dark blur of the picture itself, or black.

![CRT at 4K](screenshots/crt.png)

The 4:3 picture keeps the 4:3 a 1993 monitor gave it; the whole table keeps
square pixels, as Mode X 320×240 has. If Direct3D 11 cannot start, the window
falls back to a GDI stretch (nearest, or halftone for smooth) and says so on
stderr.

No glow. The SimCity 2000 recomp lights up bright, saturated pixels; here the
brightest saturated colour is the yellow plastic, not the lamps, and it
bloomed the whole playfield.

## Sound

The Sound Blaster plays the game's music and effects at 22,050 Hz; the host
plays 44,100. **Smooth** (the default) draws a straight line between the
DSP's samples; **original** holds each one, the steps a real card's output
filter took away. Settings menu → Sound.

## Settings

Changes made in the window are kept in `saves\epicpinball.ini`, with the
window's place:

```ini
[display]
scale=sharp           ; sharp, smooth, crt, nearest, integer
look=natural          ; natural, vivid
bars=blur             ; blur, black
whole_table=0
room_light=100        ; with --3d, percent: F8 writes it
fullscreen=0
window=130,130,976,759
[sound]
output=smooth         ; smooth, original
```

The command line (`--scale`, `--look`, `--bars`, `--whole-table`,
`--fullscreen`, `--window N`, `--classic`, and the cabinet's three) wins over the file for that run and
is never written to it. Headless runs read only the command line, so a test
never depends on anybody's preferences.

The game sets only the keys it changed, in place, so the file's comments
and anything else in it stay. That includes `[modes]`, which the settings
tool ([config.md](config.md)) writes: the modes every run with a window
starts with, as if their options were given.

```ini
[modes]
cabinet = 1           ; --cabinet
dmd = 0               ; --dmd
dmd_device = 1        ; --dmd-device
ssf = 1               ; --ssf
dof = 1               ; --dof
backbox = 0           ; --backbox
hd = 0                ; --hd: HD tables, where tools/hd_tables.py has built them
3d = 0                ; --3d: 3D tables, where tools/table3d.py has built them (Linux)
```

`--no-cabinet`, `--no-dmd`, `--no-dmd-device`, `--no-ssf` and `--no-dof` leave
one out for a run. A mode from the file that cannot run (a helper that is not
built, `--cabinet` with `--window`) is left out with a line saying why; the
game still starts. `dmd_device`, `ssf`, `dof` and `backbox` are a cabinet's:
from the file they start only with `cabinet = 1` (or `--cabinet`), so the
settings tool's Desktop can keep them for its Cabinet. Given as options,
`--dmd-device`, `--ssf` and `--dof` work in any run.

## The controller

An Xbox controller (XInput) presses keys, so it does whatever the key does.
`saves\controller.ini` is written with GOG's mapping the first time:

| | |
|---|---|
| LT / RT | left / right flipper (Shift) |
| LB / RB | nudge left / right (Z, /) |
| A | Space: start, plunger, nudge up |
| X | Enter: the scoreboard |
| Y / B | Y / N |
| Back, Start | Esc |
| d-pad, left stick | arrows |

Each line is `input = KEY` (`none` for nothing); `trigger` and `stick` set how
far they go before they count. Settings menu → *Settings...* opens the
settings tool ([config.md](config.md)), or the file without it; it is read again
when the window comes back to the front. The same file's `[keys]` adds
keyboard keys to the game's actions, and `[buttons]` a cabinet board's
buttons ([cabinet-feedback.md](cabinet-feedback.md#keys-and-buttons)). What the
pad holds is let go when the window loses the front or the pad is unplugged.
On Linux a cabinet board's axes are never taken for triggers or a stick (only
its buttons count), and `[plunger]` in the same file sets up an
[analog plunger](cabinet-feedback.md#the-plunger). Not yet
tried on a real pad.

## On Linux

All of the above, with SDL2 doing what Win32 and Direct3D do on Windows
(`./setup.sh`, README):

- The presenter is SDL's renderer, OpenGL when there is a GPU. Sharp is a
  nearest prescale to whole multiples and bilinear the rest of the way, which
  is what the shader computes; CRT is the shader's beam and grille laid over
  it as a multiply (SDL's software renderer cannot brighten with it, so there
  CRT comes out darker); vivid and the blur are the same CPU code.
- The settings menu (right-click, F10) is a dialog: what is set, the keys for
  it, and buttons for the bars, the sound and the settings tool
  ([config.md](config.md); `controller.ini` in an editor, by `xdg-open`, when
  the tool is not built).
- The pad is SDL's GameController, which gives any pad Xbox names, so
  `controller.ini` maps it as it does on Windows.
- The files are the same: `saves/epicpinball.ini`, `saves/controller.ini`,
  `screenshots/`.

## Testing it

With `--cabinet` each shot is the playfield, upright, and beside it
`NAME-score.png`, the scoreboard; `--present` turns the playfield by
`--rotate` as the window would. `--record` is always the game's own picture.

With `--hd` a shot is the HD picture, and `--shot-pages` writes beside each
shot `NAME-page.png`, the table's page as its bytes. The harness builds
tables 1 and 9's HD pages with `--scaler nearest` and checks that `--hd`
then shows the game's own picture four times the size, byte for byte, in the
cabinet's playfield and the whole table, through table 1's dimming, a pull
of the plunger and a flipper's press frame by frame. Three more checks
script a cabinet's plunger (`--plunger-trace`): at rest it changes no
pixel; pulled, the picture differs from the game's in the plunger's window
and nowhere else, with the ball in play (the game's own picture is as it
was) and with a ball waiting (the HD plunger is there before the game's).
The self-test does the same on a page it makes up, with mixes, a lamp, a
flipper, a plunger and balls, and checks what is reported as changed.

`--fps` is checked on tables 1 and 9 with the same pages: the game is the
same game (its sound, sample for sample); the picture is `--hd`'s but for
the ball; and the game's balls are on the page where and as its blitter and
its collision map say, which the host counts as it draws (`[fps]` in
`--trace`). Headless, time is the emulated clock, so a shot's in-between
place is the same every run. The self-test lays balls on its made-up page:
at the place the page has one (the picture without `--fps`), a quarter of a
pixel on, under a covering colour, half drawn, and off the page's edge.

`--present WxH` sends every `--shot-at` frame through the presenter,
offscreen, at that size (on Linux with SDL's software renderer), so all of the above runs headless — over RDP and in
CI. The conformance harness ([conformance](conformance.md)) checks, on a table
with each scoreboard height, that the whole table is the very page the game
scrolls over (the playfield the game shows at the same moment is a band of
it),
that the scoreboard is under it, and that the presenter letterboxes it with
the blur beside it. `tests/selftest.c` checks the page arithmetic and the
sound interpolation without any game data.
