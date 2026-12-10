"""Start und Autostart unter Linux."""
import os
from pathlib import Path
import sys

APP_ID = 'io.github.localsteno.Transkription'
DIKTAT_APP_ID = 'io.github.localsteno.Diktat'
APP_NAME = 'Live-Transkription'
_locks = []

class Linux:
    def binde(self, name, namensraum):
        return globals()[name]
    def modul(self):
        return sys.modules[__name__]

def autostart_ordner():
    from plattform.pfade.linux import Linux
    return str(Path(Linux().appdata())/'autostart')

def _autostart_datei():
    return Path(autostart_ordner())/(DIKTAT_APP_ID + '.desktop')

def autostart_aktiv():
    return _autostart_datei().is_file()

def autostart_setzen(an):
    ziel = _autostart_datei()
    if an:
        starter = Path(__file__).resolve().parents[2]/'packaging/linux/start.sh'
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(desktop_text(starter, 'Diktat', '--diktat', DIKTAT_APP_ID), encoding='utf-8')
    else:
        ziel.unlink(missing_ok=True)
    return ziel.is_file()

def desktop_text(starter, name=APP_NAME, argument='', kennung=None):
    pfad = str(starter)
    for alt, neu in [('\\','\\\\'), ('"','\\"'), ('`','\\`'), ('$','\\$'), ('%','%%')]:
        pfad = pfad.replace(alt, neu)
    return f'[Desktop Entry]\nType=Application\nName={name}\nComment=Record speech and turn it into text\nComment[de]=Sprache aufnehmen und in Text umwandeln\nExec="{pfad}" {argument}\nIcon=audio-input-microphone\nTerminal=false\nCategories=AudioVideo;Audio;Utility;\nStartupNotify=false\n' + (f'StartupWMClass={kennung}\n' if kennung else '')

def einzige_instanz(name=None):
    import fcntl
    from plattform.pfade.linux import Linux
    runtime = Path(os.environ.get('XDG_RUNTIME_DIR') or Linux().cache())
    runtime.mkdir(parents=True, exist_ok=True)
    import hashlib
    path = runtime/('localsteno-'+hashlib.sha256(str(name or 'diktat').encode()).hexdigest()[:16]+'.lock')
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return False
    _locks.append(fd)
    return True

def interpreter_in(venv_ordner, gui=True):
    return str(Path(venv_ordner)/'bin/python')

def venv_startbar(venv_ordner):
    return (Path(venv_ordner)/'pyvenv.cfg').is_file() and os.access(interpreter_in(venv_ordner), os.X_OK)

def programmeintraege_schreiben(projekt, datenordner):
    """Legt die beiden Einträge im Anwendungsmenü an und gibt ihre Pfade zurück."""
    ordner = Path(datenordner)/'applications'
    ordner.mkdir(parents=True, exist_ok=True)
    starter = Path(projekt)/'packaging/linux/start.sh'
    ziele = []
    for kennung, name, argument in ((APP_ID, APP_NAME, ''), (DIKTAT_APP_ID, 'Diktat', '--diktat')):
        ziel = ordner/(kennung + '.desktop')
        ziel.write_text(desktop_text(starter, name, argument, kennung), encoding='utf-8')
        ziele.append(ziel)
    return ziele

def _meldung(text, titel=APP_NAME):
    try:
        import sprache
        text, titel = sprache.tr(text), sprache.tr(titel)
    except Exception:
        pass
    print(f'{titel}: {text}', file=sys.stderr)

def _keine_venv(projektordner, gui=True):
    _meldung('Bitte packaging/linux/installieren.sh ausführen.')
    return False

def in_venv_neustarten(gui=True):
    if os.environ.get('TRANSKRIPT_STARTWEICHE') == '1':
        return
    from plattform.pfade.linux import Linux
    venv = Path(Linux().localappdata())/'LocalSteno/venv'
    if Path(sys.prefix).resolve() == venv.resolve():
        return
    if not venv_startbar(venv):
        raise RuntimeError('Linux-Umgebung fehlt. Bitte packaging/linux/installieren.sh ausführen.')
    env = dict(os.environ, TRANSKRIPT_STARTWEICHE='1')
    os.execve(interpreter_in(venv), [interpreter_in(venv), *sys.argv], env)

def ollama_programm():
    import shutil
    return shutil.which('ollama')

def ollama_startumgebung():
    return os.environ.copy()

def ollama_bereitmachen(url=None, wartesekunden=None, on_status=None):
    if on_status:
        on_status('Ollama bei Bedarf als Benutzerdienst starten.')
    return False

def dpi_vorbereiten(): pass
def app_id_setzen(kennung=APP_ID):
    """Wayland-app_id setzen, damit GNOME das Fenster dem Menüeintrag (Symbol, Name) zuordnet."""
    try:
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.setDesktopFileName(kennung)
    except Exception:
        pass
def fenster_startidentitaet(win): pass
def fenster_identitaet_setzen(*args, **kwargs): pass
def fenster_identitaet_lesen(*args): return {}
def lnk_appid_setzen(*args): return False
def lnk_appid_lesen(*args): return None
def desktop_verknuepfung(): return None
def relaunch_befehl(basis=None):
    return str(Path(__file__).resolve().parents[2]/'packaging/linux/start.sh')
def icon_resource(basis=None): return 'audio-input-microphone'
