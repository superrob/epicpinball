# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[SemVer](https://semver.org/).

## [Unreleased]

### Added
- **Smoother 3D walls**: raised from outlines smoothed along their length (no
  point moved more than a pixel), with the flippers' rims, raised floors, wire
  rails and the steps between wall heights evened too, and each table's lumpy
  or bitten spots cleaned up. Build the scenes again.
- **3D flippers of the game's own shape**, on all 13 tables: each is traced
  from the game's drawing, at rest and raised, and swings as far as the game's
  (tables 11 and 12 had been some 20 degrees short, and the ball hit above what
  was seen). One shape for the whole swing: half way between the two drawings,
  within 0.65 of a pixel on tables 1 to 10, about 1 to 2 on 11 to 13, whose
  raised flipper the game draws differently. Build the scenes again.
- **African Safari in 3D**: the snake and the tiger stripes are raised floors
  up to their rails, the ball climbs them from their mouths, and the left ramp
  stays at the walls' height. Build the scene again (`tools/table3d.py 13`).
- **Setup asks about the HD tables, 3D tables and backbox art**
  (`tools/assets.py`): `setup.sh`,
  `build-linux.sh` / `build-macos.sh` and `Setup.cmd` offer to build what is
  not built, fetching the Python packages and the upscaler's model into
  `work/hd/`. Nothing is asked with `--yes`, `--no-assets` or no terminal. While
  building, it says which tables are done and about how long is left.
- **The 3D tables on Windows**: `--3d` draws there as on Linux, with F8, the
  camera by mouse and PageUp/PageDown, cabinet mode, and its box in the
  settings tool. Tried with the Windows build under Wine, not yet on Windows.
  `tools/table3d.py` with no table named builds all 13.
- **All 13 tables in 3D** (`tools/table3d.py $(seq 13)`): tables 3 to 13
  joined the first two, with their ramps, wires, holes and targets from their
  own art. On Enigma the things of each level rise as the game puts them down,
  and its marble is a ball. What a table animates outside its lamps (the
  apples on table 6) moves in 3D too.
- **Pot of Gold's slingshots** built as Super Android's, from their own outline
  with the rubber round them. Build its scene again (`tools/table3d.py 2`).
- **Super Android in 3D, closer to its art**: borders on the climbing part of
  the left ramp, rough metal bumpers whose whole body lights on a hit, the
  outlanes' dividers, slingshots of their own outline with the rubber round
  them, and the two capacitors left flat on the board. Flippers rest down and
  rise when pressed (they were the other way round). Build the scene again
  (`tools/table3d.py 1`).
- **The 3D table's camera angle**, in a window: drag with the mouse or press
  PageUp and PageDown, from 25 degrees above the playfield to straight down
  (`--camera N`, `[display] camera_angle`, a slider in the settings tool).
- **A 3D table** (`--3d`; `3d` in `[modes]`; optional): the same game, drawn as a lit 3D scene that `tools/table3d.py`
  builds from your copy, in the upscaled art with `--hd`. In a cabinet it is
  what a player at the table's foot sees through the display, turned (F6)
  and stretched (F5) as the flat one, with the eyes' place set by `--eye` or
  the settings tool. The room's light is F8, `--room-light` or a slider
  there. Thirteen conformance checks and a self-test. Looked at headless and in
  a virtual display's windows; not yet on a real cabinet. docs/3d.md.
- **macOS** (Apple Silicon; played there, table 1 in `--3d` too): `setup.sh` builds a native program into
  `build-macos/` with Apple clang and SDL2, for desktop play, with HD tables
  and the settings tool (drawn at a Retina display's own pixels). The main
  thread's stack is set when it links. A real DMD and DOF are not supported
  there; cabinet mode is untried.
- **A DMD monitor in a cabinet** (`--dmd-display N`, `[cabinet] dmd_display`;
  the settings tool's DMD *Display*): with `--cabinet --dmd`, the DMD fills
  display N, black beside it, for cabinets with a monitor of their own for
  it. The backbox's default display skips it. Without it, the DMD is a
  window as before.
- **A quiet launch for nudging** (`launch_quiet` in `controller.ini`'s
  `[nudge]`, 750 ms; the settings tool's *Quiet after a launch*): while a
  ball waits in the shooter lane, and that long after it leaves it, the
  accelerometer pushes nothing and fills no tilt meter. A real plunger let
  go thumps the cabinet hard enough to read as a shove, and to tilt. A
  self-test.
- **The display's frame rate** (`--fps`, `--fps-rate N`; `fps` in `[modes]`;
  with `--hd`; optional): the host shows as many pictures a second as the
  display does, and in each the HD ball is where the ball is at that moment.
  The game is not touched and still draws 70: but its physics step runs
  three times a picture (210 a second) and keeps each ball to 1/128 of a
  pixel, so the places are its own. `src/motion.c` reads them and shows the
  ball on its way from the place before the last step to the place after
  it, one step (under 6 ms) behind; `src/hd.c` leaves the page's own ball
  out and lays the HD one there, less the pixels the game's rule hides
  under a ramp (the collision map's covering colours, by the ball's layer).
  Only a ball the game draws is shown: `tools/feedback_map.py` finds the
  blitter it draws a ball with, the fractions and the covering colours, and
  writes them as a `ball` line in each table's map (twelve tables; maps made
  before need making again). The page between two of the game's pictures,
  with the ball wiped or half drawn, no longer shows. A picture between two
  of the game's is the playfield's alone (the scoreboard, the DMD, the
  backbox and the pad stay at 70), and these take at most a fifth of the
  game's time. The settings tool has the mode. Eight conformance checks and
  a self-test. Looked at on a 240 Hz desktop screen and on a real cabinet's
  180 Hz playfield (Linux); not yet on Windows itself.
- **HD tables** (`--hd`; `hd` in `[modes]`; optional): a table's page at
  four times its size, 1280 pixels across, in `--cabinet`'s playfield and in
  the whole table. `tools/hd_tables.py` builds `work/hd/table1.hd` ..
  `table13.hd` once, from your own copy: the table's page as its bytes
  (`--shot-pages`, new), with every lamp out and with every lamp lit (the
  lamps' pictures come from each table's sprite table), and each flipper's
  three pictures on its way, taken frame by frame through a press, each
  through the
  scaler whole (the plunger and the ball, which move over the page, on
  black and on white, to know how much of each HD pixel is their own) -- Real-ESRGAN's anime model by default (run with torch and
  spandrel, on the CPU, the model checked by its SHA-256), ffmpeg's xBR, or
  each pixel four times. Each HD pixel is kept as a mix of two palette
  entries, so the page goes through the palette as it is and fades, dims
  and flashes with the table. `src/hd.c` upscales nothing: it shows an HD
  pixel only where the page's byte is the byte it was made from (a flipper
  off its rest: the picture of it the page is most like), and the game's
  own pixel (a table's own messages) anywhere else; it redraws and uploads only what changed. The plunger
  (one picture the game moves down its window, on every table) and the ball
  (its picture from the table's program, found on the page) are upscaled
  once and laid over the HD page where the page has them. With a cabinet's
  plunger the HD plunger is drawn where the sensor is, to a quarter of a
  pixel, with a ball waiting or not: the game moves its own only while one
  waits, a pixel a frame. And all the way down its window at a full pull,
  where the game's own stops part way on nine tables; the launch is as
  strong as before. Lettering the
  model misreads takes xBR's picture, per table (table 9's so far), and so
  do the coil springs of seven tables' plungers. Enigma
  (table 8), whose marble is 86% of its page and moves by the palette 17
  times a second, is left out and shows the game's own picture. A page
  in the save folder's `hd/` is taken first. The settings tool has the
  mode. Ten conformance checks and a self-test: with pages of the game's
  own pixels, `--hd` is the game's picture byte for byte, and with a
  scripted cabinet's plunger it differs in the plunger's window only. Not
  yet: the scrolling view, the Direct3D part run on Windows, a real
  cabinet's plunger.
- **A backbox screen** (`--backbox`, with `--cabinet`; `backbox` in
  `[modes]`): a third window filling the backbox's display, the scoreboard or
  DMD at its foot unless placed. On a table it shows the table's own art --
  Epic Pinball has no backglass, so the centrepiece of its playfield, chosen
  per table, taken from video memory once drawn, without the table's messages,
  and grown to the screen's shape -- and in PINBALL's menus the Epic
  Pinball title, taken from the main menu (with `--table` the table's art
  stays between games). `saves/backbox/table1.png` ..
  `table13.png` and `title.png` (PNG, JPG, BMP; stb_image) replace them. It
  flashes with the table's events, through a second feedback sink beside
  DOF's: ramps, lanes, skill shots, awards; three pulses on a jackpot; a slow
  pulse through multiball; dark while tilted. `--backbox-display N`,
  `[cabinet] backbox_display` and `backbox_look` (sharp by default); the
  settings tool sets them and opens the pictures' folder.
  `tools/backbox_art.py` draws a backglass from your own copy of a table into
  `work/backbox/`, which the backbox shows in place of the cut: all 13
  tables, each its own figures at whole-pixel scale over its playfield out
  of focus, with its name in its own lettering. Headless shots write
  `NAME-backbox.bmp`. Eight conformance checks.
- **`SETUP.EXE` lifted** (Borland C++), with `HELPME.EXE` (Turbo Pascal), which
  its Instructions run: `--setup`, or *Choose with SETUP* in the settings tool,
  opens the game's own sound-card menu in a window. Card, port, IRQ, DMA and
  quality are saved as the original saves them -- `SOUNDCRD.INF`, and the
  settings inside the chosen driver -- into the save folder. The Sound Blaster
  takes its port, IRQ and DMA from those settings (it was fixed at 220h, IRQ 7,
  DMA 1), and every Sound Blaster setting plays: mono, Pro, 16, clone, and every
  quality. PC Speaker plays the tables' effects on the speaker, without music,
  and No Sound is silent. The Gravis Ultrasound plays through a model of its
  GF1 (src/gus.c): 32 voices out of 1 MB of card memory, with their loops,
  volume ramps and pan, the timers the driver keeps time by (its 320 us steps
  make the music 0.8% fast, as on the card) and the IRQs, at any port, IRQ and
  DMA SETUP offers. The driver pokes its samples into card memory; DMA uploads
  and a second DMA controller (channels 4-7) are modelled but unused by it. The Pro Audio Spectrum plays through a model
  of its PCM (src/pas.c) -- 8-bit DMA at its own timer's rate, mono or
  stereo, at any of SETUP's four ports -- and the MVSOUND.SYS calls its driver
  makes for the card's DMA and IRQ.
- **`--cabinet`**, for virtual pinball machines (Linux): two windows without
  decorations. The playfield fills a display with the whole table, never the
  scoreboard, and F6 turns it a quarter at a time, menus and all. The
  scoreboard has a window of its own, dragged and resized where the cabinet's
  score display is, and stays live while the game hides its own. `--rotate`,
  `--playfield-display` and `--score-window` set them; `[cabinet]` in
  `epicpinball.ini` keeps them. Conformance 142 (9 of them cabinet's).
- **F5 in cabinet mode** stretches the table to fill its display, out of its
  shape, and back; `[cabinet] stretch` keeps it and `--stretch` sets it for a
  run. The menus and the scoreboard keep their shape. Conformance 154.
- **`--dof`**, cabinet feedback (Linux): flippers, slingshots, bumpers,
  launch, ball release, drain, nudge, tilt and the extra ball's knocker go to
  libdof as named events (`$FlipperLeft`, `$Bumper2`, `$ExtraBall`) of
  tables `epicpinball_ep01` to `ep13`:
  each bumper its own (table 5 has six), a ball waiting in the lane,
  multiball, game start and game over among them,
  through a helper in `dof/` (GPLv3, built only by `dof/build.sh`; the game
  does not link it). It uses VPinball's DOF files where there are some, and
  the game's own rows in `saves/directoutputconfig/` before those. With no
  row for the game, it makes one from the device list the Config Tool writes
  after `[Config DOF]`: flippers, slingshots, back-row bumpers, knocker
  (the extra ball, never game over), beacon, shaker and steady button lamps, and colours on flashers and a
  `Back MX` strip for bumpers, extra ball, game start and over, drain, tilt
  and multiball; never `ZB Launch Ball`. It sets
  **no output limits**: they are the controller's. Tested on a real cabinet
  with a Pinscape Pico, an LED strip and a Config Tool export, on table 1
  only: `docs/cabinet-feedback.md`.
- **Table 1's own feedback**, named by the table (`$t1PowerUpHole`,
  `$t1LeftRamp`, `$t1DropTargetsDown`), and `$Jackpot` and the like: its five holes kicking out and
  holding a ball, the kickback, drop targets and their bank, rollovers, the
  top lanes complete, the skill shot, three ramps, jackpots and awards. Read
  from the switch handler every table has, what it keeps and the scoreboard's
  messages; each counted as the game counts it. Made rows put kick-outs, the
  kickback and the bank on the middle-row solenoids by side, jackpots on the
  beacon, and colours on flashers. The other twelve tables can follow table by
  table. Tested on a real cabinet.
- **Each table's lamps, for DOF:** every lamp the game draws is a level,
  `$t1Lamp1` to `$t13Lamp63`, on while it is lit: blinks and light shows as
  the table shows them, numbered in the game's order (36 on table 7, 82 on
  table 10), and tables 3 and 5's lights that glow on the palette, from 51
  on. `tools/feedback_map.py --lamps epN` says where each is. Read from the
  blitter the lamps' renderer draws them with, so what the player sees is
  what goes out. Made rows leave them to rows of your own. Map version 8.
  `EPIC_LAMP_CHECK=1` for testing.
- **Any key on a cabinet button:** `[buttons]` in `controller.ini` takes a
  key's name besides the game's actions (`F7 = 9`, `P = 10`), up to 16: the
  window's own keys (F5 and F6 in a cabinet, F7, F9-F12) do what they do on
  the keyboard, the others go to the game.
- **The DMD on every table, looked at message by message:** tables 5 and 6
  now show their messages' further lines (SCORES with each player, the bonus
  pages, BEEHIVE-HIT RAMP TO COLLECT 24): their line appenders leave the
  list's end where it is, which the survey did not take for one. A board of
  four players on tables 9-13 keeps the score on the DMD, the other three
  two to a row (they went to a second page). For testing,
  `EPIC_DMD_SHOTS=DIR` saves each message's picture, and
  `EPIC_TABLE_PLAYERS=N` starts `--table`'s game with N players.
- **Table 6's target banks:** each bank all down, as it resets, is an event
  of its own (`$t6SwordTargetsDown`, `$t6BlueTargetsDown`,
  `$t6LeftTargetsDown`), watched by the game's flags for it (`bankset` in the
  map). A table may have 24 switch features now.
- **SSF on every table's own board:** each table's holes (and table 1's,
  8's, 10's and 12's rubber posts, table 11's targets) now go to the exciters
  too, not only the sounds every table shares. Found by their samples: table
  1's hole and post sounds are in the others byte for byte. `--switch-log`
  lists each effect a table plays.
- **Table 13's own feedback** (African Safari): the water hole, base camp,
  lock and lion's den, the BIRD lanes, the mountain path, the CAT targets,
  the snake pit, the lost caves, the base camp lane, the outlanes, the
  jackpots and its awards (`$t13LionsDen` ...). Every table now has events
  of its own. Tested by four hours of `--autoplay`.
- **Table 12's own feedback** (Toy Factory): the junk heap, the lock, the
  superball and joystick holes, the skateboard ramp, the top lanes, the toy
  express, the toy chest, the display case, the paint shop, the orbit, the
  outlanes, the jackpots and its awards (`$t12Joystick` ...). Tested by four
  hours of `--autoplay`.
- **Table 11's own feedback** (Space Journey): the lock, the extra ball hole
  and the abyss, the asteroid and hyperspace ramps, the STAR lanes, the
  space station, the orbit, the outlanes, its targets, the jackpots and its
  awards (`$t11Hyperspace` ...). Tested by four hours of `--autoplay`.
- **Table 10's own feedback** (Pangaea): the cavern and its lock, its four
  other holes, the side targets, the orbits, the bullseye, the outlanes, the
  volcano loop, the eggs, the skill shot, the jackpot and its awards
  (`$t10Cavern` ...). Tested by four hours of `--autoplay`.
- **Table 9's own feedback** (Cyborgirl): the Tense Deck and CPU Hog holes,
  the ICE lanes, its lanes, targets and inlanes, the ice breaker, the
  implants, kernel panic and its awards (`$t9CpuHog` ...). Tested by four
  hours of `--autoplay`.
- **Table 8's own feedback** (Enigma): the lock hole, the spiked pit and the
  spring, its four wire loops as its scoreboard names them, the ball lock,
  the mines, the super jackpot and its awards (`$t8GammaRamp` ...). Tested
  by eight hours of `--autoplay`.
- **Table 7's own feedback** (Deep Sea): the eel nest, the wreck, the reef
  and the air tanks, the ramps, the seahorse lanes, the stingray, the lanes
  by the flippers, the loops, the treasure targets, a diver entering, the
  skill shot, the jackpot and its awards (`$t7SunkenShip` ...). Tested by
  four hours of `--autoplay`.
- **Table 6's own feedback** (Jungle Pinball): the star, sword and nest
  holes, the vine ramps, the top lanes, the serpent path, its targets, the
  lanes by the flippers, a falling apple, the jackpot and its awards
  (`$t6NestHole` ...). Tested by four hours of `--autoplay`.
- **Table 5's own feedback** (Magic): the top hole, the MAGIC lanes, the
  left lane, its targets, the outlanes and the right orbit (`$t5TopHole`
  ...); it has no texts, so no jackpot or awards. Tested by four hours of
  `--autoplay`.
- **Table 4's own feedback** (Crash and Burn): its five holes (the scoops,
  the pit, Dead Man Curve, the tyre), the race track ramp, the DRIVER
  targets, orbits, outlanes and green-light lanes, the ball lock, the
  jackpots and its awards (`$t4PitStop` ...). Tested by four hours of
  `--autoplay`.
- **Table 3's own feedback** (Excalibur): the black hole, the SWORD lanes,
  the loops, the kickback lanes and outlanes, the orbits, the capsules, the
  right lane's switches and the spinner (`$t3BlackHole` ...); it has no texts,
  so no jackpot or awards. Tested by four hours of `--autoplay`.
- **Table 2's own feedback** (Pot of Gold): its treasure hole and cave, the
  Sky Ramp, the clover lanes, the cave lane, the leprechauns and the rainbow
  lane, its locks, the top lanes, the skill shot, the jackpot and its awards
  (`$t2Cave`, `$t2SkyRamp` ...). Tested by four hours of `--autoplay`.
- **For each table's own feedback:** a feature can be any switch the table
  has (`switch1` to `switch24`: lanes, loops, locks), or have no switch at
  all and be fired by the table's own scoreboard text ("BALL 1 LOCKED"); a
  ramp a table does not count fires on its switch. `--switches epN` in
  `tools/feedback_map.py` prints what each switch colour's code does, and for
  testing `--autoplay` plays game after game of a table by itself and
  `--switch-log` lists where the ball meets each switch colour.
- **Made rows use the side MXs and DOF's shapes.** `Left MX` and `Right MX`
  get slingshots, ramps, hole kick-outs and the kickback on their side, as
  wipes up or down it, and the bottom of the right one breathes while a ball
  waits, as the Config Tool's games use them; those features leave the
  `Back MX`. With `DirectOutputShapes.xml` in the DOF folder, the `Back MX`
  draws the Config Tool's flasher circles, a bumper's on its own spots, and
  animated shapes for the awards, jackpots and the extra ball; without it,
  bands as before. Tested on a real cabinet with all three MXs, on table 1.
- **A DMD** (`--dmd`, `--dmd-device`): a 128x32 picture
  of every table, in a window of its own (in a cabinet, in place of the
  scoreboard window, which then never opens) or on a ZeDMD through
  libdmdutil, by a GPLv3 helper in `dmd/`
  the game does not link. The messages are the game's own, followed through
  the one message engine all 13 tables share and set again for 128x32 in the
  table's fonts and colours: wrapped, doubled when they fit, paged when tall,
  and moved as the game moves its dots (explosions, waves, slides). Between
  them, the table's board: on 1-8 the scoreboard's own BALL/PLAYER line over
  its score digits, on 9-13 BALL/PLAYER over the score doubled. Tables 1-8's
  messages leave the playfield for it. `tools/dmd_survey.py` finds what it
  needs in each table and lists every message a table can show. In cabinet
  mode and with a DMD, messages about keys a cabinet has not got (the help
  screens before a game, PRESS SPACE TO BEGIN, PRESS ENTER) are left out;
  `[cabinet] hide_messages` changes the list. Tested on a real cabinet on
  table 1; tables 2-13 only headless.
- **Nudging from a cabinet** (Linux): `[nudge]` in `controller.ini`. An
  accelerometer's shove (a Pinscape's X and Y axes) pushes every ball by how
  hard, against the cabinet's movement, at the start of each physics step and
  only where the game's own nudge would push; it fills the tilt meter by as
  much, so hard shaking tilts by the game's rule. Nudge buttons reported as
  joystick buttons press the game's own nudge keys (Z, /, Space).
  `--joysticks` shows buttons; `--nudge-trace` scripts an accelerometer. The
  feedback map is version 5 (the nudge's gate). Tested on a real cabinet's
  accelerometer.
- **Velocity nudging**: `[nudge] is_velocity = 1` for a board set to report
  the cabinet's velocity instead of its acceleration. Each physics step
  pushes by how much the velocity changed, all at once; a full-scale change
  is a whole game nudge. `--nudge-velocity` makes a `--nudge-trace` velocity.
- **The nudge indicator**: while an accelerometer is read and a table is up,
  a ring at the top right of the playfield shows the reading, as VPinball
  does, with the dead zone and a short trail; it turns with the playfield in
  a cabinet, and shots and recordings leave it out. `[nudge] indicator_range`
  is the reading that takes it to the ring (8000); `indicator = 0` hides it.
- **`--ssf-volumes FX,ROLL`**: SSF's effects and rolling volumes for one run,
  over `[ssf]`'s.
- **The settings tool**, `epicpinball-config` (Linux and Windows; [docs](docs/config.md)):
  Dear ImGui pages for the modes, the picture, keys, a cabinet's buttons, the
  plunger (finding its axis, calibrating it, a drawn plunger that moves with
  it), nudging (a four-step calibration, and a live test with the game's own
  push and tilt meter), SSF's volumes and a speaker test with the game's own
  sounds (Super Android's music, its playfield sounds), the ZeDMD and a DOF
  test. It imports VPinball's keys, buttons, plunger, nudging and sound, from
  10.8.0's and 10.8.1's settings alike, asking on its first start. The game's
  menu opens it (*Settings...*). On Windows it is drawn with Direct3D 11 and
  reads the boards through the game's own DirectInput code
  (`src/dinput_joy.c`); setup adds an *Epic Pinball Settings* shortcut.
- **`[buttons]` on Windows**: a cabinet's buttons through DirectInput, as on
  Linux.
- **Permanent modes**: `[modes]` in `epicpinball.ini` starts every run with a
  window with `--cabinet`, `--dmd`, `--dmd-device`, `--ssf` and `--dof` as
  set; `--no-cabinet` and the others leave one out for a run, and a mode that
  cannot run is left out, saying why.
- **Keys and buttons for the game's actions**: `[keys]` in `controller.ini`
  adds keyboard keys to each action (the action's own key keeps working), and
  `[buttons]` a cabinet board's joystick buttons (Linux). Every key has a
  name now (`src/keys.c`), for `--keys` and `controller.ini` too.
- **`--table N`**: straight to table N with a one-player game, for a
  frontend. PINBALL's own menus are driven to it unseen and unheard, a key at
  a time from where PINBALL is (its code and memory, never a clock), in
  about half a second; the game is shown as its ball is served. Quitting the
  table quits the program by PINBALL's own way out, so the high scores are
  saved; initials are yours, and after a game over so is the table's screen
  (PLAY GAME again, or EXIT). `tools/feedback_map.py` finds PINBALL's menus in
  your copy (`work/feedback/pin.map`). Tested on a real cabinet, and headless
  on all 13 tables.
- **Replays in a cabinet** (`--cabinet --table N`): a game over no longer
  needs the program started again, nor a keyboard. The playfield stays,
  dimmed; a high score's initials are chosen on the DMD with the flipper
  buttons and Start, and typed to PINBALL unseen; then GAME OVER and the
  table's high scores until Start plays it again, served at once, or Exit
  leaves. A button held while the game drives PINBALL is not pressed again
  afterwards. With no DMD, the scoreboard's window shows it. The
  high scores are written to `hiscore.pin` after each entry, not only when
  PINBALL quits. `pin.map` is version 2 (run `tools/feedback_map.py`, which
  `build-linux.sh` does). Not yet tried on a real cabinet.
- **SSF** (`--ssf`, Linux): 7.1 for a cabinet with
  exciters, wired as vpinball wires one. The front pair keeps the game's mix;
  the board's sounds (bumpers, slingshots, flippers, drop targets, plunger,
  holes) leave it and play on the exciters, the side pair at the top of the
  table and the rear pair at the bottom, placed where they happen, with
  vpinball's gains. A rolling sound follows each ball, louder and
  brighter with its speed. Each effect is caught as the table starts it, played from the
  game's own sample, and its voice in the sound driver set silent.
  `[ssf]` in `epicpinball.ini` sets the exciters' volumes and a table's
  board effects; `--wav` writes all eight channels. Tested on a cabinet's
  exciters.
- **An analog plunger** (Linux): `[plunger]` in `controller.ini` names a
  joystick axis; the drawn plunger follows it and a release launches at the
  strength pulled to. `--joysticks` lists devices and axes. It is the first
  feature to write the game's memory, and only when configured.
- `--feedback-log` and `--plunger-trace`, for testing both. Conformance 152.

### Changed
- **HD and 3D tables build faster.** Several are built side by side, by
  `tools/hd_tables.py`, `tools/table3d.py` and so by Setup, as many as the
  processors and the memory hold; `--jobs N`, on those two and on
  `tools/assets.py`, says how many. Fitting a table's pictures to its palette
  takes a few seconds where it took 8 to 20, and two slow steps of the 3D
  geometry are quicker. `tools/table3d.py --both`, which Setup uses, makes a
  table's own-pixel and upscaled scenes at once, their shapes worked out once.
  On the CPU the files built are the same as before, but for a few pixels of a
  ball or a plunger in some HD tables, a shade different.
- **Upscaling on the graphics card** (Linux, Windows and macOS): Real-ESRGAN's
  own Vulkan program does every table's pictures in one run
  (`tools/gpu_upscale.py`; Setup fetches it, about 50 MB, and then needs no
  PyTorch). Tried on Linux, the Windows program under Wine, on macOS not yet. Its pictures differ very
  slightly from the CPU's. Where the card will not do it, or with `--cpu`, the
  CPU does, as before.
- **Screenshots are PNG**, not BMP: PrtSc (`screenshots/epic-NNN.png`),
  `--shot`, `--shot-at` and the files beside it, and the settings tool's
  `--shot`. Lossless, and several times smaller, so what the HD and 3D builds
  and the conformance runs leave in `work/` is too. A `--shot-at` name ending
  in `.bmp` is written as `.png`, and a line says so.
- **Conformance runs in memory** on Linux, where there are 3 GB to spare, and
  leaves nothing on the disk. `--keep` puts the frames, sound and logs in
  `work/conformance/` as before.
- **Reworked the settings tool's first page** (now *Main*): HD tables and
  *Motion interpolation* (`--fps`, which needs HD and is greyed out
  without it) at the top, then a Desktop or Cabinet bar (`cabinet` in
  `[modes]`), each showing only its own settings: a desktop's window,
  whole table and fullscreen; a cabinet's playfield, its DMD (on, then
  *On screen* or *DMD device*) and backbox. Buttons, Plunger, Nudging, SSF and DMD and DOF are listed only
  in Cabinet; SSF and DOF are turned on there, on their own pages.
- **A cabinet's modes from `[modes]` need a cabinet run**: `dmd_device`,
  `ssf` and `dof` set in `epicpinball.ini` start only with `cabinet = 1` or
  `--cabinet`, as `backbox` already did, so the tool's Desktop keeps them for
  Cabinet without them running on a desktop. `--dmd-device`, `--ssf` and
  `--dof` given as options work in any run.
- **Made DOF rows take each table's colours.** The flashers, the Back MX and
  the side MXs used the same white, yellow, orange, cyan, magenta, green and
  blue on every table; each table now has its own, from its playfield art
  (Deep Sea's aqua and coral, Pot of Gold's gold and clover green, ...),
  named by role in the made file (`EpMain`, `EpFeature`, `EpRamp`, ...).
  Drain and tilt stay red.
- **DOF events are names, not E numbers.** `E101` to `E145` could not be
  read without a list, nor a table's own feature told from an event of every
  table: rows now say `$FlipperLeft`, `$SlingshotLeft 50`, `$Bumper1`,
  `$ExtraBall`, and a table's own holes, ramps, lanes and targets carry its
  number, `$t1PowerUpHole`. Their names are in `FEATURES` in
  `tools/feedback_map.py`, so the feedback maps are version 6 (run
  `tools/feedback_map.py`, which `build-linux.sh` does), and the helper takes
  `--features` for `--sides`. `--test` takes the new names. Rows with E
  numbers no longer fire: write the names, or delete the row to have one
  made again.
- libdof is pinned at its master of 26 November 2026 (0.5.4), for its fix of
  named elements, which never fired before it, and with a patch of ours that
  sends one: `DOF::DataReceive(name, value)`. Its own Pinscape Pico bound
  replaces ours. `dof/build.sh` fetches a new pin by itself, and the libraries
  it builds once are not built again for it.
- `epicpinball.ini` is updated in place, a setting at a time, so its comments
  and the settings tool's keys stay (it was written anew each time).

### Fixed
- Choosing the playfield's display in the settings tool could put the
  playfield on the other display, on Linux: the tool listed the displays as
  SDL's Wayland driver numbers them, the game in a cabinet as its X11 driver
  does, and the two orders differ (and Wayland's can change between boots).
  Both now number them by where they are, left to right, then top to bottom
  (`src/displays.h`). A saved number may now name another display: the
  game lists them at start, as before.
- `--hd` showed nothing on a cabinet with an accelerometer: the nudge
  indicator was drawn on the game's own frame, and that frame was shown in
  place of the HD picture (and `--fps` went with it). The indicator is now
  drawn over the HD picture, whose pixels under it are drawn again from the
  page the next time (`hd_over`); a self-test checks both ways, with `--fps`
  and without.
- Closing the window during a table (with `--table`, every time) froze the
  game: only the table was ended, so PINBALL took over again with the table's
  keyboard and timer handlers still installed, pointing into memory the table no
  longer had (`[miss] int 74F2:314B` on table 1). Closing, or `--seconds`
  running out, now ends every program that is running.
- `--dof` on Windows with DirectOutput's folder did not read its
  `GlobalConfig_B2SServer.xml`, so not its `Cabinet.xml` either, and LED strip
  controllers (a WemosD1 here) stayed dark. The helper hands libdof a copy
  where it reads one (`saves/dof/directoutput/`), and says it is ready, or
  sends `--test`'s event, only once every board is connected (up to 10 s): a
  serial LED controller takes a second or more, and an event before then was
  lost on it.
- **Levels sent again when the DOF helper is ready:** a flipper held, a ball
  in the lane or a lamp lit while the helper was starting reached its output
  only when it next changed.
- **A ball pushed off the left edge no longer wrecks the table** (seen on
  African Safari, in the game's own code on every table): after the game's
  clamp, a collision can still leave a ball at x = -1, and the save of the
  screen under it then copied some 49,000 bytes over the table's data, its
  timer vector too; the original would crash or hang there. `src/guard.c` puts
  such a ball back where the game's clamp puts it, as that save begins, always
  (the table's feedback map says where: version 7). Nothing changes while x is
  0 or more. Forced in a test: without it the table broke after a game; with
  it, play went on.
- Windows, found on a cabinet: setup stopped at the Visual Studio Build Tools
  (winget was given `--override` and the installer's options as one
  argument), and once they were in, setup, `dmd\build.ps1` and
  `dof\build.ps1` did not see them (vswhere wants `-products *` for Build
  Tools). `dof\build.ps1`'s libdof patch did not apply from a CRLF checkout
  (GitHub Desktop's git); it is applied with LF now, and `.gitattributes`
  keeps patches LF. The maps setup writes with Python on Windows have CRLF
  line ends, which `--table`, the DMD and the feedback refused; they read
  either now, and the tools write LF. The settings tool imports the
  VPinball settings saved last, not the newest version's (VPinball 10.8.0
  keeps its own beside 10.8.1's), and names `build.ps1` for the helpers.
- The Windows self-test did not link: the DMD and SSF tests were inside the
  POSIX-only part.
- A cabinet board in gamepad mode held both flippers up: SDL reads its
  centred sensor axes as half-pulled triggers. Such boards now count for
  their buttons only. Keys a pad held are let go when it is unplugged or the
  window loses the front; they used to stay down.
- The whole table shook up and down on tables 9-13: their two pages are 395
  rows apart, not the 400 of tables 1-8, so every other frame was drawn five
  rows off. It also jumped on every table while Enter slid the scoreboard in
  or out, because the pages were placed from the height it had at that moment.
- The menus ran as fast as the host: PINBALL's page flip waits for "in
  retrace", and up to a hundred of them fitted in one retrace. One retrace
  answers one flip now, so the main menu waits its 13 seconds before the demo
  instead of about one, and its animations run at 70 frames a second.
  Headless too, so scripted keys (`--keys`, conformance, discover) wait until
  22 s for the menu.
- Conformance's "the view moves in play" compared two moments, and failed one
  run in five when the keys moved by milliseconds; it looks every second now.

## [0.2.0-alpha.2] - 2026-10-22

### Fixed
- `setup.sh` given a folder took the shareware demo in its `DEMO/` (it has
  `EP1.EXE` too) when `find` listed it first; it takes the shallowest now.

## [0.2.0-alpha.1] - 2026-10-22

### Added
- **The installer**, for Windows and Linux: recomp-launcher built from
  `launcher/launcher.json` by `.github/workflows/installer.yml`. Every push
  to main leaves it as an artifact; a `v*` tag puts it on that release, and
  the tag is the version it shows. It finds the game, builds, and plays.
- `setup.sh` takes `--yes --game-dir DIR`; both setups print `[n/5]` steps,
  end a failure with `Setup stopped:`, find GOG's installer in the folder
  they are given, and need no git when pcrecomp is already beside them (the
  installer downloads it, at the pinned commit).
- **Linux**, natively: the same lifted C and DOS machine built with gcc,
  with SDL2 for the window, sound and pad (`src/host.c`, `src/present.c`,
  `src/pad.c`); `setup.sh` (the tools, the game, pcrecomp, lift, build, a
  launcher) and `build-linux.sh`, after the Red Alert 2 recomp's. Every
  remaster feature works there; the settings menu is a dialog. Conformance
  133/133 on Debian 13, from a clean `./setup.sh`, and its frames are
  bit-identical to the Windows build's.
- The remaster (docs/remaster.md), all optional and off with `--classic`:
  - **The whole table** (F7): `vga_compose_table` draws the page of video
    memory the game scrolls over -- the full table, ball included -- with the
    scoreboard under it, from the CRTC registers, for every table.
  - `src/present.c`: a Direct3D 11 presenter, from the Gunman Chronicles
    recomp: sharp-bilinear, smooth, CRT, nearest, integer (F12), a vivid look
    (F9), a dark blur of the picture beside it (from Red Alert 2), GDI if
    Direct3D will not start. `--present WxH` renders `--shot-at` frames
    through it headless.
  - A settings menu (right-click, F10) and `saves\epicpinball.ini`, which
    keeps the choices and the window's place; F11 and Alt+Enter fullscreen,
    PrtSc screenshots. Command-line choices win for the run and are not saved.
  - Smooth sound: the DSP's 22 kHz samples interpolated to 44.1 kHz (Settings
    → Sound → Original for the held steps).
  - `src/pad.c`: the Xbox controller mapped by `saves\controller.ini`, GOG's
    mapping by default.
- Conformance: the whole table and the presenter on a table with each
  scoreboard height; selftest: the page arithmetic and the interpolation.

### Changed
- `--scale` is now the scaling mode; the window size is `--window N`.
  `--display` is gone (F12 and `--scale` replace it).

### Removed
- The INT 33h mouse driver and mouse capture, left from Blake Stone: the game
  never asks for a mouse. Right-click is the settings menu.

### Changed
- Pinned to pcrecomp 1dfdaef, now that the toolkit changes this needs are merged
  (pcrecomp#74, #75).

## [0.1.0] - 2026-10-10

### Added
- `tools/lift.py`: lifts `PINBALL.EXE`, the thirteen table EXEs and the MASI
  mixer and Sound Blaster driver, each as its own image at the segment it runs
  at. Finds code through decoded calls and jumps, bounded and unbounded jump
  tables (`mov reg, cs:[bx+T] / jmp reg`), unrolled-loop entry tables, routines
  stored in called-through variables, the MASI driver header, and stops at
  `int 21h/4Ch`.
- `tools/discover.py`: lift, build, play every table headless, repeat until
  every address reached is lifted (four rounds from nothing).
- `src/images.c`: which lifted program or driver owns an address, which are
  live, and where each was placed (`work/layout.txt`, `work/misses/`).
- `src/dos.c`: DOS EXEC, so PINBALL runs the tables; program loading from the
  game folder; the `SETUP.EXE -cd` check answered; drivers noticed as PINBALL
  reads them in; a 1024-block arena.
- `src/vga.c`: CRTC line compare, for the tables' split-screen scoreboard.
- `src/audio.c`: the Sound Blaster 16 DSP (4.05: `41h` rate, `C0h`–`C6h` 8-bit
  mono/stereo, signed/unsigned) with stereo output; IRQ 7.
- Polled `3DAh` reads cost emulated time, so retrace waits inside the timer
  interrupt end in deterministic runs.
- Interrupt state reset when a program exits from inside an interrupt handler.
- Trace builds: lifted code at `/Od` (seconds to build) and a watchdog that
  prints the lifted-call ring and the main thread's generated-C line when the
  guest stops polling.
- `tools/conformance.py`: boot, menu, all thirteen tables played, scoreboard,
  scrolling, SB16 stream, audio, determinism — 125/125.
- `tests/selftest.c` (split screen, SB16 stereo, the image registry; no game
  data) and CI on Windows: lint, selftest, conformance (which skips there).
- `Setup.cmd` / `scripts/setup.ps1`: the Quick start, from a GOG install or
  GOG's offline installer (unpacked with innoextract) to a shortcut.
- The DOS machine started from the Blake Stone recomp's (same author, MIT),
  without its hi-res renderer and OPL2.
