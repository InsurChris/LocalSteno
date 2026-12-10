import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINUX = sys.platform.startswith("linux")

KIND = r'''
import ctypes, os, sys, threading
sys.path.insert(0, WURZEL)
import transkript_core as core
from plattform import _absturzschutz as schutz
pa = core.make_pa()
print("AKTIV", schutz.aktiv(), flush=True)
if SCHUTZ_AUS:
    import resource, signal
    resource.setrlimit(resource.RLIMIT_CORE, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
    ctypes.CDLL(None).prctl(4, 1, 0, 0, 0)
    for n in (signal.SIGSEGV, signal.SIGABRT):
        signal.signal(n, signal.SIG_DFL)
marker = bytearray(b"PROBE_KEIN_TON" * (8 * 1024 * 1024 // 14))
def absturz():
    if ART == "abort":
        ctypes.CDLL(None).abort()
    ctypes.string_at(0x10, 8)
t = threading.Thread(target=absturz)
t.start()
t.join()
print("KEIN_ABSTURZ", flush=True)
'''


def _bestand():
    eintraege = set()
    if os.path.isdir("/var/crash"):
        eintraege |= {"crash:" + n for n in os.listdir("/var/crash")}
    if shutil.which("coredumpctl"):
        r = subprocess.run(["coredumpctl", "list", "--no-pager", "--no-legend"],
                           capture_output=True, text=True)
        eintraege |= {"coredump:" + z.strip() for z in r.stdout.splitlines() if z.strip()}
    return eintraege


def _lauf(art, schutz_aus=False):
    ordner = tempfile.mkdtemp(prefix="absturzprobe_")
    skript = os.path.join(ordner, "kind.py")
    with open(skript, "w", encoding="utf-8") as f:
        f.write("WURZEL=%r\nART=%r\nSCHUTZ_AUS=%r\n" % (WURZEL, art, schutz_aus) + KIND)
    vorher = _bestand()
    env = dict(os.environ, TRANSKRIPT_STARTWEICHE="1", QT_QPA_PLATFORM="offscreen")
    p = subprocess.run([sys.executable, skript], cwd=ordner, env=env,
                       capture_output=True, text=True, timeout=120)
    time.sleep(3)
    neu = sorted(_bestand() - vorher)
    kerne = [n for n in os.listdir(ordner) if n.startswith("core")]
    shutil.rmtree(ordner, ignore_errors=True)
    return p.returncode, p.stdout, neu, kerne


@unittest.skipUnless(LINUX, "nur Linux")
class TestKeinKerndumpLinux(unittest.TestCase):

    def test_sigsegv_endet_ohne_kerndump(self):
        rc, aus, neu, kerne = _lauf("segv")
        self.assertIn("AKTIV True", aus)
        self.assertEqual(rc, 11, aus)
        self.assertEqual(kerne, [])
        self.assertEqual(neu, [], "neuer Absturzbericht trotz Schutz")

    def test_abort_endet_ohne_kerndump(self):
        rc, aus, neu, kerne = _lauf("abort")
        self.assertEqual(rc, 6, aus)
        self.assertEqual(kerne, [])
        self.assertEqual(neu, [], "neuer Absturzbericht trotz Schutz")

    @unittest.skipUnless(os.environ.get("TRANSKRIPT_ABSTURZTEST") == "1",
                         "Positivkontrolle nur mit TRANSKRIPT_ABSTURZTEST=1")
    def test_positivkontrolle_ohne_schutz(self):
        rc, aus, neu, kerne = _lauf("segv", schutz_aus=True)
        self.assertEqual(rc, -11, aus)
        print("\nPositivkontrolle: Kerndateien=%d neue Berichte=%d (0 heisst: dieses "
              "System schreibt ohnehin keine Kerndumps)" % (len(kerne), len(neu)))


if __name__ == "__main__":
    unittest.main()
