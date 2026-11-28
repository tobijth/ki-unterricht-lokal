"""Ausgewählte offizielle YOLO26-Detektionsmodelle für den Einrichtungsassistenten."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

# Quelle: https://github.com/ultralytics/assets/releases/expanded_assets/v8.4.0
RELEASE = "https://github.com/ultralytics/assets/releases/download/v8.4.0"


@dataclass(frozen=True)
class ModelSpec:
    key: str
    title: str
    description: str
    size_mb: float
    sha256: str

    @property
    def filename(self):
        return f"{self.key}.pt"

    @property
    def url(self):
        return f"{RELEASE}/{self.filename}"


MODELS = (
    ModelSpec(
        "yolo26n",
        "YOLO26 Nano",
        "Kleinster Einstieg für lokale Experimente.",
        5.6,
        "9b09cc8bf347f0fc8a5f7657480587f25db09b34bf33b0652110fb03a8ad4fef",
    ),
    ModelSpec(
        "yolo26s",
        "YOLO26 Small",
        "Größeres Modell mit höherem Rechenbedarf.",
        20.5,
        "646f8bc3fe0a656803d95c294f7852321748cb29d13466a1af8862e2db384a1b",
    ),
    ModelSpec(
        "yolo26m",
        "YOLO26 Medium",
        "Weitere Modellgröße zum Vergleichen.",
        44.3,
        "401cea9ab23ad19246ff7744859816bc599f350e93c9dd30367b6f0a0745d0b7",
    ),
)
MODEL_BY_KEY = {model.key: model for model in MODELS}


def matches_model(path: Path, spec: ModelSpec, cancelled=None) -> bool:
    if not path.is_file():
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            if cancelled and cancelled():
                raise InterruptedError("Einrichtung abgebrochen.")
            digest.update(chunk)
    return digest.hexdigest() == spec.sha256
