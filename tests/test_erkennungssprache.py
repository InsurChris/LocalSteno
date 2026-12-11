"""Erkennungssprache (Erstwahl nach Oberfläche + Speichern) und dynamisches Lernkürzel."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "diktat"))

import sprache  # noqa: E402
import diktat as dk  # noqa: E402
import diktat_oberflaeche as ober  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402


class TestDiktatErkennungssprache(unittest.TestCase):
    def tearDown(self):
        sprache.aktuelle.cache_clear()

    def test_erstwahl_folgt_oberflaeche_ohne_ini(self):
        with tempfile.TemporaryDirectory() as tmp:
            fehlend = os.path.join(tmp, "diktat.ini")
            with patch.object(dk, "EINSTELLUNGEN", fehlend):
                for ui, erwartet in (("de", "de"), ("en", "en")):
                    sprache.aktuelle.cache_clear()
                    with patch.dict(os.environ, {"LOCALSTENO_SPRACHE": ui}):
                        cfg = dk.einstellungen_lesen()
                        self.assertEqual(cfg["sprache"], erwartet)

    def test_gespeicherte_sprache_bleibt_erhalten(self):
        with tempfile.TemporaryDirectory() as tmp:
            ini = os.path.join(tmp, "diktat.ini")
            with open(ini, "w", encoding="utf-8") as f:
                f.write("[diktat]\nsprache = auto\n")
            with patch.object(dk, "EINSTELLUNGEN", ini):
                sprache.aktuelle.cache_clear()
                with patch.dict(os.environ, {"LOCALSTENO_SPRACHE": "en"}):
                    cfg = dk.einstellungen_lesen()
                    self.assertEqual(cfg["sprache"], "auto")

    def test_erkennungssprache_auto_ergibt_none(self):
        inst = dk.Diktat.__new__(dk.Diktat)
        inst.cfg = {"sprache": "auto"}
        self.assertIsNone(inst._erkennungssprache())
        inst.cfg = {"sprache": "en"}
        self.assertEqual(inst._erkennungssprache(), "en")
        inst.cfg = {"sprache": "de"}
        self.assertEqual(inst._erkennungssprache(), "de")

    def test_diktat_menue_bietet_erkennungssprache(self):
        _app = QApplication.instance() or QApplication([])
        d = MagicMock()
        d.cfg = {"sprache": "en", "diktattaste": "standard"}
        d._ja.return_value = True
        d.autostart_stufe.return_value = "aus"
        menue = QMenu()
        akt = ober.menue_bauen(menue, d, fassung="0.9.0")
        self.assertIn(("sprache", "de"), akt)
        self.assertIn(("sprache", "en"), akt)
        self.assertIn(("sprache", "auto"), akt)
        self.assertTrue(akt[("sprache", "en")].isChecked())
        self.assertFalse(akt[("sprache", "de")].isChecked())


class TestLernkuerzelDynamisch(unittest.TestCase):
    def _fake_hk(self, frei_nr=None, name="F9", sonder=()):
        return types.SimpleNamespace(
            FREIE_TASTE=True,
            DIKTATTASTEN={
                "standard": ("Ziffernblock-Dezimaltaste", None, False, False),
                "rechte_alt": ("Rechte Alt-Taste (AltGr)", 0xA5, True, True),
                "rechte_strg": ("Rechte Strg-Taste", 0xA3, True, False),
            },
            SONDERTASTEN_NUMMERN=frozenset(sonder),
            STRG_CODES=frozenset((29, 97)),
            freie_nummer=lambda w: frei_nr if str(w).startswith("frei:") else None,
            diktattaste_name=lambda w, z="": name if str(w).startswith("frei:") else (
                "Ziffernblock-Dezimaltaste" if w in ("", "standard") else w
            ),
        )

    def test_windows_standard_frei_und_steuertaste(self):
        hk = self._fake_hk(frei_nr=120, name="F9", sonder=(0xA3, 0xA5))
        d_std = types.SimpleNamespace(cfg={"diktattaste": "standard"}, taste=None)
        self.assertEqual(ober.lernen_schalter_text(d_std, hk=hk, plattform="win32"),
                         "Lernen per Strg + Ziffernblock-Dezimaltaste")
        d_f9 = types.SimpleNamespace(cfg={"diktattaste": "frei:120"}, taste=None)
        self.assertEqual(ober.lernen_schalter_text(d_f9, hk=hk, plattform="win32"),
                         "Lernen per Strg + F9")
        d_alt = types.SimpleNamespace(cfg={"diktattaste": "rechte_alt"}, taste=None)
        self.assertEqual(ober.lernen_schalter_text(d_alt, hk=hk, plattform="win32"),
                         "Lernen (mit dieser Steuertaste kein Kürzel)")

    def test_linux_portal_und_evdev(self):
        hk = self._fake_hk(frei_nr=67, name="F9")
        d_portal = types.SimpleNamespace(cfg={"diktattaste": "standard"},
                                         taste=types.SimpleNamespace(backend="portal"))
        self.assertEqual(ober.lernen_schalter_text(d_portal, hk=hk, plattform="linux"),
                         "Lernen per Portal-Kürzel (Standard: Strg + F9)")
        d_evdev = types.SimpleNamespace(cfg={"diktattaste": "frei:67"},
                                        taste=types.SimpleNamespace(backend="evdev"))
        self.assertEqual(ober.lernen_schalter_text(d_evdev, hk=hk, plattform="linux"),
                         "Lernen per Strg + F9")
        d_strg = types.SimpleNamespace(cfg={"diktattaste": "rechte_strg"},
                                       taste=types.SimpleNamespace(backend="evdev"))
        self.assertEqual(ober.lernen_schalter_text(d_strg, hk=hk, plattform="linux"),
                         "Lernen (mit dieser Steuertaste kein Kürzel)")

    def test_macos_bleibt_control(self):
        d = types.SimpleNamespace(cfg={"diktattaste": "standard"}, taste=None)
        self.assertEqual(ober.lernen_schalter_text(d, plattform="darwin"),
                         "Lernen per Control + Diktattaste")


class TestLiveGuiErkennungssprache(unittest.TestCase):
    def _run_gui_check(self, ui_lang, daten, waehle=None):
        import json
        import subprocess
        code = r'''
import json, os, sys
from unittest.mock import patch
sys.path.insert(0, os.environ["WURZEL"])
from PySide6.QtWidgets import QApplication
import transkript_gui as gui
app = QApplication.instance() or QApplication([])
with patch.object(gui.MainWindow, "_start_level_monitors", lambda self: None):
    w = gui.MainWindow()
    app.processEvents()
    vorher = w.lang_combo.currentData()
    waehle = os.environ.get("TEST_WAEHLE", "")
    if waehle:
        w._select_data(w.lang_combo, waehle)
        w._save_settings(announce=False)
    nachher = w.lang_combo.currentData()
    w.close()
print("@@" + json.dumps({"vorher": vorher, "nachher": nachher}))
'''
        env = dict(os.environ, TRANSKRIPT_STARTWEICHE="1", QT_QPA_PLATFORM="offscreen",
                   LOCALSTENO_SPRACHE=ui_lang, LOCALSTENO_DATEN=daten, WURZEL=str(WURZEL),
                   TEST_WAEHLE=waehle or "")
        r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=120)
        zeilen = [z for z in r.stdout.splitlines() if z.startswith("@@")]
        if not zeilen:
            raise AssertionError(r.stderr[-2000:])
        return json.loads(zeilen[0][2:])

    def test_erstwahl_und_dauerhaftes_speichern(self):
        with tempfile.TemporaryDirectory() as d_en:
            r1 = self._run_gui_check("en", d_en)
            self.assertEqual(r1["vorher"], "en")
            r2 = self._run_gui_check("en", d_en, waehle="de+en")
            self.assertEqual(r2["nachher"], "de+en")
            r3 = self._run_gui_check("en", d_en)
            self.assertEqual(r3["vorher"], "de+en")
        with tempfile.TemporaryDirectory() as d_de:
            r4 = self._run_gui_check("de", d_de)
            self.assertEqual(r4["vorher"], "de")


if __name__ == "__main__":
    unittest.main()
