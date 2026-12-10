# Testcheckliste Linux

*[English version](linux-testcheckliste.en.md)*

Diese Liste führt einmal durch alles, was LocalSteno unter Linux können soll: Einrichtung, Live-Transkription, Diktat samt Lernfunktion, Einfügen unter X11 und Wayland, Alltag und Sprache der Oberfläche. Trag je Punkt **ok**, **Fehler** (mit der Meldung) oder **nicht geprüft** ein. Teste bitte nur mit eigenen oder erfundenen Sätzen und kopiere keine Gesprächsinhalte in Issues.

## 0. Umgebung notieren

```sh
lsb_release -ds; uname -m; echo "$XDG_SESSION_TYPE $XDG_CURRENT_DESKTOP"; gnome-shell --version
python3 --version; pactl info | grep -i server; nvidia-smi -L; id -nG
```

Ideal sind zwei Durchgänge: einmal in einer Wayland-Sitzung, einmal in „Ubuntu on Xorg“, falls die Anmeldung sie anbietet.

## 1. Einrichten

| Nr | Schritt | Soll | Ergebnis |
|---|---|---|---|
| 1.1 | `./packaging/linux/installieren.sh` als normaler Benutzer | fragt vor sudo, endet mit „Fertig“ | |
| 1.2 | Dauer und Downloadmenge notieren | | |
| 1.3 | `./packaging/linux/start.sh --pruefen` | „Ergebnis: bereit“, kein FEHLT | |
| 1.4 | Beide Einträge im Anwendungsmenü | starten ohne Terminal | |
| 1.5 | `sudo ./packaging/linux/installieren.sh` | bricht mit Hinweis ab | |
| 1.6 | Skript ein zweites Mal starten | läuft durch, nichts doppelt | |

## 2. Live-Transkription

| Nr | Schritt | Soll | Ergebnis |
|---|---|---|---|
| 2.1 | Fenster öffnen, in Mikrofon sprechen, Video abspielen | beide Pegelbalken bewegen sich | |
| 2.2 | Ohne Einwilligungshaken | Start nicht möglich | |
| 2.3 | Erster Start der Aufnahme | Rückfrage mit Modellgröße, „Nein“ lädt nichts | |
| 2.4 | Zwei Minuten: selbst sprechen und eine Sprachaufnahme abspielen | „Ich“ und „Gegenüber“ richtig getrennt | |
| 2.5 | Kopfhörer während der Aufnahme wechseln | Hinweis, Aufnahme läuft weiter oder fängt sich | |
| 2.6 | Stoppen, Protokoll öffnen | Datei vollständig, Einwilligungshaken wieder aus | |
| 2.7 | `find ~ -newermt '-15 min' -name '*.wav' 2>/dev/null` | keine Tondatei von LocalSteno | |
| 2.8 | „Mehrere Sprecher trennen“ mit zwei Stimmen | lädt 40 MB, Gegenüber A und B | |
| 2.9 | Audiodatei transkribieren (wav und mp3) | Protokoll entsteht | |
| 2.10 | Zusammenfassung mit laufendem Ollama | erscheint unter dem Protokoll | |
| 2.11 | Export als Word-Datei | lässt sich öffnen | |
| 2.12 | NVIDIA: Rechnen auf Grafikkarte, `nvidia-smi` daneben | Speicher belegt, schneller als Prozessor | |
| 2.13 | Aufnahme 30 Minuten | Text hinkt nicht immer weiter hinterher | |
| 2.14 | Nur mit NVIDIA und NeMo: `nemotron-pfade.json` anlegen, „Sprecher nach dem Termin neu zuordnen“ | Nachlauf ordnet neu zu, keine Tondatei auf der Platte (`find ~ -newermt '-15 min' -name '*.wav'`) | |
| 2.15 | „Eigenen Mikrofon-Ton mitschneiden“ und „Messmodus“ nach Neustart | beide Haken wieder aus | |

## 3. Diktattaste

| Nr | Schritt | Soll | Ergebnis |
|---|---|---|---|
| 3.1 | Diktat starten, Symbol im Infobereich | sichtbar, Menü geht auf | |
| 3.2 | Welcher Weg gilt? Zeilen `HAKEN` und Hinweise in `~/.local/share/LocalSteno/logs/diktat_lauf.log` | Portal, evdev oder diktat-toggle | |
| 3.3 | Portal (GNOME 48 oder neuer, KDE): Dialog bestätigen, Taste halten, sprechen, loslassen | Aufnahme beginnt und endet mit der Taste | |
| 3.4 | Portal ablehnen | verständlicher Hinweis, Programm läuft weiter | |
| 3.5 | Eigenes Kürzel auf `diktat-toggle` (ohne Gruppe `input`) | erster Druck startet, zweiter beendet | |
| 3.6 | Nur wenn gewünscht: mit Gruppe `input`, Taste festlegen über das Menü | gewählte Taste gilt sofort | |
| 3.7 | Läuft ein Prozess als root? `ps -eo user,args \| grep -i diktat` | nein | |
| 3.8 | Lernfunktion: Wort korrigieren, markieren, Lern-Kürzel (Vorschlag Strg + F9) | Fenster „Korrekturen lernen“, abgehaktes Paar steht danach in `namenskorrekturen.txt` | |
| 3.9 | Langes Diktat (zwei Minuten) mit „Lange Diktate schon beim Sprechen erkennen“ | Text steht wenige Sekunden nach dem Loslassen | |

## 4. Einfügen

| Nr | Ziel | X11 | Wayland ohne Zusatzrecht | Wayland mit `rechte-einfuegen.sh` |
|---|---|---|---|---|
| 4.1 | Texteditor | | Text in der Zwischenablage | |
| 4.2 | Firefox, Textfeld | | | |
| 4.3 | LibreOffice Writer | | | |
| 4.4 | Terminal | | | nur mit `LOCALSTENO_EINFUEGEN=terminal` |
| 4.5 | Umlaute, ß, €, Anführungszeichen | | | |
| 4.6 | Vorheriger Inhalt der Zwischenablage kommt zurück | | | |
| 4.7 | `rechte-einfuegen.sh --entfernen`, Neustart | | `/dev/uinput` nicht mehr beschreibbar | |

## 5. Alltag

| Nr | Schritt | Soll | Ergebnis |
|---|---|---|---|
| 5.1 | Automatisch starten einschalten, ab- und anmelden | Diktat läuft | |
| 5.2 | Diktat ein zweites Mal starten | keine zweite Instanz | |
| 5.3 | Bereitschaft und Aufwachen | Taste und Mikrofon gehen weiter | |
| 5.4 | Netzwerk aus, beide Programme und eine Zusammenfassung mit Ollama nutzen | alles geht offline, Modelle sind geladen | |
| 5.5 | `python tests_laufen.py` und `python tests_laufen.py --sprache en` mit der eingerichteten Umgebung | alle grün | |
| 5.6 | Entfernen nach Anleitung | nichts bleibt im Menü oder Autostart | |

## 6. Sprache der Oberfläche

| Nr | Schritt | Soll | Ergebnis |
|---|---|---|---|
| 6.1 | Erster Start mit englischer Systemsprache (`LANG=en_US.UTF-8`) | Oberfläche englisch | |
| 6.2 | Live-Transkription: „Oberfläche“ auf Deutsch stellen, beide Programme neu starten | beide deutsch | |
| 6.3 | Diktat: Einstellungen → Sprache der Oberfläche → English, beide neu starten | beide englisch | |
| 6.4 | Englisch: Zusammenfassung erstellen | Überschriften und Text englisch | |
| 6.5 | Englisch: Meldungen ohne Mikrofon oder ohne Portal | englisch, nichts Deutsches außer Eigennamen | |

