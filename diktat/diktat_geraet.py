"""Wahl des Mikrofons für das Diktat, je nach System."""
import sys
from plattform.audio import lade
if __name__ == "__main__":
    lade().ausfuehren('diktat_geraet')
else:
    sys.modules[__name__] = lade().hilfsmodul('diktat_geraet')
