import os
os.environ['LOCALSTENO_TASTATUR_DIREKT']='0'  # Portal-Weg prüfen, unabhängig von der Gruppe input
import sys
import time
import unittest

os.environ.setdefault('TRANSKRIPT_STARTWEICHE', '1')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from plattform.hotkey import lade

m = lade('linux').modul()

KPDOT, RALT, RCTRL, RMETA, LALT, LSHIFT, KEY_Q, KEY_C = 83, 100, 97, 126, 56, 42, 16, 46


class _Folge(unittest.TestCase):
    def _taste(self, mindest_ms=30):
        self.ereignisse = []
        self.hinweise = []
        t = m.Diktattaste(on_start=lambda: self.ereignisse.append('start'),
                          on_stop=lambda: self.ereignisse.append('stop'),
                          on_abbruch=lambda: self.ereignisse.append('abbruch'),
                          on_bestaetigt=lambda: self.ereignisse.append('bestaetigt'),
                          mindestdauer_ms=mindest_ms)
        t.on_hinweis = self.hinweise.append
        return t

    def _halten(self, t, code, s=0.1):
        t._evdev_ereignis(code, 1)
        t._evdev_ereignis(code, 2)
        time.sleep(s)
        t._evdev_ereignis(code, 0)


class Schnittstelle(_Folge):
    def test_werte_gleich_wie_macos(self):
        self.assertEqual(set(m.DIKTATTASTEN),
                         {'standard', 'rechte_alt', 'rechte_befehl', 'rechte_strg'})
        self.assertEqual(m.DIKTATTASTE_STANDARD, 'standard')

    def test_namen(self):
        self.assertEqual(m.diktattaste_name('standard'), 'Ziffernblock-Dezimaltaste')
        self.assertIn('AltGr', m.diktattaste_name('rechte_alt'))
        self.assertIn('Strg', m.diktattaste_name('rechte_strg'))
        self.assertIn('Super', m.diktattaste_name('rechte_befehl'))
        self.assertEqual(m.diktattaste_name('x'), m.diktattaste_name('standard'))

    def test_taste_setzen(self):
        t = self._taste()
        self.assertEqual(t.wahl, 'standard')
        self.assertEqual(t.taste_setzen('rechte_alt'), 'rechte_alt')
        self.assertEqual(t.wahl, 'rechte_alt')
        self.assertEqual(t.taste_setzen('quatsch'), 'standard')
        self.assertEqual(t.taste_setzen(None), 'standard')

    def test_geraetewahl_kennt_alle_tasten(self):
        self.assertTrue(m.geraet_passt([RALT, KEY_Q]))
        self.assertTrue(m.geraet_passt([KPDOT]))
        self.assertFalse(m.geraet_passt([KEY_Q, 272]))


class Evdev(_Folge):
    def test_standard_wie_bisher(self):
        t = self._taste()
        self._halten(t, KPDOT)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        self._halten(t, RALT)
        self.assertEqual(len(self.ereignisse), 3)

    def test_rechte_alt(self):
        t = self._taste()
        t.taste_setzen('rechte_alt')
        self._halten(t, KPDOT)
        self.assertEqual(self.ereignisse, [])
        self._halten(t, RALT)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        self._halten(t, LALT)
        self.assertEqual(len(self.ereignisse), 3)

    def test_rechte_strg_und_super(self):
        for wert, code in (('rechte_strg', RCTRL), ('rechte_befehl', RMETA)):
            t = self._taste()
            t.taste_setzen(wert)
            self._halten(t, code)
            self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'], wert)

    def test_altgr_q_vor_mindestdauer_ist_kuerzel(self):
        t = self._taste(300)
        t.taste_setzen('rechte_alt')
        t._evdev_ereignis(RALT, 1)
        t._evdev_ereignis(KEY_Q, 1)
        t._evdev_ereignis(KEY_Q, 0)
        time.sleep(0.4)
        t._evdev_ereignis(RALT, 0)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])

    def test_strg_rechts_c_ist_kuerzel(self):
        t = self._taste(300)
        t.taste_setzen('rechte_strg')
        t._evdev_ereignis(RCTRL, 1)
        t._evdev_ereignis(KEY_C, 1)
        t._evdev_ereignis(KEY_C, 0)
        t._evdev_ereignis(RCTRL, 0)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])

    def test_modifier_bricht_nicht_ab(self):
        t = self._taste()
        t.taste_setzen('rechte_alt')
        t._evdev_ereignis(RALT, 1)
        t._evdev_ereignis(LSHIFT, 1)
        t._evdev_ereignis(LSHIFT, 0)
        time.sleep(0.1)
        t._evdev_ereignis(RALT, 0)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_taste_nach_bestaetigung_stoert_nicht(self):
        t = self._taste()
        t.taste_setzen('rechte_alt')
        t._evdev_ereignis(RALT, 1)
        time.sleep(0.1)
        t._evdev_ereignis(KEY_Q, 1)
        t._evdev_ereignis(RALT, 0)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_standard_andere_taste_bricht_nicht_ab(self):
        t = self._taste()
        t._evdev_ereignis(KPDOT, 1)
        t._evdev_ereignis(KEY_Q, 1)
        time.sleep(0.1)
        t._evdev_ereignis(KPDOT, 0)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])


class Wechsel(_Folge):
    def test_wechsel_waehrend_diktat_beendet_es(self):
        t = self._taste()
        t._evdev_ereignis(KPDOT, 1)
        time.sleep(0.1)
        t.taste_setzen('rechte_alt')
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        t._evdev_ereignis(KPDOT, 0)
        self.assertEqual(len(self.ereignisse), 3)
        self._halten(t, RALT)
        self.assertEqual(self.ereignisse[3:], ['start', 'bestaetigt', 'stop'])

    def test_wechsel_vor_bestaetigung_verwirft(self):
        t = self._taste(300)
        t._evdev_ereignis(KPDOT, 1)
        t.taste_setzen('rechte_strg')
        time.sleep(0.4)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])

    def test_portal_nennt_den_weg_ueber_die_systemeinstellung(self):
        t = self._taste()
        t.backend = 'portal'
        self.assertEqual(t.taste_setzen('rechte_alt'), 'rechte_alt')
        self.assertTrue(any('Tastenkürzel' in h for h in self.hinweise), self.hinweise)


if __name__ == '__main__':
    unittest.main()
