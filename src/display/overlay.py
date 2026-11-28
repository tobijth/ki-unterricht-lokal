"""Eigene Beschriftung (Soll) gestrichelt über die Erkennung (Ist) zeichnen."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen


def draw_expected(pixmap, boxes):
    """``boxes``: [(Name, Farbe, [links, oben, Breite, Höhe] normalisiert)]."""
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    width, height = pixmap.width(), pixmap.height()
    line = max(2, round(min(width, height) / 250))
    font = painter.font()
    font.setPixelSize(max(11, line * 6))
    painter.setFont(font)
    for name, color, (left, top, box_width, box_height) in boxes:
        rect = QRectF(left * width, top * height, box_width * width, box_height * height)
        painter.setPen(QPen(QColor(color), line, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        text = f"Soll: {name}"
        metrics = painter.fontMetrics()
        label = QRectF(
            rect.left(), rect.bottom(), metrics.horizontalAdvance(text) + 8, metrics.height() + 2
        )
        if label.bottom() > height:
            label.moveBottom(rect.top())
        painter.fillRect(label, QColor(color))
        painter.setPen(QColor("#111111"))
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    return pixmap
