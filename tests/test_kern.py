"""Kern ohne Ton und ohne Modell: Vorlagen, Wortlisten, Filter, Prüfung der Zusammenfassung.

Alle Beispiele sind erfunden.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

import transkript_core as core


class Ordner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = patch.dict(os.environ, {"LOCALSTENO_DATEN": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)


class Vorlagen(Ordner):
    def test_erster_start_legt_alles_im_benutzerordner_an(self):
        ziel = Path(core.ensure_default_profiles())
        self.assertTrue(str(ziel).startswith(self.tmp.name))
        for name in (next(iter(core.DEFAULT_PROFILE_FILES)), "fachbegriffe.txt", "namenskorrekturen.txt",
                     "halluzinationen.txt", core.INSTRUCTIONS_FILENAME):
            self.assertTrue((ziel / name).is_file(), name)
        self.assertEqual(core.list_profiles()[0].name, "Standard")

    def test_eigene_aenderung_bleibt_erhalten(self):
        ziel = Path(core.ensure_default_profiles())
        (ziel / "05-todos.md").write_text("meins", encoding="utf-8")
        core.ensure_default_profiles()
        self.assertEqual((ziel / "05-todos.md").read_text(encoding="utf-8"), "meins")

    def test_jede_vorlage_traegt_protokoll_und_zusatz(self):
        for name, text in core.DEFAULT_PROFILE_FILES.items():
            p = core.parse_profile(text, name)
            self.assertIn("{transkript}", p.prompt, name)
            self.assertIn("{zusatz}", p.prompt, name)
            self.assertIn("{teile}", p.reduce_prompt, name)


class Wortlisten(Ordner):
    def test_ohne_eigene_begriffe_kein_hinweis_an_das_modell(self):
        core.ensure_default_profiles()
        self.assertEqual(core.fachbegriffe_laden(), "")

    def test_eigene_begriffe(self):
        ziel = Path(core.ensure_default_profiles())
        (ziel / "fachbegriffe.txt").write_text("# Kopf\nNordstern\n\nLastenheft\n", encoding="utf-8")
        self.assertEqual(core.fachbegriffe_laden(), "Nordstern, Lastenheft.")

    def test_korrekturliste_wirkt_und_beispiele_sind_aus(self):
        ziel = Path(core.ensure_default_profiles())
        self.addCleanup(core.load_name_corrections)
        self.assertEqual(core.load_name_corrections(), [])
        (ziel / "namenskorrekturen.txt").write_text("Nort Stern = Nordstern\n", encoding="utf-8")
        core.load_name_corrections()
        self.assertEqual(core.apply_name_corrections("Das Projekt Nort Stern läuft."),
                         "Das Projekt Nordstern läuft.")


class Pruefung(unittest.TestCase):
    PROTOKOLL = "Ich: Das Angebot kostet 1.200 Euro. Gegenüber: Ich prüfe es bis Freitag."

    def test_gedeckte_zusammenfassung(self):
        self.assertEqual(core.audit_summary_semantics(
            self.PROTOKOLL, "Das Angebot kostet 1.200 Euro, das Gegenüber prüft es bis Freitag."), ())

    def test_erfundene_zahl_und_erfundene_genehmigung(self):
        befund = core.audit_summary_semantics(
            self.PROTOKOLL, "Das Angebot über 1.500 Euro wurde genehmigt.")
        self.assertIn("UNSUPPORTED_NUMBER", befund)
        self.assertIn("APPROVAL_UNSUPPORTED", befund)

    def test_vorschlag_ist_keine_vereinbarung(self):
        self.assertIn("DECISION_STATE_OVERCLAIMED", core.audit_summary_semantics(
            "Ich: Wir könnten uns am Montag treffen.", "Ein Treffen am Montag ist vereinbart."))


class Dokumentenordner(unittest.TestCase):
    def test_xdg_ordner_unter_linux(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".config").mkdir()
            (Path(d) / "Papiere").mkdir()
            (Path(d) / ".config" / "user-dirs.dirs").write_text(
                'XDG_DOCUMENTS_DIR="$HOME/Papiere"\n', encoding="utf-8")
            with patch.dict(os.environ, {"HOME": d, "USERPROFILE": d}):
                os.environ.pop("XDG_CONFIG_HOME", None)
                self.assertEqual(core.default_transcript_dir(),
                                 os.path.join(d, "Papiere", "Transkripte"))


if __name__ == "__main__":
    unittest.main()
