"""Sprecherzuordnung nach dem Gespräch unter Linux."""
from pathlib import Path as _Pfad
__file__ = str(_Pfad(__file__).resolve().parents[2] / "nemotron_session.py")
from plattform.pfade import lade as _plattform_pfade
import json
import math
import os
import re
import struct
import subprocess
import threading
import time

RATE = 16000
MAX_SAMPLES = 4 * 60 * 60 * RATE
TIMEOUT = 600
CREATE_NO_WINDOW = 0x08000000
UNASSIGNED_SUFFIX = " (nicht zugeordnet)"


def nemotron_paths():
    local = _plattform_pfade().localappdata() or os.path.expanduser('~')
    config = os.path.join(local, 'LocalSteno', 'nemotron-pfade.json')
    try:
        with open(config, encoding='utf-8-sig') as stream:
            settings = json.load(stream)
        if not isinstance(settings, dict):
            settings = {}
    except (OSError, ValueError):
        settings = {}
    py = os.environ.get('TRANSKRIPT_NEMOTRON_PY', settings.get('python', ''))
    model = os.environ.get('TRANSKRIPT_NEMOTRON_MODELL', settings.get('modell', ''))
    return (py if isinstance(py, str) else '',
            model if isinstance(model, str) else '')

def nemotron_available():
    from plattform.gpu.linux import geraet
    return geraet()[0] == 'cuda' and all(os.path.isfile(p) for p in nemotron_paths())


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


def run_helper(pcm, cancel, timeout=TIMEOUT):
    if not nemotron_available():
        text='Die Sprechertrennung ist ausgeschaltet; die Aufnahme läuft weiter. Für die Sprechertrennung werden eine CUDA-fähige NVIDIA-Grafikkarte, die CUDA-Laufzeit und ein eingerichtetes NeMo-Modell benötigt.'
        import sys
        print(text,file=sys.stderr)
        raise RuntimeError(text)
    """Bounded worker including stdin transfer; cancellation kills and reaps it."""
    py, model = nemotron_paths()
    if not nemotron_available():
        raise FileNotFoundError('Nemotron-Umgebung fehlt')
    if cancel.is_set():
        raise InterruptedError('abgebrochen')
    header = json.dumps({'sample_rate': RATE, 'samples': len(pcm) // 2,
                         'model': model}).encode('utf-8')
    env = os.environ.copy()
    env['CUDA_VISIBLE_DEVICES'] = ''
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['HF_HUB_OFFLINE'] = '1'
    env['TRANSFORMERS_OFFLINE'] = '1'
    proc = subprocess.Popen(
        [py, '-B', os.path.join(os.path.dirname(__file__), 'nemotron_nachlauf.py')],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env=env, creationflags=0)
    result = {}

    def exchange():
        try:
            proc.stdin.write(struct.pack('<I', len(header)) + header)
            proc.stdin.flush()
            result['out'], result['err'] = proc.communicate(input=pcm)
        except Exception as exc:
            result['error'] = exc

    worker = threading.Thread(target=exchange, daemon=True)
    started = time.monotonic()
    worker.start()
    failure = None
    try:
        while worker.is_alive():
            if cancel.is_set():
                failure = InterruptedError('abgebrochen')
                break
            if time.monotonic() - started >= timeout:
                failure = TimeoutError('Zeitdeckel erreicht')
                break
            worker.join(.05)
        if failure:
            raise failure
        if 'error' in result:
            raise RuntimeError('Hilfsprozess/Pipe fehlgeschlagen')
        if proc.returncode != 0:
            raise RuntimeError('Hilfsprozess fehlgeschlagen')
        try:
            value = json.loads(result['out'])
        except (ValueError, KeyError) as exc:
            raise ValueError('ungueltige Hilfsprozess-Antwort') from exc
        if not isinstance(value, dict) or value.get('ok') is not True:
            raise ValueError('ungueltige Hilfsprozess-Antwort')
        audit = value.get('audit')
        if not isinstance(audit, list):
            raise ValueError('Audit fehlt')
        if any('manifest.json' in str(event).lower() for event in audit):
            raise ValueError('unerlaubtes Tonmanifest')
        return value
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        worker.join()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream:
                stream.close()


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
    labels = {speaker: (prefix if len(order) == 1 else prefix+' '+chr(65+i))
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
                if content or mark.group(1) != '['+clock+'] **' or mark.group(2) != old_label:
                    raise ValueError('Protokollmarke passt nicht zu den Aeusserungen')
                index += 1
            continue
        if index >= len(old_lines):
            raise ValueError('Protokoll passt nicht zu den Aeusserungen')
        clock, old_label, content = old_lines[index]
        if match.group(1) != '['+clock+'] **' or match.group(2) != old_label or match.group(4) != content:
            raise ValueError('Protokoll passt nicht zu den Aeusserungen')
        if index in labels:
            source[i] = match.group(1)+labels[index]+match.group(3)+content+(match.group(5) or '')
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
        source[i] = '\t'.join(row)+raw[len(raw.rstrip('\r\n')):]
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
            source[i] = '\t'.join(row)+raw[len(raw.rstrip('\r\n')):]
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
        changes.append((session.out_path, new+newline+'_'+notice+'_'+newline))
    if session.diagnose_path:
        with open(session.diagnose_path, encoding='utf-8', newline='') as f:
            text = f.read()
        changes.append((session.diagnose_path, rewrite_diagnosis(text, entries, labels)))
    write_text_transaction(changes)
    session._transcriber.lines = [(c, labels.get(i, label), text)
                                 for i, (c, label, text) in enumerate(old)]
