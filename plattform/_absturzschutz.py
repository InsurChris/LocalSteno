"""Verhindert Speicherabbilder: Sie könnten Ton und Text enthalten."""
import sys

SEM_FAILCRITICALERRORS = 0x0001
SEM_NOGPFAULTERRORBOX = 0x0002
SEM_NOOPENFILEERRORBOX = 0x8000
SCHUTZ = SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX


FATALE_SIGNALE = ("SIGQUIT", "SIGILL", "SIGTRAP", "SIGABRT", "SIGBUS", "SIGFPE",
                  "SIGSEGV", "SIGSYS", "SIGXCPU")
PFLICHTSIGNALE = ("SIGSEGV", "SIGABRT", "SIGBUS", "SIGILL", "SIGFPE")
PR_GET_DUMPABLE = 3
PR_SET_DUMPABLE = 4

_signalstand = {}


def _resource_modul():
    import resource
    return resource


def _libc():
    import ctypes
    return ctypes.CDLL(None, use_errno=True)


def _exit_adresse(libc):
    import ctypes
    return ctypes.cast(libc._exit, ctypes.c_void_p).value


def _signalnummern():
    import signal
    return {n: int(getattr(signal, n)) for n in FATALE_SIGNALE if hasattr(signal, n)}


def _signalschicht_steht():
    nummern = _signalnummern()
    if any(name not in nummern for name in PFLICHTSIGNALE):
        return False
    return all(_signalstand.get(n) for n in nummern.values())


def _posix_einschalten():
    nummern = _signalnummern()
    stand = {"rlimit_core": False, "dumpable_aus": None,
             "signale": sum(1 for n in nummern.values() if _signalstand.get(n)),
             "signale_neu": 0, "signalschicht": False}
    try:
        resource = _resource_modul()
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        stand["rlimit_core"] = True
    except Exception:
        pass
    libc = None
    try:
        libc = _libc()
    except Exception:
        stand["signalschicht"] = _signalschicht_steht()
        return stand
    if sys.platform.startswith("linux"):
        try:
            libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)
            stand["dumpable_aus"] = libc.prctl(PR_GET_DUMPABLE, 0, 0, 0, 0) == 0
        except Exception:
            stand["dumpable_aus"] = False
    offen = [n for n in nummern.values() if not _signalstand.get(n)]
    if offen:
        try:
            import ctypes
            try:
                libc.signal.restype = ctypes.c_void_p
                libc.signal.argtypes = [ctypes.c_int, ctypes.c_void_p]
            except AttributeError:
                pass
            adresse = _exit_adresse(libc)
            sig_err = {-1, (1 << 64) - 1, (1 << 32) - 1}
            for nummer in offen:
                try:
                    rueck = libc.signal(nummer, adresse)
                    if rueck is not None and int(rueck) in sig_err:
                        continue
                    _signalstand[nummer] = True
                    stand["signale"] += 1
                    stand["signale_neu"] += 1
                except Exception:
                    pass
        except Exception:
            pass
    stand["signalschicht"] = _signalschicht_steht()
    return stand


class kurz_einsehbar:
    """Hebt PR_SET_DUMPABLE nur für die Anmeldung beim Desktop-Portal kurz auf.

    Mit dumpable 0 gehört /proc/<pid>/root root; xdg-desktop-portal kann das Programm dann
    nicht zuordnen und lehnt GlobalShortcuts ab (AccessDenied). Das Portal merkt sich die
    Zuordnung je D-Bus-Verbindung, danach gilt der Schutz wieder. Core-Dumps bleiben über
    RLIMIT_CORE 0 auch im Fenster aus.
    """
    def __enter__(self):
        self._war_aus = False
        if sys.platform.startswith("linux"):
            try:
                libc = _libc()
                self._war_aus = libc.prctl(PR_GET_DUMPABLE, 0, 0, 0, 0) == 0
                if self._war_aus:
                    libc.prctl(PR_SET_DUMPABLE, 1, 0, 0, 0)
            except Exception:
                self._war_aus = False
        return self
    def __exit__(self, *_):
        if self._war_aus:
            try:
                _libc().prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)
            except Exception:
                pass
        return False


def _posix_aktiv():
    try:
        resource = _resource_modul()
        if resource.getrlimit(resource.RLIMIT_CORE)[0] != 0:
            return False
        if sys.platform.startswith("linux"):
            if _libc().prctl(PR_GET_DUMPABLE, 0, 0, 0, 0) != 0:
                return False
        return _signalschicht_steht()
    except Exception:
        return False


def einschalten():
    if sys.platform != "win32":
        try:
            return _posix_einschalten()
        except Exception:
            return None
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32")
        k32.SetErrorMode(int(k32.GetErrorMode()) | SCHUTZ)
        return int(k32.GetErrorMode())
    except Exception:
        return None


def aktiv():
    if sys.platform != "win32":
        return _posix_aktiv()
    try:
        import ctypes
        return bool(int(ctypes.WinDLL("kernel32").GetErrorMode()) & SEM_NOGPFAULTERRORBOX)
    except Exception:
        return False


einschalten()
