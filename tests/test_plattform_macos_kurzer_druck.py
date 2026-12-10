import os
import sys
import time
import unittest

os.environ.setdefault('TRANSKRIPT_STARTWEICHE', '1')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class KurzerDruckMac(unittest.TestCase):
    def _taste(self, mindestdauer_ms):
        from plattform.hotkey.macos import Diktattaste
        self.log = []
        return Diktattaste(on_start=lambda: self.log.append('start'),
                           on_stop=lambda: self.log.append('stop'),
                           on_abbruch=lambda: self.log.append('abbruch'),
                           on_bestaetigt=lambda: self.log.append('bestaetigt'),
                           mindestdauer_ms=mindestdauer_ms)

    def test_kurzer_druck_bricht_ab(self):
        taste = self._taste(800)
        taste._ereignis(True)
        taste._ereignis(False)
        self.assertEqual(self.log, ['start', 'abbruch'])

    def test_langer_druck_wird_verwertet(self):
        taste = self._taste(60)
        taste._ereignis(True)
        time.sleep(0.25)
        taste._ereignis(False)
        self.assertEqual(self.log, ['start', 'bestaetigt', 'stop'])

    def test_kurz_nach_langem_druck(self):
        taste = self._taste(150)
        taste._ereignis(True)
        time.sleep(0.4)
        taste._ereignis(False)
        taste._ereignis(True)
        taste._ereignis(False)
        self.assertEqual(self.log, ['start', 'bestaetigt', 'stop', 'start', 'abbruch'])

    def test_ohne_bestaetigung_bleibt_der_umschalter(self):
        from plattform.hotkey.macos import Diktattaste
        log = []
        taste = Diktattaste(on_start=lambda: log.append('start'),
                            on_stop=lambda: log.append('stop'),
                            on_abbruch=lambda: log.append('abbruch'))
        taste._ereignis(True)
        taste._ereignis(False)
        self.assertEqual(log, ['start', 'stop'])


if __name__ == '__main__':
    unittest.main()
