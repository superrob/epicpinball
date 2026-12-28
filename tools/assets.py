#!/usr/bin/env python3
"""
assets.py - offer to build the optional pictures: HD tables (--hd), 3D
tables (--3d) and the backbox art (--backbox). setup.sh, build-linux.sh and
Setup.cmd run this once the game is built.

    python3 tools/assets.py             # ask about what is not built yet
    python3 tools/assets.py --hd --3d --backbox   # build those without asking
    python3 tools/assets.py --jobs 1            # HD and 3D tables one at a time, not side by side

What it builds, it builds from your copy, into work/ (docs/remaster.md, "HD
tables" and "The backbox"; docs/3d.md). The Python packages it needs go into
work/hd/venv, and Real-ESRGAN's model into work/hd/: nothing is installed
outside this folder. The backbox art also needs librsvg's rsvg-convert, which
it does not install: without it, it says how to.
With no terminal to ask at, it builds nothing.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import conformance  # noqa: E402  (where the built game is)

HD = os.path.join(ROOT, 'work', 'hd')
SCENES = os.path.join(ROOT, 'work', '3d')
BACKBOX = os.path.join(ROOT, 'work', 'backbox')
VENV = os.path.join(HD, 'venv')
PYTHON = os.path.join(VENV, 'Scripts', 'python.exe') if os.name == 'nt' else os.path.join(VENV, 'bin', 'python')
MODEL = os.path.join(HD, 'RealESRGAN_x4plus_anime_6B.pth')
MODEL_URL = 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.2.4/RealESRGAN_x4plus_anime_6B.pth'
TABLES = range(1, 14)
AS_DRAWN = 8        # Enigma: neither --hd nor the upscaled 3D has it (docs/3d.md)


def stale(path, *sources):
    """Not there, or older than what it is made from."""
    if not os.path.exists(path):
        return True
    built = os.path.getmtime(path)
    return any(os.path.getmtime(s) > built for s in sources)


def hd_wanting():
    return [n for n in TABLES if n != AS_DRAWN and not os.path.exists(os.path.join(HD, f'table{n}.hd'))]


def scenes_wanting(upscaled):
    builder = os.path.join(ROOT, 'tools', 'table3d.py')
    return [n for n in TABLES if not (upscaled and n == AS_DRAWN)
            and stale(os.path.join(SCENES, f'table{n}{"-hd" if upscaled else ""}.e3d'),
                      builder, os.path.join(ROOT, 'tools', 'tables3d', f'table{n}.json'))]


def backbox_wanting():
    return [n for n in TABLES if not os.path.exists(os.path.join(BACKBOX, f'table{n}.png'))]


def rsvg_missing():
    """How to get rsvg-convert, or None when it is there."""
    if shutil.which('rsvg-convert'):
        return None
    if sys.platform == 'darwin':
        return 'brew install librsvg cairo pkgconf'
    if os.name == 'nt':
        return 'put rsvg-convert.exe (librsvg) on PATH'
    return ('Debian, Ubuntu: sudo apt install librsvg2-bin libcairo2-dev pkg-config; '
            'Arch: sudo pacman -S librsvg cairo')


def has(*modules):
    if not os.path.exists(PYTHON):
        return False
    return subprocess.run([PYTHON, '-c', 'import ' + ', '.join(modules)], capture_output=True).returncode == 0


def model_sha():
    """The model hd_tables.py was made with (it cannot be imported without numpy)."""
    text = open(os.path.join(ROOT, 'tools', 'hd_tables.py'), encoding='utf-8').read()
    return re.search(r"MODEL_SHA256 = '([0-9a-f]{64})'", text).group(1)


def run(*cmd):
    env = dict(os.environ, PYTHONWARNINGS='ignore::DeprecationWarning')     # they bury how far it is
    if subprocess.run(list(cmd), cwd=ROOT, env=env).returncode:
        raise RuntimeError(f'{" ".join(os.path.basename(c) for c in cmd[:3])} failed (above)')


def say(text):
    print(text, flush=True)     # before what a child writes, piped too


def clock(seconds):
    s = int(seconds + 0.5)
    return f'{s // 60} min {s % 60:02d} s' if s >= 60 else f'{s} s'


def each(what, tables, *cmd):
    """The tool once a table, one at a time, saying how far it is and about how long is left."""
    say(f'\n{what}: {len(tables)} to build')
    started = time.monotonic()
    for done, n in enumerate(tables):
        left = ''
        if done:
            left = f', about {clock((time.monotonic() - started) / done * (len(tables) - done))} left'
        say(f'[{done + 1}/{len(tables)}] table {n}{left}')
        run(*cmd, str(n))
    say(f'{what}: done in {clock(time.monotonic() - started)}')


def at_once(what, tables, *cmd):
    """The tool for all of them: it builds several side by side, and says how
    far it is (tools/hd_tables.py)."""
    say(f'\n{what}: {len(tables)} to build')
    started = time.monotonic()
    try:
        run(*cmd, *map(str, tables))
    except RuntimeError:                    # the tool has said which table; run() would name the first
        raise RuntimeError(f'{what} (above)') from None
    say(f'{what}: done in {clock(time.monotonic() - started)}')


def download(url):
    """The file, saying how far it is."""
    with urllib.request.urlopen(url) as r:
        size, data, shown = int(r.headers.get('Content-Length') or 0), bytearray(), 0
        while True:
            part = r.read(1 << 16)
            if not part:
                return bytes(data)
            data += part
            tenth = len(data) * 10 // size if size else 0
            if tenth > shown:
                shown = tenth
                say(f'    {min(tenth, 10) * 10}% of {size / 1e6:.0f} MB')


def tools(upscale, cairo=False):
    """The venv, its packages, and for upscaling the model."""
    if not os.path.exists(PYTHON):
        say('  making work/hd/venv')
        if subprocess.run([sys.executable, '-m', 'venv', VENV]).returncode:
            raise RuntimeError('python cannot make a venv (Debian, Ubuntu: sudo apt install python3-venv); '
                               'remove work/hd/venv before trying again')
    modules, packages = ['numpy', 'PIL'], ['numpy', 'pillow']
    if upscale:
        modules += ['torch', 'spandrel', 'packaging']
        packages += ['torch', 'spandrel', 'packaging']
    if cairo:
        modules += ['cairo']
        packages += ['pycairo']
    if not has(*modules):
        say('  installing ' + ', '.join(packages) + ' into work/hd/venv')
        cpu = []
        if upscale and sys.platform != 'darwin':        # torch without the CUDA gigabytes
            cpu = ['--index-url', 'https://download.pytorch.org/whl/cpu', '--extra-index-url', 'https://pypi.org/simple']
        run(PYTHON, '-m', 'pip', 'install', '--disable-pip-version-check', *cpu, *packages)
    if upscale and not os.path.exists(MODEL):
        say("  downloading Real-ESRGAN's model")
        data = download(MODEL_URL)
        if hashlib.sha256(data).hexdigest() != model_sha():
            raise RuntimeError('the model downloaded is not the one expected; not kept')
        with open(MODEL, 'wb') as f:
            f.write(data)


def ask(question):
    try:
        return input(f'{question} [y/N] ').strip().lower() in ('y', 'yes')
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def main():
    args = sys.argv[1:]
    jobs = []
    if '--jobs' in args:
        i = args.index('--jobs')
        jobs, args = args[i:i + 2], args[:i] + args[i + 2:]
        if len(jobs) != 2 or not jobs[1].isdigit() or not int(jobs[1]):
            sys.exit(__doc__.strip())
    if any(a not in ('--hd', '--3d', '--backbox') for a in args):
        sys.exit(__doc__.strip())
    if not os.path.exists(conformance.EXE) or not os.path.exists(os.path.join(ROOT, 'original', 'EP1.EXE')):
        if args:
            sys.exit('build the game first (README)')
        return 0
    want_hd, want_3d, want_backbox = '--hd' in args, '--3d' in args, '--backbox' in args
    if want_backbox and rsvg_missing():
        sys.exit(f'--backbox needs rsvg-convert: {rsvg_missing()}')
    if not args:
        hd, scenes = hd_wanting(), sorted(set(scenes_wanting(False)) | (set(scenes_wanting(True)) if not hd_wanting() else set()))
        backbox = backbox_wanting()
        if not hd and not scenes and not backbox:
            return 0
        if not sys.stdin.isatty():
            print('HD tables, 3D tables or backbox art are not all built; to build them: python3 tools/assets.py')
            return 0
        print()
        if hd:
            size = '' if has('torch') else ' It downloads about 250 MB (1.1 GB on disk).'
            want_hd = ask(f'Build the HD tables (--hd)?{size} It takes some minutes.')
        if scenes:
            upscaled = ' Also in the upscaled art, for --3d --hd.' if want_hd or not hd else ''
            want_3d = ask(f'Build the 3D tables (--3d), {len(scenes)} of them?{upscaled} It takes a while: upscaled ones can be minutes a table.')
        if backbox and rsvg_missing():
            print(f'The backbox art (--backbox, for a cabinet) needs rsvg-convert first: {rsvg_missing()}\n'
                  'Then: python3 tools/assets.py')
        elif backbox:
            want_backbox = ask(f'Build the backbox art (--backbox, for a cabinet) for {len(backbox)} tables?')
    if not want_hd and not want_3d and not want_backbox:
        return 0

    upscale_3d = want_3d and (want_hd or not hd_wanting())     # --3d --hd's art goes with --hd
    try:
        tools(want_hd or upscale_3d, want_backbox)
        if want_hd and hd_wanting():
            at_once('HD tables', hd_wanting(), PYTHON, 'tools/hd_tables.py', *jobs)
        if want_3d and scenes_wanting(False):
            at_once('3D tables', scenes_wanting(False), PYTHON, 'tools/table3d.py', *jobs)
        if upscale_3d and scenes_wanting(True):
            at_once('3D tables, upscaled', scenes_wanting(True), PYTHON, 'tools/table3d.py', '--scaler', 'realesrgan', *jobs)
        if want_backbox and backbox_wanting():
            each('Backbox art', backbox_wanting(), PYTHON, 'tools/backbox_art.py')
    except (RuntimeError, OSError) as e:
        print(f'\nNot all built: {e}\nThe game itself is fine. To try again: python3 tools/assets.py', file=sys.stderr)
        return 1
    print('\nBuilt. --hd, --3d and --cabinet --backbox show them.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
