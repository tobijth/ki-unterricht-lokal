"""Hauptfenster der KI-Werkstatt: Startbildschirm und projektbezogene Arbeitsfläche."""

import hashlib
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QStackedWidget

from data_tools.project_dataset import project_training_snapshot
from display.overlay import draw_expected
from display.project_media import ProjectMedia
from display.start_screen import NewProjectDialog, StartScreenMixin
from display.theme import apply_theme
from display.training_controller import WorkspaceTrainingController
from display.window_chrome import ChromeMixin
from display.window_help import HelpMixin
from display.window_media import MediaMixin
from display.window_models import VIEWPORT_ROLES, ModelsMixin, usable_model
from display.worker import Worker, array_pixmap
from display.workspace import Workspace
from ki_local.paths import OUTPUT
from ki_local.project import Project
from yolo_models.evaluate import evaluate_tests
from yolo_models.predict import Predictor, detections

# Ordner, die das Betriebssystem beim Öffnen ausführt statt anzeigt (macOS-Bundles).
BUNDLE_SUFFIXES = {".app", ".bundle", ".framework", ".pkg", ".mpkg", ".plugin", ".kext"}


def revealable_folder(path):
    """Nur echte Ordner öffnen: Dateien durch ihren Ordner ersetzen, Programmbundles meiden.

    Ein Pfad aus einer (evtl. weitergegebenen) Projektdatei darf so nie ein Programm starten.
    """
    folder = path if path.is_dir() else path.parent
    while folder.suffix.lower() in BUNDLE_SUFFIXES and folder.parent != folder:
        folder = folder.parent
    return folder


MIN_CONFIDENCE = 0.05
TEST_CONFIDENCE = 0.25  # wie die Standardschwelle der Bildansichten

HOME, PROJECT = 0, 1
# Kleinste Fenstergröße: passt auch auf 1366 × 768 bei 125 % Skalierung.
MINIMUM_SIZE = (860, 540)


class MainWindow(
    StartScreenMixin,
    ChromeMixin,
    MediaMixin,
    ModelsMixin,
    HelpMixin,
    WorkspaceTrainingController,
    QMainWindow,
):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("KI-Werkstatt")
        self.setMinimumSize(*MINIMUM_SIZE)
        self.resize_to_screen()
        self.project = None
        self.restoring = False
        self.dirty = False
        self.model_dialog = None
        self.setup_wizard = None
        self.missing_media_dialog = None
        self.notified_missing_roots = set()
        self.session_models = []
        self.job = self.training = self.predictor = None
        self.workspace_training = None
        self.workspace_training_context = None
        self.operation_description = ""
        self.ui_errors = {}
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(500)
        self.save_timer.timeout.connect(self.save_project)
        self.media = ProjectMedia(self)

        self.workspace = Workspace()
        self.shell = QStackedWidget()
        self.shell.addWidget(self.build_home())
        self.shell.addWidget(self.workspace)
        self.setCentralWidget(self.shell)
        self.build_chrome()
        self.connect_workspace()
        self.shell.currentChanged.connect(self.update_navigation)
        self.update_navigation()

    def resize_to_screen(self):
        screen = self.screen().availableGeometry() if self.screen() else None
        width, height = 1280, 860
        if screen:
            width = min(width, int(screen.width() * 0.95))
            height = min(height, int(screen.height() * 0.9))
        self.resize(max(width, MINIMUM_SIZE[0]), max(height, MINIMUM_SIZE[1]))

    def connect_workspace(self):
        workspace = self.workspace
        training = workspace.training_view
        images = workspace.image_workspace
        training.start_requested.connect(self.start_workspace_training)
        training.cancel_requested.connect(self.cancel_training)
        training.folder_requested.connect(self.reveal)
        training.model_input.model_selected.connect(self.start_model_selected)
        training.model_input.add_requested.connect(self.open_setup_wizard)
        training.terminal.textChanged.connect(self.update_log_action)
        images.folder_requested.connect(self.reveal)
        images.import_requested.connect(self.import_media)
        images.folder_link_requested.connect(self.link_media_folder)
        images.folder_remove_requested.connect(
            lambda identifier: self.remove_media_roots([identifier])
        )
        images.changed.connect(training.refresh_project_data)
        training.reset_roles_requested.connect(images.reset_roles)
        training.test_requested.connect(self.check_test_images)
        training.show_role_requested.connect(
            lambda role: (
                workspace.view_stack.setCurrentIndex(workspace.IMAGES),
                images.set_filter(role),
            )
        )
        for viewport in workspace.viewports:
            viewport.folder_requested.connect(self.reveal)
            viewport.execution_requested.connect(
                lambda panel=viewport: self.run_viewport_prediction(panel)
            )
            viewport.render_requested.connect(
                lambda panel=viewport: self.render_viewport_prediction(panel)
            )
            viewport.model_selected.connect(
                lambda path, panel=viewport: self.select_viewport_model(panel, path)
            )
            viewport.add_models_requested.connect(
                lambda panel=viewport: self.add_viewport_models(panel)
            )
        workspace.changed.connect(self.mark_dirty)
        workspace.changed.connect(self.update_workspace_actions)
        self.media.areas_changed.connect(images.set_areas)
        self.media.updated.connect(images.set_media)
        self.media.updated.connect(training.refresh_project_data)
        self.media.missing_roots.connect(self.show_missing_media_roots)
        self.media.changed.connect(self.mark_dirty)
        self.media.failed.connect(self.media_error)

    # Zustand -----------------------------------------------------------------

    def busy(self):
        return bool(self.job or self.training)

    def project_visible(self):
        return bool(self.project and self.shell.currentIndex() == PROJECT)

    def set_busy(self, busy):
        view = self.workspace.training_view
        view.start_button.setEnabled(not busy and not view.running)
        view.left_start_button.setEnabled(not busy and not view.running)
        self.update_navigation()

    def start_job(self, description, function, callback, *, on_error=None):
        """Eine nicht abbrechbare Berechnung im Hintergrund ausführen."""
        if self.busy():
            return
        worker = Worker(function, self)
        self.operation_description = description
        self.job = worker
        self.set_busy(True)
        self.status.setText(description)
        report_error = on_error or self.show_error

        def apply_result(value):
            try:
                callback(value)
            except Exception as exc:
                report_error(f"Ergebnis konnte nicht übernommen werden: {exc}")

        worker.succeeded.connect(apply_result)
        worker.failed.connect(report_error)
        worker.finished.connect(self.finish_job)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def finish_job(self):
        self.job = None
        self.set_busy(self.training is not None)

    def show_error(self, message, *, area=None):
        """Fehler dort zeigen, wo gerade gearbeitet wird; `area="model"`: Modellverwaltung."""
        self.status.setText(message.splitlines()[0] if message else "Vorgang fehlgeschlagen")
        if area:
            self.ui_errors[area] = message
        if self.model_dialog:
            self.model_dialog.message.setText(message)
        elif self.workspace.view_stack.currentIndex() == self.workspace.TRAINING:
            self.workspace.training_view.append_log(message)
        elif viewport := self.workspace.active_image_view():
            viewport.error.setText(message)
            viewport.error.show()

    def reveal(self, path):
        if path:
            folder = revealable_folder(Path(path))
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
                self.status.setText(f"Ordner konnte nicht geöffnet werden. Pfad: {folder}")

    # Projekte ------------------------------------------------------------------

    def new_project(self):
        if self.busy():
            return
        dialog = NewProjectDialog(self)
        if dialog.exec() and self.activate_project(dialog.project):
            self.workspace.view_stack.setCurrentIndex(self.workspace.IMAGES)
            self.open_setup_wizard()

    def open_project_path(self, path):
        if self.load_project(path):
            self.ensure_project_models()

    def load_project(self, path):
        if self.busy():
            return False
        try:
            project = Project.open(path)
        except (OSError, ValueError) as exc:
            self.show_error(str(exc))
            return False
        return self.activate_project(project)

    def activate_project(self, project):
        if self.busy():
            return False
        if self.project and not self.save_project():
            return False
        self.restoring = True
        if self.missing_media_dialog:
            self.missing_media_dialog.reject()
        self.notified_missing_roots.clear()
        self.project = project
        self.predictor = None
        self.ui_errors.clear()
        self.workspace.image_workspace.set_project(project)
        self.workspace.training_view.set_project(project)
        self.media.set_project(project)
        self.restore_workspace(project)
        self.restoring = False
        self.dirty = False
        self.set_save_indicator("Gespeichert", "saved")
        self.shell.setCurrentIndex(PROJECT)
        self.remember_project()
        self.update_title()
        self.status.setText("Projekt geöffnet")
        self.update_overview()
        self.update_navigation()
        return True

    def restore_workspace(self, project):
        state = project.data["state"]
        workspace = state.get("workspace")
        if workspace is None:
            workspace = self.migrate_workspace_state(project)
        if "models" not in workspace:
            selections = [project.selected(role) for role in VIEWPORT_ROLES]
            workspace = {
                **workspace,
                "models": [record["path"] if record else None for record in selections],
            }
        self.workspace.restore(workspace, project.resolve)

    def migrate_workspace_state(self, project):
        """Ansichtszustand aus Projekten vor Einführung von `state.workspace` ableiten."""
        state = project.data["state"]
        base = project.selected("training")
        result = project.selected("recognition")
        is_result = result and result.get("kind") == "training"
        images = state.get("test_images", [])
        index = min(max(state.get("test_index", 0), 0), max(len(images) - 1, 0))
        image = images[index] if images else None
        parameters = {}
        for key, old_key, multiplier in (
            ("epochs", "epochs", 1),
            ("imgsz", "image_size", 32),
            ("batch", "batch", 1),
            ("val_fraction", "val_fraction", 0.01),
        ):
            if old_key in state:
                row = self.workspace.training_view.parameters.rows[key]
                value = round(state[old_key] / multiplier)
                value = max(row.slider.minimum(), min(row.slider.maximum(), value))
                parameters[key] = {"custom": True, "slider": value}
        return {
            "images": [image, state.get("compare_image") or image, image],
            "training": {
                "model": base["path"] if base else None,
                "images": state.get("image_folder") or None,
                "annotations": state.get("annotations", []),
                "custom": bool(state.get("classes", "")),
                "class_text": state.get("classes", ""),
                "parameters": parameters,
                "last_model": result["path"] if is_result else None,
                "last_run_dir": project.ref(project.resolve(result["path"]).parent.parent)
                if is_result
                else None,
            },
        }

    def update_title(self):
        name = self.project.data["name"] if self.project else ""
        self.setWindowTitle(
            f"{name or 'Unbenannt'} · KI-Werkstatt" if self.project else "KI-Werkstatt"
        )

    def set_save_indicator(self, text, state):
        self.saved_label.setText(text)
        self.saved_label.setProperty("state", state)
        self.saved_label.style().unpolish(self.saved_label)
        self.saved_label.style().polish(self.saved_label)

    def update_overview(self):
        """Kurze Projektübersicht rechts in der Statusleiste."""
        project = self.project
        if not project:
            self.overview.setText("")
            return
        media = project.data.get("media", [])
        labeled = sum(1 for item in media if item.get("annotation", {}).get("state") == "labeled")
        classes = len(project.data.get("annotation_classes", []))
        models = len(project.data.get("models", []))
        parts = [f"{labeled} / {len(media)} beschriftet"]
        parts.append(f"{classes} {'Klasse' if classes == 1 else 'Klassen'}")
        parts.append(f"{models} {'Modell' if models == 1 else 'Modelle'}")
        self.overview.setText(" · ".join(parts))

    def mark_dirty(self, *_):
        self.update_overview()
        if self.restoring or not self.project:
            return
        self.dirty = True
        self.set_save_indicator("Ungespeichert", "dirty")
        self.save_now.show()
        self.save_timer.start()

    def save_project(self):
        if not self.project:
            return True
        self.save_timer.stop()
        project = self.project
        if not project.data["name"].strip():
            self.set_save_indicator("Projektname fehlt", "error")
            self.dirty = True
            return False
        project.data["state"]["workspace"] = self.workspace.serialize(project.ref)
        try:
            project.save()
        except OSError as exc:
            self.dirty = True
            self.set_save_indicator("Speichern fehlgeschlagen", "error")
            self.status.setText(
                f"Projekt konnte nicht gespeichert werden: {exc}. "
                "Änderungen bleiben im Fenster. Erneut ‚Speichern‘ wählen."
            )
            self.save_now.show()
            return False
        self.dirty = False
        self.set_save_indicator("Gespeichert", "saved")
        self.save_now.hide()
        self.update_title()
        return True

    def close_project(self):
        if self.busy() or not self.save_project():
            return
        self.restoring = True
        self.project = None
        self.media.set_project(None)
        self.workspace.image_workspace.set_project(None)
        self.workspace.training_view.set_project(None)
        self.workspace.restore({}, Path)
        self.dirty = False
        self.shell.setCurrentIndex(HOME)
        self.restoring = False
        self.refresh_recent()
        self.update_title()
        self.update_navigation()
        self.status.setText("Kein Projekt geöffnet")
        self.update_overview()

    def go_home(self):
        if self.busy() or not self.save_project():
            return
        if self.project:
            self.remember_project()
        self.refresh_recent()
        self.show_home_section("recent")
        self.shell.setCurrentIndex(HOME)

    # Erkennung -----------------------------------------------------------------

    def get_predictor(self, model_path):
        if self.predictor is None or self.predictor.path != model_path.resolve():
            self.predictor = Predictor(model_path)
        return self.predictor

    def run_viewport_prediction(self, viewport):
        if self.busy():
            return
        source, model = viewport.image_path, viewport.model_path
        revision = viewport.revision

        def failed(message):
            if viewport.revision == revision:
                viewport.clear_prediction()
                viewport.error.setText(message)
                viewport.error.show()
            self.status.setText(f"{viewport.title} · Erkennung fehlgeschlagen: {message}")

        try:
            if not source or not source.is_file():
                raise ValueError("Bitte ein vorhandenes Bild über das Bildsymbol auswählen.")
            if not usable_model(model):
                raise ValueError("Bitte ein vorhandenes .pt-Modell über Settings auswählen.")
        except (OSError, ValueError) as exc:
            failed(str(exc))
            if source and source.is_file():
                viewport.open_settings()
            else:
                viewport.change_image_button.setFocus()
            self.update_workspace_actions()
            return
        viewport.clear_prediction()
        project = self.project
        # Einmal mit niedriger Untergrenze erkennen; der Regler filtert danach ohne Neuberechnung.
        floor = min(MIN_CONFIDENCE, viewport.confidence())

        def predict():
            return self.get_predictor(model).predict(str(source), floor)

        def done(result):
            if viewport.revision != revision or self.project is not project:
                self.status.setText("Erkennung verworfen · Bild oder Modell wurde geändert")
                return
            viewport.prediction = {"result": result, "model": model, "source": source}
            self.render_viewport_prediction(viewport)
            if record := self.model_record(model):
                record["classes"] = list(result.names.values())
                if not self.save_project():
                    return

        self.start_job(
            f"{viewport.title} · {model.name} wird geladen und Bild erkannt …",
            predict,
            done,
            on_error=failed,
        )

    # Menübefehle ---------------------------------------------------------------

    def open_current_image(self):
        viewport = self.workspace.active_image_view() or self.workspace.viewports[0]
        if viewport.choose_image() and self.workspace.view_stack.currentIndex() in (
            self.workspace.TRAINING,
            self.workspace.IMAGES,
        ):
            self.workspace.view_stack.setCurrentIndex(self.workspace.SINGLE)

    def image_view_action(self, action):
        if viewport := self.workspace.active_image_view():
            if action == "fit":
                viewport.preview.fit_image()
            else:
                viewport.preview.zoom(1.2 if action == "in" else 1 / 1.2)

    def open_training_folder(self):
        self.reveal(self.workspace.training_view.last_run_dir)

    def save_terminal_log(self):
        view = self.workspace.training_view
        initial = (view.last_run_dir or OUTPUT) / "terminal.txt"
        path, _ = QFileDialog.getSaveFileName(
            self, "Terminalprotokoll speichern", str(initial), "Textdatei (*.txt)"
        )
        if not path:
            return
        target = Path(path)
        temporary = target.with_name(f".{target.name}-{uuid4().hex}.tmp")
        try:
            temporary.write_text(view.terminal.toPlainText() + "\n", encoding="utf-8")
            os.replace(temporary, target)
            self.status.setText(f"Terminalprotokoll gespeichert: {path}")
        except OSError as exc:
            self.show_error(f"Protokoll konnte nicht gespeichert werden: {exc}")
        finally:
            temporary.unlink(missing_ok=True)

    # Qt-Ereignisse -------------------------------------------------------------

    def changeEvent(self, event):
        super().changeEvent(event)
        if (
            event.type() == event.Type.ActivationChange
            and self.isActiveWindow()
            and hasattr(self, "media")
            and self.project
        ):
            self.media.request_scan()

    def expected_boxes(self, source):
        """Eigene Beschriftung des Bildes als [(Name, Farbe, Rechteck)], sonst leer."""
        if not self.project:
            return []
        record = next(
            (
                item
                for item in self.project.data.get("media", [])
                if self.project.media_path(item) == Path(source)
            ),
            None,
        )
        document = self.project.data.get("annotations", {}).get(record["id"]) if record else None
        if not document:
            return []
        classes = {cls["id"]: cls for cls in self.project.data.get("annotation_classes", [])}
        return [
            (classes[box["class_id"]]["name"], classes[box["class_id"]]["color"], box["rect"])
            for box in document["boxes"]
            if box["class_id"] in classes
        ]

    def training_origin(self, model, source):
        """Hinweis, ob das Bild im Datensatz des Modells lag (Training oder Validierung)."""
        if not self.project or not (record := self.model_record(model)):
            return None
        runs = {entry["path"]: entry for entry in self.project.data.get("runs", [])}
        run = runs.get(record.get("source"))
        if not run or not run.get("dataset"):
            return None
        manifest = self.project.resolve(run["dataset"]).parent / "manifest.json"
        try:
            splits = json.loads(manifest.read_text(encoding="utf-8"))["splits"]
            digest = hashlib.sha256(Path(source).read_bytes()).hexdigest()
        except (OSError, ValueError, KeyError):
            return None
        for split, items in splits.items():
            if any(item.get("sha256") == digest for item in items):
                return {"train": "im Training gesehen", "val": "Validierungsbild"}.get(split)
        return None

    def check_test_images(self):
        """Das zuletzt trainierte Modell auf alle Testbilder anwenden: Soll gegen Ist."""
        view = self.workspace.training_view
        model = view.last_model
        if not self.project or not model or not Path(model).is_file():
            return
        snapshot = project_training_snapshot(self.project)
        samples, classes = snapshot["test"], snapshot["classes"]
        if not samples:
            view.append_log("\nKeine beschrifteten Testbilder vorhanden.")
            return
        confidence = TEST_CONFIDENCE

        def run():
            predictor = self.get_predictor(Path(model))
            return evaluate_tests(predictor.predict, samples, classes, confidence)

        def done(results):
            correct = sum(item["correct"] for item in results)
            lines = [
                f"\nTestbilder ({Path(model).name}, ab 25 %): {correct} von {len(results)} richtig"
            ]
            for item in results:
                mark = "✓" if item["correct"] else "✕"
                lines.append(f"  {mark} {Path(item['image']).name}: {item['reason']}")
            view.append_log("\n".join(lines))
            self.status.setText(f"Testbilder: {correct} von {len(results)} richtig erkannt")

        self.start_job("Testbilder werden geprüft …", run, done)

    def render_viewport_prediction(self, viewport):
        """Erkennungen ab der eingestellten Trefferschwelle zeichnen."""
        prediction = viewport.prediction
        if prediction is None:
            return
        result = prediction["result"]
        confidence = viewport.confidence()
        if result.boxes is not None and len(result.boxes):
            result = result[result.boxes.conf >= confidence]
        found = detections(result)
        pixmap = array_pixmap(result.plot())
        expected = self.expected_boxes(prediction["source"])
        viewport.overlay_button.setEnabled(bool(expected))
        if viewport.overlay_button.isChecked() and expected:
            draw_expected(pixmap, expected)
        viewport.show_prediction(
            {**prediction, "confidence": confidence, "detections": found},
            pixmap,
        )
        model = prediction["model"]
        origin = self.training_origin(model, prediction["source"])
        viewport.origin_label.setText(origin or "")
        viewport.origin_label.setToolTip(
            "Bilder aus dem Training kennt das Modell schon; aussagekräftig sind neue Bilder, "
            "Validierungs- und Testbilder."
        )
        viewport.origin_label.setVisible(bool(origin))
        noun = "Objekt" if len(found) == 1 else "Objekte"
        self.status.setText(
            f"{viewport.title} · {len(found)} {noun} ab {round(confidence * 100)} % erkannt"
            f" · {model.name}" + (f" · {origin}" if origin else "")
        )

    def closeEvent(self, event):
        if self.busy() or (self.setup_wizard and self.setup_wizard.worker):
            self.status.setText(
                "Bitte den Vorgang abwarten oder das Fine-Tuning abbrechen, bevor du "
                "das Fenster schließt."
            )
            event.ignore()
        elif (
            not self.media.shutdown() or not self.workspace.image_workspace.gallery_list.shutdown()
        ):
            self.status.setText("Die Projektmedien werden noch gelesen. Bitte erneut schließen.")
            event.ignore()
        elif self.save_project():
            event.accept()
        else:
            self.status.setText(
                "Projekt noch nicht gespeichert. Korrigiere den Fehler und wähle "
                "‚Speichern‘ vor dem Schließen."
            )
            event.ignore()


def main(*, smoke_test=False):
    for variable in ("QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QPA_FONTDIR"):
        if "cv2" in os.environ.get(variable, ""):
            os.environ.pop(variable)
    app = QApplication(sys.argv)
    app.setApplicationName("KI-Werkstatt")
    apply_theme(app)
    window = MainWindow()
    window.show()
    if smoke_test:
        QTimer.singleShot(250, window.close)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
