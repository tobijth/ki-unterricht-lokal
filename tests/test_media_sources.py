from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

import display.app as gui
from ki_local.project import Project
from tests.gui_helpers import wait_until


def photo(path, color="red"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 48), color).save(path)
    return path


def test_folder_and_image_checkboxes_control_gallery_and_stay_synced(app, tmp_path):
    project = Project.create(tmp_path / "project", "Projekt")
    photo(project.folder / "images" / "eins.jpg")
    photo(project.folder / "images" / "Details" / "zwei.jpg", "blue")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        images = window.workspace.image_workspace
        tree = images.media_list
        wait_until(app, lambda: len(tree.image_items()) == 2)
        folder = tree.nodes["project:images"]
        folder.setCheckState(0, Qt.CheckState.Checked)
        assert images.gallery_list.count() == 2
        assert all(item.checkState(0) == Qt.CheckState.Checked for item in tree.image_items())
        first = tree.image_items()[0]
        first.setCheckState(0, Qt.CheckState.Unchecked)
        assert images.gallery_list.count() == 1
        assert folder.checkState(0) == Qt.CheckState.PartiallyChecked
        identifier = first.data(0, Qt.ItemDataRole.UserRole)
        images.add_gallery([identifier])
        assert first.checkState(0) == Qt.CheckState.Checked
        assert folder.checkState(0) == Qt.CheckState.Checked
        folder.setCheckState(0, Qt.CheckState.Unchecked)
        assert images.gallery_list.count() == 0
        assert len(list((project.folder / "images").rglob("*.jpg"))) == 2
        folder.setCheckState(0, Qt.CheckState.Checked)
        folder.setExpanded(False)
        assert window.save_project()
        saved = list(images.gallery_ids)
        assert window.load_project(project.folder)
        wait_until(app, lambda: len(tree.image_items()) == 2)
        assert images.gallery_ids == saved
        assert tree.nodes["project:images"].checkState(0) == Qt.CheckState.Checked
        assert not tree.nodes["project:images"].isExpanded()
    finally:
        window.close()


def test_folder_plus_links_external_files_and_reopens_without_copying(app, tmp_path, monkeypatch):
    project = Project.create(tmp_path / "project", "Projekt")
    source = photo(tmp_path / "Fotos" / "Unterordner" / "bild.jpg")
    original = source.read_bytes()
    window = gui.MainWindow()
    opened = []
    monkeypatch.setattr(
        gui.QDesktopServices, "openUrl", lambda url: opened.append(Path(url.toLocalFile())) or True
    )
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        monkeypatch.setattr(
            gui.QFileDialog, "getExistingDirectory", lambda *_: str(source.parent.parent)
        )
        images = window.workspace.image_workspace
        assert not images.labeling_folder_button.isEnabled()
        images.source_folder_button.click()
        assert opened[-1] == project.folder
        QTest.mouseClick(images.link_folder_button, Qt.MouseButton.LeftButton)
        wait_until(app, lambda: len(images.media_list.image_items()) == 1)
        root = project.data["media_roots"][0]
        assert Path(root["path"]) == source.parent.parent
        assert not list((project.folder / "images").iterdir())
        record = project.data["media"][0]
        assert record["root_id"] == root["id"]
        assert record["path"] == "Unterordner/bild.jpg"
        assert project.media_path(record) == source
        folder = images.media_list.nodes[f"{root['id']}:."]
        images.media_list.setCurrentItem(folder)
        images.source_folder_button.click()
        assert opened[-1] == source.parent.parent
        images.refresh_media_tree()
        images.source_folder_button.click()
        assert opened[-1] == source.parent.parent
        folder = images.media_list.nodes[f"{root['id']}:."]
        assert folder.isExpanded()
        folder.setCheckState(0, Qt.CheckState.Checked)
        wait_until(app, lambda: not images.labeling_preview.original.isNull())
        images.labeling_folder_button.click()
        assert opened[-1] == source.parent
        assert window.save_project()
        saved_id = record["id"]
        assert window.load_project(project.folder)
        wait_until(app, lambda: len(images.media_list.image_items()) == 1)
        assert window.project.data["media"][0]["id"] == saved_id
        assert images.gallery_ids == [saved_id]
        assert source.read_bytes() == original
        assert not list((project.folder / "images").iterdir())
    finally:
        window.close()


def test_missing_folder_dialog_removes_only_orphan_references(app, tmp_path):
    project = Project.create(tmp_path / "project", "Projekt")
    internal = photo(project.folder / "images" / "intern.jpg")
    source = photo(tmp_path / "Fotos" / "extern.jpg", "blue")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        assert window.link_media_folder(source.parent)
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.media_list.image_items()) == 2)
        images.add_gallery(list(images.records))
        moved = tmp_path / "Fotos-verschoben"
        source.parent.rename(moved)
        wait_until(app, lambda: window.missing_media_dialog is not None)
        dialog = window.missing_media_dialog
        assert str(source.parent) in dialog.roots.item(0).text()
        dialog.remove_button.click()
        assert window.missing_media_dialog is None
        assert not project.data["media_roots"]
        assert len(project.data["media"]) == 1
        assert len(images.gallery_ids) == 1
        assert project.data["media"][0]["root_id"] is None
        assert internal.is_file()
        assert (moved / "extern.jpg").is_file()
        assert not Project.open(project.folder).data["media_roots"]
    finally:
        window.close()


def test_missing_source_can_be_kept_and_is_found_again_with_same_ids(app, tmp_path):
    project = Project.create(tmp_path / "project", "Projekt")
    source = photo(tmp_path / "Fotos" / "extern.jpg")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        assert window.link_media_folder(source.parent)
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.media_list.image_items()) == 1)
        identifier = project.data["media"][0]["id"]
        images.add_gallery([identifier])
        moved = tmp_path / "getrennt"
        source.parent.rename(moved)
        wait_until(app, lambda: window.missing_media_dialog is not None)
        window.missing_media_dialog.reject()
        assert len(project.data["media_roots"]) == 1
        assert images.gallery_ids == [identifier]
        assert images.gallery_list.item(0).data(Qt.ItemDataRole.UserRole)["missing"]
        moved.rename(source.parent)
        wait_until(app, lambda: identifier in images.available_ids)
        assert window.missing_media_dialog is None
        assert project.data["media"][0]["id"] == identifier
        assert images.gallery_ids == [identifier]
        source.parent.rename(moved)
        wait_until(app, lambda: window.missing_media_dialog is not None)
        moved.rename(source.parent)
        wait_until(app, lambda: window.missing_media_dialog is None)
    finally:
        if window.missing_media_dialog:
            window.missing_media_dialog.reject()
        window.close()


def test_remove_link_save_failure_preserves_links_gallery_and_files(app, tmp_path, monkeypatch):
    project = Project.create(tmp_path / "project", "Projekt")
    source = photo(tmp_path / "Fotos" / "extern.jpg")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        assert window.link_media_folder(source.parent)
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.media_list.image_items()) == 1)
        images.add_gallery(list(images.records))
        assert window.save_project()
        root_id = project.data["media_roots"][0]["id"]
        saved = list(images.gallery_ids)
        with monkeypatch.context() as patch:
            patch.setattr(project, "save", lambda: (_ for _ in ()).throw(OSError("Schreibfehler")))
            assert not window.remove_media_roots([root_id])
        assert project.data["media_roots"][0]["id"] == root_id
        assert images.gallery_ids == saved
        assert source.is_file()
        assert Project.open(project.folder).data["media_roots"][0]["id"] == root_id
    finally:
        window.close()
