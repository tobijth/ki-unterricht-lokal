"""Abgeschlossene Trainingsmodelle finden und den Status neuer Läufe speichern."""

import json
import os
from pathlib import Path
from uuid import uuid4


def validate_model_name(value: str) -> str:
    if not isinstance(value, str) or any(ord(char) < 32 for char in value):
        raise ValueError("Der Modellname muss ein einzeiliger Text sein.")
    value = value.strip()
    if len(value) > 80:
        raise ValueError("Der Modellname darf höchstens 80 Zeichen lang sein.")
    return value


def model_display_name(path: Path) -> str:
    if path.name != "best.pt":
        return path.name
    try:
        content = json.loads((path.parent.parent / "run.json").read_text(encoding="utf-8"))
        name = validate_model_name(content.get("model_name", ""))
        if name:
            return name
    except (OSError, ValueError, AttributeError):
        pass
    return f"best.pt · {path.parent.parent.name}"


def is_training_checkpoint(path: Path) -> bool:
    path = Path(path)
    return path.parent.name == "weights" and (
        path.name in {"best.pt", "last.pt"} or (path.parent.parent / "run.json").is_file()
    )


def write_run_status(folder: Path, status: str, **details) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "run.json"
    content = {}
    if target.is_file():
        try:
            content = json.loads(target.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass
    content.update(status=status, **details)
    temporary = folder / f".run-{uuid4().hex}.tmp"
    try:
        temporary.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def _without_location(value, run_dir: Path):
    """Absolute Pfade (oft mit Benutzernamen) durch Pfade relativ zum Laufordner ersetzen."""
    if not isinstance(value, (str, Path)):
        return value
    path = Path(value)
    if not str(value) or not path.is_absolute():
        return value
    try:
        return path.relative_to(run_dir).as_posix() or "."
    except ValueError:
        return path.name


def _scrub_args(args, run_dir: Path):
    if not isinstance(args, dict):
        return args
    return {key: _without_location(value, run_dir) for key, value in args.items()}


def scrub_checkpoint(path: Path, run_dir: Path) -> None:
    """Ultralytics speichert Trainingsargumente mit absoluten Pfaden im Modell; diese entfernen."""
    import torch
    from ultralytics.nn.tasks import torch_safe_load

    checkpoint, _ = torch_safe_load(str(path), safe_only=True)
    if not isinstance(checkpoint, dict):
        return
    checkpoint.pop("git", None)
    if "train_args" in checkpoint:
        checkpoint["train_args"] = _scrub_args(checkpoint["train_args"], run_dir)
    for key in ("model", "ema"):
        model = checkpoint.get(key)
        if model is None:
            continue
        if isinstance(getattr(model, "args", None), dict):
            model.args = _scrub_args(model.args, run_dir)
        if isinstance(getattr(model, "pt_path", None), (str, Path)):
            model.pt_path = _without_location(model.pt_path, run_dir)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        torch.save(checkpoint, temporary)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def scrub_run(run_dir: Path) -> None:
    """Weitergebbare Laufergebnisse ohne absolute Pfade hinterlassen."""
    import yaml

    (run_dir / "data-resolved.yaml").unlink(missing_ok=True)
    arguments = run_dir / "args.yaml"
    if arguments.is_file():
        content = yaml.safe_load(arguments.read_text(encoding="utf-8"))
        arguments.write_text(
            yaml.safe_dump(_scrub_args(content, run_dir), allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
    for checkpoint in sorted((run_dir / "weights").glob("*.pt")):
        scrub_checkpoint(checkpoint, run_dir)


def completed_models(training_root: Path) -> list[Path]:
    models = []
    for path in sorted(training_root.glob("*/weights/best.pt"), reverse=True):
        marker = path.parent.parent / "run.json"
        if marker.is_file():
            try:
                if json.loads(marker.read_text(encoding="utf-8")).get("status") != "complete":
                    continue
            except (OSError, ValueError):
                continue
        # Ältere, vor Einführung der Statusdatei trainierte Modelle bleiben verfügbar.
        if path.is_file() and path.stat().st_size:
            models.append(path)
    return models
