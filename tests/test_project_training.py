import json
from copy import deepcopy
from pathlib import Path

import pytest
import yaml
from PIL import Image

import display.app as gui
from data_tools.prepare import prepare_dataset
from data_tools.project_dataset import inspect_project_dataset, project_training_snapshot
from ki_local.annotations import create_class, set_boxes
from ki_local.media import scan_project_media
from ki_local.project import Project
from tests.gui_helpers import wait_until
from yolo_models.finetune import finetune
from yolo_models.runs import model_display_name, write_run_status
from yolo_models.train import validate_training_data


@pytest.fixture
def labeled_project(tmp_path):
    project = Project.create(tmp_path / "project", "Projekttraining", "train")
    source = tmp_path / "Fotos"
    for index, name in enumerate(("a/foto.png", "b/foto.png", "c/foto.png")):
        image = source / name
        image.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (40, 30), (index * 50, 25, 70)).save(image)
    Image.new("RGB", (40, 30), "white").save(project.folder / "images" / "offen.png")
    project.data["media_roots"] = [{"id": "source", "path": str(source), "name": "Fotos"}]
    scan = scan_project_media(project.folder, project.data["media_roots"])
    classes = [create_class(project, name)[0] for name in ("Amphora", "Henkel")]
    for index, entry in enumerate(scan["entries"]):
        record = {"id": str(index), **entry}
        project.data["media"].append(record)
        if record["root_id"]:
            set_boxes(
                project,
                record["id"],
                [
                    {
                        "id": f"box-{index}",
                        "class_id": classes[index % 2]["id"],
                        "rect": [0.1, 0.2, 0.3, 0.4],
                        "visible": index != 1,
                    }
                ],
            )
    model = tmp_path / "source.pt"
    model.write_bytes(b"model")
    record = project.import_model(model)
    project.data["selection"]["training"] = record["id"]
    project.save()
    return project


def test_project_export_includes_hidden_layers_and_linked_sources_with_same_filenames(
    labeled_project, tmp_path
):
    project = labeled_project
    originals = {
        project.media_path(r): project.media_path(r).read_bytes() for r in project.data["media"]
    }
    snapshot = project_training_snapshot(project)
    assert snapshot["classes"] == ["Amphora", "Henkel"]
    assert len(snapshot["samples"]) == 3 and snapshot["unlabeled"] == 1
    inspection = inspect_project_dataset(snapshot)
    assert sum(inspection.counts.values()) == 3  # Hidden rectangle remains a training label.
    assert inspection.samples[0].label == "1 0.2500000000 0.4000000000 0.3000000000 0.4000000000\n"
    data = prepare_dataset(inspection, tmp_path / "export")
    assert len(list((data.parent / "images").rglob("*.png"))) == 3
    assert len({p.name for p in (data.parent / "images").rglob("*.png")}) == 3
    assert len(list((data.parent / "labels").rglob("*.txt"))) == 3
    validate_training_data(data)
    assert all(path.read_bytes() == raw for path, raw in originals.items())


def test_project_labels_override_legacy_and_empty_document_is_not_background(labeled_project):
    project = labeled_project
    record = next(r for r in project.data["media"] if r["root_id"])
    record["annotation"] = {
        "state": "labeled",
        "boxes": 1,
        "rectangles": [{"class_index": 99, "rect": [0.1, 0.1, 0.2, 0.2]}],
    }
    snapshot = project_training_snapshot(project)
    assert "Klasse 99" not in snapshot["classes"]
    set_boxes(project, record["id"], [])
    snapshot = project_training_snapshot(project)
    assert snapshot["unlabeled"] == 2 and len(snapshot["samples"]) == 2
    with pytest.raises(ValueError, match="Mindestens drei"):
        inspect_project_dataset(snapshot)


def test_project_export_normalizes_display_rotation_without_changing_original(
    labeled_project, tmp_path
):
    project = labeled_project
    record = next(r for r in project.data["media"] if r["root_id"])
    path = project.media_path(record)
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (40, 30), "red").save(path, exif=exif)
    raw = path.read_bytes()
    inspection = inspect_project_dataset(project_training_snapshot(project))
    sample = next(s for s in inspection.samples if s.image == path)
    assert sample.normalize_orientation
    data = prepare_dataset(inspection, tmp_path / "export")
    exported = next((data.parent / "images").rglob(sample.export_name))
    with Image.open(exported) as image:
        assert image.size == (30, 40)
        assert image.getexif().get(274, 1) == 1
    assert path.read_bytes() == raw


def test_missing_labeled_project_images_block_training(labeled_project):
    project = labeled_project
    record = next(r for r in project.data["media"] if r["root_id"])
    project.media_path(record).unlink()
    snapshot = project_training_snapshot(project)
    assert len(snapshot["missing"]) == 1
    with pytest.raises(ValueError, match="Projektbilder fehlen"):
        inspect_project_dataset(snapshot)


def test_identical_and_reserved_test_images_are_rejected(labeled_project, tmp_path):
    snapshot = project_training_snapshot(labeled_project)
    reserved = tmp_path / "reserved"
    reserved.mkdir()
    source = Path(snapshot["samples"][0]["image"])
    (reserved / source.name).write_bytes(source.read_bytes())
    with pytest.raises(ValueError, match="als Testbild reserviert"):
        inspect_project_dataset(snapshot, [reserved])
    duplicate = deepcopy(snapshot)
    duplicate["samples"][1]["image"] = duplicate["samples"][0]["image"]
    with pytest.raises(ValueError, match="Identische Bilddateien"):
        inspect_project_dataset(duplicate)


def test_finetune_uses_project_snapshot_without_manual_yolo_inputs(
    labeled_project, tmp_path, monkeypatch
):
    import yolo_models.finetune as backend

    project = labeled_project
    snapshot = project_training_snapshot(project)
    calls = []

    def train(data, model, config, values, **kwargs):
        calls.append((data, model, values))
        assert values["seed"] == 123
        assert values["optimizer"] == "SGD" and values["lr0"] == 0.005
        assert values["patience"] == 0 and values["degrees"] == 15 and values["fliplr"] == 0
        assert kwargs["model_name"] == "Vasen – Versuch 1"
        assert json.loads((data.parent / "manifest.json").read_text())["seed"] == 123
        assert yaml.safe_load(data.read_text())["names"] == {0: "Amphora", 1: "Henkel"}
        validate_training_data(data)
        return tmp_path / "best.pt"

    monkeypatch.setattr(backend, "train_model", train)
    events = []
    result = finetune(
        {
            "source": "project",
            "project_data": snapshot,
            "classes": snapshot["classes"],
            "model": str(project.resolve(project.data["models"][0]["path"])),
            "model_name": "Vasen – Versuch 1",
            "parameters": {
                "val_fraction": 0.2,
                "epochs": 1,
                "imgsz": 64,
                "batch": 1,
                "optimizer": "SGD",
                "lr0": 0.005,
                "seed": 123,
                "patience": 0,
                "degrees": 15,
                "fliplr": 0,
            },
        },
        name="test",
        output=tmp_path / "training",
        dataset_output=tmp_path / "datasets",
        on_event=events.append,
    )
    assert result == tmp_path / "best.pt" and len(calls) == 1
    assert [event["phase"] for event in events] == ["checking", "importing", "dataset"]


def test_training_ui_defaults_to_project_and_updates_after_edit(app, labeled_project, tmp_path):
    window = gui.MainWindow()
    try:
        window.activate_project(labeled_project)
        window.show()
        images = window.workspace.image_workspace
        view = window.workspace.training_view
        wait_until(app, lambda: len(images.available_ids) == 4)
        assert view.use_project_data.isChecked()
        assert view.images_input.isHidden() and view.classes_input.isHidden()
        assert "3 beschriftete Bilder" in view.project_images_summary.text()
        request = view.training_request()
        assert request["source"] == "project" and len(request["project_data"]["samples"]) == 3
        identifier = next(r["id"] for r in labeled_project.data["media"] if r["root_id"])
        images.add_gallery([identifier])
        wait_until(app, lambda: images.editor.image_stack.currentIndex() == 1)
        images.editor.add_box(
            [0.5, 0.5, 0.2, 0.2], labeled_project.data["annotation_classes"][0]["id"]
        )
        assert "4 Rechtecke" in view.project_images_summary.text()
        assert (
            sum(
                len(s["label"].splitlines())
                for s in view.training_request()["project_data"]["samples"]
            )
            == 4
        )
        assert window.save_project()
        assert window.load_project(labeled_project.folder)
        assert view.use_project_data.isChecked()
        assert "4 Rechtecke" in view.project_images_summary.text()
    finally:
        window.close()


def test_manual_source_still_works_and_is_restored(app, labeled_project, dataset):
    window = gui.MainWindow()
    try:
        window.activate_project(labeled_project)
        view = window.workspace.training_view
        view.use_project_data.setChecked(False)
        view.image_folder = dataset[0]
        view.annotation_paths = [dataset[1]]
        view.classes_input.custom_checkbox.setChecked(True)
        view.classes_input.editor.setPlainText("\n".join(dataset[2]))
        request = view.training_request()
        assert request["images"] == str(dataset[0])
        assert request["classes"] == dataset[2]
        assert not view.images_input.isHidden() and view.project_summary.isHidden()
        view.use_project_data.setChecked(True)
        assert view.training_request()["source"] == "project"
        view.use_project_data.setChecked(False)
        assert view.training_request()["classes"] == dataset[2]
        view.project_data_section.toggle.setChecked(False)
        assert window.save_project()
        assert window.load_project(labeled_project.folder)
        assert not view.use_project_data.isChecked()
        assert not view.project_data_section.toggle.isChecked()
        assert view.training_request()["classes"] == dataset[2]
    finally:
        window.close()


def test_named_training_settings_survive_reopen_and_publish(app, labeled_project, monkeypatch):
    from display.training import WorkspaceTrainingProcess

    started = []
    opened = []
    monkeypatch.setattr(
        gui.QDesktopServices, "openUrl", lambda url: opened.append(Path(url.toLocalFile())) or True
    )
    monkeypatch.setattr(
        WorkspaceTrainingProcess, "start", lambda self, request, output: started.append(request)
    )
    window = gui.MainWindow()
    try:
        window.activate_project(labeled_project)
        view = window.workspace.training_view
        defaults = view.parameters.values()
        assert not view.run_folder_button.isEnabled()
        view.project_folder_button.click()
        assert opened[-1] == labeled_project.folder
        assert not view.parameters.rows["lr0"].isEnabled()
        assert "lr0" not in view.training_request()["parameters"]
        resolution = view.parameters.rows["imgsz"]
        resolution.checkbox.setChecked(True)
        resolution.editor.setValue(417)
        assert resolution.editor.value() == view.training_request()["parameters"]["imgsz"] == 416
        view.model_name.setText("Vasen – Versuch 1")
        view.parameters.optimizer.setCurrentIndex(view.parameters.optimizer.findData("AdamW"))
        assert view.training_request()["parameters"]["lr0"] == 0.001
        for key, value in {"seed": 123, "patience": 0, "degrees": 15, "fliplr": 0}.items():
            row = view.parameters.rows[key]
            row.checkbox.setChecked(True)
            row.editor.setValue(value)
        assert window.save_project()
        assert window.load_project(labeled_project.folder)
        request = view.training_request()
        assert request["model_name"] == "Vasen – Versuch 1"
        assert request["parameters"]["optimizer"] == "AdamW"
        assert request["parameters"]["seed"] == 123
        assert request["parameters"]["patience"] == request["parameters"]["fliplr"] == 0
        view.left_start_button.click()
        controller = window.workspace_training
        assert started == [request]
        assert not view.left_start_button.isEnabled() and not view.start_button.isEnabled()
        assert view.left_cancel_button.isEnabled() and view.progress_bar.maximum() == 0
        assert not view.parameters.reset_button.isEnabled()
        controller.progress.emit({"phase": "started", "epochs": 15})
        controller.progress.emit({"phase": "epoch", "epoch": 3, "epochs": 15})
        assert view.progress_bar.value() == 3 and view.progress_bar.maximum() == 15
        assert not view.model_name.isEnabled()
        assert controller.run_dir.parent == labeled_project.folder / "training"
        assert controller.name.startswith("Vasen-Versuch-1-")
        other = WorkspaceTrainingProcess(model_name=request["model_name"])
        assert other.name != controller.name
        other.deleteLater()
        model = controller.run_dir / "weights" / "best.pt"
        model.parent.mkdir(parents=True)
        model.write_bytes(b"trained")
        write_run_status(model.parent.parent, "complete", model_name=request["model_name"])
        controller.succeeded.emit(model)
        assert model_display_name(model) == request["model_name"]
        assert window.project.selected("recognition")["name"] == request["model_name"]
        assert (model, request["model_name"]) in window.workspace_models()
        assert view.model_input.choice.findData(model) == -1
        assert window.workspace.viewports[0].available_models == window.workspace_models()
        assert view.model_name.isEnabled()
        assert view.left_start_button.isEnabled() and view.start_button.isEnabled()
        assert not view.left_cancel_button.isEnabled()
        assert view.progress_bar.value() == view.progress_bar.maximum()
        assert "abgeschlossen" in view.progress_status.text()
        view.run_folder_button.click()
        assert opened[-1] == controller.run_dir
        view.parameters.reset_button.click()
        assert view.parameters.values() == defaults
        assert view.model_name.text() == request["model_name"]
        assert window.save_project()
        assert window.load_project(labeled_project.folder)
        assert view.parameters.values() == defaults
        assert window.project.selected("recognition")["name"] == request["model_name"]
        assert window.project.data["runs"][0]["model_name"] == request["model_name"]
    finally:
        window.close()


def test_cancel_progress_handles_late_events_and_new_failed_run(app, labeled_project, monkeypatch):
    from PySide6.QtCore import QTimer

    from display.training import WorkspaceTrainingProcess

    monkeypatch.setattr(WorkspaceTrainingProcess, "start", lambda *_: None)
    monkeypatch.setattr(
        WorkspaceTrainingProcess,
        "cancel",
        lambda self: QTimer.singleShot(0, self.cancelled.emit),
    )
    window = gui.MainWindow()
    try:
        window.activate_project(labeled_project)
        view = window.workspace.training_view
        view.left_start_button.click()
        controller = window.workspace_training
        controller.progress.emit({"phase": "epoch", "epoch": 2, "epochs": 15})
        view.left_cancel_button.click()
        assert not view.cancel_button.isEnabled() and not view.left_cancel_button.isEnabled()
        controller.progress.emit({"phase": "epoch", "epoch": 3, "epochs": 15})
        assert "wird abgebrochen" in view.progress_status.text()
        wait_until(app, lambda: window.workspace_training is None)
        assert "abgebrochen" in view.progress_status.text()
        assert view.progress_bar.value() == 2 and view.progress_bar.maximum() == 15
        view.left_start_button.click()
        assert view.progress_bar.maximum() == 0
        window.workspace_training.failed.emit("Absichtlicher Testfehler")
        assert "fehlgeschlagen" in view.progress_status.text()
        assert view.progress_bar.value() == 0
        assert view.left_start_button.isEnabled() and view.parameters.reset_button.isEnabled()
    finally:
        window.close()
