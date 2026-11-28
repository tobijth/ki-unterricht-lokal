from uuid import uuid4

from PIL import Image
from PySide6.QtWidgets import QToolButton

import display.app as gui
from data_tools.prepare import prepare_dataset
from data_tools.project_dataset import inspect_project_dataset, project_training_snapshot
from display.media_tree import IDS_ROLE
from ki_local.annotations import create_class, set_boxes
from ki_local.project import Project
from tests.gui_helpers import wait_until


def labeled_project(tmp_path, count=10):
    project = Project.create(tmp_path / "project", "Rollen")
    for index in range(count):
        folder = project.folder / "images" / ("serie" if index < 4 else "einzeln")
        folder.mkdir(exist_ok=True)
        Image.new("RGB", (64, 48), (index * 20, 90, 120)).save(folder / f"bild{index}.png")
    return project


def label_all(window, images):
    project = window.project
    vase, _ = create_class(project, "Vase")
    for record in project.data["media"]:
        box = {"id": uuid4().hex, "class_id": vase["id"], "rect": [0.2, 0.2, 0.5, 0.5]}
        set_boxes(project, record["id"], [{**box, "visible": True}])
    window.media.request_scan()


def test_roles_filters_live_check_and_fix_buttons(app, tmp_path):
    project = labeled_project(tmp_path)
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.show()
        images = window.workspace.image_workspace
        training = window.workspace.training_view
        wait_until(app, lambda: len(images.available_ids) == 10)
        label_all(window, images)
        images.add_gallery(sorted(images.available_ids))
        wait_until(app, lambda: images.gallery_count.text() == "10 / 10 beschriftet")
        wait_until(
            app, lambda: window.overview.text() == "10 / 10 beschriftet · 1 Klasse · 0 Modelle"
        )
        training.refresh_project_data()
        assert training.project_split_summary.text() == "8 Training · 2 Validierung"
        assert training.left_start_button.isEnabled()

        # Ganzen Ordner (Fotoserie) per Ordnermenü der Validierung zuordnen.
        serie = next(
            item
            for item in images.media_list.nodes.values()
            if item.text(0) == "serie" and item.data(0, IDS_ROLE)
        )
        ids = list(serie.data(0, IDS_ROLE))
        menu = images.role_menu(ids, None)
        next(a for a in menu.actions() if a.text() == "Validierung").trigger()
        assert all(project.data["splits"][i] == "val" for i in ids)
        assert training.project_split_summary.text().startswith("6 Training · 4 Validierung")
        # 4 von 10 sind fest Validierung: noch erlaubt (40 %), ab dem fünften Warnung.
        assert not training.split_issues.isVisible() or "Viele" not in _issues(training)
        extra = next(i for i in sorted(images.available_ids) if i not in ids)
        images.set_roles([extra], "val")
        assert "Viele feste Validierungsbilder" in _issues(training)
        assert training.left_start_button.isEnabled()  # Warnung blockiert nicht

        # Filter über den Lösungsknopf: Bilderbereich zeigt nur Validierungsbilder.
        _fix_button(training, "Validierungsbilder zeigen").click()
        assert window.workspace.view_stack.currentIndex() == window.workspace.IMAGES
        assert images.gallery_list.count() == 5
        assert images.gallery_count.text() == "5 von 10 · Fest: Validierung"

        # Alles fest ins Training: kein Validierungsbild → Start gesperrt mit Lösung.
        images.set_roles(sorted(images.available_ids), "train")
        assert "Kein Validierungsbild" in _issues(training)
        assert not training.left_start_button.isEnabled()
        assert "Kein Validierungsbild" in training.left_start_button.toolTip()
        _fix_button(training, "Feste Rollen zurücksetzen").click()
        assert not project.data["splits"]
        assert training.left_start_button.isEnabled()
        images.set_filter("all")
        assert images.gallery_list.count() == 10
        # Auswahlfeld im Beschriftungskopf setzt die Rolle des geöffneten Bildes.
        images.gallery_list.setCurrentRow(0)
        wait_until(app, lambda: images.selected_image and images.role_chip.isVisible())
        assert images.role_chip.currentText() == "Automatisch"
        images.role_chip.activated.emit(images.role_chip.findData("test"))
        assert project.data["splits"][images.selected_image] == "test"
        assert images.role_chip.currentText() == "Test"
    finally:
        window.close()


def test_test_images_never_enter_the_dataset(tmp_path):
    project = Project.create(tmp_path / "project", "Test")
    vase, _ = create_class(project, "Vase")
    for index in range(6):
        path = project.folder / "images" / f"bild{index}.png"
        Image.new("RGB", (64, 48), (index * 30, 10, 10)).save(path)
        record = project.record("media", path, name=path.name)
        box = {"id": uuid4().hex, "class_id": vase["id"], "rect": [0.1, 0.1, 0.5, 0.5]}
        set_boxes(project, record["id"], [{**box, "visible": True}])
    media = project.data["media"]
    project.data["splits"] = {media[0]["id"]: "test", media[1]["id"]: "val"}
    snapshot = project_training_snapshot(project)
    assert len(snapshot["samples"]) == 5 and len(snapshot["test"]) == 1
    data = prepare_dataset(inspect_project_dataset(snapshot), tmp_path / "out", 0.2, 1)
    names = {p.name for p in (data.parent / "images").rglob("*.png")}
    assert len(names) == 5
    import json

    manifest = json.loads((data.parent / "manifest.json").read_text())
    assert manifest["fixed_roles"] == {"train": 0, "val": 1}
    assert "bild1.png" in {item["source"] for item in manifest["splits"]["val"]}
    assert "bild0.png" not in {
        item["source"] for split in manifest["splits"].values() for item in split
    }


def _issues(training):
    labels = training.split_issues.findChildren(type(training.project_scope))
    return " ".join(label.text() for label in labels)


def _fix_button(training, text):
    return next(b for b in training.split_issues.findChildren(QToolButton) if b.text() == text)
