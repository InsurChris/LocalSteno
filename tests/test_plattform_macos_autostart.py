import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import pathlib
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from plattform.autostart import lade
from plattform._weiche import aktuelle_plattform


def _nur_im_runner(bedarf):
    if os.environ.get('GITHUB_ACTIONS') != 'true' or aktuelle_plattform() != 'macos':
        raise unittest.SkipTest('nur im CI-Runner (braucht %s)' % bedarf)


class Autostart(unittest.TestCase):
    def test_ordner(self):
        heim = tempfile.mkdtemp()
        try:
            with patch.dict(os.environ, {'HOME': heim}):
                m = lade('macos').modul()
                self.assertEqual(m.autostart_ordner(),
                                 str(Path(heim) / 'Library' / 'LaunchAgents'))
        finally:
            os.rmdir(heim)

    def test_an_aus(self):
        with tempfile.TemporaryDirectory() as heim, patch.dict(os.environ, {'HOME': heim}):
            m = lade('macos').modul()
            self.assertFalse(m.autostart_aktiv())
            self.assertTrue(m.autostart_setzen(True))
            text = (Path(heim) / 'Library' / 'LaunchAgents'
                    / 'io.github.localsteno.diktat.plist').read_text()
            self.assertIn('RunAtLoad', text)
            self.assertIn('io.github.localsteno.diktat', text)
            self.assertTrue(m.autostart_aktiv())
            self.assertFalse(m.autostart_setzen(False))
            self.assertFalse(m.autostart_aktiv())

    def test_einzige_instanz(self):
        _nur_im_runner('fcntl')
        with tempfile.TemporaryDirectory() as heim, patch.dict(os.environ, {'HOME': heim}):
            m = lade('macos').modul()
            name = 'test-' + uuid.uuid4().hex
            self.assertTrue(m.einzige_instanz(name))
            self.assertFalse(m.einzige_instanz(name))

    def test_noop(self):
        m = lade('macos')
        self.assertIsNone(m.binde('app_id_setzen', {})())
        self.assertIsNone(m.binde('dpi_vorbereiten', {})())

    def test_ollama_bereitmachen_text(self):
        m = lade('macos').modul()
        status = []
        self.assertFalse(m.ollama_bereitmachen(on_status=lambda t: status.append(t)))
        self.assertTrue(status)
        self.assertIn('KI-Zusammenfassung', status[0])
        self.assertIn('Ollama', status[0])

    def test_launchagent_zeigt_auf_buendel(self):
        import plistlib
        import sys
        m = lade('macos').modul()
        for name in ('Diktat', 'Transkription'):
            with self.subTest(app=name), tempfile.TemporaryDirectory() as heim, \
                    patch.dict(os.environ, {'HOME': heim}), \
                    patch.object(sys, 'frozen', True, create=True), \
                    patch.object(sys, 'executable',
                                 '/Applications/Groß & Klein/' + name + '.app/Contents/MacOS/' + name):
                m.autostart_setzen(True)
                plist = plistlib.loads(m._autostart_datei().read_bytes())
                self.assertEqual(plist['ProgramArguments'], [sys.executable])
                self.assertTrue(plist['RunAtLoad'])

    def test_launchagent_quellbetrieb_mit_und_ohne_gebautes_buendel(self):
        import plistlib
        import sys
        m = lade('macos').modul()
        with tempfile.TemporaryDirectory() as heim, \
                patch.dict(os.environ, {'HOME': heim}), \
                patch.object(sys, 'frozen', False, create=True):
            basis = Path(heim) / 'source'
            with patch.object(m, '__file__', str(basis / 'plattform/autostart/macos.py')):
                m.autostart_setzen(True)
                args = plistlib.loads(m._autostart_datei().read_bytes())['ProgramArguments']
                self.assertEqual(args, [str(Path(m._heim_pfad()) / 'LocalSteno/venv/bin/python'),
                                        str((basis / 'diktat/diktat.py').resolve())])
                app = basis / 'packaging/macos/dist/Diktat.app/Contents/MacOS/Diktat'
                app.parent.mkdir(parents=True)
                app.write_bytes(b'APP-ATTRAPPE')
                m.autostart_setzen(True)
                self.assertEqual(plistlib.loads(m._autostart_datei().read_bytes())['ProgramArguments'],
                                 [str(app.resolve())])


if __name__ == '__main__':
    unittest.main()
