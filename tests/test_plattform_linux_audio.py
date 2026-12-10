import os
os.environ['TRANSKRIPT_STARTWEICHE']='1'
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from unittest.mock import patch,Mock
from plattform.audio import lade

class Audio(unittest.TestCase):
    def test_monitor(self):
        from plattform.audio.linux import monitor_name
        with patch('subprocess.run',return_value=Mock(stdout='sink-test\n')) as run:
            self.assertEqual(monitor_name(),'sink-test.monitor')
            self.assertEqual(run.call_args.args[0],['pactl','get-default-sink'])
    def test_hilfen(self):
        for name in ('aufnahmepegel','diktat_geraet','wiedergabesitzungen'):
            self.assertIn('_linux_',lade('linux').hilfsmodul(name).__name__)
        with self.assertRaises(ValueError): lade('linux').hilfsmodul('windows')


    def test_standard_sink_fehlt(self):
        from plattform.audio.linux import monitor_name
        with patch('subprocess.run',return_value=Mock(stdout='')):
            with self.assertRaisesRegex(RuntimeError,'Kein Standard-Sink.*Bitte PulseAudio.*auswählen'): monitor_name()
    def test_mixer_hinweis(self):
        from plattform.audio import _linux_aufnahmepegel as m
        with patch.object(m,'_pactl',return_value=None):
            status,meldung,_v,_n=m.pegel_pruefen(None)
        self.assertEqual(status,'unbekannt')
        self.assertNotIn('Lautstärkemixer prüfen',meldung)
