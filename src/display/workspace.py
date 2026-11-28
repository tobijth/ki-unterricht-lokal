"""Gemeinsame Arbeitsfläche mit einer schmalen Ansichtsleiste."""

from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImageReader, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QListView,
    QMenu,
    QSlider,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from data_tools.splits import ROLES
from display.annotation_editor import AnnotationEditor
from display.attributes import ModelAttributeSection
from display.file_formats import IMAGE_FILTER, MODEL_FILTER
from display.folder_button import FolderButton
from display.gallery import BADGE_COLORS, GalleryList
from display.icons import GLYPH_PAD, fit_to_glyph, icon, toggle_icon
from display.image_canvas import ImagePreview
from display.info_popup import InfoButton
from display.media_tree import ProjectMediaTree
from display.shortcuts import key_text
from display.theme import TOOLBAR_HEIGHT, ElidedLabel
from display.training_view import TrainingView
from ki_local.annotations import reset_splits, set_split
from ki_local.paths import ROOT

# Einheitliche Leisten: 2 px zwischen Knöpfen einer Gruppe, 8 px zwischen Gruppen.
TOOL_SPACING = 2
GROUP_GAP = 6  # nur nach dem Titel und neben Feldern ohne eigenen Rand

ROLE_HELP = """
<b>Wofür wird dieses Bild beim Training verwendet?</b>
<p><b>Automatisch</b> – Standard. Die Anwendung teilt zufällig, aber jedes Mal gleich auf:
rund 80&nbsp;% lernt das Modell, rund 20&nbsp;% hält sie zur Kontrolle zurück.</p>
<p><b>Training</b> – das Modell lernt immer aus diesem Bild.</p>
<p><b>Validierung</b> – das Modell sieht das Bild beim Lernen nie; damit misst das Training,
wie gut es neue Bilder erkennt. Fast gleiche Fotos (eine Serie) am besten gemeinsam hierher,
sonst wirkt das Ergebnis besser, als es ist.</p>
<p><b>Test</b> – wird weder trainiert noch während des Trainings gemessen. Nach dem Training
prüft <i>Testbilder prüfen</i> damit ganz ehrlich, ob das Modell richtig liegt.</p>
<p>Mehrere Bilder oder ganze Ordner: Rechtsklick → <i>Verwenden für</i>. Passt die Aufteilung
nicht (z.&nbsp;B. zu viele Validierungsbilder), meldet sich der Trainingsbereich.</p>
"""


class Viewport(QFrame):
    execution_requested = Signal()
    render_requested = Signal()
    model_selected = Signal(object)
    add_models_requested = Signal()
    changed = Signal()
    activated = Signal(object)
    folder_requested = Signal(object)

    def __init__(self, title):
        super().__init__()
        self.setObjectName("workspaceViewport")
        self.title = title
        self.image_path = None
        self.model_path = None
        self.source_pixmap = QPixmap()
        self.prediction = None
        self.revision = 0
        self.busy = False
        self.available_models = []
        self.model_input = None
        self.settings_window = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("viewportToolbar")
        toolbar.setFixedHeight(TOOLBAR_HEIGHT)
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(5, 0, 5, 1)
        tools.setSpacing(2)
        self.change_image_button = self.tool_button("Bild wechseln …", "image")
        self.change_image_button.clicked.connect(self.choose_image)
        tools.addWidget(self.change_image_button)
        self.image_folder_button = FolderButton("Bildordner öffnen")
        self.image_folder_button.open_requested.connect(self.folder_requested)
        tools.addWidget(self.image_folder_button)
        tools.addStretch()
        self.threshold = QSlider(Qt.Orientation.Horizontal)
        self.threshold.setObjectName("thresholdSlider")
        self.threshold.setRange(5, 95)
        self.threshold.setSingleStep(5)
        self.threshold.setPageStep(10)
        self.threshold.setValue(25)
        self.threshold.setFixedSize(64, 20)
        tip = "Trefferschwelle: nur Erkennungen ab dieser Konfidenz anzeigen"
        self.threshold.setToolTip(tip)
        self.threshold.setAccessibleName(f"Trefferschwelle · {title}")
        self.threshold_label = QLabel("25 %")
        self.threshold_label.setObjectName("attributeFieldLabel")
        # Breite des längsten Werts, damit nichts springt und kein Leerraum entsteht.
        self.threshold_label.setFixedWidth(
            self.threshold_label.fontMetrics().horizontalAdvance("95 %") + 1
        )
        self.threshold_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.threshold_label.setToolTip(tip)
        self.threshold.valueChanged.connect(self.update_threshold)
        tools.addWidget(self.threshold)
        tools.addSpacing(4)
        tools.addWidget(self.threshold_label)
        tools.addSpacing(GLYPH_PAD)  # Text hat keinen Innenrand wie die Symbole
        self.origin_label = QLabel()
        self.origin_label.setObjectName("viewportOrigin")
        self.origin_label.hide()
        tools.addWidget(self.origin_label)
        self.overlay_button = self.tool_button("Eigene Beschriftung gestrichelt einblenden", "tag")
        self.overlay_button.setCheckable(True)
        toggle_icon(self.overlay_button, "tag")
        self.overlay_button.toggled.connect(
            lambda: self.prediction is not None and self.render_requested.emit()
        )
        self.overlay_button.setEnabled(False)
        tools.addWidget(self.overlay_button)
        self.run_button = self.tool_button("Ausführen", "run")
        self.run_button.clicked.connect(lambda: self.execution_requested.emit())
        self.run_button.setEnabled(False)
        self.run_button.setToolTip("Zum Erkennen ein Bild und ein Modell auswählen")
        tools.addWidget(self.run_button)
        self.settings_button = self.tool_button("Einstellungen", "wrench")
        self.settings_button.clicked.connect(self.open_settings)
        tools.addWidget(self.settings_button)
        layout.addWidget(toolbar)

        self.error = QLabel()
        self.error.setObjectName("viewportError")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)

        self.content = QStackedWidget()
        placeholder = QWidget()
        empty = QVBoxLayout(placeholder)
        empty.addStretch()
        for text, name in (
            (title, "placeholderTitle"),
            ("Bild über das Bildsymbol öffnen", "placeholderHint"),
        ):
            label = QLabel(text)
            label.setObjectName(name)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.addWidget(label)
        empty.addStretch()
        self.content.addWidget(placeholder)
        self.preview = ImagePreview()
        self.content.addWidget(self.preview)
        layout.addWidget(self.content, 1)
        for widget in [self, *self.findChildren(QWidget)]:
            widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.MouseButtonPress):
            self.activated.emit(self)
        return super().eventFilter(watched, event)

    def tool_button(self, text, symbol):
        button = QToolButton()
        button.setObjectName("viewportToolButton")
        button.setText(text)
        button.setToolTip(text)
        button.setAccessibleName(f"{text} · {self.title}")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setIcon(icon(symbol, color="#c7c7c7"))
        button.setIconSize(QSize(16, 16))
        fit_to_glyph(button)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def open_settings(self):
        if self.settings_window is None:
            self.settings_window = QDialog(self)
            self.settings_window.setObjectName("viewportSettings")
            self.settings_window.setWindowTitle(f"Einstellungen · {self.title}")
            layout = QVBoxLayout(self.settings_window)
            layout.setContentsMargins(10, 10, 10, 10)
            layout.setSpacing(6)
            layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
            self.model_input = ModelAttributeSection("Modell")
            self.model_input.setMinimumWidth(400)
            self.model_input.model_selected.connect(self.model_selected.emit)
            self.model_input.browse_requested.connect(self.choose_model)
            self.model_input.add_requested.connect(self.add_models_requested.emit)
            self.model_input.folder_requested.connect(self.folder_requested)
            self.model_input.file_row.setEnabled(not self.busy)
            layout.addWidget(self.model_input)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            buttons.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
            buttons.rejected.connect(self.settings_window.close)
            layout.addWidget(buttons)
        self.model_input.set_models(self.available_models)
        self.model_input.set_paths([self.model_path] if self.model_path else [])
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()

    def set_models(self, entries):
        self.available_models = entries
        if self.model_input is not None:
            self.model_input.set_models(entries)

    def set_model(self, path):
        path = Path(path).resolve() if path else None
        if path != self.model_path:
            self.revision += 1
            self.clear_prediction()
        self.model_path = path
        if self.model_input is not None:
            self.model_input.set_paths([self.model_path] if self.model_path else [])
        self.changed.emit()

    def set_busy(self, busy):
        self.busy = busy
        self.change_image_button.setEnabled(not busy)
        if self.model_input is not None:
            self.model_input.file_row.setEnabled(not busy)

    def confidence(self):
        return self.threshold.value() / 100

    def update_threshold(self, value):
        self.threshold_label.setText(f"{value} %")
        if self.prediction is not None:
            self.render_requested.emit()

    def clear_prediction(self):
        self.prediction = None
        self.error.hide()
        self.origin_label.hide()
        self.overlay_button.setEnabled(False)
        if not self.source_pixmap.isNull():
            self.preview.set_image(self.source_pixmap)
            self.preview.setAccessibleName(f"{self.title}: {self.image_path.name}")

    def show_prediction(self, prediction, pixmap):
        self.prediction = prediction
        self.error.hide()
        self.preview.set_image(pixmap)
        self.preview.setAccessibleName(
            f"{self.title}: {len(prediction['detections'])} erkannte Objekte · "
            f"{prediction['model'].name} · {prediction['source'].name}"
        )

    def choose_model(self):
        path, _ = QFileDialog.getOpenFileName(
            self.settings_window,
            f"Modell auswählen · {self.title}",
            str(self.model_path.parent) if self.model_path else str(ROOT),
            MODEL_FILTER,
        )
        if path:
            self.model_selected.emit(Path(path))

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"Bild wechseln · {self.title}",
            str(self.image_path.parent) if self.image_path else "",
            IMAGE_FILTER,
        )
        if path:
            return self.open_image(path)
        return False

    def open_image(self, path):
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            self.error.setText("Das Bild lässt sich nicht öffnen. Bitte eine andere Datei wählen.")
            self.error.setToolTip(reader.errorString())
            self.error.show()
            return False
        self.error.hide()
        self.revision += 1
        self.prediction = None
        self.image_path = Path(path)
        self.image_folder_button.set_path(self.image_path)
        self.source_pixmap = QPixmap.fromImage(image)
        self.preview.set_image(self.source_pixmap)
        self.preview.setAccessibleName(f"{self.title}: {self.image_path.name}")
        self.content.setCurrentWidget(self.preview)
        self.change_image_button.setToolTip(f"Bild wechseln …\n{self.image_path}")
        self.changed.emit()
        return True

    def clear_image(self):
        self.revision += 1
        self.prediction = None
        self.source_pixmap = QPixmap()
        self.image_path = None
        self.image_folder_button.set_path(None)
        self.preview.set_image(QPixmap())
        self.content.setCurrentIndex(0)
        self.error.hide()
        self.change_image_button.setToolTip("Bild wechseln …")


class ImageWorkspace(QWidget):
    """Erster Layoutstand: Projektmedien, Galerie und rechter Beschriftungsbereich."""

    changed = Signal()
    import_requested = Signal(object)
    folder_link_requested = Signal(object)
    folder_remove_requested = Signal(str)
    folder_requested = Signal(object)
    DEFAULT_SIZES = [220, 480, 480]

    def __init__(self):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("trainingSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        self.pending_sizes = list(self.DEFAULT_SIZES)

        self.library, library_layout, library_tools = self.panel("Projektmedien", 180)
        self.import_button = QToolButton()
        self.import_button.setObjectName("viewportToolButton")
        self.import_button.setIcon(icon("image", color="#c7c7c7"))
        self.import_button.setIconSize(QSize(16, 16))
        self.import_button.setFixedSize(20, 20)
        self.import_button.setAccessibleName("Bilder importieren")
        self.import_button.setToolTip("Bilder ins Projekt importieren …")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.choose_images)
        library_tools.addWidget(self.import_button)
        self.link_folder_button = QToolButton()
        self.link_folder_button.setObjectName("viewportToolButton")
        self.link_folder_button.setIcon(icon("folder-plus", color="#c7c7c7"))
        self.link_folder_button.setIconSize(QSize(16, 16))
        self.link_folder_button.setFixedSize(20, 20)
        self.link_folder_button.setAccessibleName("Ordnerbereich verknüpfen")
        self.link_folder_button.setToolTip("Ordnerbereich verknüpfen …")
        self.link_folder_button.setEnabled(False)
        self.link_folder_button.clicked.connect(self.choose_linked_folder)
        library_tools.addWidget(self.link_folder_button)
        self.source_folder_button = FolderButton("Ordner öffnen · Auswahl oder Projekt")
        self.source_folder_button.open_requested.connect(self.folder_requested)
        library_tools.addWidget(self.source_folder_button)
        self.project_folder = None
        self.project = None
        self.records = {}
        self.available_ids = set()
        self.gallery_ids = []
        self.selected_image = None
        self.scan_complete = False
        self.editor_record_key = None
        self.areas = []
        self.root_path = ElidedLabel("Kein Projekt geöffnet")
        self.root_path.setObjectName("attributeFieldLabel")
        self.root_path.setContentsMargins(8, 0, 8, 0)
        library_layout.addWidget(self.root_path)
        self.media_list = ProjectMediaTree()
        self.media_list.files_dropped.connect(self.import_requested)
        self.media_list.membership_changed.connect(self.set_gallery_membership)
        self.media_list.source_remove_requested.connect(self.folder_remove_requested)
        self.media_list.layout_changed.connect(self.changed)
        self.media_list.itemActivated.connect(self.activate_media_item)
        self.media_list.role_menu = self.role_menu
        self.media_list.itemDoubleClicked.connect(self.activate_media_item)
        self.media_list.currentItemChanged.connect(self.update_folder_buttons)
        library_layout.addWidget(self.media_list, 1)
        self.media_error = QLabel()
        self.media_error.setObjectName("viewportError")
        self.media_error.setWordWrap(True)
        self.media_error.hide()
        library_layout.addWidget(self.media_error)

        self.gallery, gallery_layout, gallery_tools = self.panel("Galerie", 240)
        self.gallery_filter = "all"
        self.gallery_count = QLabel("0 Bilder")
        gallery_tools.addWidget(self.gallery_count)
        gallery_tools.addSpacing(GLYPH_PAD)
        self.filter_button = self.small_tool("Galerie filtern", "filter")
        self.filter_button.setEnabled(True)
        self.filter_button.clicked.connect(self.show_filter_menu)
        gallery_tools.addWidget(self.filter_button)
        self.gallery_list = GalleryList()
        self.gallery_list.added.connect(self.add_gallery)
        self.gallery_list.removed.connect(self.remove_gallery)
        self.gallery_list.image_selected.connect(self.select_gallery_image)
        self.gallery_list.preview_ready.connect(self.show_gallery_image)
        self.gallery_list.role_menu = self.role_menu
        gallery_layout.addWidget(self.gallery_list, 1)

        self.labeling, labeling_layout, labeling_tools = self.panel("Beschriftung", 320)
        self.labeling_name = ElidedLabel()
        self.labeling_name.setObjectName("attributeFieldLabel")
        labeling_tools.addWidget(self.labeling_name, 1)
        self.role_chip = QComboBox()
        self.role_chip.setObjectName("roleSelect")
        self.role_chip.setView(QListView())  # damit die Liste per Stylesheet gestaltet wird
        self.role_chip.setToolTip("Verwendung dieses Bildes beim Training")
        self.role_chip.setAccessibleName("Verwendung beim Training")
        self.role_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.role_chip.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.role_chip.setFixedHeight(20)
        for index, (key, label) in enumerate(ROLES.items()):
            self.role_chip.addItem(label, key)
            if key in BADGE_COLORS:
                # In der Liste in der aufgehellten Abzeichenfarbe.
                self.role_chip.setItemData(
                    index, QColor(BADGE_COLORS[key]).lighter(150), Qt.ItemDataRole.ForegroundRole
                )
        self.role_chip.activated.connect(self.choose_role)
        self.role_chip.hide()
        labeling_tools.addSpacing(GROUP_GAP)
        labeling_tools.addWidget(self.role_chip)
        labeling_tools.addSpacing(GLYPH_PAD)  # Feld hat keinen Innenrand wie die Symbole
        self.role_info = InfoButton("Verwendung beim Training", ROLE_HELP)
        self.role_info.hide()
        labeling_tools.addWidget(self.role_info)
        self.previous_button = self.small_tool("Vorheriges Bild · A", "chevron-left")
        self.previous_button.clicked.connect(lambda: self.step_image(-1))
        self.next_button = self.small_tool("Nächstes Bild · D", "chevron-right")
        self.next_button.clicked.connect(lambda: self.step_image(1))
        self.next_open_button = self.small_tool("Nächstes offenes Bild · N", "next-open")
        self.next_open_button.clicked.connect(self.next_open_image)
        for button in (self.previous_button, self.next_button, self.next_open_button):
            labeling_tools.addWidget(button)
        self.labeling_folder_button = FolderButton("Ordner öffnen", text=True)
        self.labeling_folder_button.open_requested.connect(self.folder_requested)
        labeling_tools.addWidget(self.labeling_folder_button)
        self.editor = AnnotationEditor()
        self.editor.changed.connect(self.changed)
        self.editor.labels_changed.connect(self.annotation_changed)
        self.labeling_content = self.editor.image_stack
        self.labeling_preview = self.editor.canvas
        labeling_layout.addWidget(self.editor, 1)

        # Einbuchstabige Kürzel: Eingabefelder behalten Buchstaben und Ziffern für sich.
        self.shortcuts = []
        bindings = [
            ("A", lambda: self.step_image(-1)),
            ("D", lambda: self.step_image(1)),
            ("N", self.next_open_image),
        ]
        bindings += [
            (str(number), lambda index=number - 1: self.editor.select_class_index(index))
            for number in range(1, 10)
        ]
        for sequence, callback in bindings:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)

        for index, panel in enumerate((self.library, self.gallery, self.labeling)):
            self.splitter.addWidget(panel)
            self.splitter.setStretchFactor(index, 0 if index == 0 else 1)
        self.splitter.splitterMoved.connect(self.remember_sizes)
        layout.addWidget(self.splitter)

    def set_project(self, project):
        self.project = project
        self.gallery_filter = "all"
        self.project_folder = project.folder if project else None
        self.media_list.project_folder = self.project_folder
        self.gallery_ids = []
        self.selected_image = None
        self.records = {}
        self.editor_record_key = None
        self.editor.set_project(project)
        self.areas = (
            [
                {
                    "id": None,
                    "path": project.folder,
                    "name": project.folder.name,
                    "directories": [],
                    "missing": False,
                }
            ]
            if project
            else []
        )
        self.media_list.nodes = {}
        self.media_list.restore_expanded(None)
        self.labeling_preview.set_image(QPixmap())
        self.labeling_name.clear()
        self.labeling_content.setCurrentIndex(0)
        self.root_path.setText(str(project.folder) if project else "Kein Projekt geöffnet")
        self.media_list.empty.setText(
            "Bilder hierher ziehen oder im Projektordner ablegen"
            if project
            else "Projekt anlegen oder öffnen"
        )
        self.media_error.hide()
        self.set_media([], scanned=False)

    def set_media(self, records, *, scanned=True):
        self.scan_complete = scanned
        self.records = (
            {
                record["id"]: {**record, "_resolved_path": str(self.project.media_path(record))}
                for record in self.project.data.get("media", [])
            }
            if self.project
            else {}
        )
        self.available_ids = {record["id"] for record in records}
        self.refresh_media_tree()
        self.refresh_gallery()

    def set_areas(self, areas):
        self.areas = areas

    def refresh_media_tree(self):
        missing_sources = {area["id"] for area in self.areas if area.get("missing")}
        records = [
            {**record, "missing": identifier not in self.available_ids}
            for identifier, record in self.records.items()
            if identifier in self.available_ids or record.get("root_id") in missing_sources
        ]
        self.media_list.set_contents(
            self.project, records, self.areas, self.gallery_ids, scanned=self.scan_complete
        )
        self.update_folder_buttons()

    def activate_media_item(self, item, _column=0):
        identifier = item.data(0, Qt.ItemDataRole.UserRole)
        if identifier:
            self.add_gallery([identifier])

    def set_gallery_membership(self, identifiers, checked):
        if checked:
            self.add_gallery(identifiers)
        else:
            self.remove_gallery(identifiers)

    def refresh_gallery(self):
        self.media_list.sync_checks(self.gallery_ids)
        records = [
            {
                **self.records[identifier],
                "missing": self.scan_complete and identifier not in self.available_ids,
            }
            for identifier in self.gallery_ids
            if identifier in self.records
        ]
        roles = self.project.data.get("splits", {}) if self.project else {}
        for record in records:
            record["_role"] = roles.get(record["id"])
        total = len(records)
        labeled = sum(1 for record in records if self.is_labeled(record))
        records = [record for record in records if self.matches_filter(record)]
        if self.gallery_filter == "all":
            self.gallery_count.setText(f"{labeled} / {total} beschriftet" if total else "0 Bilder")
        else:
            self.gallery_count.setText(
                f"{len(records)} von {total} · {self.FILTERS[self.gallery_filter]}"
            )
        self.filter_button.setIcon(
            icon("filter", color="#94cff7" if self.gallery_filter != "all" else "#c7c7c7")
        )
        self.update_role_chip()
        self.gallery_list.set_entries(
            self.project_folder, records, self.records, self.selected_image
        )
        if not self.selected_image:
            self.labeling_content.setCurrentIndex(0)
            self.labeling_name.clear()
            self.editor.set_record(None)
            self.editor_record_key = None
        self.update_navigation()
        self.update_folder_buttons()

    FILTERS = {
        "all": "Alle Bilder",
        "open": "Offen",
        "labeled": "Beschriftet",
        "train": "Fest: Training",
        "val": "Fest: Validierung",
        "test": "Test",
    }

    @staticmethod
    def is_labeled(record):
        return record.get("annotation", {}).get("state") == "labeled" and not record.get("missing")

    def matches_filter(self, record):
        mode = self.gallery_filter
        if mode == "open":
            return not self.is_labeled(record)
        if mode == "labeled":
            return self.is_labeled(record)
        if mode in ("train", "val", "test"):
            return record.get("_role") == mode
        return True

    def set_filter(self, mode):
        self.gallery_filter = mode if mode in self.FILTERS else "all"
        self.refresh_gallery()

    def show_filter_menu(self):
        menu = QMenu(self)
        for index, (key, title) in enumerate(self.FILTERS.items()):
            if index == 3:
                menu.addSeparator()
            action = menu.addAction(title, lambda key=key: self.set_filter(key))
            action.setCheckable(True)
            action.setChecked(key == self.gallery_filter)
        menu.exec(self.filter_button.mapToGlobal(self.filter_button.rect().bottomLeft()))

    def role_menu(self, identifiers, parent):
        roles = self.project.data.get("splits", {}) if self.project else {}
        current = {roles.get(identifier, "auto") for identifier in identifiers}
        count = len(identifiers)
        title = "Verwenden für" + (f" ({count} Bilder)" if count > 1 else "")
        menu = QMenu(title, parent)
        menu.setEnabled(bool(self.project and identifiers))
        for key, label in ROLES.items():
            action = menu.addAction(label, lambda key=key: self.set_roles(identifiers, key))
            action.setCheckable(True)
            action.setChecked(current == {key})
        return menu

    def set_roles(self, identifiers, role):
        if not self.project:
            return
        set_split(self.project, identifiers, role)
        self.refresh_gallery()
        self.changed.emit()

    def reset_roles(self):
        if self.project:
            reset_splits(self.project)
            self.refresh_gallery()
            self.changed.emit()

    def update_role_chip(self):
        if not self.project or not self.selected_image:
            self.role_chip.hide()
            self.role_info.hide()
            return
        role = self.project.data.get("splits", {}).get(self.selected_image, "auto")
        self.role_chip.blockSignals(True)
        self.role_chip.setCurrentIndex(self.role_chip.findData(role))
        self.role_chip.blockSignals(False)
        # Gleiche Farbe wie das Galerie-Abzeichen (VAL = Validierung usw.).
        self.role_chip.setProperty("role", role)
        self.role_chip.style().unpolish(self.role_chip)
        self.role_chip.style().polish(self.role_chip)
        self.role_chip.show()
        self.role_info.show()

    def choose_role(self, index):
        if self.selected_image:
            self.set_roles([self.selected_image], self.role_chip.itemData(index))

    @staticmethod
    def small_tool(title, symbol):
        button = QToolButton()
        button.setObjectName("viewportToolButton")
        button.setIcon(icon(symbol, color="#c7c7c7"))
        button.setIconSize(QSize(16, 16))
        fit_to_glyph(button)
        button.setToolTip(title)
        button.setAccessibleName(title.split(" · ")[0])
        button.setEnabled(False)
        return button

    def step_image(self, delta):
        count = self.gallery_list.count()
        if not count:
            return
        row = self.gallery_list.currentRow()
        target = min(count - 1, max(0, (row if row >= 0 else -delta) + delta))
        self.show_gallery_row(target)

    def next_open_image(self):
        count = self.gallery_list.count()
        start = self.gallery_list.currentRow()
        for offset in range(1, count + 1):
            row = (start + offset) % count
            record = self.gallery_list.item(row).data(Qt.ItemDataRole.UserRole)
            if record.get("annotation", {}).get("state") != "labeled" and not record.get("missing"):
                self.show_gallery_row(row)
                return
        bar = self.window().statusBar() if hasattr(self.window(), "statusBar") else None
        if bar is not None:
            bar.showMessage("Alle Bilder in der Galerie sind beschriftet.", 4000)

    def show_gallery_row(self, row):
        if row != self.gallery_list.currentRow():
            self.gallery_list.setCurrentRow(row)
        self.gallery_list.scrollToItem(self.gallery_list.item(row))

    def update_navigation(self):
        count = self.gallery_list.count()
        self.previous_button.setEnabled(count > 1)
        self.next_button.setEnabled(count > 1)
        self.next_open_button.setEnabled(count > 0)

    def add_gallery(self, identifiers):
        added = [identifier for identifier in identifiers if identifier in self.records]
        if not added:
            return
        self.gallery_ids = list(dict.fromkeys([*self.gallery_ids, *added]))
        self.selected_image = added[-1]
        self.refresh_gallery()
        self.changed.emit()

    def remove_gallery(self, identifiers):
        self.gallery_ids = [
            identifier for identifier in self.gallery_ids if identifier not in identifiers
        ]
        if self.selected_image not in self.gallery_ids:
            self.selected_image = self.gallery_ids[0] if self.gallery_ids else None
        self.refresh_gallery()
        self.changed.emit()

    def select_gallery_image(self, record):
        changed = self.selected_image != record["id"]
        self.selected_image = record["id"]
        self.labeling_folder_button.set_path(self.project.media_path(record))
        self.labeling_name.setText(record.get("name", Path(record["path"]).name))
        self.update_role_chip()
        owned = self.project.data.get("annotations", {}).get(record["id"])
        label_revision = (
            [] if owned is not None else record.get("annotation", {}).get("revision", [])
        )
        key = (
            record["id"],
            tuple(record.get("revision", [])),
            tuple(label_revision),
            record.get("_resolved_path"),
            record.get("missing", False),
        )
        if key != self.editor_record_key:
            self.editor_record_key = key
            self.editor.set_record(record)
            if not record.get("missing"):
                self.gallery_list.request(record, "preview")
        if changed:
            self.changed.emit()

    def show_gallery_image(self, identifier, pixmap):
        if identifier == self.selected_image:
            self.editor.set_image(pixmap)

    def update_folder_buttons(self, *_):
        item = self.media_list.currentItem() or next(iter(self.media_list.selectedItems()), None)
        self.source_folder_button.set_path(item.toolTip(0) if item else self.project_folder)
        record = self.records.get(self.selected_image)
        self.labeling_folder_button.set_path(
            self.project.media_path(record) if self.project and record else None
        )

    def annotation_changed(self, identifier):
        record = next(
            (item for item in self.project.data["media"] if item["id"] == identifier), None
        )
        if record is not None:
            self.records[identifier] = {
                **record,
                "_resolved_path": str(self.project.media_path(record)),
            }
            # The editor already displays this document; refresh only the gallery status.
            if self.editor_record_key and self.selected_image == identifier:
                self.editor_record_key = (
                    *self.editor_record_key[:2],
                    (),
                    *self.editor_record_key[3:],
                )
            self.refresh_gallery()
            self.changed.emit()

    def set_import_enabled(self, enabled):
        self.import_button.setEnabled(enabled)
        self.link_folder_button.setEnabled(enabled)
        self.media_list.import_allowed = enabled

    def choose_linked_folder(self):
        if not self.project_folder:
            return
        path = QFileDialog.getExistingDirectory(
            self, "Ordnerbereich verknüpfen", str(self.project_folder)
        )
        if path:
            self.folder_link_requested.emit(Path(path))

    def choose_images(self):
        if not self.project_folder:
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Bilder ins Projekt importieren", str(self.project_folder), IMAGE_FILTER
        )
        if paths:
            self.import_requested.emit([Path(path) for path in paths])

    @staticmethod
    def panel(title, minimum_width):
        panel = QFrame()
        panel.setObjectName("workspaceViewport")
        panel.setAccessibleName(title)
        panel.setMinimumWidth(minimum_width)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QWidget()
        header.setObjectName("viewportToolbar")
        header.setFixedHeight(TOOLBAR_HEIGHT)
        tools = QHBoxLayout(header)
        tools.setContentsMargins(8, 0, 5, 1)
        tools.setSpacing(TOOL_SPACING)
        tools.addWidget(QLabel(title))
        tools.addSpacing(GROUP_GAP)
        tools.addStretch()
        layout.addWidget(header)
        return panel, layout, tools

    @staticmethod
    def placeholder(title, hint):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(4)
        layout.addStretch()
        for text, name in ((title, "placeholderTitle"), (hint, "placeholderHint")):
            label = QLabel(text)
            label.setObjectName(name)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addStretch()
        return widget

    def remember_sizes(self, *_):
        self.pending_sizes = self.splitter.sizes()
        self.changed.emit()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.apply_sizes)

    def apply_sizes(self):
        self.splitter.setSizes(self.pending_sizes)

    def reset_layout(self):
        self.pending_sizes = list(self.DEFAULT_SIZES)
        self.editor.reset_layout()
        if self.isVisible():
            self.apply_sizes()


class Workspace(QWidget):
    changed = Signal()
    # Seitenindizes im Stack; gespeicherte Ansichts-IDs bleiben stabil.
    SINGLE, COMPARE, TRAINING, IMAGES = range(4)
    # Sichtbare Reihenfolge in der Sidebar.
    VIEW_ORDER = (IMAGES, TRAINING, SINGLE, COMPARE)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("workspaceContent")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = QWidget()
        self.sidebar.setObjectName("workspaceSidebar")
        self.sidebar.setFixedWidth(48)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(4, 8, 4, 8)
        sidebar_layout.setSpacing(4)
        self.view_stack = QStackedWidget()
        self.view_stack.setObjectName("workspaceViews")
        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        self.view_buttons = []
        self.viewports = []
        self.current_viewport = None
        for index, (title, symbol) in enumerate(
            (
                ("Einzelansicht", "window"),
                ("Objektvergleich", "windows"),
                ("Training", "terminal"),
                ("Bilder", "image"),
            )
        ):
            button = QToolButton()
            button.setObjectName("workspaceViewButton")
            button.setText(title)
            button.setToolTip(f"{title} · {key_text(f'Ctrl+{self.VIEW_ORDER.index(index) + 1}')}")
            button.setAccessibleName(title)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setIcon(icon(symbol, color="#aaaaaa"))
            button.setIconSize(QSize(24, 24))
            button.setFixedSize(40, 36)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda checked=False, target=index: self.view_stack.setCurrentIndex(target)
            )
            self.button_group.addButton(button, index)
            self.view_buttons.append((button, symbol))
        for index in self.VIEW_ORDER:
            sidebar_layout.addWidget(self.view_buttons[index][0])
        sidebar_layout.addStretch()
        layout.addWidget(self.sidebar)
        layout.addWidget(self.view_stack, 1)

        for titles in (("Einzelansicht",), ("Objekt A", "Objekt B")):
            page = QWidget()
            panels = QHBoxLayout(page)
            panels.setContentsMargins(24, 24, 24, 24)
            panels.setSpacing(16)
            for title in titles:
                viewport = Viewport(title)
                viewport.changed.connect(lambda *_: self.changed.emit())
                viewport.activated.connect(self.activate_viewport)
                self.viewports.append(viewport)
                panels.addWidget(viewport, 1)
            self.view_stack.addWidget(page)
        self.training_view = TrainingView()
        self.training_view.changed.connect(lambda *_: self.changed.emit())
        self.view_stack.addWidget(self.training_view)
        self.image_workspace = ImageWorkspace()
        self.image_workspace.changed.connect(lambda *_: self.changed.emit())
        self.view_stack.addWidget(self.image_workspace)
        self.view_stack.currentChanged.connect(self.update_buttons)
        self.view_stack.currentChanged.connect(lambda *_: self.changed.emit())
        self.update_buttons(0)

    def update_buttons(self, index):
        for position, (button, symbol) in enumerate(self.view_buttons):
            selected = position == index
            button.setChecked(selected)
            button.setIcon(icon(symbol, color="#eeeeee" if selected else "#aaaaaa"))
        if index == 0:
            self.activate_viewport(self.viewports[0])
        elif index == 1 and self.current_viewport not in self.viewports[1:]:
            self.activate_viewport(self.viewports[1])

    def activate_viewport(self, viewport):
        if self.current_viewport is viewport:
            return
        self.current_viewport = viewport
        for panel in self.viewports:
            panel.setProperty("active", panel is viewport)
            panel.style().unpolish(panel)
            panel.style().polish(panel)
        self.changed.emit()

    def active_image_view(self):
        index = self.view_stack.currentIndex()
        if index == 0:
            return self.viewports[0]
        if index == 1:
            return (
                self.current_viewport
                if self.current_viewport in self.viewports[1:]
                else self.viewports[1]
            )
        return None

    def reset_layout(self):
        self.image_workspace.reset_layout()
        self.training_view.pending_splitter_sizes = [640, 320]
        self.training_view.splitter.setSizes([640, 320])
        if self.training_view.isVisible():
            self.training_view.apply_pending_layout()
        for viewport in self.viewports:
            viewport.preview.fit_image()
        self.changed.emit()

    def serialize(self, reference):
        view = self.training_view

        def path(value):
            return reference(value) if value else None

        return {
            "view": self.view_stack.currentIndex(),
            "active_viewport": self.viewports.index(self.current_viewport)
            if self.current_viewport
            else 0,
            "images": [path(viewport.image_path) for viewport in self.viewports],
            "models": [path(viewport.model_path) for viewport in self.viewports],
            "image_workspace": {
                "splitter": self.image_workspace.pending_sizes,
                "active_annotation_class": self.image_workspace.editor.active_class,
                "annotation_splitter": self.image_workspace.editor.pending_sizes,
                "gallery_ids": list(self.image_workspace.gallery_ids),
                "selected_image": self.image_workspace.selected_image,
                "expanded_media_folders": self.image_workspace.media_list.expanded_keys(),
            },
            "training": {
                "model_name": view.model_name.text(),
                "optimizer": view.parameters.optimizer.currentData(),
                "use_project_data": view.use_project_data.isChecked(),
                "project_data_expanded": view.project_data_section.toggle.isChecked(),
                "model": path(view.model_path),
                "images": path(view.image_folder),
                "annotations": [reference(value) for value in view.annotation_paths],
                "class_file": path(view.classes_input.class_file),
                "custom": view.classes_input.custom_checkbox.isChecked(),
                "class_text": view.classes_input.editor.toPlainText(),
                "last_model": path(view.last_model),
                "last_run_dir": path(view.last_run_dir),
                "parameters": {
                    key: {"custom": row.checkbox.isChecked(), "slider": row.slider.value()}
                    for key, row in view.parameters.rows.items()
                },
                "sections": [section.toggle.isChecked() for section in view.input_sections],
                "splitter": view.pending_splitter_sizes or view.splitter.sizes(),
            },
        }

    def restore(self, state, resolve):
        self.blockSignals(True)
        try:
            image_state = state.get("image_workspace", {})
            images = self.image_workspace
            images.pending_sizes = image_state.get("splitter", list(images.DEFAULT_SIZES))
            images.gallery_ids = list(image_state.get("gallery_ids", []))
            images.selected_image = image_state.get("selected_image")
            images.media_list.restore_expanded(image_state.get("expanded_media_folders"))
            images.refresh_media_tree()
            images.refresh_gallery()
            images.editor.refresh_classes(image_state.get("active_annotation_class"))
            images.editor.pending_sizes = image_state.get("annotation_splitter", [480, 200])
            if images.editor.isVisible():
                QTimer.singleShot(0, images.editor.apply_sizes)
            if images.isVisible():
                QTimer.singleShot(0, images.apply_sizes)
            for index, viewport in enumerate(self.viewports):
                model = state.get("models", [None] * 3)[index]
                viewport.set_model(resolve(model) if model else None)
                viewport.clear_image()
                image = state.get("images", [None] * 3)[index]
                if image:
                    viewport.image_path = resolve(image)
                    viewport.open_image(viewport.image_path)
            view = self.training_view
            data = state.get("training", {})
            view.model_name.setText(data.get("model_name", ""))
            optimizer = view.parameters.optimizer
            optimizer.setCurrentIndex(max(0, optimizer.findData(data.get("optimizer", "auto"))))
            view.use_project_data.setChecked(data.get("use_project_data", view.project is not None))
            view.project_data_section.toggle.setChecked(data.get("project_data_expanded", True))
            view.set_data_source()
            view.refresh_project_data()
            for key, attribute, field in (
                ("model", "model_path", view.model_input),
                ("images", "image_folder", view.images_input),
            ):
                value = resolve(data[key]) if data.get(key) else None
                setattr(view, attribute, value)
                field.set_paths([value] if value else [])
            view.annotation_paths = [resolve(value) for value in data.get("annotations", [])]
            view.annotations_input.set_paths(view.annotation_paths)
            classes = view.classes_input
            classes.class_file = resolve(data["class_file"]) if data.get("class_file") else None
            classes.file_classes = []
            classes.set_paths([classes.class_file] if classes.class_file else [])
            classes.error.hide()
            if classes.class_file:
                classes.validate_file()
            classes.custom_checkbox.setChecked(data.get("custom", False))
            classes.toggle_custom(data.get("custom", False))
            classes.editor.setPlainText(data.get("class_text", ""))
            view.last_model = resolve(data["last_model"]) if data.get("last_model") else None
            view.last_run_dir = resolve(data["last_run_dir"]) if data.get("last_run_dir") else None
            view.show_result()
            view.terminal.clear()
            view.reset_progress()
            for key, row in view.parameters.rows.items():
                setting = data.get("parameters", {}).get(key, {})
                row.checkbox.setChecked(False)
                row.set_custom(False)
                if setting.get("custom", False):
                    row.checkbox.setChecked(True)
                    row.slider.setValue(setting["slider"])
            sections = data.get("sections", [])
            for index, section in enumerate(view.input_sections):
                section.toggle.setChecked(sections[index] if index < len(sections) else True)
            view.pending_splitter_sizes = data.get("splitter", [640, 320])
            if view.isVisible():
                QTimer.singleShot(0, view.apply_pending_layout)
            self.current_viewport = None
            self.activate_viewport(self.viewports[state.get("active_viewport", 0)])
            self.view_stack.setCurrentIndex(state.get("view", 0))
        finally:
            self.blockSignals(False)
