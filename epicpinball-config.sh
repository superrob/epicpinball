#!/bin/sh
# The settings tool (docs/config.md), in the game's folder so it finds saves/
cd "$(dirname "$0")" || exit 1
BUILD=build-linux
[ "$(uname)" = Darwin ] && BUILD=build-macos
exec $BUILD/epicpinball-config "$@"
