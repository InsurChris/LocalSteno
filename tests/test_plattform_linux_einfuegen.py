import os
os.environ['TRANSKRIPT_STARTWEICHE']='1'
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from unittest.mock import patch
from plattform.einfuegen import linux as m

class Einfuegen(unittest.TestCase):
    def setUp(self):
        m._letztes_einfuegen=None
        self.addCleanup(setattr,m,'_letztes_einfuegen',None)
    def test_x11(self):
        with patch.object(m.shutil,'which',return_value='/attrappe'), patch.dict(os.environ,{'WAYLAND_DISPLAY':''}), patch.object(m,'_run',return_value='') as run:
            self.assertEqual(m.einfuegen('synthetisch',123),'OK')
            self.assertIn(['xdotool','key','--clearmodifiers','ctrl+v'],[c.args[0] for c in run.call_args_list])
    def test_wayland_fallback(self):
        with patch.dict(os.environ,{'WAYLAND_DISPLAY':'attrappe'}), patch.object(m,'_run',return_value=''), patch.object(m.shutil,'which',return_value=None), patch.object(m.os,'access',return_value=False):
            self.assertEqual(m.einfuegen('synthetisch','wayland-fokus'),'TASTENDRUCK_FEHLGESCHLAGEN')
    def test_wayland_uinput(self):
        with patch.dict(os.environ,{'WAYLAND_DISPLAY':'attrappe'}), patch.object(m,'_run',return_value=''), patch.object(m.os,'access',return_value=True), patch.object(m,'_uinput_strg_v') as u:
            self.assertEqual(m.einfuegen('synthetisch','wayland-fokus'),'OK')
            u.assert_called_once()
    def test_zwischenablage_bleibt_erhalten(self):
        ablage={'inhalt':'vorher'}
        def schreiben(text): ablage['inhalt']=text; return True
        with patch.dict(os.environ,{'WAYLAND_DISPLAY':'attrappe'}), patch.object(m,'ZURUECK_NACH_S',0), \
             patch.object(m,'zwischenablage_lesen',side_effect=lambda: ablage['inhalt']), \
             patch.object(m,'zwischenablage_schreiben',side_effect=schreiben), \
             patch.object(m.os,'access',return_value=True), patch.object(m,'_uinput_strg_v'):
            self.assertEqual(m.einfuegen('synthetisch','wayland-fokus'),'OK')
            self.assertEqual(ablage['inhalt'],'vorher')
    def test_zwischenablage_fremd_geaendert_bleibt(self):
        ablage={'inhalt':'vorher'}
        def schreiben(text): ablage['inhalt']=text; return True
        def taste(): ablage['inhalt']='inzwischen kopiert'
        with patch.dict(os.environ,{'WAYLAND_DISPLAY':'attrappe'}), patch.object(m,'ZURUECK_NACH_S',0), \
             patch.object(m,'zwischenablage_lesen',side_effect=lambda: ablage['inhalt']), \
             patch.object(m,'zwischenablage_schreiben',side_effect=schreiben), \
             patch.object(m.os,'access',return_value=True), patch.object(m,'_uinput_strg_v',side_effect=taste):
            self.assertEqual(m.einfuegen('synthetisch','wayland-fokus'),'OK')
            self.assertEqual(ablage['inhalt'],'inzwischen kopiert')
    def test_markierung_primary(self):
        with patch.dict(os.environ,{'WAYLAND_DISPLAY':'attrappe'}), patch.object(m,'_run',return_value=' Prüfwort ') as run:
            self.assertEqual(m.markierung_kopieren('wayland-fokus'),('Prüfwort','OK'))
            self.assertEqual(run.call_args.args[0],['wl-paste','--primary','--no-newline'])
        with patch.dict(os.environ,{'WAYLAND_DISPLAY':'attrappe'}), patch.object(m,'_run',return_value=''):
            self.assertEqual(m.markierung_kopieren('wayland-fokus'),(None,'NICHTS_MARKIERT'))
    def test_leer_blockiert(self):
        with patch.object(m.shutil,'which',return_value='/attrappe'), patch.object(m,'zwischenablage_schreiben',return_value=False) as clip:
            self.assertEqual(m.einfuegen('',None),'LEER')
            clip.assert_not_called()
            self.assertEqual(m.einfuegen('x',None),'ZWISCHENABLAGE_BLOCKIERT')


    def test_x11_werkzeuge_fehlen(self):
        import io
        from contextlib import redirect_stderr
        for paket in ('xclip','xdotool'):
            out=io.StringIO()
            with patch.dict(os.environ,{'WAYLAND_DISPLAY':''}), patch.object(m.shutil,'which',side_effect=lambda name: None if name==paket else '/attrappe'), redirect_stderr(out):
                self.assertEqual(m.einfuegen('synthetisch',123),'WERKZEUG_FEHLT')
            self.assertIn(paket,out.getvalue()); self.assertIn('über die Paketverwaltung installieren',out.getvalue())
