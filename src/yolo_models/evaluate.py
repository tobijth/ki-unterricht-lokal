"""Trainingsergebnisse verständlich zusammenfassen und Testbilder ehrlich prüfen."""

IOU_THRESHOLD = 0.5


def percent(value):
    return f"{round(value * 100)} %"


def describe_metrics(metrics):
    """Eine Zeile für den Trainingsbereich, z. B. „Erkennungsgüte 56 % · …“."""
    if not metrics:
        return ""
    text = (
        f"Erkennungsgüte {percent(metrics['map50'])} · "
        f"Präzision {percent(metrics['precision'])} · "
        f"Trefferquote {percent(metrics['recall'])}"
    )
    classes = metrics.get("classes") or {}
    if len(classes) > 1:
        best = max(classes, key=classes.get)
        worst = min(classes, key=classes.get)
        text += (
            f" · stärkste Klasse: {best} ({percent(classes[best])})"
            f" · schwächste: {worst} ({percent(classes[worst])})"
        )
    return text


def yolo_boxes(label):
    """YOLO-Zeilen (Klasse, Mitte, Größe; normalisiert) als (Klasse, x1, y1, x2, y2)."""
    boxes = []
    for line in label.splitlines():
        values = line.split()
        if len(values) == 5:
            index, cx, cy, w, h = int(values[0]), *map(float, values[1:])
            boxes.append((index, cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))
    return boxes


def iou(a, b):
    left, top = max(a[0], b[0]), max(a[1], b[1])
    right, bottom = min(a[2], b[2]), min(a[3], b[3])
    overlap = max(0.0, right - left) * max(0.0, bottom - top)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - overlap
    return overlap / union if union > 0 else 0.0


def judge(expected, predicted, classes):
    """Ein Bild ist richtig, wenn jedes Soll-Rechteck passend erkannt wird und nichts dazukommt.

    ``expected``/``predicted``: Listen (Klassenindex bzw. -name, x1, y1, x2, y2) normalisiert.
    Rückgabe: (richtig, Begründung).
    """
    remaining = list(predicted)
    problems = []
    for index, *box in expected:
        name = classes[index] if index < len(classes) else f"Klasse {index}"
        overlapping = [p for p in remaining if iou(box, p[1:]) >= IOU_THRESHOLD]
        same = [p for p in overlapping if p[0] == name]
        if same:
            remaining.remove(same[0])
        elif overlapping:
            remaining.remove(overlapping[0])
            problems.append(f"{name} als {overlapping[0][0]} erkannt")
        else:
            problems.append(f"{name} nicht gefunden")
    if remaining:
        extra = ", ".join(sorted({p[0] for p in remaining}))
        problems.append(f"zusätzlich erkannt: {extra}")
    if not expected and not remaining:
        return True, "Hintergrund richtig ohne Treffer"
    return not problems, "; ".join(problems) or "richtig"


def evaluate_tests(predict, samples, classes, confidence=0.25):
    """``predict(Bildpfad, Schwelle)`` liefert ein Ultralytics-Ergebnis; Rückgabe pro Bild."""
    results = []
    for sample in samples:
        result = predict(sample["image"], confidence)
        height, width = result.orig_shape[:2]
        predicted = []
        for box in result.boxes:
            x1, y1, x2, y2 = (float(value) for value in box.xyxy[0].tolist())
            name = result.names[int(box.cls.item())]
            predicted.append((name, x1 / width, y1 / height, x2 / width, y2 / height))
        correct, reason = judge(yolo_boxes(sample["label"]), predicted, classes)
        results.append({"image": sample["image"], "correct": correct, "reason": reason})
    return results
