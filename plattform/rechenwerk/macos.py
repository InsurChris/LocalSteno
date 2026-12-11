"""Spracherkennung unter macOS."""
import numpy as np

TARGET_RATE = 16000






def _mlx_repo(model_name):
    import modelle
    return modelle.lokaler_ordner(model_name, mlx=True) or modelle.quelle(model_name, mlx=True)[0]


def _opt_float(wert):
    if wert is None:
        return None
    try:
        return float(wert)
    except (TypeError, ValueError):
        return None


class _MlxSegment:
    def __init__(self, roh):
        self.text = (roh.get('text') or '').strip()
        self.start = float(roh.get('start', 0.0))
        self.end = float(roh.get('end', 0.0))
        self.words = roh.get('words') or []
        self.compression_ratio = _opt_float(roh.get('compression_ratio'))
        self.avg_logprob = _opt_float(roh.get('avg_logprob'))
        self.no_speech_prob = _opt_float(roh.get('no_speech_prob'))


class _Info:
    def __init__(self, language=None, duration=None):
        self.language = language
        self.duration = duration


def _nur_sprache(audio):
    from faster_whisper.vad import collect_chunks, get_speech_timestamps
    audio = np.asarray(audio, dtype=np.float32)
    stuecke = get_speech_timestamps(audio, sampling_rate=TARGET_RATE)
    if not stuecke:
        return None
    teile, _ = collect_chunks(audio, stuecke, sampling_rate=TARGET_RATE)
    return np.concatenate(teile) if teile else None


class MlxWhisperModel:

    kennt_vorschau = True

    def __init__(self, model_name):
        self._repo = _mlx_repo(model_name)

    @staticmethod
    def vorschau_schnell():
        import os
        return os.environ.get('TRANSKRIPT_VORSCHAU_SCHNELL', '1').strip() != '0'

    def transcribe(self, audio, language=None, beam_size=None, vad_filter=None,
                   condition_on_previous_text=None, initial_prompt=None,
                   hotwords=None, vorschau=False, temperature=None, **kwargs):
        import mlx_whisper
        optionen = {'path_or_hf_repo': self._repo, 'language': language}
        if vorschau and self.vorschau_schnell():
            optionen['temperature'] = 0.0
            initial_prompt = None
            hotwords = None
        elif temperature is not None:
            optionen['temperature'] = temperature
        if initial_prompt:
            optionen['initial_prompt'] = initial_prompt
        if hotwords:
            optionen['hotwords'] = hotwords
        if condition_on_previous_text is not None:
            optionen['condition_on_previous_text'] = bool(condition_on_previous_text)
        if vad_filter:
            audio = _nur_sprache(audio)
            if audio is None:
                return [], _Info(language, 0.0)
        ergebnis = mlx_whisper.transcribe(audio, **optionen)
        segmente = [_MlxSegment(s) for s in (ergebnis.get('segments') or [])]
        info = _Info(ergebnis.get('language'), ergebnis.get('duration'))
        return segmente, info


def load_model(model_name='large-v3', device=None, compute_type=None):
    from plattform.gpu.macos import geraet
    erkannt, _ = geraet()
    if device == 'mlx' or (device is None and erkannt == 'mlx'):
        return MlxWhisperModel(model_name)
    from faster_whisper import WhisperModel
    compute_type = compute_type or 'int8'
    import modelle
    name = modelle.lokaler_ordner(model_name, mlx=False) or modelle.quelle(model_name, mlx=False)[0]
    return WhisperModel(name, device='cpu',
                        compute_type=compute_type)


def load_model_auto(model_name='large-v3', prefer_cuda=True, on_status=None):
    from plattform.gpu.macos import geraet
    from plattform._macos_hinweise import melden
    def hinweis(text):
        melden(text)
        if on_status:
            on_status(text)
    erkannt, _ = geraet(on_hinweis=hinweis)
    reihenfolge = ['mlx', 'cpu'] if erkannt == 'mlx' else ['cpu']
    fehler = []
    for dev in reihenfolge:
        try:
            if on_status:
                on_status('Lade Modell auf ' + dev.upper() + ' …')
            m = load_model(model_name, device=dev)
            segs, _ = m.transcribe(np.zeros(TARGET_RATE, dtype=np.float32), language='de')
            list(segs)
            return m, dev
        except Exception as exc:
            fehler.append(dev + ': ' + str(exc))
            if on_status:
                on_status(dev.upper() + ' nicht nutzbar — versuche nächste Option …')
    raise RuntimeError('Modell konnte weder auf mlx noch CPU geladen werden:\n'
                       + '\n'.join(fehler))


def wav_lesen(pfad):
    from faster_whisper.audio import decode_audio
    return decode_audio(pfad, sampling_rate=TARGET_RATE)


class Macos:
    def binde(self, name, namensraum):
        return globals()[name]

    def modul(self):
        import sys
        return sys.modules[__name__]

    def audio_decoder(self):
        from faster_whisper.audio import decode_audio
        return decode_audio

    def vad_werkzeuge(self):
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        return VadOptions, get_speech_timestamps

    def hilfsmodul(self):
        from . import _macos_nemotron
        return _macos_nemotron
