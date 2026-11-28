"""Durchsuchbare Klassenwahl, direktes Zeichnen und nach Klassen gruppierte Ebenen."""

from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPixmap, QShortcut, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QCompleter,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from display.annotation_canvas import AnnotationCanvas
from display.icons import fit_to_glyph, icon, toggle_icon
from display.shortcuts import DELETE_KEYS, DELETE_LABEL
from display.theme import TOOLBAR_HEIGHT, ElidedLabel
from ki_local.annotations import (
    CLASS_COLORS,
    class_usage,
    create_class,
    delete_class,
    merge_class,
    recolor_class,
    rename_class,
    set_boxes,
)

BOX_ROLE = Qt.ItemDataRole.UserRole
GROUP_ROLE = Qt.ItemDataRole.UserRole + 1
UNKNOWN_CLASS = {"name": "Klasse", "color": "#8ecae6"}


class BoxCommand(QUndoCommand):
    """Ein Bearbeitungsschritt: Zustand vorher/nachher als (Rechtecke, Hintergrundbild)."""

    def __init__(self, editor, identifier, before, after, selected, title):
        super().__init__(title)
        self.editor, self.identifier = editor, identifier
        self.before, self.after = deepcopy(before), deepcopy(after)
        self.selected = selected

    def redo(self):
        self.editor.apply_boxes(self.identifier, self.after, self.selected)

    def undo(self):
        self.editor.apply_boxes(self.identifier, self.before, self.selected)


class LayerRow(QWidget):
    activated = Signal(str)

    def __init__(self, identifier, parent=None):
        super().__init__(parent)
        self.setObjectName("annotationLayerRow")
        self.identifier = identifier

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.identifier)
        super().mousePressEvent(event)


class GroupRow(QWidget):
    """Kopfzeile einer Klasse; ein Klick klappt die Gruppe auf oder zu."""

    activated = Signal(str)
    menu_requested = Signal(str, object)

    def contextMenuEvent(self, event):
        self.menu_requested.emit(self.class_id, event.globalPos())

    def __init__(self, class_id, parent=None):
        super().__init__(parent)
        self.setObjectName("annotationGroupRow")
        self.class_id = class_id

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.class_id)
        super().mousePressEvent(event)


class LayerList(QListWidget):
    delete_requested = Signal()
    menu_requested = Signal(str, object)

    def keyPressEvent(self, event):
        if event.key() in DELETE_KEYS:
            self.delete_requested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        item = self.itemAt(event.pos())
        identifier = item.data(BOX_ROLE) if item else None
        if identifier:
            self.menu_requested.emit(identifier, event.globalPos())


class AnnotationEditor(QWidget):
    changed = Signal()
    labels_changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.project = None
        self.record = None
        self.boxes = []
        self.selected_box = None
        self.active_class = None
        self.background = False
        self.collapsed = set()
        self.stacks = {}
        self.visibility_buttons = {}
        self.group_visibility_buttons = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        class_bar = QWidget()
        class_bar.setObjectName("annotationClassBar")
        row = QHBoxLayout(class_bar)
        row.setContentsMargins(6, 5, 6, 5)
        row.setSpacing(4)
        self.class_search = QComboBox()
        self.class_search.setObjectName("annotationClassChoice")
        self.class_search.setAccessibleName("Klasse suchen oder anlegen")
        self.class_search.setEditable(True)
        self.class_search.setMinimumContentsLength(10)
        self.class_search.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.class_search.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.class_search.lineEdit().setPlaceholderText("Klasse suchen oder anlegen …")
        self.class_search.setToolTip(
            "Klasse wählen · neuen Namen eingeben und mit + oder Enter anlegen"
        )
        completer = self.class_search.completer()
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.class_search.currentTextChanged.connect(self.select_class_text)
        self.class_search.lineEdit().returnPressed.connect(self.create_current_class)
        row.addWidget(self.class_search, 1)
        self.create_class_button = self.tool("Neue Klasse anlegen", "plus")
        self.create_class_button.clicked.connect(self.create_current_class)
        row.addWidget(self.create_class_button)
        self.manage_classes_button = self.tool("Klassen verwalten", "edit")
        self.manage_classes_button.clicked.connect(self.show_manage_menu)
        row.addWidget(self.manage_classes_button)
        layout.addWidget(class_bar)
        self.error = QLabel()
        self.error.setObjectName("viewportError")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setObjectName("trainingSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        self.image_stack = QStackedWidget()
        self.image_stack.setMinimumHeight(160)
        empty = QLabel("Ein Bild in der Galerie auswählen")
        empty.setObjectName("placeholderHint")
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty.setWordWrap(True)
        self.image_stack.addWidget(empty)
        self.canvas = AnnotationCanvas()
        self.canvas.rectangle_drawn.connect(self.add_box)
        self.canvas.rectangle_changed.connect(self.change_rect)
        self.canvas.selection_changed.connect(self.select_box)
        self.canvas.delete_requested.connect(self.delete_selected)
        self.canvas.blocked.connect(self.show_error)
        self.image_stack.addWidget(self.canvas)
        self.splitter.addWidget(self.image_stack)
        panel = QFrame()
        panel.setObjectName("annotationLayersPanel")
        panel.setMinimumHeight(110)
        layers_layout = QVBoxLayout(panel)
        layers_layout.setContentsMargins(0, 0, 0, 0)
        layers_layout.setSpacing(0)
        header = QWidget()
        header.setObjectName("viewportToolbar")
        header.setFixedHeight(TOOLBAR_HEIGHT)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(8, 0, 5, 1)
        header_layout.setSpacing(2)
        header_layout.addWidget(QLabel("Ebenen"))
        header_layout.addStretch()
        self.collapse_button = self.tool("Alle Klassen zuklappen", "collapse-all")
        self.collapse_button.clicked.connect(self.toggle_collapse_all)
        header_layout.addWidget(self.collapse_button)
        self.show_all_button = self.tool("Alle Ebenen ausblenden", "eye")
        self.show_all_button.clicked.connect(self.toggle_all_visible)
        header_layout.addWidget(self.show_all_button)
        layers_layout.addWidget(header)
        # Hinweis für Fotoserien: erscheint nur bei einem noch leeren Bild.
        self.copy_bar = QWidget()
        self.copy_bar.setObjectName("copyBar")
        copy_layout = QHBoxLayout(self.copy_bar)
        copy_layout.setContentsMargins(8, 4, 4, 4)
        copy_layout.setSpacing(6)
        self.copy_label = QLabel()
        self.copy_label.setObjectName("copyHint")
        self.copy_label.setWordWrap(True)
        copy_layout.addWidget(self.copy_label, 1)
        self.copy_button = QToolButton()
        self.copy_button.setObjectName("copyButton")
        self.copy_button.setText("Übernehmen")
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_button.clicked.connect(self.copy_previous)
        copy_layout.addWidget(self.copy_button)
        self.copy_bar.hide()
        layers_layout.addWidget(self.copy_bar)
        self.layers = LayerList()
        self.layers.setObjectName("annotationLayers")
        self.layers.setAccessibleName("Rechteckebenen des ausgewählten Bildes")
        self.layers.currentItemChanged.connect(self.layer_selected)
        self.layers.delete_requested.connect(self.delete_selected)
        self.layers.menu_requested.connect(self.show_layer_menu)
        layers_layout.addWidget(self.layers, 1)
        footer = QWidget()
        footer.setObjectName("annotationLayerFooter")
        footer.setFixedHeight(TOOLBAR_HEIGHT + 2)
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(8, 1, 5, 0)  # 1 px Oberlinie ausgleichen
        self.layer_count = QLabel("Keine Ebenen")
        self.layer_count.setObjectName("attributeFieldLabel")
        footer_layout.addWidget(self.layer_count)
        footer_layout.addStretch()
        footer_layout.setSpacing(2)
        self.class_button = self.tool("Klasse der ausgewählten Ebene ändern", "tag")
        self.class_button.clicked.connect(self.show_class_menu)
        footer_layout.addWidget(self.class_button)
        self.background_button = self.tool(
            "Hintergrundbild: Bild enthält keine gesuchten Objekte", "background"
        )
        self.background_button.setCheckable(True)
        toggle_icon(self.background_button, "background")
        self.background_button.clicked.connect(self.toggle_background)
        footer_layout.addWidget(self.background_button)
        self.delete_button = self.tool(f"Ausgewählte Ebene löschen · {DELETE_LABEL}", "trash")
        self.delete_button.clicked.connect(self.delete_selected)
        footer_layout.addWidget(self.delete_button)
        layers_layout.addWidget(footer)
        self.splitter.addWidget(panel)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([480, 200])
        self.pending_sizes = [480, 200]
        self.splitter.splitterMoved.connect(self.remember_sizes)
        layout.addWidget(self.splitter, 1)
        self.layer_timer = QTimer(self)
        self.layer_timer.setSingleShot(True)
        self.layer_timer.timeout.connect(self.refresh_layers)
        self.shortcuts = []
        self.copy_source = None  # (Bildname, Rechtecke) des zuletzt gezeigten Bildes
        for sequence, callback in (
            (QKeySequence.StandardKey.Undo, self.undo),
            (QKeySequence.StandardKey.Redo, self.redo),
            (QKeySequence("Ctrl+Shift+V"), self.copy_previous),
        ):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        redo = QShortcut(QKeySequence("Ctrl+Shift+Z"), self)
        redo.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        if all(shortcut.key() != redo.key() for shortcut in self.shortcuts):
            redo.activated.connect(self.redo)
            self.shortcuts.append(redo)
        else:
            redo.deleteLater()
        self.set_project(None)

    @staticmethod
    def tool(title, symbol):
        button = QToolButton()
        button.setObjectName("viewportToolButton")
        button.setIcon(icon(symbol, color="#c7c7c7"))
        button.setIconSize(QSize(16, 16))
        fit_to_glyph(button)
        button.setToolTip(title)
        button.setAccessibleName(title)
        return button

    def set_project(self, project):
        self.project = project
        self.record = None
        self.boxes = []
        self.selected_box = None
        self.active_class = None
        self.background = False
        self.collapsed = set()
        self.pending_sizes = [480, 200]
        for stack in self.stacks.values():
            stack.clear()
            stack.deleteLater()
        self.stacks.clear()
        self.layer_timer.stop()
        self.canvas.set_image(QPixmap())
        self.image_stack.setCurrentIndex(0)
        self.class_search.setEnabled(project is not None)
        self.create_class_button.setEnabled(project is not None)
        self.manage_classes_button.setEnabled(project is not None)
        self.refresh_classes()
        self.refresh_layers()
        self.error.hide()

    def refresh_classes(self, selected=None):
        classes = self.project.data.get("annotation_classes", []) if self.project else []
        selected = selected or self.active_class
        self.class_search.blockSignals(True)
        self.class_search.clear()
        for cls in classes:
            swatch = QPixmap(12, 12)
            swatch.fill(QColor(cls["color"]))
            self.class_search.addItem(QIcon(swatch), cls["name"], cls["id"])
        index = self.class_search.findData(selected) if selected else -1
        if index < 0 and classes:
            index = 0  # z. B. nach dem Löschen der aktiven Klasse
        self.class_search.setCurrentIndex(index)
        if index < 0:
            self.class_search.setEditText("")
        self.class_search.blockSignals(False)
        self.select_class_text(self.class_search.currentText())

    def select_class_text(self, text):
        classes = self.project.data.get("annotation_classes", []) if self.project else []
        cls = next(
            (item for item in classes if item["name"].casefold() == text.strip().casefold()), None
        )
        previous = self.active_class
        self.active_class = cls["id"] if cls else None
        if previous != self.active_class and cls:
            self.select_box(None)
        self.canvas.set_classes(classes, self.active_class)
        if previous != self.active_class:
            self.changed.emit()

    def create_current_class(self):
        if not self.project:
            return
        try:
            cls, created = create_class(self.project, self.class_search.currentText())
        except ValueError as exc:
            self.show_error(str(exc))
            return
        self.error.hide()
        self.refresh_classes(cls["id"])
        if created:
            self.changed.emit()

    def select_class_index(self, index):
        """Klasse per Zifferntaste wählen (1 = erste Klasse)."""
        if 0 <= index < self.class_search.count():
            self.class_search.setCurrentIndex(index)

    def set_record(self, record):
        if self.record is not None and self.boxes and record is not self.record:
            if record is None or record["id"] != self.record["id"]:
                name = self.record.get("name") or Path(self.record["path"]).name
                self.copy_source = (self.record["id"], name, deepcopy(self.boxes))
        self.record = record
        self.error.hide()
        self.boxes = []
        self.selected_box = None
        self.background = False
        if record is not None:
            document = self.project.data.get("annotations", {}).get(record["id"])
            if document is not None:
                self.boxes = deepcopy(document["boxes"])
                self.background = bool(document.get("background"))
            else:
                # Eine vorhandene, leere YOLO-TXT gilt ebenfalls als Hintergrundbild.
                annotation = record.get("annotation", {})
                self.background = annotation.get("state") == "labeled" and not annotation.get(
                    "rectangles"
                )
                created = False
                for item in record.get("annotation", {}).get("rectangles", []):
                    cls, added = create_class(self.project, f"Klasse {item['class_index']}")
                    created = created or added
                    self.boxes.append(
                        {
                            "id": uuid4().hex,
                            "class_id": cls["id"],
                            "rect": list(item["rect"]),
                            "visible": True,
                        }
                    )
                if created:
                    self.refresh_classes()
                    self.changed.emit()
            if self.boxes:
                self.selected_box = self.boxes[-1]["id"]
        self.canvas.set_image(QPixmap())
        self.canvas.set_boxes(self.boxes, self.selected_box)
        self.image_stack.setCurrentIndex(0)
        self.refresh_layers()

    def set_image(self, pixmap):
        self.canvas.set_image(pixmap)
        self.canvas.set_boxes(self.boxes, self.selected_box)
        self.image_stack.setCurrentIndex(0 if pixmap.isNull() else 1)
        self.refresh_layers()

    def commit(self, after, selected, title, *, background=False):
        if not self.record or (after == self.boxes and background == self.background):
            return
        identifier = self.record["id"]
        if identifier not in self.stacks:
            stack = QUndoStack(self)
            stack.setUndoLimit(100)
            self.stacks[identifier] = stack
        self.stacks[identifier].push(
            BoxCommand(
                self,
                identifier,
                (self.boxes, self.background),
                (after, background),
                selected,
                title,
            )
        )

    def apply_boxes(self, identifier, state, selected):
        boxes, background = state
        if not self.project or not any(
            item["id"] == identifier for item in self.project.data["media"]
        ):
            return
        set_boxes(self.project, identifier, boxes, background=background)
        if self.record and self.record["id"] == identifier:
            self.background = background and not boxes
            self.boxes = deepcopy(boxes)
            self.selected_box = (
                selected
                if any(box["id"] == selected for box in boxes)
                else (boxes[-1]["id"] if boxes else None)
            )
            self.canvas.set_boxes(self.boxes, self.selected_box)
            self.layer_timer.start(0)
        self.labels_changed.emit(identifier)

    def add_box(self, rect, class_id):
        identifier = uuid4().hex
        self.error.hide()
        self.commit(
            [*self.boxes, {"id": identifier, "class_id": class_id, "rect": rect, "visible": True}],
            identifier,
            "Rechteck zeichnen",
        )

    def change_rect(self, identifier, rect):
        after = deepcopy(self.boxes)
        for box in after:
            if box["id"] == identifier:
                box["rect"] = rect
        self.commit(after, identifier, "Rechteck anpassen")

    def toggle_visible(self, identifier, visible):
        after = deepcopy(self.boxes)
        for box in after:
            if box["id"] == identifier:
                box["visible"] = visible
        self.commit(after, identifier, "Ebene einblenden" if visible else "Ebene ausblenden")

    def set_visible(self, identifiers, visible, title):
        after = deepcopy(self.boxes)
        for box in after:
            if box["id"] in identifiers:
                box["visible"] = visible
        self.commit(after, self.selected_box, title)

    def toggle_all_visible(self):
        visible = not all(box.get("visible", True) for box in self.boxes)
        self.set_visible(
            {box["id"] for box in self.boxes},
            visible,
            "Alle Ebenen einblenden" if visible else "Alle Ebenen ausblenden",
        )

    def set_group_visible(self, class_id, visible):
        self.set_visible(
            {box["id"] for box in self.boxes if box["class_id"] == class_id},
            visible,
            "Klasse einblenden" if visible else "Klasse ausblenden",
        )

    def toggle_group(self, class_id):
        self.collapsed ^= {class_id}
        self.release_collapsed_selection()
        self.refresh_layers()

    def toggle_collapse_all(self):
        present = {box["class_id"] for box in self.boxes}
        self.collapsed = set() if present <= self.collapsed else self.collapsed | present
        self.release_collapsed_selection()
        self.refresh_layers()

    def release_collapsed_selection(self):
        """Beim Zuklappen die Auswahl lösen, sonst klappt select_box die Gruppe wieder auf."""
        box = next((item for item in self.boxes if item["id"] == self.selected_box), None)
        if box is not None and box["class_id"] in self.collapsed:
            self.selected_box = None

    def change_class(self, identifier, class_id):
        after = deepcopy(self.boxes)
        for box in after:
            if box["id"] == identifier:
                box["class_id"] = class_id
        self.commit(after, identifier, "Klasse ändern")

    def class_menu(self, identifier, parent):
        box = next((item for item in self.boxes if item["id"] == identifier), None)
        menu = QMenu("Klasse ändern", parent)
        for cls in self.project.data.get("annotation_classes", []) if self.project else []:
            swatch = QPixmap(12, 12)
            swatch.fill(QColor(cls["color"]))
            action = menu.addAction(QIcon(swatch), cls["name"])
            action.setCheckable(True)
            action.setChecked(box is not None and box["class_id"] == cls["id"])
            action.triggered.connect(
                lambda _checked=False, class_id=cls["id"]: self.change_class(identifier, class_id)
            )
        return menu

    def show_class_menu(self):
        if self.selected_box is None:
            return
        menu = self.class_menu(self.selected_box, self)
        menu.exec(self.class_button.mapToGlobal(self.class_button.rect().bottomLeft()))

    def show_layer_menu(self, identifier, position):
        self.select_box(identifier)
        box = next((item for item in self.boxes if item["id"] == identifier), None)
        if box is None:
            return
        menu = QMenu(self)
        menu.addMenu(self.class_menu(identifier, menu))
        visible = box.get("visible", True)
        menu.addAction(
            "Ausblenden" if visible else "Einblenden",
            lambda: self.toggle_visible(identifier, not visible),
        )
        menu.addSeparator()
        menu.addAction(f"Löschen · {DELETE_LABEL}", self.delete_selected)
        menu.exec(position)

    def toggle_background(self, checked):
        if self.boxes:
            self.update_controls()
            return
        self.commit(
            [],
            None,
            "Als Hintergrundbild markieren" if checked else "Hintergrundbild aufheben",
            background=checked,
        )

    # Klassenverwaltung ------------------------------------------------------------

    def class_actions_menu(self, class_id, parent):
        classes = self.project.data.get("annotation_classes", [])
        cls = next(item for item in classes if item["id"] == class_id)
        menu = QMenu(cls["name"], parent)
        swatch = QPixmap(12, 12)
        swatch.fill(QColor(cls["color"]))
        menu.setIcon(QIcon(swatch))
        menu.addAction("Umbenennen …", lambda: self.rename_class(class_id))
        colors = menu.addMenu("Farbe")
        for color in dict.fromkeys((*CLASS_COLORS, "#f4a261", "#90be6d", "#f28482")):
            chip = QPixmap(12, 12)
            chip.fill(QColor(color))
            colors.addAction(
                QIcon(chip),
                color,
                lambda color=color: self.apply_class(recolor_class, class_id, color),
            )
        colors.addAction("Andere …", lambda: self.choose_class_color(class_id))
        others = [item for item in classes if item["id"] != class_id]
        merge = menu.addMenu("Zusammenführen mit")
        merge.setEnabled(bool(others))
        for other in others:
            merge.addAction(other["name"], lambda target=other: self.merge_class(class_id, target))
        menu.addSeparator()
        menu.addAction("Löschen …", lambda: self.delete_class(class_id))
        return menu

    def show_class_actions(self, class_id, position):
        if self.project:
            self.class_actions_menu(class_id, self).exec(position)

    def show_manage_menu(self):
        if not self.project:
            return
        menu = QMenu(self)
        classes = self.project.data.get("annotation_classes", [])
        if not classes:
            menu.addAction("Noch keine Klassen angelegt").setEnabled(False)
        for cls in classes:
            menu.addMenu(self.class_actions_menu(cls["id"], menu))
        button = self.manage_classes_button
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def rename_class(self, class_id):
        cls = next(c for c in self.project.data["annotation_classes"] if c["id"] == class_id)
        name, accepted = QInputDialog.getText(
            self, "Klasse umbenennen", "Neuer Name:", text=cls["name"]
        )
        if accepted and name.strip() != cls["name"]:
            self.apply_class(rename_class, class_id, name)

    def choose_class_color(self, class_id):
        cls = next(c for c in self.project.data["annotation_classes"] if c["id"] == class_id)
        color = QColorDialog.getColor(QColor(cls["color"]), self, f"Farbe für {cls['name']}")
        if color.isValid():
            self.apply_class(recolor_class, class_id, color.name())

    def confirm(self, title, text):
        answer = QMessageBox.question(
            self,
            title,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return answer == QMessageBox.StandardButton.Yes

    def merge_class(self, class_id, target):
        source = next(c for c in self.project.data["annotation_classes"] if c["id"] == class_id)
        boxes, images = class_usage(self.project, class_id)
        if self.confirm(
            "Klassen zusammenführen",
            f"„{source['name']}“ in „{target['name']}“ aufgehen lassen? {boxes} Rechtecke in "
            f"{images} Bildern erhalten die Klasse „{target['name']}“.\n\n"
            "Das lässt sich nicht mit Rückgängig aufheben.",
        ):
            self.apply_class(merge_class, class_id, target["id"], structural=True)

    def delete_class(self, class_id):
        cls = next(c for c in self.project.data["annotation_classes"] if c["id"] == class_id)
        boxes, images = class_usage(self.project, class_id)
        detail = (
            f"Dabei werden {boxes} Rechtecke in {images} Bildern gelöscht."
            if boxes
            else "Die Klasse wird noch nicht verwendet."
        )
        if self.confirm(
            "Klasse löschen",
            f"Klasse „{cls['name']}“ löschen? {detail}\n\n"
            "Das lässt sich nicht mit Rückgängig aufheben. Bilddateien bleiben unverändert.",
        ):
            self.apply_class(delete_class, class_id, structural=True)

    def apply_class(self, operation, *args, structural=False):
        try:
            changed = operation(self.project, *args) or []
        except ValueError as exc:
            self.show_error(str(exc))
            return
        self.error.hide()
        if structural:
            # Alte Rückgängig-Schritte verweisen auf entfernte Klassen.
            for stack in self.stacks.values():
                stack.clear()
                stack.deleteLater()
            self.stacks.clear()
        if self.record is not None:
            document = self.project.data.get("annotations", {}).get(self.record["id"])
            if document is not None:
                self.boxes = deepcopy(document["boxes"])
                if not any(box["id"] == self.selected_box for box in self.boxes):
                    self.selected_box = None
        known = {cls["id"] for cls in self.project.data["annotation_classes"]}
        self.collapsed &= known
        self.refresh_classes(self.active_class if self.active_class in known else None)
        self.canvas.set_boxes(self.boxes, self.selected_box)
        self.refresh_layers()
        for identifier in changed:
            self.labels_changed.emit(identifier)
        self.changed.emit()

    def delete_selected(self):
        if self.selected_box is not None:
            self.commit(
                [box for box in self.boxes if box["id"] != self.selected_box],
                self.selected_box,
                "Ebene löschen",
            )

    def select_box(self, identifier):
        self.selected_box = identifier
        self.canvas.set_boxes(self.boxes, identifier)
        box = next((item for item in self.boxes if item["id"] == identifier), None)
        if box is not None and box["class_id"] in self.collapsed:
            # Eine im Bild gewählte Ebene soll in der Liste sichtbar werden.
            self.collapsed.discard(box["class_id"])
            self.layer_timer.start(0)
        self.layers.blockSignals(True)
        selected = None
        for row in range(self.layers.count()):
            data = self.layers.item(row).data(BOX_ROLE)
            if data and data == identifier:
                selected = self.layers.item(row)
        self.layers.setCurrentItem(selected)
        if selected is None:
            self.layers.clearSelection()
        self.layers.blockSignals(False)
        self.update_controls()

    def copy_previous(self):
        """Serienfotos: Rechtecke des vorherigen Bildes als Ausgangspunkt übernehmen."""
        if not self.copy_available():
            return
        _identifier, name, boxes = self.copy_source
        known = {cls["id"] for cls in self.project.data.get("annotation_classes", [])}
        copies = [
            {**deepcopy(box), "id": uuid4().hex, "visible": True}
            for box in boxes
            if box["class_id"] in known
        ]
        if not copies:
            return
        self.commit(self.boxes + copies, copies[-1]["id"], f"Rechtecke von {name} übernehmen")

    def copy_available(self):
        return bool(
            self.record is not None
            and self.copy_source
            and self.copy_source[0] != self.record["id"]
        )

    def update_controls(self):
        has_box = any(box["id"] == self.selected_box for box in self.boxes)
        offer = self.copy_available() and not self.boxes and not self.background
        self.copy_bar.setVisible(offer)
        if offer:
            _identifier, name, boxes = self.copy_source
            count = len(boxes)
            self.copy_label.setText(
                f"{count} Rechteck{'e' if count != 1 else ''} vom vorherigen Bild übernehmen?"
            )
            title = (
                f"Rechtecke aus „{name}“ als Ausgangspunkt einfügen, danach nur noch "
                "anpassen · Strg+Umschalt+V"
            )
            self.copy_button.setToolTip(title)
            self.copy_label.setToolTip(title)
            self.copy_button.setAccessibleName(f"Rechtecke von {name} übernehmen")
        self.delete_button.setEnabled(has_box)
        self.class_button.setEnabled(has_box)
        self.background_button.setEnabled(self.record is not None and not self.boxes)
        self.background_button.setChecked(self.background and not self.boxes)
        self.collapse_button.setEnabled(bool(self.boxes))
        present = {box["class_id"] for box in self.boxes}
        collapsed = bool(present) and present <= self.collapsed
        title = "Alle Klassen aufklappen" if collapsed else "Alle Klassen zuklappen"
        self.collapse_button.setIcon(
            icon("expand-all" if collapsed else "collapse-all", color="#c7c7c7")
        )
        self.collapse_button.setToolTip(title)
        self.collapse_button.setAccessibleName(title)
        self.show_all_button.setEnabled(bool(self.boxes))
        hidden = any(not box.get("visible", True) for box in self.boxes)
        title = "Alle Ebenen einblenden" if hidden else "Alle Ebenen ausblenden"
        self.show_all_button.setIcon(icon("eye-off" if hidden else "eye", color="#c7c7c7"))
        self.show_all_button.setToolTip(title)
        self.show_all_button.setAccessibleName(title)

    def box_rows(self):
        """Anzahl der sichtbaren Ebenenzeilen (ohne Klassenköpfe)."""
        return sum(1 for row in range(self.layers.count()) if self.layers.item(row).data(BOX_ROLE))

    def layer_selected(self, current, _previous):
        if current and current.data(BOX_ROLE):
            self.select_box(current.data(BOX_ROLE))

    def refresh_layers(self):
        self.layers.blockSignals(True)
        self.layers.clear()
        self.visibility_buttons = {}
        self.group_visibility_buttons = {}
        classes = self.project.data.get("annotation_classes", []) if self.project else []
        by_id = {item["id"]: item for item in classes}
        groups = {}
        for number, box in enumerate(self.boxes, 1):
            groups.setdefault(box["class_id"], []).append((number, box))
        order = [item["id"] for item in classes if item["id"] in groups]
        order += [class_id for class_id in groups if class_id not in by_id]
        for class_id in order:
            cls = by_id.get(class_id, UNKNOWN_CLASS)
            members = groups[class_id]
            self.add_group_row(class_id, cls, members)
            if class_id not in self.collapsed:
                for number, box in reversed(members):
                    self.add_box_row(number, box, cls)
        self.layers.blockSignals(False)
        if self.boxes:
            count = f"{len(self.boxes)} {'Ebene' if len(self.boxes) == 1 else 'Ebenen'}"
        elif self.background:
            count = "Hintergrundbild · keine Objekte"
        else:
            count = "Keine Ebenen"
        self.layer_count.setText(count)
        self.select_box(self.selected_box)

    def add_group_row(self, class_id, cls, members):
        collapsed = class_id in self.collapsed
        item = QListWidgetItem()
        item.setData(GROUP_ROLE, class_id)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setData(
            Qt.ItemDataRole.AccessibleTextRole,
            f"Klasse {cls['name']} · {len(members)} · {'zugeklappt' if collapsed else 'offen'}",
        )
        item.setSizeHint(QSize(0, 26))
        self.layers.addItem(item)
        row = GroupRow(class_id)
        row.activated.connect(self.toggle_group)
        row.menu_requested.connect(self.show_class_actions)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(2, 0, 6, 0)
        layout.setSpacing(4)
        chevron = self.tool(
            "Klasse aufklappen" if collapsed else "Klasse zuklappen",
            "chevron-right" if collapsed else "chevron-down",
        )
        chevron.clicked.connect(lambda _checked=False: self.toggle_group(class_id))
        layout.addWidget(chevron)
        swatch = QLabel()
        swatch.setObjectName("annotationGroupSwatch")
        swatch.setFixedSize(10, 10)
        swatch.setStyleSheet(f"background: {cls['color']}; border-radius: 2px;")
        swatch.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(swatch)
        text = ElidedLabel(f"{cls['name']} · {len(members)}")
        text.setObjectName("annotationGroupName")
        text.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(text, 1)
        visible = any(box.get("visible", True) for _number, box in members)
        eye = self.tool(
            "Klasse ausblenden" if visible else "Klasse einblenden",
            "eye" if visible else "eye-off",
        )
        eye.clicked.connect(lambda _checked=False: self.set_group_visible(class_id, not visible))
        layout.addWidget(eye)
        self.group_visibility_buttons[class_id] = eye
        self.layers.setItemWidget(item, row)

    def add_box_row(self, number, box, cls):
        item = QListWidgetItem()
        item.setData(BOX_ROLE, box["id"])
        item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{cls['name']} · Ebene {number}")
        item.setSizeHint(QSize(0, 36))
        self.layers.addItem(item)
        row = LayerRow(box["id"])
        row.activated.connect(self.select_box)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(20, 2, 6, 2)
        layout.setSpacing(6)
        visible = box.get("visible", True)
        eye = self.tool(
            "Ebene ausblenden" if visible else "Ebene einblenden",
            "eye" if visible else "eye-off",
        )
        eye.setCheckable(True)
        eye.setChecked(visible)
        eye.clicked.connect(
            lambda checked, identifier=box["id"]: self.toggle_visible(identifier, checked)
        )
        layout.addWidget(eye)
        self.visibility_buttons[box["id"]] = eye
        thumb = QLabel()
        thumb.setObjectName("annotationLayerThumb")
        thumb.setFixedSize(30, 26)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        if not self.canvas.original.isNull():
            x, y, w, h = box["rect"]
            size = self.canvas.original.size()
            crop = self.canvas.original.copy(
                QRect(
                    round(x * size.width()),
                    round(y * size.height()),
                    max(1, round(w * size.width())),
                    max(1, round(h * size.height())),
                )
            )
            thumb.setPixmap(
                crop.scaled(
                    28,
                    24,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        layout.addWidget(thumb)
        text = ElidedLabel(f"{cls['name']} · {number}")
        text.setObjectName("annotationLayerName")
        text.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(text, 1)
        self.layers.setItemWidget(item, row)

    def undo(self):
        if self.class_search.lineEdit().hasFocus():
            self.class_search.lineEdit().undo()
        elif self.record and self.record["id"] in self.stacks:
            self.stacks[self.record["id"]].undo()

    def redo(self):
        if self.class_search.lineEdit().hasFocus():
            self.class_search.lineEdit().redo()
        elif self.record and self.record["id"] in self.stacks:
            self.stacks[self.record["id"]].redo()

    def show_error(self, message):
        self.error.setText(message)
        self.error.show()

    def remember_sizes(self, *_):
        self.pending_sizes = self.splitter.sizes()
        self.changed.emit()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.apply_sizes)

    def apply_sizes(self):
        self.splitter.setSizes(self.pending_sizes)

    def reset_layout(self):
        self.pending_sizes = [480, 200]
        if self.isVisible():
            self.apply_sizes()
        self.canvas.fit_image()
