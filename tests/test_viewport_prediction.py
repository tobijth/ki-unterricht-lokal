from pathlib import Path
from threading import Event

import numpy as np
import pytest
from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from ultralytics.engine.results import Results

import display.app as gui
import display.window_models as window_models
from ki_local.project import Project
from tests.gui_helpers import wait_until


@pytest.fixture
def prediction_window(app, tmp_path, monkeypatch):
    monkeypatch.setattr(window_models, "WEIGHTS", tmp_path / "weights")
    monkeypatch.setattr(window_models, "OUTPUT", tmp_path / "output")
    window = gui.MainWindow()
    source = tmp_path / "source.png"
    Image.new("RGB", (120, 100), "white").save(source)
    model = tmp_path / "model.pt"
    model.write_bytes(b"checkpoint")
    project = Project.create(tmp_path / "project", "Erkennung")
    record = project.import_model(model)
    project.save()
    window.activate_project(project)
    yield window, source, project.resolve(record["path"])
    if window.job:
        window.job.wait(5000)
        wait_until(app, lambda: window.job is None)
    window.save_timer.stop()
    window.close()


def install_predictor(monkeypatch, *, entered=None, release=None, error=None):
    calls = []

    class FakePredictor:
        def __init__(self, path):
            self.path = path.resolve()

        def predict(self, source, confidence):
            calls.append((self.path, source, confidence))
            if entered:
                entered.set()
            if release:
                assert release.wait(5), "Test hat die Erkennung nicht freigegeben"
            if error:
                raise ValueError(error)
            return Results(
                orig_img=np.full((100, 120, 3), 255, dtype=np.uint8),
                path=source,
                names={0: "vase"},
                boxes=np.array([[10, 10, 90, 85, 0.91, 0], [5, 5, 30, 30, 0.15, 0]]),
            )

    monkeypatch.setattr(gui, "Predictor", FakePredictor)
    return calls


@pytest.mark.parametrize("index", [0, 1, 2])
def test_run_uses_each_viewports_model_and_image_and_restores_original(
    app, prediction_window, monkeypatch, index
):
    window, source, model = prediction_window
    opened = []
    monkeypatch.setattr(
        gui.QDesktopServices, "openUrl", lambda url: opened.append(Path(url.toLocalFile())) or True
    )
    calls = install_predictor(monkeypatch)
    panel = window.workspace.viewports[index]
    assert not panel.image_folder_button.isEnabled()
    window.workspace.view_stack.setCurrentIndex(0 if index == 0 else 1)
    panel.open_image(source)
    assert panel.run_button.isEnabled()
    window.select_viewport_model(panel, model)
    panel.image_folder_button.click()
    assert opened[-1] == source.parent
    panel.open_settings()
    panel.model_input.open_folder_button.click()
    assert opened[-1] == model.parent
    panel.settings_window.close()
    assert panel.run_button.isEnabled()
    window.show()
    app.processEvents()
    QTest.mouseClick(panel.run_button, Qt.MouseButton.LeftButton)
    wait_until(app, lambda: window.job is None)
    assert calls == [(model, str(source), 0.05)]
    assert panel.prediction["detections"][0]["class_name"] == "vase"
    assert not panel.error.isVisible()
    assert panel.run_button.isEnabled()
    assert all(other.prediction is None for other in window.workspace.viewports if other != panel)
    assert window.project.data["models"][0]["classes"] == ["vase"]
    # Ab 25 % ist nur der sichere Treffer sichtbar; der Regler filtert ohne Neuberechnung.
    assert len(panel.prediction["detections"]) == 1
    assert "1 Objekt ab 25 % erkannt" in window.status.text()
    panel.threshold.setValue(10)
    assert len(panel.prediction["detections"]) == 2
    assert "2 Objekte ab 10 % erkannt" in window.status.text()
    panel.threshold.setValue(95)
    assert panel.prediction["detections"] == []
    assert len(calls) == 1
    panel.threshold.setValue(25)
    reopened = Project.open(window.project.folder)
    window.activate_project(reopened)
    assert panel.image_path == source
    assert panel.model_path == model
    assert panel.prediction is None


def test_prediction_keeps_gui_responsive_and_discards_result_after_image_change(
    app, prediction_window, monkeypatch, tmp_path
):
    window, source, model = prediction_window
    entered, release = Event(), Event()
    install_predictor(monkeypatch, entered=entered, release=release)
    panel = window.workspace.viewports[0]
    panel.open_image(source)
    window.select_viewport_model(panel, model)
    beats = []
    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(lambda: beats.append(True))
    timer.start()
    try:
        panel.run_button.click()
        wait_until(app, lambda: entered.is_set() and len(beats) >= 3)
        assert not panel.run_button.isEnabled()
        assert not panel.change_image_button.isEnabled()
        panel.open_settings()
        assert not panel.model_input.file_row.isEnabled()
        replacement = tmp_path / "replacement.png"
        Image.new("RGB", (80, 80), "red").save(replacement)
        panel.open_image(replacement)
    finally:
        release.set()
        timer.stop()
    wait_until(app, lambda: window.job is None)
    assert panel.prediction is None
    assert panel.image_path == replacement
    assert panel.run_button.isEnabled()
    assert panel.model_input.file_row.isEnabled()


def test_worker_error_is_displayed_in_originating_viewport(app, prediction_window, monkeypatch):
    window, source, model = prediction_window
    entered, release = Event(), Event()
    install_predictor(
        monkeypatch, entered=entered, release=release, error="Modelldatei inkompatibel"
    )
    panel = window.workspace.viewports[1]
    panel.open_image(source)
    window.select_viewport_model(panel, model)
    try:
        panel.run_button.click()
        wait_until(app, entered.is_set)
        window.workspace.view_stack.setCurrentIndex(0)
    finally:
        release.set()
    wait_until(app, lambda: window.job is None)
    assert panel.error.text() == "Modelldatei inkompatibel"
    assert not panel.error.isHidden()
    assert window.workspace.viewports[0].error.isHidden()
    assert panel.prediction is None
    assert panel.run_button.isEnabled()


def test_model_change_clears_prediction_and_missing_model_cannot_run(
    app, prediction_window, monkeypatch
):
    window, source, model = prediction_window
    install_predictor(monkeypatch)
    panel = window.workspace.viewports[0]
    panel.open_image(source)
    window.select_viewport_model(panel, model)
    panel.run_button.click()
    wait_until(app, lambda: window.job is None)
    assert panel.prediction is not None
    window.select_viewport_model(panel, None)
    assert panel.prediction is None
    assert panel.preview.original.toImage() == panel.source_pixmap.toImage()
    assert panel.run_button.isEnabled()
    panel.run_button.click()
    assert window.job is None
    assert ".pt-Modell" in panel.error.text()
    assert panel.settings_window.isVisible()


def test_setup_default_model_is_available_in_all_viewports(app, tmp_path, monkeypatch):
    model = tmp_path / "default.pt"
    model.write_bytes(b"checkpoint")
    calls = install_predictor(monkeypatch)
    window = gui.MainWindow()
    try:
        window.apply_default_viewport_model(model)
        assert all(panel.model_path == model for panel in window.workspace.viewports)
        source = tmp_path / "image.png"
        Image.new("RGB", (120, 100), "white").save(source)
        panel = window.workspace.viewports[0]
        panel.open_image(source)
        assert panel.run_button.isEnabled()
        panel.run_button.click()
        wait_until(app, lambda: window.job is None)
        assert calls == [(model, str(source), 0.05)]
        assert panel.prediction is not None
    finally:
        window.close()


def test_run_without_image_reports_missing_input(prediction_window):
    window, _, _ = prediction_window
    panel = window.workspace.viewports[0]
    assert panel.run_button.isEnabled()
    panel.run_button.click()
    assert window.job is None
    assert "Bild" in panel.error.text()
    assert not panel.error.isHidden()


def test_overlay_shows_own_labels_and_training_origin(app, prediction_window, monkeypatch):
    import hashlib
    import json
    from uuid import uuid4

    from ki_local.annotations import create_class, set_boxes

    window, _source, model = prediction_window
    project = window.project
    source = project.folder / "images" / "vase.png"
    Image.new("RGB", (120, 100), "white").save(source)
    media = project.record("media", source, name=source.name)
    vase, _ = create_class(project, "vase")
    box = {"id": uuid4().hex, "class_id": vase["id"], "rect": [0.1, 0.1, 0.5, 0.5]}
    set_boxes(project, media["id"], [{**box, "visible": True}])
    dataset = project.folder / "datasets" / "d1"
    dataset.mkdir(parents=True)
    (dataset / "data.yaml").write_text("path: .\n")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest = {"splits": {"train": [], "val": [{"source": "vase.png", "sha256": digest}]}}
    (dataset / "manifest.json").write_text(json.dumps(manifest))
    run_dir = project.folder / "training" / "lauf"
    run = project.record("runs", run_dir, name="lauf")
    run["dataset"] = project.ref(dataset / "data.yaml")
    window.model_record(model)["source"] = run["path"]
    install_predictor(monkeypatch)
    panel = window.workspace.viewports[0]
    panel.open_image(source)
    window.select_viewport_model(panel, model)
    assert not panel.overlay_button.isEnabled()
    panel.run_button.click()
    wait_until(app, lambda: window.job is None)
    assert panel.origin_label.text() == "Validierungsbild"
    assert "Validierungsbild" in window.status.text()
    assert panel.overlay_button.isEnabled()
    plain = panel.preview.original.toImage()
    panel.overlay_button.setChecked(True)
    assert panel.preview.original.toImage() != plain
    panel.overlay_button.setChecked(False)
    assert panel.preview.original.toImage() == plain
