"""Prüft den Hinweis im Fenster „Korrekturen lernen“, wenn kein Eintrag angehakt ist."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "diktat"))

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402
import diktat_lernen as lernen  # noqa: E402
import diktat_oberflaeche as oberflaeche  # noqa: E402
import sprache  # noqa: E402


class TestKorrekturFensterHinweis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._app = QApplication.instance() or QApplication([])

    def test_uebernehmen_ohne_haken_zeigt_hinweis_und_schliesst_nicht(self):
        uebernommen = []
        paar = lernen.Paar("Falschwort", "Richtigwort")
        dlg = oberflaeche.KorrekturFenster([paar], on_uebernehmen=uebernommen.append)
        try:
            self.assertTrue(dlg.hinweis.isHidden())
            dlg.uebernehmen.click()
            self.assertEqual(uebernommen, [])
            self.assertEqual(dlg.result(), 0)
            self.assertFalse(dlg.hinweis.isHidden())
            self.assertEqual(dlg.hinweis.text(), sprache.tr("Bitte zuerst mindestens einen Eintrag anhaken."))

            _paar, haken, _ziel = dlg.zeilen[0]
            haken.setChecked(True)
            self.assertTrue(dlg.hinweis.isHidden())
            self.assertEqual(dlg.hinweis.text(), "")

            dlg.uebernehmen.click()
            self.assertEqual(len(uebernommen), 1)
            self.assertEqual(uebernommen[0][0][0].falsch, "Falschwort")
            self.assertEqual(dlg.result(), QDialog.Accepted)
        finally:
            dlg.close()

    def test_alle_vorhanden_zeigt_passenden_hinweis(self):
        uebernommen = []
        paar = lernen.Paar("Alt", "Neu", vorhanden=True)
        dlg = oberflaeche.KorrekturFenster([paar], on_uebernehmen=uebernommen.append)
        try:
            dlg.uebernehmen.click()
            self.assertEqual(uebernommen, [])
            self.assertEqual(dlg.result(), 0)
            self.assertFalse(dlg.hinweis.isHidden())
            self.assertEqual(dlg.hinweis.text(), sprache.tr("Alle Einträge sind schon eingetragen."))
        finally:
            dlg.close()

    def test_hinweistexte_de_und_en(self):
        sprache.aktuelle.cache_clear()
        try:
            with patch.dict(os.environ, {"LOCALSTENO_SPRACHE": "de"}):
                self.assertEqual(
                    sprache.tr("Bitte zuerst mindestens einen Eintrag anhaken."),
                    "Bitte zuerst mindestens einen Eintrag anhaken.",
                )
                self.assertEqual(
                    sprache.tr("Alle Einträge sind schon eingetragen."),
                    "Alle Einträge sind schon eingetragen.",
                )
            sprache.aktuelle.cache_clear()
            with patch.dict(os.environ, {"LOCALSTENO_SPRACHE": "en"}):
                self.assertEqual(
                    sprache.tr("Bitte zuerst mindestens einen Eintrag anhaken."),
                    "Please tick at least one entry first.",
                )
                self.assertEqual(
                    sprache.tr("Alle Einträge sind schon eingetragen."),
                    "All entries are already listed.",
                )
        finally:
            sprache.aktuelle.cache_clear()

    def test_warnungen_werden_uebersetzt(self):
        from PySide6.QtWidgets import QLabel
        paare = [lernen.Paar("123", "456", list(lernen.warnungen("123", "456", "123")))]
        dlg = oberflaeche.KorrekturFenster(paare)
        try:
            warn_texte = [w.text() for w in dlg.findChildren(QLabel) if w.objectName() == "warnung" and w.text()]
            self.assertGreaterEqual(len(warn_texte), 2)
            for wt in warn_texte:
                self.assertTrue(wt.startswith("⚠ "), wt)
                if sprache.englisch():
                    self.assertNotIn("kürzer", wt)
                    self.assertNotIn("reine Zahl", wt)
                    self.assertNotIn("steht auch in deiner", wt)
        finally:
            dlg.close()


if __name__ == "__main__":
    unittest.main()
