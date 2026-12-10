"""Ton: aufnahmepegel unter Linux."""
import json
import re
import shutil
import subprocess

SOLL_PEGEL = 100
MINDEST_PEGEL = 80
TON_SCHWELLE = 1e-3
ZEITGRENZE_S = 3


def _pactl(*argumente):
    if not shutil.which('pactl'):
        return None
    try:
        r = subprocess.run(['pactl', *argumente], capture_output=True, text=True,
                           timeout=ZEITGRENZE_S)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _prozent(volume):
    werte = []
    if isinstance(volume, dict):
        for kanal in volume.values():
            m = re.search(r'(\d+)\s*%', str((kanal or {}).get('value_percent', '')))
            if m:
                werte.append(int(m.group(1)))
    else:
        werte = [int(x) for x in re.findall(r'/\s*(\d+)%', str(volume or ''))]
    return sum(werte) / len(werte) if werte else None


def _quellen():
    roh = _pactl('-f', 'json', 'list', 'sources')
    if not roh:
        return []
    try:
        daten = json.loads(roh)
    except ValueError:
        return []
    ergebnis = []
    for q in daten if isinstance(daten, list) else []:
        name = str(q.get('name') or '')
        if not name or name.endswith('.monitor') or q.get('monitor_of_sink') not in (None, '', 'n/a'):
            continue
        ergebnis.append((name, str(q.get('description') or ''), _prozent(q.get('volume'))))
    return ergebnis


def _namen_passen(a, b):
    a, b = (a or '').strip().lower(), (b or '').strip().lower()
    if not a or not b:
        return False
    if a == b:
        return True
    kurz, lang = (a, b) if len(a) <= len(b) else (b, a)
    return len(kurz) >= 5 and kurz in lang


def passenden_endpunkt(geraetename):
    if geraetename:
        quellen = _quellen()
        gesucht = geraetename.strip().lower()
        for name, beschreibung, _p in quellen:
            if gesucht in (beschreibung.strip().lower(), name.strip().lower()):
                return name
        for name, beschreibung, _p in quellen:
            if _namen_passen(beschreibung, geraetename) or _namen_passen(name, geraetename):
                return name
        return None
    return '@DEFAULT_SOURCE@'


def aufnahmegeraete():
    return [beschreibung or name for name, beschreibung, _p in _quellen()]


def pegel_lesen(geraetename=None):
    quelle = passenden_endpunkt(geraetename)
    if quelle is None:
        return None
    roh = _pactl('get-source-volume', quelle)
    return _prozent(roh) if roh else None


def pegel_setzen(geraetename, prozent):
    quelle = passenden_endpunkt(geraetename)
    if quelle is None:
        return False
    return _pactl('set-source-volume', quelle, '%d%%' % int(round(prozent))) is not None


def pegel_pruefen(geraetename, korrigieren=False, soll=SOLL_PEGEL, mindest=MINDEST_PEGEL):
    vorher = pegel_lesen(geraetename)
    if vorher is None:
        return ('unbekannt', 'Aufnahmepegel nicht lesbar', None, None)
    if vorher >= mindest:
        return ('ok', 'Aufnahmepegel %.0f %%' % vorher, vorher, vorher)
    if not korrigieren:
        return ('zu_leise', 'Aufnahmepegel nur %.0f %% (empfohlen %.0f %%) -- Mikrofon wird zu '
                'leise aufgenommen' % (vorher, soll), vorher, vorher)
    if pegel_setzen(geraetename, soll):
        nachher = pegel_lesen(geraetename)
        if nachher is not None and nachher >= mindest:
            return ('korrigiert', 'Aufnahmepegel %.0f %% -> %.0f %% angehoben' % (vorher, nachher),
                    vorher, nachher)
        return ('zu_leise', 'Aufnahmepegel %.0f %% -- Anheben blieb wirkungslos' % vorher,
                vorher, nachher)
    return ('zu_leise', 'Aufnahmepegel nur %.0f %% -- Anheben nicht moeglich' % vorher,
            vorher, vorher)


def wiedergabe_spitzen():
    return []


def tongeraet_neben(aktuelles_geraet, proben=None, schwelle=TON_SCHWELLE):
    return None
