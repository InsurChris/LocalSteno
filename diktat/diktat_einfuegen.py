"""Einfügen in das Zielfenster, je nach System."""
import sys
from plattform.einfuegen import lade
_windows = lade().modul()


sys.modules[__name__] = _windows
