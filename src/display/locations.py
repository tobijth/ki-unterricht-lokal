"""Systemgerechte Vorgaben für benutzereigene Projekte."""

from pathlib import Path

from PySide6.QtCore import QStandardPaths


def default_projects_dir():
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return (Path(documents) if documents else Path.home()) / "KI-Werkstatt-Projekte"
