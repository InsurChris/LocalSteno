import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from plattform.einfuegen import lade
from plattform.einfuegen.macos import _bedienungshilfen_text
from plattform._weiche import aktuelle_plattform


def _nur_im_runner(bedarf):
    if os.environ.get('GITHUB_ACTIONS') != 'true' or aktuelle_plattform() != 'macos':
        raise unittest.SkipTest('nur im CI-Runner (braucht %s)' % bedarf)


class Einfuegen(unittest.TestCase):
    def test_leer(self):
        m = lade('macos').modul()
        self.assertEqual(m.einfuegen('', None), 'LEER')

    def test_ziel_weg(self):
        m = lade('macos').modul()
        self.assertEqual(m.einfuegen('text', None), 'ZIEL_WEG')

    def test_helfer(self):
        m = lade('macos').modul()
        self.assertFalse(m.ist_terminal('klasse', 'exe'))
        self.assertEqual(m.modifier_loslassen(), [])
        self.assertFalse(m.fenster_lebt(None))

    def test_zwischenablage_rundtrip(self):
        _nur_im_runner('AppKit')
        m = lade('macos').modul()
        self.assertTrue(m.zwischenablage_schreiben('hallo'))
        self.assertEqual(m.zwischenablage_lesen(), 'hallo')

    def test_abstand_zwischen_diktaten(self):
        m = lade('macos').modul()
        self.assertEqual(m.mit_abstand('Ich arbeite.', '.'), ' Ich arbeite.')
        self.assertEqual(m.mit_abstand('Ich arbeite.', 'c'), ' Ich arbeite.')
        self.assertEqual(m.mit_abstand('Ich arbeite.', ' '), 'Ich arbeite.')
        self.assertEqual(m.mit_abstand('Ich arbeite.', '\n'), 'Ich arbeite.')
        self.assertEqual(m.mit_abstand('Ich arbeite.', None), 'Ich arbeite.')
        self.assertEqual(m.mit_abstand('Ich arbeite.', '('), 'Ich arbeite.')
        self.assertEqual(m.mit_abstand('Ich arbeite.', '„'), 'Ich arbeite.')
        self.assertEqual(m.mit_abstand(', und dann', 'a'), ', und dann')
        self.assertEqual(m.mit_abstand('', 'a'), '')

    def test_kein_abstand_ohne_lesbaren_cursor(self):
        m = lade('macos').modul()
        self.assertIsNone(m._zeichen_vor_cursor(None))

    def test_bedienungshilfen_text(self):
        text = _bedienungshilfen_text()
        self.assertIn('Bedienungshilfen', text)
        self.assertIn('Systemeinstellungen', text)


if __name__ == '__main__':
    unittest.main()
