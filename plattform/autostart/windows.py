"""Start und Autostart unter Windows."""
from plattform._weiche import aktuelle_plattform as _aktuelle_plattform

import ctypes
from windows_com import com_context
import os
from ctypes import wintypes

__all__ = [
    "APP_ID", "fenster_identitaet_setzen", "fenster_identitaet_lesen",
    "lnk_appid_setzen", "lnk_appid_lesen", "relaunch_befehl",
]

APP_ID = "LocalSteno.LiveTranskription"

_HIER = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
S_OK = 0


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_byte * 8)]

    def __init__(self, text=None):
        super().__init__()
        if text:
            ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p(text),
                                                ctypes.byref(self))


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", wintypes.USHORT),
                ("wReserved1", wintypes.USHORT),
                ("wReserved2", wintypes.USHORT),
                ("wReserved3", wintypes.USHORT),
                ("zeiger", ctypes.c_void_p),
                ("_rest", ctypes.c_byte * 8)]


VT_EMPTY = 0
VT_LPWSTR = 31


_FMTID_APPUSERMODEL = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"
PID_ID = 5
PID_RELAUNCH_COMMAND = 2
PID_RELAUNCH_ICON = 3
PID_RELAUNCH_NAME = 4

IID_IPROPERTYSTORE = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"
IID_ISHELLLINKW = "{000214F9-0000-0000-C000-000000000046}"
IID_IPERSISTFILE = "{0000010B-0000-0000-C000-000000000046}"
CLSID_SHELLLINK = "{00021401-0000-0000-C000-000000000046}"

_IPS_RELEASE, _IPS_GETVALUE, _IPS_SETVALUE, _IPS_COMMIT = 2, 5, 6, 7
_IPF_RELEASE, _IPF_LOAD, _IPF_SAVE = 2, 5, 6
_IUNK_QUERYINTERFACE, _IUNK_RELEASE = 0, 2

STGM_READ = 0
STGM_READWRITE = 2


def _schluessel(pid):
    k = PROPERTYKEY()
    k.fmtid = GUID(_FMTID_APPUSERMODEL)
    k.pid = pid
    return k


def _ruf(zeiger, index, *args, argtypes=()):
    vtbl = ctypes.cast(zeiger,
                       ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
    return proto(vtbl[index])(zeiger, *args)


def _freigeben(zeiger, index=_IUNK_RELEASE):
    if zeiger:
        try:
            _ruf(zeiger, index)
        except Exception:
            pass


def _text_setzen(store, pid, wert):
    pv = PROPVARIANT()
    kopie = ctypes.c_void_p()
    if ctypes.windll.shlwapi.SHStrDupW(ctypes.c_wchar_p(wert),
                                       ctypes.byref(kopie)) != S_OK:
        return False
    pv.vt = VT_LPWSTR
    pv.zeiger = kopie
    try:
        schluessel = _schluessel(pid)
        hr = _ruf(store, _IPS_SETVALUE,
                  ctypes.byref(schluessel), ctypes.byref(pv),
                  argtypes=(ctypes.c_void_p, ctypes.c_void_p))
        return hr == S_OK
    finally:
        ctypes.windll.ole32.PropVariantClear(ctypes.byref(pv))


def _text_lesen(store, pid):
    pv = PROPVARIANT()
    schluessel = _schluessel(pid)
    hr = _ruf(store, _IPS_GETVALUE,
              ctypes.byref(schluessel), ctypes.byref(pv),
              argtypes=(ctypes.c_void_p, ctypes.c_void_p))
    if hr != S_OK:
        return None
    try:
        if pv.vt != VT_LPWSTR or not pv.zeiger:
            return None
        return ctypes.wstring_at(pv.zeiger)
    finally:
        ctypes.windll.ole32.PropVariantClear(ctypes.byref(pv))


def relaunch_befehl(basis=None):
    import sys
    basis = basis or _HIER
    pythonw = os.path.join(sys.prefix, "Scripts", "pythonw.exe")
    return '"%s" "%s"' % (pythonw, os.path.join(basis, "transkript_gui.py"))


def icon_resource(basis=None):
    import anwendung
    return "%s,0" % os.path.join(anwendung.datenordner("symbole"), "Transkription.ico")


def desktop_verknuepfung():
    puffer = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, puffer)
    return os.path.join(puffer.value, "Live-Transkription.lnk")


def _fenster_store(hwnd):
    ctypes.windll.shell32.SHGetPropertyStoreForWindow.argtypes = (
        wintypes.HWND, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))
    ctypes.windll.shell32.SHGetPropertyStoreForWindow.restype = ctypes.HRESULT
    store = ctypes.c_void_p()
    iid = GUID(IID_IPROPERTYSTORE)
    hr = ctypes.windll.shell32.SHGetPropertyStoreForWindow(
        wintypes.HWND(hwnd), ctypes.byref(iid), ctypes.byref(store))
    if hr != S_OK or not store:
        return None
    return store


def fenster_identitaet_setzen(hwnd, app_id=APP_ID, basis=None,
                              anzeigename="Live-Transkription"):
    if _aktuelle_plattform() != "windows" or not hwnd:
        return False
    store = None
    try:
        store = _fenster_store(hwnd)
        if not store:
            return False
        ok = _text_setzen(store, PID_ID, app_id)
        ok &= _text_setzen(store, PID_RELAUNCH_COMMAND, relaunch_befehl(basis))
        ok &= _text_setzen(store, PID_RELAUNCH_ICON, icon_resource(basis))
        ok &= _text_setzen(store, PID_RELAUNCH_NAME, anzeigename)
        if _ruf(store, _IPS_COMMIT) != S_OK:
            return False
        return bool(ok)
    except Exception:
        return False
    finally:
        _freigeben(store, _IPS_RELEASE)


def fenster_identitaet_lesen(hwnd):
    if _aktuelle_plattform() != "windows" or not hwnd:
        return {}
    store = None
    try:
        store = _fenster_store(hwnd)
        if not store:
            return {}
        return {
            "id": _text_lesen(store, PID_ID),
            "command": _text_lesen(store, PID_RELAUNCH_COMMAND),
            "icon": _text_lesen(store, PID_RELAUNCH_ICON),
            "name": _text_lesen(store, PID_RELAUNCH_NAME),
        }
    except Exception:
        return {}
    finally:
        _freigeben(store, _IPS_RELEASE)


def _lnk_oeffnen(pfad, schreibend):
    ctypes.windll.ole32.CoCreateInstance.argtypes = (
        ctypes.POINTER(GUID), ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))
    ctypes.windll.ole32.CoCreateInstance.restype = ctypes.HRESULT
    link = ctypes.c_void_p()
    clsid = GUID(CLSID_SHELLLINK)
    iid_link = GUID(IID_ISHELLLINKW)
    hr = ctypes.windll.ole32.CoCreateInstance(
        ctypes.byref(clsid), None, 1 | 4,
        ctypes.byref(iid_link), ctypes.byref(link))
    if hr != S_OK or not link:
        return None, None, None

    persist = ctypes.c_void_p()
    iid_persist = GUID(IID_IPERSISTFILE)
    hr = _ruf(link, _IUNK_QUERYINTERFACE,
              ctypes.byref(iid_persist), ctypes.byref(persist),
              argtypes=(ctypes.c_void_p, ctypes.c_void_p))
    if hr != S_OK or not persist:
        _freigeben(link)
        return None, None, None

    hr = _ruf(persist, _IPF_LOAD,
              ctypes.c_wchar_p(os.path.abspath(pfad)),
              wintypes.DWORD(STGM_READWRITE if schreibend else STGM_READ),
              argtypes=(ctypes.c_wchar_p, wintypes.DWORD))
    if hr != S_OK:
        _freigeben(persist)
        _freigeben(link)
        return None, None, None

    store = ctypes.c_void_p()
    iid_store = GUID(IID_IPROPERTYSTORE)
    hr = _ruf(link, _IUNK_QUERYINTERFACE,
              ctypes.byref(iid_store), ctypes.byref(store),
              argtypes=(ctypes.c_void_p, ctypes.c_void_p))
    if hr != S_OK or not store:
        _freigeben(persist)
        _freigeben(link)
        return None, None, None
    return link, persist, store


def lnk_appid_setzen(pfad, app_id=APP_ID):
    if _aktuelle_plattform() != "windows" or not os.path.exists(pfad):
        return False
    if lnk_appid_lesen(pfad) == app_id:
        return True
    try:
        with com_context(2):
            link = persist = store = None
            try:
                link, persist, store = _lnk_oeffnen(pfad, True)
                if not store:
                    return False
                if not _text_setzen(store, PID_ID, app_id):
                    return False
                if _ruf(store, _IPS_COMMIT) != S_OK:
                    return False
                hr = _ruf(persist, _IPF_SAVE,
                          ctypes.c_wchar_p(os.path.abspath(pfad)), wintypes.BOOL(True),
                          argtypes=(ctypes.c_wchar_p, wintypes.BOOL))
                return hr == S_OK
            finally:
                _freigeben(store, _IPS_RELEASE)
                _freigeben(persist, _IPF_RELEASE)
                _freigeben(link)
    except Exception:
        return False


def lnk_appid_lesen(pfad):
    if _aktuelle_plattform() != "windows" or not os.path.exists(pfad):
        return None
    try:
        with com_context(2):
            link = persist = store = None
            try:
                link, persist, store = _lnk_oeffnen(pfad, False)
                if not store:
                    return None
                return _text_lesen(store, PID_ID)
            finally:
                _freigeben(store, _IPS_RELEASE)
                _freigeben(persist, _IPF_RELEASE)
                _freigeben(link)
    except Exception:
        return None


from plattform._bindung import binde as _binde
class WindowsAutostart:
    def binde(self, name, namensraum):
        return _binde(globals()[name], namensraum)
    def modul(self):
        import sys
        return sys.modules[__name__]


def _meldung(text, titel="Live-Transkription"):
    try:
        import sprache
        text, titel = sprache.tr(text), sprache.tr(titel)
    except Exception:
        pass
    print(text)
    if _aktuelle_plattform() == "windows":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text, titel, 0x00000030)
        except Exception:
            pass


def in_venv_neustarten(gui=True):
    if os.environ.get(MARKER) == "1":
        return

    skript = os.path.abspath(sys.argv[0] if sys.argv and sys.argv[0] else __file__)
    projektordner = os.path.dirname(os.path.abspath(__file__))

    for venv in venv_kandidaten(projektordner):
        if _gleich(sys.prefix, venv):
            return
        exe = interpreter_in(venv, gui)
        if not os.path.exists(exe) or not venv_startbar(venv):
            continue
        umgebung = dict(os.environ, **{MARKER: "1"})
        befehl = [exe, skript] + list(sys.argv[1:])
        if gui:
            subprocess.Popen(befehl, cwd=projektordner, env=umgebung, close_fds=True,
                             creationflags=(subprocess.CREATE_NO_WINDOW if _aktuelle_plattform() == "windows" else 0))
            sys.exit(0)
        sys.exit(subprocess.call(befehl, cwd=projektordner, env=umgebung,
                                 creationflags=(subprocess.CREATE_NO_WINDOW if _aktuelle_plattform() == "windows" else 0)))

    _keine_venv(projektordner, gui)


def _keine_venv(projektordner, gui):
    text = ("Die Einrichtung fehlt noch.\n\nBitte einmal „Installieren.cmd“ in diesem Ordner "
            "starten:\n" + projektordner)
    if gui:
        _meldung(text)
    else:
        print(text, file=sys.stderr)
    sys.exit(2)


_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_NAME = "LocalSteno Diktat"


def autostart_ordner():
    """Windows startet das Diktat über einen Eintrag in der Registrierung, nicht über einen Ordner."""
    from plattform.autostart.windows import _RUN
    return "HKEY_CURRENT_USER\\" + _RUN


def autostart_aktiv():
    import winreg
    from plattform.autostart.windows import _RUN, _RUN_NAME
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN) as k:
            return bool(winreg.QueryValueEx(k, _RUN_NAME)[0])
    except OSError:
        return False


def autostart_setzen(an):
    import winreg
    from plattform.autostart.windows import _RUN, _RUN_NAME
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN) as k:
        if an:
            pythonw = os.path.join(sys.prefix, "Scripts", "pythonw.exe")
            winreg.SetValueEx(k, _RUN_NAME, 0, winreg.REG_SZ,
                              '"%s" "%s" --autostart' % (pythonw, DIKTAT_SKRIPT))
        else:
            try:
                winreg.DeleteValue(k, _RUN_NAME)
            except FileNotFoundError:
                pass
    return autostart_aktiv()


def einzige_instanz(name=None):
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = k32.CreateMutexW(None, False, name or INSTANZ_NAME)
    if not handle:
        return 0
    if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
        k32.CloseHandle(handle)
        return None
    return handle


def ollama_programm():
    import shutil
    for basis in (_plattform_pfade().localappdata(), os.environ.get("PROGRAMFILES"),
                  os.environ.get("PROGRAMFILES(X86)")):
        if not basis:
            continue
        for unter in (("Programs", "Ollama"), ("Ollama",)):
            kandidat = os.path.join(basis, *unter, "ollama.exe")
            if os.path.isfile(kandidat):
                return kandidat
    return shutil.which("ollama")


def ollama_bereitmachen(url=None, wartesekunden=None, on_status=None):
    url = url or DEFAULT_OLLAMA_URL
    if ollama_laeuft(url):
        return True
    if os.environ.get("TRANSKRIPT_OLLAMA_AUTOSTART", "1") == "0":
        return False

    programm = ollama_programm()
    if not programm:
        return False

    def sag(text):
        if on_status:
            try:
                on_status(text)
            except Exception:
                pass

    sag("Ollama läuft nicht — wird gestartet …")
    import subprocess
    befehl = [programm, "serve"]
    flags = 0
    if _aktuelle_plattform() == "windows":
        flags = 0x08000000
    try:
        subprocess.Popen(befehl, creationflags=flags, env=ollama_startumgebung(),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL)
    except OSError:
        return False

    ende = time.time() + (wartesekunden or OLLAMA_STARTWARTEN_SEK)
    while time.time() < ende:
        if ollama_laeuft(url):
            sag("Ollama ist bereit.")
            return True
        time.sleep(1.0)
    return False


def ollama_startumgebung():
    umgebung = dict(os.environ)
    if umgebung.get("OLLAMA_MODELS") or _aktuelle_plattform() != "windows":
        return umgebung
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as schluessel:
            wert, _typ = winreg.QueryValueEx(schluessel, "OLLAMA_MODELS")
    except OSError:
        return umgebung
    if wert:
        umgebung["OLLAMA_MODELS"] = os.path.expandvars(str(wert))
    return umgebung


def venv_startbar(venv_ordner):
    cfg = os.path.join(venv_ordner, "pyvenv.cfg")
    if not os.path.exists(cfg):
        return False
    basis = ""
    try:
        with open(cfg, encoding="utf-8", errors="replace") as f:
            for zeile in f:
                schluessel, _, wert = zeile.partition("=")
                if schluessel.strip().lower() in ("executable", "home"):
                    wert = wert.strip()
                    if not wert:
                        continue
                    if schluessel.strip().lower() == "home":
                        wert = os.path.join(wert, "python.exe" if _aktuelle_plattform() == "windows"
                                            else "python")
                    basis = wert
                    if schluessel.strip().lower() == "executable":
                        break
    except OSError:
        return False
    if not basis:
        return True
    return os.path.exists(basis)


def interpreter_in(venv_ordner, gui):
    if _aktuelle_plattform() == "windows":
        name = "pythonw.exe" if gui else "python.exe"
        return os.path.join(venv_ordner, "Scripts", name)
    return os.path.join(venv_ordner, "bin", "python")


def dpi_vorbereiten():
        try:
            import ctypes
            try:
                ctypes.windll.user32.SetProcessDpiAwarenessContext(
                    ctypes.c_void_p(-4))
            except (AttributeError, OSError):
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
        os.environ.setdefault("QT_SCALE_FACTOR_ROUNDING_POLICY", "PassThrough")


def app_id_setzen():
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                taskleiste.APP_ID)
        except Exception:
            pass


def fenster_startidentitaet(win):
        try:
            taskleiste.fenster_identitaet_setzen(int(win.winId()))
            taskleiste.lnk_appid_setzen(taskleiste.desktop_verknuepfung())
        except Exception:
            pass
