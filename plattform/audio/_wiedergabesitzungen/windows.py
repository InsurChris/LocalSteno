"""Ton unter Windows (wiedergabesitzungen)."""
from __future__ import annotations

import ctypes
from windows_com import com_context
import os
from ctypes import POINTER, byref, c_float, c_int, c_uint32, c_void_p

import aufnahmepegel as _ap

__all__ = ["Sitzung", "sitzungen", "mixer_text", "mixer_text_aus"]

_IID_IAudioSessionManager2 = "{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}"
_IID_IAudioSessionControl2 = "{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}"
_IID_ISimpleAudioVolume = "{87CE5498-68D6-44E5-9215-6DA47EF883D8}"

_E_RENDER = 0
_E_CONSOLE = 0
_ZUSTAND_ABGELAUFEN = 2
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class Sitzung:

    __slots__ = ("programm", "pegel", "stumm", "aktiv")

    def __init__(self, programm, pegel, stumm, aktiv):
        self.programm = programm
        self.pegel = pegel
        self.stumm = stumm
        self.aktiv = aktiv

    def __repr__(self):
        return "Sitzung(%r, %.0f%%, stumm=%s, aktiv=%s)" % (
            self.programm, self.pegel, self.stumm, self.aktiv)


def _prozessname(pid):
    if pid == 0:
        return "Systemklänge"
    k32 = ctypes.windll.kernel32
    k32.OpenProcess.restype = c_void_p
    k32.OpenProcess.argtypes = [c_uint32, ctypes.c_int, c_uint32]
    k32.QueryFullProcessImageNameW.restype = ctypes.c_int
    k32.QueryFullProcessImageNameW.argtypes = [c_void_p, c_uint32,
                                               ctypes.c_wchar_p, POINTER(c_uint32)]
    k32.CloseHandle.argtypes = [c_void_p]
    h = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, 0, pid)
    if not h:
        return None
    try:
        puffer = ctypes.create_unicode_buffer(1024)
        groesse = c_uint32(1024)
        if not k32.QueryFullProcessImageNameW(h, 0, puffer, byref(groesse)):
            return None
        name = os.path.basename(puffer.value)
        return name[:-4] if name.lower().endswith(".exe") else name
    finally:
        k32.CloseHandle(h)


def _render_geraet(enumerator, geraetename):
    if geraetename:
        gesucht = geraetename.replace("[Loopback]", "").strip()
        sammlung = c_void_p()
        if not _ap._method(enumerator, 3, ctypes.c_long, c_int, c_uint32,
                           POINTER(c_void_p))(enumerator, _E_RENDER,
                                              _ap._DEVICE_STATE_ACTIVE,
                                              byref(sammlung)):
            try:
                anzahl = c_uint32()
                if not _ap._method(sammlung, 3, ctypes.c_long,
                                   POINTER(c_uint32))(sammlung, byref(anzahl)):
                    for i in range(anzahl.value):
                        geraet = c_void_p()
                        if _ap._method(sammlung, 4, ctypes.c_long, c_uint32,
                                       POINTER(c_void_p))(sammlung, i, byref(geraet)):
                            continue
                        if _ap._namen_passen(_ap._friendly_name(geraet), gesucht):
                            return geraet
                        _ap._release(geraet)
            finally:
                _ap._release(sammlung)
    geraet = c_void_p()
    if _ap._method(enumerator, 4, ctypes.c_long, c_int, c_int,
                   POINTER(c_void_p))(enumerator, _E_RENDER, _E_CONSOLE, byref(geraet)):
        return None
    return geraet or None


def _query(ptr, iid):
    ziel = c_void_p()
    if _ap._method(ptr, 0, ctypes.c_long, POINTER(_ap._GUID),
                   POINTER(c_void_p))(ptr, byref(_ap._guid(iid)), byref(ziel)):
        return None
    return ziel or None


def _sitzung_lesen(steuerung):
    s2 = _query(steuerung, _IID_IAudioSessionControl2)
    vol = _query(steuerung, _IID_ISimpleAudioVolume)
    try:
        if not s2 or not vol:
            return None
        zustand = c_int()
        if _ap._method(s2, 3, ctypes.c_long, POINTER(c_int))(s2, byref(zustand)):
            return None
        if zustand.value == _ZUSTAND_ABGELAUFEN:
            return None
        pid = c_uint32()
        _ap._method(s2, 14, ctypes.c_long, POINTER(c_uint32))(s2, byref(pid))
        pegel = c_float()
        if _ap._method(vol, 4, ctypes.c_long, POINTER(c_float))(vol, byref(pegel)):
            return None
        stumm = c_int()
        _ap._method(vol, 6, ctypes.c_long, POINTER(c_int))(vol, byref(stumm))
        name = _prozessname(pid.value) or "unbekannt"
        return Sitzung(name, pegel.value * 100.0, bool(stumm.value), zustand.value == 1)
    finally:
        _ap._release(vol)
        _ap._release(s2)


def sitzungen(geraetename=None):
    try:
        with com_context():
            return _sitzungen_initialisiert(geraetename)
    except Exception:
        return []


def _sitzungen_initialisiert(geraetename=None):
    gefunden = []
    enumerator = geraet = manager = aufzaehlung = c_void_p()
    try:
        enumerator = c_void_p()
        ctypes.oledll.ole32.CoCreateInstance(
            byref(_ap._guid(_ap._CLSID_MMDeviceEnumerator)), None, _ap._CLSCTX_ALL,
            byref(_ap._guid(_ap._IID_IMMDeviceEnumerator)), byref(enumerator))
        if not enumerator:
            return []
        geraet = _render_geraet(enumerator, geraetename)
        if not geraet:
            return []
        manager = c_void_p()
        if _ap._method(geraet, 3, ctypes.c_long, POINTER(_ap._GUID), c_uint32,
                       c_void_p, POINTER(c_void_p))(
                geraet, byref(_ap._guid(_IID_IAudioSessionManager2)),
                _ap._CLSCTX_ALL, None, byref(manager)):
            return []
        aufzaehlung = c_void_p()
        if _ap._method(manager, 5, ctypes.c_long,
                       POINTER(c_void_p))(manager, byref(aufzaehlung)):
            return []
        anzahl = c_int()
        if _ap._method(aufzaehlung, 3, ctypes.c_long,
                       POINTER(c_int))(aufzaehlung, byref(anzahl)):
            return []
        for i in range(anzahl.value):
            steuerung = c_void_p()
            if _ap._method(aufzaehlung, 4, ctypes.c_long, c_int,
                           POINTER(c_void_p))(aufzaehlung, i, byref(steuerung)):
                continue
            try:
                s = _sitzung_lesen(steuerung)
                if s is not None:
                    gefunden.append(s)
            finally:
                _ap._release(steuerung)
        return gefunden
    except Exception:
        return gefunden
    finally:
        _ap._release(aufzaehlung)
        _ap._release(manager)
        _ap._release(geraet)
        _ap._release(enumerator)


def mixer_text_aus(liste):
    if not liste:
        return ""
    ordnung = sorted(liste, key=lambda s: (not s.aktiv, s.pegel, s.programm.lower()))
    teile = []
    for s in ordnung:
        t = "%s %.0f %%" % (s.programm, s.pegel)
        if s.stumm:
            t += " stumm"
        if not s.aktiv:
            t += " (ruht)"
        teile.append(t)
    return " Lautstärkemixer jetzt: " + ", ".join(teile) + "."


def mixer_text(geraetename=None):
    try:
        return mixer_text_aus(sitzungen(geraetename))
    except Exception:
        return ""


if __name__ == "__main__":
    for s in sitzungen():
        print(repr(s))
    print(mixer_text() or "(nichts lesbar)")
