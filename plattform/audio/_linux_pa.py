"""Bildet die benötigten Teile von PyAudio auf SoundCard (PulseAudio/PipeWire) ab."""
paFloat32=1
paInt32=2
paInt16=8
paInt8=16
paUInt8=32
paContinue=0

class Stream:
    def __init__(self, mic, rate, channels, format, frames_per_buffer=1024, start=True, **kwargs):
        if format not in (paFloat32,paInt16,paInt32): raise ValueError('Nicht unterstuetztes PCM-Format')
        self.format=format
        self.channels=channels
        self.block=frames_per_buffer
        self.rec=mic.recorder(samplerate=rate,channels=channels,blocksize=frames_per_buffer)
        self.active=False
        if start: self.start_stream()
    def start_stream(self):
        if not self.active:
            self.rec.__enter__()
            self.active=True
    def stop_stream(self):
        if self.active:
            self.rec.__exit__(None,None,None)
            self.active=False
    def close(self): self.stop_stream()
    def is_active(self): return self.active
    def get_read_available(self): return self.block if self.active else 0
    def read(self,n,exception_on_overflow=False):
        import numpy as np
        if not self.active: raise OSError('Aufnahme ist geschlossen')
        a=self.rec.record(numframes=n)
        if self.format==paFloat32: return a.astype('<f4').tobytes()
        if self.format==paInt16: return (np.clip(a,-1,1)*32767).astype('<i2').tobytes()
        return (np.clip(a,-1,1)*2147483647).astype('<i4').tobytes()

class PyAudio:
    def __init__(self):
        import soundcard as sc
        self.sc=sc
        self.devices=sc.all_microphones(include_loopback=True)
    def get_device_count(self): return len(self.devices)
    def get_device_info_by_index(self,i):
        if i is None:
            return dict(index=None,name='(kein Mikrofon)',maxInputChannels=1,defaultSampleRate=48000,
                        isLoopbackDevice=False,maxOutputChannels=0)
        m=self.devices[i]
        return dict(index=i,name=m.name,maxInputChannels=m.channels,defaultSampleRate=48000,
                    isLoopbackDevice=bool(m.isloopback),maxOutputChannels=0)
    def get_default_input_device_info(self):
        mid=self.sc.default_microphone().id
        for i,m in enumerate(self.devices):
            if m.id==mid and not m.isloopback: return self.get_device_info_by_index(i)
        for i,m in enumerate(self.devices):
            if not m.isloopback: return self.get_device_info_by_index(i)
        raise RuntimeError('Kein Mikrofon gefunden')
    def get_default_wasapi_loopback(self):
        from .linux import monitor_name
        name=monitor_name()
        return next(self.get_device_info_by_index(i) for i,m in enumerate(self.devices) if m.id==name)
    def get_loopback_device_info_generator(self):
        return (self.get_device_info_by_index(i) for i,m in enumerate(self.devices) if m.isloopback)
    def open(self,format,channels,rate,input=True,input_device_index=None,**kwargs):
        if not input: raise ValueError('Nur Aufnahme unterstuetzt')
        if input_device_index is None:
            self.devices=self.sc.all_microphones(include_loopback=True)
        index=self.get_default_input_device_info()['index'] if input_device_index is None else input_device_index
        return Stream(self.devices[index],rate,channels,format,**kwargs)
    def get_sample_size(self,format): return {paFloat32:4,paInt32:4,paInt16:2,paInt8:1,paUInt8:1}[format]
    def terminate(self): pass
