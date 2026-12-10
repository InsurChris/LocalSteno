import itertools
import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
import queue
import threading
import unittest
from unittest.mock import MagicMock, patch
import transkript_core as core


class FormatPa:
    def __init__(self):
        self.old_missing = False
        self.fail_new = False
        self.new = MagicMock()
        self.calls = []
    def get_device_info_by_index(self, index):
        if index == 0 and self.old_missing:
            raise OSError('synthetisch entfernt')
        return {'defaultSampleRate': 16000 if index == 0 else 48000,
                'maxInputChannels': 1 if index == 0 else 2,
                'name': 'ALT' if index == 0 else 'NEU'}
    def open(self, **kw):
        self.calls.append(kw)
        expected = self.get_device_info_by_index(kw['input_device_index'])
        if self.fail_new or kw['rate'] != expected['defaultSampleRate'] or kw['channels'] != expected['maxInputChannels']:
            raise OSError('synthetisch falsches Geraeteformat')
        return self.new


class TestSourceGeraeteformat(unittest.TestCase):
    def source(self, pa):
        source = core.SourceCapture(pa, 0, core.LOOPBACK_LABEL, queue.Queue(), threading.Event())
        source._rueckweg_starten = lambda: None
        return source

    def test_wechsel_oeffnet_mit_format_des_neuen_geraets(self):
        pa = FormatPa(); source = self.source(pa); old = MagicMock()
        source._wechsel_ziel = (1, 'NEU')
        result = source._geraetewechsel(old)
        self.assertIs(result, pa.new)
        self.assertEqual((pa.calls[0]['rate'], pa.calls[0]['channels']), (48000, 2))
        self.assertEqual((source.in_rate, source.channels, source.name), (48000, 2, 'NEU'))
        self.assertEqual(source._ursprung, (0, 'ALT'))
        old.close.assert_called_once_with()

    def test_gescheiterter_wechsel_behaelt_altes_format_und_stream(self):
        pa = FormatPa(); source = self.source(pa); old = MagicMock(); pa.fail_new = True
        source._wechsel_ziel = (1, 'NEU')
        self.assertIs(source._geraetewechsel(old), old)
        self.assertEqual((source.in_rate, source.channels, source.name, source.device_index), (16000, 1, 'ALT', 0))
        old.close.assert_not_called()

    def test_wiederanlauf_mit_anderem_standardgeraetformat(self):
        pa = FormatPa(); source = self.source(pa); pa.old_missing = True
        source.stop_event.wait = MagicMock(return_value=False)
        with patch.object(core, 'default_loopback_index', return_value=1), \
             patch.object(core, 'STREAM_WIEDERANLAUF_DECKEL_SEK', 3), \
             patch.object(core.time, 'monotonic', side_effect=itertools.count()):
            result = source._nach_lesefehler(MagicMock(), OSError('synthetisch'))
        self.assertIs(result, pa.new)
        self.assertEqual((source.in_rate, source.channels, source.device_index), (48000, 2, 1))

    def test_wiederanlauf_uebernimmt_geaendertes_format_auch_bei_gleichem_index(self):
        pa = FormatPa(); source = self.source(pa)
        pa.get_device_info_by_index = lambda index: {'defaultSampleRate': 48000, 'maxInputChannels': 2, 'name': 'NEU'}
        source.stop_event.wait = MagicMock(return_value=False)
        with patch.object(core, 'STREAM_WIEDERANLAUF_DECKEL_SEK', 3), \
             patch.object(core.time, 'monotonic', side_effect=itertools.count()):
            result = source._nach_lesefehler(MagicMock(), OSError('synthetisch'))
        self.assertIs(result, pa.new)
        self.assertEqual((source.in_rate, source.channels, source.device_index), (48000, 2, 0))


if __name__ == '__main__':
    unittest.main()
