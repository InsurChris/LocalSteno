import glob
import os
import subprocess
import sys
import tempfile
import time
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MACOS = sys.platform == "darwin"

KIND = r'''
import ctypes, sys, threading
sys.path.insert(0, WURZEL)
import transkript_core as core
from plattform import _absturzschutz as schutz
print("AKTIV", schutz.aktiv(), flush=True)
def absturz():
    ctypes.string_at(0x10, 8)
t = threading.Thread(target=absturz)
t.start()
t.join()
print("KEIN_ABSTURZ", flush=True)
'''


def _bestand():
    dateien = set(glob.glob("/cores/*"))
    dateien |= set(glob.glob(os.path.expanduser("~/Library/Logs/DiagnosticReports/*Python*")))
    dateien |= set(glob.glob(os.path.expanduser("~/Library/Logs/DiagnosticReports/*python*")))
    return dateien


@unittest.skipUnless(MACOS, "nur macOS")
class TestKeinKerndumpMacos(unittest.TestCase):

    def test_sigsegv_endet_ohne_kerndump(self):
        ordner = tempfile.mkdtemp(prefix="absturzprobe_")
        skript = os.path.join(ordner, "kind.py")
        with open(skript, "w", encoding="utf-8") as f:
            f.write("WURZEL=%r\n" % WURZEL + KIND)
        vorher = _bestand()
        env = dict(os.environ, TRANSKRIPT_STARTWEICHE="1", QT_QPA_PLATFORM="offscreen")
        p = subprocess.run([sys.executable, skript], cwd=ordner, env=env,
                           capture_output=True, text=True, timeout=120)
        time.sleep(5)
        neu = sorted(_bestand() - vorher)
        self.assertIn("AKTIV True", p.stdout)
        self.assertEqual(p.returncode, 11, p.stdout + p.stderr)
        self.assertEqual(neu, [], "neuer Kerndump oder Absturzbericht trotz Schutz")


if __name__ == "__main__":
    unittest.main()
