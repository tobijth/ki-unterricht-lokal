"""Einheitliche Farben, Maße und Zustände der Desktop-Oberfläche."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionComboBox,
    QStylePainter,
)

ASSETS = Path(__file__).with_name("assets")
# Die Werte gelten in logischen Pixeln; Qt übernimmt die Displayskalierung.
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}
COLORS = {
    "background": "#32383b",
    "surface": "#3b4246",
    "panel": "#2d3438",
    "surface_raised": "#434b50",
    "toolbar": "#41494e",
    "section": "#4a555b",
    "selection": "#4d5e66",
    "preview_background": "#292f33",
    "preview_border": "#808080",
    "input": "#262c30",
    "text": "#eeeeee",
    "muted": "#cccccc",
    "border": "#999999",
    "primary": "#126e79",
    "primary_hover": "#0f606a",
    "primary_border": "#77bbc3",
    "focus": "#b8e1e5",
    "disabled": "#c9c9c9",
    "disabled_background": "#32383b",
    "missing": "#f1cd91",
    "working": "#b8dcfa",
    "error": "#ffb9ae",
    "success": "#b5dfc4",
}
TYPE = {"body": 13, "small": 12, "section": 15, "workspace": 23, "title": 28}


# Kopf- und Werkzeugleisten: 24 px Inhalt + 1 px Trennlinie; Elemente sind 20 px hoch.
TOOLBAR_HEIGHT = 25


def plain_label(text="", name=""):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setObjectName(name)
    return label


def primary(button, active=True):
    """Eine gemeinsame Variante, auch für Kacheln mit eigenem Objektnamen."""
    button.setProperty("variant", "primary" if active else "secondary")
    if button.objectName() in ("", "primary"):
        button.setObjectName("primary" if active else "")
    button.style().unpolish(button)
    button.style().polish(button)


def scroll_content(widget):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(widget)
    return scroll


def elide_text(text, metrics, width):
    """Bei Pfaden zuerst Ordner kürzen; der vollständige Dateiname hat Vorrang."""
    width = max(1, width)
    separator = "\\" if "\\" in text and "/" not in text else "/"
    prefix, found, filename = text.rpartition(separator)
    suffix = found + filename
    if found and metrics.horizontalAdvance(suffix) < width:
        available = width - metrics.horizontalAdvance(suffix)
        return metrics.elidedText(prefix, Qt.TextElideMode.ElideMiddle, available) + suffix
    return metrics.elidedText(text, Qt.TextElideMode.ElideMiddle, width)


class ElidedLabel(QLabel):
    """Vollständiger Text für Zugriff/Tooltip, mittig gekürzte Darstellung."""

    def __init__(self, text="", name="subtitle", parent=None):
        super().__init__(parent)
        self._full_text = ""
        self.setObjectName(name)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setText(text)

    def text(self):
        return self._full_text

    def clear(self):
        self.setText("")

    def setText(self, text):
        self._full_text = str(text)
        self.setToolTip(self._full_text)
        self.setAccessibleName(self._full_text)
        self._elide()

    def _elide(self):
        metrics = self.fontMetrics()
        lines = self._full_text.split("\n")
        super().setText(
            "\n".join(elide_text(line, metrics, self.contentsRect().width()) for line in lines)
        )
        self.setFixedHeight(max(1, len(lines)) * metrics.lineSpacing() + SPACE["xs"])

    def resizeEvent(self, event):
        self._elide()
        super().resizeEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction(
            "Pfad / Text kopieren", lambda: QApplication.clipboard().setText(self._full_text)
        )
        menu.exec(event.globalPos())

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            QApplication.clipboard().setText(self._full_text)
            event.accept()
        else:
            super().keyPressEvent(event)

    def minimumSizeHint(self):
        return QSize(0, self.height())


class ChoiceBox(QComboBox):
    """Mittig gekürzte Anzeige ohne Änderung der Einträge oder ihrer Dateipfade."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumContentsLength(10)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.currentIndexChanged.connect(self.update_tooltip)

    def update_tooltip(self, *_):
        self.setToolTip(
            str(
                self.currentData(Qt.ItemDataRole.ToolTipRole)
                or self.currentData()
                or self.currentText()
            )
        )

    def findData(
        self,
        data,
        role=Qt.ItemDataRole.UserRole,
        flags=Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchCaseSensitive,
    ):
        # Qt vergleicht eingepackte Python-Pfade sonst teils nach Objektidentität.
        if isinstance(data, Path):
            return next((i for i in range(self.count()) if self.itemData(i, role) == data), -1)
        return super().findData(data, role, flags)

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        rect = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox, option, QStyle.SubControl.SC_ComboBoxEditField, self
        )
        option.currentText = self.fontMetrics().elidedText(
            option.currentText, Qt.TextElideMode.ElideMiddle, max(1, rect.width() - 8)
        )
        painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, option)
        painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel, option)


def _stylesheet():
    values = {
        **COLORS,
        **{f"font_{key}": value for key, value in TYPE.items()},
        **{
            f"asset_{name.replace('-', '_')}": (ASSETS / f"{name}.svg").as_posix()
            for name in ("close", "check", "chevron", "check-partial", "branch-right")
        },
    }
    stylesheet = (ASSETS / "theme.qss").read_text(encoding="utf-8")
    for token, value in values.items():
        stylesheet = stylesheet.replace(f"@{token}@", str(value))
    return stylesheet


STYLE = _stylesheet()


def apply_theme(app):
    from PySide6.QtGui import QColor

    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, COLORS["background"]),
        (QPalette.ColorRole.WindowText, COLORS["text"]),
        (QPalette.ColorRole.Base, COLORS["input"]),
        (QPalette.ColorRole.AlternateBase, COLORS["surface"]),
        (QPalette.ColorRole.Text, COLORS["text"]),
        (QPalette.ColorRole.Button, COLORS["surface"]),
        (QPalette.ColorRole.ButtonText, COLORS["text"]),
        (QPalette.ColorRole.Highlight, COLORS["selection"]),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
        (QPalette.ColorRole.PlaceholderText, COLORS["muted"]),
        (QPalette.ColorRole.ToolTipBase, "#293548"),
        (QPalette.ColorRole.ToolTipText, "#edf3fa"),
    ):
        palette.setColor(role, QColor(color))
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(COLORS["disabled"])
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(COLORS["disabled"])
    )
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
