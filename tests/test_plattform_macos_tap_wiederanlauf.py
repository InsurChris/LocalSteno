import sys
import types
import unittest
from unittest.mock import patch

import numpy as np


class _Sitzung:
    capture_failed = False

    def __init__(self, on_buffer):
        self.on_buffer = on_buffer
        self.gestartet = False
        self.geschlossen = False

    def start(self):
        self.gestartet = True

    def stop(self):
        pass

    def close(self):
        self.geschlossen = True


def _stille():
    return types.SimpleNamespace(
        data=np.zeros(320, '<f4').tobytes(),
        format=types.SimpleNamespace(sample_type='float', bits_per_sample=32,
                                     sample_rate=16000, num_channels=1))


class _Uhr:
    def __init__(self):
        self.jetzt = 1000.0

    def monotonic(self):
        return self.jetzt


class TestStummerTapImLeerlauf(unittest.TestCase):
    def setUp(self):
        self.sitzungen = []
        catap = types.ModuleType('catap')

        def record_system_audio(on_buffer, max_pending_buffers):
            s = _Sitzung(on_buffer)
            self.sitzungen.append(s)
            return s
        catap.record_system_audio = record_system_audio
        fixture = patch.dict(sys.modules, {'catap': catap})
        fixture.start()
        self.addCleanup(fixture.stop)
        from plattform.audio import macos
        self.macos = macos
        self.uhr = _Uhr()
        uhr = patch.object(macos, 'time', self.uhr)
        uhr.start()
        self.addCleanup(uhr.stop)
        self.strom = macos._TapStream(16000, 1, macos.paFloat32)

    def _leerlauf(self, sekunden):
        for _ in range(int(sekunden)):
            self.uhr.jetzt += 1.0
            self.strom._session.on_buffer(_stille())
            self.strom._tap_auffrischen()

    def test_zehn_minuten_stille_oeffnen_keine_taps_ohne_ende(self):
        self._leerlauf(600)
        hoechstens = 1 + int(self.macos._TAP_ERSTER_BLOCK_S
                             // self.macos._TAP_NEUAUFBAU_S) + 1
        self.assertLessEqual(
            len(self.sitzungen), hoechstens,
            'stummer Tap wurde %d-mal geoeffnet (jedes Mal eine Freigabe-Anfrage)'
            % len(self.sitzungen))

    def test_nach_dem_dialogfenster_kein_neuaufbau_mehr(self):
        self._leerlauf(int(self.macos._TAP_ERSTER_BLOCK_S) + 5)
        vorher = len(self.sitzungen)
        self._leerlauf(120)
        self.assertEqual(len(self.sitzungen), vorher)

    def test_im_dialogfenster_bleibt_der_neuaufbau_aus_r4(self):
        self._leerlauf(self.macos._TAP_NEUAUFBAU_S * 3 + 1)
        self.assertGreaterEqual(len(self.sitzungen), 3)

    def test_abgerissener_tap_wird_weiter_erkannt(self):
        self.strom._session.on_buffer(_stille())
        self.strom.read(320)
        self.uhr.jetzt += self.macos._TAP_ERSTER_BLOCK_S + 10
        echte_uhr = __import__('time').monotonic
        start = echte_uhr()

        def laeuft():
            return self.uhr.jetzt + (echte_uhr() - start) * 10
        self.uhr.monotonic = laeuft
        with patch.object(self.macos, '_hinweis'):
            with self.assertRaisesRegex(OSError, 'Process-Tap-Aufnahme unterbrochen'):
                self.strom.read(320)


if __name__ == '__main__':
    unittest.main()
