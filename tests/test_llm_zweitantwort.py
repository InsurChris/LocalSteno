import unittest
from unittest.mock import patch
import transkript_core as core


class TestLlmZweitantwort(unittest.TestCase):
    def generate(self, second):
        first = {'response': 'Synthetische Wiederholung', 'done_reason': 'length', 'prompt_eval_count': 10}
        with patch.object(core, '_ollama_raw', side_effect=[first, second]), \
             patch.object(core, 'wiederholungsschleife', return_value=0):
            return core._generate('Probe', 'http://synthetisch', 'probe', 100, 20, 1, kontext_pruefen=True)

    def test_zu_grosser_zweiter_prompt_wird_abgewiesen(self):
        with self.assertRaises(core.KontextUnterschaetzt):
            self.generate({'response': 'Synthetische Antwort', 'done_reason': 'stop', 'prompt_eval_count': 90})

    def test_ungueltiger_antworttyp_ergibt_typisierten_fehler(self):
        with self.assertRaises(core.SummaryError):
            self.generate({'response': 42, 'done_reason': 'stop'})


if __name__ == '__main__':
    unittest.main()
