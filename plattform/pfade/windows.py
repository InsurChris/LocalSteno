"""Ordner und Dateisperren unter Windows."""
import os
class WindowsPfade:
    def localappdata(self, standard=None):
        return os.environ.get("LOCALAPPDATA", standard)
    def appdata(self, standard=None):
        return os.environ.get("APPDATA", standard)

    def sperren(self, dateideskriptor, anzahl):
        import msvcrt
        return msvcrt.locking(dateideskriptor, msvcrt.LK_NBLCK, anzahl)
    def entsperren(self, dateideskriptor, anzahl):
        import msvcrt
        return msvcrt.locking(dateideskriptor, msvcrt.LK_UNLCK, anzahl)
