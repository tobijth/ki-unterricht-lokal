import json
from pathlib import Path
from uuid import uuid4

import numpy as np
from PIL import Image
from ultralytics.engine.results import Results

import display.app as gui
from ki_local.annotations import create_class, set_boxes
from ki_local.project import Project
from tests.gui_helpers import wait_until
from yolo_models.evaluate import describe_metrics, evaluate_tests, judge, yolo_boxes


def test_describe_metrics_in_german_notation():
    assert describe_metrics(None) == ""
    text = describe_metrics(
        {
            "precision": 0.8,
            "recall": 0.5,
            "map50": 0.564,
            "map50_95": 0.3,
            "classes": {"Vase": 0.7, "Henkel": 0.2},
        }
    )
    assert text.startswith("Erkennungsgüte 56 % · Präzision 80 % · Trefferquote 50 %")
    assert "stärkste Klasse: Vase (70 %)" in text and "schwächste: Henkel (20 %)" in text


def test_judge_matches_boxes_and_explains_mistakes():
    expected = yolo_boxes("0 0.5 0.5 0.4 0.4\n")
    hit = [("Vase", 0.31, 0.3, 0.7, 0.69)]
    assert judge(expected, hit, ["Vase", "Henkel"]) == (True, "richtig")
    wrong = [("Henkel", 0.31, 0.3, 0.7, 0.69)]
    assert judge(expected, wrong, ["Vase", "Henkel"]) == (False, "Vase als Henkel erkannt")
    assert judge(expected, [], ["Vase"]) == (False, "Vase nicht gefunden")
    extra = [*hit, ("Henkel", 0, 0, 0.1, 0.1)]
    assert judge(expected, extra, ["Vase", "Henkel"]) == (False, "zusätzlich erkannt: Henkel")
    assert judge([], [], ["Vase"]) == (True, "Hintergrund richtig ohne Treffer")


def test_evaluate_tests_uses_pixel_boxes_from_results():
    def predict(source, confidence):
        assert confidence == 0.25
        return Results(
            orig_img=np.zeros((100, 200, 3), dtype=np.uint8),
            path=source,
            names={0: "Vase"},
            boxes=np.array([[60, 30, 140, 70, 0.9, 0]]),
        )

    results = evaluate_tests(
        predict, [{"image": "a.png", "label": "0 0.5 0.5 0.4 0.4\n"}], ["Vase"]
    )
    assert results == [{"image": "a.png", "correct": True, "reason": "richtig"}]


def test_training_result_matrix_and_test_check(app, tmp_path, monkeypatch):
    project = Project.create(tmp_path / "project", "Ergebnis")
    vase, _ = create_class(project, "Vase")
    for index in range(4):
        path = project.folder / "images" / f"bild{index}.png"
        Image.new("RGB", (200, 100), (index * 40, 0, 0)).save(path)
        record = project.record("media", path, name=path.name)
        box = {"id": uuid4().hex, "class_id": vase["id"], "rect": [0.3, 0.3, 0.4, 0.4]}
        set_boxes(project, record["id"], [{**box, "visible": True}])
    test_ids = [item["id"] for item in project.data["media"][:2]]
    project.data["splits"] = dict.fromkeys(test_ids, "test")
    run_dir = project.folder / "training" / "lauf"
    (run_dir / "weights").mkdir(parents=True)
    (run_dir / "weights" / "best.pt").write_bytes(b"x")
    Image.new("RGB", (40, 40)).save(run_dir / "confusion_matrix_normalized.png")
    metrics = {"precision": 0.9, "recall": 0.75, "map50": 0.8, "map50_95": 0.5, "classes": {}}
    (run_dir / "run.json").write_text(json.dumps({"status": "complete", "metrics": metrics}))

    class FakePredictor:
        def __init__(self, path):
            self.path = Path(path).resolve()

        def predict(self, source, confidence):
            hit = Path(source).name == "bild0.png"
            return Results(
                orig_img=np.zeros((100, 200, 3), dtype=np.uint8),
                path=source,
                names={0: "Vase"},
                boxes=np.array([[60, 30, 140, 70, 0.9, 0]] if hit else np.zeros((0, 6))),
            )

    monkeypatch.setattr(gui, "Predictor", FakePredictor)
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        view = window.workspace.training_view
        view.last_run_dir = run_dir
        view.last_model = run_dir / "weights" / "best.pt"
        view.show_result()
        assert view.result_label.text() == (
            "Ergebnis: Erkennungsgüte 80 % · Präzision 90 % · Trefferquote 75 %"
        )
        assert not view.matrix_button.isHidden() and not view.test_button.isHidden()
        view.test_button.click()
        wait_until(app, lambda: window.job is None)
        log = view.terminal.toPlainText()
        assert "1 von 2 richtig" in log
        assert "✓ bild0.png: richtig" in log and "✕ bild1.png: Vase nicht gefunden" in log
        # Ohne Testrollen verschwindet der Knopf.
        project.data["splits"] = {}
        view.show_result()
        assert view.test_button.isHidden()
    finally:
        window.save_timer.stop()
        window.close()


def test_training_progress_estimates_remaining_time(app):
    from display.training_view import TrainingView, duration

    assert [duration(s) for s in (3, 42, 170, 3900)] == ["5 s", "40 s", "3 Min.", "1 Std. 5 Min."]
    view = TrainingView()
    now = [100.0]
    view.clock = lambda: now[0]
    view.set_running(True)
    view.update_progress({"phase": "started", "epochs": 10, "epoch": 0})
    assert view.progress_status.text() == "Training läuft"
    now[0] += 30
    view.update_progress({"phase": "epoch", "epochs": 10, "epoch": 2})
    assert view.progress_status.text() == "Training läuft · noch etwa 2 Min."
    now[0] += 120
    view.update_progress({"phase": "epoch", "epochs": 10, "epoch": 10})
    assert view.progress_status.text() == "Training läuft"
    view.deleteLater()
