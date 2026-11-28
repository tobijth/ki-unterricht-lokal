"""Pfade unabhängig vom aktuellen Terminalverzeichnis auflösen."""

import os
import shutil
from pathlib import Path

from ki_local.platforms import application_data_dir


def project_root() -> Path:
    configured = os.environ.get("KI_PROJECT_ROOT")
    if configured:
        return Path(configured).expanduser().resolve()
    checkout = Path(__file__).resolve().parents[2]
    if (checkout / "pyproject.toml").is_file() and (checkout / "configs").is_dir():
        return checkout
    return application_data_dir()


ROOT = project_root()
INPUT = ROOT / "input"
OUTPUT = ROOT / "output"
CONFIG = ROOT / "configs"
if not (CONFIG / "training.yaml").is_file():
    source_config = Path(__file__).resolve().parents[2] / "configs"
    CONFIG = (
        source_config
        if (source_config / "training.yaml").is_file()
        else Path(__file__).resolve().parent / "resources"
    )
WEIGHTS = (
    ROOT / "src" / "yolo_models" / "weights"
    if (ROOT / "src" / "yolo_models").is_dir()
    else ROOT / "models"
)
DEFAULT_MODEL = WEIGHTS / "yolo26n.pt"
DEFAULT_CLASSES = CONFIG / "classes.txt"


def configure_runtime() -> None:
    """Bibliothekskonfiguration lokal halten, automatische Paketinstallation verhindern."""
    os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".cache" / "ultralytics"))
    # Bewusst überschrieben statt nur vorbelegt: keine Paketinstallation, keine
    # Netzwerkzugriffe oder Nutzungsstatistik von Ultralytics, und .pt-Dateien werden
    # nur mit eingeschränktem Entpacken (keine beliebige Codeausführung) geladen.
    os.environ["YOLO_AUTOINSTALL"] = "false"
    os.environ["YOLO_OFFLINE"] = "true"
    os.environ["ULTRALYTICS_SAFE_LOAD"] = "1"
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))
    os.environ.setdefault("TORCH_HOME", str(ROOT / ".cache" / "torch"))
    # Eine bereits installierte Schrift verwenden, damit Diagramme keine Fonts nachladen.
    font_dir = Path(os.environ["YOLO_CONFIG_DIR"]).expanduser() / "Ultralytics"
    missing = [font_dir / name for name in ("Arial.ttf", "Arial.Unicode.ttf")]
    notice = font_dir / "LICENSE_DEJAVU"
    if not notice.is_file() or any(not path.is_file() for path in missing):
        import matplotlib

        font = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
        font_dir.mkdir(parents=True, exist_ok=True)
        # Auch vorhandene Schriftkopien aus älteren Versionen mit dem Originalhinweis ergänzen.
        shutil.copyfile(font.with_name("LICENSE_DEJAVU"), notice)
        for target in missing:
            if not target.is_file():
                shutil.copyfile(font, target)


def import_yolo():
    """Ultralytics erst nach der Laufzeitkonfiguration laden; Telemetrie dauerhaft aus."""
    configure_runtime()
    from ultralytics import YOLO
    from ultralytics.utils import SETTINGS

    if SETTINGS.get("sync"):
        SETTINGS.update(sync=False)
    return YOLO


UNTRUSTED_MODEL = (
    "Die Modelldatei wurde aus Sicherheitsgründen nicht geladen: Sie enthält Inhalte "
    "außerhalb des bekannten Ultralytics-YOLO-Formats. Nur Modelle aus vertrauenswürdiger "
    "Quelle verwenden."
)


def load_yolo(path: Path):
    """Ein YOLO-Modell eingeschränkt laden; fremder Code in .pt-Dateien wird abgelehnt."""
    YOLO = import_yolo()  # noqa: N806
    try:
        return YOLO(str(path), task="detect")
    except TypeError as exc:
        if "outside the supported" in str(exc) or "weights_only" in str(exc):
            raise ValueError(UNTRUSTED_MODEL) from exc
        raise


def read_classes(path: Path) -> list[str]:
    classes = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    classes = [name for name in classes if name]
    if not classes or len(classes) != len(set(classes)):
        raise ValueError("Die Klassenliste muss eindeutige Namen enthalten, einen pro Zeile.")
    return classes
