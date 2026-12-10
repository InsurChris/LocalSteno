"""Erkennt das Betriebssystem."""
import sys
def aktuelle_plattform(erzwungen=None):
    if erzwungen is not None:
        if erzwungen not in ("windows", "macos", "linux"):
            raise ValueError(f"Unbekannte Plattform {erzwungen!r}; erwartet windows, macos oder linux")
        return erzwungen
    if sys.platform == "win32": return "windows"
    if sys.platform == "darwin": return "macos"
    if sys.platform.startswith("linux"): return "linux"
    raise ValueError(f"Nicht unterstuetzte Plattform: {sys.platform!r}")
