"""COM-Umgebung für Tonaufrufe; außerhalb von Windows ohne Wirkung."""
import sys
from plattform.audio import lade
sys.modules[__name__] = lade().modul()
