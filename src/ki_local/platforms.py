"""Betriebssystempfade ohne Shell-Befehle oder Abhängigkeit vom Arbeitsverzeichnis."""

import os
import sys
from pathlib import Path


def application_data_dir(*, platform=None, environment=None, home=None):
    platform = platform or sys.platform
    environment = os.environ if environment is None else environment
    home = Path.home() if home is None else Path(home)
    if platform == "win32":
        base = Path(environment.get("LOCALAPPDATA", home / "AppData" / "Local"))
    elif platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(environment.get("XDG_DATA_HOME", home / ".local" / "share"))
    return base / "KI-Werkstatt"
