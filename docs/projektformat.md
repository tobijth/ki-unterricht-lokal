# Projektformat und Dateisicherheit

```text
Gefäße-erkennen/
├── Gefäße-erkennen.ki.json   Projektdatei (ältere Projekte: project.json)
├── images/                  Übernommene Originalbilder (unverändert, mit Metadaten)
├── models/                  Kopierte oder heruntergeladene .pt-Modelle
├── datasets/<Import-ID>/     Bilder ohne Metadaten, Labels, data.yaml, manifest.json
├── training/<Lauf-ID>/       run.json, Diagramme, weights/best.pt
└── results/                 Ergebnisse älterer Versionen
```

## Projektdatei (Version 1)

- `name`, `description`, `created_at`, `modified_at`;
- `models`, `datasets`, `runs`, `results`: Einträge mit stabiler ID, Pfad und Metadaten;
- `media`: Projektbilder mit stabiler ID und relativem Pfad;
- `media_roots`: verknüpfte Ordner mit stabiler ID und **absolutem** Quellpfad; deren
  Medienpfade sind relativ zum jeweiligen Ordner und tragen dessen `root_id`;
- `annotation_classes`: Klassen mit stabiler ID, Name und Farbe;
- `annotations`: normalisierte Rechtecke pro Medien-ID mit Klasse und Ebenensichtbarkeit;
  `"background": true` markiert ein Bild ohne Rechtecke als Hintergrundbild;
- `splits`: feste Verwendung pro Medien-ID (`"train"`, `"val"` oder `"test"`); fehlende
  Einträge gelten als automatisch. Datensatz-`manifest.json` vermerkt die Anzahl fester Rollen
  unter `fixed_roles`, `training/<Lauf>/run.json` die Validierungskennzahlen unter `metrics`;
- `selection`: Modell-IDs für `recognition`, `training`, `compare_left`, `compare_right`
  sowie eine Datensatz-ID für `dataset`;
- `state.model_setup`: Ergebnis des Modell-Assistenten (Modelle, Standardmodell, Abschluss);
- `state.workspace`: aktive Ansicht, Bild- und Modellpfade der drei Bildansichten,
  Trainingseingaben, Parameter und Panelaufteilung. Fehlende Dateien bleiben als Pfade erhalten
  und werden beim Wiederöffnen angezeigt.

Ältere Versionen schrieben zusätzlich `workflow`, `learning_goal` sowie weitere
`state`-Felder (`image_folder`, `classes`, `test_images`, `task_configured`, `node_editor` …).
Diese Felder bleiben beim Speichern unverändert erhalten. Fehlt `state.workspace`, wird die
Ansicht einmalig aus ihnen abgeleitet; danach werden sie nicht mehr gelesen. `workflow` muss
für die Kompatibilität mit älteren Versionen vorhanden bleiben.

## Pfade und Verschieben

Interne Verweise sind relativ zum Projektordner; ein Projekt mit internen Dateien kann als
ganzer Ordner verschoben werden. `data.yaml` verwendet relative Pfade; während des Trainings
entsteht im Laufordner eine aufgelöste Arbeitskonfiguration mit absoluten Pfaden
(`data-resolved.yaml`). Nach dem Lauf – auch nach Abbruch oder Fehler – wird sie gelöscht, und
absolute Pfade in `args.yaml` sowie in den Checkpoints (`weights/*.pt`: Trainingsargumente,
Modellpfad, Git-Angaben) werden durch Pfade relativ zum Laufordner oder Dateinamen ersetzt.
Verknüpfte externe Ordner müssen an ihrem gespeicherten Ort verfügbar bleiben.

`manifest.json` eines Datensatzes dokumentiert Klassen, Aufteilung, Dateinamen und
SHA-256-Prüfsummen der Quellbilder, aber keine absoluten Quellpfade. `run.json` nennt Datensatz,
Ausgangsmodell und Ergebnis (`weights/best.pt`) nur relativ.

## Speichern

Die Projektdatei wird atomar ersetzt (temporäre Datei, `fsync`, Umbenennen). Ein Schreibfehler
erhält den letzten gespeicherten Stand. Importe, Datensätze und Läufe schreiben jeweils in neue
Ordner und überschreiben weder Originale noch frühere Ergebnisse.

Die Liste zuletzt geöffneter Projekte liegt im Benutzerordner (`recent-projects.json`) und ist
keine Voraussetzung für das Wiederöffnen.
