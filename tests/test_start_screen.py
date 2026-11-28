"""Projektaktionen des Startbildschirms ohne Zugriff auf echte letzte Projekte."""

import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest

import display.app as gui
import display.start_screen as start_screen
from ki_local.project import Project


def test_start_guide_and_new_project_dialog_can_return_to_start(app):
    window = gui.MainWindow()
    window.show()
    app.processEvents()
    assert window.home_empty.isVisible()
    assert window.app_menus.isVisible()
    assert window.footer.isVisible()
    window.home_nav["guide"].click()
    assert window.home_nav["guide"].isChecked()
    assert not window.home_nav["recent"].isChecked()
    window.home_nav["recent"].click()
    assert window.home_empty.isVisible()
    seen = []

    def cancel():
        dialog = app.activeModalWidget()
        seen.append(dialog.windowTitle())
        dialog.reject()

    QTimer.singleShot(0, cancel)
    window.home_empty_new.click()
    assert seen == ["Neues Projekt"]
    assert window.project is None
    assert window.shell.currentIndex() == gui.HOME
    window.close()


def test_recent_project_row_opens_on_double_click_and_returns_to_start(app, tmp_path, monkeypatch):
    project = Project.create(tmp_path / "lesson", "Gefäße erkennen")
    start_screen.RECENT.write_text(
        json.dumps([{"name": project.data["name"], "path": str(project.folder / "project.json")}])
    )
    window = gui.MainWindow()
    monkeypatch.setattr(window, "ensure_project_models", lambda: None)
    window.show()
    app.processEvents()
    assert not window.home_empty.isVisible()
    listing = window.recent_list
    position = listing.visualItemRect(listing.item(0)).center()
    QTest.mouseClick(listing.viewport(), Qt.MouseButton.LeftButton, pos=position)
    QTest.mouseDClick(listing.viewport(), Qt.MouseButton.LeftButton, pos=position)
    app.processEvents()
    assert window.project.folder == project.folder
    assert window.shell.currentWidget() is window.workspace
    assert window.models_menu.menuAction().isEnabled()
    window.go_home()
    app.processEvents()
    assert window.shell.currentIndex() == gui.HOME
    assert window.app_menus.isVisible()
    assert window.footer.isVisible()
    assert window.recent_list.count() == 1
    window.close()


def test_new_project_dialog_creates_and_reports_existing_folder(app, tmp_path):
    dialog = start_screen.NewProjectDialog()
    assert not dialog.create_button.isEnabled()
    dialog.parent_folder.setText(str(tmp_path))
    dialog.name.setText("Gefäße erkennen")
    dialog.create()
    assert dialog.project.folder == tmp_path / "Gefäße-erkennen"
    again = start_screen.NewProjectDialog()
    again.parent_folder.setText(str(tmp_path))
    again.name.setText("Gefäße erkennen")
    again.create()
    assert again.project is None
    assert "leeren" in again.error.text()


def test_new_project_dialog_warns_about_cloud_synced_folders(app, tmp_path):
    dialog = start_screen.NewProjectDialog()
    dialog.parent_folder.setText(str(tmp_path / "OneDrive - Schule" / "Dokumente"))
    assert not dialog.sync_hint.isHidden()
    dialog.parent_folder.setText(str(tmp_path / "Dokumente"))
    assert dialog.sync_hint.isHidden()
