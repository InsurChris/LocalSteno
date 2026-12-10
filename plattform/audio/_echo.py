"""Entfernt den Lautsprecherton aus dem Mikrofonsignal."""
import os
import threading
import time

import numpy as np

BLOCK = 512
PARTITIONEN = 24
VORLAUF_S = 0.010
SCHRITT = 0.5
ANTEIL_MIN = float(os.environ.get('LOCALSTENO_ECHO_ANTEIL', '0.25'))
ANLAUF_S = 2.0
RES_UEBER = float(os.environ.get('LOCALSTENO_ECHO_RES', '4.0'))
RES_MIN = 0.01
RES_GLAETTUNG = 0.8
RES_TOR = 100.0
REF_PUFFER_S = 6.0
REF_STILL = 1e-7
MELDER_FENSTER_S = 3.0
MELDER_TAKT_S = 1.0
MELDER_AN = 25.0
MELDER_AUS = 10.0
MELDER_AUS_ZAHL = 10
ZEIT_NACHRUECKEN_S = 0.0002
ZEIT_SPRUNG_S = 0.25


def _zeitbasis(alt, neu):
    if alt is None or neu - alt > ZEIT_SPRUNG_S:
        return neu
    return min(neu, alt + ZEIT_NACHRUECKEN_S)


class Referenz:

    def __init__(self, rate):
        self.rate = int(rate)
        self._n = int(REF_PUFFER_S * self.rate)
        self._puffer = np.zeros(self._n, dtype=np.float32)
        self._gesamt = 0
        self._t0 = None
        self._sperre = threading.Lock()

    def schreibe(self, mono, jetzt=None):
        mono = np.asarray(mono, dtype=np.float32).ravel()
        if not len(mono):
            return
        jetzt = time.monotonic() if jetzt is None else jetzt
        with self._sperre:
            if len(mono) >= self._n:
                mono = mono[-self._n:]
            p = self._gesamt % self._n
            k = min(len(mono), self._n - p)
            self._puffer[p:p + k] = mono[:k]
            if k < len(mono):
                self._puffer[:len(mono) - k] = mono[k:]
            self._gesamt += len(mono)
            self._t0 = _zeitbasis(self._t0, jetzt - self._gesamt / self.rate)

    def lies(self, t_start, anzahl):
        aus = np.zeros(anzahl, dtype=np.float32)
        with self._sperre:
            if self._t0 is None:
                return aus, False
            start = int(round((t_start - self._t0) * self.rate))
            ende = start + anzahl
            frueh = max(start, self._gesamt - self._n, 0)
            spaet = min(ende, self._gesamt)
            if spaet <= frueh:
                return aus, False
            idx = np.arange(frueh, spaet) % self._n
            aus[frueh - start:spaet - start] = self._puffer[idx]
        return aus, True


def _gcc_spitze(a, b, rate):
    a = a - a.mean()
    b = b - b.mean()
    if not np.any(a) or not np.any(b):
        return 0.0
    n = 1 << int(np.ceil(np.log2(2 * len(a))))
    x = np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n))
    x /= np.abs(x) + 1e-12
    c = np.abs(np.fft.irfft(x, n))
    c = np.concatenate((c[-int(0.05 * rate):], c[:int(0.3 * rate)]))
    return float(c.max() / (np.median(c) + 1e-12))


class EchoKompensator:

    def __init__(self, rate, referenz):
        self.rate = int(rate)
        self.ref = referenz
        self.B = B = BLOCK
        self.K = PARTITIONEN
        n = 2 * B
        self._fenster_ref = np.zeros(n, dtype=np.float32)
        self._X = np.zeros((self.K, B + 1), dtype=np.complex64)
        self._W = np.zeros((self.K, B + 1), dtype=np.complex64)
        self._pot = np.full(B + 1, 1e-6, dtype=np.float32)
        self._ein = np.zeros(0, dtype=np.float32)
        self._aus = np.zeros(0, dtype=np.float32)
        self._mic_gesamt = 0
        self._mic_t0 = None
        self._lern_bloecke = 0
        self.echo_da = False
        self.melder_wert = 0.0
        self._aus_folge = 0
        self._ring = np.zeros(int(MELDER_FENSTER_S * self.rate), dtype=np.float32)
        self._ring_voll = 0
        self._ring_t_ende = None
        self._naechste_pruefung = None
        self._res_fenster = np.sqrt(np.hanning(n + 1)[:n]).astype(np.float32)
        self._res_e = np.zeros(n, dtype=np.float32)
        self._res_y = np.zeros(n, dtype=np.float32)
        self._res_d = np.zeros(n, dtype=np.float32)
        self._res_ola = np.zeros(B, dtype=np.float32)
        self._g = np.ones(B + 1, dtype=np.float32)
        self._s_yy = np.full(B + 1, 1e-12, dtype=np.float32)
        self._s_dd = np.full(B + 1, 1e-12, dtype=np.float32)
        self._s_yd = np.zeros(B + 1, dtype=np.complex64)
        self.echo_db = 0.0
        self.zuruecksetzungen = 0
        self._lm = 1e-12
        self._la = 1e-12

    def verarbeite(self, mic, t_ende=None):
        mic = np.asarray(mic, dtype=np.float32).ravel()
        t_ende = time.monotonic() if t_ende is None else t_ende
        self._ein = np.concatenate((self._ein, mic))
        self._mic_gesamt += len(mic)
        self._mic_t0 = _zeitbasis(self._mic_t0, t_ende - self._mic_gesamt / self.rate)
        teile = []
        while len(self._ein) >= self.B:
            block = self._ein[:self.B]
            self._ein = self._ein[self.B:]
            start_idx = self._mic_gesamt - len(self._ein) - self.B
            t_block = self._mic_t0 + start_idx / self.rate
            self._melder_fuettern(block, t_block)
            teile.append(self._schritt(block, t_block))
        if teile:
            self._aus = np.concatenate([self._aus] + teile)
        k = min(len(mic), len(self._aus))
        raus = self._aus[:k]
        self._aus = self._aus[k:]
        if k < len(mic):
            raus = np.concatenate((np.zeros(len(mic) - k, dtype=np.float32), raus))
        return raus

    def _melder_fuettern(self, block, t_block):
        n = len(block)
        self._ring = np.concatenate((self._ring[n:], block))
        self._ring_voll = min(len(self._ring), self._ring_voll + n)
        self._ring_t_ende = t_block + n / self.rate
        if self._naechste_pruefung is None:
            self._naechste_pruefung = t_block + MELDER_FENSTER_S
        if self._ring_voll < len(self._ring) or t_block < self._naechste_pruefung:
            return
        self._naechste_pruefung = t_block + MELDER_TAKT_S
        t_start = self._ring_t_ende - len(self._ring) / self.rate
        x, da = self.ref.lies(t_start - VORLAUF_S, len(self._ring))
        wert = _gcc_spitze(self._ring, x, self.rate) if da else 0.0
        self.melder_wert = wert
        if wert >= MELDER_AN:
            if not self.echo_da:
                self._lern_bloecke = 0
            self.echo_da = True
            self._aus_folge = 0
        elif wert < MELDER_AUS:
            self._aus_folge += 1
            if self._aus_folge >= MELDER_AUS_ZAHL:
                self.echo_da = False

    def _schritt(self, d, t_block):
        B = self.B
        x, da = self.ref.lies(t_block - VORLAUF_S, B)
        self._fenster_ref = np.concatenate((self._fenster_ref[B:], x))
        self._X = np.roll(self._X, 1, axis=0)
        self._X[0] = np.fft.rfft(self._fenster_ref)
        null = np.zeros(B, dtype=np.float32)
        if not self.echo_da:
            return self._restecho(d, null, d, aktiv=False)
        y = np.fft.irfft(np.sum(self._W * self._X, axis=0))[B:].astype(np.float32)
        e = d - y
        pd = float(np.mean(d * d))
        if float(np.mean(e * e)) > 4.0 * pd + 1e-12:
            self._W[:] = 0
            self.zuruecksetzungen += 1
            e = d.copy()
            y = null
        if da and float(np.mean(x * x)) >= REF_STILL:
            E = np.fft.rfft(np.concatenate((null, e)))
            self._pot = 0.9 * self._pot + 0.1 * np.abs(self._X[0]) ** 2
            ylei = np.abs(np.fft.rfft(np.concatenate((null, y)))) ** 2
            anteil = np.clip((ylei + 1e-10) / (np.abs(E) ** 2 + 1e-10), ANTEIL_MIN, 1.0)
            self._lern_bloecke += 1
            if self._lern_bloecke < int(ANLAUF_S * self.rate / B):
                anteil[:] = 1.0
            G = (SCHRITT * anteil / (self.K * self._pot + 1e-8)).astype(np.float32) * E
            for k in range(self.K):
                w = np.fft.irfft(np.conj(self._X[k]) * G)
                w[B:] = 0
                self._W[k] += np.fft.rfft(w).astype(np.complex64)
        self._lm = 0.98 * self._lm + 0.02 * pd
        self._la = 0.98 * self._la + 0.02 * float(np.mean(e * e))
        self.echo_db = 10 * np.log10(self._la / self._lm)
        return self._restecho(e, y, d, aktiv=True)

    def _restecho(self, e, y, d, aktiv):
        B = self.B
        self._res_e = np.concatenate((self._res_e[B:], e))
        self._res_y = np.concatenate((self._res_y[B:], y))
        self._res_d = np.concatenate((self._res_d[B:], d))
        Ee = np.fft.rfft(self._res_e * self._res_fenster)
        if aktiv:
            Ey = np.fft.rfft(self._res_y * self._res_fenster)
            Ed = np.fft.rfft(self._res_d * self._res_fenster)
            a = RES_GLAETTUNG
            self._s_yy = a * self._s_yy + (1 - a) * (np.abs(Ey) ** 2 + 1e-12)
            self._s_dd = a * self._s_dd + (1 - a) * (np.abs(Ed) ** 2 + 1e-12)
            self._s_yd = a * self._s_yd + (1 - a) * (Ey * np.conj(Ed))
            koh = np.abs(self._s_yd) ** 2 / (self._s_yy * self._s_dd)
            koh = koh * np.clip(RES_TOR * self._s_yy / self._s_dd, 0.0, 1.0)
            g = np.clip(1.0 - RES_UEBER * koh, RES_MIN, 1.0).astype(np.float32)
        else:
            g = np.ones(B + 1, dtype=np.float32)
        self._g = np.where(g < self._g, g, 0.6 * self._g + 0.4 * g).astype(np.float32)
        aus = np.fft.irfft(Ee * self._g).astype(np.float32) * self._res_fenster
        raus = self._res_ola + aus[:B]
        self._res_ola = aus[B:].copy()
        return raus
