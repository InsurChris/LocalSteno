"""Liest unter Windows das Zeichen vor der Schreibmarke."""
import ctypes
import ctypes.wintypes as wt
import threading

FRIST_S = 0.3

_ole32 = ctypes.WinDLL("ole32", use_last_error=True)
_oleaut32 = ctypes.WinDLL("oleaut32")
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
_user32.GetWindowThreadProcessId.restype = wt.DWORD
_user32.IsWindow.argtypes = [wt.HWND]
_user32.IsWindow.restype = wt.BOOL
_ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wt.DWORD]
_ole32.CoInitializeEx.restype = ctypes.c_long
_ole32.CoUninitialize.argtypes = []
_ole32.CoUninitialize.restype = None
_ole32.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
                                    ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_ole32.CoCreateInstance.restype = ctypes.c_long
_oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
_oleaut32.SysFreeString.restype = None

COINIT_MULTITHREADED = 0x0
CLSCTX_INPROC_SERVER = 0x1
UIA_TEXT_PATTERN_ID = 10014
ENDPUNKT_START, ENDPUNKT_ENDE = 0, 1
EINHEIT_ZEICHEN = 0


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        super().__init__()
        teile = text.strip("{}").split("-")
        self.Data1 = int(teile[0], 16)
        self.Data2 = int(teile[1], 16)
        self.Data3 = int(teile[2], 16)
        rest = bytes.fromhex(teile[3] + teile[4])
        for i, b in enumerate(rest):
            self.Data4[i] = b


CLSID_CUIAUTOMATION = _GUID("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")
IID_IUIAUTOMATION = _GUID("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")
IID_TEXTPATTERN = _GUID("{32EBA289-3583-42C9-9C59-3B6D9A1E9B6A}")

_RELEASE = 2
_UIA_ELEMENT_FROM_HANDLE = 6
_UIA_GET_FOCUSED_ELEMENT = 8
_EL_GET_CURRENT_PATTERN_AS = 14
_EL_GET_CURRENT_PROCESS_ID = 20
_TP_GET_SELECTION = 5
_ARR_GET_LENGTH = 3
_ARR_GET_ELEMENT = 4
_TR_CLONE = 3
_TR_GET_TEXT = 12
_TR_MOVE_ENDPOINT_BY_UNIT = 14
_TR_MOVE_ENDPOINT_BY_RANGE = 15

_HRESULT = ctypes.c_long


def _methode(objekt, index, *argtypen):
    vtable = ctypes.cast(objekt, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    typ = ctypes.WINFUNCTYPE(_HRESULT, ctypes.c_void_p, *argtypen)
    funktion = typ(vtable[index])
    return lambda *args: funktion(objekt, *args)


def _freigeben(objekt):
    if objekt:
        vtable = ctypes.cast(objekt, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[_RELEASE])(objekt)


def _zeiger():
    return ctypes.c_void_p()


_grund_ablage = threading.local()


def _grund(text, hr=None):
    _grund_ablage.wert = text if hr is None else '%s hr=0x%08X' % (text, hr & 0xFFFFFFFF)
    return None


def _zeichen_am_element(uia, element):
    besitz = []
    try:
        muster = _zeiger()
        hr = _methode(element, _EL_GET_CURRENT_PATTERN_AS, ctypes.c_int, ctypes.c_void_p,
                      ctypes.POINTER(ctypes.c_void_p))(
            UIA_TEXT_PATTERN_ID, ctypes.byref(IID_TEXTPATTERN), ctypes.byref(muster))
        if hr != 0 or not muster:
            return _grund('KEIN_TEXTPATTERN', hr)
        besitz.append(muster)
        auswahl = _zeiger()
        hr = _methode(muster, _TP_GET_SELECTION, ctypes.POINTER(ctypes.c_void_p))(
            ctypes.byref(auswahl))
        if hr != 0 or not auswahl:
            return _grund('KEINE_AUSWAHL', hr)
        besitz.append(auswahl)
        anzahl = ctypes.c_int()
        if _methode(auswahl, _ARR_GET_LENGTH, ctypes.POINTER(ctypes.c_int))(
                ctypes.byref(anzahl)) != 0 or anzahl.value < 1:
            return _grund('AUSWAHL_LEER')
        bereich = _zeiger()
        if _methode(auswahl, _ARR_GET_ELEMENT, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
                0, ctypes.byref(bereich)) != 0 or not bereich:
            return _grund('KEIN_BEREICH')
        besitz.append(bereich)
        kopie = _zeiger()
        if _methode(bereich, _TR_CLONE, ctypes.POINTER(ctypes.c_void_p))(
                ctypes.byref(kopie)) != 0 or not kopie:
            return _grund('KEINE_KOPIE')
        besitz.append(kopie)
        if _methode(kopie, _TR_MOVE_ENDPOINT_BY_RANGE, ctypes.c_int, ctypes.c_void_p,
                    ctypes.c_int)(ENDPUNKT_ENDE, kopie, ENDPUNKT_START) != 0:
            return _grund('ZUSAMMENZIEHEN')
        bewegt = ctypes.c_int()
        if _methode(kopie, _TR_MOVE_ENDPOINT_BY_UNIT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                    ctypes.POINTER(ctypes.c_int))(
                ENDPUNKT_START, EINHEIT_ZEICHEN, -1, ctypes.byref(bewegt)) != 0:
            return _grund('ZURUECK')
        if bewegt.value == 0:
            return ''
        text = ctypes.c_void_p()
        if _methode(kopie, _TR_GET_TEXT, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
                1, ctypes.byref(text)) != 0:
            return _grund('GETTEXT')
        try:
            wert = ctypes.wstring_at(text.value) if text.value else ''
        finally:
            _oleaut32.SysFreeString(text)
        return wert[-1:] if wert else None
    finally:
        for objekt in reversed(besitz):
            _freigeben(objekt)


def _lesen(pid, hwnd, ergebnis):
    init = _ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
    uia = _zeiger()
    element = _zeiger()
    try:
        if _ole32.CoCreateInstance(ctypes.byref(CLSID_CUIAUTOMATION), None,
                                   CLSCTX_INPROC_SERVER, ctypes.byref(IID_IUIAUTOMATION),
                                   ctypes.byref(uia)) != 0 or not uia:
            ergebnis["grund"] = "KEIN_UIA"
            return
        if hwnd is not None:
            hr = _methode(uia, _UIA_ELEMENT_FROM_HANDLE, wt.HWND,
                          ctypes.POINTER(ctypes.c_void_p))(hwnd, ctypes.byref(element))
        else:
            hr = _methode(uia, _UIA_GET_FOCUSED_ELEMENT, ctypes.POINTER(ctypes.c_void_p))(
                ctypes.byref(element))
        if hr != 0 or not element:
            ergebnis["grund"] = "KEIN_ELEMENT hr=0x%08X" % (hr & 0xFFFFFFFF)
            return
        eigen = ctypes.c_int()
        if _methode(element, _EL_GET_CURRENT_PROCESS_ID, ctypes.POINTER(ctypes.c_int))(
                ctypes.byref(eigen)) != 0:
            ergebnis["grund"] = "KEINE_PID"
            return
        if eigen.value != pid:
            ergebnis["grund"] = "FREMDER_PROZESS"
            return
        _grund_ablage.wert = None
        ergebnis["zeichen"] = _zeichen_am_element(uia, element)
        ergebnis["grund"] = _grund_ablage.wert
    except Exception as fehler:
        ergebnis["grund"] = type(fehler).__name__
    finally:
        _freigeben(element)
        _freigeben(uia)
        if init in (0, 1):
            _ole32.CoUninitialize()


def prozess_von(hwnd):
    try:
        if not hwnd or not _user32.IsWindow(hwnd):
            return 0
        pid = wt.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def lesen_mit_grund(zielfenster, frist_s=FRIST_S, _element_hwnd=None):
    pid = prozess_von(zielfenster)
    if not pid:
        return None, "KEIN_FENSTER"
    ergebnis = {}
    faden = threading.Thread(target=_lesen, args=(pid, _element_hwnd, ergebnis),
                             name="abstand-uia", daemon=True)
    faden.start()
    faden.join(frist_s)
    if faden.is_alive():
        return None, "FRIST"
    return ergebnis.get("zeichen"), ergebnis.get("grund")


def zeichen_vor_cursor(zielfenster, frist_s=FRIST_S, _element_hwnd=None):
    return lesen_mit_grund(zielfenster, frist_s, _element_hwnd)[0]
