"""Dateiformate für Beschriftungen und Dateidialoge, passend zum lokalen Import."""

from data_tools.prepare import IMAGE_EXTENSIONS

_IMAGE_ORDER = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
IMAGE_SUFFIXES = tuple(suffix for suffix in _IMAGE_ORDER if suffix in IMAGE_EXTENSIONS) + tuple(
    sorted(IMAGE_EXTENSIONS - set(_IMAGE_ORDER))
)
IMAGE_FILTER = "Bilddateien (" + " ".join(f"*{suffix}" for suffix in IMAGE_SUFFIXES) + ")"
MODEL_FILTER = "YOLO-Modell (*.pt)"
PROJECT_FILTER = "KI-Werkstatt-Projekt (*.ki.json project.json)"
ANNOTATION_FILTER = "YOLO-Beschriftungen (*.zip *.txt)"
CLASS_FILTER = "Klassenliste (*.txt)"
