"""Gehärtete Mac-Sprechertrennung (diar_stdin / VBx-Offline, RAM-stdin-Pipe, 0 Tondateien).

Prüft auf allen Systemen (Windows, macOS, Linux):
1. Statische Härtung von main.swift (nur offline, ModelHub.offlineMode, 0 Download-/Legacy-Pfade),
   Package.swift, diar_vbx_sha256.txt, diar_einrichten.sh, App.spec und diar_lizenzen/.
2. Python-Integration (_macos_nemotron): Erkennung, graceful Fallback ohne Helfer/Modelle,
   Übergabe per stdin-Pipe, 0 Tempdateien, Abbruch, Zeitdeckel, Fehler-Rückfall.
3. Vollständige englische Übersetzung der neuen Mac-Meldungen und GUI-Texte.
"""
import os
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("TRANSKRIPT_STARTWEICHE", "1")
WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from plattform.rechenwerk import _macos_nemotron as m  # noqa: E402

ATTRAPPE_PY = r'''
import json, os, sys, time
args = sys.argv[1:]
daten = sys.stdin.buffer.read()
art = os.environ.get("DIAR_ATTRAPPE", "ok")
if art == "haengt":
    time.sleep(60)
if art == "fehler":
    sys.stderr.write("kaputt\n")
    sys.exit(2)
if art == "leer":
    print(json.dumps({"segments": []}))
    sys.exit(0)
print("Fortschritt 50 %")
print(json.dumps({
    "args": args,
    "bytes": len(daten),
    "offline_env": os.environ.get("HF_HUB_OFFLINE", ""),
    "segments": [
        {"start": 0.0, "end": 1.0, "speaker": "S1"},
        {"start": 1.0, "end": 2.0, "speaker": "S2"},
    ],
}))
'''


def _attrappe_bauen(ordner: Path):
    """Erstellt eine ausführbare Helfer-Attrappe (Unix: direktes Skript, Windows: Platzhalter + Python-Skript)."""
    skript = ordner / "_diar_attrappe.py"
    skript.write_text(ATTRAPPE_PY, encoding="utf-8")
    if sys.platform == "win32":
        helfer = ordner / "diar_stdin"
        helfer.write_text("attrappe", encoding="utf-8")
        return helfer, skript
    helfer = ordner / "diar_stdin"
    helfer.write_text(f"#!{sys.executable}\n" + ATTRAPPE_PY, encoding="utf-8")
    helfer.chmod(helfer.stat().st_mode | stat.S_IXUSR)
    return helfer, skript


class StatischeHaertung(unittest.TestCase):
    def test_main_swift_strikt_offline_ohne_download_und_altmodi(self):
        pfad = WURZEL / "packaging" / "macos" / "diar_stdin" / "Sources" / "diar_stdin" / "main.swift"
        self.assertTrue(pfad.is_file(), str(pfad))
        text = pfad.read_text(encoding="utf-8")
        self.assertIn("ModelHub.offlineMode = true", text)
        self.assertIn("OfflineDiarizerModels.load(", text)
        self.assertIn("FileHandle.standardInput", text)
        self.assertIn('arg("--modus", "offline")', text)
        klein = text.lower()
        for verboten in ("streaming", "sortformer", "nemotron3", "loadfromhuggingface",
                         "diarizermodels.download", "huggingface", "download"):
            self.assertNotIn(verboten, klein, f"Verbotener Begriff in main.swift: {verboten}")

    def test_package_swift_pinnt_fluidaudio_revision_und_trait(self):
        pfad = WURZEL / "packaging" / "macos" / "diar_stdin" / "Package.swift"
        text = pfad.read_text(encoding="utf-8")
        self.assertIn("ee78635d23d52379117554ba72358b65a0612447", text)
        self.assertIn('traits: ["Diarizer"]', text)

    def test_vbx_pruefsummen_vollstaendig_und_ohne_altgewichte(self):
        pfad = WURZEL / "packaging" / "macos" / "diar_vbx_sha256.txt"
        zeilen = [z.strip() for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]
        self.assertEqual(len(zeilen), 24)
        dateien = []
        for z in zeilen:
            self.assertRegex(z, r"^[0-9a-f]{64}  [A-Za-z0-9._/-]+$")
            dateien.append(z.split("  ", 1)[1])
        for pflicht in m._MODELL_TEILE:
            self.assertTrue(any(d == pflicht or d.startswith(pflicht + "/") for d in dateien), pflicht)
        alles = "\n".join(dateien).lower()
        for verboten in ("pyannote_segmentation", "wespeaker", "sortformer", "nemotron"):
            self.assertNotIn(verboten, alles)

    def test_diar_lizenzen_vollstaendig(self):
        ordner = WURZEL / "packaging" / "macos" / "diar_lizenzen"
        for name in ("LIESMICH.md", "FluidAudio-Apache-2.0.md", "VBx-Apache-2.0.md",
                     "fastcluster-BSD-2-Clause.md", "VBx-Offline-Modelle-CC-BY-4.0.md"):
            self.assertTrue((ordner / name).is_file(), name)

    def test_skripte_und_spec_optional_und_sha256_geprueft(self):
        einr = (WURZEL / "packaging" / "macos" / "diar_einrichten.sh").read_text(encoding="utf-8")
        self.assertIn("shasum -a 256 -c", einr)
        self.assertIn("--download", einr)
        self.assertIn("--optional", einr)
        self.assertIn("df2625ac79a7ac6b65ad868fee6d80f320da4232", einr)
        self.assertIn(".fluidaudio-revision", einr)
        inst = (WURZEL / "packaging" / "macos" / "installieren.sh").read_text(encoding="utf-8")
        self.assertIn("--mit-diar", inst)
        self.assertIn("diar_einrichten.sh", inst)
        spec = (WURZEL / "packaging" / "macos" / "App.spec").read_text(encoding="utf-8")
        self.assertIn("diar_stdin", spec)
        self.assertIn("diar_lizenzen", spec)
        self.assertIn(".fluidaudio-revision", spec)


class DiarStdinIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.helfer, self.skript = _attrappe_bauen(root)
        self.modelle = root / "modelle"
        sd = self.modelle / "speaker-diarization"
        sd.mkdir(parents=True)
        for t in m._MODELL_TEILE:
            if t.endswith(".mlmodelc"):
                (sd / t).mkdir()
            else:
                (sd / t).write_text("{}", encoding="utf-8")
        (sd / m._REVISIONSDATEI).write_text("df2625ac79a7ac6b65ad868fee6d80f320da4232\n", encoding="utf-8")
        self.tmpdir = root / "tmpdir"
        self.tmpdir.mkdir()
        self.daten = root / "daten"
        self.daten.mkdir()
        umg = patch.dict(os.environ, {
            "TRANSKRIPT_DIAR_STDIN": str(self.helfer),
            "TRANSKRIPT_DIAR_MODELLE": str(self.modelle),
            "LOCALSTENO_DATEN": str(self.daten),
            "TMPDIR": str(self.tmpdir),
            "DIAR_ATTRAPPE": "ok",
        })
        umg.start()
        self.addCleanup(umg.stop)
        self.melden = patch("plattform._macos_hinweise.melden").start()
        patch.object(m, "_REPO_WURZEL", root / "leer-repo").start()
        self.addCleanup(patch.stopall)
        import numpy as np
        self.pcm = bytearray(
            (np.random.default_rng(7).standard_normal(16000 * 2) * 3000).astype("<i2").tobytes()
        )
        self.prozesse = []
        self.aufrufe = []
        echt = subprocess.Popen

        def spion(befehl, *a, **k):
            self.aufrufe.append(list(befehl))
            if sys.platform == "win32" and befehl and befehl[0] == str(self.helfer):
                befehl = [sys.executable, str(self.skript), *befehl[1:]]
            p = echt(befehl, *a, **k)
            self.prozesse.append(p)
            return p

        patch.object(m.subprocess, "Popen", side_effect=spion).start()

    def _lauf(self, **k):
        return m.run_helper(self.pcm, k.pop("cancel", threading.Event()), **k)

    def test_verfuegbar_und_graceful_fallback_ohne_popup(self):
        self.assertTrue(m.nemotron_available())
        self.assertEqual(m.nemotron_paths(), (str(self.helfer), str(self.modelle)))
        self.assertIn("LocalSteno", m._app_support()) if not os.environ.get("LOCALSTENO_DATEN") else None
        self.melden.assert_not_called()

        # Ohne Helfer oder unvollständiges Modell: sauber False, kein Start-Popup
        (self.modelle / "speaker-diarization" / "plda-parameters.json").unlink()
        self.assertFalse(m.nemotron_available())
        self.melden.assert_not_called()

        hinweise = []
        with self.assertRaises(RuntimeError):
            self._lauf(on_hinweis=hinweise.append)
        self.assertEqual(len(hinweise), 1)
        self.assertIn("diar_stdin", hinweise[0])

    def test_app_support_nutzt_localsteno_ohne_fremdnamen(self):
        with patch.dict(os.environ, {"LOCALSTENO_DATEN": ""}):
            pfad = m._app_support()
        self.assertTrue(pfad.endswith("LocalSteno"), pfad)

    def test_ton_geht_ueber_stdin_ohne_tempdateien(self):
        vorher = sorted(os.listdir(self.tmpdir))
        gesehen = {}
        alt = m._letzte_json_zeile

        def mit(text):
            d = alt(text)
            gesehen.update(d)
            return d

        with patch.object(m, "_letzte_json_zeile", side_effect=mit), \
                patch("tempfile.mkstemp", side_effect=AssertionError("mkstemp")), \
                patch("tempfile.mkdtemp", side_effect=AssertionError("mkdtemp")), \
                patch("tempfile.NamedTemporaryFile", side_effect=AssertionError("NamedTemporaryFile")):
            antwort = self._lauf()
        self.assertTrue(antwort["ok"])
        self.assertEqual(antwort["segments"], [[0.0, 1.0, "S1"], [1.0, 2.0, "S2"]])
        self.assertEqual(gesehen.get("bytes"), len(self.pcm))
        self.assertEqual(gesehen.get("offline_env"), "1")
        aufruf = self.aufrufe[0]
        self.assertEqual(aufruf[0], str(self.helfer))
        self.assertEqual(aufruf[aufruf.index("--modus") + 1], "offline")
        self.assertEqual(aufruf[aufruf.index("--format") + 1], "s16")
        self.assertEqual(aufruf[aufruf.index("--modelle") + 1], str(self.modelle))
        self.assertFalse(any(str(a).endswith((".wav", ".json", ".pcm")) for a in aufruf))
        self.assertEqual(sorted(os.listdir(self.tmpdir)), vorher)
        self.assertEqual(vorher, [])

    def test_fehler_und_leeres_ergebnis(self):
        os.environ["DIAR_ATTRAPPE"] = "fehler"
        with self.assertRaises(RuntimeError):
            self._lauf()
        self.assertIsNotNone(self.prozesse[0].poll())

        os.environ["DIAR_ATTRAPPE"] = "leer"
        with self.assertRaises(ValueError):
            self._lauf()

    def test_abbruch_und_zeitdeckel_beenden_helfer_und_geben_puffer_frei(self):
        os.environ["DIAR_ATTRAPPE"] = "haengt"
        cancel = threading.Event()
        threading.Timer(0.3, cancel.set).start()
        t0 = time.monotonic()
        with self.assertRaises(InterruptedError):
            self._lauf(cancel=cancel)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertIsNotNone(self.prozesse[-1].poll())

        with self.assertRaises(TimeoutError):
            self._lauf(timeout=0.3)
        self.assertIsNotNone(self.prozesse[-1].poll())
        # Puffer muss danach ohne BufferError leerbar sein
        self.pcm.clear()
        self.assertEqual(len(self.pcm), 0)

    def test_abbruch_vor_start_startet_keinen_prozess(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            self._lauf(cancel=cancel)
        self.assertEqual(self.prozesse, [])


class MacDiarUebersetzung(unittest.TestCase):
    def test_neue_texte_vollstaendig_englisch(self):
        import sprache
        from tests.test_sprache import DEUTSCH, ERLAUBT
        sprache.aktuelle.cache_clear()
        self.addCleanup(sprache.aktuelle.cache_clear)
        texte = [
            "Sprecher nach dem Termin\nneu zuordnen (FluidAudio)",
            ("Optionaler Nachlauf nach dem Termin auf dem Apple-Chip (FluidAudio, VBx-Offline), "
             "höchstens 10 Minuten. Der Ton geht nur über den Arbeitsspeicher an den Helfer "
             "„diar_stdin“ und wird nicht als Datei gespeichert. Fehlt der Helfer oder sein Modell, "
             "ist der Haken ausgegraut (Einrichtung: packaging/macos/diar_einrichten.sh). Bei "
             "Fehlern bleibt die bisherige Sprecherzuordnung erhalten."),
            m._diar_hinweis(),
            "diar_stdin oder Modell fehlt",
            "Sprecher-Nachlauf (diar_stdin + VBx-Offline)",
            "Sprecher-Nachlauf (diar_stdin) nicht eingerichtet (optional, siehe docs/macos.md)",
            "Sprecher nach dem Termin mit FluidAudio neu zugeordnet.",
            "Sprecher mit FluidAudio neu zugeordnet.",
        ]
        with patch.dict(os.environ, {"LOCALSTENO_SPRACHE": "en"}):
            for de in texte:
                en = sprache.tr(de)
                self.assertNotEqual(en, de, f"Nicht übersetzt: {de}")
                self.assertIsNone(DEUTSCH.search(ERLAUBT.sub("", en)), f"Deutscher Rest: {en}")


if __name__ == "__main__":
    unittest.main()
