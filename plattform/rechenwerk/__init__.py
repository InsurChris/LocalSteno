"""Spracherkennung: wählt die Fassung für das laufende System."""
from typing import Protocol
from plattform._weiche import aktuelle_plattform

class Schnittstelle(Protocol):
    def binde(self, *args, **kwargs): ...
    def modul(self, *args, **kwargs): ...
    def hilfsmodul(self, *args, **kwargs): ...
    def audio_decoder(self, *args, **kwargs): ...
    def vad_werkzeuge(self, *args, **kwargs): ...

def lade(erzwungen=None) -> Schnittstelle:
    ziel = aktuelle_plattform(erzwungen)
    if ziel == "windows":
        from .windows import WindowsRechenwerk
        return WindowsRechenwerk()
    if ziel == "macos":
        from .macos import Macos
        return Macos()
    from .linux import Linux
    return Linux()
