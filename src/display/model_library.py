"""Modellverwaltung für den gemeinsamen Workspace, auch ohne Projekt."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)


class ModelLibraryDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.setObjectName("modelLibrary")
        self.owner = owner
        self.setWindowTitle("Modelle verwalten")
        self.resize(700, 460)
        layout = QVBoxLayout(self)
        caption = QLabel(
            "Ausgangsmodelle für das Training auswählen. "
            "Eigene Trainingsergebnisse stehen in der Erkennung und im Vergleich bereit. "
            "Aus Sicherheitsgründen werden nur Dateien im Ultralytics-YOLO-Format geladen; "
            ".pt-Dateien nur aus vertrauenswürdiger Quelle verwenden."
        )
        caption.setWordWrap(True)
        layout.addWidget(caption)
        tools = QHBoxLayout()
        self.import_button = QPushButton("Modelldatei hinzufügen …")
        self.import_button.clicked.connect(lambda: owner.choose_model(role="training"))
        tools.addWidget(self.import_button)
        self.download_button = QPushButton("Modelle hinzufügen …")
        self.download_button.clicked.connect(owner.open_setup_wizard)
        tools.addWidget(self.download_button)
        tools.addStretch()
        layout.addLayout(tools)
        self.models = QListWidget()
        self.models.setAccessibleName("Verfügbare Modelle")
        self.models.currentRowChanged.connect(self.selection_changed)
        layout.addWidget(self.models, 1)
        self.path = QLabel()
        self.path.setTextFormat(Qt.TextFormat.PlainText)
        self.path.setWordWrap(True)
        self.path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.path)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.message)
        actions = QHBoxLayout()
        self.use_button = QPushButton("Als Startmodell verwenden")
        self.use_button.setObjectName("primary")
        self.use_button.clicked.connect(self.use_selected)
        actions.addWidget(self.use_button)
        self.folder_button = QPushButton("Im Ordner anzeigen")
        self.folder_button.clicked.connect(lambda: owner.reveal(self.selected_path()))
        actions.addWidget(self.folder_button)
        actions.addStretch()
        layout.addLayout(actions)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def selected_path(self):
        item = self.models.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def refresh(self):
        previous = self.selected_path() or self.owner.workspace.training_view.model_path
        self.models.blockSignals(True)
        self.models.clear()
        for path, title in self.owner.workspace_models():
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(str(path))
            self.models.addItem(item)
            if path == previous:
                self.models.setCurrentItem(item)
        if self.models.currentRow() < 0 and self.models.count():
            self.models.setCurrentRow(0)
        self.models.blockSignals(False)
        busy = bool(self.owner.job or self.owner.training)
        self.import_button.setEnabled(not busy)
        self.download_button.setEnabled(not busy)
        if self.owner.job:
            self.message.setText(self.owner.operation_description)
        elif self.owner.training:
            self.message.setText(
                "Training läuft. Die Modellauswahl ist nach dem Lauf wieder verfügbar."
            )
        elif "model" in self.owner.ui_errors:
            self.message.setText(self.owner.ui_errors["model"])
        else:
            self.message.setText(
                "" if self.models.count() else "Noch keine lokalen Modelle vorhanden."
            )
        self.selection_changed()

    def selection_changed(self):
        path = self.selected_path()
        self.path.setText(str(path) if path else "Keine Modelldatei ausgewählt")
        available = bool(path and path.is_file())
        base_model = bool(path and not self.owner.is_training_result(path))
        self.use_button.setEnabled(
            available and base_model and not (self.owner.job or self.owner.training)
        )
        self.folder_button.setEnabled(available)

    def use_selected(self):
        path = self.selected_path()
        if path and self.owner.select_workspace_model(path):
            self.accept()
