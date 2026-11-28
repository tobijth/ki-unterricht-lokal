"""Kleines versioniertes Projektformat; Originaldateien werden niemals verschoben."""

import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from ki_local.annotations import validate_annotations

# Feld früherer Versionen; bleibt für das Dateiformat erhalten, steuert aber nichts mehr.
WORKFLOWS = {"try", "use", "train", "improve"}


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def atomic_json(path, data):
    temporary = path.with_name(f".{path.name}-{uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def copy_file_atomic(source, target):
    """Eine unvollständige Modellkopie nie unter dem endgültigen Dateinamen anbieten."""
    temporary = target.with_name(f".{target.name}-{uuid4().hex}.tmp")
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def validate_workspace_state(value):
    """Optionale Angaben der gemeinsamen Oberfläche vor dem Wiederherstellen prüfen."""
    if not isinstance(value, dict):
        raise ValueError("Ungültige Workspace-Angaben.")
    for key, maximum in (("view", 3), ("active_viewport", 2)):
        if key in value and (type(value[key]) is not int or not 0 <= value[key] <= maximum):
            raise ValueError(f"Ungültige Workspace-Auswahl: {key}.")
    if "image_workspace" in value:
        image_workspace = value["image_workspace"]
        if not isinstance(image_workspace, dict):
            raise ValueError("Ungültige Bildworkspace-Angaben.")
        sizes = image_workspace.get("splitter", [220, 480, 480])
        if (
            not isinstance(sizes, list)
            or len(sizes) != 3
            or any(type(size) is not int or size <= 0 for size in sizes)
        ):
            raise ValueError("Ungültige Bildworkspace-Anordnung.")
        sections = image_workspace.get("sections", [True, True])
        if (
            not isinstance(sections, list)
            or len(sections) != 2
            or any(type(expanded) is not bool for expanded in sections)
        ):
            raise ValueError("Ungültige Bildworkspace-Kategorien.")
        gallery = image_workspace.get("gallery_ids", [])
        if (
            not isinstance(gallery, list)
            or any(not isinstance(identifier, str) for identifier in gallery)
            or len(set(gallery)) != len(gallery)
        ):
            raise ValueError("Ungültige Galeriebilder.")
        selected = image_workspace.get("selected_image")
        if selected is not None and (not isinstance(selected, str) or selected not in gallery):
            raise ValueError("Ungültige Galerieauswahl.")
        expanded = image_workspace.get("expanded_media_folders", [])
        if not isinstance(expanded, list) or any(not isinstance(key, str) for key in expanded):
            raise ValueError("Ungültige Ordneransicht.")
        active_class = image_workspace.get("active_annotation_class")
        if active_class is not None and not isinstance(active_class, str):
            raise ValueError("Ungültige Klassenauswahl.")
        annotation_splitter = image_workspace.get("annotation_splitter", [480, 200])
        if (
            not isinstance(annotation_splitter, list)
            or len(annotation_splitter) != 2
            or any(type(size) is not int or size <= 0 for size in annotation_splitter)
        ):
            raise ValueError("Ungültige Ebenenaufteilung.")
    images = value.get("images", [None] * 3)
    if (
        not isinstance(images, list)
        or len(images) != 3
        or any(item is not None and not isinstance(item, str) for item in images)
    ):
        raise ValueError("Ungültige Workspace-Bildpfade.")
    models = value.get("models", [None] * 3)
    if (
        not isinstance(models, list)
        or len(models) != 3
        or any(item is not None and not isinstance(item, str) for item in models)
    ):
        raise ValueError("Ungültige Workspace-Modellpfade.")
    training = value.get("training", {})
    if not isinstance(training, dict):
        raise ValueError("Ungültige Workspace-Trainingseingaben.")
    for key in ("use_project_data", "project_data_expanded"):
        if type(training.get(key, True)) is not bool:
            raise ValueError("Ungültige Trainingsdatenquelle oder Kategorienansicht.")
    for key in ("model", "images", "class_file", "last_model", "last_run_dir"):
        if training.get(key) is not None and not isinstance(training[key], str):
            raise ValueError(f"Ungültiger Workspace-Pfad: {key}.")
    annotations = training.get("annotations", [])
    if not isinstance(annotations, list) or any(not isinstance(item, str) for item in annotations):
        raise ValueError("Ungültige Workspace-Beschriftungen.")
    if type(training.get("custom", False)) is not bool or not isinstance(
        training.get("class_text", ""), str
    ):
        raise ValueError("Ungültige Workspace-Klassenliste.")
    sections = training.get("sections", [True] * 5)
    if (
        not isinstance(sections, list)
        or len(sections) not in (5, 6)
        or any(type(item) is not bool for item in sections)
    ):
        raise ValueError("Ungültige Workspace-Kategorien.")
    sizes = training.get("splitter", [640, 320])
    if (
        not isinstance(sizes, list)
        or len(sizes) != 2
        or any(type(item) is not int or item < 0 for item in sizes)
    ):
        raise ValueError("Ungültige Workspace-Anordnung.")
    parameters = training.get("parameters", {})
    if not isinstance(parameters, dict):
        raise ValueError("Ungültige Workspace-Trainingsparameter.")
    for key, lower, upper in (
        ("epochs", 1, 500),
        ("imgsz", 2, 64),
        ("batch", 1, 128),
        ("val_fraction", 1, 50),
    ):
        if key not in parameters:
            continue
        row = parameters[key]
        if (
            not isinstance(row, dict)
            or type(row.get("custom")) is not bool
            or type(row.get("slider")) is not int
            or not lower <= row["slider"] <= upper
        ):
            raise ValueError(f"Ungültiger Workspace-Parameter: {key}.")


class Project:
    def __init__(self, folder, data, filename="project.json"):
        self.folder = Path(folder).resolve()
        self.data = data
        self.file_path = self.folder / filename

    @classmethod
    def create(cls, folder, name, workflow="try", description="", *, filename="project.json"):
        if not name.strip() or workflow not in WORKFLOWS:
            raise ValueError("Projektname und gültigen Arbeitsablauf angeben.")
        if Path(filename).name != filename or not filename.endswith(".json"):
            raise ValueError("Ungültiger Name der Projektdatei.")
        folder = Path(folder).expanduser().resolve()
        # Auch ein bestehender leerer Ordner ist erlaubt; nie fremde Dateien überschreiben.
        if folder.exists() and any(folder.iterdir()):
            raise ValueError("Bitte einen neuen oder leeren Projektordner wählen.")
        folder.mkdir(parents=True, exist_ok=True)
        stamp = now()
        project = cls(
            folder,
            {
                "version": 1,
                "name": name.strip(),
                "description": description,
                "created_at": stamp,
                "modified_at": stamp,
                "workflow": workflow,
                "learning_goal": "",
                "models": [],
                "datasets": [],
                "runs": [],
                "results": [],
                "media": [],
                "media_roots": [],
                "annotation_classes": [],
                "annotations": {},
                "selection": {},
                "state": {},
            },
            filename,
        )
        for name in ("images", "models", "datasets", "training", "results"):
            (folder / name).mkdir()
        project.save()
        return project

    @classmethod
    def open(cls, path):
        path = Path(path).expanduser().resolve()
        if path.is_dir():
            legacy = path / "project.json"
            candidates = sorted(path.glob("*.ki.json"))
            if legacy.is_file():
                path = legacy
            elif len(candidates) == 1:
                path = candidates[0]
            else:
                raise ValueError("Projekt konnte nicht geöffnet werden: Projektdatei auswählen.")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") != 1:
                raise ValueError("Unbekanntes Projektformat (erwartet: Version 1).")
            if data.get("workflow") not in WORKFLOWS or not isinstance(data.get("name"), str):
                raise ValueError("Projektname oder Arbeitsablauf fehlt.")
            for key in ("models", "datasets", "runs", "results"):
                records = data.get(key)
                if not isinstance(records, list) or any(
                    not isinstance(record, dict)
                    or not isinstance(record.get("id"), str)
                    or not isinstance(record.get("path"), str)
                    for record in records
                ):
                    raise ValueError(f"Ungültige Einträge in {key}.")
            if not all(isinstance(data.get(key), dict) for key in ("selection", "state")):
                raise ValueError("Ungültiger Bearbeitungsstand.")
            for key in ("created_at", "modified_at"):
                if not isinstance(data.get(key), str):
                    raise ValueError(f"Projektangabe {key} fehlt.")
            for key in ("description", "learning_goal"):
                if not isinstance(data.get(key, ""), str):
                    raise ValueError(f"Ungültige Projektangabe {key}.")
            state = data["state"]
            if "workspace" in state:
                validate_workspace_state(state["workspace"])
            if "model_setup" in state:
                setup = state["model_setup"]
                if (
                    not isinstance(setup, dict)
                    or type(setup.get("completed")) is not bool
                    or not isinstance(setup.get("model_ids", []), list)
                    or any(not isinstance(value, str) for value in setup.get("model_ids", []))
                    or not isinstance(setup.get("catalog", []), list)
                    or any(not isinstance(value, str) for value in setup.get("catalog", []))
                    or (
                        setup.get("default_model_id") is not None
                        and not isinstance(setup["default_model_id"], str)
                    )
                ):
                    raise ValueError("Ungültige Modelleinrichtung.")
            if "task_configured" in state and not isinstance(state["task_configured"], bool):
                raise ValueError("Ungültige Aufgabenwahl.")
            for key in ("annotations", "test_images"):
                if not isinstance(state.get(key, []), list) or any(
                    not isinstance(value, str) for value in state.get(key, [])
                ):
                    raise ValueError(f"Ungültige Dateiliste {key}.")
            for key in (
                "confidence",
                "compare_confidence",
                "epochs",
                "image_size",
                "batch",
                "test_index",
            ):
                if key in state and not isinstance(state[key], int):
                    raise ValueError(f"Ungültige Einstellung {key}.")
            if "val_fraction" in state and not isinstance(state["val_fraction"], (int, float)):
                raise ValueError("Ungültiger Validierungsanteil.")
            for key in ("classes", "image_folder"):
                if key in state and not isinstance(state[key], str):
                    raise ValueError(f"Ungültige Angabe {key}.")
            if state.get("compare_image") is not None and not isinstance(
                state["compare_image"], str
            ):
                raise ValueError("Ungültiger Vergleichsbildpfad.")
            media = data.get("media", [])
            roots = data.get("media_roots", [])
            if not isinstance(roots, list) or any(
                not isinstance(root, dict)
                or not isinstance(root.get("id"), str)
                or not isinstance(root.get("path"), str)
                or not root["path"]
                or (not Path(root["path"]).is_absolute() and ".." in Path(root["path"]).parts)
                for root in roots
            ):
                raise ValueError("Ungültige Medienordner.")
            root_ids = {root["id"] for root in roots}
            if len(root_ids) != len(roots):
                raise ValueError("Doppelte Medienordner-IDs.")
            if not isinstance(media, list) or any(
                not isinstance(item, dict)
                or not isinstance(item.get("id"), str)
                or not isinstance(item.get("path"), str)
                or Path(item["path"]).is_absolute()
                or ".." in Path(item["path"]).parts
                or (item.get("root_id") is not None and item["root_id"] not in root_ids)
                for item in media
            ):
                raise ValueError("Ungültige Projektmedien.")
            validate_annotations(data)
            return cls(path.parent, data, path.name)
        except (OSError, ValueError, TypeError) as exc:
            raise ValueError(f"Projekt konnte nicht geöffnet werden: {exc}") from exc

    def save(self):
        self.data["modified_at"] = now()
        atomic_json(self.file_path, self.data)

    def ref(self, path):
        path = Path(path).expanduser().resolve()
        try:
            return path.relative_to(self.folder).as_posix()
        except ValueError:
            return str(path)

    def resolve(self, reference):
        path = Path(reference)
        return path if path.is_absolute() else self.folder / path

    def media_path(self, record):
        root_id = record.get("root_id")
        if root_id is None:
            return self.resolve(record["path"])
        root = next(
            (item for item in self.data.get("media_roots", []) if item["id"] == root_id), None
        )
        if root is None:
            raise ValueError("Verknüpfter Medienordner fehlt im Projekt.")
        return self.resolve(root["path"]) / record["path"]

    def record(self, collection, path, **metadata):
        ref = self.ref(path)
        for record in self.data[collection]:
            if record["path"] == ref:
                record.update(metadata)
                return record
        record = {"id": uuid4().hex, "path": ref, "added_at": now(), **metadata}
        self.data[collection].append(record)
        return record

    def import_model(self, source, source_url=None):
        source = Path(source).expanduser().resolve()
        if not source.is_file() or source.suffix.lower() != ".pt":
            raise ValueError("Bitte eine vorhandene .pt-Datei auswählen.")
        target = self.folder / "models" / source.name
        if source != target.resolve():
            if target.exists():
                target = target.with_name(f"{target.stem}-{uuid4().hex[:6]}.pt")
            copy_file_atomic(source, target)
        return self.record(
            "models",
            target,
            name=target.name,
            source=source_url or str(source),
            kind="download" if source_url else "import",
            classes=None,
        )

    def selected(self, role, collection="models"):
        identifier = self.data["selection"].get(role)
        return next((r for r in self.data[collection] if r["id"] == identifier), None)

    def available(self, role, collection="models"):
        record = self.selected(role, collection)
        return bool(record and self.resolve(record["path"]).is_file())
