"""Gemeinsame Kategorien für Modell-, Datei- und Klassenauswahl."""

from pathlib import Path

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSizePolicy,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from display.file_formats import CLASS_FILTER
from display.folder_button import FolderButton
from display.icons import icon
from display.theme import ChoiceBox
from display.training_help import TRAINING_HELP
from ki_local.paths import read_classes


class AttributeSection(QFrame):
    changed = Signal()

    def __init__(self, title):
        super().__init__()
        self.title = title
        self.info_dialog = None
        self.setObjectName("fileAttributeSection")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget()
        header.setObjectName("attributeSectionBar")
        header.setFixedHeight(24)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 3, 0)
        header_layout.setSpacing(0)
        self.toggle = QToolButton()
        self.toggle.setObjectName("attributeSectionHeader")
        self.toggle.setText(title)
        self.toggle.setAccessibleName(f"Kategorie {title}")
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(True)
        self.toggle.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        header_layout.addWidget(self.toggle, 1)
        self.info_button = QToolButton()
        self.info_button.setObjectName("attributeInfoButton")
        self.info_button.setIcon(icon("help", color="#dddddd"))
        self.info_button.setIconSize(QSize(14, 14))
        self.info_button.setFixedSize(20, 20)
        self.info_button.setToolTip(f"Info · {title}")
        self.info_button.setAccessibleName(f"Info zur Kategorie {title}")
        self.info_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.info_button.clicked.connect(self.open_info)
        header_layout.addWidget(self.info_button)
        layout.addWidget(header)

        self.fields = QWidget()
        self.content_layout = QVBoxLayout(self.fields)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(0)
        layout.addWidget(self.fields)
        self.toggle.toggled.connect(self.set_expanded)
        self.toggle.toggled.connect(lambda *_: self.changed.emit())

    def set_expanded(self, expanded):
        self.fields.setVisible(expanded)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    def open_info(self):
        if self.info_dialog is None:
            self.info_dialog = QDialog(self)
            self.info_dialog.setWindowTitle(f"Info · {self.title}")
            self.info_dialog.resize(560, 520)
            layout = QVBoxLayout(self.info_dialog)
            body = QTextBrowser()
            body.setObjectName("attributeHelp")
            body.setHtml(TRAINING_HELP[self.title])
            layout.addWidget(body, 1)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            buttons.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
            buttons.rejected.connect(self.info_dialog.close)
            layout.addWidget(buttons)
        self.info_dialog.show()
        self.info_dialog.raise_()
        self.info_dialog.activateWindow()


class FileAttributeSection(AttributeSection):
    browse_requested = Signal()
    folder_requested = Signal(object)

    def __init__(self, title, field_title, placeholder):
        super().__init__(title)
        self.file_row = QWidget()
        row = QHBoxLayout(self.file_row)
        row.setContentsMargins(10, 9, 6, 9)
        row.setSpacing(6)
        label = QLabel(field_title)
        label.setObjectName("attributeFieldLabel")
        label.setFixedWidth(100)
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(label)
        self.path_field = QLineEdit()
        self.path_field.setObjectName("attributePathField")
        self.path_field.setReadOnly(True)
        self.path_field.setPlaceholderText(placeholder)
        self.path_field.setAccessibleName(field_title)
        self.path_field.setMinimumWidth(40)
        label.setBuddy(self.path_field)
        row.addWidget(self.path_field, 1)
        self.browse_button = QToolButton()
        self.browse_button.setObjectName("viewportToolButton")
        self.browse_button.setIcon(icon("folder", color="#c7c7c7"))
        self.browse_button.setIconSize(QSize(16, 16))
        self.browse_button.setFixedSize(20, 20)
        self.browse_button.setToolTip(placeholder)
        self.browse_button.setAccessibleName(placeholder)
        self.browse_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_button.clicked.connect(lambda: self.browse_requested.emit())
        row.addWidget(self.browse_button)
        self.open_folder_button = FolderButton(f"Ordner öffnen · {title}")
        self.open_folder_button.open_requested.connect(self.folder_requested)
        row.addWidget(self.open_folder_button)
        self.content_layout.addWidget(self.file_row)

    def set_paths(self, paths):
        self.open_folder_button.set_path(paths[0] if paths else None)
        self.path_field.setText("; ".join(str(path) for path in paths))
        missing = any(not Path(path).exists() for path in paths)
        self.path_field.setProperty("missing", missing)
        self.path_field.style().unpolish(self.path_field)
        self.path_field.style().polish(self.path_field)
        self.path_field.setToolTip(
            ("Datei oder Ordner fehlt.\n" if missing else "")
            + "\n".join(str(path) for path in paths)
        )
        self.path_field.setCursorPosition(len(self.path_field.text()))
        self.changed.emit()


class ModelAttributeSection(FileAttributeSection):
    model_selected = Signal(object)
    add_requested = Signal()

    def __init__(self, title="Startmodell", *, allow_unlisted=True):
        self.allow_unlisted = allow_unlisted
        field_title = "Ausgangsmodell" if title == "Startmodell" else "Modell"
        super().__init__(title, field_title, f"{title} (.pt) auswählen …")
        self.current_path = None
        self.available_models = []
        self.choice = ChoiceBox()
        self.choice.setObjectName("startModelChoice")
        self.choice.setAccessibleName(f"Vorhandenes {title} auswählen")
        self.choice.setMinimumContentsLength(12)
        self.choice.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.file_row.layout().replaceWidget(self.path_field, self.choice)
        self.path_field.hide()
        self.file_row.findChild(QLabel).setBuddy(self.choice)
        self.choice.currentIndexChanged.connect(self.selection_changed)
        self.set_models([])

    def set_paths(self, paths):
        self.current_path = Path(paths[0]).resolve() if paths else None
        super().set_paths(paths)
        self.set_models(self.available_models)

    def set_models(self, entries):
        entries = [(Path(path).resolve(), title) for path, title in entries]
        self.available_models = entries
        if self.current_path and self.current_path not in {path for path, _ in entries}:
            if self.allow_unlisted:
                entries = [*entries, (self.current_path, self.current_path.name)]
            else:
                self.current_path = None
        with QSignalBlocker(self.choice):
            self.choice.clear()
            self.choice.addItem("Modell auswählen …", None)
            for path, title in entries:
                present = path.is_file()
                self.choice.addItem(str(title) + (" · fehlt" if not present else ""), path)
                index = self.choice.count() - 1
                self.choice.setItemData(index, str(path), Qt.ItemDataRole.ToolTipRole)
                self.choice.model().item(index).setEnabled(present)
                if path == self.current_path:
                    self.choice.setCurrentIndex(index)
            self.choice.insertSeparator(self.choice.count())
            self.choice.addItem("Modelle hinzufügen …", "add")
        self.choice.setToolTip(
            str(self.current_path) if self.current_path else "Modell auswählen oder hinzufügen."
        )

    def selection_changed(self):
        value = self.choice.currentData()
        if value == "add":
            self.set_models(self.available_models)
            self.add_requested.emit()
        else:
            self.model_selected.emit(value)


class ClassListSection(FileAttributeSection):
    def __init__(self):
        super().__init__("Klassenliste", "Klassendatei", "Klassenliste (.txt) auswählen …")
        self.class_file = None
        self.file_classes = []
        custom = QWidget()
        controls = QVBoxLayout(custom)
        controls.setContentsMargins(116, 0, 6, 10)
        controls.setSpacing(4)
        self.custom_checkbox = QCheckBox("Custom")
        self.custom_checkbox.setToolTip("Klassennamen selbst eingeben statt aus einer Datei lesen.")
        controls.addWidget(self.custom_checkbox)
        self.custom_fields = QWidget()
        fields = QVBoxLayout(self.custom_fields)
        fields.setContentsMargins(0, 0, 0, 0)
        fields.setSpacing(4)
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("customClasses")
        self.editor.setAccessibleName("Eigene Klassennamen, ein Name pro Zeile")
        self.editor.setPlaceholderText("vase\nflasche\nschale")
        self.editor.setFixedHeight(70)
        fields.addWidget(self.editor)
        hint = QLabel("Ein Name pro Zeile · Reihenfolge = Klassen-ID ab 0")
        hint.setObjectName("attributeHint")
        hint.setWordWrap(True)
        fields.addWidget(hint)
        self.custom_fields.hide()
        controls.addWidget(self.custom_fields)
        self.error = QLabel()
        self.error.setObjectName("attributeError")
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.hide()
        controls.addWidget(self.error)
        self.content_layout.addWidget(custom)
        self.custom_checkbox.toggled.connect(self.toggle_custom)
        self.custom_checkbox.toggled.connect(lambda *_: self.changed.emit())
        self.editor.textChanged.connect(self.validate_custom)
        self.editor.textChanged.connect(lambda *_: self.changed.emit())
        self.browse_requested.connect(self.choose_file)

    def toggle_custom(self, enabled):
        self.file_row.setEnabled(not enabled)
        self.custom_fields.setVisible(enabled)
        if enabled and not self.editor.toPlainText().strip() and self.file_classes:
            self.editor.setPlainText("\n".join(self.file_classes))
        self.error.hide()
        if enabled:
            self.validate_custom()
            self.editor.setFocus()
        elif self.class_file:
            self.validate_file()

    def validate_custom(self):
        if not self.custom_checkbox.isChecked():
            return
        names = [line.strip() for line in self.editor.toPlainText().splitlines() if line.strip()]
        message = "Klassennamen müssen eindeutig sein." if len(set(names)) != len(names) else ""
        self.error.setText(message)
        self.error.setVisible(bool(message))

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Klassenliste auswählen",
            str(self.class_file.parent) if self.class_file else "",
            CLASS_FILTER,
        )
        if path:
            self.class_file = Path(path)
            self.set_paths([self.class_file])
            self.validate_file()

    def validate_file(self):
        self.file_classes = []
        try:
            self.file_classes = read_classes(self.class_file)
        except (OSError, ValueError, UnicodeError) as exc:
            self.error.setText(str(exc))
            self.error.show()
        else:
            self.error.hide()

    def selected_classes(self):
        if not self.custom_checkbox.isChecked():
            if not self.class_file:
                raise ValueError("Bitte eine Klassendatei auswählen oder Custom aktivieren.")
            return read_classes(self.class_file)
        names = [line.strip() for line in self.editor.toPlainText().splitlines() if line.strip()]
        if not names or len(set(names)) != len(names):
            raise ValueError("Eindeutige Klassennamen eingeben, einen pro Zeile.")
        return names
