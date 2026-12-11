import os
os.environ['LOCALSTENO_TASTATUR_DIREKT']='0'  # Portal-Weg prüfen, unabhängig von der Gruppe input
os.environ['TRANSKRIPT_STARTWEICHE']='1'
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from unittest.mock import Mock
from plattform.hotkey.linux import Diktattaste

class Hotkey(unittest.TestCase):
    def test_toggle(self):
        start,stop=Mock(),Mock()
        taste=Diktattaste(start,stop)
        taste._toggle(); start.assert_called_once(); stop.assert_not_called()
        taste._toggle(); stop.assert_called_once()
        self.assertFalse(taste._active)


    def test_input_berechtigung_hinweis(self):
        import types
        from unittest.mock import patch
        notes=[]
        fake=types.SimpleNamespace(list_devices=lambda:['attrappe'],InputDevice=Mock(side_effect=PermissionError()))
        with patch.dict('sys.modules',{'evdev':fake}), patch.dict(os.environ,{'XDG_RUNTIME_DIR':''}), patch('plattform.hotkey._linux_portal.Portal.start',return_value=False):
            taste=Diktattaste(); taste.on_hinweis=notes.append
            self.assertFalse(taste.start())
        self.assertTrue(any('Gruppe input' in x and 'hinzufügen' in x and 'neu anmelden' in x for x in notes))
    def test_portal_fallback_hinweis(self):
        import types
        from unittest.mock import patch
        notes=[]
        with patch.dict('sys.modules',{'evdev':types.SimpleNamespace(list_devices=lambda:[])}), patch.dict(os.environ,{'XDG_RUNTIME_DIR':''}), patch('plattform.hotkey._linux_portal.Portal.start',side_effect=RuntimeError('nicht vorhanden')):
            taste=Diktattaste(); taste.on_hinweis=notes.append
            self.assertFalse(taste.start())
        self.assertIn('diktat-toggle',notes[0]); self.assertIn('System-Tastenkürzel',notes[0])
    def test_portal_bus_fehlt(self):
        from unittest.mock import patch
        from plattform.hotkey._linux_portal import Portal
        notes=[]
        with patch.dict(os.environ,{'DBUS_SESSION_BUS_ADDRESS':''}):
            self.assertFalse(Portal(lambda:None,notes.append).start())
        self.assertIn('Sitzungsbusses fehlt',notes[0]); self.assertIn('diktat-toggle',notes[0])
    def test_portal_abgelehnt(self):
        from unittest.mock import AsyncMock, patch
        from plattform.hotkey._linux_portal import Portal
        notes=[]; p=Portal(lambda:None,notes.append)
        with patch.object(p,'_setup',new=AsyncMock(side_effect=RuntimeError('Freigabe abgelehnt'))): p._run()
        self.assertFalse(p.ok); self.assertIn('abgelehnt',notes[0]); self.assertIn('diktat-toggle',notes[0])


class DirektVorPortal(unittest.TestCase):
    def test_lesbare_tastatur_kommt_vor_dem_portal(self):
        from unittest.mock import patch
        import plattform.hotkey.linux as m
        taste=Diktattaste(Mock(),Mock())
        taste.taste_setzen('rechte_strg')
        with patch.object(m,'_tastatur_lesbar',return_value=True), \
             patch.object(Diktattaste,'_portal_starten') as portal:
            try: taste.start()
            finally: taste.stop()
        portal.assert_not_called()

    def test_gnome_numlock_ergaenzen(self):
        import types
        from unittest.mock import patch
        from plattform.hotkey._linux_portal import gnome_numlock_ergaenzen
        geschrieben=[]
        def fake_run(cmd,**kw):
            if cmd[1]=='read':
                return types.SimpleNamespace(stdout="[('diktat', {'shortcuts': <['KP_Delete']>})]\n")
            geschrieben.append(cmd)
            return types.SimpleNamespace(stdout='')
        with patch('shutil.which',return_value='/usr/bin/dconf'), patch('subprocess.run',side_effect=fake_run):
            self.assertTrue(gnome_numlock_ergaenzen())
        self.assertEqual(len(geschrieben),1)
        self.assertIn("'KP_Delete', 'KP_Decimal'",geschrieben[0][3])


class LernenUeberEvdev(unittest.TestCase):
    def test_strg_plus_diktattaste_lernt_statt_zu_diktieren(self):
        start, lernen = Mock(), Mock()
        taste = Diktattaste(start, Mock(), on_lernen=lernen)
        taste._evdev_ereignis(29, 1)          # linke Strg halten
        taste._evdev_ereignis(83, 1)          # Ziffernblock-Komma
        taste._evdev_ereignis(83, 0)
        taste._evdev_ereignis(29, 0)
        lernen.assert_called_once()
        start.assert_not_called()

    def test_ziffernblock_bleibt_beim_portal(self):
        from unittest.mock import patch
        import plattform.hotkey.linux as m
        taste=Diktattaste(Mock(),Mock())
        taste.taste_setzen('standard')
        with patch.object(m,'_tastatur_lesbar',return_value=True), \
             patch.object(Diktattaste,'_portal_starten',return_value='ok') as portal:
            try: taste.start()
            finally: taste.stop()
        portal.assert_called_once()
