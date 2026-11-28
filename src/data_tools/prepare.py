"""MakeSense-YOLO-Exporte prüfen und einen getrennten Train/Val-Datensatz erzeugen."""

import argparse
import hashlib
import json
import math
import shutil
import tempfile
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from uuid import uuid4

import yaml
from PIL import Image, ImageOps, JpegImagePlugin

from data_tools.splits import plan_split
from ki_local.paths import DEFAULT_CLASSES, INPUT, OUTPUT, read_classes

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
CLASS_FILES = {"classes.txt", "labels.txt", "obj.names"}


@dataclass(frozen=True)
class Sample:
    image: Path
    label: str
    digest: str
    class_ids: tuple[int, ...]
    export_name: str | None = None
    normalize_orientation: bool = False
    role: str = "auto"  # auto, train, val; Testbilder gelangen nie in den Datensatz


@dataclass
class Inspection:
    samples: list[Sample]
    classes: list[str]
    counts: dict[str, int]


def image_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        raise ValueError(f"Bildordner fehlt: {folder}")
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in IMAGE_EXTENSIONS)


def parse_label(text: str, class_count: int, source: str) -> tuple[int, ...]:
    ids = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        values = line.split()
        try:
            if len(values) != 5:
                raise ValueError("erwartet: Klasse Mittelpunkt-X Mittelpunkt-Y Breite Höhe")
            class_id = int(values[0])
            x, y, width, height = map(float, values[1:])
            if not 0 <= class_id < class_count:
                raise ValueError("Klassen-ID passt nicht zur Klassenliste")
            if not all(math.isfinite(v) for v in (x, y, width, height)):
                raise ValueError("Koordinaten müssen endliche Zahlen sein")
            if not (0 <= x <= 1 and 0 <= y <= 1 and 0 < width <= 1 and 0 < height <= 1):
                raise ValueError("ungültige normierte Koordinaten oder leeres Rechteck")
            tolerance = 0.0001
            if (
                min(x - width / 2, y - height / 2) < -tolerance
                or max(x + width / 2, y + height / 2) > 1 + tolerance
            ):
                raise ValueError("Rechteck ragt über den Bildrand hinaus")
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"{source}, Zeile {number}: {exc}") from exc
        ids.append(class_id)
    return tuple(ids)


def load_labels(sources: list[Path], classes: list[str]) -> dict[str, str]:
    labels: dict[str, str] = {}
    origins: dict[str, str] = {}

    def add(name: str, raw: bytes, origin: str) -> None:
        if len(raw) > 1_000_000:
            raise ValueError(f"Labeldatei ist zu groß: {origin}")
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Labeldatei ist nicht UTF-8: {origin}") from exc
        if Path(name).name.lower() in CLASS_FILES:
            names = [line.strip() for line in content.splitlines() if line.strip()]
            if names != classes:
                raise ValueError(
                    f"Klassenreihenfolge in {origin} stimmt nicht mit der Auswahl überein."
                )
            return
        if Path(name).suffix.lower() != ".txt":
            return
        key = Path(name).stem.casefold()
        if key in labels:
            raise ValueError(f"Doppelter Labelname: {origin} und {origins[key]}")
        parse_label(content, len(classes), origin)
        labels[key] = content
        origins[key] = origin

    for source in sources:
        if source.is_dir():
            for path in sorted(source.rglob("*")):
                if path.is_file() and (path.suffix.lower() == ".txt" or path.name == "obj.names"):
                    add(path.name, path.read_bytes(), str(path))
        elif source.suffix.lower() == ".zip":
            with zipfile.ZipFile(source) as archive:
                members = archive.infolist()
                if len(members) > 20_000 or sum(m.file_size for m in members) > 100_000_000:
                    raise ValueError(f"Archiv ist zu groß: {source.name}")
                for member in members:
                    path = PurePosixPath(member.filename)
                    if path.is_absolute() or ".." in path.parts or "\\" in member.filename:
                        raise ValueError(f"Unzulässiger Archivpfad: {member.filename}")
                    if member.is_dir() or "__MACOSX" in path.parts:
                        continue
                    if path.suffix.lower() == ".txt" or path.name == "obj.names":
                        if member.file_size > 1_000_000:
                            raise ValueError(f"Labeldatei ist zu groß: {member.filename}")
                        add(path.name, archive.read(member), f"{source.name}/{member.filename}")
        elif source.is_file():
            add(source.name, source.read_bytes(), str(source))
        else:
            raise ValueError(f"Annotationen fehlen: {source}")
    if not labels:
        raise ValueError("Keine YOLO-TXT-Labels gefunden. In MakeSense den YOLO-Export wählen.")
    return labels


def inspect_dataset(
    images: Path,
    annotations: list[Path],
    classes: list[str],
    reserved_test: list[Path] | None = None,
) -> Inspection:
    if not classes or len(set(classes)) != len(classes):
        raise ValueError(
            "Klassen müssen eindeutig und in der MakeSense-Reihenfolge angegeben werden."
        )
    labels = load_labels(annotations, classes)
    files = image_files(images)
    if len(files) < 3:
        raise ValueError(
            "Mindestens drei beschriftete Bilder für getrenntes Training und Val nötig."
        )
    names: set[str] = set()
    digests: dict[str, Path] = {}
    counts: Counter[int] = Counter()
    samples = []
    reserved = set()
    for folder in reserved_test or []:
        if folder.is_dir():
            reserved.update(
                hashlib.sha256(path.read_bytes()).hexdigest() for path in image_files(folder)
            )
    for path in files:
        key = path.stem.casefold()
        if key in names:
            raise ValueError(
                f"Doppelter Bildname: {path.name}. Bilder und Labels gemeinsam umbenennen."
            )
        names.add(key)
        if key not in labels:
            raise ValueError(
                f"Label fehlt zu {path.name}. Auch Hintergrundbilder brauchen eine leere TXT."
            )
        with Image.open(path) as image:
            if image.getexif().get(274, 1) != 1:
                raise ValueError(
                    f"{path.name}: EXIF-Drehung vor dem Annotieren fest ins Bild übernehmen."
                )
            image.load()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in digests:
            raise ValueError(f"Identische Bilddateien: {path.name} und {digests[digest].name}")
        if digest in reserved:
            raise ValueError(
                f"{path.name} ist bereits als Testbild reserviert und darf nicht ins Training."
            )
        digests[digest] = path
        ids = parse_label(labels[key], len(classes), path.name)
        counts.update(ids)
        samples.append(Sample(path, labels[key], digest, ids))
    extras = set(labels) - names
    if extras:
        raise ValueError(f"Labels ohne Originalbild: {', '.join(sorted(extras)[:8])}")
    if not counts:
        raise ValueError("Der Datensatz enthält nur Hintergrundbilder, keine markierten Objekte.")
    return Inspection(samples, classes, {name: counts[i] for i, name in enumerate(classes)})


def export_image(source: Path, target: Path, normalize_orientation: bool = False) -> None:
    """Nur die Pixel übernehmen; EXIF (z. B. GPS), XMP und Kommentare entfallen.

    Datensätze werden geteilt und abgegeben. Die Originale bleiben unverändert.
    """
    with Image.open(source) as image:
        # Chroma-Unterabtastung des Originals beibehalten, sonst Pillow-Vorgabe.
        sampling = JpegImagePlugin.get_sampling(image) if image.format == "JPEG" else -1
        icc = image.info.get("icc_profile")
        exported = (ImageOps.exif_transpose(image) if normalize_orientation else image).copy()
        # Pillow übernimmt sonst u. a. JPEG-Kommentare und XMP aus `info`.
        exported.info.clear()
        options = {"icc_profile": icc} if icc else {}  # Farbprofil, keine Personendaten
        suffix = target.suffix.lower()
        if suffix in (".jpg", ".jpeg"):
            if exported.mode not in ("RGB", "L", "CMYK"):
                exported = exported.convert("RGB")
            options["quality"] = 95
            if sampling >= 0:
                options["subsampling"] = sampling
        elif suffix == ".webp":
            options.update(quality=95)
        exported.save(target, **options)


def prepare_dataset(
    inspection: Inspection,
    output: Path = OUTPUT / "dataset",
    val_fraction: float = 0.2,
    seed: int = 42,
) -> Path:
    plan = plan_split(inspection.samples, val_fraction, seed, inspection.classes)
    if plan.errors:
        raise ValueError(plan.errors[0].message)
    if plan.test:
        raise ValueError("Testbilder dürfen nicht in den Trainingsdatensatz.")
    split_samples = {"val": plan.val, "train": plan.train}
    output.mkdir(parents=True, exist_ok=True)
    run = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6]
    destination = output.resolve() / run
    temporary = Path(tempfile.mkdtemp(prefix=".import-", dir=output))
    manifest = {
        "classes": inspection.classes,
        "seed": seed,
        "counts": inspection.counts,
        "fixed_roles": {"train": plan.fixed_train, "val": plan.fixed_val},
        "splits": {},
    }
    manifest["split_counts"] = {}
    manifest["notes"] = []
    try:
        for split, items in split_samples.items():
            counts = Counter(class_id for sample in items for class_id in sample.class_ids)
            manifest["split_counts"][split] = {
                name: counts[index] for index, name in enumerate(inspection.classes)
            }
            missing = [name for index, name in enumerate(inspection.classes) if not counts[index]]
            if missing:
                manifest["notes"].append(f"Keine Objekte in {split} für: {', '.join(missing)}.")
            image_dir, label_dir = temporary / "images" / split, temporary / "labels" / split
            image_dir.mkdir(parents=True)
            label_dir.mkdir(parents=True)
            manifest["splits"][split] = []
            for sample in items:
                name = sample.export_name or sample.image.name
                export_image(sample.image, image_dir / name, sample.normalize_orientation)
                (label_dir / f"{Path(name).stem}.txt").write_text(sample.label, encoding="utf-8")
                manifest["splits"][split].append(
                    {
                        # Nur der Dateiname: Absolute Pfade verraten oft Benutzernamen.
                        "source": sample.image.name,
                        "sha256": sample.digest,
                        "class_ids": list(sample.class_ids),
                    }
                )
        config = {
            "path": ".",
            "train": "images/train",
            "val": "images/val",
            "names": dict(enumerate(inspection.classes)),
        }
        (temporary / "data.yaml").write_text(
            yaml.safe_dump(config, allow_unicode=True), encoding="utf-8"
        )
        (temporary / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.rename(destination)
    except BaseException:
        shutil.rmtree(temporary)
        raise
    return destination / "data.yaml"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, default=INPUT / "images")
    parser.add_argument("--annotations", type=Path, nargs="+", required=True)
    parser.add_argument("--classes", type=Path, default=DEFAULT_CLASSES)
    parser.add_argument("--output", type=Path, default=OUTPUT / "dataset")
    parser.add_argument("--test-images", type=Path, default=INPUT / "test")
    parser.add_argument("--val-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    try:
        inspection = inspect_dataset(
            args.images,
            args.annotations,
            read_classes(args.classes),
            [args.test_images],
        )
        path = prepare_dataset(inspection, args.output, args.val_fraction, args.seed)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Import abgebrochen: {exc}\n")
    print(f"Geprüfte Objekte: {inspection.counts}")
    print(f"Datensatz: {path}")
    print("Klassen und Boxen zusätzlich visuell kontrollieren; Serienbilder zusammenhalten.")


if __name__ == "__main__":
    main()
