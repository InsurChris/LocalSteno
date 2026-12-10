import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from unittest.mock import patch
from pathlib import Path
from plattform.pfade import lade

class Pfade(unittest.TestCase):
    def test_xdg(self):
        with patch.dict(os.environ, {'XDG_DATA_HOME': str(Path.cwd()), 'XDG_CONFIG_HOME': 'relativ', 'XDG_CACHE_HOME': ''}):
            p = lade('linux')
            self.assertEqual(p.localappdata(), str(Path.cwd()))
            self.assertEqual(p.appdata(), str(Path.home()/'.config'))
            self.assertEqual(p.cache(), str(Path.home()/'.cache'))
