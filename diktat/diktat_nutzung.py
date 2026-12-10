"""Hebt eigene Diktate auf, wenn der Nutzer das einschaltet (Vorgabe: aus)."""
import anwendung

import json
import os
import re
import time
import wave

import numpy as np

ORDNER = os.path.join(anwendung.datenordner(), "diktat_nutzung")

MUSTER = re.compile(r"^diktat_\d{8}_\d{6}_\d{3}\.(wav|json)$")


def basisname(jetzt=None):
    jetzt = time.time() if jetzt is None else jetzt
    ms = int((jetzt - int(jetzt)) * 1000)
    return time.strftime("diktat_%Y%m%d_%H%M%S", time.localtime(jetzt)) + f"_{ms:03d}"


def wav_schreiben(pfad, ton, rate=16000):
    ton = np.asarray(ton, dtype=np.float32)
    daten = (np.clip(ton, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(pfad, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(daten.tobytes())


def ablegen(ordner, ton, eintrag, jetzt=None):
    os.makedirs(ordner, exist_ok=True)
    jetzt = time.time() if jetzt is None else jetzt
    tick = int(jetzt * 1000)
    while True:
        basis = time.strftime("diktat_%Y%m%d_%H%M%S", time.localtime(tick // 1000)) + f"_{tick % 1000:03d}"
        json_pfad = os.path.join(ordner, basis + ".json")
        wav_pfad = os.path.join(ordner, basis + ".wav")
        if os.path.exists(wav_pfad):
            tick += 1
            continue
        try:
            datei = open(json_pfad, "x", encoding="utf-8")
        except FileExistsError:
            tick += 1
            continue
        break
    ton_eigen = False
    try:
        with datei as f:
            eintrag = dict(eintrag)
            if ton is not None and len(ton):
                ton_eigen = True
                wav_schreiben(wav_pfad, ton)
                eintrag["ton_datei"] = basis + ".wav"
            json.dump(eintrag, f, ensure_ascii=False, indent=1)
        return basis
    except BaseException:
        for pfad in ([wav_pfad] if ton_eigen else []) + [json_pfad]:
            try:
                os.remove(pfad)
            except FileNotFoundError:
                pass
        raise


def aufraeumen(ordner, tage, jetzt=None):
    if not os.path.isdir(ordner):
        return 0
    jetzt = time.time() if jetzt is None else jetzt
    grenze = jetzt - max(0, tage) * 86400
    weg = 0
    for name in os.listdir(ordner):
        if not MUSTER.match(name):
            continue
        pfad = os.path.join(ordner, name)
        try:
            if tage <= 0 or os.path.getmtime(pfad) < grenze:
                os.remove(pfad)
                weg += 1
        except OSError:
            pass
    return weg
