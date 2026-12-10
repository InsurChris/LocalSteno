"""Diktattaste unter macOS."""
import sys
import threading
from collections import deque

MINDESTDAUER_MS = 300
VK_DECIMAL = 0x6E
VK_DELETE = 0x2E
LLKHF_EXTENDED = 0x01
LLKHF_INJECTED = 0x10
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VERZUG_MELDEN_MS = 2000
TASTEN_NUMMERN = (65, 117)

DIKTATTASTE_STANDARD = 'standard'
DIKTATTASTEN = {
    'standard': ('fn + ⌫ (Entfernen) oder Ziffernblock-Punkt', TASTEN_NUMMERN, False),
    'rechte_alt': ('Rechte Wahltaste ⌥', (61,), True),
    'rechte_befehl': ('Rechte Befehlstaste ⌘', (54,), True),
    'rechte_strg': ('Rechte Control-Taste (externe Tastatur)', (62,), True),
}
_GESCHLUCKT = set(TASTEN_NUMMERN)


FREIE_TASTE = True
FREI_PRAEFIX = 'frei:'
SONDERTASTEN_NUMMERN = frozenset({54, 55, 56, 57, 58, 59, 60, 61, 62, 63})
TIPPTASTEN_NUMMERN = frozenset({36, 48, 49, 51, 53, 76})
TASTEN_NAMEN = {
    54: 'Rechte Befehlstaste ⌘', 55: 'Linke Befehlstaste ⌘', 56: 'Linke Umschalttaste ⇧',
    57: 'Feststelltaste ⇪', 58: 'Linke Wahltaste ⌥', 59: 'Linke Control-Taste',
    60: 'Rechte Umschalttaste ⇧', 61: 'Rechte Wahltaste ⌥', 62: 'Rechte Control-Taste',
    63: 'fn / Globus-Taste', 36: 'Zeilenschalter ↩', 48: 'Tabulator ⇥', 49: 'Leertaste',
    51: 'Löschtaste ⌫', 53: 'Escape', 76: 'Enter (Ziffernblock)', 117: 'fn + ⌫ (Entfernen)',
    65: 'Ziffernblock-Punkt', 71: 'Ziffernblock Clear', 81: 'Ziffernblock =',
    67: 'Ziffernblock *', 69: 'Ziffernblock +', 75: 'Ziffernblock /', 78: 'Ziffernblock -',
    82: 'Ziffernblock 0', 83: 'Ziffernblock 1', 84: 'Ziffernblock 2', 85: 'Ziffernblock 3',
    86: 'Ziffernblock 4', 87: 'Ziffernblock 5', 88: 'Ziffernblock 6', 89: 'Ziffernblock 7',
    91: 'Ziffernblock 8', 92: 'Ziffernblock 9',
    122: 'F1', 120: 'F2', 99: 'F3', 118: 'F4', 96: 'F5', 97: 'F6', 98: 'F7', 100: 'F8',
    101: 'F9', 109: 'F10', 103: 'F11', 111: 'F12', 105: 'F13', 107: 'F14', 113: 'F15',
    106: 'F16', 64: 'F17', 79: 'F18', 80: 'F19', 90: 'F20',
    115: 'Pos1 ↖', 119: 'Ende ↘', 116: 'Bild ↑', 121: 'Bild ↓',
    123: 'Pfeil links', 124: 'Pfeil rechts', 125: 'Pfeil runter', 126: 'Pfeil hoch',
    114: 'Hilfe / Einfügen', 10: 'Taste ^ (links neben 1)',
}


def freie_nummer(wert):
    wert = str(wert or '').strip().lower()
    if not wert.startswith(FREI_PRAEFIX):
        return None
    try:
        n = int(wert[len(FREI_PRAEFIX):])
    except ValueError:
        return None
    return n if 0 <= n <= 127 else None


def freier_wert(nummer):
    return f'{FREI_PRAEFIX}{int(nummer)}'


def tastenname(nummer, zeichen=''):
    if nummer in TASTEN_NAMEN:
        return TASTEN_NAMEN[nummer]
    if zeichen and zeichen.strip():
        return f'Taste „{zeichen.strip().upper()}“'
    return f'Taste Nr. {nummer}'


def diktattaste_name(wert, zeichen=''):
    n = freie_nummer(wert)
    if n is not None:
        return tastenname(n, zeichen)
    return DIKTATTASTEN.get(wert, DIKTATTASTEN[DIKTATTASTE_STANDARD])[0]

EINGABEUEBERWACHUNG_TEXT = (
    'Die Eingabeüberwachung fehlt. Bitte unter Systemeinstellungen → '
    'Datenschutz & Sicherheit → Eingabeüberwachung den Schalter bei Diktat '
    'einschalten. Fehlt Diktat in der Liste: unten „+“ → Programme → Diktat. '
    'Steht Diktat eingeschaltet dort und reagiert trotzdem nicht: mit „−“ entfernen '
    'und über „+“ neu hinzufügen. '
    'Diktat merkt die Freigabe nach wenigen Sekunden '
    'und startet sich dann selbst neu. Fragt macOS „Beenden & erneut öffnen“, '
    'geht auch das. '
    'Bis auch „Bedienungshilfen“ (ab macOS 27 „Gerätesteuerung und Datenzugriff“) '
    'für Diktat eingeschaltet ist, kann der Ziffernblock-Punkt im Zielprogramm ein '
    'Komma tippen.')

import ctypes
if not hasattr(ctypes, 'WINFUNCTYPE'):
    ctypes.WINFUNCTYPE = ctypes.CFUNCTYPE
try:
    from ctypes import wintypes as wt
except Exception:
    wt = ctypes
for _name, _typ in (('WPARAM', ctypes.c_ulonglong), ('LPARAM', ctypes.c_longlong)):
    if not hasattr(wt, _name):
        setattr(wt, _name, _typ)


class _CallNextHookEx:
    restype = None
    argtypes = None


class _User32:
    CallNextHookEx = _CallNextHookEx()


user32 = _User32()


def modifier_gehalten():
    return False


def nur_strg_gehalten():
    return False


# Lernen per Control + Diktattaste (wie Strg + Diktattaste unter Windows). Gelesen wird der Zustand der
# Zusatztasten beim System, nicht selbst mitgezaehlt (kein Haengenbleiben nach verpasstem Loslassen).
# Ist die Diktattaste selbst eine Zusatztaste (z. B. rechte Wahltaste), zaehlt ihr eigenes Bit nicht als „andere“.
_EIGENES_BIT = {58: 'alt', 61: 'alt', 55: 'cmd', 54: 'cmd', 56: 'shift', 60: 'shift', 59: 'ctrl', 62: 'ctrl'}


def _zusatztasten():
    """Gehaltene Zusatztasten als Menge aus {'ctrl', 'alt', 'cmd', 'shift'}; leer, wenn nicht lesbar."""
    try:
        import Quartz
        f = Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateCombinedSessionState)
    except Exception:
        return set()
    return {n for n, m in (('ctrl', Quartz.kCGEventFlagMaskControl), ('alt', Quartz.kCGEventFlagMaskAlternate),
                           ('cmd', Quartz.kCGEventFlagMaskCommand), ('shift', Quartz.kCGEventFlagMaskShift))
            if f & m}


def nur_control_zur_taste(nummern, gehalten=None):
    """True, wenn zur Diktattaste genau ⌃ Control gehalten wird (sonst keine Zusatztaste ausser der Taste selbst).
    Ist die Diktattaste selbst Control, gibt es kein Lern-Kuerzel (nur den Menuepunkt)."""
    eigene = {_EIGENES_BIT[n] for n in nummern if n in _EIGENES_BIT}
    if 'ctrl' in eigene:
        return False
    gehalten = _zusatztasten() if gehalten is None else set(gehalten)
    return 'ctrl' in gehalten and not (gehalten - {'ctrl'} - eigene)


def ist_diktattaste(vk, scan, flags):
    return vk in (VK_DECIMAL, VK_DELETE)


def _sende_taste(vk, scan, hoch):
    return False


def eingabeueberwachung_erlaubt():
    try:
        from Quartz import CGPreflightListenEventAccess
        return bool(CGPreflightListenEventAccess())
    except Exception:
        try:
            from pynput.keyboard import Listener
            return bool(getattr(Listener, 'IS_TRUSTED', False))
        except Exception:
            return False


def eingabeueberwachung_anfragen():
    erteilt = False
    _LETZTE_ANFRAGE.clear()
    try:
        from Quartz import CGRequestListenEventAccess
        erteilt = bool(CGRequestListenEventAccess())
        _LETZTE_ANFRAGE['CGRequestListenEventAccess'] = erteilt
    except Exception as fehler:
        _LETZTE_ANFRAGE['CGRequestListenEventAccess'] = type(fehler).__name__
    if not erteilt:
        try:
            import ctypes
            import ctypes.util
            pfad = ctypes.util.find_library('IOKit')
            if pfad:
                iokit = ctypes.cdll.LoadLibrary(pfad)
                iokit.IOHIDRequestAccess.restype = ctypes.c_bool
                iokit.IOHIDRequestAccess.argtypes = [ctypes.c_uint32]
                erteilt = bool(iokit.IOHIDRequestAccess(1))
                _LETZTE_ANFRAGE['IOHIDRequestAccess'] = erteilt
            else:
                _LETZTE_ANFRAGE['IOHIDRequestAccess'] = 'IOKit fehlt'
        except Exception as fehler:
            _LETZTE_ANFRAGE['IOHIDRequestAccess'] = type(fehler).__name__
    return erteilt


_LETZTE_ANFRAGE = {}
HINWEIS_NACH_ANFRAGE_S = 4.0


def anfrage_protokollzeile():
    teile = ' '.join('%s=%s' % (k, v) for k, v in _LETZTE_ANFRAGE.items())
    return 'EINGABEUEBERWACHUNG_ANFRAGE ' + (teile or 'keine')


def bedienungshilfen_erlaubt():
    try:
        from ApplicationServices import AXIsProcessTrusted
        return bool(AXIsProcessTrusted())
    except Exception:
        return False


def _abfangen(event_type, event):
    try:
        import Quartz
        if event_type in (Quartz.kCGEventKeyDown, Quartz.kCGEventKeyUp):
            nummer = Quartz.CGEventGetIntegerValueField(
                event, Quartz.kCGKeyboardEventKeycode)
            if nummer in _GESCHLUCKT:
                return None
    except Exception:
        pass
    return event


class Diktattaste:
    def __init__(self, on_start=None, on_stop=None, on_abbruch=None,
                 mindestdauer_ms=MINDESTDAUER_MS, on_lernen=None, on_bestaetigt=None):
        self.on_start = on_start
        self.on_stop = on_stop
        self.on_abbruch = on_abbruch
        self.on_lernen = on_lernen
        self.on_bestaetigt = on_bestaetigt
        self.on_hinweis = None
        self.mindestdauer_ms = mindestdauer_ms
        self._active = False
        self._listener = None
        self.backend = None
        self._abfangen_aktiv = False
        self._still = False
        self.start_grund = None
        self._sperre = threading.RLock()
        self._druck_nr = 0
        self._bestaetigt = False
        self._gedrueckt_seit = None
        self._ereignisse = deque()
        self.wahl = DIKTATTASTE_STANDARD
        self._nummern = frozenset(TASTEN_NUMMERN)
        self._sondertaste = False
        self.pausiert = False
        self.lernen_aktiv = False
        self._lernen_bis_hoch = False

    def taste_setzen(self, wert):
        wert = str(wert or '').strip().lower()
        n = freie_nummer(wert)
        if n is not None:
            nummern, sonder = (n,), n in SONDERTASTEN_NUMMERN
            wert = freier_wert(n)
        else:
            if wert not in DIKTATTASTEN:
                wert = DIKTATTASTE_STANDARD
            _, nummern, sonder = DIKTATTASTEN[wert]
        with self._sperre:
            if self._active:
                self._ereignisse.append(False)
            self.wahl = wert
            self._nummern = frozenset(nummern)
            self._sondertaste = sonder
            _GESCHLUCKT.clear()
            if not sonder:
                _GESCHLUCKT.update(nummern)
        self._abarbeiten()
        return wert

    def _hinweis(self, text):
        from plattform._macos_hinweise import melden
        melden(text)
        self._protokoll(text)

    def _protokoll(self, text):
        if self.on_hinweis:
            self.on_hinweis(text)
        else:
            print(text, file=sys.stderr)

    def _hinweis_nach_anfrage(self, text):
        from plattform._macos_hinweise import melden
        self._protokoll(text)
        try:
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
        except Exception:
            app = None
        if app is None:
            melden(text)
            return
        QTimer.singleShot(int(HINWEIS_NACH_ANFRAGE_S * 1000), app, lambda: melden(text))

    def _toggle(self):
        with self._sperre:
            self._toggle_unter_sperre()

    def _ereignis(self, runter):
        self._ereignisse.append(runter)
        self._abarbeiten()

    def _abarbeiten(self):
        while self._ereignisse:
            if not self._sperre.acquire(blocking=False):
                return
            try:
                while self._ereignisse:
                    runter = self._ereignisse.popleft()
                    if runter != self._active:
                        try:
                            self._toggle_unter_sperre()
                        except Exception as fehler:
                            print(f"Diktattaste: Rueckruf gescheitert: {fehler!r}",
                                  file=sys.stderr)
            finally:
                self._sperre.release()

    def _toggle_unter_sperre(self):
        import time
        self._active = not self._active
        if self._active:
            self._druck_nr += 1
            nr = self._druck_nr
            self._bestaetigt = False
            self._gedrueckt_seit = time.monotonic()
            nachholen = False
        else:
            dauer_ms = (time.monotonic() - (self._gedrueckt_seit or 0)) * 1000.0
            self._gedrueckt_seit = None
            nachholen = (not self._bestaetigt and self.on_bestaetigt is not None
                         and dauer_ms >= self.mindestdauer_ms)
            if nachholen:
                self._bestaetigt = True
        if self._active:
            if self.on_start:
                self.on_start()
            self._zeitgeber_starten(nr)
        else:
            if nachholen:
                self.on_bestaetigt()
            if (not self._bestaetigt and self.on_bestaetigt is not None
                    and self.on_abbruch):
                self.on_abbruch()
            elif self.on_stop:
                self.on_stop()

    def _zeitgeber_starten(self, nr):
        if self.on_bestaetigt is None:
            return
        z = threading.Timer(max(0.0, self.mindestdauer_ms / 1000.0),
                            self._bestaetigen, args=(nr,))
        z.daemon = True
        z.start()

    def _bestaetigen(self, nr):
        try:
            with self._sperre:
                if (nr != self._druck_nr or not self._active
                        or self._bestaetigt):
                    return
                self._bestaetigt = True
                self.on_bestaetigt()
        finally:
            self._abarbeiten()

    @staticmethod
    def _tastennummer(key):
        vk = getattr(key, 'vk', None)
        if vk is None:
            vk = getattr(getattr(key, 'value', None), 'vk', None)
        return vk

    def _ist_taste(self, key):
        return self._tastennummer(key) in self._nummern

    def _lernen_ausloesen(self):
        """Lernen statt Diktat: im eigenen Thread, damit der Tastatur-Haken nicht wartet."""
        self._protokoll('LERNEN Kuerzel Control + Diktattaste')
        threading.Thread(target=self.on_lernen, daemon=True, name='DiktatLernenTaste').start()

    def _on_press(self, key):
        if self.pausiert:
            return
        if self._ist_taste(key):
            if self._lernen_bis_hoch:
                return                      # Tastenwiederholung beim Halten
            if (not self._active and self.on_lernen is not None and self.lernen_aktiv
                    and nur_control_zur_taste(self._nummern)):
                self._lernen_bis_hoch = True
                self._lernen_ausloesen()
                return
            self._ereignis(True)
        elif self._sondertaste and self._active and not self._bestaetigt:
            self._ereignis(False)

    def _on_release(self, key):
        if self._lernen_bis_hoch and self._ist_taste(key):
            self._lernen_bis_hoch = False
            return
        if self.pausiert and not self._active:
            return
        if self._ist_taste(key):
            self._ereignis(False)

    def start(self):
        if self._listener is not None and getattr(self._listener, 'running', False):
            return True
        if not eingabeueberwachung_erlaubt():
            self.start_grund = 'freigabe'
            if not self._still:
                eingabeueberwachung_anfragen()
                self._hinweis_nach_anfrage(EINGABEUEBERWACHUNG_TEXT)
                self._protokoll(anfrage_protokollzeile())
            return False
        try:
            from pynput import keyboard
            zusatz = {'darwin_intercept': _abfangen} if bedienungshilfen_erlaubt() else {}
            self._listener = keyboard.Listener(on_press=self._on_press,
                                               on_release=self._on_release, **zusatz)
            self._listener.start()
            self.backend = 'pynput'
            self._abfangen_aktiv = bool(zusatz)
            self.start_grund = None
            return True
        except Exception as fehler:
            self.start_grund = 'fehler'
            if not self._still:
                self._hinweis('Der Tastatur-Haken konnte nicht gestartet werden '
                              f'({type(fehler).__name__}).')
            return False

    def freigaben_nachziehen(self, frisch_pruefen=None):
        if self.backend is None:
            if self.start_grund == 'fehler':
                return 'WARTET'
            if eingabeueberwachung_erlaubt():
                return 'NEUSTART'
            if frisch_pruefen is not None:
                try:
                    if frisch_pruefen():
                        return 'NEUSTART'
                except Exception:
                    pass
            return 'WARTET'
        if (not self._abfangen_aktiv and not self._active
                and bedienungshilfen_erlaubt()):
            return 'NEUSTART'
        return 'AKTIV'

    def stop(self):
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
        self._listener = None
        self.backend = None
        self._abfangen_aktiv = False
        self._ereignisse.clear()
        with self._sperre:
            if self._active:
                self._active = False
                if self.on_abbruch:
                    self.on_abbruch()

    def haken_erneuern(self):
        return bool(self.backend)

    def haken_wache_schritt(self):
        return bool(self.backend)


class Macos:
    def binde(self, name, namensraum):
        return globals()[name]

    def modul(self):
        return sys.modules[__name__]
