import ctypes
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

if sys.platform == 'win32':
    from plattform.hotkey import lade
    m = lade('windows').modul()
else:
    m = None

DURCH = 'DURCH'
EXT, INJ = 0x01, 0x10
VK_F5, VK_Q, VK_C, VK_RETURN = 0x74, 0x51, 0x43, 0x0D
VK_LSHIFT, VK_RSHIFT = 0xA0, 0xA1
VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU = 0xA2, 0xA3, 0xA4, 0xA5
VK_LWIN = 0x5B
SCAN_ALTGR_STRG = 0x21D


@unittest.skipUnless(sys.platform == 'win32', 'Windows-Haken')
class _Haken(unittest.TestCase):
    def setUp(self):
        self.ereignisse, self.gesendet = [], []
        for name, wert in (
                ('_sende_taste', lambda vk, scan, hoch: self.gesendet.append((vk, hoch))),
                ('modifier_gehalten', lambda: False),
                ('nur_strg_gehalten', lambda: False),
                ('sondertaste_kombination', lambda eigene_vk: False)):
            p = patch.object(m, name, wert, create=True)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(m.user32, 'CallNextHookEx', lambda *a: DURCH)
        p.start()
        self.addCleanup(p.stop)
        self.t = self._taste(30)

    def _taste(self, ms):
        return m.Diktattaste(on_start=lambda: self.ereignisse.append('start'),
                             on_stop=lambda: self.ereignisse.append('stop'),
                             on_abbruch=lambda: self.ereignisse.append('abbruch'),
                             on_bestaetigt=lambda: self.ereignisse.append('bestaetigt'),
                             mindestdauer_ms=ms)

    def _ev(self, runter, vk, scan=0, flags=0, taste=None):
        daten = m._KBDLLHOOKSTRUCT(vkCode=vk, scanCode=scan, flags=flags,
                                   time=int(m.kernel32.GetTickCount()), dwExtraInfo=0)
        return (taste or self.t)._callback(0, m.WM_KEYDOWN if runter else m.WM_KEYUP,
                                           ctypes.addressof(daten))

    def _halten(self, vk, scan=0, flags=0, s=0.1):
        r = self._ev(True, vk, scan, flags)
        time.sleep(s)
        return r, self._ev(False, vk, scan, flags)


class Werte(_Haken):
    def test_schnittstelle_wie_macos(self):
        self.assertTrue(m.FREIE_TASTE)
        for name in ('freie_nummer', 'freier_wert', 'tastenname', 'diktattaste_name',
                     'TIPPTASTEN_NUMMERN', 'TASTEN_NAMEN', 'SONDERTASTEN_NUMMERN'):
            self.assertTrue(hasattr(m, name), name)

    def test_frei_lesen(self):
        self.assertEqual(m.freie_nummer('frei:116'), 116)
        self.assertEqual(m.freie_nummer(' FREI:165 '), 165)
        for falsch in ('frei:', 'frei:x', 'frei:0', 'frei:256', 'frei:999', 'standard', None):
            self.assertIsNone(m.freie_nummer(falsch), falsch)
        self.assertEqual(m.freier_wert(116), 'frei:116')

    def test_namen(self):
        self.assertEqual(m.diktattaste_name('frei:116'), 'F5')
        self.assertEqual(m.diktattaste_name('frei:135'), 'F24')
        self.assertEqual(m.diktattaste_name('frei:81'), 'Taste „Q“')
        self.assertEqual(m.diktattaste_name('frei:165'), 'Rechte Alt-Taste (AltGr)')
        self.assertEqual(m.diktattaste_name('frei:164'), 'Linke Alt-Taste')
        self.assertEqual(m.diktattaste_name('frei:160'), 'Linke Umschalttaste ⇧')
        self.assertEqual(m.diktattaste_name('frei:161'), 'Rechte Umschalttaste ⇧')
        self.assertEqual(m.diktattaste_name('frei:91'), 'Linke Windows-Taste')
        self.assertEqual(m.diktattaste_name('frei:19'), 'Pause')
        self.assertEqual(m.diktattaste_name('frei:145'), 'Rollen')
        self.assertEqual(m.diktattaste_name('frei:44'), 'Druck')
        self.assertEqual(m.diktattaste_name('frei:%d' % (0x0D | 0x100)), 'Enter (Ziffernblock)')
        self.assertEqual(m.diktattaste_name('frei:200'), 'Taste Nr. 200')
        self.assertEqual(m.diktattaste_name('standard'), 'Ziffernblock-Dezimaltaste')

    def test_tipptasten(self):
        for vk in (VK_Q, 0x30, 0x20, VK_RETURN, 0x1B, 0x08, 0x09, 0xBC):
            self.assertIn(vk, m.TIPPTASTEN_NUMMERN, hex(vk))
        for vk in (VK_F5, VK_RMENU, 0x13, 0x0D | 0x100):
            self.assertNotIn(vk, m.TIPPTASTEN_NUMMERN, hex(vk))

    def test_qt_seitengenau(self):
        q = m.qt_tastennummer
        self.assertEqual(q(0x10, 0x2A), VK_LSHIFT)
        self.assertEqual(q(0x10, 0x36), VK_RSHIFT)
        self.assertEqual(q(0x11, 0x1D), VK_LCONTROL)
        self.assertEqual(q(0x11, 0xE01D), VK_RCONTROL)
        self.assertEqual(q(0x12, 0x38), VK_LMENU)
        self.assertEqual(q(0x12, 0xE038), VK_RMENU)
        self.assertEqual(q(0x12, 0x138), VK_RMENU)
        self.assertEqual(q(0x5C, 0xE05C), 0x5C)
        self.assertEqual(q(0x0D, 0x1C), VK_RETURN)
        self.assertEqual(q(0x0D, 0xE01C), VK_RETURN | 0x100)
        self.assertEqual(q(0x2E, 0xE053), 0x2E)
        self.assertEqual(q(0x2E, 0x53), 0x2E | 0x100)
        self.assertEqual(q(VK_F5, 0x3F), VK_F5)
        self.assertIsNone(q(0, 0))


class FreieTaste(_Haken):
    def test_f5_wird_geschluckt_und_diktiert(self):
        self.assertEqual(self.t.taste_setzen('frei:116'), 'frei:116')
        self.assertEqual(self.t.wahl, 'frei:116')
        self.assertEqual(self._halten(m.VK_DECIMAL, 0x53), (DURCH, DURCH))
        self.assertEqual(self.ereignisse, [])
        self.assertEqual(self._halten(VK_F5, 0x3F), (1, 1))
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        self.assertEqual(self.gesendet, [])

    def test_kurzer_tipper_wird_nachgesendet(self):
        t = self._taste(300)
        t.taste_setzen('frei:116')
        self.assertEqual(self._ev(True, VK_F5, 0x3F, taste=t), 1)
        self.assertEqual(self._ev(False, VK_F5, 0x3F, taste=t), 1)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])
        self.assertEqual(self.gesendet, [(VK_F5, False), (VK_F5, True)])

    def test_buchstabe(self):
        self.t.taste_setzen('frei:81')
        self.assertEqual(self._halten(VK_Q, 0x10), (1, 1))
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_ziffernblock_enter_nicht_hauptenter(self):
        self.t.taste_setzen('frei:%d' % (VK_RETURN | 0x100))
        self.assertEqual(self._halten(VK_RETURN, 0x1C), (DURCH, DURCH))
        self.assertEqual(self.ereignisse, [])
        self.assertEqual(self._halten(VK_RETURN, 0x1C, EXT), (1, 1))
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_hauptenter_nicht_ziffernblock_enter(self):
        self.t.taste_setzen('frei:13')
        self.assertEqual(self._halten(VK_RETURN, 0x1C, EXT), (DURCH, DURCH))
        self.assertEqual(self._halten(VK_RETURN, 0x1C), (1, 1))
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_grosse_entf_nicht_ziffernblock_entf(self):
        self.t.taste_setzen('frei:46')
        self.assertEqual(self._halten(0x2E, 0x53), (DURCH, DURCH))
        self.assertEqual(self._halten(0x2E, 0x53, EXT), (1, 1))
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_ziffernblock_dezimal_frei_wie_standard(self):
        for wert in ('frei:110', 'frei:%d' % (0x2E | 0x100)):
            self.ereignisse.clear()
            self.t.taste_setzen(wert)
            self.assertEqual(self._halten(m.VK_DECIMAL, 0x53), (1, 1))
            self.assertEqual(self._halten(0x2E, 0x53), (1, 1))
            self.assertEqual(self._halten(0x2E, 0x53, EXT), (DURCH, DURCH))
            self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'] * 2)


class FreieSondertaste(_Haken):
    def test_rechte_umschalt_schluckt_nie_linke_startet_nicht(self):
        self.t.taste_setzen('frei:161')
        self.assertEqual(self._halten(VK_LSHIFT, 0x2A), (DURCH, DURCH))
        self.assertEqual(self.ereignisse, [])
        self.assertEqual(self._halten(VK_RSHIFT, 0x36), (DURCH, DURCH))
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        self.assertEqual(self.gesendet, [], 'Umschalt wird nicht maskiert')

    def test_kuerzel_bricht_ab_300ms(self):
        t = self._taste(300)
        t.taste_setzen('frei:162')
        self.assertEqual(self._ev(True, VK_LCONTROL, 0x1D, taste=t), DURCH)
        self.assertEqual(self._ev(True, VK_C, 0x2E, taste=t), DURCH)
        self.assertEqual(self._ev(False, VK_C, 0x2E, taste=t), DURCH)
        time.sleep(0.4)
        self.assertEqual(self._ev(False, VK_LCONTROL, 0x1D, taste=t), DURCH)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])
        self.assertEqual(self.gesendet, [])

    def test_altgr_begleiter_startet_linke_strg_nicht(self):
        self.t.taste_setzen('frei:162')
        self.assertEqual(self._ev(True, VK_LCONTROL, SCAN_ALTGR_STRG), DURCH)
        self.assertEqual(self._ev(True, VK_RMENU, 0x38, EXT), DURCH)
        time.sleep(0.1)
        self._ev(False, VK_LCONTROL, SCAN_ALTGR_STRG)
        self._ev(False, VK_RMENU, 0x38, EXT)
        self.assertEqual(self.ereignisse, [])

    def test_rechte_alt_frei_mit_altgr_begleiter_und_maske(self):
        self.t.taste_setzen('frei:165')
        self.assertEqual(self._ev(True, VK_LCONTROL, SCAN_ALTGR_STRG), DURCH)
        self.assertEqual(self._ev(True, VK_RMENU, 0x38, EXT), DURCH)
        time.sleep(0.1)
        self.assertEqual(self._ev(False, VK_LCONTROL, SCAN_ALTGR_STRG), DURCH)
        self.assertEqual(self._ev(False, VK_RMENU, 0x38, EXT), DURCH)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        self.assertEqual(self.gesendet, [(m.MASKE_VK, False), (m.MASKE_VK, True)])

    def test_linke_alt_und_linke_windows_maskieren(self):
        for wert, vk, scan in (('frei:164', VK_LMENU, 0x38), ('frei:91', VK_LWIN, 0x5B)):
            self.gesendet.clear()
            self.t.taste_setzen(wert)
            self.assertEqual(self._halten(vk, scan, EXT if vk == VK_LWIN else 0),
                             (DURCH, DURCH))
            self.assertEqual(self.gesendet, [(m.MASKE_VK, False), (m.MASKE_VK, True)], wert)


class Pausiert(_Haken):
    def test_pausiert_laesst_durch_und_startet_nichts(self):
        self.t.pausiert = True
        self.assertEqual(self._halten(m.VK_DECIMAL, 0x53), (DURCH, DURCH))
        self.assertEqual(self.ereignisse, [])
        self.t.pausiert = False
        self.assertEqual(self._halten(m.VK_DECIMAL, 0x53), (1, 1))
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])


@unittest.skipUnless(sys.platform == 'win32', 'Windows-Haken')
class Dialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        import diktat_oberflaeche as o
        cls.o = o

    def test_dialog_nimmt_seitengenaue_taste(self):
        from PySide6.QtCore import Qt
        self.assertEqual(self.o.tastennummer_aus_qt(m, 0x12, 0xE038, Qt.Key_Alt), VK_RMENU)
        self.assertEqual(self.o.tastennummer_aus_qt(m, 0x10, 0x36, Qt.Key_Shift), VK_RSHIFT)
        dlg = self.o.TasteFestlegenDialog(m)
        self.assertIn('Windows key' if sprache.englisch() else 'Windows-Taste', dlg.hinweis.text())
        self.assertNotIn('⌘', dlg.hinweis.text())
        dlg.taste_merken(VK_RMENU)
        self.assertIn('AltGr', dlg.gewaehlt.text())
        self.assertNotIn('⚠', dlg.gewaehlt.text())
        dlg.taste_merken(VK_Q, 'q')
        self.assertIn('⚠', dlg.gewaehlt.text())
        if sprache.englisch():
            self.assertIn('will no longer type', dlg.gewaehlt.text())
            self.assertNotIn('Diese Taste tippt', dlg.gewaehlt.text())
        dlg.taste_merken(0x20, ' ')
        self.assertIn('⚠', dlg.gewaehlt.text())
        if sprache.englisch():
            self.assertIn('Space', dlg.gewaehlt.text())
            self.assertNotIn('Leertaste', dlg.gewaehlt.text())

    def test_menue_bietet_eigene_taste(self):
        from PySide6.QtWidgets import QMenu
        d = types.SimpleNamespace(cfg={'diktattaste': 'frei:116'}, gesetzt=[], taste=None)
        d.einstellung_setzen = lambda k, w: d.gesetzt.append((k, w))
        unter = QMenu()
        with patch.dict(sys.modules, {'diktat_hotkey': m}):
            akt = self.o.tasten_menue_bauen(unter, d, self.o.diktattasten())
        texte = [a.text() for a in unter.actions() if a.text()]
        self.assertIn(sprache.tr('Eigene Taste: F5'), texte)
        self.assertIn(sprache.tr('Eigene Taste festlegen …'), texte)
        self.assertTrue(akt[('diktattaste', 'frei')].isChecked())


if __name__ == '__main__':
    unittest.main()
