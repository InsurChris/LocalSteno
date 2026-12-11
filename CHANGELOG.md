# Änderungen

## 0.9.0 (noch nicht veröffentlicht)

Vorabfassung 0.9.0.

- Live-Transkription von Mikrofon und System-Ton, getrennt nach „Ich“ und „Gegenüber“
- Verbesserte Erkennungssicherheit: macOS-MLX-Qualitätswerte (`compression_ratio`, `avg_logprob`, `no_speech_prob`) werden vollständig ausgewertet, reine Satzzeichen ohne Wortinhalt verworfen, bei langem, lautem Audio ohne Ergebnis greift ein Rettungs-Zweitlauf ohne VAD samt `(unklar)`-Kennzeichnung, bei Zahlenabweichungen zwischen Hauptlauf und Gegenprobe bleiben beide Lesarten sichtbar (z. B. `2.000 [oder 22.000] Euro (unklar)`), und die Modellsperre wird zwischen Hauptlauf und Gegenprobe für die Live-Vorschau freigegeben
- Windows-Einrichtung (`packaging/windows/installieren.ps1`): findet Python 3.11 bis 3.14 (64 Bit) neben `py.exe` auch über einen `python.exe`-Rückfall im `PATH`
- Diktat per Taste in das aktive Fenster
- Lernfunktion für Diktat-Korrekturen: Windows Strg + gewählte Diktattaste (Standard Strg + Ziffernblock-Komma; ohne Kürzel bei reinen Steuertasten), Linux über das Tastenkürzel-Portal oder Strg + Diktattaste auf dem direkten `evdev`-Weg, Mac Control + Diktattaste oder Menüpunkt; dynamische Anzeige im Menü und klarer Hinweis im Lernfenster, wenn beim Übernehmen noch kein Eintrag angehakt ist
- Dateien verschriften, Sprecher trennen, lokal zusammenfassen
- Einrichtung für Windows, macOS und Linux
- Die Prüfung der Zusammenfassung kennt keine fest eingebauten Einzelfälle; ob eine Zahl im Protokoll steht, prüft die allgemeine Zahlenprüfung
- Anleitungen als gestaltete PDFs (Deutsch und Englisch) und Bildschirmfotos im Dunkelmodus
- Englische Oberfläche ohne deutsche Reste auch im KI-Quellen-Tooltip und bei den Startvoraussetzungen; Dokumentenordner aus XDG unter Windows mit einheitlichen Pfadtrennern; Rückfragen der Konsole werten ein leeres Terminal als Nein statt abzubrechen
- Zwischenablage nach dem Diktat auf allen Systemen wiederhergestellt (Windows und macOS komplett, Linux Textinhalt)
- Einwilligungs-Haken lässt sich über „Einstellungen speichern“ merken, sonst bei jedem Start aus
- Erkennungssprache startet passend zur Oberflächensprache (DE oder EN) und lässt sich in Live-Transkription und Diktat dauerhaft wählen und speichern
- Linux: Dock-Symbol unter Wayland, keine falsche Download-Frage bei vorhandenem Modell, Tastenkürzel-Portal mit Absturzschutz, Diktattaste unter GNOME über Einstellungen → Apps, automatisches Umschalten je nach Taste (Ziffernblock über Portal, Steuertasten direkt über `evdev`) und Lernkürzel Strg + Diktattaste auch auf dem direkten Weg
- Oberfläche, Meldungen, Einrichtungsskripte und Anleitungen auf Deutsch und Englisch, Vorgabe nach Systemsprache, umschaltbar in beiden Programmen

Bekannt: Windows, macOS und Linux (Ubuntu 26.04.1 LTS) sind auf echten Rechnern geprüft (unter Linux einschließlich Lernfunktion; offen ist dort noch das Umschalten der Oberflächensprache von Hand). Der nachträgliche Sprecher-Nachlauf ist am Mac in diesem Stand noch gesperrt bzw. in Vorbereitung. Die Prüfung der Zusammenfassung auf erfundene Pflichten versteht nur deutsche Formulierungen; Genehmigungen, Vereinbarungen, Zahlen, Jahre und Daten werden in beiden Sprachen geprüft.
