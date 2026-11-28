"""Kleines Info-Symbol, das direkt daneben ein erklärendes Kästchen aufklappt."""

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtWidgets import QFrame, QLabel, QToolButton, QVBoxLayout

from display.icons import fit_to_glyph, icon


class InfoPopup(QFrame):
    def __init__(self, html, parent=None):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("infoPopup")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        self.text = QLabel(html)
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setWordWrap(True)
        self.text.setFixedWidth(320)
        layout.addWidget(self.text)


class InfoButton(QToolButton):
    """„?“-Symbol; Klick öffnet das Kästchen unterhalb, ein Klick daneben schließt es."""

    def __init__(self, title, html, parent=None):
        super().__init__(parent)
        self.setObjectName("attributeInfoButton")
        self.setIcon(icon("help", color="#dddddd"))
        self.setIconSize(QSize(14, 14))
        fit_to_glyph(self)
        self.setToolTip(f"Info · {title}")
        self.setAccessibleName(f"Info · {title}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.html = html
        self.popup = None
        self.clicked.connect(self.show_info)

    def show_info(self):
        if self.popup is None:
            self.popup = InfoPopup(self.html, self)
        self.popup.adjustSize()
        anchor = self.mapToGlobal(QPoint(self.width(), self.height() + 2))
        screen = self.screen().availableGeometry()
        x = max(
            screen.left(), min(anchor.x() - self.popup.width(), screen.right() - self.popup.width())
        )
        self.popup.move(x, anchor.y())
        self.popup.show()
