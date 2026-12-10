"""Ton unter macOS (aufnahmepegel)."""
from __future__ import annotations

SOLL_PEGEL = 85.0
MINDEST_PEGEL = 80.0


class Endpunkt:
    __slots__ = ("name", "pegel", "dezibel")

    def __init__(self, name, pegel, dezibel):
        self.name = name
        self.pegel = pegel
        self.dezibel = dezibel

    def __repr__(self):
        return "Endpunkt(%r, %.0f%%, %.1f dB)" % (self.name, self.pegel, self.dezibel)


def aufnahmegeraete():
    return []


def _namen_passen(endpunkt_name, gesucht):
    a = (endpunkt_name or "").strip().lower()
    b = (gesucht or "").strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True
    kurz, lang = (a, b) if len(a) <= len(b) else (b, a)
    return len(kurz) >= 8 and kurz in lang


def passenden_endpunkt(geraetename):
    return None


def pegel_lesen(geraetename=None):
    return None


def pegel_setzen(geraetename, prozent):
    return False


def pegel_pruefen(geraetename, korrigieren=False, soll=SOLL_PEGEL, mindest=MINDEST_PEGEL):
    return ("unbekannt", "Aufnahmepegel nicht lesbar (macOS: Systemeinstellungen -> Ton -> Eingabe)", None, None)


def wiedergabe_spitzen():
    return []


def _ohne_loopback_zusatz(name):
    n = (name or "").strip()
    if n.lower().endswith("[loopback]"):
        n = n[:-len("[loopback]")].rstrip()
    return n


def tongeraet_neben(aktuelles_geraet, proben=None, schwelle=1e-3):
    return None


if __name__ == "__main__":
    print("(macOS: kein programmatischer Aufnahmepegel)")
