"""Scrollbare Projektgalerie mit Hintergrund-Thumbnails und Beschriftungsstatus."""

import json
import math
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import (
    QObject,
    QPoint,
    QRect,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QColor, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QStyle,
    QStyledItemDelegate,
)

from data_tools.splits import BADGES, ROLES
from display.shortcuts import DELETE_KEYS

BADGE_COLORS = {"train": "#6c7a89", "val": "#3d7ea6", "test": "#9a6fb0"}

MEDIA_MIME = "application/x-ki-project-media+json"


def media_ids(mime, folder, known):
    if not folder or not mime.hasFormat(MEDIA_MIME):
        return []
    try:
        value = json.loads(bytes(mime.data(MEDIA_MIME)))
        if value.get("project") != str(folder) or not isinstance(value.get("ids"), list):
            return []
        return list(
            dict.fromkeys(
                identifier
                for identifier in value["ids"]
                if isinstance(identifier, str) and identifier in known
            )
        )
    except (ValueError, TypeError, AttributeError):
        return []


class ThumbnailSignals(QObject):
    ready = Signal(object, object)


class ThumbnailTask(QRunnable):
    def __init__(self, key, path, size):
        super().__init__()
        self.key, self.path, self.size = key, path, size
        self.signals = ThumbnailSignals()

    def run(self):
        reader = QImageReader(str(self.path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and (
            size.width() > self.size.width() or size.height() > self.size.height()
        ):
            reader.setScaledSize(size.scaled(self.size, Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        if not image.isNull() and (
            image.width() > self.size.width() or image.height() > self.size.height()
        ):
            image = image.scaled(
                self.size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.signals.ready.emit(self.key, image)


class GalleryDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        record = index.data(Qt.ItemDataRole.UserRole)
        gallery = self.parent()
        outer = option.rect.adjusted(3, 3, -3, -3)
        thumb = QRect(outer.left() + 5, outer.top() + 5, outer.width() - 10, 88)
        annotation = record.get("annotation", {})
        labeled = annotation.get("state") == "labeled" and not record.get("missing")
        state = "○ Offen"
        if labeled:
            state = "✓ Hintergrund" if not annotation.get("boxes") else "✓ Beschriftet"
        if record.get("missing"):
            state = "! Bild fehlt"
        elif annotation.get("state") == "invalid":
            state = "! Beschriftung prüfen"
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.fillRect(outer, QColor("#444444" if selected else "#303030"))
        painter.fillRect(thumb, QColor("#292929"))
        key = gallery.key(record, "thumb")
        pixmap = gallery.thumbnails.get(key)
        if pixmap is not None and not pixmap.isNull():
            size = pixmap.size().scaled(thumb.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(QPoint(), size)
            target.moveCenter(thumb.center())
            painter.drawPixmap(target, pixmap)
        else:
            painter.setPen(QColor("#cccccc"))
            painter.drawText(
                thumb,
                Qt.AlignmentFlag.AlignCenter,
                "Nicht lesbar" if pixmap is not None else "Wird geladen …",
            )
        painter.fillRect(thumb, QColor(62, 147, 91, 40) if labeled else QColor(175, 58, 58, 38))
        painter.setPen(QPen(QColor("#719b7d" if labeled else "#886060"), 1))
        painter.drawRect(thumb.adjusted(0, 0, -1, -1))
        if selected:
            painter.setPen(QPen(QColor("#aaaaaa"), 1))
            painter.drawRect(outer.adjusted(0, 0, -1, -1))
        role = record.get("_role")
        if role in BADGES:
            badge_font = option.font
            badge_font.setPixelSize(10)
            badge_font.setBold(True)
            painter.setFont(badge_font)
            text = BADGES[role]
            width = painter.fontMetrics().horizontalAdvance(text) + 8
            badge = QRect(thumb.right() - width - 3, thumb.top() + 3, width, 15)
            painter.fillRect(badge, QColor(BADGE_COLORS[role]))
            painter.setPen(QColor("#ffffff"))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)
        painter.setPen(QColor("#eeeeee"))
        font = option.font
        painter.setFont(font)
        title = option.fontMetrics.elidedText(
            record.get("name", Path(record["path"]).name),
            Qt.TextElideMode.ElideMiddle,
            thumb.width(),
        )
        painter.drawText(
            QRect(thumb.left(), thumb.bottom() + 4, thumb.width(), 20),
            Qt.AlignmentFlag.AlignVCenter,
            title,
        )
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor("#b5dfc4" if labeled else "#ffb9ae"))
        painter.drawText(
            QRect(thumb.left(), thumb.bottom() + 23, thumb.width(), 20),
            Qt.AlignmentFlag.AlignVCenter,
            state,
        )
        painter.restore()


class GalleryList(QListWidget):
    added = Signal(object)
    removed = Signal(object)
    image_selected = Signal(object)
    preview_ready = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.setObjectName("imageFiles")
        self.setAccessibleName("Galerie der ausgewählten Projektbilder")
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setWrapping(True)
        self.setGridSize(QSize(148, 146))
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.viewport().setAcceptDrops(True)
        self.setItemDelegate(GalleryDelegate(self))
        self.folder = None
        self.known = set()
        self.role_menu = None  # Fabrik für das Untermenü „Verwenden für“
        self.thumbnails, self.previews = OrderedDict(), OrderedDict()
        self.pending = set()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.pool.setExpiryTimeout(1000)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.load_visible)
        self.verticalScrollBar().valueChanged.connect(self.schedule)
        self.currentItemChanged.connect(self.select_image)
        self.empty = QLabel(
            "Bilder aus Projektmedien hierher ziehen\noder dort doppelklicken", self.viewport()
        )
        self.empty.setObjectName("placeholderHint")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def key(self, record, kind):
        revision = record.get("revision", [])
        if not isinstance(revision, list) or any(type(value) is not int for value in revision):
            revision = []
        return (
            str(self.folder),
            record["id"],
            tuple(revision),
            record.get("_resolved_path", ""),
            kind,
        )

    def set_entries(self, folder, records, known, selected):
        position = self.verticalScrollBar().value()
        rebuild = folder != self.folder or [
            self.item(row).data(Qt.ItemDataRole.UserRole)["id"] for row in range(self.count())
        ] != [record["id"] for record in records]
        self.blockSignals(True)
        if rebuild:
            self.clear()
        self.folder, self.known = folder, set(known)
        current = None
        for row, record in enumerate(records):
            item = QListWidgetItem() if rebuild else self.item(row)
            item.setData(Qt.ItemDataRole.UserRole, record)
            item.setSizeHint(self.gridSize())
            status = record.get("annotation", {}).get("state", "unlabeled")
            description = "Beschriftet" if status == "labeled" else "Offen"
            if status == "labeled" and not record.get("annotation", {}).get("boxes"):
                description = "Hintergrundbild ohne Objekte"
            if record.get("missing"):
                description = "Bild fehlt"
            elif status == "invalid":
                description = "Beschriftung prüfen"
            if record.get("_role"):
                description += f" · fest: {ROLES[record['_role']]}"
            item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{record['path']} · {description}")
            detail = record.get("annotation", {}).get("error") or description
            item.setToolTip(f"{record['path']}\n{detail}")
            if rebuild:
                self.addItem(item)
            if record["id"] == selected:
                current = item
        if current is not self.currentItem():
            self.setCurrentItem(current)
        self.blockSignals(False)
        if rebuild:
            self.doItemsLayout()
        self.verticalScrollBar().setValue(position)
        self.empty.setVisible(not records)
        self.empty.setGeometry(self.viewport().rect().adjusted(12, 12, -12, -12))
        self.schedule()
        self.viewport().update()
        if current:
            self.image_selected.emit(current.data(Qt.ItemDataRole.UserRole))

    def select_image(self, current, _previous):
        if current:
            self.image_selected.emit(current.data(Qt.ItemDataRole.UserRole))

    def schedule(self, *_):
        self.timer.start(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.empty.setGeometry(self.viewport().rect().adjusted(12, 12, -12, -12))
        self.schedule()

    def showEvent(self, event):
        super().showEvent(event)
        self.schedule()

    def load_visible(self):
        if not self.isVisible() or not self.folder:
            return
        columns = max(1, self.viewport().width() // self.gridSize().width())
        first = self.indexAt(QPoint(self.gridSize().width() // 2, 1)).row()
        if first < 0:
            first = self.verticalScrollBar().value() // self.gridSize().height() * columns
        start = max(0, first - columns)
        end = min(self.count(), first + columns * (math.ceil(self.viewport().height() / 146) + 3))
        for row in range(start, end):
            if len(self.pending) >= 24:
                break
            self.request(self.item(row).data(Qt.ItemDataRole.UserRole), "thumb")

    def request(self, record, kind):
        key = self.key(record, kind)
        cache = self.thumbnails if kind == "thumb" else self.previews
        if key in cache:
            cache.move_to_end(key)
            if kind == "preview":
                self.preview_ready.emit(record["id"], cache[key])
            return
        if key in self.pending or not self.folder:
            return
        self.pending.add(key)
        size = QSize(256, 256) if kind == "thumb" else QSize(1536, 1536)
        path = Path(record.get("_resolved_path") or self.folder / record["path"])
        task = ThumbnailTask(key, path, size)
        task.signals.ready.connect(self.loaded)
        self.pool.start(task, 1 if kind == "preview" else 0)

    @Slot(object, object)
    def loaded(self, key, image):
        self.pending.discard(key)
        if key[0] != str(self.folder):
            return
        cache = self.thumbnails if key[-1] == "thumb" else self.previews
        cache[key] = QPixmap.fromImage(image)
        cache.move_to_end(key)
        while len(cache) > (128 if key[-1] == "thumb" else 2):
            cache.popitem(last=False)
        if key[-1] == "preview":
            item = self.currentItem()
            if item and self.key(item.data(Qt.ItemDataRole.UserRole), "preview") == key:
                self.preview_ready.emit(key[1], cache[key])
        self.viewport().update()
        self.schedule()

    def dragEnterEvent(self, event):
        if media_ids(event.mimeData(), self.folder, self.known):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        identifiers = media_ids(event.mimeData(), self.folder, self.known)
        if identifiers:
            self.added.emit(identifiers)
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def remove_selected(self):
        self.removed.emit(
            [item.data(Qt.ItemDataRole.UserRole)["id"] for item in self.selectedItems()]
        )

    def keyPressEvent(self, event):
        if event.key() in DELETE_KEYS:
            self.remove_selected()
            event.accept()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        if not self.selectedItems():
            return
        menu = QMenu(self)
        if self.role_menu:
            identifiers = [
                item.data(Qt.ItemDataRole.UserRole)["id"] for item in self.selectedItems()
            ]
            menu.addMenu(self.role_menu(identifiers, menu))
            menu.addSeparator()
        menu.addAction("Aus Galerie entfernen", self.remove_selected)
        menu.exec(event.globalPos())

    def shutdown(self):
        self.timer.stop()
        self.pool.clear()
        self.pending.clear()
        return self.pool.waitForDone(5000)
