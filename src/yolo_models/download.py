"""Offizielles kleines Startmodell explizit herunterladen und per SHA-256 prüfen."""

import argparse
from pathlib import Path

from ki_local.network import download
from ki_local.paths import DEFAULT_MODEL
from yolo_models.catalog import MODEL_BY_KEY, matches_model

START_MODEL = MODEL_BY_KEY["yolo26n"]
MODEL_URL = START_MODEL.url


def fetch_model(destination: Path = DEFAULT_MODEL) -> Path:
    if matches_model(destination, START_MODEL):
        return destination
    if destination.exists():
        raise ValueError(
            f"{destination} existiert bereits, ist aber nicht das offizielle Startmodell. "
            "Datei umbenennen oder ein anderes Ziel wählen."
        )
    return download(MODEL_URL, destination, max_bytes=30_000_000, sha256=START_MODEL.sha256)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        print(f"Startmodell: {fetch_model()}")
    except Exception as exc:
        parser.exit(1, f"Modelldownload fehlgeschlagen: {exc}\n")


if __name__ == "__main__":
    main()
