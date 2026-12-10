"""Grafikkarte unter macOS."""
import sys


def register_cuda_dlls():
    return None


def _metal_hinweis():
    return ('Die Grafikbeschleunigung über Metal ist auf diesem Mac nicht verfügbar. '
            'Die Transkription rechnet deshalb auf der CPU. Für Metal wird '
            'ein Apple-Silicon-Mac benötigt.')


def geraet(on_hinweis=None):
    try:
        import mlx.core as mlx
        verfuegbar = bool(mlx.metal.is_available())
    except (ImportError, OSError, AttributeError):
        verfuegbar = False
    if verfuegbar:
        return 'mlx', 'float16'
    if on_hinweis:
        on_hinweis(_metal_hinweis())
    return 'cpu', 'int8'


class Macos:
    def binde(self, name, namensraum):
        return globals()[name]

    def modul(self):
        return sys.modules[__name__]
