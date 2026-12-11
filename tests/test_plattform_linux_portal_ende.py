import asyncio
import os
os.environ['LOCALSTENO_TASTATUR_DIREKT']='0'  # Portal-Weg prüfen, unabhängig von der Gruppe input
import sys
import threading
import types
import unittest
from unittest.mock import PropertyMock, patch

os.environ.setdefault('TRANSKRIPT_STARTWEICHE', '1')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _KurzesWarten(threading.Event):
    def wait(self, timeout=None):
        return super().wait(0.2 if timeout and timeout > 0.2 else timeout)


class Befund3PortalStopBeiOffenemDialog(unittest.TestCase):
    def test_stop_meldet_keine_ablehnung(self):
        from plattform.hotkey._linux_portal import Portal
        hinweise = []
        p = Portal(lambda: None, on_hinweis=hinweise.append, on_druck=lambda r: None)
        p.ready = _KurzesWarten()

        async def dialog_offen():
            await asyncio.sleep(3600)
        p._setup = dialog_offen
        with patch.dict(os.environ, {'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/attrappe'}):
            self.assertFalse(p.start())
        self.assertTrue(p.wartet)
        p.stop()
        self.assertFalse(p.thread.is_alive(), 'der Portal-Faden muss mit stop() enden')
        self.assertIsNone(p.error)
        self.assertFalse([h for h in hinweise if 'abgelehnt' in h], hinweise)

    def test_echter_fehler_wird_weiter_gemeldet(self):
        from plattform.hotkey._linux_portal import Portal
        hinweise = []
        p = Portal(lambda: None, on_hinweis=hinweise.append)
        p.ready = _KurzesWarten()

        async def kaputt():
            raise RuntimeError('Portal-Zustimmung fehlt')
        p._setup = kaputt
        with patch.dict(os.environ, {'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/attrappe'}):
            self.assertFalse(p.start())
        p.thread.join(2)
        self.assertIn('Portal-Zustimmung fehlt', p.error or '')
        self.assertTrue([h for h in hinweise if 'abgelehnt' in h])


class Befund4StartBeiWartendemPortal(unittest.TestCase):
    def _taste(self):
        from plattform.hotkey.linux import Diktattaste
        evdev_attrappe = types.SimpleNamespace(list_devices=lambda: [])
        p = patch.dict('sys.modules', {'evdev': evdev_attrappe})
        p.start(); self.addCleanup(p.stop)
        return Diktattaste(on_start=lambda: None, on_stop=lambda: None,
                           on_abbruch=lambda: None, on_bestaetigt=lambda: None)

    def test_wartendes_portal_ohne_rueckfall_zaehlt_als_gestartet(self):
        from plattform.hotkey import _linux_portal
        taste = self._taste()
        umgebung = {k: v for k, v in os.environ.items() if k != 'XDG_RUNTIME_DIR'}
        with patch.object(_linux_portal.Portal, 'start', return_value=False), \
             patch.object(_linux_portal.Portal, 'wartet', new_callable=PropertyMock, return_value=True), \
             patch.object(_linux_portal.Portal, 'stop'), \
             patch.dict(os.environ, umgebung, clear=True):
            self.assertTrue(taste.start())
        self.assertEqual(taste.backend, 'portal-wartet')
        self.assertIsNotNone(taste._portal, 'das wartende Portal bleibt am Leben')

    def test_ohne_portal_und_ohne_rueckfall_bleibt_false(self):
        from plattform.hotkey import _linux_portal
        taste = self._taste()
        umgebung = {k: v for k, v in os.environ.items() if k != 'XDG_RUNTIME_DIR'}
        with patch.object(_linux_portal.Portal, 'start', return_value=False), \
             patch.object(_linux_portal.Portal, 'wartet', new_callable=PropertyMock, return_value=False), \
             patch.object(_linux_portal.Portal, 'stop'), \
             patch.dict(os.environ, umgebung, clear=True):
            self.assertFalse(taste.start())
        self.assertIsNone(taste.backend)


if __name__ == '__main__':
    unittest.main()
