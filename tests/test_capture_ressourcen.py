import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
import queue
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import wave
import numpy as np
import transkript_core as core


class TestCaptureRessourcen(unittest.TestCase):
    def run_source(self, wav=None, anchor=None, stop_error=False):
        stream = MagicMock()
        if stop_error:
            stream.stop_stream.side_effect = OSError('synthetisch')
        pa = MagicMock()
        pa.get_device_info_by_index.return_value = {'defaultSampleRate': 16000, 'maxInputChannels': 1, 'name': 'RAM'}
        pa.open.return_value = stream
        notices = []
        source = core.SourceCapture(pa, 0, core.LOOPBACK_LABEL, queue.Queue(), threading.Event(),
                                    wav_path='synthetisch.wav' if wav is not None else None,
                                    on_error=lambda *a: notices.append(a))
        source.vad = SimpleNamespace(is_speech=lambda *a: False)
        source._lies_block = MagicMock(side_effect=[np.full(800, .1, dtype='<f4').tobytes(), None])
        with patch.object(wave, 'open', return_value=wav), \
             patch.object(core, 'open', return_value=anchor, create=True):
            source.run()
        return stream, notices

    def test_stopfehler_verhindert_stream_close_nicht(self):
        stream, _ = self.run_source(stop_error=True)
        stream.close.assert_called_once_with()

    def test_wav_headerfehler_verliert_dateibesitz_nicht(self):
        wav = MagicMock(); wav.setnchannels.side_effect = OSError('synthetisch')
        self.run_source(wav=wav)
        wav.close.assert_called_once_with()

    def test_wav_schreibfehler_verliert_dateibesitz_nicht(self):
        wav, anchor = MagicMock(), MagicMock()
        wav.writeframes.side_effect = OSError('synthetisch')
        self.run_source(wav=wav, anchor=anchor)
        wav.close.assert_called_once_with()
        anchor.close.assert_called_once_with()

    def test_anker_headerfehler_verliert_dateibesitz_nicht(self):
        wav, anchor = MagicMock(), MagicMock()
        anchor.write.side_effect = OSError('synthetisch')
        self.run_source(wav=wav, anchor=anchor)
        wav.close.assert_called_once_with()
        anchor.close.assert_called_once_with()

    def test_anker_zeilenfehler_verliert_dateibesitz_nicht(self):
        wav, anchor = MagicMock(), MagicMock()
        anchor.write.side_effect = [None, OSError('synthetisch')]
        self.run_source(wav=wav, anchor=anchor)
        wav.close.assert_called_once_with()
        anchor.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
