"""Gemeinsame Bildansicht mit Zoom und proportionalem Einpassen."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView, QSizePolicy


class ImagePreview(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.original = QPixmap()
        self.setObjectName("viewportImage")
        self.scene_data = QGraphicsScene(self)
        self.setScene(self.scene_data)
        self.fitted = True
        self.image_rect = QRectF()
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMinimumSize(32, 32)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    def set_image(self, pixmap):
        self.original = pixmap
        self.scene_data.clear()
        self.resetTransform()
        self.image_rect = QRectF()
        if not pixmap.isNull():
            self.scene_data.addPixmap(pixmap)
            self.image_rect = QRectF(0, 0, pixmap.width(), pixmap.height())
        self.scene_data.setSceneRect(self.image_rect)
        self.fit_image()

    def update_image(self):
        if self.fitted and not self.image_rect.isEmpty():
            self.fitInView(self.image_rect, Qt.AspectRatioMode.KeepAspectRatio)

    def fit_image(self):
        self.fitted = True
        self.update_image()

    def zoom(self, factor):
        if not self.original.isNull() and 0.005 <= self.transform().m11() * factor <= 30:
            self.fitted = False
            self.scale(factor, factor)

    def wheelEvent(self, event):
        self.zoom(1.2 if event.angleDelta().y() > 0 else 1 / 1.2)
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_image()
