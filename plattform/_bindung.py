"""Bindet eine Funktion an den Namensraum des aufrufenden Moduls.

Folge: Eine so gebundene Funktion sieht nur Namen des Aufrufers. Eigene Hilfswerte muss
sie selbst importieren."""
from types import FunctionType
def binde(funktion, namensraum):
    fn = FunctionType(funktion.__code__, namensraum, funktion.__name__, funktion.__defaults__, funktion.__closure__)
    fn.__kwdefaults__ = funktion.__kwdefaults__
    fn.__annotations__ = funktion.__annotations__.copy()
    fn.__doc__ = funktion.__doc__
    fn.__dict__.update(funktion.__dict__)
    fn.__qualname__ = funktion.__qualname__
    return fn
