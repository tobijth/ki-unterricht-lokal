"""Projektbilder finden und sicher übernehmen; keine GUI-Arbeit in diesem Modul."""

import hashlib
import os
from collections import Counter
from pathlib import Path
from uuid import uuid4

from PySide6.QtGui import QImageReader

from data_tools.prepare import IMAGE_EXTENSIONS, parse_label
from ki_local.project import copy_file_atomic

GENERATED_FOLDERS = {"models", "datasets", "training", "results"}


def check_cancelled(cancelled):
    if cancelled():
        raise InterruptedError("Bildimport abgebrochen.")


def scan_images(folder, cancelled=lambda: False, *, project=True, metadata=None):
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise ValueError(f"Bildordner fehlt: {folder}")
    images, directories = [], []

    def failed(error):
        raise error

    for current, children, files in os.walk(folder, followlinks=False, onerror=failed):
        check_cancelled(cancelled)
        current = Path(current)
        directories.append(current)
        children[:] = sorted(
            name
            for name in children
            if not name.startswith(".")
            and not (current / name).is_symlink()
            and not (project and current == folder and name in GENERATED_FOLDERS)
        )
        for name in files:
            path = current / name
            if (
                not name.startswith(".")
                and path.suffix.lower() in IMAGE_EXTENSIONS
                and not path.is_symlink()
            ):
                images.append(path)
    result = {"images": sorted(images), "directories": directories}
    if project or metadata:
        candidates = {}
        for path in images:
            relative = path.relative_to(folder)
            if relative.parts[0] == "images":
                relative = Path(*relative.parts[1:])
            candidates[path] = list(
                dict.fromkeys(
                    [
                        path.with_suffix(".txt"),
                        (folder / "labels" / relative).with_suffix(".txt"),
                    ]
                )
            )
        usages = Counter(candidate for paths in candidates.values() for candidate in paths)
        result["annotations"] = {
            path: annotation_info(folder, paths, usages) for path, paths in candidates.items()
        }
        result["revisions"] = {
            path: [path.stat().st_mtime_ns, path.stat().st_size]
            for path in images
            if path.is_file()
        }
        result["watched_files"] = images + [
            candidate
            for candidate in usages
            if candidate.is_file()
            and not candidate.is_symlink()
            and candidate.resolve().is_relative_to(folder)
        ]
    return result


def scan_project_media(folder, roots, cancelled=lambda: False):
    folder = Path(folder).resolve()
    result = {
        "entries": [],
        "areas": [],
        "directories": [],
        "watched_files": [],
        "missing_roots": [],
    }
    sources = [{"id": None, "path": str(folder), "name": folder.name}, *roots]
    for source in sources:
        check_cancelled(cancelled)
        path = Path(source["path"])
        if not path.is_absolute():
            path = folder / path
        if source["id"] is not None and path.parent.is_dir():
            result["directories"].append(path.parent)
        area = {
            "id": source["id"],
            "path": path,
            "name": source.get("name", path.name),
            "directories": [],
            "missing": False,
        }
        if not path.is_dir() and source["id"] is not None:
            area["missing"] = True
            result["areas"].append(area)
            result["missing_roots"].append({"id": source["id"], "path": str(path)})
            parent = path.parent
            while not parent.is_dir() and parent != parent.parent:
                parent = parent.parent
            if parent.is_dir():
                result["directories"].append(parent)
            continue
        scanned = scan_images(path, cancelled, project=source["id"] is None, metadata=True)
        area["directories"] = scanned["directories"]
        result["areas"].append(area)
        result["directories"].extend(scanned["directories"])
        result["watched_files"].extend(scanned["watched_files"])
        result["entries"].extend(
            {
                "root_id": source["id"],
                "path": image.relative_to(path).as_posix(),
                "name": image.name,
                "annotation": scanned["annotations"][image],
                "revision": scanned["revisions"].get(image, []),
            }
            for image in scanned["images"]
        )
    return result


def annotation_info(folder, candidates, usages):
    result = {"state": "unlabeled", "path": None, "boxes": 0, "error": "", "rectangles": []}
    existing = [
        path
        for path in candidates
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(folder)
    ]
    if not existing:
        return result
    path = existing[0]
    result["path"] = path.relative_to(folder).as_posix()
    try:
        if usages[path] != 1 or len(existing) != 1:
            raise ValueError("Beschriftung ist nicht eindeutig einem Bild zugeordnet.")
        if path.stat().st_size > 4 * 1024 * 1024:
            raise ValueError("Beschriftungsdatei ist zu groß.")
        text = path.read_text(encoding="utf-8-sig")
        ids = [int(line.split()[0]) for line in text.splitlines() if line.strip()]
        boxes = parse_label(text, max(ids, default=0) + 1, path.name)
        rectangles = []
        for line in text.splitlines():
            if not line.strip():
                continue
            values = line.split()
            x, y, width, height = map(float, values[1:])
            left, top = max(0, x - width / 2), max(0, y - height / 2)
            rectangles.append(
                {
                    "class_index": int(values[0]),
                    "rect": [left, top, min(width, 1 - left), min(height, 1 - top)],
                }
            )
        result.update(
            state="labeled",
            boxes=len(boxes),
            rectangles=rectangles,
            revision=[path.stat().st_mtime_ns, path.stat().st_size],
        )
    except (OSError, ValueError, UnicodeError) as exc:
        result.update(state="invalid", error=str(exc))
    return result


def checksum(path, cancelled):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            check_cancelled(cancelled)
            digest.update(chunk)
    return digest.hexdigest()


def import_images(folder, sources, cancelled=lambda: False):
    folder = Path(folder).resolve()
    existing = scan_images(folder, cancelled)["images"]
    known = {checksum(path, cancelled) for path in existing}
    candidates, problems = set(), []
    for raw in sources:
        check_cancelled(cancelled)
        source = Path(raw).expanduser()
        if source.is_symlink():
            problems.append(f"Verknüpfung übersprungen: {source.name}")
            continue
        source = source.resolve()
        if source.is_dir():
            candidates.update(scan_images(source, cancelled, project=False)["images"])
        elif source.is_file() and source.suffix.lower() in IMAGE_EXTENSIONS:
            candidates.add(source)
        else:
            problems.append(f"Keine unterstützte Bilddatei: {source.name}")
    destination = folder / "images"
    if destination.is_symlink():
        raise ValueError("Der Bilderordner darf keine Verknüpfung sein.")
    destination.mkdir(exist_ok=True)
    copied, duplicates = 0, 0
    for source in sorted(candidates):
        check_cancelled(cancelled)
        try:
            reader = QImageReader(str(source))
            if reader.read().isNull():
                raise ValueError(f"Bild kann nicht gelesen werden: {reader.errorString()}")
            digest = checksum(source, cancelled)
            if digest in known:
                duplicates += 1
                continue
            target = destination / source.name
            if target.exists():
                target = destination / f"{source.stem}-{uuid4().hex[:8]}{source.suffix.lower()}"
            copy_file_atomic(source, target)
            known.add(digest)
            copied += 1
        except (OSError, ValueError) as exc:
            problems.append(f"{source.name}: {exc}")
    return {
        **scan_images(folder, cancelled),
        "copied": copied,
        "duplicates": duplicates,
        "problems": problems,
    }
