"""Ton unter Windows."""
from contextlib import contextmanager
import ctypes

RPC_E_CHANGED_MODE = 0x80010106


@contextmanager
def com_context(mode=0):
    ole = ctypes.windll.ole32
    initialize = ole.CoInitializeEx
    initialize.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    initialize.restype = ctypes.c_long
    result = int(initialize(None, mode)) & 0xFFFFFFFF
    owned = result in (0, 1)
    if not owned and result != RPC_E_CHANGED_MODE:
        raise OSError(f'COM-Initialisierung fehlgeschlagen: HRESULT 0x{result:08X}')
    try:
        yield
    finally:
        if owned:
            uninitialize = ole.CoUninitialize
            uninitialize.argtypes = ()
            uninitialize.restype = None
            uninitialize()


from plattform._bindung import binde as _binde
class WindowsAudio:
    def ausfuehren(self, name):
        import runpy
        if name not in ("aufnahmepegel", "wiedergabesitzungen", "diktat_geraet"):
            raise ValueError("Unbekanntes Audio-Hilfsmodul")
        return runpy.run_module("plattform.audio._" + name + ".windows", run_name="__main__")
    def pyaudio_modul(self):
        return pyaudio_modul()
    def hilfsmodul(self, name):
        from importlib import import_module
        if name not in ("aufnahmepegel", "wiedergabesitzungen", "diktat_geraet"):
            raise ValueError("Unbekanntes Audio-Hilfsmodul")
        return import_module("plattform.audio._" + name + ".windows")
    def binde(self, name, namensraum):
        return _binde(globals()[name], namensraum)
    def modul(self):
        import sys
        return sys.modules[__name__]


def make_pa():
    return pyaudio.PyAudio()


def list_input_devices(pa):
    out = []
    for i in range(pa.get_device_count()):
        d = pa.get_device_info_by_index(i)
        if d["maxInputChannels"] > 0 and not d.get("isLoopbackDevice", False):
            out.append((i, d["name"], int(d["defaultSampleRate"]), int(d["maxInputChannels"])))
    return out


def list_loopback_devices(pa):
    out = []
    try:
        for lb in pa.get_loopback_device_info_generator():
            out.append((lb["index"], lb["name"]))
    except Exception:
        pass
    return out


def default_mic_index(pa):
    try:
        return pa.get_default_input_device_info()["index"]
    except Exception:
        return None


def default_loopback_index(pa):
    try:
        return pa.get_default_wasapi_loopback()["index"]
    except Exception:
        pass
    try:
        for lb in pa.get_loopback_device_info_generator():
            return lb["index"]
    except Exception:
        pass
    return None


def pyaudio_modul():
    import pyaudiowpatch
    return pyaudiowpatch


def probe_aufnehmen(sekunden, ziel):
    if sekunden <= 0:
        raise ValueError("Die Aufnahmedauer muss positiv sein.")
    import pyaudiowpatch as pyaudio
    pa = core.make_pa()
    try:
        geraet = core.default_mic_index(pa)
        info = pa.get_device_info_by_index(geraet)
        rate = int(info["defaultSampleRate"])
        kanaele = int(info["maxInputChannels"]) or 1
        auswahl = core.KanalAuswahl(kanaele)
        strom = pa.open(format=pyaudio.paFloat32, channels=kanaele, rate=rate,
                        input=True, frames_per_buffer=int(rate * 0.05), input_device_index=geraet)
        print(f"Aufnahme laeuft {sekunden} s — jetzt sprechen.", flush=True)
        bloecke = []
        ende = time.monotonic() + sekunden
        try:
            while time.monotonic() < ende:
                roh = strom.read(int(rate * 0.05), exception_on_overflow=False)
                mono = core.to_mono_f32(roh, kanaele, pyaudio.paFloat32, auswahl=auswahl)
                if len(mono):
                    bloecke.append(core.resample_to_16k(mono, rate))
        finally:
            try:
                strom.stop_stream()
            finally:
                strom.close()
    finally:
        pa.terminate()
    if not bloecke:
        raise RuntimeError("Die Probe hat keine Audiodaten geliefert.")
    ton = np.concatenate(bloecke).astype(np.float32)
    with wave.open(ziel, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes((np.clip(ton, -1, 1) * 32767).astype(np.int16).tobytes())
    print(f"gespeichert: {ziel}  ({len(ton) / 16000:.1f} s)")
    return ziel


def signal(hoehe=880, dauer_ms=90):
    try:
        import winsound
        winsound.Beep(hoehe, dauer_ms)
    except Exception:
        pass
