"""Modellauswahl des Hauptfensters für Bildansichten, Training und Modellverwaltung."""

from pathlib import Path
from uuid import uuid4

from PySide6.QtWidgets import QDialog, QFileDialog

from display.file_formats import MODEL_FILTER
from display.model_library import ModelLibraryDialog
from display.setup_wizard import SetupWizard
from ki_local.paths import OUTPUT, ROOT, WEIGHTS
from ki_local.project import copy_file_atomic
from yolo_models.catalog import MODELS
from yolo_models.runs import completed_models, is_training_checkpoint, model_display_name

VIEWPORT_ROLES = ("recognition", "compare_left", "compare_right")


def usable_model(path):
    return bool(path and path.is_file() and path.suffix.lower() == ".pt" and path.stat().st_size)


class ModelsMixin:
    def model_record(self, path):
        if not self.project:
            return None
        return next(
            (
                record
                for record in self.project.data["models"]
                if self.project.resolve(record["path"]) == path
            ),
            None,
        )

    def project_model(self, path):
        """Ein Modell dem Projekt zuordnen und den Pfad der Projektkopie liefern."""
        record = self.model_record(path)
        if record is None:
            record = self.project.import_model(path)
        return record, self.project.resolve(record["path"])

    def workspace_models(self):
        entries = {}
        represented_sources = set()
        represented_catalog = set()
        if self.project:
            for record in self.project.data["models"]:
                path = self.project.resolve(record["path"])
                title = str(record.get("name", path.name))
                entries[path] = title + (" · fehlt" if not path.is_file() else "")
                if path.is_file():
                    represented_sources.add(record.get("source"))
                    represented_catalog.update(
                        spec.filename for spec in MODELS if record.get("source") == spec.url
                    )
        for path in (
            *sorted(WEIGHTS.glob("*.pt")),
            *completed_models(OUTPUT / "training"),
            *self.session_models,
            *(panel.model_path for panel in self.workspace.viewports),
            self.workspace.training_view.model_path,
            self.workspace.training_view.last_model,
        ):
            if path and path.is_file():
                path = path.resolve()
                if str(path) in represented_sources or (
                    path.parent == WEIGHTS.resolve() and path.name in represented_catalog
                ):
                    continue
                entries.setdefault(path, model_display_name(path))
        return list(entries.items())

    def is_training_result(self, path):
        path = Path(path).resolve()
        if is_training_checkpoint(path):
            return True
        record = self.model_record(path)
        if record is None:
            return False
        if record.get("kind") in {"training", "trained"}:
            return True
        source = record.get("source", "")
        return bool(
            source
            and not source.startswith("https://")
            and is_training_checkpoint(self.project.resolve(source))
        )

    def training_models(self):
        return [
            (path, title)
            for path, title in self.workspace_models()
            if not self.is_training_result(path)
        ]

    def remember_session_model(self, path):
        if path and path not in self.session_models:
            self.session_models.append(path)

    def apply_default_viewport_model(self, path):
        """Das Einrichtungsmodell auch für bisher unkonfigurierte Bildansichten übernehmen."""
        record = self.model_record(path)
        for viewport, role in zip(self.workspace.viewports, VIEWPORT_ROLES, strict=True):
            if viewport.model_path is None:
                viewport.set_model(path)
                if record:
                    self.project.data["selection"][role] = record["id"]

    def select_viewport_model(self, viewport, path):
        path = Path(path).resolve() if path else None
        try:
            if path and not usable_model(path):
                raise ValueError("Bitte eine vorhandene, nicht leere .pt-Datei auswählen.")
            if self.project:
                record = None
                if path:
                    record, path = self.project_model(path)
                role = VIEWPORT_ROLES[self.workspace.viewports.index(viewport)]
                self.project.data["selection"][role] = record["id"] if record else None
            viewport.set_model(path)
            self.remember_session_model(path)
            if self.project and not self.save_project():
                return False
            self.update_workspace_actions()
            self.status.setText(
                f"{viewport.title} · Modell: {path.name if path else 'keine Auswahl'}"
            )
            return True
        except (OSError, ValueError) as exc:
            self.show_error(str(exc))
            viewport.set_model(viewport.model_path)
            return False

    def add_viewport_models(self, viewport):
        current_view = self.workspace.view_stack.currentIndex()
        path = self.open_setup_wizard()
        if path:
            self.select_viewport_model(viewport, path)
        self.workspace.view_stack.setCurrentIndex(current_view)

    def select_workspace_model(self, path):
        """Ausgangsmodell für das Training festlegen."""
        path = Path(path).resolve()
        if self.is_training_result(path):
            self.show_error(
                "Eigene Trainingsergebnisse stehen für Erkennung und Vergleich bereit. "
                "Bitte ein Ausgangsmodell für das Training auswählen.",
                area="model",
            )
            return False
        if not usable_model(path):
            self.show_error("Bitte eine vorhandene, nicht leere .pt-Datei auswählen.", area="model")
            return False
        self.ui_errors.pop("model", None)
        if self.project:
            record, path = self.project_model(path)
            self.project.data["selection"]["training"] = record["id"]
            if not self.project.available("recognition"):
                self.project.data["selection"]["recognition"] = record["id"]
        view = self.workspace.training_view
        view.model_path = path
        view.model_input.set_paths([path])
        self.remember_session_model(path)
        if self.project and not self.save_project():
            if self.model_dialog:
                self.model_dialog.message.setText(self.status.text())
            return False
        self.update_workspace_actions()
        self.status.setText(f"Startmodell ausgewählt: {path.name}")
        return True

    def start_model_selected(self, path):
        if path is not None:
            self.select_workspace_model(path)
            return
        view = self.workspace.training_view
        view.model_path = None
        view.model_input.set_paths([])
        if self.project:
            self.project.data["selection"]["training"] = None
            self.save_project()

    def choose_model(self, *, role="training"):
        """Eine lokale .pt-Datei als Ausgangsmodell übernehmen (Modellverwaltung)."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Modell (.pt) ins Projekt kopieren", str(ROOT), MODEL_FILTER
        )
        if not path:
            return
        try:
            source = Path(path).resolve()
            if not self.project:
                if not usable_model(source):
                    raise ValueError("Bitte eine vorhandene, nicht leere .pt-Datei auswählen.")
                WEIGHTS.mkdir(parents=True, exist_ok=True)
                target = WEIGHTS / source.name
                if source != target.resolve():
                    if target.exists():
                        target = target.with_name(f"{target.stem}-{uuid4().hex[:6]}.pt")
                    copy_file_atomic(source, target)
                source = target
            self.select_workspace_model(source)
        except (OSError, ValueError) as exc:
            self.show_error(str(exc), area="model")

    def ensure_project_models(self):
        if not self.project:
            return
        setup = self.project.data["state"].get("model_setup", {})
        records = {record["id"]: record for record in self.project.data["models"]}
        selected = setup.get("model_ids", [])

        def ready(identifier):
            if identifier not in records:
                return False
            path = self.project.resolve(records[identifier]["path"])
            return usable_model(path) and path.resolve().is_relative_to(self.project.folder)

        if not setup.get("completed") or not selected or not all(map(ready, selected)):
            self.open_setup_wizard()

    def open_setup_wizard(self, *, startup=False):
        if self.busy() or self.setup_wizard:
            return None
        if self.project and not self.save_project():
            return None
        wizard = SetupWizard(self, startup=startup)
        self.setup_wizard = wizard
        try:
            if wizard.exec() == QDialog.DialogCode.Accepted:
                if wizard.project is not None and wizard.project is not self.project:
                    if not self.activate_project(wizard.project):
                        return None
                for item in wizard.completed.values():
                    self.remember_session_model(item["path"])
                if not self.is_training_result(
                    wizard.default_path
                ) and not self.select_workspace_model(wizard.default_path):
                    return None
                self.apply_default_viewport_model(wizard.default_path)
                self.workspace.view_stack.setCurrentIndex(self.workspace.IMAGES)
                if not self.save_project():
                    return None
                self.status.setText("Einrichtung abgeschlossen · Standardmodell ausgewählt")
                return wizard.default_path
            if wizard.completed:
                folder = wizard.project.folder / "models" if wizard.project else WEIGHTS
                self.status.setText(
                    f"Einrichtung abgebrochen · vollständige Modelle bleiben in {folder}"
                )
            return None
        finally:
            self.setup_wizard = None
            wizard.deleteLater()
            self.update_workspace_actions()

    def open_model_library(self):
        if self.model_dialog:
            self.model_dialog.raise_()
            return
        self.model_dialog = ModelLibraryDialog(self)
        self.model_dialog.exec()
        self.model_dialog.deleteLater()
        self.model_dialog = None
