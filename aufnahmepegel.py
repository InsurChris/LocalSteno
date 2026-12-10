"""Aufnahmepegel des Mikrofons, je nach System."""
import sys
from plattform.audio import lade
if __name__ == "__main__":
    lade().ausfuehren('aufnahmepegel')
else:
    sys.modules[__name__] = lade().hilfsmodul('aufnahmepegel')
