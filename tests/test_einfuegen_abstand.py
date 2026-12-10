import ctypes
import sys
import threading
import time
import unittest
from unittest.mock import patch

WINDOWS = sys.platform == "win32"


class Abstandsregel(unittest.TestCase):
    def test_regel(self):
        from plattform.einfuegen._abstand import mit_abstand
        for text, davor, erwartet in [
                ("Ich arbeite.", ".", " Ich arbeite."),
                ("Ich arbeite.", "c", " Ich arbeite."),
                ("Ich arbeite.", " ", "Ich arbeite."),
                ("Ich arbeite.", "\n", "Ich arbeite."),
                ("Ich arbeite.", "(", "Ich arbeite."),
                ("Ich arbeite.", "„", "Ich arbeite."),
                ("Ich arbeite.", "", "Ich arbeite."),
                ("Ich arbeite.", None, "Ich arbeite."),
                (", und dann", "t", ", und dann"),
                ("", ".", "")]:
            with self.subTest(davor=davor, text=text):
                self.assertEqual(mit_abstand(text, davor), erwartet)

    def test_mac_nutzt_dieselbe_regel(self):
        from plattform.einfuegen import _abstand
        quelle = open(__import__("os").path.join(
            __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))), "plattform", "einfuegen", "macos.py"),
            encoding="utf-8").read()
        self.assertIn("from plattform.einfuegen._abstand import", quelle)
        self.assertNotIn("def mit_abstand", quelle)
        self.assertTrue(callable(_abstand.mit_abstand))


@unittest.skipUnless(WINDOWS, "Windows-Einfuegeweg")
class EinfuegenMitAbstand(unittest.TestCase):
    def setUp(self):
        from plattform.einfuegen import windows as w
        self.w = w
        self.geschrieben = []
        for name, wert in [("fenster_lebt", True), ("hole_fenster_nach_vorn", True),
                           ("fensterklasse", "Probeklasse"), ("prozessname", "probe.exe"),
                           ("modifier_loslassen", []), ("_sende", True)]:
            p = patch.object(w, name, return_value=wert)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(w, "modifier_wiederherstellen")
        p.start()
        self.addCleanup(p.stop)
        p = patch.object(w, "_schreiben_mit_warten",
                         side_effect=lambda t: self.geschrieben.append(t) or True)
        p.start()
        self.addCleanup(p.stop)

    def test_leerzeichen_nach_satzende(self):
        with patch.object(self.w, "_zeichen_vor_cursor", return_value="."):
            self.assertEqual(self.w.einfuegen("Ich arbeite heute.", 1), "OK")
        self.assertEqual(self.geschrieben, [" Ich arbeite heute."])

    def test_kein_leerzeichen_wenn_unlesbar_oder_leer(self):
        for davor in (None, "", " ", "("):
            with self.subTest(davor=davor):
                self.geschrieben.clear()
                with patch.object(self.w, "_zeichen_vor_cursor", return_value=davor):
                    self.assertEqual(self.w.einfuegen("Ich arbeite heute.", 1), "OK")
                self.assertEqual(self.geschrieben, ["Ich arbeite heute."])

    def test_ungueltiges_fenster_fragt_nicht(self):
        from plattform.einfuegen import _windows_cursor as wc
        with patch.object(wc, "_lesen") as lesen:
            self.assertIsNone(wc.zeichen_vor_cursor(1))
            self.assertEqual(wc.lesen_mit_grund(0), (None, "KEIN_FENSTER"))
        lesen.assert_not_called()

    def test_frist_haengendes_programm(self):
        from plattform.einfuegen import _windows_cursor as wc
        with patch.object(wc, "prozess_von", return_value=4242), \
                patch.object(wc, "_lesen", side_effect=lambda *a: time.sleep(1.0)):
            t0 = time.monotonic()
            self.assertEqual(wc.lesen_mit_grund(1, frist_s=0.1), (None, "FRIST"))
            self.assertLess(time.monotonic() - t0, 0.6)


@unittest.skipUnless(WINDOWS, "UI Automation gibt es nur unter Windows")
class EichungVerborgenesFeld(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import ctypes.wintypes as wt
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                      wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        u.CreateWindowExW.restype = wt.HWND
        u.SendMessageW.argtypes = [wt.HWND, ctypes.c_uint, wt.WPARAM, wt.LPARAM]
        u.SendMessageW.restype = ctypes.c_ssize_t
        u.IsWindowVisible.argtypes = [wt.HWND]
        u.PostMessageW.argtypes = [wt.HWND, ctypes.c_uint, wt.WPARAM, wt.LPARAM]
        u.PostThreadMessageW.argtypes = [wt.DWORD, ctypes.c_uint, wt.WPARAM, wt.LPARAM]
        u.DestroyWindow.argtypes = [wt.HWND]
        cls.u = u
        cls.zustand = {}
        bereit = threading.Event()

        def faden():
            ctypes.WinDLL("Msftedit.dll")
            hwnd = u.CreateWindowExW(0, "RICHEDIT50W", "", 0x0004, 0, 0, 200, 50,
                                     None, None, None, None)
            cls.zustand["hwnd"] = hwnd
            cls.zustand["tid"] = ctypes.WinDLL("kernel32").GetCurrentThreadId()
            bereit.set()
            msg = wt.MSG()
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                u.TranslateMessage(ctypes.byref(msg))
                u.DispatchMessageW(ctypes.byref(msg))
            if hwnd:
                u.DestroyWindow(hwnd)

        cls.faden = threading.Thread(target=faden, daemon=True)
        cls.faden.start()
        bereit.wait(5)
        cls.hwnd = cls.zustand.get("hwnd")
        if not cls.hwnd:
            raise unittest.SkipTest("RichEdit nicht verfuegbar")

    @classmethod
    def tearDownClass(cls):
        cls.u.PostThreadMessageW(cls.zustand["tid"], 0x0012, 0, 0)
        cls.faden.join(5)

    def setze(self, text, pos):
        puffer = ctypes.create_unicode_buffer(text)
        self.u.SendMessageW(self.hwnd, 0x000C, 0, ctypes.cast(puffer, ctypes.c_void_p).value)
        self.u.SendMessageW(self.hwnd, 0x00B1, pos, pos)

    def test_feld_bleibt_verborgen(self):
        self.assertFalse(self.u.IsWindowVisible(self.hwnd))

    def test_zeichen_links_vom_cursor(self):
        from plattform.einfuegen import _windows_cursor as wc
        for text, pos, erwartet in [("Hallo Welt.", 11, "."), ("Hallo Welt.", 0, ""),
                                    ("Wort ", 5, " "), ("Hallo Welt.", 5, "o"), ("(", 1, "(")]:
            with self.subTest(text=text, pos=pos):
                self.setze(text, pos)
                zeichen, grund = wc.lesen_mit_grund(self.hwnd, frist_s=3.0,
                                                    _element_hwnd=self.hwnd)
                self.assertEqual(zeichen, erwartet, grund)

    def test_fremder_prozess_liest_nichts(self):
        import ctypes.wintypes as wt
        from plattform.einfuegen import _windows_cursor as wc
        self.u.GetDesktopWindow.restype = wt.HWND
        self.setze("Hallo Welt.", 11)
        zeichen, grund = wc.lesen_mit_grund(self.u.GetDesktopWindow(), frist_s=3.0,
                                            _element_hwnd=self.hwnd)
        self.assertIsNone(zeichen)
        self.assertEqual(grund, "FREMDER_PROZESS")


if __name__ == "__main__":
    unittest.main()
