import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ki_local.filenames import project_slug
from ki_local.paths import ROOT
from ki_local.platforms import application_data_dir


@pytest.mark.parametrize(
    ("platform", "relative"),
    [
        ("win32", "AppData/Local/KI-Werkstatt"),
        ("darwin", "Library/Application Support/KI-Werkstatt"),
        ("linux", ".local/share/KI-Werkstatt"),
    ],
)
def test_installed_package_uses_system_user_directory(tmp_path, platform, relative):
    assert application_data_dir(platform=platform, environment={}, home=tmp_path) == (
        tmp_path / relative
    )


@pytest.mark.parametrize(
    ("platform", "key"), [("win32", "LOCALAPPDATA"), ("linux", "XDG_DATA_HOME")]
)
def test_user_directory_respects_system_overrides(tmp_path, platform, key):
    destination = tmp_path / "Benutzerdaten"
    assert (
        application_data_dir(platform=platform, environment={key: str(destination)}, home=tmp_path)
        == destination / "KI-Werkstatt"
    )


@pytest.mark.parametrize("name", ["CON", "con", "PRN", "COM1", "LPT9"])
def test_project_names_are_portable_even_when_created_on_linux(name):
    assert project_slug(name).startswith("Projekt-")
    assert project_slug("Gefäße erkennen") == "Gefäße-erkennen"
    assert project_slug('Fotos: "Vasen" / 2026') == "Fotos-Vasen-2026"


def test_project_default_lives_outside_the_program(app, tmp_path, monkeypatch):
    from display.app import NewProjectDialog
    from display.locations import QStandardPaths, default_projects_dir

    documents = tmp_path / "Dokumente"
    monkeypatch.setattr(QStandardPaths, "writableLocation", lambda _: str(documents))
    dialog = NewProjectDialog()
    try:
        assert Path(dialog.parent_folder.text()) == default_projects_dir()
        assert default_projects_dir() == documents / "KI-Werkstatt-Projekte"
        assert not default_projects_dir().is_relative_to(ROOT)
        assert not documents.exists()  # Showing the dialog creates no user files.
    finally:
        dialog.close()


def test_starter_isolates_runtime_and_forwards_arguments_from_another_directory(tmp_path):
    program = tmp_path / "Programm mit Leerzeichen – Übung"
    program.mkdir()
    recorder = tmp_path / "record.py"
    trace = tmp_path / "trace.json"
    recorder.write_text(
        "import json,os,sys\n"
        "from pathlib import Path\n"
        "Path(os.environ['KI_TEST_TRACE']).write_text(json.dumps({"
        "'args':sys.argv[1:], 'cwd':os.getcwd(), "
        "'env':{k:v for k,v in os.environ.items() if k.startswith('UV_') "
        "or k=='KI_PROJECT_ROOT'}}),encoding='utf-8')\n",
        encoding="utf-8",
    )
    environment = {
        **os.environ,
        "KI_TEST_TRACE": str(trace),
        "KI_TEST_RECORDER": str(recorder),
        "KI_TEST_PYTHON": sys.executable,
    }
    if sys.platform == "win32":
        starter = program / "start.ps1"
        shutil.copyfile(ROOT / starter.name, starter)
        mock_bin = tmp_path / "mock-bin"
        mock_bin.mkdir()
        (mock_bin / "uv.cmd").write_text(
            '@echo off\n"%KI_TEST_PYTHON%" "%KI_TEST_RECORDER%" %*\n', encoding="ascii"
        )
        environment["PATH"] = str(mock_bin) + os.pathsep + environment.get("PATH", "")
        command = [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(starter),
        ]
    else:
        starter = program / "start.sh"
        shutil.copyfile(ROOT / starter.name, starter)
        tools = program / ".tools"
        tools.mkdir()
        mock_uv = tools / "uv"
        mock_uv.write_text(
            f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(recorder))} "$@"\n',
            encoding="utf-8",
        )
        mock_uv.chmod(0o755)
        command = ["sh", str(starter)]
    subprocess.run(
        [*command, "--smoke-test"], cwd=tmp_path, env=environment, check=True, timeout=15
    )
    result = json.loads(trace.read_text(encoding="utf-8"))
    assert Path(result["cwd"]).samefile(program)
    assert "--locked" in result["args"] and "--no-dev" in result["args"]
    assert result["args"][-4:] == ["python", "-m", "ki_local", "--smoke-test"]
    settings = result["env"]
    assert Path(settings["KI_PROJECT_ROOT"]).samefile(program)
    for key, folder in (
        ("UV_CACHE_DIR", ".uv-cache"),
        ("UV_PYTHON_INSTALL_DIR", ".python"),
        ("UV_PROJECT_ENVIRONMENT", ".venv"),
    ):
        assert Path(settings[key]).parent.samefile(program)
        assert Path(settings[key]).name == folder
    assert settings["UV_PYTHON_INSTALL_REGISTRY"] == "false"
    assert settings["UV_PYTHON_INSTALL_BIN"] == "false"


def test_windows_gui_worker_uses_console_interpreter(monkeypatch, tmp_path):
    from display.python_process import python_executable

    monkeypatch.setattr(sys, "executable", str(tmp_path / "pythonw.exe"))
    assert python_executable() == str(tmp_path / "python.exe")


def test_worker_preserves_unicode_arguments_and_stdin(app, tmp_path, monkeypatch):
    from PySide6.QtCore import QProcess

    from display.python_process import start_python_module

    module = tmp_path / "portable_worker.py"
    module.write_text(
        "import json,os,sys\n"
        "print(json.dumps({'args':sys.argv[1:], 'input':json.load(sys.stdin), "
        "'root':os.environ['KI_PROJECT_ROOT']},ensure_ascii=False))\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    process = QProcess()
    start_python_module(process, "portable_worker", ["Bilder mit Leerzeichen", "Gefäße"])
    assert process.waitForStarted(5000)
    process.write(json.dumps({"name": "Übung – Vasen"}, ensure_ascii=False).encode("utf-8"))
    process.closeWriteChannel()
    assert process.waitForFinished(5000)
    assert process.exitCode() == 0, bytes(process.readAllStandardError()).decode("utf-8")
    result = json.loads(bytes(process.readAllStandardOutput()).decode("utf-8"))
    assert result["args"] == ["Bilder mit Leerzeichen", "Gefäße"]
    assert result["input"] == {"name": "Übung – Vasen"}
    assert Path(result["root"]) == ROOT
