# Roadmap

## Next

- **Play it by hand.** Every table has been played by script for half a minute.
  A real session — multiball, every table's modes and bonus rounds, entering a
  high score — will find what scripts do not.
- **Listen to it.** The sound is verified by measurement (an SB16 stereo stream,
  two smooth channels, music-shaped spectrum), not by ear. It is interpolated
  linearly from 22 kHz to 44.1 kHz; a windowed resampler is the next step if
  that is not enough.
- **Try the remaster's hotkeys and menu by hand.** The whole table, the
  presenter and the settings file are checked headless and in a recorded
  window; F7-F12, the menu and the pad were not pressed by a test.
- **Cabinet feedback on every table.** `--dof` and the analog plunger work on
  a real cabinet on table 1; tables 2 to 13 have lit a Windows cabinet's LED
  strips, button lights and DMD on `--autoplay`; the coils work there in
  play, but tables 2 to 13 have not each been played by hand
  (docs/cabinet-feedback.md).
- **A netlab recipe**, so builds and conformance run on the farm like the other
  recomps (repo rules, section 8). Needs the MSVC build to run on the clang-cl
  builder, or an MSVC builder.

## Later

- **SETUP's `-cd` check at PINBALL's start**: still answered by the runtime;
  running the lifted SETUP there would move what PINBALL allocates after it.
- **`ORDER.EXE`**, the "Thanks For Playing" screens PINBALL shows on the way
  out (hand-written asm, `.TFP` pictures): not lifted, so they are skipped.
- **Gamepad**: `controller.ini`, GOG's mapping by default, untested on hardware.
  Rumble on the flippers and bumpers would be the remaster's next touch.
- **The backbox on a real cabinet** (`--backbox`): seen headless on every
  table and in an offscreen window, not yet on a cabinet's second screen
  over the scoreboard. Backglasses drawn from tables 2-13 the way
  `tools/backbox_art.py` draws table 1's (each table's own figure and
  lettering); until then they show the cut, and table 8's is little more
  than its marble.
- **The display's frame rate** (`--fps`), from here:
  - looked at on a cabinet and on Windows' Direct3D presenter; whether the
    ball one step behind the flippers is felt;
  - the flippers, which stay at the game's three pictures each, 70 times a
    second;
  - the pictures locked to the display's retrace, which needs the game off
    the thread that draws;
- **HD tables** (`--hd`), from here:
  - the HD plunger with a real cabinet's sensor (scripted so far), and
    without `--hd`: there the plunger is still the game's, which follows a
    sensor only while a ball waits, a pixel a frame;
  - small lettering on tables 1-8 and 10-13: the model misreads some, and
    only table 9's rectangles take xBR's picture so far (`GENTLE` in
    `tools/hd_tables.py`); each table looked at, as the backglasses were;
  - the game's own frame drawn under the HD page, the HD page clear where
    the game's pixel is to show: Enigma (table 8), whose marble moves by
    the palette and is left out today, would then cost nothing, as would
    every pixel that falls back;
  - the scrolling view, which still shows the game's own picture;
  - on a real cabinet, and the Direct3D presenter's part on Windows (it
    compiles; headless it is the same picture);
  - a setup step that builds the pages, for those who want them.
- **Cabinet mode on more cabinets**: it works on one real cabinet under KDE,
  on table 1, with the scoreboard placed on the second display, and is tested
  on virtual displays. wlroots compositors and SDL2 proper (not sdl2-compat)
  are untried.
- **More cabinet feedback**: every table has its own events now, tried
  only by `--autoplay`: each on a real cabinet, and the jackpots, multiball
  and later levels the autoplayer never reaches; names for the lamps (every
  table's follow a Windows cabinet's button lights); and an entry in the DOF
  Config Tool's database, which is the Config Tool's site to take.
- **The DMD** (works on a real cabinet on table 1; every table's messages
  looked at, headless, docs/dmd.md; every table's on a Windows cabinet's
  ZeDMD on `--autoplay`): the jackpots, modes and later levels `--autoplay`
  does not reach; table 1's 66x13 picture in the bar.
- **SSF** (works on a real cabinet's exciters): each table's own board
  effects beyond slots 0-6 by ear on a cabinet (they were chosen by sample
  and by when they play: docs/ssf.md).
- **`--table`**: a frontend's own start and exit keys.
- **Nudging**: nudge buttons on a board that has them; tables 2-13 by
  hand on a cabinet.

## Out of scope

- The `DEMO\` folder's shareware build (a different `PINBALL.EXE`/`EP1.EXE`).
- Changing the game. Its tables are 320-pixel bitmaps and stay so: `--hd`
  (docs/remaster.md) lays a page upscaled from them over the same picture
  and falls back to the game's pixel wherever the two differ; it draws no
  table anew, and the game underneath is untouched.
- Glow on the lamps, as the SimCity 2000 recomp has: the lamps are not the
  brightest colours on these tables, the plastics are (docs/remaster.md).
