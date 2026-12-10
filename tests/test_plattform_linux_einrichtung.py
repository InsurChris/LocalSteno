"""Linux-Einrichtung, soweit ohne Linux prüfbar: Menüeinträge, Einfügekürzel, Skripte."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from plattform.autostart import linux as start
from plattform.einfuegen import linux as einfuegen


class Menue(unittest.TestCase):
    def test_zwei_eintraege_mit_der_kennung_als_dateiname(self):
        with tempfile.TemporaryDirectory() as d:
            ziele = start.programmeintraege_schreiben("/opt/mit leer", d)
            self.assertEqual([z.name for z in ziele],
                             [start.APP_ID + ".desktop", start.DIKTAT_APP_ID + ".desktop"])
            text = ziele[1].read_text(encoding="utf-8")
            self.assertIn('Exec="/opt/mit leer/packaging/linux/start.sh" --diktat', text.replace("\\", "/"))
            self.assertIn("Terminal=false", text)


class Wayland(unittest.TestCase):
    def _aufrufe(self, umgebung, wtype_geht=True):
        aufrufe = []

        def lauf(args, text=None):
            aufrufe.append(list(args))
            if args[0] == "wtype" and not wtype_geht:
                raise subprocess.CalledProcessError(1, args)
            return ""
        with patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0", **umgebung}), \
                patch.object(einfuegen, "_run", lauf), \
                patch.object(einfuegen.os, "access", lambda *_a: False), \
                patch.object(einfuegen.shutil, "which", lambda p: "/usr/bin/" + p):
            ergebnis = einfuegen._einfuegen_roh("Hallo", "wayland-fokus")
        # Zwischenablage-Aufrufe (Sichern/Wiederherstellen) sind hier nicht Gegenstand
        return ergebnis, [a for a in aufrufe if a and a[0] not in ("wl-copy", "wl-paste")]

    def test_wtype(self):
        ergebnis, aufrufe = self._aufrufe({"LOCALSTENO_EINFUEGEN": ""})
        self.assertEqual(ergebnis, "OK")
        self.assertEqual(aufrufe[-1], ["wtype", "-M", "ctrl", "-k", "v", "-m", "ctrl"])

    def test_terminal_mit_umschalt(self):
        _e, aufrufe = self._aufrufe({"LOCALSTENO_EINFUEGEN": "terminal"})
        self.assertIn("shift", aufrufe[-1])

    def test_scheitert_wtype_wie_unter_gnome_kommt_ydotool(self):
        ergebnis, aufrufe = self._aufrufe({"LOCALSTENO_EINFUEGEN": ""}, wtype_geht=False)
        self.assertEqual((ergebnis, aufrufe[-1][0]), ("OK", "ydotool"))


@unittest.skipIf(sys.platform == "win32", "Shell-Skripte")
class Skripte(unittest.TestCase):
    def test_syntax(self):
        for skript in (WURZEL / "packaging" / "linux").glob("*.sh"):
            self.assertEqual(subprocess.run(["sh", "-n", str(skript)]).returncode, 0, skript.name)

    def test_unbekannte_option_bricht_ab_in_beiden_sprachen(self):
        for sprache, text in (("de", "Unbekannte Option"), ("en", "Unknown option")):
            r = subprocess.run(["sh", str(WURZEL / "packaging/linux/installieren.sh"), "--quatsch"],
                               capture_output=True, text=True,
                               env=dict(os.environ, LOCALSTENO_SPRACHE=sprache))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(text, r.stderr)

    def test_sprache_folgt_dem_system(self):
        for lang, text in (("de_DE.UTF-8", "Bitte zuerst"), ("en_GB.UTF-8", "Please run")):
            with tempfile.TemporaryDirectory() as heim:
                umgebung = {k: v for k, v in os.environ.items()
                            if k not in ("LOCALSTENO_SPRACHE", "LC_ALL", "LC_MESSAGES", "XDG_DATA_HOME")}
                r = subprocess.run(["sh", str(WURZEL / "packaging/linux/start.sh")], capture_output=True,
                                   text=True, env=dict(umgebung, HOME=heim, LANG=lang))
            self.assertIn(text, r.stderr)


if __name__ == "__main__":
    unittest.main()
