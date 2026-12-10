"""Word-Export: python-docx samt Vorlage default.docx gehört in jede Einrichtung und in den Mac-Bau."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))


class Einrichtung(unittest.TestCase):
    def test_paket_in_allen_systemen(self):
        for system in ("linux", "macos", "windows"):
            text = (WURZEL / f"requirements-{system}.txt").read_text(encoding="utf-8")
            self.assertIn("python-docx", text, system)

    def test_mac_bau_nimmt_paket_und_vorlage_mit(self):
        spec = (WURZEL / "packaging" / "macos" / "App.spec").read_text(encoding="utf-8")
        self.assertIn('"docx"', spec)
        self.assertIn('collect_data_files("docx")', spec)

    def test_pruefung_meldet_fehlendes_paket(self):
        self.assertIn('"docx"', (WURZEL / "pruefen.py").read_text(encoding="utf-8"))


@unittest.skipUnless(importlib.util.find_spec("docx"), "python-docx nicht installiert")
class Export(unittest.TestCase):
    def test_vorlage_vorhanden_und_export_lesbar(self):
        import docx
        vorlage = Path(docx.__file__).parent / "templates" / "default.docx"
        self.assertTrue(vorlage.is_file())
        import transkript_core as core
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "probe.md"
            md.write_text("# Probe\n\n**10:00:01 Ich:** Ein erfundener Satz.\n", encoding="utf-8")
            ziel = Path(d) / "probe.docx"
            core.export_docx(str(md), str(ziel))
            text = "\n".join(p.text for p in docx.Document(str(ziel)).paragraphs)
        self.assertIn("Ein erfundener Satz.", text)


if __name__ == "__main__":
    unittest.main()
