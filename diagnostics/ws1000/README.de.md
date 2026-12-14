# Elsner WS1000 Connect – Diagnosemitschnitt

Mit diesem Skript kannst du Daniel zeigen, welche Konfigurations- und Statusdaten deine WS1000 Connect für Heizung, Klimagerät oder ein RF-MSG-Funkfenster liefert. Das Skript sendet ausschließlich Leseabfragen. Du bedienst die Geräte wie gewohnt in der Elsner-App oder direkt an der WS1000.

## Vorbereitung

1. Entpacke die Dateien in einen Ordner, in dem du Dateien speichern kannst.
2. Der Computer muss die WS1000 Connect im Heimnetz erreichen können. Halte die lokale IP-Adresse der WS1000 bereit.
3. Du brauchst Python 3. Weitere Python-Pakete sind nicht erforderlich. Falls Python fehlt, findest du es auf [python.org](https://www.python.org/downloads/).
4. Öffne auf dem Mac das Terminal oder unter Windows PowerShell. Wechsle per `cd` in den entpackten Ordner. Tipp für beide Systeme: Tippe `cd ` mit abschließendem Leerzeichen und ziehe den Ordner ins Terminalfenster. Drücke danach Enter.

## Thomas – Heizung und Klimagerät

**Mac**

```sh
python3 ws1000_mitschnitt.py --profil heizung-klima
```

**Windows**

```powershell
py -3 ws1000_mitschnitt.py --profil heizung-klima
```

1. Gib die IP-Adresse der WS1000 ein. Das Skript zeigt die erkannten Namen mit ihren Objekt-IDs an.
2. Gib die ID für Heizung und Klimagerät ein. Bei einer fehlenden oder unklaren Zuordnung kannst du mit Enter weitergehen.
3. Das Skript fragt für jeden Ausgang nach **Aus** und **Ein**. Stelle den jeweiligen Ausgang über die Elsner-App oder das Display um. Drücke erst Enter, wenn der angezeigte Zustand erreicht ist. Kannst du einen Zustand nicht zuverlässig herstellen oder ablesen, überspringe ihn mit `s` und Enter.
4. Stelle anschließend die vorherigen Einstellungen in der Elsner-App oder am Display wieder her.

## Markus – RF-MSG-Funkfenster

**Mac**

```sh
python3 ws1000_mitschnitt.py --profil rf-msg
```

**Windows**

```powershell
py -3 ws1000_mitschnitt.py --profil rf-msg
```

1. Gib die IP-Adresse und anschließend die Objekt-ID des Funkfensters ein. Wenn du das Fenster in der Liste nicht sicher zuordnen kannst, drücke Enter. Das Skript speichert dann die Daten der Erkennung.
2. Stelle das Fenster über die Elsner-App oder das Display nacheinander auf **geschlossen**, **geöffnet** und, wenn möglich, eine **Zwischenposition**. Warte jeweils, bis es steht, und drücke dann Enter. Die Zwischenposition kannst du mit `s` und Enter überspringen.
3. Stelle anschließend die vorherige Einstellung wieder her.

## Ergebnis senden

Das Skript zeigt den vollständigen Pfad der Datei `ws1000-…json` an. Schick Daniel diese Datei auch dann, wenn ein Gerät fehlt oder eine Abfrage mit `timeout` endet. Wenn eine Zuordnung fehlt, schreib ihm dazu, unter welchem Namen das Gerät in der Elsner-App erscheint. Falls verfügbar, schick ihm auch die Softwareversion deiner WS1000.

Die Datei enthält die Objekt-IDs, die Kennwerte der erkannten Konfiguration und die Rohantworten für die gewählten Geräte. Die eingegebene IP-Adresse und die Liste der Gerätenamen werden nicht in die Datei geschrieben. Teile die JSON-Datei direkt mit Daniel.

Wenn Windows `py` nicht findet, probiere denselben Befehl mit `python` anstelle von `py -3`. Wenn das Skript die WS1000 nicht erreicht, prüfe die lokale IP-Adresse und ob Computer und WS1000 im selben erreichbaren Heimnetz sind.
