#!/usr/bin/env python3
"""
backbox_art.py - backglass art for --backbox, made from your own copy of the game.

    python3 tools/backbox_art.py        (needs a build, numpy, Pillow, pycairo, rsvg-convert)

Epic Pinball has no backglass. Each picture here is built from the table
itself: its own figure cut from its playfield, at whole-pixel scale, over the
playfield round it out of focus, with the table's title redrawn large in the
table's own lettering. The game runs headless to show the table (the
conformance script's keys), the picture is drawn from that frame, and it is
written to work/backbox/tableN.png, which the game shows on the backbox
(saves/backbox/ wins over it). Like everything in work/, it is generated from
your copy and never committed. All thirteen tables have one.
"""
import os
import shutil
import subprocess
import sys
from collections import Counter, deque

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import conformance  # noqa: E402  (the menu script and the runner)

W, H = 1920, 1080
OUT = os.path.join(ROOT, 'work', 'backbox')


# ---- masks on a small picture ----------------------------------------------------

def grow(m, n=1):
    for _ in range(n):
        o = m.copy()
        o[1:] |= m[:-1]
        o[:-1] |= m[1:]
        o[:, 1:] |= m[:, :-1]
        o[:, :-1] |= m[:, 1:]
        m = o
    return m


def shrink(m, n=1):
    return ~grow(~m, n)


def fill_holes(m):
    """Everything the outside cannot reach without crossing the mask."""
    h, w = m.shape
    out = np.zeros_like(m)
    q = deque((y, x) for y in range(h) for x in (0, w - 1) if not m[y, x])
    q.extend((y, x) for x in range(w) for y in (0, h - 1) if not m[y, x])
    for y, x in q:
        out[y, x] = True
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            yy, xx = y + dy, x + dx
            if 0 <= yy < h and 0 <= xx < w and not out[yy, xx] and not m[yy, xx]:
                out[yy, xx] = True
                q.append((yy, xx))
    return ~out


def pieces(m):
    """The 8-connected parts of a mask, each a list of (y, x)."""
    h, w = m.shape
    seen = np.zeros_like(m)
    out = []
    for y in range(h):
        for x in range(w):
            if m[y, x] and not seen[y, x]:
                c, q = [], deque([(y, x)])
                seen[y, x] = True
                while q:
                    cy, cx = q.popleft()
                    c.append((cy, cx))
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            yy, xx = cy + dy, cx + dx
                            if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not seen[yy, xx]:
                                seen[yy, xx] = True
                                q.append((yy, xx))
                out.append(c)
    return out


def keep_big(m, least):
    keep = np.zeros_like(m)
    for c in pieces(m):
        if len(c) >= least:
            ys, xs = zip(*c)
            keep[list(ys), list(xs)] = True
    return keep


def inpaint(src, hole, known=None):
    """Each hole pixel the average of its known neighbours, from the edge in
    (known: the pixels it may draw from; all the others by default)."""
    src = src.astype(float).copy()
    known = ~hole if known is None else known & ~hole
    while (hole & ~known).any():
        acc = np.zeros_like(src)
        cnt = np.zeros(src.shape[:2])
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            acc += np.roll(np.roll(src * known[..., None], dy, 0), dx, 1)
            cnt += np.roll(np.roll(known, dy, 0), dx, 1)
        new = hole & ~known & (cnt > 0)
        if not new.any():
            break
        src[new] = acc[new] / cnt[new][:, None]
        known |= new
    return src


def glow(canvas, px, py, rad, col, a):
    yy, xx = np.mgrid[0:H, 0:W]
    v = np.exp(-(((xx - px) ** 2 + (yy - py) ** 2) / (2 * rad ** 2))) * a
    layer = np.dstack([np.full((H, W), col[0]), np.full((H, W), col[1]), np.full((H, W), col[2]), v * 255])
    canvas.alpha_composite(Image.fromarray(layer.astype('uint8'), 'RGBA'))


# ---- the title, in a table's own lettering ----------------------------------------

LETTERS = {   # 100 x 140 each, slit counters, as the table's ANDROID
    'A': ([(0, 140), (0, 25), (25, 0), (75, 0), (100, 25), (100, 140), (60, 140), (60, 100), (40, 100), (40, 140)], [(44, 32), (56, 32), (56, 70), (44, 70)]),
    'N': ([(0, 0), (42, 0), (58, 52), (58, 0), (100, 0), (100, 140), (58, 140), (42, 88), (42, 140), (0, 140)], None),
    'D': ([(0, 0), (75, 0), (100, 25), (100, 115), (75, 140), (0, 140)], [(44, 32), (56, 32), (56, 108), (44, 108)]),
    'R': ([(0, 0), (75, 0), (100, 25), (100, 56), (86, 70), (100, 84), (100, 140), (60, 140), (60, 92), (40, 92), (40, 140), (0, 140)], [(44, 30), (56, 30), (56, 60), (44, 60)]),
    'O': ([(25, 0), (75, 0), (100, 25), (100, 115), (75, 140), (25, 140), (0, 115), (0, 25)], [(44, 32), (56, 32), (56, 108), (44, 108)]),
    'I': ([(0, 0), (42, 0), (42, 140), (0, 140)], None),
    'S': ([(18, 0), (100, 0), (100, 34), (40, 34), (40, 52), (82, 52), (100, 70), (100, 122), (82, 140), (0, 140), (0, 106), (60, 106), (60, 88), (18, 88), (0, 70), (0, 18)], None),
    'U': ([(0, 0), (40, 0), (40, 106), (60, 106), (60, 0), (100, 0), (100, 122), (82, 140), (18, 140), (0, 122)], None),
    'P': ([(0, 0), (82, 0), (100, 18), (100, 74), (82, 92), (40, 92), (40, 140), (0, 140)], [(40, 30), (60, 30), (60, 62), (40, 62)]),
    'E': ([(0, 0), (100, 0), (100, 32), (40, 32), (40, 54), (84, 54), (84, 86), (40, 86), (40, 108), (100, 108), (100, 140), (0, 140)], None),
    'C': ([(25, 0), (100, 0), (100, 34), (40, 34), (40, 106), (100, 106), (100, 140), (25, 140), (0, 115), (0, 25)], None),
    'H': ([(0, 0), (40, 0), (40, 52), (60, 52), (60, 0), (100, 0), (100, 140), (60, 140), (60, 88), (40, 88), (40, 140), (0, 140)], None),
    'B': ([(0, 0), (80, 0), (100, 20), (100, 56), (88, 70), (100, 84), (100, 120), (80, 140), (0, 140)],
          [[(42, 30), (58, 30), (58, 56), (42, 56)], [(42, 84), (58, 84), (58, 110), (42, 110)]]),
    'Y': ([(0, 0), (40, 0), (50, 44), (60, 0), (100, 0), (70, 74), (70, 140), (30, 140), (30, 74)], None),
    'G': ([(25, 0), (100, 0), (100, 34), (40, 34), (40, 106), (60, 106), (60, 90), (50, 90), (50, 62), (100, 62), (100, 140),
           (25, 140), (0, 115), (0, 25)], None),
    'L': ([(0, 0), (40, 0), (40, 106), (100, 106), (100, 140), (0, 140)], None),
    ' ': ([], None),
}
ADVANCE = {'I': 42, ' ': 30}


def word(text, x, y, sx, sy, gap=16):
    d = []
    for ch in text:
        outer, inner = LETTERS[ch]
        if outer:
            p = 'M' + ' L'.join(f'{x + px * sx:.1f},{y + py * sy:.1f}' for px, py in outer) + ' Z'
            for hole in ([inner] if inner and isinstance(inner[0], tuple) else inner or []):
                p += ' M' + ' L'.join(f'{x + px * sx:.1f},{y + py * sy:.1f}' for px, py in hole) + ' Z'
            d.append(p)
        x += (ADVANCE.get(ch, 100) + gap) * sx
    return ' '.join(d)


def width(text, sx, gap=16):
    return sum((ADVANCE.get(c, 100) + gap) * sx for c in text) - gap * sx


def svg_render(svg, tmp):
    """An SVG to a transparent 1920x1080 picture (librsvg: its filters are needed)."""
    if not shutil.which('rsvg-convert'):
        sys.exit('rsvg-convert not found: install librsvg (Arch: librsvg, Debian: librsvg2-bin)')
    src, png = os.path.join(tmp, 'title.svg'), os.path.join(tmp, 'title.png')
    open(src, 'w').write(svg)
    subprocess.run(['rsvg-convert', '-w', str(W), '-h', str(H), '-b', 'none', '-o', png, src], check=True)
    return Image.open(png).convert('RGBA')


def title_super_android(cx, tmp):
    """SUPER in red marble with a grey rim, ANDROID in chrome with red rims, as
    on table 1; under it the table's LINK / I.Q. / VIRUS panel."""
    defs = [
        '<linearGradient id="chrome" x1="0" y1="0" x2="0" y2="1">' + ''.join(
            f'<stop offset="{o}" stop-color="{c}"/>' for o, c in
            [(0, '#d8d8d8'), (0.22, '#ffffff'), (0.44, '#9a9a9a'), (0.5, '#3c3c3c'), (0.56, '#b8b8b8'), (0.8, '#f4f4f4'), (1, '#7c7c7c')]) +
        '</linearGradient>',
        '<filter id="glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>',
        '<filter id="soft" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>',
        '<filter id="marble" x="0" y="0" width="100%" height="100%">'
        '<feTurbulence type="fractalNoise" baseFrequency="0.012 0.05" numOctaves="4" seed="7" result="t"/>'
        '<feColorMatrix in="t" type="matrix" values="0 0 0 0 0.45  0 0 0 0 0  0 0 0 0 0  0 0 0 -2.2 1.6" result="dark"/>'
        '<feFlood flood-color="#e01208" result="red"/><feComposite in="dark" in2="red" operator="over" result="m"/>'
        '<feComposite in="m" in2="SourceGraphic" operator="in"/></filter>',
    ]
    sA = 1.18
    yA = 360
    dA = word('ANDROID', cx - width('ANDROID', sA) / 2, yA, sA, sA)
    sxS, syS = 1.30, 0.62
    dS = word('SUPER', cx - width('SUPER', sxS) / 2, yA - 140 * syS - 26, sxS, syS)
    path = '<path d="{}" fill-rule="evenodd" {}/>'
    body = [
        path.format(dA, 'fill="none" stroke="#ff2008" stroke-width="26" stroke-linejoin="round" filter="url(#glow)" opacity="0.85"'),
        path.format(dS, 'fill="none" stroke="#ff2008" stroke-width="22" stroke-linejoin="round" filter="url(#glow)" opacity="0.6"'),
        path.format(dA, 'fill="#000" opacity="0.7" transform="translate(10,14)" filter="url(#soft)"'),
        path.format(dS, 'fill="#000" opacity="0.7" transform="translate(10,12)" filter="url(#soft)"'),
        path.format(dS, 'fill="none" stroke="#c8c8c8" stroke-width="16" stroke-linejoin="round"'),
        path.format(dS, 'fill="none" stroke="#5a5a5a" stroke-width="6" stroke-linejoin="round"'),
        path.format(dS, 'fill="#d01008" filter="url(#marble)"'),
        path.format(dA, 'fill="none" stroke="#5a0000" stroke-width="18" stroke-linejoin="round"'),
        path.format(dA, 'fill="none" stroke="#e01810" stroke-width="10" stroke-linejoin="round"'),
        path.format(dA, 'fill="url(#chrome)"'),
        path.format(dA, 'fill="none" stroke="#ffffff" stroke-opacity="0.5" stroke-width="1.5" stroke-linejoin="round"'),
    ]
    panel = ''
    for i, t in enumerate(['LINK', 'I.Q.', 'VIRUS']):       # dark boxes, blue rims, red letters, tilted as on the table
        panel += (f'<g transform="translate({cx - 170 + i * 18},{640 + i * 112}) rotate(-8)">'
                  f'<rect x="0" y="0" width="340" height="92" rx="10" fill="#06061e" stroke="#2030c8" stroke-width="8"/>'
                  f'<rect x="10" y="10" width="320" height="72" rx="6" fill="none" stroke="#101878" stroke-width="3"/>'
                  f'<text x="170" y="70" text-anchor="middle" font-family="Bebas Neue, League Gothic, Impact, sans-serif" '
                  f'font-size="66" fill="#e01810" letter-spacing="10">{t}</text></g>')
    body += [f'<g filter="url(#soft)" opacity="0.5">{panel}</g>', panel]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
           f'<defs>{"".join(defs)}</defs>{"".join(body)}</svg>')
    return svg_render(svg, tmp)


# ---- wires, drawn as the table draws its own ----------------------------------------

def wires_layer(segments, colours, fx, fy, p):
    """One-pixel wires on the figure's own grid, then scaled as it is: a bright
    core where the line is, its darker shade where it steps. segments: (colour,
    four Bezier points on screen)."""
    import cairo
    ou, ov = fx // p + 2, fy // p + 2
    wl, hl = W // p + ou + 4, H // p + ov + 4
    low = np.zeros((hl, wl, 4), np.uint8)
    for colour, pts in segments:
        sf = cairo.ImageSurface(cairo.FORMAT_A8, wl, hl)
        c = cairo.Context(sf)
        c.set_antialias(cairo.ANTIALIAS_GRAY)
        c.set_line_width(1.0)
        q = [((x - fx) / p + ou, (y - fy) / p + ov) for x, y in pts]
        c.move_to(*q[0])
        c.curve_to(*q[1], *q[2], *q[3])
        c.stroke()
        sf.flush()
        cov = np.frombuffer(sf.get_data(), np.uint8).reshape(hl, sf.get_stride())[:, :wl].astype(int)
        core, shade = colours[colour]
        low[cov >= 150] = (*core, 255)
        low[(cov >= 100) & (cov < 150) & (low[..., 3] == 0)] = (*shade, 255)
    big = Image.fromarray(low, 'RGBA').resize((wl * p, hl * p), Image.NEAREST)
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    out.alpha_composite(big.crop((ou * p - fx, ov * p - fy, ou * p - fx + W, ov * p - fy + H)))
    return out


# ---- cutting a figure out of a playfield ------------------------------------------------

def rails_band(shape, origin, rails, half=2):
    """The ramps' rails, straight lines x = c + s*y on the page, a few pixels wide."""
    h, w = shape
    x0, y0 = origin
    yy, xx = np.mgrid[y0:y0 + h, x0:x0 + w]
    band = np.zeros(shape, bool)
    for s_, c in rails:
        band |= np.abs(xx - (c + s_ * yy)) <= half
    return band


def flood(m, seed):
    """The 8-connected part of m that holds seed (y, x)."""
    h, w = m.shape
    out = np.zeros_like(m)
    if not m[seed]:
        return out
    q = deque([seed])
    out[seed] = True
    while q:
        y, x = q.popleft()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not out[yy, xx]:
                    out[yy, xx] = True
                    q.append((yy, xx))
    return out


def cut(page, box, seed=None, rails=(), floor=None, drop=None, reach=4, least=4, holes=True):
    """A figure from the page: everything in box that is neither the floor nor
    a rail, grown from seed (page x, y), with the small parts near it (a halo,
    a coin); where a rail crosses it, the figure's own pixels either side fill
    it in. drop: a mask (in box) never to take. -> (pixels, mask), box-sized."""
    x0, y0, x1, y1 = box
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    fl = floor(r, g, b) if floor else np.zeros(a.shape[:2], bool)
    # a rail: in its band, and its colours (a faintly green grey, or the blue
    # one), so a sleeve or a skin the band crosses stays
    railish = ((g >= r + 8) & (g >= b + 8) & (np.abs(r - b) < 16)) | ((b > r + 30) & (b > g + 10) & (b > 40))
    R = rails_band(a.shape[:2], (x0, y0), rails, half=3) & railish
    cand = ~fl & ~R
    if drop is not None:
        cand &= ~drop
    if seed is None:
        m = keep_big(cand, least)
    else:
        m = flood(cand, (seed[1] - y0, seed[0] - x0))
        loose = [c for c in pieces(cand & ~m) if len(c) >= least]
        while loose:                                             # a piece near the figure, then one near that
            near = grow(m, reach)
            taken = [c for c in loose if near[tuple(map(list, zip(*c)))].any()]
            if not taken:
                break
            for c in taken:
                m[tuple(map(list, zip(*c)))] = True
            loose = [c for c in loose if c not in taken]
    if holes:
        m = fill_holes(m)
    across = shrink(grow(m, 4), 4) & R & ~m                     # where a rail crosses it
    if across.any():
        a = inpaint(a, across, known=m)
        m |= across
    return a, m


def place(canvas, a, m, x, y, p, rim=None):
    """A cut-out at whole-pixel scale p, top left at (x, y) on the canvas; rim:
    the colour of a soft light behind it, so a dark figure stands off the dark"""
    img = Image.fromarray(np.clip(a, 0, 255).astype('uint8')).resize((a.shape[1] * p, a.shape[0] * p), Image.NEAREST)
    msk = Image.fromarray((m * 255).astype('uint8')).resize(img.size, Image.NEAREST)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    layer.paste(img.convert('RGBA'), (x, y))
    lm = Image.new('L', (W, H), 0)
    lm.paste(msk, (x, y))
    if rim:
        light = Image.new('RGBA', (W, H), (*rim, 0))
        light.putalpha(lm.filter(ImageFilter.GaussianBlur(26)).point(lambda v: int(v * 0.85)))
        canvas.alpha_composite(light)
    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    shadow.putalpha(lm.filter(ImageFilter.GaussianBlur(16)).point(lambda v: int(v * 0.6)))
    canvas.alpha_composite(shadow, (18, 10))
    layer.putalpha(lm)
    canvas.alpha_composite(layer)
    return lm


def backdrop(page, holes, box, scale, top):
    """The playfield round the art, the art painted out, large, dark and out of focus."""
    bx0, by0, bx1, by1 = box
    hole = np.zeros((by1 - by0, bx1 - bx0), bool)
    for (hx, hy), hm in holes:                                   # each clipped to the area
        g_ = grow(hm, 3)
        ty0, tx0 = max(hy, by0), max(hx, bx0)
        ty1, tx1 = min(hy + hm.shape[0], by1), min(hx + hm.shape[1], bx1)
        if ty1 > ty0 and tx1 > tx0:
            hole[ty0 - by0:ty1 - by0, tx0 - bx0:tx1 - bx0] |= g_[ty0 - hy:ty1 - hy, tx0 - hx:tx1 - hx]
    bg = Image.fromarray(np.clip(inpaint(page[by0:by1, bx0:bx1], hole), 0, 255).astype('uint8'))
    bg = bg.resize((bg.width * scale, bg.height * scale), Image.BICUBIC)
    left = max(0, (bg.width - W) // 2)
    bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(9))
    yy, xx = np.mgrid[0:H, 0:W]
    vig = np.clip(1 - 0.55 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * 0.45) / (H * 0.8)) ** 2), 0.25, 1)
    return Image.fromarray(np.clip(np.array(bg) * 0.42 * vig[..., None], 0, 255).astype('uint8')).convert('RGBA')


# ---- table 1: Super Android -------------------------------------------------------------

def table1(page, tmp):
    """The android from table 1's page: body, armbands, the cyborg half of its
    face, the cables and vial on its head, the wires at its wrist; its thighs
    rebuilt where the table's logo crosses them. At 7x, sharp, on the left,
    over the playfield round it out of focus; the title on the right."""
    X0, Y0, X1, Y1 = 95, 150, 240, 372                          # the android and its logo, page pixels
    a = page[Y0:Y1, X0:X1].astype(int).copy()
    h, w = a.shape[:2]
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1)

    def box(x0, y0, x1, y1):
        k = np.zeros((h, w), bool)
        k[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = True
        return k

    LOGO = box(97, 295, 206, 329)
    m = (b == mx) & (sat > 0.3) & (mx > 28) & (b > g + 8)      # the blue body, its dark shading too
    m &= ~(box(95, 150, 143, 200) | box(168, 150, 205, 200))   # (the cables come later)
    m |= (r > 120) & (g > 60) & (b < 100) & (r > g) & (box(106, 222, 128, 240) | box(181, 222, 203, 240))  # armbands
    cy = Image.new('L', (w, h), 0)
    ImageDraw.Draw(cy).polygon([(x - X0, y - Y0) for x, y in
                                [(155, 170), (161, 169), (166, 171), (167, 180), (167, 190), (165, 196), (155, 197)]], fill=255)
    cyborg = np.array(cy) > 0
    m |= cyborg                                                 # the cyborg half of the face, its dark workings too
    m |= (mx > 60) & box(183, 244, 201, 258)                    # the wrist's connector
    m &= ~box(203, 150, 240, 300)                               # not the LINK panel, the monitor
    m |= ((r > g + 30) & (r > 50) | (mn > 80)) & LOGO           # the logo, for now: it closes the legs' outline
    m = fill_holes(keep_big(m, 30))
    m = fill_holes(shrink(grow(m, 1), 1))
    m &= ~((sat < 0.2) & (mx < 70) & ~cyborg & ~LOGO)           # the dark ground left inside (the armpit)
    m = keep_big(m, 30)

    # the thighs behind the logo: each leg's edges carried straight from the row
    # above it to the row below, its colours from the same place across it
    LA, LB = 294 - Y0, 330 - Y0
    m[LA + 1:LB] = False

    def runs(row):
        found, x = [], 0
        while x < w:
            if row[x]:
                x0 = x
                while x < w and row[x]:
                    x += 1
                found.append((x0, x))
            x += 1
        return sorted(sorted(found, key=lambda t: t[0] - t[1])[:2])   # the two widest, left to right

    top, bot = runs(m[LA]), runs(m[LB])
    if len(top) == 2 and len(bot) == 2:
        for (t0, t1), (b0, b1) in zip(top, bot):
            for y in range(LA + 1, LB):
                t = (y - LA) / (LB - LA)
                lft, rgt = t0 + (b0 - t0) * t, t1 + (b1 - t1) * t
                for x in range(int(round(lft)), int(round(rgt))):
                    u = (x - lft) / max(1, rgt - lft)
                    a[y, x] = a[LA, min(t1 - 1, int(t0 + u * (t1 - t0)))] * (1 - t) + a[LB, min(b1 - 1, int(b0 + u * (b1 - b0)))] * t
                    m[y, x] = True
    m = keep_big(shrink(grow(m, 1), 1), 30)

    # what hangs off it: anything coloured or bright that reaches the body, the
    # wires alone (not the floor round them), never the logo, panel or monitor
    elem = (((sat > 0.3) & (mx > 50)) | (mx > 110)) & ~LOGO & ~box(206, 150, 240, 372)
    held = m.copy()
    loose = pieces(elem & ~m)
    for _ in range(4):
        near = grow(held, 2)
        more = False
        for c in loose:
            ys, xs = map(list, zip(*c))
            if not held[ys[0], xs[0]] and near[ys, xs].any():
                held[ys, xs] = True
                more = True
        if not more:
            break
    m |= held & ~LOGO

    # the playfield round it, the android and the logo painted out, out of focus
    BX0, BY0, BX1, BY1 = 0, 140, 320, 392
    hole = np.zeros((BY1 - BY0, BX1 - BX0), bool)
    hole[Y0 - BY0:Y1 - BY0, X0 - BX0:X1 - BX0] = grow(m | LOGO, 3)
    bg = Image.fromarray(np.clip(inpaint(page[BY0:BY1, BX0:BX1], hole), 0, 255).astype('uint8'))
    S = 6
    bg = bg.resize((bg.width * S, bg.height * S), Image.BICUBIC)
    top_px = (Y0 - BY0) * S - 30
    bg = bg.crop((0, top_px, W, top_px + H)).filter(ImageFilter.GaussianBlur(9))
    yy, xx = np.mgrid[0:H, 0:W]
    vig = np.clip(1 - 0.55 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * 0.45) / (H * 0.8)) ** 2), 0.25, 1)
    canvas = Image.fromarray(np.clip(np.array(bg) * 0.42 * vig[..., None], 0, 255).astype('uint8')).convert('RGBA')

    # the android, head to mid-thigh, each of the table's pixels a 7x7 block
    P, TOP, BOT = 7, 160, 312
    fig = Image.fromarray(a[TOP - Y0:BOT - Y0].astype('uint8'))
    msk = Image.fromarray((m[TOP - Y0:BOT - Y0] * 255).astype('uint8'))
    fw, fh = fig.width * P, fig.height * P
    fx, fy = 640 - fw // 2, H - fh + 30
    fm = Image.new('L', (W, H), 0)
    fm.paste(msk.resize((fw, fh), Image.NEAREST), (fx, fy))
    light = np.exp(-(((xx - 640) / 560) ** 2 + ((yy - 360) / 520) ** 2)) * 0.28
    canvas.alpha_composite(Image.fromarray(np.dstack([np.full((H, W), 40), np.full((H, W), 110), np.full((H, W), 255),
                                                      light * 255]).astype('uint8'), 'RGBA'))
    rim = Image.new('RGBA', (W, H), (60, 150, 255, 0))
    rim.putalpha(fm.filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.7)))
    canvas.alpha_composite(rim)

    def scr(px, py):
        return fx + (px - X0 + 0.5) * P, fy + (py - TOP + 0.5) * P

    # its wires, on from where the panel and the monitor were cut away
    segs = []
    x, y = scr(137, 166)
    segs.append(('grey', [(x + 6, y), (x - 160, y + 40), (180, -10), (-30, 60)]))              # over the head, off the left
    for i, (col, py) in enumerate([('red', 226.5), ('orange', 228.2), ('red', 231.5)]):         # the armband's, to the panel
        x, y = scr(204.5, py)
        ex, ey = 1222, 660 + i * 24
        segs.append((col, [(x - 8, y), (x + 150 + i * 14, y + 60 + i * 22), (ex - 170, ey + 80 + i * 10), (ex, ey)]))
    for i, (col, py) in enumerate([('blue', 269), ('red', 271.5), ('orange', 274), ('tan', 276), ('red', 278)]):  # the wrist's
        x, y = scr(204.5, py)
        ex = 990 + i * 34
        segs.append((col, [(x - 8, y), (x + 110 + i * 22, y + 20 + i * 12), (ex + 60 + i * 8, 880 + i * 18), (ex, H + 40)]))
    colours = {'red': ((174, 0, 0), (89, 0, 0)), 'orange': ((190, 113, 8), (117, 56, 0)), 'blue': ((24, 24, 150), (4, 4, 105)),
               'tan': ((174, 149, 101), (97, 80, 56)), 'grey': ((150, 150, 150), (80, 80, 80))}   # the table's own
    wires = wires_layer(segs, colours, fx, fy, P)
    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    shadow.putalpha(wires.getchannel('A').filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.5)))
    canvas.alpha_composite(shadow, (10, 14))
    canvas.alpha_composite(wires)

    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 255))
    shadow.putalpha(fm.filter(ImageFilter.GaussianBlur(16)).point(lambda v: int(v * 0.6)))
    canvas.alpha_composite(shadow, (18, 10))
    body = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    body.paste(fig.resize((fw, fh), Image.NEAREST).convert('RGBA'), (fx, fy))
    body.putalpha(fm)
    canvas.alpha_composite(body)
    glow(canvas, *scr(161.5, 180), 14, (255, 40, 20), 0.5)     # the cyborg eye

    canvas.alpha_composite(title_super_android(1380, tmp))
    return canvas.convert('RGB')


# ---- table 2: Pot of Gold ------------------------------------------------------------------

def red_floor(r, g, b):
    return (r > g + 25) & (r > b + 25) & (g < 25)               # table 2's red floor and its dither


def rainbow(canvas, p, cx, cy, outer):
    """The table's rainbow, its six bands as it draws them (each a dark edge, a
    bright core, a shade), as an arc on the pixel grid, p screen pixels each."""
    bands = [((121, 0, 0), (64, 0, 0)), ((149, 80, 4), (89, 44, 0)), ((182, 161, 0), (97, 80, 0)),
             ((0, 161, 0), (0, 93, 0)), ((4, 4, 174), (0, 0, 89)), ((149, 0, 174), (85, 0, 97))]
    wl, hl = W // p, H // p
    yy, xx = np.mgrid[0:hl, 0:wl]
    d = np.hypot(xx + 0.5 - cx, yy + 0.5 - cy)
    depth = outer - d                                            # 0 at the outside edge
    low = np.zeros((hl, wl, 4), np.uint8)
    for k, (core, shade) in enumerate(bands):
        t = depth - 3 * k
        low[(t >= 0) & (t < 1)] = (*shade, 255)
        low[(t >= 1) & (t < 2)] = (*core, 255)
        low[(t >= 2) & (t < 3)] = (*shade, 255)
    low[yy + 0.5 > cy] = 0
    arc = Image.fromarray(low, 'RGBA').resize((wl * p, hl * p), Image.NEAREST)
    glow_ = Image.new('RGBA', arc.size, (255, 230, 160, 0))
    glow_.putalpha(arc.getchannel('A').filter(ImageFilter.GaussianBlur(24)).point(lambda v: int(v * 0.35)))
    canvas.alpha_composite(glow_)
    canvas.alpha_composite(arc)


def table2(page, tmp):
    """The leprechaun on the left, the angel on the right, the pot of gold
    under its own POT OF GOLD between them, under the table's rainbow; the
    ramps' rails that cross them taken off. At 8x, sharp."""
    P = 8
    lep_box, ang_box, pot_box = (63, 217, 126, 303), (180, 192, 252, 296), (100, 292, 206, 357)
    lx0, ly0 = lep_box[:2]
    yy, xx = np.mgrid[ly0:lep_box[3], lx0:lep_box[2]]
    lpx = page[ly0:lep_box[3], lx0:lep_box[2]].astype(int)
    arrow = (xx >= 98) & (lpx[..., 2] > lpx[..., 0] + 30) & (lpx[..., 2] > lpx[..., 1] + 10)   # BALL RELEASE's blue arrow, behind his right leg
    lep = cut(page, lep_box, seed=(75, 238), rails=[(-1, 334), (-1, 352), (-1, 369)], floor=red_floor, drop=arrow, reach=12)
    ax0, ay0 = ang_box[:2]
    yy, xx = np.mgrid[ay0:ang_box[3], ax0:ang_box[2]]
    beside = ((xx >= 247) & (yy >= 214) & (yy < 258)) | (xx >= 250) | ((xx < 189) & (yy < 222))   # the little leprechaun peeking, a post, a target
    ang = cut(page, ang_box, seed=(214, 215), rails=[(1, -70), (1, -86), (1, -103)], floor=red_floor, drop=beside, reach=8)
    pot = cut(page, pot_box, rails=[(1, -103)], floor=red_floor, least=6, holes=False)   # the letters' counters stay open

    canvas = backdrop(page, [((lep_box[0], lep_box[1]), lep[1]), ((ang_box[0], ang_box[1]), ang[1]),
                             ((pot_box[0], pot_box[1]), pot[1])], (0, 120, 320, 399), 6, 640)
    rainbow(canvas, P, W / P / 2, 128, 100)
    gold = Image.new('RGBA', (W, H), (255, 200, 60, 0))         # the pot's own light
    yy, xx = np.mgrid[0:H, 0:W]
    gold.putalpha(Image.fromarray((np.exp(-(((xx - 960) / 420) ** 2 + ((yy - 820) / 260) ** 2)) * 120).astype('uint8')))
    canvas.alpha_composite(gold)
    place(canvas, *lep, 96, H - lep[1].shape[0] * P + 16, P, rim=(255, 190, 90))
    place(canvas, *ang, W - ang[1].shape[1] * P - 96, H - ang[1].shape[0] * P + 16, P, rim=(210, 225, 255))
    place(canvas, *pot, (W - pot[1].shape[1] * P) // 2 // P * P, H - pot[1].shape[0] * P - 24, P, rim=(255, 200, 60))
    return canvas.convert('RGB')


# ---- table 3: Excalibur ---------------------------------------------------------------------

def dark_wood(r, g, b):
    return (r >= 20) & (r <= 45) & (r - g >= 8) & (g - b >= 8)  # table 3's floor, (28, 16, 4)


def wood(r, g, b):
    return (r > g + 15) & (g > b + 5)                            # the grained wood round its shields


def table3(page, tmp):
    """Excalibur down the middle with the letters of its name either side of
    the blade, as on the table; its two throwing stars left and right; its
    dragon shields in the top corners. At 5x, sharp."""
    P = 5
    col_box = (112, 186, 188, 399)
    x0, y0 = col_box[:2]
    yy, xx = np.mgrid[y0:col_box[3], x0:col_box[2]]
    c = page[y0:col_box[3], x0:col_box[2]].astype(int)
    drop = (xx > 170) & (c[..., 0] > 50) & (c[..., 2] > 50) & (c[..., 1] < 30)   # the purple 7 and 8 (not the pommel's gem)
    drop |= (xx < 118) & (yy < 230)                                         # a 1000 light's edge
    drop |= (yy >= 372) & ((xx < 140) | (xx > 163))                         # the flippers by the hilt
    sword = cut(page, col_box, floor=dark_wood, drop=drop, least=6, holes=False)
    lstar = cut(page, (16, 204, 110, 278), seed=(69, 237), floor=dark_wood, reach=2)
    rstar = cut(page, (194, 224, 288, 304), seed=(229, 263), floor=dark_wood, reach=2)
    lshield = cut(page, (0, 2, 40, 64), seed=(18, 30), floor=wood, reach=1)
    rshield = cut(page, (280, 2, 320, 64), seed=(300, 30), floor=wood, reach=1)

    canvas = backdrop(page, [((col_box[0], col_box[1]), sword[1]), ((16, 204), lstar[1]), ((194, 224), rstar[1])],
                      (0, 60, 320, 399), 6, 300)
    yy, xx = np.mgrid[0:H, 0:W]
    beam = Image.new('RGBA', (W, H), (200, 220, 255, 0))                  # the blade's own light
    beam.putalpha(Image.fromarray((np.exp(-(((xx - 960) / 260) ** 2 + ((yy - 480) / 620) ** 2)) * 110).astype('uint8')))
    canvas.alpha_composite(beam)
    sw = sword[1].shape[1] * P
    place(canvas, *sword, (W - sw) // 2 // P * P, H - sword[1].shape[0] * P, P, rim=(255, 170, 70))
    place(canvas, *lstar, 300, 400, P, rim=(220, 230, 255))
    place(canvas, *rstar, W - 300 - rstar[1].shape[1] * P, 430, P, rim=(220, 230, 255))
    place(canvas, *lshield, 60, 40, P, rim=(120, 140, 255))
    place(canvas, *rshield, W - 60 - rshield[1].shape[1] * P, 40, P, rim=(120, 140, 255))
    return canvas.convert('RGB')


# ---- table 4: Crash and Burn ------------------------------------------------------------------

def navy(r, g, b):
    return (r <= 24) & (g <= 40) & (b >= 24) & (b <= 100) & (b >= g)   # table 4's floor


def title_crash_and_burn(cx, top, tmp):
    """CRASH AND BURN: the table has no title of its own on its playfield, so
    its name in block letters, leaning forward, on fire."""
    defs = [
        '<linearGradient id="fire" x1="0" y1="0" x2="0" y2="1">' + ''.join(
            f'<stop offset="{o}" stop-color="{c}"/>' for o, c in
            [(0, '#fff7b0'), (0.3, '#ffd23a'), (0.6, '#ff7a10'), (1, '#d01800')]) + '</linearGradient>',
        '<filter id="glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="16"/></filter>',
        '<filter id="soft" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>',
        '<filter id="flames" x="-10%" y="-60%" width="120%" height="200%">'
        '<feTurbulence type="fractalNoise" baseFrequency="0.012 0.06" numOctaves="3" seed="4" result="t"/>'
        '<feDisplacementMap in="SourceGraphic" in2="t" scale="70" xChannelSelector="R" yChannelSelector="G"/>'
        '<feGaussianBlur stdDeviation="5"/></filter>',
    ]
    s1, s2 = 1.05, 0.86
    d1 = word('CRASH', cx - width('CRASH', s1) / 2, top, s1, s1)
    y2 = top + 140 * s1 + 36
    d2 = word('AND BURN', cx - width('AND BURN', s2) / 2, y2, s2, s2)
    body = []
    for d in (d1, d2):
        body += [f'<path d="{d}" fill-rule="evenodd" fill="#ff5a00" stroke="#ff8a00" stroke-width="18" filter="url(#flames)" opacity="0.9" transform="translate(0,-26)"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#ff3000" stroke-width="24" stroke-linejoin="round" filter="url(#glow)" opacity="0.8"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="#000" opacity="0.7" transform="translate(10,14)" filter="url(#soft)"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#1a0400" stroke-width="18" stroke-linejoin="round"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#a01000" stroke-width="9" stroke-linejoin="round"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="url(#fire)"/>']
    lean = f'translate({top * 0.2:.0f},0) skewX(-11)'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
           f'<defs>{"".join(defs)}</defs><g transform="{lean}">{"".join(body)}</g></svg>')
    return svg_render(svg, tmp)


def table4(page, tmp):
    """The blue racing car, its smoke behind it, on the left at 6x; on the
    right its name on fire, and under it the table's trophy between its two
    checkered flags."""
    P = 6
    car_box = (36, 100, 200, 272)
    x0, y0 = car_box[:2]
    yy, xx = np.mgrid[y0:car_box[3], x0:car_box[2]]
    c = page[y0:car_box[3], x0:car_box[2]].astype(int)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    drop = (r > g + 40) & (r > b + 40)                                        # the red bank, the orange arrow
    drop |= (g > r + 15) & (g > b + 5)                                        # the bushes, their darkest greens too
    drop |= (yy > 244) & (b > r + 40)                                         # EPIC on the floor, under its nose
    drop |= (xx < 103) & (yy > 192) & (yy < 236)                              # the 1st, 2nd, 3rd discs
    drop |= (xx > 160) & (yy < 168)                                           # PIT, ENGINE, the wheel
    drop |= (yy < 140) & (xx > 95) & (xx < 125)                               # the blue up arrow
    cloud = Image.new('L', (c.shape[1], c.shape[0]), 0)                       # the smoke, traced: it runs into
    ImageDraw.Draw(cloud).polygon([(x - x0, y - y0) for x, y in [              # the track's grey and the gate's
        (40, 120), (46, 116), (52, 118), (60, 112), (64, 108), (72, 106), (80, 110), (84, 116), (86, 124), (92, 126),
        (96, 130), (98, 138), (96, 146), (90, 150), (80, 152), (77, 163), (70, 164), (66, 156), (56, 152), (50, 148),
        (47, 142), (42, 138), (39, 132), (38, 126)]], fill=255)
    drop |= (xx < 100) & (yy < 166) & ~(np.array(cloud) > 0) & ~((xx > 74) & (yy > 140))
    drop |= (xx < 66) & (yy > 168)                                            # FINISH LINE, its arrows
    car = cut(page, car_box, seed=(140, 210), floor=navy, drop=drop, reach=1)
    trophy = cut(page, (42, 204, 94, 258), seed=(68, 225), floor=navy, reach=1)
    fx0, fy0 = 44, 258
    yy, xx = np.mgrid[fy0:304, fx0:122]
    fc = page[fy0:304, fx0:122].astype(int)
    fdrop = ((xx > 98) & (yy < 270)) | ((fc[..., 0] > 90) & (fc[..., 1] < 80) & (fc[..., 2] < 40))   # the wheel, the orange lights
    lflag = cut(page, (fx0, fy0, 122, 304), seed=(85, 280), floor=navy, drop=fdrop, reach=1)
    rx0, ry0 = 176, 254
    rc = page[ry0:310, rx0:258].astype(int)
    rdrop = (rc[..., 0] > 90) & (rc[..., 1] < 80) & (rc[..., 2] < 40)
    rflag = cut(page, (rx0, ry0, 258, 310), seed=(215, 280), floor=navy, drop=rdrop, reach=1)

    canvas = backdrop(page, [(car_box[:2], car[1]), ((42, 204), trophy[1]), ((fx0, fy0), lflag[1]), ((rx0, ry0), rflag[1])],
                      (0, 100, 320, 399), 6, 160)
    place(canvas, *car, 60, 60, P, rim=(120, 170, 255))
    tx = 1390
    tw = trophy[1].shape[1] * P
    lw, rw = lflag[1].shape[1] * P, rflag[1].shape[1] * P
    place(canvas, *lflag, tx - tw // 2 - lw + 60, 700, P, rim=(220, 230, 255))
    place(canvas, *rflag, tx + tw // 2 - 60, 690, P, rim=(220, 230, 255))
    place(canvas, *trophy, tx - tw // 2, 640, P, rim=(255, 210, 90))
    canvas.alpha_composite(title_crash_and_burn(tx, 90, tmp))
    return canvas.convert('RGB')


# ---- table 5: Magic ----------------------------------------------------------------------------

def stage_wood(r, g, b):
    """Table 5's floor: exactly its few browns (the letters' grain is close, never these)."""
    out = np.zeros(r.shape, bool)
    for c in ((60, 32, 8), (48, 28, 4), (40, 20, 0), (28, 16, 0)):
        out |= (r == c[0]) & (g == c[1]) & (b == c[2])
    return out


def table5(page, tmp):
    """MAGIC with its four aces fanned under it and their shadows thrown up
    through the letters, as on the table, under a spotlight; the top hat and
    the linked rings below. At 6x, sharp."""
    P = 6
    box = (48, 203, 251, 296)
    x0, y0 = box[:2]
    yy, xx = np.mgrid[y0:box[3], x0:box[2]]
    c = page[y0:box[3], x0:box[2]].astype(int)
    def not_silver(r, g, b):
        mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
        return ((mx - mn) > 0.25 * np.maximum(mx, 1)) | (mx < 40)
    ry, rx = np.mgrid[280:350, 112:176]
    corners = ((rx < 130) & (ry < 294)) | ((rx > 166) & (ry < 290))         # the aces' corners above them
    rings = cut(page, (112, 280, 176, 350), floor=not_silver, drop=corners, least=10, holes=False)
    holes_ = (yy >= 283) & (c.max(2) < 30)                                    # the kickout holes under the cards
    holes_ |= (yy > 277) & (xx > 128) & (xx < 166) & (c.max(2) < 120)        # the top ring's shadow
    holes_ |= (yy >= 238) & (c[..., 0] > c[..., 1] + 15) & (c[..., 1] > c[..., 2] + 8)   # the wooden lip behind the
                                                                              # cards: no brown in them
    ring_px = np.zeros(c.shape[:2], bool)                                     # the rings come on their own
    ring_px[280 - y0:, 112 - x0:176 - x0] = grow(rings[1], 1)[:box[3] - 280]
    title = cut(page, box, floor=stage_wood, drop=holes_ | ring_px, least=8, holes=True)
    # the letters' grain shares the floor's browns at their edges: closed over
    # in their band, a pixel or two, which leaves the gaps between them
    band = (yy >= 205) & (yy <= 240)
    closed = shrink(grow(title[1], 2), 2) & band & ~ring_px & ~holes_
    title = (title[0], title[1] | closed)
    hat = cut(page, (118, 112, 172, 165), seed=(145, 140), floor=stage_wood, reach=1)

    canvas = backdrop(page, [(box[:2], title[1]), ((118, 112), hat[1]), ((112, 280), rings[1])], (0, 120, 320, 399), 6, 300)
    yy, xx = np.mgrid[0:H, 0:W]
    cone = np.clip(1 - np.abs(xx - 960) / (120 + yy * 0.75), 0, 1) ** 1.5 * np.clip(1.15 - yy / H, 0, 1)
    spot = Image.new('RGBA', (W, H), (255, 236, 190, 0))                     # a stage spotlight from above
    spot.putalpha(Image.fromarray((cone * 120).astype('uint8')))
    canvas.alpha_composite(spot)
    tw = title[1].shape[1] * P
    place(canvas, *title, (W - tw) // 2 // P * P, 48, P, rim=(255, 210, 130))
    place(canvas, *hat, 300, H - hat[1].shape[0] * P - 60, P, rim=(255, 230, 180))
    place(canvas, *rings, W - 300 - rings[1].shape[1] * P, H - rings[1].shape[0] * P - 20, P, rim=(230, 235, 255))
    return canvas.convert('RGB')


# ---- table 6: Jungle Pinball ----------------------------------------------------------------

def jungle_floor(r, g, b):
    return (r <= 24) & (g <= 50) & (b <= 24) & (g >= r)        # table 6's floor, (4, 12, 0), and its lit lanes' greens


def table6(page, tmp):
    """JILL OF THE JUNGLE as the table writes it, Jill herself beside it; the
    apple tree under it, the red ant and the jellyfish either side. At 6x."""
    P = 6
    ty, tx = np.mgrid[198:251, 60:240]
    tc = page[198:251, 60:240].astype(int)
    tdrop_ = ((tc[..., 2] > tc[..., 0] + 30) & (tc[..., 2] > tc[..., 1] + 20)) \
        | ((tc[..., 1] > tc[..., 2] + 20) & (tc[..., 0] > tc[..., 1] + 15))        # JELLYFISH's J, the tree's twigs
    title = cut(page, (60, 198, 240, 251), floor=jungle_floor, drop=tdrop_, least=10, holes=False)
    jill = cut(page, (238, 216, 266, 266), seed=(250, 240), floor=jungle_floor, reach=2)
    tx0, ty0 = 94, 247
    yy, xx = np.mgrid[ty0:356, tx0:216]
    tdrop = ((xx >= 202) & (yy < 285)) | ((xx < 112) & (yy > 328))         # Drop All Apples, a bonus marker
    tree = cut(page, (tx0, ty0, 216, 356), seed=(150, 300), floor=jungle_floor, drop=tdrop, reach=2, holes=False)
    ant = cut(page, (172, 150, 232, 200), seed=(200, 180), floor=jungle_floor, reach=2)
    def not_blue(r, g, b):
        return ~((b > r + 30) & (b > g + 20)) & ~((b > r) & (b > g) & (r < 16) & (g < 16))   # all blue, its inside a black-blue
    jelly = cut(page, (82, 162, 120, 202), floor=not_blue, least=4, holes=False)          # (not BEEHIVE MILLIONS above it)

    canvas = backdrop(page, [((60, 198), title[1]), ((238, 216), jill[1]), ((tx0, ty0), tree[1]),
                             ((172, 150), ant[1]), ((82, 162), jelly[1])], (0, 100, 320, 399), 6, 400)
    tw = title[1].shape[1] * P
    trw = tree[1].shape[1] * P
    place(canvas, *tree, (W - trw) // 2 // P * P, H - tree[1].shape[0] * P + 6, P, rim=(255, 210, 120))
    place(canvas, *title, (W - tw) // 2 // P * P, 36, P, rim=(150, 255, 120))
    place(canvas, *jill, 1430, H - jill[1].shape[0] * 9 - 40, 9, rim=(255, 230, 170))       # the heroine, larger
    place(canvas, *ant, 230, 420, P, rim=(255, 120, 90))
    place(canvas, *jelly, 300, 720, P, rim=(120, 170, 255))
    return canvas.convert('RGB')


# ---- table 7: Deep Sea ----------------------------------------------------------------------

def polygon(shape, origin, pts):
    """A filled polygon (page points) as a mask over a box at origin."""
    im = Image.new('L', (shape[1], shape[0]), 0)
    ImageDraw.Draw(im).polygon([(x - origin[0], y - origin[1]) for x, y in pts], fill=255)
    return np.array(im) > 0


def shark_and_diver(page):
    """The shark diving at the diver, as one scene. The shark's dark blues are
    the water's own ripple lines, so it is what is neither bright water nor a
    white ripple, opened to snap off the thin ripple lines and grown back from
    its body; the diver is his own colours, which the water never uses. The
    word plaques beside them (????, SHARK, DIVER, DANGER, TIME) are left out."""
    x0, y0, x1, y1 = 80, 186, 226, 358
    a = page[y0:y1, x0:x1].astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    water = ((g > r + 50) & (b > r + 60) & (mx > 90)) | ((mn > 150) & (b >= r))
    plaques = np.zeros(a.shape[:2], bool)
    for pts in ([(104, 268), (144, 278), (140, 290), (102, 281)], [(181, 293), (218, 287), (222, 301), (185, 310)],
                [(171, 307), (210, 320), (205, 332), (166, 318)], [(84, 262), (112, 251), (118, 262), (90, 274)],
                [(142, 341), (179, 327), (188, 346), (150, 358)]):
        plaques |= polygon(a.shape[:2], (x0, y0), pts)
    plaques &= mx < 90                                           # their dark navy only: the shark's light belly stays
    divers = (((r > g + 40) & (r > b + 40)) | ((g > r + 30) & (g > b + 15)) | ((r > 140) & (g > 100) & (b < 90))
              | ((r > g) & (g > b) & (r > 120)) | ((np.abs(r - b) < 20) & (np.abs(g - b) < 24)))
    cand = ~water & ~plaques
    core = flood(grow(shrink(cand, 2), 2), (250 - y0, 180 - x0))
    shark = core | (grow(core, 1) & cand & ~divers & (mx < 100))      # its dark outline back, no water
    dv = divers & (xx < 165) & (yy > 280) & ~water & ~plaques
    diver = fill_holes(flood(dv, (320 - y0, 100 - x0)))
    near = grow(diver, 2)
    for c in pieces(dv & ~diver):
        ys, xs = map(list, zip(*c))
        if len(c) >= 3 and near[ys, xs].any():
            diver[ys, xs] = True
    return a, shark | diver


def title_deep_sea(cx, top, tmp):
    """DEEP SEA: the table shows no name on its playfield. Wet chrome, a deep
    navy rim like its plaques, bubbles rising off it."""
    defs = [
        '<linearGradient id="sea" x1="0" y1="0" x2="0" y2="1">' + ''.join(
            f'<stop offset="{o}" stop-color="{c}"/>' for o, c in
            [(0, '#ffffff'), (0.3, '#b8f4ff'), (0.5, '#3cc8f0'), (0.52, '#0a5c9c'), (0.75, '#2aa8e0'), (1, '#c8f8ff')]) +
        '</linearGradient>',
        '<radialGradient id="bub" cx="0.35" cy="0.3" r="0.7"><stop offset="0" stop-color="#ffffff" stop-opacity="0.95"/>'
        '<stop offset="0.5" stop-color="#9ff0ff" stop-opacity="0.25"/><stop offset="1" stop-color="#ffffff" stop-opacity="0.7"/></radialGradient>',
        '<filter id="glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="16"/></filter>',
        '<filter id="soft" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>',
    ]
    s1 = 1.15
    d1 = word('DEEP', cx - width('DEEP', s1) / 2, top, s1, s1)
    d2 = word('SEA', cx - width('SEA', s1) / 2, top + 140 * s1 + 40, s1, s1)
    body = []
    for d in (d1, d2):
        body += [f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#28c8ff" stroke-width="26" stroke-linejoin="round" filter="url(#glow)" opacity="0.7"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="#000" opacity="0.6" transform="translate(10,14)" filter="url(#soft)"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#06143a" stroke-width="18" stroke-linejoin="round"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#1c4cb0" stroke-width="8" stroke-linejoin="round"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="url(#sea)"/>']
    rnd = np.random.RandomState(7)
    for _ in range(26):                                          # bubbles, rising off the letters
        x = cx + rnd.uniform(-330, 330)
        y = top + rnd.uniform(-60, 420)
        rr = rnd.uniform(5, 20)
        body.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{rr:.1f}" fill="url(#bub)" stroke="#e8ffff" stroke-opacity="0.8" stroke-width="2"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
           f'<defs>{"".join(defs)}</defs>{"".join(body)}</svg>')
    return svg_render(svg, tmp)


def table7(page, tmp):
    """The shark diving at the diver, large on the left; the name on the right
    with the table's four seahorses under it and its treasure chest; light
    falling through the water. At 6x."""
    P = 6
    scene = shark_and_diver(page)

    def orange(r, g, b):
        return ~((r > g + 20) & (r > b + 30))
    horses = cut(page, (173, 10, 247, 60), floor=orange, least=10, holes=False)   # (the first, half behind a post, left out)

    def blueish(r, g, b):
        return (b > r + 15) & (b >= g - 10)
    chest = cut(page, (86, 120, 130, 160), seed=(108, 140), floor=blueish, reach=1)

    canvas = backdrop(page, [((80, 186), scene[1]), ((173, 10), horses[1]), ((86, 120), chest[1])], (0, 120, 320, 399), 6, 400)
    yy, xx = np.mgrid[0:H, 0:W]
    rays = np.zeros((H, W))
    for k, (x, wd) in enumerate([(380, 70), (720, 110), (1060, 60), (1400, 90), (1700, 70)]):
        rays += np.clip(1 - np.abs(xx - x - (yy * (0.35 - 0.12 * k))) / (wd + yy * 0.12), 0, 1) * np.clip(1 - yy / H, 0, 1)
    light = Image.new('RGBA', (W, H), (190, 245, 255, 0))       # the sun, through the surface
    light.putalpha(Image.fromarray((np.clip(rays, 0, 1) * 120).astype('uint8')))
    canvas.alpha_composite(light)
    place(canvas, *scene, 60, H - scene[1].shape[0] * P + 6, P, rim=(170, 230, 255))
    place(canvas, *horses, 1380 - horses[1].shape[1] * P // 2, 520, P, rim=(255, 190, 110))
    place(canvas, *chest, 1640, H - chest[1].shape[0] * P - 50, P, rim=(255, 220, 120))
    canvas.alpha_composite(title_deep_sea(1380, 70, tmp))
    return canvas.convert('RGB')


# ---- table 8: Enigma -----------------------------------------------------------------------

def dot_matrix(page, box, scale, colour):
    """A message as the table shows it, one pixel a dot: each a glowing disc,
    scale screen pixels apart. -> RGBA, and its size"""
    x0, y0, x1, y1 = box
    c = page[y0:y1, x0:x1].astype(int)
    lit = (c[..., 1] > c[..., 0] + 60) & (c[..., 1] > c[..., 2] + 30)
    ys, xs = np.nonzero(lit)
    if not len(ys):
        return None, (0, 0)
    ys, xs = ys - ys.min(), xs - xs.min()
    w, h = (xs.max() + 1) * scale, (ys.max() + 1) * scale
    pad = scale * 2
    dots = Image.new('L', (w + 2 * pad, h + 2 * pad), 0)
    d = ImageDraw.Draw(dots)
    rr = scale * 0.62
    for y, x in zip(ys, xs):
        cx, cy = pad + x * scale + scale / 2, pad + y * scale + scale / 2
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=255)
    glow_ = dots.filter(ImageFilter.GaussianBlur(scale * 0.9))
    out = Image.new('RGBA', dots.size, (*colour, 0))
    out.putalpha(glow_.point(lambda v: min(255, int(v * 1.6))))
    core = Image.new('RGBA', dots.size, (min(255, colour[0] + 150), 255, min(255, colour[2] + 150), 0))
    core.putalpha(dots)
    out.alpha_composite(core)
    return out, out.size


def table8(page, tmp):
    """The table's labyrinth of chrome rails across the top, sharp at 6x over
    its own marble floor, darkened; its red jewel; ENIGMA in its own dot-matrix
    letters, blown up and glowing as the table shows them."""
    P = 6
    top = 176

    def rust(r, g, b):
        return r > g + 25                                        # the marble; the rails are grey
    src = page[0:top].astype(int)
    msg = grow((src[..., 1] > src[..., 0] + 30) & (src[..., 1] > src[..., 2] + 20), 1)   # the small ENIGMA message: the
    rails = cut(page, (0, 0, 320, top), floor=rust, drop=msg, least=30, holes=False)    # big one takes its place
    src = inpaint(src, msg)
    floor_ = Image.fromarray(np.clip(src, 0, 255).astype('uint8')).resize((320 * P, top * P), Image.NEAREST)
    yy, xx = np.mgrid[0:H, 0:W]
    vig = np.clip(1 - 0.6 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * 0.5) / (H * 0.75)) ** 2), 0.2, 1)
    canvas = Image.fromarray(np.clip(np.array(floor_.crop((0, 0, W, H))) * 0.38 * vig[..., None], 0, 255).astype('uint8')).convert('RGBA')
    place(canvas, *rails, 0, 0, P, rim=(255, 140, 90))
    glow(canvas, 236 * P + 3, 14 * P + 3, 40, (255, 30, 20), 0.7)   # the jewel's light
    title, (tw, th) = dot_matrix(page, (120, 100, 200, 125), 18, (40, 255, 60))
    if title:
        band = Image.new('RGBA', (W, H), (0, 0, 0, 0))           # a dark glass behind it, as a display
        ImageDraw.Draw(band).rounded_rectangle([(W - tw) // 2 - 10, 460 - 20, (W + tw) // 2 + 10, 460 + th + 20], 28,
                                               fill=(0, 8, 0, 190))
        canvas.alpha_composite(band.filter(ImageFilter.GaussianBlur(6)))
        canvas.alpha_composite(title, ((W - tw) // 2, 460))
    return canvas.convert('RGB')


# ---- table 9: Cyborgirl ---------------------------------------------------------------------

def hairlike(a):
    """Yellow to brown: her hair's colours, not her jacket's reds or her skin."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    red = ((r > g + 80) & (b > 15)) | ((r > 200) & (g < 110))
    return (r >= g) & (g >= b) & (r > 30) & (b < 0.2 * np.maximum(r, 1)) & (g >= 0.18 * r) & ~red


def lock(canvas, body, ramp, pts, wide, curls, rnd, glow_=1.0, end_lit=None, allowed=None, bend=2.6):
    """One lock of hair drawn the way the table's artist draws hers: a chain
    of curls along pts (a path, (x, y) in canvas pixels, about a third of a
    pixel apart), each a banana bowed to one side then the other, widest and
    brightest in its middle and pinched to black where it meets the next,
    shaded across from the hair's own ramp, with the black line round it
    that all her curls have. wide is its half-width, curls their lengths in
    turn; end_lit makes the last curl still be at its brightest where the
    lock ends (it runs on into a curl of her own there). Only allowed is
    painted. body is marked where the lock (and its line) lies."""
    pts = np.asarray(pts, float)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    L = s[-1]
    tan = np.gradient(pts, axis=0)
    tan /= np.maximum(np.hypot(tan[:, 0], tan[:, 1]), 1e-6)[:, None]
    nor = np.stack([tan[:, 1], -tan[:, 0]], 1)
    # its curls: where each starts, how far along each a point is, which way it bows, how bright it is
    starts = [0.0]
    for c in curls:
        if starts[-1] + c >= L:
            break
        starts.append(starts[-1] + c)
    starts = np.array(starts)
    which = np.searchsorted(starts, s, side='right') - 1
    ends_ = np.append(starts[1:], L)
    span = ends_[which] - starts[which]
    t = (s - starts[which]) / np.maximum(span, 1e-6)
    if end_lit is not None:                                    # the last curl only half drawn: cut at its middle
        last = which == which.max()
        t[last] *= 0.5
    side = np.where((which + rnd.randint(2)) % 2 == 0, 1.0, -1.0)
    lit = np.minimum(1.0, rnd.uniform(0.45, 1.15, len(starts)))[which] * glow_
    if end_lit is not None:
        lit[which == which.max()] = end_lit
    bulge = np.sin(np.pi * t) ** 0.9
    taper = np.clip(s / 5.0, 0.35, 1.0)                        # thin at the root
    hw = wide * (0.08 + 0.92 * np.sin(np.pi * t) ** 1.15) * taper   # pointed at both ends
    bow = side * np.sin(np.pi * t) * np.minimum(bend, span / 4.5)
    cen = pts + nor * bow[:, None]
    h, w = body.shape
    best = np.full((h, w), np.inf)
    lat = np.zeros((h, w))
    idx = np.zeros((h, w), int)
    for n, ((cx, cy), r_) in enumerate(zip(cen, hw)):
        xa, xb = max(0, int(cx - r_ - 2)), min(w, int(cx + r_ + 3))
        ya, yb = max(0, int(cy - r_ - 2)), min(h, int(cy + r_ + 3))
        if xa >= xb or ya >= yb:
            continue
        gy, gx = np.mgrid[ya:yb, xa:xb]
        ddx, ddy = gx - cx, gy - cy
        d = np.hypot(ddx, ddy) - r_                             # how far outside this point's width
        win = best[ya:yb, xa:xb]
        nearer = d < win
        win[nearer] = d[nearer]
        lat[ya:yb, xa:xb][nearer] = ((ddx * nor[n, 0] + ddy * nor[n, 1]) / max(r_, 0.5))[nearer]
        idx[ya:yb, xa:xb][nearer] = n
    inside = best <= 0.25
    line = (best <= 1.25) & ~inside
    if allowed is not None:
        inside &= allowed
        line &= allowed
    u = np.clip(lat, -1, 1)
    hi = 0.3 * side[idx]                                      # the light catches the outside of each bow
    # a curl's body is brown to gold, darker at its edges and ends; along the
    # outside of its bow a thin streak of light
    flat = 0.42 * bulge[idx] ** 0.8 * (1 - 0.55 * u * u)
    streak = 0.66 * bulge[idx] ** 1.4 * np.exp(-((u - hi) / 0.55) ** 2)
    I = np.minimum(1.0, lit[idx] * (flat + streak))
    shade = np.clip(I * (len(ramp) - 1) + 0.5, 0, len(ramp) - 1).astype(int)
    canvas[line] = 0
    canvas[inside] = ramp[shade[inside]]
    body |= inside | line


def arc(root, end, pull, lift, n=None):
    """A lock's path: from root up and over to end, a quadratic curve whose
    middle is pulled a part (pull) of the way to the end and lifted."""
    (rx, ry), (ex, ey) = root, end
    cx, cy = rx + pull * (ex - rx), min(ry, ey) - lift
    n = n or int(3 * (np.hypot(cx - rx, cy - ry) + np.hypot(ex - cx, ey - cy)) + 8)
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * np.array([rx, ry]) + 2 * t * (1 - t) * np.array([cx, cy]) + t ** 2 * np.array([ex, ey])


CODIXEL = os.environ.get('CODIXEL') or os.path.join(os.path.expanduser('~'), '.claude', 'skills', 'codixel')


def cyborgirl(page, tmp=None):
    """The heroine, head to chest, without the camera headset the table sits
    on her hair. The floor is
    a few exact greys, which her outlines and her gun share: so the floor is
    those greys as far as they reach from outside, black left to her, and her
    pieces gathered outward from her face. The playfield's lettering over and
    round her is left out, and its engraved boxes across her smoothed over."""
    # the floor's own greys, from open floor away from her
    samp = np.concatenate([page[90:140, 85:140].reshape(-1, 3), page[170:240, 250:300].reshape(-1, 3), page[235:285, 0:30].reshape(-1, 3)])
    pal = [c for c, n in Counter(map(tuple, samp)).items() if n >= 4 and max(c) - min(c) <= 30 and max(c) >= 45]
    x0, y0, x1, y1 = 20, 140, 266, 320
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, bb = a[..., 0], a[..., 1], a[..., 2]
    fl = np.zeros(a.shape[:2], bool)
    for c in pal:
        fl |= (r == c[0]) & (g == c[1]) & (bb == c[2])
    cyan = (g > 180) & (bb > 180) & (r < 120)
    mx, mn = np.maximum(np.maximum(r, g), bb), np.minimum(np.minimum(r, g), bb)
    neutral = (mx - mn) < 0.14 * np.maximum(mx, 1)
    col = ~neutral
    # one-pixel grey lines over her: colour above and below, or left and right
    up = np.roll(col, 1, 0) | np.roll(col, 2, 0); dn = np.roll(col, -1, 0) | np.roll(col, -2, 0)
    lf = np.roll(col, 1, 1) | np.roll(col, 2, 1); rt = np.roll(col, -1, 1) | np.roll(col, -2, 1)
    line = neutral & (mx > 40) & ((up & dn) | (lf & rt))      # a line up to two pixels thick, colour either side
    line |= cyan
    yy, xx = np.mgrid[y0:y1, x0:x1]
    dark_n = neutral
    junk = ((mx - mn) < 60) & (xx >= 50) & (xx < 74) & (yy >= 163) & (yy < 195)   # a post by her glove
    junk |= dark_n & (((xx >= 70) & (xx < 143) & (yy >= 148) & (yy < np.where(xx < 108, 176, 182)))     # Cybernetic Implants (not her wrist's own line under it)
                     | ((xx < 56) & ((yy < 256) | (yy > 282)))                 # Ice Breaker, W, P
                     | ((xx < 82) & (yy > 284)) | ((xx > 216) & (yy > 284))    # the slingshots
                     | ((xx > 228) & (yy >= 195) & (yy < 236))                 # EPU Hog
                     | ((xx > 244) & (yy >= 236) & (yy < 300)))                # N, K
    junk |= (xx < 46) & (yy >= 208) & (yy < 226) & (bb > r + 40)                   # a lane light by her glove
    hs = Image.new('L', (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(hs).polygon([(x - x0, y - y0) for x, y in [(145, 140), (199, 140), (199, 186), (188, 192), (182, 201), (145, 201)]], fill=255)
    headset = np.array(hs) > 0
    # the floor: its greys, as far as they reach from outside
    outside = ~fill_holes(~fl)
    m = (~outside & ~line & ~junk) | headset
    cand = m | line
    m = flood(cand, (232 - y0, 165 - x0))
    loose = [c for c in pieces(cand & ~m) if len(c) >= 6]
    while loose:
        near = grow(m, 2)
        taken = [c for c in loose if near[tuple(map(list, zip(*c)))].any()]
        if not taken: break
        for c in taken: m[tuple(map(list, zip(*c)))] = True
        loose = [c for c in loose if c not in taken]
    m = fill_holes(m)
    above = ((xx >= 88) & (xx < 146) & (yy < 196)) | (yy < 150)   # loose specks of hair above her raised arm
    for c in pieces(m & above):
        if len(c) < 40:
            ys, xs = map(list, zip(*c))
            m[ys, xs] = False
    gun = (xx >= 194) & (xx < 207)
    dropped = np.zeros_like(m)
    torso = ((xx >= 126) & (xx < 194) & (yy >= 240)) | ((xx >= 140) & (xx < 204) & (yy >= 196) & (yy < 240))   # and her goggles
    for c in pieces(fl & m & ~gun & ~torso):                  # floor she closes round: under her arm, by her gun
        ys, xs = map(list, zip(*c))
        if len(c) >= 12 and max(ys) - min(ys) >= 3 and max(xs) - min(xs) >= 3:   # not an engraved line, a patch
            dropped[ys, xs] = True
    m &= ~dropped
    # the camera headset is the table's, not hers: off her head, and her hair
    # from beside it carried across (not flipped) where it was
    m &= ~headset
    m &= ~((yy < 176) & (xx >= 138) & (xx < 206) & ((mx - mn) < 0.4 * np.maximum(mx, 1)))  # its mount above her head
    # Ice Breaker printed on her glove: its cyan letters and their dark edges
    # filled from the glove; its letters on the floor beside it dropped
    text = (yy >= 189) & (yy < 214) & (xx >= 36) & (xx < 90) & (cyan | neutral) & m
    m &= ~(text & (xx < 50)) & ~(cyan & (xx < 60))            # its letters left of the glove, on the floor
    text &= m
    m &= ~junk | text
    m &= ~cyan | text
    keep_open = headset | ~shrink(grow(~headset, 1), 1)          # where it sat is grown below, not filled here
    junk |= keep_open
    holes_ = shrink(grow(m, 2), 2) & ~m & ~dropped & ~junk     # the small holes left in her: filled from her
    holes_ |= shrink(grow(m, 5), 5) & ~m & ~dropped & ~junk & (xx < 126) & (yy < 240)   # her glove and arm: bigger ones
    m |= holes_
    glove = (xx >= 48) & (xx < 96) & (yy >= 184) & (yy < 216)
    holes_ |= glove & shrink(grow(m, 4), 4) & ~m & ~keep_open  # the letters' specks in her glove
    lsleeve = (xx < 64) & (yy >= 214) & (yy < 278)                # W and P printed on her left sleeve
    holes_ |= lsleeve & shrink(grow(m, 6), 6) & ~m & ~keep_open
    rsleeve = (xx >= 214) & (xx < 262) & (yy >= 244) & (yy < 312)
    holes_ |= rsleeve & shrink(grow(m, 3), 3) & ~m             # her right sleeve: the lines' gaps
    holes_ |= rsleeve & m & neutral & (mx > 40)               # and the grey of the lines themselves
    m |= holes_
    fix = (m & line) | text | holes_
    a = inpaint(a, fix, known=m & ~fix)
    # the playfield's engraved boxes across her sleeve: two-pixel lines, each
    # rebuilt from the clean row (or column) either side of it
    for r0 in (196, 215, 231, 253, 259, 280, 286):
        ry = r0 - y0
        for x in range(0, a.shape[1]):
            if m[ry - 1, x] and m[ry + 2, x]:               # she is above and below: the sliver it left closed
                m[ry, x] = m[ry + 1, x] = True
            if m[ry, x] or m[ry + 1, x]:
                t, b_ = a[ry - 1, x], a[ry + 2, x]
                a[ry, x], a[ry + 1, x] = (t * 2 + b_) // 3, (t + b_ * 2) // 3
    for c0 in (66,):
        cx = c0 - x0
        for y in range(186 - y0, 300 - y0):
            if m[y, cx] or m[y, cx + 1]:
                lft, rgt = a[y, cx - 1], a[y, cx + 2]
                a[y, cx], a[y, cx + 1] = (lft * 2 + rgt) // 3, (lft + rgt * 2) // 3
    # a panel line down her hair by her gun, and its specks: grey, or the
    # line's tan through her curls, each from the hair either side
    r, g, bb = a[..., 0], a[..., 1], a[..., 2]
    mx2, mn2 = np.max(a, 2), np.min(a, 2)
    grey = (mx2 - mn2 < 0.14 * np.maximum(mx2, 1)) & (mx2 > 60)
    tan = (xx == 205) & (r > 180) & (bb > 60) & (g < r - 30)
    for y, x in zip(*np.nonzero(m & (grey | tan) & (xx >= 204) & (xx < 213) & (yy >= 184) & (yy < 232))):
        a[y, x] = (a[y, x - 1] + a[y, x + 1]) // 2
    # Her crown, where the headset sat and round it, is made anew. With Node
    # and the codixel skill's core it is her own curls, laid over her head by
    # tools/backbox_crown.js. Without them it is drawn: locks of curls from
    # the top of her head, up and over and down both sides, in her hair's own
    # colours and with its black line, a lock running into each curl of her
    # own that starts at its edge. What the table left of her hair up there
    # (specks between its lettering and its posts) goes with the headset.
    m &= ~headset
    col_ = np.arange(x0, x1)
    # its room: a dome over her head, highest toward her right, no wider up
    # there than her own hair is beside her brow
    kx, ky = map(np.array, zip(*[(98, 186), (104, 182), (112, 178), (120, 172.5), (131, 165), (145, 158.5), (160, 155), (175, 153.5), (188, 154.5), (198, 158.5), (206, 165.5), (211.5, 174), (214.5, 184), (216, 195)]))
    along = np.concatenate([[0], np.cumsum(np.hypot(np.diff(kx), np.diff(ky)))])
    t_ = np.arange(0, along[-1], 0.5)
    px, py = np.interp(t_, along, kx), np.interp(t_, along, ky)
    px, py = (np.convolve(np.pad(v, 8, mode='edge'), np.ones(17) / 17, 'valid') for v in (px, py))
    dome = polygon(m.shape, (x0, y0), list(zip(px, py)) + [(216, 216), (98, 216)])
    # under this line she is the table's own: beside her face her hair, between it her goggles
    line_ = np.where(col_ < 141, 181, np.where(col_ < 200, 202, 192))[None, :]
    above = (yy < line_) & (xx >= 100)                         # (left of that is her raised arm, all the table's own)
    crown = dome & (above | ((xx >= 200) & (yy < 202) & ~m))   # and down her right side to her curls
    m &= ~above
    known = m.copy()
    r, g, bb = a[..., 0], a[..., 1], a[..., 2]
    other = ((r > g + 80) & (bb > 15)) | ((r > 200) & (g < 110)) | (bb > r) | (neutral & (mx > 60))   # her jacket, her gun
    # her own hair next to it, which a lock's end may lie over: not her goggles, not her gun
    band = grow(crown, 4) & known & ~other & ~((xx >= 141) & (xx < 205) & (yy >= 197))
    past = grow(dome, 3) & ~dome & above                      # and a curl may stand that far out of the dome
    # her hair's colours, dark to light, as the table has them
    own = page[y0:y1, x0:x1][(((xx >= 102) & (xx < 144)) | ((xx >= 207) & (xx < 250))) & (yy >= 183) & (yy < 296)]
    ramp = [c for c, n in Counter(map(tuple, own)).items() if n >= 12 and c[0] >= c[1] >= c[2] and c[0] > 40
            and c[1] >= (0.25 if c[0] >= 80 else 0.15) * c[0] and (c[2] < 0.2 * c[0] or c[:2] == (255, 255))]
    ramp = np.array([(0, 0, 0)] + sorted(ramp, key=lambda c: 0.30 * c[0] + 0.59 * c[1] + 0.11 * c[2]))
    stay = shrink(dome, 3)
    rnd = np.random.RandomState(5)

    part_ = np.array([[174.0, 199.0], [181.0, 160.5]])        # her parting: from her brow up to the top of her head

    def path(up, end, pull, part):
        """From her parting (up: how far up it) to end, lifted as far as the dome lets it (part of that)."""
        root = part_[0] + up * (part_[1] - part_[0]) + rnd.uniform(-1.5, 1.5, 2)
        lift = 0.0
        for lift in np.arange(60.0, -1.0, -2.0):
            pts = arc(root, end, pull, lift)
            if stay[np.clip(np.round(pts[:, 1] - y0).astype(int), 0, m.shape[0] - 1), np.clip(np.round(pts[:, 0] - x0).astype(int), 0, m.shape[1] - 1)].all():
                break
        return arc(root, end, pull, min(lift * part, abs(end[0] - root[0]) / 3.0)) - (x0, y0)   # a short lock just drops

    # where locks end, each side from the furthest out to the nearest her parting:
    # on the hair beside her brow, then behind her goggles' strap
    sides = [[(x, 184.5) for x in np.arange(101, 140, 4.6)] + [(142.5, 190.0), (143.5, 197.0)] + [(x, 204.0) for x in np.arange(146, 172, 4.6)],
             [(x, 195.5) for x in np.arange(215, 200, -4.6)] + [(201.0, 198.0)] + [(x, 204.0) for x in np.arange(197, 176, -4.6)]]
    bent = None
    if tmp and shutil.which('node') and os.path.exists(os.path.join(CODIXEL, 'core', 'pixel.js')):
        # the crown from her own curls, bent over her head (tools/backbox_crown.js):
        # it is given her without a crown, where the crown goes, and her hair alone
        d = os.path.join(tmp, 'crown')
        os.makedirs(d, exist_ok=True)
        red_ = other | ((r >= 85) & (g < 0.24 * r))                 # her jacket's dark reds too
        hair = known & ~red_ & (((xx >= 100) & (xx < 143) & (yy >= 183)) | ((xx >= 206) & (xx < 250) & (yy >= 196)))
        for name, alpha in (('ref', known), ('crown', crown), ('hair', hair)):
            Image.fromarray(np.dstack([np.clip(a, 0, 255), alpha * 255]).astype('uint8'), 'RGBA').save(os.path.join(d, name + '.png'))
        run_ = subprocess.run(['node', os.path.join(ROOT, 'tools', 'backbox_crown.js'), d], capture_output=True, text=True,
                              env={**os.environ, 'CODIXEL': CODIXEL})
        if run_.returncode == 0 and os.path.exists(os.path.join(d, 'layer.png')):
            bent = np.array(Image.open(os.path.join(d, 'layer.png')).convert('RGBA')).astype(int)
        else:
            print('table 9: no bent crown (' + (run_.stderr.strip().splitlines() or ['backbox_crown.js failed'])[-1] + '); its locks are drawn', file=sys.stderr)
    locks = []                                                # (order, path, half-width, brightness, end_lit, where it may be painted)
    free = crown | band | past
    lum = a @ np.array([0.30, 0.59, 0.11])
    # locks that run into her own curls: wherever one starts bright under the line
    for xa, xb, row, far in ((100, 141, 181, 100), (200, 217, 192, 216)):
        top = np.where(known[row - y0:row - y0 + 3, xa - x0:xb - x0], lum[row - y0:row - y0 + 3, xa - x0:xb - x0], 0).max(0)
        x = 0
        while x < len(top):
            if top[x] > 120:
                e = x
                while e < len(top) and top[e] > 120:
                    e += 1
                if e - x >= 2:
                    xc = xa + (x + e - 1) / 2.0
                    up = float(np.clip(1.0 - abs(xc - far) / 75.0 + rnd.uniform(-0.1, 0.1), 0.3, 1.0))
                    locks.append((9 + rnd.rand(), path(up, (xc, row - 0.5), rnd.uniform(0.35, 0.6), rnd.uniform(0.7, 1.0)),
                                  float(np.clip((e - x) / 2.0 + 0.5, 1.8, 3.4)), 1.0, top[x:e].max() / 255.0, crown | past))
                x = e
            x += 1
    for ends, often in zip(sides, (0.6, 0.75)):                 # her right side catches more light, as her curls below do
        for n, (ex, ey) in enumerate(ends):
            for bright in (False, True):
                if bright and rnd.rand() > often:
                    continue
                up = float(np.clip(1.0 - n / (len(ends) - 1.0) + rnd.uniform(-0.12, 0.12), 0.0, 1.0))
                end = (ex + rnd.uniform(-1.5, 1.5), ey + rnd.uniform(0, 2.0))
                locks.append((bright * (1.5 - up) + 0.2 * rnd.rand(), path(up, end, rnd.uniform(0.35, 0.65), rnd.uniform(0.6, 1.0)),
                              rnd.choice([1.8, 2.1, 2.4, 2.8, 3.2, 3.7]) if bright else rnd.uniform(1.8, 3.0), rnd.uniform(0.85, 1.0) if bright else rnd.uniform(0.25, 0.5), None, free))
    a = a.astype(float)
    a[crown & stay] = 0                                       # between the locks, the dark of deep hair
    body = crown & stay
    if bent is not None:
        on = crown & (bent[..., 3] > 0)
        a[on] = bent[..., :3][on]
        body |= on
        body &= ~((np.max(a, 2) < 45) & grow(~(m | body), 1) & above)   # its edge: the black between curls let go where it reaches the outside
        body = (body & grow(shrink(body | m, 2), 2)) | (body & ~above)   # and evened: no spikes
    else:                                                      # without the bending tool: drawn
        for _, pts, wide, glow_, end_lit, where in sorted(locks, key=lambda l: l[0]):
            lock(a, body, ramp, pts, wide, rnd.uniform(3.5, 7.0, 40) * wide, rnd, glow_, end_lit, where, bend=1.1 * wide)
    m |= body
    if bent is not None:
        m &= ~(above & ~grow(shrink(m, 1), 1))                 # no specks standing off its edge
    # nothing loose: spurs a pixel or two wide trimmed off her hair, the
    # pinholes in her closed, and only she herself kept
    hairy = hairlike(a) | (np.max(a, 2) < 45)
    m &= ~(hairy & ~grow(shrink(m, 1), 1) & (yy < 300) & (xx >= 96) & ~((xx >= 194) & (xx < 217) & (yy >= 200)))   # not her glove's, not her gun's
    m &= ~(hairy & ~grow(shrink(m, 2), 2) & (xx >= 224) & (yy < 240))   # and the wisps flying off her right
    pin = fill_holes(m) & ~m
    for c in pieces(pin):
        if len(c) <= 6:
            ys, xs = map(list, zip(*c))
            m[ys, xs] = True
            a = inpaint(a, pin & m, known=m & ~pin)
    m &= ~((xx >= 225) & (yy < 204))                           # the stub of a curl that flew off her, over the table's lettering
    edge = grow(m & grow(crown, 3) & (np.max(a, 2) > 60), 1) & ~m   # her black line, where a curl ends against nothing
    a[edge] = 0
    m |= edge
    big = max(pieces(m), key=len)
    ys, xs = map(list, zip(*big))
    m = np.zeros_like(m)
    m[ys, xs] = True
    return a, m


def title_cyborgirl(cx, top, tmp):
    """CYBORGIRL: the table's own labels are cyan (Sync & Reboot, Ice Breaker)."""
    defs = [
        '<linearGradient id="neon" x1="0" y1="0" x2="0" y2="1">' + ''.join(
            f'<stop offset="{o}" stop-color="{c}"/>' for o, c in
            [(0, '#e8ffff'), (0.45, '#40f4ff'), (0.55, '#00b8e0'), (1, '#9cfcff')]) + '</linearGradient>',
        '<filter id="glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="18"/></filter>',
        '<filter id="soft" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>',
    ]
    s1 = 0.95
    d1 = word('CYBOR', cx - width('CYBOR', s1) / 2, top, s1, s1)
    d2 = word('GIRL', cx - width('GIRL', s1) / 2, top + 140 * s1 + 34, s1, s1)
    body = []
    for d in (d1, d2):
        body += [f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#00e8ff" stroke-width="28" stroke-linejoin="round" filter="url(#glow)" opacity="0.85"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="#000" opacity="0.6" transform="translate(10,14)" filter="url(#soft)"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#001820" stroke-width="16" stroke-linejoin="round"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#0090b0" stroke-width="7" stroke-linejoin="round"/>',
                 f'<path d="{d}" fill-rule="evenodd" fill="url(#neon)"/>']
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
           f'<defs>{"".join(defs)}</defs>{"".join(body)}</svg>')
    return svg_render(svg, tmp)


def table9(page, tmp):
    """The heroine, head to chest, at 6x, filling the height on the left; her
    name in the table's cyan on the right, and its KERNEL PANIC! sign."""
    P = 6
    girl = cyborgirl(page, tmp)
    sign = (page[4:31, 4:65].astype(int), np.ones((27, 61), bool))       # KERNEL PANIC!, a sign: all of it
    canvas = backdrop(page, [((20, 140), girl[1])], (0, 120, 320, 394), 6, 120)
    place(canvas, *girl, -40, 0, P, rim=(120, 220, 255))
    place(canvas, *sign, 1600 - sign[1].shape[1] * P // 2, 700, P, rim=(255, 90, 60))
    canvas.alpha_composite(title_cyborgirl(1600, 150, tmp))
    return canvas.convert('RGB')



# ---- table 10: Pangaea ----------------------------------------------------------------------

def t_rex(page):
    """The T. rex's head, its jaws open, and its neck down to the message
    panel. It is the jungle's own greens, so its outline is traced (page
    points, round it at the black of its edge); the jungle seen between its
    jaws is left out."""
    x0, y0, x1, y1 = 58, 200, 200, 288
    a = page[y0:y1, x0:x1].astype(int).copy()
    outline = [(64, 236), (65, 232), (68, 228), (72, 225), (78, 223), (86, 222), (95, 220), (103, 217), (110, 214), (117, 213),
               (126, 213), (136, 213), (146, 213), (153, 213.5), (157, 215), (161, 218), (164, 222), (166, 228), (167, 234), (168, 241), (170, 246),
               (174, 254), (178, 262), (181, 272), (183, 288), (143, 288), (141, 283), (137, 279.5), (128, 279.5), (118, 280),
               (108, 281), (98, 282.5), (88, 283.5), (80, 283), (76, 279), (74.5, 272), (75.5, 266), (82, 263), (92, 262),
               (100, 260), (105, 254), (107, 250), (100, 248), (90, 247), (80, 247), (70, 246), (64, 244)]
    poly = polygon(a.shape[:2], (x0, y0), outline)
    # the traced line is only near: at its edge the jungle's dark greens are
    # left behind, and only the rex's own lit greens, its reds and its teeth
    # kept, out from where it is surely the rex; then its edge evened, no
    # spurs or notches a pixel wide
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = a @ np.array([0.30, 0.59, 0.11])
    red = (r > g + 40) & (r > 50)
    own = (g >= 56) | red | ((np.max(a, 2) - np.min(a, 2) < 20) & (lum > 80))
    core = shrink(poly, 3)
    m = flood(core | (grow(poly, 1) & own), tuple(np.argwhere(core)[0]))
    m = grow(shrink(shrink(grow(m, 1), 1), 1), 1) | core
    yy, xx = np.mgrid[y0:y1, x0:x1]
    # over its skull and down its neck the jungle's leaves are as green as it
    # is: there the traced line holds
    top = np.interp(xx, [64, 66, 69, 73, 78, 90, 100, 108, 116, 126, 150, 156], [233, 229.5, 226.5, 224, 222.5, 221, 218.5, 216, 213.5, 213.5, 213.5, 214.5])
    skull = (xx >= 64) & (xx < 156) & (yy < 232)
    m = (m & ~skull) | (skull & poly & (yy >= top))
    m &= ~((yy >= 244) & (xx >= 166) & ~poly)
    # its teeth: each column of the jaw kept as far as the teeth near it
    # reach (the dark between them is its mouth), and no further
    tooth = (np.max(a, 2) - np.min(a, 2) < 30) & (lum > 70)
    upper = (yy >= 236) & (yy < 252) & (xx < 114) & poly
    lower = (yy >= 246) & (yy < 284) & (xx < 114) & poly & ~upper
    for c in range(a.shape[1]):
        near = slice(max(0, c - 2), c + 3)
        tu = np.nonzero((upper & tooth)[:, near].any(1))[0]
        col = upper[:, c].copy()
        if len(tu):
            col[tu.max() + 1:] = False
        m[upper[:, c], c] = col[upper[:, c]]
        tl = np.nonzero((lower & tooth)[:, near].any(1))[0]
        col = lower[:, c].copy()
        if len(tl):
            col[:tl.min()] = False
        keep = col | (lower[:, c] & (own[:, c] & ~tooth[:, c]) & m[:, c])
        m[lower[:, c], c] = keep[lower[:, c]]
    return a, m


def roundel(page, cx, cy):
    """One of the table's dinosaur roundels, centred at (cx, cy) (to a half
    pixel): its grey disc, the dinosaur on it and its black ring.
    -> ((x, y), (pixels, mask))"""
    x0, y0 = int(round(cx)) - 10, int(round(cy)) - 10
    a = page[y0:y0 + 21, x0:x0 + 21].astype(int)
    yy, xx = np.mgrid[y0:y0 + 21, x0:x0 + 21]
    m = np.hypot(yy - cy, xx - cx) <= 9.9
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m &= (np.max(a, 2) - np.min(a, 2) < 24) | (np.hypot(yy - cy, xx - cx) < 8.5)   # not the floor's colour at its edge
    return (x0, y0), (a, m)


def title_pangaea(cx, top, tmp):
    """PANGAEA: the table shows no name on its playfield. Its sunset in the
    letters, yellow to the red of the sky's foot, rimmed in the maroon of its
    mountains, glowing like the volcano."""
    defs = [
        '<linearGradient id="sun" x1="0" y1="0" x2="0" y2="1">' + ''.join(
            f'<stop offset="{o}" stop-color="{c}"/>' for o, c in
            [(0, '#fff6b0'), (0.3, '#ffd23c'), (0.55, '#ff9a1c'), (0.8, '#e2480c'), (1, '#a01808')]) + '</linearGradient>',
        '<filter id="glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="18"/></filter>',
        '<filter id="soft" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>',
    ]
    s1 = 0.92
    d = word('PANGAEA', cx - width('PANGAEA', s1) / 2, top, s1, s1 * 1.15)
    body = [f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#ff6a10" stroke-width="30" stroke-linejoin="round" filter="url(#glow)" opacity="0.8"/>',
            f'<path d="{d}" fill-rule="evenodd" fill="#000" opacity="0.6" transform="translate(10,14)" filter="url(#soft)"/>',
            f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#2a0010" stroke-width="18" stroke-linejoin="round"/>',
            f'<path d="{d}" fill-rule="evenodd" fill="none" stroke="#7a0c20" stroke-width="8" stroke-linejoin="round"/>',
            f'<path d="{d}" fill-rule="evenodd" fill="url(#sun)"/>']
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
           f'<defs>{"".join(defs)}</defs>{"".join(body)}</svg>')
    return svg_render(svg, tmp)


def table10(page, tmp):
    """The T. rex, jaws open, on the right at 8x, roaring across at the name;
    under the name the table's five dinosaur roundels, and the egg hatching
    on its sky. Behind, its sunset, mountains and jungle."""
    P = 8
    rex = t_rex(page)

    def sky(r, g, b):
        return (r > g + 25) & (r > b + 25)
    egg = cut(page, (168, 95, 192, 119), seed=(178, 106), floor=sky, reach=1)
    rounds = [roundel(page, x, y) for x, y in ((55.5, 115.5), (145.3, 130.7), (210.7, 104.0), (244.2, 177.7), (56.2, 196.2))]
    canvas = backdrop(page, [((58, 200), rex[1]), ((168, 95), egg[1])] + [(o, rm[1]) for o, rm in rounds], (0, 110, 320, 290), 6, 0)
    place(canvas, *rex, W - rex[1].shape[1] * P + 8 * (200 - 190), H - rex[1].shape[0] * P, P, rim=(255, 120, 40))
    canvas.alpha_composite(title_pangaea(470, 110, tmp))
    Q = 6
    xs = 470 - (5 * 21 * Q + 4 * 30) // 2
    for k, (_, rd) in enumerate(rounds):
        place(canvas, *rd, xs + k * (21 * Q + 30), 420, Q, rim=(255, 150, 60))
    place(canvas, *egg, 470 - egg[1].shape[1] * 10 // 2, 640, 10, rim=(140, 255, 120))
    return canvas.convert('RGB')


# ---- table 11: Space Journey ----------------------------------------------------------------

def space_station(page):
    """The station, by its slate greys out from its hull. The table's plates
    over it (VENUS, MERCURY) are filled from the hull round them, its top
    sphere rounded off under the ramp, and the asteroid beside it left out.
    The plate over its foot (JUPITER) is left open: the name covers it."""
    x0, y0, x1, y1 = 95, 128, 215, 278
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    slate = (r >= 0x18) & (b > r + 6) & (b < r + 60) & (g >= r - 4) & (g <= b)
    slate &= ~((xx >= 198) & (yy >= 226))                     # an asteroid
    m = flood(slate, (190 - y0, 160 - x0))
    plates = ((xx >= 146) & (xx < 187) & (yy >= 204) & (yy < 218)) | ((xx >= 128) & (xx < 166) & (yy >= 217) & (yy < 230))
    sphere = (np.hypot(xx - 197, yy - 143.5) <= 9.5) & (yy < 138)
    # under the plates: each row of the hull carried on from where it shows
    # beside them (its panels and its dark underside run across the station)
    for y in range(a.shape[0]):
        row = np.nonzero(plates[y] & ~m[y])[0]
        if len(row):
            src = row.max() + 1
            while src < a.shape[1] and not m[y, src]:
                src += 1
            if src < a.shape[1]:
                a[y, row] = a[y, src]
                m[y, row] = True
    fix = (sphere | (shrink(grow(m, 2), 2) & (yy < 254))) & ~m
    m |= fix
    a = inpaint(a, fix, known=m & ~fix)
    return a, m


def space_logo(page):
    """SPACE JOURNEY, the table's own name: its blue letters, their dark
    sides, and JOURNEY's grey under them."""
    x0, y0, x1, y1 = 66, 268, 236, 324
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    blue = (b >= 0x55) & (b > r + 0x30) & (r >= 0x08) & (yy < 308) & (xx < 229)   # not the slingshot's line by the E
    m = np.zeros(blue.shape, bool)
    for c in pieces(blue):
        if len(c) >= 150:
            ys, xs = map(list, zip(*c))
            m[ys, xs] = True
    grey = (np.abs(r - g) < 0x20) & (b > r) & (b < r + 0x40) & (r >= 0x40) & (xx >= 118) & (xx < 188) & (yy >= 308) & (yy < 322)
    m |= keep_big(grey, 4)
    m |= shrink(grow(m, 1), 1) & (yy >= 308)                 # JOURNEY's dark between its strokes' pixels
    return a, m


def planet(page, cx, cy, rx, ry):
    """One of the table's purple planets (its bumpers): the ellipse of it,
    the rail and ramp crossing it filled from its own purples."""
    x0, y0 = int(cx - rx) - 1, int(cy - ry) - 1
    x1, y1 = int(cx + rx) + 2, int(cy + ry) + 2
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    m = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0
    purple = (b > g + 25) & (r > g + 10) & (np.max(a, 2) > 70)
    rim = m & ~shrink(m, 2)
    over = m & ~purple & ~(rim & (np.max(a, 2) < 70) & (b >= r))   # its own dark edge stays
    a = inpaint(a, over, known=m & ~over)
    return (x0, y0), (a, m)


def stars(canvas, n, seed, px=6):
    """A field of stars, square as the table's pixels are, some with a cross of light."""
    rnd = np.random.RandomState(seed)
    d = ImageDraw.Draw(canvas)
    for _ in range(n):
        x, y = rnd.randint(0, W // px) * px, rnd.randint(0, H // px) * px
        v = int(rnd.choice([90, 130, 170, 220, 255], p=[0.35, 0.25, 0.2, 0.12, 0.08]))
        tint = rnd.choice(3)
        col = (v, v, min(255, v + 30)) if tint == 0 else (min(255, v + 20), v, min(255, v + 40)) if tint == 1 else (v, v, v)
        d.rectangle([x, y, x + px - 1, y + px - 1], fill=col + (255,))
        if v == 255:
            for k in (1, 2):
                c2 = tuple(int(c * (0.6 if k == 1 else 0.3)) for c in col) + (255,)
                for dx, dy in ((k, 0), (-k, 0), (0, k), (0, -k)):
                    d.rectangle([x + dx * px, y + dy * px, x + dx * px + px - 1, y + dy * px + px - 1], fill=c2)


def table11(page, tmp):
    """The space station at the top at 6x, the table's own SPACE JOURNEY
    across its foot as on the table, and two of its purple planets either
    side, in the deep blue round the station with stars."""
    P = 6
    st = space_station(page)
    logo = space_logo(page)
    p1 = planet(page, 63, 146.5, 19, 16.8)
    p2 = planet(page, 74, 203.5, 19, 15.8)
    canvas = backdrop(page, [((95, 128), st[1]), ((66, 268), logo[1])], (80, 150, 240, 240), 12, 0)
    canvas.alpha_composite(Image.new('RGBA', (W, H), (6, 8, 36, 120)))   # deeper: its plates out of focus behind are only colour
    stars(canvas, 260, 11)
    sw = st[1].shape[1] * P
    place(canvas, *st, (W - sw) // 2 - 40, 0, P, rim=(70, 90, 200))
    place(canvas, *p1[1], 150, 330, P, rim=(200, 140, 255))
    place(canvas, *p2[1], W - 150 - p2[1][1].shape[1] * P, 520, P, rim=(200, 140, 255))
    lw = logo[1].shape[1] * P
    place(canvas, *logo, (W - lw) // 2, 730, P, rim=(110, 120, 255))
    return canvas.convert('RGB')


# ---- table 12: Toy Factory ------------------------------------------------------------------

TOY_FLOOR = [(0x38, 0x10, 0x50), (0x30, 0x08, 0x40), (0x44, 0x18, 0x5d), (0x28, 0x04, 0x34)]


def toy_floor(r, g, b):
    """The factory's purple floor: its four exact colours."""
    f = np.zeros(r.shape, bool)
    for c in TOY_FLOOR:
        f |= (r == c[0]) & (g == c[1]) & (b == c[2])
    return f


def exact(a, colours):
    """Where a is one of these colours (0xRRGGBB)."""
    f = np.zeros(a.shape[:2], bool)
    for c in colours:
        f |= (a[..., 0] == c >> 16) & (a[..., 1] == (c >> 8) & 255) & (a[..., 2] == c & 255)
    return f


def toy_train(page):
    """The green toy train with its smoke and its teddy driver. Three wire
    rails and a gate's bar cross its cab: they are filled from the cab round
    them. The ball guide under it and the floor's lit bricks are left out."""
    x0, y0, x1, y1 = 50, 132, 162, 250
    a = page[y0:y1, x0:x1].astype(int).copy()
    yy, xx = np.mgrid[y0:y1, x0:x1]
    rail = exact(a, [0xaa9585, 0xc2baca, 0x9191a1, 0xbebede, 0x8d6530, 0x997555, 0x797981, 0xa5a5be, 0xc6d2e6, 0x5d5d65, 0x444444, 0x282828])
    rail |= exact(a, [0x7d3c00, 0x5d300c, 0x55180c, 0x552808, 0x4c2004]) & (xx < 80)   # its brown underside
    rail = (rail | (grow(rail, 2) & (np.max(a, 2) < 24))) & (xx < 91)
    lit = exact(a, [0xffa500, 0xce6d08, 0xe68504]) | (exact(a, [0x000000]) & grow(exact(a, [0xffa500, 0xce6d08, 0xe68504]), 1))   # the lane's lit arrows
    drop = lit | (xx < 52) | ((xx >= 140) & (yy < 186)) | ((xx >= 150) & (yy >= 186))    # the ramp, the shelf
    drop |= (xx >= 88) & (xx < 107) & (yy >= 166) & (yy < 182)                     # a lit brick
    drop |= (xx < 122) & (yy >= 226) & ((a[..., 2] > a[..., 0] + 20) | rail)       # the ball guide under it
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    drop |= (yy >= 224) & (r > b + 20) & (r >= g)                                 # the wooden track, in pieces under the guide
    drop |= (yy >= 222) & (xx < 92) & (np.max(a, 2) < 30)
    drop |= ((xx < 89) & (yy < 172)) | ((r > g + 60) & (b > g + 60))              # the G target, the pink ramp
    drop |= (xx < 92) & (yy < 197) & (np.max(a, 2) < 24)                         # a rail's shadow on the floor
    fl = toy_floor(r, g, b)
    cand = ~fl & ~rail & ~drop
    m = flood(cand, (200 - y0, 120 - x0))
    for c in pieces(cand & ~m):
        ys, xs = map(list, zip(*c))
        if len(c) >= 6 and grow(m, 2)[ys, xs].any():
            m[ys, xs] = True
    # its cab goes on under three rails at once: it ends at the first, along
    # the rail's curve, with the black edge all its parts have
    back = np.interp(yy, [175, 185, 200, 210, 220, 230], [84, 89, 88, 85, 80, 76])
    m &= xx >= back
    m &= grow(m & (np.max(a, 2) >= 24), 1)                  # no black left loose past it
    m = keep_big(m, 30)
    edge = m & ~shrink(m, 1) & (xx < back + 1.5) & (yy >= 186) & (yy < 228)
    a[edge] = 0
    across = shrink(grow(m, 3), 3) & rail & ~m & (yy >= 192) & (yy < 228) & (xx >= back)
    a = inpaint(a, across, known=m)
    m |= across
    return a, m


def toy_title(page):
    """TOY FACTORY, the table's own: T, O and Y riding its conveyor, FACTORY
    in its bricks under it. The guides at either end are left out."""
    x0, y0, x1, y1 = 86, 281, 228, 338
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    claw = (yy < 282) & ((b > r + 15) | ((np.max(a, 2) - np.min(a, 2) < 30) & (np.max(a, 2) > 90)))
    claw |= grow(claw, 1) & (yy < 281) & (np.max(a, 2) < 30)
    arrow = (yy < 282) & (r > g + 40) & (b < 40) & (r < 0xc0)                     # the dark red lane arrows
    arrow |= grow(arrow, 1) & (yy < 282) & (np.max(a, 2) < 40)
    duck = grow((r > 150) & (g > 120) & (b < 60) & (yy < 276), 3)
    arrow |= (yy >= 270) & (yy < 282) & ((np.max(a, 2) < 30) | exact(a, [0x280000])) & ~duck            # the unlit arrows: only their outlines show
    claw |= (r > g + 60) & (b > g + 60)                                           # its pink joints
    feet = (r > 180) & (g > 60) & (g < 180) & (b < 50) & (yy < 282) & (xx < 135)   # (no duck under the first claw)
    drop = claw | arrow | feet | (xx >= 222) | ((xx < 95) & (yy >= 310)) | ((xx >= 219) & (yy >= 318))
    drop |= (yy >= 327) & (xx >= 146) & (xx < 172) & (g > r)
    drop |= (r > g + 50) & (b > g + 50) & (yy >= 316)                            # the slingshots' pink
    m = keep_big(~toy_floor(r, g, b) & ~drop, 6)
    for c in pieces(fill_holes(m) & ~m):                       # a duck's eye
        if len(c) <= 4:
            m[tuple(map(list, zip(*c)))] = True
    return a, m


def toy_shelf(page):
    """The toy shelf: a ball, a teddy, a sword, a game pad, a robot."""
    x0, y0, x1, y1 = 154, 190, 232, 238
    a = page[y0:y1, x0:x1].astype(int).copy()
    yy, xx = np.mgrid[y0:y1, x0:x1]
    m = flood(~toy_floor(a[..., 0], a[..., 1], a[..., 2]) & (xx < 226) & ~((xx < 162) & (yy < 194)), (212 - y0, 190 - x0))
    return a, fill_holes(m)


def toy_worm(page):
    """The worm in its elf hat, out of the toy box at the foot of the table."""
    x0, y0, x1, y1 = 136, 328, 180, 376
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    drop = ((xx >= 164) & (yy >= 358)) | (yy < 333) | ((b > r + 30) & (yy >= 355))   # the bricks round it, the lit one by it
    drop |= (yy < 338) & ((xx < 150) | (xx >= 170))                                 # FACTORY's last bricks over it
    m = flood(~toy_floor(r, g, b) & ~drop, (350 - y0, 160 - x0))
    return a, fill_holes(m)


def table12(page, tmp):
    """The toy train on the left at 7x, puffing; the toy shelf on the right;
    the table's own TOY FACTORY conveyor with its ducks across the foot."""
    train = toy_train(page)
    title = toy_title(page)
    shelf = toy_shelf(page)
    worm = toy_worm(page)
    canvas = backdrop(page, [((50, 132), train[1]), ((86, 281), title[1]), ((154, 190), shelf[1]), ((136, 328), worm[1])], (0, 120, 320, 300), 6, 0)
    place(canvas, *train, 0, 40, 7, rim=(140, 255, 90))
    place(canvas, *shelf, W - 80 - shelf[1].shape[1] * 7, 70, 7, rim=(255, 200, 120))
    place(canvas, *worm, 690, 330, 7, rim=(255, 120, 150))
    tw = title[1].shape[1] * 7
    place(canvas, *title, W - 40 - tw, H - title[1].shape[0] * 7 - 30, 7, rim=(255, 220, 120))
    return canvas.convert('RGB')


# ---- table 13: African Safari ---------------------------------------------------------------

def lion(page):
    """The lion, roaring, from its mane to its chin, right of the lane's CAT
    letters and above the table's name. Its edge is where the jungle's
    greens begin; the SNAKE PIT and MYSTERY lettering by its mane is left
    out. Left and bottom it runs off the picture."""
    x0, y0, x1, y1 = 76, 194, 228, 305
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    jungle = (g > r + 8) | ((np.max(a, 2) < 40) & (g > r))      # (its mouth's black is its own)
    lettering = (yy < 207) & (((r > 180) & (g > 180) & (b < 90)) | ((xx >= 172) & (r > g + 60)))   # SNAKE PIT, MYSTERY
    lettering = grow(lettering, 1) & (yy < 208) & ((np.max(a, 2) < 60) | lettering)
    light = (xx >= 222) & (r > g + 60)                                               # a red light by its jaw
    lettering |= (xx < 88) & (yy < 208) & (np.max(a, 2) < 60)                        # SNAKE PIT's S's black
    m = flood(~jungle & ~lettering & ~light, (250 - y0, 150 - x0))
    m = keep_big(shrink(grow(m, 1), 1) & m | shrink(m, 1), 200) | (m & grow(shrink(m, 1), 1))
    m = keep_big(m, 200)
    specks = fill_holes(m) & ~m                                # the jungle seen through its mane: filled from the mane
    a = inpaint(a, specks, known=m)
    m |= specks
    for _ in range(2):                                         # no one-pixel spurs on its edge
        n_ = sum(np.roll(np.roll(m, dy, 0), dx, 1) for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        m &= ~((n_ <= 1) & (yy > y0) & (xx > x0))
    return a, m


def safari_logo(page):
    """AFRICAN SAFARI, the table's own: its yellow letters, their olive shade
    and their black, off the lion's chest; the ball resting by it left out."""
    x0, y0, x1, y1 = 92, 302, 210, 362
    a = page[y0:y1, x0:x1].astype(int).copy()
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yy, xx = np.mgrid[y0:y1, x0:x1]
    yellow = (r > 150) & (g > 150) & (b < 90)
    letter = ((np.abs(r - g) < 30) & (b < 0.5 * np.maximum(r, 1)) & (r > 70)) | (np.max(a, 2) < 45)
    letter &= ~((g > r + 8) & ~yellow)                                                # the jungle at its end
    # the ball resting on the N's foot: the N's right stem carried on down
    # from above it, its foot drawn as its left stem's is, and its black
    def put(y, x, src_y, src_x):
        a[y - y0, x - x0] = page[src_y, src_x]
    for y in range(329, 337):
        for x in range(196, 209):
            a[y - y0, x - x0] = 0                              # inside and round the N: black
    for y in range(329, 332):                                  # its diagonal, the last of it, into the stem
        for k in range(5):
            put(y, 198 + (y - 328) // 2 + k, 328, 198 + k)
    for y in range(329, 332):                                  # its right stem
        for x in range(201, 205):
            put(y, x, 328, x)
    for y in range(332, 337):                                  # its foot, as the left stem's (10 to its left)
        for x in range(199, 206):
            c = page[y, x - 10].astype(int)
            if (abs(int(c[0]) - int(c[1])) < 30 and c[2] < 0.5 * max(int(c[0]), 1) and c[0] > 70) or max(c) < 45:
                put(y, x, y, x - 10)
    letter[(yy >= 329) & (yy < 337) & (xx >= 196) & (xx < 209)] = True
    letter &= ~((xx >= 209) & (yy >= 326))                                            # the ball itself
    letter &= ~((xx >= 196) & (yy >= 337) & (yy < 344) & (np.abs(r - g) < 20) & (np.abs(g - b) < 20) & (np.max(a, 2) >= 45))
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    yellow = (r > 150) & (g > 150) & (b < 90)
    m = letter & grow(yellow, 3)
    m = keep_big(m, 20)
    m |= fill_holes(m) & (np.max(a, 2) < 45)
    return a, m


def table13(page, tmp):
    """The lion roaring, at 8x, filling the left and running off the foot;
    the table's own AFRICAN SAFARI on the right, under its sky."""
    P = 8
    li = lion(page)
    logo = safari_logo(page)
    canvas = backdrop(page, [((76, 194), li[1]), ((92, 302), logo[1])], (0, 20, 320, 200), 6, 0)
    canvas.alpha_composite(Image.new('RGBA', (W, H), (40, 18, 0, 110)))   # dusk: the rails out of focus behind are only colour
    place(canvas, *li, 0, H - li[1].shape[0] * P, P, rim=(255, 190, 90))
    lw = logo[1].shape[1] * 6
    place(canvas, *logo, W - 60 - lw, 150, 6, rim=(255, 230, 80))
    return canvas.convert('RGB')

ART = {1: table1, 2: table2, 3: table3, 4: table4, 5: table5, 6: table6, 7: table7, 8: table8, 9: table9, 10: table10, 11: table11, 12: table12, 13: table13}


def table_page(n, tmp):
    """Table n's playfield page, as --cabinet shows it once the table is up."""
    keys, up, _ = conformance.table_keys(n)
    code, log = conformance.run(tmp, (up + 5000) / 1000, keys, {'page': up + 4500}, ['--cabinet'])
    path = os.path.join(tmp, 'page.bmp')
    if code or not os.path.exists(path):
        sys.exit(f'table {n}: the run failed ({tmp}/run.log)')
    img = np.array(Image.open(path).convert('RGB'))
    if img.shape[1] != 320 or img.shape[0] < 390:
        sys.exit(f'table {n}: {path} is not its page ({img.shape[1]}x{img.shape[0]})')
    return img


def main():
    tables = [int(t) for t in sys.argv[1:]] or sorted(ART)
    if not os.path.exists(conformance.EXE):
        sys.exit(f'no build at {conformance.EXE}: build first (README)')
    os.makedirs(OUT, exist_ok=True)
    for n in tables:
        if n not in ART:
            print(f'table {n}: no art here yet')
            continue
        tmp = os.path.join(ROOT, 'work', 'backbox', f'make{n}')
        os.makedirs(tmp, exist_ok=True)
        out = os.path.join(OUT, f'table{n}.png')
        ART[n](table_page(n, tmp), tmp).save(out)
        print(f'table {n}: {os.path.relpath(out, ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
