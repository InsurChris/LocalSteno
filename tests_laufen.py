"""Führt jede Testdatei als eigenen Prozess mit Zeitgrenze aus, mit eigenem leerem Datenordner.

python tests_laufen.py          allgemeine Tests und die des laufenden Systems
python tests_laufen.py --alle   auch die Tests der anderen Systeme, soweit sie hier laufen
python tests_laufen.py --sprache en   dieselben Tests mit englischer Oberfläche
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ZEITGRENZE_S = 300
WURZEL = Path(__file__).resolve().parent
TESTS = WURZEL / "tests"
SYSTEM = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def auswahl(alle=False):
    for p in sorted(TESTS.glob("test_*.py")):
        m = re.match(r"test_plattform_(windows|macos|linux)_", p.name)
        if alle or m is None or m.group(1) == SYSTEM:
            yield p


def main(argv):
    """--sprache en lässt alle Tests mit englischer Oberfläche laufen (Vorgabe: de)."""
    sprache_wahl = argv[argv.index("--sprache") + 1] if "--sprache" in argv else "de"
    rot = []
    dateien = list(auswahl("--alle" in argv))
    for p in dateien:
        beginn = time.monotonic()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as daten:
            umgebung = dict(os.environ, TRANSKRIPT_STARTWEICHE="1", TRANSKRIPT_OLLAMA_AUTOSTART="0",
                            LOCALSTENO_DATEN=daten, PYTHONPATH=str(WURZEL), PYTHONIOENCODING="utf-8")
            umgebung.setdefault("QT_QPA_PLATFORM", "offscreen")
            umgebung["LOCALSTENO_SPRACHE"] = sprache_wahl
            try:
                r = subprocess.run([sys.executable, "-m", "unittest", p.stem], cwd=TESTS, env=umgebung,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=ZEITGRENZE_S)
                gut, aus = r.returncode == 0, r.stderr
            except subprocess.TimeoutExpired:
                gut, aus = False, f"Zeitgrenze von {ZEITGRENZE_S} s erreicht"
        print(f"{'ok ' if gut else 'ROT'} {p.name} ({time.monotonic() - beginn:.1f} s)", flush=True)
        if not gut:
            rot.append(p.name)
            print("    " + "\n    ".join(aus.strip().splitlines()[-25:]), flush=True)
    print(f"{len(dateien) - len(rot)} von {len(dateien)} Testdateien grün ({SYSTEM})")
    return 1 if rot else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
