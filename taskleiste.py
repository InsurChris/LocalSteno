"""Zuordnung des Fensters in Taskleiste oder Dock, je nach System."""
import sys
from plattform.autostart import lade
sys.modules[__name__] = lade().modul()
