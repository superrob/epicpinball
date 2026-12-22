# Roadmap

## Next

- **Play it by hand.** Every table has been played by script for half a minute.
  A real session — multiball, every table's modes and bonus rounds, entering a
  high score — will find what scripts do not.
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
- **The backbox** (`--backbox`): works on a real cabinet's second screen
  (Linux, KDE on Wayland, table 1, with a ZeDMD, so no scoreboard window);
  not yet with the scoreboard's window over it, nor on Windows' cabinet.
- **The display's frame rate** (`--fps`), from here:
  - looked at on Windows' Direct3D presenter (it looks right on a 240 Hz
    desktop screen and on a real cabinet's 180 Hz playfield, Linux);
    whether the ball one step behind the flippers is felt;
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
  - tables 2-13 on a real cabinet (table 1 works there, Linux), and the
    Direct3D presenter's part on Windows (it compiles; headless it is the
    same picture);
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
- **`--table`**: a frontend's own start and exit keys.
- **Nudging**: nudge buttons on a board that has them; tables 2-13 by
  hand on a cabinet.

## Out of scope

- The `DEMO\` folder's shareware build (a different `PINBALL.EXE`/`EP1.EXE`).
- Changing the game. Its tables are 320-pixel bitmaps and stay so: `--hd`
  (docs/remaster.md) lays a page upscaled from them over the same picture
  and falls back to the game's pixel wherever the two differ; it draws no
  table anew, and the game underneath is untouched. `--3d` (docs/3d.md)
  does draw one anew, from the same art and beside the same game: only the
  picture is new.
- Glow on the lamps, as the SimCity 2000 recomp has: the lamps are not the
  brightest colours on these tables, the plastics are (docs/remaster.md).
