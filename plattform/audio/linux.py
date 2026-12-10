"""Ton unter Linux."""
import importlib
import subprocess
import sys
from contextlib import contextmanager

def _standard_sink_soundcard():
    import soundcard as sc
    try: return sc.default_speaker().id
    except Exception as e: raise RuntimeError(str(e)) from e

def monitor_name():
    try:
        sink=subprocess.run(['pactl','get-default-sink'],check=True,capture_output=True,text=True,timeout=5).stdout.strip()
    except FileNotFoundError:
        sink=_standard_sink_soundcard()
    if not sink: raise RuntimeError('Kein Standard-Sink. Bitte PulseAudio oder pipewire-pulse starten und ein Standard-Ausgabegerät auswählen.')
    return sink+'.monitor'

def pyaudio_modul():
    from . import _linux_pa
    return _linux_pa

def make_pa(): return pyaudio_modul().PyAudio()
def list_input_devices(pa):
    return [(i,d['name'],int(d['defaultSampleRate']),d['maxInputChannels'])
            for i in range(pa.get_device_count())
            if (d:=pa.get_device_info_by_index(i))['maxInputChannels']>0 and not d['isLoopbackDevice']]
def list_loopback_devices(pa):
    return [(d['index'],d['name']) for d in pa.get_loopback_device_info_generator()]
def default_mic_index(pa):
    try: return pa.get_default_input_device_info()['index']
    except (StopIteration,RuntimeError): return None
def default_loopback_index(pa):
    try: return pa.get_default_wasapi_loopback()['index']
    except (StopIteration,RuntimeError,subprocess.SubprocessError,OSError): return None

@contextmanager
def com_context(mode=0): yield

def signal(hoehe=880,dauer_ms=90):
    import numpy as np, soundcard as sc
    a=np.sin(2*np.pi*hoehe*np.arange(int(48000*dauer_ms/1000))/48000)*0.08
    sc.default_speaker().play(a,samplerate=48000)

def probe_aufnehmen(sekunden,ziel):
    if sekunden<=0: raise ValueError('Aufnahmedauer muss positiv sein')
    import soundcard as sc, numpy as np, wave
    a=sc.default_microphone().record(samplerate=16000,numframes=int(16000*sekunden),channels=1)
    with wave.open(str(ziel),'wb') as w:
        w.setparams((1,2,16000,0,'NONE','not compressed'))
        w.writeframes((np.clip(a,-1,1)*32767).astype('<i2').tobytes())

class Linux:
    def binde(self,name,namensraum): return globals()[name]
    def modul(self): return sys.modules[__name__]
    def pyaudio_modul(self): return pyaudio_modul()
    def hilfsmodul(self,name):
        if name not in ('aufnahmepegel','diktat_geraet','wiedergabesitzungen'): raise ValueError(name)
        return importlib.import_module('plattform.audio._linux_'+name)
    def ausfuehren(self,name):
        self.hilfsmodul(name)
