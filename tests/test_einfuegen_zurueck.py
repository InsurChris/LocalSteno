"""EINGABE-ATTRAPPE: Nach dem Diktat steht wieder in der Zwischenablage, was vorher darin war (macOS, Windows).

Keine echte Zwischenablage, kein echter Tastendruck: Zwischenablage und Zeitgeber sind nachgebaut.
Alle Texte frei erfunden.
"""
import ast
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from plattform.einfuegen._zurueck import Rueckgabe  # noqa: E402


class Ablage:
    """Nachgebaute Zwischenablage mit Änderungszähler wie NSPasteboard.changeCount."""
    def __init__(self, inhalt=None):
        self.inhalt, self.stand = inhalt, 1

    def schreiben(self, text):
        self.inhalt, self.stand = text, self.stand + 1
        return True

    def sichern(self):
        return [("text", self.inhalt)] if self.inhalt is not None else []

    def zuruecksetzen(self, sicherung, nur_wenn_stand=None):
        if nur_wenn_stand is not None and self.stand != nur_wenn_stand:
            return False
        self.inhalt, self.stand = sicherung[0][1], self.stand + 1
        return True

    def leeren(self, nur_wenn_stand=None):
        if nur_wenn_stand is not None and self.stand != nur_wenn_stand:
            return False
        self.inhalt, self.stand = None, self.stand + 1
        return True


class Uhr:
    """Zeitgeber-Attrappe: läuft erst, wenn der Test es sagt."""
    def __init__(self):
        self.alle = []

    def __call__(self, nach_s, ziel):
        uhr = self

        class T:
            daemon = False
            abgesagt = False

            def start(self):
                uhr.alle.append(self)

            def cancel(self):
                self.abgesagt = True

            def laufen(self):
                if not self.abgesagt:
                    ziel()
        return T()

    def ablaufen(self):
        for t in list(self.alle):
            t.laufen()


def rueckgabe(ablage, uhr):
    return Rueckgabe(ablage.sichern, lambda: ablage.stand, ablage.zuruecksetzen, ablage.leeren, timer=uhr)


class Grundfaelle(unittest.TestCase):
    def test_vorheriger_text_kommt_zurueck(self):
        ablage, uhr = Ablage("vorher kopiert"), Uhr()
        r = rueckgabe(ablage, uhr)
        sicherung = r.vorher()
        ablage.schreiben("Diktierter Satz.")
        r.spaeter(sicherung)
        self.assertEqual(ablage.inhalt, "Diktierter Satz.")      # Zielprogramm liest noch
        uhr.ablaufen()
        self.assertEqual(ablage.inhalt, "vorher kopiert")

    def test_leere_ablage_wird_wieder_leer(self):
        ablage, uhr = Ablage(None), Uhr()
        r = rueckgabe(ablage, uhr)
        sicherung = r.vorher()
        ablage.schreiben("Diktierter Satz.")
        r.spaeter(sicherung)
        uhr.ablaufen()
        self.assertIsNone(ablage.inhalt)

    def test_fremdes_kopieren_wird_nicht_ueberschrieben(self):
        ablage, uhr = Ablage("vorher kopiert"), Uhr()
        r = rueckgabe(ablage, uhr)
        sicherung = r.vorher()
        ablage.schreiben("Diktierter Satz.")
        r.spaeter(sicherung)
        ablage.schreiben("inzwischen selbst kopiert")
        uhr.ablaufen()
        self.assertEqual(ablage.inhalt, "inzwischen selbst kopiert")

    def test_zwei_schnelle_diktate_behalten_die_urspruengliche_sicherung(self):
        ablage, uhr = Ablage("vorher kopiert"), Uhr()
        r = rueckgabe(ablage, uhr)
        s1 = r.vorher()
        ablage.schreiben("Erstes Diktat.")
        r.spaeter(s1)
        s2 = r.vorher()                       # Rückgabe des ersten Diktats lief noch nicht
        ablage.schreiben("Zweites Diktat.")
        r.spaeter(s2)
        uhr.ablaufen()
        self.assertEqual(ablage.inhalt, "vorher kopiert")

    def test_unlesbare_sicherung_fasst_nichts_an(self):
        ablage, uhr = Ablage("vorher kopiert"), Uhr()

        def kaputt():
            raise OSError("belegt")
        r = Rueckgabe(kaputt, lambda: ablage.stand, ablage.zuruecksetzen, ablage.leeren, timer=uhr)
        sicherung = r.vorher()
        self.assertIsNone(sicherung)
        ablage.schreiben("Diktierter Satz.")
        self.assertIsNone(r.spaeter(sicherung))
        uhr.ablaufen()
        self.assertEqual(ablage.inhalt, "Diktierter Satz.")


class MacEinfuegen(unittest.TestCase):
    """Ablauf von einfuegen() am Mac mit nachgebauter Zwischenablage und ohne ⌘ V."""

    def test_einfuegen_gibt_die_zwischenablage_zurueck(self):
        from plattform.einfuegen import lade
        m = lade("macos").modul()
        ablage, uhr = Ablage("vorher kopiert"), Uhr()
        tasten = []
        with patch.multiple(m, fenster_lebt=lambda z: True, _bedienungshilfen=lambda: True,
                            hole_fenster_nach_vorn=lambda z: True, _warte_bis_vorn=lambda z: None,
                            _zeichen_vor_cursor=lambda z: None, zwischenablage_schreiben=ablage.schreiben,
                            _cmd_taste=tasten.append, _RUECKGABE=rueckgabe(ablage, uhr)):
            self.assertEqual(m.einfuegen("Diktierter Satz.", object()), "OK")
            self.assertEqual(tasten, [9])
            self.assertEqual(ablage.inhalt, "Diktierter Satz.")
            uhr.ablaufen()
        self.assertEqual(ablage.inhalt, "vorher kopiert")

    def test_ohne_tastendruck_bleibt_der_text_zum_selbst_einfuegen(self):
        from plattform.einfuegen import lade
        m = lade("macos").modul()
        ablage, uhr = Ablage("vorher kopiert"), Uhr()

        def scheitert(_):
            raise OSError("kein Tastendruck")
        with patch.multiple(m, fenster_lebt=lambda z: True, _bedienungshilfen=lambda: True,
                            hole_fenster_nach_vorn=lambda z: True, _warte_bis_vorn=lambda z: None,
                            _zeichen_vor_cursor=lambda z: None, zwischenablage_schreiben=ablage.schreiben,
                            _cmd_taste=scheitert, _RUECKGABE=rueckgabe(ablage, uhr)):
            self.assertEqual(m.einfuegen("Diktierter Satz.", object()), "TASTENDRUCK_FEHLGESCHLAGEN")
            uhr.ablaufen()
        self.assertEqual(ablage.inhalt, "Diktierter Satz.")


class WindowsQuelle(unittest.TestCase):
    """Das Windows-Modul lädt user32 beim Import; hier wird der Ablauf im Quelltext geprüft."""

    def test_einfuegen_sichert_vorher_und_gibt_nach_erfolg_zurueck(self):
        quelle = (WURZEL / "plattform" / "einfuegen" / "windows.py").read_text(encoding="utf-8")
        baum = ast.parse(quelle)
        fn = next(n for n in baum.body if isinstance(n, ast.FunctionDef) and n.name == "einfuegen")
        text = ast.get_source_segment(quelle, fn)
        self.assertLess(text.index("sicherung = _RUECKGABE.vorher()"), text.rindex("_schreiben_mit_warten(text)"))
        self.assertLess(text.index('return "TASTENDRUCK_FEHLGESCHLAGEN"'), text.index("_RUECKGABE.spaeter(sicherung)"))
        self.assertIn("_RUECKGABE = _Rueckgabe(", quelle)


if __name__ == "__main__":
    unittest.main()
