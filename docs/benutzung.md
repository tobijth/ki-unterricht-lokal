# Benutzung

Tastenkürzel sind für Windows und Linux angegeben. Unter macOS gilt ⌘ statt Strg und ⌫ statt
Entf. **Hilfe → Tastenkürzel** zeigt die Kürzel des jeweiligen Systems.

## Projekte

Beim Start erscheint die Projektauswahl. **Neu** öffnet den Projektersteller mit Name und
Speicherort. Er legt einen eigenen Projektordner mit `<Ordnername>.ki.json` sowie `images/`,
`models/`, `datasets/`, `training/` und `results/` an. Neue Projekte liegen standardmäßig unter
**Dokumente/KI-Werkstatt-Projekte**; der Speicherort ist frei wählbar.

Danach öffnet sich der Modell-Assistent für Modellauswahl, Bereitstellung und Standardmodell.
Zur Wahl stehen YOLO26 Nano, Small und Medium sowie eigene lokale `.pt`-Dateien. Vorhandene
offizielle Dateien werden per SHA-256 erkannt und wiederverwendet; nur fehlende Modelle werden
heruntergeladen. Fortschritt, Wiederholung nach einem Fehler und Abbruch sind im Assistenten
verfügbar. Fertige Dateien bleiben bei einem Abbruch erhalten.

Das Projekt speichert Modellverweise, Standardmodell und den Einrichtungsstand unter
`state.model_setup`. Beim Öffnen eines Projekts wird die Einrichtung erneut angeboten, wenn sie
fehlt oder Modelldateien fehlen. **Modelle → Modelle hinzufügen …** öffnet den Assistenten
jederzeit erneut.

Projekte werden über **Datei → Neues Projekt …**, **Projekt öffnen …** und **Zuletzt geöffnet**
verwaltet. Änderungen werden nach kurzer Verzögerung automatisch gespeichert, außerdem beim
Projektwechsel und Schließen. **Ungespeichert** im Footer zeigt ausstehende Änderungen;
**Speichern** erlaubt einen sofortigen erneuten Versuch. Ein Schreibfehler erhält den zuletzt
gespeicherten Stand und verhindert das Schließen oder Wechseln des Projekts.

## Arbeitsoberfläche

Die schmale Sidebar bietet von oben nach unten **Bilder** (Strg+1), **Training** (Strg+2),
**Einzelansicht** (Strg+3) und **Objektvergleich** (Strg+4). Ansicht, Panelaufteilung und
aufgeklappte Ordner werden mit dem Projekt gespeichert; **Ansicht → Anordnung zurücksetzen**
stellt die Vorgabe wieder her.

### Bilder

Links stehen die Projektmedien, in der Mitte die Galerie, rechts die Beschriftung.

**Projektmedien** zeigt den Projektordner mit aufklappbaren Unterordnern und Bildern. Die
Checkbox vor einem Bild oder Ordner bestimmt, ob er in der Galerie erscheint; ein Ordnerhaken
steuert alle enthaltenen Bilder, ein Teilhaken kennzeichnet gemischte Auswahl.

- Das **Ordner-mit-Plus-Symbol** (oder Hereinziehen eines Ordners) verknüpft einen weiteren
  Ordner. Seine Dateien bleiben am ursprünglichen Ort; der Pfad wird in der Projektdatei
  gespeichert. Überlappende Bereiche werden nicht doppelt eingebunden. Das Kontextmenü entfernt
  eine Verknüpfung wieder.
- Ist ein verknüpfter Ordner nicht erreichbar, fragt ein Dialog nach: **Bezüge behalten**
  (z. B. bei getrenntem Laufwerk) oder **Ausgewählte Bezüge entfernen**. Dateien werden dabei nie
  gelöscht.
- Einzelne Bilddateien lassen sich hereinziehen oder über das Bildsymbol auswählen. Sie werden
  nach `images/` kopiert; Originale bleiben erhalten. Byte-identische Bilder werden erkannt,
  gleichnamige unterschiedliche Dateien erhalten eindeutige Namen.
- Bilder direkt im Projektordner werden automatisch erkannt. `models/`, `datasets/`,
  `training/`, `results/`, versteckte Verzeichnisse und Symlinks werden nicht durchsucht.

**Galerie:** Bilder oder Ordner lassen sich aus dem Baum in die Galerie ziehen;
Mehrfachauswahl mit Strg/Shift, Doppelklick oder Enter fügt ein Bild hinzu. Die Galerie hält
nur Verweise. Ein Klick öffnet das Bild rechts. Entf entfernt nur den Galerieverweis.
Grün markierte Bilder (**✓ Beschriftet**) haben Rechtecke im Projekt oder eine gültige
YOLO-Beschriftung; offene Bilder sind rot (**○ Offen**). **✓ Hintergrund** kennzeichnet Bilder
ohne gesuchte Objekte (siehe unten); eine ausdrücklich leere TXT zählt ebenso. Die Markierung
prüft Dateizuordnung und Koordinaten, nicht die inhaltliche Richtigkeit. Der Kopf zeigt den
Fortschritt („54 / 59 beschriftet“); der **Trichter** filtert die Galerie nach offenen,
beschrifteten oder fest zugeordneten Bildern.

**Verwenden für:** Rechtsklick auf Galeriebilder (auch mehrere) oder einen ganzen Ordner im Baum
legt fest, wofür Bilder beim Training dienen:

| Rolle | Bedeutung |
| --- | --- |
| Automatisch | Standard: zufällige, reproduzierbare Aufteilung nach dem Validierungsanteil |
| Training | immer zum Lernen verwenden |
| Validierung | immer zur Qualitätsmessung zurückhalten, z. B. eine ganze Fotoserie |
| Test | nie trainieren; nach dem Training mit **Testbilder prüfen** auswerten |

Fest zugeordnete Bilder tragen ein Abzeichen (TR, VAL, TEST); im Kopf der Beschriftung zeigt und
ändert ein kleines Auswahlfeld die Rolle des geöffneten Bildes; das **i** daneben erklärt die Rollen.

**Bild für Bild:** Die Pfeile im Kopf der Beschriftung (A/D) wechseln zum vorherigen bzw.
nächsten Galeriebild, das Symbol daneben (N) springt zum nächsten offenen Bild.

**Rechtecke und Ebenen:** Oben eine Klasse suchen oder einen neuen Namen mit **+** bzw. Enter
anlegen; die Ziffern 1–9 wählen die ersten neun Klassen. Dann mit der linken Maustaste ein
Rechteck aufziehen; es übernimmt die gewählte Klasse.
Ein Klick wählt ein Rechteck, die Ecken ändern die Größe, die Kante verschiebt es. Scrollrad
zoomt, Alt+Ziehen oder die mittlere Maustaste verschieben die Ansicht, Esc bricht ab.
Die **Ebenen**-Liste gruppiert die Rechtecke nach Klasse. Ein Klick auf den Klassenkopf klappt
die Gruppe zu; die Symbole oben rechts klappen alle Gruppen zu bzw. blenden alle Ebenen aus.
Das **Auge** blendet ein Rechteck oder eine ganze Klasse aus (es bleibt eine gültige
Beschriftung), der **Papierkorb** bzw. Entf löscht es. Das **Etikett** unten (oder Rechtsklick
auf eine Ebene) ändert die Klasse eines vorhandenen Rechtecks. Bei Fotoserien bietet ein noch leeres
Bild über den Ebenen an, die Rechtecke des zuvor geöffneten Bildes zu **übernehmen**
(Strg+Umschalt+V); danach nur noch anpassen. Beim Zeichnen helfen gestrichelte Hilfslinien, Kanten genau zu treffen.

**Klassen verwalten:** Der Stift neben **+** bzw. ein Rechtsklick auf einen Klassenkopf in den
Ebenen benennt eine Klasse um, ändert ihre Farbe, führt sie mit einer anderen zusammen oder
löscht sie samt ihrer Rechtecke. Zusammenführen und Löschen fragen nach und lassen sich nicht
rückgängig machen; Bilddateien bleiben unverändert.

**Hintergrundbilder:** Enthält ein Foto keines der gesuchten Objekte, markiert das
durchgestrichene Bildsymbol unten es als Hintergrundbild. Es zählt dann als beschriftet und
wird ohne Rechtecke mittrainiert; das hilft gegen Fehlerkennungen. Ein gezeichnetes Rechteck
hebt die Markierung auf. Strg+Z macht Änderungen rückgängig,
Strg+Umschalt+Z wiederholt sie.

Klassen und Rechtecke werden atomar in der Projektdatei gespeichert; Originalbilder und
vorhandene YOLO-TXT bleiben unverändert. Vorhandene YOLO-Rechtecke werden angezeigt und
übernommen; ohne Klassennamen heißen deren Klassen zunächst `Klasse 0`, `Klasse 1` usw.

### Training

Links steht der Attribute Editor, rechts das Terminal. Das **i** in jeder Kategorie erklärt
deren Einstellungen ausführlich.

1. **Startmodell:** Vortrainiertes Ausgangsmodell wählen oder eine lokale `.pt`-Datei über das
   Ordnersymbol angeben. Eigene Trainingsergebnisse werden hier nicht angeboten; sie stehen für
   Erkennung und Vergleich bereit. Unter **Neues Modell → Name** lässt sich das Ergebnis
   benennen (optional, bis zu 80 Zeichen).
2. **Projektdaten:** **Projektmedien verwenden** ist standardmäßig aktiv. Alle beschrifteten
   Projektbilder einschließlich verknüpfter Ordner werden einbezogen, unabhängig von der Galerie.
   Offene Bilder werden ausgelassen, Hintergrundbilder und ausgeblendete Ebenen mittrainiert.
   Die Aufteilung („14 Training · 5 Validierung (2 fest, 3 zufällig) · 1 Test“) wird bei jeder
   Änderung live geprüft:
   - **Rot** (Start gesperrt): weniger als drei beschriftete Bilder, zu wenige
     Trainingsbilder, kein Validierungsbild, oder eine Klasse fehlt im Training, weil alle ihre
     Bilder fest der Validierung zugeordnet sind.
   - **Gelb** (Start möglich): mehr als 40 % feste Validierungsbilder, sehr wenige
     Validierungsbilder oder Klassen ohne Beispiel in Training bzw. Validierung.
   - Daneben stehen Lösungen: **Feste Rollen zurücksetzen** setzt Training- und
     Validierungsrollen auf Automatisch (Testbilder bleiben), **Validierungsbilder zeigen**
     öffnet die gefilterte Galerie zum gezielten Umstellen.
3. **Trainingsparameter:** Ein Häkchen aktiviert den eigenen Wert, sonst gilt der angezeigte
   Standard. Einstellbar sind Epochen, Bildgröße (in 32er-Schritten), Batchgröße,
   Validierungsanteil, Optimierer (Automatisch, AdamW, SGD), Lernrate, vorzeitiger Stopp,
   Zufallsstartwert sowie zufällige Drehungen und Spiegelungen. **Standardwerte
   wiederherstellen** setzt die Parameter zurück.

**Training starten** (bzw. Play über dem Terminal) prüft die Daten, erzeugt einen Datensatz und
trainiert in einem eigenen Prozess. Fortschritt, Fehler und Ergebnispfad erscheinen im Terminal.
**Abbrechen** bzw. das rote Quadrat stoppt den Lauf einschließlich Vorbereitung; während des
Laufs sind Eingaben und Projektwechsel gesperrt.

Jeder Lauf erhält einen neuen Ordner unter `training/`, der Datensatz einen unter `datasets/`.
Das fertige Modell liegt unter `training/<Lauf>/weights/best.pt`, wird der Modellverwaltung
zugeordnet und in Erkennung und Vergleich ausgewählt. Abgebrochene oder fehlgeschlagene Läufe
werden nicht als Modelle angeboten. EXIF-Drehungen werden nur in der Datensatzkopie in die
Pixel übernommen; die Kopien enthalten keine Bildmetadaten.

Nach dem Lauf zeigt der Trainingsbereich die Kennzahlen der Validierung: **Erkennungsgüte**
(mAP50), **Präzision** (Anteil richtiger Treffer) und **Trefferquote** (Anteil gefundener
Objekte), bei mehreren Klassen auch die stärkste und schwächste. **Verwechslungsmatrix** zeigt,
welche Klassen verwechselt werden. Gibt es Testbilder, wendet **Testbilder prüfen** das Modell
darauf an und listet im Terminal „x von y richtig“ mit Begründung je Bild. Während des Trainings
schätzt die Fortschrittsanzeige die Restzeit; ist das Fenster nicht im Vordergrund, meldet sich
die Anwendung über die Taskleiste bzw. das Dock, sobald das Training endet.

Die Standardwerte und das Rechengerät stammen aus `configs/training.yaml`; die Vorgabe ist CPU.

#### Externe YOLO-Daten (z. B. aus MakeSense)

Ohne **Projektmedien verwenden** erscheinen **Trainingsbilder**, **Beschriftungen**
(YOLO-ZIP/TXT) und **Klassenliste** (TXT oder Custom). So lassen sich Beschriftungen aus
[MakeSense](https://www.makesense.ai/) verwenden:

1. Fotos aufnehmen (JPG, PNG, WebP oder BMP); Perspektive, Hintergrund und Licht variieren.
   EXIF-Drehungen vorher fest in die Pixel übernehmen.
2. In MakeSense **Object Detection** wählen, Rechtecke zeichnen und Klassen zuweisen.
3. In allen Abgaben dieselben Klassen in derselben Reihenfolge verwenden,
   z. B. `0 = vase`, `1 = flasche`, `2 = schale`.
4. Als YOLO exportieren. Die ZIP enthält nur Beschriftungen, keine Bilder.
5. Originalfotos, ZIP/TXT und Klassenliste im Trainingsbereich auswählen.

Der Import prüft Zuordnung, doppelte Namen, identische Bilder, Klassen-IDs, Koordinaten und
Boxgrenzen. Hintergrundbilder brauchen eine **leere TXT-Datei**. ZIPs werden nicht
unkontrolliert entpackt. Falsch benannte Klassen lassen sich aus Zahlen nicht erkennen.

20 % der Bilder werden standardmäßig mit festem Seed zur Validierung zurückgehalten. Die
zufällige Aufteilung erkennt keine ähnlichen Fotoserien; solche Serien sollten gemeinsam in
einem Teil landen. Unabhängige Testbilder niemals mittrainieren: Bilder aus `input/test/` im
Programmordner werden beim Import zurückgewiesen.

Ein Training mit eigener Klassenliste beschränkt das Modell auf diese Klassen; die
ursprünglichen Klassen bleiben nicht automatisch erhalten.

### Einzelansicht und Objektvergleich

Jede Bildansicht hat eine eigene Modell- und Bildauswahl. Das Bildsymbol wählt ein Bild, das
Settings-Symbol das Modell (Dropdown, Ordnersymbol für eigene `.pt`-Dateien, Info). Der Pfeil
erkennt Objekte im Hintergrund und zeigt Rechtecke, Klassen und Konfidenzen im Bild. Der
Schieberegler daneben legt die **Trefferschwelle** fest (Standard 25 %) und filtert sofort ohne
neue Berechnung. Das **Etikett** blendet die eigene Beschriftung gestrichelt ein („Soll“), um sie
mit der Erkennung („Ist“) zu vergleichen. Lag das Bild im Datensatz des Modells, steht daneben
„im Training gesehen“ oder „Validierungsbild“: Trainingsbilder kennt das Modell bereits, sie
sagen wenig über neue Fotos aus. Der Footer meldet die Trefferzahl; Fehler erscheinen in der
betroffenen Ansicht. Bild- oder Modellwechsel verwerfen das alte Ergebnis. Erkennungen sind
Laufzeitdaten und werden nicht gespeichert.

Im Vergleich bestimmt ein Klick die aktive Ansicht. Strg+I öffnet dort ein Bild, Strg+0 passt
es ein, Strg++/Strg+- bzw. das Scrollrad zoomen, Ziehen verschiebt ein vergrößertes Bild.

## Menüs und Modellverwaltung

- **Datei:** Projekte anlegen, öffnen, speichern und schließen; Bild öffnen; letzten
  Trainingsordner öffnen; Terminalprotokoll als TXT speichern.
- **Modelle:** **Modelle verwalten …** zeigt Projektmodelle, lokale Gewichte und fertige
  Trainingsläufe. **Modelldatei hinzufügen …** übernimmt eine `.pt`-Datei ins Projekt;
  **Als Startmodell verwenden** trägt sie im Training ein. **Modelle hinzufügen …** öffnet den
  Assistenten.
- **Ansicht:** Bild einpassen, zoomen, Anordnung zurücksetzen.
- **Hilfe:** Bereichshilfe (F1), Erste Schritte, Tastenkürzel, Lizenzen, Versionsangabe.

**Ordner öffnen** steht bei den Projektmedien, beim beschrifteten Bild, in den Bildansichten
und neben den Datei- und Modellauswahlen zur Verfügung.
