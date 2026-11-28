import json
import shutil
import zipfile

import pytest
import yaml
from PIL import Image

from data_tools.prepare import inspect_dataset, load_labels, parse_label, prepare_dataset
from yolo_models.train import validate_training_data


def test_import_keeps_sources_and_separates_train_val(dataset, tmp_path):
    images, archive, classes = dataset
    originals = {path.name: path.read_bytes() for path in images.iterdir()}
    inspection = inspect_dataset(images, [archive], classes)
    config_path = prepare_dataset(inspection, tmp_path / "dataset")
    config = yaml.safe_load(config_path.read_text())
    root = config_path.parent
    assert config["names"] == {0: "vase", 1: "flasche", 2: "schale"}
    assert config["path"] == "."
    manifest = json.loads((root / "manifest.json").read_text())
    train = {item["sha256"] for item in manifest["splits"]["train"]}
    val = {item["sha256"] for item in manifest["splits"]["val"]}
    assert train and val and train.isdisjoint(val)
    assert len(train | val) == 6
    assert {path.name: path.read_bytes() for path in images.iterdir()} == originals
    assert archive.is_file()
    validate_training_data(config_path)


@pytest.mark.parametrize(
    "label",
    [
        "3 0.5 0.5 0.1 0.1",  # unbekannte Klasse
        "0.5 0.5 0.5 0.1 0.1",  # Klasse ist keine Ganzzahl
        "0 0.5 0.5 0 0.1",  # leere Box
        "0 nan 0.5 0.1 0.1",
        "0 inf 0.5 0.1 0.1",
        "0 0.99 0.5 0.3 0.1",  # außerhalb des Bildes
        "0 0.5 0.5 -0.2 0.1",
        "0 0.5 0.5 0.1",
    ],
)
def test_invalid_boxes_rejected(label):
    with pytest.raises(ValueError, match="beispiel.txt, Zeile 1"):
        parse_label(label, 3, "beispiel.txt")


def test_missing_label_is_not_silently_background(dataset, tmp_path):
    images, _, classes = dataset
    archive = tmp_path / "missing.zip"
    with zipfile.ZipFile(archive, "w") as labels:
        labels.writestr("foto_0.txt", "")
    with pytest.raises(ValueError, match="Label fehlt"):
        inspect_dataset(images, [archive], classes)


def test_empty_background_label_is_allowed(dataset, tmp_path):
    images, _, classes = dataset
    archive = tmp_path / "with-background.zip"
    with zipfile.ZipFile(archive, "w") as labels:
        for index in range(6):
            labels.writestr(f"foto_{index}.txt", "" if index == 0 else "0 0.5 0.5 0.3 0.3")
    result = inspect_dataset(images, [archive], classes)
    assert result.counts["vase"] == 5
    assert len(result.samples) == 6


def test_inconsistent_class_order_rejected(dataset):
    images, archive, _ = dataset
    with pytest.raises(ValueError, match="Klassenreihenfolge"):
        inspect_dataset(images, [archive], ["flasche", "vase", "schale"])


def test_collision_between_student_archives_rejected(dataset, tmp_path):
    _, archive, classes = dataset
    other = tmp_path / "zweite-abgabe.zip"
    with zipfile.ZipFile(other, "w") as labels:
        labels.writestr("anderer-ordner/FOTO_0.txt", "0 0.5 0.5 0.4 0.4")
    with pytest.raises(ValueError, match="Doppelter Labelname"):
        load_labels([archive, other], classes)


def test_zip_traversal_rejected_without_writing_files(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as labels:
        labels.writestr("../outside.txt", "0 0.5 0.5 0.1 0.1")
    with pytest.raises(ValueError, match="Archivpfad"):
        load_labels([archive], ["vase"])
    assert not (tmp_path.parent / "outside.txt").exists()


def test_duplicate_image_bytes_rejected(dataset):
    images, archive, classes = dataset
    shutil.copyfile(images / "foto_0.png", images / "foto_1.png")
    with pytest.raises(ValueError, match="Identische Bilddateien"):
        inspect_dataset(images, [archive], classes)


def test_held_out_test_images_cannot_enter_training(dataset, tmp_path):
    images, archive, classes = dataset
    test = tmp_path / "test"
    test.mkdir()
    shutil.copyfile(images / "foto_0.png", test / "umbenannt.png")
    with pytest.raises(ValueError, match="als Testbild reserviert"):
        inspect_dataset(images, [archive], classes, [test])


def test_labels_without_original_photo_rejected(dataset, tmp_path):
    images, archive, classes = dataset
    with zipfile.ZipFile(archive, "a") as labels:
        labels.writestr("verloren.txt", "0 0.5 0.5 0.1 0.1")
    with pytest.raises(ValueError, match="Labels ohne Originalbild"):
        inspect_dataset(images, [archive], classes)


def test_reimport_creates_new_run_and_preserves_existing_one(dataset, tmp_path):
    images, archive, classes = dataset
    inspection = inspect_dataset(images, [archive], classes)
    first = prepare_dataset(inspection, tmp_path / "dataset")
    original = first.read_bytes()
    second = prepare_dataset(inspection, tmp_path / "dataset")
    assert first != second
    assert first.read_bytes() == original
    a = json.loads(first.with_name("manifest.json").read_text())
    b = json.loads(second.with_name("manifest.json").read_text())
    assert a["splits"] == b["splits"]


def test_dataset_copies_drop_location_metadata_and_private_paths(dataset, tmp_path):
    images, archive, classes = dataset
    exif = Image.Exif()
    exif[0x013B] = "Vorname Nachname"  # Artist
    exif.get_ifd(0x8825)[2] = (52.0, 31.0, 12.0)  # GPSLatitude
    for index in range(6):
        source = images / f"foto_{index}.png"
        Image.open(source).convert("RGB").save(
            images / f"foto_{index}.jpg", exif=exif, comment=b"privat"
        )
        source.unlink()
    original = (images / "foto_0.jpg").read_bytes()
    data = prepare_dataset(inspect_dataset(images, [archive], classes), tmp_path / "out")
    exported = sorted(data.parent.glob("images/*/*.jpg"))
    assert len(exported) == 6
    for path in exported:
        with Image.open(path) as image:
            assert not image.getexif()
            assert "comment" not in image.info
    assert (images / "foto_0.jpg").read_bytes() == original
    manifest = (data.parent / "manifest.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in manifest
    assert '"source": "foto_0.jpg"' in manifest
