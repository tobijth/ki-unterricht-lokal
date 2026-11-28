"""Ein gebautes Wheel isoliert und außerhalb der Quellcodekopie starten."""

import argparse
import os
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--source", type=Path, help="Zugehöriges Quellarchiv mitprüfen")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ki-package-") as directory:
        root = Path(directory)
        package = root / "package"
        with zipfile.ZipFile(args.wheel) as archive:
            forbidden = {
                ".jpg",
                ".jpeg",
                ".png",
                ".webp",
                ".bmp",
                ".pt",
                ".onnx",
                ".engine",
                ".zip",
            }
            assert not any(Path(name).suffix.lower() in forbidden for name in archive.namelist()), (
                "Das Programmpaket darf keine Beispielbilder, Datensätze "
                "oder Modellgewichte enthalten."
            )
            metadata = next(name for name in archive.namelist() if name.endswith("/METADATA"))
            assert "License-Expression: AGPL-3.0-only" in archive.read(metadata).decode("utf-8")
            archive.extractall(package)
        if args.source:
            with tarfile.open(args.source) as archive:
                names = {Path(*Path(name).parts[1:]).as_posix() for name in archive.getnames()}
                assert {
                    "LICENSE",
                    "NOTICE",
                    "SOURCE_CODE.txt",
                    "THIRD_PARTY_NOTICES.txt",
                    "third_party/components.json",
                    "pyproject.toml",
                    "uv.lock",
                    "start.sh",
                    "start.command",
                    "start.cmd",
                    "start.ps1",
                    "src/ki_local/licensing.py",
                    "src/display/licenses.py",
                    "qa/package_check.py",
                    "tests/test_licensing.py",
                } <= names, "Das Quellarchiv muss Anwendung, Einrichtung und Nachweise enthalten."
                assert not any(Path(name).suffix.lower() in forbidden for name in names)
                legal = package / "ki_local/resources/legal"
                prefix = archive.getnames()[0].split("/")[0]
                for name in ("LICENSE", "NOTICE", "SOURCE_CODE.txt", "THIRD_PARTY_NOTICES.txt"):
                    with archive.extractfile(f"{prefix}/{name}") as stream:
                        assert stream.read() == (legal / name).read_bytes()
        environment = {
            **os.environ,
            "PYTHONPATH": str(package),
            "KI_PROJECT_ROOT": str(root / "data"),
            "QT_QPA_PLATFORM": "offscreen",
        }
        check = (
            "from pathlib import Path; import ki_local; "
            f"assert Path(ki_local.__file__).is_relative_to(Path({str(package)!r})); "
            "from ki_local.paths import CONFIG, DEFAULT_CLASSES; "
            "assert (CONFIG/'training.yaml').is_file(); assert DEFAULT_CLASSES.is_file(); "
            "from display.theme import ASSETS; assert (ASSETS/'check.svg').is_file(); "
            "from ki_local.licensing import legal_directory, bundled_documents; "
            "assert legal_directory().is_relative_to(Path(ki_local.__file__).parent); "
            "assert len(bundled_documents()) > 100; "
            "assert 'GNU AFFERO' in (legal_directory()/'LICENSE').read_text(); "
            "from PySide6.QtWidgets import QApplication; app = QApplication([]); "
            "from display.licenses import LicensesDialog; dialog = LicensesDialog(); "
            "assert dialog.entries.count() > 100; dialog.close()"
        )
        subprocess.run(
            [sys.executable, "-c", check],
            cwd=root,
            env=environment,
            check=True,
            timeout=30,
        )
        subprocess.run(
            [sys.executable, "-m", "ki_local", "--smoke-test"],
            cwd=root,
            env=environment,
            check=True,
            timeout=30,
        )
    print("Paket mit Lizenzen geprüft; Lizenzdialog und GUI außerhalb der Quellen erfolgreich.")


if __name__ == "__main__":
    main()
