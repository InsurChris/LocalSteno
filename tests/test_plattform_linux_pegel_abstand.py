import asyncio
import json
import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from unittest.mock import patch

from plattform.einfuegen import linux as einf
from plattform.audio import _linux_aufnahmepegel as pegel
from plattform.hotkey import _linux_portal as portal


class LeerzeichenZwischenDiktaten(unittest.TestCase):

    def setUp(self):
        einf._letztes_einfuegen = None
        self.addCleanup(setattr, einf, '_letztes_einfuegen', None)

    def _einfuegen(self, text, ziel='wayland-fokus'):
        geschrieben = []
        with patch.dict(os.environ, {'WAYLAND_DISPLAY': 'attrappe'}), \
                patch.object(einf, '_run', return_value=''), \
                patch.object(einf.os, 'access', return_value=True), \
                patch.object(einf, '_uinput_strg_v'), \
                patch.object(einf, 'zwischenablage_schreiben',
                             side_effect=lambda t: geschrieben.append(t) or True):
            return einf.einfuegen(text, ziel), geschrieben[-1]

    def test_zweites_diktat_bekommt_ein_leerzeichen(self):
        self.assertEqual(self._einfuegen('Erster Satz.'), ('OK', 'Erster Satz.'))
        self.assertEqual(einf.abstand_grund, 'nicht_lesbar')
        self.assertEqual(self._einfuegen('Zweiter Satz.'), ('OK', ' Zweiter Satz.'))
        self.assertEqual(einf.abstand_grund, 'letztes_diktat')

    def test_nach_satzzeichen_vorn_kein_leerzeichen(self):
        self._einfuegen('Erster Satz')
        self.assertEqual(self._einfuegen(', und weiter.')[1], ', und weiter.')

    def test_zu_alt_oder_anderes_ziel_kein_leerzeichen(self):
        self._einfuegen('Erster Satz.')
        zeit, zeichen, ziel = einf._letztes_einfuegen
        einf._letztes_einfuegen = (zeit - einf.LETZTES_DIKTAT_S - 1, zeichen, ziel)
        self.assertEqual(self._einfuegen('Spaeter.')[1], 'Spaeter.')
        self.assertIsNone(einf._zeichen_aus_letztem_diktat(4711))

    def test_gescheitertes_einfuegen_zaehlt_nicht(self):
        with patch.dict(os.environ, {'WAYLAND_DISPLAY': 'attrappe'}), \
                patch.object(einf, '_run', return_value=''), \
                patch.object(einf.shutil, 'which', return_value=None), \
                patch.object(einf.os, 'access', return_value=False), \
                patch.object(einf, 'zwischenablage_schreiben', return_value=True):
            self.assertEqual(einf.einfuegen('Satz.', 'wayland-fokus'), 'TASTENDRUCK_FEHLGESCHLAGEN')
        self.assertIsNone(einf._letztes_einfuegen)


class PegelUeberPactl(unittest.TestCase):

    QUELLEN = json.dumps([
        {'name': 'alsa_output.hdmi.monitor', 'description': 'Monitor of HDMI', 'monitor_of_sink': 'alsa_output.hdmi',
         'volume': {'front-left': {'value_percent': '100%'}}},
        {'name': 'bluez_input.AA_BB', 'description': 'Px7 S3', 'monitor_of_sink': 'n/a',
         'volume': {'mono': {'value_percent': '55%'}}},
    ])

    def _pactl(self, stand):
        def antwort(*args):
            if args[:3] == ('-f', 'json', 'list'):
                return self.QUELLEN
            if args[0] == 'get-source-volume':
                return 'Volume: mono: 36045 /  %d%% / -15.58 dB\n        balance 0.00\n' % stand['p']
            if args[0] == 'set-source-volume':
                stand['p'] = int(args[2].rstrip('%'))
                stand['gesetzt'] = args[1]
                return ''
            return None
        return antwort

    def test_lesen_und_anheben(self):
        stand = {'p': 55}
        with patch.object(pegel, '_pactl', side_effect=self._pactl(stand)):
            self.assertEqual(pegel.passenden_endpunkt('Px7 S3'), 'bluez_input.AA_BB')
            self.assertEqual(pegel.aufnahmegeraete(), ['Px7 S3'])
            self.assertEqual(pegel.pegel_pruefen('Px7 S3')[0], 'zu_leise')
            status, meldung, vorher, nachher = pegel.pegel_pruefen('Px7 S3', korrigieren=True)
        self.assertEqual((status, vorher, nachher), ('korrigiert', 55, 100))
        self.assertEqual(stand['gesetzt'], 'bluez_input.AA_BB')

    def test_genauer_treffer_vor_teiltreffer(self):
        quellen = json.dumps([
            {'name': 'alsa_input.a', 'description': 'USB Audio Device Analog Stereo', 'volume': {}},
            {'name': 'alsa_input.b', 'description': 'USB Audio Device Analog Stereo 2', 'volume': {}},
        ])
        with patch.object(pegel, '_pactl', return_value=quellen):
            self.assertEqual(pegel.passenden_endpunkt('USB Audio Device Analog Stereo 2'), 'alsa_input.b')
            self.assertEqual(pegel.passenden_endpunkt('USB Audio Device Analog Stereo'), 'alsa_input.a')

    def test_monitor_nie_und_ohne_pactl_unbekannt(self):
        with patch.object(pegel, '_pactl', side_effect=self._pactl({'p': 90})):
            self.assertIsNone(pegel.passenden_endpunkt('Monitor of HDMI'))
            self.assertEqual(pegel.pegel_pruefen(None)[0], 'ok')
        with patch.object(pegel.shutil, 'which', return_value=None):
            status, meldung, _v, _n = pegel.pegel_pruefen('Px7 S3', korrigieren=True)
        self.assertEqual(status, 'unbekannt')
        self.assertNotIn('Lautstärkemixer', meldung)


class GnomeWartezeit(unittest.TestCase):

    def test_wartezeit_und_nachfrage(self):
        self.assertGreaterEqual(portal.Portal.FREIGABE_WARTEN_S, 300)
        p = portal.Portal(toggle=lambda: None)
        p.session = '/session/1'

        class Var:
            def __init__(self, value):
                self.value = value

        async def request_ja(method, *args, extra=None, warten=6):
            return {'shortcuts': Var([['diktat', {}], ['lernen', {}]])}

        async def request_nein(method, *args, extra=None, warten=6):
            return {'shortcuts': Var([])}

        async def request_fehler(method, *args, extra=None, warten=6):
            raise RuntimeError('kein Portal')

        api = type('Api', (), {'call_list_shortcuts': None})()
        self.assertTrue(asyncio.run(p._kuerzel_gebunden(request_ja, api)))
        self.assertFalse(asyncio.run(p._kuerzel_gebunden(request_nein, api)))
        self.assertFalse(asyncio.run(p._kuerzel_gebunden(request_fehler, api)))


class StarttonNachEchtemTon(unittest.TestCase):

    def setUp(self):
        import sys
        from unittest import mock
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'diktat'))
        import diktat
        self.d = diktat
        for name in ('einfuegen', 'zwischenablage_schreiben'):
            if hasattr(diktat.einfuegen, name):
                p = mock.patch.object(diktat.einfuegen, name, lambda *a, **k: 'OK')
                p.start()
                self.addCleanup(p.stop)

    def test_bloecke_und_warten(self):
        b = self.d._Bloecke()
        self.assertFalse(b.ton_da.is_set())
        a = object.__new__(self.d.Aufnahme)
        a._bloecke = b
        self.assertFalse(a.warte_auf_ton(0.01))
        b.ton_da.set()
        self.assertTrue(a.warte_auf_ton(0.01))

    def _startton(self, plattform, ton_kommt):
        d = object.__new__(self.d.Diktat)
        aufrufe = []

        class Aufn:
            def warte_auf_ton(self, sek):
                aufrufe.append(('warten', sek))
                return ton_kommt
        d.aufnahme = Aufn()
        with patch.object(self.d.sys, 'platform', plattform), \
                patch.object(self.d, 'signal', side_effect=lambda f, ms: aufrufe.append(('ton', f))), \
                patch.object(self.d, 'notiere_spaeter', side_effect=lambda t: aufrufe.append(('log', t))):
            d._startton()
        return aufrufe

    def test_kein_startton_nach_ende_des_laufs(self):
        import threading
        d = object.__new__(self.d.Diktat)
        aufrufe = []
        stopp = threading.Event()

        class Aufn:
            def warte_auf_ton(self, sek):
                stopp.set()
                return True
        d.aufnahme = Aufn()
        with patch.object(self.d.sys, 'platform', 'linux'), \
                patch.object(self.d, 'signal', side_effect=lambda f, ms: aufrufe.append(('ton', f))), \
                patch.object(self.d, 'notiere_spaeter', side_effect=lambda t: aufrufe.append(('log', t))):
            d._startton(stopp)
        self.assertNotIn(('ton', 880), aufrufe)
        self.assertIn(('log', 'TON_DA ohne Startton (Lauf schon beendet)'), aufrufe)

    def test_linux_wartet_windows_nicht(self):
        linux = self._startton('linux', True)
        self.assertEqual(linux[0], ('warten', self.d.STARTTON_WARTEN_S))
        self.assertTrue(linux[1][1].startswith('TON_DA ja'))
        self.assertEqual(linux[-1], ('ton', 880))
        self.assertTrue(self._startton('darwin', False)[1][1].startswith('TON_DA nein'))
        self.assertEqual(self._startton('win32', True), [('ton', 880)])


if __name__ == '__main__':
    unittest.main()
