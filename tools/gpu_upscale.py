#!/usr/bin/env python3
"""
gpu_upscale.py - Real-ESRGAN on the graphics card, for tools/hd_tables.py and
tools/table3d.py: its authors' own Vulkan program, realesrgan-ncnn-vulkan, with
the same anime model. It upscales every table's pictures in one run.

    python3 tools/gpu_upscale.py            # fetch it (about 50 MB) and try it
    python3 tools/gpu_upscale.py --probe    # only try the one that is there

It goes into work/hd/ncnn/, where the builders look for it (tools/assets.py,
and so Setup, fetches it for them). Without it, or where it does not work, they
upscale on the CPU. There is one for Linux and Windows on x86-64 and one for
macOS (Intel and Apple): tried on Linux, the Windows one only under Wine, the
macOS one not at all. The download is checked by its SHA-256, and only the
program, what it loads and the model are taken out of it. (The program: MIT;
the model: BSD 3-Clause, both Xintao Wang.)

The pictures differ a little from the CPU's: under one pixel in 500 clearly,
in what the builders make of them.
"""
import hashlib
import io
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.join(ROOT, 'work', 'hd', 'ncnn')
MODEL = 'realesrgan-x4plus-anime'
N, EDGE = 4, 8                          # the scale; the pixels repeated round a picture, as hd_tables.realesrgan does
_URL = 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-'
_MAC = (_URL + 'macos.zip', 'e0ad05580abfeb25f8d8fb55aaf7bedf552c375b5b4d9bd3c8d59764d2cc333a', 'realesrgan-ncnn-vulkan', ())
# (system, machine) -> the release's archive, its SHA-256, the program in it, what it loads from beside it
RELEASES = {
    ('linux', 'x86_64'): (_URL + 'ubuntu.zip', 'e5aa6eb131234b87c0c51f82b89390f5e3e642b7b70f2b9bbe95b6a285a40c96',
                          'realesrgan-ncnn-vulkan', ()),
    ('win32', 'AMD64'): (_URL + 'windows.zip', 'abc02804e17982a3be33675e4d471e91ea374e65b70167abc09e31acb412802d',
                         'realesrgan-ncnn-vulkan.exe', ('vcomp140.dll',)),
    ('darwin', 'arm64'): _MAC,
    ('darwin', 'x86_64'): _MAC,
}
# The program's settings: the tile is what its memory goes by. First as much as it sees fit, then as little
TRIES = (['-t', '0', '-j', '4:1:4'], ['-t', '64', '-j', '1:1:1'])
PROBE_SECONDS = 12                      # a page that takes longer is no gain on the CPU
# The program's own words for what went wrong, which it may say and still end well. Drivers warn of "failed"
# this and that when all is well: those are not looked for
FAILURE = re.compile(r'\bvk[A-Z]\w* failed|(de|en)code image .* failed')


class Failed(Exception):
    """why the graphics card cannot do it"""


def release():
    """(url, sha256, program, libraries) for this machine, or None where there is none"""
    return RELEASES.get((sys.platform, platform.machine()))


def files():
    """the model, the libraries and the program, as they are named in the archive; the program last"""
    r = release()
    return [f'models/{MODEL}.bin', f'models/{MODEL}.param', *r[3], r[2]] if r else []


def installed():
    return bool(release()) and all(os.path.exists(os.path.join(HOME, f)) for f in files())


def fetch(url):
    with urllib.request.urlopen(url) as r:
        return r.read()


def install(download=fetch):
    """Fetch the archive and take files() out of it."""
    url, sha, program, _ = release()
    data = download(url)
    if hashlib.sha256(data).hexdigest() != sha:
        raise Failed('the program downloaded is not the one expected; not kept')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in files():                            # these names only: nothing else in it is written
            path = os.path.join(HOME, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + '.part', 'wb') as f:
                f.write(z.read(name))
            if name == program:
                os.chmod(path + '.part', 0o755)
            os.replace(path + '.part', path)


# ---- the pictures, to it and back ----------------------------------------------------

def key(rgb):
    return hashlib.sha1(repr(rgb.shape).encode() + rgb.tobytes()).hexdigest()


def put(work, rgb):
    """rgb, to be upscaled by upscale(work)"""
    import numpy as np
    from PIL import Image
    path = os.path.join(work, 'in', key(rgb) + '.png')
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = f'{path}.{os.getpid()}.part'                 # another table may want the same picture
    Image.fromarray(np.pad(rgb, ((EDGE, EDGE), (EDGE, EDGE), (0, 0)), mode='edge')).save(part, 'PNG', compress_level=1)
    os.replace(part, path)


def take(work, rgb):
    """rgb upscaled, or None if upscale(work) has not made it"""
    import numpy as np
    from PIL import Image
    path = os.path.join(work, 'out', key(rgb) + '.png')
    if not os.path.exists(path):
        return None
    return np.array(Image.open(path).convert('RGB'))[EDGE * N:-EDGE * N, EDGE * N:-EDGE * N]


def wrong(given, made):
    """why `made` is not `given` upscaled, or None: a driver that goes wrong
    tends to leave black or noise, which its exit code does not tell"""
    import numpy as np
    h, w = given.shape[:2]
    if made.shape != (h * N, w * N, 3):
        return f'a picture came out {made.shape[1]}x{made.shape[0]}, not {w * N}x{h * N}'
    d = np.abs(made.reshape(h, N, w, N, 3).mean((1, 3)) - given).mean(2)        # shrunk back, against what it was
    B = 16
    d = np.pad(d, ((0, -h % B), (0, -w % B)), mode='edge')
    worst = d.reshape(d.shape[0] // B, B, -1, B).mean((1, 3)).max()
    if d.mean() > 32 or worst > 96:                     # good pictures: 12 and 48 at most
        return f'a picture came out wrong (off by {d.mean():.0f} of 255 on average, {worst:.0f} at worst)'
    return None


def run(work, settings, seconds):
    """The program once, over every picture in work/in, into work/out. Raises Failed."""
    import numpy as np
    from PIL import Image
    given, made = os.path.join(work, 'in'), os.path.join(work, 'out')
    shutil.rmtree(made, ignore_errors=True)             # ours, from a try before
    os.makedirs(made)
    command = [os.path.join(HOME, release()[2]), '-m', os.path.join(HOME, 'models'), '-n', MODEL,
               '-i', given, '-o', made, *settings]
    if os.name == 'nt':                                 # no vulkan-1.dll (no driver for it): an exit code, not a box
        import ctypes                                   # that waits for a click; the program inherits this
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002)    # SEM_FAILCRITICALERRORS, SEM_NOGPFAULTERRORBOX
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=seconds)
    except subprocess.TimeoutExpired:
        raise Failed(f'the program had not finished after {seconds:.0f} s') from None
    except OSError as e:
        raise Failed(f'the program cannot be started ({e.strerror})') from None
    log = done.stderr.decode('utf-8', 'replace')
    said = next((line.strip() for line in log.splitlines() if FAILURE.search(line)), '')
    if said:
        raise Failed(said)
    if done.returncode:
        last = (log.strip().splitlines() or [''])[-1].strip()
        raise Failed(f'the program ended with {done.returncode}' + (f': {last}' if last else ''))
    # the devices it lists ("[0 name]  ...") when all of them are the CPU in disguise
    names = {line[1:line.index(']')].split(' ', 1)[-1] for line in log.splitlines() if line.startswith('[') and ']' in line}
    if names and all(any(s in n.lower() for s in ('llvmpipe', 'swiftshader', 'softpipe')) for n in names):
        raise Failed('there is no graphics card for it here, only the CPU drawing in its place')
    for name in sorted(os.listdir(given)):
        if not name.endswith('.png'):
            continue
        try:
            out = np.array(Image.open(os.path.join(made, name)).convert('RGB'))
        except (OSError, SyntaxError, ValueError):
            raise Failed('a picture is missing or cut short') from None
        why = wrong(np.array(Image.open(os.path.join(given, name)), np.float32), out)
        if why:
            raise Failed(why)


def upscale(work):
    """Every picture in work/in, upscaled into work/out: -> how many. Tried
    again with smaller tiles where it fails. Raises Failed, leaving no out."""
    from PIL import Image
    given = os.path.join(work, 'in')
    names = [n for n in os.listdir(given) if n.endswith('.png')] if os.path.isdir(given) else []
    if not names:
        return 0
    million = sum(a * b for a, b in (Image.open(os.path.join(given, n)).size for n in names)) / 1e6
    for settings in TRIES:
        try:
            run(work, settings, 120 + 30 * million)     # 13 million pixels take a 4090 some 10 s
            return len(names)
        except Failed as e:
            why = e
    shutil.rmtree(os.path.join(work, 'out'), ignore_errors=True)
    raise why


def probe():
    """A picture of a page's size through it: raises Failed where it does not
    work, or too slowly to be worth it."""
    import numpy as np
    if not installed():
        raise Failed('it is not there (python3 tools/gpu_upscale.py fetches it)' if release()
                     else 'there is no program of it for this system')
    blocks = np.random.RandomState(1).randint(0, 256, (26, 21, 3)).astype(np.uint8)
    page = np.repeat(np.repeat(blocks, 16, 0), 16, 1)[:400, :320]
    with tempfile.TemporaryDirectory(dir=os.path.dirname(HOME)) as work:
        put(work, page)
        started = time.monotonic()
        run(work, TRIES[0], 60)
        took = time.monotonic() - started
    if took > PROBE_SECONDS:
        raise Failed(f'it takes {took:.0f} s a page here: the CPU is as quick')


def main():
    if sys.argv[1:] not in ([], ['--probe']):
        sys.exit(__doc__.strip().split('\n\n')[1])
    try:
        if not sys.argv[1:] and not installed():
            if not release():
                raise Failed('there is no program of it for this system')
            print('fetching it (about 50 MB)', flush=True)
            install()
        probe()
    except (Failed, OSError) as e:
        sys.exit(f'not upscaling on the graphics card: {e}')
    print('the graphics card can upscale')


if __name__ == '__main__':
    main()
