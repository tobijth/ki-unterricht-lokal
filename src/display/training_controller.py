"""Trainingsläufe der Arbeitsfläche starten, zuordnen und abschließen."""

from pathlib import Path

from PySide6.QtWidgets import QApplication

from display.training import WorkspaceTrainingProcess
from ki_local.paths import OUTPUT
from ki_local.project import now


class WorkspaceTrainingController:
    def start_workspace_training(self):
        view = self.workspace.training_view
        if self.busy():
            view.append_log("Bitte die laufende Berechnung abwarten oder abbrechen.")
            return
        try:
            request = view.training_request()
            if self.is_training_result(request["model"]):
                raise ValueError("Bitte ein Ausgangsmodell für das Training auswählen.")
        except (OSError, ValueError, UnicodeError) as exc:
            view.append_log(f"Training kann nicht starten: {exc}")
            self.status.setText("Training: Eingaben prüfen")
            return
        if self.project and not self.save_project():
            view.append_log("Projekt konnte nicht gespeichert werden. Bitte Speicherort prüfen.")
            return
        project = self.project
        output = project.folder / "training" if project else OUTPUT / "training"
        dataset_output = project.folder / "datasets" if project else OUTPUT / "dataset"
        controller = WorkspaceTrainingProcess(self, output=output, model_name=request["model_name"])
        view.last_run_dir = controller.run_dir
        view.show_result()
        record = (
            project.record(
                "runs",
                controller.run_dir,
                name=controller.name,
                model_name=request["model_name"],
                status="preparing",
                source_model=project.ref(request["model"]),
                classes=request["classes"],
                **request["parameters"],
            )
            if project
            else None
        )
        self.workspace_training_context = (project, request, record)
        self.workspace_training = self.training = controller
        controller.log.connect(view.append_log)
        controller.progress.connect(self.workspace_training_event)
        controller.succeeded.connect(
            lambda path: self.finish_workspace_training("complete", path=Path(path))
        )
        controller.failed.connect(
            lambda message: self.finish_workspace_training("failed", message=message)
        )
        controller.cancelled.connect(lambda: self.finish_workspace_training("cancelled"))
        view.terminal.clear()
        view.append_log(f"Trainingslauf: {controller.name}")
        if request["model_name"]:
            view.append_log(f"Modellname: {request['model_name']}")
        view.append_log(f"Ausgangsmodell: {request['model']}")
        if request.get("source") == "project":
            data = request["project_data"]
            view.append_log(
                f"Projektdaten: {len(data['samples'])} beschriftete Bilder · "
                f"{data['unlabeled']} offene Bilder ausgelassen"
            )
        view.append_log(f"Klassen: {', '.join(request['classes'])}")
        values = request["parameters"]
        view.append_log(
            f"{values['epochs']} Epochen · {values['imgsz']} px · Batch {values['batch']} · "
            f"Validierung {values['val_fraction']:.0%}"
        )
        view.append_log(
            f"Optimierer: {values['optimizer']} · "
            f"Lernrate: {values.get('lr0', 'automatisch')} · "
            f"Stopp nach: {values['patience']} Epochen ohne Verbesserung (0 = aus)"
        )
        view.append_log(
            f"Zufallsstartwert: {values['seed']} · Drehung: ±{values['degrees']}° · "
            f"Horizontale Spiegelung: {values['fliplr']:.0%}"
        )
        view.set_running(True)
        view.begin_progress(values["epochs"])
        self.set_busy(True)
        self.status.setText("Training: Daten werden vorbereitet …")
        if project:
            self.save_project()
        controller.start(request, dataset_output)

    def workspace_training_event(self, event):
        if not self.workspace_training:
            return
        view = self.workspace.training_view
        project, request, record = self.workspace_training_context
        phase = event.get("phase")
        view.update_progress(event)
        self.update_workspace_actions()
        if phase == "dataset" and project:
            try:
                data = project.record(
                    "datasets",
                    event["data"],
                    name=Path(event["data"]).parent.name,
                    reviewed=False,
                    classes=event["classes"],
                    counts=event["counts"],
                )
                project.data["selection"]["dataset"] = data["id"]
                record["dataset"] = project.ref(event["data"])
                model_path = Path(request["model"])
                base = next(
                    (
                        entry
                        for entry in project.data["models"]
                        if project.resolve(entry["path"]) == model_path
                    ),
                    None,
                )
                if base is None:
                    base = project.import_model(model_path)
                project.data["selection"]["training"] = base["id"]
                view.model_path = project.resolve(base["path"])
                view.model_input.set_paths([view.model_path])
                self.save_project()
            except (OSError, ValueError) as exc:
                view.append_log(f"Projektzuordnung konnte nicht gespeichert werden: {exc}")
        elif phase == "started":
            if record:
                record["status"] = "running"
                self.save_project()
            view.append_log(f"Training gestartet · {event['epochs']} Epochen")
            self.status.setText("Training läuft")
        elif phase == "epoch":
            text = f"Epoche {event['epoch']} / {event['epochs']}"
            view.append_log(text)
            self.status.setText(text)

    def finish_workspace_training(self, state, *, path=None, message=""):
        controller = self.workspace_training
        if controller is None:
            return
        view = self.workspace.training_view
        project, request, record = self.workspace_training_context
        if record:
            record.update(status=state, finished_at=now())
            if path:
                record["model"] = project.ref(path)
            if message:
                record["error"] = message
        if state == "complete":
            view.last_model = path
            view.append_log(f"\nTraining abgeschlossen. Modell gespeichert:\n{path}")
            if project:
                result = project.record(
                    "models",
                    path,
                    name=request["model_name"] or f"Fine-Tuning · {controller.name}",
                    kind="training",
                    source=project.ref(controller.run_dir),
                    classes=request["classes"],
                )
                selection = project.data["selection"]
                selection["compare_left"] = selection.get("training")
                selection["compare_right"] = result["id"]
                selection["recognition"] = result["id"]
                view.append_log("Das fertige Modell ist in der Modellverwaltung ausgewählt.")
        elif state == "cancelled":
            view.append_log(
                "\nTraining abgebrochen. Ein unvollständiges Modell wird nicht ausgewählt."
            )
        else:
            view.append_log(f"\n{message}")
        self.workspace_training = None
        self.workspace_training_context = None
        self.finish_training()
        view.set_running(False)
        view.finish_progress(state)
        self.update_workspace_actions()
        if project and not self.save_project():
            view.append_log(
                "Projektzuordnung konnte nicht gespeichert werden. Dateien bleiben erhalten."
            )
        view.show_result()
        if not self.isActiveWindow():
            # Taskleiste blinkt bzw. Dock-Symbol hüpft, bis das Fenster wieder aktiv ist.
            QApplication.alert(self)
        self.status.setText(
            {
                "complete": "Training abgeschlossen · Modell gespeichert",
                "cancelled": "Training abgebrochen",
                "failed": "Training fehlgeschlagen · Hinweise im Terminal",
            }[state]
        )

    def finish_training(self):
        training, self.training = self.training, None
        self.set_busy(False)
        if training:
            training.deleteLater()

    def cancel_training(self):
        if not self.training:
            return
        if self.workspace_training:
            self.workspace.training_view.set_cancelling()
        self.status.setText("Training wird abgebrochen …")
        self.training.cancel()
