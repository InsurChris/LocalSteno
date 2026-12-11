# LocalSteno

*[English version](README.en.md)* · **Ausführliche Anleitung als PDF: [LocalSteno-Anleitung-DE.pdf](docs/LocalSteno-Anleitung-DE.pdf)** · [Guide in English (PDF)](docs/LocalSteno-Guide-EN.pdf)

LocalSteno macht aus gesprochener Sprache Text, und zwar komplett auf deinem eigenen Rechner. Dazu gehören zwei gleichberechtigte Programme, die sich Einstellungen, Wortlisten und Erkennungsmodelle teilen:

- **Live-Transkription** schreibt Gespräche mit, während sie laufen. Deine eigene Stimme kommt über das Mikrofon („Ich“), die Stimme der anderen Seite über den Ton, den dein Rechner abspielt („Gegenüber“), zum Beispiel aus einem Videoanruf. Wenn du möchtest, fasst ein lokales Sprachmodell das Gespräch danach zusammen.
- **Diktat** schreibt für dich in jedes Programm: Taste gedrückt halten, sprechen, loslassen, und der Text steht im aktiven Fenster.

Beide Programme nutzen [Whisper](https://github.com/openai/whisper) und laufen unter Windows, macOS und Linux. Es gibt kein Konto, keine Cloud und keine Nutzungsstatistik.

**Installieren:** [Windows](docs/windows.md) · [macOS](docs/macos.md) · [Linux](docs/linux.md) · [Übersicht & Modelle](#installation)

![Live-Transkription im Dunkelmodus mit einem erfundenen Gespräch](docs/bilder/live-transkription-de.png)

> **Stand:** Vorabfassung 0.9.0. Windows, macOS (Apple-Silicon) und Linux (Ubuntu 26.04 LTS) wurden auf echten Geräten getestet. Die Live-Sprechertrennung läuft auf allen drei Systemen über `sherpa-onnx`; der optionale nachträgliche Sprecher-Nachlauf arbeitet unter Windows/Linux mit NeMo und am Mac optional über `diar_stdin` (FluidAudio VBx-Offline, rein über `stdin` im Arbeitsspeicher, erfordert Swift 6.2 zum Bauen). Die Oberfläche gibt es auf Deutsch und Englisch, erkannt werden Deutsch, Englisch und viele weitere Sprachen.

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
- **Lernfunktion.** Hat Whisper ein Wort falsch verstanden, korrigierst du es im Text, markierst die korrigierte Stelle und drückst unter Windows **Strg + gewählte Diktattaste** (Standard: Strg + Ziffernblock-Komma; bei reinen Steuertasten wie rechter Alt-, Strg- oder Windows-Taste steht unter Windows kein Tastenkürzel fürs Lernen zur Verfügung). Unter Linux vergibt das System dafür ein eigenes Tastenkürzel (Vorschlag Strg + F9; auf dem direkten `evdev`-Weg gilt ebenfalls **Strg + Diktattaste**, außer bei einer Strg-Taste als Diktattaste), und am Mac drückst du **Control + Diktattaste** oder wählst im Menü „Korrektur aus Markierung lernen“. Das Diktat vergleicht deine Markierung mit dem letzten Diktat und zeigt die gefundenen Paare im Fenster „Korrekturen lernen“. Was du abhakst, landet automatisch in der passenden Wortliste (`namenskorrekturen.txt` für Begriffe, `personennamen.txt` für Namen) und wird ab dann selbstständig ersetzt, im Diktat wie in der Live-Transkription.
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

- **Standard (alle Systeme):** Die Live-Sprechertrennung unterscheidet mehrere Stimmen im System-Ton mit [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) und einem kleinen Sprechermodell (3D-Speaker, rund 40 MB). Das Modell wird beim ersten Einschalten geladen und gegen eine feste Prüfsumme geprüft. Das läuft auf jedem Rechner, auch ohne Grafikkarte.
- **Optionaler Nachlauf mit NVIDIA NeMo (Windows und Linux):** Nach dem Gespräch kann NVIDIA NeMo mit dem Modell `SortformerEncLabelModel` die Sprecher noch einmal genauer zuordnen. Der Ton geht dabei über einen Puffer im Arbeitsspeicher (`stdin`) an den Hilfsprozess und wird nie als Datei auf die Festplatte geschrieben; der Nachlauf rechnet speicherschonend auf dem Prozessor (die Freischaltung setzt aktuell eine lokal eingerichtete NeMo-Umgebung, unter Linux mit CUDA-fähiger NVIDIA-Grafikkarte, voraus). Du zeigst LocalSteno diese Umgebung über `nemotron-pfade.json` im Datenordner (`python` und `modell`) oder die Umgebungsvariablen `TRANSKRIPT_NEMOTRON_PY` und `TRANSKRIPT_NEMOTRON_MODELL`. Ein Beispiel steht in den Anleitungen für [Windows](docs/windows.md) und [Linux](docs/linux.md). Klappt der Nachlauf nicht, bleibt die Live-Zuordnung einfach erhalten.
- **Optionaler Nachlauf am Mac (`diar_stdin`, FluidAudio VBx-Offline):** Nach dem Gespräch ordnet der gehärtete Swift-Helfer `diar_stdin` die Sprecher auf dem Apple-Chip im strengen Offline-Modus neu zu (CC-BY-4.0-Gewichte, ~21 MB, feste Revision mit SHA-256-Prüfung). Der Ton geht wie unter Windows und Linux ausschließlich über eine `stdin`-Pipe im Arbeitsspeicher an den Helfer — es entsteht keine Tondatei auf der Festplatte. Apple CoreML legt beim ersten Lauf lediglich einen kompilierten Modell-Cache unter `~/Library/Caches/diar_stdin/` (~45 MB, enthält keinen Ton) an. Zum Bauen des optionalen Helfers ist **Swift 6.2 (Xcode 26)** nötig (`./packaging/macos/diar_einrichten.sh --download` oder `./packaging/macos/installieren.sh --mit-diar`); ohne Xcode 26 wird der Nachlauf sauber übersprungen und die Live-Sprechertrennung (`sherpa-onnx`) bleibt voll funktionsfähig. Details stehen in [docs/macos.md](docs/macos.md).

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

*Die folgenden Hinweise sind eine allgemeine Einordnung, keine Rechtsberatung.*

**Was technisch passiert.** Im Normalbetrieb landet kein Ton auf einem Datenträger. Der Ton liegt nur kurz im Arbeitsspeicher, wird dort erkannt und danach verworfen; gespeichert wird allein der erkannte Text.

**Strafrecht (§ 201 StGB).** Strafbar ist nach § 201 Abs. 1 Nr. 1 StGB, das nichtöffentlich gesprochene Wort eines anderen unbefugt *auf einen Tonträger aufzunehmen*. Weil im Normalbetrieb kein Tonträger entsteht, liegt nach überwiegender Auffassung in der strafrechtlichen Literatur grundsätzlich keine Aufnahme in diesem Sinn vor; wegen des strafrechtlichen Analogieverbots (Art. 103 Abs. 2 GG) lässt sich der Tatbestand nicht einfach auf das bloße Verschriften ausdehnen. Drei Punkte solltest du trotzdem kennen:

1. Der Bundesgerichtshof hat noch nicht entschieden, wie flüchtige technische Zwischenspeicher bei einer KI-Live-Transkription zu bewerten sind. Fachstellen wie die Gesellschaft für Datenschutz und Datensicherheit (GDD) weisen auf dieses Restrisiko hin.
2. Die beiden optionalen Schalter „Eigenen Mikrofon-Ton mitschneiden“ und „Messmodus“ erzeugen tatsächlich eine Tondatei. Schaltest du sie ein, nimmst du auf, und § 201 StGB gilt unmittelbar. Beide Schalter sind bei jedem Start und nach jeder Aufnahme wieder aus.
3. Unabhängig vom Strafrecht gelten für die gespeicherten Textprotokolle immer das Datenschutzrecht (DSGVO) und das allgemeine Persönlichkeitsrecht.

**Datenschutz (DSGVO).** Die klarste und sicherste Rechtsgrundlage ist eine **informierte Einwilligung** aller Beteiligten (Art. 6 Abs. 1 lit. a DSGVO; geht es um besonders geschützte Daten wie Gesundheitsdaten, Art. 9 Abs. 2 lit. a DSGVO). Daneben hat das Bayerische Landesamt für Datenschutzaufsicht in seinem 15. Tätigkeitsbericht (2025, Kap. 13.1) geprüft, dass sich eine flüchtige Live-Transkription ohne dauerhafte Tonspeicherung im Einzelfall auch auf ein **berechtigtes Interesse** stützen lässt (Art. 6 Abs. 1 lit. f DSGVO). Das gilt dann aber nur, wenn die Transkription wirklich erforderlich ist, alle vorher informiert wurden (Art. 13 DSGVO), jeder auch mitten im Gespräch wirksam widersprechen kann (Art. 21 DSGVO) und keine besonderen Kategorien personenbezogener Daten wie Gesundheitsdaten betroffen sind (Art. 9 DSGVO).

**Für die Praxis heißt das:** Sag allen Beteiligten vorher offen Bescheid, hol dir ihre Einwilligung und halte Protokolle so knapp wie möglich. LocalSteno hilft dabei mit dem Haken „Einwilligung aller Beteiligten liegt vor“; ohne ihn startet keine Aufnahme. Speicherst du den Haken über „Einstellungen speichern“, bleibt es deine Aufgabe, die Einwilligung für jedes Gespräch tatsächlich einzuholen.

## Grenzen

- Spracherkennung macht Fehler, auch bei Namen, Zahlen und Verneinungen. Prüf Wichtiges lieber nach.
- Die Sprechertrennung ist eine Schätzung, besonders bei Gesprächen im Raum über ein einziges Mikrofon.
- Die Prüfung der Zusammenfassung auf erfundene Pflichten versteht bisher nur deutsche Formulierungen; Genehmigungen, Vereinbarungen, Zahlen, Jahre und Daten prüft LocalSteno in beiden Sprachen.
- Es gibt noch keine fertigen Installationspakete und keine automatischen Updates.

## Mitmachen und Lizenz

Fehler und Wünsche meldest du am besten als Issue, siehe [CONTRIBUTING.md](CONTRIBUTING.md). Sicherheitslücken bitte vertraulich, siehe [SECURITY.md](SECURITY.md).

Der Quelltext steht unter der [MIT-Lizenz](LICENSE). Pakete und Modelle haben eigene Lizenzen, siehe [THIRD_PARTY.md](THIRD_PARTY.md).
