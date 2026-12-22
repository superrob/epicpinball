#!/usr/bin/env python3
"""
table3d.py - a table as a 3D scene, for --3d.

    python3 tools/table3d.py 1                    # work/3d/table1.e3d, in the page's own pixels
    python3 tools/table3d.py --scaler realesrgan 1     # work/3d/table1-hd.e3d, what --3d shows with --hd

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
    while todo.any() and not todo.all():                # none to take from: as it was
        src, have = out.copy(), ~todo
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            a = np.roll(src, (dy, dx), (0, 1)); h = np.roll(have, (dy, dx), (0, 1))
            if dy > 0: h[0] = False
            if dy < 0: h[-1] = False
            if dx > 0: h[:, 0] = False
            if dx < 0: h[:, -1] = False
            take = todo & h
            out[take] = a[take]
            todo &= ~take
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
    """within r of the line a-b"""
    yy, xx = np.mgrid[:shape[0], :shape[1]] + 0.5
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    t = (((xx - a[0]) * d[0] + (yy - a[1]) * d[1]) / (d @ d)).clip(0, 1)
    return (xx - a[0] - t * d[0]) ** 2 + (yy - a[1] - t * d[1]) ** 2 <= r * r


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
    corners = np.zeros(shape, bool)
    corners[:, 0] = corners[:, -1] = True
    outside = flood(~plastic & MAT['outside'][under] & ~rects(shape, spec.get('inside', [])), corners)
    flips = np.zeros(shape, bool)
    for f in spec['flippers']:
        flips |= along(shape, f['pivot'], f['tip'], max(f['r']) + 2) & ~plastic
    pads = []
    for d in spec.get('pads', []):                      # a round target: all of its colour there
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


def art(page, spec, m, under, lamps):
    """The layers' pages, the painted light out: `page`, and it with no wires
    over it; lamps: the pixels that are not always the same. -> the floor, the tops, the ramps' floors"""
    plain = MAT['floor']
    raised = m['slingplates'] | m['plastic'] | m['bars'] | m['flippers'] | m['bumpers'] | m['posts'] | m['slings']
    for q in m['pads']:
        raised = raised | q
    floor = np.where(raised | m['decks'], plain, under).astype(np.uint8)
    keep = rects(page.shape, spec['keep_dark']) | m['holes'] | m['outside']
    shadow = MAT['dark'][floor] & ~keep & grow(raised | m['outside'], 17)
    floor = np.where(shadow, plain, floor).astype(np.uint8)
    for s in spec['slings']:
        x0, y0, x1, y1 = s['rect']
        floor[y0:y1, x0:x1] = plain
    for x0, y0, x1, y1, entry in spec['blank']:         # what stands there is a part of its own
        floor[y0:y1, x0:x1] = entry
    for q in spec.get('hidden', []):                    # and what a ramp's floor is drawn on
        floor[polygon(page.shape, q) & ~m['holes']] = plain
    tops = under.copy()
    tops[m['bars'] | m['flippers']] = page[m['bars'] | m['flippers']]
    tops[m['plastic'] & MAT['tops'][tops] & ~lamps & ~rects(page.shape, spec.get('keep_tops', []))] = MAT['colour']
    tops[m['mesh']] = page[m['mesh']]                   # a channel's perforated floor: a drawing
    yy, xx = np.mgrid[:page.shape[0], :page.shape[1]] + 0.5
    for b in spec['bumpers']:                           # a bumper's skirt; its cap keeps its drawing
        d = np.hypot(xx - b['at'][0], yy - b['at'][1])
        if b.get('drawn'):                              # all of it does, but not the wire or the floor at its rim
            tops = filled(tops, (d <= b['r'] + 1) & ~MAT['plastic'][tops])
            continue
        tops[(d <= b['r'] + 1) & (d > b['r'] * 0.56)] = MAT['skirt']
    # each layer's colours go on past its edges: the scaler, and the eye, look across one
    ramps = filled(under, raised | (MAT['ramp_dark'][under] & ~keep))
    if 'ramp_floor' in spec:                            # one colour, but for a deck's drawings
        ramps = np.where(grow(m['decks'], 3), filled(under, ~m['decks']), int(spec['ramp_floor'], 16)).astype(np.uint8)
    return floor, filled(tops, ~raised), ramps


def shade(m, spec):
    """How much of the light from all round reaches each pixel of the floor,
    past what stands on it: 0 to 1"""
    high = np.where(m['plastic'] | m['slingplates'], spec['plastic']['height'], 0).astype(np.float32)
    for k in ('bumpers', 'posts'):
        for b in spec[k]:
            high = np.maximum(high, discs(high.shape, [b['at'] + [b['r']]]) * b['height'])
    for d in spec.get('decks', []):                     # dark under it, where it is up
        up = along_path(m['decks'], centre(d['path'])[0])
        high = np.maximum(high, np.where(up > 10, up, 0))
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


def raise_(mesh, side, mask, height, bevel, base=0.0, smooth=0.85):
    """A plate the shape of mask: a top with a rounded edge into `mesh`, its
    sides into `side`. The outline is the mask's, its steps smoothed out."""
    H, W = mask.shape
    pad = np.pad(mask, 2)
    f = blurred(pad, smooth) - 0.5
    # how far in from the edge, up to the bevel
    d = np.full(pad.shape, float(bevel))
    k = int(np.ceil(bevel)) + 1
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            r = np.hypot(dx, dy)
            if 0 < r <= bevel + 0.5:
                d = np.where(np.roll(~pad, (dy, dx), (0, 1)), np.minimum(d, r - 0.5), d)
    d = np.where(pad, d, 0)
    u = 1 - (d / max(bevel, 1e-6)).clip(0, 1)
    z = blurred(base + height - bevel * (1 - np.sqrt(np.maximum(0, 1 - u * u))) * 0.9, 0.7)
    gy, gx = np.gradient(z)
    fy, fx = np.gradient(blurred(pad, 1.4))
    X, Y = np.meshgrid(np.arange(pad.shape[1]) - 1.5, np.arange(pad.shape[0]) - 1.5)
    verts, norms, faces, seen = [], [], [], {}
    sv, sn, sf = [], [], []

    def corner(i, j):
        key = (i, j)
        if key not in seen:
            seen[key] = len(verts)
            verts.append((X[j, i], Y[j, i], z[j, i])); norms.append((-gx[j, i], -gy[j, i], 1))
        return seen[key]

    def cross(a, b):
        key = (a, b) if a < b else (b, a)
        if key not in seen:
            a, b = key
            t = f[a[1], a[0]] / (f[a[1], a[0]] - f[b[1], b[0]])
            mix = lambda q: q[a[1], a[0]] * (1 - t) + q[b[1], b[0]] * t
            seen[key] = len(verts)
            verts.append((mix(X), mix(Y), base + height - bevel * 0.9 if bevel else base + height))
            norms.append((-mix(gx) - 6 * mix(fx), -mix(gy) - 6 * mix(fy), 1))
            sides[key] = (-mix(fx), -mix(fy), 0)
        return seen[key]
    sides = {}
    inside = f > 0
    for j, i in zip(*np.nonzero(inside[:-1, :-1] | inside[1:, :-1] | inside[:-1, 1:] | inside[1:, 1:])):
        q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
        poly, cut = [], []
        for a, b in zip(q, q[1:] + q[:1]):
            ia, ib = inside[a[1], a[0]], inside[b[1], b[0]]
            if ia:
                poly.append(corner(*a))
            if ia != ib:
                poly.append(cross(a, b))
                cut.append((poly[-1], ia, (a, b) if a < b else (b, a)))
        for k in range(1, len(poly) - 1):
            faces.append((poly[0], poly[k], poly[k + 1]))
        for (p, out1, kp) in cut:                       # where the outline leaves the shape, to where it comes back
            if out1:
                r = cut[(cut.index((p, out1, kp)) + 1) % len(cut)]
                a, b = verts[p], verts[r[0]]
                o = len(sv)
                sv.extend([a, b, (b[0], b[1], base), (a[0], a[1], base)])
                sn.extend([sides[kp], sides[r[2]], sides[r[2]], sides[kp]])
                sf.extend([(o, o + 2, o + 1), (o, o + 3, o + 2)])
    if verts:
        mesh.add(verts, norms, faces)
    if sv:
        sv = np.array(sv, np.float32)
        n = np.array(sn, np.float32)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
        side.add(sv, n, sf)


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


def lathe(mesh, at, profile, n=40):
    """profile: (radius, z) from the middle of the top outward and down"""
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
    mesh.add(v, nn, f)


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


def prism(mesh, outline, height, bevel):
    """A plate with a convex outline, its upper edge rounded"""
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
    mesh.add(top, np.tile([0.0, 0.0, 1.0], (n + 1, 1)), [(k, (k + 1) % n, n) for k in range(n)])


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


def deck(tops, side, mask, p, thick=1.5):
    """A raised floor the shape of mask, as high as the path along it (ramp)"""
    t, s = Mesh(RAMPS), Mesh(NONE)
    raise_(t, s, mask, thick, 0.6)
    for to, m in ((tops, t), (side, s)):
        for v, n, f, uv, at in zip(m.v, m.n, m.f, m.t, np.cumsum([0] + [len(q) for q in m.v])):
            near = ((v[:, None, :2] - p[None, :, :2]) ** 2).sum(-1).argmin(1)
            to.add(np.c_[v[:, :2], v[:, 2] + p[near, 2]], n, f - at, uv)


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
                for off in (0.0, 1.2):                  # its two faces: the inner and the outer
                    at = q[:, :2] + m * (q[:, 3:] - 0.6 + off) * k
                    out = m * k * (1 if off else -1)
                    wv = np.stack([np.column_stack([at, q[:, 2] + 0.4]), np.column_stack([at, top])], 1).reshape(-1, 3)
                    wn = np.repeat(np.column_stack([out, np.zeros(len(out))]), 2, 0)
                    wall.add(wv, wn, [t_ for i in range(len(q) - 1) for t_ in ((2 * i, 2 * i + 1, 2 * i + 3), (2 * i, 2 * i + 3, 2 * i + 2))])
                tube(rail, np.column_stack([q[:, :2] + m * q[:, 3:] * k, top]), 1.1)
    if not isinstance(r['rails'][0], list):
        a, b = r['rails']
    else:                                               # its two sides', each on its own, and the wire down its middle
        for k, (a, b) in zip((-1, 1), r['rails']):
            on = (s >= a) & (s <= b)
            if on.sum() > 1:
                tube(rail, np.concatenate([p[on, :2] + n[on] * p[on, 3:] * k, p[on, 2:3] + 7], 1), 1.1)
        on = (s >= r['middle'][0]) & (s <= r['middle'][1])
        if on.sum() > 1:
            tube(middle, p[on, :3] - [0, 0, 1.0], 0.9)
        return p, s
    on = (s >= a) & (s <= b)
    q, m = p[on], n[on]
    sides = [np.concatenate([q[:, :2] + m * q[:, 3:] * k, q[:, 2:3] + 7], 1) for k in (-1, 1)]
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


def meshes(page, spec, m):
    BRASS, STEEL, WHITE, BLACK, PLASTIC = (MAT[k] for k in ('rails', 'steel', 'white', 'black', 'colour'))
    P, h = spec['plastic'], page.shape[0]
    plastic, side = Mesh(TOPS, rough=.32, coat=.5), Mesh(NONE, PLASTIC, rough=.38, coat=.3)
    rail, well = Mesh(NONE, BRASS, rough=.24, metal=1), Mesh(NONE, BLACK, rough=.9)
    bumper, ramp_, post = Mesh(TOPS, rough=.35, metal=.5), Mesh(RAMPS, rough=.3, coat=.4), Mesh(NONE, STEEL, rough=.3, metal=.8)
    M = dict(plastic=plastic, side=side, rail=rail, well=well, bumper=bumper, ramp=ramp_, post=post)
    raise_(plastic, side, m['plastic'], P['height'], P['bevel'], smooth=1.2)
    for x, y, r in spec['holes']:                       # down into the dark
        w = np.linspace(0, 2 * np.pi, 33)
        ring = np.stack([x + (r + 1) * np.cos(w), y + (r + 1) * np.sin(w)], 1)
        v = np.concatenate([np.c_[ring, np.zeros(33)], np.c_[ring, np.full(33, -22.0)], [[x, y, -22.0]]])
        nn = np.concatenate([np.c_[-np.cos(w), -np.sin(w), np.zeros(33)]] * 2 + [[[0, 0, 1.0]]])
        well.add(v, nn, [t for k in range(32) for t in ((k, k + 1, k + 34), (k, k + 34, k + 33), (66, 33 + k, 34 + k))])
    for i, s in enumerate(spec['slings']):              # at rest a straight rubber; as it kicks, pushed out
        if 'plate' in s:                                # a block of its own shape, two screws, the rubber round it
            side = 1 if s['out'] > 0 else -1
            plate = M[f'sling{i}'] = Mesh(NONE, PLASTIC, rough=.32, coat=.5)
            prism(plate, s['plate'], P['height'], P['bevel'])
            screws = M[f'screw{i}'] = Mesh(NONE, STEEL, rough=.3, metal=.9)
            for at in s['screws']:
                lathe(screws, at, [(0, P['height'] + 1.3), (1.4, P['height'] + 1), (2.4, P['height'] + .4), (2.7, P['height'])], 20)
            for when in (0, 1):
                r = M[f'rubber{i}{when}'] = Mesh(NONE, WHITE, rough=.6, lamp=s['lamp'], when=when)
                way = band_way(s['plate'], s['band'], 2.4, 0 if when else abs(s['out']))
                rubber_band(r, way, side, s['height'] - 3.5, s['height'] + 3, 2.4)
            continue
        a, b = np.array(s['rubber'], float)
        out = np.array([b[1] - a[1], a[0] - b[0]]) / np.linalg.norm(b - a) * s['out']
        for when in (0, 1):
            r = M[f'rubber{i}{when}'] = Mesh(NONE, WHITE, rough=.6, lamp=s['lamp'], when=when)
            tube(r, [np.append(a + (b - a) * k + (0 if when else out * np.sin(np.pi * k)), s['height']) for k in np.linspace(0, 1, 13)], 2.0, 14)
            for p in (a, b):
                lathe(r, p, [(0, s['height'] + 2), (2.4, s['height'] + 2), (2.6, 0)], 16)
    for b in spec['bars']:
        tube(rail, [np.append(np.array(b['from'], float) * (1 - k) + np.array(b['to'], float) * k, b['z']) for k in np.linspace(0, 1, 6)], b['r'], 14)
    for i, b in enumerate(spec['bumpers']):
        r, z = b['r'], b['height']
        body = [(r * .56, z - 3), (r * .8, z - 5), (r * .95, z - 8), (r, z - 10.5), (r * .97, z - 12), (r * .7, z - 12.5), (r * .66, 3),
                (r * .95, 1.5), (r, 0)]
        if b.get('drawn'):                              # the page's drawing over all of it
            lathe(bumper, b['at'], [(0, z), (r * .45, z), (r * .52, z - .8)] + body)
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
    for d in spec['domes']:
        lathe(plastic, d['at'], [(d['r'] * np.sin(q), d['z'] - 1 + d['r'] * np.cos(q)) for q in np.linspace(0, np.pi / 2, 9)], 24)
    for i, t in enumerate(spec['targets']):             # up in the first picture, gone in the second
        k = M[f'target{i}'] = Mesh(NONE, WHITE, rough=.35, coat=.4, lamp=t['lamp'], when=1)
        if 'line' in t:
            slab(k, *t['line'], t['thick'], t['height'])
        else:
            box(k, *t['at'], 0, t['height'])
    for i, fl in enumerate(spec['flippers']):
        body = M[f'flipper{i}'] = Mesh(NONE, MAT['flipper'], rough=.35, coat=.4, part=PART_FLIP + i)
        band = M[f'band{i}'] = Mesh(NONE, MAT['band'], rough=.65, part=PART_FLIP + i)
        z = fl['height']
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
            tube(r, [(k['x'], y, 6) for y in np.linspace(k['y'][when], h - 6, 4)], 2.2, 12)
    middle = M['middle'] = Mesh(NONE, MAT['middle'], rough=.35, metal=.4, coat=.3)
    wall = M['walls'] = Mesh(NONE, STEEL, rough=.35, metal=.5, coat=.3)
    paths = [ramp(r, ramp_, rail, middle, wall) for r in spec['ramps']]
    for w in spec['wires']:                             # straight from point to point, or bent (centre)
        tube(wall if w.get('steel') else middle if w.get('middle') else rail, w['points'] if 'points' in w else centre(w['path'])[0][:, :3], w['r'])
    lip = M['lip'] = Mesh(NONE, MAT['colour'], rough=.35, coat=.4)
    for d in spec.get('decks', []):
        deck(ramp_, lip, m['decks'] & polygon(page.shape, d['area']), centre(d['path'])[0])
    for i, (d, q) in enumerate(zip(spec.get('pads', []), m['pads'])):
        edge = M[f'pad{i}'] = Mesh(NONE, int(d['side'], 16), rough=.4, coat=.4)
        raise_(plastic, edge, q, d['height'], 4)
    gate = M['gate'] = Mesh(NONE, MAT['gate'], rough=.35, metal=.7)
    for g in spec.get('gates', []):                     # a flap over the way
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
        raw += struct.pack('<4fI', *r['enter'], len(q)) + q[:, :3].astype('<f4').tobytes()
    for x in shape.values():
        v, nn, t, f = x.arrays()
        raw += struct.pack('<6B2x3f2I', x.part, x.layer, x.entry, x.lamp, x.when, x.shine, x.rough, x.metal, x.coat, len(v), len(f))
        raw += np.concatenate([v, nn, t], 1).astype('<f4').tobytes() + f.astype('<u4').tobytes()
    with open(path, 'wb') as f:
        f.write(b'EP3D' + struct.pack('<III', 1, len(raw), zlib.adler32(raw)) + zlib.compress(raw, 6))


def as_drawn(m, spec, floor, pages):
    """Where the scene from straight above is the game's own page (floor: its
    two states): the floor where nothing stands on it and nothing was taken out of it"""
    same = (floor[0] == pages[0]) & (floor[1] == pages[1]) & ~m['outside'] & ~m['flippers'] & ~m['bumpers'] & ~m['posts'] & ~m['slings'] & ~m['bars']
    same &= ~grow(m['slingplates'], 3)
    same &= ~grow(m['plastic'], 1.5) & ~grow(m['holes'], 1) & ~grow(m['decks'], 1.5)
    for q in m['pads']:
        same &= ~grow(q, 1.5)
    for g in spec.get('gates', []):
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
        x0, y0, x1, y1 = t['at'] if 'at' in t else [f(q[i] for q in t['line']) + e for f, e in ((min, -2), (max, 2)) for i in (0, 1)]
        same[int(y0) - 1:int(y1) + 2, int(x0) - 1:int(x1) + 2] = False
    return same


def build(n, scaler, OUT=OUT):
    where = os.path.join(HERE, 'tables3d', f'table{n}.json')
    if not os.path.exists(where):
        sys.exit(f'table {n}: no description of it yet (tools/tables3d/table{n}.json)')
    spec = json.load(open(where))
    materials(spec)
    tmp = os.path.join(OUT, f'make{n}')
    os.makedirs(tmp, exist_ok=True)
    cache = os.path.join(tmp, 'pages.npz')
    if os.path.exists(cache):
        c = np.load(cache)
        pages, rect, pal = (c['base'], c['lit']), c['rects'], c['pal']
    else:
        base, lit, rect, pal, _ = hd_tables.references(n, tmp)
        np.savez(cache, base=base, lit=lit, rects=rect, pal=pal)
        pages = (base, lit)
    # the parts that are drawn both ways and here are shapes: as the page has them with nothing there
    flat = [pages[0].copy(), pages[1].copy()]
    for k in [b['lamp'] for b in spec['balls']] + [s['lamp'] for s in spec['slings']]:
        x, y, rw, rh = rect[k]
        flat[0][y:y + rh, x:x + rw] = pages[1][y:y + rh, x:x + rw]
    m = read_page(flat[0], spec)
    S = 1 if scaler == 'nearest' else hd_tables.N
    inside = np.zeros(m['wires'].shape, bool)
    for x, y, rw, rh in rect:
        inside[y:y + rh, x:x + rw] = True
    layers, look = [], []
    for state, page in enumerate(flat):
        for k, layer in enumerate(art(page, spec, m, copied(bridged(page, m['wires']), page, spec, m['wires']), flat[0] != flat[1])):
            q = mixed(layer, pal, n, scaler, tmp)
            if state:                                   # the second state counts only where a lamp is
                q[~np.repeat(np.repeat(inside, S, 0), S, 1)] = 0
                if k == FLOOR:                          # its fourth byte: 255 where the floor is the page's own, no part or wire over it
                    clear = inside & ((look[FLOOR] == pages[0]) | (layer == pages[1]))
                    q[..., 3] = np.repeat(np.repeat(clear, S, 0), S, 1) * 255
            elif k == FLOOR:                            # its fourth byte: 255 where there is floor
                H, W = m['outside'].shape
                there = np.array(Image.fromarray((~m['outside'] * 255).astype(np.uint8)).resize((W * S, H * S), Image.BICUBIC if S > 1 else 0))
                yy, xx = (np.mgrid[:H * S, :W * S] + 0.5) / S
                for x, y, r in spec['holes']:
                    there = np.minimum(there, ((np.hypot(xx - x, yy - y) - r) * S + 0.5).clip(0, 1) * 255)
                q[..., 3] = there.astype(np.uint8)
            layers.append(q)
            look.append(layer)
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
    shape, paths = meshes(flat[0], spec, m)
    read = np.zeros(flat[0].shape + (3,), np.uint8) + 40
    for k, col in (('outside', (0, 0, 0)), ('plastic', (230, 170, 20)), ('holes', (255, 0, 0)), ('bars', (0, 255, 255)), ('flippers', (120, 120, 255)),
                   ('bumpers', (255, 0, 255)), ('posts', (0, 255, 0)), ('slings', (255, 255, 255)), ('decks', (40, 90, 200))):
        read[m[k]] = col
    ao = shade(m, spec)
    Image.fromarray(np.concatenate([read, np.repeat((ao * 255).astype(np.uint8)[..., None], 3, 2)] + [pal[x] for x in look], 1)).resize(
        (320 * (2 + len(look)) * 2, read.shape[0] * 2), 0).save(os.path.join(OUT, f'table{n}-read.png'))
    Image.fromarray((as_drawn(m, spec, (look[0], look[LAYERS]), pages) * 255).astype(np.uint8)).save(os.path.join(tmp, 'as-drawn.png'))   # tools/conformance.py
    path = os.path.join(OUT, f'table{n}{"-hd" if S > 1 else ""}.e3d')
    write(path, n, S, spec, pages, layers, ao, rect, shape, paths)
    print(f'table {n}: {path}, {os.path.getsize(path) / 1e6:.1f} MB, {sum(len(f) for x in shape.values() for f in x.f)} triangles; '
          f'{outline_error(m) * 100:.1f}% of the solid pixels over a pixel outside the plastic')


def main():
    args = sys.argv[1:]
    opt = {'--scaler': 'nearest', '--out': OUT}
    for o in opt:
        if o in args:
            i = args.index(o)
            opt[o] = args[i + 1] if i + 1 < len(args) else ''
            del args[i:i + 2]
    if not args or opt['--scaler'] not in ('nearest', 'xbr', 'realesrgan') or not opt['--out'] or any(not a.isdigit() for a in args):
        sys.exit(__doc__.strip().split('\n\n')[1])
    if not os.path.exists(conformance.EXE):
        sys.exit(f'no build at {conformance.EXE}: build first (README)')
    os.makedirs(opt['--out'], exist_ok=True)
    for a in args:
        build(int(a), opt['--scaler'], opt['--out'])


if __name__ == '__main__':
    main()
