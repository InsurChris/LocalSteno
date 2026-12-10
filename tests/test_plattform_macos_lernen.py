"""EINGABE-ATTRAPPE: Lernfunktion am Mac (Control + Diktattaste und Menüpunkt).

Kein echter Tastendruck, keine echte Zwischenablage: Tasten kommen als Attrappen-Objekte mit `vk`, der Zustand der
Zusatztasten und das Kopieren der Markierung (`markierung_kopieren`) sind ersetzt. Alle Texte frei erfunden, die
Korrekturlisten liegen in einem Wegwerfordner.
"""
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ.setdefault('TRANSKRIPT_OLLAMA_AUTOSTART', '0')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'diktat'))

from plattform.hotkey import lade  # noqa: E402

m = lade('macos').modul()
STANDARD = 117          # fn + ⌫ (Vorgabe), keine Zusatztaste


def taste(vk):
    return types.SimpleNamespace(vk=vk)


class Kuerzelregel(unittest.TestCase):
    def test_nur_control(self):
        self.assertTrue(m.nur_control_zur_taste({STANDARD}, {'ctrl'}))
        self.assertFalse(m.nur_control_zur_taste({STANDARD}, set()))
        self.assertFalse(m.nur_control_zur_taste({STANDARD}, {'ctrl', 'cmd'}))
        self.assertFalse(m.nur_control_zur_taste({STANDARD}, {'ctrl', 'shift'}))
        self.assertFalse(m.nur_control_zur_taste({STANDARD}, {'ctrl', 'alt'}))

    def test_diktattaste_als_zusatztaste(self):
        # rechte Wahltaste als Diktattaste: ihr eigenes Bit zaehlt nicht als andere Zusatztaste
        self.assertTrue(m.nur_control_zur_taste({61}, {'ctrl', 'alt'}))
        self.assertFalse(m.nur_control_zur_taste({61}, {'ctrl', 'alt', 'cmd'}))
        # rechte Control-Taste als Diktattaste: kein Lern-Kuerzel, nur Menue
        self.assertFalse(m.nur_control_zur_taste({62}, {'ctrl'}))

    def test_systemzustand_ist_lesbar(self):
        # liest nur den Zustand der Zusatztasten (keine Eingabe), darf nie werfen
        self.assertIsInstance(m._zusatztasten(), set)


class Diktattaste(unittest.TestCase):
    def setUp(self):
        self.ereignisse = []
        self.gelernt = threading.Event()
        self.t = m.Diktattaste(on_start=lambda: self.ereignisse.append('start'),
                               on_stop=lambda: self.ereignisse.append('stop'),
                               on_lernen=lambda: (self.ereignisse.append('lernen'), self.gelernt.set()))
        self.t.on_hinweis = lambda text: None
        self.t.taste_setzen('standard')
        self.t.lernen_aktiv = True

    def druck(self, gehalten, wiederholungen=0):
        with patch.object(m, '_zusatztasten', return_value=set(gehalten)):
            self.t._on_press(taste(STANDARD))
            for _ in range(wiederholungen):
                self.t._on_press(taste(STANDARD))
            self.gelernt.wait(1.0)
            self.t._on_release(taste(STANDARD))
        time.sleep(0.05)

    def test_control_lernt_statt_zu_diktieren(self):
        self.druck({'ctrl'}, wiederholungen=3)
        self.assertEqual(self.ereignisse, ['lernen'])
        self.assertFalse(self.t._active)
        self.assertFalse(self.t._lernen_bis_hoch)

    def test_ohne_control_normales_diktat(self):
        self.druck(set())
        self.assertEqual(self.ereignisse, ['start', 'stop'])

    def test_abgeschaltet_kein_lernen(self):
        self.t.lernen_aktiv = False
        self.druck({'ctrl'})
        self.assertEqual(self.ereignisse, ['start', 'stop'])

    def test_vorgabe_aus_bis_diktat_es_setzt(self):
        self.assertFalse(m.Diktattaste().lernen_aktiv)

    def test_danach_wieder_diktat(self):
        self.druck({'ctrl'})
        self.druck(set())
        self.assertEqual(self.ereignisse, ['lernen', 'start', 'stop'])


class Oberflaeche(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        import diktat_oberflaeche as o
        cls.o = o

    def diktat(self, lernen='ja'):
        aufrufe = []
        d = types.SimpleNamespace(cfg={'korrektur_lernen': lernen, 'diktattaste': 'standard'}, aufrufe=aufrufe)
        d._ja = lambda s: str(d.cfg.get(s, '')).lower() in ('ja', '1', 'true')
        d.einstellung_setzen = lambda s, w: d.cfg.__setitem__(s, w)
        d.auf_lernen = lambda aus_menue=False: aufrufe.append(aus_menue)
        d.autostart_stufe = lambda: 'aus'
        d.autostart_waehlen = lambda s: s
        d.korrekturdatei_fachbegriffe = lambda: os.devnull
        d.nutzung_ordner = lambda: os.devnull
        return d

    def test_schalter_heisst_wie_das_kuerzel(self):
        namen = dict((s, t) for t, s in self.o.SCHALTER)
        self.assertEqual(namen['korrektur_lernen'], 'Lernen per Control + Diktattaste')

    def test_menuepunkt_lernt_aus_dem_menue(self):
        from PySide6.QtWidgets import QMenu
        d = self.diktat()
        menue = QMenu()
        akt = self.o.menue_bauen(menue, d, fassung='x')
        punkt = akt[('lernen', None)]
        from sprache import tr
        self.assertEqual(punkt.text(), tr('Korrektur aus Markierung lernen'))   # je nach --sprache de/en
        self.assertTrue(punkt.isEnabled())
        punkt.trigger()
        self.assertEqual(d.aufrufe, [True])
        akt[('korrektur_lernen', None)].setChecked(False)
        self.assertFalse(punkt.isEnabled())

    def test_menuepunkt_aus_wenn_lernen_aus(self):
        from PySide6.QtWidgets import QMenu
        menue = QMenu()
        akt = self.o.menue_bauen(menue, self.diktat('nein'), fassung='x')
        self.assertFalse(akt[('lernen', None)].isEnabled())

    def test_englische_texte(self):
        import sprache_en
        for de in ('Lernen per Control + Diktattaste', 'Korrektur aus Markierung lernen',
                   'Lernen abgebrochen: zuerst das Programm mit der Markierung nach vorn holen',
                   'keine Markierung gefunden', 'kein letztes Diktat zum Vergleichen'):
            with self.subTest(text=de):
                self.assertIn(de, sprache_en.TEXTE)


class Ablauf(unittest.TestCase):
    """Echter Lernweg des Diktats (Vergleich, Fenster-Auswahl, Eintragen) mit Attrappe statt ⌘ C."""

    @classmethod
    def setUpClass(cls):
        import diktat as dk
        import diktat_lernen as lernen
        cls.dk, cls.lernen = dk, lernen

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        d = object.__new__(self.dk.Diktat)
        d.letztes = self.lernen.LetztesDiktat(600)
        d.meldungen = []
        d._melde_kurz = d.meldungen.append
        d.fenster = []
        d.zeige_fenster = d.fenster.append
        d.korrekturen_neu_laden = lambda: None
        self.d = d
        p = patch.object(self.dk, 'KORREKTUR_ORDNER', self.ordner.name)
        p.start()
        self.addCleanup(p.stop)
        q = patch.dict(os.environ, {'HOME': self.ordner.name, 'LOCALAPPDATA': self.ordner.name})
        q.start()
        self.addCleanup(q.stop)

    def test_von_markierung_bis_wortliste(self):
        self.d.letztes.merken('Termin mit Frau Zorbinski wegen der Konfiguratzion.')
        markiert = 'Termin mit Frau Zorbinsky wegen der Konfiguration.'
        einfuegen = types.SimpleNamespace(vordergrundfenster=lambda: 'ZIEL', ist_eigenes_programm=lambda z: False,
                                          markierung_kopieren=lambda ziel: (markiert, 'OK'))
        with patch.object(self.dk, 'einfuegen', einfuegen), patch.object(self.dk, 'LERNEN_MENUE_WARTEN_S', 0):
            self.d._lernen_aus_menue()
        self.assertEqual(len(self.d.fenster), 1, self.d.meldungen)
        paare = {(p.falsch, p.richtig): p for p in self.d.fenster[0]}
        self.assertIn(('Konfiguratzion', 'Konfiguration'), paare)
        self.assertIn(('Zorbinski', 'Zorbinsky'), paare)
        from diktat_oberflaeche import ZIEL_PERSONENNAME
        auswahl = [(paare[('Konfiguratzion', 'Konfiguration')], 'fach'),
                   (paare[('Zorbinski', 'Zorbinsky')], ZIEL_PERSONENNAME)]
        self.assertEqual(self.d.korrekturen_uebernehmen(auswahl), 2)
        fach = Path(self.ordner.name, 'namenskorrekturen.txt').read_text(encoding='utf-8')
        person = Path(self.ordner.name, 'personennamen.txt').read_text(encoding='utf-8')
        self.assertIn('Konfiguratzion = Konfiguration', fach)
        self.assertIn('Zorbinski = Zorbinsky', person)
        self.assertNotIn('Zorbinski', fach)
        self.assertEqual(self.d.meldungen[-1], 'gelernt: 2 Korrekturen')

    def test_eigenes_programm_vorn_bricht_ab(self):
        self.d.letztes.merken('Ein erfundener Satz.')
        kopiert = []
        einfuegen = types.SimpleNamespace(vordergrundfenster=lambda: 'DIKTAT', ist_eigenes_programm=lambda z: True,
                                          markierung_kopieren=lambda ziel: kopiert.append(ziel) or ('x', 'OK'))
        with patch.object(self.dk, 'einfuegen', einfuegen), patch.object(self.dk, 'LERNEN_MENUE_WARTEN_S', 0):
            self.d._lernen_aus_menue()
        self.assertEqual(kopiert, [])
        self.assertEqual(self.d.meldungen, [self.dk._LERNTEXTE['KEIN_ZIEL']])

    def test_eigenes_programm_erkennung(self):
        from plattform.einfuegen import macos as e
        self.assertTrue(e.ist_eigenes_programm(types.SimpleNamespace(processIdentifier=lambda: os.getpid())))
        self.assertFalse(e.ist_eigenes_programm(types.SimpleNamespace(processIdentifier=lambda: 1)))
        self.assertFalse(e.ist_eigenes_programm(None))


if __name__ == '__main__':
    unittest.main()
