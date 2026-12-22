#!/usr/bin/env python3
"""
hd_tables.py - each table's page at four times its size, for --hd.

    python3 tools/hd_tables.py              # every table
    python3 tools/hd_tables.py 9 13         # these
    python3 tools/hd_tables.py --scaler xbr 9
    python3 tools/hd_tables.py --out DIR 9  # there, not work/hd/
    python3 tools/hd_tables.py --animated 8 # a table it would leave out (below)

Writes work/hd/tableN.hd, which the game shows with --hd (src/hd.c; one in
the save folder's hd/ it takes first: copy them to a cabinet that way), and
beside it tableN.png, tableN-lit.png and more to look at. Built here, from your
copy of the game, once: nothing is upscaled while the game runs, and nothing
of it is in the repository (work/ is ignored).

What it makes a page from, all the game's own:
  - the page as the game draws it at the table's start, as its bytes
    (--shot-pages), before a ball is served;
  - every lamp's lit and unlit picture, from the table's sprite table
    (tools/feedback_map.py finds it): the page with every lamp out, and
    with every lamp lit;
  - the palette as it is in play;
  - each flipper on its way up and down: the page frame by frame through a
    press of each flipper key, the ball still in its lane. A flipper has
    three pictures besides the one at rest (the upper flippers of tables 4
    and 12 too);
  - the plunger: the page frame by frame through a pull of it. It is one
    picture (a spring, a rod) that moves down a pixel at a time over what
    is under it, and is kept as that: the picture, which of its pixels are
    its own, and the lane with it pulled right back. A cabinet's plunger
    pulls it further than the game does, all the way down its window: the
    lane the game never shows there is the lane it does show, moved down
    whole;
  - the ball: its picture as the table's program has it (15 by 14 pixels).

Each of the two pages goes through the scaler whole, so a lit lamp is
upscaled where it sits and meets what is round it without a seam; a flipper
on its way goes through it with the page 32 pixels round it. The plunger and
the ball move over the page, so each goes through it twice, on black and on
white: what differs between the two is how much of each HD pixel is its own
(the game lays it over the HD page by that much, src/hd.c):
  realesrgan  Real-ESRGAN's anime model (the default; below)
  xbr         ffmpeg's xBR: gentler, nothing to download but ffmpeg
  nearest     every pixel four times: for testing, the game's own picture

The game changes its palette in play (table 1 dims between balls), so an HD
page of colours would be wrong half the time. Each HD pixel is kept as a
mix of two of the palette entries round the pixel it came from (its own
and its eight neighbours'), the weight in eighths. The game shows it
through the palette as it is, and it fades and flashes with the table.

A table that moves most of its page by changing the palette is left out:
Enigma's marble (table 8) is 86% of its page and changes some 17 times a
second, and each change would redraw and upload the whole HD page (3 to
20 ms, measured). Such a table shows the game's own picture; --animated
builds its page all the same.

Real-ESRGAN needs a Python with torch and spandrel, and the model:

    python3 -m venv work/hd/venv
    work/hd/venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu \\
        --extra-index-url https://pypi.org/simple torch spandrel numpy pillow packaging
    curl -L -o work/hd/RealESRGAN_x4plus_anime_6B.pth \\
        https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth
    work/hd/venv/bin/python tools/hd_tables.py

(On macOS, leave out the two index options: pip's own torch is the one.)

(about 250 MB to download, 1.1 GB installed; BSD 3-Clause, Xintao Wang.) It
runs on the CPU, some three seconds a page. The model is checked by its
SHA-256, and loaded as weights only: nothing in the file is run.
"""
import collections
import hashlib
import itertools
import os
import shutil
import struct
import subprocess
import sys
import zlib

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conformance
import feedback_map

ROOT = conformance.ROOT
OUT = os.path.join(ROOT, 'work', 'hd')
N = 4                                   # the scale
STEPS = 8                               # a mix's weight, in these
MODEL = os.path.join(OUT, 'RealESRGAN_x4plus_anime_6B.pth')
MODEL_SHA256 = 'f872d837d3c90ed2e05227bed711af5671a6fd1c9f7d7e91c911a61f155e99da'

# Lettering the model misreads (it is a few pixels high: "16X" comes out
# "I6X"), by table: page rectangles x0, y0, x1, y1 that take xBR's picture
# instead, when ffmpeg is there. Looked at one table at a time; a table not
# here has not been looked at yet.
GENTLE = {
    9: [(4, 4, 68, 30),          # KERNEL PANIC!
        (0, 34, 40, 98),         # 16X 8X 4X 2X
        (136, 4, 244, 34),       # Virtual Fantasy
        (138, 110, 198, 126),    # Net-Lag
        (214, 114, 264, 148),    # Sync & Reboot
        (208, 164, 250, 178),    # CRYPTO
        (72, 154, 144, 178),     # Cybernetic Implants
        (36, 188, 90, 212),      # Ice Breaker
        (224, 206, 262, 234),    # CPU Hog
        (0, 334, 44, 394)],      # Tense Deck Shoot Again
}

# Plungers the model misreads the same way: a coil spring six pixels wide
# comes out as white hooks on black, its grey gone. These tables' plungers
# take xBR's picture, when ffmpeg is there. (The rods of tables 5 and 6 and
# the springs of 7, 11 and 12 it reads well.)
GENTLE_PLUNGER = {1, 2, 3, 4, 9, 10, 13}
SHOWS = 3                               # rows of a plunger left in its window with a cabinet's pulled right back


# ---- the table's own pictures ------------------------------------------------------

def capture(n, tmp):
    """Table n's page, as its bytes: over its start (no ball yet; the lamps
    blink) and the first seconds of a game (the palette of play).
    -> ([page] of its start, [palette] of play), pages 2-D uint8, palettes 256x3"""
    keys, up, _ = conformance.table_keys(n)
    shots = {f'start{k:02d}': up - 5200 + k * 200 for k in range(24)}
    shots.update({f'play{k}': up + 1500 + k * 600 for k in range(8)})
    code, _ = conformance.run(tmp, (up + 6500) / 1000, keys, shots, ['--cabinet', '--shot-pages'])
    pages, pals = [], []
    for name in sorted(shots, key=shots.get):
        p = os.path.join(tmp, name + '-page.bmp')
        if not os.path.exists(p):
            continue
        im = Image.open(p)
        if im.mode != 'P':
            sys.exit(f'table {n}: {p} is not a page as bytes')
        if name.startswith('start'):
            pages.append(np.array(im))
        else:
            pals.append(np.array(im.getpalette(), np.uint8).reshape(-1, 3)[:256])
    if code or len(pages) < 6 or len(pals) < 4:
        sys.exit(f'table {n}: the run failed, or gave {len(pages)} pages of its start ({tmp}/run.log)')
    return pages, pals


def lamp_pictures(n):
    """Every lamp's lit and unlit picture, from the table's sprite table. A
    picture: x, y on the page, its width in bytes of a plane and its rows,
    then its rows, each four planes of that many bytes (Mode X's).
    -> [((x, y, lit), (x, y, unlit))], the pictures 2-D uint8"""
    img = f'ep{n}'
    file, load, size, _ = feedback_map.lifted_as(img)
    module = feedback_map.exe_module(img, file, size)
    v = {}
    found = feedback_map.lamps(feedback_map.read_functions(img), v, load, module, feedback_map.scan(img)['values']['ds'])
    base = v['lamp_seg'] * 16

    def picture(p):
        x, y, wb, rows = struct.unpack_from('<4H', module, base + p)
        d = np.frombuffer(module, np.uint8, wb * 4 * rows, base + p + 8)
        return x, y, d.reshape(rows, 4, wb).transpose(0, 2, 1).reshape(rows, wb * 4)
    return [(picture(l[0]), picture(l[1])) for l in found]


def stamp(page, pictures):
    out = page.copy()
    for x, y, a in pictures:
        a = a[:max(0, out.shape[0] - y), :max(0, out.shape[1] - x)]
        out[y:y + a.shape[0], x:x + a.shape[1]] = a
    return out


def references(n, tmp):
    """-> the page with every lamp out, with every lamp lit, the lamps'
    rectangles [(x, y, w, h)], the palette of play (256x3), and how much of
    the page (0 to 1) is in entries the table keeps changing in play."""
    pages, pals = capture(n, tmp)
    lamps = lamp_pictures(n)
    out = [stamp(p, [l[1] for l in lamps]) for p in pages]
    most, seen = collections.Counter(o.tobytes() for o in out).most_common(1)[0]
    if seen < 3:
        sys.exit(f'table {n}: its page never stood still over its start ({seen} frames alike)')
    base = np.frombuffer(most, np.uint8).reshape(out[0].shape)
    lit = stamp(base, [l[0] for l in lamps])
    rects = []
    for (x, y, a), (x2, y2, b) in lamps:
        x0, y0 = min(x, x2), min(y, y2)
        x1, y1 = max(x + a.shape[1], x2 + b.shape[1]), max(y + a.shape[0], y2 + b.shape[0])
        x1, y1 = min(x1, base.shape[1]), min(y1, base.shape[0])
        if x1 > x0 and y1 > y0:
            rects.append((x0, y0, x1 - x0, y1 - y0))
    # each entry as most of those frames have it: not a lamp's flash, nor a fade
    pal = np.array([collections.Counter(tuple(p[i]) for p in pals).most_common(1)[0][0] for i in range(256)], np.uint8)
    moving = np.array([len({tuple(p[i]) for p in pals}) >= 3 for i in range(256)])     # not a dim or a fade: those are two
    return base, lit, rects, pal, float(moving[base].mean())


def flippers(n, tmp, base, lit, rects):
    """Each flipper's pictures on its way: a game is started and each flipper
    key held for 0.6 s, the ball still in its lane, and the page taken
    every 7 ms. A flipper is a part of the page (300 pixels or more) that
    first changes two to five frames after its key, and has a few pictures.
    A lamp that goes on or off meanwhile is not counted.
    -> [(x, y, mask, [picture])]: the part's corner on the page, which of
    its pixels the flipper is (with two pixels round them), and the page
    there for each picture but the one at rest"""
    keys, p, _ = conformance.table_keys(n)
    keys = ','.join([k for k in keys.split(',') if int(k.split(':')[0]) <= p] + [f'{p + 1000}:LSHIFT+600', f'{p + 2200}:RSHIFT+600'])
    FRAMES, STEP, LEAD = 136, 7, 50
    shots = {f'{side}{k:03d}': t0 - LEAD + k * STEP for side, t0 in (('l', p + 1000), ('r', p + 2200)) for k in range(FRAMES)}
    sub = os.path.join(tmp, 'flippers')
    os.makedirs(sub, exist_ok=True)
    code, _ = conformance.run(sub, (p + 3300) / 1000, keys, shots, ['--cabinet', '--shot-pages'])
    inlamp = np.zeros(base.shape, bool)
    for x, y, w, h in rects:
        inlamp[y:y + h, x:x + w] = True
    found = []
    for side in 'lr':
        frames = [np.array(Image.open(f)) for f in (os.path.join(sub, f'{side}{k:03d}-page.bmp') for k in range(FRAMES)) if os.path.exists(f)]
        if code or len(frames) < FRAMES // 2:
            sys.exit(f'table {n}: the flippers\' run failed ({sub}/run.log)')
        rest = frames[0]
        lamp = lambda f: inlamp & ((f == base) | (f == lit)) & ((rest == base) | (rest == lit))    # a lamp's own change
        moved = [(f != rest) & ~lamp(f) for f in frames]
        var = np.logical_or.reduce(moved)
        lab = np.zeros(var.shape, np.int32)
        parts = 0
        for y, x in zip(*np.nonzero(var)):                 # the parts: pixels within two of one another
            if lab[y, x]:
                continue
            parts += 1
            todo = [(y, x)]
            lab[y, x] = parts
            while todo:
                a, b = todo.pop()
                for c in range(max(0, a - 2), min(var.shape[0], a + 3)):
                    for d in range(max(0, b - 2), min(var.shape[1], b + 3)):
                        if var[c, d] and not lab[c, d]:
                            lab[c, d] = parts
                            todo.append((c, d))
        for c in range(1, parts + 1):
            m = lab == c
            if m.sum() < 300:
                continue
            first = next(i for i, mv in enumerate(moved) if (mv & m).any())
            if not LEAD / STEP + 2 <= first <= LEAD / STEP + 9:      # not at its key: a message, the ball
                continue
            ys, xs = np.nonzero(m)
            y0, y1 = max(0, ys.min() - 2), min(m.shape[0], ys.max() + 3)
            x0, x1 = max(0, xs.min() - 2), min(m.shape[1], xs.max() + 3)
            wide = np.zeros(m.shape, bool)                 # and two pixels round it, so its edge is drawn with it
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    wide[max(0, dy):m.shape[0] + min(0, dy), max(0, dx):m.shape[1] + min(0, dx)] |= \
                        m[max(0, -dy):m.shape[0] + min(0, -dy), max(0, -dx):m.shape[1] + min(0, -dx)]
            pictures = {}
            for f, mv in zip(frames, moved):
                if not (mv & m).any():
                    continue
                pic = np.where(m & ~lamp(f), f, base)[y0:y1, x0:x1]
                pictures.setdefault(pic.tobytes(), pic)
            if not 1 <= len(pictures) <= 12:
                continue
            found.append((int(x0), int(y0), wide[y0:y1, x0:x1], list(pictures.values())))
    return found


def components(m, reach=2):
    """the parts of a mask: pixels within `reach` of one another -> [mask]"""
    lab = np.zeros(m.shape, np.int32)
    parts = 0
    for y, x in zip(*np.nonzero(m)):
        if lab[y, x]:
            continue
        parts += 1
        todo = [(y, x)]
        lab[y, x] = parts
        while todo:
            a, b = todo.pop()
            for c in range(max(0, a - reach), min(m.shape[0], a + reach + 1)):
                for d in range(max(0, b - reach), min(m.shape[1], b + reach + 1)):
                    if m[c, d] and not lab[c, d]:
                        lab[c, d] = parts
                        todo.append((c, d))
    return [lab == c for c in range(1, parts + 1)]


def ball_picture(n, frames):
    """The ball's picture, from the table's program: its width and height
    (16 bits each), then its pixels row by row, 0 where it has none. Every
    place in the program that could be one (a round picture of about that
    size) is looked for on pages with a ball in the lane: the one every
    pixel of which a page has, is it.
    -> (the picture, 2-D uint8; x, y where it was on that page), or None"""
    img = f'ep{n}'
    file, _, size, _ = feedback_map.lifted_as(img)
    module = bytes(feedback_map.exe_module(img, file, size))
    could = []
    for pw in range(11, 20):
        for ph in range(11, 20):
            at = module.find(struct.pack('<HH', pw, ph))
            while at >= 0:
                if at + 4 + pw * ph <= len(module):
                    pic = np.frombuffer(module, np.uint8, pw * ph, at + 4).reshape(ph, pw)
                    own = pic != 0
                    mid = np.nonzero(own[ph // 2])[0]
                    if (not (own[0, 0] or own[0, -1] or own[-1, 0] or own[-1, -1]) and own.mean() > 0.7
                            and len(mid) >= pw - 2 and mid[-1] - mid[0] == len(mid) - 1):
                        could.append(pic)
                at = module.find(struct.pack('<HH', pw, ph), at + 1)
    for f in frames:
        page = f.tobytes()
        h, w = f.shape
        for pic in could:
            ph, pw = pic.shape
            own = pic != 0
            mid = np.nonzero(own[ph // 2])[0]
            row = pic[ph // 2, mid[0]:mid[-1] + 1].tobytes()
            at = page.find(row)
            while at >= 0:
                x, y = at % w - int(mid[0]), at // w - ph // 2
                if 0 <= y <= h - ph and 0 <= x <= w - pw and (f[y:y + ph, x:x + pw][own] == pic[own]).all():
                    return pic.copy(), x, y
                at = page.find(row, at + 1)
    return None


def plunger(n, tmp, base, lit, rects):
    """The plunger, and the ball in its lane: a game is started and Space
    held for three seconds, the page taken every 10 ms, and on for a while
    after it is let go. The plunger is what changes under the ball while it
    is held: one picture, a pixel further down at a time, over what is under
    it. Every page taken is checked to be that.
    -> (the ball's picture or None,
        the plunger or None: x, y of its window on the page; the window with
        it pulled right back; with it at rest in play; which pixels of that
        are the plunger's own; how many pixels the game pulls it back at
        most; how many a cabinet's plunger does (below),
        the lane where the ball waits, without it, if the table's own page
        has a ball there (tables 7 and 9 start with one): x, y, the pixels,
        which of them)"""
    keys, p, _ = conformance.table_keys(n)
    HOLD, STEP, AFTER = 3000, 10, 600
    keys = ','.join([k for k in keys.split(',') if int(k.split(':')[0]) <= p] + [f'{p + 1500}:SPACE+{HOLD}'])
    shots = {f'p{k:03d}': p + 1400 + k * STEP for k in range((HOLD + AFTER) // STEP)}
    sub = os.path.join(tmp, 'plunger')
    os.makedirs(sub, exist_ok=True)
    code, _ = conformance.run(sub, (p + 1500 + HOLD + AFTER) / 1000, keys, shots, ['--cabinet', '--shot-pages'])
    frames = [np.array(Image.open(f)) for f in (os.path.join(sub, f'{k}-page.bmp') for k in sorted(shots)) if os.path.exists(f)]
    if code or len(frames) < len(shots) - 2:
        sys.exit(f'table {n}: the plunger\'s run failed ({sub}/run.log)')
    held = frames[:(100 + HOLD) // STEP - 3]               # until Space is let go
    found = ball_picture(n, held[len(held) // 2::12])      # held that long, a ball is in the lane
    if not found:
        print(f'table {n}: no picture of the ball found in its program: the ball and the plunger stay the game\'s own')
        return None, None, None
    ball, bx, by = found
    bh, bw = ball.shape
    rect = (slice(by, by + bh), slice(bx, bx + bw))
    like = lambda f: (f[rect][ball != 0] == ball[ball != 0]).mean()
    clear = frames[-1] if like(frames[-1]) < 0.3 and (frames[-1][rect] == frames[-2][rect]).all() else None    # the ball has gone
    lane = None
    if like(base) > 0.9:
        if clear is None:
            print(f'table {n}: its own page has a ball in the lane, and the ball did not leave it: that stays in its HD page')
        else:
            lane = (bx, by, clear[rect], ball != 0)
    inball = np.zeros(base.shape, bool)
    inball[rect] = ball != 0
    inlamp = np.zeros(base.shape, bool)
    for x, y, rw, rh in rects:
        inlamp[y:y + rh, x:x + rw] = True
    rest = frames[0]
    often = np.zeros(base.shape, np.int32)
    for f in held:
        often += (f != rest) & ~(inlamp & ((f == base) | (f == lit)) & ((rest == base) | (rest == lit))) & ~inball
    under = [m for m in components(often >= 6)                              # under the ball, in its lane
             if m.sum() >= 40 and np.nonzero(m)[0].min() >= by + bh // 2
             and np.nonzero(m)[1].max() >= bx and np.nonzero(m)[1].min() < bx + bw]
    if not under:
        print(f'table {n}: nothing moves under the ball as Space is held: its plunger stays the game\'s own')
        return ball, None, lane
    ys, xs = np.nonzero(np.logical_or.reduce(under))
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    if y0 <= by + bh:                                      # the ball rests on it, and hides its top
        y0 = by + bh - 3 if clear is not None else by + bh
    H, W = y1 - y0, x1 - x0
    win = (slice(y0, y1), slice(x0, x1))
    hidden = inball[win]
    seen = collections.Counter(np.where(hidden, 0, f[win]).tobytes() for f in held)
    pictures = []                                          # in the order they come: further each time
    for f in held:
        q = np.where(hidden, 0, f[win])
        if seen[q.tobytes()] >= 3 and not any((q == o).all() for o in pictures):    # one seen for a frame: the game half way through drawing
            pictures.append(q)
    at_rest, back = pictures[0], pictures[-1].copy()
    if hidden.any():
        if (clear[win][~hidden] != at_rest[~hidden]).any():
            print(f'table {n}: its plunger is not at rest again once the ball has gone: it stays the game\'s own')
            return ball, None, lane
        at_rest = clear[win]                               # all of it: the ball has gone
        for j in range(H - 2, -1, -1):                     # under the ball with it pulled back: the lane, as just below
            back[j] = np.where(hidden[j], back[j + 1], back[j])
    far = [0]
    for q, before in zip(pictures[1:], pictures):          # how far down each has it: the one before, moved, and the lane above
        s = far[-1]
        miss = [((q[s + d:] != before[s:H - d]) & ~hidden[s + d:] & ~hidden[s:H - d]).sum()
                + ((q[s:s + d] != back[s:s + d]) & ~hidden[s:s + d]).sum() for d in range(1, min(8, H - s))]
        far.append(s + 1 + int(np.argmin(miss)) if miss else s)
    most = max(far)
    # each pixel of the picture: the plunger's own (it is that byte wherever it is), or what is under shows there
    solid = np.zeros((H, W), np.uint8)
    wrong = 0
    for i in range(W):
        for j in range(H):
            there = [(q[j + s, i], back[j + s, i]) for q, s in zip(pictures, far) if j + s < H and not hidden[j + s, i]]
            is_own = all(v == at_rest[j, i] for v, _ in there)
            is_under = all(v == u for v, u in there)
            if is_own and is_under:
                solid[j, i] = j > 0 and solid[j - 1, i]    # either: as the pixel above it, so the plunger is one piece
            elif is_own or is_under:
                solid[j, i] = is_own
            else:
                wrong += 1
    model = lambda s: np.where(np.pad(solid, ((s, 0), (0, 0)))[:H] > 0, np.pad(at_rest, ((s, 0), (0, 0)))[:H], back)
    if wrong or most < 2 or any(((model(s) != q) & ~hidden).any() for q, s in zip(pictures, far)):
        print(f'table {n}: its plunger is not one picture moving down ({wrong} pixels of {W}x{H} say so): it stays the game\'s own')
        return ball, None, lane
    # A cabinet's plunger pulls it all the way down: until SHOWS rows of it are left in its window, as the game's own
    # full pull leaves on tables 11 and 12 (elsewhere the game stops with 8 to 33 rows showing). The game never shows
    # the lane that far down, so there it is the lane the game does show, moved down whole: each pixel the plunger
    # covers at the game's full pull is the lane's `most` rows above it.
    top = int(np.nonzero(solid.any(1))[0].min())
    full = max(most, H - top - SHOWS)
    if full > most:
        covered = np.pad(solid, ((most, 0), (0, 0)))[:H] > 0
        longer = back.copy()
        for j in range(top + most, H):
            longer[j] = np.where(covered[j], longer[j - most], longer[j])
        model = lambda s: np.where(np.pad(solid, ((s, 0), (0, 0)))[:H] > 0, np.pad(at_rest, ((s, 0), (0, 0)))[:H], longer)
        if any(((model(s) != q) & ~hidden).any() for q, s in zip(pictures, far)):    # the game's own pulls must still be it
            full = most
        else:
            back = longer
    return ball, (x0, y0, back, at_rest, solid, most, full), lane


def cutout(rgb, own, scaler, tmp):
    """A picture that moves over the page, at the scale: `own` says which of
    its pixels are its own. Through the scaler on black and on white: what
    differs is not its own. -> its colours, and how much of each HD pixel is
    its own (0 to 255)"""
    if scaler == 'nearest':
        return nearest(rgb), nearest(np.where(own, 255, 0).astype(np.uint8)[..., None])[..., 0]
    on = [scaled_part(np.where(own[..., None], rgb, v).astype(np.uint8), scaler, tmp).astype(np.float32) for v in (0, 255)]
    a = (1 - (on[1] - on[0]).mean(-1) / 255).clip(0, 1)
    a = np.where(a > 0.97, 1, np.where(a < 0.03, 0, a))
    col = (on[0] / np.maximum(a, 0.05)[..., None]).clip(0, 255)
    return (col + 0.5).astype(np.uint8), (a * 255 + 0.5).astype(np.uint8)


# ---- the scalers ------------------------------------------------------------------

_model = None


def realesrgan(rgb):
    global _model
    if _model is None:
        try:
            import torch
            from spandrel import ModelLoader
        except ImportError:
            sys.exit('Real-ESRGAN needs a Python with torch and spandrel: see the top of tools/hd_tables.py '
                     '(or --scaler xbr)')
        if not os.path.exists(MODEL):
            sys.exit(f'no model at {os.path.relpath(MODEL, ROOT)}: see the top of tools/hd_tables.py (or --scaler xbr)')
        sha = hashlib.sha256(open(MODEL, 'rb').read()).hexdigest()
        if sha != MODEL_SHA256:
            sys.exit(f'{os.path.relpath(MODEL, ROOT)} is not the model this was made with (SHA-256 {sha})')
        torch.set_grad_enabled(False)
        _model = ModelLoader(device='cpu').load_from_file(MODEL).eval()      # weights only: spandrel's unpickler runs nothing
        if _model.scale != N:
            sys.exit(f'the model scales by {_model.scale}, not {N}')
    import torch
    x = torch.from_numpy(rgb.copy()).permute(2, 0, 1)[None].float() / 255
    x = torch.nn.functional.pad(x, (8, 8, 8, 8), mode='replicate')           # so the page's edge is not a picture's edge
    y = _model(x)[0, :, 8 * N:-8 * N, 8 * N:-8 * N].clamp(0, 1).permute(1, 2, 0).numpy()
    return (y * 255 + 0.5).astype(np.uint8)


def xbr(rgb, tmp):
    if not shutil.which('ffmpeg'):
        return None
    a, b = os.path.join(tmp, 'xbr-in.png'), os.path.join(tmp, 'xbr-out.png')
    Image.fromarray(rgb).save(a)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a, '-vf', f'xbr=n={N}', '-pix_fmt', 'rgb24', b], check=True)
    return np.array(Image.open(b).convert('RGB'))


def nearest(rgb):
    return np.repeat(np.repeat(rgb, N, 0), N, 1)


def scaled_part(rgb, scaler, tmp):
    """a part of a page: the scaler alone"""
    return nearest(rgb) if scaler == 'nearest' else xbr(rgb, tmp) if scaler == 'xbr' else realesrgan(rgb)


def scaled(n, rgb, scaler, tmp, more=()):
    """a page: the scaler, and xBR's picture in the table's GENTLE rectangles and in `more`"""
    if scaler == 'nearest':
        return nearest(rgb)
    soft = xbr(rgb, tmp)
    if scaler == 'xbr':
        if soft is None:
            sys.exit('--scaler xbr needs ffmpeg')
        return soft
    hd = realesrgan(rgb)
    if soft is not None:
        for x0, y0, x1, y1 in GENTLE.get(n, []) + list(more):
            hd[y0 * N:y1 * N, x0 * N:x1 * N] = soft[y0 * N:y1 * N, x0 * N:x1 * N]
    return hd


# ---- an HD picture as palette entries ------------------------------------------------

def entries(page, pal, hd):
    """Each HD pixel as two palette entries and a weight (0 to STEPS, of the
    second): the nearest to the scaler's colour that two of the nine entries
    round its own pixel can mix. -> a, b, weight, each HD-sized uint8"""
    h, w = page.shape
    pad = np.pad(page, 1, mode='edge')
    nb = np.stack([np.repeat(np.repeat(pad[dy:dy + h, dx:dx + w], N, 0), N, 1) for dy in range(3) for dx in range(3)])
    col = pal[nb].astype(np.float32)
    t = hd.astype(np.float32)
    d = ((col - t) ** 2).sum(-1)
    d[4] -= 1                                           # its own pixel, when it is as near
    k = d.argmin(0)[None]
    best = np.take_along_axis(d, k, 0)[0]
    a = np.take_along_axis(nb, k, 0)[0]
    b = a.copy()
    wt = np.zeros(a.shape, np.uint8)
    for i, j in itertools.combinations(range(9), 2):
        v = col[j] - col[i]
        vv = (v * v).sum(-1)
        q = np.round((((t - col[i]) * v).sum(-1) / np.maximum(vv, 1)).clip(0, 1) * STEPS)
        dd = ((col[i] + v * (q / STEPS)[..., None] - t) ** 2).sum(-1)
        m = (vv > 0) & (q > 0) & (q < STEPS) & (dd < best - 0.5)
        best[m] = dd[m]
        a[m], b[m], wt[m] = nb[i][m], nb[j][m], q[m].astype(np.uint8)
    swap = a > b                                        # one way to write each mix
    a, b = np.where(swap, b, a), np.where(swap, a, b)
    wt = np.where(swap, STEPS - wt, wt).astype(np.uint8)
    return a, b, wt


def shown(a, b, wt, pal):
    """as the game shows it (src/hd.c)"""
    p = pal.astype(np.uint32)
    return ((p[a] * (STEPS - wt[..., None]) + p[b] * wt[..., None] + STEPS // 2) // STEPS).astype(np.uint8)


def build(n, scaler, out, animated):
    tmp = os.path.join(out, f'make{n}')
    os.makedirs(tmp, exist_ok=True)
    base, lit, rects, pal, moving = references(n, tmp)
    path = os.path.join(out, f'table{n}.hd')
    if moving > 0.25 and not animated:
        if os.path.exists(path):
            os.remove(path)
        print(f'table {n}: left out. {moving * 100:.0f}% of its page is in palette entries the table keeps changing, and an HD '
              f'page would be redrawn whole each time: the game\'s own picture (--animated builds it all the same)')
        return
    h, w = base.shape
    ball, pl, lane = plunger(n, tmp, base, lit, rects)
    if lane:                                            # the table's own page has a ball waiting: the pages without it
        x, y, pixels, which = lane
        base, lit = base.copy(), lit.copy()
        for page in (base, lit):
            page[y:y + pixels.shape[0], x:x + pixels.shape[1]][which] = pixels[which]
    mixes = []
    more = []                                           # the plunger as the table's own page has it, before a game: as in play
    if pl and n in GENTLE_PLUNGER:
        more.append((max(0, pl[0] - 2), max(0, pl[1] - 2), min(w, pl[0] + pl[2].shape[1] + 2), min(h, pl[1] + pl[2].shape[0] + 2)))
    for page in (base, lit):
        mixes.append(entries(page, pal, scaled(n, pal[page], scaler, tmp, more)))
    inside = np.zeros((h, w), bool)                     # the lit page counts only where a lamp is
    for x, y, rw, rh in rects:
        inside[y:y + rh, x:x + rw] = True
    inside = np.repeat(np.repeat(inside, N, 0), N, 1)
    mixes[1] = tuple(np.where(inside, l, o) for l, o in zip(mixes[1], mixes[0]))
    # the flippers on their way: each picture upscaled with the page 32 pixels round it
    PAD = 32
    parts = flippers(n, tmp, base, lit, rects)
    part_mixes = []
    for x, y, mask, pictures in parts:
        ph, pw = mask.shape
        y0, y1, x0, x1 = max(0, y - PAD), min(h, y + ph + PAD), max(0, x - PAD), min(w, x + pw + PAD)
        for pic in pictures:
            page = base.copy()
            page[y:y + ph, x:x + pw] = pic
            crop = page[y0:y1, x0:x1]
            a, b, wt = entries(crop, pal, scaled_part(pal[crop], scaler, tmp))
            cut = (slice((y - y0) * N, (y - y0 + ph) * N), slice((x - x0) * N, (x - x0 + pw) * N))
            part_mixes.append((a[cut], b[cut], wt[cut]))
    # the plunger: the lane with it pulled right back, and it at rest on black and on white
    extra, pl_alpha, ball_alpha = [], None, None
    if pl:
        x, y, back, at_rest, solid, most, full = pl
        ph, pw = back.shape
        y0, y1, x0, x1 = max(0, y - PAD), min(h, y + ph + PAD), max(0, x - PAD), min(w, x + pw + PAD)
        cut = (slice((y - y0) * N, (y - y0 + ph) * N), slice((x - x0) * N, (x - x0 + pw) * N))
        with_ = 'xbr' if scaler == 'realesrgan' and n in GENTLE_PLUNGER and shutil.which('ffmpeg') else scaler
        page = base.copy()
        page[y:y + ph, x:x + pw] = back
        a, b, wt = entries(page[y0:y1, x0:x1], pal, scaled_part(pal[page[y0:y1, x0:x1]], with_, tmp))
        extra.append((a[cut], b[cut], wt[cut]))
        page[y:y + ph, x:x + pw] = at_rest
        own = np.ones(page.shape, bool)
        own[y:y + ph, x:x + pw] = solid > 0
        col, alpha = cutout(pal[page[y0:y1, x0:x1]], own[y0:y1, x0:x1], with_, tmp)
        a, b, wt = entries(page[y0:y1, x0:x1], pal, col)
        extra.append((a[cut], b[cut], wt[cut]))
        pl_alpha = alpha[cut]
    if ball is not None:                                # the ball, a pixel of nothing round it
        ball = np.pad(ball, 1)
        own = ball != 0
        near = ball.copy()                              # its edge mixes with its own entries, not with entry 0
        for _ in range(3):
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                moved = np.roll(near, (dy, dx), (0, 1))
                near = np.where(near == 0, moved, near)
        EDGE = 8
        col, alpha = cutout(np.pad(pal[near], ((EDGE, EDGE), (EDGE, EDGE), (0, 0)), mode='edge'), np.pad(own, EDGE), scaler, tmp)
        cut = (slice(EDGE * N, -EDGE * N), slice(EDGE * N, -EDGE * N))
        extra.append(entries(near, pal, col[cut]))
        ball_alpha = alpha[cut]
    pack = lambda m: (m[0].astype(np.uint32) << 16) | (m[1].astype(np.uint32) << 8) | m[2]
    packed = [pack(m).ravel() for m in mixes + part_mixes + extra]
    table, codes = np.unique(np.concatenate(packed), return_inverse=True)
    if len(table) > 0xFFFF:
        sys.exit(f'table {n}: {len(table)} different mixes, over the 65535 the file holds')
    codes = codes.astype('<u2')
    big = 2 * h * N * w * N
    mix = np.stack([table >> 16 & 255, table >> 8 & 255, table & 255, np.zeros_like(table)], 1).astype(np.uint8)
    raw = struct.pack('<4HI', w, h, N, len(rects), len(table)) + base.tobytes() + lit.tobytes()
    raw += b''.join(struct.pack('<4H', *r) for r in rects) + mix.tobytes() + codes[:big].tobytes()
    raw += struct.pack('<H', len(parts))
    at = big
    for x, y, mask, pictures in parts:
        ph, pw = mask.shape
        raw += struct.pack('<5H', x, y, pw, ph, len(pictures)) + mask.astype(np.uint8).tobytes()
        for pic in pictures:
            raw += pic.tobytes() + codes[at:at + ph * N * pw * N].tobytes()
            at += ph * N * pw * N
    raw += struct.pack('<H', 1 if pl else 0)
    if pl:
        x, y, back, at_rest, solid, most, full = pl
        ph, pw = back.shape
        area = ph * N * pw * N
        raw += struct.pack('<6H', x, y, pw, ph, most, full) + back.tobytes() + at_rest.tobytes() + solid.tobytes()
        raw += codes[at:at + 2 * area].tobytes() + pl_alpha.tobytes()
        at += 2 * area
    raw += struct.pack('<H', 1 if ball is not None else 0)
    if ball is not None:
        area = ball.size * N * N
        raw += struct.pack('<2H', ball.shape[1], ball.shape[0]) + ball.tobytes() + codes[at:at + area].tobytes() + ball_alpha.tobytes()
        at += area
    assert at == len(codes)
    with open(path, 'wb') as f:
        f.write(b'EPHD' + struct.pack('<II', 4, len(raw)) + zlib.compress(raw, 6))
    if pl:                                              # to look at: at rest, the game's full pull, a cabinet's
        x, y, back, at_rest, solid, most, full = pl
        under, top = shown(*extra[0], pal).astype(np.float32), shown(*extra[1], pal).astype(np.float32)
        al = pl_alpha.astype(np.float32)[..., None] / 255
        look = []
        for s in (0, most * N, full * N):
            t, a = np.zeros_like(top), np.zeros_like(al)
            t[s:], a[s:] = top[:top.shape[0] - s], al[:al.shape[0] - s]
            look.append(under * (1 - a) + t * a)
        Image.fromarray(np.concatenate(look, 1).astype(np.uint8)).save(os.path.join(out, f'table{n}-plunger.png'))
    if ball is not None:
        col = shown(*extra[-1], pal).astype(np.float32)
        al = ball_alpha.astype(np.float32)[..., None] / 255
        Image.fromarray(np.concatenate([col * al + v * (1 - al) for v in (0, 128, 255)], 1).astype(np.uint8)).save(
            os.path.join(out, f'table{n}-ball.png'))
    for k, ((x, y, mask, pictures), m) in enumerate(zip([p for p in parts for _ in p[3]], part_mixes)):
        Image.fromarray(shown(*m, pal)).save(os.path.join(out, f'table{n}-flipper{k}.png'))
    for name, (a, b, wt) in zip(('', '-lit'), mixes):
        Image.fromarray(shown(a, b, wt, pal)).save(os.path.join(out, f'table{n}{name}.png'))
    print(f'table {n}: {os.path.relpath(path)} ({os.path.getsize(path) // 1024} KB, {w * N}x{h * N}, {len(rects)} lamps, '
          f'{len(parts)} flippers with {sum(len(p[3]) for p in parts)} pictures, '
          f'{f"a plunger at {pl[0]},{pl[1]} {pl[2].shape[1]}x{pl[2].shape[0]} pulled {pl[5]} pixels ({pl[6]} by a cabinet)" if pl else "no plunger"}, '
          f'{"a ball" if ball is not None else "no ball"}, '
          f'{len(table)} mixes, {scaler})')


def main():
    args = sys.argv[1:]
    opt = {'--scaler': 'realesrgan', '--out': OUT}
    for o in opt:
        if o in args:
            i = args.index(o)
            opt[o] = args[i + 1] if i + 1 < len(args) else ''
            del args[i:i + 2]
    scaler, out = opt['--scaler'], opt['--out']
    animated = '--animated' in args
    if animated:
        args.remove('--animated')
    if scaler not in ('realesrgan', 'xbr', 'nearest') or not out or any(not a.isdigit() or not 1 <= int(a) <= 13 for a in args):
        sys.exit(__doc__.strip().split('\n\n')[1])
    if not os.path.exists(conformance.EXE):
        sys.exit(f'no build at {conformance.EXE}: build first (README)')
    os.makedirs(out, exist_ok=True)
    for n in [int(a) for a in args] or range(1, 14):
        build(n, scaler, out, animated)
    return 0


if __name__ == '__main__':
    sys.exit(main())
