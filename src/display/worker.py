"""Hintergrundarbeit für die Oberfläche und Bildumwandlung für Qt."""

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage, QPixmap


class Worker(QThread):
    """Eine Funktion außerhalb des GUI-Threads ausführen und das Ergebnis melden."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.succeeded.emit(self.function())
        except Exception as exc:
            self.failed.emit(str(exc))


def array_pixmap(array) -> QPixmap:
    """Ein BGR-Bild aus OpenCV/Ultralytics in eine unabhängige QPixmap kopieren."""
    import numpy as np

    rgb = np.ascontiguousarray(array[..., ::-1])
    image = QImage(
        rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format.Format_RGB888
    )
    return QPixmap.fromImage(image.copy())
