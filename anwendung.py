"""Name, Kennungen und Ordner des Programms an einer Stelle."""
import os

NAME = "LocalSteno"
KENNUNG = "io.github.localsteno"


def datenordner(*unter):
    """Benutzerordner für Einstellungen, Vorlagen, Modelle und Protokolle des Programms.

    Windows: %LOCALAPPDATA%, macOS: ~/Library/Application Support,
    Linux: $XDG_DATA_HOME oder ~/.local/share. Mit LOCALSTENO_DATEN umlenkbar.
    """
    wunsch = os.environ.get("LOCALSTENO_DATEN", "")
    if wunsch and os.path.isabs(wunsch):
        basis = wunsch
    else:
        from plattform.pfade import lade
        basis = os.path.join(lade().localappdata() or os.path.expanduser("~"), NAME)
    ordner = os.path.join(basis, *unter)
    os.makedirs(ordner, exist_ok=True)
    return ordner


def protokollordner():
    """Ablage der technischen Laufprotokolle (ohne Gesprächsinhalt)."""
    return datenordner("logs")
