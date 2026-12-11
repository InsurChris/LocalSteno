# Datenschutz und Recht

*[English version](privacy.en.md)*

*Die folgenden Hinweise sind eine allgemeine Einordnung, keine Rechtsberatung.*

## Was technisch passiert

Im Normalbetrieb landet kein Ton auf einem Datenträger. Der Ton liegt nur kurz im Arbeitsspeicher, wird dort erkannt und danach verworfen; gespeichert wird allein der erkannte Text.

Auch im Diktat werden standardmäßig keine Tondateien und keine Diktatprotokolle auf der Festplatte gespeichert. Für die Lernfunktion bleibt der letzte diktierte Text standardmäßig bis zu 10 Minuten im Arbeitsspeicher (im Menü abschaltbar). Wenn du Ton und Text zur Fehlersuche ein paar Tage auf der Festplatte aufheben willst, musst du das im Menü ausdrücklich einschalten.

## Strafrecht (§ 201 StGB)

Strafbar ist nach § 201 Abs. 1 Nr. 1 StGB, das nichtöffentlich gesprochene Wort eines anderen unbefugt *auf einen Tonträger aufzunehmen*. LocalSteno schreibt im Normalbetrieb keine Tondatei; der Ton liegt nur wenige Sekunden im Arbeitsspeicher und wird nach der Erkennung verworfen. Ob schon eine solche flüchtige Zwischenspeicherung eine „Aufnahme“ im Sinn des § 201 StGB ist, hat der Bundesgerichtshof nicht entschieden, und die Fachwelt ist sich nicht einig: Ein Teil des Schrifttums verneint es mit Blick auf den Wortlaut und das strafrechtliche Analogieverbot (Art. 103 Abs. 2 GG); die Gesellschaft für Datenschutz und Datensicherheit (GDD) hält dagegen bei einer Zwischenspeicherung des Audiosignals regelmäßig eine Aufnahme für gegeben, die ohne Einwilligung aller Beteiligten strafbar ist (GDD-Kurzpapier 4, Stand Januar 2026). Verlass dich deshalb nicht darauf, dass keine Tondatei entsteht, sondern hol die Einwilligung aller Beteiligten ein. Außerdem gilt:

1. Die beiden optionalen Schalter „Eigenen Mikrofon-Ton mitschneiden“ und „Messmodus“ erzeugen tatsächlich eine Tondatei. Schaltest du sie ein, nimmst du auf, und § 201 StGB gilt unmittelbar. Beide Schalter sind bei jedem Start und nach jeder Aufnahme wieder aus. Einen dritten optionalen Ton-Schalter hat das Diktat zur Fehlersuche („Ton und Text aufheben (nur dieser PC)“); auch er ist standardmäßig aus und speichert nur, wenn du ihn im Menü ausdrücklich einschaltest.
2. Unabhängig vom Strafrecht gelten für die gespeicherten Textprotokolle immer das Datenschutzrecht (DSGVO) und das allgemeine Persönlichkeitsrecht.

## Datenschutz (DSGVO)

Die klarste Rechtsgrundlage ist eine **informierte Einwilligung** aller Beteiligten (Art. 6 Abs. 1 lit. a DSGVO; geht es um besonders geschützte Daten wie Gesundheitsdaten, eine ausdrückliche Einwilligung nach Art. 9 Abs. 2 lit. a DSGVO). Daneben hat das Bayerische Landesamt für Datenschutzaufsicht in seinem 15. Tätigkeitsbericht (2025, Kap. 13.1, S. 56 f.) die Transkription von Videokonferenzen eingeordnet: Sie ist nicht nur mit Einwilligung möglich, sondern kann auch auf ein **berechtigtes Interesse** gestützt werden (Art. 6 Abs. 1 lit. f DSGVO). Voraussetzung ist eine nachvollziehbare Interessenabwägung: Die Transkription muss für den Zweck erforderlich sein, die Beteiligten müssen transparent informiert werden, und ein Widerspruch (Art. 21 DSGVO) muss auch mitten im Gespräch wirksam sein – ab dann wird die widersprechende Person nicht mehr verschriftet. Als datensparsam nennt das Landesamt eine Live-Verschriftung ohne dauerhafte Speicherung. Fallen im Gespräch Gesundheitsdaten oder andere besonders geschützte Daten an, sind diese Passagen unverzüglich aus dem Protokoll zu entfernen und nicht weiter zu nutzen.

**Sprechertrennung.** Für „Mehrere Sprecher trennen“ berechnet LocalSteno aus der Stimme Zahlenvektoren (Embeddings). Die Stimme ist ein biometrisches Datum (Art. 4 Nr. 14 DSGVO); weil die Vektoren nur Sprecher innerhalb eines Gesprächs unterscheiden und niemanden identifizieren, liegt nach Einschätzung des Landesamts im Regelfall keine Verarbeitung besonderer Kategorien nach Art. 9 Abs. 1 DSGVO vor. LocalSteno hält diese Vektoren nur im Arbeitsspeicher und speichert sie nicht.

## Für die Praxis

Sag allen Beteiligten vorher offen Bescheid, hol dir ihre Einwilligung und halte Protokolle so knapp wie möglich. LocalSteno hilft dabei mit dem Haken „Einwilligung aller Beteiligten liegt vor“; ohne ihn startet keine Aufnahme. Speicherst du den Haken über „Einstellungen speichern“, bleibt es deine Aufgabe, die Einwilligung für jedes Gespräch tatsächlich einzuholen.
