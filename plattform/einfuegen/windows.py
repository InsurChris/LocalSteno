"""Einfügen unter Windows.

Einzelne Abläufe (Fokus, Umschalttasten, Terminal-Erkennung) sind aus OpenWhispr (MIT)
übertragen, siehe THIRD_PARTY.md."""
import ctypes
import ctypes.wintypes as wt
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

TERMINAL_KLASSEN = (
    "ConsoleWindowClass",
    "CASCADIA_HOSTING_WINDOW_CLASS",
    "mintty",
    "VirtualConsoleClass",
    "PuTTY",
    "Alacritty",
    "org.wezfurlong.wezterm",
    "Hyper",
    "TMobaXterm",
    "kitty",
)
TERMINAL_EXES = (
    "termius.exe",
    "tabby.exe",
    "wave.exe",
    "rio.exe",
    "windowsterminal.exe",
    "conhost.exe",
    "powershell.exe",
    "pwsh.exe",
    "cmd.exe",
)

VK_CONTROL_LINKS, VK_CONTROL_RECHTS = 0xA2, 0xA3
VK_UMSCHALT_LINKS, VK_UMSCHALT_RECHTS = 0xA0, 0xA1
VK_ALT_LINKS, VK_ALT_RECHTS = 0xA4, 0xA5
VK_WIN_LINKS, VK_WIN_RECHTS = 0x5B, 0x5C
VK_V = 0x56
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1
MAPVK_VK_TO_VSC = 0
SW_RESTORE = 9
CF_UNICODETEXT = 13
CF_BITMAP = 2
CF_DIB = 8
CF_HDROP = 15
CF_DIBV5 = 17
GMEM_MOVEABLE = 0x0002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

MODIFIER_VKS = (VK_CONTROL_LINKS, VK_CONTROL_RECHTS,
                VK_UMSCHALT_LINKS, VK_UMSCHALT_RECHTS,
                VK_ALT_LINKS, VK_ALT_RECHTS,
                VK_WIN_LINKS, VK_WIN_RECHTS)

class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("padding", ctypes.c_byte * 32)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


_LPDWORD = ctypes.POINTER(wt.DWORD)
for _f, _args, _res in (
    (user32.GetForegroundWindow, (), wt.HWND),
    (user32.IsWindow, (wt.HWND,), wt.BOOL),
    (user32.IsIconic, (wt.HWND,), wt.BOOL),
    (user32.ShowWindow, (wt.HWND, ctypes.c_int), wt.BOOL),
    (user32.BringWindowToTop, (wt.HWND,), wt.BOOL),
    (user32.SetForegroundWindow, (wt.HWND,), wt.BOOL),
    (user32.SetFocus, (wt.HWND,), wt.HWND),
    (user32.GetClassNameW, (wt.HWND, wt.LPWSTR, ctypes.c_int), ctypes.c_int),
    (user32.GetWindowThreadProcessId, (wt.HWND, _LPDWORD), wt.DWORD),
    (user32.AttachThreadInput, (wt.DWORD, wt.DWORD, wt.BOOL), wt.BOOL),
    (user32.GetAsyncKeyState, (ctypes.c_int,), ctypes.c_short),
    (user32.MapVirtualKeyW, (ctypes.c_uint, ctypes.c_uint), ctypes.c_uint),
    (user32.OpenClipboard, (wt.HWND,), wt.BOOL),
    (user32.CloseClipboard, (), wt.BOOL),
    (user32.EmptyClipboard, (), wt.BOOL),
    (user32.GetClipboardData, (ctypes.c_uint,), wt.HANDLE),
    (user32.SetClipboardData, (ctypes.c_uint, wt.HANDLE), wt.HANDLE),
    (user32.CountClipboardFormats, (), ctypes.c_int),
    (user32.GetClipboardSequenceNumber, (), wt.DWORD),
    (user32.IsClipboardFormatAvailable, (ctypes.c_uint,), wt.BOOL),
    (user32.EnumClipboardFormats, (ctypes.c_uint,), ctypes.c_uint),
    (kernel32.GlobalSize, (wt.HGLOBAL,), ctypes.c_size_t),
    (kernel32.GetCurrentThreadId, (), wt.DWORD),
    (kernel32.OpenProcess, (wt.DWORD, wt.BOOL, wt.DWORD), wt.HANDLE),
    (kernel32.CloseHandle, (wt.HANDLE,), wt.BOOL),
    (kernel32.QueryFullProcessImageNameW,
     (wt.HANDLE, wt.DWORD, wt.LPWSTR, _LPDWORD), wt.BOOL),
    (kernel32.GlobalAlloc, (ctypes.c_uint, ctypes.c_size_t), wt.HGLOBAL),
    (kernel32.GlobalLock, (wt.HGLOBAL,), wt.LPVOID),
    (kernel32.GlobalUnlock, (wt.HGLOBAL,), wt.BOOL),
    (kernel32.GlobalFree, (wt.HGLOBAL,), wt.HGLOBAL),
    (user32.RegisterClipboardFormatW, (wt.LPCWSTR,), ctypes.c_uint),
):
    _f.argtypes = list(_args)
    _f.restype = _res
user32.SendInput.restype = ctypes.c_uint


from plattform.einfuegen._abstand import mit_abstand


def _zeichen_vor_cursor(zielfenster):
    try:
        from plattform.einfuegen._windows_cursor import zeichen_vor_cursor
        return zeichen_vor_cursor(zielfenster)
    except Exception:
        return None


def _taste(vk, hoch=False):
    e = _INPUT()
    e.type = INPUT_KEYBOARD
    e.u.ki.wVk = vk
    e.u.ki.wScan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    e.u.ki.dwFlags = KEYEVENTF_KEYUP if hoch else 0
    return e


def _sende(folge):
    feld = (_INPUT * len(folge))(*folge)
    gesendet = user32.SendInput(len(folge), feld, ctypes.sizeof(_INPUT))
    return gesendet == len(folge)


def vordergrundfenster():
    return user32.GetForegroundWindow()


def fensterklasse(hwnd):
    puffer = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, puffer, 256)
    return puffer.value


def prozessname(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ""
    try:
        puffer = ctypes.create_unicode_buffer(32768)
        laenge = wt.DWORD(32768)
        if not kernel32.QueryFullProcessImageNameW(h, 0, puffer, ctypes.byref(laenge)):
            return ""
        return puffer.value.rsplit("\\", 1)[-1]
    finally:
        kernel32.CloseHandle(h)


def ist_terminal(klasse, exe):
    if klasse and klasse.lower() in {k.lower() for k in TERMINAL_KLASSEN}:
        return True
    return bool(exe) and exe.lower() in {e.lower() for e in TERMINAL_EXES}


def fenster_lebt(hwnd):
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


def hole_fenster_nach_vorn(ziel):
    if not fenster_lebt(ziel):
        return False
    if user32.GetForegroundWindow() == ziel:
        return True
    if user32.IsIconic(ziel):
        user32.ShowWindow(ziel, SW_RESTORE)

    vorne = user32.GetForegroundWindow()
    eigener = kernel32.GetCurrentThreadId()
    ziel_thread = user32.GetWindowThreadProcessId(ziel, None)
    vorne_thread = user32.GetWindowThreadProcessId(vorne, None) if vorne else 0

    haenge_ziel = haenge_vorne = False
    if ziel_thread and ziel_thread != eigener:
        haenge_ziel = bool(user32.AttachThreadInput(eigener, ziel_thread, True))
    if vorne_thread and vorne_thread not in (eigener, ziel_thread):
        haenge_vorne = bool(user32.AttachThreadInput(eigener, vorne_thread, True))

    user32.BringWindowToTop(ziel)
    ok = bool(user32.SetForegroundWindow(ziel))
    user32.SetFocus(ziel)

    if haenge_vorne:
        user32.AttachThreadInput(eigener, vorne_thread, False)
    if haenge_ziel:
        user32.AttachThreadInput(eigener, ziel_thread, False)
    return ok and user32.GetForegroundWindow() == ziel


def modifier_loslassen():
    gehalten = [vk for vk in MODIFIER_VKS
                if user32.GetAsyncKeyState(vk) & 0x8000]
    if gehalten:
        _sende([_taste(vk, hoch=True) for vk in gehalten])
    return gehalten


def modifier_wiederherstellen(gehalten):
    if gehalten:
        _sende([_taste(vk) for vk in gehalten])


def _oeffnen(versuche=10):
    for _ in range(versuche):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def zwischenablage_lesen():
    if not _oeffnen():
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        zeiger = kernel32.GlobalLock(h)
        if not zeiger:
            return None
        try:
            return ctypes.c_wchar_p(zeiger).value
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


_HANDLE_FORMATE = {2, 3, 9, 14, 0x0080}

_AUSSCHLUSS_MONITOR = "ExcludeClipboardContentFromMonitorProcessing"
_AUSSCHLUSS_VERLAUF = "CanIncludeInClipboardHistory"
_AUSSCHLUSS_CLOUD = "CanUploadToCloudClipboard"


def _format_setzen(fmt, roh):
    h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(roh))
    if not h:
        return False
    zeiger = kernel32.GlobalLock(h)
    if not zeiger:
        kernel32.GlobalFree(h)
        return False
    ctypes.memmove(zeiger, roh, len(roh))
    kernel32.GlobalUnlock(h)
    if not user32.SetClipboardData(fmt, h):
        kernel32.GlobalFree(h)
        return False
    return True


def _privatsphaere_formate_setzen():
    aus = ctypes.c_uint32(0)
    alle = True
    for name, wert in (
        (_AUSSCHLUSS_MONITOR, ctypes.c_uint32(1)),
        (_AUSSCHLUSS_VERLAUF, aus),
        (_AUSSCHLUSS_CLOUD, aus),
    ):
        fmt = user32.RegisterClipboardFormatW(name)
        if not fmt or not _format_setzen(fmt, bytes(wert)):
            alle = False
    return alle


def zwischenablage_sichern():
    sicherung, unsicher = [], []
    if not _oeffnen():
        return sicherung, unsicher
    try:
        fmt = user32.EnumClipboardFormats(0)
        while fmt:
            if fmt in _HANDLE_FORMATE:
                unsicher.append(fmt)
            else:
                h = user32.GetClipboardData(fmt)
                if h:
                    groesse = kernel32.GlobalSize(h)
                    zeiger = kernel32.GlobalLock(h)
                    if zeiger and groesse:
                        puffer = (ctypes.c_char * groesse)()
                        ctypes.memmove(puffer, zeiger, groesse)
                        sicherung.append((fmt, bytes(puffer)))
                    if zeiger:
                        kernel32.GlobalUnlock(h)
            fmt = user32.EnumClipboardFormats(fmt)
    finally:
        user32.CloseClipboard()
    return sicherung, unsicher


def zwischenablage_stand():
    return int(user32.GetClipboardSequenceNumber())


def zwischenablage_zuruecksetzen(sicherung, nur_wenn_stand=None):
    if not sicherung:
        return False
    if nur_wenn_stand is not None and zwischenablage_stand() != nur_wenn_stand:
        return False
    if not _oeffnen():
        return False
    try:
        user32.EmptyClipboard()
        alle = True
        for fmt, roh in sicherung:
            if not _format_setzen(fmt, roh):
                alle = False
        return alle
    finally:
        user32.CloseClipboard()


def zwischenablage_schreiben(text):
    global _zuletzt_belegt
    _zuletzt_belegt = False
    if not _oeffnen():
        _zuletzt_belegt = True
        return False
    try:
        if not user32.EmptyClipboard():
            return False
        roh = ctypes.create_unicode_buffer(text)
        if not _format_setzen(CF_UNICODETEXT, bytes(roh)):
            return False
        _privatsphaere_formate_setzen()
        return True
    finally:
        user32.CloseClipboard()


def zwischenablage_leeren(nur_wenn_stand=None):
    if nur_wenn_stand is not None and zwischenablage_stand() != nur_wenn_stand:
        return False
    if not _oeffnen():
        return False
    try:
        return bool(user32.EmptyClipboard())
    finally:
        user32.CloseClipboard()


def markierung_kopieren(zielfenster, warte_ms=800):
    if not fenster_lebt(zielfenster):
        return None, "ZIEL_WEG"
    if vordergrundfenster() != zielfenster:
        return None, "FOKUS_VERWEIGERT"
    sicherung, _ = zwischenablage_sichern()
    vorher = zwischenablage_stand()
    terminal = ist_terminal(fensterklasse(zielfenster), prozessname(zielfenster))

    gehalten = modifier_loslassen()
    try:
        if vordergrundfenster() != zielfenster:
            return None, "FOKUS_VERWEIGERT"
        if terminal:
            ok = _sende([_taste(VK_CONTROL_LINKS), _taste(VK_UMSCHALT_LINKS),
                         _taste(VK_C), _taste(VK_C, hoch=True),
                         _taste(VK_UMSCHALT_LINKS, hoch=True),
                         _taste(VK_CONTROL_LINKS, hoch=True)])
        else:
            ok = _sende([_taste(VK_CONTROL_LINKS), _taste(VK_C),
                         _taste(VK_C, hoch=True),
                         _taste(VK_CONTROL_LINKS, hoch=True)])
    finally:
        modifier_wiederherstellen(gehalten)
    if not ok:
        return None, "TASTENDRUCK_FEHLGESCHLAGEN"

    ende = time.monotonic() + warte_ms / 1000.0
    while zwischenablage_stand() == vorher and time.monotonic() < ende:
        time.sleep(0.02)
    if zwischenablage_stand() == vorher:
        return None, "NICHTS_MARKIERT"

    text = None
    for _ in range(10):
        text = zwischenablage_lesen()
        if text:
            break
        time.sleep(0.03)
    nach = zwischenablage_stand()
    if sicherung:
        zwischenablage_zuruecksetzen(sicherung, nur_wenn_stand=nach)
    else:
        zwischenablage_leeren(nur_wenn_stand=nach)
    return (text or None), ("OK" if text else "KEIN_TEXT")


ZWISCHENABLAGE_WARTE_S = 3.0
ZWISCHENABLAGE_WARTE_TAKT_S = 0.1
_zuletzt_belegt = False


def _schreiben_mit_warten(text):
    ende = time.monotonic() + ZWISCHENABLAGE_WARTE_S
    while True:
        if zwischenablage_schreiben(text):
            return True
        if not _zuletzt_belegt or time.monotonic() >= ende:
            return False
        time.sleep(ZWISCHENABLAGE_WARTE_TAKT_S)


def einfuegen(text, zielfenster):
    if not text:
        return "LEER"
    if not fenster_lebt(zielfenster):
        if not _schreiben_mit_warten(text):
            return "ZWISCHENABLAGE_BLOCKIERT"
        return "ZIEL_WEG"

    text = mit_abstand(text, _zeichen_vor_cursor(zielfenster))
    sicherung = _RUECKGABE.vorher()
    if not _schreiben_mit_warten(text):
        return "ZWISCHENABLAGE_BLOCKIERT"
    if not hole_fenster_nach_vorn(zielfenster):
        return "FOKUS_VERWEIGERT"

    klasse = fensterklasse(zielfenster)
    exe = prozessname(zielfenster)
    terminal = ist_terminal(klasse, exe)

    gehalten = modifier_loslassen()
    try:
        if terminal:
            ok = _sende([_taste(VK_CONTROL_LINKS), _taste(VK_UMSCHALT_LINKS),
                         _taste(VK_V), _taste(VK_V, hoch=True),
                         _taste(VK_UMSCHALT_LINKS, hoch=True),
                         _taste(VK_CONTROL_LINKS, hoch=True)])
        else:
            ok = _sende([_taste(VK_CONTROL_LINKS), _taste(VK_V),
                         _taste(VK_V, hoch=True),
                         _taste(VK_CONTROL_LINKS, hoch=True)])
    finally:
        modifier_wiederherstellen(gehalten)

    if not ok:
        return "TASTENDRUCK_FEHLGESCHLAGEN"
    _RUECKGABE.spaeter(sicherung)
    return "OK_TERMINAL" if terminal else "OK"


from plattform.einfuegen._zurueck import Rueckgabe as _Rueckgabe
# README: Nach dem Diktat steht wieder in der Zwischenablage, was vorher darin war.
_RUECKGABE = _Rueckgabe(lambda: zwischenablage_sichern()[0], zwischenablage_stand,
                        zwischenablage_zuruecksetzen, zwischenablage_leeren)


from plattform._bindung import binde as _binde
class WindowsEinfuegen:
    def binde(self, name, namensraum):
        return _binde(globals()[name], namensraum)
    def modul(self):
        import sys
        return sys.modules[__name__]
