import os
import sys
import time
import unittest

os.environ.setdefault('TRANSKRIPT_STARTWEICHE', '1')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'diktat'))

from plattform.hotkey import lade

m = lade('linux').modul()

KPDOT, F5, KEY_Q, KEY_C, LCTRL, RSHIFT, LSHIFT = 83, 63, 16, 46, 29, 54, 42


class _Folge(unittest.TestCase):
    def _taste(self, mindest_ms=30):
        self.ereignisse, self.hinweise = [], []
        t = m.Diktattaste(on_start=lambda: self.ereignisse.append('start'),
                          on_stop=lambda: self.ereignisse.append('stop'),
                          on_abbruch=lambda: self.ereignisse.append('abbruch'),
                          on_bestaetigt=lambda: self.ereignisse.append('bestaetigt'),
                          mindestdauer_ms=mindest_ms)
        t.on_hinweis = self.hinweise.append
        return t

    def _halten(self, t, code, s=0.1):
        t._evdev_ereignis(code, 1)
        time.sleep(s)
        t._evdev_ereignis(code, 0)


class Werte(_Folge):
    def test_schnittstelle_wie_macos(self):
        self.assertTrue(m.FREIE_TASTE)
        for name in ('freie_nummer', 'freier_wert', 'tastenname', 'diktattaste_name',
                     'TIPPTASTEN_NUMMERN', 'TASTEN_NAMEN', 'SONDERTASTEN_NUMMERN'):
            self.assertTrue(hasattr(m, name), name)

    def test_frei_lesen(self):
        self.assertEqual(m.freie_nummer('frei:63'), 63)
        for falsch in ('frei:', 'frei:x', 'frei:0', 'frei:800', 'standard', None):
            self.assertIsNone(m.freie_nummer(falsch), falsch)
        self.assertEqual(m.freier_wert(63), 'frei:63')

    def test_namen(self):
        self.assertEqual(m.diktattaste_name('frei:63'), 'F5')
        self.assertEqual(m.diktattaste_name('frei:194'), 'F24')
        self.assertEqual(m.diktattaste_name('frei:54'), 'Rechte Umschalttaste ⇧')
        self.assertEqual(m.diktattaste_name('frei:16', 'q'), 'Taste „Q“')
        self.assertEqual(m.diktattaste_name('frei:96'), 'Enter (Ziffernblock)')
        self.assertEqual(m.diktattaste_name('standard'), 'Ziffernblock-Dezimaltaste')
        self.assertIn(KEY_Q, m.TIPPTASTEN_NUMMERN)
        self.assertNotIn(F5, m.TIPPTASTEN_NUMMERN)

    def test_qt_scancode_minus_8(self):
        self.assertEqual(m.qt_tastennummer(0xFFC2, 71), F5)
        self.assertEqual(m.qt_tastennummer(0x71, 24), KEY_Q)
        self.assertIsNone(m.qt_tastennummer(0, 0))

    def test_geraet_passt_mit_freier_taste(self):
        self.assertFalse(m.geraet_passt([F5]))
        self.assertTrue(m.geraet_passt([F5], (F5,)))


class FreieTaste(_Folge):
    def test_f5(self):
        t = self._taste()
        self.assertEqual(t.taste_setzen('frei:63'), 'frei:63')
        self._halten(t, KPDOT)
        self.assertEqual(self.ereignisse, [])
        self._halten(t, F5)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_freie_sondertaste_kuerzel_abbruch(self):
        t = self._taste(300)
        t.taste_setzen('frei:29')
        t._evdev_ereignis(LCTRL, 1)
        t._evdev_ereignis(KEY_C, 1)
        t._evdev_ereignis(KEY_C, 0)
        time.sleep(0.4)
        t._evdev_ereignis(LCTRL, 0)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])

    def test_rechte_umschalt_nicht_linke(self):
        t = self._taste()
        t.taste_setzen('frei:54')
        self._halten(t, LSHIFT)
        self.assertEqual(self.ereignisse, [])
        self._halten(t, RSHIFT)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_pausiert(self):
        t = self._taste()
        t.pausiert = True
        self._halten(t, KPDOT)
        t._toggle()
        self.assertEqual(self.ereignisse, [])
        t.pausiert = False
        self._halten(t, KPDOT)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])


class Dialog(unittest.TestCase):
    def test_dialog_rechnet_evdev(self):
        try:
            from PySide6.QtCore import Qt
            import diktat_oberflaeche as o
        except Exception as e:
            self.skipTest(f'Qt fehlt: {e}')
        self.assertEqual(o.tastennummer_aus_qt(m, 0xFFC2, 71, Qt.Key_F5), F5)


if __name__ == '__main__':
    unittest.main()
