"""Hilfe-, Info- und Lizenzdialoge des Hauptfensters."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QVBoxLayout

from display.shortcuts import DELETE_LABEL, key_text
from display.theme import plain_label, scroll_content
from ki_local.licensing import SOURCE_URL
from ki_local.paths import ROOT

SHORTCUTS = (
    ("Ctrl+1", "Bilder"),
    ("Ctrl+2", "Training"),
    ("Ctrl+3", "Einzelansicht"),
    ("Ctrl+4", "Objektvergleich"),
    None,
    ("Ctrl+I", "Bild öffnen"),
    ("Ctrl+0", "Bild einpassen"),
    ("Ctrl++", "Vergrößern"),
    ("Ctrl+-", "Verkleinern"),
    ("Ctrl+Z", "Rückgängig"),
    ("Ctrl+Shift+Z", "Wiederholen"),
    None,
    ("A", "Vorheriges Bild (Bilder)"),
    ("D", "Nächstes Bild (Bilder)"),
    ("N", "Nächstes offenes Bild (Bilder)"),
    ("1", "Klasse 1 bis 9 wählen (Ziffern 1–9)"),
    ("Ctrl+Shift+V", "Rechtecke vom vorherigen Bild übernehmen (Bilder)"),
    None,
    ("Ctrl+N", "Neues Projekt"),
    ("Ctrl+O", "Projekt öffnen"),
    ("Ctrl+S", "Projekt speichern"),
    ("Ctrl+Shift+S", "Terminalprotokoll speichern"),
    ("Ctrl+Q", "Beenden"),
    ("F1", "Bereichshilfe"),
)


class HelpMixin:
    def show_guide(self, title, text):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(650, 440)
        layout = QVBoxLayout(dialog)
        layout.addWidget(plain_label(title, "section"))
        body = plain_label(text)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(scroll_content(body), 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Schließen")
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()
        dialog.deleteLater()

    def show_first_steps(self):
        self.show_guide(
            "Erste Schritte",
            "Lege zuerst ein Projekt an oder öffne ein vorhandenes. Der Modell-Assistent "
            "übernimmt vorhandene Modelle in den Projektordner oder lädt fehlende Dateien.\n\n"
            "Die Sidebar bietet Bilder, Training, Einzelansicht und Objektvergleich. "
            "Ziehe Bilder oder Bildordner in Projektmedien. Bilder im Projektordner "
            "werden automatisch erkannt.\n\n"
            "Einzelne Testbilder öffnest du über das Bildsymbol oder Datei → Bild öffnen. "
            "Der Pfeil startet die Erkennung mit dem gewählten Modell. Im Vergleich wählst du "
            "mit einem Klick den gewünschten Bildbereich.\n\n"
            "Das Training übernimmt die beschrifteten Projektbilder. Die Info-i erklären jede "
            "Kategorie. Mit Play startet der Lauf; das rote Quadrat bricht ihn ab. Fortschritt "
            "und Ergebnispfad erscheinen im Terminal.\n\n"
            "Änderungen werden automatisch gespeichert. Ergebnisse und Modelle liegen im "
            "Projektordner.",
        )

    def show_workspace_help(self):
        index = self.workspace.view_stack.currentIndex()
        if index == self.workspace.IMAGES:
            self.show_guide(
                "Hilfe · Bilder",
                "Projektmedien zeigt Ordner und Bilder mit Checkboxen. Ein Haken fügt Bilder "
                "zur Galerie hinzu; ohne Haken werden sie daraus entfernt. Die Checkbox "
                "eines Ordners steuert seine enthaltenen Bilder gemeinsam.\n\n"
                "Das Ordner-mit-Plus-Symbol verknüpft einen weiteren Ordnerbereich. "
                "Auch hereingezogene Ordner werden verknüpft; die Dateien bleiben am "
                "ursprünglichen Ort. Einzelne hereingezogene Bilder werden nach images/ kopiert. "
                "Fehlt ein verknüpfter Ordner, kannst du seine Bezüge im Dialog behalten "
                "oder aus dem Projekt entfernen. Dateien werden dabei nicht gelöscht.\n\n"
                "Ein Klick auf ein Thumbnail öffnet das Bild rechts. Oben eine Klasse suchen "
                "oder mit + anlegen; anschließend direkt auf dem Bild ein Rechteck aufziehen. "
                "Neue Rechtecke übernehmen automatisch die gewählte Klasse.\n\n"
                "Die Ebenenliste unter dem Bild zeigt jedes Rechteck. Das Auge blendet es "
                f"nur aus; Papierkorb bzw. {DELETE_LABEL} löschen die gewählte Ebene. Die Ecken "
                "eines gewählten Rechtecks ändern seine Größe, die Kante verschiebt es. "
                f"{key_text('Ctrl+Z')} macht Änderungen rückgängig.\n\n"
                f"Grün bedeutet: Beschriftung vorhanden. Rot bedeutet: offen. {DELETE_LABEL} "
                "in der Galerie entfernt nur deren Verweis.\n\n"
                "Der Trainingsbereich übernimmt die Projektbilder und ihre "
                "Beschriftungen automatisch.",
            )
        elif index == self.workspace.TRAINING:
            focus = QApplication.focusWidget()
            view = self.workspace.training_view
            for section in [view.project_data_section, *view.input_sections]:
                if focus is section or (focus and section.isAncestorOf(focus)):
                    section.open_info()
                    return
            self.show_guide(
                "Hilfe · Training",
                "Standardmäßig stammen Bilder, Beschriftungen und Klassen aus dem geöffneten "
                "Projekt. Offene Bilder werden ausgelassen. Entferne das Häkchen bei "
                "Projektmedien verwenden, um externe YOLO-Dateien auszuwählen.\n\n"
                "Ein Parameter-Häkchen aktiviert den eigenen Sliderwert, sonst gilt der Standard. "
                "Play prüft die Dateien und startet das Training. Stop bricht es ab. "
                "Das Info-i rechts in jeder Kategorie erklärt ihre Funktionen ausführlich.",
            )
        else:
            self.show_guide(
                "Hilfe · Bildansicht",
                "Bildsymbol: Bild auswählen. Settings-Symbol: Modell wählen. Pfeil: Objekte "
                "erkennen. Scrollrad: vergrößern oder verkleinern. Ziehen: ein vergrößertes "
                f"Bild verschieben. {key_text('Ctrl+0')}: Bild einpassen.\n\n"
                "Im Objektvergleich bestimmt ein Klick auf ein Bild, welches die Aktionen "
                "im Datei- und Ansicht-Menü verwenden.",
            )

    def show_shortcuts(self):
        lines = [
            "" if entry is None else f"{key_text(entry[0])} · {entry[1]}" for entry in SHORTCUTS
        ]
        self.show_guide("Tastenkürzel", "\n".join(lines))

    def show_about(self):
        from importlib.metadata import PackageNotFoundError, version

        try:
            release = version("ki-unterricht-lokal")
        except PackageNotFoundError:
            release = "Entwicklungsversion"
        self.show_guide(
            "Über die Anwendung",
            f"KI-Werkstatt · {release}\n\nLokale YOLO-Werkstatt für Bilder und Fine-Tuning.\n"
            "AGPL-3.0 · Ohne Gewährleistung, soweit gesetzlich zulässig.\n"
            "Qt / PySide6 / Shiboken: LGPL-3.0.\n"
            "Copyright The Qt Company Ltd. und weitere Beitragsurheber.\n"
            "Lizenztexte, Credits und Quellen: Hilfe → Lizenzen und Quellcode.\n"
            f"Fehler melden: {SOURCE_URL}/issues\n\n"
            f"Python {sys.version.split()[0]} · PySide6\n\nAnwendungsordner: {ROOT}",
        )

    def show_licenses(self):
        from display.licenses import LicensesDialog

        dialog = LicensesDialog(self)
        dialog.exec()
        dialog.deleteLater()
