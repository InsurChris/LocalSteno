"""Erkennt lange Diktate schon während des Sprechens abschnittsweise."""
import threading

import numpy as np

RATE = 16000

ABSCHNITT_AB_S = 31.0
ABSCHNITT_MIN_S = 16.0
ABSCHNITT_MAX_S = 28.0
PAUSE_MIN_MS = 500
SUCHFENSTER_S = ABSCHNITT_MAX_S + 4.0


PAUSEN_STUFEN_MS = (PAUSE_MIN_MS, 250, 120)


def pausen_silero(ton, min_ms=PAUSE_MIN_MS):
    from plattform.rechenwerk import lade as _backend_rechenwerk
    VadOptions, get_speech_timestamps = _backend_rechenwerk().vad_werkzeuge()
    stuecke = get_speech_timestamps(
        ton, VadOptions(min_silence_duration_ms=int(min_ms),
                        speech_pad_ms=min(100, int(min_ms) // 3)))
    return [(int(s["start"]), int(s["end"])) for s in stuecke]


def leiseste_stelle(ton):
    unten, oben = int(ABSCHNITT_MIN_S * RATE), min(int(ABSCHNITT_MAX_S * RATE), len(ton))
    rahmen = int(0.03 * RATE)
    if oben - unten < rahmen:
        return None
    stueck = np.asarray(ton[unten:oben], dtype=np.float32)
    n = len(stueck) // rahmen
    energie = (stueck[:n * rahmen].reshape(n, rahmen) ** 2).mean(axis=1)
    return unten + int(np.argmin(energie)) * rahmen + rahmen // 2


def schnittstelle(sprache, laenge):
    unten, oben = int(ABSCHNITT_MIN_S * RATE), int(ABSCHNITT_MAX_S * RATE)
    beste = None
    for (_, ende), (anfang, _) in zip(sprache, sprache[1:]):
        if anfang <= ende:
            continue
        mitte = (ende + anfang) // 2
        if unten <= mitte <= min(oben, laenge):
            beste = mitte
    return beste


class Abschnittslauf:

    def __init__(self, ton_holen, erkennen, laenge=None, ausschnitt=None):
        if (laenge is None) != (ausschnitt is None):
            raise ValueError("laenge und ausschnitt nur zusammen angeben")
        self._ton_holen = ton_holen
        self._erkennen = erkennen
        self._laenge = laenge
        self._ausschnitt = ausschnitt
        self._pausen = lambda ton, min_ms: pausen_silero(ton, min_ms)
        self._sperre = threading.Lock()
        self.versatz = 0
        self.fest = []
        self.runden = 0
        self.notschnitte = 0
        self.fehler = None
        self._thread = None

    @property
    def abschnitte(self):
        return len(self.fest)

    def schritt(self):
        if self.fehler:
            return False
        if self._ausschnitt is not None:
            gesamt = self._laenge()
        else:
            ton = self._ton_holen()
            gesamt = None if ton is None else len(ton)
        if gesamt is None:
            return False
        offen = gesamt - self.versatz
        if offen < ABSCHNITT_AB_S * RATE:
            return False
        self.runden += 1
        bis = self.versatz + int(SUCHFENSTER_S * RATE)
        if self._ausschnitt is not None:
            such = np.asarray(self._ausschnitt(self.versatz, bis), dtype=np.float32)
        else:
            such = np.asarray(ton[self.versatz:bis], dtype=np.float32)
        schnitt = None
        for min_ms in PAUSEN_STUFEN_MS:
            schnitt = schnittstelle(self._pausen(such, min_ms), len(such))
            if schnitt is not None:
                break
        if schnitt is None:
            schnitt = leiseste_stelle(such)
            self.notschnitte += 1
        if schnitt is None:
            return False
        text = (self._erkennen(such[:schnitt], self.versatz == 0) or "").strip()
        with self._sperre:
            self.fest.append(text)
            self.versatz += schnitt
        return True

    def starten(self, laeuft, bereit, takt_s=1.0, melden=None, stopp=None):
        stopp = stopp if stopp is not None else threading.Event()

        def schleife():
            while laeuft.is_set() and not stopp.is_set() and not self.fehler:
                if bereit():
                    try:
                        while laeuft.is_set() and self.schritt():
                            pass
                    except Exception as e:
                        self.fehler = type(e).__name__
                        if melden:
                            melden(f"ABSCHNITT_FEHLER {self.fehler}")
                        return
                stopp.wait(takt_s)
        self._thread = threading.Thread(target=schleife, daemon=True,
                                        name="Diktatabschnitte")
        self._thread.start()
        return self._thread

    def ergebnis(self, ton_laenge, warten_s=600.0):
        if self._thread is not None:
            self._thread.join(timeout=warten_s)
            if self._thread.is_alive():
                return [], 0
        with self._sperre:
            if self.fehler or self.versatz > ton_laenge:
                return [], 0
            return list(self.fest), self.versatz


def zusammensetzen(fest, rest):
    return " ".join(t for t in list(fest) + [rest] if t).strip()
