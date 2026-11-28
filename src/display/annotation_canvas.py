"""Rechtecke direkt auf dem Bild zeichnen, auswählen und anpassen."""

from copy import deepcopy

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPen

from display.image_canvas import ImagePreview
from display.shortcuts import DELETE_KEYS


class AnnotationCanvas(ImagePreview):
    rectangle_drawn = Signal(object, str)
    rectangle_changed = Signal(str, object)
    selection_changed = Signal(object)
    delete_requested = Signal()
    blocked = Signal(str)

    def __init__(self):
        super().__init__()
        self.setDragMode(self.DragMode.NoDrag)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Rechtecke zur gewählten Klasse zeichnen")
        self.setToolTip(
            "Ziehen: Rechteck der gewählten Klasse zeichnen · Klick: Ebene auswählen\n"
            "Ecke ziehen: Größe ändern · ausgewählte Kante ziehen: verschieben\n"
            "Scrollrad: Zoom · Alt+Ziehen oder mittlere Maustaste: verschieben · Esc: abbrechen"
        )
        self.boxes = []
        self.classes = {}
        self.active_class = None
        self.selected = None
        self.mode = None
        self.draft = QRectF()
        self.original_rect = QRectF()
        self.anchor = QPointF()
        self.last_position = None
        self.crosshair = None  # Mausposition für Hilfslinien beim Zeichnen
        self.setMouseTracking(True)

    def set_image(self, pixmap):
        self.mode = None
        super().set_image(pixmap)
        self.update_cursor()

    def set_classes(self, classes, active):
        self.classes = {item["id"]: item for item in classes}
        self.active_class = active
        self.update_cursor()
        self.viewport().update()

    def set_boxes(self, boxes, selected):
        self.boxes = deepcopy(boxes)
        self.selected = selected
        self.viewport().update()

    def update_cursor(self):
        self.setCursor(
            Qt.CursorShape.CrossCursor
            if self.active_class and not self.original.isNull()
            else Qt.CursorShape.ArrowCursor
        )

    def scene_rect(self, box):
        x, y, width, height = box["rect"]
        return QRectF(
            x * self.image_rect.width(),
            y * self.image_rect.height(),
            width * self.image_rect.width(),
            height * self.image_rect.height(),
        )

    def normalized(self, rect):
        rect = rect.normalized().intersected(self.image_rect)
        return [
            rect.x() / self.image_rect.width(),
            rect.y() / self.image_rect.height(),
            rect.width() / self.image_rect.width(),
            rect.height() / self.image_rect.height(),
        ]

    def point(self, position):
        point = self.mapToScene(position)
        return QPointF(
            max(0, min(point.x(), self.image_rect.width())),
            max(0, min(point.y(), self.image_rect.height())),
        )

    def selected_box(self):
        return next(
            (box for box in self.boxes if box["id"] == self.selected and box.get("visible", True)),
            None,
        )

    def grip(self, position):
        box = self.selected_box()
        if not box:
            return None
        rect = self.mapFromScene(self.scene_rect(box)).boundingRect()
        corners = [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft()]
        for index, corner in enumerate(corners):
            if (corner - position).manhattanLength() <= 10:
                return index
        if rect.adjusted(-5, -5, 5, 5).contains(position) and not rect.adjusted(
            5, 5, -5, -5
        ).contains(position):
            return "move"
        return None

    def mousePressEvent(self, event):
        if self.original.isNull():
            return
        self.setFocus()
        position = event.position().toPoint()
        if event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton
            and event.modifiers() & Qt.KeyboardModifier.AltModifier
        ):
            self.mode = "pan"
            self.last_position = position
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        if not self.image_rect.contains(self.mapToScene(position)):
            return
        self.anchor = self.point(position)
        grip = self.grip(position)
        if grip is not None:
            self.original_rect = self.scene_rect(self.selected_box())
            self.draft = QRectF(self.original_rect)
            self.mode = "move" if grip == "move" else "resize"
            self.corner = grip
        elif self.active_class:
            self.mode = "draw"
            self.drawing_class = self.active_class
            self.draft = QRectF(self.anchor, self.anchor)
        else:
            self.mode = "select"
        event.accept()

    def mouseMoveEvent(self, event):
        position = event.position().toPoint()
        self.crosshair = None
        if self.mode == "pan":
            delta = position - self.last_position
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            self.last_position = position
        elif self.mode == "draw":
            self.draft = QRectF(self.anchor, self.point(position)).normalized()
            self.crosshair = position
        elif self.mode == "move":
            delta = self.point(position) - self.anchor
            rect = self.original_rect.translated(delta)
            rect.moveLeft(max(0, min(rect.left(), self.image_rect.width() - rect.width())))
            rect.moveTop(max(0, min(rect.top(), self.image_rect.height() - rect.height())))
            self.draft = rect
        elif self.mode == "resize":
            opposites = [
                self.original_rect.bottomRight(),
                self.original_rect.bottomLeft(),
                self.original_rect.topLeft(),
                self.original_rect.topRight(),
            ]
            self.draft = QRectF(opposites[self.corner], self.point(position)).normalized()
        elif not self.original.isNull():
            grip = self.grip(position)
            if grip == "move":
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            elif grip is not None:
                self.setCursor(
                    Qt.CursorShape.SizeFDiagCursor
                    if grip in (0, 2)
                    else Qt.CursorShape.SizeBDiagCursor
                )
            else:
                self.update_cursor()
                if self.active_class:
                    self.crosshair = position
        self.viewport().update()
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.mode is None:
            return
        mode = self.mode
        self.mode = None
        screen = self.mapFromScene(self.draft).boundingRect()
        valid = screen.width() >= 4 and screen.height() >= 4 and not self.draft.isEmpty()
        if mode == "draw" and valid:
            self.rectangle_drawn.emit(self.normalized(self.draft), self.drawing_class)
        elif mode in ("move", "resize") and valid and self.draft != self.original_rect:
            self.rectangle_changed.emit(self.selected, self.normalized(self.draft))
        elif mode in ("draw", "select"):
            point = self.mapToScene(event.position().toPoint())
            selected = next(
                (
                    box["id"]
                    for box in reversed(self.boxes)
                    if box.get("visible", True) and self.scene_rect(box).contains(point)
                ),
                None,
            )
            self.selection_changed.emit(selected)
            if mode == "select" and selected is None:
                self.blocked.emit("Wähle oben eine Klasse oder lege mit + eine neue an.")
        self.update_cursor()
        self.viewport().update()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.mode:
                self.mode = None
                self.viewport().update()
            else:
                self.selection_changed.emit(None)
            self.update_cursor()
            event.accept()
        elif event.key() in DELETE_KEYS:
            self.delete_requested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def drawForeground(self, painter, _rect):
        if self.original.isNull():
            return
        painter.save()
        painter.resetTransform()
        image = (
            self.mapFromScene(self.image_rect).boundingRect().intersected(self.viewport().rect())
        )
        painter.setClipRect(image)
        self.caption_bounds = image
        self.caption_rects = []
        for box in self.boxes:
            if not box.get("visible", True):
                continue
            rect = (
                self.draft
                if box["id"] == self.selected and self.mode in ("move", "resize")
                else self.scene_rect(box)
            )
            self.paint_box(
                painter, rect, self.classes.get(box["class_id"], {}), box["id"] == self.selected
            )
        if self.mode == "draw":
            self.paint_box(
                painter, self.draft, self.classes.get(self.drawing_class, {}), False, draft=True
            )
        if self.crosshair is not None and image.contains(self.crosshair):
            # Hilfslinien über das ganze Bild erleichtern das genaue Ansetzen an Kanten.
            cls = self.classes.get(self.drawing_class if self.mode == "draw" else self.active_class)
            color = QColor(cls["color"] if cls else "#ffffff")
            color.setAlpha(150)
            painter.setPen(QPen(color, 1, Qt.PenStyle.DashLine))
            x, y = self.crosshair.x(), self.crosshair.y()
            painter.drawLine(image.left(), y, image.right(), y)
            painter.drawLine(x, image.top(), x, image.bottom())
        painter.restore()

    def leaveEvent(self, event):
        self.crosshair = None
        self.viewport().update()
        super().leaveEvent(event)

    def paint_box(self, painter, scene, cls, selected, *, draft=False):
        rect = self.mapFromScene(scene).boundingRect()
        color = QColor(cls.get("color", "#8ecae6"))
        fill = QColor(color)
        fill.setAlpha(25 if selected else 12)
        painter.fillRect(rect, fill)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(
            QPen(
                color,
                2 if selected else 1.5,
                Qt.PenStyle.DashLine if draft else Qt.PenStyle.SolidLine,
            )
        )
        painter.drawRect(rect)
        if not draft:
            font = painter.font()
            font.setPixelSize(12)
            painter.setFont(font)
            text = painter.fontMetrics().elidedText(
                cls.get("name", "Klasse"),
                Qt.TextElideMode.ElideMiddle,
                max(12, min(200, self.caption_bounds.width() - 8)),
            )
            label = painter.fontMetrics().boundingRect(text).adjusted(-4, -2, 4, 2)
            left = max(
                self.caption_bounds.left(),
                min(rect.left(), self.caption_bounds.right() - label.width()),
            )
            for attempt in range(12):
                top = (
                    rect.top() - label.height() - 1
                    if attempt == 0
                    else rect.top() + (attempt - 1) * (label.height() + 2)
                )
                top = max(
                    self.caption_bounds.top(),
                    min(top, self.caption_bounds.bottom() - label.height()),
                )
                label.moveTopLeft(QPointF(left, top).toPoint())
                if not any(label.intersects(previous) for previous in self.caption_rects):
                    self.caption_rects.append(label)
                    painter.fillRect(label, QColor("#292929"))
                    painter.setPen(QColor("#eeeeee"))
                    painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)
                    break
        if selected:
            painter.setPen(QPen(QColor("#eeeeee"), 1))
            painter.setBrush(color)
            for point in (rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft()):
                painter.drawRect(QRectF(point.x() - 3, point.y() - 3, 6, 6))
