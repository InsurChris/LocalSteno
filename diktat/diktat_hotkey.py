"""Diktattaste, je nach System."""
import sys
from plattform.hotkey import lade
_windows = lade().modul()
ctypes, wt, user32 = _windows.ctypes, _windows.wt, _windows.user32
_HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.CallNextHookEx.restype = ctypes.c_ssize_t
sys.modules[__name__] = _windows
