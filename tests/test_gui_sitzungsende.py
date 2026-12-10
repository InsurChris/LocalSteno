import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUELLE = (ROOT / 'transkript_gui.py').read_text(encoding='utf-8')


def _funktion(name):
    baum = ast.parse(QUELLE)
    knoten = next(k for k in baum.body if isinstance(k, ast.FunctionDef) and k.name == name)
    ns = {}
    exec(ast.get_source_segment(QUELLE, knoten), ns)
    return ns[name]


class Sitzungsende(unittest.TestCase):
    def test_mac_quelle_beenden(self):
        zeile, quelle = _funktion('sitzungsende_meldung')('darwin')
        self.assertEqual(quelle, 'Beenden (⌘Q/Dock/Abmelden)')
        self.assertTrue(zeile.startswith('SITZUNGSENDE macOS'))

    def test_windows_und_linux_unveraendert(self):
        f = _funktion('sitzungsende_meldung')
        for plattform in ('win32', 'linux'):
            zeile, quelle = f(plattform)
            self.assertEqual(quelle, 'Betriebssystem')
            self.assertEqual(zeile, 'SITZUNGSENDE Betriebssystem meldet Abmelden oder Herunterfahren')

    def test_main_nutzt_die_meldung(self):
        self.assertIn('zeile, quelle = sitzungsende_meldung(sys.platform)', QUELLE)
        self.assertIn('ende_setzen("Sitzungsende", quelle)', QUELLE)


if __name__ == '__main__':
    unittest.main()
