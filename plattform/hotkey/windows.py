"""Diktattaste unter Windows über einen Tastatur-Haken.

Anregungen aus OpenWhispr (MIT), siehe THIRD_PARTY.md."""
import ctypes
import ctypes.wintypes as wt
import collections
import struct
import threading
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0104, 0x0105
LLKHF_EXTENDED = 0x01
LLKHF_INJECTED = 0x10
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1

VK_DECIMAL = 0x6E
VK_DELETE = 0x2E
SCAN_NUMPAD_DEZIMAL = 0x53

VK_UMSCHALT, VK_STRG, VK_ALT = 0x10, 0x11, 0x12
VK_WIN_LINKS, VK_WIN_RECHTS = 0x5B, 0x5C
MODIFIER = (VK_UMSCHALT, VK_STRG, VK_ALT, VK_WIN_LINKS, VK_WIN_RECHTS)
MODIFIER_TASTEN = MODIFIER + (0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5)

VK_LSTRG, VK_RSTRG, VK_LALT, VK_RALT = 0xA2, 0xA3, 0xA4, 0xA5
DIKTATTASTE_STANDARD = "standard"
DIKTATTASTEN = {
    "standard": ("Ziffernblock-Dezimaltaste", None, False, False),
    "rechte_alt": ("Rechte Alt-Taste (AltGr)", VK_RALT, True, True),
    "rechte_befehl": ("Rechte Windows-Taste", VK_WIN_RECHTS, True, True),
    "rechte_strg": ("Rechte Strg-Taste", VK_RSTRG, True, False),
}
SCAN_ALTGR_BEGLEITER = 0x200
MASKE_VK = 0xE8
_SEITEN_MODIFIER = (0xA0, 0xA1, VK_LSTRG, VK_RSTRG, VK_LALT, VK_RALT,
                    VK_WIN_LINKS, VK_WIN_RECHTS)


FREIE_TASTE = True
FREI_PRAEFIX = "frei:"
FESTLEGEN_GEEIGNET = ("F-Tasten (F13–F24, falls vorhanden), Pause, Rollen,\n"
                      "rechte Alt-, Strg- oder Windows-Taste, Ziffernblock-Tasten")
ZIFFERNBLOCK_BIT = 0x100
VK_RETURN = 0x0D
_GETEILT_NAVIGATION = frozenset({0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
                                 0x2D, 0x2E, 0x0C})
SONDERTASTEN_NUMMERN = frozenset({0xA0, 0xA1, VK_LSTRG, VK_RSTRG, VK_LALT, VK_RALT,
                                  VK_WIN_LINKS, VK_WIN_RECHTS})
_MASKIEREN_NUMMERN = frozenset({VK_LALT, VK_RALT, VK_WIN_LINKS, VK_WIN_RECHTS})
TIPPTASTEN_NUMMERN = frozenset(
    set(range(0x30, 0x3A)) | set(range(0x41, 0x5B))
    | {0x08, 0x09, VK_RETURN, 0x1B, 0x20}
    | set(range(0xBA, 0xC1)) | set(range(0xDB, 0xE0)) | {0xE2})
TASTEN_NAMEN = {
    0xA0: "Linke Umschalttaste ⇧", 0xA1: "Rechte Umschalttaste ⇧",
    VK_LSTRG: "Linke Strg-Taste", VK_RSTRG: "Rechte Strg-Taste",
    VK_LALT: "Linke Alt-Taste", VK_RALT: "Rechte Alt-Taste (AltGr)",
    VK_WIN_LINKS: "Linke Windows-Taste", VK_WIN_RECHTS: "Rechte Windows-Taste",
    0x5D: "Kontextmenü-Taste", 0x14: "Feststelltaste ⇪", 0x90: "NumLock",
    0x91: "Rollen", 0x13: "Pause", 0x2C: "Druck",
    0x08: "Rücktaste ⌫", 0x09: "Tabulator ⇥", VK_RETURN: "Eingabetaste ↵",
    VK_RETURN | ZIFFERNBLOCK_BIT: "Enter (Ziffernblock)", 0x1B: "Escape",
    0x20: "Leertaste",
    0x2D: "Einfg", 0x2E: "Entf", 0x24: "Pos1", 0x23: "Ende", 0x21: "Bild ↑",
    0x22: "Bild ↓", 0x25: "Pfeil links", 0x26: "Pfeil hoch", 0x27: "Pfeil rechts",
    0x28: "Pfeil runter",
    0x2D | ZIFFERNBLOCK_BIT: "Ziffernblock 0 (Einfg)", 0x23 | ZIFFERNBLOCK_BIT: "Ziffernblock 1 (Ende)",
    0x28 | ZIFFERNBLOCK_BIT: "Ziffernblock 2 (↓)", 0x22 | ZIFFERNBLOCK_BIT: "Ziffernblock 3 (Bild ↓)",
    0x25 | ZIFFERNBLOCK_BIT: "Ziffernblock 4 (←)", 0x0C | ZIFFERNBLOCK_BIT: "Ziffernblock 5",
    0x27 | ZIFFERNBLOCK_BIT: "Ziffernblock 6 (→)", 0x24 | ZIFFERNBLOCK_BIT: "Ziffernblock 7 (Pos1)",
    0x26 | ZIFFERNBLOCK_BIT: "Ziffernblock 8 (↑)", 0x21 | ZIFFERNBLOCK_BIT: "Ziffernblock 9 (Bild ↑)",
    VK_DELETE | ZIFFERNBLOCK_BIT: "Ziffernblock-Dezimaltaste", VK_DECIMAL: "Ziffernblock-Dezimaltaste",
    0x6A: "Ziffernblock *", 0x6B: "Ziffernblock +", 0x6D: "Ziffernblock -", 0x6F: "Ziffernblock /",
    **{0x60 + i: f"Ziffernblock {i}" for i in range(10)},
    **{0x70 + i: f"F{i + 1}" for i in range(24)},
}


def freie_nummer(wert):
    wert = str(wert or "").strip().lower()
    if not wert.startswith(FREI_PRAEFIX):
        return None
    try:
        n = int(wert[len(FREI_PRAEFIX):])
    except ValueError:
        return None
    return n if 1 <= n <= 0x1FF and (n & 0xFF) else None


def freier_wert(nummer):
    return f"{FREI_PRAEFIX}{int(nummer)}"


def ziffernblock_variante(vk, erweitert):
    if vk == VK_RETURN:
        return bool(erweitert)
    if vk in _GETEILT_NAVIGATION:
        return not erweitert
    return False


def tastennummer(vk, erweitert):
    return vk | (ZIFFERNBLOCK_BIT if ziffernblock_variante(vk, erweitert) else 0)


def qt_tastennummer(native_vk, native_scan):
    vk, scan = int(native_vk or 0) & 0xFF, int(native_scan or 0)
    if not vk or vk == 0xFF:
        return None
    erweitert = (scan & 0xFF00) == 0xE000 or bool(scan & 0x100)
    if vk == VK_UMSCHALT:
        vk = 0xA1 if (scan & 0xFF) == 0x36 else 0xA0
    elif vk == VK_STRG:
        vk = VK_RSTRG if erweitert else VK_LSTRG
    elif vk == VK_ALT:
        vk = VK_RALT if erweitert else VK_LALT
    return tastennummer(vk, erweitert)


def tastenname(nummer, zeichen=""):
    nummer = int(nummer)
    if nummer in TASTEN_NAMEN:
        return TASTEN_NAMEN[nummer]
    if 0x30 <= nummer <= 0x39 or 0x41 <= nummer <= 0x5A:
        return f"Taste „{chr(nummer)}“"
    if zeichen and zeichen.strip():
        return f"Taste „{zeichen.strip().upper()}“"
    return f"Taste Nr. {nummer}"


def diktattaste_name(wert, zeichen=""):
    n = freie_nummer(wert)
    if n is not None:
        return tastenname(n, zeichen)
    return DIKTATTASTEN.get(wert, DIKTATTASTEN[DIKTATTASTE_STANDARD])[0]


def ist_altgr_begleiter(vk, scan):
    return vk == VK_LSTRG and bool(scan & SCAN_ALTGR_BEGLEITER)


def sondertaste_kombination(eigene_vk):
    ausgenommen = {eigene_vk}
    if eigene_vk == VK_RALT:
        ausgenommen.add(VK_LSTRG)
    return any(user32.GetAsyncKeyState(vk) & 0x8000
               for vk in _SEITEN_MODIFIER if vk not in ausgenommen)

EIGENE_KENNUNG = 0x4B4C4155

MINDESTDAUER_MS = 1000

HAKEN_WACHE_S = 600.0
HAKEN_WACHE_WIEDER_S = 15.0
WIN_TASTEN = (0x5B, 0x5C)
LOSLASSEN_STILLE_S = 5.0
LOSLASSEN_MIN_WIEDERHOLUNGEN = 3
KLEMM_NACHLAUF_S = 2.0
HOECHSTDAUER_PUFFER_S = 10.0
WACHE_TAKT_S = 1.0
WM_HAKEN_ERNEUERN = 0x8000 + 0x2B

VERZUG_MELDEN_MS = 200

kernel32.GetTickCount.argtypes = []
kernel32.GetTickCount.restype = wt.DWORD


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD),
                ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("padding", ctypes.c_byte * 32)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


_HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.UnhookWindowsHookEx.restype = wt.BOOL
user32.GetMessageW.argtypes = [ctypes.c_void_p, wt.HWND, ctypes.c_uint, ctypes.c_uint]
user32.GetMessageW.restype = wt.BOOL
user32.SendInput.argtypes = [ctypes.c_uint, ctypes.c_void_p, ctypes.c_int]
user32.SendInput.restype = ctypes.c_uint
user32.PostThreadMessageW.argtypes = [wt.DWORD, ctypes.c_uint, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.restype = wt.BOOL
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HINSTANCE
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wt.DWORD


def modifier_gehalten():
    return any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in MODIFIER)


def nur_strg_gehalten():
    gedrueckt = lambda vk: bool(user32.GetAsyncKeyState(vk) & 0x8000)
    return gedrueckt(VK_STRG) and not any(
        gedrueckt(vk) for vk in (VK_UMSCHALT, VK_ALT, VK_WIN_LINKS, VK_WIN_RECHTS))


def ist_diktattaste(vk, scan, flags):
    if vk == VK_DECIMAL:
        return True
    if vk == VK_DELETE and scan == SCAN_NUMPAD_DEZIMAL:
        return not (flags & LLKHF_EXTENDED)
    return False


def _sende_taste(vk, scan, hoch):
    e = _INPUT()
    e.type = INPUT_KEYBOARD
    e.u.ki.wVk = vk
    e.u.ki.wScan = scan
    e.u.ki.dwFlags = KEYEVENTF_KEYUP if hoch else 0
    e.u.ki.dwExtraInfo = EIGENE_KENNUNG
    user32.SendInput(1, ctypes.byref(e), ctypes.sizeof(_INPUT))


class Diktattaste:

    def __init__(self, on_start=None, on_stop=None, on_abbruch=None,
                 mindestdauer_ms=MINDESTDAUER_MS, on_lernen=None,
                 on_bestaetigt=None):
        self.on_start = on_start
        self.on_stop = on_stop
        self.on_abbruch = on_abbruch
        self.on_lernen = on_lernen
        self.on_bestaetigt = on_bestaetigt
        self._druck_nr = 0
        self._bestaetigt = False
        self._sperre = threading.RLock()
        self.lernen_aktiv = True
        self._lernen_bis_hoch = False
        self.mindestdauer_ms = mindestdauer_ms
        self._hook = None
        self._thread = None
        self._thread_id = None
        self._gedrueckt_seit = None
        self._wiederholungen = 0
        self._letzte_wiederholung = None
        self._wiederholung_unsicher = False
        self._klemm_zuletzt = None
        self._verschluckt = None
        self._durchlassen_bis_hoch = False
        self._ende_bis_hoch = False
        self._fremd_vk = None
        self._ausstehend = collections.deque()
        self._zustell_sperre = threading.RLock()
        self.haken_wache_s = HAKEN_WACHE_S
        self.hoechstdauer_s = None
        self._wache_stopp = threading.Event()
        self._wache_thread = None
        self.on_hinweis = None
        self.wahl = DIKTATTASTE_STANDARD
        self._vk = None
        self._sondertaste = False
        self._maskieren = False
        self._block = None
        self.pausiert = False
        self._proc = _HOOKPROC(self._callback)

    def taste_setzen(self, wert):
        wert = str(wert or "").strip().lower()
        n = freie_nummer(wert)
        block = None
        if n is not None:
            wert = freier_wert(n)
            vk = n & 0xFF
            if vk == VK_DECIMAL or n == (VK_DELETE | ZIFFERNBLOCK_BIT):
                vk, sonder, maskieren = None, False, False
            else:
                sonder = vk in SONDERTASTEN_NUMMERN
                maskieren = vk in _MASKIEREN_NUMMERN
                if vk == VK_RETURN or vk in _GETEILT_NAVIGATION:
                    block = bool(n & ZIFFERNBLOCK_BIT)
        else:
            if wert not in DIKTATTASTEN:
                wert = DIKTATTASTE_STANDARD
            _, vk, sonder, maskieren = DIKTATTASTEN[wert]
        with self._sperre:
            self._block = block
            if self._gedrueckt_seit is not None:
                self._hinweis(f"DIKTATTASTE gewechselt waehrend eines Drucks, "
                              f"bestaetigt={int(self._bestaetigt)}")
                self._vormerken(self.on_stop if self._bestaetigt else self.on_abbruch)
                self._druck_nr += 1
            self._gedrueckt_seit = None
            self._verschluckt = None
            self._wiederholungen = 0
            self._letzte_wiederholung = None
            self._wiederholung_unsicher = False
            self._klemm_zuletzt = None
            self._lernen_bis_hoch = False
            self._durchlassen_bis_hoch = False
            self._ende_bis_hoch = False
            self._fremd_vk = None
            self.wahl = wert
            self._vk = vk
            self._sondertaste = sonder
            self._maskieren = maskieren
        self._zustellen()
        return wert

    def _ist_unsere(self, daten):
        if self._vk is None:
            return ist_diktattaste(daten.vkCode, daten.scanCode, daten.flags)
        if daten.vkCode != self._vk:
            return False
        if self._block is not None:
            return ziffernblock_variante(daten.vkCode,
                                         daten.flags & LLKHF_EXTENDED) == self._block
        return True

    def _sondertaste_ereignis(self, runter, durch):
        if runter:
            if self._durchlassen_bis_hoch or self._ende_bis_hoch:
                return durch()
            if self._gedrueckt_seit is None:
                if sondertaste_kombination(self._vk):
                    self._durchlassen_bis_hoch = True
                    return durch()
                if self._klemm_nachlauf():
                    return durch()
                with self._sperre:
                    self._druck_nr += 1
                    nr = self._druck_nr
                    self._bestaetigt = False
                    self._gedrueckt_seit = time.monotonic()
                    self._wiederholungen = 0
                    self._letzte_wiederholung = None
                    self._wiederholung_unsicher = False
                    self._verschluckt = None
                    self._fremd_vk = None
                self._melde(self.on_start)
                self._zeitgeber_starten(nr)
            else:
                with self._sperre:
                    self._wiederholungen += 1
                    self._letzte_wiederholung = time.monotonic()
            return durch()
        if self._ende_bis_hoch:
            self._ende_bis_hoch = False
            return durch()
        if self._durchlassen_bis_hoch:
            self._durchlassen_bis_hoch = False
            return durch()
        if self._gedrueckt_seit is None and self._klemm_zuletzt is not None:
            self._klemm_zuletzt = None
            return durch()
        with self._sperre:
            if self._gedrueckt_seit is None:
                self._hinweis("TASTE hoch ohne gemerktes Druecken")
                return durch()
            dauer_ms = (time.monotonic() - self._gedrueckt_seit) * 1000.0
            self._gedrueckt_seit = None
            self._verschluckt = None
            if dauer_ms < self.mindestdauer_ms and not self._bestaetigt:
                self._vormerken(self.on_abbruch)
            else:
                if not self._bestaetigt:
                    self._bestaetigt = True
                    self._vormerken(self.on_bestaetigt)
                self._vormerken(self.on_stop)
        self._zustellen()
        return durch()

    def _callback(self, ncode, wparam, lparam):
        if ncode != 0:
            return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)
        daten = ctypes.cast(lparam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents

        if daten.dwExtraInfo == EIGENE_KENNUNG:
            return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)

        runter = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
        hoch = wparam in (WM_KEYUP, WM_SYSKEYUP)
        if self._sondertaste and ist_altgr_begleiter(daten.vkCode, daten.scanCode):
            return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)
        unsere = self._ist_unsere(daten)
        if unsere and self.pausiert and self._leerlauf():
            return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)

        if unsere and (daten.flags & LLKHF_INJECTED):
            return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)

        if unsere and (runter or hoch):
            verzug = (int(kernel32.GetTickCount()) - int(daten.time)) & 0xFFFFFFFF
            if VERZUG_MELDEN_MS <= verzug < 0x7FFFFFFF:
                self._hinweis(f"HAKEN_VERZUG {'runter' if runter else 'hoch'} "
                              f"{verzug} ms")

        if unsere and self._sondertaste and (runter or hoch):
            return self._sondertaste_ereignis(
                runter, lambda: user32.CallNextHookEx(self._hook, ncode, wparam, lparam))

        if unsere and runter:
            if self._durchlassen_bis_hoch:
                return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)
            if self._lernen_bis_hoch:
                return 1
            if self._ende_bis_hoch:
                return 1
            if self._gedrueckt_seit is None:
                if not modifier_gehalten() and self._klemm_nachlauf():
                    return 1
                if modifier_gehalten():
                    if (self.on_lernen is not None and self.lernen_aktiv
                            and nur_strg_gehalten()):
                        self._lernen_bis_hoch = True
                        self._melde(self.on_lernen)
                        return 1
                    self._durchlassen_bis_hoch = True
                    return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)
                with self._sperre:
                    self._druck_nr += 1
                    nr = self._druck_nr
                    self._bestaetigt = False
                    self._gedrueckt_seit = time.monotonic()
                    self._wiederholungen = 0
                    self._letzte_wiederholung = None
                    self._wiederholung_unsicher = False
                    self._verschluckt = (daten.vkCode, daten.scanCode)
                    self._fremd_vk = None
                self._melde(self.on_start)
                self._zeitgeber_starten(nr)
            else:
                with self._sperre:
                    self._wiederholungen += 1
                    self._letzte_wiederholung = time.monotonic()
            return 1

        if unsere and hoch:
            if self._lernen_bis_hoch:
                self._lernen_bis_hoch = False
                return 1
            if self._ende_bis_hoch:
                self._ende_bis_hoch = False
                return 1
            if self._durchlassen_bis_hoch:
                self._durchlassen_bis_hoch = False
                return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)
            if self._gedrueckt_seit is None and self._klemm_zuletzt is not None:
                nachlauf = self._klemm_nachlauf()
                self._klemm_zuletzt = None
                if nachlauf:
                    return 1
            with self._sperre:
                if self._gedrueckt_seit is None:
                    self._hinweis("TASTE hoch ohne gemerktes Druecken")
                    return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)
                dauer_ms = (time.monotonic() - self._gedrueckt_seit) * 1000.0
                vk, scan = self._verschluckt or (daten.vkCode, daten.scanCode)
                self._gedrueckt_seit = None
                self._verschluckt = None
                nachsenden = False
                if dauer_ms < self.mindestdauer_ms and not self._bestaetigt:
                    self._vormerken(self.on_abbruch)
                    nachsenden = True
                else:
                    if not self._bestaetigt:
                        self._bestaetigt = True
                        self._vormerken(self.on_bestaetigt)
                    self._vormerken(self.on_stop)
            self._zustellen()
            if nachsenden:
                _sende_taste(vk, scan, hoch=False)
                _sende_taste(vk, scan, hoch=True)
            return 1

        if (self._fremd_vk is not None and daten.vkCode == self._fremd_vk
                and not (daten.flags & LLKHF_INJECTED)):
            if runter:
                return 1
            if hoch:
                self._fremd_vk = None
                return 1

        if runter and self._gedrueckt_seit is not None and (
                (daten.flags & LLKHF_INJECTED) or daten.vkCode in MODIFIER_TASTEN):
            if not (daten.flags & LLKHF_INJECTED) and daten.vkCode not in WIN_TASTEN:
                self._wiederholung_unsicher = True
            return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)

        if runter and self._gedrueckt_seit is not None and self._bestaetigt:
            beendet = False
            with self._sperre:
                if self._gedrueckt_seit is not None and self._bestaetigt:
                    gehalten = time.monotonic() - self._gedrueckt_seit
                    self._hinweis(f"ENDE andere Taste nach {gehalten:.1f} s")
                    self._gedrueckt_seit = None
                    self._verschluckt = None
                    self._ende_bis_hoch = True
                    self._fremd_vk = daten.vkCode
                    self._vormerken(self.on_stop)
                    beendet = True
            if beendet:
                self._zustellen()
                return 1

        if runter and self._gedrueckt_seit is not None:
            with self._sperre:
                vk, scan = self._verschluckt or (0, 0)
                gehalten = time.monotonic() - self._gedrueckt_seit
                self._hinweis(f"ABBRUCH andere Taste nach {gehalten:.1f} s, "
                              f"bestaetigt={int(self._bestaetigt)}")
                self._gedrueckt_seit = None
                self._verschluckt = None
                self._durchlassen_bis_hoch = True
                self._vormerken(self.on_abbruch)
            self._zustellen()
            if vk:
                _sende_taste(vk, scan, hoch=False)

        return user32.CallNextHookEx(self._hook, ncode, wparam, lparam)

    def _zeitgeber_starten(self, nr):
        if self.on_bestaetigt is None:
            return
        z = threading.Timer(max(0.0, self.mindestdauer_ms / 1000.0),
                            self._bestaetigen, args=(nr,))
        z.daemon = True
        z.start()

    def _bestaetigen(self, nr):
        with self._sperre:
            if (nr != self._druck_nr or self._gedrueckt_seit is None
                    or self._bestaetigt):
                return
            self._bestaetigt = True
            self._vormerken(self.on_bestaetigt)
            maskieren = self._sondertaste and self._maskieren
        self._zustellen()
        if maskieren:
            _sende_taste(MASKE_VK, 0, hoch=False)
            _sende_taste(MASKE_VK, 0, hoch=True)

    def _hinweis(self, text):
        rueckruf = getattr(self, "on_hinweis", None)
        if rueckruf is None:
            return
        try:
            threading.Thread(target=rueckruf, args=(text,), daemon=True,
                             name="Diktathinweis").start()
        except Exception:
            pass

    def _melde(self, rueckruf):
        if rueckruf is None:
            return
        try:
            rueckruf()
        except Exception:
            pass

    def _vormerken(self, rueckruf):
        if rueckruf is not None:
            self._ausstehend.append(rueckruf)

    def _zustellen(self):
        with self._zustell_sperre:
            while True:
                try:
                    rueckruf = self._ausstehend.popleft()
                except IndexError:
                    return
                self._melde(rueckruf)

    def _leerlauf(self):
        with self._sperre:
            return (self._gedrueckt_seit is None
                    and not self._lernen_bis_hoch
                    and not self._durchlassen_bis_hoch
                    and not self._ende_bis_hoch
                    and self._fremd_vk is None)

    def _klemm_nachlauf(self):
        with self._sperre:
            zuletzt = self._klemm_zuletzt
            if zuletzt is None:
                return False
            jetzt = time.monotonic()
            if jetzt - zuletzt > KLEMM_NACHLAUF_S:
                self._klemm_zuletzt = None
                return False
            self._klemm_zuletzt = jetzt
            return True

    def loslassen_pruefen(self, jetzt=None):
        jetzt = time.monotonic() if jetzt is None else jetzt
        with self._sperre:
            zuletzt = self._letzte_wiederholung
            if (self._gedrueckt_seit is None or zuletzt is None
                    or self._wiederholung_unsicher
                    or self._wiederholungen < LOSLASSEN_MIN_WIEDERHOLUNGEN
                    or jetzt - zuletzt < LOSLASSEN_STILLE_S):
                return False
            self._hinweis(f"TASTE klemmte, Ende nach {jetzt - self._gedrueckt_seit:.1f} s "
                          f"ohne Wiederholung")
            self._gedrueckt_seit = None
            self._verschluckt = None
            self._letzte_wiederholung = None
            self._klemm_zuletzt = jetzt
            if not self._bestaetigt:
                self._bestaetigt = True
                self._vormerken(self.on_bestaetigt)
            self._vormerken(self.on_stop)
        self._zustellen()
        return True

    def hoechstdauer_ueberschritten(self, jetzt=None):
        grenze = self.hoechstdauer_s
        if not grenze:
            return False
        jetzt = time.monotonic() if jetzt is None else jetzt
        with self._sperre:
            seit = self._gedrueckt_seit
            return seit is not None and jetzt - seit > float(grenze) + HOECHSTDAUER_PUFFER_S

    def nach_hoechstdauer(self, jetzt=None):
        jetzt = time.monotonic() if jetzt is None else jetzt
        with self._sperre:
            gedrueckt = self._gedrueckt_seit is not None
            if gedrueckt:
                self._hinweis(f"TASTE nach Hoechstdauer zurueckgesetzt, Druck seit "
                              f"{jetzt - self._gedrueckt_seit:.0f} s")
                self._klemm_zuletzt = jetzt
                if not self._bestaetigt:
                    self._bestaetigt = True
                    self._vormerken(self.on_bestaetigt)
                self._vormerken(self.on_stop)
            self._gedrueckt_seit = None
            self._verschluckt = None
            self._wiederholungen = 0
            self._letzte_wiederholung = None
            self._wiederholung_unsicher = False
            self._lernen_bis_hoch = False
            self._durchlassen_bis_hoch = False
            self._ende_bis_hoch = False
            self._fremd_vk = None
        self._zustellen()
        try:
            gebeten = self.haken_wache_schritt()
        except Exception:
            gebeten = None
        self._hinweis(f"HAKEN Erneuerung nach Hoechstdauer "
                      f"{'erbeten' if gebeten else 'nicht moeglich'}")
        return gedrueckt

    def haken_erneuern(self):
        with self._sperre:
            if not self._leerlauf():
                return False
            alt = self._hook
            neu = user32.SetWindowsHookExW(
                WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
            if not neu:
                self._hinweis("HAKEN_ERNEUERN_FEHLER Haken nicht gesetzt, alter bleibt")
                return False
            self._hook = neu
            if alt:
                user32.UnhookWindowsHookEx(alt)
        self._hinweis("HAKEN erneuert")
        return True

    def haken_wache_schritt(self):
        tid = self._thread_id
        if not tid or not self._hook:
            return None
        if not self._leerlauf():
            return False
        return bool(user32.PostThreadMessageW(tid, WM_HAKEN_ERNEUERN, 0, 0))

    def _wache(self, stopp):
        takt = min(WACHE_TAKT_S, self.haken_wache_s)
        faellig = time.monotonic() + self.haken_wache_s
        while not stopp.wait(takt):
            if self.loslassen_pruefen():
                faellig = 0.0
            elif self.hoechstdauer_ueberschritten():
                self.nach_hoechstdauer()
                faellig = time.monotonic() + self.haken_wache_s
                continue
            if time.monotonic() < faellig:
                continue
            if self.haken_wache_schritt() is False:
                faellig = time.monotonic() + HAKEN_WACHE_WIEDER_S
            else:
                faellig = time.monotonic() + self.haken_wache_s

    def start(self):
        bereit = threading.Event()

        def schleife():
            self._thread_id = kernel32.GetCurrentThreadId()
            self._hook = user32.SetWindowsHookExW(
                WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
            bereit.set()
            if not self._hook:
                return
            nachricht = ctypes.create_string_buffer(48)
            while user32.GetMessageW(nachricht, None, 0, 0) > 0:
                if struct.unpack_from("<I", nachricht, 8)[0] == WM_HAKEN_ERNEUERN:
                    try:
                        self.haken_erneuern()
                    except Exception:
                        pass

        self._thread = threading.Thread(target=schleife, daemon=True,
                                        name="Diktattaste")
        self._thread.start()
        bereit.wait(timeout=5)
        if self._hook:
            self._wache_stopp = threading.Event()
            self._wache_thread = threading.Thread(
                target=self._wache, args=(self._wache_stopp,), daemon=True,
                name="Diktathakenwache")
            self._wache_thread.start()
        return bool(self._hook)

    def stop(self):
        self._wache_stopp.set()
        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = None
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)
            self._thread_id = None


from plattform._bindung import binde as _binde
class WindowsHotkey:
    def binde(self, name, namensraum):
        return _binde(globals()[name], namensraum)
    def modul(self):
        import sys
        return sys.modules[__name__]
