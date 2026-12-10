"""Start und Autostart unter macOS."""
import os
import sys
from pathlib import Path

APP_ID = 'io.github.localsteno.diktat'
APP_NAME = 'Live-Transkription'
PLIST_NAME = 'io.github.localsteno.diktat.plist'
LEGACY_PLIST_NAME = 'io.github.localsteno.transkription.plist'
_locks = []


class Macos:
    def binde(self, name, namensraum):
        return globals()[name]

    def modul(self):
        return sys.modules[__name__]


def _xml(wert):
    return (str(wert).replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;').replace("'", '&apos;'))


def _plist_text(programm):
    zeilen = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">',
        '<plist version="1.0">',
        '<dict>',
        '    <key>Label</key>',
        '    <string>' + _xml(_autostart_kennung(programm)) + '</string>',
        '    <key>ProgramArguments</key>',
        '    <array>',
    ]
    for teil in programm:
        zeilen.append('        <string>' + _xml(teil) + '</string>')
    zeilen += [
        '    </array>',
        '    <key>RunAtLoad</key>',
        '    <true/>',
        '</dict>',
        '</plist>',
    ]
    return '\n'.join(zeilen) + '\n'


def _diktat_programm():
    if getattr(sys, 'frozen', False):
        return [sys.executable]
    basis = Path(__file__).resolve().parents[2]
    app = (basis / 'packaging' / 'macos' / 'dist' / 'Diktat.app'
           / 'Contents' / 'MacOS' / 'Diktat')
    if app.is_file():
        return [str(app)]
    venv = (Path(_heim_pfad()) / 'LocalSteno' / 'venv'
            / 'bin' / 'python')
    return [str(venv), str(basis / 'diktat' / 'diktat.py')]


def _home():
    heim = os.environ.get('HOME')
    return heim if heim and os.path.isabs(heim) else str(Path.home())


def _heim_pfad():
    from plattform.pfade.macos import Macos
    return Macos().localappdata() or str(Path.home())


def autostart_ordner():
    return str(Path(_home()) / 'Library' / 'LaunchAgents')


def _autostart_datei():
    return Path(autostart_ordner()) / (_autostart_kennung() + '.plist')


def _autostart_kennung(programm=None):
    programm = _diktat_programm() if programm is None else programm
    if Path(programm[0]).stem.casefold() == 'transkription':
        return 'io.github.localsteno.transkription'
    return APP_ID


def autostart_aktiv():
    return (_autostart_datei().is_file()
            or (Path(autostart_ordner()) / LEGACY_PLIST_NAME).is_file())


def autostart_setzen(an):
    ziel = _autostart_datei()
    legacy = Path(autostart_ordner()) / LEGACY_PLIST_NAME
    if an:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(_plist_text(_diktat_programm()), encoding='utf-8')
    if not an or legacy != ziel:
        try:
            legacy.unlink()
        except FileNotFoundError:
            pass
    if not an and ziel != legacy:
        try:
            ziel.unlink()
        except FileNotFoundError:
            pass
    return ziel.is_file()


def einzige_instanz(name=None):
    import fcntl
    import hashlib
    basis = Path(_heim_pfad()) / 'LocalSteno'
    try:
        basis.mkdir(parents=True, exist_ok=True)
    except OSError:
        return True
    schluessel = hashlib.sha256((name or 'diktat').encode('utf-8')).hexdigest()[:16]
    pfad = basis / ('localsteno-' + schluessel + '.lock')
    try:
        fd = os.open(str(pfad), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return False
        _locks.append(fd)
        return True
    except OSError:
        return True


def interpreter_in(venv_ordner, gui=True):
    return str(Path(venv_ordner) / 'bin' / 'python')


def venv_startbar(venv_ordner):
    return ((Path(venv_ordner) / 'pyvenv.cfg').is_file()
            and os.access(interpreter_in(venv_ordner), os.X_OK))


def _meldung(text, titel=APP_NAME):
    try:
        import sprache
        text, titel = sprache.tr(text), sprache.tr(titel)
    except Exception:
        pass
    print(titel + ': ' + text, file=sys.stderr)
    import subprocess
    def literal(wert):
        return '"' + str(wert).replace('\\', '\\\\').replace('"', '\\"') + '"'
    script = 'display alert ' + literal(titel) + ' message ' + literal(text) + ' as critical'
    try:
        subprocess.run(['/usr/bin/osascript', '-e', script],
                       capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        pass


def _keine_venv(projektordner, gui=True):
    text = 'Die Arbeitsumgebung fehlt. Bitte packaging/macos/installieren.sh ausführen.'
    if gui:
        _meldung(text, 'Diktat' if Path(sys.argv[0]).stem.casefold() == 'diktat' else APP_NAME)
    else:
        print(text, file=sys.stderr)
    return False


def in_venv_neustarten(gui=True):
    if getattr(sys, 'frozen', False):
        return
    if os.environ.get('TRANSKRIPT_STARTWEICHE') == '1':
        return
    venv = Path(_heim_pfad()) / 'LocalSteno' / 'venv'
    if Path(sys.prefix).resolve() == venv.resolve():
        return
    if not venv_startbar(venv):
        _keine_venv(Path(__file__).resolve().parents[2], gui=gui)
        raise SystemExit(1)
    umgebung = dict(os.environ, TRANSKRIPT_STARTWEICHE='1')
    os.execve(interpreter_in(venv), [interpreter_in(venv), *sys.argv], umgebung)


def ollama_programm():
    import shutil
    return shutil.which('ollama')


def ollama_startumgebung():
    return os.environ.copy()


def ollama_bereitmachen(url=None, wartesekunden=None, on_status=None):
    if on_status:
        on_status('Für die KI-Zusammenfassung wird der Ollama-Dienst benötigt; '
                  'er wird hier nicht automatisch gestartet.')
    return False


def dpi_vorbereiten():
    pass


def app_id_setzen():
    pass


def fenster_startidentitaet(win):
    pass


def fenster_identitaet_setzen(*args, **kwargs):
    pass


def fenster_identitaet_lesen(*args):
    return {}


def lnk_appid_setzen(*args):
    return False


def lnk_appid_lesen(*args):
    return None


def desktop_verknuepfung():
    return None


def relaunch_befehl(basis=None):
    return ' '.join(_diktat_programm())


def icon_resource(basis=None):
    return None
