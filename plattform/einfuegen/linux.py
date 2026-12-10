"""Einfügen unter Linux."""
import hashlib
import os
import shutil
import subprocess
import sys

def _wayland(): return bool(os.environ.get('WAYLAND_DISPLAY'))
def _run(args, text=None):
    output=subprocess.DEVNULL if text is not None else subprocess.PIPE
    return subprocess.run(args,input=text,text=True,stdout=output,stderr=subprocess.DEVNULL,check=True,timeout=5).stdout or ''

def vordergrundfenster():
    if _wayland(): return 'wayland-fokus'
    try: return int(_run(['xdotool','getwindowfocus']).strip())
    except (OSError,ValueError,subprocess.SubprocessError): return None
def fenster_lebt(hwnd):
    if _wayland(): return hwnd=='wayland-fokus'
    if not hwnd: return False
    try:
        _run(['xdotool','getwindowname',str(int(hwnd))])
        return True
    except (OSError,ValueError,subprocess.SubprocessError): return False
def hole_fenster_nach_vorn(ziel):
    if _wayland(): return ziel=='wayland-fokus'
    try:
        _run(['xdotool','windowfocus','--sync',str(int(ziel))])
        return True
    except (OSError,ValueError,subprocess.SubprocessError): return False
def fensterklasse(hwnd):
    if _wayland(): return ''
    try: return _run(['xdotool','getwindowclassname',str(int(hwnd))]).strip()
    except (OSError,ValueError,subprocess.SubprocessError): return ''
def prozessname(hwnd): return ''
def ist_terminal(klasse,exe): return any(x in (klasse+' '+exe).lower() for x in ('terminal','konsole','xterm','alacritty','kitty'))
def modifier_loslassen(): return []
def modifier_wiederherstellen(gehalten): pass

def zwischenablage_lesen():
    try:
        return _run(['wl-paste','--no-newline'] if _wayland() else ['xclip','-selection','clipboard','-o'])
    except (OSError,subprocess.SubprocessError): return None
def zwischenablage_schreiben(text):
    try:
        _run(['wl-copy','--type','text/plain;charset=utf-8'] if _wayland() else ['xclip','-selection','clipboard','-in'],text)
        return True
    except (OSError,subprocess.SubprocessError): return False
def zwischenablage_stand():
    text=zwischenablage_lesen()
    return hashlib.sha256(text.encode()).hexdigest() if text is not None else None
def zwischenablage_sichern(): return zwischenablage_lesen()
def zwischenablage_zuruecksetzen(sicherung,nur_wenn_stand=None):
    if nur_wenn_stand is not None and zwischenablage_stand()!=nur_wenn_stand: return False
    return zwischenablage_schreiben(sicherung or '')
def zwischenablage_leeren(nur_wenn_stand=None):
    return zwischenablage_zuruecksetzen('',nur_wenn_stand)
def markierung_kopieren(zielfenster,warte_ms=800):
    try:
        text=_run(['wl-paste','--primary','--no-newline'] if _wayland() else ['xclip','-selection','primary','-o'])
    except (OSError,subprocess.SubprocessError):
        return None,'NICHTS_MARKIERT'
    text=(text or '').strip()
    return (text,'OK') if text else (None,'NICHTS_MARKIERT')

from plattform.einfuegen._abstand import mit_abstand

abstand_grund = None

def _zeichen_vor_cursor(zielfenster):
    return None

LETZTES_DIKTAT_S=60.0
_letztes_einfuegen=None

def _zeichen_aus_letztem_diktat(zielfenster,jetzt=None):
    import time
    if _letztes_einfuegen is None: return None
    zeit,zeichen,ziel=_letztes_einfuegen
    jetzt=time.monotonic() if jetzt is None else jetzt
    if ziel!=zielfenster or not (0<=jetzt-zeit<=LETZTES_DIKTAT_S): return None
    return zeichen

def _merke_einfuegen(text,zielfenster):
    global _letztes_einfuegen
    import time
    _letztes_einfuegen=(time.monotonic(),text[-1],zielfenster) if text else None

def einfuegen(text,zielfenster):
    global abstand_grund
    if not text: return 'LEER'
    davor=_zeichen_vor_cursor(zielfenster)
    if davor is not None:
        abstand_grund='gelesen'
    else:
        davor=_zeichen_aus_letztem_diktat(zielfenster)
        abstand_grund='nicht_lesbar' if davor is None else 'letztes_diktat'
    text=mit_abstand(text,davor)
    ergebnis=_einfuegen_roh(text,zielfenster)
    if ergebnis=='OK': _merke_einfuegen(text,zielfenster)
    return ergebnis

def _einfuegen_roh(text,zielfenster):
    if not _wayland():
        for paket in ('xclip','xdotool'):
            if not shutil.which(paket):
                print(f'Das Paket {paket} fehlt. Bitte {paket} über die Paketverwaltung installieren und das Einfügen erneut versuchen.',file=sys.stderr)
                return 'WERKZEUG_FEHLT'
    try: sicherung=zwischenablage_sichern()
    except Exception: sicherung=None  # z. B. Bild statt Text: dann nicht anfassen
    if not zwischenablage_schreiben(text): return 'ZWISCHENABLAGE_BLOCKIERT'
    if not fenster_lebt(zielfenster): return 'ZIEL_WEG'
    if not hole_fenster_nach_vorn(zielfenster): return 'FOKUS_VERWEIGERT'
    try:
        if _wayland():
            ueber_uinput=False
            if os.access('/dev/uinput',os.W_OK):
                try:
                    _uinput_strg_v(); ueber_uinput=True
                except Exception as fehler:
                    print(f'Virtuelle Tastatur gescheitert ({type(fehler).__name__}).',file=sys.stderr)
            umschalt=mit_umschalt()
            if ueber_uinput:
                pass
            elif shutil.which('wtype') and _wtype(umschalt):
                pass
            elif shutil.which('ydotool'):
                _run(['ydotool','key','29:1',*(['42:1'] if umschalt else []),'47:1','47:0',
                      *(['42:0'] if umschalt else []),'29:0'])
            else:
                raise OSError('Kein Wayland-Eingabewerkzeug')
        else:
            combo='ctrl+shift+v' if ist_terminal(fensterklasse(zielfenster),'') else 'ctrl+v'
            _run(['xdotool','key','--clearmodifiers',combo])
        _zwischenablage_zurueck(sicherung,text)
        return 'OK'
    except (OSError,subprocess.SubprocessError,ImportError):
        print('Text liegt in der Zwischenablage. Bitte mit Strg+V einfügen; unter Wayland hilft packaging/linux/rechte-einfuegen.sh (siehe docs/linux.md).',file=sys.stderr)
        return 'TASTENDRUCK_FEHLGESCHLAGEN'

ZURUECK_NACH_S=0.5

def _zwischenablage_zurueck(sicherung,text):
    """Stellt nach dem Einfügen wieder her, was vorher in der Zwischenablage lag (README).

    Das Zielprogramm liest die Zwischenablage nach dem Tastendruck selbst; deshalb erst nach
    einer kurzen Pause und nur, wenn inzwischen niemand anderes etwas hineinkopiert hat.
    """
    import time
    time.sleep(ZURUECK_NACH_S)
    if sicherung is None: return
    unser=hashlib.sha256(text.encode()).hexdigest()
    try:
        if sicherung: zwischenablage_zuruecksetzen(sicherung,nur_wenn_stand=unser)
        else: zwischenablage_leeren(nur_wenn_stand=unser)
    except Exception:
        pass

def mit_umschalt():
    """Unter Wayland ist das Zielprogramm nicht erkennbar; Terminals brauchen Strg+Umschalt+V."""
    return os.environ.get('LOCALSTENO_EINFUEGEN','').strip().lower()=='terminal'

def _wtype(umschalt):
    """wtype geht nur mit dem Protokoll virtual-keyboard (Sway, Hyprland), nicht unter GNOME."""
    um=(['-M','shift'],['-m','shift']) if umschalt else ([],[])
    try:
        _run(['wtype','-M','ctrl',*um[0],'-k','v',*um[1],'-m','ctrl'])
        return True
    except (OSError,subprocess.SubprocessError):
        return False

_uinput_geraet=None
def _uinput_strg_v():
    global _uinput_geraet
    import time
    from evdev import UInput, ecodes as e
    if _uinput_geraet is None:
        _uinput_geraet=UInput({e.EV_KEY:list(range(1,249))},name='LocalSteno Diktat Einfuegen')
        time.sleep(0.5)
    u=_uinput_geraet
    um=[e.KEY_LEFTSHIFT] if mit_umschalt() else []
    folge=[(e.KEY_LEFTCTRL,1),*[(k,1) for k in um],(e.KEY_V,1),(e.KEY_V,0),*[(k,0) for k in um],(e.KEY_LEFTCTRL,0)]
    for code,wert in folge:
        u.write(e.EV_KEY,code,wert); u.syn(); time.sleep(0.01)

class Linux:
    def binde(self,name,namensraum): return globals()[name]
    def modul(self): return sys.modules[__name__]
