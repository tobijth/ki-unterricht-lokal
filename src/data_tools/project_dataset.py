"""Projektbeschriftungen als unveränderlichen Trainingsstand übernehmen."""

import hashlib
from collections import Counter
from pathlib import Path

from PIL import Image

from data_tools.prepare import Inspection, Sample, image_files, parse_label
from ki_local.annotations import validate_annotations


def project_training_snapshot(project):
    """Nur beschriftete Projektmedien; Galerieauswahl und Ebenenaugen sind Ansichten."""
    validate_annotations(project.data)
    classes = [item["name"] for item in project.data.get("annotation_classes", [])]
    indices = {
        item["id"]: index for index, item in enumerate(project.data.get("annotation_classes", []))
    }
    samples, missing, test = [], [], []
    unlabeled = 0
    roles = project.data.get("splits", {})
    for record in project.data.get("media", []):
        document = project.data.get("annotations", {}).get(record["id"])
        display_oriented = document is not None
        if document is not None:
            boxes = [(indices[box["class_id"]], box["rect"]) for box in document["boxes"]]
            # Leere Dokumente sind offen, außer sie sind bewusst als Hintergrundbild markiert.
            if not boxes and not document.get("background"):
                unlabeled += 1
                continue
        else:
            annotation = record.get("annotation", {})
            if annotation.get("state") != "labeled":
                unlabeled += 1
                continue
            boxes = []
            for box in annotation.get("rectangles", []):
                # Same neutral class names as when opening an imported YOLO image in the editor.
                name = f"Klasse {box['class_index']}"
                if name not in classes:
                    classes.append(name)
                boxes.append((classes.index(name), box["rect"]))
            if not boxes and annotation.get("boxes", 0):
                unlabeled += 1
                continue
        path = project.media_path(record)
        if not path.is_file():
            missing.append(str(path))
        lines = []
        for index, (left, top, width, height) in boxes:
            values = (left + width / 2, top + height / 2, width, height)
            lines.append(f"{index} " + " ".join(f"{value:.10f}" for value in values))
        entry = {
            "id": record["id"],
            "image": str(path.resolve()),
            "label": "\n".join(lines) + ("\n" if lines else ""),
            "display_oriented": display_oriented,
            "class_ids": [index for index, _rect in boxes],
            "role": roles.get(record["id"], "auto"),
        }
        # Testbilder bleiben beschriftet, gelangen aber weder ins Training noch in die Validierung.
        (test if entry["role"] == "test" else samples).append(entry)
    return {
        "classes": classes,
        "samples": samples,
        "test": test,
        "unlabeled": unlabeled,
        "missing": missing,
    }


def inspect_project_dataset(snapshot, reserved_test=None):
    """Dateien prüfen, eindeutige Exportnamen bilden und Klassen-IDs festhalten."""
    classes = snapshot["classes"]
    if not classes or len(set(classes)) != len(classes):
        raise ValueError("Lege im Bilderbereich eindeutige Projektklassen an.")
    if snapshot.get("missing"):
        raise ValueError(
            "Beschriftete Projektbilder fehlen. Ordner erneut verknüpfen oder verwaiste "
            "Bezüge entfernen: " + "; ".join(snapshot["missing"][:3])
        )
    if len(snapshot["samples"]) < 3:
        raise ValueError(
            "Mindestens drei beschriftete Projektbilder für Training und Validierung nötig."
        )
    reserved = {
        hashlib.sha256(path.read_bytes()).hexdigest()
        for folder in reserved_test or []
        if folder.is_dir()
        for path in image_files(folder)
    }
    samples, digests = [], {}
    counts = Counter()
    for index, entry in enumerate(snapshot["samples"]):
        path = Path(entry["image"])
        if not path.is_file():
            raise ValueError(f"Beschriftetes Projektbild fehlt: {path}")
        with Image.open(path) as image:
            orientation = image.getexif().get(274, 1)
            if orientation != 1 and not entry["display_oriented"]:
                raise ValueError(
                    f"{path.name}: EXIF-Drehung der importierten YOLO-Beschriftung prüfen."
                )
            image.load()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in digests:
            raise ValueError(f"Identische Bilddateien: {path} und {digests[digest]}")
        if digest in reserved:
            raise ValueError(
                f"{path.name} ist als Testbild reserviert und darf nicht ins Training."
            )
        digests[digest] = path
        ids = parse_label(entry["label"], len(classes), path.name)
        counts.update(ids)
        # Identical basenames in separate media folders are unambiguous in a project.
        suffix = ".png" if orientation != 1 else path.suffix.lower()
        export_name = f"{index:06d}-{digest[:12]}{suffix}"
        samples.append(
            Sample(
                path,
                entry["label"],
                digest,
                ids,
                export_name,
                orientation != 1,
                entry.get("role", "auto"),
            )
        )
    if not counts:
        raise ValueError("Der Datensatz enthält keine markierten Objekte.")
    return Inspection(samples, classes, {name: counts[i] for i, name in enumerate(classes)})
