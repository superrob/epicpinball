#!/bin/sh
# Configure and build the native Linux program, build-linux/epicpinball (on
# macOS, build-macos/epicpinball): the
# lifted C (work/gen) on the DOS machine in src/, with SDL2 for the window,
# sound and pad. setup.sh does this and the lift; this rebuilds after a change.
#
#   ./build-linux.sh               # then: build-linux/epicpinball
#   ./build-linux.sh --no-assets   # without the questions about HD, 3D and backbox art
#
# Needs gcc, cmake and SDL2's development files (setup.sh lists the packages)
# and the toolkit: PCRECOMP_HOME, else ../pcrecomp.
set -e
cd "$(dirname "$0")"
ASSETS=1
[ "$1" = --no-assets ] && ASSETS=
BUILD=build-linux
[ "$(uname)" = Darwin ] && BUILD=build-macos
cmake -B $BUILD -DCMAKE_BUILD_TYPE=Release
cmake --build $BUILD -j "$(nproc 2>/dev/null || sysctl -n hw.ncpu)"
# where the tables keep what cabinet feedback and the analog plunger use
if [ -d work/gen/ep1 ] && [ -d original ]; then
    python3 tools/feedback_map.py || echo "build-linux.sh: no feedback map; the game itself is fine" >&2
    python3 tools/dmd_survey.py > /dev/null || echo "build-linux.sh: no DMD maps; the game itself is fine" >&2
fi
# offer to build the HD, 3D and backbox art that is not built (asks; nothing without a terminal)
[ -z "$ASSETS" ] || python3 tools/assets.py || true
