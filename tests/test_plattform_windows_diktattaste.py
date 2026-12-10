import ast
import ctypes
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if sys.platform == 'win32':
    from plattform.hotkey import lade
    m = lade('windows').modul()
else:
    m = None

DURCH = 'DURCH'
VK_LCONTROL, VK_RCONTROL, VK_RMENU, VK_LMENU = 0xA2, 0xA3, 0xA5, 0xA4
VK_RWIN = 0x5C
VK_Q, VK_E, VK_C = 0x51, 0x45, 0x43
SCAN_ALT, SCAN_CTRL, SCAN_RWIN = 0x38, 0x1D, 0x5C
SCAN_ALTGR_STRG = 0x21D
EXT = 0x01
INJ = 0x10


def _funktionen(datei, *namen, klasse=None):
    baum = ast.parse((ROOT / datei).read_text(encoding='utf-8'))
    knoten = baum.body
    if klasse:
        knoten = next(k for k in baum.body
                      if isinstance(k, ast.ClassDef) and k.name == klasse).body
    gefunden = {k.name: k for k in knoten if isinstance(k, ast.FunctionDef)}
    return '\n\n'.join(ast.get_source_segment((ROOT / datei).read_text(encoding='utf-8'),
                                              gefunden[n]) for n in namen)


@unittest.skipUnless(sys.platform == 'win32', 'Windows-Haken')
class _Haken(unittest.TestCase):
    MINDEST_MS = 30

    def setUp(self):
        self.ereignisse = []
        self.gesendet = []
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
        self.t = self._taste(self.MINDEST_MS)

    def _taste(self, mindest_ms):
        return m.Diktattaste(on_start=lambda: self.ereignisse.append('start'),
                             on_stop=lambda: self.ereignisse.append('stop'),
                             on_abbruch=lambda: self.ereignisse.append('abbruch'),
                             on_bestaetigt=lambda: self.ereignisse.append('bestaetigt'),
                             on_lernen=lambda: self.ereignisse.append('lernen'),
                             mindestdauer_ms=mindest_ms)

    def _ev(self, runter, vk, scan=0, flags=0, taste=None):
        taste = taste or self.t
        daten = m._KBDLLHOOKSTRUCT(vkCode=vk, scanCode=scan, flags=flags,
                                   time=int(m.kernel32.GetTickCount()),
                                   dwExtraInfo=0)
        wparam = (m.WM_KEYDOWN if runter else m.WM_KEYUP)
        return taste._callback(0, wparam, ctypes.addressof(daten))

    def _altgr(self, runter):
        if runter:
            return [self._ev(True, VK_LCONTROL, SCAN_ALTGR_STRG),
                    self._ev(True, VK_RMENU, SCAN_ALT, EXT)]
        return [self._ev(False, VK_LCONTROL, SCAN_ALTGR_STRG),
                self._ev(False, VK_RMENU, SCAN_ALT, EXT)]

    def _warten(self, s=0.12):
        time.sleep(s)


class Schnittstelle(_Haken):
    def test_werte_gleich_wie_macos(self):
        self.assertEqual(set(m.DIKTATTASTEN),
                         {'standard', 'rechte_alt', 'rechte_befehl', 'rechte_strg'})
        self.assertEqual(m.DIKTATTASTE_STANDARD, 'standard')

    def test_namen(self):
        self.assertEqual(m.diktattaste_name('standard'), 'Ziffernblock-Dezimaltaste')
        self.assertIn('AltGr', m.diktattaste_name('rechte_alt'))
        self.assertIn('Strg', m.diktattaste_name('rechte_strg'))
        self.assertIn('Windows', m.diktattaste_name('rechte_befehl'))
        self.assertEqual(m.diktattaste_name('quatsch'), m.diktattaste_name('standard'))

    def test_taste_setzen_gibt_gesetzten_wert_zurueck(self):
        self.assertEqual(self.t.wahl, 'standard')
        self.assertEqual(self.t.taste_setzen('rechte_alt'), 'rechte_alt')
        self.assertEqual(self.t.wahl, 'rechte_alt')
        self.assertEqual(self.t.taste_setzen(' Rechte_Strg '), 'rechte_strg')
        self.assertEqual(self.t.taste_setzen('quatsch'), 'standard')
        self.assertEqual(self.t.taste_setzen(None), 'standard')
        self.assertEqual(self.t.wahl, 'standard')


class Standard(_Haken):
    def test_standard_wie_bisher_geschluckt(self):
        self.assertEqual(self._ev(True, m.VK_DECIMAL, 0x53), 1)
        self._warten()
        self.assertEqual(self._ev(False, m.VK_DECIMAL, 0x53), 1)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_rechte_alt_startet_im_standard_nichts(self):
        self.assertEqual(self._altgr(True), [DURCH, DURCH])
        self._warten()
        self.assertEqual(self._altgr(False), [DURCH, DURCH])
        self.assertEqual(self.ereignisse, [])


class RechteAlt(_Haken):
    def setUp(self):
        super().setUp()
        self.t.taste_setzen('rechte_alt')

    def test_altgr_halten_diktiert_und_schluckt_nichts(self):
        self.assertEqual(self._altgr(True), [DURCH, DURCH])
        self._warten()
        self.assertEqual(self._altgr(True), [DURCH, DURCH])
        self.assertEqual(self._altgr(False), [DURCH, DURCH])
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        self.assertEqual(self.gesendet, [(m.MASKE_VK, False), (m.MASKE_VK, True)])

    def test_altgr_begleiter_strg_stoert_die_klemmerkennung_nicht(self):
        self._altgr(True)
        for _ in range(3):
            self._altgr(True)
        self.assertFalse(self.t._wiederholung_unsicher)
        self._altgr(False)

    def test_altgr_q_vor_mindestdauer_ist_kuerzel(self):
        t = self._taste(300)
        t.taste_setzen('rechte_alt')
        self.assertEqual(self._ev(True, VK_LCONTROL, SCAN_ALTGR_STRG, taste=t), DURCH)
        self.assertEqual(self._ev(True, VK_RMENU, SCAN_ALT, EXT, taste=t), DURCH)
        self.assertEqual(self._ev(True, VK_Q, 0x10, taste=t), DURCH)
        self.assertEqual(self._ev(False, VK_Q, 0x10, taste=t), DURCH)
        self.assertEqual(self._ev(True, VK_E, 0x12, taste=t), DURCH)
        self.assertEqual(self._ev(False, VK_E, 0x12, taste=t), DURCH)
        time.sleep(0.4)
        self.assertEqual(self._ev(False, VK_LCONTROL, SCAN_ALTGR_STRG, taste=t), DURCH)
        self.assertEqual(self._ev(False, VK_RMENU, SCAN_ALT, EXT, taste=t), DURCH)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])
        self.assertEqual(self.gesendet, [], 'nichts nachgesendet, nichts maskiert')
        self.assertEqual(self._ev(True, VK_RMENU, SCAN_ALT, EXT, taste=t), DURCH)
        self.assertEqual(self.ereignisse[-1], 'start')
        self._ev(False, VK_RMENU, SCAN_ALT, EXT, taste=t)

    def test_kurzer_tipper_bricht_ab_ohne_nachsenden(self):
        t = self._taste(300)
        t.taste_setzen('rechte_alt')
        self._ev(True, VK_RMENU, SCAN_ALT, EXT, taste=t)
        self.assertEqual(self._ev(False, VK_RMENU, SCAN_ALT, EXT, taste=t), DURCH)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])
        self.assertEqual(self.gesendet, [])

    def test_linke_alt_startet_nicht(self):
        self.assertEqual(self._ev(True, VK_LMENU, SCAN_ALT), DURCH)
        self._warten()
        self.assertEqual(self._ev(False, VK_LMENU, SCAN_ALT), DURCH)
        self.assertEqual(self.ereignisse, [])

    def test_ziffernblock_punkt_geht_durch(self):
        self.assertEqual(self._ev(True, m.VK_DECIMAL, 0x53), DURCH)
        self.assertEqual(self._ev(False, m.VK_DECIMAL, 0x53), DURCH)
        self.assertEqual(self.ereignisse, [])

    def test_andere_taste_nach_bestaetigung_beendet_loslassen_geht_durch(self):
        self._altgr(True)
        self._warten()
        self.assertEqual(self._ev(True, VK_Q, 0x10), 1)
        self.assertEqual(self._ev(False, VK_Q, 0x10), 1)
        self.assertEqual(self._altgr(False), [DURCH, DURCH])
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_kombination_beim_druecken_startet_nicht(self):
        with patch.object(m, 'sondertaste_kombination', lambda eigene_vk: True):
            self.assertEqual(self._ev(True, VK_RMENU, SCAN_ALT, EXT), DURCH)
            self._warten()
            self.assertEqual(self._ev(False, VK_RMENU, SCAN_ALT, EXT), DURCH)
        self.assertEqual(self.ereignisse, [])

    def test_gesendetes_ereignis_startet_nicht(self):
        self.assertEqual(self._ev(True, VK_RMENU, SCAN_ALT, EXT | INJ), DURCH)
        self._warten()
        self.assertEqual(self._ev(False, VK_RMENU, SCAN_ALT, EXT | INJ), DURCH)
        self.assertEqual(self.ereignisse, [])

    def test_strg_lernen_nicht_auf_sondertaste(self):
        with patch.object(m, 'modifier_gehalten', lambda: True), \
             patch.object(m, 'nur_strg_gehalten', lambda: True):
            self.assertEqual(self._ev(True, VK_RMENU, SCAN_ALT, EXT), DURCH)
            self._ev(False, VK_RMENU, SCAN_ALT, EXT)
        self.assertNotIn('lernen', self.ereignisse)


class RechteStrgUndWindows(_Haken):
    def test_rechte_strg_halten(self):
        self.t.taste_setzen('rechte_strg')
        self.assertEqual(self._ev(True, VK_RCONTROL, SCAN_CTRL, EXT), DURCH)
        self._warten()
        self.assertEqual(self._ev(False, VK_RCONTROL, SCAN_CTRL, EXT), DURCH)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])

    def test_rechte_strg_c_ist_kuerzel(self):
        t = self._taste(300)
        t.taste_setzen('rechte_strg')
        self._ev(True, VK_RCONTROL, SCAN_CTRL, EXT, taste=t)
        self.assertEqual(self._ev(True, VK_C, 0x2E, taste=t), DURCH)
        self.assertEqual(self._ev(False, VK_C, 0x2E, taste=t), DURCH)
        self.assertEqual(self._ev(False, VK_RCONTROL, SCAN_CTRL, EXT, taste=t), DURCH)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])

    def test_linke_strg_startet_nicht(self):
        self.t.taste_setzen('rechte_strg')
        self.assertEqual(self._ev(True, VK_LCONTROL, SCAN_CTRL), DURCH)
        self._warten()
        self._ev(False, VK_LCONTROL, SCAN_CTRL)
        self.assertEqual(self.ereignisse, [])

    def test_rechte_windows_taste_maskiert_das_startmenue(self):
        self.t.taste_setzen('rechte_befehl')
        self.assertEqual(self._ev(True, VK_RWIN, SCAN_RWIN, EXT), DURCH)
        self._warten()
        self.assertEqual(self._ev(False, VK_RWIN, SCAN_RWIN, EXT), DURCH)
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        self.assertEqual(self.gesendet, [(m.MASKE_VK, False), (m.MASKE_VK, True)])

    def test_rechte_windows_kurz_getippt_oeffnet_startmenue_wie_immer(self):
        t = self._taste(300)
        t.taste_setzen('rechte_befehl')
        self._ev(True, VK_RWIN, SCAN_RWIN, EXT, taste=t)
        self._ev(False, VK_RWIN, SCAN_RWIN, EXT, taste=t)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])
        self.assertEqual(self.gesendet, [])


class Wechsel(_Haken):
    def test_wechsel_waehrend_diktat_beendet_es(self):
        self._ev(True, m.VK_DECIMAL, 0x53)
        self._warten()
        self.assertEqual(self.t.taste_setzen('rechte_alt'), 'rechte_alt')
        self.assertEqual(self.ereignisse, ['start', 'bestaetigt', 'stop'])
        self._ev(False, m.VK_DECIMAL, 0x53)
        self.assertEqual(len(self.ereignisse), 3)
        self._altgr(True)
        self._warten()
        self._altgr(False)
        self.assertEqual(self.ereignisse[3:], ['start', 'bestaetigt', 'stop'])

    def test_wechsel_vor_bestaetigung_verwirft(self):
        t = self._taste(300)
        self._ev(True, m.VK_DECIMAL, 0x53, taste=t)
        t.taste_setzen('rechte_strg')
        self.assertEqual(self.ereignisse, ['start', 'abbruch'])
        time.sleep(0.4)
        self.assertEqual(self.ereignisse, ['start', 'abbruch'], 'kein spaeter Startton')

    def test_wechsel_ohne_neuen_haken(self):
        aufrufe = []
        with patch.object(m.user32, 'SetWindowsHookExW',
                          lambda *a: aufrufe.append(a) or 0):
            self.t.taste_setzen('rechte_alt')
            self.t.taste_setzen('standard')
        self.assertEqual(aufrufe, [])


class DiktatSeite(unittest.TestCase):

    @unittest.skipUnless(sys.platform == 'win32', 'Windows-Haken')
    def test_menue_bietet_die_tasten_an(self):
        ns = {}
        exec(_funktionen('diktat/diktat_oberflaeche.py', 'diktattasten'), ns)
        with patch.dict(sys.modules, {'diktat_hotkey': m}):
            tasten = ns['diktattasten']()
        self.assertEqual({w for _a, w in tasten},
                         {'standard', 'rechte_alt', 'rechte_befehl', 'rechte_strg'})
        self.assertEqual(dict((w, a) for a, w in tasten)['standard'],
                         'Ziffernblock-Dezimaltaste')

    def test_tastenname_im_protokoll_folgt_der_wahl(self):
        quelle = (ROOT / 'diktat' / 'diktat.py').read_text(encoding='utf-8')
        self.assertIn('tastenname = diktattaste_name(getattr(taste, "wahl", "standard"))',
                      quelle)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows-Haken')
    def test_ini_haelt_den_tatsaechlich_gesetzten_wert(self):
        ordner = tempfile.mkdtemp(prefix='diktat_ini_0585_')
        self.addCleanup(shutil.rmtree, ordner, True)
        pfad = os.path.join(ordner, 'diktat.ini')
        with open(pfad, 'w', encoding='utf-8', newline='') as f:
            f.write('[diktat]\r\n; Kommentar bleibt\r\ndiktattaste = standard\r\n')
        notizen = []
        def atomar_schreiben(ziel, daten):
            with open(ziel, 'wb') as f:
                f.write(daten)
        ns = {'EINSTELLUNGEN': pfad, 'notiere': notizen.append, 'threading': threading,
              'hotkey': m, 'os': os,
              'lernen': types.SimpleNamespace(atomar_schreiben=atomar_schreiben)}
        exec(_funktionen('diktat/diktat.py', 'ini_wert_schreiben', 'diktattaste_name'), ns)
        quelle = _funktionen('diktat/diktat.py', 'einstellung_setzen', klasse='Diktat')
        exec('\n'.join(z[4:] if z.startswith('    ') else z
                       for z in quelle.splitlines()), ns)
        taste = m.Diktattaste()
        selbst = types.SimpleNamespace(cfg={'diktattaste': 'standard'}, taste=taste)
        ns['einstellung_setzen'](selbst, 'diktattaste', 'rechte_alt')
        self.assertEqual(taste.wahl, 'rechte_alt')
        with open(pfad, encoding='utf-8') as f:
            self.assertIn('diktattaste = rechte_alt', f.read())
        ns['einstellung_setzen'](selbst, 'diktattaste', 'quatsch')
        self.assertEqual(taste.wahl, 'standard')
        self.assertEqual(selbst.cfg['diktattaste'], 'standard')
        with open(pfad, 'rb') as f:
            roh = f.read().decode('utf-8')
        self.assertIn('diktattaste = standard', roh)
        self.assertNotIn('quatsch', roh)
        self.assertIn('; Kommentar bleibt', roh)
        self.assertNotIn('\n', roh.replace('\r\n', ''), 'Zeilenenden der Datei bleiben')
        self.assertTrue(any(n.startswith('DIKTATTASTE rechte_alt') for n in notizen))
        self.assertTrue(any(n.startswith('DIKTATTASTE standard') for n in notizen))


if __name__ == '__main__':
    unittest.main()
