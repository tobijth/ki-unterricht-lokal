"""Modellverwaltung: Ausgangsmodelle wählen, Trainingsergebnisse ausschließen."""

import pytest
from PySide6.QtWidgets import QFileDialog

import display.app as gui
import display.window_models as window_models
from display.model_library import ModelLibraryDialog
from ki_local.project import Project
from tests.gui_helpers import wait_until


@pytest.fixture
def library(app, tmp_path, monkeypatch):
    monkeypatch.setattr(window_models, "WEIGHTS", tmp_path / "weights")
    monkeypatch.setattr(window_models, "OUTPUT", tmp_path / "output")
    window = gui.MainWindow()
    window.activate_project(Project.create(tmp_path / "project", "Test"))
    yield window
    wait_until(app, lambda: window.job is None)
    window.save_timer.stop()
    window.close()


def test_library_imports_local_file_as_start_model(library, tmp_path, monkeypatch):
    source = tmp_path / "eigenes.pt"
    source.write_bytes(b"pretrained")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(source), ""))
    dialog = ModelLibraryDialog(library)
    library.model_dialog = dialog
    dialog.import_button.click()
    record = library.project.selected("training")
    copy = library.project.resolve(record["path"])
    assert copy.parent == library.project.folder / "models"
    assert copy.read_bytes() == source.read_bytes()
    assert library.workspace.training_view.model_path == copy
    assert Project.open(library.project.folder).selected("training") == record
    library.model_dialog = None
    dialog.close()


def test_library_rejects_empty_model_file_with_visible_message(library, tmp_path, monkeypatch):
    source = tmp_path / "leer.pt"
    source.write_bytes(b"")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(source), ""))
    dialog = ModelLibraryDialog(library)
    library.model_dialog = dialog
    dialog.import_button.click()
    assert library.project.selected("training") is None
    assert ".pt" in dialog.message.text()
    library.model_dialog = None
    dialog.close()


def test_training_excludes_results_from_project_global_runs_and_imports(library, tmp_path):
    window = library
    project = window.project
    output = window_models.OUTPUT
    source = tmp_path / "base.pt"
    source.write_bytes(b"pretrained")
    base = project.import_model(source)
    base_path = project.resolve(base["path"])
    assert window.select_workspace_model(base_path)
    checkpoint = output / "training" / "own-run" / "weights" / "best.pt"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b"result")
    imported = project.import_model(checkpoint)
    imported_path = project.resolve(imported["path"])
    global_result = output / "training" / "another-run" / "weights" / "best.pt"
    global_result.parent.mkdir(parents=True)
    global_result.write_bytes(b"global result")
    renamed = project.folder / "models" / "Vasen.pt"
    renamed.write_bytes(b"other result")
    trained = project.record("models", renamed, name="Vasen", kind="training")
    window.update_workspace_actions()
    choice = window.workspace.training_view.model_input.choice
    assert choice.findData(base_path) >= 0
    for path in (checkpoint, imported_path, global_result, renamed):
        assert choice.findData(path) == -1
        if path != checkpoint:  # The imported source is represented by its project copy.
            assert path in dict(window.workspace_models())
    errors = []
    window.show_error = lambda message, **_: errors.append(message)
    assert not window.select_workspace_model(renamed)
    assert errors and window.workspace.training_view.model_path == base_path
    dialog = ModelLibraryDialog(window)
    for index in range(dialog.models.count()):
        dialog.models.setCurrentRow(index)
        if dialog.selected_path() == renamed:
            assert not dialog.use_button.isEnabled()
            break
    else:
        pytest.fail("Trainingsergebnis fehlt in der Modellverwaltung")
    dialog.close()
    # A previously saved result must not reappear through the selected-path fallback.
    project.data["selection"]["training"] = trained["id"]
    state = project.data["state"].setdefault("workspace", {})
    state.setdefault("training", {})["model"] = project.ref(renamed)
    project.save()
    window.save_timer.stop()
    window.project = None
    assert window.load_project(project.folder)
    assert choice.findData(renamed) == -1
    assert window.workspace.training_view.model_path != renamed
    selected = window.project.selected("training")
    assert selected is None or selected["id"] == base["id"]
