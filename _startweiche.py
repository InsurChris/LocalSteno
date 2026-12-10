"""Startet das Programm in seiner eigenen Python-Umgebung neu, falls nötig."""
from plattform._weiche import aktuelle_plattform as _aktuelle_plattform
from plattform.autostart import lade as _plattform_autostart
from plattform.pfade import lade as _plattform_pfade

import os
import subprocess
import sys

MARKER = "TRANSKRIPT_STARTWEICHE"

def venv_kandidaten(projektordner):
    lokal = _plattform_pfade().localappdata("")
    kandidaten = []
    if lokal:
        kandidaten.append(os.path.join(lokal, "LocalSteno", "venv"))
    kandidaten.append(os.path.join(projektordner, ".venv"))
    return kandidaten


venv_startbar = _plattform_autostart().binde('venv_startbar', globals())


interpreter_in = _plattform_autostart().binde('interpreter_in', globals())


def _gleich(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


_meldung = _plattform_autostart().binde('_meldung', globals())


in_venv_neustarten = _plattform_autostart().binde('in_venv_neustarten', globals())


_keine_venv = _plattform_autostart().binde('_keine_venv', globals())
