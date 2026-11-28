import hashlib
import io
import time
from collections import Counter
from dataclasses import replace
from threading import Event

import pytest
from PySide6.QtCore import QTimer

import display.app as gui
import display.setup_wizard as setup
import display.window_models as window_models
import ki_local.network as network
from display.theme import apply_theme
from ki_local.project import Project
from yolo_models.catalog import MODELS


@pytest.fixture
def setup_window(app, tmp_path, monkeypatch):
    apply_theme(app)
    weights = tmp_path / "weights"
    monkeypatch.setattr(window_models, "WEIGHTS", weights)
    monkeypatch.setattr(setup, "WEIGHTS", weights)
    monkeypatch.setattr(window_models, "OUTPUT", tmp_path / "output")
    window = gui.MainWindow()
    yield window
    window.save_timer.stop()
    window.project = None
    window.close()


def drive_wizard(owner, callback, *, startup=False):
    errors = []
    deadline = time.monotonic() + 8
    timer = QTimer(owner)
    timer.setInterval(10)

    def tick():
        wizard = owner.setup_wizard
        if wizard is None:
            return
        if errors:
            wizard.reject()
            return
        try:
            if time.monotonic() > deadline:
                raise TimeoutError("Einrichtungsassistent hat nicht abgeschlossen.")
            callback(wizard)
        except Exception as exc:
            errors.append(exc)
            wizard.reject()

    timer.timeout.connect(tick)
    timer.start()
    try:
        owner.open_setup_wizard(startup=startup)
    finally:
        timer.stop()
        timer.deleteLater()
    if errors:
        raise errors[0]


def test_first_setup_saves_project_and_default_and_is_not_repeated(
    setup_window, tmp_path, monkeypatch
):
    source = tmp_path / "own.pt"
    source.write_bytes(b"local checkpoint")

    def choose(wizard):
        page = wizard.pages.currentIndex()
        if page == 0:
            wizard.advance()
        elif page == 1:
            wizard.project_parent.setText(str(tmp_path))
            wizard.project_name.setText("Einrichtung")
            wizard.advance()
        elif page == 2:
            for check in wizard.catalog_checks.values():
                check.setChecked(False)
            wizard.add_local(source)
            wizard.advance()
        elif page == 4:
            wizard.advance()

    drive_wizard(setup_window, choose, startup=True)
    project = Project.open(tmp_path / "Einrichtung")
    config = project.data["state"]["model_setup"]
    assert config["completed"] is True
    assert config["default_model_id"] in config["model_ids"]
    assert project.selected("training")["id"] == config["default_model_id"]
    path = project.resolve(project.selected("training")["path"])
    assert path.read_bytes() == source.read_bytes()
    view = setup_window.workspace.training_view
    assert view.model_input.choice.currentData() == path

    # Die abgeschlossene Einrichtung im Projekt verhindert einen erneuten Assistenten.
    monkeypatch.setattr(setup_window, "open_setup_wizard", lambda **_: pytest.fail("Wiederholt"))
    setup_window.ensure_project_models()
    assert setup_window.setup_wizard is None


def install_fake_releases(monkeypatch):
    payloads = {spec.key: (spec.key.encode() + b" checkpoint ") * 20_000 for spec in MODELS}
    monkeypatch.setattr(
        setup,
        "MODEL_BY_KEY",
        {
            spec.key: replace(spec, sha256=hashlib.sha256(payloads[spec.key]).hexdigest())
            for spec in MODELS
        },
    )
    return payloads


class Response(io.BytesIO):
    def __init__(self, payload):
        super().__init__(payload)
        self.headers = {"Content-Length": str(len(payload))}


def test_download_retry_keeps_finished_models(setup_window, monkeypatch):
    payloads = install_fake_releases(monkeypatch)
    calls = Counter()

    def urlopen(request, **_):
        key = request.full_url.rsplit("/", 1)[1].removesuffix(".pt")
        calls[key] += 1
        if key == "yolo26s" and calls[key] == 1:
            raise OSError("Netzwerk vorübergehend nicht erreichbar")
        return Response(payloads[key])

    monkeypatch.setattr(network.urllib.request, "urlopen", urlopen)
    retried = []

    def choose(wizard):
        page = wizard.pages.currentIndex()
        if page == 2:
            wizard.catalog_checks["yolo26s"].setChecked(True)
            wizard.advance()
        elif page == 3 and wizard.worker is None:
            assert "yolo26n" in wizard.completed
            assert wizard.next_button.text() == "Erneut versuchen"
            retried.append(True)
            wizard.advance()
        elif page == 4:
            wizard.default_model.setCurrentIndex(wizard.default_model.findData("yolo26s"))
            wizard.advance()

    drive_wizard(setup_window, choose)
    assert retried and calls == {"yolo26n": 1, "yolo26s": 2}
    assert (setup.WEIGHTS / "yolo26n.pt").read_bytes() == payloads["yolo26n"]
    assert setup_window.workspace.training_view.model_path == setup.WEIGHTS / "yolo26s.pt"


def test_cancel_retains_completed_file_and_cleans_partial(setup_window, monkeypatch):
    payloads = install_fake_releases(monkeypatch)
    reading = Event()

    class SlowResponse(Response):
        def read(self, size=-1):
            reading.set()
            time.sleep(0.04)
            return super().read(size)

    def urlopen(request, **_):
        key = request.full_url.rsplit("/", 1)[1].removesuffix(".pt")
        return SlowResponse(payloads[key]) if key == "yolo26s" else Response(payloads[key])

    monkeypatch.setattr(network.urllib.request, "urlopen", urlopen)

    def choose(wizard):
        if wizard.pages.currentIndex() == 2:
            wizard.catalog_checks["yolo26s"].setChecked(True)
            wizard.advance()
        elif reading.is_set():
            wizard.reject()

    drive_wizard(setup_window, choose)
    assert (setup.WEIGHTS / "yolo26n.pt").read_bytes() == payloads["yolo26n"]
    assert not (setup.WEIGHTS / "yolo26s.pt").exists()
    assert [path.name for path in setup.WEIGHTS.iterdir()] == ["yolo26n.pt"]


def test_finish_save_failure_does_not_mark_setup_completed(setup_window, tmp_path):
    project = Project.create(tmp_path / "project", "Test")
    setup_window.activate_project(project)
    source = tmp_path / "own.pt"
    source.write_bytes(b"checkpoint")
    failed = []

    def choose(wizard):
        if wizard.pages.currentIndex() == 2:
            for check in wizard.catalog_checks.values():
                check.setChecked(False)
            wizard.add_local(source)
            wizard.advance()
        elif wizard.pages.currentIndex() == 4:
            original = project.save
            project.save = lambda: (_ for _ in ()).throw(OSError("Schreibfehler"))
            wizard.advance()
            project.save = original
            assert wizard.error.isVisible()
            assert not project.data["state"].get("model_setup", {}).get("completed", False)
            assert (
                not Project.open(project.folder)
                .data["state"]
                .get("model_setup", {})
                .get("completed", False)
            )
            failed.append(True)
            wizard.reject()

    drive_wizard(setup_window, choose)
    assert failed


def test_bad_download_checksum_does_not_replace_existing_file(tmp_path, monkeypatch):
    payload = b"not the expected checkpoint"
    monkeypatch.setattr(network.urllib.request, "urlopen", lambda *a, **k: Response(payload))
    target = tmp_path / "model.pt"
    target.write_bytes(b"previous valid file")
    with pytest.raises(ValueError, match="Prüfsumme"):
        network.download("https://example.invalid/model.pt", target, sha256="0" * 64)
    assert target.read_bytes() == b"previous valid file"
    assert list(tmp_path.iterdir()) == [target]


def test_dropdown_selects_existing_project_model(setup_window, tmp_path):
    project = Project.create(tmp_path / "project", "Test")
    source = tmp_path / "own.pt"
    source.write_bytes(b"checkpoint")
    record = project.import_model(source)
    setup_window.activate_project(project)
    choice = setup_window.workspace.training_view.model_input.choice
    path = project.resolve(record["path"])
    choice.setCurrentIndex(choice.findData(path))
    assert setup_window.workspace.training_view.model_path == path
    assert Project.open(project.folder).selected("training")["id"] == record["id"]


def test_setup_keeps_existing_training_result_for_recognition_only(setup_window, tmp_path):
    project = Project.create(tmp_path / "project", "Test")
    checkpoint = project.folder / "training" / "previous" / "weights" / "best.pt"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b"finished checkpoint")
    record = project.record("models", checkpoint, name="Vorheriges Training", kind="trained")
    project.save()
    setup_window.activate_project(project)

    def choose(wizard):
        if wizard.pages.currentIndex() == 2:
            for check in wizard.catalog_checks.values():
                check.setChecked(False)
            wizard.add_local(checkpoint)
            wizard.advance()
        elif wizard.pages.currentIndex() == 4:
            wizard.advance()

    drive_wizard(setup_window, choose)
    reopened = Project.open(project.folder)
    assert len(reopened.data["models"]) == 1
    assert reopened.selected("training") is None
    assert setup_window.workspace.training_view.model_input.choice.findData(checkpoint) == -1
    assert setup_window.workspace.viewports[0].model_path == checkpoint
    assert reopened.data["models"][0]["id"] == record["id"]
    assert not list((project.folder / "models").glob("*.pt"))
