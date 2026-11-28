"""Tastenkürzel so anzeigen, wie sie auf dem jeweiligen System gedrückt werden."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

MAC = sys.platform == "darwin"
# MacBook-Tastaturen haben keine Entf-Taste; dort löscht die Rückschritttaste.
DELETE_KEYS = (Qt.Key.Key_Delete, Qt.Key.Key_Backspace)
DELETE_LABEL = "⌫" if MAC else "Entf"


def key_text(sequence: str) -> str:
    """'Ctrl+1' als ⌘1 (macOS) bzw. Strg+1 (Windows/Linux) beschriften."""
    if MAC:
        return QKeySequence(sequence).toString(QKeySequence.SequenceFormat.NativeText)
    return sequence.replace("Ctrl", "Strg").replace("Shift", "Umschalt")
