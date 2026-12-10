import os
os.environ['TRANSKRIPT_STARTWEICHE']='1'
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest, types
from unittest.mock import patch, Mock
from plattform.gpu.linux import geraet
from plattform.rechenwerk.linux import load_model

class Rechenwerk(unittest.TestCase):
    def test_nemotron_helferpfad_und_cpu_sperre(self):
        from pathlib import Path
        from plattform.rechenwerk import lade
        helper=lade('linux').hilfsmodul()
        self.assertEqual(Path(helper.__file__),Path(__file__).resolve().parent.parent/'nemotron_session.py')
        with patch('plattform.gpu.linux.geraet',return_value=('cpu','int8')), patch.object(helper.os.path,'isfile',return_value=True):
            self.assertFalse(helper.nemotron_available())
            with self.assertRaisesRegex(RuntimeError,'CUDA'):
                helper.run_helper(b'',Mock())
    def test_cpu_cuda(self):
        for count, expected in [(0,('cpu','int8')),(1,('cuda','float16'))]:
            with patch.dict('sys.modules',{'ctranslate2':types.SimpleNamespace(get_cuda_device_count=lambda:count)}):
                self.assertEqual(geraet(),expected)
    def test_modell(self):
        factory=Mock()
        with patch.dict('sys.modules',{'faster_whisper':types.SimpleNamespace(WhisperModel=factory)}), \
             patch('modelle.lokaler_ordner',return_value=None):
            load_model('turbo',device='cpu')
        factory.assert_called_once_with('mobiuslabsgmbh/faster-whisper-large-v3-turbo',device='cpu',compute_type='int8')


    def test_keine_cuda_nutzertext(self):
        import io
        from contextlib import redirect_stderr
        from plattform.rechenwerk import lade
        helper=lade('linux').hilfsmodul(); out=io.StringIO()
        with patch('plattform.gpu.linux.geraet',return_value=('cpu','int8')), redirect_stderr(out):
            with self.assertRaises(RuntimeError): helper.run_helper(b'',Mock())
        for teil in ('Sprechertrennung ist ausgeschaltet','Aufnahme läuft weiter','CUDA-fähige','NeMo-Modell benötigt'): self.assertIn(teil,out.getvalue())
