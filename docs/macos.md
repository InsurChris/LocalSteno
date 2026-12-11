# LocalSteno am Mac

*[English version](macos.en.md)*

Für LocalSteno brauchst du einen Mac mit Apple-Chip und macOS 14.2 oder neuer; ältere Versionen können den System-Ton nicht aufnehmen. Die Erkennung rechnet auf dem Apple-Chip (Metal) und ist dadurch auch ohne eigene Grafikkarte schnell.

## Einrichten

1. Installiere Python 3.11 bis 3.13 (empfohlen 3.12 oder 3.13), zum Beispiel von [python.org](https://www.python.org/downloads/macos/).
2. Öffne das Terminal, wechsle in den Programmordner und starte `./packaging/macos/installieren.sh`.

Das Skript baut auf deinem Mac die beiden Apps „Transkription“ und „Diktat“ und legt sie nach `~/Applications`. Das dauert einige Minuten. Hast du die Xcode-Werkzeuge mit dem SDK für macOS 26 installiert, kann zusätzlich Apple Intelligence Zusammenfassungen schreiben. Internet brauchst du nur für diese Einrichtung und den einmaligen Download des Erkennungsmodells; danach laufen beide Apps komplett offline.

## Freigaben

Beim ersten Start fragt macOS nach einigen Berechtigungen. Später findest du sie unter „Systemeinstellungen → Datenschutz & Sicherheit“:

| Programm | Freigabe | Wofür |
|---|---|---|
| beide | Mikrofon | deine Stimme |
| Transkription | Bildschirm- & Systemaudioaufnahme | der Ton des Gegenübers; der Bildschirm selbst wird nicht aufgenommen |
| Diktat | Eingabeüberwachung | die Diktattaste erkennen |
| Diktat | Bedienungshilfen (ab macOS 27 „Gerätesteuerung und Datenzugriff“) | den Text einfügen |

Die Apps sind nur für deinen Mac signiert („ad hoc“). Nach einem Neubau fragt macOS die Freigaben deshalb erneut ab. Mit einem eigenen Zertifikat für die Codesignierung passiert das nicht: `LOCALSTENO_SIGNATUR="Name des Zertifikats" ./packaging/macos/installieren.sh`.

## Live-Transkription

Ohne Kopfhörer hört das Mikrofon den Lautsprecher mit. LocalSteno rechnet dieses Mithören heraus, mit Kopfhörern wird das Ergebnis aber trotzdem besser. Die Live-Sprechertrennung über `sherpa-onnx` funktioniert sofort auf jedem Apple-Silicon-Mac. Neben Ollama und LM Studio kann am Mac auch die eingebaute Apple Intelligence zusammenfassen.

**Optionaler Sprecher-Nachlauf nach dem Termin (`diar_stdin`, VBx-Offline).** Wenn du nach einem Gespräch mit mehreren Stimmen im System-Ton noch sauberer trennen willst, kannst du den optionalen Swift-Helfer `diar_stdin` (FluidAudio Apache-2.0, VBx-Offline-Gewichte CC-BY-4.0, ~21 MB) einrichten:

1. Voraussetzung für den Bau ist **Swift 6.2 (Xcode 26)**. Fehlt Xcode 26, baut `./packaging/macos/installieren.sh` die Apps sauber ohne den Nachlauf; die Live-Sprechertrennung (`sherpa-onnx`) bleibt voll funktionsfähig.
2. Einmalig einrichten (lädt ausschließlich die 24 VBx-Offline-Dateien der Revision `df2625ac`, prüft alle SHA-256-Summen und baut den Helfer):
   `./packaging/macos/diar_einrichten.sh --download`
   und anschließend `./packaging/macos/installieren.sh` ausführen — oder alles in einem Schritt mit `./packaging/macos/installieren.sh --mit-diar`.
3. **Kein Ton auf der Platte, kein Netz im Betrieb:** `diar_stdin` läuft im erzwungenen Offline-Modus (`ModelHub.offlineMode = true`) ohne Download-Pfade. Der Ton geht ausschließlich als 16-kHz-PCM über `stdin` (Arbeitsspeicher) hinein und wird danach verworfen. Apple CoreML legt beim ersten Lauf lediglich ein kompiliertes Modell-Kompilat unter `~/Library/Caches/diar_stdin/` (~45 MB) an — dieser Cache enthält **keinen Ton** und baut sich nach dem Löschen wieder neu auf. Klappt der Nachlauf einmal nicht, bleibt die Live-Zuordnung erhalten.

## Diktat

Das Diktat sitzt als Punkt in der Menüleiste. Halte die Diktattaste, sprich, lass los. Voreingestellt ist fn + Löschen oder der Punkt auf dem Ziffernblock; im Menü unter „Einstellungen → Diktattaste“ kannst du zum Beispiel die rechte Wahl- oder Befehlstaste oder eine eigene Taste festlegen. Das Diktat fügt über die Zwischenablage ein und stellt danach wieder her, was vorher darin war. Mit „Lange Diktate schon beim Sprechen erkennen“ ist auch ein langer Text kurz nach dem Loslassen fertig.

**Lernfunktion.** Hat Whisper ein Wort falsch verstanden, korrigier es im Text, markier die korrigierte Stelle und drück **Control + Diktattaste**. Das klappt mit jeder Diktattaste, die du gewählt hast; ist deine Diktattaste selbst eine Control-Taste, nimm den Menüpunkt. Alternativ wählst du im Menü „Korrektur aus Markierung lernen“, während das Programm mit der Markierung vorn bleibt. Im Fenster „Korrekturen lernen“ hakst du an, was künftig automatisch ersetzt werden soll; die Paare landen in `namenskorrekturen.txt` bzw. `personennamen.txt`. Das Diktat kopiert dafür die Markierung kurz mit Befehlstaste + C und braucht dazu die Freigabe „Bedienungshilfen“ (ab macOS 27 „Gerätesteuerung und Datenzugriff“), die es zum Einfügen ohnehin hat. Abschalten kannst du das Lernen unter „Einstellungen → Lernen per Control + Diktattaste“.

## Wortlisten und Vorlagen

Der Knopf „Vorlagen …“ in der Live-Transkription öffnet `~/Library/Application Support/LocalSteno/prompts/`. Dort liegen die Wortlisten `namenskorrekturen.txt`, `personennamen.txt`, `fachbegriffe.txt` und `halluzinationen.txt` sowie die Zusammenfassungsvorlagen als Markdown-Dateien. Was in welche Datei gehört, erklärt das [README](../README.md#wortlisten-und-eigene-vorlagen).

## Wenn etwas nicht klappt

- **Kein System-Ton:** Prüf die Freigabe „Bildschirm- & Systemaudioaufnahme“ für „Transkription“ und starte die App neu.
- **Das Diktat fügt nicht ein:** Prüf die Freigabe „Bedienungshilfen“ bzw. „Gerätesteuerung und Datenzugriff“ für „Diktat“. Nach dem Einschalten startet die App von selbst neu.
- **Programmprotokolle** (ohne Gesprächsinhalt): `~/Library/Application Support/LocalSteno/logs`

## Entfernen

Schalte im Diktat den automatischen Start aus und lösch beide Apps aus `~/Applications` sowie den Ordner `~/Library/Application Support/LocalSteno`. Die Erkennungsmodelle liegen in `~/.cache/huggingface`; falls du den optionalen Sprecher-Nachlauf genutzt hast, kannst du auch dessen Cache-Ordner unter `~/Library/Caches/diar_stdin` (~45 MB, CoreML-Kompilat und Systemcache, kein Ton) löschen.
