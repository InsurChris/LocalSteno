import os
os.environ.setdefault('TRANSKRIPT_STARTWEICHE', '1')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import transkript_core as core
import transkript_gui as gui


class TestImportAtomar(unittest.TestCase):
    def test_import_fehler_erhaelt_vorhandenen_stand(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'Transkript_Datei_probe.md'
            target.write_text('Alter vollstaendiger Stand', encoding='utf-8')
            w = SimpleNamespace(out_dir=directory, model=object(), _model_key=('probe', 'cpu'),
                                _rechengeraet_wahl='cpu', _datei_gesamt=1,
                                bridge=MagicMock(), _summary_lines=[])
            def fail(model, source, **kwargs):
                Path(kwargs['out_path']).write_text('Unvollstaendiger Import', encoding='utf-8')
                raise OSError('synthetischer Dekodierfehler')
            with patch.object(core, 'source_content_sha256', return_value='a' * 64), \
                 patch.object(core, 'transcribe_file', side_effect=fail):
                gui.MainWindow._worker_file(w, 'probe.wav', 'probe', 'de', False, False, user_choice='REPLACE')
            self.assertEqual(target.read_text(encoding='utf-8'), 'Alter vollstaendiger Stand')
            self.assertEqual(list(Path(directory).iterdir()), [target])
            self.assertFalse(w.bridge.file_done.emit.call_args.args[0])

    def test_erfolgreicher_import_ersetzt_einmal(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'fertig.md'
            target.write_text('Alter Stand', encoding='utf-8')
            def complete(model, source, **kwargs):
                with open(kwargs['out_path'], 'a', encoding='utf-8') as stream:
                    stream.write('Neuer Stand')
                return [('00:00:00', 'Neuer Stand')]
            with patch.object(core, 'transcribe_file', side_effect=complete):
                result = core.transcribe_file_atomic(None, 'probe.wav', str(target), source_sha256='a' * 64)
            self.assertEqual(result, [('00:00:00', 'Neuer Stand')])
            self.assertIn('Neuer Stand', target.read_text(encoding='utf-8'))
            self.assertNotIn('Alter Stand', target.read_text(encoding='utf-8'))
            self.assertEqual(list(Path(directory).iterdir()), [target])


if __name__ == '__main__':
    unittest.main()
