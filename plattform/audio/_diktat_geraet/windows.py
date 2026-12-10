"""Ton unter Windows (diktat_geraet)."""
import hashlib
from windows_com import com_context


def kennung(name):
    return hashlib.sha256(str(name or "").encode("utf-8")).hexdigest()[:8]


def standard_aufnahmegeraet_name():
    try:
        with com_context():
            return _standard_aufnahmegeraet_name_initialisiert()
    except Exception:
        return None


def _standard_aufnahmegeraet_name_initialisiert():
    try:
        import ctypes
        from ctypes import byref, c_void_p

        import aufnahmepegel as ap
        enumerator = c_void_p()
        ctypes.oledll.ole32.CoCreateInstance(
            byref(ap._guid(ap._CLSID_MMDeviceEnumerator)), None, ap._CLSCTX_ALL,
            byref(ap._guid(ap._IID_IMMDeviceEnumerator)), byref(enumerator))
        if not enumerator:
            return None
        geraet = c_void_p()
        try:
            if ap._method(enumerator, 4, ctypes.c_long, ctypes.c_int, ctypes.c_int,
                          ctypes.POINTER(c_void_p))(
                    enumerator, ap._E_CAPTURE, 0, byref(geraet)):
                return None
            if not geraet:
                return None
            return ap._friendly_name(geraet)
        finally:
            ap._release(geraet)
            ap._release(enumerator)
    except Exception:
        return None


def aufnahmegeraete_namen():
    try:
        import aufnahmepegel as ap
        return [e.name for e in ap.aufnahmegeraete()]
    except Exception:
        return None


def eingaenge(pa):
    gefunden = []
    for i in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(i)
        if info.get("maxInputChannels", 0) > 0 and not info.get("isLoopbackDevice", False):
            gefunden.append((int(info.get("index", i)), str(info.get("name", ""))))
    return gefunden


def fest_finden(pa, wunsch):
    wunsch = str(wunsch or "").strip()
    if not wunsch:
        return None
    liste = eingaenge(pa)
    if wunsch.isdigit():
        nummer = int(wunsch)
        return nummer if any(i == nummer for i, _ in liste) else None
    klein = wunsch.casefold()
    for i, name in liste:
        if klein in name.casefold():
            return i
    return None
