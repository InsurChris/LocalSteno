# LocalSteno unter Linux

*[English version](linux.en.md)*

> **Auf Ubuntu 26.04.1 LTS am echten Rechner geprüft.** Live-Transkription mit mehreren Sprechern und NeMo-Nachlauf, Zusammenfassung, Word-Export, Offline-Betrieb, Diktat und Lernfunktion sind durchgetestet. Deine Rückmeldung mit der [Testcheckliste](linux-testcheckliste.md) hilft uns weiterhin sehr.

Ziel sind Ubuntu 24.04 LTS und 26.04 LTS mit GNOME auf x86_64 (glibc 2.34 oder neuer, Python 3.11 bis 3.14, empfohlen 3.12 oder 3.13). Andere Distributionen funktionieren ebenfalls, wenn du die Entsprechungen der unten genannten Pakete installierst.

## Einrichten

```sh
cd LocalSteno
./packaging/linux/installieren.sh
```

Das Skript läuft als normaler Benutzer und fragt nach, bevor es fehlende Systempakete mit `sudo apt` installiert. Es legt eine eigene Python-Umgebung unter `~/.local/share/LocalSteno/venv` an und trägt „Live-Transkription“ und „Diktat“ ins Anwendungsmenü ein. Internet brauchst du nur für diese Einrichtung und den einmaligen Download des Erkennungsmodells; danach laufen beide Programme komplett offline.

| Option | Wirkung |
|---|---|
| `--ohne-sudo` | keine Systempakete installieren, nur darauf hinweisen |
| `--cuda` / `--ohne-cuda` | NVIDIA-Pakete ohne Rückfrage laden bzw. weglassen |
| `--ja` | alle Rückfragen bejahen, auch die nach NVIDIA |

Benötigte Systempakete: `python3-venv pulseaudio-utils xclip xdotool wl-clipboard wtype libxcb-cursor0 libegl1 libxkbcommon-x11-0 libpulse0`

## Ton

Du brauchst PulseAudio oder PipeWire mit `pipewire-pulse`; Ubuntu 24.04 und 26.04 bringen beides mit. Den System-Ton liest LocalSteno aus dem „Monitor“ des Ausgabegeräts, also genau aus dem, was du gerade hörst.

## Diktat und Diktattaste

Das Diktat folgt dem Prinzip „Taste halten, sprechen, loslassen“ und fügt den Text ins aktive Fenster ein. Wie es an die Taste kommt, hängt von deiner Sitzung und den Rechten ab:

1. **GlobalShortcuts-Portal (Wayland, Standard ohne Gruppe `input`):** Der Desktop fragt einmal nach, welche Taste gelten soll; vorgeschlagen sind F9 und für die Lernfunktion Strg + F9. Besondere Rechte brauchst du dafür nicht. Das Portal muss der Desktop anbieten, nach unserem Stand GNOME ab Version 48, KDE Plasma und Hyprland. Ubuntu 24.04 bringt GNOME 46 mit; dort greifen die nächsten Wege. Ubuntu 26.04 bringt ein GNOME mit Portal mit. Dort änderst du die Taste später unter „Einstellungen → Apps → Diktat → Globale Tastenkürzel“; der Menüpunkt „Diktattaste“ des Diktats öffnet genau diese Seite.
2. **Tastatur direkt lesen (evdev):** nur, wenn dein Benutzer in der Gruppe `input` ist. Ist `/dev/input` lesbar, nutzt LocalSteno diesen Weg automatisch für reine Steuertasten (Rechte Strg, Rechte Alt, Rechte Super), weil GNOME sie im Portal nicht annimmt; Tasten, die ein Zeichen tippen (wie das Ziffernblock-Komma), bleiben dagegen auf dem Portal, damit sie beim Halten keine Zeichen ins aktive Fenster tippen. Ein Wechsel der Taste im Menü schaltet automatisch zwischen Portal und direktem Lesen um; mit `LOCALSTENO_TASTATUR_DIREKT=0` erzwingst du immer das Portal. **Hinweis:** Unter `evdev` unterdrückt LocalSteno die Taste nicht — die Super-Taste öffnet also zusätzlich die GNOME-Übersicht/Suche.
3. **Eigenes Tastenkürzel:** Leg in den Systemeinstellungen ein Kürzel auf `<Programmordner>/packaging/linux/diktat-toggle`. Einmal drücken startet das Diktat, noch einmal drücken beendet es.

Wir empfehlen Weg 1 oder 3. Die Gruppe `input` (`sudo usermod -aG input "$USER"`, danach neu anmelden) erlaubt *jedem* Programm, das du startest, alle Tasten mitzulesen. LocalSteno selbst läuft nie mit Administratorrechten.

Mit „Lange Diktate schon beim Sprechen erkennen“ arbeitet das Diktat abschnittsweise, sodass auch lange Texte kurz nach dem Loslassen fertig sind. **Lernfunktion:** Korrigier ein falsch erkanntes Wort, markier die korrigierte Stelle und drück das Lern-Kürzel (über das Portal vorgeschlagen Strg + F9, auf dem direkten `evdev`-Weg **Strg + Diktattaste**, außer bei einer Strg-Taste als Diktattaste). Was du im Fenster „Korrekturen lernen“ abhakst, landet in `namenskorrekturen.txt` bzw. `personennamen.txt`.

## Einfügen unter Wayland und X11

Unter X11 fügt `xdotool` den Text ein. Auf allen Wegen stellt das Diktat danach den vorherigen **Textinhalt** der Zwischenablage wieder her (Bilder oder Dateien in der Zwischenablage bleiben unter Linux nicht erhalten). Wayland erlaubt normalen Programmen nicht, Tasten zu senden. Unter Sway oder Hyprland hilft `wtype`. Unter GNOME richtet dieses Skript das Recht ein, eine virtuelle Tastatur anzulegen:

```sh
./packaging/linux/rechte-einfuegen.sh              # rückgängig: --entfernen
```

Es erlaubt nur das Senden von Tasten, nicht das Mitlesen. Ohne dieses Recht liegt der Text in der Zwischenablage, und du fügst ihn selbst mit Strg + V ein.

Terminals erwarten Strg + Umschalt + V. Unter X11 erkennt das Programm Terminals von selbst, unter Wayland nicht. Diktierst du vor allem ins Terminal, starte das Diktat mit `LOCALSTENO_EINFUEGEN=terminal`.

## Wortlisten und Vorlagen

Der Knopf „Vorlagen …“ in der Live-Transkription öffnet `~/.local/share/LocalSteno/prompts/`. Dort liegen die Wortlisten `namenskorrekturen.txt`, `personennamen.txt`, `fachbegriffe.txt` und `halluzinationen.txt` sowie die Zusammenfassungsvorlagen als Markdown-Dateien. Was in welche Datei gehört, erklärt das [README](../README.md#wortlisten-und-eigene-vorlagen). Ollama oder LM Studio für Zusammenfassungen installierst und startest du selbst.

## Optional: Sprecher-Nachlauf mit NVIDIA NeMo

Mit einer CUDA-fähigen NVIDIA-Grafikkarte und einer lokalen NeMo-Umgebung kann LocalSteno die Sprecher nach dem Gespräch mit NVIDIA NeMo (`SortformerEncLabelModel`) noch einmal genauer zuordnen. Der Ton geht dabei nur über den Arbeitsspeicher an den Hilfsprozess und wird nicht als Datei gespeichert; der Nachlauf rechnet speicherschonend auf dem Prozessor (die Freischaltung prüft unter Linux aktuell eine CUDA-fähige NVIDIA-Grafikkarte). Du brauchst eine eigene Python-Umgebung mit NeMo und ein Sortformer-Modell als `.nemo`-Datei – konkret **`nvidia/Nemotron-3-Diarization`** (`Nemotron-3-Diarization.nemo`, bis zu 8 Sprecher, OpenMDW-1.1) oder **`nvidia/diar_streaming_sortformer_4spk-v2.1`** (bis zu 4 Sprecher). Unter Ubuntu 26.04.1 LTS geprüft ist NeMo aus dem Hauptzweig `main` des GitHub-Repositorys `NVIDIA-NeMo/Speech` (nicht die PyPI-Fassung 3.0.0) zusammen mit `nvidia/diar_streaming_sortformer_4spk-v2.1`; für bis zu 8 Sprecher lässt sich ebenso `nvidia/Nemotron-3-Diarization` eintragen. Beides trägst du in `~/.local/share/LocalSteno/nemotron-pfade.json` ein:

```json
{
  "python": "/opt/nemo/venv/bin/python",
  "modell": "/opt/nemo/diar_streaming_sortformer_4spk-v2.1.nemo"
}
```

Alternativ setzt du die Umgebungsvariablen `TRANSKRIPT_NEMOTRON_PY` und `TRANSKRIPT_NEMOTRON_MODELL`. Danach kannst du „Sprecher nach dem Termin neu zuordnen (NeMo)“ anhaken. Klappt der Nachlauf nicht, bleibt die bisherige Zuordnung erhalten.

## Weitere Unterschiede

- Die Einblendung mit dem vorläufigen Diktattext gibt es nur unter X11.
- GNOME zeigt Symbole im Infobereich nur mit einer Erweiterung; Ubuntu liefert sie mit.

## Wenn etwas nicht klappt

`./packaging/linux/start.sh --pruefen` nennt alles, was fehlt. Die Programmprotokolle (ohne Gesprächsinhalt) liegen in `~/.local/share/LocalSteno/logs`.

## Entfernen

Schalte im Diktat den automatischen Start aus und lösch den Programmordner, `~/.local/share/LocalSteno` und `~/.local/share/applications/io.github.localsteno.*.desktop`. Die Erkennungsmodelle liegen in `~/.cache/huggingface`.
