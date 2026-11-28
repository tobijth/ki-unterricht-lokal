from copy import deepcopy

import pytest
from PIL import Image
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

import display.app as gui
from display.theme import apply_theme
from ki_local.annotations import create_class, validate_annotations
from ki_local.project import Project
from tests.gui_helpers import wait_until


@pytest.fixture
def labeled_workspace(app, tmp_path):
    apply_theme(app)
    project = Project.create(tmp_path / "project", "Beschriften")
    source = project.folder / "images" / "foto.png"
    Image.new("RGB", (400, 300), "#999999").save(source)
    window = gui.MainWindow()
    window.activate_project(project)
    window.workspace.view_stack.setCurrentIndex(3)
    window.show()
    images = window.workspace.image_workspace
    wait_until(app, lambda: len(images.available_ids) == 1)
    identifier = next(iter(images.available_ids))
    images.add_gallery([identifier])
    wait_until(app, lambda: images.labeling_content.currentIndex() == 1)
    yield window, images, images.editor, identifier
    window.close()


def add_class(editor, name):
    editor.class_search.setEditText(name)
    editor.create_class_button.click()
    return editor.active_class


def drag_box(app, canvas, start=(0.15, 0.15), end=(0.65, 0.7)):
    rect = canvas.image_rect
    first = canvas.mapFromScene(QPointF(rect.width() * start[0], rect.height() * start[1]))
    last = canvas.mapFromScene(QPointF(rect.width() * end[0], rect.height() * end[1]))
    QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=first)
    QTest.mouseMove(canvas.viewport(), last, 20)
    QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=last)
    app.processEvents()


def test_selected_class_is_applied_automatically_to_drawn_rectangle(app, labeled_workspace):
    window, images, editor, identifier = labeled_workspace
    first = add_class(editor, "Amphora")
    second = add_class(editor, "Henkel")
    editor.class_search.setCurrentIndex(editor.class_search.findData(first))
    drag_box(app, editor.canvas)
    assert len(editor.boxes) == 1
    box = editor.boxes[0]
    assert box["class_id"] == first and first != second
    assert box["rect"] == pytest.approx([0.15, 0.15, 0.5, 0.55], abs=0.01)
    assert images.records[identifier]["annotation"]["state"] == "labeled"
    assert editor.box_rows() == 1
    assert window.project.data["annotations"][identifier]["boxes"] == editor.boxes
    # A second class is used directly, without a post-drawing dialog.
    editor.class_search.setCurrentIndex(editor.class_search.findData(second))
    drag_box(app, editor.canvas, (0.76, 0.15), (0.94, 0.42))
    assert len(editor.boxes) == 2
    assert editor.boxes[-1]["class_id"] == second
    assert app.activeModalWidget() is None
    assert len(window.project.data["annotation_classes"]) == 2
    add_class(editor, " amphora ")
    assert len(window.project.data["annotation_classes"]) == 2


def test_hide_delete_undo_and_reopen_preserve_project_annotations(app, labeled_workspace):
    window, images, editor, identifier = labeled_workspace
    add_class(editor, "Gefäß")
    drag_box(app, editor.canvas)
    box_id = editor.boxes[0]["id"]
    editor.visibility_buttons[box_id].click()
    wait_until(app, lambda: not editor.boxes[0]["visible"])
    assert images.records[identifier]["annotation"]["state"] == "labeled"
    assert window.save_project()
    assert window.load_project(window.project.folder)
    wait_until(app, lambda: images.labeling_content.currentIndex() == 1 and editor.box_rows() == 1)
    assert not editor.boxes[0]["visible"]
    assert editor.boxes[0]["id"] == box_id
    editor.select_box(box_id)
    editor.delete_button.click()
    wait_until(app, lambda: editor.box_rows() == 0)
    assert images.records[identifier]["annotation"]["state"] == "unlabeled"
    editor.stacks[identifier].undo()
    wait_until(app, lambda: editor.box_rows() == 1)
    assert editor.boxes[0]["id"] == box_id
    assert not editor.boxes[0]["visible"]
    assert images.records[identifier]["annotation"]["state"] == "labeled"
    assert window.save_project()
    reopened = Project.open(window.project.folder)
    assert reopened.data["annotations"][identifier]["boxes"] == editor.boxes


def test_rectangle_can_be_resized_and_moved_and_small_clicks_add_nothing(app, labeled_workspace):
    _window, _images, editor, _identifier = labeled_workspace
    add_class(editor, "Gefäß")
    drag_box(app, editor.canvas)
    initial = deepcopy(editor.boxes[0]["rect"])
    # Drag the selected bottom-right corner.
    drag_box(app, editor.canvas, (0.65, 0.7), (0.85, 0.86))
    assert len(editor.boxes) == 1
    resized = editor.boxes[0]["rect"]
    assert resized[:2] == pytest.approx(initial[:2], abs=0.01)
    assert resized[2] > initial[2] and resized[3] > initial[3]
    # Drag its left edge, away from the resize handles.
    drag_box(app, editor.canvas, (0.15, 0.5), (0.25, 0.55))
    moved = editor.boxes[0]["rect"]
    assert moved[0] > resized[0]
    assert moved[2:] == pytest.approx(resized[2:], abs=0.01)
    drag_box(app, editor.canvas, (0.5, 0.5), (0.5, 0.5))
    assert len(editor.boxes) == 1


def test_unmatched_class_text_blocks_drawing_instead_of_using_previous_class(
    app, labeled_workspace
):
    _window, _images, editor, _identifier = labeled_workspace
    add_class(editor, "Gefäß")
    editor.class_search.setEditText("Neue noch nicht angelegte Klasse")
    drag_box(app, editor.canvas)
    assert not editor.boxes
    assert editor.error.isVisible()


def test_linked_image_and_existing_yolo_are_not_modified_by_layer_edits(app, tmp_path):
    project = Project.create(tmp_path / "project", "Verknüpft")
    source = tmp_path / "Fotos"
    source.mkdir()
    image = source / "foto.jpg"
    Image.new("RGB", (400, 300), "gray").save(image)
    label = source / "foto.txt"
    label.write_text("0 0.5 0.5 0.5 0.5\n")
    originals = {path: path.read_bytes() for path in source.iterdir()}
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        assert window.link_media_folder(source)
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.available_ids) == 1)
        identifier = next(iter(images.available_ids))
        images.add_gallery([identifier])
        editor = images.editor
        wait_until(
            app, lambda: editor.box_rows() == 1 and images.labeling_content.currentIndex() == 1
        )
        editor.delete_button.click()
        wait_until(app, lambda: not editor.boxes)
        assert window.save_project()
        window.media.request_scan()
        wait_until(app, lambda: window.media.worker is None and not window.media.pending_scan)
        assert images.records[identifier]["annotation"]["state"] == "unlabeled"
        assert {path: path.read_bytes() for path in source.iterdir()} == originals
        assert not project.data["annotations"][identifier]["boxes"]
    finally:
        window.close()


def test_invalid_annotation_geometry_is_rejected(tmp_path):
    project = Project.create(tmp_path / "project", "Test")
    cls, _ = create_class(project, "Gefäß")
    project.data["annotations"] = {
        "media-id": {
            "boxes": [
                {
                    "id": "box-id",
                    "class_id": cls["id"],
                    "rect": [0.9, 0.1, 0.4, 0.3],
                    "visible": True,
                }
            ]
        }
    }
    with pytest.raises(ValueError, match="außerhalb"):
        validate_annotations(project.data)


def test_layers_are_grouped_by_class_and_collapse(app, labeled_workspace):
    _window, _images, editor, _identifier = labeled_workspace
    vase = add_class(editor, "Vase")
    drag_box(app, editor.canvas)
    henkel = add_class(editor, "Henkel")
    drag_box(app, editor.canvas, (0.7, 0.1), (0.9, 0.3))
    drag_box(app, editor.canvas, (0.7, 0.5), (0.9, 0.8))
    wait_until(app, lambda: editor.box_rows() == 3)
    assert editor.layers.count() == 5  # zwei Klassenköpfe
    editor.toggle_group(henkel)
    assert editor.box_rows() == 1
    # Ein im Bild gewählter Kasten klappt seine Gruppe wieder auf.
    editor.select_box(editor.boxes[-1]["id"])
    wait_until(app, lambda: editor.box_rows() == 3)
    editor.collapse_button.click()
    assert editor.box_rows() == 0 and editor.collapsed == {vase, henkel}
    editor.collapse_button.click()
    assert editor.box_rows() == 3
    # Klasse ausblenden ist ein Undo-Schritt für alle Kästen der Klasse.
    editor.group_visibility_buttons[henkel].click()
    wait_until(app, lambda: not editor.boxes[-1]["visible"])
    assert [box["visible"] for box in editor.boxes] == [True, False, False]
    editor.show_all_button.click()
    wait_until(app, lambda: all(box["visible"] for box in editor.boxes))
    editor.show_all_button.click()
    wait_until(app, lambda: not any(box["visible"] for box in editor.boxes))


def test_class_of_existing_box_can_be_changed_and_undone(app, labeled_workspace):
    window, _images, editor, identifier = labeled_workspace
    vase = add_class(editor, "Vase")
    drag_box(app, editor.canvas)
    henkel = add_class(editor, "Henkel")
    box_id = editor.boxes[0]["id"]
    # Klassenwahl allein ändert vorhandene Kästen nicht.
    assert editor.boxes[0]["class_id"] == vase
    editor.select_box(box_id)
    assert editor.class_button.isEnabled()
    editor.change_class(box_id, henkel)
    wait_until(app, lambda: editor.boxes[0]["class_id"] == henkel)
    assert window.project.data["annotations"][identifier]["boxes"][0]["class_id"] == henkel
    editor.undo()
    wait_until(app, lambda: editor.boxes[0]["class_id"] == vase)


def test_background_image_counts_as_labeled_and_trains(app, labeled_workspace, tmp_path):
    from data_tools.project_dataset import project_training_snapshot

    window, images, editor, identifier = labeled_workspace
    add_class(editor, "Vase")
    assert editor.background_button.isEnabled()
    editor.background_button.click()
    wait_until(app, lambda: images.records[identifier]["annotation"]["state"] == "labeled")
    assert window.project.data["annotations"][identifier]["background"] is True
    snapshot = project_training_snapshot(window.project)
    assert [sample["label"] for sample in snapshot["samples"]] == [""]
    # Ein gezeichneter Kasten hebt die Markierung auf; Rückgängig stellt sie wieder her.
    drag_box(app, editor.canvas)
    wait_until(app, lambda: len(editor.boxes) == 1)
    assert "background" not in window.project.data["annotations"][identifier]
    assert not editor.background_button.isEnabled()
    editor.undo()
    wait_until(app, lambda: not editor.boxes and editor.background)
    assert editor.background_button.isChecked()
    editor.background_button.click()
    wait_until(app, lambda: images.records[identifier]["annotation"]["state"] == "unlabeled")


def test_background_with_boxes_is_rejected(tmp_path):
    project = Project.create(tmp_path / "project", "Test")
    cls, _ = create_class(project, "Gefäß")
    box = {"id": "b", "class_id": cls["id"], "rect": [0.1, 0.1, 0.2, 0.2], "visible": True}
    project.data["annotations"] = {"m": {"boxes": [box], "background": True}}
    with pytest.raises(ValueError, match="Hintergrundbild"):
        validate_annotations(project.data)


def test_keyboard_navigation_and_class_digits(app, tmp_path):
    apply_theme(app)
    project = Project.create(tmp_path / "project", "Navigation")
    for name in ("a.png", "b.png", "c.png"):
        Image.new("RGB", (120, 90), "#777777").save(project.folder / "images" / name)
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.available_ids) == 3)
        ordered = sorted(images.available_ids, key=lambda i: images.records[i]["path"])
        images.add_gallery(ordered)
        images.gallery_list.setCurrentRow(0)
        images.gallery_list.setFocus()
        wait_until(app, lambda: images.selected_image == ordered[0])
        QTest.keyClick(images.gallery_list, Qt.Key.Key_D)
        wait_until(app, lambda: images.selected_image == ordered[1])
        QTest.keyClick(images.gallery_list, Qt.Key.Key_A)
        wait_until(app, lambda: images.selected_image == ordered[0])
        # Erstes Bild als Hintergrund markieren; N springt zum nächsten offenen Bild.
        editor = images.editor
        add_class(editor, "Vase")
        add_class(editor, "Henkel")
        wait_until(app, lambda: editor.background_button.isEnabled())
        editor.background_button.click()
        images.gallery_list.setCurrentRow(2)
        wait_until(app, lambda: images.selected_image == ordered[2])
        images.gallery_list.setFocus()
        QTest.keyClick(images.gallery_list, Qt.Key.Key_N)
        wait_until(app, lambda: images.selected_image == ordered[1])
        QTest.keyClick(images.gallery_list, Qt.Key.Key_1)
        assert editor.class_search.currentText() == "Vase"
        QTest.keyClick(images.gallery_list, Qt.Key.Key_2)
        assert editor.class_search.currentText() == "Henkel"
        # In der Klassensuche bleiben Ziffern und Buchstaben normale Eingabe.
        editor.class_search.lineEdit().setFocus()
        editor.class_search.setEditText("")
        QTest.keyClicks(editor.class_search.lineEdit(), "Krug2d")
        assert editor.class_search.currentText() == "Krug2d"
        assert images.selected_image == ordered[1]
    finally:
        window.close()


def test_class_rename_recolor_merge_and_delete(app, labeled_workspace, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from ki_local.annotations import class_usage, rename_class

    window, images, editor, identifier = labeled_workspace
    vase = add_class(editor, "Vase")
    drag_box(app, editor.canvas)
    henkel = add_class(editor, "Henkl")
    drag_box(app, editor.canvas, (0.7, 0.1), (0.9, 0.3))
    project = window.project
    editor.apply_class(rename_class, henkel, "Henkel")
    assert editor.class_search.itemText(1) == "Henkel"
    editor.apply_class(rename_class, henkel, "vase")
    assert editor.error.isVisible() and "gibt es schon" in editor.error.text()
    from ki_local.annotations import recolor_class

    editor.apply_class(recolor_class, vase, "#123456")
    assert project.data["annotation_classes"][0]["color"] == "#123456"
    # Zusammenführen: der Henkel-Kasten wird zur Vase, die Klasse verschwindet.
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    editor.merge_class(henkel, {"id": vase, "name": "Vase"})
    assert [box["class_id"] for box in editor.boxes] == [vase, vase]
    assert [c["name"] for c in project.data["annotation_classes"]] == ["Vase"]
    assert class_usage(project, vase) == (2, 1)
    assert not editor.stacks  # alte Rückgängig-Schritte verworfen
    # Löschen entfernt die Rechtecke; das Bild wird wieder offen.
    editor.delete_class(vase)
    assert not editor.boxes and not project.data["annotation_classes"]
    wait_until(app, lambda: images.records[identifier]["annotation"]["state"] == "unlabeled")
    validate_annotations(project.data)


def test_class_delete_can_be_cancelled(app, labeled_workspace, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    window, _images, editor, _identifier = labeled_workspace
    vase = add_class(editor, "Vase")
    drag_box(app, editor.canvas)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Cancel)
    editor.delete_class(vase)
    assert len(editor.boxes) == 1 and window.project.data["annotation_classes"]


def test_copy_boxes_from_previous_image_and_crosshair(app, tmp_path):
    apply_theme(app)
    project = Project.create(tmp_path / "project", "Serie")
    for name in ("a.png", "b.png"):
        Image.new("RGB", (200, 150), "#777777").save(project.folder / "images" / name)
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(3)
        window.show()
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.available_ids) == 2)
        first, second = sorted(images.available_ids, key=lambda i: images.records[i]["path"])
        images.add_gallery([first, second])
        images.gallery_list.setCurrentRow(0)
        editor = images.editor
        wait_until(app, lambda: images.selected_image == first and editor.canvas.image_rect.width())
        add_class(editor, "Vase")
        assert editor.copy_bar.isHidden()
        drag_box(app, editor.canvas)
        # Fadenkreuz folgt der Maus, solange eine Klasse aktiv ist.
        canvas = editor.canvas
        point = canvas.mapFromScene(QPointF(10, 10))
        QTest.mouseMove(canvas.viewport(), point)
        assert canvas.crosshair == point
        images.gallery_list.setCurrentRow(1)
        wait_until(app, lambda: images.selected_image == second and editor.record["id"] == second)
        assert not editor.copy_bar.isHidden()
        assert editor.copy_label.text() == "1 Rechteck vom vorherigen Bild übernehmen?"
        assert "„a.png“" in editor.copy_button.toolTip()
        original = window.project.data["annotations"][first]["boxes"][0]
        editor.copy_button.click()
        wait_until(app, lambda: editor.copy_bar.isHidden())
        copied = window.project.data["annotations"][second]["boxes"]
        assert len(copied) == 1 and copied[0]["rect"] == original["rect"]
        assert copied[0]["id"] != original["id"]
        editor.undo()
        assert not editor.boxes
    finally:
        window.close()
