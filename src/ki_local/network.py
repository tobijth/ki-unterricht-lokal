"""Downloads ohne zusätzliche Abhängigkeit; fertige Dateien werden atomar übernommen."""

import hashlib
import os
import tempfile
import urllib.request
from pathlib import Path


def download(
    url: str,
    destination: Path,
    max_bytes: int = 100_000_000,
    *,
    on_progress=None,
    cancelled=None,
    sha256=None,
    timeout=60,
) -> Path:
    def check_cancelled():
        if cancelled and cancelled():
            raise InterruptedError("Download abgebrochen.")

    check_cancelled()
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "KI-Unterricht-Lokal/0.1"})
    temporary = None
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw_length = response.headers.get("Content-Length", "")
            total = int(raw_length) if raw_length.isdigit() else 0
            if total > max_bytes:
                raise ValueError("Download überschreitet die erlaubte Dateigröße.")
            digest = hashlib.sha256()
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
                temporary = Path(stream.name)
                size = 0
                check_cancelled()
                if on_progress:
                    on_progress(0, total)
                while chunk := response.read(64 * 1024):
                    check_cancelled()
                    size += len(chunk)
                    if size > max_bytes:
                        raise ValueError("Download überschreitet die erlaubte Dateigröße.")
                    stream.write(chunk)
                    digest.update(chunk)
                    if on_progress:
                        on_progress(size, total)
        if not size:
            raise ValueError("Der Download ist leer.")
        if total and size != total:
            raise ValueError("Download ist unvollständig. Bitte erneut versuchen.")
        if sha256 and digest.hexdigest() != sha256:
            raise ValueError("Die Prüfsumme des Downloads stimmt nicht. Bitte erneut versuchen.")
        check_cancelled()
        os.replace(temporary, destination)
        return destination
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
