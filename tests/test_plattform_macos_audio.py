import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from plattform.audio import lade
import plattform.audio.macos as audio
from plattform._weiche import aktuelle_plattform


def _nur_im_runner(bedarf):
    if os.environ.get('GITHUB_ACTIONS') != 'true' or aktuelle_plattform() != 'macos':
        raise unittest.SkipTest('nur im CI-Runner (braucht %s)' % bedarf)


class Audio(unittest.TestCase):
    def test_formatkonstanten(self):
        self.assertEqual(audio.paFloat32, 0x00000001)
        self.assertEqual(audio.paInt32, 0x00000002)
        self.assertEqual(audio.paInt16, 0x00000008)

    def test_pyaudio_modul(self):
        mod = lade('macos').pyaudio_modul()
        self.assertIs(mod.PyAudio, audio._Pa)
        self.assertEqual(mod.paFloat32, 0x00000001)

    def test_make_pa_und_listen(self):
        _nur_im_runner('sounddevice')
        pa = audio.make_pa()
        self.assertIsInstance(pa, audio._Pa)
        eingaenge = audio.list_input_devices(pa)
        self.assertIsInstance(eingaenge, list)
        for e in eingaenge:
            self.assertEqual(len(e), 4)
        mic = audio.default_mic_index(pa)
        self.assertTrue(mic is None or isinstance(mic, int))
        loop = audio.default_loopback_index(pa)
        self.assertTrue(loop is None or isinstance(loop, int))

    def test_hilfsmodule(self):
        api = lade('macos')
        pegel = api.hilfsmodul('aufnahmepegel')
        status, hinweis, vorher, nachher = pegel.pegel_pruefen(None)
        self.assertEqual(status, 'unbekannt')
        self.assertIsInstance(hinweis, str)
        ws = api.hilfsmodul('wiedergabesitzungen')
        self.assertEqual(ws.mixer_text(), '')
        dg = api.hilfsmodul('diktat_geraet')
        self.assertEqual(len(dg.kennung('Test')), 8)

    def test_probe_aufnehmen_ablehnung(self):
        with self.assertRaises(ValueError):
            audio.probe_aufnehmen(0, 'nie.wav')

    def test_systemton_hinweis(self):
        self.assertIn('Systemeinstellungen', audio._systemton_hinweis())
        self.assertIn('Systemaudioaufnahme', audio._systemton_hinweis())

    def test_mikrofon_hinweis(self):
        self.assertIn('Systemeinstellungen', audio._mikrofon_hinweis())
        self.assertIn('Mikrofon', audio._mikrofon_hinweis())


if __name__ == '__main__':
    unittest.main()
