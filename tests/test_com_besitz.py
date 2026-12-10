import ctypes
import os
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import aufnahmepegel as ap
import wiedergabesitzungen as ws
import taskleiste
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'diktat'))
import diktat_geraet as geraet


@unittest.skipUnless(os.name == 'nt', 'Windows COM')
class TestComBesitz(unittest.TestCase):
    def setUp(self):
        self.ole = SimpleNamespace(CoInitialize=MagicMock(return_value=0),
            CoInitializeEx=MagicMock(return_value=0), CoUninitialize=MagicMock(),
            CoCreateInstance=MagicMock(return_value=0))
        self.dll = SimpleNamespace(ole32=self.ole)
        patch.object(ctypes, 'oledll', self.dll).start()
        patch.object(ctypes, 'windll', self.dll).start()
        patch.object(ap, '_guid', return_value=ap._GUID()).start()
        patch.object(ap, '_release').start()
        self.addCleanup(patch.stopall)

    def test_aufnahmeabfrage_gibt_erfolgreiche_initialisierung_auch_bei_fruehem_ende_frei(self):
        self.assertIsNone(ap._mit_endpunkten(lambda *a: None))
        self.ole.CoUninitialize.assert_called_once_with()

    def test_standardgeraet_abfrage_gibt_initialisierung_frei(self):
        self.assertIsNone(geraet.standard_aufnahmegeraet_name())
        self.ole.CoUninitialize.assert_called_once_with()

    def test_sitzungsabfrage_gibt_initialisierung_frei(self):
        self.assertEqual(ws.sitzungen(), [])
        self.ole.CoUninitialize.assert_called_once_with()

    def test_taskleiste_gibt_fremdes_apartment_nicht_frei(self):
        self.ole.CoInitialize.return_value = -2147417850
        self.ole.CoInitializeEx.return_value = -2147417850
        with patch.object(taskleiste.os.path, 'exists', return_value=True), \
             patch.object(taskleiste, '_lnk_oeffnen', return_value=(1, 2, 3)), \
             patch.object(taskleiste, '_text_lesen', return_value=taskleiste.APP_ID), \
             patch.object(taskleiste, '_freigeben'):
            self.assertEqual(taskleiste.lnk_appid_lesen('EINGABE-ATTRAPPE.lnk'), taskleiste.APP_ID)
        self.ole.CoUninitialize.assert_not_called()


if __name__ == '__main__':
    unittest.main()
