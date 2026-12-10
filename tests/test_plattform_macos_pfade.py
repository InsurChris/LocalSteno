import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from plattform.pfade import lade
from plattform._weiche import aktuelle_plattform


def _nur_im_runner(bedarf):
    if os.environ.get('GITHUB_ACTIONS') != 'true' or aktuelle_plattform() != 'macos':
        raise unittest.SkipTest('nur im CI-Runner (braucht %s)' % bedarf)


class Pfade(unittest.TestCase):
    def test_pfade(self):
        heim = tempfile.mkdtemp()
        try:
            with patch.dict(os.environ, {'HOME': heim}):
                p = lade('macos')
                self.assertEqual(p.localappdata(), str(Path(heim) / 'Library' / 'Application Support'))
                self.assertEqual(p.appdata(), str(Path(heim) / 'Library' / 'Application Support'))
        finally:
            os.rmdir(heim)

    def test_standard_fallback_ohne_home(self):
        with patch.dict(os.environ, {}, clear=True):
            p = lade('macos')
            self.assertIsNone(p.localappdata())
            self.assertEqual(p.appdata('ersatz'), 'ersatz')

    def test_sperren_entsperren(self):
        _nur_im_runner('fcntl')
        p = lade('macos')
        with tempfile.TemporaryFile() as f:
            p.sperren(f.fileno(), 1)
            p.entsperren(f.fileno(), 1)


if __name__ == '__main__':
    unittest.main()
