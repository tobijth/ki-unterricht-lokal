"""Projektinterne Klassen und normalisierte Rechtecke; Quelldateien bleiben unberührt."""

import math
import re
from copy import deepcopy
from uuid import uuid4

CLASS_COLORS = ("#8ecae6", "#e9c46a", "#a9d18e", "#c3a6df", "#e8a1a1", "#83c5be")


def create_class(project, name):
    name = name.strip()
    if not name or len(name) > 120 or "\n" in name or "\r" in name:
        raise ValueError("Gib einen Klassennamen mit 1 bis 120 Zeichen ein.")
    classes = project.data.setdefault("annotation_classes", [])
    existing = next((item for item in classes if item["name"].casefold() == name.casefold()), None)
    if existing:
        return existing, False
    record = {
        "id": uuid4().hex,
        "name": name,
        "color": CLASS_COLORS[len(classes) % len(CLASS_COLORS)],
    }
    classes.append(record)
    return record, True


def annotation_status(document):
    count = len(document["boxes"])
    background = bool(document.get("background"))
    return {
        "state": "labeled" if count or background else "unlabeled",
        "background": background and not count,
        "path": None,
        "boxes": count,
        "error": "",
        "source": "project",
    }


def set_boxes(project, identifier, boxes, *, background=False):
    """Rechtecke speichern; ``background`` markiert ein bewusst leeres Bild ohne Objekte."""
    record = next(item for item in project.data["media"] if item["id"] == identifier)
    document = {
        "boxes": deepcopy(boxes),
        "coordinate_space": "normalized_display",
        "source": project.ref(project.media_path(record)),
    }
    if background and not boxes:
        document["background"] = True
    validate_boxes(document, {item["id"] for item in project.data["annotation_classes"]})
    project.data.setdefault("annotations", {})[identifier] = document
    record["annotation"] = annotation_status(document)


def validate_boxes(document, classes):
    if not isinstance(document, dict) or not isinstance(document.get("boxes"), list):
        raise ValueError("Ungültige Rechteckbeschriftungen.")
    background = document.get("background", False)
    if type(background) is not bool or (background and document["boxes"]):
        raise ValueError("Ein Hintergrundbild darf keine Rechtecke enthalten.")
    identifiers = set()
    for box in document["boxes"]:
        if (
            not isinstance(box, dict)
            or not isinstance(box.get("id"), str)
            or box["id"] in identifiers
            or box.get("class_id") not in classes
            or type(box.get("visible", True)) is not bool
        ):
            raise ValueError("Ungültige Beschriftungsebene.")
        identifiers.add(box["id"])
        rect = box.get("rect")
        if (
            not isinstance(rect, list)
            or len(rect) != 4
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in rect)
        ):
            raise ValueError("Ungültige Rechteckkoordinaten.")
        x, y, width, height = rect
        if (
            min(x, y) < 0
            or min(width, height) <= 0
            or x + width > 1 + 1e-9
            or y + height > 1 + 1e-9
        ):
            raise ValueError("Beschriftungsrechteck liegt außerhalb des Bildes.")


def class_usage(project, class_id):
    """Anzahl Rechtecke und Bilder, die eine Klasse verwenden."""
    boxes = images = 0
    for document in project.data.get("annotations", {}).values():
        count = sum(1 for box in document["boxes"] if box["class_id"] == class_id)
        boxes += count
        images += bool(count)
    return boxes, images


def find_class(project, class_id):
    classes = project.data.get("annotation_classes", [])
    record = next((item for item in classes if item["id"] == class_id), None)
    if record is None:
        raise ValueError("Klasse nicht gefunden.")
    return record


def rename_class(project, class_id, name):
    name = name.strip()
    if not name or len(name) > 120 or "\n" in name or "\r" in name:
        raise ValueError("Gib einen Klassennamen mit 1 bis 120 Zeichen ein.")
    record = find_class(project, class_id)
    if any(
        item["id"] != class_id and item["name"].casefold() == name.casefold()
        for item in project.data["annotation_classes"]
    ):
        raise ValueError(
            f"Die Klasse „{name}“ gibt es schon. Zum Vereinen „Zusammenführen“ nutzen."
        )
    record["name"] = name


def recolor_class(project, class_id, color):
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("Ungültige Farbe.")
    find_class(project, class_id)["color"] = color.lower()


def _rewrite_boxes(project, change):
    """``change(box)`` gibt den neuen Kasten oder None (löschen) zurück; liefert geänderte IDs."""
    changed = []
    media = {item["id"]: item for item in project.data.get("media", [])}
    for identifier, document in project.data.get("annotations", {}).items():
        boxes = [result for box in document["boxes"] if (result := change(dict(box)))]
        if boxes != document["boxes"]:
            document["boxes"] = boxes
            if identifier in media:
                media[identifier]["annotation"] = annotation_status(document)
            changed.append(identifier)
    return changed


def merge_class(project, source_id, target_id):
    """Alle Rechtecke von ``source`` der Klasse ``target`` zuordnen und ``source`` entfernen."""
    if source_id == target_id:
        raise ValueError("Eine Klasse kann nicht mit sich selbst zusammengeführt werden.")
    find_class(project, source_id), find_class(project, target_id)
    changed = _rewrite_boxes(
        project,
        lambda box: {**box, "class_id": target_id} if box["class_id"] == source_id else box,
    )
    project.data["annotation_classes"] = [
        item for item in project.data["annotation_classes"] if item["id"] != source_id
    ]
    return changed


def delete_class(project, class_id):
    """Klasse samt ihrer Rechtecke in allen Bildern entfernen."""
    find_class(project, class_id)
    changed = _rewrite_boxes(project, lambda box: None if box["class_id"] == class_id else box)
    project.data["annotation_classes"] = [
        item for item in project.data["annotation_classes"] if item["id"] != class_id
    ]
    return changed


SPLIT_ROLES = {"train", "val", "test"}


def set_split(project, identifiers, role):
    """Feste Rolle für Bilder setzen; ``auto`` entfernt die feste Zuordnung."""
    splits = project.data.setdefault("splits", {})
    known = {item["id"] for item in project.data.get("media", [])}
    for identifier in identifiers:
        if identifier not in known:
            continue
        if role == "auto":
            splits.pop(identifier, None)
        elif role in SPLIT_ROLES:
            splits[identifier] = role
        else:
            raise ValueError("Unbekannte Bildrolle.")


def reset_splits(project, roles=("train", "val")):
    splits = project.data.get("splits", {})
    for identifier in [key for key, value in splits.items() if value in roles]:
        del splits[identifier]


def validate_annotations(data):
    splits = data.get("splits", {})
    if not isinstance(splits, dict) or any(
        not isinstance(key, str) or value not in SPLIT_ROLES for key, value in splits.items()
    ):
        raise ValueError("Ungültige Bildrollen (Training/Validierung/Test).")
    classes = data.get("annotation_classes", [])
    if not isinstance(classes, list):
        raise ValueError("Ungültige Beschriftungsklassen.")
    ids, names = set(), set()
    for item in classes:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("id"), str)
            or item["id"] in ids
            or not isinstance(item.get("name"), str)
            or not item["name"].strip()
            or item["name"].casefold() in names
            or not isinstance(item.get("color"), str)
            or not re.fullmatch(r"#[0-9a-fA-F]{6}", item["color"])
        ):
            raise ValueError("Ungültige Beschriftungsklasse.")
        ids.add(item["id"])
        names.add(item["name"].casefold())
    annotations = data.get("annotations", {})
    if not isinstance(annotations, dict):
        raise ValueError("Ungültige Beschriftungsablage.")
    for identifier, document in annotations.items():
        if not isinstance(identifier, str):
            raise ValueError("Ungültiger Bildbezug der Beschriftung.")
        validate_boxes(document, ids)
