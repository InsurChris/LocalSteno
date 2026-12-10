"""Erkennt, wer das Programm am Mac beendet hat."""
import atexit
import os
import sys
import threading

WARTEN_JE_THREAD_S = 10


def ohne_abbau_beenden(rueckgabe=0, _ende=os._exit):
    for faden in threading.enumerate():
        if faden is threading.current_thread() or faden.daemon:
            continue
        faden.join(WARTEN_JE_THREAD_S)
    try:
        atexit._run_exitfuncs()
    except Exception:
        pass
    for strom in (sys.stdout, sys.stderr):
        try:
            if strom is not None:
                strom.flush()
        except Exception:
            pass
    _ende(int(rueckgabe or 0))
