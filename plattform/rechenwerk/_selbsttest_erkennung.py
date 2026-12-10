"""Selbsttest der Erkennung in der gebauten Mac-App."""
import json
import sys
import traceback


def _schreiben(pfad, daten):
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False)


def main(argv):
    try:
        i = argv.index("--selbsttest-erkennung")
        wav, ausgabe = argv[i + 1], argv[i + 2]
    except (ValueError, IndexError):
        print("Aufruf: --selbsttest-erkennung <wav> <json>", file=sys.stderr)
        return 2
    daten = {"geraet": None, "metal": None, "text": "", "fehler": ""}
    try:
        from plattform.gpu.macos import geraet
        from plattform.rechenwerk import macos as r
        erkannt, _ = geraet()
        daten["geraet"] = erkannt
        try:
            import mlx.core as mx
            daten["metal"] = bool(mx.metal.is_available())
        except Exception as exc:
            daten["metal"] = False
            daten["fehler"] = "mlx: %s: %s" % (type(exc).__name__, str(exc)[:200])
        audio = r.wav_lesen(wav)
        modell = r.load_model("turbo", device=erkannt)
        segmente, _ = modell.transcribe(audio, language="de", vad_filter=True,
                                        condition_on_previous_text=False)
        daten["text"] = " ".join(s.text.strip() for s in segmente).strip()
    except Exception as exc:
        zeilen = traceback.format_exc().strip().splitlines()
        daten["fehler"] = (zeilen[-1] if zeilen else type(exc).__name__)[:300]
    _schreiben(ausgabe, daten)
    return 0 if (daten["geraet"] == "mlx" and daten["metal"] and daten["text"]) else 1
