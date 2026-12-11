import os
os.environ['LOCALSTENO_TASTATUR_DIREKT']='0'  # Portal-Weg prüfen, unabhängig von der Gruppe input
import sys
import time
import types
import unittest
from unittest.mock import patch

os.environ.setdefault('TRANSKRIPT_STARTWEICHE', '1')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class PortalKuerzelWieWindows(unittest.TestCase):
    def _portal(self, **kw):
        from plattform.hotkey._linux_portal import Portal
        p = Portal(kw.pop('toggle', lambda: None), **kw)
        p.session = 's1'
        return p

    def test_kuerzel_diktat_und_lernen(self):
        p = self._portal(on_druck=lambda r: None, on_lernen=lambda: None)
        vorschlaege = {name: vorschlag for name, _text, vorschlag in p.kuerzel()}
        self.assertEqual(vorschlaege.get('diktat'), 'F9')
        self.assertEqual(vorschlaege.get('lernen'), 'CTRL+F9')
        self.assertNotIn('CTRL+ALT+d', vorschlaege.values())

    def test_ohne_lernen_nur_ein_kuerzel(self):
        p = self._portal(on_druck=lambda r: None)
        self.assertEqual([k[0] for k in p.kuerzel()], ['diktat'])

    def test_druecken_und_loslassen(self):
        ereignisse = []
        p = self._portal(on_druck=ereignisse.append)
        p._aktiviert('s1', 'diktat', 0, {})
        p._deaktiviert('s1', 'diktat', 0, {})
        self.assertEqual(ereignisse, [True, False])

    def test_fremde_sitzung_wird_ignoriert(self):
        ereignisse = []
        p = self._portal(on_druck=ereignisse.append)
        p._aktiviert('fremd', 'diktat', 0, {})
        p._deaktiviert('fremd', 'diktat', 0, {})
        self.assertEqual(ereignisse, [])

    def test_lernen_ruft_lernen(self):
        gelernt = []
        p = self._portal(on_druck=lambda r: None, on_lernen=lambda: gelernt.append(1))
        p._aktiviert('s1', 'lernen', 0, {})
        self.assertEqual(gelernt, [1])

    def test_ohne_halten_bleibt_der_umschalter(self):
        umgeschaltet = []
        p = self._portal(toggle=lambda: umgeschaltet.append(1))
        p._aktiviert('s1', 'diktat', 0, {})
        p._deaktiviert('s1', 'diktat', 0, {})
        self.assertEqual(umgeschaltet, [1])


class DiktattastePortalZuerst(unittest.TestCase):
    def _taste(self, mindestdauer_ms=60):
        from plattform.hotkey.linux import Diktattaste
        self.log = []
        evdev_attrappe = types.SimpleNamespace(
            list_devices=lambda: self.fail('evdev darf nicht gefragt werden, wenn das Portal steht'))
        p = patch.dict('sys.modules', {'evdev': evdev_attrappe})
        p.start(); self.addCleanup(p.stop)
        return Diktattaste(on_start=lambda: self.log.append('start'),
                           on_stop=lambda: self.log.append('stop'),
                           on_abbruch=lambda: self.log.append('abbruch'),
                           on_bestaetigt=lambda: self.log.append('bestaetigt'),
                           on_lernen=lambda: self.log.append('lernen'),
                           mindestdauer_ms=mindestdauer_ms)

    def _gestartet(self, taste):
        with patch('plattform.hotkey._linux_portal.Portal.start', return_value=True), \
             patch('plattform.hotkey._linux_portal.Portal.stop'):
            self.assertTrue(taste.start())
        self.addCleanup(lambda: setattr(taste, '_portal', None))
        self.assertEqual(taste.backend, 'portal')
        return taste._portal

    def test_portal_kommt_vor_evdev(self):
        self._gestartet(self._taste())

    def test_halten_wie_windows(self):
        taste = self._taste(mindestdauer_ms=60)
        portal = self._gestartet(taste)
        portal.session = 's1'
        portal._aktiviert('s1', 'diktat', 0, {})
        time.sleep(0.25)
        portal._deaktiviert('s1', 'diktat', 0, {})
        self.assertEqual(self.log, ['start', 'bestaetigt', 'stop'])

    def test_kurzer_druck_bestaetigt_nicht(self):
        taste = self._taste(mindestdauer_ms=800)
        portal = self._gestartet(taste)
        portal.session = 's1'
        portal._aktiviert('s1', 'diktat', 0, {})
        portal._deaktiviert('s1', 'diktat', 0, {})
        self.assertEqual(self.log, ['start', 'abbruch'])

    def test_kurzer_druck_evdev_bricht_ab(self):
        taste = self._taste(mindestdauer_ms=800)
        taste._ereignis(True)
        taste._ereignis(False)
        self.assertEqual(self.log, ['start', 'abbruch'])

    def test_umschalter_bleibt_sofort_bestaetigt(self):
        taste = self._taste(mindestdauer_ms=800)
        taste._toggle()
        taste._toggle()
        self.assertEqual(self.log, ['start', 'bestaetigt', 'stop'])

    def test_lernen_ueber_strg_ziffernblock_komma(self):
        taste = self._taste()
        portal = self._gestartet(taste)
        portal.session = 's1'
        portal._aktiviert('s1', 'lernen', 0, {})
        self.assertEqual(self.log, ['lernen'])
        taste.lernen_aktiv = False
        portal._aktiviert('s1', 'lernen', 0, {})
        self.assertEqual(self.log, ['lernen'])


if __name__ == '__main__':
    unittest.main()
