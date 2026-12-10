import sys
import types
import unittest
from unittest.mock import Mock, patch

import numpy as np
from plattform.audio import macos as audio
from plattform import _macos_hinweise


class ProcessTapRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls._vorherige_app = QApplication.instance()

    @classmethod
    def tearDownClass(cls):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if cls._vorherige_app is None and app is not None:
            from shiboken6 import delete
            _macos_hinweise._bruecke = None
            delete(app)

    def setUp(self):
        state = patch.multiple(_macos_hinweise, _bruecke=None, _name='Live-Transkription')
        state.start()
        self.addCleanup(state.stop)
        self.sd = types.SimpleNamespace(
            query_devices=Mock(side_effect=lambda i=None: (
                [{'name': 'BlackHole 2ch', 'max_input_channels': 2}]
                if i is None else {'name': 'BlackHole 2ch', 'max_input_channels': 2,
                                   'default_samplerate': 48000})),
            RawInputStream=Mock())
        self.modules = patch.dict(sys.modules, {'sounddevice': self.sd})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.available = patch.object(audio, '_process_taps_verfuegbar', return_value=True)
        self.available.start()
        self.addCleanup(self.available.stop)

    def test_product_selects_tap_and_reads_ram_without_file(self):
        pa = audio.make_pa()
        index = audio.default_loopback_index(pa)
        self.assertIn('Process Tap', pa.get_device_info_by_index(index)['name'])
        samples = np.array([[.25, -.25], [.5, -.5]], dtype='<f4').tobytes()
        session = Mock(capture_failed=False)
        def record(**kwargs):
            self.assertNotIn('output_path', kwargs)
            session.start.side_effect = lambda: kwargs['on_buffer'](types.SimpleNamespace(
                data=samples, format=types.SimpleNamespace(sample_type='float',
                bits_per_sample=32, sample_rate=48000, num_channels=2)))
            return session
        with patch.dict(sys.modules, {'catap': types.SimpleNamespace(record_system_audio=record)}):
            stream = pa.open(channels=2, rate=48000, input_device_index=index)
            self.assertEqual(stream.read(2), samples)
            stream.stop_stream()
            stream.close()
        session.stop.assert_called_once()
        self.sd.RawInputStream.assert_not_called()

    def test_denied_tap_warns_and_opens_blackhole(self):
        hints = Mock()
        with patch.dict(sys.modules, {
            'catap': types.SimpleNamespace(record_system_audio=Mock(side_effect=PermissionError('denied'))),
            'plattform._macos_hinweise': types.SimpleNamespace(melden=hints, app_name=lambda: 'Diktat'),
        }):
            pa = audio.make_pa()
            stream = pa.open(channels=2, rate=48000,
                             input_device_index=audio.default_loopback_index(pa))
            self.assertIsInstance(stream, audio._Stream)
        hints.assert_called_once()
        self.assertIn('Systemaudioaufnahme', hints.call_args.args[0])
        self.sd.RawInputStream.assert_called_once()
        self.sd.RawInputStream.return_value.start.assert_called_once()

    def test_microphone_denial_uses_visible_hint(self):
        hints = Mock()
        self.sd.query_devices.side_effect = lambda i: {'name': 'Mikrofon'}
        self.sd.RawInputStream.side_effect = PermissionError('denied')
        with patch.dict(sys.modules, {
            'plattform._macos_hinweise': types.SimpleNamespace(melden=hints, app_name=lambda: 'Diktat'),
        }):
            with self.assertRaises(PermissionError):
                audio.make_pa().open(input_device_index=0)
        hints.assert_called_once()
        self.assertIn('Diktat', hints.call_args.args[0])

    def test_actual_microphone_error_reaches_warning(self):
        from PySide6.QtWidgets import QApplication
        from plattform import _macos_hinweise as hints
        app = QApplication.instance() or QApplication([])
        hints.registrieren('Diktat')
        self.sd.query_devices.side_effect = lambda i: {'name': 'Mikrofon'}
        self.sd.RawInputStream.side_effect = PermissionError('denied')
        with patch('plattform._macos_hinweise._dialog_zeigen') as warning:
            with self.assertRaises(PermissionError):
                audio.make_pa().open(input_device_index=0)
            app.processEvents()
        warning.assert_called_once()
        self.assertIn('Mikrofon', warning.call_args.args[2])
        self.assertIn('Diktat', warning.call_args.args[2])

    def test_actual_tap_denial_reaches_warning_without_blackhole(self):
        from PySide6.QtWidgets import QApplication
        from plattform import _macos_hinweise as hints
        app = QApplication.instance() or QApplication([])
        hints.registrieren('Live-Transkription')
        self.sd.query_devices.return_value = []
        self.sd.query_devices.side_effect = None
        with patch.dict(sys.modules, {'catap': types.SimpleNamespace(
                record_system_audio=Mock(side_effect=PermissionError('denied')))}), \
                patch('plattform._macos_hinweise._dialog_zeigen') as warning:
            pa = audio.make_pa()
            with self.assertRaises(PermissionError):
                pa.open(input_device_index=audio.default_loopback_index(pa))
            app.processEvents()
        warning.assert_called_once()
        self.assertIn('Systemaudioaufnahme', warning.call_args.args[2])
        self.sd.RawInputStream.assert_not_called()

    def test_missing_microphone_reaches_warning(self):
        from PySide6.QtWidgets import QApplication
        from plattform import _macos_hinweise as hints
        app = QApplication.instance() or QApplication([])
        hints.registrieren('Diktat')
        with patch('plattform._macos_hinweise._dialog_zeigen') as warning:
            self.assertIsNone(audio.default_mic_index(Mock(
                get_default_input_device_info=Mock(return_value=None))))
            app.processEvents()
        warning.assert_called_once()
        self.assertIn('Mikrofon', warning.call_args.args[2])

    def test_old_macos_uses_blackhole_without_importing_catap(self):
        self.available.stop()
        with patch.object(audio, '_macos_version', return_value=(14, 1)), \
                patch('importlib.util.find_spec', return_value=object()):
            self.assertEqual(audio.default_loopback_index(audio.make_pa()), 0)

    def test_integer_mono_is_converted_to_stereo_float(self):
        session = Mock(capture_failed=False)
        callback = []
        def record(**kwargs):
            callback.append(kwargs['on_buffer'])
            return session
        with patch.dict(sys.modules, {'catap': types.SimpleNamespace(record_system_audio=record)}):
            stream = audio._TapStream(48000, 2, audio.paFloat32)
            callback[0](types.SimpleNamespace(data=np.array([16384, -16384], '<i2').tobytes(),
                format=types.SimpleNamespace(sample_type='signed_integer', bits_per_sample=16,
                                             sample_rate=48000, num_channels=1)))
            np.testing.assert_array_equal(np.frombuffer(stream.read(2), '<f4'),
                                          [.5, .5, -.5, -.5])
            stream.close()

    def test_callback_queue_is_bounded_without_capture_failure(self):
        session = Mock(capture_failed=False)
        with patch.dict(sys.modules, {'catap': types.SimpleNamespace(
                record_system_audio=Mock(return_value=session))}), \
                patch.object(audio, '_hinweis') as warning:
            stream = audio._TapStream(48000, 2, audio.paFloat32)
            buffer = types.SimpleNamespace(data=np.zeros(2, '<f4').tobytes(),
                format=types.SimpleNamespace(sample_type='float', bits_per_sample=32,
                                             sample_rate=48000, num_channels=2))
            for _ in range(65):
                stream._buffer(buffer)
            self.assertEqual(stream._queue.qsize(), 64)
            self.assertIsNone(stream._failure)
            stream.close()
        warning.assert_not_called()

    def test_ueberlauf_verwirft_ohne_hinweis(self):
        session = Mock(capture_failed=False)
        with patch.dict(sys.modules, {'catap': types.SimpleNamespace(
                record_system_audio=Mock(return_value=session))}), \
                patch.object(audio, '_hinweis') as warning:
            stream = audio._TapStream(48000, 2, audio.paFloat32)
            buffer = types.SimpleNamespace(data=np.zeros(2, '<f4').tobytes(),
                format=types.SimpleNamespace(sample_type='float', bits_per_sample=32,
                                             sample_rate=48000, num_channels=2))
            for _ in range(65):
                stream._buffer(buffer)
            self.assertEqual(len(stream.read(1)), 8)
            self.assertEqual(stream.verworfene_bloecke, 1)
            stream.close()
        warning.assert_not_called()

    def test_startfehler_behaelt_ursache(self):
        session = Mock(capture_failed=False)
        session.start.side_effect = PermissionError('synthetisch verweigert')
        session.stop.side_effect = RuntimeError('Not recording')
        with patch.dict(sys.modules, {'catap': types.SimpleNamespace(
                record_system_audio=Mock(return_value=session))}):
            with self.assertRaisesRegex(PermissionError, 'synthetisch verweigert'):
                audio._TapStream(48000, 2, audio.paFloat32)
        session.close.assert_called_once()
        session.stop.assert_not_called()

    def test_resampling_keeps_frame_rate_across_callback_boundaries(self):
        session = Mock(capture_failed=False)
        with patch.dict(sys.modules, {'catap': types.SimpleNamespace(
                record_system_audio=Mock(return_value=session))}):
            stream = audio._TapStream(48000, 2, audio.paFloat32)
            buffer = types.SimpleNamespace(data=np.full(441 * 2, .25, '<f4').tobytes(),
                format=types.SimpleNamespace(sample_type='float', bits_per_sample=32,
                                             sample_rate=44100, num_channels=2))
            frames = 0
            for _ in range(100):
                stream._buffer(buffer)
                ton = np.frombuffer(stream._queue.get_nowait(), '<f4')
                frames += len(ton) // 2
                np.testing.assert_array_equal(ton, np.full(len(ton), .25, '<f4'))
            self.assertLessEqual(abs(frames - 48000), 2)
            stream.close()


if __name__ == '__main__':
    unittest.main()
