#!/usr/bin/env sh
set -eu
project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$project_dir"

# Python, Pakete und Caches gehören zu dieser Kopie, nicht zur Systeminstallation.
export KI_PROJECT_ROOT="$project_dir"
export UV_CACHE_DIR="$project_dir/.uv-cache"
export UV_PYTHON_INSTALL_DIR="$project_dir/.python"
export UV_PYTHON_BIN_DIR="$project_dir/.tools"
export UV_PYTHON_INSTALL_BIN=false
export UV_PYTHON_INSTALL_REGISTRY=false
export UV_PYTHON_NO_REGISTRY=true
export UV_PYTHON_PREFERENCE=only-managed
export UV_PROJECT_ENVIRONMENT="$project_dir/.venv"
# Linux: Schrift- und Qt-Caches ebenfalls im Programmordner statt unter ~/.cache.
if [ "$(uname -s)" = Linux ]; then
    export XDG_CACHE_HOME="$project_dir/.cache"
fi

if [ -x "$project_dir/.tools/uv" ]; then
    runtime_uv="$project_dir/.tools/uv"
elif command -v uv >/dev/null 2>&1; then
    runtime_uv=$(command -v uv)
else
    # uv direkt von GitHub laden und gegen die festgelegte Prüfsumme prüfen.
    uv_version=0.11.24
    case "$(uname -s)-$(uname -m)" in
        Darwin-arm64)
            uv_target=aarch64-apple-darwin
            uv_sha256=7578c6087c5cd76981732b1f5d126248101faebdf81016ba780a65ce03653cdf ;;
        Linux-x86_64)
            uv_target=x86_64-unknown-linux-gnu
            uv_sha256=5ce1ad074a78f96c5c8122088bb85a12eb282195bc1453151a48762e4fc31fed ;;
        Linux-aarch64 | Linux-arm64)
            uv_target=aarch64-unknown-linux-gnu
            uv_sha256=e22c66d36a0098b17cff80a8647e0b8c58202af899d4e9eb820fc7ad126435a1 ;;
        *)
            echo "Dieses System wird nicht unterstützt: $(uname -s) $(uname -m)" >&2
            exit 1 ;;
    esac
    tools="$project_dir/.tools"
    archive="$tools/uv-download.tar.gz"
    unpacked="$tools/uv-download"
    url="https://github.com/astral-sh/uv/releases/download/$uv_version/uv-$uv_target.tar.gz"
    mkdir -p "$tools"
    rm -rf "$archive" "$unpacked"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$url" -o "$archive"
    elif command -v wget >/dev/null 2>&1; then
        wget -q "$url" -O "$archive"
    else
        echo "Bitte curl oder uv installieren: https://docs.astral.sh/uv/getting-started/installation/" >&2
        exit 1
    fi
    if command -v sha256sum >/dev/null 2>&1; then
        actual=$(sha256sum "$archive" | cut -d " " -f 1)
    elif command -v shasum >/dev/null 2>&1; then
        actual=$(shasum -a 256 "$archive" | cut -d " " -f 1)
    else
        echo "Weder sha256sum noch shasum gefunden; Download kann nicht geprüft werden." >&2
        rm -f "$archive"
        exit 1
    fi
    if [ "$actual" != "$uv_sha256" ]; then
        echo "Der uv-Download ist beschädigt oder verändert (Prüfsumme stimmt nicht)." >&2
        rm -f "$archive"
        exit 1
    fi
    mkdir -p "$unpacked"
    tar -xzf "$archive" -C "$unpacked"
    mv "$unpacked/uv-$uv_target/uv" "$tools/uv"
    chmod +x "$tools/uv"
    rm -rf "$archive" "$unpacked"
    runtime_uv="$tools/uv"
fi

if [ ! -d "$project_dir/.venv" ] || [ ! -d "$project_dir/.python" ]; then
    echo "Erster Start: Python und Pakete werden in diesen Ordner geladen (etwa 2 GB)."
    echo "Das dauert je nach Internetverbindung einige Minuten. Bitte warten."
fi
echo "KI-Werkstatt wird gestartet …"
exec "$runtime_uv" run --locked --no-dev --project "$project_dir" python -m ki_local "$@"
