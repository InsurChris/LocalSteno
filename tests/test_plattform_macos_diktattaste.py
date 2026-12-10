import os
import sys
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'diktat'))

from plattform.hotkey import lade

m = lade('macos').modul()
try:
    from pynput.keyboard import Key, KeyCode
except Exception:
    Key = KeyCode = None


class Folge:
    def __init__(self, mindest_ms=30):
        self.ereignisse = []
        self.t = m.Diktattaste(on_start=lambda: self.ereignisse.append('start'),
                               on_stop=lambda: self.ereignisse.append('stop'),
                               on_abbruch=lambda: self.ereignisse.append('abbruch'),
                               on_bestaetigt=lambda: self.ereignisse.append('bestaetigt'),
                               mindestdauer_ms=mindest_ms)

    def halten(self, key, s=0.1):
        self.t._on_press(key)
        time.sleep(s)
        self.t._on_release(key)


@unittest.skipIf(Key is None, 'pynput fehlt')
class Wahl(unittest.TestCase):
    def tearDown(self):
        Folge().t.taste_setzen('standard')

    def test_werte_gleich_auf_allen_plattformen(self):
        self.assertEqual(set(m.DIKTATTASTEN),
                         {'standard', 'rechte_alt', 'rechte_befehl', 'rechte_strg'})

    def test_standard_wie_bisher(self):
        f = Folge()
        self.assertEqual(f.t.wahl, 'standard')
        f.halten(Key.delete)
        f.halten(KeyCode.from_vk(65))
        self.assertEqual(f.ereignisse, ['start', 'bestaetigt', 'stop'] * 2)
        f.halten(Key.alt_r)
        self.assertEqual(len(f.ereignisse), 6)

    def test_rechte_alt(self):
        f = Folge()
        self.assertEqual(f.t.taste_setzen('rechte_alt'), 'rechte_alt')
        f.halten(Key.delete)
        self.assertEqual(f.ereignisse, [])
        f.halten(Key.alt_r)
        self.assertEqual(f.ereignisse, ['start', 'bestaetigt', 'stop'])
        f.halten(Key.alt)
        self.assertEqual(len(f.ereignisse), 3)

    def test_rechte_befehl_und_strg(self):
        for wert, key in (('rechte_befehl', Key.cmd_r), ('rechte_strg', Key.ctrl_r)):
            f = Folge()
            f.t.taste_setzen(wert)
            f.halten(key)
            self.assertEqual(f.ereignisse, ['start', 'bestaetigt', 'stop'], wert)

    def test_unbekannt_wird_standard(self):
        f = Folge()
        self.assertEqual(f.t.taste_setzen('quatsch'), 'standard')
        self.assertEqual(f.t.taste_setzen(None), 'standard')

    def test_kuerzel_mit_sondertaste_bricht_ab(self):
        f = Folge(mindest_ms=300)
        f.t.taste_setzen('rechte_alt')
        f.t._on_press(Key.alt_r)
        f.t._on_press(KeyCode.from_char('l'))
        f.t._on_release(KeyCode.from_char('l'))
        time.sleep(0.4)
        f.t._on_release(Key.alt_r)
        self.assertEqual(f.ereignisse, ['start', 'abbruch'])

    def test_taste_nach_bestaetigung_stoert_nicht(self):
        f = Folge()
        f.t.taste_setzen('rechte_alt')
        f.t._on_press(Key.alt_r)
        time.sleep(0.1)
        f.t._on_press(KeyCode.from_char('a'))
        f.t._on_release(Key.alt_r)
        self.assertEqual(f.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_wechsel_waehrend_diktat_beendet_es(self):
        f = Folge()
        f.t._on_press(Key.delete)
        time.sleep(0.1)
        f.t.taste_setzen('rechte_alt')
        self.assertEqual(f.ereignisse, ['start', 'bestaetigt', 'stop'])
        f.t._on_release(Key.delete)
        self.assertEqual(len(f.ereignisse), 3)

    def test_schlucken_folgt_der_wahl(self):
        q = types.SimpleNamespace(
            kCGEventKeyDown=10, kCGEventKeyUp=11, kCGKeyboardEventKeycode=9,
            CGEventGetIntegerValueField=lambda e, feld: 117)
        f = Folge()
        with patch.dict(sys.modules, {'Quartz': q}):
            self.assertIsNone(m._abfangen(10, 'E'))
            f.t.taste_setzen('rechte_alt')
            self.assertEqual(m._abfangen(10, 'E'), 'E')
            f.t.taste_setzen('standard')
            self.assertIsNone(m._abfangen(10, 'E'))


class Menue(unittest.TestCase):
    def test_menue_und_vorgabe(self):
        quelle = (ROOT / 'diktat' / 'diktat.py').read_text(encoding='utf-8')
        self.assertIn('"diktattaste": "standard"', quelle)
        self.assertIn('elif schluessel == "diktattaste":', quelle)
        ober = (ROOT / 'diktat' / 'diktat_oberflaeche.py').read_text(encoding='utf-8')
        self.assertIn("tasten_menue_bauen(einstellungen.addMenu(\"Diktattaste\")", ober)

    def test_namen(self):
        self.assertIn('fn + ⌫', m.diktattaste_name('standard'))
        self.assertIn('⌥', m.diktattaste_name('rechte_alt'))
        self.assertEqual(m.diktattaste_name('x'), m.diktattaste_name('standard'))


if __name__ == '__main__':
    unittest.main()
