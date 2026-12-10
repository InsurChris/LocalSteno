"""Spracherkennung unter Windows."""
from pathlib import Path as _Pfad
__file__ = str(_Pfad(__file__).resolve().parents[2] / "nemotron_nachlauf.py")
import contextlib
import functools
import json
import math
import os
import re
import struct
import sys
import tempfile

MAX_SAMPLES = 16000 * 4 * 60 * 60
MAX_HEADER = 65536
OFFLINE = dict(spkcache_len=264, fifo_len=40, chunk_len=340,
               chunk_right_context=40, spkcache_update_period=300)
_AUDIO_SUFFIXES = (".wav", ".flac", ".mp3", ".ogg", ".opus", ".m4a", ".aac", ".pcm", ".raw", ".rttm")


def read_exact(stream, count):
    data = bytearray()
    while len(data) < count:
        piece = stream.read(count - len(data))
        if not piece:
            raise ValueError("Truncated input")
        data.extend(piece)
    return data


def read_request(stream):
    length = struct.unpack("<I", read_exact(stream, 4))[0]
    if not 0 < length <= MAX_HEADER:
        raise ValueError("Invalid header length")
    try:
        header = json.loads(read_exact(stream, length).decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid JSON header") from exc
    if not isinstance(header, dict) or set(header) != {"sample_rate", "samples", "model"}:
        raise ValueError("Invalid header fields")
    if type(header["sample_rate"]) is not int or header["sample_rate"] != 16000:
        raise ValueError("Invalid sample rate")
    if type(header["samples"]) is not int or not 0 < header["samples"] <= MAX_SAMPLES:
        raise ValueError("Invalid sample count")
    model = header["model"]
    if not isinstance(model, str) or not model.lower().endswith(".nemo") or "\0" in model:
        raise ValueError("Invalid model path")
    pcm = read_exact(stream, header["samples"] * 2)
    if stream.read(1):
        raise ValueError("Trailing input")
    return header, pcm


def parse_segments(segments, duration):
    parsed = []
    for segment in segments:
        parts = list(segment) if isinstance(segment, (list, tuple)) else str(segment).replace(",", " ").split()
        if len(parts) != 3:
            raise ValueError("Invalid segment shape")
        start, end, speaker = float(parts[0]), float(parts[1]), str(parts[2])
        if (not math.isfinite(start) or not math.isfinite(end)
                or not 0 <= start < end <= duration + 0.05
                or re.fullmatch(r"[A-Za-z0-9_-]{1,64}", speaker) is None):
            raise ValueError("Invalid segment values")
        parsed.append([start, min(end, duration), speaker])
    return parsed


class WriteAudit:
    def __init__(self, stderr):
        self.events = []
        self.stderr = stderr
        self.phase = "prepare"

    @staticmethod
    def path(value):
        if isinstance(value, (str, bytes, os.PathLike)):
            return os.fsdecode(value)
        return None

    def hook(self, event, args):
        paths = []
        if event == "open":
            path, mode, flags = args
            if not ((isinstance(mode, str) and any(ch in mode for ch in "wax+"))
                    or (isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))):
                return
            paths = [self.path(path)]
        elif event in ("os.mkdir", "os.remove", "os.rmdir"):
            paths = [self.path(args[0])]
        elif event == "os.rename" or event.startswith("shutil."):
            paths = [self.path(value) for value in args[:2]]
        else:
            return
        paths = [path for path in paths if path is not None]
        blocked = any("manifest" in path.replace("\\", "/").rsplit("/", 1)[-1].lower()
                      or path.lower().endswith(_AUDIO_SUFFIXES) for path in paths)
        if self.phase == "inference" and (event in ("open", "os.rename")
                or event in ("shutil.copyfile", "shutil.copytree", "shutil.move")):
            blocked = True
        item = {"event": event, "paths": paths, "blocked": blocked, "phase": self.phase,
                "args": [self.path(value) if self.path(value) is not None else value
                         if isinstance(value, (int, float, bool, type(None))) else repr(value)
                         for value in args]}
        if event == "open":
            item.update(mode=args[1], flags=args[2])
        self.events.append(item)
        self.stderr.write("\n")
        print(json.dumps({"audit": item}, ensure_ascii=True), file=self.stderr, flush=True)
        if blocked:
            raise PermissionError("Audio and manifest writes are forbidden")


def infer(header, pcm, audit=None):
    import numpy as np
    import torch
    torch.set_num_threads(min(8, os.cpu_count() or 1))
    tempfile.TemporaryDirectory = functools.partial(tempfile.TemporaryDirectory, ignore_cleanup_errors=True)
    from nemo.collections.asr.models import SortformerEncLabelModel
    import nemo.collections.asr.modules.transformer_encoder_utils as transformer
    from torch.nn.attention.flex_attention import flex_attention
    transformer._flex_attention_compiled = flex_attention
    model = SortformerEncLabelModel.restore_from(restore_path=header["model"], map_location="cpu", strict=True)
    if audit is not None:
        audit.phase = "inference"
    model.eval()
    for key, value in OFFLINE.items():
        setattr(model.sortformer_modules, key, value)
    model._check_streaming_parameters()
    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    try:
        with torch.inference_mode():
            results = model.diarize(audio=[audio], batch_size=1, num_workers=0, sample_rate=16000, verbose=False)
        if not isinstance(results, (list, tuple)) or len(results) != 1:
            raise ValueError("Invalid diarization result")
        return parse_segments(results[0], header["samples"] / 16000.0)
    finally:
        audio.fill(0)


def main():
    sys.dont_write_bytecode = True
    from plattform import _absturzschutz
    _absturzschutz.einschalten()
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    stdout = sys.stdout
    audit = WriteAudit(sys.stderr)
    sys.addaudithook(audit.hook)
    pcm = None
    try:
        header, pcm = read_request(sys.stdin.buffer)
        with contextlib.redirect_stdout(sys.stderr):
            segments = infer(header, pcm, audit)
        result = {"ok": True, "segments": segments, "audit": audit.events}
        code = 0
    except Exception as exc:
        result = {"ok": False, "error": "Diarization failed: " + type(exc).__name__, "audit": audit.events}
        code = 1
    finally:
        if pcm is not None:
            for offset in range(0, len(pcm), 65536):
                pcm[offset:offset + 65536] = b"\0" * min(65536, len(pcm) - offset)
            pcm.clear()
    stdout.write(json.dumps(result, ensure_ascii=True, allow_nan=False) + "\n")
    stdout.flush()
    return code


if __name__ == "__main__":
    raise SystemExit(main())


from plattform._bindung import binde as _binde
class WindowsRechenwerk:
    def audio_decoder(self):
        from faster_whisper.audio import decode_audio
        return decode_audio
    def vad_werkzeuge(self):
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        return VadOptions, get_speech_timestamps

    def hilfsmodul(self):
        from ._nemotron_session import windows
        return windows
    def binde(self, name, namensraum):
        return _binde(globals()[name], namensraum)
    def modul(self):
        import sys
        return sys.modules[__name__]


def load_model(model_name="large-v3", device="cuda", compute_type=None):
    from faster_whisper import WhisperModel
    import modelle
    name = modelle.lokaler_ordner(model_name, mlx=False) or modelle.quelle(model_name, mlx=False)[0]
    if compute_type is None:
        compute_type = "int8_float16" if device == "cuda" else "int8"
    return WhisperModel(name, device=device, compute_type=compute_type)


def load_model_auto(model_name="large-v3", prefer_cuda=True, on_status=None):
    order = ["cuda", "cpu"] if prefer_cuda else ["cpu"]
    errors = []
    for dev in order:
        try:
            if on_status:
                on_status(f"Lade Modell '{model_name}' auf {dev.upper()} ...")
            m = load_model(model_name, device=dev)
            seg, _ = m.transcribe(np.zeros(TARGET_RATE, dtype=np.float32), language="de")
            list(seg)
            return m, dev
        except Exception as e:
            errors.append(f"{dev}: {e}")
            if on_status:
                on_status(f"{dev.upper()} nicht nutzbar — versuche nächste Option …")
    raise RuntimeError("Modell konnte weder auf GPU noch CPU geladen werden:\n"
                       + "\n".join(errors))


def wav_lesen(pfad):
    from faster_whisper.audio import decode_audio
    return decode_audio(pfad, sampling_rate=core.TARGET_RATE)
