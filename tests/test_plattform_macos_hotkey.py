import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from unittest.mock import patch
from plattform.hotkey import lade
from plattform._weiche import aktuelle_plattform


def _nur_im_runner(bedarf):
    if os.environ.get('GITHUB_ACTIONS') != 'true' or aktuelle_plattform() != 'macos':
        raise unittest.SkipTest('nur im CI-Runner (braucht %s)' % bedarf)


class Hotkey(unittest.TestCase):
    def test_helfer(self):
        m = lade('macos').modul()
        self.assertFalse(m.modifier_gehalten())
        self.assertFalse(m.nur_strg_gehalten())
        self.assertTrue(m.ist_diktattaste(m.VK_DECIMAL, 0x53, 0))
        self.assertTrue(m.ist_diktattaste(m.VK_DELETE, 0x53, 0))
        self.assertFalse(m.ist_diktattaste(0x41, 0x1E, 0))

    def test_toggle(self):
        _nur_im_runner('pynput')
        from pynput.keyboard import Key
        m = lade('macos').modul()
        starts, stops = [], []
        taste = m.Diktattaste(on_start=lambda: starts.append(1),
                              on_stop=lambda: stops.append(1))
        taste._on_press(Key.delete)
        self.assertEqual(starts, [1])
        self.assertEqual(stops, [])
        taste._on_release(Key.delete)
        self.assertEqual(stops, [1])
        taste._on_press(Key.delete)
        self.assertEqual(starts, [1, 1])
        taste._on_release(Key.delete)
        self.assertEqual(stops, [1, 1])

    def test_fremde_taste(self):
        _nur_im_runner('pynput')
        from pynput.keyboard import Key
        m = lade('macos').modul()
        starts = []
        taste = m.Diktattaste(on_start=lambda: starts.append(1))
        taste._on_press(Key.enter)
        self.assertEqual(starts, [])

    def test_eingabeueberwachung_hinweis(self):
        m = lade('macos').modul()
        hinweise = []
        taste = m.Diktattaste()
        taste.on_hinweis = lambda t: hinweise.append(t)
        with patch.object(m, 'eingabeueberwachung_erlaubt', return_value=False):
            self.assertFalse(taste.start())
        self.assertTrue(hinweise)
        self.assertIn('Eingabeüberwachung', hinweise[0])
        self.assertIn('Systemeinstellungen', hinweise[0])


if __name__ == '__main__':
    unittest.main()
