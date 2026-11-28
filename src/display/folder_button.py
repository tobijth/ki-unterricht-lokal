"""Einheitlicher Zugriff auf den Ordner einer ausgewählten Datei."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QToolButton

from display.icons import fit_to_glyph, icon


class FolderButton(QToolButton):
    open_requested = Signal(object)

    def __init__(self, title="Ordner öffnen", *, text=False):
        super().__init__()
        self.title = title
        self.folder = None
        self.setObjectName("folderOpenButton")
        self.setIcon(icon("folder-open", color="#c7c7c7"))
        self.setIconSize(QSize(16, 16))
        self.setAccessibleName(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if text:
            self.setText(title)
            self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.setFixedHeight(20)
        else:
            fit_to_glyph(self)
        self.with_text = text
        self.clicked.connect(self.open_folder)
        self.set_path(None)

    def sizeHint(self):
        # Qt reserviert neben Symbol+Text zusätzlichen Leerraum; hier nur Inhalt + Innenrand.
        if not getattr(self, "with_text", False):
            return super().sizeHint()
        self.ensurePolished()
        text = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(self.iconSize().width() + 4 + text + 6, 20)

    def minimumSizeHint(self):
        return self.sizeHint()

    def set_path(self, path):
        path = Path(path) if path else None
        self.folder = (path if path.is_dir() else path.parent) if path else None
        available = bool(self.folder and self.folder.is_dir())
        self.setEnabled(available)
        self.setToolTip(self.title + (f"\n{self.folder}" if self.folder else " · keine Auswahl"))

    def open_folder(self):
        if self.folder and self.folder.is_dir():
            self.open_requested.emit(self.folder)
