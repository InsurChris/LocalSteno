import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from plattform.autostart import lade

class Autostart(unittest.TestCase):
    def test_an_aus(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('RUNNER_TEMP') or None) as td, patch.dict(os.environ, {'XDG_CONFIG_HOME': td}):
            m = lade('linux').modul()
            self.assertFalse(m.autostart_aktiv())
            self.assertTrue(m.autostart_setzen(True))
            text = (Path(td)/'autostart/io.github.localsteno.Diktat.desktop').read_text()
            self.assertIn('Terminal=false', text)
            self.assertIn('--diktat', text)
            self.assertFalse(m.autostart_setzen(False))
    def test_noop(self):
        self.assertIsNone(lade('linux').binde('app_id_setzen', {})())
