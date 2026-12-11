"""Diktattaste unter Linux."""
import ctypes
import os
from pathlib import Path
import select
import socket
import sys
import threading
import time

MINDESTDAUER_MS = 300
VK_DECIMAL = 0x6E
VK_DELETE = 0x2E
LLKHF_EXTENDED = 0x01
LLKHF_INJECTED = 0x10
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VERZUG_MELDEN_MS = 2000

if not hasattr(ctypes, 'WINFUNCTYPE'):
    ctypes.WINFUNCTYPE = ctypes.CFUNCTYPE
try:
    from ctypes import wintypes as _wintypes
except Exception:
    _wintypes = ctypes
for _name, _typ in (('WPARAM', ctypes.c_ulonglong), ('LPARAM', ctypes.c_longlong)):
    if not hasattr(_wintypes, _name):
        setattr(_wintypes, _name, _typ)
globals()['w' + 't'] = _wintypes



def gnome_tasten_seite_oeffnen(app_id=None):
    """GNOME (ab 48) legt globale App-Kürzel unter Einstellungen → Apps → App fest.

    Das Portal von GNOME setzt ConfigureShortcuts nicht um; dieser Weg ersetzt den Dialog.
    """
    import shutil, subprocess
    if 'gnome' not in os.environ.get('XDG_CURRENT_DESKTOP','').lower(): return False
    programm=shutil.which('gnome-control-center')
    if not programm: return False
    if app_id is None:
        from plattform.autostart.linux import DIKTAT_APP_ID as app_id
    try:
        subprocess.Popen([programm,'applications',app_id],stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        return True
    except OSError:
        return False


def _tastatur_lesbar():
    """True, wenn mindestens ein Eingabegerät unter /dev/input lesbar ist.

    LOCALSTENO_TASTATUR_DIREKT=0 erzwingt den Weg über das Portal (Tests, Vorliebe).
    """
    if os.environ.get('LOCALSTENO_TASTATUR_DIREKT','').strip()=='0':
        return False
    try:
        return any(os.access(os.path.join('/dev/input',n),os.R_OK)
                   for n in os.listdir('/dev/input') if n.startswith('event'))
    except OSError:
        return False


class _CallNextHookEx:
    restype = None
    argtypes = None


class _User32:
    CallNextHookEx = _CallNextHookEx()


user32 = _User32()


DIKTATTASTE_STANDARD = 'standard'
DIKTATTASTEN = {
    'standard': ('Ziffernblock-Dezimaltaste', (83,), False),
    'rechte_alt': ('Rechte Alt-Taste (AltGr)', (100,), True),
    'rechte_befehl': ('Rechte Super-Taste', (126,), True),
    'rechte_strg': ('Rechte Strg-Taste', (97,), True),
}
MODIFIER_CODES = frozenset((29, 97, 42, 54, 56, 100, 125, 126))
STRG_CODES = frozenset((29, 97))
_ALLE_CODES = frozenset(c for _a, codes, _s in DIKTATTASTEN.values() for c in codes)


FREIE_TASTE = True
FREI_PRAEFIX = 'frei:'
FESTLEGEN_GEEIGNET = ('F-Tasten, Pause, Rollen, rechte Alt-, Strg- oder Super-Taste,\n'
                      'Ziffernblock-Tasten (evdev liest nur mit: die Taste tippt weiter)')
SONDERTASTEN_NUMMERN = MODIFIER_CODES
TIPPTASTEN_NUMMERN = frozenset(set(range(1, 16)) | set(range(16, 29)) | set(range(30, 42))
                               | {43} | set(range(44, 54)) | {57, 86})
TASTEN_NAMEN = {
    29: 'Linke Strg-Taste', 97: 'Rechte Strg-Taste', 42: 'Linke Umschalttaste ⇧',
    54: 'Rechte Umschalttaste ⇧', 56: 'Linke Alt-Taste', 100: 'Rechte Alt-Taste (AltGr)',
    125: 'Linke Super-Taste', 126: 'Rechte Super-Taste', 127: 'Kontextmenü-Taste',
    58: 'Feststelltaste ⇪', 69: 'NumLock', 70: 'Rollen', 99: 'Druck', 119: 'Pause',
    1: 'Escape', 14: 'Rücktaste ⌫', 15: 'Tabulator ⇥', 28: 'Eingabetaste ↵', 57: 'Leertaste',
    96: 'Enter (Ziffernblock)', 83: 'Ziffernblock-Dezimaltaste', 98: 'Ziffernblock /',
    55: 'Ziffernblock *', 74: 'Ziffernblock -', 78: 'Ziffernblock +',
    82: 'Ziffernblock 0', 79: 'Ziffernblock 1', 80: 'Ziffernblock 2', 81: 'Ziffernblock 3',
    75: 'Ziffernblock 4', 76: 'Ziffernblock 5', 77: 'Ziffernblock 6', 71: 'Ziffernblock 7',
    72: 'Ziffernblock 8', 73: 'Ziffernblock 9',
    102: 'Pos1', 107: 'Ende', 104: 'Bild ↑', 109: 'Bild ↓', 110: 'Einfg', 111: 'Entf',
    105: 'Pfeil links', 106: 'Pfeil rechts', 103: 'Pfeil hoch', 108: 'Pfeil runter',
    **{59 + i: f'F{i + 1}' for i in range(10)}, 87: 'F11', 88: 'F12',
    **{183 + i: f'F{i + 13}' for i in range(12)},
}


def freie_nummer(wert):
    wert = str(wert or '').strip().lower()
    if not wert.startswith(FREI_PRAEFIX):
        return None
    try:
        n = int(wert[len(FREI_PRAEFIX):])
    except ValueError:
        return None
    return n if 1 <= n <= 0x2FF else None


def freier_wert(nummer):
    return f'{FREI_PRAEFIX}{int(nummer)}'


def qt_tastennummer(native_vk, native_scan):
    scan = int(native_scan or 0)
    return scan - 8 if scan > 8 else None


def tastenname(nummer, zeichen=''):
    nummer = int(nummer)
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


def geraet_passt(tasten, codes=()):
    gesucht = _ALLE_CODES | frozenset(codes)
    return any(c in gesucht for c in tasten)


def modifier_gehalten(): return False
def nur_strg_gehalten(): return False
def ist_diktattaste(vk,scan,flags): return vk==83
def _sende_taste(vk, scan, hoch): return False

class Diktattaste:
    def __init__(self,on_start=None,on_stop=None,on_abbruch=None,mindestdauer_ms=MINDESTDAUER_MS,on_lernen=None,on_bestaetigt=None):
        self.on_start=on_start; self.on_stop=on_stop; self.on_abbruch=on_abbruch
        self.on_lernen=on_lernen; self.on_bestaetigt=on_bestaetigt
        self.on_hinweis=None; self.lernen_aktiv=True
        self.mindestdauer_ms=mindestdauer_ms
        self._active=False; self._stop=threading.Event(); self._thread=None
        self._socket=None; self._path=None; self._devices=[]; self._portal=None
        self.backend=None
        self._sperre=threading.RLock()
        self._druck_nr=0
        self._bestaetigt=False
        self._gedrueckt_seit=None
        self.wahl=DIKTATTASTE_STANDARD
        self._codes=frozenset(DIKTATTASTEN[DIKTATTASTE_STANDARD][1])
        self._sondertaste=False
        self._abgebrochen_bis_hoch=False
        self.pausiert=False
    _dialog_offen=False
    def taste_im_system_aendern(self):
        """Unter Wayland legt das Portal die Taste fest: Systemdialog öffnen statt nur zu speichern."""
        portal=getattr(self,'_portal',None)
        if _tastatur_lesbar():
            return False   # Tastatur direkt lesbar: Steuertasten gelten ohne Systemdialog
        if self.backend not in ('portal','portal-wartet') or portal is None:
            return False
        if hasattr(portal,'konfigurieren') and portal.konfigurieren():
            self._dialog_offen=True
            self._hinweis('Im Systemdialog die gewünschte Taste für „Diktat“ eintragen; sie gilt sofort.')
            return True
        if gnome_tasten_seite_oeffnen():
            self._dialog_offen=True
            self._hinweis('In den Einstellungen unter „Globale Tastenkürzel“ die Taste für „Diktat“ ändern; sie gilt sofort.')
            return True
        return False
    def taste_setzen(self,wert):
        wert=str(wert or '').strip().lower()
        n=freie_nummer(wert)
        if n is not None:
            wert=freier_wert(n); codes,sonder=(n,),n in SONDERTASTEN_NUMMERN
        else:
            if wert not in DIKTATTASTEN: wert=DIKTATTASTE_STANDARD
            _,codes,sonder=DIKTATTASTEN[wert]
        rueckruf=None
        with self._sperre:
            if self._active:
                rueckruf=self.on_stop if self._bestaetigt else self.on_abbruch
                self._active=False
                self._gedrueckt_seit=None
                self._druck_nr+=1
            self._abgebrochen_bis_hoch=False
            self.wahl=wert
            self._codes=frozenset(codes)
            self._sondertaste=sonder
        if rueckruf: rueckruf()
        if self.backend in ('portal','portal-wartet') and wert!=DIKTATTASTE_STANDARD and not self._dialog_offen and not _tastatur_lesbar():
            self._hinweis('Die Diktattaste legt hier das Tastenkürzel-Portal fest: '
                          'Systemeinstellungen → Tastatur → Tastenkürzel → Diktat. '
                          f'Gespeichert ist „{diktattaste_name(wert)}“; sie gilt, sobald das '
                          'Diktat die Tastatur direkt liest (Gruppe input).')
        if self.backend and self._direkt_gewuenscht()!=(self.backend=='evdev') and _tastatur_lesbar():
            self._weg_neu_waehlen()
        return wert
    def _direkt_gewuenscht(self):
        return bool(self._sondertaste) and _tastatur_lesbar()
    def _weg_neu_waehlen(self):
        """Wechsel zwischen Portal und direktem Lesen, wenn die Menüwahl den Weg ändert."""
        self._stop.set()
        if self._portal: self._portal.stop()
        if self._thread: self._thread.join(timeout=2)
        self._thread=None; self._portal=None; self._devices=[]; self.backend=None
        self.start()
    _strg_gehalten=False
    _lernen_druck=False
    def _evdev_ereignis(self,code,wert):
        if wert==2: return
        # Lernkürzel Strg + Diktattaste (wie unter Windows); vorher nur über das Portal verdrahtet
        if code in STRG_CODES and code not in self._codes:
            self._strg_gehalten=(wert!=0)
            return
        if code in self._codes and wert==1 and self._strg_gehalten:
            self._lernen_druck=True
            self._lernen()
            return
        if code in self._codes and wert==0 and self._lernen_druck:
            self._lernen_druck=False
            return
        if code in self._codes:
            if wert==1:
                if self._abgebrochen_bis_hoch: return
                self._ereignis(True)
            elif wert==0:
                if self._abgebrochen_bis_hoch:
                    self._abgebrochen_bis_hoch=False
                    return
                self._ereignis(False)
            return
        if (wert==1 and self._sondertaste and code not in MODIFIER_CODES):
            with self._sperre:
                if not (self._active and not self._bestaetigt): return
                self._active=False
                self._gedrueckt_seit=None
                self._druck_nr+=1
                self._abgebrochen_bis_hoch=True
            if self.on_abbruch: self.on_abbruch()
    def _hinweis(self,text):
        if self.on_hinweis: self.on_hinweis(text)
        else:
            print(text,file=sys.stderr)
    def _toggle(self):
        with self._sperre:
            if not self._active:
                if self.pausiert: return
                self._druecken(sofort=True)
            else:
                self._loslassen()
    def _ereignis(self,runter):
        with self._sperre:
            if runter and not self._active:
                if self.pausiert: return
                self._druecken(sofort=False)
            elif not runter and self._active:
                self._loslassen()
    def _druecken(self,sofort):
        self._active=True
        self._druck_nr+=1
        nr=self._druck_nr
        self._bestaetigt=False
        self._gedrueckt_seit=time.monotonic()
        if self.on_start: self.on_start()
        if self.on_bestaetigt is None: return
        if sofort:
            self._bestaetigt=True
            self.on_bestaetigt()
            return
        z=threading.Timer(max(0.0,self.mindestdauer_ms/1000.0),self._bestaetigen,args=(nr,))
        z.daemon=True
        z.start()
    def _loslassen(self):
        dauer_ms=(time.monotonic()-(self._gedrueckt_seit or 0))*1000.0
        self._active=False
        self._gedrueckt_seit=None
        if (not self._bestaetigt and self.on_bestaetigt is not None
                and dauer_ms>=self.mindestdauer_ms):
            self._bestaetigt=True
            self.on_bestaetigt()
        if not self._bestaetigt and self.on_bestaetigt is not None and self.on_abbruch:
            self.on_abbruch()
        elif self.on_stop: self.on_stop()
    def _bestaetigen(self,nr):
        with self._sperre:
            if nr!=self._druck_nr or not self._active or self._bestaetigt:
                return
            self._bestaetigt=True
            self.on_bestaetigt()
    def _lernen(self):
        if self.on_lernen and self.lernen_aktiv: self.on_lernen()
    def _portal_starten(self):
        try:
            from ._linux_portal import Portal
            self._portal=Portal(self._toggle,on_hinweis=self._hinweis,
                                on_druck=self._ereignis,on_lernen=self._lernen)
            if self._portal.start():
                return 'ok'
            if getattr(self._portal,'wartet',False):
                return 'wartet'
            self._portal.stop()
        except (ImportError,OSError,RuntimeError) as exc:
            self._hinweis(f'Das Tastenkürzel-Portal ist nicht verfügbar: {exc}. Bitte ein System-Tastenkürzel für packaging/linux/diktat-toggle einrichten.')
        self._portal=None
        return 'nein'
    def start(self):
        if self._thread and self._thread.is_alive(): return True
        self._stop.clear()
        # Steuertasten (Rechte Strg/Alt/Super) nimmt das GNOME-Portal nicht an: für sie liest
        # das Diktat die Tastatur direkt (Gruppe input). Tasten, die ein Zeichen tippen
        # (Ziffernblock-Komma), laufen über das Portal, weil GNOME sie dort abfängt; direkt
        # gelesen tippt die gehaltene Taste sonst Kommas ins Fenster.
        portal='nein' if self._direkt_gewuenscht() else self._portal_starten()
        if portal=='ok':
            self.backend='portal'
            return True
        try:
            import evdev
            gemeldet=set()
            for path in evdev.list_devices():
                try:
                    d=evdev.InputDevice(path)
                    if geraet_passt(d.capabilities().get(evdev.ecodes.EV_KEY,[]),self._codes): self._devices.append(d)
                    else: d.close()
                except PermissionError:
                    if 'rechte' in gemeldet: continue
                    gemeldet.add('rechte')
                    self._hinweis('Das Eingabegerät ist nicht lesbar. Die Berechtigung der Gruppe input fehlt. Empfohlen: ein System-Tastenkürzel für packaging/linux/diktat-toggle einrichten. Nur wenn nötig den Benutzer zur Gruppe input hinzufügen und neu anmelden (dann können alle eigenen Programme Tasten mitlesen).')
                except OSError as exc:
                    self._hinweis(f'Das Eingabegerät ist nicht lesbar: {exc}. Bitte ein Tastenkürzel für diktat-toggle einrichten.')
        except ImportError: pass
        if self._devices:
            self.backend='evdev'
            self._thread=threading.Thread(target=self._evdev,daemon=True)
            self._thread.start()
            return True
        if self._socket_starten():
            return True
        if portal=='wartet':
            self.backend='portal-wartet'
            self._hinweis('Die Diktattaste wartet auf die Freigabe im Dialog des Systems; nach dem Zulassen läuft sie.')
            return True
        return False
    def _socket_starten(self):
        runtime=os.environ.get('XDG_RUNTIME_DIR')
        if not runtime: return False
        root=Path(runtime)
        if not root.is_dir() or root.stat().st_uid!=os.getuid(): return False
        self._path=root/'localsteno-diktat.sock'
        self._socket=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        try:
            if self._path.is_socket() and self._path.stat().st_uid==os.getuid():
                probe=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
                try:
                    probe.connect(str(self._path)); tot=False
                except ConnectionRefusedError:
                    tot=True
                except OSError:
                    tot=False
                finally:
                    probe.close()
                if tot: self._path.unlink()
            self._socket.bind(str(self._path))
            os.chmod(self._path,0o600)
            self._socket.listen(2); self._socket.settimeout(.2)
        except OSError:
            self._socket.close(); self._socket=None; self._path=None
            return False
        self.backend='socket'
        self._thread=threading.Thread(target=self._listen,daemon=True)
        self._thread.start()
        if self.on_hinweis: self.on_hinweis('Bitte ein System-Tastenkürzel auf packaging/linux/diktat-toggle legen.')
        return True
    def _listen(self):
        while not self._stop.is_set():
            try:
                c,_=self._socket.accept()
                with c:
                    c.settimeout(.5)
                    if c.recv(32)==b'toggle\n':
                        self._toggle(); c.sendall(b'OK\n')
            except (socket.timeout,OSError): pass
    def _evdev(self):
        import evdev
        try:
            while not self._stop.is_set():
                ready,_,_=select.select(self._devices,[],[],.2)
                for d in ready:
                    for e in d.read():
                        if e.type==evdev.ecodes.EV_KEY:
                            self._evdev_ereignis(e.code,e.value)
        finally:
            for d in self._devices: d.close()
    def stop(self):
        self._stop.set()
        if self._portal: self._portal.stop()
        if self._thread: self._thread.join(timeout=2)
        if self._socket: self._socket.close()
        if self._path: self._path.unlink(missing_ok=True)
        self._path=None
        with self._sperre:
            war_aktiv=self._active
            self._active=False
            self._druck_nr+=1
        if war_aktiv and self.on_abbruch: self.on_abbruch()
    def haken_erneuern(self): return bool(self.backend)
    def haken_wache_schritt(self): return bool(self.backend)

class Linux:
    def binde(self,name,namensraum): return globals()[name]
    def modul(self):
        return sys.modules[__name__]
