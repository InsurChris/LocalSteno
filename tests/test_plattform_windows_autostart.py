"""Autostart des Diktats unter Windows, geprüft mit einer nachgebauten Registrierung."""
import os
import sys
import types
import unittest
from unittest.mock import patch

os.environ["TRANSKRIPT_STARTWEICHE"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _Schluessel:
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _registrierung(werte):
    r = types.ModuleType("winreg")
    r.HKEY_CURRENT_USER, r.REG_SZ = "HKCU", 1
    r.OpenKey = r.CreateKey = lambda *_a: _Schluessel()

    def lesen(_k, name):
        if name not in werte:
            raise FileNotFoundError(name)
        return werte[name], 1

    def loeschen(_k, name):
        if name not in werte:
            raise FileNotFoundError(name)
        del werte[name]
    r.QueryValueEx, r.DeleteValue = lesen, loeschen
    r.SetValueEx = lambda _k, name, _n, _t, wert: werte.__setitem__(name, wert)
    return r


class Autostart(unittest.TestCase):
    def _modul(self):
        com = types.ModuleType("windows_com")
        com.com_context = None
        with patch.dict(sys.modules, {"windows_com": com}):
            sys.modules.pop("plattform.autostart.windows", None)
            import plattform.autostart.windows as modul
        return modul

    def test_ein_und_aus_im_namensraum_des_diktats(self):
        modul = self._modul()
        werte = {}
        raum = {"os": os, "sys": sys, "DIKTAT_SKRIPT": r"C:\Programme\x\diktat.py"}
        with patch.dict(sys.modules, {"winreg": _registrierung(werte),
                                      "plattform.autostart.windows": modul}):
            lader = modul.WindowsAutostart()
            raum["autostart_aktiv"] = lader.binde("autostart_aktiv", raum)
            setzen = lader.binde("autostart_setzen", raum)
            self.assertFalse(raum["autostart_aktiv"]())
            self.assertTrue(setzen(True))
            befehl, = werte.values()
            self.assertIn("pythonw.exe", befehl)
            self.assertIn(r'"C:\Programme\x\diktat.py" --autostart', befehl)
            self.assertFalse(setzen(False))
            self.assertFalse(setzen(False), "zweites Ausschalten darf nicht scheitern")
            self.assertEqual(werte, {})


if __name__ == "__main__":
    unittest.main()
