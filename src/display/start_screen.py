"""Startbildschirm: Projekte anlegen, öffnen und zuletzt geöffnete Projekte anzeigen."""

import json
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from display.file_formats import PROJECT_FILTER
from display.locations import default_projects_dir
from display.theme import ElidedLabel, plain_label, scroll_content
from ki_local.filenames import project_slug
from ki_local.platforms import application_data_dir
from ki_local.project import Project, atomic_json

# Pro Benutzerkonto gespeichert: Auf gemeinsam genutzten Rechnern sieht niemand
# die Projektpfade anderer Personen.
RECENT = application_data_dir() / "recent-projects.json"
RECENT_LIMIT = 12


def read_recent():
    try:
        entries = json.loads(RECENT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        entry
        for entry in (entries if isinstance(entries, list) else [])
        if isinstance(entry, dict) and all(isinstance(entry.get(k), str) for k in ("path", "name"))
    ]


def write_recent(path, name):
    entries = [entry for entry in read_recent() if entry["path"] != str(path)]
    RECENT.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(RECENT, [{"path": str(path), "name": name}, *entries][:RECENT_LIMIT])


class RecentProjectDelegate(QStyledItemDelegate):
    """Auswahlhintergrund zeichnen; die zweizeiligen Widgets übernehmen den Text."""

    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        option.text = ""
        option.state &= ~QStyle.StateFlag.State_HasFocus
        option.widget.style().drawControl(
            QStyle.ControlElement.CE_ItemViewItem, option, painter, option.widget
        )


class NewProjectDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Neues Projekt")
        self.resize(610, 280)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.name = QLineEdit()
        self.name.setPlaceholderText("z. B. Objekterkennung")
        self.description = QLineEdit()
        self.parent_folder = QLineEdit(str(default_projects_dir()))
        self.parent_folder.setPlaceholderText("Ordner auswählen")
        row = QHBoxLayout()
        row.addWidget(self.parent_folder)
        choose = QPushButton("Durchsuchen …")
        choose.clicked.connect(self.choose_folder)
        row.addWidget(choose)
        form.addRow("Name", self.name)
        form.addRow("Beschreibung (optional)", self.description)
        form.addRow("Speicherort", row)
        layout.addLayout(form)
        self.destination = ElidedLabel("")
        layout.addWidget(self.destination)
        self.sync_hint = plain_label(
            "Hinweis: Liegt der Speicherort in OneDrive, iCloud oder einem anderen "
            "Cloud-Ordner, werden die Bilder dorthin hochgeladen.",
            "subtitle",
        )
        layout.addWidget(self.sync_hint)
        self.error = plain_label("", "error")
        layout.addWidget(self.error)
        self.error.hide()
        layout.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        self.create_button = buttons.addButton("Erstellen", QDialogButtonBox.ButtonRole.AcceptRole)
        self.create_button.setObjectName("primary")
        buttons.accepted.connect(self.create)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.name.textChanged.connect(self.update_destination)
        self.parent_folder.textChanged.connect(self.update_destination)
        self.update_destination()
        self.project = None

    def folder(self):
        slug = project_slug(self.name.text())
        return Path(self.parent_folder.text()).expanduser() / slug

    def update_destination(self):
        self.error.clear()
        self.error.hide()
        self.destination.hide()
        self.create_button.setEnabled(False)
        self.sync_hint.setVisible(is_cloud_synced(self.parent_folder.text()))
        try:
            folder = self.folder()
        except ValueError:
            if self.name.text().strip():
                self.error.setText("Der Name muss Buchstaben oder Zahlen enthalten.")
                self.error.show()
            return
        if not self.parent_folder.text().strip():
            self.error.setText("Bitte einen Speicherort auswählen.")
            self.error.show()
            return
        self.destination.setText(f"Projektordner: {folder}")
        self.destination.show()
        self.create_button.setEnabled(True)

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Speicherort auswählen", self.parent_folder.text()
        )
        if folder:
            self.parent_folder.setText(folder)

    def create(self):
        try:
            if not self.parent_folder.text().strip():
                raise ValueError("Bitte einen Speicherort auswählen.")
            self.project = Project.create(
                self.folder(),
                self.name.text(),
                description=self.description.text(),
                filename=self.folder().name + ".ki.json",
            )
        except (OSError, ValueError) as exc:
            self.error.setText(str(exc))
            self.error.show()
            return
        self.accept()


CLOUD_FOLDER_NAMES = ("onedrive", "icloud", "mobile documents", "dropbox", "google drive")


def is_cloud_synced(path):
    """Grobe Erkennung bekannter Sync-Ordner; ein Hinweis, keine Sperre."""
    parts = [part.casefold() for part in Path(str(path)).expanduser().parts]
    return any(name in part for part in parts for name in CLOUD_FOLDER_NAMES)


class StartScreenMixin:
    """Startseite des Hauptfensters; benötigt `shell`, `open_project_path` und `new_project`."""

    def build_home(self):
        page = QWidget()
        page.setObjectName("startScreen")
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QWidget()
        sidebar.setObjectName("startSidebar")
        sidebar.setFixedWidth(220)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 0, 0, 26)
        side.setSpacing(0)
        brand = QWidget()
        branding = QVBoxLayout(brand)
        branding.setContentsMargins(26, 40, 26, 36)
        branding.setSpacing(5)
        branding.addWidget(plain_label("KI-WERKSTATT", "startBrand"))
        branding.addWidget(plain_label("Objekterkennung lokal", "startTagline"))
        side.addWidget(brand)
        actions = QWidget()
        buttons = QVBoxLayout(actions)
        buttons.setContentsMargins(26, 0, 26, 0)
        buttons.setSpacing(10)
        self.home_new_button = QPushButton("Neu")
        self.home_new_button.setObjectName("startButton")
        self.home_new_button.clicked.connect(self.new_project)
        buttons.addWidget(self.home_new_button)
        self.home_open_button = QPushButton("Öffnen …")
        self.home_open_button.setObjectName("startButton")
        self.home_open_button.clicked.connect(self.open_project)
        buttons.addWidget(self.home_open_button)
        side.addWidget(actions)
        side.addSpacing(40)
        self.home_nav = {}
        for key, title in (("recent", "Zuletzt geöffnet"), ("guide", "Erste Schritte")):
            button = QPushButton(title)
            button.setObjectName("startNavigation")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, target=key: self.show_home_section(target))
            side.addWidget(button)
            self.home_nav[key] = button
        side.addStretch()
        layout.addWidget(sidebar)

        content = QWidget()
        content.setObjectName("startContent")
        main = QVBoxLayout(content)
        main.setContentsMargins(32, 28, 32, 24)
        main.setSpacing(16)
        self.home_sections = QStackedWidget()
        main.addWidget(self.home_sections, 1)
        layout.addWidget(content, 1)

        recent_page = QWidget()
        recent = QVBoxLayout(recent_page)
        recent.setContentsMargins(0, 0, 0, 0)
        recent.setSpacing(18)
        self.home_recent_heading = plain_label("Zuletzt geöffnet", "startHeading")
        recent.addWidget(self.home_recent_heading)
        self.recent_list = QListWidget()
        self.recent_list.setObjectName("startRecentList")
        self.recent_list.setItemDelegate(RecentProjectDelegate(self.recent_list))
        self.recent_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.recent_list.currentItemChanged.connect(
            lambda current, _previous: self.recent_open.setEnabled(current is not None)
        )
        self.recent_list.itemDoubleClicked.connect(
            lambda item: self.open_project_path(item.data(Qt.ItemDataRole.UserRole))
        )
        recent.addWidget(self.recent_list, 1)
        self.recent_open = QPushButton("Ausgewähltes Projekt öffnen")
        self.recent_open.setObjectName("startPrimary")
        self.recent_open.clicked.connect(self.open_recent)
        recent.addWidget(self.recent_open, 0, Qt.AlignmentFlag.AlignLeft)
        self.home_empty = self.build_empty_state()
        recent.addWidget(self.home_empty, 1)
        self.home_sections.addWidget(recent_page)
        self.home_sections.addWidget(scroll_content(self.build_guide()))
        self.show_home_section("recent")
        self.refresh_recent()
        return page

    def build_empty_state(self):
        empty = QWidget()
        layout = QVBoxLayout(empty)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch()
        title = plain_label("Noch keine Projekte geöffnet", "startEmptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        layout.addSpacing(20)
        illustration = QLabel()
        illustration.setObjectName("startIllustration")
        illustration.setPixmap(
            QPixmap(str(Path(__file__).with_name("assets") / "start-project.svg"))
        )
        illustration.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(illustration)
        layout.addSpacing(18)
        hint = plain_label("Lege ein neues Projekt an oder öffne ein vorhandenes.", "startHint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)
        layout.addSpacing(14)
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addStretch()
        self.home_empty_new = QPushButton("Neues Projekt")
        self.home_empty_new.setObjectName("startPrimary")
        self.home_empty_new.clicked.connect(self.new_project)
        row.addWidget(self.home_empty_new)
        guide = QPushButton("Erste Schritte")
        guide.setObjectName("startButton")
        guide.clicked.connect(lambda: self.show_home_section("guide"))
        row.addWidget(guide)
        row.addStretch()
        layout.addLayout(row)
        layout.addStretch()
        return empty

    def build_guide(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(plain_label("Erste Schritte", "startHeading"))
        layout.addSpacing(24)
        for title, text in (
            (
                "1. Ein Projekt anlegen",
                "Gib deinem Vorhaben einen Namen und wähle einen Speicherort.",
            ),
            (
                "2. Modelle einrichten",
                "Der Assistent übernimmt vorhandene YOLO-Modelle oder lädt fehlende herunter.",
            ),
            (
                "3. Mit Bildern arbeiten",
                "Bilder hinzufügen, Rechtecke zeichnen, trainieren und Ergebnisse vergleichen.",
            ),
        ):
            layout.addWidget(plain_label(title, "startGuideTitle"))
            layout.addWidget(plain_label(text, "startHint"))
            layout.addSpacing(22)
        start = QPushButton("Neues Projekt")
        start.setObjectName("startPrimary")
        start.clicked.connect(self.new_project)
        layout.addWidget(start, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        return page

    def show_home_section(self, key):
        self.home_sections.setCurrentIndex(0 if key == "recent" else 1)
        for section, button in self.home_nav.items():
            button.setChecked(section == key)

    def refresh_recent(self):
        self.recent_list.clear()
        for entry in read_recent():
            self.recent_list.addItem(f"{entry['name']}\n{entry['path']}")
            item = self.recent_list.item(self.recent_list.count() - 1)
            item.setData(Qt.ItemDataRole.UserRole, entry["path"])
            item.setToolTip(entry["path"])
            item.setSizeHint(QSize(0, 74))
            row = QWidget()
            row.setObjectName("startRecentRow")
            row.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(14, 10, 14, 10)
            row_layout.setSpacing(4)
            for text, name in (
                (entry["name"], "startRecentName"),
                (entry["path"], "startRecentPath"),
            ):
                value = ElidedLabel(text, name=name)
                value.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                row_layout.addWidget(value)
            self.recent_list.setItemWidget(item, row)
        has_recent = self.recent_list.count() > 0
        self.recent_open.setEnabled(has_recent)
        self.recent_open.setVisible(has_recent)
        self.recent_list.setVisible(has_recent)
        self.home_recent_heading.setVisible(has_recent)
        self.home_empty.setVisible(not has_recent)
        if has_recent:
            self.recent_list.setCurrentRow(0)

    def remember_project(self):
        try:
            write_recent(self.project.file_path, self.project.data["name"])
        except OSError:
            pass  # Die Komfortliste ist nicht der Projektstand.

    def populate_recent_menu(self):
        self.recent_menu.clear()
        for entry in read_recent():
            action = self.recent_menu.addAction(entry["name"].replace("&", "&&") or "Projekt")
            action.setToolTip(entry["path"])
            action.triggered.connect(
                lambda checked=False, path=entry["path"]: self.open_project_path(path)
            )
        if not self.recent_menu.actions():
            self.recent_menu.addAction("Keine zuletzt geöffneten Projekte").setEnabled(False)

    def open_recent(self):
        if item := self.recent_list.currentItem():
            self.open_project_path(item.data(Qt.ItemDataRole.UserRole))

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Projekt öffnen", str(default_projects_dir()), PROJECT_FILTER
        )
        if path:
            self.open_project_path(path)
