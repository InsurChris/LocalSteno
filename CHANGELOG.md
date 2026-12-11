# Änderungen

## 1.0.0 (noch nicht veröffentlicht)

Erste öffentliche Fassung.

- Live-Transkription von Mikrofon und System-Ton, getrennt nach „Ich“ und „Gegenüber“
- Diktat per Taste in das aktive Fenster
- Lernfunktion für Diktat-Korrekturen: Windows Strg + Ziffernblock-Komma, Linux über das Tastenkürzel-Portal oder Strg + Diktattaste auf dem direkten `evdev`-Weg, Mac Control + Diktattaste oder Menüpunkt; klarer Hinweis im Lernfenster, wenn beim Übernehmen noch kein Eintrag angehakt ist
- Dateien verschriften, Sprecher trennen, lokal zusammenfassen
- Einrichtung für Windows, macOS und Linux
- Die Prüfung der Zusammenfassung kennt keine fest eingebauten Einzelfälle; ob eine Zahl im Protokoll steht, prüft die allgemeine Zahlenprüfung
- Anleitungen als gestaltete PDFs (Deutsch und Englisch) und Bildschirmfotos im Dunkelmodus
- Englische Oberfläche ohne deutsche Reste auch im KI-Quellen-Tooltip und bei den Startvoraussetzungen; Dokumentenordner aus XDG unter Windows mit einheitlichen Pfadtrennern; Rückfragen der Konsole werten ein leeres Terminal als Nein statt abzubrechen
- Zwischenablage nach dem Diktat auf allen Systemen wiederhergestellt (Linux, Windows, macOS)
- Einwilligungs-Haken lässt sich über „Einstellungen speichern“ merken, sonst bei jedem Start aus
- Linux: Dock-Symbol unter Wayland, keine falsche Download-Frage bei vorhandenem Modell, Tastenkürzel-Portal mit Absturzschutz, Diktattaste unter GNOME über Einstellungen → Apps, automatischer Wegwechsel je nach Taste (Ziffernblock über Portal, Steuertasten direkt über `evdev`) und Lernkürzel Strg + Diktattaste auch auf dem direkten Weg
- Oberfläche, Meldungen, Einrichtungsskripte und Anleitungen auf Deutsch und Englisch, Vorgabe nach Systemsprache, umschaltbar in beiden Programmen

Bekannt: Windows, macOS und Linux (Ubuntu 26.04.1 LTS) sind auf echten Rechnern geprüft (unter Linux einschließlich Lernfunktion; offen ist dort noch das Umschalten der Oberflächensprache von Hand). Der nachträgliche Sprecher-Nachlauf ist am Mac in diesem Stand noch gesperrt bzw. in Vorbereitung. Die Prüfung der Zusammenfassung auf erfundene Pflichten versteht nur deutsche Formulierungen; Genehmigungen, Vereinbarungen, Zahlen, Jahre und Daten werden in beiden Sprachen geprüft.
