import json
import sys
import time
from pathlib import Path

import pytest

from data_tools.prepare import inspect_dataset, prepare_dataset
from display.training import TrainingProcess
from tests.gui_helpers import wait_until
from yolo_models.runs import completed_models, write_run_status
from yolo_models.train import train_model


@pytest.fixture
def training_data(dataset, tmp_path):
    return prepare_dataset(inspect_dataset(dataset[0], [dataset[1]], dataset[2]), tmp_path / "data")


def test_backend_reports_progress_and_only_publishes_finished_model(
    training_data, tmp_path, monkeypatch
):
    import ultralytics

    output = tmp_path / "training"
    source = tmp_path / "source.pt"
    source.write_bytes(b"source")
    events = []

    class FakeYOLO:
        def __init__(self, *args, **kwargs):
            self.callbacks = {}

        def add_callback(self, name, callback):
            self.callbacks[name] = callback

        def train(self, **kwargs):
            from types import SimpleNamespace

            assert all(kwargs[key] == value for key, value in options.items())
            weights = Path(kwargs["project"]) / kwargs["name"] / "weights"
            weights.mkdir()
            (weights / "best.pt").write_bytes(b"checkpoint")
            assert completed_models(output) == []
            trainer = SimpleNamespace(epochs=2, epoch=0)
            self.callbacks["on_train_start"](trainer)
            self.callbacks["on_fit_epoch_end"](trainer)

    monkeypatch.setattr(ultralytics, "YOLO", FakeYOLO)
    scrubbed = []
    monkeypatch.setattr("yolo_models.train.scrub_run", scrubbed.append)
    config = tmp_path / "training.yaml"
    config.write_text("epochs: 2\ndevice: cpu\n")
    options = {
        "optimizer": "AdamW",
        "lr0": 0.0015,
        "patience": 0,
        "seed": 123,
        "degrees": 15,
        "fliplr": 0.25,
    }
    model = train_model(
        training_data,
        source,
        config,
        options,
        name="test",
        model_name="Vasen – Versuch 1",
        output=output,
        on_event=events.append,
    )
    assert completed_models(output) == [model]
    assert [event["phase"] for event in events] == ["preparing", "started", "epoch", "complete"]
    metadata = json.loads((model.parent.parent / "run.json").read_text())
    assert metadata["status"] == "complete"
    assert metadata["model_name"] == "Vasen – Versuch 1"
    assert metadata["model"] == "weights/best.pt"
    assert scrubbed == [model.parent.parent]
    assert all(metadata["parameters"][key] == value for key, value in options.items())


def test_failed_training_is_not_selectable(training_data, tmp_path, monkeypatch):
    import ultralytics

    class FailingYOLO:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("absichtlicher Trainingsfehler")

    monkeypatch.setattr(ultralytics, "YOLO", FailingYOLO)
    source = tmp_path / "source.pt"
    source.write_bytes(b"source")
    config = tmp_path / "config.yaml"
    config.write_text("epochs: 1\n")
    output = tmp_path / "training"
    with pytest.raises(RuntimeError, match="Trainingsfehler"):
        train_model(training_data, source, config, name="failed", output=output)
    assert json.loads((output / "failed" / "run.json").read_text())["status"] == "failed"
    assert completed_models(output) == []


def test_model_discovery_keeps_legacy_and_skips_unfinished_runs(tmp_path):
    for status in ("running", "failed", "cancelled", "complete", "legacy"):
        run = tmp_path / status
        (run / "weights").mkdir(parents=True)
        (run / "weights" / "best.pt").write_bytes(b"checkpoint")
        if status != "legacy":
            write_run_status(run, status)
    assert {path.parent.parent.name for path in completed_models(tmp_path)} == {
        "complete",
        "legacy",
    }


def test_controller_cancellation_terminates_process_and_excludes_partial_model(app, tmp_path):
    controller = TrainingProcess(output=tmp_path / "training")
    events, cancelled, errors = [], [], []
    controller.progress.connect(events.append)
    controller.cancelled.connect(lambda: cancelled.append(True))
    controller.failed.connect(errors.append)
    script = (
        "import pathlib,time,json; "
        f"p=pathlib.Path({str(controller.run_dir)!r}); "
        "(p/'weights').mkdir(parents=True); (p/'weights'/'best.pt').write_bytes(b'partial'); "
        "(p/'run.json').write_text(json.dumps({'status':'running'})); "
        "print('KI_EVENT '+json.dumps({'phase':'started','epochs':15}),flush=True); "
        "time.sleep(30)"
    )
    controller.process.start(sys.executable, ["-u", "-c", script])
    wait_until(app, lambda: bool(events))
    controller.cancel()
    wait_until(app, lambda: controller.done)
    assert cancelled and not errors
    assert completed_models(controller.output) == []
    assert json.loads((controller.run_dir / "run.json").read_text())["status"] == "cancelled"
    controller.deleteLater()


def test_cancel_during_process_start(app, tmp_path):
    controller = TrainingProcess(output=tmp_path)
    cancelled = []
    controller.cancelled.connect(lambda: cancelled.append(True))
    controller.process.start(sys.executable, ["-c", "import time;time.sleep(30)"])
    controller.cancel()
    wait_until(app, lambda: controller.done)
    assert cancelled
    controller.deleteLater()


def test_cancel_file_stops_worker_without_signals(app, tmp_path, monkeypatch):
    """Windows-Verhalten nachstellen: terminate() erreicht den Prozess nicht."""
    import display.training as training

    monkeypatch.setattr(training.sys, "platform", "win32")
    controller = TrainingProcess(output=tmp_path / "training")
    cancelled = []
    controller.cancelled.connect(lambda: cancelled.append(True))
    marker = tmp_path / "aufgeraeumt.txt"
    script = (
        "import pathlib,sys,time,signal; "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        "from ki_local.cancellation import watch_cancel_file; "
        f"watch_cancel_file({str(controller.cancel_file)!r}, 0.05)\n"
        "try:\n    print('bereit', flush=True); time.sleep(30)\n"
        f"except KeyboardInterrupt:\n    pathlib.Path({str(marker)!r}).write_text('ok'); "
        "sys.exit(130)"
    )
    controller.process.start(sys.executable, ["-u", "-c", script])
    wait_until(app, lambda: controller.last_lines or controller.buffer)
    started = time.monotonic()
    controller.cancel()
    wait_until(app, lambda: controller.done)
    assert cancelled
    assert marker.read_text() == "ok"
    assert time.monotonic() - started < 5, "Abbruch kam erst über den Notfall-Kill"
    assert not controller.cancel_file.exists()
    controller.deleteLater()


def test_scrub_run_removes_absolute_paths(tmp_path):
    import torch
    import yaml

    from ki_local.paths import configure_runtime
    from yolo_models.runs import scrub_run

    configure_runtime()
    run = (tmp_path / "Benutzer" / "lauf").resolve()
    (run / "weights").mkdir(parents=True)
    secret = str(tmp_path / "Benutzer")
    args = {
        "model": f"{secret}/models/yolo26n.pt",
        "data": f"{run}/data-resolved.yaml",
        "save_dir": str(run),
        "epochs": 3,
        "device": "cpu",
    }
    (run / "args.yaml").write_text(yaml.safe_dump(args), encoding="utf-8")
    (run / "data-resolved.yaml").write_text(f"path: {secret}/daten\n", encoding="utf-8")
    torch.save({"train_args": args, "git": {"root": secret}}, run / "weights" / "best.pt")

    scrub_run(run)

    assert not (run / "data-resolved.yaml").exists()
    for path in (run / "args.yaml", run / "weights" / "best.pt"):
        assert secret.encode() not in path.read_bytes()
    checkpoint = torch.load(run / "weights" / "best.pt", weights_only=True)
    assert "git" not in checkpoint
    assert checkpoint["train_args"] == {
        "model": "yolo26n.pt",
        "data": "data-resolved.yaml",
        "save_dir": ".",
        "epochs": 3,
        "device": "cpu",
    }
