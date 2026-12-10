"""Eigener Prozess für die Sprecherzuordnung nach dem Gespräch; Ton kommt über stdin."""
import sys
from plattform.rechenwerk import windows as _helfer
if __name__ == "__main__":
    raise SystemExit(_helfer.main())
sys.modules[__name__] = _helfer
