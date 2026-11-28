"""UI-Regressionen: reale Qt-Geometrie, gerenderte Farben und Bedienzustände."""

from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from display.app import MINIMUM_SIZE, MainWindow
from display.theme import ChoiceBox, ElidedLabel, apply_theme, primary
from ki_local.project import Project


def ratio(foreground, background):
    def luminance(color):
        rgb = [color.redF(), color.greenF(), color.blueF()]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return sum(c * w for c, w in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))

    low, high = sorted((luminance(foreground), luminance(background)))
    return (high + 0.05) / (low + 0.05)


@pytest.fixture
def themed(app):
    stylesheet, palette, font = app.styleSheet(), app.palette(), app.font()
    apply_theme(app)
    yield app
    app.setStyleSheet(stylesheet)
    app.setPalette(palette)
    app.setFont(font)


@pytest.fixture
def window(themed, tmp_path):
    window = MainWindow()
    window.activate_project(Project.create(tmp_path / "project", "UI-Prüfung"))
    window.resize(*MINIMUM_SIZE)
    window.show()
    themed.processEvents()
    yield window
    window.save_timer.stop()
    window.close()


def test_actual_button_and_placeholder_colors_reach_aa(themed):
    holder = QWidget()
    layout = QVBoxLayout(holder)
    normal = QPushButton("Weitere Aktion")
    action = QPushButton("Hauptaktion")
    primary(action)
    disabled = QPushButton("Voraussetzung fehlt")
    disabled.setEnabled(False)
    field = QLineEdit()
    field.setPlaceholderText("Nicht ausgewählt")
    for widget in (normal, action, disabled, field):
        layout.addWidget(widget)
    holder.show()
    themed.processEvents()
    for widget in (normal, action, disabled):
        pixels = widget.grab().toImage()
        background = pixels.pixelColor(8, pixels.height() // 2)
        group = QPalette.ColorGroup.Active if widget.isEnabled() else QPalette.ColorGroup.Disabled
        foreground = widget.palette().color(group, QPalette.ColorRole.ButtonText)
        assert ratio(foreground, background) >= 4.5
    pixels = field.grab().toImage()
    assert (
        ratio(field.palette().color(QPalette.ColorRole.PlaceholderText), pixels.pixelColor(4, 4))
        >= 4.5
    )
    holder.close()


def test_window_fits_small_laptop_screen_and_keeps_actions_reachable(window, themed):
    # 1366 × 768 bei 125 % Skalierung: etwa 1093 × 614 logische Pixel inklusive Taskleiste.
    assert window.minimumWidth() <= 1093 and window.minimumHeight() <= 575
    assert window.size().width() == MINIMUM_SIZE[0]
    for index in range(window.workspace.view_stack.count()):
        window.workspace.view_stack.setCurrentIndex(index)
        themed.processEvents()
        hint = window.minimumSizeHint()
        assert hint.width() <= MINIMUM_SIZE[0] and hint.height() <= MINIMUM_SIZE[1], index
    window.workspace.view_stack.setCurrentIndex(window.workspace.TRAINING)
    themed.processEvents()
    start = window.workspace.training_view.left_start_button
    areas = [area for area in window.findChildren(QScrollArea) if area.isAncestorOf(start)]
    for area in reversed(areas):
        area.ensureWidgetVisible(start)
        themed.processEvents()
    assert start.visibleRegion().boundingRect() == start.rect()
    assert window.footer.visibleRegion().boundingRect() == window.footer.rect()
    assert window.app_menus.visibleRegion().boundingRect() == window.app_menus.rect()


def test_middle_elision_retains_full_paths(themed):
    holder = QWidget()
    layout = QVBoxLayout(holder)
    filename = "unterrichtsmodell-fuer-den-kurs.pt"
    path = "/" + "langer-ordner/" * 30 + filename
    label = ElidedLabel(path)
    box = ChoiceBox()
    box.addItem(path, Path(path))
    for widget in (label, box):
        layout.addWidget(widget)
    holder.resize(340, 160)
    holder.show()
    themed.processEvents()
    assert label.text() == path and label.toolTip() == path
    assert "…" in QLabel.text(label)
    assert QLabel.text(label).endswith(filename)
    assert box.currentData() == Path(path)
    assert box.findData(Path(path)) == 0
    label.clear()
    label.resize(250, label.height())
    themed.processEvents()
    assert label.text() == "" and QLabel.text(label) == ""
    holder.close()


def test_focus_is_drawn_on_menus_icons_and_slider(window, themed):
    window.resize(1200, 800)
    window.workspace.view_stack.setCurrentIndex(window.workspace.TRAINING)
    view = window.workspace.training_view
    for control in (view.model_name, view.left_start_button):
        window.setFocus()
        themed.processEvents()
        # Ohne beschriftete Bilder ist der Start gesperrt; hier geht es nur um den Fokus.
        view.set_blocked("")
        before = control.grab().toImage()
        control.setFocus(Qt.FocusReason.TabFocusReason)
        themed.processEvents()
        after = control.grab().toImage()
        assert control.hasFocus()
        assert before != after, control.objectName()
    menu = window.models_menu
    menu.popup(window.app_menus.mapToGlobal(window.app_menus.rect().bottomLeft()))
    themed.processEvents()
    assert menu.isVisible()
    QTest.keyClick(menu, Qt.Key.Key_Escape)
    themed.processEvents()
    assert not menu.isVisible()
    row = view.parameters.rows["epochs"]
    row.checkbox.setChecked(True)
    scroll = view.findChild(QScrollArea, "trainingAttributeScroll")
    scroll.ensureWidgetVisible(row.slider)
    row.slider.setFocus(Qt.FocusReason.TabFocusReason)
    themed.processEvents()
    assert row.slider.hasFocus()
    value = row.value()
    QTest.keyClick(row.slider, Qt.Key.Key_Right)
    assert row.value() == value + 1


def test_shortcut_labels_follow_the_platform(monkeypatch):
    import display.shortcuts as shortcuts

    monkeypatch.setattr(shortcuts, "MAC", False)
    assert shortcuts.key_text("Ctrl+Shift+S") == "Strg+Umschalt+S"
    monkeypatch.setattr(shortcuts, "MAC", True)
    assert "Strg" not in shortcuts.key_text("Ctrl+1")
