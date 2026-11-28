# KI-Werkstatt · Objekterkennung lokal

Eine Python-/PySide6-Desktop-Anwendung für den Unterricht: Bilder beschriften, YOLO lokal
per Fine-Tuning anpassen und Modelle an Bildern ausprobieren und vergleichen.
Kein Konto, kein API-Schlüssel, keine Datenbank. Nach der Einrichtung läuft alles offline.

- [Benutzung](docs/benutzung.md) – Projekte, Bilder, Beschriftung, Training, Erkennung
- [Projektformat](docs/projektformat.md) – Ordnerstruktur, Projektdatei, Dateisicherheit
- [Entwicklung](docs/entwicklung.md) – Terminalbefehle, Tests, Paketbau, Codeaufbau

## Starten

Den Programmordner an einen beschreibbaren Ort entpacken und den passenden Starter öffnen:

| System | Starter |
| --- | --- |
| Windows 10/11, 64 Bit | `start.cmd` doppelklicken |
| macOS 15 oder neuer, Apple-Chip (M1 oder neuer) | `start.command` im Finder öffnen |
| Linux x64 mit Desktop, glibc ≥ 2.34 | `./start.sh` oder `sh start.sh` |

Beim ersten Start richten die Starter eine lokale Python-Laufzeit und die festgelegten Pakete
ein. Dafür ist Internet nötig; Python und uv müssen nicht vorinstalliert sein. Die Starter
benötigen keine Administratorrechte und ändern weder PATH, Shellprofile noch Registry.
Python, Pakete und Caches liegen unter `.python/`, `.venv/`, `.tools/` und `.uv-cache/` im
Programmordner. Die Umgebung ist betriebssystemspezifisch: beim Wechsel des Systems den
Programmordner ohne diese Ordner kopieren und die Laufzeit dort neu einrichten.

**macOS:** Beim ersten Öffnen meldet macOS, dass `start.command` nicht geprüft werden kann.
Ab macOS 15 hilft „Rechtsklick → Öffnen“ nicht mehr. Stattdessen
**Systemeinstellungen → Datenschutz & Sicherheit** öffnen, nach unten scrollen,
**Dennoch öffnen** wählen und bestätigen. Wurde das Ausführungsrecht beim Entpacken entfernt,
einmal `chmod +x start.command` im Terminal ausführen. In der Oberfläche gilt ⌘ statt Strg;
gelöscht wird mit ⌫.

**Windows:** Den Programmordner an einen kurzen Pfad legen, z. B. `C:\KI-Werkstatt`. Sehr tiefe
Pfade (etwa doppelt entpackte Ordner unter *Downloads*) können die Windows-Pfadlänge
überschreiten. Auf verwalteten Schulrechnern können Gruppenrichtlinien PowerShell-Skripte
oder Programme in Benutzerordnern sperren; dann muss die IT `start.ps1` bzw. den
Programmordner freigeben.

**Linux** benötigt die üblichen Qt-/OpenGL-Bibliotheken einer Desktop-Installation,
beispielsweise Ubuntu ab 22.04 oder Debian ab 12. Die Starter installieren keine Systempakete.
Viele Bilddateien in einem Projekt können das Limit für Dateiüberwachung erreichen
(`fs.inotify.max_user_watches`); neue Dateien werden dann erst erkannt, wenn das Fenster
wieder aktiviert wird.

## Datenschutz

- **Keine Telemetrie.** Die Anwendung sendet keine Nutzungsdaten. Die Nutzungsstatistik von
  Ultralytics ist abgeschaltet; die YOLO-Laufzeit arbeitet im Offline-Modus.
- **Netzwerk** wird nur beim ersten Start (Laufzeit) und beim ausdrücklichen Herunterladen
  offizieller YOLO-Modelle genutzt. uv, Python, Pakete und Modelle werden per SHA-256 geprüft.
- **Bildmetadaten:** Die Kopien in `datasets/` enthalten nur Pixel – EXIF-Daten wie
  GPS-Position, Kamera oder Name entfallen. Originalbilder bleiben unverändert, auch unter
  `images/` im Projekt; sie enthalten weiterhin ihre Metadaten.
- **Pfade:** Absolute Pfade enthalten oft den Benutzernamen. Datensätze, Trainingsläufe und
  trainierte Modelle (`best.pt`, `args.yaml`) speichern deshalb nur relative Pfade oder
  Dateinamen; Ultralytics' eigene absolute Pfade werden nach jedem Lauf entfernt. Ausnahme:
  Verknüpfte externe Ordner stehen mit absolutem Pfad in der Projektdatei. Zum Weitergeben
  eines Modells genügt `training/<Lauf>/weights/best.pt`. Modelle aus älteren Versionen
  enthalten noch absolute Pfade; vor dem Weitergeben neu trainieren.
- **Speicherort:** Neue Projekte liegen standardmäßig unter *Dokumente/KI-Werkstatt-Projekte*.
  Wird *Dokumente* mit OneDrive oder iCloud synchronisiert, landen die Bilder in der Cloud;
  der Projektdialog weist darauf hin. Dann einen lokalen Ordner wählen.
- **Zuletzt geöffnete Projekte** werden pro Benutzerkonto gespeichert (Linux
  `~/.local/share/KI-Werkstatt`, macOS `~/Library/Application Support/KI-Werkstatt`,
  Windows `%LOCALAPPDATA%\KI-Werkstatt`), nicht im gemeinsamen Programmordner.
- **MakeSense** ist eine externe Website. Wer dort beschriftet, öffnet die Bilder im Browser;
  die integrierte Beschriftung im Bereich *Bilder* bleibt vollständig lokal.

## Hinweise für Schulen

Die Anwendung hat keinen Server und kein Konto; Bilder, Beschriftungen und Modelle bleiben auf
dem Rechner bzw. im gewählten Projektordner. Für die Freigabe durch IT oder Datenschutz:

- **Netzwerkziele** nur bei der Einrichtung und beim Modell-Download: `github.com` und
  `releases.astral.sh` (uv, Python, YOLO-Modelle), `pypi.org`/`files.pythonhosted.org` und
  `download.pytorch.org` (Pakete). Danach ist kein Internet nötig.
- **Motive:** Möglichst Gegenstände fotografieren. Sind Personen erkennbar, gelten die Regeln
  der Schule zu Fotos und Einwilligungen. Trainingsordner enthalten Vorschaucollagen aus den
  Trainingsbildern (`train_batch*.jpg`, `val_batch*.jpg`).
- **Aufbewahrung:** Projektordner nach den Vorgaben der Schule ablegen und nach der
  Unterrichtseinheit löschen. Das Entfernen des Programms löscht keine Projekte.

## Sicherheit von Modelldateien

`.pt`-Dateien können Programmcode enthalten. Die Anwendung lädt Modelle deshalb nur
eingeschränkt: Dateien im Ultralytics-YOLO-Format funktionieren, Dateien mit fremden Inhalten
werden mit einer Fehlermeldung abgelehnt, ohne Code auszuführen. Trotzdem nur Modelle aus
vertrauenswürdiger Quelle verwenden.

## Entfernen

1. Das Programm schließen.
2. Den Programmordner löschen, einschließlich der versteckten Ordner `.tools/`, `.python/`,
   `.venv/`, `.uv-cache/` und `.cache/`.
3. Optional den Benutzerordner `KI-Werkstatt` (siehe *Datenschutz*) löschen; er enthält nur
   die Liste zuletzt geöffneter Projekte.

Projektordner mit Bildern, Beschriftungen, Modellen und Ergebnissen bleiben erhalten und
werden bei Bedarf separat gelöscht. Ein zuvor eigenständig installiertes uv bleibt erhalten.

## Fehler melden

Fehler bitte als Issue unter <https://github.com/tobijth/ki-unterricht-lokal/issues> melden,
mit Version (**Hilfe → Über die Anwendung**), Betriebssystem, den Schritten bis zum Fehler und, falls
vorhanden, dem Terminalprotokoll (**Datei → Terminalprotokoll speichern …**). Vorher prüfen, dass
Protokoll und Screenshots keine Namen, Pfade mit Benutzernamen oder privaten Bilder zeigen.

## Lizenz und Credits

Der eigene Anwendungscode steht unter **AGPL-3.0-only**; siehe [LICENSE](LICENSE) und
[NOTICE](NOTICE). Qt/PySide6/Shiboken werden dynamisch unter LGPL-3.0 verwendet.
Drittanbietertexte, Urheberhinweise und installierte Versionen stehen unter
**Hilfe → Lizenzen und Quellcode …**, in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)
und unter `third_party/`. [SOURCE_CODE.txt](SOURCE_CODE.txt) beschreibt Quellcodezugang,
Paketbau und den Austausch dynamischer Bibliotheken.

Die vortrainierten YOLO26-Modelle stammen von Ultralytics und stehen unter AGPL-3.0
(alternativ Ultralytics-Enterprise-Lizenz). Nach Auffassung von Ultralytics gilt das auch für
daraus per Fine-Tuning entstandene Modelle. Wer eigene Modelle veröffentlicht oder in anderen
Produkten einsetzt, sollte die Bedingungen unter <https://www.ultralytics.com/license> prüfen.

Lizenznachweise der installierten Umgebung lassen sich ohne GUI und offline exportieren:

```sh
python -m ki_local --export-licenses ./lizenznachweise
```

Das Ziel muss ein neuer Ordner sein. Die Starter akzeptieren dieselben Optionen
(`--licenses`, `--export-licenses ORDNER`). Programmpakete enthalten keine Beispielfotos,
Datensätze oder Modellgewichte.
