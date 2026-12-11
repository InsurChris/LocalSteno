# Mitmachen

Schön, dass du mitmachen willst! Issues und Pull Requests sind auf Deutsch und Englisch willkommen. Für Rückmeldungen gibt es in den [GitHub Issues](https://github.com/InsurChris/LocalSteno/issues) drei Vorlagen:

- **Fehler melden / Bug report** – wenn etwas nicht wie erwartet funktioniert
- **Wunsch / Feature request** – für Ideen zu neuen oder besseren Funktionen
- **Frage oder Rückmeldung / Question or feedback** – für Erfahrungen, Eindrücke und Fragen zur Vorabfassung

Damit LocalSteno das bleibt, was es verspricht, gelten ein paar feste Regeln.

## Regeln

1. **Keine echten Gespräche.** In Issues, Tests, Beispielen und Bildern stehen nur erfundene Sätze und Namen.
2. **Der Ton bleibt im Arbeitsspeicher.** Wer Ton in eine Datei schreibt, braucht einen Schalter, der bei jedem Start aus ist. `tests/test_datenschutz.py` prüft das.
3. **Nichts ungefragt laden oder senden.** Neue Netzzugriffe gehören in die README.
4. **Tests tippen nicht.** Einfügen, Zwischenablage und Tastatur werden in Tests nachgebaut.

## Entwickeln

So richtest du dir eine Entwicklungsumgebung ein und lässt die Tests laufen:

```sh
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-linux.txt               # oder -macos / -windows
TRANSKRIPT_STARTWEICHE=1 python transkript_gui.py    # nutzt diese Umgebung statt der installierten
python tests_laufen.py
python tests_laufen.py --sprache en                 # dieselben Tests mit englischer Oberfläche
```

Mit `LOCALSTENO_DATEN=/pfad` landen Einstellungen und Vorlagen in einem eigenen Ordner, sodass deine echten Daten unberührt bleiben. Die wichtigsten Orte im Code:

| Ort | Inhalt |
|---|---|
| `transkript_core.py` | Aufnahme, Erkennung, Filter, Protokoll, Zusammenfassung |
| `transkript_gui.py` | Fenster der Live-Transkription |
| `diktat/` | das Diktat |
| `plattform/` | alles, was sich je System unterscheidet |
| `modelle.py`, `anwendung.py` | Modelle und Ordner |
| `sprache.py`, `sprache_en.py`, `vorlagen_en.py` | Sprache der Oberfläche, englische Texte und Vorlagen |

Windows-Funktionen in `plattform/` laufen im Namensraum des aufrufenden Moduls, siehe `plattform/_bindung.py`.

## Übersetzen

Die Quelltexte sind deutsch. Die englischen Texte stehen in `sprache_en.py` (deutscher Text → englischer Text, `{}` für Einsetzungen), die englischen Zusammenfassungsvorlagen in `vorlagen_en.py`. Jeder neue sichtbare Text braucht dort einen Eintrag; `tests/test_sprache.py` meldet deutsche Reste in der englischen Oberfläche.
