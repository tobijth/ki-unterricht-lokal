"""Ein lokales YOLO-Modell mit geprüften eigenen Daten weitertrainieren."""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import yaml

from ki_local.cancellation import install_cancel_handlers
from ki_local.paths import CONFIG, DEFAULT_MODEL, OUTPUT, ROOT, load_yolo
from yolo_models.runs import scrub_run, validate_model_name, write_run_status


def latest_dataset() -> Path:
    candidates = sorted((OUTPUT / "dataset").glob("*/data.yaml"), key=lambda p: p.stat().st_mtime)
    if not candidates:
        raise ValueError(
            "Noch kein Datensatz importiert. Erst über die GUI oder ki-import anlegen."
        )
    return candidates[-1]


def validate_training_data(path: Path) -> dict:
    from data_tools.prepare import inspect_dataset

    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(config, dict) or "download" in config:
        raise ValueError("Nur lokale Datensätze ohne automatisches Download-Skript verwenden.")
    root = Path(config.get("path", path.parent))
    if not root.is_absolute():
        root = path.parent / root
    names = config.get("names", {})
    if isinstance(names, dict):
        if set(names) != set(range(len(names))):
            raise ValueError("Klassen-IDs in data.yaml müssen bei 0 beginnen und lückenlos sein.")
        classes = [names[i] for i in range(len(names))]
    else:
        classes = names
    if config.get("train") != "images/train" or config.get("val") != "images/val":
        raise ValueError(
            "Erwartet wird ein importierter Datensatz mit images/train und images/val."
        )
    for split in ("train", "val"):
        if not any((root / "images" / split).glob("*")):
            raise ValueError(f"Keine Bilder im Split {split}.")
    inspect_dataset(root / "images", [root / "labels"], classes, [ROOT / "input" / "test"])
    return config


def training_metrics(model):
    """Kennzahlen der Abschlussvalidierung (bestes Modell) für Anzeige und run.json."""
    try:
        trainer = model.trainer
        values = trainer.metrics
        box = trainer.validator.metrics.box
        names = trainer.validator.names
        per_class = {
            str(names[int(index)]): round(float(value), 4)
            for index, value in zip(box.ap_class_index, box.ap50, strict=False)
        }
        return {
            "precision": round(float(values["metrics/precision(B)"]), 4),
            "recall": round(float(values["metrics/recall(B)"]), 4),
            "map50": round(float(values["metrics/mAP50(B)"]), 4),
            "map50_95": round(float(values["metrics/mAP50-95(B)"]), 4),
            "classes": per_class,
        }
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def train_model(
    data: Path,
    model_path: Path,
    config: Path,
    overrides=None,
    name=None,
    output=None,
    on_event=None,
    model_name="",
) -> Path:
    """Gemeinsamer Trainingsweg für Terminal und GUI-Unterprozess."""
    model_name = validate_model_name(model_name)
    data = data.resolve()
    dataset_config = validate_training_data(data)
    if not model_path.is_file():
        raise ValueError("Startmodell fehlt. Über die GUI oder 'uv run ki-model' herunterladen.")
    settings = yaml.safe_load(config.read_text(encoding="utf-8"))
    allowed = {
        "epochs",
        "imgsz",
        "batch",
        "device",
        "workers",
        "seed",
        "patience",
        "plots",
        "amp",
        "optimizer",
        "lr0",
        "degrees",
        "fliplr",
    }
    if not isinstance(settings, dict) or set(settings) - allowed:
        raise ValueError("Unbekannte Einstellung in der Trainingskonfiguration.")
    settings.update({key: value for key, value in (overrides or {}).items() if value is not None})
    if set(settings) - allowed:
        raise ValueError("Unbekannte Trainingseinstellung.")
    name = name or datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError(
            "Der Laufname darf nur Buchstaben, Zahlen, Bindestriche und Unterstriche enthalten."
        )
    run_dir = (output or OUTPUT / "training").resolve() / name
    run_dir.mkdir(parents=True, exist_ok=False)
    write_run_status(
        run_dir,
        "running",
        data=f"{data.parent.name}/{data.name}",
        source_model=model_path.name,  # keine absoluten Pfade mit Benutzernamen
        model_name=model_name,
        parameters=settings,
    )

    def emit(phase, **values):
        if on_event:
            on_event({"phase": phase, **values})

    try:
        model = load_yolo(model_path.resolve())
        emit("preparing", epochs=settings.get("epochs", 15), run_dir=str(run_dir))
        model.add_callback("on_train_start", lambda trainer: emit("started", epochs=trainer.epochs))

        last_reported_epoch = 0

        def epoch_finished(trainer):
            nonlocal last_reported_epoch
            epoch = min(trainer.epoch + 1, trainer.epochs)
            if epoch > last_reported_epoch:
                last_reported_epoch = epoch
                emit("epoch", epoch=epoch, epochs=trainer.epochs)

        model.add_callback("on_fit_epoch_end", epoch_finished)
        print(f"Datensatz: {data}\nGerät: {settings.get('device', 'cpu')}", flush=True)
        data_root = Path(dataset_config.get("path", data.parent))
        if not data_root.is_absolute():
            data_root = data.parent / data_root
        dataset_config["path"] = str(data_root.resolve())
        resolved_data = run_dir / "data-resolved.yaml"
        resolved_data.write_text(
            yaml.safe_dump(dataset_config, allow_unicode=True), encoding="utf-8"
        )
        model.train(
            data=str(resolved_data),
            project=str(run_dir.parent),
            name=name,
            exist_ok=True,
            **settings,
        )
        best = run_dir / "weights" / "best.pt"
        if not best.is_file() or not best.stat().st_size:
            raise RuntimeError("Training hat keine gültige best.pt erzeugt.")
        print("Absolute Pfade werden aus den Laufergebnissen entfernt …", flush=True)
        scrub_run(run_dir)
        write_run_status(
            run_dir, "complete", model="weights/best.pt", metrics=training_metrics(model)
        )
        emit("complete", model=str(best))
        return best
    except BaseException as exc:
        write_run_status(
            run_dir, "cancelled" if isinstance(exc, KeyboardInterrupt) else "failed", error=str(exc)
        )
        try:
            scrub_run(run_dir)
        except Exception as scrub_error:  # Aufräumen darf den eigentlichen Fehler nicht verdecken
            print(f"Pfade konnten nicht entfernt werden: {scrub_error}", flush=True)
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data", type=Path, help="data.yaml; standardmäßig letzter importierter Datensatz"
    )
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--config", type=Path, default=CONFIG / "training.yaml")
    parser.add_argument("--epochs", type=int)
    parser.add_argument("--imgsz", type=int)
    parser.add_argument("--batch", type=int)
    parser.add_argument(
        "--device", help="cpu, mps oder CUDA-Gerätenummer bei passender Installation"
    )
    parser.add_argument("--name", help="Eindeutiger Name des Trainingslaufs")
    parser.add_argument("--output", type=Path, default=OUTPUT / "training")
    parser.add_argument(
        "--events", action="store_true", help="Fortschrittsereignisse für die GUI ausgeben"
    )
    parser.add_argument("--cancel-file", type=Path, help="Abbruch, sobald diese Datei existiert")
    args = parser.parse_args()
    install_cancel_handlers(args.cancel_file)
    try:

        def event(value):
            print("\nKI_EVENT " + json.dumps(value, ensure_ascii=False), flush=True)

        best = train_model(
            args.data or latest_dataset(),
            args.model,
            args.config,
            {option: getattr(args, option) for option in ("epochs", "imgsz", "batch", "device")},
            name=args.name,
            output=args.output,
            on_event=event if args.events else None,
        )
        print(f"\nFertig. Eigenes Modell in der GUI auswählen:\n{best}")
    except KeyboardInterrupt:
        parser.exit(130, "Training abgebrochen.\n")
    except Exception as exc:
        parser.exit(1, f"Training abgebrochen: {exc}\n")


if __name__ == "__main__":
    # Für den Start unter Windows erforderlich.
    main()
