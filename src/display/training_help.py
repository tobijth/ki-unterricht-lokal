"""Hilfetexte für die Kategorien des Trainingseditors."""

TRAINING_HELP = {
    "Projektdaten": """<h3>Mit den Bildern des Projekts trainieren</h3>
<p><b>Projektmedien verwenden</b> ist bei geöffnetem Projekt standardmäßig aktiv.
Die Anwendung übernimmt beschriftete Bilder aus dem Projektordner und allen
verknüpften Ordnern, ihre Rechtecke und die im Bilderbereich angelegten Klassen.</p>
<p>Die Galerieauswahl beeinflusst das Training nicht. Offene Bilder und Bilder,
deren letzte Ebene gelöscht wurde, werden ausgelassen. Ausgeblendete Ebenen
bleiben gültige Beschriftungen und werden mittrainiert. Fehlende beschriftete
Bilder müssen wieder verknüpft oder ihre verwaisten Bezüge entfernt werden.</p>
<p>Mindestens drei beschriftete Bilder sind nötig. Beim Start entsteht ein
getrennter Datensatz unter <b>datasets/</b> im Projekt. Die Originalbilder bleiben
unverändert. Rechtecke werden automatisch ins YOLO-Format umgerechnet. Die
angezeigte Bilddrehung bleibt dabei erhalten.</p>
<h3>Training, Validierung und Test</h3>
<p>Im Bilderbereich legt ein Rechtsklick → <b>Verwenden für</b> fest, wofür Bilder
dienen: <b>Automatisch</b> (zufällige Aufteilung), fest <b>Training</b>, fest
<b>Validierung</b> – z. B. eine ganze Fotoserie, damit fast gleiche Bilder nicht
in beiden Teilen landen – oder <b>Test</b>: Testbilder werden nie trainiert und
lassen sich nach dem Training mit <b>Testbilder prüfen</b> ehrlich auswerten.</p>
<p>Die Zeile darunter zeigt die Aufteilung und prüft sie laufend. <b>Rote</b> Hinweise
sperren den Start (z. B. kein Validierungsbild oder eine Klasse fehlt im Training),
<b>gelbe</b> sind Empfehlungen (z. B. über 40 Prozent feste Validierungsbilder).
<b>Feste Rollen zurücksetzen</b> stellt Training und Validierung wieder auf
Automatisch; <b>Validierungsbilder zeigen</b> öffnet die gefilterte Galerie.</p>
<p><b>Projektordner öffnen</b> öffnet den Speicherort im Dateimanager.
Die Ordner-Buttons im Bilderbereich führen zu den Projektmedien oder zum Originalbild,
auch bei verknüpften externen Ordnern.</p>
<h3>Externe YOLO-Daten verwenden</h3>
<p>Entferne das Häkchen, um wie bisher Bildordner, YOLO-ZIP/TXT und Klassenliste
selbst auszuwählen. Diese Auswahl bleibt beim Wechsel der Datenquelle erhalten.</p>
""",
    "Modell": """<h3>Modell für diese Ansicht</h3>
<p>Wähle im Dropdown ein vorhandenes Modell. Mit dem Ordnersymbol kannst du
eine eigene lokale <b>.pt-Datei</b> auswählen. Der vollständige Pfad steht im Tooltip.</p>
<p>Die Einzelansicht und beide Seiten des Vergleichs haben jeweils eine eigene
Modellauswahl. So kannst du für die beiden Vergleichsseiten unterschiedliche Modelle
festlegen. Die Auswahl wird beim Schließen dieses Fensters beibehalten und mit dem
Projekt gespeichert. Die Auswahl des Startmodells für das Training bleibt unabhängig.</p>
<h3>Weitere Modelle hinzufügen</h3>
<p><b>Modelle hinzufügen …</b> öffnet den Einrichtungsassistenten. Dort kannst du
offizielle Modelle herunterladen oder eigene Dateien übernehmen. Das dort gewählte
Standardmodell wird anschließend für diese Ansicht ausgewählt.</p>
<h3>Erkennung starten</h3>
<p>Öffne ein Bild über das kleine Bildsymbol und klicke anschließend den
<b>Ausführungspfeil</b>. Das Modell erkennt im Hintergrund; Rechtecke, Klassennamen
und Konfidenzwerte erscheinen direkt im Bild. Die Trefferschwelle beträgt 25 Prozent.
Jeder Pfeil verarbeitet nur das Bild seiner eigenen Ansicht.</p>
<p>Fehlende Dateien sind im Dropdown gekennzeichnet. Die Datei muss vorhanden und
darf nicht leer sein. Beim Wechsel von Bild oder Modell wird das alte Ergebnis entfernt.
Die Originaldateien bleiben unverändert; Ergebnisse bleiben zunächst in der laufenden Ansicht.</p>
""",
    "Startmodell": """<h3>Welches Modell wird angepasst?</h3>
<p>Fine-Tuning setzt auf einem vorhandenen YOLO-Modell zur Objekterkennung auf.
Wähle unter <b>Ausgangsmodell</b> eine vortrainierte Basis. Eigene Trainingsergebnisse
werden hier nicht angeboten; sie stehen für Erkennung und Vergleich bereit.
Mit dem Ordnersymbol kannst du eine lokale Basis als <b>.pt-Datei</b> auswählen. Der Pfad steht
im Tooltip. Eine erneute Auswahl ersetzt den Verweis.</p>
<h3>Ein Startmodell herunterladen</h3>
<p>Der Eintrag <b>Modelle hinzufügen …</b> im Dropdown oder im Menü <b>Modelle</b>
öffnet den Einrichtungsassistenten. Dort kannst du YOLO26 Nano, Small oder Medium
auswählen und herunterladen oder eigene Dateien übernehmen. Vorhandene offizielle
Dateien werden anhand ihrer Prüfsumme erkannt und wiederverwendet. Neue Downloads
benötigen Internet. Im Projekt werden die Modelle und das Standardmodell gespeichert.</p>
<p>Die Datei muss vorhanden und darf nicht leer sein. Beim Trainingsstart lädt
die YOLO-Laufzeit das Modell und meldet inkompatible Dateien im Terminal.
Das Training lädt kein fehlendes Startmodell automatisch herunter.</p>
<p>Der zusätzliche Button <b>Ordner öffnen</b> neben der Dateiauswahl öffnet den
Speicherort des ausgewählten Ausgangsmodells.</p>
<h3>Was passiert mit dem Original?</h3>
<p>Die ausgewählte Modelldatei bleibt unverändert. Jeder Trainingslauf erzeugt
ein eigenes Modell in einem neuen Laufordner.</p>
<h3>Das neue Modell benennen</h3>
<p>Unter <b>Neues Modell → Name</b> kannst du bis zu 80 Zeichen eingeben, etwa
„Vasen – Versuch 1“. Der Name erscheint nach erfolgreichem Training in der
Modellverwaltung und in der Modellauswahl. Leer lassen für einen automatischen Namen.
Der Laufordner erhält zusätzlich Datum und eine eindeutige Kennung; auch bei
gleichem Modellnamen wird jeder Lauf separat gespeichert.</p>
<h3>Wo erscheint das Ergebnis?</h3>
<p>Bei einem geöffneten Projekt liegen die Läufe unter <b>training/</b> im Projekt.
Ohne Projekt verwendet die Anwendung <b>output/training/</b>. Der vollständige
Ergebnispfad erscheint im Terminal. Das abgeschlossene Modell heißt
<b>weights/best.pt</b>. In einem geöffneten Projekt wird es außerdem der
Modellverwaltung zugeordnet und ausgewählt.</p>
<p>Ein Training auf eigenen Objektarten passt das Modell an diese Klassen an.
Die ursprünglichen Klassen bleiben dabei nicht automatisch vollständig erhalten.</p>
""",
    "Neues Modell": """<h3>Name des Trainingsergebnisses</h3>
<p>Hier benennst du das Modell, das durch diesen Trainingslauf entsteht,
etwa „Vasen – Versuch 1“. Der Name erscheint anschließend in der Modellverwaltung
und in der Auswahl für Erkennung und Vergleich. Die Ausgangsbasis wird nicht umbenannt.</p>
<p>Bis zu 80 Zeichen sind möglich. Ohne Eingabe wird ein Name automatisch vergeben.
Jeder Lauf erhält einen eigenen Ordner, auch bei gleichem Namen.</p>
""",
    "Trainingsbilder": """<h3>Bildordner auswählen</h3>
<p>Das Ordnersymbol öffnet die Ordnerauswahl. Die Anwendung sucht auch in
Unterordnern nach <b>JPG, JPEG, PNG, WebP und BMP</b>. Verwende die Originalbilder,
auf die sich die YOLO-Beschriftungen beziehen.</p>
<h3>Zuordnung und technische Prüfung</h3>
<p>Bild und Beschriftung werden über denselben Dateinamen ohne Erweiterung
zugeordnet: <b>foto_01.jpg</b> gehört zu <b>foto_01.txt</b>. Gleiche Grundnamen
in unterschiedlichen Unterordnern sind deshalb mehrdeutig und werden abgewiesen.</p>
<p>Beim Start prüft die Anwendung unter anderem lesbare Bilder, doppelte Namen,
identische Bilddateien und fehlende Beschriftungen. Eine EXIF-Drehung muss vor
dem Beschriften dauerhaft in die Bildpixel übernommen worden sein.</p>
<h3>Training und Validierung</h3>
<p>Es werden mindestens <b>drei beschriftete Bilder</b> benötigt. Die Anwendung
kopiert die geprüften Bilder und Labels in einen neuen Datensatz und teilt sie
mit einem festen Zufallsstartwert auf Training und Validierung auf. Der Anteil
ist unter Trainingsparameter einstellbar. Die Quelldateien werden nicht verändert.</p>
<p>Im Datensatz muss mindestens ein markiertes Objekt vorkommen. Ausschließlich
leere Hintergrundbeschriftungen reichen für diesen Trainingsweg nicht aus.</p>
<p>Unabhängige spätere Testbilder gehören nicht in diesen Ordner. Dateien aus
den reservierten Testordnern der Anwendung werden beim Import erkannt.
Nahezu gleiche Aufnahmen einer Serie werden durch die zufällige Aufteilung
nicht automatisch als zusammengehörig erkannt.</p>
""",
    "Beschriftungen": """<h3>YOLO-Export auswählen</h3>
<p>Mit dem Ordnersymbol kannst du eine <b>ZIP-Datei</b> oder mehrere
<b>TXT-Dateien</b> auswählen. Das passt beispielsweise zum YOLO-Export aus
MakeSense. Ein ZIP enthält normalerweise die Beschriftungen; die zugehörigen
Bilddateien wählst du separat unter Trainingsbilder.</p>
<h3>Inhalt einer Beschriftung</h3>
<p>Jede Objektzeile enthält genau fünf Werte:</p>
<pre>Klassen-ID  Mittelpunkt-X  Mittelpunkt-Y  Breite  Höhe</pre>
<p>Die Koordinaten sind relativ zur Bildgröße angegeben. Die Anwendung prüft
Klassen-IDs, Zahlenwerte, positive Boxgrößen und Bildgrenzen. Dieses Eingabefeld
erwartet Rechtecke zur Objekterkennung, keine Segmentierungspolygone.</p>
<h3>Hintergrundbilder und Zuordnung</h3>
<p>Ein Bild ohne gesuchte Objekte braucht eine ausdrücklich <b>leere TXT-Datei</b>.
Eine fehlende Datei gilt als Fehler. Doppelte Labelnamen und Beschriftungen
ohne zugehöriges Bild werden ebenfalls gemeldet.</p>
<p>ZIP-Dateien werden geprüft und nicht unkontrolliert entpackt. Enthält der
Export eine Klassenliste, muss deren Reihenfolge zur ausgewählten Klassenliste
passen. Die technische Prüfung erkennt nicht, ob ein Rechteck semantisch das
richtige Objekt bezeichnet; diese Beschriftung entsteht in deiner Annotationssoftware.</p>
""",
    "Klassenliste": """<h3>Klassen aus einer Datei lesen</h3>
<p>Wähle über das Ordnersymbol eine <b>UTF-8-TXT-Datei</b>, zum Beispiel
<b>classes.txt</b>. Jede nicht leere Zeile enthält genau einen Klassennamen.
Die Namen müssen eindeutig sein.</p>
<h3>Custom: eigene Namen eingeben</h3>
<p>Mit dem Häkchen <b>Custom</b> wird die Dateiauswahl deaktiviert und das kleine
Textfeld eingeblendet. Gib einen Namen pro Zeile ein. Wenn du vorher eine
gültige Datei geladen hast und das Textfeld noch leer ist, werden deren Namen
als Ausgangspunkt übernommen. Ohne Custom wird wieder die Datei verwendet.</p>
<h3>Die Reihenfolge bestimmt die IDs</h3>
<pre>vase       → ID 0
flasche    → ID 1
schale     → ID 2</pre>
<p>Die Reihenfolge muss zu den Zahlen in den YOLO-TXT-Dateien passen. Ein
Umordnen dieser Liste schreibt die Beschriftungsdateien nicht um. Leere Zeilen
werden ignoriert; doppelte oder vollständig fehlende Klassennamen sind ungültig.</p>
<p>Die Klassenliste benennt die Zielklassen des Trainings. Sie enthält keine
Rechtecke und keine Bildpfade. Bei einem YOLO-Export liegt sie häufig als
separate Datei vor; alternativ kannst du dieselben Namen mit Custom eingeben.</p>
""",
    "Trainingsparameter": """<h3>Standardwerte oder eigene Werte</h3>
<p>Ohne Häkchen verwendet die Anwendung den angezeigten Standardwert. Aktiviere
das Häkchen neben einem Parameter, um dessen Slider zu bedienen. Die Zahl
rechts zeigt den wirksamen Wert und erlaubt auch die direkte Eingabe. Mit den
Pfeiltasten lässt sich ein fokussierter Slider schrittweise ändern. Beim Entfernen
des Häkchens kehrt er zum Standard zurück.</p>
<p><b>Standardwerte wiederherstellen</b> setzt alle Trainingsparameter einschließlich
Optimierer und Häkchen zurück. Modellname und Dateiauswahl bleiben erhalten.</p>
<h3>Epochen</h3>
<p>Eine Epoche ist ein Durchlauf durch die Trainingsbilder. Einstellbar sind
<b>1 bis 500</b>. Mehr Durchläufe benötigen mehr Zeit und können das Modell
stärker an die Trainingsbilder anpassen. Mehr Epochen garantieren keine bessere
Erkennung auf neuen Bildern.</p>
<h3>Bildgröße</h3>
<p>Die Rechenauflösung ist zwischen <b>64 und 2048 Pixeln in 32er-Schritten</b>
einstellbar. Die Laufzeit skaliert die Bilder für das Training; die Originaldateien
werden nicht umgeschrieben. Eine größere Auflösung benötigt mehr Rechenzeit und Speicher.</p>
<h3>Batchgröße</h3>
<p>Die Batchgröße bestimmt, wie viele Bilder pro Rechenschritt verarbeitet werden.
Einstellbar sind <b>1 bis 128</b>. Falls der Speicher nicht ausreicht, verringere
die Batchgröße oder die Bildgröße.</p>
<h3>Validierungsanteil</h3>
<p><b>1 bis 50 Prozent</b> der Bilder werden für die Bewertung während des
Trainings zurückgehalten; Standard sind <b>20 Prozent</b>. Die Aufteilung wird
auf ganze Bilder gerundet. Bei sehr kleinen Datensätzen bleiben mindestens
zwei Bilder für das Training und eines für die Validierung erhalten. Fest
zugeordnete Bilder zählen mit; der Anteil wird nur mit automatischen Bildern
aufgefüllt.</p>
<h3>Optimierer und Lernrate</h3>
<p><b>Automatisch</b> lässt die Laufzeit Optimierer und Lernrate bestimmen.
Für eine eigene Lernrate wähle <b>AdamW</b> oder <b>SGD</b>. Die Lernrate bestimmt,
wie groß die Anpassungen pro Schritt sind. Einstellbar sind <b>0,0001 bis 0,1</b>;
Standard sind 0,001 bei AdamW und 0,01 bei SGD. Sehr hohe Werte können das Training
instabil machen. Bei Automatisch wird keine eigene Lernrate übergeben.</p>
<h3>Stopp nach</h3>
<p>Beendet das Training, wenn sich die Bewertung auf den Validierungsbildern so
viele Epochen lang nicht verbessert hat. Standard sind <b>10 Epochen</b>;
<b>0</b> deaktiviert den vorzeitigen Stopp. Gespeichert wird das beste Modell des Laufs.</p>
<h3>Zufallsstartwert</h3>
<p>Der Wert von <b>0 bis 9999</b> steuert sowohl die Aufteilung der Bilder als auch
den Zufallsstart des Trainings. Gleiche Daten und Werte erleichtern vergleichbare
Versuche, garantieren aber nicht auf jedem Rechner identische Ergebnisse.</p>
<h3>Drehung und Spiegelung</h3>
<p><b>Drehung ±</b> dreht die Trainingsbilder zufällig bis zum gewählten Winkel
in beide Richtungen. Standard ist 0°. <b>Spiegelung</b> steuert die Wahrscheinlichkeit
einer horizontalen Spiegelung, standardmäßig 50 Prozent; 0 schaltet sie aus.
Diese Änderungen betreffen nur die Trainingsverarbeitung. Verwende nur Varianten,
die auch bei deinen späteren Bildern sinnvoll sind, etwa keine Spiegelung für Schrift.</p>
<h3>Ausführen und abbrechen</h3>
<p><b>Training starten</b> unten im linken Bereich startet Prüfung, Datenimport und
Training. Der Button bleibt beim Scrollen sichtbar. Alternativ kannst du
<b>Play</b> rechts über dem Terminal verwenden.
Der Fortschrittsbalken zeigt während der Vorbereitung eine laufende Aktivität,
danach die abgeschlossenen Epochen und ihren prozentualen Anteil.</p>
<p><b>Abbrechen</b> neben dem Start-Button oder das rote Quadrat im Terminal
stoppt auch die Vorbereitung. Während des Abbruchs werden beide Stop-Buttons gesperrt.</p>
<p><b>Trainingsordner öffnen</b> führt direkt zu den Dateien des aktuellen oder letzten
Laufs, sobald dessen Ordner existiert.</p>
<p>
Die Eingaben sind währenddessen gesperrt. Fortschritt, Dateipfade und Fehler
erscheinen im Terminal. Das <b>rote Quadrat</b> bricht auch die Vorbereitung ab.
Ein unvollständiger Lauf wird nicht als fertiges Modell ausgewählt.</p>
""",
}
