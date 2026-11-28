"""Lokale Vorhersage ohne impliziten Modelldownload."""

import threading
from pathlib import Path

from ki_local.paths import load_yolo


class Predictor:
    def __init__(self, model_path: Path):
        path = model_path.expanduser().resolve()
        if not path.is_file() or path.suffix.lower() != ".pt":
            raise ValueError("Bitte eine vorhandene .pt-Modelldatei auswählen.")
        self.path = path
        self.model = load_yolo(path)
        if self.model.task != "detect":
            raise ValueError("Bitte ein YOLO-Modell für Objekterkennung verwenden.")
        self.lock = threading.Lock()

    def predict(self, source, confidence: float = 0.25, image_size: int = 416, device: str = "cpu"):
        with self.lock:
            return self.model.predict(
                source=source,
                conf=confidence,
                imgsz=image_size,
                device=device,
                verbose=False,
                save=False,
            )[0]


def detections(result) -> list[dict]:
    return [
        {
            "class_id": int(box.cls.item()),
            "class_name": result.names[int(box.cls.item())],
            "confidence": round(float(box.conf.item()), 4),
            "xyxy": [round(float(value), 2) for value in box.xyxy[0].tolist()],
        }
        for box in result.boxes
    ]
