"""Trainingsparameter und Trainingsansicht, unabhängig von den Bildarbeitsflächen."""

import json
import time
from pathlib import Path

import yaml
from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFontDatabase, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from data_tools.project_dataset import project_training_snapshot
from data_tools.splits import plan_split
from display.attributes import (
    AttributeSection,
    ClassListSection,
    FileAttributeSection,
    ModelAttributeSection,
)
from display.file_formats import ANNOTATION_FILTER, MODEL_FILTER
from display.folder_button import FolderButton
from display.icons import fit_to_glyph, icon
from display.theme import TOOLBAR_HEIGHT, ChoiceBox
from ki_local.paths import CONFIG
from yolo_models.evaluate import describe_metrics
from yolo_models.runs import is_training_checkpoint, validate_model_name


class ParameterRow(QWidget):
    def __init__(self, title, minimum, maximum, default, multiplier=1, unit=""):
        super().__init__()
        self.default = default
        self.multiplier = multiplier
        self.unit = unit
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 2, 6, 2)
        row.setSpacing(6)
        self.checkbox = QCheckBox(title)
        self.checkbox.setFixedWidth(130)
        self.checkbox.setToolTip(f"Aktivieren, um den Standardwert {default}{unit} zu ändern.")
        row.addWidget(self.checkbox)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setObjectName("trainingParameterSlider")
        self.slider.setAccessibleName(title)
        self.slider.setRange(minimum, maximum)
        self.slider.setValue(round(default / multiplier))
        self.slider.setSingleStep(1)
        self.slider.setPageStep(max(1, (maximum - minimum) // 10))
        self.slider.setEnabled(False)
        row.addWidget(self.slider, 1)
        self.editor = QDoubleSpinBox() if multiplier < 1 else QSpinBox()
        self.editor.setObjectName("trainingParameterEditor")
        if multiplier < 1:
            self.editor.setDecimals(4)
        self.editor.setRange(minimum * multiplier, maximum * multiplier)
        self.editor.setSingleStep(multiplier)
        self.editor.setSuffix(unit)
        self.editor.setAccessibleName(f"{title} eingeben")
        self.editor.setFixedWidth(90)
        self.editor.setKeyboardTracking(False)
        self.editor.setEnabled(False)
        row.addWidget(self.editor)
        self.editor.valueChanged.connect(self.set_editor_value)
        self.slider.valueChanged.connect(self.update_value)
        self.checkbox.toggled.connect(self.set_custom)
        self.update_value()

    def value(self):
        return self.slider.value() * self.multiplier if self.checkbox.isChecked() else self.default

    def set_editor_value(self, value):
        self.slider.setValue(round(value / self.multiplier))
        self.update_value()

    def set_custom(self, enabled):
        if not enabled:
            self.slider.setValue(round(self.default / self.multiplier))
        self.slider.setEnabled(enabled)
        self.editor.setEnabled(enabled)
        self.update_value()

    def update_value(self):
        text = f"{self.value():g}{self.unit}"
        with QSignalBlocker(self.editor):
            self.editor.setValue(self.value())
        self.slider.setToolTip(text + ("" if self.checkbox.isChecked() else " · Standard"))


class TrainingParameters(AttributeSection):
    def __init__(self):
        super().__init__("Trainingsparameter")
        defaults = yaml.safe_load((CONFIG / "training.yaml").read_text(encoding="utf-8"))
        self.default_learning_rate = defaults.get("lr0")
        self.default_optimizer = defaults.get("optimizer", "auto")
        optimizer_row = QWidget()
        optimizer_layout = QHBoxLayout(optimizer_row)
        optimizer_layout.setContentsMargins(10, 4, 6, 4)
        optimizer_label = QLabel("Optimierer")
        optimizer_label.setObjectName("attributeFieldLabel")
        optimizer_label.setFixedWidth(130)
        optimizer_layout.addWidget(optimizer_label)
        self.optimizer = ChoiceBox()
        self.optimizer.setObjectName("startModelChoice")
        self.optimizer.setAccessibleName("Optimierer")
        for title, value in (("Automatisch", "auto"), ("AdamW", "AdamW"), ("SGD", "SGD")):
            self.optimizer.addItem(title, value)
        self.optimizer.setCurrentIndex(
            max(0, self.optimizer.findData(defaults.get("optimizer", "auto")))
        )
        optimizer_label.setBuddy(self.optimizer)
        optimizer_layout.addWidget(self.optimizer, 1)
        self.content_layout.addWidget(optimizer_row)
        self.rows = {}
        for key, title, minimum, maximum, default, multiplier, unit in (
            ("epochs", "Epochen", 1, 500, defaults.get("epochs", 15), 1, ""),
            ("imgsz", "Bildgröße", 2, 64, defaults.get("imgsz", 416), 32, " px"),
            ("batch", "Batchgröße", 1, 128, defaults.get("batch", 4), 1, ""),
            ("val_fraction", "Validierungsanteil", 1, 50, 20, 1, " %"),
            ("patience", "Stopp nach", 0, 100, defaults.get("patience", 10), 1, " Ep."),
            ("lr0", "Lernrate", 1, 1000, defaults.get("lr0", 0.01), 0.0001, ""),
            ("seed", "Zufallsstartwert", 0, 9999, defaults.get("seed", 42), 1, ""),
            ("degrees", "Drehung ±", 0, 180, defaults.get("degrees", 0), 1, "°"),
            ("fliplr", "Spiegelung", 0, 100, round(defaults.get("fliplr", 0.5) * 100), 1, " %"),
        ):
            parameter = ParameterRow(title, minimum, maximum, default, multiplier, unit)
            self.rows[key] = parameter
            parameter.checkbox.toggled.connect(lambda *_: self.changed.emit())
            parameter.slider.valueChanged.connect(lambda *_: self.changed.emit())
            self.content_layout.addWidget(parameter)
        tips = {
            "patience": "Stopp nach so vielen Epochen ohne bessere Validierung. 0 deaktiviert ihn.",
            "lr0": "Start-Lernrate bei AdamW oder SGD; Automatisch wählt sie selbst.",
            "seed": "Bestimmt die Datenaufteilung und den Zufallsstart des Trainings.",
            "degrees": "Zufällige Drehungen bis ± diesem Winkel, nur in den Trainingskopien.",
            "fliplr": "Wahrscheinlichkeit einer horizontalen Spiegelung der Trainingsbilder.",
        }
        for key, tip in tips.items():
            self.rows[key].setToolTip(tip)
        self.optimizer.currentIndexChanged.connect(self.update_optimizer)
        self.update_optimizer()
        hint = QLabel(
            "Ohne Häkchen gilt der Standardwert. Werte auch direkt eingeben.\n"
            "Eine eigene Lernrate ist bei AdamW oder SGD einstellbar."
        )
        hint.setWordWrap(True)
        hint.setObjectName("attributeHint")
        hint.setContentsMargins(12, 4, 6, 8)
        self.content_layout.addWidget(hint)
        self.reset_button = QPushButton("Standardwerte wiederherstellen")
        self.reset_button.setToolTip("Alle Trainingsparameter auf ihre Standardwerte zurücksetzen")
        self.reset_button.clicked.connect(self.reset_defaults)
        reset_row = QHBoxLayout()
        reset_row.setContentsMargins(10, 2, 6, 8)
        reset_row.addWidget(self.reset_button)
        reset_row.addStretch()
        self.content_layout.addLayout(reset_row)

    def reset_defaults(self):
        self.optimizer.setCurrentIndex(max(0, self.optimizer.findData(self.default_optimizer)))
        self.update_optimizer()
        for row in self.rows.values():
            row.checkbox.setChecked(False)
            row.set_custom(False)
        self.changed.emit()

    def values(self):
        values = {key: row.value() for key, row in self.rows.items()}
        values["val_fraction"] /= 100
        values["fliplr"] /= 100
        values["optimizer"] = self.optimizer.currentData()
        if values["optimizer"] == "auto":
            values.pop("lr0")
        return values

    def update_optimizer(self, *_):
        manual = self.optimizer.currentData() != "auto"
        learning_rate = self.rows["lr0"]
        learning_rate.default = self.default_learning_rate or (
            0.001 if self.optimizer.currentData() == "AdamW" else 0.01
        )
        if not learning_rate.checkbox.isChecked():
            learning_rate.set_custom(False)
        learning_rate.checkbox.setToolTip(
            f"Aktivieren, um den Standardwert {learning_rate.default:g} zu ändern."
        )
        learning_rate.setEnabled(manual)
        self.changed.emit()


def duration(seconds):
    """Grobe, gut lesbare Dauer: „40 s“, „3 Min.“, „1 Std. 5 Min.“."""
    seconds = max(0, round(seconds))
    if seconds < 60:
        return f"{max(5, round(seconds / 5) * 5)} s"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{minutes} Min."
    return f"{minutes // 60} Std. {minutes % 60} Min."


class TrainingView(QWidget):
    start_requested = Signal()
    cancel_requested = Signal()
    changed = Signal()
    folder_requested = Signal(object)
    reset_roles_requested = Signal()
    test_requested = Signal()
    show_role_requested = Signal(str)

    def __init__(self):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("trainingSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)

        self.canvas = QFrame()
        self.canvas.setObjectName("trainingCanvas")
        self.canvas.setAccessibleName("Trainingscanvas")
        self.canvas.setMinimumWidth(280)
        self.model_path = None
        self.last_model = None
        self.last_run_dir = None
        self.running = False
        self.clock = time.monotonic
        self.epoch_clock = None
        self.cancelling = False
        self.project = None
        self.pending_splitter_sizes = None
        self.image_folder = None
        self.annotation_paths = []
        canvas_layout = QVBoxLayout(self.canvas)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        attributes = QWidget()
        attributes.setObjectName("trainingAttributes")
        sections = QVBoxLayout(attributes)
        sections.setContentsMargins(8, 8, 8, 8)
        sections.setSpacing(4)
        self.model_input = ModelAttributeSection(allow_unlisted=False)
        self.model_input.browse_requested.connect(self.choose_model)
        sections.addWidget(self.model_input)
        self.output_section = AttributeSection("Neues Modell")
        name_row = QWidget()
        name_layout = QHBoxLayout(name_row)
        name_layout.setContentsMargins(10, 5, 6, 5)
        name_label = QLabel("Name")
        name_label.setObjectName("attributeFieldLabel")
        name_label.setFixedWidth(100)
        name_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        name_layout.addWidget(name_label)
        self.model_name = QLineEdit()
        self.model_name.setObjectName("attributePathField")
        self.model_name.setAccessibleName("Name des trainierten Modells")
        self.model_name.setPlaceholderText("z. B. Vasen – Versuch 1 (optional)")
        self.model_name.setMaxLength(80)
        self.model_name.setToolTip(
            "Name des neuen Modells in der Modellauswahl. "
            "Leer lassen für einen automatischen Namen."
        )
        name_label.setBuddy(self.model_name)
        name_layout.addWidget(self.model_name, 1)
        self.output_section.content_layout.addWidget(name_row)
        self.model_name.textChanged.connect(lambda *_: self.changed.emit())
        sections.addWidget(self.output_section)
        self.project_data_section = AttributeSection("Projektdaten")
        project_controls = QWidget()
        project_layout = QVBoxLayout(project_controls)
        project_layout.setContentsMargins(12, 8, 8, 10)
        project_layout.setSpacing(6)
        self.use_project_data = QCheckBox("Projektmedien verwenden")
        self.use_project_data.setToolTip(
            "Bilder, Beschriftungen und Klassen aus dem geöffneten Projekt übernehmen. "
            "Für externe YOLO-Dateien das Häkchen entfernen."
        )
        project_layout.addWidget(self.use_project_data)
        self.project_summary = QWidget()
        summary_layout = QVBoxLayout(self.project_summary)
        summary_layout.setContentsMargins(0, 0, 0, 0)
        summary_layout.setSpacing(5)
        self.project_images_summary = QLabel()
        self.project_split_summary = QLabel()
        self.project_classes_summary = QLabel()
        self.project_scope = QLabel()
        for label in (
            self.project_images_summary,
            self.project_split_summary,
            self.project_classes_summary,
        ):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            summary_layout.addWidget(label)
        self.split_issues = QWidget()
        self.split_issues_layout = QVBoxLayout(self.split_issues)
        self.split_issues_layout.setContentsMargins(0, 0, 0, 0)
        self.split_issues_layout.setSpacing(3)
        summary_layout.addWidget(self.split_issues)
        self.project_scope.setWordWrap(True)
        self.project_scope.setTextFormat(Qt.TextFormat.PlainText)
        summary_layout.addWidget(self.project_scope)
        self.project_scope.setObjectName("attributeHint")
        self.blocked_reason = ""
        project_layout.addWidget(self.project_summary)
        self.project_folder_button = FolderButton("Projektordner öffnen", text=True)
        self.project_folder_button.open_requested.connect(self.folder_requested)
        project_layout.addWidget(self.project_folder_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.project_data_section.content_layout.addWidget(project_controls)
        sections.addWidget(self.project_data_section)
        self.images_input = FileAttributeSection(
            "Trainingsbilder", "Bildordner", "Ordner mit Trainingsbildern auswählen …"
        )
        self.images_input.browse_requested.connect(self.choose_image_folder)
        sections.addWidget(self.images_input)
        self.annotations_input = FileAttributeSection(
            "Beschriftungen", "YOLO-Dateien", "YOLO-Beschriftungen (.zip/.txt) auswählen …"
        )
        self.annotations_input.browse_requested.connect(self.choose_annotations)
        sections.addWidget(self.annotations_input)
        self.classes_input = ClassListSection()
        sections.addWidget(self.classes_input)
        self.parameters = TrainingParameters()
        self.parameters.changed.connect(self.refresh_project_data)
        sections.addWidget(self.parameters)
        self.input_sections = [
            self.model_input,
            self.images_input,
            self.annotations_input,
            self.classes_input,
            self.parameters,
            self.output_section,
        ]
        for section in self.input_sections:
            section.changed.connect(lambda *_: self.changed.emit())
            if isinstance(section, FileAttributeSection):
                section.folder_requested.connect(self.folder_requested)
        self.project_data_section.changed.connect(lambda *_: self.changed.emit())
        self.use_project_data.toggled.connect(self.set_data_source)
        sections.addStretch()
        scroll = QScrollArea()
        scroll.setObjectName("trainingAttributeScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(attributes)
        canvas_layout.addWidget(scroll, 1)
        actions = QWidget()
        actions_layout = QVBoxLayout(actions)
        actions_layout.setContentsMargins(8, 8, 8, 8)
        actions_layout.setSpacing(6)
        self.progress_status = QLabel()
        self.progress_status.setObjectName("trainingProgressStatus")
        self.progress_status.setWordWrap(True)
        self.progress_status.setTextFormat(Qt.TextFormat.PlainText)
        actions_layout.addWidget(self.progress_status)
        self.progress_bar = QProgressBar()
        self.progress_bar.setAccessibleName("Trainingsfortschritt")
        self.progress_bar.setObjectName("workspaceTrainingProgress")
        actions_layout.addWidget(self.progress_bar)
        self.result_label = QLabel()
        self.result_label.setObjectName("trainingResult")
        self.result_label.setWordWrap(True)
        self.result_label.setTextFormat(Qt.TextFormat.PlainText)
        self.result_label.setToolTip(
            "Gemessen an den Validierungsbildern. Erkennungsgüte (mAP50): wie gut Rechtecke und "
            "Klassen insgesamt passen · Präzision: Anteil richtiger Treffer · Trefferquote: Anteil "
            "gefundener Objekte"
        )
        self.result_label.hide()
        actions_layout.addWidget(self.result_label)
        buttons = QHBoxLayout()
        self.left_start_button = QPushButton("Training starten")
        self.left_start_button.setObjectName("trainingStartButton")
        self.left_start_button.setProperty("variant", "primary")
        self.left_start_button.setIcon(icon("run", color="#ffffff"))
        self.left_start_button.setIconSize(QSize(16, 16))
        self.left_start_button.setMinimumHeight(32)
        self.left_start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.left_start_button.setToolTip("Eingaben prüfen und das Training starten")
        self.left_start_button.clicked.connect(lambda: self.start_requested.emit())
        buttons.addWidget(self.left_start_button, 1)
        self.left_cancel_button = QPushButton("Abbrechen")
        self.left_cancel_button.setIcon(icon("stop", color="#e26767"))
        self.left_cancel_button.setMinimumHeight(32)
        self.left_cancel_button.setEnabled(False)
        self.left_cancel_button.clicked.connect(lambda: self.cancel_requested.emit())
        buttons.addWidget(self.left_cancel_button)
        actions_layout.addLayout(buttons)
        self.run_folder_button = FolderButton("Trainingsordner öffnen", text=True)
        self.run_folder_button.open_requested.connect(self.folder_requested)
        links = QHBoxLayout()
        links.setSpacing(8)
        links.addWidget(self.run_folder_button)
        self.matrix_button = QToolButton()
        self.matrix_button.setObjectName("folderOpenButton")
        self.matrix_button.setText("Verwechslungsmatrix")
        self.matrix_button.setToolTip("Zeigt, welche Klassen das Modell miteinander verwechselt")
        self.matrix_button.clicked.connect(self.show_confusion_matrix)
        self.matrix_button.hide()
        links.addWidget(self.matrix_button)
        self.test_button = QToolButton()
        self.test_button.setObjectName("folderOpenButton")
        self.test_button.setText("Testbilder prüfen")
        self.test_button.setToolTip(
            "Das zuletzt trainierte Modell auf alle Testbilder anwenden und mit der Beschriftung "
            "vergleichen"
        )
        self.test_button.clicked.connect(lambda: self.test_requested.emit())
        self.test_button.hide()
        links.addWidget(self.test_button)
        links.addStretch()
        actions_layout.addLayout(links)
        self.reset_progress()
        canvas_layout.addWidget(actions)
        self.splitter.addWidget(self.canvas)

        terminal_panel = QFrame()
        terminal_panel.setObjectName("trainingTerminalPanel")
        terminal_panel.setMinimumWidth(220)
        terminal_layout = QVBoxLayout(terminal_panel)
        terminal_layout.setContentsMargins(0, 0, 0, 0)
        terminal_layout.setSpacing(0)
        header = QWidget()
        header.setObjectName("viewportToolbar")
        header.setFixedHeight(TOOLBAR_HEIGHT)
        heading = QHBoxLayout(header)
        heading.setContentsMargins(8, 0, 5, 1)
        heading.setSpacing(2)
        heading.addWidget(QLabel("Terminal"))
        heading.addStretch()
        self.start_button = self.terminal_button("Training starten", "run", "#c7c7c7")
        self.start_button.clicked.connect(lambda: self.start_requested.emit())
        heading.addWidget(self.start_button)
        self.cancel_button = self.terminal_button("Training abbrechen", "stop", "#e26767")
        self.cancel_button.clicked.connect(lambda: self.cancel_requested.emit())
        self.cancel_button.setEnabled(False)
        heading.addWidget(self.cancel_button)
        terminal_layout.addWidget(header)

        self.terminal = QPlainTextEdit()
        self.terminal.setObjectName("trainingTerminal")
        self.terminal.setAccessibleName("Trainingsausgabe")
        self.terminal.setReadOnly(True)
        self.terminal.document().setMaximumBlockCount(3000)
        self.terminal.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.terminal.setPlaceholderText("Trainingsausgabe erscheint hier.")
        terminal_layout.addWidget(self.terminal, 1)
        self.splitter.addWidget(terminal_panel)
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([640, 320])
        self.splitter.splitterMoved.connect(lambda *_: self.changed.emit())
        layout.addWidget(self.splitter)
        self.set_project(None)

    def set_project(self, project):
        self.project = project
        self.project_folder_button.set_path(project.folder if project else None)
        self.project_data_section.setVisible(project is not None)
        self.use_project_data.setChecked(project is not None)
        self.refresh_project_data()
        self.set_data_source()
        self.show_result()

    def set_data_source(self, *_):
        automatic = bool(self.project and self.use_project_data.isChecked())
        self.project_summary.setVisible(automatic)
        self.refresh_project_data()
        for section in (self.images_input, self.annotations_input, self.classes_input):
            section.setVisible(not automatic)
        self.changed.emit()

    def split_plan(self, snapshot):
        values = self.parameters.values()
        return plan_split(
            snapshot["samples"] + snapshot.get("test", []),
            values["val_fraction"],
            values["seed"],
            snapshot["classes"],
        )

    def show_split_issues(self, plan):
        while self.split_issues_layout.count():
            widget = self.split_issues_layout.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        fixes = {
            "reset": ("Feste Rollen zurücksetzen", self.reset_roles_requested.emit),
            "show_val": ("Validierungsbilder zeigen", lambda: self.show_role_requested.emit("val")),
        }
        for issue in plan.errors + plan.warnings:
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(6)
            label = QLabel(("✕ " if issue.level == "error" else "! ") + issue.message)
            label.setObjectName("splitError" if issue.level == "error" else "splitWarning")
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(label, 1)
            if issue.fix in fixes:
                text, callback = fixes[issue.fix]
                button = QToolButton()
                button.setObjectName("folderOpenButton")
                button.setText(text)
                button.setToolTip(text)
                button.clicked.connect(lambda _checked=False, callback=callback: callback())
                layout.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
            self.split_issues_layout.addWidget(row)
        self.split_issues.setVisible(bool(plan.issues))

    def set_blocked(self, reason):
        self.blocked_reason = reason
        if not hasattr(self, "left_start_button"):
            return
        enabled = not self.running and not reason
        self.start_button.setEnabled(enabled)
        self.left_start_button.setEnabled(enabled)
        tip = (
            f"Training gesperrt: {reason}" if reason else "Eingaben prüfen und das Training starten"
        )
        self.left_start_button.setToolTip(tip)

    def refresh_project_data(self, *_):
        if not self.project:
            self.set_blocked("")
            return
        snapshot = project_training_snapshot(self.project)
        count = len(snapshot["samples"]) + len(snapshot.get("test", []))
        boxes = sum(
            len(sample["label"].splitlines())
            for sample in snapshot["samples"] + snapshot.get("test", [])
        )
        self.project_images_summary.setText(f"{count} beschriftete Bilder · {boxes} Rechtecke")
        plan = self.split_plan(snapshot)
        self.project_split_summary.setText(plan.summary())
        self.show_split_issues(plan)
        automatic = self.use_project_data.isChecked()
        self.set_blocked(plan.errors[0].message if automatic and plan.errors else "")
        names = snapshot["classes"]
        self.project_classes_summary.setText(
            f"{len(names)} Klassen: " + (", ".join(names) if names else "Noch keine angelegt")
        )
        message = (
            "Projektordner und verknüpfte Ordner · unabhängig von der Galerieauswahl. "
            f"{snapshot['unlabeled']} offene Bilder werden ausgelassen. "
            "Ausgeblendete Ebenen werden mittrainiert."
        )
        if snapshot["missing"]:
            message += (
                f" {len(snapshot['missing'])} beschriftete Bilder fehlen – Ordnerbezüge prüfen."
            )
        self.project_scope.setText(message)

    def show_result(self, run_dir=None):
        """Kennzahlen des letzten Laufs zeigen; ohne abgeschlossenen Lauf ausblenden."""
        run_dir = Path(run_dir) if run_dir else self.last_run_dir
        metrics = None
        if run_dir and (run_dir / "run.json").is_file():
            try:
                content = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
                if content.get("status") == "complete":
                    metrics = content.get("metrics")
            except (OSError, ValueError):
                metrics = None
        text = describe_metrics(metrics)
        self.result_label.setText(f"Ergebnis: {text}" if text else "")
        self.result_label.setVisible(bool(text))
        self.matrix_button.setVisible(bool(self.confusion_matrix(run_dir)))
        self.update_test_button()

    @staticmethod
    def confusion_matrix(run_dir):
        if not run_dir:
            return None
        for name in ("confusion_matrix_normalized.png", "confusion_matrix.png"):
            if (Path(run_dir) / name).is_file():
                return Path(run_dir) / name
        return None

    def update_test_button(self):
        has_tests = False
        if self.project:
            roles = self.project.data.get("splits", {})
            has_tests = any(role == "test" for role in roles.values())
        usable = bool(self.last_model and Path(self.last_model).is_file())
        self.test_button.setVisible(has_tests and usable)
        self.test_button.setEnabled(not self.running)

    def show_confusion_matrix(self):
        path = self.confusion_matrix(self.last_run_dir)
        if not path:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Verwechslungsmatrix")
        layout = QVBoxLayout(dialog)
        hint = QLabel(
            "Spalten: tatsächliche Klasse (Beschriftung) · Zeilen: Vorhersage des Modells. "
            "Die Diagonale zeigt richtige Erkennungen, alles daneben Verwechslungen. "
            "„background“ bedeutet: nicht gefunden bzw. Fehlalarm."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        image = QLabel()
        pixmap = QPixmap(str(path))
        image.setPixmap(
            pixmap.scaled(
                760,
                600,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(image, 1)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(dialog.reject)
        layout.addWidget(close)
        dialog.exec()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.apply_pending_layout)

    def apply_pending_layout(self):
        if self.pending_splitter_sizes:
            self.splitter.setSizes(self.pending_splitter_sizes)
            self.pending_splitter_sizes = None

    @staticmethod
    def terminal_button(text, symbol, color):
        button = QToolButton()
        button.setObjectName("viewportToolButton")
        button.setIcon(icon(symbol, color=color))
        button.setIconSize(QSize(16, 16))
        fit_to_glyph(button)
        button.setToolTip(text)
        button.setAccessibleName(text)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def choose_model(self):
        initial = self.model_path
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Startmodell auswählen",
            str(initial.parent) if initial else "",
            MODEL_FILTER,
        )
        if path:
            self.model_input.model_selected.emit(Path(path))

    def choose_image_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Trainingsbilder auswählen", str(self.image_folder) if self.image_folder else ""
        )
        if folder:
            self.image_folder = Path(folder)
            self.images_input.set_paths([self.image_folder])

    def choose_annotations(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "YOLO-Beschriftungen auswählen",
            str(self.annotation_paths[0].parent) if self.annotation_paths else "",
            ANNOTATION_FILTER,
        )
        if paths:
            self.annotation_paths = [Path(path) for path in paths]
            self.annotations_input.set_paths(self.annotation_paths)

    def training_request(self):
        model_name = validate_model_name(self.model_name.text())
        if (
            not self.model_path
            or self.model_path.suffix.lower() != ".pt"
            or not self.model_path.is_file()
            or not self.model_path.stat().st_size
        ):
            raise ValueError("Bitte eine vorhandene, nicht leere .pt-Datei auswählen.")
        if is_training_checkpoint(self.model_path):
            raise ValueError(
                "Bitte ein Ausgangsmodell statt eines eigenen Trainingsergebnisses wählen."
            )
        if self.project and self.use_project_data.isChecked():
            snapshot = project_training_snapshot(self.project)
            if snapshot["missing"]:
                raise ValueError(
                    "Beschriftete Projektbilder fehlen. Bitte die Ordnerbezüge prüfen."
                )
            if plan_errors := self.split_plan(snapshot).errors:
                raise ValueError(plan_errors[0].message)
            return {
                "source": "project",
                "project_data": snapshot,
                "model": str(self.model_path.resolve()),
                "model_name": model_name,
                "classes": snapshot["classes"],
                "parameters": self.parameters.values(),
            }
        if not self.image_folder or not self.image_folder.is_dir():
            raise ValueError("Bitte einen Ordner mit Trainingsbildern auswählen.")
        if not self.annotation_paths or any(not path.is_file() for path in self.annotation_paths):
            raise ValueError("Bitte vorhandene YOLO-Beschriftungen (.zip/.txt) auswählen.")
        return {
            "model": str(self.model_path.resolve()),
            "model_name": model_name,
            "images": str(self.image_folder.resolve()),
            "annotations": [str(path.resolve()) for path in self.annotation_paths],
            "classes": self.classes_input.selected_classes(),
            "parameters": self.parameters.values(),
        }

    def set_running(self, running):
        self.running = running
        if running:
            self.epoch_clock = None
        self.cancelling = False
        self.project_data_section.fields.setEnabled(not running)
        for section in self.input_sections:
            section.fields.setEnabled(not running)
        self.start_button.setEnabled(not running and not self.blocked_reason)
        self.left_start_button.setEnabled(not running and not self.blocked_reason)
        self.left_start_button.setText("Training läuft …" if running else "Training starten")
        self.cancel_button.setEnabled(running)
        self.left_cancel_button.setEnabled(running)
        self.left_cancel_button.setText("Abbrechen")
        self.update_test_button()

    def reset_progress(self):
        self.total_epochs = 0
        self.completed_epochs = 0
        self.progress_status.clear()
        self.progress_status.hide()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()

    def begin_progress(self, epochs):
        self.total_epochs = epochs
        self.completed_epochs = 0
        self.progress_status.setText("Trainingsdaten werden vorbereitet …")
        self.progress_status.show()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.show()

    def update_progress(self, event):
        if self.cancelling:
            return
        phase = event.get("phase")
        messages = {
            "checking": "Trainingsdaten werden geprüft …",
            "importing": "Datensatz wird erstellt …",
            "dataset": "Datensatz bereit · Modell wird vorbereitet …",
            "preparing": "Modell wird vorbereitet …",
        }
        if phase in messages:
            self.progress_status.setText(messages[phase])
        elif phase in {"started", "epoch"}:
            self.total_epochs = max(1, int(event.get("epochs", self.total_epochs)))
            self.completed_epochs = min(int(event.get("epoch", 0)), self.total_epochs)
            self.progress_bar.setRange(0, self.total_epochs)
            self.progress_bar.setValue(self.completed_epochs)
            self.progress_bar.setFormat("Epoche %v / %m · %p%")
            now = self.clock()
            if phase == "started" or self.epoch_clock is None:
                # Ab dem ersten Epochenbeginn messen; Vorbereitung zählt nicht mit.
                self.epoch_clock = (now, self.completed_epochs)
            status = "Training läuft"
            start, first = self.epoch_clock
            done = self.completed_epochs - first
            if done > 0 and self.completed_epochs < self.total_epochs:
                remaining = (now - start) / done * (self.total_epochs - self.completed_epochs)
                status += f" · noch etwa {duration(remaining)}"
            self.progress_status.setText(status)

    def set_cancelling(self):
        self.cancelling = True
        self.cancel_button.setEnabled(False)
        self.left_cancel_button.setEnabled(False)
        self.left_cancel_button.setText("Wird abgebrochen …")
        self.progress_status.setText("Training wird abgebrochen …")

    def finish_progress(self, state):
        self.progress_status.setText(
            {
                "complete": "Training abgeschlossen · Modell gespeichert",
                "cancelled": "Training abgebrochen",
                "failed": "Training fehlgeschlagen · Details im Terminal",
            }[state]
        )
        self.progress_status.show()
        self.progress_bar.setRange(0, max(1, self.total_epochs))
        self.progress_bar.setValue(
            self.progress_bar.maximum() if state == "complete" else self.completed_epochs
        )
        self.progress_bar.setFormat(
            "Abgeschlossen · 100 %" if state == "complete" else "Epoche %v / %m"
        )

    def append_log(self, text):
        self.terminal.appendPlainText(text)
        scrollbar = self.terminal.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
