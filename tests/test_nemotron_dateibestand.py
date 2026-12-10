import io
import unittest
from unittest.mock import patch
import nemotron_session as ns


class TestNemotronDateibestand(unittest.TestCase):
    def test_fehlende_unetikettierte_letzte_zeile_wird_bemerkt(self):
        lines = [('10:00:00', 'Gegenüber A', 'eins'), ('10:00:01', 'Ich', 'zwei'), ('10:00:02', 'Ich', 'drei')]
        text = '[10:00:00] **Gegenüber A:** eins\n[10:00:01] **Ich:** zwei\n'
        with self.assertRaises(ValueError):
            ns.rewrite_protocol(text, lines, {0: 'Gegenüber'})

    def test_vollstaendiger_bestand_bleibt_bearbeitbar(self):
        lines = [('10:00:00', 'Gegenüber A', 'eins'), ('10:00:01', 'Ich', 'zwei')]
        text = '[10:00:00] **Gegenüber A:** eins\n[10:00:01] **Ich:** zwei\n'
        result = ns.rewrite_protocol(text, lines, {0: 'Gegenüber'})
        self.assertIn('**Gegenüber:** eins', result)
        self.assertIn('**Ich:** zwei', result)

    def files(self, fail_read=False, fail_close=False):
        disk = {'a': b'ALT-A', 'b': b'ALT-B'}
        opened = []
        class File(io.BytesIO):
            def __init__(self, path, first):
                super().__init__(disk[path]); self.path = path; self.first = first
            def read(self, *args):
                if self.first and fail_read:
                    raise OSError('synthetischer Lesefehler')
                return super().read(*args)
            def flush(self):
                if not self.closed:
                    disk[self.path] = self.getvalue()
            def close(self):
                if not self.closed:
                    self.flush(); super().close()
                    if self.first and fail_close:
                        raise OSError('synthetischer Schliessfehler')
        def factory(path, mode):
            f = File(path, not opened); opened.append(f); return f
        self.addCleanup(lambda: [io.BytesIO.close(f) for f in opened if not f.closed])
        return disk, opened, factory

    def test_lesefehler_nach_oeffnen_schliesst_die_neue_datei(self):
        _, opened, factory = self.files(fail_read=True)
        with patch.object(ns, 'open', side_effect=factory, create=True), self.assertRaises(OSError):
            ns.write_text_transaction([('a', 'NEU')])
        self.assertTrue(all(f.closed for f in opened))

    def test_schliessfehler_ueberspringt_keine_weitere_datei(self):
        _, opened, factory = self.files(fail_close=True)
        with patch.object(ns, 'open', side_effect=factory, create=True), self.assertRaises(OSError):
            ns.write_text_transaction([('a', 'NEU-A'), ('b', 'NEU-B')])
        self.assertTrue(all(f.closed for f in opened))

    def test_schliessfehler_meldet_nicht_halb_uebernommene_dateien(self):
        disk, _, factory = self.files(fail_close=True)
        with patch.object(ns, 'open', side_effect=factory, create=True), self.assertRaises(OSError):
            ns.write_text_transaction([('a', 'NEU-A'), ('b', 'NEU-B')])
        self.assertEqual(disk, {'a': b'ALT-A', 'b': b'ALT-B'})


if __name__ == '__main__':
    unittest.main()
