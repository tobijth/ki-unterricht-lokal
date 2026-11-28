"""Dateiauswahl der gemeinsamen Arbeitsfläche prüfen, importieren und trainieren."""

import argparse
import json
import sys
from pathlib import Path

from data_tools.prepare import inspect_dataset, prepare_dataset
from data_tools.project_dataset import inspect_project_dataset
from ki_local.cancellation import install_cancel_handlers
from ki_local.paths import CONFIG, INPUT
from yolo_models.runs import validate_model_name
from yolo_models.train import train_model


def finetune(request, *, name, output, dataset_output, on_event=None):
    def emit(phase, **values):
        if on_event:
            on_event({"phase": phase, **values})

    model_name = validate_model_name(request.get("model_name", ""))
    model = Path(request["model"]).resolve()
    if model.suffix.lower() != ".pt" or not model.is_file() or not model.stat().st_size:
        raise ValueError("Bitte eine vorhandene, nicht leere .pt-Datei als Startmodell auswählen.")
    parameters = request["parameters"]
    emit("checking")
    print("Bilder, Beschriftungen und Klassen werden geprüft …", flush=True)
    reserved = [INPUT / "test"]
    if request.get("source") == "project":
        inspection = inspect_project_dataset(request["project_data"], reserved)
    else:
        inspection = inspect_dataset(
            Path(request["images"]),
            [Path(path) for path in request["annotations"]],
            request["classes"],
            reserved,
        )
    emit("importing")
    print(f"Geprüfte Objekte: {inspection.counts}", flush=True)
    data = prepare_dataset(
        inspection,
        output=dataset_output,
        val_fraction=parameters["val_fraction"],
        seed=parameters.get("seed", 42),
    )
    print(f"Datensatz: {data}", flush=True)
    emit("dataset", data=str(data), classes=inspection.classes, counts=inspection.counts)
    return train_model(
        data,
        model,
        CONFIG / "training.yaml",
        {key: value for key, value in parameters.items() if key != "val_fraction"},
        name=name,
        model_name=model_name,
        output=output,
        on_event=on_event,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dataset-output", type=Path, required=True)
    parser.add_argument("--cancel-file", type=Path, help="Abbruch, sobald diese Datei existiert")
    args = parser.parse_args()
    install_cancel_handlers(args.cancel_file)

    def event(value):
        print("\nKI_EVENT " + json.dumps(value, ensure_ascii=False), flush=True)

    try:
        request = json.load(sys.stdin)
        finetune(
            request,
            name=args.name,
            output=args.output,
            dataset_output=args.dataset_output,
            on_event=event,
        )
    except KeyboardInterrupt:
        parser.exit(130, "Training abgebrochen.\n")
    except Exception as exc:
        parser.exit(1, f"Training fehlgeschlagen: {exc}\n")


if __name__ == "__main__":
    main()
