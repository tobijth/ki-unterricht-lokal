"""Einrichtung und Modellbereitstellung mit einem kompakten Desktop-Assistenten."""

from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from display.file_formats import MODEL_FILTER, PROJECT_FILTER
from display.locations import default_projects_dir
from ki_local.filenames import project_slug
from ki_local.network import download
from ki_local.paths import ROOT, WEIGHTS
from ki_local.project import Project, copy_file_atomic, now
from yolo_models.catalog import MODEL_BY_KEY, MODELS, matches_model


class ModelProvisioner(QThread):
    progress = Signal(str, object, object)
    status = Signal(str)
    ready = Signal(str, object, str)
    succeeded = Signal()
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, jobs, destination, parent=None, *, reuse_root=None):
        super().__init__(parent)
        self.jobs, self.destination = jobs, destination
        self.reuse_root = reuse_root

    def check_cancelled(self):
        if self.isInterruptionRequested():
            raise InterruptedError("Einrichtung abgebrochen.")

    def target(self, name):
        target = self.destination / name
        if target.exists():
            target = target.with_name(f"{target.stem}-{uuid4().hex[:6]}.pt")
        return target

    def copy_local(self, source):
        if not source.is_file() or source.suffix.lower() != ".pt" or not source.stat().st_size:
            raise ValueError(f"Modelldatei fehlt oder ist leer: {source}")
        if source.parent.resolve() == self.destination.resolve() or (
            self.reuse_root and source.resolve().is_relative_to(self.reuse_root.resolve())
        ):
            return source
        target = self.target(source.name)
        copy_file_atomic(source, target)
        return target

    def run(self):
        try:
            self.destination.mkdir(parents=True, exist_ok=True)
            for job in self.jobs:
                self.check_cancelled()
                key = job["key"]
                self.status.emit(f"{job['title']} wird geprüft …")
                self.progress.emit(key, 0, 0)
                spec = MODEL_BY_KEY.get(key)
                if job.get("prepared"):
                    path = self.copy_local(job["prepared"])
                elif spec:
                    candidates = [self.destination / spec.filename, *job["candidates"]]
                    found = next(
                        (
                            path
                            for path in candidates
                            if matches_model(path, spec, self.isInterruptionRequested)
                        ),
                        None,
                    )
                    if found:
                        self.status.emit(f"{spec.title}: vorhandene Datei übernehmen …")
                        path = self.copy_local(found)
                    else:
                        self.status.emit(f"{spec.title} wird heruntergeladen …")
                        path = download(
                            spec.url,
                            self.target(spec.filename),
                            max_bytes=int(spec.size_mb * 1_500_000),
                            sha256=spec.sha256,
                            on_progress=lambda done, total, key=key: self.progress.emit(
                                key, done, total
                            ),
                            cancelled=self.isInterruptionRequested,
                            timeout=10,
                        )
                else:
                    self.status.emit(f"{job['title']}: lokale Datei übernehmen …")
                    path = self.copy_local(job["source"])
                self.progress.emit(key, path.stat().st_size, path.stat().st_size)
                self.ready.emit(key, path, job["origin"])
            self.check_cancelled()
            self.succeeded.emit()
        except Exception as exc:
            if self.isInterruptionRequested() or isinstance(exc, InterruptedError):
                self.cancelled.emit()
            else:
                self.failed.emit(str(exc))


class SetupWizard(QDialog):
    def __init__(self, owner, *, startup=False):
        super().__init__(owner)
        self.setObjectName("setupWizard")
        self.setWindowTitle("Einrichtung · KI-Werkstatt")
        self.resize(820, 560)
        self.setMinimumSize(740, 520)
        self.owner = owner
        self.startup = startup
        self.project = owner.project
        self.worker = None
        self.pending_cancel = False
        self.success = False
        self.persistence_error = False
        self.prepared = {}
        self.completed = {}
        self.local_sources = {}
        self.selected_jobs = []
        self.setup_saved = False
        self.project_locked = False
        self.steps = (
            ["Willkommen", "Projekt", "Modelle", "Bereitstellen", "Abschließen"]
            if startup
            else ["Modelle", "Bereitstellen", "Abschließen"]
        )
        self.indices = list(range(5)) if startup else [2, 3, 4]
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QHBoxLayout()
        body.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("wizardSidebar")
        sidebar.setFixedWidth(180)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 26, 14, 20)
        title = QLabel("EINRICHTUNG")
        title.setObjectName("wizardBrand")
        side.addWidget(title)
        side.addSpacing(26)
        self.step_labels = []
        for index, title in enumerate(self.steps, 1):
            label = QLabel(f"{index}   {title}")
            label.setObjectName("wizardStep")
            self.step_labels.append(label)
            side.addWidget(label)
        side.addStretch()
        body.addWidget(sidebar)
        main = QWidget()
        content = QVBoxLayout(main)
        content.setContentsMargins(24, 24, 24, 18)
        content.setSpacing(12)
        self.pages = QStackedWidget()
        content.addWidget(self.pages, 1)
        self.error = QLabel()
        self.error.setObjectName("wizardError")
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setWordWrap(True)
        self.error.hide()
        content.addWidget(self.error)
        body.addWidget(main, 1)
        outer.addLayout(body, 1)
        footer = QWidget()
        footer.setObjectName("wizardFooter")
        buttons = QHBoxLayout(footer)
        buttons.setContentsMargins(16, 10, 16, 10)
        buttons.addStretch()
        self.back_button = QPushButton("‹ Zurück")
        self.back_button.clicked.connect(self.go_back)
        buttons.addWidget(self.back_button)
        self.next_button = QPushButton("Weiter ›")
        self.next_button.setObjectName("wizardNext")
        self.next_button.setDefault(True)
        self.next_button.clicked.connect(self.advance)
        buttons.addWidget(self.next_button)
        self.cancel_button = QPushButton("Abbrechen")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        outer.addWidget(footer)
        self.build_welcome()
        self.build_project()
        self.build_models()
        self.build_progress()
        self.build_finish()
        self.initialize_models()
        self.show_page(0 if startup else 2)

    def page(self, title, description):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        heading = QLabel(title)
        heading.setObjectName("wizardHeading")
        layout.addWidget(heading)
        text = QLabel(description)
        text.setWordWrap(True)
        layout.addWidget(text)
        self.pages.addWidget(page)
        return layout

    def build_welcome(self):
        layout = self.page(
            "Willkommen in der KI-Werkstatt",
            "Richte dein Projekt und die ersten Modelle ein. "
            "Danach kannst du lokal mit Bildern und Fine-Tuning arbeiten.",
        )
        text = QLabel(
            "Du wählst ein Projekt, entscheidest dich für Startmodelle und legst dein "
            "Standardmodell fest. Vorhandene Dateien werden wiederverwendet. "
            "Nur fehlende Modelle benötigen einen Download.\n\n"
            "Eigene .pt-Dateien kannst du ebenfalls übernehmen. Die Einrichtung lässt sich "
            "später über Modelle → Modelle hinzufügen … erneut öffnen."
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        layout.addStretch()
        hint = QLabel(
            "Mit Weiter beginnst du die Einrichtung. "
            "Abbrechen öffnet den Workspace ohne Einrichtung."
        )
        hint.setWordWrap(True)
        hint.setObjectName("wizardHint")
        layout.addWidget(hint)

    def build_project(self):
        layout = self.page(
            "Projekt auswählen",
            "Die Modellauswahl und das Standardmodell werden in der Projektdatei gespeichert.",
        )
        self.new_project = QRadioButton("Neues Projekt anlegen")
        self.new_project.setChecked(self.project is None)
        self.existing_project = QRadioButton("Vorhandenes Projekt öffnen")
        self.existing_project.setChecked(self.project is not None)
        layout.addWidget(self.new_project)
        self.project_name = QLineEdit("Mein KI-Projekt")
        self.project_name.setAccessibleName("Projektname")
        self.project_parent = QLineEdit(str(default_projects_dir()))
        self.project_parent.setAccessibleName("Übergeordneter Projektordner")
        self.new_fields = QWidget()
        form = QFormLayout(self.new_fields)
        form.addRow("Name", self.project_name)
        folder = QHBoxLayout()
        folder.addWidget(self.project_parent, 1)
        choose = QPushButton("Ordner …")
        choose.clicked.connect(self.choose_project_parent)
        folder.addWidget(choose)
        form.addRow("Speicherort", folder)
        layout.addWidget(self.new_fields)
        layout.addWidget(self.existing_project)
        self.existing_fields = QWidget()
        row = QHBoxLayout(self.existing_fields)
        row.setContentsMargins(0, 0, 0, 0)
        self.project_file = QLineEdit(str(self.project.file_path) if self.project else "")
        self.project_file.setAccessibleName("Vorhandene Projektdatei")
        row.addWidget(self.project_file, 1)
        choose = QPushButton("Öffnen …")
        choose.clicked.connect(self.choose_project_file)
        row.addWidget(choose)
        layout.addWidget(self.existing_fields)
        layout.addStretch()
        self.new_project.toggled.connect(self.project_mode_changed)
        self.project_mode_changed()

    def project_mode_changed(self):
        self.new_fields.setEnabled(self.new_project.isChecked())
        self.existing_fields.setEnabled(self.existing_project.isChecked())

    def choose_project_parent(self):
        path = QFileDialog.getExistingDirectory(
            self, "Projektordner auswählen", self.project_parent.text()
        )
        if path:
            self.project_parent.setText(path)

    def choose_project_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Projekt öffnen", str(default_projects_dir()), PROJECT_FILTER
        )
        if path:
            self.project_file.setText(path)

    def build_models(self):
        layout = self.page(
            "Startmodelle auswählen",
            "Wähle mindestens ein Modell. Vorhandene Modelle werden geprüft und übernommen; "
            "fehlende Modelle werden heruntergeladen.",
        )
        self.catalog_checks = {}
        for spec in MODELS:
            check = QCheckBox(f"{spec.title} · ca. {spec.size_mb:g} MB")
            check.setToolTip(f"{spec.description}\n{spec.url}")
            check.toggled.connect(self.selection_changed)
            layout.addWidget(check)
            self.catalog_checks[spec.key] = check
        self.local_models = QListWidget()
        self.local_models.setAccessibleName("Vorhandene und eigene lokale Modelle")
        self.local_models.itemChanged.connect(self.selection_changed)
        layout.addWidget(QLabel("Vorhandene und eigene Modelle"))
        layout.addWidget(self.local_models, 1)
        add = QPushButton("Eigene .pt-Dateien hinzufügen …")
        add.clicked.connect(self.choose_local_models)
        layout.addWidget(add)
        source = QLabel("Downloadquelle: github.com/ultralytics/assets · Release v8.4.0")
        source.setObjectName("wizardHint")
        source.setWordWrap(True)
        layout.addWidget(source)
        self.selection_summary = QLabel()
        self.selection_summary.setWordWrap(True)
        layout.addWidget(self.selection_summary)

    def initialize_models(self):
        saved = self.project.data["state"].get("model_setup", {}) if self.project else {}
        keys = saved.get("catalog", [MODELS[0].key])
        for key, check in self.catalog_checks.items():
            check.blockSignals(True)
            check.setChecked(key in keys)
            check.blockSignals(False)
        self.local_models.blockSignals(True)
        self.local_models.clear()
        self.local_sources.clear()
        entries = dict(self.owner.workspace_models())
        if self.project:
            for path in sorted((self.project.folder / "models").glob("*.pt")):
                entries.setdefault(path, path.name)
            entries.update(
                {
                    self.project.resolve(record["path"]): record.get(
                        "name", Path(record["path"]).name
                    )
                    for record in self.project.data["models"]
                }
            )
        selected = set(saved.get("model_ids", []))
        selected_paths = (
            {
                self.project.resolve(record["path"])
                for record in self.project.data["models"]
                if record["id"] in selected
            }
            if self.project
            else set()
        )
        catalog_origins = {spec.url for spec in MODELS}
        for path, title in entries.items():
            record = (
                next(
                    (
                        entry
                        for entry in self.project.data["models"]
                        if self.project.resolve(entry["path"]) == path
                    ),
                    None,
                )
                if self.project
                else None
            )
            is_catalog = (record and record.get("source") in catalog_origins) or (
                not record and path.name in {spec.filename for spec in MODELS}
            )
            if path.is_file() and not is_catalog:
                self.add_local(path, str(title), checked=path in selected_paths)
        self.local_models.blockSignals(False)
        self.selection_changed()

    def add_local(self, path, title=None, *, checked=True):
        path = path.resolve()
        key = f"local:{path}"
        if key in self.local_sources:
            for index in range(self.local_models.count()):
                item = self.local_models.item(index)
                if item.data(Qt.ItemDataRole.UserRole) == key:
                    item.setCheckState(Qt.CheckState.Checked)
            return
        self.local_sources[key] = path
        item = QListWidgetItem(title or path.name)
        item.setData(Qt.ItemDataRole.UserRole, key)
        item.setToolTip(str(path))
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.local_models.addItem(item)
        self.selection_changed()

    def choose_local_models(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Eigene Modelle auswählen", str(ROOT), MODEL_FILTER
        )
        for path in paths:
            self.add_local(Path(path))
        self.selection_changed()

    def selection_keys(self):
        keys = [key for key, check in self.catalog_checks.items() if check.isChecked()]
        keys.extend(
            self.local_models.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.local_models.count())
            if self.local_models.item(index).checkState() == Qt.CheckState.Checked
        )
        return keys

    def selection_changed(self, *_):
        keys = self.selection_keys()
        size = sum(MODEL_BY_KEY[key].size_mb for key in keys if key in MODEL_BY_KEY)
        self.selection_summary.setText(
            f"{len(keys)} {'Modell' if len(keys) == 1 else 'Modelle'} ausgewählt · "
            f"Download bei Bedarf ca. {size:g} MB"
        )
        if self.pages.currentIndex() == 2:
            self.next_button.setEnabled(bool(keys))

    def build_progress(self):
        layout = self.page(
            "Modelle bereitstellen",
            "Die Dateien werden lokal abgelegt. Vollständige Modelle bleiben "
            "auch nach einem Abbruch erhalten.",
        )
        self.destination_label = QLabel()
        self.destination_label.setWordWrap(True)
        self.destination_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.destination_label)
        self.transfer_status = QLabel()
        self.transfer_status.setWordWrap(True)
        layout.addWidget(self.transfer_status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        layout.addWidget(self.progress)
        self.bytes_label = QLabel()
        layout.addWidget(self.bytes_label)
        self.results = QListWidget()
        self.results.setAccessibleName("Bereitgestellte Modelle")
        layout.addWidget(self.results, 1)

    def build_finish(self):
        layout = self.page(
            "Einrichtung abschließen",
            "Die Modelle sind bereit. Wähle dein Standardmodell für das Training "
            "und öffne den Workspace.",
        )
        self.finish_summary = QLabel()
        self.finish_summary.setWordWrap(True)
        layout.addWidget(self.finish_summary)
        layout.addWidget(QLabel("Standardmodell"))
        self.default_model = QComboBox()
        self.default_model.setAccessibleName("Standardmodell der Einrichtung")
        layout.addWidget(self.default_model)
        layout.addStretch()
        self.finish_hint = QLabel(
            "Die Einrichtung und das Standardmodell werden im Projekt gespeichert. "
            "Weitere Modelle kannst du später über Modelle hinzufügen … ergänzen."
        )
        self.finish_hint.setObjectName("wizardHint")
        self.finish_hint.setWordWrap(True)
        layout.addWidget(self.finish_hint)

    def show_page(self, index):
        self.error.hide()
        self.pages.setCurrentIndex(index)
        position = self.indices.index(index)
        for number, label in enumerate(self.step_labels):
            label.setProperty("current", number == position)
            label.style().unpolish(label)
            label.style().polish(label)
        self.back_button.setEnabled(
            index == 4 or (position > 0 and index != 3 and not self.project_locked)
        )
        self.next_button.setText("Fertigstellen" if index == 4 else "Weiter ›")
        self.next_button.setEnabled(index != 3 and (index != 2 or bool(self.selection_keys())))

    def error_message(self, message):
        self.error.setText(message)
        self.error.show()

    def advance(self):
        index = self.pages.currentIndex()
        try:
            if index == 0:
                self.show_page(1)
            elif index == 1:
                if self.existing_project.isChecked():
                    opened = Project.open(self.project_file.text())
                    self.project = (
                        self.owner.project
                        if self.owner.project and self.owner.project.folder == opened.folder
                        else opened
                    )
                else:
                    self.project = None
                    self.new_project_folder()
                self.initialize_models()
                self.show_page(2)
            elif index in (2, 3):
                self.start_provisioning()
            elif index == 4:
                self.finish_setup()
        except (OSError, ValueError) as exc:
            self.error_message(str(exc))

    def new_project_folder(self):
        name = self.project_name.text().strip()
        if not self.project_parent.text().strip():
            raise ValueError("Bitte Projektname und Speicherort angeben.")
        slug = project_slug(name)
        folder = Path(self.project_parent.text()).expanduser().resolve() / slug
        if folder.exists() and any(folder.iterdir()):
            raise ValueError(
                "Der Projektordner ist nicht leer. Anderen Namen wählen oder das Projekt öffnen."
            )
        return folder

    def go_back(self):
        if self.worker:
            return
        if self.pages.currentIndex() in (3, 4):
            self.show_page(2)
            return
        if self.project_locked:
            return
        position = self.indices.index(self.pages.currentIndex())
        if position > 0:
            self.show_page(self.indices[position - 1])

    def start_provisioning(self):
        if self.worker:
            return
        keys = self.selection_keys()
        if not keys:
            raise ValueError("Mindestens ein Modell auswählen.")
        if self.startup and self.project is None:
            self.project = Project.create(
                self.new_project_folder(),
                self.project_name.text(),
                "train",
                filename=self.new_project_folder().name + ".ki.json",
            )
        destination = self.project.folder / "models" if self.project else WEIGHTS
        self.destination_label.setText(f"Ziel: {destination}")
        candidates = [path for path, _ in self.owner.workspace_models()]
        candidates.extend(sorted(WEIGHTS.glob("*.pt")))
        if self.project:
            candidates = [
                self.project.resolve(record["path"]) for record in self.project.data["models"]
            ] + candidates
        jobs = []
        for key in keys:
            if key in self.completed and self.completed[key]["path"].is_file():
                continue
            self.completed.pop(key, None)
            spec = MODEL_BY_KEY.get(key)
            source = self.local_sources.get(key)
            matching_candidates = candidates
            if spec:
                matching_candidates = [
                    path
                    for path in candidates
                    if path.name == spec.filename or path.stem.startswith(spec.key + "-")
                ]
                if self.project:
                    matching_candidates += [
                        self.project.resolve(record["path"])
                        for record in self.project.data["models"]
                        if record.get("source") == spec.url
                    ]
            jobs.append(
                {
                    "key": key,
                    "title": spec.title if spec else source.name,
                    "origin": spec.url if spec else str(source),
                    "source": source,
                    "candidates": matching_candidates,
                    "prepared": self.prepared.get(key),
                }
            )
        self.selected_jobs = keys
        self.project_locked = True
        self.show_page(3)
        self.success = False
        self.persistence_error = False
        self.error.hide()
        self.next_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.worker = ModelProvisioner(
            jobs, destination, self, reuse_root=self.project.folder if self.project else None
        )
        self.worker.status.connect(self.transfer_status.setText)
        self.worker.progress.connect(self.transfer_progress)
        self.worker.ready.connect(self.model_ready)
        self.worker.succeeded.connect(lambda: setattr(self, "success", True))
        self.worker.failed.connect(self.error_message)
        self.worker.cancelled.connect(lambda: setattr(self, "pending_cancel", True))
        self.worker.finished.connect(self.provisioning_finished)
        self.worker.start()

    def transfer_progress(self, _key, done, total):
        self.progress.setRange(0, 100 if total else 0)
        if total:
            self.progress.setValue(min(100, int(done * 100 / total)))
            self.bytes_label.setText(f"{done / 1_000_000:.1f} / {total / 1_000_000:.1f} MB")
        else:
            self.bytes_label.setText("Datei wird geprüft …")

    def model_ready(self, key, path, origin):
        path = Path(path)
        self.prepared[key] = path
        try:
            record = None
            if self.project:
                record = next(
                    (
                        record
                        for record in self.project.data["models"]
                        if self.project.resolve(record["path"]) == path
                    ),
                    None,
                )
                if record is None:
                    spec = MODEL_BY_KEY.get(key)
                    record = self.project.record(
                        "models",
                        path,
                        name=spec.title if spec else path.name,
                        source=origin,
                        kind="download" if spec else "import",
                        classes=None,
                    )
                self.project.save()
            self.completed[key] = {"path": path, "record": record}
            self.results.addItem(
                f"✓ {MODEL_BY_KEY[key].title if key in MODEL_BY_KEY else path.name}"
            )
        except (OSError, ValueError) as exc:
            self.persistence_error = True
            self.error_message(f"Projekt konnte nicht gespeichert werden: {exc}")
            self.worker.requestInterruption()

    def provisioning_finished(self):
        worker = self.worker
        self.worker = None
        worker.deleteLater()
        if self.pending_cancel and not self.persistence_error:
            super().reject()
        elif self.success and not self.persistence_error:
            self.default_model.clear()
            for key in self.selected_jobs:
                path = self.completed[key]["path"]
                self.default_model.addItem(
                    MODEL_BY_KEY[key].title if key in MODEL_BY_KEY else path.name, key
                )
            if self.project:
                default = self.project.data["state"].get("model_setup", {}).get("default_model_id")
                for index in range(self.default_model.count()):
                    record = self.completed[self.default_model.itemData(index)]["record"]
                    if record and record["id"] == default:
                        self.default_model.setCurrentIndex(index)
            self.finish_summary.setText(
                f"{len(self.selected_jobs)} "
                + (
                    "Modell ist verfügbar.\n"
                    if len(self.selected_jobs) == 1
                    else "Modelle sind verfügbar.\n"
                )
                + (
                    f"Projekt: {self.project.folder}"
                    if self.project
                    else f"Lokale Ablage: {WEIGHTS}"
                )
            )
            if not self.project:
                self.finish_hint.setText(
                    "Die Modelle bleiben in der lokalen Ablage. "
                    "Das Standardmodell wird für den Workspace übernommen."
                )
            self.show_page(4)
        else:
            self.pending_cancel = False
            self.back_button.setEnabled(True)
            self.next_button.setText("Erneut versuchen")
            self.next_button.setEnabled(True)
            self.cancel_button.setEnabled(True)

    def finish_setup(self):
        key = self.default_model.currentData()
        if key not in self.completed:
            raise ValueError("Bitte ein Standardmodell auswählen.")
        self.default_path = self.completed[key]["path"]
        if not self.default_path.is_file() or not self.default_path.stat().st_size:
            raise ValueError("Das Standardmodell fehlt. Mit Zurück erneut bereitstellen.")
        if self.project:
            previous = deepcopy(self.project.data)
            model_ids = list(
                dict.fromkeys(self.completed[key]["record"]["id"] for key in self.selected_jobs)
            )
            default_id = self.completed[key]["record"]["id"]
            self.project.data["state"]["model_setup"] = {
                "completed": True,
                "model_ids": model_ids,
                "default_model_id": default_id,
                "catalog": [key for key in self.selected_jobs if key in MODEL_BY_KEY],
                "completed_at": now(),
            }
            self.project.data["selection"]["training"] = default_id
            self.project.data["selection"].setdefault("recognition", default_id)
            state = self.project.data["state"].setdefault("workspace", {})
            state.setdefault("training", {})["model"] = self.project.ref(self.default_path)
            try:
                self.project.save()
            except OSError:
                self.project.data = previous
                raise
        self.setup_saved = True
        self.accept()

    def reject(self):
        if self.worker:
            self.pending_cancel = True
            self.worker.requestInterruption()
            self.transfer_status.setText(
                "Abbruch wird ausgeführt. Die laufende Anfrage wird beendet …"
            )
            self.cancel_button.setEnabled(False)
            self.next_button.setEnabled(False)
        else:
            super().reject()

    def closeEvent(self, event):
        if self.worker:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
