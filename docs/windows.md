# LocalSteno unter Windows

*[English version](windows.en.md)*

LocalSteno läuft unter Windows 10 und 11 in der 64-Bit-Fassung. Administratorrechte brauchst du nicht, denn alles wird in deinem eigenen Benutzerprofil eingerichtet.

## Einrichten

1. Installiere [Python](https://www.python.org/downloads/windows/) 3.11 bis 3.14 (empfohlen 3.12 oder 3.13) in der 64-Bit-Fassung (mit dem „py launcher“ oder im `PATH`).
2. Leg den Programmordner an seinen endgültigen Platz, am besten nicht in einen synchronisierten Cloud-Ordner.
3. Doppelklick auf `Installieren.cmd`. Falls Windows einen unbekannten Herausgeber meldet: Das liegt nur daran, dass die Datei nicht signiert ist.

Das Skript legt eine eigene Python-Umgebung unter `%LOCALAPPDATA%\LocalSteno\venv` an, lädt die nötigen Pakete und prüft am Ende selbst, ob alles bereitsteht. Danach findest du im Startmenü unter „LocalSteno“ die beiden Einträge „Live-Transkription“ und „Diktat“.

Hast du eine NVIDIA-Grafikkarte, fragt das Skript, ob es die Beschleunigung laden soll (über 1 GB, NVIDIA-Lizenz). Das kannst du auch später mit `Installieren.cmd -Cuda ja` nachholen. Internet brauchst du nur für diese Einrichtung und den einmaligen Download des Erkennungsmodells beim ersten Start; danach laufen Live-Transkription und Diktat komplett offline.

## Live-Transkription

Wähl als System-Ton das Gerät, über das dein Anruf tatsächlich läuft, also Kopfhörer oder Lautsprecher. Hast du ein Headset erst nach dem Start eingesteckt, liest „↻ Geräte“ die Liste neu ein. Die Protokolle landen standardmäßig in deinem Dokumentenordner unter `Transkripte`.

## Diktat

Das Diktat erscheint als Punkt im Infobereich neben der Uhr. Halte die Diktattaste, sprich, lass los, und der Text steht im aktiven Fenster. Voreingestellt ist die Komma-Taste auf dem Ziffernblock. Mit einem Rechtsklick auf den Punkt und „Einstellungen → Diktattaste“ wählst du jede andere Taste; sie tippt dann in anderen Programmen nicht mehr ihr eigenes Zeichen.

Das Diktat fügt über die Zwischenablage ein und stellt danach wieder her, was vorher darin war. Mit „Lange Diktate schon beim Sprechen erkennen“ arbeitet es abschnittsweise, sodass auch lange Diktate kurz nach dem Loslassen fertig sind. Über „Mit Windows starten“ startet es mit Windows, auf Wunsch nur mit der Tastenerkennung, damit das Modell erst beim ersten Diktat Speicher belegt.

**Lernfunktion.** Korrigier ein falsch erkanntes Wort im Text, markier die korrigierte Stelle und drück **Strg + gewählte Diktattaste** (Standard: Strg + Ziffernblock-Komma; das Menü zeigt immer das aktive Kürzel an). Bei reinen Steuertasten (rechte Alt-, Strg- oder Windows-Taste) steht unter Windows kein Tastenkürzel fürs Lernen zur Verfügung. Im Fenster „Korrekturen lernen“ hakst du an, was künftig automatisch ersetzt werden soll; die Paare landen in `namenskorrekturen.txt` bzw. `personennamen.txt`.

## Wortlisten und Vorlagen

Der Knopf „Vorlagen …“ in der Live-Transkription öffnet `%LOCALAPPDATA%\LocalSteno\prompts\`. Dort liegen die Wortlisten `namenskorrekturen.txt`, `personennamen.txt`, `fachbegriffe.txt` und `halluzinationen.txt` sowie die Zusammenfassungsvorlagen als Markdown-Dateien. Was in welche Datei gehört, erklärt das [README](../README.md#wortlisten-und-eigene-vorlagen).

## Optional: Sprecher-Nachlauf mit NVIDIA NeMo

Mit einer eigenen NeMo-Umgebung kann LocalSteno die Sprecher nach dem Gespräch mit NVIDIA NeMo (`SortformerEncLabelModel`) noch einmal genauer zuordnen. Der Ton geht dabei nur über den Arbeitsspeicher an den Hilfsprozess und wird nicht als Datei gespeichert; der Nachlauf rechnet speicherschonend auf dem Prozessor. Du brauchst dafür eine eigene Python-Umgebung mit NeMo und ein Sortformer-Modell als `.nemo`-Datei – konkret **`nvidia/Nemotron-3-Diarization`** (`Nemotron-3-Diarization.nemo`, bis zu 8 Sprecher, OpenMDW-1.1) oder **`nvidia/diar_streaming_sortformer_4spk-v2.1`** (`diar_streaming_sortformer_4spk-v2.1.nemo`, bis zu 4 Sprecher). Trag beides in `%LOCALAPPDATA%\LocalSteno\nemotron-pfade.json` ein:

```json
{
  "python": "C:\\NeMo\\venv\\Scripts\\python.exe",
  "modell": "C:\\NeMo\\Nemotron-3-Diarization.nemo"
}
```

Alternativ setzt du die Umgebungsvariablen `TRANSKRIPT_NEMOTRON_PY` und `TRANSKRIPT_NEMOTRON_MODELL`. Danach kannst du in der Live-Transkription „Sprecher nach dem Termin neu zuordnen (NeMo)“ anhaken. Fehlt etwas, bleibt der Haken ausgegraut; klappt der Nachlauf nicht, bleibt die bisherige Zuordnung erhalten.

## Wenn etwas nicht klappt

- **Selbstprüfung:** Führ im Programmordner `%LOCALAPPDATA%\LocalSteno\venv\Scripts\python.exe pruefen.py` aus. Die Ausgabe nennt alles, was fehlt.
- **Kein System-Ton:** Wähl das Gerät, über das der Anruf wirklich läuft, und klick auf „↻ Geräte“.
- **Das Diktat fügt in einem Programm nicht ein:** Läuft das Zielprogramm als Administrator, lässt Windows dort keine Eingaben normaler Programme zu.
- **Programmprotokolle** (ohne Gesprächsinhalt): `%LOCALAPPDATA%\LocalSteno\logs`

## Entfernen

Beende das Diktat über sein Menü und schalte dort den automatischen Start aus. Lösch dann den Programmordner, den Startmenü-Ordner „LocalSteno“ und `%LOCALAPPDATA%\LocalSteno`. Die Erkennungsmodelle liegen in `%USERPROFILE%\.cache\huggingface`.
