"""Ordner und Dateisperren unter Linux."""
import os
from pathlib import Path

def xdg(variable, fallback):
    wert = os.environ.get(variable, '')
    return wert if os.path.isabs(wert) else str(Path.home() / fallback)

class Linux:
    def localappdata(self, standard=None):
        return xdg('XDG_DATA_HOME', '.local/share')
    def appdata(self, standard=None):
        return xdg('XDG_CONFIG_HOME', '.config')
    def cache(self):
        return xdg('XDG_CACHE_HOME', '.cache')
    def sperren(self, dateideskriptor, anzahl):
        import fcntl
        fcntl.lockf(dateideskriptor, fcntl.LOCK_EX | fcntl.LOCK_NB, anzahl)
    def entsperren(self, dateideskriptor, anzahl):
        import fcntl
        fcntl.lockf(dateideskriptor, fcntl.LOCK_UN, anzahl)
