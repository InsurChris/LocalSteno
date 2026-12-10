import queue
import threading
import unittest
from unittest.mock import MagicMock, patch
import transkript_core as core
import nemotron_session


class TestTranscriberAbschluss(unittest.TestCase):
    def worker(self):
        q = queue.Queue()
        q.put((1000, core.MIC_LABEL, None))
        q.put(None)
        worker = core.Transcriber(None, q, threading.Event(), 'de', threading.Lock(),
                                  out_path='synthetisch.md', diagnose_path='synthetisch.tsv', hotwords=None)
        worker._verarbeite = MagicMock()
        return worker

    def test_alle_handles_schliessen_trotz_protokoll_closefehler(self):
        worker = self.worker()
        worker.stimmvektor_path = 'synthetisch_stimme.tsv'
        protocol, diagnosis, voices = MagicMock(), MagicMock(), MagicMock()
        protocol.close.side_effect = OSError('synthetisch')
        with patch.object(core, 'open', side_effect=[protocol, diagnosis, voices], create=True), \
             patch.object(core.os.path, 'exists', return_value=False):
            try:
                worker.run()
            except OSError:
                pass
        diagnosis.close.assert_called_once()
        voices.close.assert_called_once()

    def test_diagnose_migrationsfehler_stoppt_keine_aussagen(self):
        worker = self.worker()
        protocol, previous = MagicMock(), MagicMock()
        previous.__enter__.return_value.read.return_value = 'synthetischer Altstand'
        with patch.object(core, 'open', side_effect=[protocol, previous], create=True), \
             patch.object(core.os.path, 'exists', return_value=True), \
             patch.object(core.os.path, 'getsize', return_value=1), \
             patch.object(nemotron_session, 'expand_diagnosis', return_value='synthetisch erweitert'), \
             patch.object(nemotron_session, 'write_text_transaction', side_effect=RuntimeError('synthetisch')):
            worker.run()
        worker._verarbeite.assert_called_once()
        protocol.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
