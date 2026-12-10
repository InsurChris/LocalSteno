"""Zusagen aus dem README: nichts ungefragt speichern, nichts ungefragt senden."""
import ast
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
os.environ["QT_QPA_PLATFORM"] = "offscreen"
WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

# Einzige Stellen, die Ton in eine Datei schreiben dürfen. Wer hier etwas ergänzt, braucht
# einen ausdrücklichen Schalter in der Oberfläche, der bei jedem Start aus ist.
TON_IN_DATEI = {
    "transkript_core.py": "eigener Mikrofonmitschnitt und Messmodus, je Sitzung eingeschaltet",
    "diktat/diktat_nutzung.py": "eigene Diktate aufheben, Vorgabe 0 Tage",
    "plattform/audio/linux.py": "Probeaufnahme für diktat_varianten.py --aufnehmen",
    "plattform/audio/macos.py": "Probeaufnahme für diktat_varianten.py --aufnehmen",
    "plattform/audio/windows.py": "Probeaufnahme für diktat_varianten.py --aufnehmen",
}


def quellen():
    for p in sorted(WURZEL.rglob("*.py")):
        rel = p.relative_to(WURZEL).as_posix()
        if not rel.startswith(("tests/", "packaging/", ".", "venv/")):
            yield rel, p.read_text(encoding="utf-8")


class KeinTonAufDerPlatte(unittest.TestCase):
    def test_tondateien_entstehen_nur_an_bekannten_stellen(self):
        funde = set()
        for rel, text in quellen():
            for n in ast.walk(ast.parse(text)):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                        and n.func.attr == "open" and isinstance(n.func.value, ast.Name)
                        and n.func.value.id in ("wave", "_wave")
                        and any(isinstance(a, ast.Constant) and "w" in str(a.value) for a in n.args[1:])):
                    funde.add(rel)
        self.assertEqual(funde, set(TON_IN_DATEI))

    def test_mitschnitt_messmodus_und_einwilligung_starten_immer_aus(self):
        from PySide6.QtWidgets import QApplication
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"LOCALSTENO_DATEN": d}):
            (Path(d) / "transkription.ini").write_text(
                "[General]\nmitschnitt=true\nmessmodus=true\nconsent=true\n", encoding="utf-8")
            import transkript_gui as gui
            app = QApplication.instance() or QApplication([])
            with patch.object(gui.MainWindow, "_start_level_monitors", lambda self: None):
                fenster = gui.MainWindow()
                app.processEvents()
            try:
                self.assertFalse(fenster.mitschnitt_check.isChecked())
                self.assertFalse(fenster.messmodus_check.isChecked())
                self.assertFalse(fenster.consent.isChecked())
                self.assertFalse(fenster.start_btn.isEnabled())
                fenster.consent.setChecked(True)
                fenster.mitschnitt_check.setChecked(True)
                fenster._save_settings(announce=False)
                fenster.settings.sync()
                gespeichert = (Path(d) / "transkription.ini").read_text(encoding="utf-8")
                for wort in ("mitschnitt=true", "messmodus=true", "consent=true", "einwilligung=true"):
                    self.assertNotIn(wort, gespeichert)
                fenster._save_settings(announce=True)   # Knopf „Einstellungen speichern“
                fenster.settings.sync()
                gespeichert = (Path(d) / "transkription.ini").read_text(encoding="utf-8")
                self.assertIn("einwilligung=true", gespeichert)
                for wort in ("mitschnitt=true", "messmodus=true"):
                    self.assertNotIn(wort, gespeichert)
            finally:
                fenster.close()
                app.processEvents()

    def test_diktat_hebt_nichts_auf(self):
        text = (WURZEL / "diktat" / "diktat.py").read_text(encoding="utf-8")
        self.assertIn('"nutzung_aufheben_tage": "0"', text)


class NichtsSenden(unittest.TestCase):
    def _konsole(self, *werte):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run(
                [sys.executable, str(WURZEL / "transkript_live.py"), "--out-dir", d, *werte],
                env=dict(os.environ, HF_HOME=d, LOCALSTENO_DATEN=d, PYTHONIOENCODING="utf-8"),
                stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        return r.returncode, r.stderr.decode("utf-8", "replace")[-1500:]

    def test_rueckfrage_bei_leerem_terminal_ist_nein(self):
        """Windows: das Nullgeraet gilt als Terminal, liefert aber EOF; das ist ein Nein, kein Absturz."""
        import io
        sys.path.insert(0, str(WURZEL))
        import transkript_live
        tty = io.StringIO("")
        tty.isatty = lambda: True
        with patch.object(sys, "stdin", tty), patch("builtins.input", side_effect=EOFError):
            self.assertFalse(transkript_live.bestaetigt("Weiter?"))

    def test_konsole_nimmt_ohne_einwilligung_nicht_auf(self):
        rc, fehler = self._konsole()
        self.assertEqual(rc, 3, fehler)

    def test_konsole_laedt_kein_modell_ungefragt(self):
        rc, fehler = self._konsole("--einwilligung", "--device", "cpu", "--model", "small")
        self.assertEqual(rc, 4, fehler)

    def test_statistik_der_bibliotheken_ist_vor_ihrem_import_aus(self):
        umgebung = {k: v for k, v in os.environ.items()
                    if k not in ("ORT_DISABLE_TELEMETRY", "HF_HUB_DISABLE_TELEMETRY")}
        code = ("import sys, os; sys.path.insert(0, %r); import transkript_core; "
                "print(os.environ['ORT_DISABLE_TELEMETRY'], os.environ['HF_HUB_DISABLE_TELEMETRY'])"
                % str(WURZEL))
        aus = subprocess.run([sys.executable, "-c", code], env=umgebung, capture_output=True,
                             text=True, timeout=120)
        self.assertEqual(aus.stdout.split(), ["1", "1"], aus.stderr[-500:])
        kopf = (WURZEL / "transkript_core.py").read_text(encoding="utf-8")
        self.assertLess(kopf.index("modelle.nur_lokal_vorbereiten()"), kopf.index("from plattform"))

    def test_feste_adressen(self):
        import re
        erlaubt = ("http://127.0.0.1", "http://www.apple.com/DTDs/", "https://github.com/k2-fsa/sherpa-onnx/")
        for rel, text in quellen():
            for n in ast.walk(ast.parse(text)):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    for url in re.findall(r"https?://[A-Za-z0-9][\w./:-]+", n.value):
                        if rel in ("pruefen.py",):
                            continue
                        self.assertTrue(url.startswith(erlaubt) or url in ("http://", "https://"),
                                        f"{rel}: {url}")


class Modelle(unittest.TestCase):
    def test_frage_nennt_groesse_und_quelle(self):
        import modelle
        with patch.object(modelle, "lokaler_ordner", lambda *_a: None):
            frage = modelle.download_frage("turbo", mlx=False)
        self.assertIn("1,6 GB", frage)
        self.assertIn("huggingface.co", frage)

    def test_keine_frage_wenn_vorhanden(self):
        import modelle
        with patch.object(modelle, "lokaler_ordner", lambda *_a: "/da"):
            self.assertEqual(modelle.download_frage("turbo"), "")

    def test_ohne_grafikkarte_kleines_modell(self):
        import modelle
        self.assertEqual(modelle.empfohlenes_modell(False), "small")
        self.assertEqual(modelle.empfohlenes_modell(True), "turbo")


if __name__ == "__main__":
    unittest.main()
