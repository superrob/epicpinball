#!/usr/bin/env python3
"""
table3d.py - a table as a 3D scene, for --3d.

    python3 tools/table3d.py                      # all 13: work/3d/tableN.e3d, in the page's own pixels
    python3 tools/table3d.py --scaler realesrgan 1     # work/3d/table1-hd.e3d, what --3d shows with --hd
    python3 tools/table3d.py --both               # both of those for all 13, in one go
    python3 tools/table3d.py --jobs 1             # one table at a time: several are built side by side
                                                  # (as many as tools/hd_tables.py would, which says how many)
    python3 tools/table3d.py --scaler realesrgan --cpu   # upscaled on the CPU, not the graphics card (the same file)

Built here, from your copy of the game, once; nothing of it is in the
repository (work/ is ignored). What it is made from:
  - the table's page as the game draws it (tools/hd_tables.py takes it), as
    palette entries: it is also the collision map, so what is drawn and what
    the ball runs into are the same pixels;
  - the palette, whose entries come sorted by material, light to dark: the
    yellow plastic, the brass, the floor's grey and its painted shadows. So
    which pixels are plastic is known, and its painted light can be taken
    out, entry by entry, for the scene's own light;
  - tools/tables3d/tableN.json: the heights, the ramps' centre lines and what
    else a flat picture cannot say, written by hand.

Every top is textured by the page from straight above (u, v are the page's
x, y). Lengths are page pixels; x right, y down the page, z up. The file is
described at the top of src/scene3d.c. work/3d/tableN-read.png shows what was
read as what.
"""
import io
import json
import os
import struct
import sys
import zlib

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conformance
import hd_tables

ROOT = conformance.ROOT
OUT = os.path.join(ROOT, 'work', '3d')
HERE = os.path.dirname(os.path.abspath(__file__))


def span(*pairs):
    out = np.zeros(256, bool)
    for lo, hi in pairs:
        out[lo:hi + 1] = True
    return out


# The palette's materials. The entries' numbers are the engine's rules as
# much as the artist's: what a ball hits and what covers it goes by them.
# These are Super Android's; another table's description has its own where
# they differ ("materials": spans as "50-6F E7-EC", one entry as "28").
MATERIALS = {
    'plastic': '50-6F E7-EC',                   # the walls and plastics, with their painted light
    'solid': 'E7-EC',                           # plastic a ball on the playfield stops at
    'other': '30-4F',                           # another material a wire may cross, whole on both its sides
    'rail': 'B5-C7',                            # ramp wires
    'dark': '00 2C-2F 86-8F',                   # painted shadows
    'ramp_dark': '00 86-8F',                    # those on the ramps' floors
    'tops': '00 2C-2F 50-6F 86-8F E7-EC',       # what is taken out of the plastic's top
    'notch': '00-1F 50-6F E7-EC',               # what a notch in the plastic may be and is filled
    'line': '2B-2F F1',                         # the dark line along a wire
    'outside': '00 2F 8F',                      # beside the table
    'colour': 'E9', 'floor': '28', 'sling_floor': '28 2A',     # the plastic's own, unshaded; the floor's
    'skirt': '80', 'rails': 'BE', 'middle': 'BE', 'steel': '08', 'white': '02', 'black': '00', 'flipper': '17', 'band': '7A', 'gate': '08',
}


def materials(spec):
    """Sets them for a table: a mask of the 256 entries each, or one entry"""
    one = ('colour', 'floor', 'skirt', 'rails', 'middle', 'steel', 'white', 'black', 'flipper', 'band', 'gate')
    got = dict(MATERIALS, **spec.get('materials', {}))
    for k in got:
        if k not in MATERIALS:
            sys.exit(f'no such material: {k}')
        MAT[k] = int(got[k], 16) if k in one else spans(got[k])


def spans(text):
    return span(*[[int(v, 16) for v in (q.split('-') * 2)[:2]] for q in text.split()])


MAT = {}


# ---- masks --------------------------------------------------------------------

def grow(m, r):
    """m and all within r pixels of it"""
    out = m.copy()
    H, W = m.shape
    k = int(np.ceil(r))
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            if dx * dx + dy * dy <= r * r and (dx or dy):
                out[max(0, dy):H + min(0, dy), max(0, dx):W + min(0, dx)] |= m[max(0, -dy):H + min(0, -dy), max(0, -dx):W + min(0, -dx)]
    return out


def flood(open_, seeds):
    """the part of open_ that seeds reach, up, down, left and right"""
    m = open_ & seeds
    while True:
        n = m.copy()
        n[1:] |= m[:-1]; n[:-1] |= m[1:]; n[:, 1:] |= m[:, :-1]; n[:, :-1] |= m[:, 1:]
        n &= open_
        if (n == m).all():
            return m
        m = n


def pieces(m):
    """the connected parts of m -> [mask]"""
    out, left = [], m.copy()
    while left.any():
        seed = np.zeros_like(m)
        seed[np.unravel_index(left.argmax(), m.shape)] = True
        p = flood(left, seed)
        out.append(p)
        left &= ~p
    return out


def filled(page, gone):
    """The page with the pixels `gone` taken from the nearest one that is not"""
    out, todo = page.copy(), gone.copy()
    if not todo.any() or todo.all():                    # none to take from: as it was
        return out
    H, W = page.shape
    v, t = out.reshape(-1), todo.reshape(-1)
    at = np.flatnonzero(t)                              # a ring at a time, from the left, right, above, below
    while at.size:
        y, x = np.divmod(at, W)
        took, val = np.zeros(at.size, bool), np.zeros(at.size, v.dtype)
        for step, there in ((-1, x > 0), (1, x < W - 1), (-W, y > 0), (W, y < H - 1)):
            k = np.flatnonzero(there & ~took)
            k = k[~t[at[k] + step]]
            val[k] = v[at[k] + step]
            took[k] = True
        v[at[took]] = val[took]
        t[at[took]] = False
        at = at[~took]
    return out


def bridged(page, gone, reach=9):
    """The page without the thin lines `gone` (the wires): each of their
    pixels from beside the line, where the two sides across it are the same
    material, over the shortest way across; else the nearest pixel"""
    H, W = page.shape
    out = filled(page, gone)
    kind = np.where(MAT['plastic'][page], 1, np.where(MAT['other'][page], 2, 0))
    for y, x in zip(*np.nonzero(gone)):
        best = None
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            ends = []
            for g in (1, -1):
                k = 1
                while k <= reach and 0 <= y + g * k * dy < H and 0 <= x + g * k * dx < W and gone[y + g * k * dy, x + g * k * dx]:
                    k += 1
                if k > reach or not (0 <= y + g * k * dy < H and 0 <= x + g * k * dx < W):
                    break
                ends.append((k * np.hypot(dy, dx), page[y + g * k * dy, x + g * k * dx], kind[y + g * k * dy, x + g * k * dx]))
            if len(ends) == 2 and ends[0][2] == ends[1][2]:
                far = ends[0][0] + ends[1][0]
                if best is None or far < best[0]:
                    best = (far, min(ends)[1])
        if best:
            out[y, x] = best[1]
    return out


def rects(shape, list_):
    m = np.zeros(shape, bool)
    for x0, y0, x1, y1 in list_:
        m[y0:y1, x0:x1] = True
    return m


def polygon(shape, points):
    im = Image.new('1', (shape[1], shape[0]))
    ImageDraw.Draw(im).polygon([tuple(p) for p in points], fill=1)
    return np.array(im)


def discs(shape, list_, more=0):
    yy, xx = np.mgrid[:shape[0], :shape[1]] + 0.5
    m = np.zeros(shape, bool)
    for x, y, r in list_:
        m |= (xx - x) ** 2 + (yy - y) ** 2 <= (r + more) ** 2
    return m


def along(shape, a, b, r):
    """within r of the line a-b (a third number of theirs, a height, counts in its length)"""
    a, b = np.array(a, float), np.array(b, float)
    m = np.zeros(shape, bool)
    x0, y0 = (max(0, int(np.floor(v - r)) - 1) for v in np.minimum(a[:2], b[:2]))       # nothing outside this box is
    x1, y1 = (max(0, min(end, int(np.ceil(v + r)) + 1)) for v, end in zip(np.maximum(a[:2], b[:2]), shape[::-1]))
    if x1 <= x0 or y1 <= y0:
        return m
    yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
    d = b - a
    t = (((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / (d @ d)).clip(0, 1)
    m[y0:y1, x0:x1] = (xx - a[0] - t * d[0]) ** 2 + (yy - a[1] - t * d[1]) ** 2 <= r * r
    return m


def read_page(page, spec):
    """What is what on the page. -> dict of masks and pages"""
    shape = page.shape
    bars = np.zeros(shape, bool)
    for b in spec['bars']:
        bars |= along(shape, b['from'], b['to'], b['r'] + 1.5)
    plates = np.zeros(shape, bool)                      # mesh the game dithers: whole
    for q in spec['plates']:
        plates |= polygon(shape, q)
    decks = np.zeros(shape, bool)                       # raised floors, their walls left out
    for d in spec.get('decks', []):
        decks |= polygon(shape, d['area']) & (~MAT['plastic'][page] | spans(d['colours'])[page])
    wire = MAT['rail'][page] & ~bars
    for d in spec.get('decks', []):
        wire &= ~(polygon(shape, d['area']) & spans(d['colours'])[page])
    near = np.pad(wire, 1).astype(int)
    near = near[:-2, 1:-1] + near[2:, 1:-1] + near[1:-1, :-2] + near[1:-1, 2:]
    wires = wire | ((near >= 3) & ~bars & ~plates)      # and the dots between a dithered one's
    thin = grow(wire, 1.5) & MAT['line'][page]
    wires |= thin & rects(shape, spec['edged'])         # and there, the dark line along them
    for w in spec['wires']:                             # one painted where it stands here: off the floor
        if 'lift' in w:
            for a, b in zip(w['points'], w['points'][1:]):
                wires |= along(shape, a, b, w['r'] + 1.2) & spans(w['lift'])[page]
    for w in spec['slings']:
        if 'lift' in w:
            for a, b in zip(w['rubber'], w['rubber'][1:]):
                wires |= along(shape, a, b, 3) & spans(w['lift'])[page]
    under = bridged(page, wires)                        # the page with no wires over it
    bumpers = discs(shape, [b['at'] + [b['r']] for b in spec['bumpers']], 1)
    yellow = MAT['plastic'][under] & ~bars & ~bumpers & ~decks
    core = yellow[:-1, :-1] & yellow[1:, :-1] & yellow[:-1, 1:] & yellow[1:, 1:]      # no line a pixel wide: a copper trace
    thick = np.zeros(shape, bool)
    for dy, dx in ((0, 0), (0, 1), (1, 0), (1, 1)):
        thick[dy:shape[0] - 1 + dy, dx:shape[1] - 1 + dx] |= core
    yellow &= thick
    plastic = np.zeros(shape, bool)
    for p in pieces(yellow):
        if MAT['solid'][under[p]].sum() >= 12 and p.sum() >= 40:    # not a copper trace, nor the android's armbands
            plastic |= p
    for w in spec['walls']:                             # the table's thin walls, whole where wires cross them
        for a, b in zip(w['points'], w['points'][1:]):
            plastic |= along(shape, a, b, w['r'])
    plastic |= rects(shape, spec.get('solid', []))      # and what is lettered all over
    holes = discs(shape, spec['holes'])
    plastic |= plates & ~holes
    closed = ~grow(~grow(plastic, 4), 4)                # a screw at its edge is part of it, and no notch
    plastic |= closed & ~holes & ~plastic & MAT['notch'][under] & ~decks
    for p in pieces(~plastic):                          # its screws and lettering are part of it
        if p.sum() < 130 and not (p & (holes | decks | bumpers)).any():
            plastic |= p
    plastic &= ~holes                                   # the cup at a channel's end: a rail's brown, bridged above
    for q in spec.get('trim', []):                      # 'trim': what the drawing makes a wall bulge with and is none
        plastic &= ~polygon(shape, q)
    corners = np.zeros(shape, bool)
    corners[:, 0] = corners[:, -1] = True
    outside = flood(~plastic & MAT['outside'][under] & ~rects(shape, spec.get('inside', [])), corners)
    flips = np.zeros(shape, bool)
    for f in spec['flippers']:
        flips |= along(shape, f['pivot'], f['tip'], max(f['r']) + 2) & ~plastic
    pads = []
    for d in spec.get('pads', []):                      # a round target: all of its colour there
        if 'area' in d:                                 # or an outline of its own, at a height of its own
            pads.append(polygon(shape, d['area']))
        else:
            there = pieces(rects(shape, [d['rect']]) & spans(d['colours'])[page])
            pads.append(max(there, key=lambda q: q.sum()))
        plastic &= ~pads[-1]
    posts = discs(shape, [p['at'] + [p['r']] for p in spec['posts']], 1.5)
    slings = np.zeros(shape, bool)                      # their rubbers
    for s in spec['slings']:
        slings |= rects(shape, [s['rect']]) & ~plastic & ~MAT['sling_floor'][under]
    slingplates = np.zeros(shape, bool)                 # built from their outlines, not from the page's pixels
    for s in spec['slings']:
        if 'plate' in s:
            q = polygon(shape, s['plate'])
            slingplates |= q
            plastic &= ~grow(q, 2.5)
    return dict(slingplates=slingplates, bars=bars, mesh=plates & ~grow(~plates, 3) & ~holes, wires=wires, under=under, plastic=plastic, holes=holes, outside=outside, flippers=flips, bumpers=bumpers,
                posts=posts, slings=slings, decks=decks, pads=pads)


def bared(n, tmp, spec, base, lit, rect, plastic):
    """'under': true on a flipper: the floor it rests on is the art under it, from the game's own pictures of
    it raised (hd_tables.flippers), not the floor's one colour. -> (the pixels, the page with them so)"""
    cache = os.path.join(tmp, 'raised.npz')
    if not os.path.exists(cache):
        found = hd_tables.flippers(n, tmp, base, lit, rect)
        keep(cache, **{f'{k}{i}': v for i, (x, y, _, pics) in enumerate(found) for k, v in (('at', (x, y)), ('pics', np.stack(pics)))})
    c = np.load(cache)
    found = [(c[f'at{i}'], c[f'pics{i}']) for i in range(len(c.files) // 2)]

    def bat_mask(a, b, ra, rb):                         # the flipper's shape from above
        out = np.zeros(base.shape, bool)
        for t in np.linspace(0, 1, 48):
            out |= discs(base.shape, [[*(a + (b - a) * t), ra + (rb - ra) * t]])
        return out

    where, page, gone = np.zeros(base.shape, bool), base.copy(), np.zeros(base.shape, bool)
    for f in spec['flippers']:
        if not f.get('under'):
            continue
        a, b = np.array(f['pivot'], float), np.array(f['tip'], float)
        rest = bat_mask(a, b, f['r'][0] + 1.5, f['r'][1] + 1.5)
        (x, y), pics = min(found, key=lambda q: np.hypot(*(q[0] + np.array(q[1].shape[:0:-1]) / 2 - (a + b) / 2)))
        box_ = (slice(y, y + pics.shape[1]), slice(x, x + pics.shape[2]))
        whole = base.copy()
        whole[box_] = max(pics, key=lambda q: ((q != base[box_]) & rest[box_]).sum())     # the one furthest up
        q = np.radians(f['sweep'])
        tip = a + np.array([[np.cos(q), -np.sin(q)], [np.sin(q), np.cos(q)]]) @ (b - a)
        still = bat_mask(a, tip, f['r'][0] + 1.5, f['r'][1] + 1.5)      # what it covers up there too
        there = along(base.shape, f['pivot'], f['tip'], max(f['r']) + 2) & ~plastic
        page[there & ~still] = whole[there & ~still]
        gone |= there & still & rest
        where |= there
    return where, filled(page, gone)


def art(page, spec, m, under, lamps):
    """The layers' pages, the painted light out: `page`, and it with no wires
    over it; lamps: the pixels that are not always the same. -> the floor, the tops, the ramps' floors"""
    plain = MAT['floor']
    raised = m['slingplates'] | m['plastic'] | m['bars'] | m['flippers'] | m['bumpers'] | m['posts'] | m['slings']
    for q in m['pads']:
        raised = raised | q
    floor = np.where(raised | m['decks'], plain, under).astype(np.uint8)
    if 'bare' in m:                                     # under the flippers: the art, where the game shows it
        where, bare = m['bare']
        floor[where] = bare[where]
    keep = rects(page.shape, spec['keep_dark']) | m['holes'] | m['outside']
    shadow = MAT['dark'][floor] & ~keep & grow(raised | m['outside'], 17)
    floor = np.where(shadow, plain, floor).astype(np.uint8)
    if spec.get('floor_filled'):                        # a textured floor: what is taken out comes from round it, no patches
        floor = filled(under, raised | m['decks'] | shadow)
        if 'bare' in m:
            floor[m['bare'][0]] = m['bare'][1][m['bare'][0]]
    for s in spec['slings']:
        x0, y0, x1, y1 = s['rect']
        floor[y0:y1, x0:x1] = plain
    for x0, y0, x1, y1, entry in spec['blank']:         # what stands there is a part of its own
        floor[y0:y1, x0:x1] = entry
    for q in spec.get('hidden', []):                    # and what a ramp's floor is drawn on
        floor[polygon(page.shape, q) & ~m['holes']] = plain
    for q in spec.get('fill', []):                      # likewise, but taken from what is round it: a part stands over it
        if isinstance(q, dict):                         # {"area", "not": entries not to take from (the part's own paint,
            there = polygon(page.shape, q['area']) & ~m['holes']      # which goes on past the area), "of": entries, only
            if 'of' in q:                               # the area's pixels in those (slivers of it left beside it)}
                there &= spans(q['of'])[floor]
            floor = np.where(there, filled(floor, there | spans(q['not'])[floor]), floor).astype(np.uint8)
            continue
        floor = filled(floor, polygon(page.shape, q) & ~m['holes'])
    tops = under.copy()
    tops[m['bars'] | m['flippers']] = page[m['bars'] | m['flippers']]
    tops[m['plastic'] & MAT['tops'][tops] & ~lamps & ~rects(page.shape, spec.get('keep_tops', []))] = MAT['colour']
    for q in spec.get('wipe', []):                      # painted shadows on a wall's top, where the real ones fall
        on = m['plastic']
        if q.get('slings'):                             # 'slings': the slingshots' plates instead (what is drawn over one
            on = m['slingplates'].copy()                # and stands up, a pad, keeps its drawing)
            for p_ in m['pads']:
                on &= ~p_
        tops[polygon(page.shape, q['area']) & on & spans(q['entries'])[tops] & ~lamps] = int(q['to'], 16)
    if 'rim' in spec:                                   # the dark outline round the walls, on their edge pixels only: a
        p = np.pad(m['plastic'], 1)                     # rounded edge takes the light itself, and past it those pixels
        inner = p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]     # would streak into what is beside the wall
        tops[m['plastic'] & ~inner & spans(spec['rim']['entries'])[tops] & ~lamps] = int(spec['rim']['to'], 16)
    for w in spec['walls']:                             # a thin one's 'top' in one entry: the art has its black
        if 'top' in w:                                  # outline and what is beside it there
            for a, b in zip(w['points'], w['points'][1:]):
                tops[along(page.shape, a, b, w['r'] + 0.5) & ~lamps] = int(w['top'], 16)
    tops[m['mesh']] = page[m['mesh']]                   # a channel's perforated floor: a drawing
    yy, xx = np.mgrid[:page.shape[0], :page.shape[1]] + 0.5
    for b in spec['bumpers']:                           # a bumper's skirt; its cap keeps its drawing
        d = np.hypot(xx - b['at'][0], yy - b['at'][1])
        if b.get('flat') or b.get('dome'):              # its whole drawing is the cap's
            continue
        if b.get('drawn'):                              # all of it does, but not the wire or the floor at its rim
            tops = filled(tops, (d <= b['r'] + 1) & ~MAT['plastic'][tops])
            continue
        tops[(d <= b['r'] + 1) & (d > b['r'] * 0.56)] = MAT['skirt']
    # each layer's colours go on past its edges: the scaler, and the eye, look across one
    ramps = filled(under, raised | (MAT['ramp_dark'][under] & ~keep))
    if 'ramp_floor' in spec:                            # one colour, but for a deck's drawings
        ramps = np.where(grow(m['decks'], 3), filled(under, ~m['decks']), int(spec['ramp_floor'], 16)).astype(np.uint8)
    for d in spec.get('decks', []):                     # 'only': a deck drawn in those entries alone, past its edges too
        if 'only' in d:
            its = polygon(page.shape, d['area'])
            ramps = np.where(grow(its, 3), filled(under, ~(its & spans(d['only'])[under])), ramps).astype(np.uint8)
    for d in spec.get('decks', []):                     # a cover ('vault') keeps its drawing whole, over walls and wires
        if 'vault' in d:
            q = polygon(page.shape, d['area'])
            ramps[q] = page[q]
    tops = filled(tops, ~raised)
    for c in spec.get('clean', []):                     # painted leftovers: in 'area', what is not of the entries 'from'
        its = {'floor': floor, 'tops': tops, 'ramps': ramps}[c.get('layer', 'floor')]     # takes the nearest pixel that is,
        q = polygon(page.shape, c['area']) & ~m['holes']
        if 'by' in c:                                   # or with 'by', the one so far from it
            ys, xs = np.nonzero(q)
            its[ys, xs] = its[ys + c['by'][1], xs + c['by'][0]]
        else:
            its[q] = filled(its, ~spans(c['from'])[its])[q]
    return floor, tops, ramps


def shade(m, spec):
    """How much of the light from all round reaches each pixel of the floor,
    past what stands on it: 0 to 1"""
    high = np.where(m['plastic'] | m['slingplates'], spec['plastic']['height'], 0).astype(np.float32)
    for q in spec['plastic'].get('apart', []):
        high[m['plastic'] & polygon(high.shape, q['area'])] = q.get('height', spec['plastic']['height'])
    for k in ('bumpers', 'posts'):
        for b in spec[k]:
            high = np.maximum(high, discs(high.shape, [b['at'] + [b['r']]]) * b['height'])
    for d in spec.get('decks', []):                     # dark under it, where it is up
        up = along_path(m['decks'], centre(d['path'])[0])
        high = np.maximum(high, np.where(up > 10, up, 0))
    for q in spec.get('heaps', []):                     # round a pile
        high = np.maximum(high, polygon(high.shape, q['area']) * np.mean([z for _, z in q['slope']]))
    for q in spec.get('stumps', []):
        high = np.maximum(high, (polygon(high.shape, q['outline']) & ~discs(high.shape, [q['at'] + [q['r']]])) * np.mean(q['height']))
    H, W = high.shape
    pad = np.pad(high, 48)
    out = np.zeros((H, W), np.float32)
    DIRS = 16
    for a in np.arange(DIRS) * 2 * np.pi / DIRS:
        steep = np.zeros((H, W), np.float32)
        for d in range(1, 46, 2):
            y, x = int(round(np.sin(a) * d)), int(round(np.cos(a) * d))
            steep = np.maximum(steep, pad[48 + y:48 + y + H, 48 + x:48 + x + W] / d)
        out += 1 - steep / np.sqrt(1 + steep * steep)
    return blurred(out / DIRS, 1.2)


def copied(under, page, spec, wires):
    """A drawing the wires cross, from where the table has the same one whole"""
    out = under.copy()
    for c in spec['same']:
        dx, dy = c['by']
        there = polygon(page.shape, c['at'])
        ys, xs = np.nonzero(there)
        whole = ~wires[ys + dy, xs + dx]                # not where a wire crosses that one too
        ys, xs = ys[whole], xs[whole]
        out[ys, xs] = page[ys + dy, xs + dx]
    for c in spec.get('mend', []):                      # 'mend': a drawing a wire crosses on a slant, carried on
        step = np.array(c['along'], float)              # its own way: in 'at', each of the wire's pixels mirrored
        step /= np.linalg.norm(step)                    # from what is beside it along 'along', from the nearer side;
        its = grow(wires, c.get('grow', 0))             # 'grow': so many pixels round the wire with it, its dark edge
        for y, x in zip(*np.nonzero(polygon(page.shape, c['at']) & its)):
            best = None
            for way in (step, -step):
                for k in range(1, 12):
                    u, v = np.rint((x, y) + way * k).astype(int)
                    if not (0 <= v < page.shape[0] and 0 <= u < page.shape[1]):
                        break
                    if not its[v, u]:
                        if best is None or k < best[0]:
                            a, b = np.rint((x, y) + way * (2 * k - 1)).astype(int).clip(0, (page.shape[1] - 1, page.shape[0] - 1))
                            best = (k, page[v, u] if its[b, a] else page[b, a])
                        break
            if best:
                out[y, x] = best[1]
    return out


# ---- meshes -------------------------------------------------------------------

# A mesh's texture: one of the layers, or NONE and one palette entry all over
FLOOR, TOPS, RAMPS, NONE = 0, 1, 2, 255
LAYERS = 3
# What moves it: nothing, a flipper (the first is PART_FLIP), the plunger
PART_FIXED, PART_FLIP, PART_PLUNGER = 0, 1, 9


class Mesh:
    def __init__(self, layer, entry=0, rough=0.4, metal=0.0, coat=0.0, part=PART_FIXED, lamp=255, when=0):
        self.layer, self.entry, self.rough, self.metal, self.coat = layer, entry, rough, metal, coat
        self.part, self.lamp, self.when = part, lamp, when      # there only while that lamp's picture is `when` (1: the first of its two)
        self.shine = 0                                          # in percent: so much brighter than its colour, and alight with it
        self.v, self.n, self.t, self.f, self.at = [], [], [], [], 0

    def add(self, v, n, f, uv=None):
        v = np.asarray(v, np.float32)
        self.v.append(v); self.n.append(np.asarray(n, np.float32)); self.t.append(v[:, :2] if uv is None else np.asarray(uv, np.float32))
        self.f.append(np.asarray(f, np.int64) + self.at)
        self.at += len(v)

    def arrays(self):
        n = np.concatenate(self.n)
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
        v, f = np.concatenate(self.v), np.concatenate(self.f)
        face = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        back = (face * n[f].sum(1)).sum(1) < 0          # every face the way its corners look
        f[back] = f[back][:, ::-1]
        return v, n.astype(np.float32), np.concatenate(self.t), f.astype(np.uint32)


def blurred(a, sigma):
    k = np.exp(-0.5 * (np.arange(-4, 5) / sigma) ** 2)
    k /= k.sum()
    p = np.pad(a.astype(np.float64), 4, mode='edge')
    p = np.apply_along_axis(np.convolve, 0, p, k, 'valid')
    return np.apply_along_axis(np.convolve, 1, p, k, 'valid')


def to_outline(f, reach):
    """How far each point of f is from where f crosses 0, up to `reach`"""
    H, W = f.shape
    pts = []
    for axis in (0, 1):
        a, b = (f[:-1], f[1:]) if axis == 0 else (f[:, :-1], f[:, 1:])
        j, i = np.nonzero((a > 0) != (b > 0))
        t = a[j, i] / (a[j, i] - b[j, i])
        pts.append(np.stack([i + t * axis, j + t * (1 - axis)], 1))
    pts = np.concatenate(pts)
    d = np.full(f.shape, float(reach))
    k = int(np.ceil(reach))
    at = np.floor(pts).astype(int)
    for dy in range(-k, k + 2):
        for dx in range(-k, k + 2):
            x, y = at[:, 0] + dx, at[:, 1] + dy
            on = (x >= 0) & (x < W) & (y >= 0) & (y < H)
            np.minimum.at(d, (y[on], x[on]), np.hypot(x - pts[:, 0], y - pts[:, 1])[on])
    return d


def raise_(mesh, side, mask, height, bevel, base=0.0, smooth=0.85, even=False, only=None):
    """A plate the shape of mask: a top with a rounded edge into `mesh`, its
    sides into `side`. The outline is the mask's, its steps smoothed out: by
    blurring, and then along the outline itself (even_outline), from which the
    rounded edge is measured. even: a flatter round, never so steep that its own
    shadow takes it. only: the cells to make of it; the shape is the whole
    mask's, so two that share it out meet with no seam"""
    H, W = mask.shape
    pad = np.pad(mask, 2)
    f = blurred(pad, smooth) - 0.5
    X, Y = np.meshgrid(np.arange(pad.shape[1]) - 1.5, np.arange(pad.shape[0]) - 1.5)
    verts, faces, edges, seen, kept, steps = [], [], [], {}, [], []

    def corner(i, j):
        key = (i, j)
        if key not in seen:
            seen[key] = len(verts)
            verts.append((X[j, i], Y[j, i]))
        return seen[key]

    def cross(a, b):
        key = (a, b) if a < b else (b, a)
        if key not in seen:
            a, b = key
            t = f[a[1], a[0]] / (f[a[1], a[0]] - f[b[1], b[0]])
            mix = lambda q: q[a[1], a[0]] * (1 - t) + q[b[1], b[0]] * t
            seen[key] = len(verts)
            verts.append((mix(X), mix(Y)))
        return seen[key]
    inside = f > 0
    for j, i in zip(*np.nonzero(inside[:-1, :-1] | inside[1:, :-1] | inside[:-1, 1:] | inside[1:, 1:])):
        mine = only is None or bool(only[min(max(j - 2, 0), H - 1), min(max(i - 2, 0), W - 1)])
        q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
        poly, cut = [], []
        for a, b in zip(q, q[1:] + q[:1]):
            ia, ib = inside[a[1], a[0]], inside[b[1], b[0]]
            if ia:
                poly.append(corner(*a))
            if ia != ib:
                poly.append(cross(a, b))
                cut.append((poly[-1], ia))
        for k in range(1, len(poly) - 1):
            faces.append((poly[0], poly[k], poly[k + 1])); kept.append(mine)
        if only is not None and mine:                   # a neighbouring cell that is another's: the step to it is shut
            for s, (di, dj) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))):
                a, b = q[s], q[(s + 1) % 4]
                ia, ib = inside[a[1], a[0]], inside[b[1], b[0]]
                theirs = not only[min(max(j + dj - 2, 0), H - 1), min(max(i + di - 2, 0), W - 1)]
                if theirs and (ia or ib):
                    steps.append((corner(*a) if ia else cross(a, b), corner(*b) if ib else cross(a, b)))
        for c, (p, out1) in enumerate(cut):             # where the outline leaves the shape, to where it comes back
            if out1:
                edges.append((p, cut[(c + 1) % len(cut)][0], mine))
    if not verts:
        return
    edges = np.array(edges, int).reshape(-1, 3)
    v, out = even_outline(np.array(verts, float), edges[:, :2])
    n = np.tile((0.0, 0.0, 1.0), (len(v), 1))
    deep = bevel * (0.35 if even else 0.9)
    z = np.full(len(v), float(base + height))
    if bevel and len(edges):
        d, away = from_outline(v, v[edges[:, 0]], v[edges[:, 1]], bevel)
        onto = np.zeros(len(v), bool); onto[edges[:, :2]] = True
        away[onto] = out[onto]; d[onto] = 0             # on the outline: its own way out
        u = 1 - (d / bevel).clip(0, 1)
        drop = u * u if even else 1 - np.sqrt(np.maximum(0, 1 - u * u))
        z -= deep * drop
        lean = 0.7 * u if even else 0.9 * u / np.sqrt(np.maximum(0.06, 1 - u * u))
        n[:, :2] = away * lean[:, None]
    if steps:
        a, b = np.array(steps, int).T
        d_ = v[b] - v[a]
        way = np.stack([d_[:, 1], -d_[:, 0]], 1) / np.maximum(np.linalg.norm(d_, axis=1), 1e-9)[:, None]
        low = np.full(len(a), float(base))
        sv = np.stack([np.column_stack([v[a], z[a]]), np.column_stack([v[b], z[b]]),
                       np.column_stack([v[b], low]), np.column_stack([v[a], low])], 1)
        k = 4 * np.arange(len(a))[:, None]
        side.add(sv.reshape(-1, 3), np.column_stack([np.repeat(way, 4, 0), np.zeros(4 * len(a))]),
                 np.concatenate([k + [0, 2, 1], k + [0, 3, 2]]))
    faces = np.array(faces, int)[np.array(kept, bool)]
    if len(faces):
        used, faces = np.unique(faces, return_inverse=True)
        mesh.add(np.column_stack([v, z])[used], n[used], faces.reshape(-1, 3))
    edges = edges[edges[:, 2] == 1]
    if len(edges):
        a, b = edges[:, 0], edges[:, 1]
        lip = np.full(len(a), base + height - (deep if bevel else 0))
        low = np.full(len(a), float(base))
        sv = np.stack([np.column_stack([v[a], lip]), np.column_stack([v[b], lip]),
                       np.column_stack([v[b], low]), np.column_stack([v[a], low])], 1)
        sn = np.stack([out[a], out[b], out[b], out[a]], 1)
        k = 4 * np.arange(len(a))[:, None]
        sf = np.concatenate([k + [0, 2, 1], k + [0, 3, 2]])
        side.add(sv.reshape(-1, 3), np.column_stack([sn.reshape(-1, 2), np.zeros(4 * len(a))]), sf)


def even_outline(v, edges, rounds=40, most=0.9):
    """The points of a shape (x, y), its outline (pairs of them, the shape on the same side of each) freed of the
    ripples a drawing's steps leave: Taubin's smoothing along it, which takes no size off, no point moved more
    than `most`; the points near the outline follow. -> the points, and at each on the outline the way out"""
    out = np.zeros_like(v)
    if not len(edges):
        return v, out
    N = len(v)
    a, b = edges[:, 0], edges[:, 1]
    count = np.bincount(a, minlength=N) + np.bincount(b, minlength=N)
    on = count > 0
    p = v.copy()
    for i in range(rounds):
        total = np.zeros_like(p)
        np.add.at(total, a, p[b]); np.add.at(total, b, p[a])
        p[on] += (0.6 if i % 2 == 0 else -0.62) * (total[on] / count[on, None] - p[on])
        move = p - v
        far = np.linalg.norm(move, axis=1)
        p = v + move * np.minimum(1, most / np.maximum(far, 1e-9))[:, None]
    d = p[b] - p[a]
    turn = np.stack([d[:, 1], -d[:, 0]], 1)
    np.add.at(out, a, turn); np.add.at(out, b, turn)
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
    # the rest of the top follows the outline it is near, so that no triangle is folded over
    move = p - v
    near, weight, reach = np.zeros_like(v), np.zeros(N), 2.5
    ids = np.nonzero(on)[0]
    order = np.lexsort((v[:, 0], v[:, 1] // 16))
    for at in range(0, N, 1500):
        mine = order[at:at + 1500]
        q = v[mine]
        m = ids[((v[ids] >= q.min(0) - reach) & (v[ids] <= q.max(0) + reach)).all(1)]
        if len(m):
            w = np.maximum(0, 1 - np.linalg.norm(q[:, None] - v[m][None], axis=2) / reach) ** 2
            near[mine] = w @ move[m]
            weight[mine] = w.sum(1)
    inner = ~on & (weight > 0)
    p[inner] = v[inner] + near[inner] / weight[inner, None] * np.minimum(1, weight[inner])[:, None]
    return p, out


def from_outline(v, a, b, reach):
    """How far each point v is from the outline's pieces a..b, up to `reach`, and the way to the nearest (unit)"""
    d, away = np.full(len(v), float(reach)), np.zeros_like(v)
    mid, ab = (a + b) / 2, b - a
    L = np.maximum((ab * ab).sum(1), 1e-12)
    order = np.lexsort((v[:, 0], v[:, 1] // 16))
    for at in range(0, len(v), 1500):
        ids = order[at:at + 1500]
        q = v[ids]
        m = np.nonzero(((mid >= q.min(0) - reach - 2) & (mid <= q.max(0) + reach + 2)).all(1))[0]
        if not len(m):
            continue
        w = q[:, None] - a[m][None]
        k = ((w * ab[m]).sum(2) / L[m]).clip(0, 1)
        gap = ab[m][None] * k[..., None] - w                        # from the point to the nearest of each piece
        far = np.linalg.norm(gap, axis=2)
        i = far.argmin(1)
        best = far[np.arange(len(q)), i]
        near = best < reach
        d[ids[near]] = best[near]
        # the way to the nearest; fading to none midway between two sides that face each other, where which is
        # nearer changes from one point to the next (a thin wall's middle: else its top is a saw)
        unit = gap / np.maximum(far, 1e-9)[..., None]
        one = unit[np.arange(len(q)), i]
        over = (far - best[:, None] + 2.0 * (1 + (unit * one[:, None]).sum(2)).clip(0, 1)).min(1)
        away[ids[near]] = (one * (over / 2.0).clip(0, 1)[:, None])[near]
    return d, away


def tube(mesh, points, r, n=8):
    p = np.asarray(points, float)
    keep = np.concatenate([[True], np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-3])
    p = p[keep]
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    up = np.where(np.abs(t[:, 2:]) > 0.95, [[1.0, 0, 0]], [[0, 0, 1.0]])
    a = np.cross(t, up); a /= np.linalg.norm(a, axis=1, keepdims=True)
    b = np.cross(a, t)
    w = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = a[:, None] * np.cos(w)[None, :, None] + b[:, None] * np.sin(w)[None, :, None]
    v = (p[:, None] + ring * r).reshape(-1, 3)
    f = []
    for i in range(len(p) - 1):
        for k in range(n):
            q, s = i * n + k, i * n + (k + 1) % n
            f += [(q, s, s + n), (q, s + n, q + n)]
    m = len(p) * n
    v = np.concatenate([v, p[:1], p[-1:]]); nn = np.concatenate([ring.reshape(-1, 3), -t[:1], t[-1:]])
    for k in range(n):
        f += [(m, (k + 1) % n, k), (m + 1, m - n + k, m - n + (k + 1) % n)]
    mesh.add(v, nn, f)


def lathe(mesh, at, profile, n=40, squash=1.0):
    """profile: (radius, z) from the middle of the top outward and down; squash: the page's drawing on it
    is that much as tall as it is wide"""
    p = np.array(profile, float)
    w = np.linspace(0, 2 * np.pi, n, endpoint=False)
    d = np.gradient(p, axis=0)
    nr, nz = -d[:, 1], d[:, 0]
    v, nn, f = [], [], []
    for (r, z), a, b in zip(p, nr, nz):
        for q in w:
            v.append((at[0] + r * np.cos(q), at[1] + r * np.sin(q), z)); nn.append((a * np.cos(q), a * np.sin(q), b))
    for i in range(len(p) - 1):
        for k in range(n):
            q, s = i * n + k, i * n + (k + 1) % n
            f += [(q, s, s + n), (q, s + n, q + n)]
    uv = None if squash == 1 else [(x, at[1] + (y - at[1]) * squash) for x, y, _ in v]
    mesh.add(v, nn, f, uv)


def lumps(p, cell):
    """Smooth noise at the points p, -1 to 1, a lump every `cell`; the same at the same place in every build"""
    q = np.asarray(p, float) / cell
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)
    out = np.zeros(len(q))
    for c in range(8):
        d = np.array([c & 1, c >> 1 & 1, c >> 2 & 1])
        k = ((i + d) * np.array([73856093, 19349663, 83492791])).sum(1) & 0x7fffffff
        k = ((k ^ (k >> 13)) * 1274126177) & 0x7fffffff
        out += (k % 1000 / 499.5 - 1) * np.prod(np.where(d, f, 1 - f), 1)
    return out


def rough_lathe(parts, at, profile, amp, cell, n=120, step=0.7):
    """lathe(), its surface knocked about by up to `amp`. parts: (mesh, from which point of the profile on),
    so that two meshes meet with no crack"""
    p = np.array(profile, float)
    pts, start = [p[0]], [0]                            # the profile cut finely; where each of its points went
    for a, b in zip(p, p[1:]):
        m = max(1, int(np.ceil(np.linalg.norm(b - a) / step)))
        pts += [a + (b - a) * k / m for k in range(1, m + 1)]
        start.append(len(pts) - 1)
    pts = np.array(pts)
    d = np.gradient(pts, axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    w = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s = np.cos(w), np.sin(w)
    v = np.stack([at[0] + pts[:, :1] * c, at[1] + pts[:, :1] * s, np.repeat(pts[:, 1:], n, 1)], 2)
    nn = np.stack([-d[:, 1:] * c, -d[:, 1:] * s, np.repeat(d[:, :1], n, 1)], 2)
    flat = v.reshape(-1, 3)
    v = v + nn * (amp * (lumps(flat, cell) + 0.4 * lumps(flat + 31.7, cell * 0.45))).reshape(len(pts), n, 1)
    # the normals of what it became: across the two ways along it, turned as the smooth one was
    new = np.cross(np.roll(v, -1, 1) - np.roll(v, 1, 1), np.gradient(v, axis=0))
    new *= np.sign((new * nn).sum(2, keepdims=True))
    size = np.linalg.norm(new, axis=2, keepdims=True)
    nn = np.where(size > 1e-6, new / np.maximum(size, 1e-6), nn)
    ends = [start[k] for _, k in parts[1:]] + [len(pts) - 1]
    for (mesh, k), last in zip(parts, ends):
        first = start[k]
        rows = last - first + 1
        f = []
        for i in range(rows - 1):
            for j in range(n):
                q, t = i * n + j, i * n + (j + 1) % n
                f += [(q, t, t + n), (q, t + n, q + n)]
        mesh.add(v[first:last + 1].reshape(-1, 3), nn[first:last + 1].reshape(-1, 3), f)


def rubber_band(mesh, path, side, z0, z1, thick):
    """A rubber band along `path` (page points), `side` +1 or -1 for which way is out of what it goes round:
    upright from z0 to z1, its edges rounded"""
    path = np.asarray(path, float)
    d = np.gradient(path, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    out = np.stack([d[:, 1], -d[:, 0]], 1) * side
    q = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    across = thick / 2 * np.sign(np.cos(q)) * np.abs(np.cos(q)) ** 0.6             # between a box and an oval
    up = (z1 - z0) / 2 * np.sign(np.sin(q)) * np.abs(np.sin(q)) ** 0.6
    v = np.concatenate([path[:, None] + out[:, None] * across[None, :, None],
                        np.broadcast_to((z0 + z1) / 2 + up, (len(path), len(q)))[..., None]], 2)
    nn = np.concatenate([out[:, None] * (np.cos(q) / thick)[None, :, None],
                         np.broadcast_to(np.sin(q) / (z1 - z0), (len(path), len(q)))[..., None]], 2)
    n = len(q)
    f = [t for i in range(len(path) - 1) for k in range(n)
         for a, b in (((i * n + k), (i * n + (k + 1) % n)),) for t in ((a, b, b + n), (a, b + n, a + n))]
    for i in (0, len(path) - 1):                        # its two ends shut
        f += [(i * n, i * n + k, i * n + k + 1) for k in range(1, n - 1)]
    mesh.add(v.reshape(-1, 3), nn.reshape(-1, 3), f)


def rounded(points, closed, times=2):
    """A line with its corners cut round (Chaikin's way); an open one keeps its ends"""
    p = np.asarray(points, float)
    for _ in range(times):
        a, b = p, np.roll(p, -1, 0)
        if not closed:
            a, b = a[:-1], b[:-1]
        q = np.stack([.75 * a + .25 * b, .25 * a + .75 * b], 1).reshape(-1, 2)
        p = q if closed else np.concatenate([p[:1], q, p[-1:]])
    return p


def band_way(plate, spec, thick, kick):
    """The way of a slingshot's rubber: along its plate's own rounded outline, from `from` on round to `to`,
    lying against it, its two ends going in under it; `kick` pushes the straight edge `edge` out"""
    p = rounded(plate, True, 3)
    p = np.concatenate([a + (b - a) * np.arange(m)[:, None] / m for a, b in zip(p, np.roll(p, -1, 0))
                        for m in (max(1, int(np.ceil(np.linalg.norm(b - a) / 0.6))),)])
    i, j = (int(((p - spec[k]) ** 2).sum(1).argmin()) for k in ('from', 'to'))
    q = p[np.arange(i, j + 1 + (len(p) if j < i else 0)) % len(p)]
    d = np.gradient(q, axis=0)
    n = np.stack([d[:, 1], -d[:, 0]], 1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    n *= np.sign(((q - p.mean(0)) * n).sum(1).mean())
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    tuck = np.clip(np.minimum(along, along[-1] - along) / 2.5, 0, 1)        # 0 at an end
    off = -thick / 2 + (thick - 0.4) * np.sin(tuck * np.pi / 2)             # from inside it to against it
    a, b = np.array(spec['edge'], float)
    k = ((q - a) @ (b - a) / ((b - a) ** 2).sum()).clip(0, 1)
    near = np.linalg.norm(q - a - (b - a) * k[:, None], axis=1) < 3
    return q + n * (off + kick * np.sin(np.pi * k) * near)[:, None]


def prism(mesh, outline, height, bevel, top_mesh=None):
    """A plate with a convex outline, its upper edge rounded; top_mesh: its flat top's, else the same"""
    p = rounded(outline, True, 3)
    mid = p.mean(0)
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    out = np.stack([d[:, 1], -d[:, 0]], 1)
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    out *= np.sign(((p - mid) * out).sum(1, keepdims=True))
    n = len(p)
    turn = np.linspace(0, np.pi / 2, 6)
    rings = [(0.0, 0.0, 1.0, 0.0)] + [(bevel * (1 - np.cos(q)), height - bevel + bevel * np.sin(q), np.cos(q), np.sin(q)) for q in turn]
    v = np.concatenate([np.column_stack([p - out * inset, np.full(n, z)]) for inset, z, _, _ in rings])
    nn = np.concatenate([np.column_stack([out * c, np.full(n, s)]) for _, _, c, s in rings])
    f = [t for i in range(len(rings) - 1) for k in range(n) for a, b in (((i * n + k), (i * n + (k + 1) % n)),)
         for t in ((a, b, b + n), (a, b + n, a + n))]
    mesh.add(v, nn, f)
    top = np.column_stack([np.vstack([p - out * bevel, mid]), np.full(n + 1, height)])
    (top_mesh or mesh).add(top, np.tile([0.0, 0.0, 1.0], (n + 1, 1)), [(k, (k + 1) % n, n) for k in range(n)])


def drawn_flipper(body, band, outline, z):
    """A flipper of the outline the game draws it with (page points, as it lies at rest): its rubber all round,
    as wide as drawn, and its top a little inside that"""
    p = np.array(outline, float)
    k = np.arange(len(p))
    p = even_outline(p, np.column_stack([k, np.roll(k, -1)]))[0]
    d = np.roll(p, -3, 0) - np.roll(p, 3, 0)            # over a few pixels: a drawing's stairs are no corners
    out = np.stack([d[:, 1], -d[:, 0]], 1)
    out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)
    out *= np.sign(((p - p.mean(0)) * out).sum(1).mean())
    for mesh, inset, z0, z1 in ((band, 0.0, 3.0, z - 3.0), (body, 1.4, z - 4.0, z)):
        q = p - out * inset
        n = len(q)
        turn = np.linspace(0, np.pi / 2, 5)
        rings = [(0.0, z0, 1.0, 0.0)] + [(1.2 * (1 - np.cos(a)), z1 - 1.2 + 1.2 * np.sin(a), np.cos(a), np.sin(a)) for a in turn]
        v = np.concatenate([np.column_stack([q - out * i, np.full(n, h)]) for i, h, _, _ in rings])
        nn = np.concatenate([np.column_stack([out * c, np.full(n, s)]) for _, _, c, s in rings])
        f = [t for i in range(len(rings) - 1) for k in range(n) for a, b in (((i * n + k), (i * n + (k + 1) % n)),)
             for t in ((a, b, b + n), (a, b + n, a + n))]
        mesh.add(v, nn, f)
        top = q - out * 1.2
        mesh.add(np.column_stack([np.vstack([top, top.mean(0)]), np.full(n + 1, z1)]), np.tile([0.0, 0.0, 1.0], (n + 1, 1)),
                 [(k, (k + 1) % n, n) for k in range(n)])


def turned(points, about, degrees):
    a = np.radians(degrees)
    d = np.array(points, float) - about
    return d @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) + about


def between(a, b, rays=360):
    """The outline half way between two much alike: along each ray from their middle, the mean of the two"""
    a, b = np.array(a, float), np.array(b, float)
    mid = (a.mean(0) + b.mean(0)) / 2
    q = np.linspace(-np.pi, np.pi, rays, endpoint=False)
    radius = []
    for p in (a, b):
        d = p - mid
        w = np.arctan2(d[:, 1], d[:, 0])
        o = np.argsort(w)
        radius.append(np.interp(q, w[o], np.hypot(*d.T)[o], period=2 * np.pi))
    r = (radius[0] + radius[1]) / 2
    p = mid + np.stack([r * np.cos(q), r * np.sin(q)], 1)
    step = np.linalg.norm(np.diff(np.vstack([p, p[:1]]), axis=0), axis=1)      # about a point a pixel again
    s = np.concatenate([[0], np.cumsum(step)])
    t = np.linspace(0, s[-1], max(24, int(s[-1])), endpoint=False)
    p = np.vstack([p, p[:1]])
    return np.stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], 1)


def clearing(c, x, y):
    """'clear': the height something must be at x, y to pass over what stands there (a bumper): 'z' within 'r'
    of 'at', falling away smoothly over the 'fall' pixels past it"""
    d = np.hypot(x - c['at'][0], y - c['at'][1])
    k = min(max((d - c['r']) / c['fall'], 0), 1)
    return c['z'] * (1 - k * k * (3 - 2 * k))


def lead_in(spec):
    """A ramp with a 'lead' has a raised floor before the game calls a ball on it: its path is begun at
    'from', and rises to 'rise' over the first 'over' pixels (never under the path's own height). --3d takes a
    ball in the box 'balls' up that floor too. A deck with 'ramp' is that ramp's floor."""
    for r in spec['ramps']:
        if 'lead' not in r:
            continue
        old = r['path']
        pts = [dict(at=list(p), z=0, hw=old[0]['hw']) for p in r['lead']['from']] + old
        done, out = 0.0, []
        for i, q in enumerate(pts):
            a = pts[max(i - 1, 0)]['at']
            for k in (np.linspace(0, 1, 9)[1:] if i else [1]):          # finely: the rise bends between its points
                at = [a[0] + (q['at'][0] - a[0]) * k, a[1] + (q['at'][1] - a[1]) * k]
                z = pts[max(i - 1, 0)]['z'] * (1 - k) + q['z'] * k
                d = done + np.hypot(at[0] - a[0], at[1] - a[1])
                out.append(dict(at=at, z=max(z, r['lead']['rise'] * min(1, d / r['lead']['over'])), hw=q['hw']))
            done += np.hypot(q['at'][0] - a[0], q['at'][1] - a[1])
        r['path'] = out
    for r in spec['ramps']:                                             # 'top': no higher than that
        for q in r['path'] if 'top' in r else []:
            if 'z' in q:
                q['z'] = min(q['z'], r['top'])
                if 'clear' in r:                                        # but over what is taller than that
                    q['z'] = max(q['z'], clearing(r['clear'], *q['at']))
    for w in spec['wires']:
        if 'top' in w:
            z = np.array([max(min(z, w['top']), clearing(w['clear'], x, y) if 'clear' in w else 0)
                          for x, y, z in w['points']])
            n = min(8, (len(z) - 1) // 2)                               # no corner where one gives way to the other
            z = np.convolve(np.pad(z, n, 'edge'), np.ones(2 * n + 1) / (2 * n + 1), 'valid')
            w['points'] = [[x, y, v] for (x, y, _), v in zip(w['points'], z)]
    for d in spec.get('decks', []):
        if 'ramp' in d:
            d['path'] = next(r for r in spec['ramps'] if r['name'] == d['ramp'])['path']


def centre(path, step=1.5):
    """A ramp's centre line. -> points (x, y, z, half width), and how far along each is (0 to 1)"""
    pts, prev = [], None
    for k in path:
        if 'arc' in k:
            cx, cy, r, a0, a1 = k['arc']
            q = np.radians(np.linspace(a0, a1, max(3, int(abs(np.radians(a1 - a0)) * r / step))))
            new = np.stack([cx + r * np.cos(q), cy + r * np.sin(q)], 1)
        elif prev is None:
            new = np.array([k['at']], float)
        else:
            a, b = np.array(prev[:2]), np.array(k['at'], float)
            new = a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / step)) + 1)[1:, None]
        z0, h0 = (prev[2], prev[3]) if prev is not None else (k['z'], k['hw'])
        t = np.linspace(0, 1, len(new) + 1)[1:] if prev is not None else np.ones(1)
        pts += [(x, y, z0 + (k['z'] - z0) * s, h0 + (k['hw'] - h0) * s) for (x, y), s in zip(new, t)]
        prev = pts[-1]
    p = np.array(pts)
    for _ in range(5):                                  # a wire bends, it has no corners
        p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))])
    return p, s / s[-1]


def along_path(where, p):
    """The height at each pixel of the mask `where`: a path's (centre) where it is nearest"""
    out = np.zeros(where.shape, np.float32)
    ys, xs = np.nonzero(where)
    d = (xs[:, None] + 0.5 - p[None, :, 0]) ** 2 + (ys[:, None] + 0.5 - p[None, :, 1]) ** 2
    out[ys, xs] = p[d.argmin(1), 2]
    return out


def vault(mesh, top_mesh, outline, axis, edge, rise):
    """A cover over a way, round across: the convex `outline`, `edge` thick at its two sides along `axis`
    (two page points) and `rise` more along its middle. Its top into `top_mesh`, its sides and ends into `mesh`"""
    a, b = np.array(axis, float)
    u = (b - a) / np.linalg.norm(b - a)
    w = np.array([-u[1], u[0]])
    p = rounded(outline, True, 2)
    q = np.stack([(p - a) @ u, (p - a) @ w], 1)        # along it and across
    lo, hi = q[:, 1].min(), q[:, 1].max()
    mid, half = (lo + hi) / 2, (hi - lo) / 2
    cuts = np.unique(np.concatenate([mid - half * np.cos(np.linspace(0, np.pi, 25)), q[:, 1]])).clip(lo + 1e-4, hi - 1e-4)
    ends = []                                           # where each cut across enters and leaves the outline
    for c in cuts:
        at = [m[0] + (n[0] - m[0]) * (c - m[1]) / (n[1] - m[1]) for m, n in zip(q, np.roll(q, -1, 0))
              if (m[1] - c) * (n[1] - c) <= 0 and m[1] != n[1]]
        ends.append((min(at), max(at)))
    lean = (cuts - mid) / (half * 1.04)
    z = edge + rise * np.sqrt(1 - lean ** 2)
    slope = -rise * lean / (half * 1.04) / np.sqrt(1 - lean ** 2)
    page = lambda s, c: a + u * s + w * c
    top_mesh.add([(*page(s, c), zc) for c, zc, e in zip(cuts, z, ends) for s in e],
                 [(*(-k * w), 1) for k in slope for _ in (0, 1)],
                 [t for i in range(len(cuts) - 1) for t in ((2 * i, 2 * i + 1, 2 * i + 3), (2 * i, 2 * i + 3, 2 * i + 2))])
    def wall(m, n, zm, zn, out):
        mesh.add([(*m, 0), (*n, 0), (*n, zn), (*m, zm)], [(*out, 0)] * 4, [(0, 1, 2), (0, 2, 3)])
    for i in range(len(cuts) - 1):
        for k, way in ((0, -1), (1, 1)):
            s, t, dc = ends[i][k], ends[i + 1][k], cuts[i + 1] - cuts[i]
            out = way * (u * dc - w * (t - s))
            wall(page(s, cuts[i]), page(t, cuts[i + 1]), z[i], z[i + 1], out / max(np.linalg.norm(out), 1e-9))
    for i, way in ((0, -1), (-1, 1)):
        wall(page(ends[i][0], cuts[i]), page(ends[i][1], cuts[i]), z[i], z[i], way * w)


def height_along(path, at):
    """The height of a path (x, y, z a row) where it passes nearest each of the points `at`, between its points"""
    a, step = path[:-1, :3], np.diff(path[:, :3], axis=0)
    L = np.maximum((step[:, :2] ** 2).sum(1), 1e-12)
    out = np.empty(len(at))
    for s in range(0, len(at), 4000):
        off = at[s:s + 4000, None] - a[None, :, :2]
        k = ((off * step[None, :, :2]).sum(2) / L).clip(0, 1)
        j = np.linalg.norm(off - k[..., None] * step[None, :, :2], axis=2).argmin(1)
        out[s:s + 4000] = a[j, 2] + k[np.arange(len(j)), j] * step[j, 2]
    return out


def bent(points, step=1.5):
    """A wire bent through its points (a centripetal Catmull-Rom spline), none closer than a pixel but its ends:
    no corners at them, and no knots"""
    p = np.array(points, float)
    keep = [0]
    for i in range(1, len(p)):
        if np.linalg.norm(p[i] - p[keep[-1]]) >= 0.8 or i == len(p) - 1:
            keep.append(i)
    p = p[keep]
    if len(p) < 3:
        return p
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = [p[1]]
    for p0, p1, p2, p3 in zip(p, p[1:], p[2:], p[3:]):
        t1 = max(np.linalg.norm(p1 - p0), 1e-6) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-6) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-6) ** 0.5
        t = np.linspace(t1, t2, max(1, int(np.ceil(np.linalg.norm(p2 - p1) / step))) + 1)[1:, None]
        a1 = (t1 - t) / t1 * p0 + t / t1 * p1
        a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
        a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
        b1 = (t2 - t) / t2 * a1 + t / t2 * a2
        b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
        out.extend((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    return np.array(out)


def rounded_rail(points, passes=12):
    """An offset rail without the folds of a tight bend: smoothed, its ends where they were"""
    p = np.array(points, float)
    for _ in range(passes if len(p) > 4 else 0):
        p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
    return p


def deck(tops, side, mask, p, thick=1.5, outline=None, arch=None):
    """A raised floor the shape of mask, as high as the path along it (ramp); or a bar of the convex
    `outline`, its edges smooth ones"""
    t, s = Mesh(RAMPS), Mesh(NONE)
    if arch:
        vault(s, t, outline, arch['axis'], thick, arch['rise'])
    elif outline:
        prism(s, outline, thick, 0.8, t)
    else:
        raise_(t, s, mask, thick, 0.6)
    for to, m in ((tops, t), (side, s)):
        for v, n, f, uv, at in zip(m.v, m.n, m.f, m.t, np.cumsum([0] + [len(q) for q in m.v])):
            to.add(np.c_[v[:, :2], v[:, 2] + height_along(p, v[:, :2])], n, f - at, uv)


def heap(tops, side, mask, lum, q):
    """'heaps': a solid pile the shape of mask, from the floor up to 'slope' (two [y, z]: its height goes from
    one to the other down the page), its drawn stones standing 'relief' higher where the page (lum) is lighter"""
    (y0, z0), (y1, z1) = q['slope']
    g = blurred(lum, .8)
    lo, hi = np.percentile(g[mask], (5, 95))
    bumps = q['relief'] * ((g - lo) / max(hi - lo, 1e-6)).clip(0, 1) * mask
    if q.get('even'):                                   # none at the very edge, where they come and go with its steps
        bumps *= (blurred(mask.astype(float), 1.5) * 2 - 1).clip(0, 1)

    def high(x, y):
        u, w = (x - .5).clip(0, lum.shape[1] - 1.001), (y - .5).clip(0, lum.shape[0] - 1.001)
        i, j = u.astype(int), w.astype(int)
        a, b = u - i, w - j
        up = (bumps[j, i] * (1 - a) + bumps[j, i + 1] * a) * (1 - b) + (bumps[j + 1, i] * (1 - a) + bumps[j + 1, i + 1] * a) * b
        return z0 + (z1 - z0) * ((y - y0) / (y1 - y0)).clip(0, 1) + up

    t, s = Mesh(RAMPS), Mesh(NONE)
    raise_(t, s, mask, 1.0, .6, smooth=1.0, even=q.get('even', False))   # 1 high, then stretched to the pile's height
    for to, m in ((tops, t), (side, s)):
        for v, n, f, uv, at in zip(m.v, m.n, m.f, m.t, np.cumsum([0] + [len(c) for c in m.v])):
            x, y, part = v[:, 0].astype(float), v[:, 1].astype(float), v[:, 2].astype(float)
            h = high(x, y)
            if to is tops:
                gx, gy = high(x + .5, y) - high(x - .5, y), high(x, y + .5) - high(x, y - .5)
                lean = h / np.maximum(n[:, 2], .2)
                if q.get('even'):                               # its edge as round as it is: stretched, a step here
                    lean = 1 / np.maximum(n[:, 2], .2)          # and one there would be lit as teeth
                n = np.stack([n[:, 0] * lean - gx * part, n[:, 1] * lean - gy * part, np.ones(len(x))], 1)
            to.add(np.c_[x, y, part * h], n, f - at, uv)


def stump(top, side, lum, q):
    """'stumps': a hollow stump round a hole at 'at' of radius 'r': a whole rim 'lip' wide, 'height' [at its
    back, at its front] high, and its outer face falling from the rim to the floor along 'outline' (a shape that
    'at' sees every point of). The inside into `side`, the rest into `top` with the drawing from above, standing
    'relief' higher where the page (lum) is lighter"""
    at, r = np.array(q['at'], float), q['r']
    p = rounded(q['outline'], True, 3)
    e = np.roll(p, -1, 0) - p
    n = 128
    w = np.linspace(0, 2 * np.pi, n, endpoint=False)
    d = np.stack([np.cos(w), np.sin(w)], 1)
    rel = p - at
    far = np.zeros(n)                                   # how far the outline is, each way
    for i, (x, y) in enumerate(d):
        den = x * e[:, 1] - y * e[:, 0]
        ok = np.abs(den) > 1e-9
        s = (rel[ok, 0] * e[ok, 1] - rel[ok, 1] * e[ok, 0]) / den[ok]
        u = (rel[ok, 0] * y - rel[ok, 1] * x) / den[ok]
        far[i] = s[(u >= -1e-6) & (u <= 1 + 1e-6) & (s > 0)].max()
    back, front = q['height']
    high = back + (front - back) * (d[:, 1] + 1) / 2
    lip = np.minimum(q['lip'], far - r).clip(0.8)
    far = np.maximum(far, r + lip)
    rows = [(np.full(n, r), np.zeros(n)), (np.full(n, r), high - .8), (r + .3 * lip, high - .15), (r + .6 * lip, high)]
    T = np.linspace(0, 1, 12)
    rows += [(r + lip + (far - r - lip) * t, (high - .7) * (1 - t ** 2.2)) for t in T]
    v = np.stack([np.column_stack([at + d * a[:, None], z]) for a, z in rows])
    g = blurred(lum, .8)
    lo, hi = np.percentile(g[polygon(lum.shape, q['outline'])], (5, 95))
    x, y = v[4:, :, 0].clip(0, lum.shape[1] - 1).astype(int), v[4:, :, 1].clip(0, lum.shape[0] - 1).astype(int)
    v[4:, :, 2] += q.get('relief', 0) * ((g[y, x] - lo) / max(hi - lo, 1e-6)).clip(0, 1) * np.sin(np.pi * T)[:, None]
    # the normals: across the two ways along it, turned as the profile's
    dr = np.gradient(np.stack([a for a, _ in rows]), axis=0)
    dz = np.gradient(np.stack([z for _, z in rows]), axis=0)
    ref = np.stack([-dz * d[:, 0], -dz * d[:, 1], dr], 2)
    nn = np.cross(np.roll(v, -1, 1) - np.roll(v, 1, 1), np.gradient(v, axis=0))
    nn *= np.where((nn * ref).sum(2, keepdims=True) < 0, -1, 1)
    size = np.linalg.norm(nn, axis=2, keepdims=True)
    nn = np.where(size > 1e-6, nn / np.maximum(size, 1e-6), ref / np.maximum(np.linalg.norm(ref, axis=2, keepdims=True), 1e-6))
    for mesh, first, last in ((side, 0, 1), (top, 1, len(rows) - 1)):
        f = [t for i in range(last - first) for j in range(n)
             for a, b in (((i * n + j), (i * n + (j + 1) % n)),) for t in ((a, b, b + n), (a, b + n, a + n))]
        mesh.add(v[first:last + 1].reshape(-1, 3), nn[first:last + 1].reshape(-1, 3), f)


def ramp(r, tops, rail, middle, wall):
    p, s = centre(r['path'])
    t = np.gradient(p[:, :2], axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    n = np.stack([t[:, 1], -t[:, 0]], 1)
    a, b = r['surface']
    on = (s >= a) & (s <= b + 0.004)
    q, m = p[on], n[on]
    if on.sum() > 1:                                    # its floor
        across = np.linspace(-1, 1, 7)
        v = np.stack([np.concatenate([q[:, :2] + m * q[:, 3:] * c, q[:, 2:3] + 0.4 + 2.5 * abs(c) ** 6], 1) for c in across], 1).reshape(-1, 3)
        slope = np.gradient(q[:, 2]) / np.maximum(np.linalg.norm(np.gradient(q[:, :2], axis=0), axis=1), 1e-6)
        nn = np.repeat(np.concatenate([-t[on] * slope[:, None], np.ones((on.sum(), 1))], 1), 7, 0)
        f = []
        for i in range(on.sum() - 1):
            for k in range(6):
                o = i * 7 + k
                f += [(o, o + 1, o + 8), (o, o + 8, o + 7)]
        tops.add(v, nn, f)
        if r.get('walls'):                              # a side each way, from the floor's edge to a wire on top
            rise = np.clip((s[on] - a) / 0.03, 0, 1)    # out of nothing at the mouth
            for k in (-1, 1):
                top = q[:, 2] + 2.9 + 4.1 * rise
                # 'flush': no face below the floor's edge at the mouth, where two would stick out as spikes
                foot = q[:, 2] + 0.4 + (2.5 * (1 - rise) if r.get('flush') else 0)
                for off in (0.0, 1.2):                  # its two faces: the inner and the outer
                    at = q[:, :2] + m * (q[:, 3:] - 0.6 + off) * k
                    out = m * k * (1 if off else -1)
                    wv = np.stack([np.column_stack([at, foot]), np.column_stack([at, top])], 1).reshape(-1, 3)
                    wn = np.repeat(np.column_stack([out, np.zeros(len(out))]), 2, 0)
                    wall.add(wv, wn, [t_ for i in range(len(q) - 1) for t_ in ((2 * i, 2 * i + 1, 2 * i + 3), (2 * i, 2 * i + 3, 2 * i + 2))])
                tube(rail, rounded_rail(np.column_stack([q[:, :2] + m * q[:, 3:] * k, top])), 1.1)
    if not isinstance(r['rails'][0], list):
        a, b = r['rails']
    else:                                               # its two sides', each on its own, and the wire down its middle
        for k, (a, b) in zip((-1, 1), r['rails']):
            on = (s >= a) & (s <= b)
            if on.sum() > 1:
                tube(rail, rounded_rail(np.concatenate([p[on, :2] + n[on] * p[on, 3:] * k, p[on, 2:3] + 7], 1)), 1.1)
        on = (s >= r['middle'][0]) & (s <= r['middle'][1])
        if on.sum() > 1:
            tube(middle, p[on, :3] - [0, 0, 1.0], 0.9)
        return p, s
    on = (s >= a) & (s <= b)
    q, m = p[on], n[on]
    sides = [rounded_rail(np.concatenate([q[:, :2] + m * q[:, 3:] * k, q[:, 2:3] + 7], 1)) for k in (-1, 1)]
    if r.get('cup'):                                    # one wire: down one side, round the end, up the other
        e, w = q[-1], t[on][-1]
        c = [np.append(e[:2] + (m[-1] * np.cos(g) * -1 + w * np.sin(g)) * e[3], e[2] + 7) for g in np.linspace(0, np.pi, 15)[1:-1]]
        tube(rail, np.concatenate([sides[0], c, sides[1][::-1]]), 1.1)
    else:
        for w in sides:
            tube(rail, w, 1.1)
    low = q[:len(q) - (8 if r.get('cup') else 0)]
    tube(rail, low[:, :3] - [0, 0, 1.0], 0.9)
    for at in r['ties']:                                # what holds the three together
        i = np.abs(s - at).argmin()
        arc = [np.append(p[i, :2] + n[i] * p[i, 3] * np.cos(g), p[i, 2] + 7 - 8.6 * np.sin(g)) for g in np.linspace(0, np.pi, 13)]
        tube(rail, arc, 0.9)
    return p, s


def box(mesh, x0, y0, x1, y1, z0, z1):
    for axis, at, sign in ((0, x0, -1), (0, x1, 1), (1, y0, -1), (1, y1, 1), (2, z1, 1)):
        lo, hi = [x0, y0, z0], [x1, y1, z1]
        a, b = [k for k in range(3) if k != axis]
        v = []
        for p, q in ((0, 0), (1, 0), (1, 1), (0, 1)):
            c = [0.0, 0.0, 0.0]
            c[axis] = at
            c[a], c[b] = (lo, hi)[p][a], (lo, hi)[q][b]
            v.append(c)
        n = [0, 0, 0]
        n[axis] = sign
        mesh.add(v, [n] * 4, [(0, 1, 2), (0, 2, 3)])


def bat(top, side, a, b, ra, rb, z0, z1, bevel, n=20):
    """A flipper's shape: round a with radius ra to round b with rb, from z0 up to z1, its upper edge rounded"""
    a, b = np.array(a, float), np.array(b, float)
    w = np.arctan2(b[1] - a[1], b[0] - a[0])
    lean = np.arccos(np.clip((ra - rb) / np.linalg.norm(b - a), -1, 1))
    ring = [(b, rb, q) for q in np.linspace(w - lean, w + lean, n)] + [(a, ra, q) for q in np.linspace(w + lean, w + 2 * np.pi - lean, n)]
    N = len(ring)
    at = lambda inset, z: [np.append(c + (r - inset) * np.array([np.cos(q), np.sin(q)]), z) for c, r, q in ring]
    out = [(np.cos(q), np.sin(q)) for _, _, q in ring]
    side.add(at(0, z0) + at(0, z1 - bevel), [(x, y, 0) for x, y in out] * 2,
             [t for k in range(N) for t in ((k, (k + 1) % N, N + (k + 1) % N), (k, N + (k + 1) % N, N + k))])
    v, nn, f = [], [], []
    turns = np.linspace(0, np.pi / 2, 5)
    for q in turns:
        v += at(bevel * (1 - np.cos(q)), z1 - bevel + bevel * np.sin(q)); nn += [(x * np.cos(q), y * np.cos(q), np.sin(q) + 1e-3) for x, y in out]
    for i in range(len(turns) - 1):
        for k in range(N):
            p, q = i * N + k, i * N + (k + 1) % N
            f += [(p, q, q + N), (p, q + N, p + N)]
    last = (len(turns) - 1) * N
    f += [(last, last + k, last + k + 1) for k in range(1, N - 1)]
    top.add(v, nn, f)


def facets(mesh, b, squash):
    """A bumper's 'profile' as cut rock: every other ring turned half a step, so that the faces between are
    triangles; each face from 'from' out is flat in the light"""
    F, r = b['facets'], b['r']
    n = F['n']
    p = np.array([q[:2] for q in b['profile']], float)
    take = np.array([q[2] / q[0] if len(q) > 2 else 1.0 for q in b['profile']])
    w = np.arange(n) * 2 * np.pi / n + (np.arange(len(p)) % 2)[:, None] * np.pi / n
    rock = (p[:, 0] >= F['from'])[:, None] & (p[:, 1] > .5)[:, None]
    jit = lumps(np.stack([np.cos(w) * 17.3, np.sin(w) * 17.3, np.repeat(p[:, :1] * 23.0, n, 1)], 2).reshape(-1, 3), 1.7).reshape(len(p), n)
    R = r * p[:, :1] + F.get('rough', 0) * jit * rock
    v = np.stack([b['at'][0] + R * np.cos(w), b['at'][1] + R * np.sin(w) * squash, np.repeat(p[:, 1:2], n, 1)], 2)
    d = np.gradient(p * [r, 1], axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    nn = np.stack([-d[:, 1:] * np.cos(w), -d[:, 1:] * np.sin(w) / squash, np.repeat(d[:, :1], n, 1)], 2)
    for i in range(len(p) - 1):
        for k in range(n):
            # the corners of the two triangles between these rings at this step
            s = (i % 2)                                 # which way round the turned ring leads
            tri = (((i, k), (i + 1, k), (i, (k + 1) % n)), ((i, (k + 1) % n), (i + 1, k), (i + 1, (k + 1) % n))) if not s else \
                  (((i, k), (i + 1, (k + 1) % n), (i, (k + 1) % n)), ((i, k), (i + 1, k), (i + 1, (k + 1) % n)))
            for t in tri:
                at = np.array([v[c] for c in t])
                smooth_ = [nn[c] for c in t]
                if p[i, 0] >= F['from']:
                    face = np.cross(at[1] - at[0], at[2] - at[0])
                    if np.linalg.norm(face) < 1e-6:
                        continue
                    face /= np.linalg.norm(face)
                    face *= np.sign(face @ np.sum(smooth_, 0)) or 1
                    smooth_ = [face] * 3
                uv = [np.array(b['at']) + (v[c][:2] - b['at']) * take[c[0]] for c in t]
                mesh.add(at, smooth_, [(0, 1, 2)], uv)


def slab(mesh, a, b, t, z1):
    """A drop target: from a to b, t thick, up to z1"""
    a, b = np.array(a, float), np.array(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    o = np.array([d[1], -d[0]]) * t / 2
    q = [a - o, b - o, b + o, a + o]
    for i in range(4):
        u, w = q[i], q[(i + 1) % 4]
        n = np.array([w[1] - u[1], u[0] - w[0]])
        n = n if n @ (u + w - a - b) > 0 else -n
        mesh.add([[*u, 0], [*w, 0], [*w, z1], [*u, z1]], [[*n, 0]] * 4, [(0, 1, 2), (0, 2, 3)])
    mesh.add([[*u, z1] for u in q], [[0, 0, 1]] * 4, [(0, 1, 2), (0, 2, 3)])


def flap(face, side, outline, foot, height, thick):
    """A drop target as its own drawing: a thin leaning plate of the convex `outline` (page points). It stands on
    `foot`, the drawing's lower edge, and is `height` high at its top, so from straight above it is the drawing:
    its face into `face` (textured), its back and rim into `side`"""
    p = np.array(outline, float)
    a, b = np.array(foot, float)
    up = np.array([b[1] - a[1], a[0] - b[0]]) / np.linalg.norm(b - a)
    up = -up if up[1] > 0 else up                       # up the page
    s = ((p - a) @ up).clip(0)
    front = np.c_[p, height * s / s.max()]
    back = front - [0, thick, 0]
    lean = np.append(-up * height / s.max(), 1)
    n, fan = len(p), [(0, k, k + 1) for k in range(1, len(p) - 1)]
    face.add(front, [lean] * n, fan)
    side.add(back, [-lean] * n, fan)
    for i in range(n):
        j = (i + 1) % n
        q = [front[i], front[j], back[j], back[i]]
        out = np.cross(q[1] - q[0], q[3] - q[0])
        out = out if out @ (q[0] + q[1] - 2 * front.mean(0)) > 0 else -out
        side.add(q, [out] * 4, [(0, 1, 2), (0, 2, 3)])


def meshes(page, spec, m):
    BRASS, STEEL, WHITE, BLACK, PLASTIC = (MAT[k] for k in ('rails', 'steel', 'white', 'black', 'colour'))
    P, h = spec['plastic'], page.shape[0]
    plastic, side = Mesh(TOPS, rough=.32, coat=.5), Mesh(NONE, PLASTIC, rough=.38, coat=.3)
    rail, well = Mesh(NONE, BRASS, rough=.24, metal=1), Mesh(NONE, BLACK, rough=.9)
    bumper, ramp_, post = Mesh(TOPS, rough=.35, metal=.5), Mesh(RAMPS, rough=.3, coat=.4), Mesh(NONE, STEEL, rough=.3, metal=.8)
    M = dict(plastic=plastic, side=side, rail=rail, well=well, bumper=bumper, ramp=ramp_, post=post)
    later = np.zeros(page.shape, bool)                  # where a part comes later: made apart, out of the same
    for c, there, _ in m.get('comes', []):              # outline and height, so that no seam shows
        later |= grow(there, 5)
    apart = np.zeros(page.shape, bool)                  # 'apart': the walls in an area with a height (lower, so that what
    for q in P.get('apart', []):                        # is drawn behind shows from the player's side), bevel or
        apart |= polygon(page.shape, q['area'])         # smoothing of their own (a thin wall is lost to a wide one)
        its = M.setdefault('side' + q['side'], Mesh(NONE, int(q['side'], 16), rough=.38, coat=.3)) if 'side' in q else side   # 'side': their sides' own entry
        raise_(plastic, its, m['plastic'], q.get('height', P['height']), q.get('bevel', P['bevel']),
               smooth=q.get('smooth', P.get('smooth', 1.2)), even=P.get('even', False), only=polygon(page.shape, q['area']))
    raise_(plastic, side, m['plastic'], P['height'], P['bevel'], smooth=P.get('smooth', 1.2), even=P.get('even', False),
           only=~(later | apart) if m.get('comes') or 'apart' in P else None)
    for c, there, before in m.get('comes', []):         # what stands there until the part comes, and once it has
        for when, q in ((1, before), (0, m['plastic'])):
            top = M[f'until{c["lamp"]}{when}'] = Mesh(RAMPS, rough=.32, coat=.5, lamp=c['lamp'], when=when)
            edge = M[f'untilside{c["lamp"]}{when}'] = Mesh(NONE, PLASTIC, rough=.38, coat=.3, lamp=c['lamp'], when=when)
            raise_(top, edge, q, P['height'], P['bevel'], smooth=P.get('smooth', 1.2), even=P.get('even', False),
                   only=grow(there, 5))
    for x, y, r in spec['holes']:                      # down into the dark
        w = np.linspace(0, 2 * np.pi, 33)
        ring = np.stack([x + (r + 1) * np.cos(w), y + (r + 1) * np.sin(w)], 1)
        v = np.concatenate([np.c_[ring, np.zeros(33)], np.c_[ring, np.full(33, -22.0)], [[x, y, -22.0]]])
        nn = np.concatenate([np.c_[-np.cos(w), -np.sin(w), np.zeros(33)]] * 2 + [[[0, 0, 1.0]]])
        well.add(v, nn, [t for k in range(32) for t in ((k, k + 1, k + 34), (k, k + 34, k + 33), (66, 33 + k, 34 + k))])
    for i, s in enumerate(spec['slings']):              # at rest a straight rubber; as it kicks, pushed out
        if 'plate' in s:                                # a block of its own shape, two screws, the rubber round it
            side = 1 if s['out'] > 0 else -1
            plate = M[f'sling{i}'] = Mesh(NONE, int(s['side'], 16) if 'side' in s else PLASTIC, rough=.32, coat=.5)     # 'side': its own entry
            prism(plate, s['plate'], P['height'], s.get('bevel', P['bevel']), M['plastic'] if s.get('textured') else None)   # 'bevel': its own, narrower
            screws = M[f'screw{i}'] = Mesh(NONE, STEEL, rough=.3, metal=.9)
            for at in s['screws']:
                lathe(screws, at, [(0, P['height'] + 1.3), (1.4, P['height'] + 1), (2.4, P['height'] + .4), (2.7, P['height'])], 20)
            for when in (0, 1):
                r = M[f'rubber{i}{when}'] = Mesh(NONE, WHITE, rough=.6, lamp=s['lamp'], when=when)
                way = band_way(s['plate'], s['band'], 2.4,          # 'kick': 1, pushed out in the first picture
                               abs(s['out']) if when == s.get('kick', 0) else 0)
                rubber_band(r, way, side, s['height'] - 3.5, s['height'] + 3, 2.4)
            continue
        q = np.array(s['rubber'], float)                # its two ends, and any bends between
        a, b = q[0], q[-1]
        out = np.array([b[1] - a[1], a[0] - b[0]]) / np.linalg.norm(b - a) * s['out']
        far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
        k = np.union1d(np.linspace(0, 1, 13), far / far[-1])
        way = np.stack([np.interp(k * far[-1], far, q[:, j]) for j in (0, 1)], 1)
        for when in (0, 1):
            r = M[f'rubber{i}{when}'] = Mesh(NONE, WHITE, rough=.6, lamp=s['lamp'], when=when)
            tube(r, [np.append(at + (0 if when else out * np.sin(np.pi * t)), s['height']) for at, t in zip(way, k)], 2.0, 14)
            for p in (a, b):
                lathe(r, p, [(0, s['height'] + 2), (2.4, s['height'] + 2), (2.6, 0)], 16)
    for b in spec['bars']:
        tube(rail, [np.append(np.array(b['from'], float) * (1 - k) + np.array(b['to'], float) * k, b['z']) for k in np.linspace(0, 1, 6)], b['r'], 14)
    for i, b in enumerate(spec['bumpers']):
        r, z = b['r'], b['height']
        body = [(r * .56, z - 3), (r * .8, z - 5), (r * .95, z - 8), (r, z - 10.5), (r * .97, z - 12), (r * .7, z - 12.5), (r * .66, 3),
                (r * .95, 1.5), (r, 0)]
        if 'profile' in b:                              # its own shape, [[radius / r, z]] from the middle out and down:
            squash = b.get('ry', r) / r                 # as oval as it is drawn, the drawing on it from above; a third
            own = Mesh(TOPS)                            # number: that ring takes its art from so far out (a side would
            lathe(own, b['at'], [(r * q[0], q[1]) for q in b['profile']], 56)        # pull the rim's into teeth).
            v, nn = own.v[0].copy(), own.n[0].copy()    # (give 'flat' with it, so that its drawing is left whole)
            v[:, 1] = b['at'][1] + (v[:, 1] - b['at'][1]) * squash
            nn[:, 1] /= squash
            take = np.repeat([q[2] / q[0] if len(q) > 2 else 1.0 for q in b['profile']], 56)
            uv = b['at'] + (v[:, :2] - b['at']) * take[:, None]
            if 'facets' in b:                           # cut rock: from radius 'from' (of r) out, flat faces, 'n' round,
                facets(M.setdefault('rock', Mesh(TOPS, rough=.5, coat=.25)), b, squash)    # their corners knocked 'rough'
                continue
            M.setdefault('shaped', Mesh(TOPS, rough=.45, coat=.35)).add(v, nn, own.f[0], uv)
            continue
        if b.get('drawn'):                              # the page's drawing over all of it
            lathe(bumper, b['at'], [(0, z), (r * .45, z), (r * .52, z - .8)] + body)
            continue
        if b.get('dome'):                               # a low dome with its whole drawing, so much higher in the middle
            turn = np.linspace(0, 1.25, 9)
            cap = M.setdefault('domecaps', Mesh(TOPS, rough=.34, coat=.5))
            edge = z - b['dome']
            lathe(cap, b['at'], [(r * np.sin(q) / np.sin(turn[-1]), z - b['dome'] * (1 - np.cos(q)) / (1 - np.cos(turn[-1]))) for q in turn])
            body_ = M.setdefault('bodies', Mesh(NONE, MAT['skirt'], rough=.35, metal=.4, coat=.4))
            lathe(body_, b['at'], [(r, edge), (r * .96, edge - 2), (r * .66, edge - 3.5), (r * .62, 3), (r * .88, 1.8), (r * .92, 0)])
            continue
        if b.get('flat'):                               # a wide flat cap with its drawing, the body one colour
            cap = bumper
            body_ = M.setdefault('bodies', Mesh(NONE, MAT['skirt'], rough=.35, metal=.4, coat=.4))
            for c, _, _ in m.get('comes', []):          # one not there yet has its own, shown once its lamp is drawn
                if c['bumper'] == i:
                    cap = M[f'comecap{i}'] = Mesh(TOPS, rough=.35, metal=.5, lamp=c['lamp'], when=0)
                    body_ = M[f'comebody{i}'] = Mesh(NONE, MAT['skirt'], rough=.35, metal=.4, coat=.4, lamp=c['lamp'], when=0)
            lathe(cap, b['at'], [(0, z), (r * .93, z), (r, z - 1.5)], squash=b.get('ry', r) / r)
            lathe(body_, b['at'], [(r, z - 1.5), (r, 0)] if b.get('drum') else      # 'drum': straight down
                  [(r, z - 1.5), (r * .97, z - 5), (r * .62, z - 7.5), (r * .58, 3), (r * .86, 1.8), (r * .9, 0)])
            continue
        # the drawing on the flat of the cap only: down a side it is pulled into teeth. Its metal is beaten,
        # as the art has it
        profile = [(0, z), (r * .41, z), (r * .48, z - .2), (r * .53, z - 1.2)] + body
        # round the cap: one body while the bumper is at rest, another, alight, while the game draws it hit (the
        # lamp then 0: its brighter picture)
        lit = 'lit' in b
        for when in ((0, 1) if lit else (0,)):
            cap = M[f'cap{i}{when}'] = Mesh(NONE, MAT['skirt'], rough=.35, metal=.5, lamp=b['lit'][0] if lit else 255, when=when)
            cap.shine = b['lit'][1] if lit and when == 0 else 0
            rough_lathe([(bumper if when == 0 else Mesh(TOPS), 0), (cap, 1)], b['at'], profile, b.get('rough', 0.55), 3.6)
    for b in spec['posts']:
        lathe(post, b['at'], [(0, b['height']), (b['r'] * .8, b['height']), (b['r'], b['height'] - 1), (b['r'], 0)], 20)
        if 'knob' in b:                                 # a ball of that radius on its top, as a wire's end has
            lathe(post, b['at'], [(b['knob'] * np.sin(q), b['height'] + b['knob'] * np.cos(q)) for q in np.linspace(0, np.pi, 13)], 20)
    for d in spec['domes']:
        lathe(plastic, d['at'], [(d['r'] * np.sin(q), d['z'] - 1 + d.get('rise', d['r']) * np.cos(q)) for q in np.linspace(0, np.pi / 2, 9)], 24)
    for i, t in enumerate(spec['targets']):             # up in the first picture, gone in the second
        k = M[f'target{i}'] = Mesh(NONE, int(t['colour'], 16) if 'colour' in t else WHITE, rough=.35, coat=.4,
                                   lamp=t['lamp'], when=t.get('when', 1))      # 'when': 0, up in the second
        if 'outline' in t:                              # its drawing, on a thin leaning plate
            face = M[f'targetface{i}'] = Mesh(RAMPS, rough=.4, coat=.3, lamp=t['lamp'], when=t.get('when', 1))
            flap(face, k, t['outline'], t['foot'], t['height'], t['thick'])
        elif 'line' in t:
            slab(k, *t['line'], t['thick'], t['height'])
        else:
            box(k, *t['at'], 0, t['height'])
    for i, fl in enumerate(spec['flippers']):
        z = fl['height']
        body = M[f'flipper{i}'] = Mesh(NONE, MAT['flipper'], rough=.35, coat=.4, part=PART_FLIP + i)
        band = M[f'band{i}'] = Mesh(NONE, MAT['band'], rough=.65, part=PART_FLIP + i)
        if 'drawn' in fl:
            # the game's own outline: one shape for the whole swing, half way between how it is drawn down and up
            drawn_flipper(body, band, between(turned(fl['drawn']['rest'], fl['pivot'], -fl['rest']),
                                              turned(fl['drawn']['held'], fl['pivot'], -fl['rest'] - fl['sweep'])), z)
            continue
        bat(band, band, fl['pivot'], fl['tip'], *fl['r'], 3, z - 3, 1.2)
        bat(body, body, fl['pivot'], fl['tip'], fl['r'][0] - 1.4, fl['r'][1] - 1.4, z - 4, z, 1.2)
    p = spec['plunger']                                 # a rod, its spring round it, both to the table's end
    rod = M['plunger'] = Mesh(NONE, STEEL, rough=.25, metal=.9, part=PART_PLUNGER)
    turns = int((h - p['y'] - 3) / 4)
    q = np.linspace(0, 2 * np.pi * turns, turns * 14)
    tube(rod, np.stack([p['x'] + 3.0 * np.cos(q), p['y'] + 3 + q / q[-1] * (h - p['y'] - 3), p['z'] + 3.0 * np.sin(q)], 1), .8, 6)
    tube(rod, [(p['x'], p['y'], p['z']), (p['x'], (p['y'] + h) / 2, p['z']), (p['x'], h, p['z'])], 1.4, 12)
    tube(rod, [(p['x'], p['y'] - 1, p['z']), (p['x'], p['y'] + 1, p['z']), (p['x'], p['y'] + 3, p['z'])], 3.4, 16)
    for i, k in enumerate(spec['kickbacks']):           # a rod that is out, or in
        for when in (0, 1):
            r = M[f'kick{i}{when}'] = Mesh(NONE, STEEL, rough=.25, metal=.9, lamp=k['lamp'], when=when)
            tube(r, [(k['x'], y, k.get('z', 6)) for y in np.linspace(k['y'][when], h - 6, 4)], 2.2, 12)
            if 'tip' in k:                              # its painted end
                t = M[f'kicktip{i}{when}'] = Mesh(NONE, int(k['tip'], 16), rough=.35, coat=.4, lamp=k['lamp'], when=when)
                tube(t, [(k['x'], k['y'][when] + u, k.get('z', 6)) for u in (-.6, .6, 2.2)], 2.45, 12)
    middle = M['middle'] = Mesh(NONE, MAT['middle'], rough=.35, metal=.4, coat=.3)
    wall = M['walls'] = Mesh(NONE, STEEL, rough=.35, metal=.5, coat=.3)
    paths = [ramp(r, ramp_, rail, middle, wall) for r in spec['ramps']]
    white = M['white'] = Mesh(NONE, WHITE, rough=.6)
    for w in spec['wires']:                             # straight from point to point, or bent (centre)
        at = w.get('points') if 'points' in w else centre(w['path'])[0][:, :3]
        if 'z' in w:                                    # one height all along: points of x, y
            at = [(x, y, w['z']) for x, y in w['points']]
        mesh = white if w.get('white') else wall if w.get('steel') else middle if w.get('middle') else rail
        if 'paint' in w:                                # enamelled wire, its colour an entry of its own
            mesh = M.setdefault('paint' + w['paint'], Mesh(NONE, int(w['paint'], 16), rough=.22, metal=.35, coat=.6))
        tube(mesh, bent(at), w['r'])
    lip =M['lip'] = Mesh(NONE, MAT['colour'], rough=.35, coat=.4)
    for d in spec.get('decks', []):
        sides = M.setdefault('lip' + d['side'], Mesh(NONE, int(d['side'], 16), rough=.3, metal=.8)) if 'side' in d else lip   # a metal bar's own
        deck(ramp_, sides, m['decks'] & polygon(page.shape, d['area']), centre(d['path'])[0], d.get('thick', 1.5), d['area'] if d.get('prism') or 'vault' in d else None, d.get('vault'))
    for i, (d, q) in enumerate(zip(spec.get('pads', []), m['pads'])):
        edge = M[f'pad{i}'] = Mesh(NONE, int(d['side'], 16), rough=.4, coat=.4)
        if 'along' in d:                                # solid from the floor, its top as high as the line [x, y, z]
            t, s = Mesh(TOPS), Mesh(NONE)               # through it is nearest (a hand laid over a thing), rounded
            bevel = d.get('bevel', 3)
            raise_(t, s, q, bevel, bevel)
            line = np.array(d['along'], float)
            a, step = line[:-1], np.diff(line, axis=0)
            top = M.setdefault('along', Mesh(TOPS, rough=.5, coat=.2))
            for to, made in ((top, t), (edge, s)):
                for v, n, f, uv, at in zip(made.v, made.n, made.f, made.t, np.cumsum([0] + [len(c) for c in made.v])):
                    off = v[:, None, :2] - a[None, :, :2]
                    k = ((off * step[None, :, :2]).sum(2) / (step[:, :2] ** 2).sum(1)).clip(0, 1)
                    j = np.linalg.norm(off - k[..., None] * step[None, :, :2], axis=2).argmin(1)
                    high = a[j, 2] + k[np.arange(len(j)), j] * step[j, 2]
                    z = np.where(v[:, 2] > 1e-3, np.maximum(v[:, 2] + high - bevel, .1), 0)
                    to.add(np.c_[v[:, :2], z], n, f - at, uv)
        elif 'outline' in d:                              # a convex one given: a smooth rim all round, the drawing on top
            prism(edge, d['outline'], d['height'], d.get('bevel', 4), plastic)
        else:
            raise_(plastic, edge, q, d['height'], d.get('bevel', 4))
    for i, (c, shape_) in enumerate(m.get('things', [])):
        top = M[f'thing{i}'] = Mesh(RAMPS, rough=.3, coat=.4, lamp=c['lamp'], when=1)
        edge = M[f'thingside{i}'] = Mesh(NONE, int(c['side'], 16), rough=.35, metal=.5, lamp=c['lamp'], when=1)
        raise_(top, edge, shape_, c['height'], c['bevel'], smooth=1.0)
    for i, k in enumerate(spec.get('blocks', [])):      # a piece of wall that is there in one of a lamp's pictures
        top = M[f'block{i}'] = Mesh(RAMPS, rough=.32, coat=.5, lamp=k['lamp'], when=k.get('when', 1))
        edge = M[f'blockside{i}'] = Mesh(NONE, int(k['side'], 16), rough=.38, coat=.3, lamp=k['lamp'], when=k.get('when', 1))
        prism(edge, k['plate'], k['height'], k.get('bevel', P['bevel']), top)
    for i, q in enumerate(spec.get('heaps', [])):
        heap(M.setdefault('heaps', Mesh(RAMPS, rough=.55, coat=.15)), M.setdefault('heapside' + q['side'], Mesh(NONE, int(q['side'], 16), rough=.6)),
             polygon(page.shape, q['area']), m['lum'], q)
    for q in spec.get('stumps', []):
        stump(M.setdefault('stumps', Mesh(RAMPS, rough=.55, coat=.15)), M.setdefault('stumpside' + q['side'], Mesh(NONE, int(q['side'], 16), rough=.7)),
              m['lum'], q)
    gate = M['gate'] = Mesh(NONE, MAT['gate'], rough=.35, metal=.7)
    for g in spec.get('gates', []):                     # a flap over the way
        if 'quad' in g:                                 # one that lies aslant: its four corners, its hinge's two ends
            q = np.array(g['quad'], float)
            lo, hi = (np.column_stack([q, np.full(4, z)]) for z in (g['z'], g['z'] + 1.5))
            gate.add(hi, [(0, 0, 1)] * 4, [(0, 1, 2), (0, 2, 3)])
            for i in range(4):
                j = (i + 1) % 4
                n = np.array([q[j, 1] - q[i, 1], q[i, 0] - q[j, 0]])
                n = n if n @ ((q[i] + q[j]) / 2 - q.mean(0)) > 0 else -n
                gate.add([lo[i], lo[j], hi[j], hi[i]], [(*n, 0)] * 4, [(0, 1, 2), (0, 2, 3)])
            tube(gate, [(x, y, g['z'] + 1) for x, y in g['hinge']], 1.3)
            continue
        box(gate, *g['at'], g['z'], g['z'] + 1.5)
        tube(gate, [(g['at'][0] - 1.5, g['hinge'], g['z'] + 1), (g['at'][2] + 1.5, g['hinge'], g['z'] + 1)], 1.3)
    return {k: x for k, x in M.items() if x.at}, paths


# ---- the whole ----------------------------------------------------------------

def outline_error(m):
    """How far the plastic's edge is from the pixels a ball stops at: the
    share of them more than a pixel outside it"""
    solid = MAT['solid'][m['under']] & ~m['bars'] & ~m['bumpers'] & ~m['decks']
    for q in m['pads']:
        solid &= ~q
    return float((solid & ~grow(m['plastic'] | m['slingplates'], 1)).sum() / max(1, solid.sum()))


def mixed(page, pal, n, scaler, tmp):
    """A layer as the file has it: two palette entries, the second's weight
    (of STEPS), and a byte for more; at the scaler's size, or the page's own"""
    if scaler == 'nearest':
        a = b = page
        wt = np.zeros_like(page)
    else:
        a, b, wt = hd_tables.entries(page, pal, hd_tables.scaled(n, pal[page], scaler, tmp))
    return np.stack([a, b, wt, np.zeros_like(a)], -1)


def keep(path, **arrays):
    """np.savez, whole or not at all: a half-written cache would be read again and again"""
    data = io.BytesIO()
    np.savez(data, **arrays)
    hd_tables.write_whole(path, data.getvalue())


def write(path, n, S, spec, pages, layers, ao, rect, shape, paths):
    h, w = pages[0].shape
    raw = struct.pack('<10H', n, w, h, S, len(rect), len(shape), len(spec['flippers']), len(spec['balls']), len(paths), 0)
    raw += pages[0].tobytes() + pages[1].tobytes() + (ao * 255).clip(0, 255).astype(np.uint8).tobytes()
    raw += b''.join(struct.pack('<4H', *r) for r in rect)
    raw += b''.join(x.tobytes() for x in layers)
    for f in spec['flippers']:
        raw += struct.pack('<4f', *f['pivot'], *np.radians([f['rest'], f['sweep']]))
    p = spec['plunger']
    raw += struct.pack('<4f', p['y'], h, p['game'], p['full'])
    for b in spec['balls']:
        raw += struct.pack('<2H3f', b['lamp'], b['when'], *b['at'])
    for r, (q, _) in zip(spec['ramps'], paths):
        lead = r.get('lead')
        raw += struct.pack('<4fI', *r['enter'], len(q) | (0x80000000 if lead else 0))
        raw += (struct.pack('<4f', *lead['balls']) if lead else b'') + q[:, :3].astype('<f4').tobytes()
    for x in shape.values():
        v, nn, t, f = x.arrays()
        raw += struct.pack('<6B2x3f2I', x.part, x.layer, x.entry, x.lamp, x.when, x.shine, x.rough, x.metal, x.coat, len(v), len(f))
        raw += np.concatenate([v, nn, t], 1).astype('<f4').tobytes() + f.astype('<u4').tobytes()
    hd_tables.write_whole(path, b'EP3D' + struct.pack('<III', 1, len(raw), zlib.adler32(raw)) + zlib.compress(raw, 6))


def as_drawn(m, spec, floor, pages):
    """Where the scene from straight above is the game's own page (floor: its
    two states): the floor where nothing stands on it and nothing was taken out of it"""
    same = (floor[0] == pages[0]) & (floor[1] == pages[1]) & ~m['outside'] & ~m['flippers'] & ~m['bumpers'] & ~m['posts'] & ~m['slings'] & ~m['bars']
    same &= ~grow(m['slingplates'], 3)
    same &= ~grow(m['plastic'], 1.5) & ~grow(m['holes'], 1) & ~grow(m['decks'], 1.5)
    for q in m['pads']:
        same &= ~grow(q, 1.5)
    for w in spec['wires']:
        if 'z' in w:
            for a, b in zip(w['points'], w['points'][1:]):
                same &= ~along(same.shape, a, b, w['r'] + 1.5)
    for g in spec.get('gates', []):
        if 'quad' in g:
            same &= ~grow(polygon(same.shape, g['quad']), 3)
            continue
        x0, y0, x1, y1 = g['at']
        same[int(y0) - 1:int(y1) + 2, int(x0) - 3:int(x1) + 4] = False
    for r in spec['ramps']:
        p, s = centre(r['path'])
        for q in p[s <= r['surface'][1] + 0.02]:
            same &= ~discs(same.shape, [[q[0], q[1], q[3] + 2]])
    for f in spec['flippers']:                          # and where a flipper goes, painted on the page
        a, b = np.array(f['pivot'], float), np.array(f['tip'], float)
        for q in np.radians(np.linspace(0, f['sweep'], 12)):
            d = np.array([[np.cos(q), -np.sin(q)], [np.sin(q), np.cos(q)]]) @ (b - a)
            same &= ~along(same.shape, a, a + d, max(f['r']) + 3)
    for t in spec['targets']:
        x0, y0, x1, y1 = t['at'] if 'at' in t else [f(q[i] for q in t.get('line') or t['outline']) + e for f, e in ((min, -2), (max, 2)) for i in (0, 1)]
        same[int(y0) - 1:int(y1) + 2, int(x0) - 1:int(x1) + 2] = False
    return same


def textures(n, scaler, tmp, arts, pal, pages, inside, m, spec):
    """-> S, the scale, and both states' layers as the file has them"""
    S = 1 if scaler == 'nearest' else hd_tables.N
    layers, floor = [], arts[0][FLOOR]
    for state in range(2):
        for k, layer in enumerate(arts[state]):
            q = mixed(layer, pal, n, scaler, tmp)
            if state:                                   # the second state counts only where a lamp is
                q[~np.repeat(np.repeat(inside, S, 0), S, 1)] = 0
                if k == FLOOR:                          # its fourth byte: 255 where the floor is the page's own, no part or wire over it
                    clear = inside & ((floor == pages[0]) | (layer == pages[1]))
                    q[..., 3] = np.repeat(np.repeat(clear, S, 0), S, 1) * 255
            elif k == FLOOR:                            # its fourth byte: 255 where there is floor
                H, W = m['outside'].shape
                there = np.array(Image.fromarray((~m['outside'] * 255).astype(np.uint8)).resize((W * S, H * S), Image.BICUBIC if S > 1 else 0))
                yy, xx = (np.mgrid[:H * S, :W * S] + 0.5) / S
                for x, y, r in spec['holes']:
                    there = np.minimum(there, ((np.hypot(xx - x, yy - y) - r) * S + 0.5).clip(0, 1) * 255)
                q[..., 3] = there.astype(np.uint8)
            layers.append(q)
    return S, layers


def build(n, scalers, OUT=OUT):
    """Table n's scene, a file for each of `scalers`: all but their textures is worked out once"""
    where = os.path.join(HERE, 'tables3d', f'table{n}.json')
    if not os.path.exists(where):
        sys.exit(f'table {n}: no description of it yet (tools/tables3d/table{n}.json)')
    spec = json.load(open(where))
    if spec.get('own_pixels') and scalers != ['nearest']:    # its palette tricks do not survive an upscale, as with --hd
        if not hd_tables.collecting():
            print(f"table {n}: in its own pixels only, which is what --3d --hd then shows")
        scalers = [x for x in scalers if x == 'nearest']
    if not scalers or hd_tables.collecting() and scalers == ['nearest']:
        return
    materials(spec)
    lead_in(spec)
    tmp = os.path.join(OUT, f'make{n}')
    os.makedirs(tmp, exist_ok=True)
    cache = os.path.join(tmp, 'pages.npz')
    if os.path.exists(cache) and os.path.exists(os.path.join(tmp, 'start00-page.png')):
        c = np.load(cache)
        pages, rect, pal = (c['base'], c['lit']), c['rects'], c['pal']
    else:
        base, lit, rect, pal, _ = hd_tables.references(n, tmp)
        keep(cache, base=base, lit=lit, rects=rect, pal=pal)
        pages = (base, lit)
    for c in spec.get('comes', []):                     # 'comes': a bumper the game draws only once it is earned
        x, y, rw, rh = rect[c['lamp']]                  # its lamp's two pictures here: drawn and at rest, and
        start = np.array(Image.open(os.path.join(tmp, 'start00-page.png')))     # the page as the table starts, without it
        pages = (pages[0].copy(), pages[1].copy())
        pages[0][y:y + rh, x:x + rw] = pages[1][y:y + rh, x:x + rw]
        pages[1][y:y + rh, x:x + rw] = start[y:y + rh, x:x + rw]
    if spec.get('own_pixels'):                          # what 'same' covers is not on the board in play: gone from the
        pages = tuple(p.copy() for p in pages)          # pictures the running page is told apart from, too
        for c in spec['same']:
            ys, xs = np.nonzero(polygon(pages[0].shape, c['at']))
            for q in pages:
                q[ys, xs] = q[ys + c['by'][1], xs + c['by'][0]]
    # the parts that are drawn both ways and here are shapes: as the page has them with nothing there
    flat = [pages[0].copy(), pages[1].copy()]
    for k in [b['lamp'] for b in spec['balls'] if not b.get('bare')] + [s['lamp'] for s in spec['slings'] if not s.get('kick')]:
        x, y, rw, rh = rect[k]
        flat[0][y:y + rh, x:x + rw] = pages[1][y:y + rh, x:x + rw]
    for b in spec['balls']:                            # 'bare': a ball the first picture has: the second is the empty one
        if b.get('bare'):
            x, y, rw, rh = rect[b['lamp']]
            flat[1][y:y + rh, x:x + rw] = pages[0][y:y + rh, x:x + rw]
    for s in spec['slings']:                           # 'still': nor is its kicked rubber left on the floor in the other
        if s.get('still'):                             # picture: both have the page as it rests
            x, y, rw, rh = rect[s['lamp']]
            flat[1][y:y + rh, x:x + rw] = flat[0][y:y + rh, x:x + rw]
    for t in spec['targets']:                          # 'bare': the floor under one that stands is as when it is gone
        if t.get('bare'):
            x, y, rw, rh = rect[t['lamp']]
            flat[1][y:y + rh, x:x + rw] = pages[0][y:y + rh, x:x + rw]
    m = read_page(flat[0], spec)
    for k in spec.get('even_glow', []):                 # a lamp whose lit drawing has a rim darker than the floor: the
        x, y, rw, rh = rect[k]                          # glow goes by the difference and would draw the unlit one's rim
        its = (slice(y, y + rh), slice(x, x + rw))      # on the floor. Those pixels as grey as the floor is light
        colours = pal.reshape(-1, 3).astype(float)
        light = colours @ [.299, .587, .114]
        grey = np.nonzero(np.ptp(colours, axis=1) < 8)[0]
        grey = grey[np.argsort(light[grey])]
        a, b = flat[0][its], flat[1][its]
        as_light = grey[np.searchsorted(light[grey], light[a]).clip(0, len(grey) - 1)]
        flat[1][its] = np.where(light[b] < light[a], as_light, b)
    if any(f.get('under') for f in spec['flippers']):
        m['bare'] = bared(n, tmp, spec, pages[0], pages[1], rect, m['plastic'])
    if spec.get('live'):                                # 'live': [x, y, w, h] the game animates and keeps no lamp for:
        rect = np.concatenate([np.array(rect, int), np.array(spec['live'], int)])   # as a lamp's pixels, read as they are
    inside = np.zeros(m['wires'].shape, bool)
    for x, y, rw, rh in rect:
        inside[y:y + rh, x:x + rw] = True
    m1 = dict(m)                                        # the second state's masks: a part not yet come is not on it
    for c in spec.get('comes', []):
        b = spec['bumpers'][c['bumper']]
        there = discs(flat[0].shape, [b['at'] + [b['r'] + 2.5]])
        x, y, rw, rh = rect[c['lamp']]
        its = rects(flat[0].shape, [[max(0, x - 3), max(0, y - 3), x + rw + 3, y + rh]])     # and the rim left out for it
        m1['bumpers'] = m1['bumpers'] & ~there
        m1['plastic'] = (m1['plastic'] & ~its) | (MAT['plastic'][flat[1]] & its)
        m.setdefault('comes', []).append((c, grow(there | its, 4), m1['plastic']))
    arts = [list(art(page, spec, m1 if state else m, copied(bridged(page, m['wires']), page, spec, m['wires']), flat[0] != flat[1]))
            for state, page in enumerate(flat)]
    for c in spec.get('comes', []):                     # alike in both states, so that neither glows as a lit lamp: the
        x, y, rw, rh = rect[c['lamp']]                  # floor as at the start, the tops (its cap) drawn, and on the
        its = (slice(max(0, y - 1), y + rh), slice(max(0, x - 1), x + rw))     # ramps' layer what stands until then
        wide = (slice(max(0, y - 15), y + rh + 15), slice(max(0, x - 15), x + rw + 15))     # what stands until then overlaps it
        same = arts[1][FLOOR][its].copy(), arts[0][TOPS][its].copy(), arts[1][TOPS][wide].copy()      # tops treated as the rest's
        for a in arts:
            for k, box_ in ((FLOOR, its), (TOPS, its), (RAMPS, wide)):
                a[k] = a[k].copy()
                a[k][box_] = same[k]
    for c in spec.get('things', []):                    # 'things': what a lamp's picture brings (Enigma's bumpers,
        x, y, rw, rh = rect[c['lamp']]                  # spikes, bricks): a shape of its own, so the floor stays bare
        its = (slice(y, y + rh), slice(x, x + rw))      # under it, and what its top shows is there either way
        shape_ = np.zeros(m['wires'].shape, bool)
        shape_[its] = (pages[0] != pages[1])[its]
        shape_ = ~grow(~grow(shape_, 2), 2)             # whole, not only the pixels that changed
        m.setdefault('things', []).append((c, shape_))
        for k_, to, at in ((FLOOR, 1, 0), (RAMPS, 0, 1)):
            arts[to][k_] = arts[to][k_].copy()
            arts[to][k_][shape_] = arts[at][k_][shape_] if k_ == FLOOR else pages[1][shape_]
        arts[1][RAMPS] = arts[1][RAMPS].copy()
        arts[1][RAMPS][shape_] = pages[1][shape_]
    for c in spec.get('blocks', []):                    # its top alike in both states: there or not, it is no lit lamp
        x, y, rw, rh = rect[c['lamp']]
        its, its_state = (slice(y, y + rh), slice(x, x + rw)), c.get('when', 1)
        arts[1 - its_state][RAMPS] = arts[1 - its_state][RAMPS].copy()
        arts[1 - its_state][RAMPS][its] = arts[its_state][RAMPS][its]
    for t in spec['targets']:                           # a flap's face: the standing drawing, no wires over it, in
        if 'outline' in t:                              # the ramps' layer in both states
            its = polygon(m['wires'].shape, t['outline'])
            drawing = filled(pages[t.get('when', 1)], m['wires'] | ~its)
            for a in arts:
                a[RAMPS] = np.where(grow(its, 2), drawing, a[RAMPS]).astype(np.uint8)
    look = [layer for state in arts for layer in state]
    made = [textures(n, x, tmp, arts, pal, pages, inside, m, spec) for x in scalers]
    if hd_tables.collecting():                          # the last picture for the card is written down
        return
    colours = pal.reshape(-1, 3).astype(float) / 255
    for b in spec['bumpers']:                           # its lamp, and how much brighter the game draws it hit
        for k, (x, y, rw, rh) in enumerate(rect):
            if not b.get('drawn') and x <= b['at'][0] < x + rw and y <= b['at'][1] < y + rh and rw >= 1.6 * b['r']:
                yy, xx = np.mgrid[:pages[0].shape[0], :pages[0].shape[1]] + 0.5
                top = np.hypot(xx - b['at'][0], yy - b['at'][1]) <= b['r'] * .41
                on, off = ((colours[p[top]] ** 2.2).mean() for p in pages)
                if on > off:
                    b['lit'] = (k, min(255, int(round((on / off - 1) * 100))))
                break
    if spec.get('heaps') or spec.get('stumps'):
        m['lum'] =pal.reshape(-1, 3).astype(float).mean(1)[flat[0]]
    shape, paths = meshes(flat[0], spec, m)
    read = np.zeros(flat[0].shape + (3,), np.uint8) + 40
    for k, col in (('outside', (0, 0, 0)), ('plastic', (230, 170, 20)), ('holes', (255, 0, 0)), ('bars', (0, 255, 255)), ('flippers', (120, 120, 255)),
                   ('bumpers', (255, 0, 255)), ('posts', (0, 255, 0)), ('slings', (255, 255, 255)), ('decks', (40, 90, 200))):
        read[m[k]] = col
    if spec.get('comes'):                               # the light on the floor: as the table starts
        later = {c['bumper'] for c in spec['comes']}
        ao = shade(m1, dict(spec, bumpers=[b for i, b in enumerate(spec['bumpers']) if i not in later]))
    else:
        ao = shade(m, spec)
    Image.fromarray(np.concatenate([read, np.repeat((ao * 255).astype(np.uint8)[..., None], 3, 2)] + [pal[x] for x in look], 1)).resize(
        (320 * (2 + len(look)) * 2, read.shape[0] * 2), 0).save(os.path.join(OUT, f'table{n}-read.png'))
    Image.fromarray((as_drawn(m, spec, (look[0], look[LAYERS]), pages) * 255).astype(np.uint8)).save(os.path.join(tmp, 'as-drawn.png'))   # tools/conformance.py
    off = outline_error(m)
    for S, layers in made:
        path = os.path.join(OUT, f'table{n}{"-hd" if S > 1 else ""}.e3d')
        write(path, n, S, spec, pages, layers, ao, rect, shape, paths)
        print(f'table {n}: {path}, {os.path.getsize(path) / 1e6:.1f} MB, {sum(len(f) for x in shape.values() for f in x.f)} triangles; '
              f'{off * 100:.1f}% of the solid pixels over a pixel outside the plastic')


def main():
    args = sys.argv[1:]
    cpu, both = '--cpu' in args, '--both' in args
    args = [a for a in args if a not in ('--cpu', '--both')]
    opt = {'--scaler': 'nearest', '--out': OUT, '--jobs': None}
    for o in opt:
        if o in args:
            i = args.index(o)
            opt[o] = args[i + 1] if i + 1 < len(args) else ''
            del args[i:i + 2]
    args = args or [str(n) for n in range(1, 14)]
    jobs = opt['--jobs']
    if (opt['--scaler'] not in ('nearest', 'xbr', 'realesrgan') or not opt['--out'] or any(not a.isdigit() for a in args)
            or jobs is not None and (not jobs.isdigit() or not int(jobs))):
        sys.exit(__doc__.strip().split('\n\n')[1])
    if not os.path.exists(conformance.EXE):
        sys.exit(f'no build at {conformance.EXE}: build first (README)')
    os.makedirs(opt['--out'], exist_ok=True)
    tables = list(dict.fromkeys(int(a) for a in args))  # each once: two at once would share files
    scalers = [opt['--scaler']]
    if both:                                            # the own-pixel scene and the upscaled one, in one go
        scalers = ['nearest', 'realesrgan' if opt['--scaler'] == 'nearest' else opt['--scaler']]
    command = [sys.executable, os.path.abspath(__file__), '--scaler', opt['--scaler'], '--out', opt['--out']] + ['--both'] * both
    hd_tables.build_all(command, tables, int(jobs) if jobs else None, scalers[-1], cpu, opt['--out'],
                        lambda n: build(n, scalers, opt['--out']))


if __name__ == '__main__':
    main()
