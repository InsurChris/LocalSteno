"""Puffer und Aufruf der Sprecherzuordnung nach dem Gespräch, je nach System."""
import sys
from plattform.rechenwerk import lade
sys.modules[__name__] = lade().hilfsmodul()
