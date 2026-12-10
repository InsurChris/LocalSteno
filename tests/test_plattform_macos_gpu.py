import os
os.environ['TRANSKRIPT_STARTWEICHE'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from plattform.gpu import lade
from plattform.gpu.macos import geraet
from plattform._weiche import aktuelle_plattform

MACOS = os.environ.get('GITHUB_ACTIONS') == 'true' and aktuelle_plattform() == 'macos'


class Gpu(unittest.TestCase):
    def test_register_cuda_dlls_noop(self):
        self.assertIsNone(lade('macos').binde('register_cuda_dlls', {})())

    def test_geraet(self):
        dev, prec = geraet()
        self.assertIn(dev, ('mlx', 'cpu'))
        self.assertIsInstance(prec, str)

    def test_geraet_meldet_fehlendes_metal(self):
        hinweise = []
        dev, prec = geraet(on_hinweis=lambda t: hinweise.append(t))
        self.assertIn(dev, ('mlx', 'cpu'))
        if dev == 'cpu':
            self.assertTrue(hinweise)
            self.assertIn('Metal', hinweise[0])
            self.assertNotIn('Neural-Engine', hinweise[0])
            self.assertIn('CPU', hinweise[0])


if __name__ == '__main__':
    unittest.main()
