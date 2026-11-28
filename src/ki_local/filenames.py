"""Für alle drei Betriebssysteme geeignete Projektordnernamen."""

import re

WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
}


def project_slug(name):
    slug = re.sub(r"[^\w-]+", "-", name.strip(), flags=re.UNICODE).strip("-_")[:80]
    if not slug:
        raise ValueError("Bitte einen Projektnamen mit Buchstaben oder Zahlen eingeben.")
    return f"Projekt-{slug}" if slug.upper() in WINDOWS_RESERVED else slug
