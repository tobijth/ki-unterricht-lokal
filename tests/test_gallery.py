import json

from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest

import display.app as gui
from display.gallery import MEDIA_MIME
from ki_local.media import scan_images
from ki_local.project import Project
from tests.gui_helpers import wait_until


def photo(path, color="#888888"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (160, 100), color).save(path)
    return path


def drop(app, widget, mime):
    enter = QDragEnterEvent(
        QPoint(20, 20),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    app.sendEvent(widget.viewport(), enter)
    event = QDropEvent(
        QPointF(20, 20),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    app.sendEvent(widget.viewport(), event)
    return enter.isAccepted() and event.isAccepted()


def test_annotation_status_requires_valid_unambiguous_saved_labels(tmp_path):
    project = Project.create(tmp_path / "project", "Galerie")
    valid = photo(project.folder / "images" / "fertig.jpg")
    missing = photo(project.folder / "images" / "offen.jpg")
    invalid = photo(project.folder / "images" / "fehler.jpg")
    background = photo(project.folder / "images" / "hintergrund.jpg")
    labels = project.folder / "labels"
    labels.mkdir()
    (labels / "fertig.txt").write_text("0 0.5 0.5 0.4 0.6\n")
    (labels / "fehler.txt").write_text("0 0.5 0.5 3 4\n")
    (labels / "hintergrund.txt").write_text("")
    result = scan_images(project.folder)["annotations"]
    assert result[valid]["state"] == "labeled"
    assert result[valid]["boxes"] == 1
    assert result[missing]["state"] == "unlabeled"
    assert result[invalid]["state"] == "invalid"
    assert result[background]["state"] == "labeled"
    assert result[background]["boxes"] == 0
    photo(valid.with_suffix(".png"))
    assert scan_images(project.folder)["annotations"][valid]["state"] == "invalid"


def test_gallery_drop_status_pixels_preview_and_reopen(app, tmp_path):
    project = Project.create(tmp_path / "project", "Galerie")
    photo(project.folder / "images" / "fertig.jpg")
    photo(project.folder / "images" / "offen.jpg")
    labels = project.folder / "labels"
    labels.mkdir()
    (labels / "fertig.txt").write_text("0 0.5 0.5 0.4 0.6\n")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.media_list.image_items()) == 2)
        source_items = [images.media_list.image_items()[row] for row in range(2)]
        mime = images.media_list.mimeData(source_items)
        assert drop(app, images.gallery_list, mime)
        assert len(images.gallery_ids) == 2
        assert images.gallery_list.count() == 2
        assert drop(app, images.gallery_list, mime)
        assert images.gallery_list.count() == 2
        assert len(list((project.folder / "images").iterdir())) == 2
        gallery = images.gallery_list
        wait_until(
            app,
            lambda: len(gallery.thumbnails) == 2 and images.labeling_content.currentIndex() == 1,
        )
        assert not images.labeling_preview.original.isNull()
        app.processEvents()
        pixels = gallery.viewport().grab().toImage()
        colors = {}
        for row in range(2):
            item = gallery.item(row)
            record = item.data(Qt.ItemDataRole.UserRole)
            rect = gallery.visualItemRect(item)
            colors[record["annotation"]["state"]] = pixels.pixelColor(
                rect.left() + 30, rect.top() + 30
            )
        assert colors["labeled"].green() > colors["labeled"].red()
        assert colors["unlabeled"].red() > colors["unlabeled"].green()
        saved_ids = list(images.gallery_ids)
        selected = images.selected_image
        assert window.save_project()
        assert window.load_project(project.folder)
        wait_until(app, lambda: len(images.media_list.image_items()) == 2 and gallery.count() == 2)
        assert images.gallery_ids == saved_ids
        assert images.selected_image == selected
        # Removing a gallery reference never removes the source from the project.
        images.remove_gallery([saved_ids[0]])
        assert gallery.count() == 1
        assert len(images.media_list.image_items()) == 2
        assert len(list((project.folder / "images").iterdir())) == 2
    finally:
        window.close()


def test_gallery_rejects_foreign_ids_and_updates_when_labels_change(app, tmp_path):
    project = Project.create(tmp_path / "project", "Galerie")
    source = photo(project.folder / "bild.jpg")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.media_list.image_items()) == 1)
        item = images.media_list.image_items()[0]
        images.media_list.setCurrentItem(item)
        QTest.keyClick(images.media_list, Qt.Key.Key_Return)
        assert images.gallery_list.count() == 1
        mime = QMimeData()
        mime.setData(
            MEDIA_MIME,
            json.dumps({"project": "/anderes-projekt", "ids": images.gallery_ids}).encode(),
        )
        assert not drop(app, images.gallery_list, mime)
        label = source.with_suffix(".txt")
        label.write_text("0 0.5 0.5 0.3 0.3\n")
        wait_until(
            app, lambda: images.records[images.gallery_ids[0]]["annotation"]["state"] == "labeled"
        )
        label.write_text("falsch\n")
        wait_until(
            app, lambda: images.records[images.gallery_ids[0]]["annotation"]["state"] == "invalid"
        )
        source.unlink()
        wait_until(app, lambda: len(images.media_list.image_items()) == 0)
        record = images.gallery_list.item(0).data(Qt.ItemDataRole.UserRole)
        assert record["missing"]
        assert images.gallery_list.count() == 1
    finally:
        window.close()


def test_gallery_loads_visible_thumbnails_and_keeps_scroll_when_status_changes(app, tmp_path):
    project = Project.create(tmp_path / "project", "Galerie")
    for number in range(60):
        photo(project.folder / "images" / f"bild_{number:02d}.jpg")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.resize(1000, 730)
        window.show()
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.media_list.image_items()) == 60)
        images.add_gallery(
            [
                images.media_list.image_items()[row].data(0, Qt.ItemDataRole.UserRole)
                for row in range(60)
            ]
        )
        gallery = images.gallery_list
        wait_until(app, lambda: len(gallery.thumbnails) >= 8)
        assert len(gallery.thumbnails) < 60
        gallery.scrollToBottom()
        last = gallery.item(59).data(Qt.ItemDataRole.UserRole)
        wait_until(app, lambda: gallery.key(last, "thumb") in gallery.thumbnails)
        position = gallery.verticalScrollBar().value()
        label = project.folder / "images" / "bild_00.txt"
        label.write_text("0 0.5 0.5 0.3 0.3\n")
        first = images.gallery_ids[0]
        wait_until(app, lambda: images.records[first]["annotation"]["state"] == "labeled")
        assert gallery.verticalScrollBar().value() == position
        assert len(gallery.thumbnails) <= 128
    finally:
        window.close()
