import os
import zipfile

import pytest
from PIL import Image

from ki_local.paths import configure_runtime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
configure_runtime()


@pytest.fixture(scope="session")
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def dataset(tmp_path):
    images = tmp_path / "images"
    images.mkdir()
    archive = tmp_path / "abgaben.zip"
    with zipfile.ZipFile(archive, "w") as labels:
        labels.writestr("classes.txt", "vase\nflasche\nschale\n")
        for index in range(6):
            Image.new("RGB", (40, 30), (index * 30, 20, 50)).save(images / f"foto_{index}.png")
            labels.writestr(f"foto_{index}.txt", f"{index % 3} 0.5 0.5 0.4 0.6\n")
    return images, archive, ["vase", "flasche", "schale"]


@pytest.fixture(autouse=True)
def isolated_recent_projects(tmp_path, monkeypatch):
    import display.start_screen as start_screen

    monkeypatch.setattr(start_screen, "RECENT", tmp_path / "recent-projects.json")


@pytest.fixture(autouse=True)
def release_test_windows(isolated_recent_projects):
    """Geschlossene Qt-Fenster nicht bis zum Ende der gesamten Testsitzung behalten."""
    yield
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        if widget.windowType() in (Qt.WindowType.Popup, Qt.WindowType.ToolTip):
            # Popups (z. B. der Vervollständigung) gehören ihrem Besitzer; der löscht sie.
            widget.hide()
            continue
        if widget.close():
            widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
