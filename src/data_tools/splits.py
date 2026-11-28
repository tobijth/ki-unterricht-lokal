"""Bilder fest oder zufällig auf Training, Validierung und Test verteilen.

Dieselbe Planung nutzen der Datensatzbau und die Live-Prüfung im Trainingsbereich, damit beide
immer dieselben Zahlen und Probleme melden.
"""

import random
from dataclasses import dataclass, field

ROLES = {
    "auto": "Automatisch",
    "train": "Training",
    "val": "Validierung",
    "test": "Test",
}
BADGES = {"train": "TR", "val": "VAL", "test": "TEST"}
# Ab diesem Anteil fester Validierungsbilder fehlen dem Modell Trainingsbeispiele.
MAX_FIXED_VAL_SHARE = 0.4
MIN_TRAIN = 2


@dataclass
class Issue:
    level: str  # "error" blockiert den Start, "warning" nicht
    message: str
    fix: str | None = None  # "reset" oder "show_val"


@dataclass
class SplitPlan:
    train: list = field(default_factory=list)
    val: list = field(default_factory=list)
    test: list = field(default_factory=list)
    fixed_train: int = 0
    fixed_val: int = 0
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self):
        return [issue for issue in self.issues if issue.level == "error"]

    @property
    def warnings(self):
        return [issue for issue in self.issues if issue.level == "warning"]

    def summary(self):
        random_val = len(self.val) - self.fixed_val
        detail = ""
        if self.fixed_val:
            detail = f" ({self.fixed_val} fest, {random_val} zufällig)"
        text = f"{len(self.train)} Training · {len(self.val)} Validierung{detail}"
        if self.test:
            text += f" · {len(self.test)} Test"
        return text


def role_of(item):
    role = getattr(item, "role", None)
    if role is None and isinstance(item, dict):
        role = item.get("role")
    return role if role in ROLES else "auto"


def class_ids_of(item):
    if isinstance(item, dict):
        return tuple(item.get("class_ids", ()))
    return tuple(item.class_ids)


def plan_split(items, val_fraction=0.2, seed=42, classes=()):
    """Feste Rollen übernehmen und die automatischen Bilder zufällig, aber reproduzierbar ergänzen.

    Ohne feste Rollen entspricht das Ergebnis exakt der früheren reinen Zufallsaufteilung.
    """
    if not 0 < val_fraction < 1:
        raise ValueError("Der Val-Anteil muss zwischen 0 und 1 liegen.")
    plan = SplitPlan()
    fixed_train, fixed_val, automatic = [], [], []
    for item in items:
        {
            "test": plan.test,
            "train": fixed_train,
            "val": fixed_val,
            "auto": automatic,
        }[role_of(item)].append(item)
    plan.fixed_train, plan.fixed_val = len(fixed_train), len(fixed_val)
    total = len(fixed_train) + len(fixed_val) + len(automatic)
    if total < 3:
        plan.train, plan.val = fixed_train + automatic, fixed_val
        plan.issues.append(
            Issue(
                "error", "Mindestens drei beschriftete Bilder für Training und Validierung nötig."
            )
        )
        return plan
    shuffled = list(automatic)
    random.Random(seed).shuffle(shuffled)
    target = max(1, round(total * val_fraction))
    room = max(0, len(shuffled) + len(fixed_train) - MIN_TRAIN)
    random_val = min(max(0, target - len(fixed_val)), len(shuffled), room)
    plan.val = fixed_val + shuffled[:random_val]
    plan.train = fixed_train + shuffled[random_val:]
    add = plan.issues.append

    if len(plan.train) < MIN_TRAIN:
        add(
            Issue(
                "error",
                f"Zu wenige Trainingsbilder ({len(plan.train)}). Feste Validierungsbilder "
                "zurück auf Automatisch setzen.",
                "reset",
            )
        )
    if not plan.val:
        add(
            Issue(
                "error",
                "Kein Validierungsbild: Alle Bilder sind fest dem Training zugeordnet. "
                "Einige Bilder auf Automatisch oder Validierung setzen.",
                "reset",
            )
        )
    names = list(classes)

    def missing(split):
        present = {class_id for item in split for class_id in class_ids_of(item)}
        return [name for index, name in enumerate(names) if index not in present]

    if names and plan.train and (absent := missing(plan.train)):
        fixed_classes = {class_id for item in fixed_val for class_id in class_ids_of(item)}
        blocked = [name for name in absent if names.index(name) in fixed_classes]
        if blocked:
            add(
                Issue(
                    "error",
                    f"Im Training fehlen Beispiele für: {', '.join(blocked)}. Alle Bilder dieser "
                    "Klasse sind fest der Validierung zugeordnet.",
                    "show_val",
                )
            )
        if chance := [name for name in absent if name not in blocked]:
            add(
                Issue(
                    "warning",
                    f"Im Training fehlen Beispiele für: {', '.join(chance)}. Mehr Bilder "
                    "beschriften oder einzelne fest dem Training zuordnen.",
                )
            )
    if len(fixed_val) / total > MAX_FIXED_VAL_SHARE and plan.train:
        add(
            Issue(
                "warning",
                f"Viele feste Validierungsbilder ({round(len(fixed_val) / total * 100)} %). "
                "Dem Modell fehlen "
                "dann Trainingsbeispiele; einige zurück auf Automatisch setzen.",
                "show_val",
            )
        )
    if plan.val and total >= 6 and len(plan.val) < max(2, round(total * 0.1)):
        add(
            Issue(
                "warning",
                f"Nur {len(plan.val)} Validierungsbild{'er' if len(plan.val) != 1 else ''}: Die "
                "Qualitätsmessung ist kaum aussagekräftig.",
                "reset" if fixed_train else None,
            )
        )
    if names and plan.val and not plan.errors and (absent := missing(plan.val)):
        add(Issue("warning", f"Keine Validierungsbeispiele für: {', '.join(absent)}."))
    return plan
