"""Vergleicht Modelle und Einstellungen an eigenen Aufnahmen."""
import argparse
import difflib
import glob
import os
import sys
import time
import wave

ORDNER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ORDNER)
sys.path.insert(0, os.path.dirname(ORDNER))

from plattform.rechenwerk import lade as _plattform_rechenwerk
from plattform.audio import lade as _plattform_audio
import numpy as np
import transkript_core as core

VARIANTEN = [
    ("large-v3 · Suchbreite 5 · VAD an", "large-v3", 5, True),
    ("large-v3 · Suchbreite 1 · VAD an", "large-v3", 1, True),
    ("large-v3 · Suchbreite 1 · VAD aus", "large-v3", 1, False),
    ("turbo · Suchbreite 5 · VAD an", "turbo", 5, True),
    ("turbo · Suchbreite 1 · VAD an", "turbo", 1, True),
]


probe_aufnehmen = _plattform_audio().binde('probe_aufnehmen', globals())


wav_lesen = _plattform_rechenwerk().binde('wav_lesen', globals())


def eine_aufnahme(ton, geladen, laut=True):
    ergebnisse = []
    for name, modellname, beam, vad in VARIANTEN:
        try:
            if modellname not in geladen:
                t = time.monotonic()
                geladen[modellname], geraet = core.load_model_auto(modellname)
                if laut:
                    print(f"  {modellname} geladen auf {geraet} "
                          f"({time.monotonic() - t:.1f} s)")
            modell = geladen[modellname]
        except Exception as e:
            print(f"  {name}: Modell nicht ladbar ({type(e).__name__})")
            continue

        warm, _ = modell.transcribe(ton[:16000], language="de", beam_size=1)
        for _ in warm:
            pass
        t = time.monotonic()
        segmente, _ = modell.transcribe(ton, language="de", beam_size=beam,
                                        vad_filter=vad,
                                        condition_on_previous_text=False)
        text = core.strip_hallucinations(
            " ".join(s.text.strip() for s in segmente).strip())
        ergebnisse.append((name, time.monotonic() - t, text))
    return ergebnisse


def main():
    p = argparse.ArgumentParser(
        description="Varianten des Diktats an denselben Aufnahmen vergleichen.")
    p.add_argument("wav", nargs="*",
                   help="eine oder mehrere Aufnahmen; ohne Angabe die juengste probe_*.wav")
    p.add_argument("--aufnehmen", type=int, metavar="SEKUNDEN")
    p.add_argument("--ordner", metavar="PFAD",
                   help="alle *.wav dieses Ordners (rekursiv) messen")
    p.add_argument("--sekunden", type=int, metavar="N",
                   help="je Aufnahme hoechstens N Sekunden messen — sonst "
                        "dauert ein Gespraech von 45 min ueber alle Varianten "
                        "Stunden")
    p.add_argument("--text", action="store_true",
                   help="erkannten Text mit ausgeben (nur Bildschirm, nur bei "
                        "EINER Aufnahme)")
    a = p.parse_args()

    if a.aufnehmen:
        pfade = [probe_aufnehmen(
            a.aufnehmen,
            os.path.join(ORDNER, f"probe_{time.strftime('%H%M%S')}.wav"))]
    elif a.ordner:
        pfade = sorted(glob.glob(os.path.join(a.ordner, "**", "*.wav"),
                                 recursive=True))
        if not pfade:
            print(f"Keine .wav in {a.ordner}")
            return 2
    elif a.wav:
        pfade = list(a.wav)
    else:
        proben = sorted(glob.glob(os.path.join(ORDNER, "probe_*.wav")))
        if not proben:
            print("Keine Probe da. Erst einmal mit --aufnehmen 8 sprechen.")
            return 2
        pfade = [proben[-1]]

    viele = len(pfade) > 1
    if viele and a.text:
        print("--text ist nur bei EINER Aufnahme erlaubt: Bei mehreren stammt "
              "das Material aus echten Gespraechen.")
        return 2

    core.register_cuda_dlls()
    geladen = {}
    je_variante = {}
    gemessen = 0
    gesamt_ton = 0.0

    for nr, pfad in enumerate(pfade, 1):
        try:
            ton = wav_lesen(pfad)
        except Exception as e:
            print(f"  Aufnahme {nr}: nicht lesbar ({type(e).__name__})")
            continue
        if a.sekunden:
            ton = ton[:16000 * a.sekunden]
        tonlaenge = len(ton) / 16000
        if tonlaenge < 1.0:
            continue
        gesamt_ton += tonlaenge
        if viele:
            print(f"  Aufnahme {nr} von {len(pfade)} ({tonlaenge:.0f} s) …",
                  flush=True)
        else:
            print(f"\nProbe: {os.path.basename(pfad)}  ({tonlaenge:.1f} s Ton)\n")

        ergebnisse = eine_aufnahme(ton, geladen, laut=not viele)
        if not ergebnisse:
            continue
        gemessen += 1
        referenz = ergebnisse[0][2]
        for name, dauer, text in ergebnisse:
            gleich = difflib.SequenceMatcher(None, referenz, text).ratio()
            je_variante.setdefault(name, []).append(
                (dauer, tonlaenge, (1 - gleich) * 100, len(text), text))

    if not gemessen:
        print("Keine Variante lief durch.")
        return 1

    kopf = (f"{'Variante':<38} {'Sekunden':>9} {'x Echtzeit':>11} "
            f"{'Zeichen':>8} {'Abweichung':>11}")
    print(f"\n{kopf}")
    print("-" * 82)
    zeilen = []
    for name, _, _, _ in VARIANTEN:
        werte = je_variante.get(name)
        if not werte:
            continue
        sek = sum(w[0] for w in werte) / len(werte)
        rtf = sum(w[1] for w in werte) / sum(w[0] for w in werte)
        zeichen = int(sum(w[3] for w in werte) / len(werte))
        abw = sum(w[2] for w in werte) / len(werte)
        zeile = (f"{name:<38} {sek:>9.2f} {rtf:>10.1f}x {zeichen:>8} "
                 f"{abw:>10.1f} %")
        print(zeile)
        zeilen.append(zeile)
        if a.text:
            print(f"    {werte[0][4]}")

    if viele:
        print(f"\nMittel ueber {gemessen} Aufnahmen, {gesamt_ton/60:.1f} min Ton. "
              "Sekunden und Zeichen sind Mittelwerte je Aufnahme.")
    print("\nAbweichung ist der Unterschied zur ersten Zeile, nicht zur Wahrheit —")
    print("welche Fassung richtig ist, entscheidest du beim Lesen.")

    bericht = os.path.join(ORDNER, "varianten_letzte_messung.txt")
    quelle = (f"{gemessen} Aufnahmen, {gesamt_ton/60:.1f} min Ton" if viele
              else f"{os.path.basename(pfade[0])}  ({gesamt_ton:.1f} s Ton)")
    inhalt = [f"Quelle: {quelle}",
              f"Gemessen: {time.strftime('%d.%m.%Y %H:%M:%S')}",
              "", kopf] + zeilen
    try:
        with open(bericht, "w", encoding="utf-8") as f:
            f.write("\n".join(inhalt) + "\n")
        print(f"\nKennzahlen gesichert: {bericht}")
    except OSError as e:
        print(f"\n(Kennzahlen nicht gesichert: {e})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
