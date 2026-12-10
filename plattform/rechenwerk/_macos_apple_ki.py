"""Ruft das Hilfsprogramm für Apple Intelligence auf."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

QUELLE = Path(__file__).with_name('apple_ki.swift')
ZIEL_MACOS = '26.0'

_status = None


def programm():
    basis = getattr(sys, '_MEIPASS', None)
    if basis:
        p = Path(basis) / 'apple_ki' / 'apple-ki'
        return p if p.is_file() else None
    if not QUELLE.is_file():
        return None
    kennung = hashlib.sha256(QUELLE.read_bytes()).hexdigest()[:12]
    ziel = Path.home() / 'Library' / 'Caches' / 'LocalSteno' / 'apple-ki' / ('apple-ki-' + kennung)
    if ziel.is_file():
        return ziel
    swiftc = shutil.which('swiftc')
    if not swiftc:
        return None
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_name(ziel.name + '.tmp')
    try:
        r = subprocess.run([swiftc, '-O', '-target', 'arm64-apple-macos' + ZIEL_MACOS,
                            '-o', str(tmp), str(QUELLE)],
                           capture_output=True, timeout=300)
    except Exception:
        return None
    if r.returncode != 0 or not tmp.is_file():
        return None
    tmp.replace(ziel)
    return ziel


def status():
    global _status
    if _status is not None:
        return _status
    p = programm()
    if p is None:
        return {'verfuegbar': False, 'kontext': 0,
                'grund': 'Hilfsprogramm für Apple Intelligence fehlt.'}
    try:
        r = subprocess.run([str(p), '--status'], capture_output=True, text=True, timeout=30)
        s = json.loads(r.stdout or '{}')
    except Exception as e:
        return {'verfuegbar': False, 'kontext': 0, 'grund': str(e)}
    if s.get('verfuegbar'):
        _status = s
    return s


def erzeugen(prompt, max_tokens, timeout):
    p = programm()
    if p is None:
        return {'fehler': 'nicht_verfuegbar',
                'meldung': 'Hilfsprogramm für Apple Intelligence fehlt.'}
    r = subprocess.run([str(p)], input=json.dumps({'prompt': prompt, 'max_tokens': int(max_tokens)}),
                       capture_output=True, text=True, timeout=timeout)
    try:
        return json.loads(r.stdout or '{}')
    except ValueError:
        return {'fehler': 'sonst', 'meldung': (r.stderr or r.stdout or '').strip()[:300]}
