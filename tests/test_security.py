"""Modelldateien werden eingeschränkt geladen; Ultralytics bleibt ohne Netzwerkzugriff."""

import os

import pytest
import torch

from ki_local.paths import UNTRUSTED_MODEL, configure_runtime
from yolo_models.predict import Predictor


class Payload:
    def __init__(self, marker):
        self.marker = marker

    def __reduce__(self):
        return (open, (str(self.marker), "w"))


def test_crafted_checkpoint_is_rejected_without_running_code(tmp_path):
    marker = tmp_path / "ausgefuehrt.txt"
    checkpoint = tmp_path / "praepariert.pt"
    torch.save({"model": Payload(marker)}, checkpoint)
    with pytest.raises(ValueError, match="Sicherheitsgründen"):
        Predictor(checkpoint)
    assert not marker.exists()
    assert "Sicherheitsgründen" in UNTRUSTED_MODEL


def test_runtime_forces_offline_and_restricted_loading(monkeypatch):
    monkeypatch.setenv("YOLO_OFFLINE", "false")
    monkeypatch.setenv("ULTRALYTICS_SAFE_LOAD", "0")
    configure_runtime()
    assert os.environ["YOLO_OFFLINE"] == "true"
    assert os.environ["ULTRALYTICS_SAFE_LOAD"] == "1"
    assert os.environ["YOLO_AUTOINSTALL"] == "false"


def test_reveal_never_opens_application_bundles(tmp_path):
    from display.app import revealable_folder

    bundle = tmp_path / "Unterricht" / "Trojaner.app" / "Contents"
    bundle.mkdir(parents=True)
    (tmp_path / "Unterricht" / "bild.png").write_bytes(b"x")
    assert revealable_folder(bundle.parent) == tmp_path / "Unterricht"
    assert revealable_folder(bundle) == bundle  # Unterordner eines Bundles ist nur ein Ordner
    assert revealable_folder(tmp_path / "Unterricht" / "bild.png") == tmp_path / "Unterricht"
    assert revealable_folder(tmp_path / "Unterricht") == tmp_path / "Unterricht"
