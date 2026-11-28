import hashlib
import json
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path

import pytest

from ki_local import licensing
from ki_local.paths import ROOT, configure_runtime


def test_locked_dependencies_have_credit_and_original_texts():
    records = licensing.catalog()["components"]
    names = {r["name"] for r in records}
    lock = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))
    assert {p["name"] for p in lock["package"]} - {"ki-unterricht-lokal"} <= names
    for record in records:
        assert record["credit"] and record["license_texts"]
        for item in record["license_texts"]:
            path = licensing.legal_directory() / "third_party" / item["copy"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]


def test_installed_original_notice_is_shown_unchanged():
    distribution = metadata.distribution("pyyaml")
    originals = [p for p in distribution.files if Path(str(p)).name == "LICENSE"]
    assert originals
    original = Path(distribution.locate_file(originals[0]))
    _, documents = licensing.installed_documents()
    document = next(doc for doc in documents if doc.path == original)
    assert document.text() == original.read_text("utf-8")


def test_export_is_offline_and_preserves_original_notices(tmp_path, monkeypatch):
    import socket

    def no_network(*args, **kwargs):
        raise AssertionError("Lizenzexport darf keine Netzwerkverbindung aufbauen.")

    monkeypatch.setattr(socket, "create_connection", no_network)
    destination = tmp_path / "Nachweise mit Leerzeichen – Übung"
    licensing.export_licenses(destination)
    exported = json.loads((destination / "environment.json").read_text("utf-8"))
    assert exported["project_license"] == "AGPL-3.0-only"
    assert next(p for p in exported["packages"] if p["name"] == "pyyaml")["original_documents"]
    assert exported["documents"]
    for document in exported["documents"]:
        copy = destination / document["copy"]
        assert hashlib.sha256(copy.read_bytes()).hexdigest() == document["sha256"]
    assert (destination / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    with pytest.raises(FileExistsError):
        licensing.export_licenses(destination)


def test_license_dialog_shows_complete_text_and_filters(app):
    from display.licenses import LicensesDialog

    dialog = LicensesDialog()
    dialog.search.setText("Projekt · LICENSE")
    assert dialog.body.toPlainText() == (ROOT / "LICENSE").read_text("utf-8")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in dialog.body.toPlainText()
    dialog.search.setText("SOURCE_CODE")
    assert "BIBLIOTHEKEN AUSTAUSCHEN" in dialog.body.toPlainText()
    dialog.search.setText("keine-passende-lizenz-1234")
    assert "Keine passenden" in dialog.body.toPlainText()


def test_font_license_added_even_when_font_copies_exist(tmp_path, monkeypatch):
    monkeypatch.setenv("YOLO_CONFIG_DIR", str(tmp_path))
    font_dir = tmp_path / "Ultralytics"
    font_dir.mkdir()
    for name in ("Arial.ttf", "Arial.Unicode.ttf"):
        (font_dir / name).write_bytes(b"existing font")
    configure_runtime()
    import matplotlib

    original = Path(matplotlib.get_data_path()) / "fonts/ttf/LICENSE_DEJAVU"
    assert (font_dir / "LICENSE_DEJAVU").read_bytes() == original.read_bytes()
    assert (font_dir / "Arial.ttf").read_bytes() == b"existing font"


def test_license_cli_does_not_start_gui_or_create_runtime_directories(tmp_path):
    import os

    environment = {
        **os.environ,
        "KI_PROJECT_ROOT": str(tmp_path / "runtime"),
        "PYTHONIOENCODING": "utf-8",
    }
    result = subprocess.run(
        [sys.executable, "-m", "ki_local", "--licenses"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=environment,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "AGPL-3.0-only" in result.stdout
    assert not (tmp_path / "runtime").exists()
