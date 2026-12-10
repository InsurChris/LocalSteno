"""Ordner und Dateisperren: wählt die Fassung für das laufende System."""
from typing import Protocol
from plattform._weiche import aktuelle_plattform

class Schnittstelle(Protocol):
    def localappdata(self, *args, **kwargs): ...
    def appdata(self, *args, **kwargs): ...
    def sperren(self, *args, **kwargs): ...
    def entsperren(self, *args, **kwargs): ...

def lade(erzwungen=None) -> Schnittstelle:
    ziel = aktuelle_plattform(erzwungen)
    if ziel == "windows":
        from .windows import WindowsPfade
        return WindowsPfade()
    if ziel == "macos":
        from .macos import Macos
        return Macos()
    from .linux import Linux
    return Linux()
