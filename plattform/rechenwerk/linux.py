"""Spracherkennung unter Linux."""
def load_model(model_name='large-v3', device=None, compute_type=None):
    from faster_whisper import WhisperModel
    from plattform.gpu.linux import geraet
    detected, precision = geraet()
    device = device or detected
    compute_type = compute_type or ('float16' if device == 'cuda' else 'int8')
    import modelle
    name = modelle.lokaler_ordner(model_name, mlx=False) or modelle.quelle(model_name, mlx=False)[0]
    return WhisperModel(name, device=device, compute_type=compute_type)

def load_model_auto(model_name='large-v3', prefer_cuda=True, on_status=None):
    from plattform.gpu.linux import geraet
    import numpy as np
    device, _ = geraet()
    devices = ['cuda','cpu'] if prefer_cuda and device == 'cuda' else ['cpu']
    errors=[]
    for device in devices:
        try:
            if on_status: on_status(f'Lade Modell auf {device.upper()} …')
            model=load_model(model_name, device)
            segments, _=model.transcribe(np.zeros(16000,dtype=np.float32),language='de')
            list(segments)
            return model, device
        except Exception as exc:
            errors.append(f'{device}: {exc}')
    raise RuntimeError('\n'.join(errors))

def wav_lesen(pfad):
    from faster_whisper.audio import decode_audio
    return decode_audio(pfad,sampling_rate=16000)

class Linux:
    def binde(self, name, namensraum): return globals()[name]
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
        from . import _linux_nemotron
        return _linux_nemotron
