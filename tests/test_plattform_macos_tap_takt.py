import os
import sys
import types
import unittest
from unittest.mock import patch

import numpy

os.environ.setdefault("TRANSKRIPT_STARTWEICHE", "1")


class _Sitzung:
    def __init__(self, on_buffer):
        self.on_buffer = on_buffer
        self.capture_failed = False
        self.gestoppt = self.geschlossen = False
        self.gestartet = False

    def start(self):
        self.gestartet = True

    def stop(self):
        self.gestoppt = True

    def close(self):
        self.geschlossen = True


class _Puffer:
    def __init__(self, wert):
        import numpy as np
        self.data = np.full(8, wert, dtype="<f4").tobytes()
        self.format = types.SimpleNamespace(sample_type="float", bits_per_sample=32,
                                            num_channels=1, sample_rate=16000)


class TestBestaetigenVorStopp(unittest.TestCase):
    def test_loslassen_ueberholt_die_bestaetigung_nicht(self):
        import threading
        import time
        from plattform.hotkey.macos import Diktattaste
        folge = []

        def bestaetigt():
            time.sleep(0.1)
            folge.append("bestaetigt")
        t = Diktattaste(on_start=lambda: None, on_stop=lambda: folge.append("stop"),
                        on_bestaetigt=bestaetigt, mindestdauer_ms=20)
        t._toggle()
        time.sleep(0.05)
        t._toggle()
        for f in threading.enumerate():
            if f is not threading.current_thread() and isinstance(f, threading.Timer):
                f.join(1)
        self.assertEqual(folge, ["bestaetigt", "stop"])

    def taste(self, folge, dauer=0.4):
        import time
        from plattform.hotkey.macos import Diktattaste

        def bestaetigt():
            time.sleep(dauer)
            folge.append("bestaetigt")
        t = Diktattaste(on_start=lambda: folge.append("start"),
                        on_stop=lambda: folge.append("stop"),
                        on_abbruch=lambda: folge.append("abbruch"),
                        on_bestaetigt=bestaetigt, mindestdauer_ms=20)
        t._ist_taste = lambda key: True
        return t

    def warten(self):
        import threading
        for f in threading.enumerate():
            if f is not threading.current_thread() and isinstance(f, threading.Timer):
                f.join(2)

    def test_rueckruf_wartet_nicht_auf_die_bestaetigung(self):
        import time
        folge = []
        t = self.taste(folge)
        t._on_press("x")
        time.sleep(0.1)
        anfang = time.monotonic()
        t._on_release("x")
        self.assertLess(time.monotonic() - anfang, 0.1, "der Tap darf nicht haengen")
        self.warten()
        self.assertEqual(folge, ["start", "bestaetigt", "stop"])

    def test_tipper_waehrend_der_bestaetigung_laesst_nichts_offen(self):
        import time
        folge = []
        t = self.taste(folge)
        t._on_press("x")
        time.sleep(0.1)
        t._on_release("x")
        t._on_press("x")
        t._on_release("x")
        self.warten()
        self.assertFalse(t._active, "Mikrofon offen ohne gehaltene Taste")
        self.assertEqual(folge, ["start", "bestaetigt", "stop", "start", "abbruch"])

    def test_wiederholung_zaehlt_nicht_als_zweiter_druck(self):
        folge = []
        t = self.taste(folge, dauer=0.0)
        t._on_press("x")
        t._on_press("x")
        t._on_release("x")
        self.warten()
        self.assertFalse(t._active)
        self.assertEqual(folge.count("start"), 1)

    def test_stopp_verwirft_wartende_ereignisse(self):
        import time
        folge = []
        t = self.taste(folge)
        t._on_press("x")
        time.sleep(0.1)
        t._on_release("x")
        t._on_press("x")
        t.stop()
        self.warten()
        self.assertFalse(t._active, "nach dem Abmelden darf nichts mehr offen sein")
        self.assertEqual(folge, ["start", "bestaetigt", "abbruch"])


class TestSchlangeAufJedemRueckweg(unittest.TestCase):

    def taste(self, folge, bestaetigt=None):
        from plattform.hotkey.macos import Diktattaste
        t = Diktattaste(on_start=lambda: folge.append("start"),
                        on_stop=lambda: folge.append("stop"),
                        on_bestaetigt=bestaetigt, mindestdauer_ms=20)
        t._zeitgeber_starten = lambda nr: None
        return t

    def gedrueckt(self, t):
        import time
        t._active, t._druck_nr, t._bestaetigt = True, 2, False
        t._gedrueckt_seit = time.monotonic()
        t.mindestdauer_ms = 10_000

    def test_veralteter_zeitgeber_arbeitet_ab(self):
        folge = []
        t = self.taste(folge, bestaetigt=lambda: folge.append("bestaetigt"))
        self.gedrueckt(t)
        t._ereignisse.append(False)
        t._bestaetigen(1)
        self.assertFalse(t._active, "Mikrofon offen ohne gehaltene Taste")
        self.assertEqual(list(t._ereignisse), [])
        self.assertEqual(folge, ["stop"])

    def test_wirft_die_bestaetigung_endet_das_loslassen_trotzdem(self):
        folge = []
        t = self.taste(folge)

        def wirft():
            t._ereignisse.append(False)
            raise OSError("Mikrofon nicht verfuegbar")
        t.on_bestaetigt = wirft
        self.gedrueckt(t)
        with self.assertRaises(OSError):
            t._bestaetigen(2)
        self.assertFalse(t._active, "Mikrofon offen ohne gehaltene Taste")
        self.assertEqual(folge, ["stop"])

    def test_wirft_ein_rueckruf_laufen_die_uebrigen_ereignisse(self):
        import contextlib
        import io
        folge = []
        t = self.taste(folge)

        def stop_wirft():
            folge.append("stop")
            if folge.count("stop") == 1:
                raise RuntimeError("on_stop")
        t.on_stop = stop_wirft
        t._active = True
        t._ereignisse.extend([False, True, False])
        with contextlib.redirect_stderr(io.StringIO()) as fehler:
            t._abarbeiten()
        self.assertFalse(t._active)
        self.assertEqual(list(t._ereignisse), [])
        self.assertEqual(folge, ["stop", "start", "stop"])
        self.assertIn("Rueckruf gescheitert", fehler.getvalue())


class TestGeraetename(unittest.TestCase):
    def test_warnung_nennt_das_geraet_der_plattform(self):
        import os as _os
        pfad = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "transkript_gui.py")
        with open(pfad, encoding="utf-8") as f:
            quelle = f.read()
        self.assertIn('f"⚠ {core.GERAET_SCHNELL_NAME} nicht verfügbar', quelle)
        self.assertNotIn('"⚠ Grafikkarte nicht verfügbar', quelle)


class TestTapNeuAufbau(unittest.TestCase):
    def setUp(self):
        self.sitzungen = []
        catap = types.ModuleType("catap")

        def record_system_audio(on_buffer, max_pending_buffers):
            s = _Sitzung(on_buffer)
            self.sitzungen.append(s)
            return s
        catap.record_system_audio = record_system_audio
        fixture = patch.dict(sys.modules, {"catap": catap})
        fixture.start()
        self.addCleanup(fixture.stop)
        from plattform.audio import macos
        self.macos = macos
        self.strom = macos._TapStream(16000, 1, macos.paFloat32)

    def test_stummer_tap_wird_im_takt_neu_geoeffnet(self):
        self.strom._geoeffnet_um -= self.macos._TAP_NEUAUFBAU_S + 1
        self.assertTrue(self.strom._tap_auffrischen())
        self.assertEqual(len(self.sitzungen), 2)
        self.assertTrue(self.sitzungen[0].geschlossen)
        self.assertTrue(self.sitzungen[1].gestartet)
        self.assertIs(self.strom._session, self.sitzungen[1])

    def test_tap_ganz_ohne_block_wird_neu_geoeffnet(self):
        with patch.object(self.macos, "_TAP_ERSTER_BLOCK_S", 0.3), \
                patch.object(self.macos, "_TAP_NEUAUFBAU_S", 0.05), \
                patch.object(self.macos, "_hinweis"):
            with self.assertRaises(OSError):
                self.strom.read(2)
        self.assertGreater(len(self.sitzungen), 1)

    def test_vor_dem_takt_bleibt_er(self):
        self.assertFalse(self.strom._tap_auffrischen())
        self.assertEqual(len(self.sitzungen), 1)

    def test_nach_dem_ersten_ton_nie_wieder(self):
        self.strom._buffer(_Puffer(0.5))
        self.strom._geoeffnet_um -= 100
        self.assertFalse(self.strom._tap_auffrischen())

    def test_nullen_zaehlen_nicht_als_ton(self):
        self.strom._buffer(_Puffer(0.0))
        self.assertFalse(self.strom._ton_gesehen)

    def test_scheitert_der_neue_bleibt_der_alte(self):
        self.strom._geoeffnet_um -= 100
        sys.modules["catap"].record_system_audio = lambda **kw: (_ for _ in ()).throw(OSError("x"))
        self.assertFalse(self.strom._tap_auffrischen())
        self.assertIs(self.strom._session, self.sitzungen[0])
        self.assertFalse(self.sitzungen[0].geschlossen)


if __name__ == "__main__":
    unittest.main()
