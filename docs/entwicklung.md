# Entwicklung

## Mit vorhandenem uv

```bash
uv sync --locked
uv run ki-gui                      # Oberfläche
uv run python -m ki_local --smoke-test   # Oberfläche kurz öffnen und schließen
uv run ki-doctor                   # Versionen und Rechengeräte anzeigen
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Im Entwicklungsordner nicht die Starter verwenden: Sie nutzen eine eigene Python-Laufzeit
(`.python/`) und einen eigenen Paketcache (`.uv-cache/`), laden daher beim ersten Mal rund
2 GB herunter und ersetzen `.venv` durch eine Umgebung ohne pytest und ruff. Das nächste
`uv sync` stellt die Entwicklungsumgebung wieder her.

Die Tests brauchen weder Internet noch ein echtes Modell. Die Liste zuletzt geöffneter
Projekte wird dabei isoliert. Betriebssystem-Dateidialoge, Gatekeeper/SmartScreen und das
Öffnen von Ordnern lassen sich nur in einer echten Desktop-Sitzung prüfen; vor einem Release
die Starter daher auf Windows, macOS und Linux manuell ausprobieren.

## Terminalbefehle ohne Projekt

```bash
uv run ki-model      # Offizielles Startmodell (SHA-256-geprüft) nach src/yolo_models/weights/
uv run ki-import --images input/images --annotations input/annotations/abgabe.zip --classes configs/classes.txt
uv run ki-train --data output/dataset/<Import-ID>/data.yaml --model src/yolo_models/weights/yolo26n.pt
```

Die CLI legt Datensätze unter `output/dataset/` und Läufe unter `output/training/` ab. Bilder
unter `input/test/` gelten als zurückgehaltene Testbilder und werden nie importiert.
`KI_PROJECT_ROOT` legt bei abweichender Installation die lokale Datenablage fest; eine
Paketinstallation ohne Quellordner nutzt den Benutzerdatenordner.

Die uv-Konfiguration installiert unter Linux und Windows CPU-PyTorch und unter macOS die
nativen Pakete für Apple Silicon. Training läuft standardmäßig auf der CPU. CUDA erfordert
eine bewusste Änderung der Paketquelle und passende Treiber. Intel-Macs werden nicht
unterstützt.

## Laufzeitschutz

`ki_local.paths.configure_runtime()` setzt vor jedem Laden von Ultralytics:

- `YOLO_OFFLINE=true` und `YOLO_AUTOINSTALL=false` – keine Netzwerkzugriffe oder
  Paketinstallationen durch Ultralytics;
- `ULTRALYTICS_SAFE_LOAD=1` – `.pt`-Dateien werden mit `weights_only` und einer Allowlist
  bekannter Klassen geladen; fremde Pickle-Inhalte werden abgelehnt.

`import_yolo()` schaltet zusätzlich die Ultralytics-Nutzungsstatistik (`sync`) dauerhaft ab.
Modelle immer über `load_yolo()` laden.

Nach jedem Trainingslauf entfernt `yolo_models.runs.scrub_run()` absolute Pfade aus
`args.yaml` und den Checkpoints und löscht `data-resolved.yaml`; siehe
[Projektformat](projektformat.md#pfade-und-verschieben).

Beim ersten Start laden die Starter uv direkt von GitHub und prüfen es gegen eine fest
eingetragene SHA-256-Prüfsumme (`start.sh`: macOS arm64, Linux x64/arm64; `start.ps1`:
Windows x64). Python-Laufzeiten prüft uv selbst, Pakete über die Hashes in `uv.lock`.
Für eine neue uv-Version Versionsnummer und Prüfsummen in beiden Startern ersetzen; die Werte
stehen in den `.sha256`-Dateien des GitHub-Releases von `astral-sh/uv`.

Trainingsworker lassen sich plattformunabhängig abbrechen: Die Oberfläche legt eine
Abbruchdatei an (`--cancel-file`), der Worker löst daraufhin SIGINT in seinem Hauptthread aus
und beendet sich geordnet. Unter macOS/Linux kommt zusätzlich SIGTERM; reagiert der Prozess
nicht, wird er nach 10 Sekunden beendet.

## Codeaufbau

| Modul | Aufgabe |
| --- | --- |
| `display/app.py` | Hauptfenster: Projektlebenszyklus, Hintergrundjobs, Erkennung, Speichern |
| `display/start_screen.py` | Startbildschirm, Projektdialog, zuletzt geöffnete Projekte |
| `display/window_chrome.py` | Menüs, Tastenkürzel, Statusleiste, Aktionszustände |
| `display/window_models.py` | Modellauswahl, Modell-Assistent, Modellverwaltung |
| `display/window_media.py` | Bilder übernehmen, Ordner verknüpfen und entfernen |
| `display/window_help.py` | Hilfe-, Info- und Lizenzdialoge |
| `display/training_controller.py` | Trainingsläufe starten, zuordnen, abschließen |
| `display/training.py` | Trainingsunterprozess und Fortschrittsereignisse |
| `display/workspace.py` | Bildansichten, Bilderbereich und Ansichtswechsel |
| `display/training_view.py`, `attributes.py` | Trainingsansicht, Parameter, Auswahlfelder |
| `display/theme.py`, `assets/theme.qss` | Farben, Typografie, Stilregeln |
| `ki_local/project.py` | Projektdateiformat |
| `ki_local/paths.py` | Pfade und Laufzeitschutz |
| `data_tools/` | Prüfung und Export von Datensätzen |
| `yolo_models/` | Download, Training, Vorhersage, Läufe |

## Repositories

Entwickelt wird im privaten Repo `tobijth/ki-unterricht-lokal-dev` mit vollständiger Historie.
Das öffentliche Repo `tobijth/ki-unterricht-lokal` enthält nur veröffentlichte Stände, je einen
Commit pro Version, ohne Entwicklungshistorie. Ein neuer Stand wird so übernommen:

```bash
sh qa/publish.sh "Version 0.2: Kurzbeschreibung"          # Probelauf: zeigt die Änderungen
sh qa/publish.sh "Version 0.2: Kurzbeschreibung" --push   # veröffentlicht
```

Das Skript übernimmt nur versionierte Dateien des aktuellen Commits (`git archive`) und
committet als „Private User“. Beiträge aus dem öffentlichen Repo (Issues, Pull Requests) werden
von Hand im Entwicklungs-Repo umgesetzt und mit dem nächsten Stand veröffentlicht. Tags mit alter
Historie (`backup/…`) nie in ein öffentliches Repo pushen.

## Releases

Es gibt keine automatische CI; vor jedem Release diese Liste abarbeiten.

1. Versionsnummer in `pyproject.toml` erhöhen, `uv lock` ausführen.
2. Prüfungen unter Linux:

   ```bash
   uv run ruff check . && uv run ruff format --check .
   uv run pytest
   uv run python -m ki_local --smoke-test
   uv build
   uv run python qa/package_check.py dist/<Datei>.whl --source dist/<Datei>.tar.gz
   ```

3. Auf **jeder Zielplattform** (Windows 10/11, macOS 15 mit Apple-Chip, Linux), möglichst
   mit frischem Benutzerkonto und aus einem frisch entpackten ZIP:
   - Erststart mit dem Starter, ohne vorinstalliertes uv; Windows zusätzlich aus einem Pfad
     mit Leerzeichen und Umlaut, macOS mit Quarantäne-Flag (ZIP per Browser geladen);
   - Projekt anlegen, Startmodell laden, fünf Bilder übernehmen und beschriften;
   - Training mit 1–2 Epochen starten, einmal **abbrechen** (muss in wenigen Sekunden enden),
     einmal durchlaufen lassen; Ergebnis in Einzelansicht und Vergleich erkennen lassen;
   - Projekt schließen, wieder öffnen, Zustand prüfen;
   - Tastenkürzel (macOS: ⌘, ⌫) und Fenster bei 1366 × 768 mit 125 % Skalierung;
   - `python -m ki_local --export-licenses <Ordner>` bzw. Starter mit
     `--export-licenses` ausführen und den Export dem Release beilegen.
4. Git-Tag `v<Version>` setzen und das Programm-ZIP nur aus versionierten Dateien bauen –
   so können keine lokalen Laufzeiten, Projekte oder Ausgaben hineingeraten:

   ```bash
   git archive --format=zip --prefix=KI-Werkstatt/ -o dist/KI-Werkstatt-<Version>.zip v<Version>
   ```

5. ZIP, Wheel, Quellarchiv und Lizenzexporte zusammen veröffentlichen; siehe
   [SOURCE_CODE.txt](../SOURCE_CODE.txt). Die Release-Notiz nennt Systemvoraussetzungen,
   „erster Start braucht Internet und mehrere GB Speicher“ und bekannte Einschränkungen.
