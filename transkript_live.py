"""Live-Transkription und Dateitranskription in der Konsole."""
import argparse
import os
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _startweiche import in_venv_neustarten
in_venv_neustarten(gui=False)

import transkript_core as core
import builtins
import sprache

_tr = sprache.tr


def print(*werte, **kw):
    builtins.print(*(_tr(w) if isinstance(w, str) else w for w in werte), **kw)


class _Parser(argparse.ArgumentParser):
    def add_argument(self, *args, **kw):
        if isinstance(kw.get("help"), str):
            kw["help"] = _tr(kw["help"])
        return super().add_argument(*args, **kw)


def bestaetigt(frage):
    """Ja/Nein in der Konsole; ohne Eingabemöglichkeit gilt Nein."""
    if not sys.stdin or not sys.stdin.isatty():
        return False
    # Unter Windows meldet das Nullgeraet (stdin=DEVNULL) isatty() == True, liefert aber sofort EOF.
    try:
        antwort = input(_tr(frage) + (" [y/N] " if sprache.englisch() else " [j/N] "))
    except (EOFError, OSError):
        return False
    return antwort.strip().lower() in ("j", "ja", "y", "yes")


def cmd_list_devices():
    pa = core.make_pa()
    print("\n=== Eingabegeräte (Mikrofone etc.) ===")
    for idx, name, rate, ch in core.list_input_devices(pa):
        print(f"  [{idx:>2}] {name}  ({rate} Hz, {ch} ch)")
    print("\n=== WASAPI-Loopback (ausgegebener Ton) ===")
    lbs = core.list_loopback_devices(pa)
    if lbs:
        for idx, name in lbs:
            print(f"  [{idx:>2}] {name}")
    else:
        print("  (kein Loopback-Gerät gefunden)")
    print()
    pa.terminate()


def datei_ziel_pruefen(datei, out_path, replace=False):
    incoming = core.source_content_sha256(datei)
    if not os.path.exists(out_path):
        return "REPLACE", incoming
    existing = core.read_source_content_sha256(out_path)
    entscheidung = core.plan_import_conflict(
        existing, incoming, "REPLACE" if replace else None)
    if entscheidung == "ASK" and replace:
        entscheidung = "REPLACE"
    return entscheidung, incoming


def main():
    ap = _Parser(description=_tr("Live-Transkription Mic + System-Audio (lokal)"))
    ap.add_argument("--model", default="large-v3",
                    help="large-v3 (beste Qualität) | turbo | medium | small ...")
    ap.add_argument("--device", default="cuda", choices=["cuda", "cpu"])
    ap.add_argument("--compute-type", default=None,
                    help="Default: float16 (cuda) / int8 (cpu). "
                         "Auf RTX 50xx UNBEDINGT float16 (int8 crasht).")
    ap.add_argument("--language", default="de",
                    help="de | en | de+en (Erkennung je Äusserung, aber nur "
                         "Deutsch/Englisch ins Protokoll) | auto (alle Sprachen, "
                         "ohne Sprachfilter) | fr ...")
    ap.add_argument("--mic-index", type=int, default=None)
    ap.add_argument("--loopback-index", type=int, default=None)
    ap.add_argument("--vad-aggressiveness", type=int, default=2, choices=[0, 1, 2, 3],
                    help="0=empfindlich ... 3=streng (filtert mehr Nicht-Sprache)")
    ap.add_argument("--min-rms", type=float, default=core.DEFAULT_MIN_RMS,
                    help="Energie-Schwelle: leisere Äusserungen werden verworfen "
                         "(gegen Whisper-Halluzinationen). Höher = strenger; 0 = aus.")
    ap.add_argument("--auto-gate", action="store_true",
                    help="Lautstärke-Schwelle automatisch je Kanal anpassen (dynamisch; "
                         "Mikro und System-Ton getrennt) + leise Äusserungen anheben")
    ap.add_argument("--out", default=None, help="Pfad der Protokolldatei (.md)")
    ap.add_argument("--out-dir", default=None,
                    help="Ordner für das Protokoll (Standard: derselbe Ordner wie im Fenster unter „Speicherort“)")
    ap.add_argument("--file", default=None,
                    help="vorhandene Audio-/Videodatei transkribieren (statt Live-Mitschnitt)")
    ap.add_argument("--replace", action="store_true",
                    help="mit --file: ein vorhandenes ANDERES Protokoll am Ziel "
                         "ausdrücklich ersetzen (dieselbe Quelle wird nie neu "
                         "transkribiert)")
    ap.add_argument("--diarize", action="store_true",
                    help="mehrere Sprecher im System-Ton trennen (Gegenüber A/B/C)")
    ap.add_argument("--no-fachbegriffe", action="store_true",
                    help="die eigenen Fachbegriffe (fachbegriffe.txt) nicht mitgeben")
    ap.add_argument("--initial-prompt", default=None,
                    help="eigener initial_prompt (überschreibt die Fachbegriffe)")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--summary", action="store_true",
                    help="am Ende Zusammenfassung über lokales LLM")
    ap.add_argument("--ollama-url", default=core.DEFAULT_OLLAMA_URL)
    ap.add_argument("--summary-model", default=core.DEFAULT_SUMMARY_MODEL)
    ap.add_argument("--profile", default=None,
                    help="Name einer Vorlage aus prompts/ (z. B. 'Besprechung'); "
                         "--profile ? listet alle auf")
    ap.add_argument("--clean", metavar="PROTOKOLL.md", default=None,
                    help="bestehendes Protokoll nachträglich von Untertitel-"
                         "Halluzinationen befreien (schreibt <name>_bereinigt.md)")
    ap.add_argument("--ohne-zuhoerlaute", action="store_true",
                    help="reine Zuhoer-Laute (Mhm, Hmm, Aehm) weglassen; echte "
                         "Antworten wie Ja/Nein bleiben immer erhalten")
    ap.add_argument("--kontext-zeichen", type=int, default=core.KONTEXT_ZEICHEN,
                    help=f"rollender Gespraechs-Rueckblick: so viele Zeichen des "
                         f"bisherigen Protokolls bekommt das Modell als Kontext "
                         f"mit (Standard {core.KONTEXT_ZEICHEN}, 0 = aus). "
                         f"Es wird KEIN "
                         f"Ton gespeichert.")
    ap.add_argument("--einwilligung", action="store_true",
                    help="bestätigt für diese eine Aufnahme die Einwilligung aller Beteiligten")
    ap.add_argument("--laden", action="store_true",
                    help="ein fehlendes Erkennungsmodell ohne Rückfrage herunterladen")
    args = ap.parse_args()

    core.ensure_default_profiles()
    core.load_extra_hallucinations()
    core.load_name_corrections()
    if args.ohne_zuhoerlaute:
        core.DROP_FILLERS = True

    if args.clean:
        quelle = os.path.abspath(args.clean)
        with open(quelle, "r", encoding="utf-8") as f:
            neu, stat = core.clean_protocol(f.read(), core.fachbegriffe_laden())
        stamm, endung = os.path.splitext(quelle)
        ziel = stamm + "_bereinigt" + (endung or ".md")
        if os.path.exists(ziel):
            print(f"Es gibt schon: {ziel}\nBitte erst umbenennen oder loeschen.",
                  file=sys.stderr)
            return
        with open(ziel, "w", encoding="utf-8") as f:
            f.write(neu)
        gesamt = (stat["verworfen"] + stat["gekuerzt"] + stat["behalten"]
                  + stat.get("schleifen", 0) + stat.get("zuhoerlaute", 0))
        print(f"Quelle : {quelle}")
        print(f"Ziel   : {ziel}")
        print(f"{gesamt} Aeusserungen: {stat['verworfen']} halluziniert verworfen, "
              f"{stat.get('schleifen', 0)} Wiederholungsschleifen gekappt, "
              f"{stat.get('zuhoerlaute', 0)} Zuhoer-Laute weggelassen, "
              f"{stat['gekuerzt']} gekuerzt, {stat['behalten']} unveraendert; "
              f"{stat['namen_korrigiert']} Namen richtiggestellt, "
              f"{stat.get('gerueckt', 0)} Zeilen chronologisch gerueckt")
        return
    if args.profile in ("?", "list"):
        print(f"Vorlagen in {core.profiles_dir()}:")
        for p in core.list_profiles():
            print(f"  {p.name:20s} {p.description}")
        return

    if args.no_fachbegriffe:
        initial_prompt = ""
    elif args.initial_prompt is not None:
        initial_prompt = args.initial_prompt
    else:
        initial_prompt = core.fachbegriffe_laden()

    if args.list_devices:
        cmd_list_devices()
        return

    file_out_path = file_sha = None
    if args.file:
        if args.out:
            file_out_path = args.out
        else:
            base = os.path.splitext(os.path.basename(args.file))[0]
            file_out_path = os.path.join(args.out_dir or core.default_transcript_dir(),
                                         f"Transkript_Datei_{base}.md")
        try:
            entscheidung, file_sha = datei_ziel_pruefen(
                args.file, file_out_path, replace=args.replace)
        except OSError as e:
            print(f"FEHLER: Quelle oder Ziel nicht lesbar: {e}", file=sys.stderr)
            sys.exit(1)
        if entscheidung == "SKIP":
            print(f"Übersprungen: dieselbe Aufnahme ist schon transkribiert, "
                  f"nichts geändert.\nProtokoll: {file_out_path}")
            return
        if entscheidung == "ASK":
            print(f"ABBRUCH: Am Ziel liegt schon ein anderes oder älteres "
                  f"Protokoll:\n  {file_out_path}\nNichts geändert. Mit --replace "
                  f"ersetzen, oder ein anderes Ziel mit --out wählen.",
                  file=sys.stderr)
            sys.exit(2)

    if not args.file and not args.einwilligung and not bestaetigt(
            "Liegt die Einwilligung aller Beteiligten für dieses Gespräch vor?"):
        print("ABBRUCH: Ohne Einwilligung keine Aufnahme (oder --einwilligung angeben).",
              file=sys.stderr)
        sys.exit(3)
    import modelle
    frage = modelle.download_frage(args.model, mlx=None if args.device != "cpu" else False)
    if frage and not args.laden and not bestaetigt(frage):
        print("ABBRUCH: Das Modell fehlt (Download mit --laden erlauben).", file=sys.stderr)
        sys.exit(4)

    try:
        if args.compute_type:
            print(f"Lade Modell '{args.model}' auf {args.device} ({args.compute_type}) ...",
                  flush=True)
            model = core.load_model(args.model, device=args.device,
                                    compute_type=args.compute_type)
            used_device = args.device
        else:
            model, used_device = core.load_model_auto(
                args.model, prefer_cuda=(args.device == "cuda"),
                on_status=lambda m: print(m, flush=True))
    except Exception as e:
        print(f"\nModell konnte nicht geladen werden: {e}", file=sys.stderr)
        print("Tipp: CUDA-DLLs prüfen (siehe docs/) oder --device cpu nutzen.",
              file=sys.stderr)
        sys.exit(1)

    if args.file:
        out_path = file_out_path
        diarize = None
        if args.diarize:
            print("Sprecher-Trennung wird vorbereitet ...", flush=True)
            diarize = core.make_diarizer(on_status=lambda m: print(m, flush=True))
        print(f"Transkribiere Datei: {args.file}")
        print(f"Protokoll : {out_path}\n", flush=True)
        core.transcribe_file_atomic(
            model, args.file, source_sha256=file_sha,
            language=(core.sprach_modus(args.language)[0]
                      if (args.language or "").strip().lower() in core.SPRACH_MODI
                      else core.normalize_language(args.language)),
            out_path=out_path, initial_prompt=initial_prompt, diarize=diarize,
            on_segment=lambda c, t: print(f"[{c}] {t}", flush=True))
        print(f"\nFertig: {out_path}")
        return

    pa = core.make_pa()
    mic_idx = args.mic_index if args.mic_index is not None else core.default_mic_index(pa)
    if args.loopback_index is not None:
        lb_idx = args.loopback_index
    else:
        lb_idx = core.default_loopback_index(pa)
    pa.terminate()

    if mic_idx is None:
        print("FEHLER: kein Mikrofon gefunden.", file=sys.stderr)
        sys.exit(1)
    if lb_idx is None:
        print("WARN: kein Loopback-Gerät — nur das Mikrofon wird transkribiert.")

    out_path = args.out or core.auto_out_path(args.out_dir)

    def on_utt(clock, label, text, ts):
        print(f"[{clock}] **{label}:** {text}", flush=True)

    diarize = None
    if args.diarize and lb_idx is not None:
        print("Sprecher-Trennung wird vorbereitet ...", flush=True)
        diarize = core.make_diarizer(on_status=lambda m: print(m, flush=True))

    if (args.language or "").strip().lower() in core.SPRACH_MODI:
        sprache, erlaubte = core.sprach_modus(args.language)
    else:
        sprache, erlaubte = core.normalize_language(args.language), ()
    session = core.TranscriptSession(
        model, mic_idx, lb_idx, language=sprache, allowed_languages=erlaubte,
        min_rms=args.min_rms, vad_aggr=args.vad_aggressiveness,
        out_path=out_path, on_utterance=on_utt, diarize=diarize,
        initial_prompt=initial_prompt, auto_gate=args.auto_gate,
        kontext_zeichen=max(0, args.kontext_zeichen))
    session.start()

    print(f"Modell    : {args.model} auf {used_device.upper()}")
    print(f"Mikrofon  : [{mic_idx}] {session.mic_name}")
    if lb_idx is not None:
        print(f"System-Ton: [{lb_idx}] {session.loopback_name}")
    print(f"Protokoll : {out_path}")
    print("\n>>> Aufnahme läuft. Beenden mit Strg+C. <<<\n", flush=True)

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n\nBeende ... (verarbeite restliche Audiodaten)", flush=True)

    session.stop()
    print(f"\nProtokoll gespeichert: {out_path}")

    if args.summary and session.lines:
        prof = None
        if args.profile:
            prof = next((p for p in core.list_profiles()
                         if p.name.lower() == args.profile.lower()), None)
            if prof is None:
                print(f"Vorlage '{args.profile}' nicht gefunden — nehme Standard.",
                      file=sys.stderr)
        print(f"\nErzeuge Zusammenfassung über {args.summary_model} ...", flush=True)
        try:
            summary = core.summarize(session.lines, args.ollama_url, args.summary_model,
                                     profile=prof,
                                     on_progress=lambda m: print(m, flush=True))
            unbelegt = core.check_summary_support(
                summary, "\n".join(str(t) for _, _, t in session.lines))
            if unbelegt:
                summary += ("\n\nACHTUNG - nicht im Protokoll belegt: "
                            + ", ".join(unbelegt))
            with open(out_path, "a", encoding="utf-8") as f:
                f.write(_tr("\n\n---\n\n## Zusammenfassung (lokales LLM)\n\n") + summary + "\n")
            print("\n=== Zusammenfassung ===\n" + summary)
        except Exception as e:
            print(f"Zusammenfassung fehlgeschlagen: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
