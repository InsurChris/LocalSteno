import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
import queue
import threading
import unittest
from unittest.mock import MagicMock, patch
import numpy as np
import transkript_core as core


class TestCapturePolling(unittest.TestCase):
    def source(self):
        pa = MagicMock()
        pa.get_device_info_by_index.return_value = {'defaultSampleRate': 16000, 'maxInputChannels': 1, 'name': 'RAM'}
        source = core.SourceCapture(pa, 0, core.LOOPBACK_LABEL, queue.Queue(), threading.Event())
        return source, pa

    def test_teilblock_liest_nur_tatsaechlich_verfuegbare_frames(self):
        source, _ = self.source(); source._lese_polling = True
        stream = MagicMock(); stream.get_read_available.return_value = 50
        stream.read.side_effect = lambda n, **kw: np.zeros(n, dtype='<f4').tobytes()
        with patch.object(core.time, 'monotonic', side_effect=[0.0, core.LESE_TEILBLOCK_SEK + .01]):
            raw = source._lies_block(stream, 800)
        stream.read.assert_called_once_with(50, exception_on_overflow=False)
        self.assertEqual(len(raw), 50 * 4)

    def test_voller_block_bleibt_vollstaendig(self):
        source, _ = self.source(); source._lese_polling = True
        stream = MagicMock(); stream.get_read_available.return_value = 800
        source._lies_block(stream, 800)
        stream.read.assert_called_once_with(800, exception_on_overflow=False)

    def test_null_frames_und_stopp_rufen_read_nicht_auf(self):
        source, _ = self.source(); source._lese_polling = True; source.stop_event.set()
        stream = MagicMock(); stream.get_read_available.return_value = 0
        self.assertIsNone(source._lies_block(stream, 800))
        stream.read.assert_not_called()

    def test_loopback_ohne_daten_bleibt_beim_stoppen_nicht_in_read(self):
        source, pa = self.source(); stream = MagicMock(); pa.open.return_value = stream
        def available():
            source.stop_event.set()
            return 0
        stream.get_read_available.side_effect = available
        stream.read.side_effect = OSError('soll bei null Frames nicht aufgerufen werden')
        source._nach_lesefehler = MagicMock(return_value=None)
        source.run()
        stream.read.assert_not_called()
        stream.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
