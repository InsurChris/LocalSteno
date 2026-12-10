import os
os.environ.setdefault('TRANSKRIPT_STARTWEICHE', '1')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import MagicMock, patch
import transkript_core as core
import transkript_gui as gui


class TestGuiSpeicherfehler(unittest.TestCase):
    def test_zusammenfassung_meldet_dateifehler_und_exportiert_nicht(self):
        w = MagicMock()
        w._lauf_ziele.return_value = ('synthetisch.md', None, [('10:00:00', 'Ich', 'Die Lampe bleibt aus.')])
        w._summary_cancel = False
        w._letztes_summary_modell = 'synthetisch'
        with patch.object(core, 'validate_summary_before_acceptance', return_value={'accepted': True}), \
             patch.object(core, 'check_summary_support', return_value=[]), \
             patch.object(core, 'check_summary_numbers', return_value=[]), \
             patch.object(core, 'check_summary_years', return_value=[]), \
             patch.object(core, 'check_summary_dates', return_value=[]), \
             patch.object(gui, 'open', side_effect=OSError('synthetisch'), create=True), \
             patch.object(core, '_atomar_anhaengen', side_effect=OSError('synthetisch'), create=True):
            gui.MainWindow._summary_ergebnis(w, True, 'Die Lampe bleibt aus.')
        w._export_nachziehen.assert_not_called()
        status = w.bridge.status.emit.call_args.args[0]
        self.assertIn('nicht gespeichert', status)
        w.transcript.insertHtml.assert_called_once()


if __name__ == '__main__':
    unittest.main()
