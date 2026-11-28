"""Ordnerbereiche mit gemeinsam gesteuerter Galerieauswahl."""

import json
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView, QLabel, QMenu, QTreeWidget, QTreeWidgetItem

from display.gallery import MEDIA_MIME
from display.icons import icon

NODE_ROLE = Qt.ItemDataRole.UserRole + 1
IDS_ROLE = Qt.ItemDataRole.UserRole + 2


class ProjectMediaTree(QTreeWidget):
    files_dropped = Signal(object)
    membership_changed = Signal(object, bool)
    source_remove_requested = Signal(str)
    layout_changed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("projectMediaTree")
        self.role_menu = None  # Fabrik für das Untermenü „Verwenden für“
        self.setAccessibleName("Projektmedien und verknüpfte Ordner")
        self.setHeaderHidden(True)
        self.setColumnCount(1)
        self.setIndentation(14)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.project_folder = None
        self.import_allowed = False
        self.gallery_ids = set()
        self.nodes = {}
        self.saved_expanded = None
        self.folder_icon = icon("folder", color="#c7c7c7")
        self.image_icon = icon("image", color="#c7c7c7")
        self.setIconSize(QSize(14, 14))
        self.itemChanged.connect(self.toggle_membership)
        self.itemExpanded.connect(lambda *_: self.layout_changed.emit())
        self.itemCollapsed.connect(lambda *_: self.layout_changed.emit())
        self.empty = QLabel("Projekt anlegen oder öffnen", self.viewport())
        self.empty.setObjectName("placeholderHint")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def image_items(self):
        return [item for item in self.nodes.values() if item.data(0, Qt.ItemDataRole.UserRole)]

    def expanded_keys(self):
        if self.saved_expanded is not None:
            return list(self.saved_expanded)
        return [key for key, item in self.nodes.items() if item.isExpanded()]

    def restore_expanded(self, keys):
        self.saved_expanded = set(keys) if keys is not None else None

    def set_contents(self, project, records, areas, gallery_ids, *, scanned=True):
        previous_keys = set(self.nodes)
        expand_new = self.saved_expanded is None
        expanded = self.saved_expanded
        if expanded is None and self.nodes:
            expanded = set(self.expanded_keys())
        selected = {item.data(0, NODE_ROLE)["key"] for item in self.selectedItems()}
        scroll = self.verticalScrollBar().value()
        with QSignalBlocker(self):
            self.clear()
            self.nodes = {}
            self.project_folder = project.folder if project else None
            if project:
                for area in areas:
                    self.build_area(area, records, expanded, selected, previous_keys, expand_new)
            self.empty.setVisible(project is None)
        if scanned:
            self.saved_expanded = None
        self.sync_checks(gallery_ids)
        self.verticalScrollBar().setValue(scroll)

    def make_item(self, parent, title, node, selected):
        item = QTreeWidgetItem([title])
        if parent is None:
            self.addTopLevelItem(item)
        else:
            parent.addChild(item)
        item.setData(0, NODE_ROLE, node)
        item.setFlags(
            item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled
        )
        item.setCheckState(0, Qt.CheckState.Unchecked)
        item.setSizeHint(0, QSize(0, 26))
        self.nodes[node["key"]] = item
        item.setSelected(node["key"] in selected)
        return item

    def build_area(self, area, records, expanded, selected, previous_keys, expand_new):
        source = area["id"]
        prefix = source or "project"
        root_key = f"{prefix}:."
        title = area["name"] + (" · fehlt" if area.get("missing") else "")
        root = self.make_item(
            None, title, {"key": root_key, "root_id": source, "kind": "area"}, selected
        )
        root.setIcon(0, self.folder_icon)
        root.setToolTip(0, str(area["path"]))
        if area.get("missing"):
            root.setForeground(0, QColor("#ffb9ae"))
        directories = {".": root}

        def directory(relative):
            text = relative.as_posix()
            if text in directories:
                return directories[text]
            parent = directory(relative.parent)
            node = {"key": f"{prefix}:{text}", "root_id": source, "kind": "folder"}
            item = self.make_item(parent, relative.name, node, selected)
            item.setIcon(0, self.folder_icon)
            item.setToolTip(0, str(area["path"] / relative))
            directories[text] = item
            return item

        for path in sorted(area.get("directories", [])):
            directory(path.relative_to(area["path"]))
        for record in records:
            if record.get("root_id") != source:
                continue
            parent = directory(Path(record["path"]).parent)
            title = record["name"] + (" · fehlt" if record.get("missing") else "")
            item = self.make_item(
                parent, title, {"key": f"image:{record['id']}", "kind": "image"}, selected
            )
            item.setData(0, Qt.ItemDataRole.UserRole, record["id"])
            item.setData(0, IDS_ROLE, [record["id"]])
            item.setIcon(0, self.image_icon)
            item.setToolTip(0, record["_resolved_path"])
            if record.get("missing"):
                item.setForeground(0, QColor("#ffb9ae"))

        def aggregate(item):
            if item.childCount():
                ids = [
                    identifier
                    for index in range(item.childCount())
                    for identifier in aggregate(item.child(index))
                ]
                item.setData(0, IDS_ROLE, ids)
                return ids
            return item.data(0, IDS_ROLE) or []

        aggregate(root)
        for relative, item in directories.items():
            key = item.data(0, NODE_ROLE)["key"]
            default = relative in (".", "images")
            item.setExpanded(
                default
                if expanded is None
                else (key in expanded or (expand_new and key not in previous_keys and default))
            )

    def sync_checks(self, identifiers):
        self.gallery_ids = set(identifiers)
        with QSignalBlocker(self):
            for item in self.nodes.values():
                ids = set(item.data(0, IDS_ROLE) or [])
                count = len(ids & self.gallery_ids)
                state = (
                    Qt.CheckState.Unchecked
                    if not count
                    else (
                        Qt.CheckState.Checked
                        if count == len(ids)
                        else Qt.CheckState.PartiallyChecked
                    )
                )
                item.setCheckState(0, state)

    def toggle_membership(self, item, _column):
        ids = item.data(0, IDS_ROLE) or []
        if ids:
            self.membership_changed.emit(ids, item.checkState(0) == Qt.CheckState.Checked)
        else:
            self.sync_checks(self.gallery_ids)

    def mimeData(self, items):
        mime = super().mimeData(items)
        ids = list(
            dict.fromkeys(
                identifier for item in items for identifier in item.data(0, IDS_ROLE) or []
            )
        )
        mime.setData(
            MEDIA_MIME, json.dumps({"project": str(self.project_folder), "ids": ids}).encode()
        )
        return mime

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.empty.setGeometry(self.viewport().rect().adjusted(12, 12, -12, -12))

    def dragEnterEvent(self, event):
        if self.import_allowed and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if self.import_allowed and paths:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self.files_dropped.emit(paths)
        else:
            event.ignore()

    def contextMenuEvent(self, event):
        item = self.itemAt(event.pos())
        node = item.data(0, NODE_ROLE) if item else None
        menu = QMenu(self)
        identifiers = item.data(0, IDS_ROLE) if item else None
        if identifiers and self.role_menu:
            # Ganze Ordner zuordnen hält Fotoserien zusammen.
            menu.addMenu(self.role_menu(list(identifiers), menu))
        if node and node.get("kind") == "area" and node.get("root_id"):
            menu.addAction(
                "Ordnerverknüpfung entfernen",
                lambda: self.source_remove_requested.emit(node["root_id"]),
            )
        if menu.actions():
            menu.exec(event.globalPos())
