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
import sprache  # noqa: E402

from plattform.hotkey import lade

m = lade('macos').modul()
try:
    from pynput.keyboard import Key, KeyCode
except Exception:
    Key = KeyCode = None


def taste(mindest_ms=30):
    folge = []
    t = m.Diktattaste(on_start=lambda: folge.append('start'),
                      on_stop=lambda: folge.append('stop'),
                      on_abbruch=lambda: folge.append('abbruch'),
                      on_bestaetigt=lambda: folge.append('bestaetigt'),
                      mindestdauer_ms=mindest_ms)
    return t, folge


def halten(t, key, s=0.1):
    t._on_press(key)
    time.sleep(s)
    t._on_release(key)


class Werte(unittest.TestCase):
    def test_frei_lesen(self):
        self.assertEqual(m.freie_nummer('frei:96'), 96)
        self.assertEqual(m.freie_nummer(' FREI:0 '), 0)
        for falsch in ('frei:', 'frei:x', 'frei:500', 'standard', None):
            self.assertIsNone(m.freie_nummer(falsch), falsch)
        self.assertEqual(m.freier_wert(61), 'frei:61')

    def test_namen(self):
        self.assertEqual(m.diktattaste_name('frei:96'), 'F5')
        self.assertEqual(m.diktattaste_name('frei:12', 'q'), 'Taste „Q“')
        self.assertEqual(m.diktattaste_name('frei:93'), 'Taste Nr. 93')
        self.assertIn('fn + ⌫', m.diktattaste_name('standard'))


@unittest.skipIf(Key is None, 'pynput fehlt')
class FreieTaste(unittest.TestCase):
    def tearDown(self):
        taste()[0].taste_setzen('standard')

    def test_f5(self):
        t, folge = taste()
        self.assertEqual(t.taste_setzen('frei:96'), 'frei:96')
        halten(t, Key.delete)
        self.assertEqual(folge, [])
        halten(t, Key.f5)
        self.assertEqual(folge, ['start', 'bestaetigt', 'stop'])

    def test_buchstabe_per_nummer(self):
        t, folge = taste()
        t.taste_setzen('frei:12')
        halten(t, KeyCode.from_vk(12))
        self.assertEqual(folge, ['start', 'bestaetigt', 'stop'])

    def test_freie_sondertaste_mit_kuerzelabbruch(self):
        t, folge = taste(mindest_ms=300)
        t.taste_setzen('frei:58')
        t._on_press(Key.alt)
        t._on_press(KeyCode.from_char('l'))
        time.sleep(0.4)
        t._on_release(Key.alt)
        self.assertEqual(folge, ['start', 'abbruch'])

    def test_schlucken_folgt_freier_taste(self):
        def lauf(nummer):
            q = types.SimpleNamespace(
                kCGEventKeyDown=10, kCGEventKeyUp=11, kCGKeyboardEventKeycode=9,
                CGEventGetIntegerValueField=lambda e, feld: nummer)
            with patch.dict(sys.modules, {'Quartz': q}):
                return m._abfangen(10, 'E')
        t, _ = taste()
        t.taste_setzen('frei:96')
        self.assertIsNone(lauf(96))
        self.assertEqual(lauf(117), 'E')
        t.taste_setzen('frei:61')
        self.assertEqual(lauf(61), 'E')

    def test_pausiert_startet_nichts(self):
        t, folge = taste()
        t.pausiert = True
        halten(t, Key.delete)
        self.assertEqual(folge, [])
        t.pausiert = False
        halten(t, Key.delete)
        self.assertEqual(folge, ['start', 'bestaetigt', 'stop'])


class Oberflaeche(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        import diktat_oberflaeche as o
        cls.o = o

    def diktat(self, wert='standard'):
        d = types.SimpleNamespace(cfg={'diktattaste': wert}, gesetzt=[], taste=None)
        d.einstellung_setzen = lambda k, w: (d.gesetzt.append((k, w)), d.cfg.__setitem__(k, w))
        return d

    def test_dialog_merkt_und_warnt(self):
        dlg = self.o.TasteFestlegenDialog(m)
        dlg.taste_merken(96)
        self.assertIn('F5', dlg.gewaehlt.text())
        self.assertNotIn('⚠', dlg.gewaehlt.text())
        dlg.taste_merken(49, ' ')
        self.assertIn('⚠', dlg.gewaehlt.text())
        dlg.taste_merken(12, 'q')
        self.assertIn('⚠', dlg.gewaehlt.text())
        self.assertEqual(dlg.ok.text(), sprache.tr('Trotzdem übernehmen'))

    def test_festlegen_setzt_und_pausiert(self):
        from PySide6.QtWidgets import QDialog
        d = self.diktat()
        d.taste = types.SimpleNamespace(pausiert=False)
        beobachtet = []

        class Attrappe:
            nummer, zeichen = 96, ''
            def show(self): pass
            def raise_(self): pass
            def activateWindow(self): pass
            def exec(self):
                beobachtet.append(d.taste.pausiert)
                return QDialog.Accepted
        wert = self.o.eigene_taste_festlegen(d, dialog=Attrappe())
        self.assertEqual(wert, 'frei:96')
        self.assertEqual(d.gesetzt, [('diktattaste', 'frei:96')])
        self.assertEqual(beobachtet, [True])
        self.assertFalse(d.taste.pausiert)

    def test_abbrechen_setzt_nichts(self):
        from PySide6.QtWidgets import QDialog
        d = self.diktat()

        class Attrappe:
            nummer, zeichen = None, ''
            def show(self): pass
            def raise_(self): pass
            def activateWindow(self): pass
            def exec(self): return QDialog.Rejected
        self.assertIsNone(self.o.eigene_taste_festlegen(d, dialog=Attrappe()))
        self.assertEqual(d.gesetzt, [])

    def test_menue_zeigt_eigene_taste(self):
        from PySide6.QtWidgets import QMenu
        d = self.diktat('frei:96')
        unter = QMenu()
        with patch.dict(sys.modules, {'diktat_hotkey': m}):
            akt = self.o.tasten_menue_bauen(unter, d, self.o.diktattasten())
        texte = [a.text() for a in unter.actions() if a.text()]
        self.assertIn(sprache.tr('Eigene Taste: F5'), texte)
        self.assertIn(sprache.tr('Eigene Taste festlegen …'), texte)
        self.assertTrue(akt[('diktattaste', 'frei')].isChecked())
        self.assertFalse(akt[('diktattaste', 'standard')].isChecked())


if __name__ == '__main__':
    unittest.main()
