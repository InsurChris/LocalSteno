import json
import os
import queue
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np
import transkript_core as core
import nemotron_session as ns


class BufferTests(unittest.TestCase):
    def test_off_has_no_buffer(self):
        session = core.TranscriptSession(None, 0)
        self.assertIsNone(session._nemotron_buffer)
        with patch.object(ns, "run_helper", side_effect=AssertionError("helper")):
            session._finish_nemotron(True)
        self.assertIsNone(session.nemotron_result)

    def test_offsets_and_limit(self):
        b = ns.AudioBuffer(max_samples=48000)
        self.assertTrue(b.append(0, 10.0, np.ones(16000, dtype="<i2")))
        self.assertTrue(b.append(1, 900.0, np.ones(16000, dtype="<i2")))
        self.assertEqual([(e[2], e[3]) for e in b.entries], [(0, 16000), (24000, 40000)])
        self.assertFalse(b.append(2, 901.0, np.ones(16000, dtype="<i2")))
        self.assertTrue(b.overflow)
        self.assertEqual(len(b.pcm), 0)
        b.clear()
        self.assertEqual(b.entries, [])

    def test_clear_prevents_late_append(self):
        b = ns.AudioBuffer()
        b.append(0, 1.0, np.ones(16000, dtype="<i2"))
        b.clear()
        self.assertFalse(b.append(1, 2.0, np.ones(16000, dtype="<i2")))
        self.assertEqual(len(b.pcm), 0)


class MappingTests(unittest.TestCase):
    def test_majority_first_occurrence_single_and_tie(self):
        entries = [(0, 10., 0, 32000), (2, 20., 40000, 56000)]
        segs = [[0., .6, "z"], [.6, 1.1, "x"], [1.1, 2., "z"], [2.5, 3.5, "x"]]
        self.assertEqual(ns.assign_labels(entries, segs), {0: core.LOOPBACK_LABEL+' A', 2: core.LOOPBACK_LABEL+' B'})
        self.assertEqual(ns.assign_labels(entries, [[0, 4, "x"]]), {0: core.LOOPBACK_LABEL, 2: core.LOOPBACK_LABEL})
        with self.assertRaises(ValueError):
            ns.assign_labels(entries, [[4, 4.1, "x"]])
        with self.assertRaises(ValueError):
            ns.assign_labels(entries, [[0, 1, "a"], [1, 2, "b"], [2.5, 3.5, "b"]])

    def test_rewrite_exact_occurrence_and_diagnosis(self):
        old = [('12:00:00', core.LOOPBACK_LABEL+' A', 'Erster Satz.'), ('12:00:00', core.LOOPBACK_LABEL+' A', 'Zweiter Satz.')]
        labels = {0: core.LOOPBACK_LABEL+' B', 1: core.LOOPBACK_LABEL+' A'}
        text = ''.join(f'[{c}] **{l}:** {t}\r\n\r\n' for c,l,t in old)
        new = ns.rewrite_protocol(text, old, labels)
        self.assertIn('**'+core.LOOPBACK_LABEL+' B:** Erster', new)
        self.assertIn('**'+core.LOOPBACK_LABEL+' A:** Zweiter', new)
        self.assertEqual(new.count('\r\n'), 4)
        with self.assertRaises(ValueError):
            ns.rewrite_protocol('', old, labels)


class FailureTests(unittest.TestCase):
    def make_session(self):
        s = core.TranscriptSession(None, 0, nemotron=True)
        s._transcriber = type('Fake', (), {'lines': [('12:00:00', core.LOOPBACK_LABEL+' A', 'Ein Satz.') ]})()
        s._nemotron_buffer.append(0, 1., np.ones(16000, dtype='<i2'))
        return s

    def test_failure_preserves_labels_and_frees_audio(self):
        for error in (FileNotFoundError(), RuntimeError('exit'), ValueError('JSON'), TimeoutError()):
            with self.subTest(error=type(error).__name__):
                s = self.make_session()
                before = list(s.lines)
                with patch.object(ns, 'run_helper', side_effect=error):
                    s._finish_nemotron(True)
                self.assertEqual(s.lines, before)
                self.assertEqual(len(s._nemotron_buffer.pcm), 0)
                self.assertFalse(s.nemotron_result['ok'])

    def test_cancel_and_incomplete_clear(self):
        for cancel in (False, True):
            s = self.make_session()
            if cancel:
                s.cancel_nemotron()
            with patch.object(ns, 'run_helper', side_effect=AssertionError('helper')):
                s._finish_nemotron(False)
            self.assertEqual(len(s._nemotron_buffer.pcm), 0)
            self.assertFalse(s.nemotron_result['ok'])

    def test_success_and_failure_protocol_notice(self):
        with tempfile.TemporaryDirectory() as folder:
            s = self.make_session()
            s.out_path = os.path.join(folder, 'synthetic.md')
            with open(s.out_path, 'w', encoding='utf-8') as f:
                f.write('[12:00:00] **'+core.LOOPBACK_LABEL+' A:** Ein Satz.\n\n')
            with patch.object(ns, 'run_helper', return_value={'ok': True, 'segments': [[0,1,'s']], 'audit': []}):
                s._finish_nemotron(True)
            self.assertTrue(s.nemotron_result['ok'])
            self.assertEqual(s.lines[0][1], core.LOOPBACK_LABEL)
            with open(s.out_path, encoding='utf-8') as f:
                self.assertIn('neu zugeordnet', f.read())
            self.assertEqual(len(s._nemotron_buffer.pcm), 0)


class MissingVoiceActivityTests(unittest.TestCase):
    def test_missing_vad_is_explicit_unknown_between_two_known_speakers(self):
        entries=[(0,1.,0,16000),(1,2.,24000,40000),(2,3.,48000,64000)]
        labels=ns.assign_labels(entries,[[0.,1.,'first'],[3.,4.,'second']])
        self.assertEqual(labels,{0:core.LOOPBACK_LABEL+' A',1:core.LOOPBACK_LABEL+' (nicht zugeordnet)',2:core.LOOPBACK_LABEL+' B'})

    def test_partial_vad_updates_known_lines_clears_buffer_and_reports_unknown(self):
        from types import SimpleNamespace
        import numpy as np
        seen=[]
        s=core.TranscriptSession(None,0,nemotron=True,on_error=lambda *a:seen.append(a))
        s._transcriber=SimpleNamespace(lines=[('00:00:01',core.LOOPBACK_LABEL+' A','Erster synthetischer Satz.'),('00:00:02',core.LOOPBACK_LABEL+' A','Unklare synthetische Rede.'),('00:00:03',core.LOOPBACK_LABEL+' A','Dritter synthetischer Satz.')])
        for i in range(3):s._retain_nemotron_audio(i,1700000000.+i,np.ones(16000,dtype='<i2'))
        with patch.object(ns,'run_helper',return_value={'ok':True,'segments':[[0.,1.,'first'],[3.,4.,'second']],'audit':[]}):
            s._finish_nemotron(True)
        self.assertTrue(s.nemotron_result['ok'])
        self.assertEqual(s.nemotron_result['unassigned'],1)
        self.assertEqual(s.lines[1][1],core.LOOPBACK_LABEL+' (nicht zugeordnet)')
        self.assertEqual(len(s._nemotron_buffer.pcm),0)
        self.assertIn('1 Äußerung',seen[-1][1])

if __name__ == '__main__':
    unittest.main()
