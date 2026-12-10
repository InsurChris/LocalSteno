"""Lautstärke der Programme, die gerade Ton ausgeben, je nach System."""
import sys
from plattform.audio import lade
if __name__ == "__main__":
    lade().ausfuehren('wiedergabesitzungen')
else:
    sys.modules[__name__] = lade().hilfsmodul('wiedergabesitzungen')
