"""Ton unter Windows (aufnahmepegel)."""
from __future__ import annotations

import ctypes
from windows_com import com_context
from ctypes import POINTER, byref, c_float, c_int, c_uint32, c_void_p, c_wchar_p

__all__ = [
    "SOLL_PEGEL",
    "MINDEST_PEGEL",
    "Endpunkt",
    "aufnahmegeraete",
    "pegel_lesen",
    "pegel_setzen",
    "passenden_endpunkt",
    "pegel_pruefen",
    "wiedergabe_spitzen",
    "tongeraet_neben",
]

SOLL_PEGEL = 85.0
MINDEST_PEGEL = 80.0

_CLSID_MMDeviceEnumerator = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"
_IID_IMMDeviceEnumerator = "{A95664D2-9614-4F35-A746-DE8DB63617E6}"
_IID_IAudioEndpointVolume = "{5CDF2C82-841E-4546-9722-0CF74078229A}"
_IID_IAudioMeterInformation = "{C02216F6-8C67-4B5B-9D00-D008E73E0064}"

_E_RENDER = 0
_E_CAPTURE = 1
_DEVICE_STATE_ACTIVE = 0x1
_CLSCTX_ALL = 23
_STGM_READ = 0

_PKEY_FRIENDLY_FMTID = "{A45C254E-DF1C-4EFD-8020-67D146A850E0}"
_PKEY_FRIENDLY_PID = 14

_VT_LPWSTR = 31


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32),
                ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_ubyte * 8)]


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_ulong)]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort),
                ("wReserved1", ctypes.c_ushort),
                ("wReserved2", ctypes.c_ushort),
                ("wReserved3", ctypes.c_ushort),
                ("pwszVal", c_void_p),
                ("_pad", c_void_p)]


def _guid(text):
    g = _GUID()
    hr = ctypes.oledll.ole32.CLSIDFromString(c_wchar_p(text), byref(g))
    if hr:
        raise OSError("CLSIDFromString fehlgeschlagen")
    return g


def _method(ptr, slot, restype, *argtypes):
    vtable = ctypes.cast(ptr, POINTER(c_void_p))[0]
    fn_ptr = ctypes.cast(vtable, POINTER(c_void_p))[slot]
    proto = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
    return proto(fn_ptr)


def _release(ptr):
    if ptr:
        try:
            _method(ptr, 2, ctypes.c_ulong)(ptr)
        except Exception:
            pass


class Endpunkt:

    __slots__ = ("name", "pegel", "dezibel")

    def __init__(self, name, pegel, dezibel):
        self.name = name
        self.pegel = pegel
        self.dezibel = dezibel

    def __repr__(self):
        return "Endpunkt(%r, %.0f%%, %.1f dB)" % (self.name, self.pegel,
                                                  self.dezibel)


def _mit_endpunkten(arbeit, fluss=_E_CAPTURE, iid=_IID_IAudioEndpointVolume):
    with com_context():
        return _mit_endpunkten_initialisiert(arbeit, fluss, iid)


def _mit_endpunkten_initialisiert(arbeit, fluss=_E_CAPTURE, iid=_IID_IAudioEndpointVolume):

    enumerator = c_void_p()
    try:
        ctypes.oledll.ole32.CoCreateInstance(
            byref(_guid(_CLSID_MMDeviceEnumerator)), None, _CLSCTX_ALL,
            byref(_guid(_IID_IMMDeviceEnumerator)), byref(enumerator))
    except OSError:
        return None
    if not enumerator:
        return None

    collection = c_void_p()
    try:
        if _method(enumerator, 3, ctypes.c_long, c_int, c_uint32,
                   POINTER(c_void_p))(enumerator, fluss,
                                      _DEVICE_STATE_ACTIVE, byref(collection)):
            return None
        anzahl = c_uint32()
        if _method(collection, 3, ctypes.c_long,
                   POINTER(c_uint32))(collection, byref(anzahl)):
            return None

        for i in range(anzahl.value):
            geraet = c_void_p()
            if _method(collection, 4, ctypes.c_long, c_uint32,
                       POINTER(c_void_p))(collection, i, byref(geraet)):
                continue
            volume = c_void_p()
            try:
                name = _friendly_name(geraet)
                if name is None:
                    continue
                if _method(geraet, 3, ctypes.c_long, POINTER(_GUID), c_uint32,
                           c_void_p, POINTER(c_void_p))(
                        geraet, byref(_guid(iid)),
                        _CLSCTX_ALL, None, byref(volume)):
                    continue
                ergebnis = arbeit(name, volume)
                if ergebnis is not None:
                    return ergebnis
            finally:
                _release(volume)
                _release(geraet)
        return None
    finally:
        _release(collection)
        _release(enumerator)


def _variant_leeren(wert):
    try:
        ctypes.oledll.ole32.PropVariantClear(byref(wert))
    except Exception:
        pass


def _friendly_name(geraet):
    store = c_void_p()
    wert = None
    try:
        if _method(geraet, 4, ctypes.c_long, c_uint32,
                   POINTER(c_void_p))(geraet, _STGM_READ, byref(store)):
            return None
        key = _PROPERTYKEY()
        key.fmtid = _guid(_PKEY_FRIENDLY_FMTID)
        key.pid = _PKEY_FRIENDLY_PID
        wert = _PROPVARIANT()
        if _method(store, 5, ctypes.c_long, POINTER(_PROPERTYKEY),
                   POINTER(_PROPVARIANT))(store, byref(key), byref(wert)):
            wert = None
            return None
        if wert.vt != _VT_LPWSTR or not wert.pwszVal:
            return None
        return ctypes.cast(wert.pwszVal, c_wchar_p).value
    except Exception:
        return None
    finally:
        if wert is not None:
            _variant_leeren(wert)
        _release(store)


def _lies_volume(volume):
    skalar, db = c_float(), c_float()
    if _method(volume, 9, ctypes.c_long, POINTER(c_float))(volume,
                                                           byref(skalar)):
        return None
    if _method(volume, 8, ctypes.c_long, POINTER(c_float))(volume, byref(db)):
        db.value = float("nan")
    return skalar.value * 100.0, db.value


def aufnahmegeraete():
    gefunden = []

    def sammle(name, volume):
        werte = _lies_volume(volume)
        if werte is not None:
            gefunden.append(Endpunkt(name, werte[0], werte[1]))
        return None

    try:
        _mit_endpunkten(sammle)
    except Exception:
        return []
    return gefunden


def _namen_passen(endpunkt_name, gesucht):
    a = (endpunkt_name or "").strip().lower()
    b = (gesucht or "").strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True
    kurz, lang = (a, b) if len(a) <= len(b) else (b, a)
    return len(kurz) >= 8 and kurz in lang


def passenden_endpunkt(geraetename):
    for endpunkt in aufnahmegeraete():
        if _namen_passen(endpunkt.name, geraetename):
            return endpunkt
    return None


def pegel_lesen(geraetename=None):
    if geraetename:
        treffer = passenden_endpunkt(geraetename)
        return None if treffer is None else treffer.pegel
    geraete = aufnahmegeraete()
    return geraete[0].pegel if len(geraete) == 1 else None


def pegel_setzen(geraetename, prozent):
    ziel = max(0.0, min(100.0, float(prozent)))

    def setze(name, volume):
        if not _namen_passen(name, geraetename):
            return None
        leer = _GUID()
        hr = _method(volume, 7, ctypes.c_long, c_float,
                     POINTER(_GUID))(volume, c_float(ziel / 100.0), byref(leer))
        return hr == 0

    try:
        return bool(_mit_endpunkten(setze))
    except Exception:
        return False


def pegel_pruefen(geraetename, korrigieren=False, soll=SOLL_PEGEL,
                  mindest=MINDEST_PEGEL):
    vorher = pegel_lesen(geraetename)
    if vorher is None:
        return ("unbekannt", "Aufnahmepegel nicht lesbar", None, None)
    if vorher >= mindest:
        return ("ok", "Aufnahmepegel %.0f %%" % vorher, vorher, vorher)

    if not korrigieren:
        return ("zu_leise",
                "Aufnahmepegel nur %.0f %% (empfohlen %.0f %%) -- Mikrofon "
                "wird zu leise aufgenommen" % (vorher, soll), vorher, vorher)

    if pegel_setzen(geraetename, soll):
        nachher = pegel_lesen(geraetename)
        if nachher is not None and nachher >= mindest:
            return ("korrigiert",
                    "Aufnahmepegel %.0f %% -> %.0f %% angehoben"
                    % (vorher, nachher), vorher, nachher)
        return ("zu_leise",
                "Aufnahmepegel %.0f %% -- Anheben blieb wirkungslos" % vorher,
                vorher, nachher)
    return ("zu_leise",
            "Aufnahmepegel nur %.0f %% -- Anheben nicht moeglich" % vorher,
            vorher, vorher)


TON_SCHWELLE = 1e-3


def _lies_spitze(meter):
    spitze = c_float()
    if _method(meter, 3, ctypes.c_long, POINTER(c_float))(meter, byref(spitze)):
        return None
    return float(spitze.value)


def wiedergabe_spitzen():
    gefunden = []

    def sammle(name, meter):
        wert = _lies_spitze(meter)
        if wert is not None:
            gefunden.append((name, wert))
        return None

    try:
        _mit_endpunkten(sammle, fluss=_E_RENDER, iid=_IID_IAudioMeterInformation)
    except Exception:
        return []
    return gefunden


def _ohne_loopback_zusatz(name):
    n = (name or "").strip()
    if n.lower().endswith("[loopback]"):
        n = n[:-len("[loopback]")].rstrip()
    return n


def tongeraet_neben(aktuelles_geraet, proben=None, schwelle=TON_SCHWELLE):
    if proben is None:
        proben = [wiedergabe_spitzen()]
    proben = [p for p in proben if p]
    if not proben:
        return None
    gesucht = _ohne_loopback_zusatz(aktuelles_geraet)
    summe, treffer = {}, {}
    for runde in proben:
        for name, spitze in runde:
            if gesucht and _namen_passen(name, gesucht):
                if spitze >= schwelle:
                    return None
                continue
            if spitze >= schwelle:
                treffer[name] = treffer.get(name, 0) + 1
                summe[name] = summe.get(name, 0.0) + spitze
    kandidaten = [n for n, k in treffer.items() if k == len(proben)]
    if not kandidaten:
        return None
    return max(kandidaten, key=lambda n: summe[n])


if __name__ == "__main__":
    for e in aufnahmegeraete():
        print("%-60s %5.0f %%   %7.1f dB" % (e.name, e.pegel, e.dezibel))
    for name, spitze in wiedergabe_spitzen():
        print("Wiedergabe %-49s Spitze %.4f" % (name, spitze))
