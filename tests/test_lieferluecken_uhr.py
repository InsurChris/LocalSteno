import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
import queue
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np
import transkript_core as core


def run_clocks(physical_gap, wall_jump):
    stop = threading.Event()
    class Stream:
        pos = 0
        mono = 0.0
        def get_read_available(self): return 800
        def read(self, n, **kw):
            if self.pos >= 6:
                stop.set(); return b''
            if self.pos == 2:
                self.mono += physical_gap
            self.mono += n / 16000
            self.pos += 1
            return np.zeros(n, dtype='<f4').tobytes()
        def stop_stream(self): pass
        def close(self): pass
    stream = Stream()
    class Pa:
        def get_device_info_by_index(self, index):
            return {'defaultSampleRate': 16000, 'maxInputChannels': 1, 'name': 'RAM'}
        def open(self, **kw): return stream
    notices = []
    with patch.object(core.time, 'time', side_effect=lambda: 1000 + stream.mono + (wall_jump if stream.pos >= 3 else 0)), \
         patch.object(core.time, 'monotonic', side_effect=lambda: stream.mono):
        source = core.SourceCapture(Pa(), 0, core.LOOPBACK_LABEL, queue.Queue(), stop,
                                    on_lieferluecke=lambda *a: notices.append(a))
        source.vad = SimpleNamespace(is_speech=lambda *a: False)
        source.run()
    return notices


class TestLieferlueckenUhr(unittest.TestCase):
    def test_uhrkorrektur_ist_keine_lieferluecke(self):
        self.assertEqual(run_clocks(0, 5), [])

    def test_rueckwaertskorrektur_verdeckt_keine_physische_luecke(self):
        notices = run_clocks(2, -2)
        self.assertEqual(len(notices), 1)
        self.assertAlmostEqual(notices[0][2], 2.0)

    def test_echte_luecke_und_lueckenloser_lauf_bleiben_unterschieden(self):
        self.assertEqual(len(run_clocks(2, 0)), 1)
        self.assertEqual(run_clocks(0, 0), [])


if __name__ == '__main__':
    unittest.main()
