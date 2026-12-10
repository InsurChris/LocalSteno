"""Ordner und Dateisperren unter macOS."""
import os
from pathlib import Path


def _heim(unter, standard):
    heim = os.environ.get("HOME")
    if not heim or not os.path.isabs(heim):
        return standard
    return str(Path(heim) / "Library" / unter)


class Macos:
    def localappdata(self, standard=None):
        return _heim("Application Support", standard)

    def appdata(self, standard=None):
        return _heim("Application Support", standard)

    def sperren(self, dateideskriptor, anzahl):
        import fcntl
        fcntl.lockf(dateideskriptor, fcntl.LOCK_EX | fcntl.LOCK_NB, anzahl)

    def entsperren(self, dateideskriptor, anzahl):
        import fcntl
        fcntl.lockf(dateideskriptor, fcntl.LOCK_UN, anzahl)
