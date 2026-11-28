"""Kleine, einheitliche SVG-Symbole für die Desktop-Navigation."""

from PySide6.QtGui import QIcon, QPixmap

PATHS = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 10v8M14 10v8"/>',
    "eye": (
        '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'
    ),
    "eye-off": (
        '<path d="m3 3 18 18M8 5.8A12 12 0 0 1 12 5c6 0 10 7 10 7a18 18 0 0 1-4 4'
        'M6 7a22 22 0 0 0-4 5s4 7 10 7a13 13 0 0 0 5-1M10 10a3 3 0 0 0 4 4"/>'
    ),
    "terminal": (
        '<rect x="3" y="4" width="18" height="16" rx="1"/><path d="m6 9 3 3-3 3M12 16h5"/>'
    ),
    "run": '<path d="m8 4 12 8-12 8z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx=".5" fill="currentColor"/>',
    "wrench": (
        '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8'
        "a6 6 0 0 1-7.9 7.9L6.1 21a2.1 2.1 0 0 1-3-3l7.6-7.6"
        'a6 6 0 0 1 7.9-7.9z"/>'
    ),
    "image": (
        '<rect x="3" y="4" width="18" height="16" rx="1"/>'
        '<circle cx="8" cy="9" r="1.5"/>'
        '<path d="m3 17 5-5 4 4 4-6 5 7"/>'
    ),
    "window": ('<rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 8h18"/>'),
    "windows": (
        '<rect x="1" y="5" width="10" height="14" rx="1"/>'
        '<rect x="13" y="5" width="10" height="14" rx="1"/>'
        '<path d="M1 9h10M13 9h10"/>'
    ),
    "help": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7v.2"/>',
    "project": '<path d="M3 7h6l2 2h10v11H3z"/><path d="M3 7V4h7l2 3"/>',
    "model": '<path d="m12 3 9 5-9 5-9-5zM3 8v9l9 5 9-5V8M12 13v9"/>',
    "data": (
        '<rect x="3" y="4" width="18" height="16" rx="2"/>'
        '<circle cx="8" cy="9" r="1.5"/>'
        '<path d="m4 18 6-6 4 4 3-3 4 4"/>'
    ),
    "training": '<path d="M4 20V5M4 20h17M8 16l4-5 4 2 5-8"/><path d="M17 5h4v4"/>',
    "recognition": (
        '<path d="M8 3H3v5M16 3h5v5M21 16v5h-5M3 16v5h5"/>'
        '<rect x="7" y="7" width="10" height="10" rx="1"/>'
    ),
    "compare": (
        '<rect x="2" y="5" width="8" height="14" rx="1"/>'
        '<rect x="14" y="5" width="8" height="14" rx="1"/>'
        '<path d="M12 3v18"/>'
    ),
    "lock": (
        '<rect x="5" y="10" width="14" height="11" rx="2"/>'
        '<path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>'
    ),
    "folder": '<path d="M3 6h6l2 2h10l-2 12H3zM3 6V4h7l2 2h8v2"/>',
    "folder-open": (
        '<path d="M3 7V4h7l2 3h5M3 7h6l2 2h5M3 7v13h15l3-8H8l-3 8"/><path d="M17 3h4v4M21 3l-5 5"/>'
    ),
    "folder-plus": ('<path d="M3 6h6l2 2h10v12H3zM3 6V4h7l2 2h8v2"/><path d="M12 11v6M9 14h6"/>'),
    "settings": (
        '<path d="M4 6h16M4 12h16M4 18h16"/>'
        '<circle cx="8" cy="6" r="2"/>'
        '<circle cx="16" cy="12" r="2"/>'
        '<circle cx="10" cy="18" r="2"/>'
    ),
    "history": '<path d="M4 8a9 9 0 1 1-1 8M4 3v5h5M12 7v6l4 2"/>',
    "chevron-down": '<path d="m6 9 6 6 6-6"/>',
    "chevron-right": '<path d="m9 6 6 6-6 6"/>',
    "chevron-left": '<path d="m15 6-6 6 6 6"/>',
    "collapse-all": '<path d="m7 4 5 5 5-5M7 20l5-5 5 5"/>',
    "expand-all": '<path d="m7 9 5-5 5 5M7 15l5 5 5-5"/>',
    "next-open": '<circle cx="8" cy="12" r="4"/><path d="M14 12h7M18 9l3 3-3 3"/>',
    "tag": '<path d="M3 12V4h8l10 10-7 7z"/><circle cx="7.5" cy="8" r="1.2"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16zM13 7l4 4"/>',
    "filter": '<path d="M4 5h16l-6 7v6l-4 2v-8z"/>',
    "background": '<rect x="3" y="5" width="18" height="14" rx="1"/><path d="m4 4 16 16"/>',
}


def icon(name, active=False, *, color=None):
    color = color or ("#94cff7" if active else "#98aabe")
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" color="{color}">'
        f'<g fill="none" stroke="{color}" stroke-width="1.5" '
        f'stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</g></svg>'
    )
    pixmap = QPixmap(48, 48)
    pixmap.loadFromData(svg.encode(), "SVG")
    return QIcon(pixmap)


def toggle_icon(button, symbol, color="#c7c7c7", active="#8ecae6"):
    """Umschalter: Symbol eingeschaltet in Blau, damit der Zustand auf einen Blick erkennbar ist."""
    button.setProperty("toggle", "true")

    def update(checked):
        button.setIcon(icon(symbol, color=active if checked else color))

    button.toggled.connect(update)
    update(button.isChecked())


# Sichtbarer Abstand zwischen Symbolen = Layoutabstand (2 px) + 2 × GLYPH_PAD = 8 px.
GLYPH_PAD = 3


def fit_to_glyph(button, height=20, pad=GLYPH_PAD):
    """Knopfbreite an das tatsächlich gezeichnete Symbol anpassen.

    Schmale Zeichen (‹ ›) und breite (⟶, Ordner) bekommen so links und rechts gleich viel Luft;
    in einer Leiste entstehen gleichmäßige Lücken statt 6 bis 19 px.
    """
    size = button.iconSize()
    image = button.icon().pixmap(size).toImage()
    ratio = image.devicePixelRatio() or 1
    columns = [
        x
        for x in range(image.width())
        if any(image.pixelColor(x, y).alpha() > 40 for y in range(image.height()))
    ]
    glyph = (columns[-1] - columns[0] + 1) / ratio if columns else size.width()
    button.setFixedSize(max(12, round(glyph) + 2 * pad), height)
    return button
