"""Oberfläche auf Deutsch und Englisch: Wahl der Sprache, Übersetzung, keine deutschen Reste."""
import json
import os
import re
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

import sprache  # noqa: E402
from sprache_en import TEXTE  # noqa: E402

# Wörter, die in einer englischen Oberfläche nicht vorkommen dürfen. Eigennamen und
# Dateinamen (fachbegriffe.txt, prompts) sind ausgenommen.
DEUTSCH = re.compile(r"[äöüÄÖÜß]|\b(und|oder|nicht|der|die|das|mit|für|Aufnahme|Protokoll|"
                     r"Einstellungen|Zusammenfassung|Sprache|Mikrofon|Gegenüber|Ich|bitte|Taste|Rechte|Linke|"
                     r"Ziffernblock|Pfeil|Bild|Vorlage|Datei|Ordner|starten|beenden|öffnen|Fehler|locker|streng|"
                     r"Systemton|gespeichert|automatisch|nie|installiert|läuft|Speicherbudget|Lokaler)\b")
ERLAUBT = re.compile(r"fachbegriffe\.txt|_stimmvektoren\.tsv|_system\.wav|_bereinigt\.md|"
                     r"transkript_fehler\.log|Installieren\.cmd|„Ich“ \(me\)|\bDeutsch\b|"
                     r"^\[\d+\] (?!Systemton).*")  # Gerätenamen kommen vom System, außer dem eigenen Systemton

SAMMLER = r'''
import json, os, sys
from unittest.mock import MagicMock, patch
sys.path.insert(0, os.environ["WURZEL"]); sys.path.insert(0, os.path.join(os.environ["WURZEL"], "diktat"))
from PySide6.QtWidgets import QApplication, QWidget, QComboBox, QLineEdit, QTextEdit, QPlainTextEdit, QMenu
import transkript_gui as gui
import diktat_oberflaeche as ober
app = QApplication.instance() or QApplication([])
texte = []
def merke(wo, t):
    if isinstance(t, str) and t.strip():
        texte.append([wo, t])
def ernte(w):
    for k in [w] + w.findChildren(QWidget):
        merke("tip", k.toolTip()); merke("titel", k.windowTitle())
        for name in ("text", "title", "placeholderText"):
            f = getattr(k, name, None)
            if callable(f):
                try: merke(name, f())
                except TypeError: pass
        if isinstance(k, QComboBox):
            for i in range(k.count()):
                merke("eintrag", k.itemText(i)); merke("eintrag-tip", k.itemData(i, 3))
        for a in k.actions():
            merke("aktion", a.text()); merke("aktion-tip", a.toolTip() if a.toolTip() != a.text().replace("&", "") else "")
            if a.menu(): ernte(a.menu())
with patch.object(gui.MainWindow, "_start_level_monitors", lambda self: None):
    f = gui.MainWindow(); app.processEvents()
# KI-Quellen-Tooltip mit allen bekannten Gruenden, unabhaengig davon, ob die echte Probe schon fertig ist
f._llm_backends = [
    {"id": "apple", "name": "Apple Intelligence", "verfuegbar": True, "grund": "bereit, Kontext 4096 Token"},
    {"id": "apple", "name": "Apple Intelligence", "verfuegbar": False, "grund": "nicht verfügbar"},
    {"id": "ollama", "name": "Ollama", "verfuegbar": True, "grund": "läuft, 2 Textmodell(e), 1 passen in den Speicher"},
    {"id": "ollama", "name": "Ollama", "verfuegbar": False, "grund": "läuft, aber kein Textmodell installiert („ollama pull …“)"},
    {"id": "ollama", "name": "Ollama", "verfuegbar": False, "grund": "nicht installiert"},
    {"id": "ollama", "name": "Ollama", "verfuegbar": False, "grund": "installiert, läuft nicht (Ollama-App starten)"},
    {"id": "ollama", "name": "Ollama", "verfuegbar": False, "grund": "installiert, läuft nicht (wird bei Bedarf gestartet)"},
    {"id": "openai:x", "name": "LM Studio", "verfuegbar": False, "grund": "kein Server auf Port 1234 (LM Studio → Developer → Start Server)"},
    {"id": "openai:x", "name": "LM Studio", "verfuegbar": True, "grund": "läuft, 3 Textmodell(e)"},
    {"id": "openai:y", "name": "Lokaler Server (127.0.0.1:8080)", "verfuegbar": False, "grund": "antwortet nicht"},
]
f._llm_status_anzeigen(); app.processEvents()
# Startvoraussetzungen ohne Mikrofon und ohne Einwilligung (wie in der CI ohne Tonhardware)
f.mic_combo.clear(); f.consent.setChecked(False); f.status_lbl.setText(gui.sprache.tr("Bereit."))
f._update_start_enabled(); app.processEvents()
merke("start-status", f.status_lbl.text()); merke("start-tip", f.start_btn.toolTip())
merke("ki-tip", f.llm_status_lbl.toolTip())
import transkript_core as core
merke("ki-kurz", core.llm_status_kurz(f._llm_backends))
merke("ki-keine", core.keine_quelle_grund(f._llm_backends))
ernte(f)
d = MagicMock(); d.cfg = {}; d._ja.return_value = False; d.autostart_stufe.return_value = "aus"
m = QMenu(); ober.menue_bauen(m, d, beenden=lambda: None, fassung="1.0.0"); ernte(m)
print("@@" + json.dumps(texte, ensure_ascii=False))
f.close()
'''


def oberflaeche_sammeln(sprache_wahl):
    with tempfile.TemporaryDirectory() as d:
        umgebung = dict(os.environ, LOCALSTENO_SPRACHE=sprache_wahl, LOCALSTENO_DATEN=d,
                        WURZEL=str(WURZEL), PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-c", SAMMLER], env=umgebung, capture_output=True,
                           text=True, encoding="utf-8", timeout=240)
    zeile = [z for z in r.stdout.splitlines() if z.startswith("@@")]
    if not zeile:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(zeile[0][2:])


class Wahl(unittest.TestCase):
    def setUp(self):
        sprache.aktuelle.cache_clear()

    def tearDown(self):
        sprache.aktuelle.cache_clear()

    def test_reihenfolge_umgebung_datei_system(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(os.environ, {"LOCALSTENO_DATEN": d, "LOCALSTENO_SPRACHE": "",
                                         "LC_ALL": "de_DE.UTF-8"}):
                self.assertEqual(sprache.aktuelle(), "de")
                sprache.aktuelle.cache_clear()
                with patch.dict(os.environ, {"LC_ALL": "fr_FR.UTF-8"}):
                    self.assertEqual(sprache.aktuelle(), "en")
                sprache.aktuelle.cache_clear()
                sprache.speichern("en")
                self.assertEqual(sprache.aktuelle(), "en")
                sprache.aktuelle.cache_clear()
                with patch.dict(os.environ, {"LOCALSTENO_SPRACHE": "de"}):
                    self.assertEqual(sprache.aktuelle(), "de")
            self.assertRaises(ValueError, sprache.speichern, "fr")


class Uebersetzen(unittest.TestCase):
    def setUp(self):
        sprache.aktuelle.cache_clear()

    def tearDown(self):
        sprache.aktuelle.cache_clear()

    def test_deutsch_bleibt_unveraendert(self):
        with patch.dict(os.environ, {"LOCALSTENO_SPRACHE": "de"}):
            for de in list(TEXTE)[:200]:
                self.assertEqual(sprache.tr(de), de)
            self.assertEqual(sprache.sprecher("Gegenüber B"), "Gegenüber B")

    def test_englisch_genau_muster_und_zeilen(self):
        with patch.dict(os.environ, {"LOCALSTENO_SPRACHE": "en"}):
            self.assertEqual(sprache.tr("Bereit."), "Ready.")
            self.assertEqual(sprache.tr("Gestoppt. Protokoll: /tmp/a.md"), "Stopped. Transcript: /tmp/a.md")
            self.assertEqual(sprache.tr("Bereit.\nGestoppt."), "Ready.\nStopped.")
            self.assertEqual(sprache.tr("Start fehlgeschlagen: Gestoppt.\n\nEinzelheiten stehen im "
                                        "Fehlerprotokoll (transkript_fehler.log)."),
                             "Start failed: Stopped.\n\nDetails are in the error log (transkript_fehler.log).")
            self.assertEqual(sprache.tr("unbekannter Text"), "unbekannter Text")
            self.assertEqual(sprache.sprecher("Gegenüber B"), "Other side B")
            self.assertEqual(sprache.sprecher("Ich"), "Me")
            self.assertIn("Diktat", sprache.tr("Das Mikrofon ist nicht verfügbar. Bitte unter "
                          "Systemeinstellungen → Datenschutz & Sicherheit → Mikrofon Diktat "
                          "freigeben und neu starten."))

    def test_tabelle_stimmig(self):
        for de, en in TEXTE.items():
            self.assertTrue(en.strip() or not de.strip(), de)
            self.assertEqual(de.count("{}"), en.count("{}"), de)
            self.assertEqual(de.count("\n") > 0, en.count("\n") > 0, de)


class GanzeOberflaeche(unittest.TestCase):
    def test_englisch_ohne_deutsche_reste(self):
        reste = sorted({t for _wo, t in oberflaeche_sammeln("en")
                        if DEUTSCH.search(ERLAUBT.sub("", t))})
        self.assertEqual(reste, [], "\n".join(reste[:40]))

    def test_deutsch_bleibt_deutsch(self):
        texte = {t for _wo, t in oberflaeche_sammeln("de")}
        for erwartet in ("Einstellungen", "Neues Gespräch", "▶  Aufnahme starten", "Sprache der Oberfläche"):
            self.assertIn(erwartet, texte)


KERN = r'''
import json, os, sys, tempfile
sys.path.insert(0, os.environ["WURZEL"])
import transkript_core as core
d = core.profiles_dir()
core.ensure_default_profiles(d)
print("@@" + json.dumps({
    "profile": [p.name for p in core.list_profiles(d)],
    "anweisungen": [n for n, _ in core.DEFAULT_INSTRUCTIONS],
    "regel": core.SPRACHREGEL, "verlauf": core.VERLAUF_UEBERSCHRIFT,
    "dateien": sorted(os.listdir(d)),
}, ensure_ascii=False))
'''


def kern_sammeln(wahl, daten):
    r = subprocess.run([sys.executable, "-c", KERN], capture_output=True, text=True, encoding="utf-8",
                       timeout=120, env=dict(os.environ, LOCALSTENO_SPRACHE=wahl, WURZEL=str(WURZEL),
                                             LOCALSTENO_DATEN=daten))
    zeile = [z for z in r.stdout.splitlines() if z.startswith("@@")]
    if not zeile:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(zeile[0][2:])


class Vorlagen(unittest.TestCase):
    def test_vorlagen_je_sprache_im_selben_ordner(self):
        with tempfile.TemporaryDirectory() as daten:
            de = kern_sammeln("de", daten)
            en = kern_sammeln("en", daten)
        self.assertIn("Besprechung", de["profile"])
        self.assertNotIn("Meeting", de["profile"])
        self.assertIn("Meeting", en["profile"])
        self.assertNotIn("Besprechung", en["profile"])
        self.assertEqual(de["regel"], "")
        self.assertIn("English", en["regel"])
        self.assertIn("Numbers and deadlines", en["anweisungen"])
        self.assertIn("Zahlen und Fristen", de["anweisungen"])
        self.assertNotEqual(de["verlauf"], en["verlauf"])
        for name in ("01-standard.md", "01-standard.en.md", "fachbegriffe.txt"):
            self.assertIn(name, en["dateien"])

    def test_englische_vorlagen_vollstaendig(self):
        import vorlagen_en
        for name, text in vorlagen_en.PROFILE_FILES.items():
            self.assertTrue(name.endswith(".en.md"))
            self.assertIn("{transkript}", text)
            self.assertIn("{zusatz}", text)
            self.assertIn("Gegenüber", text, name)
            self.assertFalse(re.search(r"[äöüß]", text.replace("Gegenüber", "").replace("ZUSAMMENFÜHREN", "")), name)


class Konsole(unittest.TestCase):
    def test_selbstpruefung_in_beiden_sprachen(self):
        for wahl, wort in (("de", "Ergebnis: "), ("en", "Result: ")):
            with tempfile.TemporaryDirectory() as d:
                r = subprocess.run([sys.executable, str(WURZEL / "pruefen.py")], capture_output=True,
                                   text=True, encoding="utf-8", timeout=120,
                                   env=dict(os.environ, LOCALSTENO_SPRACHE=wahl, LOCALSTENO_DATEN=d))
            self.assertIn(wort, r.stdout)

    def test_hilfe_der_konsole_englisch(self):
        r = subprocess.run([sys.executable, str(WURZEL / "transkript_live.py"), "--help"],
                           capture_output=True, text=True, encoding="utf-8", timeout=120,
                           env=dict(os.environ, LOCALSTENO_SPRACHE="en"))
        self.assertIn("transcribe an existing audio/video file", r.stdout)
        self.assertFalse(DEUTSCH.search(ERLAUBT.sub("", r.stdout.split("options:")[1])), r.stdout)


if __name__ == "__main__":
    unittest.main()
