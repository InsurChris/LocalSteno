import ctypes
import os
import subprocess
import sys
import textwrap
import time
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000
CREATE_DEFAULT_ERROR_MODE = 0x04000000
SEM_NOGPFAULTERRORBOX = 0x0002


def _kind(code, umgebung=None):
    env = dict(os.environ, TRANSKRIPT_STARTWEICHE="1", PYTHONIOENCODING="utf-8")
    env.update(umgebung or {})
    p = subprocess.run([sys.executable, "-X", "utf8", "-c", textwrap.dedent(code)],
                       cwd=WURZEL, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180,
                       creationflags=CREATE_NO_WINDOW | CREATE_DEFAULT_ERROR_MODE)
    return p.returncode & 0xFFFFFFFF, p.stdout, p.stderr


def _echter_localappdata():
    puffer = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x1C, None, 0, puffer)
    return puffer.value


@unittest.skipUnless(WINDOWS, "Windows-Fehlerberichterstattung")
class TestAbsturzschutzEingeschaltet(unittest.TestCase):

    def test_kind_beginnt_ungeschuetzt(self):
        rc, aus, err = _kind("""
            import ctypes
            print(ctypes.windll.kernel32.GetErrorMode())
        """)
        self.assertEqual(rc, 0, err)
        self.assertFalse(int(aus.split()[-1]) & SEM_NOGPFAULTERRORBOX)

    def test_import_von_transkript_core_schaltet_den_schutz_ein(self):
        rc, aus, err = _kind("""
            import ctypes
            import transkript_core as core
            print(ctypes.windll.kernel32.GetErrorMode())
            pa = core.make_pa()
            core.pa_beenden(pa)
            print(ctypes.windll.kernel32.GetErrorMode())
        """)
        self.assertEqual(rc, 0, err)
        werte = [int(z) for z in aus.split()[-2:]]
        for wert in werte:
            self.assertTrue(wert & SEM_NOGPFAULTERRORBOX, hex(wert))

    def test_import_vom_diktat_schaltet_den_schutz_ein(self):
        rc, aus, err = _kind("""
            import ctypes, sys
            sys.path.insert(0, "diktat")
            import diktat
            print(ctypes.windll.kernel32.GetErrorMode())
        """)
        self.assertEqual(rc, 0, err)
        self.assertTrue(int(aus.split()[-1]) & SEM_NOGPFAULTERRORBOX, aus)

    def test_nemotron_helfer_schaltet_den_schutz_selbst_ein(self):
        rc, aus, err = _kind("""
            import ctypes, sys, io
            from plattform.rechenwerk import lade
            w = lade().modul()
            sys.stdin = io.TextIOWrapper(io.BytesIO(b""))
            try:
                w.main()
            except BaseException:
                pass
            sys.__stdout__.write("%d\\n" % ctypes.windll.kernel32.GetErrorMode())
        """)
        self.assertTrue(int(aus.split()[-1]) & SEM_NOGPFAULTERRORBOX, aus + err)


PROBE = """
import ctypes, os, sys, threading
from ctypes import wintypes
k32 = ctypes.WinDLL("kernel32")
import faulthandler
import transkript_core as core
faulthandler.enable(file=sys.stderr, all_threads=True)   # wie Diktat und App
pa = core.make_pa()                  # PortAudio geladen wie in der App
print("PID", os.getpid(), flush=True)
if os.environ.get("PROBE_SCHUTZ_AUS") == "1":
    k32.SetErrorMode(0)              # Positivkontrolle: Schutz bewusst weg
    k32.WerSetFlags(0x20)            # WER_FAULT_REPORTING_NO_UI: kein Dialog
marker = bytearray(b"PROBE_KEIN_TON" * (16 * 1024 * 1024 // 14))
def absturz():
    k32.HeapCreate.restype = wintypes.HANDLE
    k32.HeapAlloc.restype = ctypes.c_void_p
    k32.HeapAlloc.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_size_t]
    k32.HeapFree.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p]
    h = k32.HeapCreate(0, 0, 0)
    p = k32.HeapAlloc(h, 0, 256)
    ctypes.memset(p - 16, 0x41, 64)  # Heap-Kopf zerstoeren -> 0xc0000374
    k32.HeapFree(h, 0, p)
    p2 = k32.HeapAlloc(h, 0, 256)
    k32.HeapFree(h, 0, p2)
    k32.HeapDestroy(h)
t = threading.Thread(target=absturz, name="Aufnahme-Ersatz")
t.start()
t.join()
print("KEIN_ABSTURZ")
"""


@unittest.skipUnless(WINDOWS and os.environ.get("TRANSKRIPT_ABSTURZTEST") == "1",
                     "provoziert echte Abstuerze; nur mit TRANSKRIPT_ABSTURZTEST=1")
class TestProvozierterAbsturzOhneAbbild(unittest.TestCase):
    ORDNER = os.path.join(_echter_localappdata() if WINDOWS else "", "CrashDumps")

    def bestand(self):
        if not os.path.isdir(self.ORDNER):
            return {}
        return {e.name: (e.stat().st_size, e.stat().st_mtime_ns)
                for e in os.scandir(self.ORDNER) if e.is_file()}

    def lauf(self, schutz_aus):
        vorher = self.bestand()
        rc, aus, err = _kind(PROBE, {"PROBE_SCHUTZ_AUS": "1" if schutz_aus else "0"})
        ende = time.monotonic() + 40
        while time.monotonic() < ende:
            time.sleep(3)
            laufend = subprocess.run(["tasklist", "/FI", "IMAGENAME eq WerFault.exe", "/NH"],
                                     capture_output=True,
                                     creationflags=CREATE_NO_WINDOW).stdout or b""
            if b"WerFault.exe" not in laufend:
                break
        time.sleep(3)
        nachher = self.bestand()
        neu = sorted(n for n in nachher if nachher[n] != vorher.get(n))
        pid = next((z.split()[1] for z in aus.splitlines() if z.startswith("PID ")), "?")
        eigene = [n for n in neu if n.lower().endswith(".%s.dmp" % pid)]
        return rc, eigene, neu, aus, err

    def test_absturz_mit_schutz_hinterlaesst_kein_abbild(self):
        rc, eigene, neu, aus, err = self.lauf(schutz_aus=False)
        self.assertEqual(rc, 0xC0000374, f"Voraussetzung: echter Absturz ({aus}{err})")
        self.assertEqual(eigene, [], "neues Speicherabbild trotz Schutz")
        print("\nneue Dateien im WER-Ordner waehrend des Laufs (alle Prozesse): %d" % len(neu))

    def test_positivkontrolle_ohne_schutz_schreibt_windows_ein_abbild(self):
        rc, eigene, neu, aus, err = self.lauf(schutz_aus=True)
        self.assertEqual(rc, 0xC0000374, f"Voraussetzung: echter Absturz ({aus}{err})")
        self.assertTrue(eigene, "Messkette taub: ohne Schutz kam kein Abbild")
        for name in eigene:
            try:
                os.remove(os.path.join(self.ORDNER, name))
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()
