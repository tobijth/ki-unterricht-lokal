import json
import shutil

import pytest

from ki_local.project import Project


def test_project_roundtrip_and_portable_model_copy(tmp_path):
    original = tmp_path / "outside.pt"
    original.write_bytes(b"original")
    project = Project.create(tmp_path / "lesson", "Gefäße", "use", "Testlauf")
    model = project.import_model(original)
    project.data["selection"]["recognition"] = model["id"]
    project.save()
    assert model["path"] == "models/outside.pt"
    assert model["classes"] is None
    assert original.read_bytes() == b"original"
    shutil.move(project.folder, tmp_path / "moved")
    reopened = Project.open(tmp_path / "moved")
    assert reopened.data["description"] == "Testlauf"
    assert reopened.available("recognition")
    assert reopened.resolve(model["path"]).read_bytes() == b"original"


def test_image_workspace_layout_reopens_and_older_projects_use_defaults(app, tmp_path):
    from display.app import MainWindow

    window = MainWindow()
    reopened = None
    try:
        project = Project.create(tmp_path / "lesson", "Bilder")
        window.activate_project(project)
        window.show()
        window.workspace.view_buttons[3][0].click()
        app.processEvents()
        images = window.workspace.image_workspace
        images.splitter.moveSplitter(260, 1)
        assert window.save_project()
        saved = Project.open(project.folder).data["state"]["workspace"]
        assert saved["view"] == 3

        reopened = MainWindow()
        assert reopened.load_project(project.folder)
        reopened.show()
        app.processEvents()
        restored = reopened.workspace.image_workspace
        assert reopened.workspace.view_stack.currentIndex() == 3
        assert restored.splitter.sizes() == images.splitter.sizes()

        # Projects from before this workspace retain their original view and defaults.
        older = Project.create(tmp_path / "older", "Bestehendes Projekt")
        older.data["state"]["workspace"] = {"view": 1}
        older.save()
        assert reopened.load_project(older.folder)
        app.processEvents()
        assert reopened.workspace.view_stack.currentIndex() == 1
        assert restored.pending_sizes == restored.DEFAULT_SIZES
    finally:
        window.close()
        if reopened:
            reopened.close()


def test_import_collision_and_external_association_never_overwrite_sources(tmp_path):
    project = Project.create(tmp_path / "project", "Test")
    first = tmp_path / "a" / "best.pt"
    second = tmp_path / "b" / "best.pt"
    for source, content in ((first, b"first"), (second, b"second")):
        source.parent.mkdir()
        source.write_bytes(content)
    one, two = project.import_model(first), project.import_model(second)
    assert one["path"] != two["path"]
    assert project.resolve(one["path"]).read_bytes() == first.read_bytes() == b"first"
    assert project.resolve(two["path"]).read_bytes() == second.read_bytes() == b"second"
    external = project.record("datasets", tmp_path / "old" / "data.yaml", reviewed=False)
    assert external["path"] == str(tmp_path / "old" / "data.yaml")
    with pytest.raises(ValueError, match="leeren"):
        Project.create(project.folder, "Doppelt")


def test_atomic_save_failure_preserves_last_saved_project(tmp_path, monkeypatch):
    import ki_local.project as storage

    project = Project.create(tmp_path / "project", "Gesichert")
    project.data["name"] = "Änderung"

    def fail(*args):
        raise OSError("Datenträger nicht erreichbar")

    monkeypatch.setattr(storage.os, "replace", fail)
    with pytest.raises(OSError):
        project.save()
    assert Project.open(project.folder).data["name"] == "Gesichert"
    assert not list(project.folder.glob("*.tmp"))


def test_invalid_project_and_future_version_have_clear_errors(tmp_path):
    target = tmp_path / "project.json"
    for data in ([], {"version": 2}, {"version": 1, "workflow": "invalid"}):
        target.write_text(json.dumps(data))
        with pytest.raises(ValueError, match="geöffnet"):
            Project.open(target)
