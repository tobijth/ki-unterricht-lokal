from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QPointF
from PySide6.QtGui import QEnterEvent, QHelpEvent
from PySide6.QtWidgets import QApplication

import display.app as gui
from ki_local.project import Project
from tests.gui_helpers import wait_until


def enter(widget):
    point = QPointF(2, 2)
    QApplication.sendEvent(widget, QEnterEvent(point, point, widget.mapToGlobal(point)))


def tooltip(widget, pos=None):
    pos = pos or QPoint(2, 2)
    event = QHelpEvent(QEvent.Type.ToolTip, pos, widget.mapToGlobal(pos))
    return QApplication.sendEvent(widget, event)


def test_tooltips_appear_in_status_bar_and_restore_last_message(app, tmp_path):
    project = Project.create(tmp_path / "project", "Tipps")
    Image.new("RGB", (80, 60), "gray").save(project.folder / "images" / "foto.png")
    window = gui.MainWindow()
    try:
        window.activate_project(project)
        window.workspace.view_stack.setCurrentIndex(window.workspace.IMAGES)
        window.show()
        images = window.workspace.image_workspace
        wait_until(app, lambda: len(images.available_ids) == 1)
        images.add_gallery(list(images.available_ids))
        bar, status = window.footer, window.status
        window.status.setText("Projekt geöffnet")
        button = images.next_open_button
        enter(button)
        assert bar.currentMessage() == "Nächstes offenes Bild · N"
        assert not status.isVisible()
        QApplication.sendEvent(button, QEvent(QEvent.Type.Leave))
        assert bar.currentMessage() == "" and status.isVisible()
        assert status.text() == "Projekt geöffnet"
        # Verzögerte Tooltips werden abgefangen, auch für deaktivierte Knöpfe.
        images.editor.delete_button.setEnabled(False)
        assert tooltip(images.editor.delete_button) is True
        assert bar.currentMessage().startswith("Ausgewählte Ebene löschen")
        # Galerie-Einträge zeigen ihren mehrzeiligen Tooltip einzeilig.
        gallery = images.gallery_list
        rect = gallery.visualItemRect(gallery.item(0))
        assert tooltip(gallery.viewport(), rect.center()) is True
        assert bar.currentMessage().endswith("foto.png · Offen")
    finally:
        window.close()
