"""Ton unter macOS (wiedergabesitzungen)."""
from __future__ import annotations


class Sitzung:
    __slots__ = ("programm", "pegel", "stumm", "aktiv")

    def __init__(self, programm, pegel, stumm, aktiv):
        self.programm = programm
        self.pegel = pegel
        self.stumm = stumm
        self.aktiv = aktiv

    def __repr__(self):
        return "Sitzung(%r, %.0f%%, stumm=%s, aktiv=%s)" % (
            self.programm, self.pegel, self.stumm, self.aktiv)


def sitzungen(geraetename=None):
    return []


def mixer_text_aus(liste):
    if not liste:
        return ""
    ordnung = sorted(liste, key=lambda s: (not s.aktiv, s.pegel, s.programm.lower()))
    teile = []
    for s in ordnung:
        t = "%s %.0f %%" % (s.programm, s.pegel)
        if s.stumm:
            t += " stumm"
        if not s.aktiv:
            t += " (ruht)"
        teile.append(t)
    return " Lautstärkemixer jetzt: " + ", ".join(teile) + "."


def mixer_text(geraetename=None):
    return ""


if __name__ == "__main__":
    print("(macOS: kein programmatischer Lautstaerkemixer)")
