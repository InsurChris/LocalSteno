import os
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np

RATE = 48000
STUECK = 1024


def _buendel(rng, sekunden, pegel, an_aus):
    n = int(sekunden * RATE)
    x = rng.standard_normal(n).astype(np.float32) * pegel
    huelle = np.zeros(n, dtype=np.float32)
    pos = 0
    while pos < n:
        an = int(rng.uniform(*an_aus[0]) * RATE)
        aus = int(rng.uniform(*an_aus[1]) * RATE)
        huelle[pos:pos + an] = 1.0
        pos += an + aus
    return x * huelle


def _echo_von(ref):
    rng = np.random.default_rng(7)
    ir = (rng.standard_normal(400) * np.exp(-np.arange(400) / 60.0)).astype(np.float32)
    ir /= np.sqrt(np.sum(ir * ir))
    ir *= 0.4
    verzerrt = np.tanh(3.0 * ref) / 3.0
    echo = np.convolve(verzerrt, ir)[:len(ref)]
    return np.concatenate((np.zeros(1440, np.float32), echo[:-1440])).astype(np.float32)


def _durchlauf(ref, mic):
    from plattform.audio._echo import EchoKompensator, Referenz
    referenz = Referenz(RATE)
    komp = EchoKompensator(RATE, referenz)
    aus = []
    t0 = 500.0
    for i in range(0, len(mic), STUECK):
        t = t0 + (i + STUECK) / RATE
        referenz.schreibe(ref[i:i + STUECK], jetzt=t)
        aus.append(komp.verarbeite(mic[i:i + STUECK], t_ende=t))
    return np.concatenate(aus), komp


def _leistung(x):
    return float(np.mean(x.astype(np.float64) ** 2)) + 1e-20


def _verzoegerung(ein, aus):
    n = 1 << 17
    c = np.fft.irfft(np.fft.rfft(aus[:n], 2 * n) * np.conj(np.fft.rfft(ein[:n], 2 * n)))
    return int(np.argmax(c[:4096]))


class TestEchoKern(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(1)
        sek = 16
        n = sek * RATE
        ref = _buendel(rng, sek, 0.1, ((0.15, 0.4), (0.05, 0.2)))
        ref[12 * RATE:] = 0.0
        eigen = _buendel(np.random.default_rng(2), sek, 0.03, ((0.15, 0.4), (0.05, 0.3)))
        eigen[:12 * RATE] = 0.0
        cls.eigen = eigen
        cls.echo = _echo_von(ref)
        raum = np.random.default_rng(3).standard_normal(n).astype(np.float32) * 1e-4
        cls.mic = cls.echo + eigen + raum
        cls.aus, cls.komp = _durchlauf(ref, cls.mic)
        cls.ref = ref

    def test_melder_erkennt_echo(self):
        self.assertTrue(self.komp.echo_da)

    def test_echo_allein_wird_gedaempft(self):
        a, b = 6 * RATE, 12 * RATE
        daempfung = 10 * np.log10(_leistung(self.mic[a:b]) / _leistung(self.aus[a:b]))
        self.assertGreaterEqual(daempfung, 2.0, 'Daempfung %.1f dB' % daempfung)

    def test_eigene_rede_bleibt_in_der_lautstaerke(self):
        a, b = 13 * RATE, 16 * RATE
        verh = 10 * np.log10(_leistung(self.aus[a:b]) / _leistung(self.mic[a:b]))
        self.assertGreater(verh, -3.0, 'eigene Rede um %.1f dB leiser' % verh)
        self.assertLess(verh, 3.0)

    def test_eigene_rede_beim_doppelsprechen_bleibt(self):
        rng = np.random.default_rng(1)
        ref = _buendel(rng, 14, 0.1, ((0.15, 0.4), (0.05, 0.2)))
        eigen = _buendel(np.random.default_rng(2), 14, 0.03, ((0.15, 0.4), (0.05, 0.3)))
        eigen[:8 * RATE] = 0.0
        aus, _komp = _durchlauf(ref, _echo_von(ref) + eigen)
        a, b = 9 * RATE, 12 * RATE
        c = [np.dot(aus[a + j:b + j], eigen[a:b]) for j in range(0, 3000)]
        d = int(np.argmax(c))
        anteil = float(np.dot(aus[a + d:b + d], eigen[a:b]) / np.dot(eigen[a:b], eigen[a:b]))
        self.assertGreaterEqual(anteil, 0.5, 'eigene Rede nur zu %.2f erhalten' % anteil)

    def test_headset_ohne_echo_unveraendert(self):
        rng = np.random.default_rng(4)
        ref = _buendel(rng, 8, 0.1, ((0.15, 0.4), (0.05, 0.2)))
        mic = _buendel(np.random.default_rng(5), 8, 0.05, ((0.15, 0.4), (0.05, 0.3)))
        aus, komp = _durchlauf(ref, mic)
        self.assertFalse(komp.echo_da)
        d = _verzoegerung(mic, aus)
        self.assertLess(d, 2 * 512 + 64)
        a = mic[RATE:7 * RATE]
        b = aus[RATE + d:7 * RATE + d]
        korr = float(np.dot(a, b) / np.sqrt(np.dot(a, a) * np.dot(b, b)))
        self.assertGreater(korr, 0.999, 'Korrelation %.4f' % korr)


class _Sitzung:
    capture_failed = False

    def __init__(self, on_buffer):
        self.on_buffer = on_buffer

    def start(self):
        pass

    def stop(self):
        pass

    def close(self):
        pass


def _block(werte):
    return types.SimpleNamespace(
        data=np.asarray(werte, '<f4').tobytes(),
        format=types.SimpleNamespace(sample_type='float', bits_per_sample=32,
                                     sample_rate=RATE, num_channels=1))


class _Roh:
    def __init__(self, daten):
        self.daten = daten

    def read(self, n):
        return self.daten[:n * 4], False


class TestReferenzImMacZweig(unittest.TestCase):
    def setUp(self):
        catap = types.ModuleType('catap')
        catap.record_system_audio = lambda on_buffer, max_pending_buffers: _Sitzung(on_buffer)
        fixture = patch.dict(sys.modules, {'catap': catap})
        fixture.start()
        self.addCleanup(fixture.stop)
        from plattform.audio import macos
        self.macos = macos
        alt = dict(macos._ECHO)
        self.addCleanup(lambda: macos._ECHO.update(alt))
        macos._ECHO.update({'referenz': None, 'besitzer': None})
        umgebung = patch.dict(os.environ, {}, clear=False)
        umgebung.start()
        self.addCleanup(umgebung.stop)
        os.environ.pop('LOCALSTENO_ECHO', None)
        os.environ.pop('LOCALSTENO_ECHO_LOG', None)

    def test_referenz_geht_nach_dem_schliessen_auf_den_naechsten_tap_ueber(self):
        m = self.macos
        monitor = m._TapStream(RATE, 1, m.paFloat32)
        self.assertIs(m._ECHO['besitzer'], monitor)
        aufnahme = m._TapStream(RATE, 1, m.paFloat32)
        self.assertIs(m._ECHO['besitzer'], monitor)
        monitor.close()
        self.assertIsNone(m._ECHO['besitzer'])
        vorher = m._ECHO['referenz']._gesamt
        aufnahme._session.on_buffer(_block(np.full(480, 0.1)))
        self.assertIs(m._ECHO['besitzer'], aufnahme)
        self.assertEqual(m._ECHO['referenz']._gesamt, vorher + 480)

    def test_offener_besitzer_bleibt_besitzer(self):
        m = self.macos
        erster = m._TapStream(RATE, 1, m.paFloat32)
        zweiter = m._TapStream(RATE, 1, m.paFloat32)
        zweiter._session.on_buffer(_block(np.full(480, 0.1)))
        self.assertIs(m._ECHO['besitzer'], erster)

    def test_abschalten_mit_umgebungsvariable(self):
        m = self.macos
        os.environ['LOCALSTENO_ECHO'] = '0'
        tap = m._TapStream(RATE, 1, m.paFloat32)
        tap._session.on_buffer(_block(np.full(480, 0.1)))
        self.assertIsNone(m._ECHO['besitzer'])
        daten = np.full(480, 0.25, '<f4').tobytes()
        strom = m._Stream(_Roh(daten), echo=True, rate=RATE, channels=1, dtype='float32')
        self.assertEqual(strom.read(480), daten)

    def test_ohne_referenz_unveraendert(self):
        m = self.macos
        daten = np.full(480, 0.25, '<f4').tobytes()
        strom = m._Stream(_Roh(daten), echo=True, rate=RATE, channels=1, dtype='float32')
        self.assertEqual(strom.read(480), daten)

    def test_systemton_und_stereo_werden_nie_kompensiert(self):
        m = self.macos
        self.assertFalse(m._Stream(_Roh(b''), echo=False, rate=RATE)._echo)
        self.assertFalse(m._Stream(_Roh(b''), echo=True, rate=RATE, channels=2)._echo)

    def test_mit_referenz_wird_kompensiert_und_nichts_geschrieben(self):
        m = self.macos
        tap = m._TapStream(RATE, 1, m.paFloat32)
        rng = np.random.default_rng(9)
        geschrieben = []

        def wache(ereignis, argumente):
            if ereignis == 'open' and len(argumente) > 1 and isinstance(argumente[1], str) \
                    and any(z in argumente[1] for z in 'wax+'):
                geschrieben.append(argumente[0])
        sys.addaudithook(wache)
        wache.scharf = True
        roh = _Roh(b'')
        strom = m._Stream(roh, echo=True, rate=RATE, channels=1, dtype='float32')
        laenge = 0
        for _ in range(20):
            ton = (rng.standard_normal(480) * 0.05).astype('<f4')
            tap._session.on_buffer(_block(ton))
            roh.daten = ton.tobytes()
            aus = strom.read(480)
            laenge += len(aus)
        self.assertEqual(laenge, 20 * 480 * 4)
        self.assertIsNotNone(strom._kompensator)
        self.assertTrue(strom._echo)
        self.assertEqual([g for g in geschrieben if 'wache' not in str(g)], [])


if __name__ == '__main__':
    unittest.main()
