"""Optionale Sprechertrennung nach dem Gespräch unter macOS über den Helfer `diar_stdin`.

Gleiche Schnittstelle wie der Windows- und Linux-Helfer (`nemotron_session`):
AudioBuffer, run_helper -> {'ok', 'segments', 'audit'}, assign_labels, apply_labels.
Kein NeMo; der Unterprozess ist `diar_stdin --modus offline` (FluidAudio Apache-2.0
@ ee78635 mit lokalen VBx-Offline-Gewichten, CC-BY-4.0, harter Offline-Modus).
Der Ton geht ausschließlich über stdin (Arbeitsspeicher, int16 16 kHz mono), das
Ergebnis kommt über stdout; es entsteht keine Ton- oder Ergebnisdatei.
"""
from pathlib import Path as _Pfad
_REPO_WURZEL = _Pfad(__file__).resolve().parents[2]
__file__ = str(_REPO_WURZEL / "nemotron_session.py")
import json
import math
import os
import re
import subprocess
import sys
import threading
import time

RATE = 16000
MAX_SAMPLES = 4 * 60 * 60 * RATE
TIMEOUT = 600
CREATE_NO_WINDOW = 0x08000000
UNASSIGNED_SUFFIX = " (nicht zugeordnet)"

_HELFER = 'diar_stdin'
_MODELL_TEILE = (
    'Segmentation.mlmodelc',
    'Embedding.mlmodelc',
    'FBank.mlmodelc',
    'PldaRho.mlmodelc',
    'plda-parameters.json',
    'xvector-transform.json',
)
_REVISIONSDATEI = '.fluidaudio-revision'


def _app_support():
    """Lesender Pfad auf den Benutzer-Datenordner (legt keine Ordner an)."""
    wunsch = os.environ.get('LOCALSTENO_DATEN', '')
    if wunsch and os.path.isabs(wunsch):
        return wunsch
    return os.path.join(os.path.expanduser('~'), 'Library', 'Application Support', 'LocalSteno')


def _helfer_kandidaten():
    """Suchorte: Umgebungsvariable, App-Bündel, lokales Bauverzeichnis, Datenordner."""
    orte = []
    vorgabe = os.environ.get('TRANSKRIPT_DIAR_STDIN')
    if vorgabe:
        orte.append(vorgabe)
    if getattr(sys, '_MEIPASS', None):
        orte.append(os.path.join(sys._MEIPASS, 'diar', _HELFER))
    orte.append(os.path.join(str(_REPO_WURZEL), 'packaging', 'macos', 'diar', _HELFER))
    orte.append(os.path.join(_app_support(), 'diar', _HELFER))
    return orte


def _modell_kandidaten():
    orte = []
    vorgabe = os.environ.get('TRANSKRIPT_DIAR_MODELLE')
    if vorgabe:
        orte.append(vorgabe)
    if getattr(sys, '_MEIPASS', None):
        orte.append(os.path.join(sys._MEIPASS, 'diar_modelle'))
    orte.append(os.path.join(str(_REPO_WURZEL), 'packaging', 'macos', 'diar', 'modelle'))
    orte.append(os.path.join(_app_support(), 'diar_modelle'))
    return orte


def diar_programm():
    """Voller Pfad eines ausführbaren `diar_stdin` oder None."""
    for pfad in _helfer_kandidaten():
        if os.path.isfile(pfad) and os.access(pfad, os.X_OK):
            return pfad
    return None


def diar_modelle():
    """Modellwurzel (enthält speaker-diarization/) oder None, wenn unvollständig."""
    for wurzel in _modell_kandidaten():
        ordner = os.path.join(wurzel, 'speaker-diarization')
        if (all(os.path.exists(os.path.join(ordner, t)) for t in _MODELL_TEILE)
                and os.path.isfile(os.path.join(ordner, _REVISIONSDATEI))):
            return wurzel
    return None


def nemotron_paths():
    """(Helfer, Modellwurzel); leere Zeichenkette, wo etwas fehlt."""
    return diar_programm() or '', diar_modelle() or ''


def nemotron_available():
    """Verfügbar, sobald ausführbarer Helfer und vollständige VBx-Modelle lokal vorliegen."""
    programm, modelle = nemotron_paths()
    return bool(programm and modelle)


class AudioBuffer:
    def __init__(self, max_samples=MAX_SAMPLES):
        self.max_samples = max_samples
        self.pcm = bytearray()
        self.entries = []
        self.overflow = False
        self.closed = False
        self.lock = threading.Lock()

    def append(self, line_index, timestamp, audio):
        with self.lock:
            if self.closed or self.overflow:
                return False
            gap = RATE // 2 if self.entries else 0
            start = len(self.pcm) // 2 + gap
            end = start + len(audio)
            if end > self.max_samples:
                self.overflow = True
                self.pcm.clear()
                self.entries.clear()
                return False
            self.pcm.extend(b'\0' * (gap * 2))
            self.pcm.extend(audio.astype('<i2', copy=False).tobytes())
            self.entries.append((line_index, timestamp, start, end))
            return True

    def take(self):
        with self.lock:
            self.closed = True
            pcm, entries = self.pcm, self.entries
            self.pcm, self.entries = bytearray(), []
            return pcm, entries

    def clear(self):
        with self.lock:
            self.closed = True
            self.pcm.clear()
            self.entries.clear()


def _diar_segmente(daten):
    """diar_stdin-JSON defensiv zu [[start, end, sprecher], ...] umformen."""
    if isinstance(daten, dict):
        daten = daten.get('segments')
    if not isinstance(daten, list):
        return []
    out = []
    for s in daten:
        if not isinstance(s, dict):
            continue
        start = s.get('startTimeSeconds', s.get('start', 0.0))
        end = s.get('endTimeSeconds', s.get('end', 0.0))
        sprecher = s.get('speakerId', s.get('speaker', s.get('label', 'S1')))
        out.append([float(start), float(end), str(sprecher)])
    return out


def _diar_hinweis():
    return ('Die Sprechertrennung nach dem Termin ist nicht verfügbar; die '
            'Aufnahme läuft weiter. Es fehlt der Helfer „diar_stdin“ oder sein Modell.')


def _letzte_json_zeile(text):
    for zeile in reversed(text.splitlines()):
        zeile = zeile.strip()
        if zeile.startswith('{'):
            return json.loads(zeile)
    raise ValueError('keine Ergebniszeile von diar_stdin')


def run_helper(pcm, cancel, timeout=TIMEOUT, on_hinweis=None):
    """PCM int16 (RAM) -> stdin von `diar_stdin` -> stdout-JSON -> Sprechersegmente.

    Kein Tempfile, keine WAV-/JSON-Datei. Bei Abbruch, Zeitdeckel oder Fehler
    wird der Helfer beendet und eine Ausnahme geworfen; der Aufrufer behält
    dann die Live-Zuordnung.
    """
    if not nemotron_available():
        text = _diar_hinweis()
        if on_hinweis:
            on_hinweis(text)
        else:
            from plattform._macos_hinweise import melden
            melden(text)
        raise RuntimeError(text)
    if cancel.is_set():
        raise InterruptedError('abgebrochen')
    programm, modelle = nemotron_paths()
    daten = memoryview(pcm)
    befehl = [programm, '--modus', 'offline', '--format', 's16', '--sprecher', '0',
              '--modelle', modelle]
    env = os.environ.copy()
    env['HF_HUB_OFFLINE'] = '1'
    env['HF_HUB_DISABLE_TELEMETRY'] = '1'
    proc = None
    faeden = []
    ausgabe, fehler = [], []
    try:
        proc = subprocess.Popen(
            befehl,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            close_fds=True,
        )

        def schreiben():
            try:
                proc.stdin.write(daten)
            except (BrokenPipeError, OSError, ValueError):
                pass
            finally:
                try:
                    proc.stdin.close()
                except (BrokenPipeError, OSError, ValueError):
                    pass

        def lesen(strom, ziel):
            try:
                ziel.append(strom.read())
            except (OSError, ValueError):
                pass

        faeden = [
            threading.Thread(target=schreiben, daemon=True),
            threading.Thread(target=lesen, args=(proc.stdout, ausgabe), daemon=True),
            threading.Thread(target=lesen, args=(proc.stderr, fehler), daemon=True),
        ]
        for f in faeden:
            f.start()
        started = time.monotonic()
        while proc.poll() is None:
            if cancel.is_set():
                raise InterruptedError('abgebrochen')
            if time.monotonic() - started >= timeout:
                raise TimeoutError('Zeitdeckel erreicht')
            time.sleep(0.05)
        for f in faeden[1:]:
            f.join(timeout=5)
        if proc.returncode != 0:
            raise RuntimeError('diar_stdin fehlgeschlagen (rc=%s)' % proc.returncode)
        ergebnis = _letzte_json_zeile(b''.join(ausgabe).decode('utf-8', 'replace'))
        segmente = _diar_segmente(ergebnis)
        if not segmente:
            raise ValueError('keine Sprechersegmente')
        return {'ok': True, 'segments': segmente, 'audit': []}
    finally:
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        for f in faeden:
            f.join(timeout=5)
        if proc is not None:
            for strom in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    strom.close()
                except (OSError, ValueError):
                    pass
        try:
            daten.release()
        except BufferError:
            pass


def assign_labels(entries, segments, prefix='Gegenüber'):
    if not isinstance(segments, list) or not segments:
        raise ValueError('keine Sprechersegmente')
    parsed = []
    for seg in segments:
        if not isinstance(seg, (list, tuple)) or len(seg) != 3:
            raise ValueError('ungueltiges Sprechersegment')
        start, end, speaker = seg
        if (isinstance(start, bool) or isinstance(end, bool)
                or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
                or not math.isfinite(start) or not math.isfinite(end)
                or start < 0 or end <= start or not isinstance(speaker, str) or not speaker):
            raise ValueError('ungueltiges Sprechersegment')
        parsed.append((start, end, speaker))
    distinct = {speaker for _, _, speaker in parsed}
    sole = next(iter(distinct)) if len(distinct) == 1 else None
    anchored = any(min(end / RATE, b) > max(start / RATE, a)
                   for _, _, start, end in entries for a, b, _ in parsed)
    if not anchored:
        raise ValueError('keine verankerte Sprecherzuordnung')
    speakers, order = {}, []
    for index, _, start, end in entries:
        weights = {}
        for a, b, speaker in parsed:
            overlap = max(0., min(end / RATE, b) - max(start / RATE, a))
            if overlap:
                weights[speaker] = weights.get(speaker, 0.) + overlap
        if not weights and sole is not None and anchored:
            weights[sole] = 0.
        ranking = sorted(weights.items(), key=lambda item: -item[1])
        if not ranking:
            speakers[index] = None
            continue
        if len(ranking) > 1 and abs(ranking[0][1] - ranking[1][1]) < 1e-7:
            raise ValueError('keine eindeutige Sprecherzuordnung')
        speaker = ranking[0][0]
        speakers[index] = speaker
        if speaker not in order:
            order.append(speaker)
    if len(order) > 26:
        raise ValueError('zu viele Sprecher')
    labels = {speaker: (prefix if len(order) == 1 else prefix + ' ' + chr(65 + i))
              for i, speaker in enumerate(order)}
    labels[None] = prefix + UNASSIGNED_SUFFIX
    return {index: labels[speaker] for index, speaker in speakers.items()}


def unassigned_note(count):
    if not count:
        return ''
    noun = 'Äußerung' if count == 1 else 'Äußerungen'
    return f' {count} {noun} ohne sichere Sprecherzuordnung.'


def rewrite_protocol(text, old_lines, labels):
    pattern = re.compile(r'^(\[\d{2}:\d{2}:\d{2}\] \*\*)([^\r\n]*?)(:\*\* )(.*?)(\r?\n)?$')
    source = text.splitlines(keepends=True)
    index, changed = 0, set()
    for i, line in enumerate(source):
        match = pattern.match(line)
        if not match:
            mark = re.match(r'^(\[\d{2}:\d{2}:\d{2}\] \*\*)(.*?)(\*\*)(\r?\n)?$', line)
            if mark:
                if index >= len(old_lines):
                    raise ValueError('Protokoll passt nicht zu den Aeusserungen')
                clock, old_label, content = old_lines[index]
                if content or mark.group(1) != '[' + clock + '] **' or mark.group(2) != old_label:
                    raise ValueError('Protokollmarke passt nicht zu den Aeusserungen')
                index += 1
            continue
        if index >= len(old_lines):
            raise ValueError('Protokoll passt nicht zu den Aeusserungen')
        clock, old_label, content = old_lines[index]
        if match.group(1) != '[' + clock + '] **' or match.group(2) != old_label or match.group(4) != content:
            raise ValueError('Protokoll passt nicht zu den Aeusserungen')
        if index in labels:
            source[i] = match.group(1) + labels[index] + match.group(3) + content + (match.group(5) or '')
            changed.add(index)
        index += 1
    if (changed != set(labels)) or index != len(old_lines):
        raise ValueError('Aeusserung im Protokoll fehlt')
    return ''.join(source)


def expand_diagnosis(text):
    source = text.splitlines(keepends=True)
    if not source:
        raise ValueError('Diagnose leer')
    columns = source[0].rstrip('\r\n').split('\t')
    ei, di = [columns.index(k) for k in ('ergebnis', 'diar_label')]
    original_columns = len(columns)
    had_online_label = 'diar_label_online' in columns
    had_online_result = 'ergebnis_online' in columns
    for name in ('diar_label_online', 'ergebnis_online', 'lieferluecke_s'):
        if name not in columns:
            columns.append(name)
    oi, oe = [columns.index(k) for k in ('diar_label_online', 'ergebnis_online')]
    newline = source[0][len(source[0].rstrip('\r\n')):]
    source[0] = '\t'.join(columns) + newline
    for i in range(1, len(source)):
        raw = source[i]
        row = raw.rstrip('\r\n').split('\t')
        if len(row) != original_columns:
            raise ValueError('ungueltige Diagnosezeile')
        row += [''] * (len(columns) - len(row))
        if not had_online_label:
            row[oi] = row[di]
        if not had_online_result:
            row[oe] = row[ei]
        source[i] = '\t'.join(row) + raw[len(raw.rstrip('\r\n')):]
    return ''.join(source)


def rewrite_diagnosis(text, entries, labels, prefix='Gegenüber'):
    source = expand_diagnosis(text).splitlines(keepends=True)
    columns = source[0].rstrip('\r\n').split('\t')
    ti, ei, di, ci = [columns.index(k) for k in ('unixzeit', 'ergebnis', 'diar_label', 'kanal')]
    todo = {}
    for index, ts, _, _ in entries:
        todo.setdefault(f'{ts:.3f}', []).append(labels[index])
    for i in range(1, len(source)):
        raw = source[i]
        row = raw.rstrip('\r\n').split('\t')
        if row[ei].startswith(prefix) and row[ci] == prefix and todo.get(row[ti]):
            label = todo[row[ti]].pop(0)
            row[ei] = label
            row[di] = label[len(prefix):].strip()
            source[i] = '\t'.join(row) + raw[len(raw.rstrip('\r\n')):]
    if any(todo.values()):
        raise ValueError('Aeusserung in Diagnose fehlt')
    return ''.join(source)


def write_text_transaction(changes):
    from contextlib import ExitStack
    prepared = [(path, text.encode("utf-8")) for path, text in changes]
    names = [os.path.normcase(os.path.abspath(os.fspath(path))) for path, _ in prepared]
    if len(names) != len(set(names)):
        raise ValueError("Doppelter Dateibezug in der Protokollaenderung")
    opened = []
    modified = set()
    try:
        with ExitStack() as resources:
            for path, encoded in prepared:
                f = resources.enter_context(open(path, "r+b"))
                original = f.read()
                opened.append((path, f, original, encoded))
            for path, f, _, encoded in opened:
                modified.add(os.fspath(path))
                f.seek(0)
                f.write(encoded)
                f.truncate()
                f.flush()
    except BaseException as original_error:
        rollback_errors = []
        for path, _, original, _ in opened:
            if os.fspath(path) not in modified:
                continue
            try:
                with open(path, "r+b") as restore:
                    restore.seek(0)
                    restore.write(original)
                    restore.truncate()
                    restore.flush()
            except BaseException as exc:
                rollback_errors.append(exc)
        if rollback_errors:
            error = RuntimeError("Protokolldateien konnten nicht vollstaendig wiederhergestellt werden: "
                                 + str(len(rollback_errors)) + " Fehler")
            error.rollback_errors = tuple(rollback_errors)
            raise error from original_error
        raise


def apply_labels(session, entries, labels, notice):
    old = list(session.lines)
    if any(i < 0 or i >= len(old) for i in labels):
        raise ValueError('Aeusserungsbezug ungueltig')
    changes = []
    if session.out_path:
        with open(session.out_path, encoding='utf-8', newline='') as f:
            text = f.read()
        new = rewrite_protocol(text, old, labels)
        newline = '\r\n' if '\r\n' in text else '\n'
        changes.append((session.out_path, new + newline + '_' + notice + '_' + newline))
    if session.diagnose_path:
        with open(session.diagnose_path, encoding='utf-8', newline='') as f:
            text = f.read()
        changes.append((session.diagnose_path, rewrite_diagnosis(text, entries, labels)))
    write_text_transaction(changes)
    session._transcriber.lines = [(c, labels.get(i, label), text)
                                  for i, (c, label, text) in enumerate(old)]
