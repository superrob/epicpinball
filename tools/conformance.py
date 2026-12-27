#!/usr/bin/env python3
"""
conformance.py - does the recompiled Epic Pinball still do what the original does?

    py tools/conformance.py              # run every scenario (needs original/ and a build)
    py tools/conformance.py --update     # accept the current count as the baseline
    py tools/conformance.py --keep       # leave each run's frames, sound and logs in work/conformance/

What the runs write is held in memory and dropped at the end, where the system
has a folder for that (Linux's /dev/shm) with room enough; otherwise, or with
--keep, it goes to work/conformance/.

There is no reference build to diff against frame by frame (the original runs
only under DOSBox), so the ground truth is behaviour the original visibly has:
PINBALL.EXE boots to its menu, hands each table to the right EXE, the table
draws its playfield and scoreboard, scrolls as the ball moves, plays music and
effects through the Sound Blaster, and nothing ever lands on an address with
no lifted code. Each scenario drives the game headless with scripted keys and
checks those things. See docs/conformance.md.

The game data is not redistributable, so on a machine without it (CI) every
scenario is reported as SKIP and the run passes. A count below the committed
baseline (tests/conformance_baseline.json) fails, so a regression cannot land
quietly; --update records a new, higher figure.
"""
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(ROOT, 'tests', 'conformance_baseline.json')
BUILD = 'build-macos' if sys.platform == 'darwin' else 'build-linux'   # not on Windows: build/
EXE = os.environ.get('EPIC_EXE') or (os.path.join(ROOT, 'build', 'Release', 'epicpinball.exe') if os.name == 'nt'
                                     else os.path.join(ROOT, BUILD, 'epicpinball'))
DATA = os.path.join(ROOT, 'original')
TABLES = 13


def pixels(path):
    """The runtime's own PNGs (src/png.c): 8 bits RGB, rows unfiltered. -> (w, h, its pixels top
    row first, four bytes each: blue, green, red, 0)"""
    d = open(path, 'rb').read()
    w, h, depth, kind = struct.unpack_from('>IIBB', d, 16)
    at, packed = 8, []
    while at < len(d):
        n, name = struct.unpack_from('>I4s', d, at)
        if name == b'IDAT':
            packed.append(d[at + 8:at + 8 + n])
        at += 12 + n
    raw = zlib.decompress(b''.join(packed))
    row = 1 + 3 * w
    if d[:8] != b'\x89PNG\r\n\x1a\n' or (depth, kind) != (8, 2) or len(raw) != row * h or any(raw[::row]):
        raise ValueError(f'{path}: not a picture of the runtime\'s own')
    rgb = b''.join(raw[y * row + 1:(y + 1) * row] for y in range(h))
    bgrx = bytearray(w * h * 4)
    bgrx[0::4], bgrx[1::4], bgrx[2::4] = rgb[2::3], rgb[1::3], rgb[0::3]
    return w, h, bytes(bgrx)


def read_png(path):
    """-> (w, h, list of 0xRRGGBB)"""
    w, h, px = pixels(path)
    return w, h, list(struct.unpack(f'<{w * h}I', px))


def rows(img, y0, y1):
    w, h, px = img
    return px[y0 * w:min(y1, h) * w]


def bright(px, level=120):
    return sum(1 for p in px if max(p >> 16, (p >> 8) & 255, p & 255) > level)


def wav_rms(path):
    d = open(path, 'rb').read()
    n = (len(d) - 44) // 2
    if n <= 0:
        return 0.0
    s = struct.unpack_from(f'<{n}h', d, 44)
    sub = s[::max(1, n // 200000)]
    return (sum(v * v for v in sub) / len(sub)) ** 0.5


MENU_MS = 22000          # the menu is up: the notice (7 s) and the intro (13 s) are over
PLAY_MS = 30000          # of play after the table is up


def table_keys(n):
    """PINBALL's menu to table n, then a game (tools/discover.py plays the
    same script). BEGIN, n-1 short DOWNs (a held key auto-repeats),
    ENTER on the table, ENTER on PLAY GAME; on the table SPACE starts a game,
    then a long SPACE (the plunger) every 6 s -- each new ball waits in the
    lane for it -- with both flippers in between.
    -> (keys, ms the table is up, ms to run for)"""
    keys, t = [f'{MENU_MS}:ENTER'], MENU_MS + 2000        # the list takes a second to form
    for _ in range(n - 1):
        keys.append(f'{t}:DOWN+40')
        t += 500
    keys += [f'{t}:ENTER', f'{t + 2000}:ENTER']
    p = t + 9700                  # the menu fades out for 1.5 s, then 6.2 s of table intro
    keys.append(f'{p}:SPACE')
    end = p + PLAY_MS
    f = p + 2000
    while f < end - 3000:
        keys.append(f'{f}:SPACE+1500')
        for k in range(2):
            keys += [f'{f + 2000 + 1700 * k}:LSHIFT+150', f'{f + 2700 + 1700 * k}:RSHIFT+150']
        f += 6000
    return ','.join(keys), p, end


SETUP_CARDS = 8           # No Sound, PC Speaker, Gravis, PAS, SB, SB16, SB clone, SB Pro


def setup_keys(seq):
    """SETUP.EXE (--setup), a key at a time: Enter on the language first,
    then `seq`. A screen takes about a second to draw (its menus read their
    texts from SETUP.EXE); a step within one, a third of that.
    -> (keys, ms to run for)"""
    keys, t = [], 1500
    for k in ['ENTER'] + list(seq):
        keys.append(f'{t}:{k}')
        t += 300 if k in ('DOWN', 'UP') else 1200
    return ','.join(keys), t + 2000


def setup_walks():
    """Every branch of SETUP's menus, each a key script ending in Exit and
    Save (tools/discover.py lifts what they reach; each saved card then
    starts PINBALL). The main menu: Select Sound Card, Select Language,
    Instructions, Exit and Save; a card's menus (Yes/No on its BLASTER
    settings, port, IRQs, DMAs, quality) default to their first or current
    item, and DOWN x9 takes any of them to its last.
    -> {name: [keys]}"""
    w = {}
    for card in range(SETUP_CARDS):
        pick = ['ENTER'] + ['DOWN'] * card + ['ENTER']
        w[f'card{card}'] = pick + ['ENTER'] * 7
        for menu in range(6):
            seq = []
            for j in range(7):
                seq += (['DOWN'] * 9 if j == menu else []) + ['ENTER']
            w[f'card{card}_menu{menu}_last'] = pick + seq
    for lang in range(4):                 # each language, then Instructions: HELPME, its every page
        w[f'lang{lang}'] = ['DOWN', 'ENTER'] + ['DOWN'] * lang + ['ENTER', 'DOWN', 'DOWN', 'ENTER',
                           'ENTER', 'PAGEDOWN', 'P', 'ESC', 'ESC', 'ENTER', 'DOWN', 'ENTER']
    # Instructions after a card is set up: SETUP's heap is larger then, and
    # HELPME must still load where it was lifted (src/dos.c, SETUP_CHILD_SEG)
    w['card5_then_helpme'] = ['ENTER'] + ['DOWN'] * 5 + ['ENTER', 'ENTER', 'ENTER', 'UP', 'ENTER',
                                                    'ENTER', 'ESC', 'ESC', 'ENTER', 'DOWN', 'ENTER']
    for doc in range(6):                  # HELPME's every entry, 1-5 and Exit
        w[f'helpme{doc}'] = ['DOWN', 'DOWN', 'ENTER'] + ['DOWN'] * doc + ['ENTER', 'PAGEDOWN', 'DOWN', 'UP',
                            'ESC', 'ESC', 'ENTER', 'DOWN', 'ENTER']
    return w


def run(out, seconds, keys, shots, extra=(), env=None, cwd=None):
    save = os.path.join(out, 'save')
    os.makedirs(save, exist_ok=True)
    cmd = [EXE, '--headless', '--trace', '--seconds', str(seconds), '--save', save,
           '--data', DATA, '--wav', os.path.join(out, 'audio.wav')]
    cmd += list(extra)
    if keys:
        cmd += ['--keys', keys]
    if shots:
        cmd += ['--shot-at', ','.join(f'{ms}:{os.path.join(out, n + ".png")}'     # in time order
                                      for n, ms in sorted(shots.items(), key=lambda kv: kv[1]))]
    try:
        p = subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, timeout=300,
                           env=dict(os.environ, **env) if env else None)
        log, code = p.stderr.decode('latin-1'), p.returncode
    except subprocess.TimeoutExpired as e:
        log, code = (e.stderr or b'').decode('latin-1') + '\n[timeout]', -1
    open(os.path.join(out, 'run.log'), 'w', encoding='latin-1').write(log)
    return code, log


def misses(log):
    return [l for l in log.splitlines() if l.startswith('[miss]')]


def scenario_boot(out):
    code, log = run(out, MENU_MS / 1000 + 2, None, {'menu': MENU_MS})
    img = read_png(os.path.join(out, 'menu.png')) if os.path.exists(os.path.join(out, 'menu.png')) else None
    return [
        ('boot: clean exit', code == 0),
        ('boot: no dispatch misses', not misses(log)),
        ('boot: SETUP check answered, sound drivers placed',
         'SETUP -cd answered' in log and 'MDRV004R.MUS live' in log and 'MDRV000R.MUS live' in log),
        ('boot: menu on screen', img is not None and len(set(img[2])) >= 8 and bright(img[2]) > 500),
    ]


def scenario_table(out, n):
    keys, play, end = table_keys(n)
    a, b = play + 12000, end - 500
    # and one a second between: where the ball is at any one moment is chance
    during = {f'm{i}': play + i * 1000 for i in range(2, PLAY_MS // 1000)}
    for k in during:                   # none left from the last run
        if os.path.exists(os.path.join(out, k + '.png')):
            os.remove(os.path.join(out, k + '.png'))
    code, log = run(out, end / 1000, keys, {'a': a, 'b': b, **during})
    checks = [(f'table {n}: clean exit', code == 0),
              (f'table {n}: PINBALL ran EP{n}.EXE', f'exec ep{n}.exe' in log.lower()),
              (f'table {n}: no dispatch misses', not misses(log))]
    imgs = [read_png(os.path.join(out, f'{k}.png')) if os.path.exists(os.path.join(out, f'{k}.png')) else None
            for k in ('a', 'b')]
    ok = all(i is not None and i[0] == 320 and i[1] == 240 for i in imgs)
    checks.append((f'table {n}: 320x240 playfield with 32+ colours',
                   ok and all(len(set(rows(i, 0, 220))) >= 32 for i in imgs)))
    # the score display: CRTC line compare, rows 221+ from VRAM address 0
    # (lit dots: Pot of Gold's are a dark green)
    checks.append((f'table {n}: scoreboard in the split screen', ok and bright(rows(imgs[1], 221, 240), 60) > 40))
    changed = 0
    if ok:
        pa = rows(imgs[0], 0, 220)
        for k in ['b', *during]:
            p = os.path.join(out, f'{k}.png')
            img = read_png(p) if os.path.exists(p) else None
            if img and img[:2] == (320, 240):
                changed = sum(1 for x, y in zip(pa, rows(img, 0, 220)) if x != y) / len(pa)
                if changed > 0.02:
                    break
    checks.append((f'table {n}: the view moves in play', changed > 0.02))
    checks.append((f'table {n}: SB16 stereo stream started', '[sb] SB16 stereo auto-init' in log))
    checks.append((f'table {n}: audio', wav_rms(os.path.join(out, 'audio.wav')) > 200))
    return checks


def scenario_remaster(out, n, plain):
    """The remaster's picture, on a table with each scoreboard height (1-8: 20
    rows, 9-13: 30). Whole table: the page the screen scrolls over, drawn from
    VRAM -- the frame the game shows at the same moment must be a band of it --
    with the scoreboard under it. The presenter (offscreen: Direct3D 11, or
    SDL2's software renderer on Linux): that picture letterboxed into 1280x720
    with the blur beside it."""
    keys, play, end = table_keys(n)
    t = end - 500                      # scenario_table's frame `b`, same script: the same moment
    w_dir, p_dir = os.path.join(out, 'whole'), os.path.join(out, 'present')
    for d in (w_dir, p_dir):
        os.makedirs(d, exist_ok=True)
    run(w_dir, end / 1000, keys, {'w': t}, ['--whole-table'])
    run(p_dir, end / 1000, keys, {'p': t}, ['--whole-table', '--present', '1280x720'])
    get = lambda d, k: read_png(os.path.join(d, k + '.png')) if os.path.exists(os.path.join(d, k + '.png')) else None
    whole, shown, pres = get(w_dir, 'w'), plain, get(p_dir, 'p')
    band = False
    if whole and shown and whole[0] == 320 and 400 <= whole[1] <= 440:
        view = rows(shown, 0, 200)                             # playfield on every table
        band = any(rows(whole, k, k + 200) == view for k in range(0, whole[1] - 200 - 19 + 1))
    dmd = whole is not None and bright(rows(whole, whole[1] - 19, whole[1]), 60) > 40
    pic = bars = False
    if pres and whole and pres[0] == 1280 and pres[1] == 720:
        pw = round(720 * 320 / whole[1])                       # square pixels: the page's own shape
        x0 = (1280 - pw) // 2
        mid = [pres[2][y * 1280 + x] for y in range(0, 720, 8) for x in range(x0 + 4, x0 + pw - 4, 8)]
        side = [pres[2][y * 1280 + x] for y in range(0, 720, 8) for x in range(0, x0 - 4, 8)]
        pic = len(set(mid)) >= 64
        bars = bright(side, 8) > len(side) // 2 and bright(side, 160) == 0     # lit, but dark
    return [(f'remaster table {n}: whole table is the page the screen scrolls over', band),
            (f'remaster table {n}: scoreboard under the whole table', dmd),
            (f'remaster table {n}: presenter letterboxes it at 1280x720', pic),
            (f'remaster table {n}: a dark blur of the picture beside it', bars)]


def shots_of(out, name, seconds, keys, shots, extra=(), env=None):
    """One run's frames by name; None for one it did not write."""
    d = os.path.join(out, name)
    os.makedirs(d, exist_ok=True)
    paths = {k: os.path.join(d, k + '.png') for k in shots}
    if '--cabinet' in extra:
        paths.update({k + '-score': os.path.join(d, k + '-score.png') for k in shots})
    for p in paths.values():                        # none left from the last run
        if os.path.exists(p):
            os.remove(p)
    run(d, seconds, keys, shots, extra, env)
    return {k: read_png(p) if os.path.exists(p) else None for k, p in paths.items()}


def scenario_cabinet_menu(out):
    """--cabinet with no table up: the menu on the playfield, the scoreboard black."""
    plain = shots_of(out, 'plain', MENU_MS / 1000 + 1, None, {'m': MENU_MS})['m']
    cab = shots_of(out, 'cabinet', MENU_MS / 1000 + 1, None, {'m': MENU_MS}, ['--cabinet'])
    board = cab['m-score']
    # F5's stretch is for tables: the menu keeps its shape
    look = ['--cabinet', '--scale', 'nearest', '--bars', 'black']
    fit = shots_of(out, 'fit', MENU_MS / 1000 + 1, None, {'m': MENU_MS}, look + ['--present', '1080x1920'])['m']
    held = shots_of(out, 'stretch', MENU_MS / 1000 + 1, None, {'m': MENU_MS}, look + ['--stretch', '--present', '1080x1920'])['m']
    shaped = fit is not None and held == fit and not any(fit[2][:1080])       # bars above it, as fitted
    return [('cabinet menu: on the playfield, the scoreboard black, and --stretch leaves it in shape',
             plain is not None and cab['m'] == plain and board is not None and not any(board[2]) and shaped)]


def scenario_cabinet(out, n):
    """--cabinet on a table of each layout. What its two pictures must be is
    read past the composers: EPIC_VRAM0 makes the game's own scanout show 240
    rows from any address, here each page's first row and address 0."""
    dmd, page_rows, bases = (19, 399, (1600, 33600)) if n <= 8 else (29, 394, (2400, 34000))
    keys, play, end = table_keys(n)
    keys += f',{play + 13000}:ENTER'                # the game hides its scoreboard
    at = {'shown': play + 12000, 'hidden': play + 14500}
    secs = (play + 15000) / 1000
    plain = shots_of(out, 'plain', secs, keys, at)
    cab = shots_of(out, 'cabinet', secs, keys, at, ['--cabinet'])
    tops = [shots_of(out, f'from{b}', secs, keys, at, env={'EPIC_VRAM0': str(b)}) for b in bases]
    zero = shots_of(out, 'from0', secs, keys, at, env={'EPIC_VRAM0': '0'})

    def playfield(k, view):                         # view: how many rows of it the game shows
        c, p = cab[k], plain[k]
        if not c or not p or c[:2] != (320, page_rows) or p[:2] != (320, 240):
            return False
        front = any(t[k] and rows(c, 0, 240) == t[k][2] for t in tops)
        band = any(rows(c, y, y + view) == rows(p, 0, view) for y in range(page_rows - view + 1))
        return front and band                       # a page from its first row, the one on screen

    def board(k, want):
        c = cab[k + '-score']
        return c is not None and c[:2] == (320, dmd) and c[2] == want

    shown = playfield('shown', 240 - dmd)
    score = plain['shown'] is not None and board('shown', rows(plain['shown'], 240 - dmd, 240))
    hidden = (zero['hidden'] is not None and playfield('hidden', 240)
              and board('hidden', rows(zero['hidden'], 0, dmd)))

    # turned a quarter it is the portrait picture, turned: pixel for pixel
    w, h, turned = 1280, 720, False
    look = ['--cabinet', '--present']
    up = shots_of(out, 'upright', secs, keys, {'t': at['shown']}, look + [f'{h}x{w}'])['t']
    side = shots_of(out, 'turned', secs, keys, {'t': at['shown']}, look + [f'{w}x{h}', '--rotate', '90'])['t']
    if up and side and up[:2] == (h, w) and side[:2] == (w, h):
        turned = all(side[2][y * w + x] == up[2][(w - 1 - x) * h + y] for y in range(h) for x in range(w))

    # --stretch: the playfield to every pixel of the window, out of shape, turned too
    near = ['--cabinet', '--scale', 'nearest', '--bars', 'black', '--stretch', '--present']
    sup = shots_of(out, 'stretched', secs, keys, {'t': at['shown']}, near + ['1080x1920'])['t']
    sside = shots_of(out, 'stretched-turned', secs, keys, {'t': at['shown']}, near + ['1920x1080', '--rotate', '90'])['t']
    stretched, c = False, cab['shown']
    if sup and sside and c and sup[:2] == (1080, 1920) and sside[:2] == (1920, 1080):
        sw, sh = sup[:2]
        fw, fh = c[:2]
        same = sum(sup[2][y * sw + x] == c[2][int((y + .5) * fh / sh) * fw + int((x + .5) * fw / sw)]
                   for y in range(0, sh, 7) for x in range(0, sw, 5))
        edges = (any(sup[2][x] & 0xFFFFFF for x in range(sw)) and any(sup[2][(sh - 1) * sw + x] & 0xFFFFFF for x in range(sw))
                 and any(sup[2][y * sw] & 0xFFFFFF for y in range(sh)) and any(sup[2][y * sw + sw - 1] & 0xFFFFFF for y in range(sh)))
        filled = edges and same >= .95 * len(range(0, sh, 7)) * len(range(0, sw, 5))      # nearest rounds at edges
        stretched = filled and all(sside[2][y * sh + x] == sup[2][(sh - 1 - x) * sw + y]
                                   for y in range(0, sw, 3) for x in range(0, sh, 3))
    return [(f'cabinet table {n}: the playfield is the front page, no scoreboard', shown),
            (f'cabinet table {n}: the scoreboard is the rows under the split', score),
            (f'cabinet table {n}: both the same with the scoreboard hidden (Enter)', hidden),
            (f'cabinet table {n}: --rotate 90 presents the same picture, turned', turned),
            (f'cabinet table {n}: --stretch fills the display with it, turned too', stretched)]


CABINET_CHECKS = 11      # scenario_cabinet_menu's, and scenario_cabinet's on two tables
BACKBOX_CHECKS = 8       # scenario_backbox's


def luma(img):
    w, h, px = img
    return sum(((p >> 16) * 3 + ((p >> 8) & 255) * 6 + (p & 255)) / 10 for p in px) / max(1, len(px))


def write_bmp24(path, w, h, colour):
    """A plain 24-bit BMP, as a player's own picture might be: colour(x, y) -> (r, g, b)"""
    stride = (w * 3 + 3) & ~3
    data = bytearray()
    for y in range(h - 1, -1, -1):                     # bottom-up
        row = bytearray()
        for x in range(w):
            r, g, b = colour(x, y)
            row += bytes((b, g, r))
        data += row + b'\0' * (stride - len(row))
    head = struct.pack('<2sIHHI', b'BM', 54 + len(data), 0, 0, 54)
    info = struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(data), 2835, 2835, 0, 0)
    open(path, 'wb').write(head + info + data)


def scenario_backbox(out):
    """--backbox, headless at 16:9. In the main menu and the table list: the
    Epic Pinball title, the main menu's own top 81 rows. On tables 1 and 9: each table's own art, the part
    of its page the run names (or, once tools/backbox_art.py has drawn it,
    that backglass, whole). Table 1's scripted game: lanes lit at 40.16 s
    flashes it, back within a second; its tilt at 42.0 s darkens it. A picture
    of the player's own (saves/backbox/table1.bmp) takes the art's place."""
    keys, p, _ = table_keys(1)
    t = p + 4500
    shots = {'menu': MENU_MS, 'list': MENU_MS + 1500, 't': t, 'rest': 40000, 'flash': 40200, 'back': 41000, 'tilt': 43000}
    d1 = os.path.join(out, 'table1')
    os.makedirs(d1, exist_ok=True)
    _, log1 = run(d1, 44, keys, shots, ['--cabinet', '--backbox', '--trace'])
    keys9, p9, _ = table_keys(9)
    d9 = os.path.join(out, 'table9')
    os.makedirs(d9, exist_ok=True)
    _, log9 = run(d9, (p9 + 5000) / 1000, keys9, {'t': p9 + 4500}, ['--cabinet', '--backbox', '--trace'])
    do = os.path.join(out, 'own')
    os.makedirs(os.path.join(do, 'save', 'backbox'), exist_ok=True)
    write_bmp24(os.path.join(do, 'save', 'backbox', 'table1.bmp'), 32, 18,
                lambda x, y: (200, 30, 30) if x < 16 else (30, 30, 200))
    run(do, (t + 500) / 1000, keys, {'t': t}, ['--cabinet', '--backbox'])

    get = lambda d, k: read_png(os.path.join(d, k + '.png')) if os.path.exists(os.path.join(d, k + '.png')) else None
    title, menu, in_list = get(d1, 'menu-backbox'), get(d1, 'menu'), get(d1, 'list-backbox')
    title_ok = bool(title and menu and title[:2] == (320, 180) and menu[:2] == (320, 200)
                    and rows(title, 49, 130) == rows(menu, 0, 81) and bright(rows(menu, 0, 81), 60) > 500
                    and in_list == title)

    def art(d, log, n):
        bb, page = get(d, 't-backbox'), get(d, 't')
        m = re.findall(rf'\[backbox\] table {n}: its art, (\d+),(\d+)-(\d+),(\d+) of its page', log)
        if not (bb and page and m):
            return False, bb
        x0, y0, x1, y1 = map(int, m[-1])
        if bb[:2] != (x1 - x0, y1 - y0):
            return False, bb
        same = sum(1 for y in range(y0, y1) for x in range(x0, x1)
                   if bb[2][(y - y0) * bb[0] + x - x0] == page[2][y * page[0] + x])
        return same / ((x1 - x0) * (y1 - y0)) > 0.85, bb     # the page as shot: its lamps since, a ball

    def drawn_or_art(d, log, n):
        if os.path.exists(os.path.join(ROOT, 'work', 'backbox', f'table{n}.png')):   # tools/backbox_art.py's, if it has run
            bb = get(d, 't-backbox')
            return bool(bb and bb[:2] == (1920, 1080) and f'work/backbox/table{n}.png' in log), bb   # shown whole, at its size
        return art(d, log, n)

    ok1, bb1 = drawn_or_art(d1, log1, 1)
    ok9, bb9 = drawn_or_art(d9, log9, 9)
    own = get(do, 't-backbox')
    own_ok = bool(own and own[:2] == (32, 18) and own[2][9 * 32 + 8] == 0xC81E1E and own[2][9 * 32 + 24] == 0x1E1EC8)
    lv = {k: luma(get(d1, k + '-backbox')) if get(d1, k + '-backbox') else 0 for k in ('rest', 'flash', 'back', 'tilt')}
    return [
        ('backbox: the Epic Pinball title in the main menu and the table list', title_ok),
        ('backbox: table 1 is its own art, from its page (or the backglass drawn from it)', ok1),
        ('backbox: table 9 is its own art, from its page (or the backglass drawn from it)', ok9),
        ('backbox: tables 1 and 9 differ', bool(bb1 and bb9 and bb1 != bb9)),
        ('backbox: a picture of your own takes the art\'s place', own_ok),
        ('backbox: lanes lit flashes it', lv['flash'] > 1.5 * lv['rest'] > 0),
        ('backbox: back as it was within a second', lv['rest'] > 0 and abs(lv['back'] - lv['rest']) < 0.02 * lv['rest']),
        ('backbox: a tilt darkens it', 0 < lv['tilt'] < 0.5 * lv['rest']),
    ]


HD_CHECKS = 18           # scenario_hd's


def hd_tool():
    """tools/hd_tables.py needs numpy and Pillow, as tools/backbox_art.py does"""
    try:
        import numpy, PIL                               # noqa: F401
        return True
    except ImportError:
        return False


def scenario_hd(out):
    """--hd, with HD pages that are only the page's own pixels four times
    (tools/hd_tables.py --scaler nearest, into the run's save folder): the
    picture must then be the game's own, each pixel four times, byte for
    byte, whatever is on the table -- lamps, the ball, the plunger pulled
    and let go and a flipper on its way (the script's first of each, frame
    by frame), table 1 dimmed between balls. That is the rule src/hd.c
    keeps: an HD pixel only where the page's byte is the one it was made
    from. The one thing --hd draws that the game does not: with a cabinet's
    plunger (a scripted sensor here), the HD plunger is where that is. So
    the picture then differs from the game's, in the plunger's window and
    nowhere else.

    --fps on top of it lays the ball where it is at that moment and not where
    the page has it. The game must be the same game (its sound, sample for
    sample), the picture must differ from --hd's only round a ball, and the
    game's balls must be on the page as src/motion.c takes them to be: where
    its blitter is told, less what the collision map covers."""
    def four_times(path):
        w, h, d = pixels(path)
        rows = []
        for y in range(h):
            row = d[y * w * 4:(y + 1) * w * 4]
            rows.append(b''.join(row[i:i + 4] * 4 for i in range(0, len(row), 4)) * 4)
        return w * 4, h * 4, b''.join(rows)

    def same(lo, hi, names):
        n = 0
        for k in names:
            a, b = os.path.join(lo, k + '.png'), os.path.join(hi, k + '.png')
            if not (os.path.exists(a) and os.path.exists(b)):
                continue
            w, h, px = four_times(a)
            n += pixels(b) == (w, h, px)
        return n == len(names)

    def differs(lo, hi, window):
        """where hi (an --hd picture) is not lo four times the size: (in the window, outside it), in pixels"""
        w, h, px = four_times(lo)
        hw, hh, d = pixels(hi)
        if (hw, hh) != (w, h):
            return 0, 1
        x0, y0, x1, y1 = (v * 4 for v in window)
        inside = outside = 0
        for y in range(h):
            a, b = px[y * w * 4:(y + 1) * w * 4], d[y * w * 4:(y + 1) * w * 4]
            if a == b:
                continue
            for x in range(w):
                if a[x * 4:x * 4 + 4] != b[x * 4:x * 4 + 4]:
                    if x0 <= x < x1 and y0 <= y < y1:
                        inside += 1
                    else:
                        outside += 1
        return inside, outside

    def box(a, b):
        """the rectangle two pictures of one size differ in: (w, h), (0, 0) if the same, None if they cannot be compared"""
        if not (os.path.exists(a) and os.path.exists(b)):
            return None
        w, h, da = pixels(a)
        bw, bh, db = pixels(b)
        if (w, h) != (bw, bh):
            return None
        x0, x1, y0, y1 = w, -1, h, -1
        for y in range(h):
            ra, rb = da[y * w * 4:(y + 1) * w * 4], db[y * w * 4:(y + 1) * w * 4]
            if ra == rb:
                continue
            xs = [x for x in range(w) if ra[x * 4:x * 4 + 4] != rb[x * 4:x * 4 + 4]]
            x0, x1, y0, y1 = min(x0, xs[0]), max(x1, xs[-1]), min(y0, y), max(y1, y)
        return (x1 - x0 + 1, y1 - y0 + 1) if x1 >= 0 else (0, 0)

    res = []
    dim = flip = pulled = False
    window = None
    fps = []
    for n, views in ((1, (('cabinet', ['--cabinet']),)), (9, (('cabinet', ['--cabinet']), ('whole', ['--whole-table'])))):
        keys, p, end = table_keys(n)
        shots = {f's{k:02d}': p + 1500 + k * 2200 for k in range(12)}
        shots.update({f'f{k:02d}': p + 3900 + 15 * k for k in range(24)})     # the left flipper, pressed at p + 4000 for 150 ms
        shots.update({f'g{k:02d}': p + 1950 + 70 * k for k in range(24)})     # the plunger: Space from p + 2000 for 1.5 s
        shots['q'] = p + 5000                                                 # the ball in play
        for view, extra in views:
            lo, hi = os.path.join(out, f'table{n}-{view}'), os.path.join(out, f'table{n}-{view}-hd')
            pages = os.path.join(hi, 'save', 'hd')
            os.makedirs(pages, exist_ok=True)
            os.makedirs(lo, exist_ok=True)
            made = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'hd_tables.py'), '--scaler', 'nearest',
                                   '--out', pages, str(n)], cwd=ROOT, capture_output=True)
            run(lo, end / 1000, keys, shots, extra)
            _, log = run(hi, end / 1000, keys, shots, extra + ['--hd'])
            ok = made.returncode == 0 and f'[hd] table {n}: ' in log and same(lo, hi, sorted(shots))
            what = "--cabinet's playfield" if view == 'cabinet' else 'the whole table, its scoreboard under it'
            res.append((f'hd: table {n}, {what}: with pages of its own pixels, the game\'s own picture four times the size', ok))
            if view == 'cabinet':                           # --fps: the same game, the ball where it is now
                fd = os.path.join(out, f'table{n}-cabinet-fps')
                os.makedirs(os.path.join(fd, 'save', 'hd'), exist_ok=True)
                if os.path.exists(os.path.join(pages, f'table{n}.hd')):
                    shutil.copy(os.path.join(pages, f'table{n}.hd'), os.path.join(fd, 'save', 'hd'))
                _, flog = run(fd, end / 1000, keys, shots, extra + ['--hd', '--fps'])
                wav = [open(os.path.join(d, 'audio.wav'), 'rb').read() if os.path.exists(os.path.join(d, 'audio.wav')) else d.encode()
                       for d in (hi, fd)]
                boxes = [box(os.path.join(hi, k + '.png'), os.path.join(fd, k + '.png')) for k in sorted(shots)]
                m = re.search(r"\[fps\] balls' pixels as the game draws them: (\d+), not: (\d+); "
                              r"covered ones the map's colour: (\d+), not: (\d+)", flog)
                fps.append((n, wav[0] == wav[1] and len(wav[0]) > 100000, boxes, [int(v) for v in m.groups()] if m else None))
            if n == 1:
                lv = [luma(read_png(os.path.join(lo, k + '.png'))) for k in sorted(shots) if os.path.exists(os.path.join(lo, k + '.png'))]
                dim = bool(lv) and min(lv) < 0.7 * max(lv)
            if n == 9 and view == 'cabinet':                # its foot (the flippers), as different pictures
                foot = {pixels(f)[2][340 * 320 * 4:] for f in
                        (os.path.join(lo, f'f{k:02d}.png') for k in range(24)) if os.path.exists(f)}
                flip = len(foot) >= 4
                m = re.search(r'a plunger at (\d+),(\d+) (\d+)x(\d+) pulled', made.stdout.decode('latin-1'))
                if m:                                       # the plunger's window, as the tool found it
                    x, y, pw, ph = (int(v) for v in m.groups())
                    window = (x, y, x + pw, y + ph)
                    lane = set()
                    for k in range(24):
                        f = os.path.join(lo, f'g{k:02d}.png')
                        if os.path.exists(f):
                            d = pixels(f)[2]
                            lane.add(b''.join(d[(r * 320 + x) * 4:(r * 320 + x + pw) * 4] for r in range(y, y + ph)))
                    pulled = len(lane) >= 4
    res.append(('hd: table 1 dimmed between balls was among those frames (its HD page goes through the palette)', dim))
    res.append(('hd: table 9\'s flipper at rest, on its way and up was among those frames', flip))
    res.append(('hd: table 9\'s plunger at rest, on its way back and pulled was among those frames', pulled))

    # A cabinet's plunger, scripted. Pulled with the ball in play: the game does not move its own (no ball waits), the
    # HD one is pulled back. Pulled with a ball waiting: the game's follows a pixel a frame, the HD one is there at once.
    n = 9
    keys, p, end = table_keys(n)
    lo, hi = os.path.join(out, f'table{n}-cabinet'), os.path.join(out, f'table{n}-cabinet-hd')
    early = ','.join(k for k in keys.split(',') if int(k.split(':')[0]) <= p)
    runs = {}
    for name, extra, k, seconds, shots, trace in (
            ('sensor', [], keys, p + 5100, {'s00': p + 1500, 'g05': p + 2300, 'g12': p + 2790, 'f08': p + 4020, 'q': p + 5000},
             f'0:0,{p + 4400}:0,{p + 4500}:100,{p + 5100}:100'),
            ('waiting', [], early, p + 1700, {'w0': p + 900, 'w1': p + 1160, 'w2': p + 1600},
             f'0:0,{p + 1000}:0,{p + 1100}:100,{p + 1700}:100')):
        for hd in (0, 1):
            d = os.path.join(out, f'{name}{"-hd" if hd else ""}')
            os.makedirs(os.path.join(d, 'save', 'hd'), exist_ok=True)
            if hd and os.path.exists(os.path.join(hi, 'save', 'hd', f'table{n}.hd')):
                shutil.copy(os.path.join(hi, 'save', 'hd', f'table{n}.hd'), os.path.join(d, 'save', 'hd'))
            run(d, seconds / 1000, k, shots, ['--cabinet', '--plunger-trace', trace] + (['--hd'] if hd else []))
            runs[name, hd] = d
    data = lambda d, k: open(os.path.join(d, k + '.png'), 'rb').read() if os.path.exists(os.path.join(d, k + '.png')) else k.encode()
    rest = ('s00', 'g05', 'g12', 'f08')
    res.append(('hd: a cabinet\'s plunger at rest changes no pixel of it',
                all(data(runs['sensor', 1], k) == data(hi, k) and data(runs['sensor', 0], k) == data(lo, k) for k in rest)))
    ok = False
    if window and os.path.exists(os.path.join(runs['sensor', 1], 'q.png')) and os.path.exists(os.path.join(lo, 'q.png')):
        inside, outside = differs(os.path.join(lo, 'q.png'), os.path.join(runs['sensor', 1], 'q.png'), window)
        ok = data(runs['sensor', 0], 'q') == data(lo, 'q') and inside > 200 and not outside
    res.append(('hd: a cabinet\'s plunger pulled with the ball in play: the game\'s picture is as it was, '
                'the HD plunger is pulled back, and nothing else differs', ok))
    ok = False
    if window and all(os.path.exists(os.path.join(runs['waiting', h], k + '.png')) for h in (0, 1) for k in ('w0', 'w1', 'w2')):
        a, b = runs['waiting', 0], runs['waiting', 1]
        before = differs(os.path.join(a, 'w0.png'), os.path.join(b, 'w0.png'), window)
        ahead = differs(os.path.join(a, 'w1.png'), os.path.join(b, 'w1.png'), window)
        ok = (before == (0, 0) and ahead[0] > 200 and not ahead[1]
              and not differs(os.path.join(a, 'w2.png'), os.path.join(b, 'w2.png'), window)[1]
              and data(a, 'w2') != data(a, 'w0'))           # the game's own did follow: a ball was waiting
    res.append(('hd: pulled with a ball waiting: the HD plunger is there before the game\'s, and nothing else differs', ok))
    for n, same_game, boxes, model in fps:
        res.append((f'fps: table {n}: the game is the same game with it (its sound, sample for sample)', same_game))
        # a ball is 15 pixels across and goes at most 15 between two of the game's pictures: 60 HD pixels each
        res.append((f'fps: table {n}: the picture is --hd\'s but for the ball, which is elsewhere in some frames',
                    None not in boxes and all(w <= 140 and h <= 140 for w, h in boxes) and sum(w > 0 for w, h in boxes) >= 5))
        res.append((f'fps: table {n}: the game\'s balls are on the page where and as its blitter and collision map say',
                    bool(model) and model[0] > 1000 and model[1] * 10 < model[0] and model[3] * 10 <= model[2]))    # table 1 draws sparks over them
    maps = []
    for n in range(1, 14):
        f = os.path.join(ROOT, 'work', 'feedback', f'ep{n}.map')
        maps.append(os.path.exists(f) and any(l.startswith('ball ep') for l in open(f)))
    res.append(('fps: every table\'s map but Enigma\'s says how its ball is drawn', maps == [n != 8 for n in range(1, 14)]))
    d = os.path.join(out, 'fps-alone')
    keys, p, _ = table_keys(9)
    code, log = run(d, (p + 3000) / 1000, keys, {'s': p + 2500}, ['--cabinet', '--fps'])
    alone = os.path.join(d, 's.png')
    res.append(('fps: without --hd it says so, and the picture is the game\'s own',
                code == 0 and '--fps needs --hd' in log and os.path.exists(alone) and read_png(alone)[0] == 320))
    d = os.path.join(out, 'damaged')
    os.makedirs(os.path.join(d, 'save', 'hd'), exist_ok=True)
    open(os.path.join(d, 'save', 'hd', 'table9.hd'), 'wb').write(b'EPHD\x04\0\0\0\x10\0\0\0not one')
    keys, p, _ = table_keys(9)
    code, log = run(d, (p + 3000) / 1000, keys, {'s': p + 2500}, ['--cabinet', '--hd'])
    w = read_png(os.path.join(d, 's.png'))[0] if os.path.exists(os.path.join(d, 's.png')) else 0
    res.append(('hd: a damaged HD page is refused, and the game shows its own picture', code == 0 and 'a damaged HD page' in log and w == 320))
    return res


def scenario_feedback(out, n, plain_dir):
    """Cabinet feedback and the analog plunger, on a table of each layout. The
    script is scenario_table's, so the keys say what must be felt, and that
    run's frame and sound are what watching must not change."""
    keys, play, end = table_keys(n)
    t = end - 500                      # scenario_table's frame `b`

    def go(name, keys, extra, seconds=end / 1000, shots=None):
        d = os.path.join(out, name)
        os.makedirs(d, exist_ok=True)
        ev = os.path.join(d, 'events')
        for p in [ev, os.path.join(d, 'b.png'), os.path.join(d, 'audio.wav')]:
            if os.path.exists(p):
                os.remove(p)
        run(d, seconds, keys, shots, [*extra, '--feedback-log', ev])
        events = [ln.split() for ln in open(ev)] if os.path.exists(ev) else []
        return d, [(float(e[0]), e[2], int(e[6])) for e in events if e[3] == '1' and e[-1] == 'felt']

    def same(d):
        for f in ('b.png', 'audio.wav'):
            a, b = os.path.join(d, f), os.path.join(plain_dir, f)
            if not (os.path.exists(a) and os.path.exists(b)) or open(a, 'rb').read() != open(b, 'rb').read():
                return False
        return True

    d, felt = go('log', keys, [], shots={'b': t})
    tilted, since = [], None           # the script's long Spaces nudge, and tilt: no flips until the next ball
    for at, what, _ in felt:
        if what == 'tilt' and since is None:
            since = at
        if what == 'ball_release' and since is not None:
            tilted.append((since, at))
            since = None
    if since is not None:
        tilted.append((since, end))
    flips = True
    for key, side in (('LSHIFT', 'flipper_left'), ('RSHIFT', 'flipper_right')):
        pressed = [p for p in (int(k.split(':')[0]) for k in keys.split(',') if f':{key}' in k)
                   if p < end and not any(a <= p < b for a, b in tilted)]
        rises = [e[0] for e in felt if e[1] == side]
        flips &= len(rises) == len(pressed) > 0 and all(0 <= r - p < 20 for p, r in zip(pressed, rises))
    kinds = {e[1] for e in felt}
    played = {'ball_release', 'launch'} <= kinds and any(k.startswith('bumper_') for k in kinds)
    idle, _ = go('idle', keys, ['--plunger-trace', '0:0'], shots={'b': t})

    # a whole pull and a release, beside Space held down and let go
    lane = play + 1500
    menu = ','.join(k for k in keys.split(',') if int(k.split(':')[0]) < play)
    secs = (lane + 4000) / 1000
    _, by_key = go('key', f'{menu},{lane}:SPACE+2000', [], secs)
    _, by_axis = go('axis', menu, ['--plunger-trace', f'0:0,{lane}:0,{lane + 300}:100,{lane + 2000}:100,{lane + 2035}:0'], secs)
    strength = lambda evs: [e[2] for e in evs if e[1] == 'launch' and e[0] >= lane][:1]
    return [(f'feedback table {n}: a flipper event for each press unless tilted, within 20 ms', flips),
            (f'feedback table {n}: ball release, launch and bumpers are felt', played),
            (f'feedback table {n}: watching changes no pixel and no sample', same(d)),
            (f'plunger table {n}: a sensor at rest changes no pixel and no sample', same(idle)),
            (f'plunger table {n}: a full pull launches as hard as Space', strength(by_key) == strength(by_axis) != [])]


def scenario_setup(out):
    """SETUP.EXE (--setup): a Sound Blaster 16 at its defaults, saved as the
    original saves it; Instructions (HELPME.EXE) and back; a mono Sound
    Blaster set up there, then PINBALL playing its menu music with it."""
    def go(name, seq):
        o = os.path.join(out, name)
        keys, end = setup_keys(seq)
        code, log = run(o, end / 1000, keys, {}, ['--setup'])
        return o, code, log
    w = setup_walks()
    o, code, log = go('sb16', w['card5'])
    save = os.path.join(o, 'save')
    inf = os.path.join(save, 'SOUNDCRD.INF')
    drv = open(os.path.join(save, 'MDRV004R.MUS'), 'rb').read() if os.path.exists(os.path.join(save, 'MDRV004R.MUS')) else b''
    at = struct.unpack_from('<I', drv, 0x30)[0] if len(drv) > 0x34 else 0
    c = drv[at:at + 0x40] if at else b''
    o2, code2, log2 = go('helpme', w['card5_then_helpme'])
    o3, code3, log3 = go('mono', w['card4'])
    music = 0.0
    if code3 == 0:
        run(o3, MENU_MS / 1000, None, {})
        music = wav_rms(os.path.join(o3, 'audio.wav'))
    o5, code5, log5 = go('pas', w['card3_menu0_last'])        # the Pro Audio Spectrum at port 288h
    pas, plog = 0.0, ''
    if code5 == 0:
        plog = run(o5, MENU_MS / 1000, None, {})[1]
        pas = wav_rms(os.path.join(o5, 'audio.wav'))
    o4, code4, log4 = go('gravis', w['card2_menu0_last'])     # the Gravis at port 260h
    gus, glog = 0.0, ''
    if code4 == 0:
        glog = run(o4, MENU_MS / 1000, None, {})[1]
        gus = wav_rms(os.path.join(o4, 'audio.wav'))
    return [
        ('setup: a Sound Blaster 16 saved, clean exit, no misses', code == 0 and not misses(log) and os.path.exists(inf)),
        ("setup: its SOUNDCRD.INF is GOG's, byte for byte",
         os.path.exists(inf) and open(inf, 'rb').read() == open(os.path.join(DATA, 'SOUNDCRD.INF'), 'rb').read()),
        ('setup: the driver holds port 220h, IRQ 7, DMA 1, High (20,100 Hz)',
         len(c) == 0x40 and struct.unpack_from('<H', c, 0x19)[0] == 0x220 and c[0x1D] == 7 and c[0x2D] == 1
         and struct.unpack_from('<H', c, 0x31)[0] == 20100),
        ('setup: after a card, Instructions run HELPME.EXE, and SETUP carries on after it',
         code2 == 0 and not misses(log2) and 'helpme.exe exited, code 0' in log2),
        ('setup: a mono Sound Blaster set up there plays the menu music', code3 == 0 and music > 300),
        ('setup: a Gravis Ultrasound at 260h set up there plays the menu music',
         code4 == 0 and gus > 300 and '[gus] port 260' in glog and not misses(glog)),
        ('setup: a Pro Audio Spectrum at 288h set up there plays the menu music',
         code5 == 0 and pas > 300 and '[pas] port 288' in plog and not misses(plog)),
    ]


def scenario_determinism(out):
    """Headless time is deterministic: the same script twice, the same frame."""
    keys, play, end = table_keys(1)
    frames = []
    for k in ('x', 'y'):
        d = os.path.join(out, k)
        os.makedirs(d, exist_ok=True)
        run(d, end / 1000, keys, {'f': end - 1000})
        p = os.path.join(d, 'f.png')
        frames.append(open(p, 'rb').read() if os.path.exists(p) else None)
    return [('determinism: two runs, identical frames', frames[0] is not None and frames[0] == frames[1])]


SCENE_CHECKS = 13        # scenario_scene's


SCENE_TABLES = 1, 2


def scene_table(out, n):
    """Table n's scene, built and played. -> its results, the scene's path and
    its game's sound; None with no OpenGL"""
    name = '' if n == 1 else f'table {n}: '
    keys, p, end = table_keys(n)
    shots = {f's{k:02d}': p + 1500 + k * 2200 for k in range(12)}
    flat, solid, top = (os.path.join(out, k) for k in ('flat', 'solid', 'top'))
    made = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'table3d.py'), '--out', os.path.join(solid, 'save', '3d'), str(n)],
                          cwd=ROOT, capture_output=True)
    scene = os.path.join(solid, 'save', '3d', f'table{n}.e3d')
    os.makedirs(os.path.join(top, 'save', '3d'), exist_ok=True)
    os.makedirs(flat, exist_ok=True)
    if os.path.exists(scene):
        shutil.copy(scene, os.path.join(top, 'save', '3d'))
    run(flat, end / 1000, keys, shots, ['--whole-table', '--dmd'])
    code, log = run(solid, end / 1000, keys, shots, ['--3d', '--present', '640x480'])
    if 'no OpenGL 3.3 without a display' in log:
        return None
    run(top, end / 1000, keys, shots, ['--3d', '--present', '320x399'], {'EPIC_3D_TOP': '1'})
    res = [(f'3d: table {n}\'s scene is built, and read', made.returncode == 0 and f'[3d] table {n}: ' in log and code == 0)]
    seen = [read_png(f) if os.path.exists(f) else (0, 0, b'') for f in (os.path.join(solid, k + '.png') for k in sorted(shots))]
    res.append((f'3d: {name}its pictures are the size asked for, none of them dark, nor two alike',
                all(s[0] == 640 and luma(s) > 5 for s in seen) and len({hash(tuple(s[2])) for s in seen}) == len(seen)))
    wav = [open(os.path.join(d, 'audio.wav'), 'rb').read() if os.path.exists(os.path.join(d, 'audio.wav')) else d.encode() for d in (flat, solid)]
    res.append((f'3d: {name}the game is the same game, its sound sample for sample', wav[0] == wav[1] and len(wav[0]) > 100000))
    worst = None
    mask = os.path.join(solid, 'save', '3d', f'make{n}', 'as-drawn.png')
    if os.path.exists(mask):
        import numpy as np
        from PIL import Image
        same = np.array(Image.open(mask)) > 0
        off = []
        for k in shots:
            a, b = (np.array(Image.open(os.path.join(d, k + '.png')).convert('RGB')).astype(int) for d in (flat, top))
            off.append(int(((np.abs(a[:same.shape[0]] - b).max(-1) > 3) & same).sum()) if b.shape[:2] == same.shape else 10 ** 6)
        worst = max(off)
        print(f'  3d: table {n}, {int(same.sum())} pixels of the floor compared, {len(off)} times; at most {worst} differ', file=sys.stderr)
    res.append((f'3d: {name}from straight above, its floor is the game\'s own page, lamps and dimming too, but for the ball',
                worst is not None and int(same.sum()) > 40000 and worst <= 230))
    return res, scene, wav[0]


def scenario_scene(out):
    """--3d, with a scene in the page's own pixels (tools/table3d.py, into the
    run's save folder), drawn with no window (OpenGL without a display). The
    game must be the same game, its sound sample for sample; and the scene
    looked at from straight above and unlit (EPIC_3D_TOP) must be the game's
    page wherever nothing stands on it and nothing was taken out of its art
    (the builder says where), lamps and dimming and all, but for one ball.
    None when this machine has no OpenGL 3.3 without a display."""
    one = scene_table(out, 1)
    if one is None:
        return None
    res, scene, sound = one
    for t in SCENE_TABLES[1:]:
        res += scene_table(os.path.join(out, f'table{t}'), t)[0]
    keys, p, _ = table_keys(1)
    d = os.path.join(out, 'damaged')
    os.makedirs(os.path.join(d, 'save', '3d'), exist_ok=True)
    data = bytearray(open(scene, 'rb').read()) if os.path.exists(scene) else bytearray(64)
    data[12] ^= 1                                       # its checksum
    open(os.path.join(d, 'save', '3d', 'table1.e3d'), 'wb').write(data)
    code, log = run(d, (p + 3000) / 1000, keys, {'s': p + 2500}, ['--3d'])
    # work/3d may have a good one, which is then used: refused is what is asked
    res.append(('3d: a damaged scene is refused, and the game goes on', code == 0 and 'a damaged 3D table' in log and os.path.exists(os.path.join(d, 's.png'))))
    d = os.path.join(out, 'none')
    os.makedirs(d, exist_ok=True)
    keys, p, _ = table_keys(9)                          # run from there: no work/3d beside it to find one in
    code, log = run(d, (p + 3000) / 1000, keys, {'s': p + 2500}, ['--3d'], cwd=d)
    w = read_png(os.path.join(d, 's.png'))[0] if os.path.exists(os.path.join(d, 's.png')) else 0
    res.append(('3d: a table with no scene says so, and is the game\'s own picture', code == 0 and 'no 3D scene for table 9' in log and w == 320))
    return res + scene_cabinet(out, scene, sound)


def scene_cabinet(out, scene, sound):
    """--3d --cabinet: the same game; upright unless turned, and turned it is
    the same picture (nearly: its edges are sampled the other way round); and
    --room-light is the room's alone, so less of it is darker."""
    import numpy as np
    from PIL import Image
    keys, p, end = table_keys(1)
    shots = {'a': p + 6000, 'b': p + 14000}
    got = {}
    for name, secs, extra in (('up', end / 1000, ['--present', '540x960']),
                              ('side', (p + 14500) / 1000, ['--present', '960x540', '--rotate', '90']),
                              ('dim', (p + 14500) / 1000, ['--present', '540x960', '--room-light', '25'])):
        d = os.path.join(out, 'cabinet-' + name)
        os.makedirs(os.path.join(d, 'save', '3d'), exist_ok=True)
        paths = [os.path.join(d, k + '.png') for k in shots]
        for f in paths:                                 # none left from the last run
            if os.path.exists(f):
                os.remove(f)
        if os.path.exists(scene):
            shutil.copy(scene, os.path.join(d, 'save', '3d'))
        run(d, secs, keys, shots, ['--3d', '--cabinet'] + extra)
        got[name] = [np.array(Image.open(f).convert('RGB')).astype(int) if os.path.exists(f) else np.zeros((1, 1, 3), int) for f in paths]
    wav = os.path.join(out, 'cabinet-up', 'audio.wav')
    same = os.path.exists(wav) and open(wav, 'rb').read() == sound
    upright = all(a.shape == (960, 540, 3) and a.mean() > 5 for a in got['up'])
    right = wrong = 255.0
    if upright and all(a.shape == (540, 960, 3) for a in got['side']):
        right = max(np.abs(np.rot90(a, -1) - b).mean() for a, b in zip(got['up'], got['side']))
        wrong = min(np.abs(np.rot90(a, 1) - b).mean() for a, b in zip(got['up'], got['side']))
        print(f'  3d: the cabinet turned is {right:.2f} off a level on average, turned the wrong way {wrong:.2f}', file=sys.stderr)
    dim = upright and all(b.shape == a.shape and 0 < b.mean() < 0.7 * a.mean() for a, b in zip(got['up'], got['dim']))
    return [('3d: in a cabinet it is the same game too, sample for sample, and its picture upright', bool(same and upright)),
            ('3d: in a cabinet --rotate 90 is the same picture, turned', bool(right < 2 and wrong > 5 * right)),
            ('3d: --room-light 25 is darker than 100', bool(dim))]


def lift_checks():
    out = []
    gen = os.path.join(ROOT, 'work', 'gen')
    for name in sorted(os.listdir(gen)) if os.path.isdir(gen) else []:
        j = os.path.join(gen, name, 'lift.json')
        if os.path.exists(j):
            u = json.load(open(j)).get('unhandled', {})
            out.append((f'lift {name}: every instruction form handled', not u))
    return out


# A whole run leaves about 1.3 GB (two thirds of it sound); the game and the builders want some beside it
MEMORY_NEEDED = 3 << 30


def memory_folder():
    """A new folder held in memory, for a run's files -> (path, None), or (None, why not)"""
    shm = '/dev/shm'
    if not os.path.isdir(shm) or not os.path.exists('/proc/meminfo'):
        return None, 'no folder in memory on this system'
    room = os.statvfs(shm)
    with open('/proc/meminfo') as f:
        available = next((int(l.split()[1]) * 1024 for l in f if l.startswith('MemAvailable:')), 0)
    have = min(room.f_bavail * room.f_frsize, available)
    if have < MEMORY_NEEDED:
        return None, f'{have / 2**30:.1f} GB of memory to spare, {MEMORY_NEEDED / 2**30:.0f} needed'
    return tempfile.mkdtemp(prefix='epic-conformance-', dir=shm), None


def main():
    update = '--update' in sys.argv
    if not os.path.exists(os.path.join(DATA, 'PINBALL.EXE')) or not os.path.exists(EXE):
        print('SKIP: no game data in original/ or no build -- conformance needs your own copy '
              '(README, Getting Started)')
        return 0
    results = lift_checks()
    skipped = 0
    held, why = (None, None) if '--keep' in sys.argv else memory_folder()
    tmp = held or os.path.join(ROOT, 'work', 'conformance')
    if why:
        print(f'conformance: {why}: the files go to work/conformance/', file=sys.stderr)
    if held:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))      # so that stopped, it is dropped too
    try:
        def sub(name):
            d = os.path.join(tmp, name)
            os.makedirs(d, exist_ok=True)
            return d
        results += scenario_boot(sub('boot'))
        for n in range(1, TABLES + 1):
            results += scenario_table(sub(f'table{n}'), n)
            print(f'  table {n} done', file=sys.stderr)
        for n in (1, 9):
            b = os.path.join(tmp, f'table{n}', 'b.png')
            results += scenario_remaster(sub(f'remaster{n}'), n, read_png(b) if os.path.exists(b) else None)
        if os.name == 'nt':
            skipped = CABINET_CHECKS                 # --cabinet is Linux only
            print(f'SKIP  cabinet: Linux only ({skipped} checks)')
        else:
            results += scenario_cabinet_menu(sub('cabinet-menu'))
            for n in (1, 9):
                results += scenario_cabinet(sub(f'cabinet{n}'), n)
        subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'feedback_map.py')],
                       cwd=ROOT, capture_output=True)    # work/feedback; a FAIL below if it cannot
        for n in (1, 9):
            results += scenario_feedback(sub(f'feedback{n}'), n, os.path.join(tmp, f'table{n}'))
        if os.name == 'nt':
            skipped += BACKBOX_CHECKS                # with --cabinet
            print(f'SKIP  backbox: with the cabinet checks ({BACKBOX_CHECKS} checks)')
        else:
            results += scenario_backbox(sub('backbox'))
        if not hd_tool():
            skipped += HD_CHECKS
            print(f'SKIP  hd: tools/hd_tables.py needs numpy and Pillow ({HD_CHECKS} checks)')
        else:
            results += scenario_hd(sub('hd'))
        scene = scenario_scene(sub('scene')) if hd_tool() else None
        if scene is None:
            skipped += SCENE_CHECKS
            print(f'SKIP  3d: numpy and Pillow, and OpenGL 3.3 ({SCENE_CHECKS} checks)')
        else:
            results += scene
        results += scenario_setup(sub('setup'))
        results += scenario_determinism(sub('det'))
    finally:
        if held:
            shutil.rmtree(held, ignore_errors=True)
    for name, ok in results:
        print(f'{"PASS" if ok else "FAIL"}  {name}')
    passed, total = sum(ok for _, ok in results), len(results)
    print(f'\nconformance: {passed}/{total}')
    if held and passed < total:
        print('for the frames and logs of a FAIL, run it again with --keep')
    base = json.load(open(BASELINE)) if os.path.exists(BASELINE) else {'passed': 0, 'total': 0}
    if update:
        json.dump({'passed': passed + skipped, 'total': total + skipped}, open(BASELINE, 'w'), indent=1)
        print(f'baseline updated: {passed + skipped}/{total + skipped}')
        return 0
    if passed + skipped < base['passed']:
        print(f'REGRESSION: {passed} passed, baseline {base["passed"]}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
