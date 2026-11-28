"""Lesbarer Offline-Zugang zu Originaltexten und Quellcodehinweisen."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QSplitter,
    QVBoxLayout,
)

from ki_local.licensing import bundled_documents, environment_summary, installed_documents


class LicensesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Lizenzen und Quellcode")
        self.resize(1000, 680)
        layout = QVBoxLayout(self)
        notice = QLabel(
            "KI-Werkstatt: AGPL-3.0 · Qt/PySide6/Shiboken: LGPL-3.0\n"
            "Copyright The Qt Company Ltd. und weitere Beitragsurheber.\n"
            "Ohne Gewährleistung, soweit gesetzlich zulässig. Originaltexte und Quellen:"
        )
        notice.setWordWrap(True)
        layout.addWidget(notice)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Lizenz oder Bibliothek suchen …")
        self.search.setAccessibleName("Lizenzen durchsuchen")
        layout.addWidget(self.search)
        splitter = QSplitter()
        self.entries = QListWidget()
        self.entries.setAccessibleName("Lizenzdokumente")
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        self.body.setAccessibleName("Vollständiger Lizenztext")
        splitter.addWidget(self.entries)
        splitter.addWidget(self.body)
        splitter.setSizes([300, 700])
        layout.addWidget(splitter, 1)
        _, installed = installed_documents()
        documents = [*bundled_documents(), *installed]
        self.texts = {"Übersicht · installierte Versionen": environment_summary()}
        self.texts.update((self.document_title(doc), doc.text()) for doc in documents)
        self.entries.addItems(list(self.texts))
        for index in range(self.entries.count()):
            item = self.entries.item(index)
            item.setToolTip(item.text())
        self.entries.currentTextChanged.connect(self.show_document)
        self.search.textChanged.connect(self.filter_documents)
        self.entries.setCurrentRow(0)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        buttons.rejected.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(buttons)
        layout.addLayout(row)

    @staticmethod
    def document_title(document):
        if document.origin == "Projekt":
            return f"Projekt · {document.title}"
        if document.origin == "Mitgelieferter Nachweis":
            return document.title.removeprefix("licenses/") + " · beiliegend"
        return document.title + " · installiert"

    def show_document(self, title):
        self.body.setPlainText(self.texts.get(title, ""))

    def filter_documents(self, query):
        first = None
        for index in range(self.entries.count()):
            item = self.entries.item(index)
            matches = query.casefold() in item.text().casefold()
            item.setHidden(not matches)
            if matches and first is None:
                first = index
        if first is not None:
            self.entries.setCurrentRow(first)
        else:
            self.body.setPlainText("Keine passenden Lizenzdokumente gefunden.")
