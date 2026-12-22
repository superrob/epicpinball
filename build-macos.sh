#!/bin/sh
# macOS: build-linux.sh builds into build-macos/ there
exec "$(dirname "$0")/build-linux.sh" "$@"
