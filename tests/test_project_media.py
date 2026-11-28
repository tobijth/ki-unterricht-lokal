import shutil
import time

import pytest
from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent

import display.app as gui
from display.setup_wizard import SetupWizard
from display.start_screen import NewProjectDialog
from ki_local.media import import_images, scan_images
from ki_local.project import Project
from tests.gui_helpers import wait_until


def photo(path, color):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 24), color).save(path)
    return path


def test_named_project_moves_and_keeps_its_single_project_file(tmp_path):
    project = Project.create(tmp_path / "lesson", "Unterricht", filename="Unterricht.ki.json")
    source = photo(project.folder / "images" / "bild.jpg", "red")
    record = project.record("media", source, name=source.name)
    project.save()
    assert project.file_path.is_file()
    assert not (project.folder / "project.json").exists()
    shutil.move(project.folder, tmp_path / "moved")
    reopened = Project.open(tmp_path / "moved")
    reopened.data["description"] = "Verschoben"
    reopened.save()
    assert Project.open(reopened.file_path).data["description"] == "Verschoben"
    assert reopened.data["media"][0]["id"] == record["id"]
    assert reopened.resolve(record["path"]).is_file()
    assert [path.name for path in reopened.folder.glob("*.json")] == ["Unterricht.ki.json"]


@pytest.mark.parametrize("suffix", [".jpg", ".jpeg", ".png", ".webp", ".bmp"])
def test_all_supported_image_formats_import_without_model_runtime(tmp_path, suffix):
    project = Project.create(tmp_path / "project", "Bilder")
    source = photo(tmp_path / "source" / ("bild" + suffix), "red")
    result = import_images(project.folder, [source])
    assert result["copied"] == 1
    assert not result["problems"]
    assert result["images"][0].read_bytes() == source.read_bytes()


def test_import_preserves_originals_handles_collisions_and_deduplicates(tmp_path):
    project = Project.create(tmp_path / "project", "Bilder")
    one = photo(tmp_path / "first" / "bild.jpg", "red")
    two = photo(tmp_path / "second" / "bild.jpg", "blue")
    duplicate = tmp_path / "second" / "kopie.jpg"
    shutil.copyfile(one, duplicate)
    corrupt = tmp_path / "second" / "kaputt.jpg"
    corrupt.write_bytes(b"kein Bild")
    originals = {path: path.read_bytes() for path in (one, two, duplicate, corrupt)}
    result = import_images(project.folder, [one, two.parent])
    assert result["copied"] == 2
    assert result["duplicates"] == 1
    assert len(result["problems"]) == 1
    assert len(result["images"]) == 2
    assert len({path.name for path in result["images"]}) == 2
    assert all(path.parent == project.folder / "images" for path in result["images"])
    assert {path.read_bytes() for path in result["images"]} == {originals[one], originals[two]}
    assert all(path.read_bytes() == content for path, content in originals.items())
    again = import_images(project.folder, [one, two])
    assert again["copied"] == 0
    assert again["duplicates"] == 2


def test_project_scan_finds_user_folders_and_excludes_outputs_and_symlinks(tmp_path):
    project = Project.create(tmp_path / "project", "Bilder")
    root = photo(project.folder / "kamera.png", "red")
    nested = photo(project.folder / "Fotos" / "unterwegs.png", "blue")
    photo(project.folder / "training" / "plot.png", "green")
    photo(project.folder / "datasets" / "kopie.png", "green")
    outside = photo(tmp_path / "outside" / "privat.png", "yellow")
    try:
        (project.folder / "verknuepft.png").symlink_to(outside)
        (project.folder / "anderer-ordner").symlink_to(outside.parent, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Symlinks sind in dieser Umgebung nicht erlaubt: {exc}")
    result = scan_images(project.folder)
    assert result["images"] == sorted([root, nested])
    assert outside.parent not in result["directories"]


def test_start_new_project_then_local_models_then_project_media(app, tmp_path, monkeypatch):
    model = tmp_path / "own.pt"
    model.write_bytes(b"local checkpoint")
    window = gui.MainWindow()
    window.show()
    app.processEvents()
    assert window.home_empty.isVisible()
    assert not window.workspace.isVisible()
    errors, seen = [], []
    timer = QTimer(window)
    timer.setInterval(10)
    deadline = time.monotonic() + 8

    def drive():
        dialog = app.activeModalWidget()
        try:
            assert time.monotonic() < deadline
            if isinstance(dialog, NewProjectDialog):
                seen.append("project")
                dialog.parent_folder.setText(str(tmp_path))
                dialog.name.setText("Unser Kurs")
                dialog.create()
            elif isinstance(dialog, SetupWizard):
                if errors:
                    dialog.reject()
                elif dialog.pages.currentIndex() == 2:
                    seen.append("models")
                    assert dialog.project.file_path.name == "Unser-Kurs.ki.json"
                    assert dialog.project.file_path.is_file()
                    for check in dialog.catalog_checks.values():
                        check.setChecked(False)
                    dialog.add_local(model)
                    dialog.advance()
                elif dialog.pages.currentIndex() == 4:
                    seen.append("finish")
                    dialog.advance()
        except Exception as exc:
            errors.append(exc)
            if dialog:
                dialog.reject()

    timer.timeout.connect(drive)
    timer.start()
    try:
        window.home_empty_new.click()
        assert not errors, errors
        assert seen == ["project", "models", "finish"]
        assert window.workspace.isVisible()
        assert not window.home_empty.isVisible()
        assert window.workspace.view_stack.currentWidget() is window.workspace.image_workspace
        project = window.project
        record = project.selected("training")
        assert project.resolve(record["path"]) == project.folder / "models" / "own.pt"
        assert project.resolve(record["path"]).read_bytes() == model.read_bytes()
        assert window.workspace.image_workspace.import_button.isEnabled()
        assert window.workspace.image_workspace.project_folder == project.folder
        calls = []
        monkeypatch.setattr(window, "open_setup_wizard", lambda: calls.append(True))
        window.ensure_project_models()
        assert not calls
        project.resolve(record["path"]).unlink()
        window.ensure_project_models()
        assert calls == [True]
    finally:
        timer.stop()
        window.close()


def test_real_drop_import_folder_detection_and_reopen_keep_media_ids(app, tmp_path):
    project = Project.create(tmp_path / "project", "Bilder")
    one = photo(tmp_path / "source" / "eins.jpg", "red")
    two = photo(tmp_path / "source" / "zwei.png", "blue")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        app.processEvents()
        images = window.workspace.image_workspace
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path)) for path in (one, two)])
        enter = QDragEnterEvent(
            QPoint(20, 20),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        app.sendEvent(images.media_list.viewport(), enter)
        assert enter.isAccepted()
        drop = QDropEvent(
            QPointF(20, 20),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        app.sendEvent(images.media_list.viewport(), drop)
        assert drop.isAccepted()
        wait_until(app, lambda: window.job is None and len(images.media_list.image_items()) == 2)
        assert len(list((project.folder / "images").iterdir())) == 2
        assert one.is_file() and two.is_file()
        photo(project.folder / "Kamera" / "neu.jpg", "yellow")
        wait_until(app, lambda: len(images.media_list.image_items()) == 3)
        ids = {record["path"]: record["id"] for record in project.data["media"]}
        assert window.save_project()
        assert window.load_project(project.folder)
        wait_until(app, lambda: len(images.media_list.image_items()) == 3)
        assert {record["path"]: record["id"] for record in window.project.data["media"]} == ids
        assert "Kamera/neu.jpg" in ids
        assert window.project.file_path == project.folder / "project.json"
    finally:
        window.close()
