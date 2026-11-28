"""Python-Unterprozesse ohne Shell und mit derselben lokalen Laufzeit starten."""

import sys
from pathlib import Path

from PySide6.QtCore import QProcessEnvironment

from ki_local.paths import ROOT


def python_executable():
    executable = Path(sys.executable)
    # Windows-GUI-Starter können pythonw verwenden; Worker benötigen stdout/stderr.
    if executable.name.lower() == "pythonw.exe":
        executable = executable.with_name("python.exe")
    return str(executable)


def start_python_module(process, module, arguments):
    environment = QProcessEnvironment.systemEnvironment()
    environment.insert("PYTHONUNBUFFERED", "1")
    environment.insert("PYTHONUTF8", "1")
    environment.insert("KI_PROJECT_ROOT", str(ROOT))
    process.setProcessEnvironment(environment)
    process.setWorkingDirectory(str(ROOT))
    process.start(python_executable(), ["-u", "-m", module, *map(str, arguments)])
