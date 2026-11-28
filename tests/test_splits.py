import random

import pytest

from data_tools.splits import plan_split


def items(roles, classes=None):
    return [
        {"name": f"bild{i}", "role": role, "class_ids": [classes[i] if classes else i % 2]}
        for i, role in enumerate(roles)
    ]


def names(split):
    return sorted(item["name"] for item in split)


def test_without_fixed_roles_matches_previous_random_split():
    data = items(["auto"] * 20)
    plan = plan_split(data, 0.2, 7, ["a", "b"])
    previous = list(data)
    random.Random(7).shuffle(previous)
    assert names(plan.val) == names(previous[:4])
    assert names(plan.train) == names(previous[4:])
    assert not plan.issues
    assert plan.summary() == "16 Training · 4 Validierung"


def test_fixed_roles_are_kept_and_random_validation_tops_up():
    roles = ["val", "val", "train", "test"] + ["auto"] * 16
    plan = plan_split(items(roles), 0.25, 1, ["a", "b"])
    assert {"bild0", "bild1"} <= set(names(plan.val))
    assert "bild2" in names(plan.train)
    assert names(plan.test) == ["bild3"]
    # 19 Bilder · 25 % ≈ 5 Validierung: 2 fest + 3 zufällig.
    assert len(plan.val) == 5 and len(plan.train) == 14
    assert plan.summary() == "14 Training · 5 Validierung (2 fest, 3 zufällig) · 1 Test"


def test_too_many_fixed_validation_images_warn_and_suggest_showing_them():
    plan = plan_split(items(["val"] * 5 + ["auto"] * 5), 0.2, 1, ["a", "b"])
    assert not plan.errors
    [warning] = [w for w in plan.warnings if "Viele feste" in w.message]
    assert warning.fix == "show_val"


def test_all_images_fixed_to_training_block_and_suggest_reset():
    plan = plan_split(items(["train"] * 6), 0.2, 1, ["a", "b"])
    [error] = plan.errors
    assert "Kein Validierungsbild" in error.message and error.fix == "reset"


def test_validation_only_leaves_too_few_training_images():
    plan = plan_split(items(["val"] * 5 + ["auto"]), 0.2, 1, ["a", "b"])
    assert any("Zu wenige Trainingsbilder" in e.message for e in plan.errors)


def test_class_only_in_fixed_validation_blocks_but_random_absence_only_warns():
    blocked = plan_split(items(["val", "auto", "auto", "auto"], [1, 0, 0, 0]), 0.2, 1, ["a", "b"])
    assert any("fest der Validierung" in e.message for e in blocked.errors)
    # Zufällig ausgelost: nur ein Hinweis, das Training bleibt möglich.
    for seed in range(50):
        plan = plan_split(items(["auto"] * 4, [1, 0, 0, 0]), 0.25, seed, ["a", "b"])
        if any(item["name"] == "bild0" for item in plan.val):
            break
    assert not plan.errors
    assert any("Im Training fehlen" in w.message for w in plan.warnings)


def test_too_few_validation_images_warn():
    plan = plan_split(items(["train"] * 18 + ["auto"] * 2), 0.05, 1, ["a", "b"])
    assert len(plan.val) == 1
    assert any("Nur 1 Validierungsbild" in w.message for w in plan.warnings)


def test_invalid_fraction():
    with pytest.raises(ValueError):
        plan_split(items(["auto"] * 5), 1.0)
