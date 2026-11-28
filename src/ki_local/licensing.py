"""Offline verfügbare Lizenztexte und Nachweise der installierten Umgebung."""

import hashlib
import json
import platform
import re
import shutil
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

SOURCE_URL = "https://github.com/tobijth/ki-unterricht-lokal"
PROJECT_LICENSE = "AGPL-3.0-only"
LEGAL_FILES = ("NOTICE", "LICENSE", "THIRD_PARTY_NOTICES.txt", "SOURCE_CODE.txt")


def legal_directory() -> Path:
    bundled = Path(__file__).resolve().parent / "resources" / "legal"
    if bundled.is_dir():
        return bundled
    return Path(__file__).resolve().parents[2]


def catalog() -> dict:
    return json.loads((legal_directory() / "third_party/components.json").read_text("utf-8"))


@dataclass(frozen=True)
class LicenseDocument:
    title: str
    path: Path
    origin: str

    def text(self) -> str:
        return self.path.read_text(encoding="utf-8", errors="replace")


def bundled_documents() -> list[LicenseDocument]:
    root = legal_directory()
    documents = [LicenseDocument(name, root / name, "Projekt") for name in LEGAL_FILES]
    documents.extend(
        LicenseDocument(
            str(path.relative_to(root / "third_party")), path, "Mitgelieferter Nachweis"
        )
        for path in sorted((root / "third_party/licenses").rglob("*"))
        if path.is_file()
    )
    return documents


def _is_notice(path) -> bool:
    name = Path(str(path)).name.lower()
    return name.startswith(("license", "licence", "copying", "copyright", "notice")) or (
        name.endswith((".spdx.json", ".cdx.json"))
    )


def installed_documents() -> tuple[list[dict], list[LicenseDocument]]:
    """Originale auch aus nativen Paket-Unterordnern erhalten, ohne Bibliotheken zu laden."""
    records, documents = [], []
    components = {record["name"]: record for record in catalog()["components"]}
    for distribution in sorted(metadata.distributions(), key=lambda d: d.metadata["Name"].lower()):
        name = re.sub(r"[-_.]+", "-", distribution.metadata["Name"]).lower()
        if name == "ki-unterricht-lokal":
            continue
        component = components.get(name, {})
        count = 0
        for item in distribution.files or ():
            if _is_notice(item):
                path = Path(distribution.locate_file(item))
                if path.is_file():
                    documents.append(
                        LicenseDocument(f"{name}-{distribution.version}/{item}", path, str(item))
                    )
                    count += 1
        # NVIDIA stellt den Urheber- und Lizenztext direkt im Modulheader bereit.
        if name == "nvidia-ml-py" and count == 0:
            path = Path(distribution.locate_file("pynvml.py"))
            if path.is_file():
                documents.append(LicenseDocument(f"{name}/pynvml.py", path, "Originalmodul"))
                count += 1
        records.append(
            {
                "name": name,
                "version": distribution.version,
                "license": component.get("license", "Nicht im geprüften Katalog; prüfen"),
                "license_expression": distribution.metadata.get("License-Expression"),
                "original_documents": count,
                "scope": component.get("scope", "Nicht im geprüften Katalog"),
                "catalog_version_matches": distribution.version in component.get("versions", []),
            }
        )
    python_license = (
        Path(sys.base_prefix)
        / "lib"
        / (f"python{sys.version_info.major}.{sys.version_info.minor}")
        / "LICENSE.txt"
    )
    for path in (python_license, Path(sys.base_prefix) / "LICENSE.txt"):
        if path.is_file():
            documents.append(LicenseDocument("Python/LICENSE.txt", path, "Installierte Laufzeit"))
            break
    return records, documents


def qt_runtime_version() -> str:
    try:
        from PySide6.QtCore import qVersion

        return qVersion()
    except (ImportError, OSError):
        return "nicht verfügbar"


def environment_summary() -> str:
    records, _ = installed_documents()
    lines = [
        f"KI-Werkstatt · {PROJECT_LICENSE}",
        "Ohne Gewährleistung, soweit gesetzlich zulässig; siehe LICENSE.",
        f"Anwendungsquellen: {SOURCE_URL}",
        "",
        "Qt / PySide6 / Shiboken: LGPL-3.0, dynamisch geladen.",
        "Copyright The Qt Company Ltd. und weitere Beitragsurheber.",
        "Austausch und Reverse Engineering zur Fehlersuche an Bibliotheksänderungen erlaubt.",
        "Vollständige Lizenztexte und Anleitung zum Quellcodezugang liegen bei.",
        "",
        f"Installiert: Python {platform.python_version()} · {platform.system()}",
        f"Qt-Laufzeit: {qt_runtime_version()}",
    ]
    lines.extend(f"{r['name']} {r['version']} · {r['license']}" for r in records)
    lines.extend(["", catalog()["coverage"]])
    return "\n".join(lines)


def export_licenses(destination: Path) -> Path:
    """In einen neuen Ordner exportieren; niemals vorhandene Nutzerdaten überschreiben."""
    destination.mkdir(parents=True, exist_ok=False)
    root = legal_directory()
    for name in LEGAL_FILES:
        shutil.copyfile(root / name, destination / name)
    shutil.copytree(root / "third_party", destination / "third_party")
    records, documents = installed_documents()
    files = []
    for index, document in enumerate(documents):
        # Nur selbst erzeugte Dateinamen verwenden, keine Pfade aus Paketmetadaten.
        filename = re.sub(r"[^a-zA-Z0-9._-]", "_", document.path.name)
        relative = Path("installed") / f"{index:04d}-{filename}"
        target = destination / relative
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(document.path, target)
        files.append(
            {
                "title": document.title,
                "origin": document.origin,
                "copy": relative.as_posix(),
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            }
        )
    manifest = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "qt": qt_runtime_version(),
        "project_license": PROJECT_LICENSE,
        "scope": "Installierte Hinweise; kein vollständiges Bibliotheksquellarchiv.",
        "packages": records,
        "documents": files,
        "missing_original_notices": [r["name"] for r in records if not r["original_documents"]],
    }
    (destination / "environment.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return destination
