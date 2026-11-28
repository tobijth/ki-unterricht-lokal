"""Explizite Bereinigung nicht erreichbarer Ordnerverknüpfungen."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)


class MissingMediaRootsDialog(QDialog):
    def __init__(self, owner, roots, remove):
        super().__init__(owner)
        self.setObjectName("missingMediaRootsDialog")
        self.setWindowTitle("Verknüpfte Ordner nicht gefunden")
        self.resize(680, 340)
        self.remove = remove
        layout = QVBoxLayout(self)
        message = QLabel(
            "Diese verknüpften Ordner sind nicht erreichbar. Du kannst ihre Bezüge "
            "behalten, etwa bei einem getrennten Laufwerk, oder aus dem Projekt entfernen."
        )
        message.setWordWrap(True)
        layout.addWidget(message)
        self.roots = QListWidget()
        self.roots.setAccessibleName("Nicht gefundene Ordnerverknüpfungen")
        self.roots.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        for root in roots:
            item = QListWidgetItem(root["path"])
            item.setData(Qt.ItemDataRole.UserRole, root["id"])
            item.setToolTip(root["path"])
            item.setCheckState(Qt.CheckState.Checked)
            item.setSizeHint(QSize(0, 34))
            self.roots.addItem(item)
        layout.addWidget(self.roots, 1)
        hint = QLabel(
            "Entfernt werden nur die Verknüpfung und zugehörige Galeriebezüge. "
            "Dateien bleiben erhalten."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        buttons = QDialogButtonBox()
        keep = buttons.addButton("Bezüge behalten", QDialogButtonBox.ButtonRole.RejectRole)
        keep.clicked.connect(self.reject)
        self.remove_button = buttons.addButton(
            "Ausgewählte Bezüge entfernen", QDialogButtonBox.ButtonRole.ActionRole
        )
        self.remove_button.clicked.connect(self.remove_selected)
        self.roots.itemChanged.connect(
            lambda *_: self.remove_button.setEnabled(bool(self.selected_ids()))
        )
        layout.addWidget(buttons)

    def selected_ids(self):
        return [
            self.roots.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.roots.count())
            if self.roots.item(index).checkState() == Qt.CheckState.Checked
        ]

    def remove_selected(self):
        if self.remove(self.selected_ids()):
            self.accept()
        else:
            self.error.setText(
                "Die Änderung konnte nicht gespeichert werden. Die Bezüge wurden erhalten."
            )
            self.error.show()
