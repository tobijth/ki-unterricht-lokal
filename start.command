#!/bin/sh
# macOS: im Finder öffnen. Apple Silicon auch aus einer Rosetta-Sitzung nativ starten.
set -eu
project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$(uname -s)" = Darwin ]; then
    if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" != 1 ]; then
        echo "Diese Fassung benötigt einen Mac mit Apple-Chip (M1 oder neuer)." >&2
        exit 1
    fi
    macos_major=$(sw_vers -productVersion | cut -d . -f 1)
    if [ "$macos_major" -lt 15 ]; then
        echo "Diese Fassung benötigt macOS 15 oder neuer." >&2
        exit 1
    fi
    exec /usr/bin/arch -arm64 /bin/sh "$project_dir/start.sh" "$@"
fi
exec /bin/sh "$project_dir/start.sh" "$@"
