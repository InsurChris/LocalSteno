import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import queue
import sys
import threading
import time
import types
import unittest
from unittest import mock

import numpy as np

import plattform.rechenwerk.macos as rechenwerk
import transkript_core as core


def _attrappe():
    aufrufe = []
    fake = types.ModuleType('mlx_whisper')
    fake.transcribe = lambda audio, **kw: aufrufe.append(kw) or {
        'segments': [{'text': ' Hallo', 'start': 0.0, 'end': 1.0}], 'language': 'de'}
    return fake, aufrufe


class MlxBrueckeVorschau(unittest.TestCase):
    def setUp(self):
        self.fake, self.aufrufe = _attrappe()
        p = mock.patch.dict(sys.modules, {'mlx_whisper': self.fake})
        p.start()
        self.addCleanup(p.stop)
        e = mock.patch.dict(os.environ, {}, clear=False)
        e.start()
        self.addCleanup(e.stop)
        os.environ.pop('TRANSKRIPT_VORSCHAU_SCHNELL', None)
        self.model = rechenwerk.MlxWhisperModel('turbo')

    def test_bruecke_kennt_vorschau(self):
        self.assertTrue(getattr(self.model, 'kennt_vorschau', False))

    def test_vorschau_temperatur_null_ohne_prompt(self):
        self.model.transcribe(np.ones(16000, dtype=np.float32), language='de',
                              beam_size=1, vad_filter=False,
                              condition_on_previous_text=False,
                              initial_prompt='Musterwerk, Nordstern, Lastenheft',
                              hotwords='Gothaer', vorschau=True)
        kw = self.aufrufe[-1]
        self.assertEqual(kw.get('temperature'), 0.0)
        self.assertIsInstance(kw.get('temperature'), float)
        self.assertNotIn('initial_prompt', kw)
        self.assertNotIn('hotwords', kw)
        self.assertIs(kw['condition_on_previous_text'], False)

    def test_endgueltige_transkription_unveraendert(self):
        self.model.transcribe(np.ones(16000, dtype=np.float32), language='de',
                              beam_size=5, vad_filter=False,
                              condition_on_previous_text=False,
                              initial_prompt='Musterwerk, Nordstern, Lastenheft')
        kw = self.aufrufe[-1]
        self.assertEqual(kw.get('initial_prompt'), 'Musterwerk, Nordstern, Lastenheft')
        self.assertNotIn('temperature', kw)

    def test_schalter_aus_gibt_vorher_verhalten(self):
        os.environ['TRANSKRIPT_VORSCHAU_SCHNELL'] = '0'
        self.assertFalse(self.model.vorschau_schnell())
        self.model.transcribe(np.ones(16000, dtype=np.float32), language='de',
                              beam_size=1, vad_filter=False,
                              condition_on_previous_text=False,
                              initial_prompt='Musterwerk', vorschau=True)
        kw = self.aufrufe[-1]
        self.assertEqual(kw.get('initial_prompt'), 'Musterwerk')
        self.assertNotIn('temperature', kw)


class _Modell:
    def __init__(self, dauer=0.0, kennt_vorschau=None):
        self.dauer = dauer
        self.aufrufe = []
        if kennt_vorschau is not None:
            self.kennt_vorschau = kennt_vorschau
            self.vorschau_schnell = lambda: True

    def transcribe(self, audio, **kw):
        self.aufrufe.append(kw)
        time.sleep(self.dauer)
        seg = types.SimpleNamespace(text='Hallo')
        return [seg], types.SimpleNamespace(language='de', language_probability=1.0)


def _lauf(modell, lock=None, sperre_halten=0.0, prompt='Musterwerk'):
    q = queue.Queue()
    lock = lock or threading.Lock()
    messungen, texte = [], []
    w = core.PartialWorker(modell, q, lock, 'de',
                           on_partial=lambda l, t: texte.append((l, t)),
                           initial_prompt=prompt,
                           on_messung=lambda *a: messungen.append(a))
    if sperre_halten:
        lock.acquire()
        threading.Timer(sperre_halten, lock.release).start()
    w.start()
    q.put((core.MIC_LABEL, np.zeros(16000, dtype=np.float32)))
    _warten(texte)
    q.put(None)
    w.join(5)
    return messungen, texte


def _warten(liste, frist=5.0):
    ende = time.monotonic() + frist
    while not liste and time.monotonic() < ende:
        time.sleep(0.005)


class PartialWorkerVorschau(unittest.TestCase):
    def test_mac_bruecke_bekommt_vorschau_schalter(self):
        m = _Modell(kennt_vorschau=True)
        _lauf(m)
        self.assertIs(m.aufrufe[-1].get('vorschau'), True)

    def test_windows_modell_ohne_schalter_unveraendert(self):
        m = _Modell()
        _lauf(m)
        kw = m.aufrufe[-1]
        self.assertNotIn('vorschau', kw)
        self.assertEqual(kw.get('initial_prompt'), 'Musterwerk')
        self.assertEqual(kw.get('beam_size'), 1)

    def test_dauer_und_wartezeit_in_millisekunden(self):
        m = _Modell(dauer=0.06)
        messungen, texte = _lauf(m, sperre_halten=0.08)
        self.assertEqual(texte, [(core.MIC_LABEL, 'Hallo')])
        self.assertEqual(len(messungen), 1)
        label, warte_ms, rechen_ms, modus = messungen[0]
        self.assertEqual(label, core.MIC_LABEL)
        self.assertIsInstance(warte_ms, int)
        self.assertIsInstance(rechen_ms, int)
        self.assertGreaterEqual(warte_ms, 60)
        self.assertGreaterEqual(rechen_ms, 50)
        self.assertLess(rechen_ms, 2000)
        self.assertEqual(modus, 'standard')

    def test_modus_schnell_an_der_mac_bruecke(self):
        messungen, _ = _lauf(_Modell(kennt_vorschau=True))
        self.assertEqual(messungen[0][3], 'schnell')

    def test_messfehler_stoert_vorschau_nicht(self):
        q = queue.Queue()
        texte = []

        def kaputt(*a):
            raise RuntimeError('Messung kaputt')
        w = core.PartialWorker(_Modell(), q, threading.Lock(), 'de',
                               on_partial=lambda l, t: texte.append(t),
                               on_messung=kaputt)
        w.start()
        q.put((core.MIC_LABEL, np.zeros(16000, dtype=np.float32)))
        _warten(texte)
        q.put(None)
        w.join(5)
        self.assertEqual(texte, ['Hallo'])


class SitzungVerdrahtung(unittest.TestCase):
    def test_sitzung_reicht_messung_an_vorschau(self):
        f = lambda *a: None
        s = core.TranscriptSession(_Modell(), 0, on_partial=lambda l, t: None,
                                   on_vorschau_messung=f)
        w = s._partial_worker_bauen()
        self.assertIs(w.on_messung, f)
        self.assertEqual(w.initial_prompt, s.initial_prompt)


class Laufprotokoll(unittest.TestCase):
    def test_vorschau_zeile_kompakt(self):
        import transkript_gui as gui
        zeilen = []
        with mock.patch.object(gui, 'lauf_notieren', zeilen.append):
            gui.vorschau_messung_notieren(core.MIC_LABEL, 12, 840, 'schnell')
        self.assertEqual(zeilen, ['VORSCHAU kanal=Ich warte_ms=12 rechen_ms=840 modus=schnell'])

    def test_oberflaeche_verdrahtet_messung(self):
        import inspect
        import transkript_gui as gui
        quelle = inspect.getsource(gui)
        self.assertIn('on_vorschau_messung=vorschau_messung_notieren', quelle)


if __name__ == '__main__':
    unittest.main()
