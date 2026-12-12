# LocalSteno

*[English version](README.en.md)* · **Ausführliche Anleitung als PDF: [LocalSteno-Anleitung-DE.pdf](docs/LocalSteno-Anleitung-DE.pdf)** · [Guide in English (PDF)](docs/LocalSteno-Guide-EN.pdf)

LocalSteno macht aus gesprochener Sprache Text, und zwar komplett auf deinem eigenen Rechner. Dazu gehören zwei gleichberechtigte Programme, die sich Einstellungen, Wortlisten und Erkennungsmodelle teilen:

- **Live-Transkription** schreibt Gespräche mit, während sie laufen. Deine eigene Stimme kommt über das Mikrofon („Ich“), die Stimme der anderen Seite über den Ton, den dein Rechner abspielt („Gegenüber“), zum Beispiel aus einem Videoanruf. Wenn du möchtest, fasst ein lokales Sprachmodell das Gespräch danach zusammen.
- **Diktat** schreibt für dich in jedes Programm: Taste gedrückt halten, sprechen, loslassen, und der Text steht im aktiven Fenster.

Beide Programme nutzen [Whisper](https://github.com/openai/whisper) und laufen unter Windows, macOS und Linux. Es gibt kein Konto, keine Cloud und keine Nutzungsstatistik.

**Installieren:** [Windows](docs/windows.md) · [macOS](docs/macos.md) · [Linux](docs/linux.md) · [Übersicht & Modelle](#installation)

![Live-Transkription im Dunkelmodus mit einem erfundenen Gespräch](docs/bilder/live-transkription-de.png)

> **Stand:** Vorabfassung 0.9.0 – auf echten Geräten getestet unter Windows, macOS (Apple-Chip) und Ubuntu Linux. Die Oberfläche gibt es auf Deutsch und Englisch; erkannt werden Deutsch, Englisch und viele weitere Sprachen.

**Warum ich LocalSteno gebaut habe.** Ich wollte im Arbeitsalltag Gespräche mitschreiben und Texte diktieren können, ohne dass Tonspuren oder Inhalte in irgendeine Cloud wandern – und habe das Werkzeug zuerst für den eigenen Gebrauch gebaut. LocalSteno ist als Vorabfassung 0.9.0 schon alltagstauglich, aber noch nicht in jedem Winkel fertig. Wenn du es ausprobierst, freue ich mich sehr über Rückmeldungen, Erfahrungen und Fehlerberichte in den [GitHub Issues](https://github.com/InsurChris/LocalSteno/issues).

## Internet nur zum Einrichten, danach offline

Das Internet brauchst du nur beim Einrichten und für einmalige Downloads: die Python-Pakete, das Whisper-Erkennungsmodell, bei Bedarf das kleine Sprechermodell und, falls du Zusammenfassungen möchtest, ein lokales Sprachmodell über Ollama oder LM Studio. Bevor ein Erkennungsmodell geladen wird, fragt LocalSteno nach und sagt dir, wie groß es ist.

Danach läuft alles offline: Live-Transkription, Diktat und Zusammenfassung mit dem lokalen Sprachmodell kommen ohne Internetverbindung aus. Es verlassen keine Daten deinen Rechner, und es gibt keine Telemetrie; auch die der mitgelieferten Bibliotheken ist abgeschaltet.

## Live-Transkription

Nach dem Start wählst du Mikrofon und System-Ton. An den beiden Pegelbalken siehst du sofort, ob Ton ankommt. Sobald du mit dem Haken bestätigt hast, dass alle Beteiligten einverstanden sind, startet die Aufnahme, und das Protokoll füllt sich Zeile für Zeile, getrennt nach „Ich“ und „Gegenüber“. LocalSteno speichert es laufend als Markdown-Datei in deinem Dokumentenordner; du musst dafür nichts tun. Den Einwilligungs-Haken merkt sich LocalSteno nur, wenn du ausdrücklich auf „Einstellungen speichern“ klickst; dann ist er beim nächsten Start schon gesetzt. Nach jeder Aufnahme geht er wieder aus.

Nach dem Stoppen kannst du eine **Zusammenfassung** erstellen lassen. Die Art des Gesprächs (Besprechung, Beratungsgespräch, Schulung, Aufgabenliste, E-Mail-Entwurf, Telefonnotiz) bestimmt die Gliederung, und mit einer **Zusatzanweisung** steuerst du nur diese eine Zusammenfassung, etwa „Nur was den Zeitplan betrifft“. LocalSteno prüft das Ergebnis gegen das Protokoll und markiert Zahlen, Jahre und Daten, die dort nicht vorkommen. Erfindet das Modell eine Genehmigung oder Vereinbarung, wird die Zusammenfassung verworfen und neu erzeugt.

Außerdem kann LocalSteno:

- vorhandene Audio- und Videodateien nachträglich verschriften,
- mehrere Personen im System-Ton unterscheiden (Gegenüber A, B, C …),
- Sätze herausfiltern, die Whisper in Gesprächspausen erfindet,
- eine geglättete, gut lesbare Lesefassung neben dem Originalprotokoll anlegen,
- nach Word, Markdown und Text exportieren.

**Gespräche vor Ort.** Auch ein Gespräch im selben Raum kannst du mitschreiben; alle sprechen dann über das eine Mikrofon. Die Sprechertrennung ist in diesem Fall aber noch nicht ausgereift, weil alle Stimmen über dieselbe Tonspur kommen. Bei Gesprächen am Bildschirm trennt LocalSteno dagegen sauber, weil Mikrofon und System-Ton zwei getrennte Kanäle sind.

## Diktat

Das Diktat sitzt als kleiner Punkt im Infobereich bzw. in der Menüleiste und funktioniert nach dem Prinzip „Push-to-Talk“: Solange du die Diktattaste hältst, hört es zu. Lässt du los, erkennt es den Text und fügt ihn dort ein, wo gerade dein Cursor steht.

![Diktat im Dunkelmodus: Menü, Einstellungen und das Fenster „Korrekturen lernen“](docs/bilder/diktat-de.png)

- **Deine eigene Taste.** Voreingestellt ist die Komma- bzw. Punkttaste auf dem Ziffernblock, am Mac zusätzlich fn + Löschen. Im Menü unter „Einstellungen → Diktattaste“ kannst du jede andere Taste festlegen, praktisch vor allem am Laptop ohne Ziffernblock. Unter Linux mit Wayland vergibt das System die Taste über einen Dialog; unter X11 und mit Leserecht auf die Tastatur gilt deine Wahl direkt (mehr dazu in der [Linux-Anleitung](docs/linux.md)).
- **Lange Diktate.** Mit „Lange Diktate schon beim Sprechen erkennen“ arbeitet das Diktat abschnittsweise, während du noch sprichst. Dadurch steht der Text auch nach mehreren Minuten fast sofort da, wenn du loslässt.
- **Deine Zwischenablage bleibt erhalten.** Das Diktat fügt über die Zwischenablage ein und stellt danach den vorherigen Inhalt wieder her (unter Linux den vorherigen **Textinhalt**; Bilder oder Dateien aus der Zwischenablage bleiben unter Linux nicht erhalten). Ist das Zielfenster inzwischen verschwunden, bleibt der Text in der Zwischenablage, damit nichts verloren geht.
- **Lernfunktion.** Hat Whisper ein Wort falsch verstanden, korrigierst du es im Text, markierst die Stelle und startest das Lernen per Tastenkürzel (am Mac auch über das Menü). Das Diktat vergleicht deine Markierung mit dem letzten Diktat und schlägt dir im Fenster „Korrekturen lernen“ passende Korrekturen vor; was du abhakst, merkt es sich dauerhaft für Diktat und Live-Transkription. Welche Tastenkürzel und Besonderheiten je System gelten, steht in den Anleitungen für [Windows](docs/windows.md), [macOS](docs/macos.md) und [Linux](docs/linux.md).
- **Datenschutz.** Standardmäßig werden keine Diktat-Tondateien oder Diktatprotokolle auf der Festplatte gespeichert. Für die Lernfunktion bleibt der letzte Text standardmäßig bis zu 10 Minuten im Arbeitsspeicher (im Menü abschaltbar). Wenn du Ton und Text zur Fehlersuche ein paar Tage auf der Festplatte aufheben willst, musst du das im Menü ausdrücklich einschalten.

## Wortlisten und eigene Vorlagen

Alles, was du an LocalSteno anpassen kannst, liegt als einfache Textdatei in deinem Benutzerordner. Der Knopf **„Vorlagen …“** in der Live-Transkription öffnet diesen Ordner direkt:

| System | Ordner |
|---|---|
| Windows | `%LOCALAPPDATA%\LocalSteno\prompts\` |
| macOS | `~/Library/Application Support/LocalSteno/prompts/` |
| Linux | `~/.local/share/LocalSteno/prompts/` |

**Die drei Wortlisten** gelten für Live-Transkription und Diktat gleichermaßen. Zeilen, die mit `#` beginnen, sind Kommentare.

- `namenskorrekturen.txt` stellt Verhörtes richtig, ein Paar pro Zeile in der Form `Falsch = Richtig`, zum Beispiel `Muster Werk Gehem Beha = Musterwerk GmbH` oder `Projekt Nort Stern = Projekt Nordstern`. Trag hier nur eindeutige Wortgruppen ein, keine Alltagswörter. Für Personennamen gibt es auf Wunsch die gleich aufgebaute Datei `personennamen.txt`.
- `fachbegriffe.txt` gibt der Erkennung deine eigenen Begriffe als Hinweis mit, einen pro Zeile, zum Beispiel `Lastenheft` oder `Projekt Nordstern`. Ein paar häufige Begriffe helfen mehr als eine lange Liste.
- `halluzinationen.txt` sammelt Sätze, die Whisper in der Stille erfindet, typischerweise Abspänne wie „Untertitel im Auftrag …“. Ein Eintrag greift, sobald er irgendwo in einer Äußerung vorkommt; wähl ihn deshalb lieber lang und eindeutig. Die bekannten Fälle sind schon eingebaut.

**Dein Sprachmodell, deine Vorlagen.** Für Zusammenfassungen wählst du das Modell frei: jedes Modell in [Ollama](https://ollama.com), ein Modell in [LM Studio](https://lmstudio.ai) oder einem anderen lokalen Server mit OpenAI-kompatibler Schnittstelle sowie am Mac Apple Intelligence. Wie zusammengefasst wird, steht in Markdown-Dateien im selben Ordner (`01-standard.md`, `02-besprechung.md` usw., bei englischer Oberfläche `*.en.md`). Du kannst diese Vorlagen frei ändern oder eigene anlegen. Am einfachsten kopierst du eine vorhandene: Oben zwischen zwei Zeilen `---` stehen `name:` und `description:`, darunter der Auftrag an das Modell mit dem Platzhalter `{transkript}` für das Protokoll. Beim nächsten Start taucht deine Vorlage unter „Art des Gesprächs“ auf. Zusatzanweisungen, die du öfter brauchst, merkst du dir mit „Merken …“; sie landen in `anweisungen.md`.

## Sprechertrennung

Sprechen in einem Anruf mehrere Personen auf der anderen Seite, ordnet LocalSteno die Beiträge automatisch verschiedenen Sprechern zu (Gegenüber A, B, C …):

- **Live während des Gesprächs (alle Systeme):** Funktioniert sofort und auf jedem Rechner, auch ohne Grafikkarte. Beim ersten Einschalten lädt LocalSteno einmalig ein kleines Sprechermodell (rund 40 MB, mit Prüfsummen-Kontrolle) auf Basis von [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx).
- **Optionaler Nachlauf nach dem Gespräch (noch genauer):** Nach dem Stoppen kann LocalSteno die Sprecher im gesamten Gespräch noch einmal in Ruhe neu zuordnen – unter Windows und Linux optional mit einer lokalen NVIDIA-NeMo-Umgebung (`nvidia/Nemotron-3-Diarization` für bis zu 8 Sprecher oder `nvidia/diar_streaming_sortformer_4spk-v2.1` für bis zu 4 Sprecher), am Mac optional mit einem eigenen Offline-Helfer für Apple-Chips. Auch dabei entsteht keine Tondatei auf der Festplatte: Der Ton bleibt im Arbeitsspeicher und wird danach verworfen. Klappt der Nachlauf einmal nicht, bleibt die Live-Zuordnung einfach erhalten. Wie du ihn einrichtest, steht in den Anleitungen für [Windows](docs/windows.md), [macOS](docs/macos.md) und [Linux](docs/linux.md).

## Installation

Lade das Repository als ZIP herunter oder klone es mit `git clone`, und leg den Ordner dorthin, wo er dauerhaft bleiben soll.

| System | Voraussetzung | Einrichten | Anleitung |
|---|---|---|---|
| Windows 10/11 | Python 3.11 bis 3.14 (empfohlen 3.12 oder 3.13) | `Installieren.cmd` doppelklicken | [docs/windows.md](docs/windows.md) |
| macOS 14.2 oder neuer, Apple-Chip | Python 3.11 bis 3.13 (empfohlen 3.12 oder 3.13) | `packaging/macos/installieren.sh` | [docs/macos.md](docs/macos.md) |
| Linux (Ubuntu 24.04 / 26.04 LTS) | Python 3.11 bis 3.14 (empfohlen 3.12 oder 3.13) | `packaging/linux/installieren.sh` | [docs/linux.md](docs/linux.md) |

Die Pakete brauchen rund 1 bis 2 GB, am Mac mit den beiden gebauten Apps rund 5 GB. Dazu kommt das Erkennungsmodell:

| Modell | Download | Gedacht für |
|---|---|---|
| `small` | 0,5 GB | Rechner ohne Grafikkarte (dort Vorgabe) |
| `medium` | 1,5 GB | Zwischenstufe |
| `turbo` | 1,6 GB | NVIDIA-Karte oder Apple-Chip (dort Vorgabe) |
| `large-v3` | 3,1 GB | höchste Genauigkeit, braucht eine schnelle Grafikkarte |

Ohne Grafikkarte rechnet der Prozessor. Das klappt, dauert aber länger.

**Sprache der Oberfläche und Erkennungssprache.** LocalSteno richtet sich nach deiner Systemsprache: Deutsch auf deutschen Systemen, sonst Englisch. Umstellen kannst du die Oberfläche in der Live-Transkription unter „Oberfläche“ und im Diktat-Menü unter „Sprache der Oberfläche“; die Wahl gilt ab dem nächsten Start für beide Programme. Die Erkennungssprache startet passend zur Oberflächensprache und lässt sich in der Live-Transkription („Sprache“) wie im Diktat-Menü („Einstellungen → Erkennungssprache“) unabhängig umstellen und dauerhaft speichern. Zusammenfassungen schreibt LocalSteno in der Sprache der Oberfläche.

## Datenschutz und Recht

Im Normalbetrieb landet kein Ton auf der Festplatte: LocalSteno verarbeitet Sprache ausschließlich im Arbeitsspeicher und speichert nur das Textprotokoll. Nur wenn du ausdrücklich „Eigenen Mikrofon-Ton mitschneiden“ oder den „Messmodus“ einschaltest, entsteht eine Tondatei; beide Schalter sind nach jeder Aufnahme und bei jedem Neustart automatisch wieder aus.

**Für die Praxis heißt das:** Sag allen Beteiligten vorab offen Bescheid, hol dir ihre Einwilligung und halte Protokolle so knapp wie möglich. Der Haken „Einwilligung aller Beteiligten liegt vor“ hilft dabei – ohne ihn startet keine Aufnahme. Die ausführliche rechtliche und datenschutzrechtliche Einordnung (Strafrecht, DSGVO, Aufsichtsbehörden; keine Rechtsberatung) findest du unter **[Datenschutz und Recht](docs/datenschutz.md)**.

## Grenzen

- Spracherkennung macht Fehler, auch bei Namen, Zahlen und Verneinungen. Prüf Wichtiges lieber nach.
- Die Sprechertrennung ist eine Schätzung, besonders bei Gesprächen im Raum über ein einziges Mikrofon.
- Zusammenfassungen schreibt ein KI-Sprachmodell. Es kann Inhalte weglassen, falsch gewichten oder erfinden; die eingebaute Prüfung fängt nicht alles ab. Prüf jede Zusammenfassung am Protokoll, bevor du sie weitergibst oder dich darauf stützt.
- Die Prüfung der Zusammenfassung auf erfundene Pflichten versteht bisher nur deutsche Formulierungen; Genehmigungen, Vereinbarungen, Zahlen, Jahre und Daten prüft LocalSteno in beiden Sprachen.
- Es gibt noch keine fertigen Installationspakete und keine automatischen Updates.

## Mitmachen und Lizenz

Fehler, Wünsche, Fragen und Erfahrungsberichte meldest du am besten über die [GitHub Issues](https://github.com/InsurChris/LocalSteno/issues), siehe auch [CONTRIBUTING.md](CONTRIBUTING.md). Sicherheitslücken bitte vertraulich, siehe [SECURITY.md](SECURITY.md).

Der Quelltext steht unter der [MIT-Lizenz](LICENSE). Pakete und Modelle haben eigene Lizenzen, siehe [THIRD_PARTY.md](THIRD_PARTY.md).

Anbieterkennzeichnung / Impressum: [froehlich-versichert.com/impressum](https://froehlich-versichert.com/impressum)
