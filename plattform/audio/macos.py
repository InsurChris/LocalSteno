"""Ton unter macOS."""
import sys
import time

paFloat32 = 0x00000001
paInt32 = 0x00000002
paInt16 = 0x00000008
_PROCESS_TAP_INDEX = 1 << 30
_TAP_ERSTER_BLOCK_S = 90


def _hinweis(text):
    from plattform._macos_hinweise import melden
    melden(text)


_TAP_NEUAUFBAU_S = 5.0

_ECHO = {'referenz': None, 'besitzer': None}


def _echo_an():
    import os
    return os.environ.get('LOCALSTENO_ECHO', '1') != '0'


def _echo_referenz_beanspruchen(tap, rate):
    if not _echo_an():
        return
    besitzer = _ECHO['besitzer']
    if besitzer is not None and besitzer is not tap and not getattr(besitzer, '_closed', True):
        return
    try:
        from plattform.audio._echo import Referenz
        if _ECHO['referenz'] is None or _ECHO['referenz'].rate != int(rate):
            _ECHO['referenz'] = Referenz(int(rate))
        _ECHO['besitzer'] = tap
    except Exception:
        _ECHO['besitzer'] = None


def _echo_protokoll(stream, ein, aus):
    import os
    pfad = os.environ.get('LOCALSTENO_ECHO_LOG')
    if not pfad:
        return
    import numpy as np
    st = getattr(stream, '_protokoll', None) or {'n': 0, 'e': 0.0, 'a': 0.0, 't': time.monotonic()}
    st['n'] += len(ein); st['e'] += float(np.sum(ein * ein)); st['a'] += float(np.sum(aus * aus))
    if time.monotonic() - st['t'] >= 5.0 and st['n']:
        k = stream._kompensator
        with open(pfad, 'a') as f:
            f.write('%s ein %.1f dB aus %.1f dB filter %.1f dB g %.2f melder %.0f echo %s reset %d\n' % (
                time.strftime('%H:%M:%S'), 10 * np.log10(st['e'] / st['n'] + 1e-12),
                10 * np.log10(st['a'] / st['n'] + 1e-12), k.echo_db, float(np.mean(k._g)), k.melder_wert, k.echo_da,
                getattr(k, 'zuruecksetzungen', 0)))
        st = {'n': 0, 'e': 0.0, 'a': 0.0, 't': time.monotonic()}
    stream._protokoll = st


def _echo_referenz_freigeben(tap):
    if _ECHO['besitzer'] is tap:
        _ECHO['besitzer'] = None


class _TapStream:

    _ton_gesehen = True

    def __init__(self, rate, channels, format):
        import queue
        from catap import record_system_audio
        if format != paFloat32:
            raise ValueError('Process Taps liefern Float32 an die Aufnahme.')
        self._queue = queue.Queue(maxsize=64)
        self.verworfene_bloecke = 0
        self._rest = bytearray()
        self._rate, self._channels = int(rate), int(channels)
        self._failure = None
        self._closed = False
        self._started = False
        self._erster_block_da = False
        self._ton_gesehen = False
        self._geoeffnet_um = self._erzeugt_um = time.monotonic()
        self._session = record_system_audio(on_buffer=self._buffer, max_pending_buffers=64)
        _echo_referenz_beanspruchen(self, self._rate)
        try:
            self._session.start()
            self._started = True
        except Exception:
            try:
                self.close()
            except Exception:
                pass
            raise

    def _buffer(self, buffer):
        import numpy as np
        import queue
        try:
            fmt = buffer.format
            if fmt.sample_type == 'float' and fmt.bits_per_sample == 32:
                ton = np.frombuffer(buffer.data, dtype='<f4')
            elif fmt.sample_type == 'signed_integer' and fmt.bits_per_sample in (16, 32):
                ton = np.frombuffer(buffer.data, dtype='<i%d' % (fmt.bits_per_sample // 8))
                ton = ton.astype(np.float32) / (2 ** (fmt.bits_per_sample - 1))
            elif fmt.sample_type == 'signed_integer' and fmt.bits_per_sample == 24:
                b = np.frombuffer(buffer.data, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
                ton = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
                ton = ((ton ^ 0x800000) - 0x800000).astype(np.float32) / 8388608
            else:
                raise ValueError('Nicht unterstuetztes Process-Tap-Format')
            ton = ton.reshape(-1, fmt.num_channels)
            if not self._ton_gesehen and np.any(ton):
                self._ton_gesehen = True
            if self._channels == 1:
                ton = ton.mean(axis=1, keepdims=True)
            elif fmt.num_channels == 1:
                ton = np.repeat(ton, self._channels, axis=1)
            elif fmt.num_channels != self._channels:
                raise ValueError('Unerwartete Process-Tap-Kanalzahl')
            if float(fmt.sample_rate) != self._rate:
                alt = getattr(self, '_rand', None)
                if alt is not None:
                    ton = np.concatenate((alt, ton))
                pos = getattr(self, '_position', 0.0)
                x = np.arange(pos, max(0, len(ton) - 1), float(fmt.sample_rate) / self._rate)
                self._position = (x[-1] + float(fmt.sample_rate) / self._rate
                                  if len(x) else pos) - max(0, len(ton) - 1)
                self._rand = ton[-1:].copy()
                ton = np.column_stack([np.interp(x, np.arange(len(ton)), ton[:, i])
                                       for i in range(self._channels)])
            if _ECHO['besitzer'] is not self:
                _echo_referenz_beanspruchen(self, self._rate)
            if _ECHO['besitzer'] is self and _ECHO['referenz'] is not None:
                try:
                    _ECHO['referenz'].schreibe(ton.mean(axis=1) if ton.ndim == 2 else ton)
                except Exception:
                    pass
            try:
                self._queue.put_nowait(ton.astype('<f4').tobytes())
            except queue.Full:
                self.verworfene_bloecke += 1
        except Exception as exc:
            self._failure = exc

    def _tap_auffrischen(self):
        jetzt = time.monotonic()
        if (self._ton_gesehen or self._closed
                or jetzt - getattr(self, '_erzeugt_um', jetzt) > _TAP_ERSTER_BLOCK_S
                or jetzt - self._geoeffnet_um < _TAP_NEUAUFBAU_S):
            return False
        self._geoeffnet_um = time.monotonic()
        try:
            from catap import record_system_audio
            neu = record_system_audio(on_buffer=self._buffer, max_pending_buffers=64)
            neu.start()
        except Exception:
            return False
        alt, self._session = self._session, neu
        try:
            alt.stop()
        finally:
            alt.close()
        return True

    def read(self, n, exception_on_overflow=False):
        import queue
        ziel = int(n) * self._channels * 4
        frist = 3 if self._erster_block_da else _TAP_ERSTER_BLOCK_S
        ende = time.monotonic() + frist
        while len(self._rest) < ziel:
            self._tap_auffrischen()
            if self._closed and not self._erster_block_da:
                raise OSError('Process-Tap-Aufnahme beendet')
            if (self._closed or self._failure is not None
                    or self._session.capture_failed or time.monotonic() > ende):
                _hinweis(_systemton_hinweis())
                raise OSError('Process-Tap-Aufnahme unterbrochen') from self._failure
            try:
                self._rest.extend(self._queue.get(timeout=0.1))
                self._erster_block_da = True
            except queue.Empty:
                continue
        daten = bytes(self._rest[:ziel])
        del self._rest[:ziel]
        return daten

    def stop_stream(self):
        self.close()

    def close(self):
        if not self._closed:
            self._closed = True
            _echo_referenz_freigeben(self)
            try:
                if self._started:
                    self._session.stop()
            finally:
                self._session.close()


class _Stream:

    def __init__(self, roh, echo=False, rate=48000, channels=1, dtype='float32'):
        self._roh = roh
        self._echo = bool(echo) and int(channels) == 1 and _echo_an()
        self._rate = int(rate)
        self._dtype = dtype
        self._kompensator = None

    def _kompensiert(self, daten):
        referenz = _ECHO['referenz']
        if referenz is None or referenz.rate != self._rate or _ECHO['besitzer'] is None:
            return daten
        import numpy as np
        if self._kompensator is None or self._kompensator.ref is not referenz:
            from plattform.audio._echo import EchoKompensator
            self._kompensator = EchoKompensator(self._rate, referenz)
        if self._dtype == 'float32':
            mono = np.frombuffer(daten, dtype='<f4')
            aus = self._kompensator.verarbeite(mono)
            try:
                _echo_protokoll(self, mono, aus)
            except Exception:
                pass
            return aus.astype('<f4').tobytes()
        if self._dtype == 'int16':
            mono = np.frombuffer(daten, dtype='<i2').astype(np.float32) / 32768.0
            aus = self._kompensator.verarbeite(mono)
            return (np.clip(aus, -1.0, 1.0) * 32767.0).astype('<i2').tobytes()
        return daten

    def read(self, n, exception_on_overflow=False):
        daten, _ueberlauf = self._roh.read(int(n))
        if self._echo:
            try:
                return self._kompensiert(bytes(daten))
            except Exception:
                self._echo = False
        return daten

    def stop_stream(self):
        try:
            self._roh.stop()
        except Exception:
            pass

    def close(self):
        try:
            self._roh.close()
        except Exception:
            pass


class _Pa:

    def __init__(self):
        import sounddevice as sd
        self._sd = sd

    def get_device_count(self):
        try:
            return len(self._sd.query_devices())
        except Exception:
            return 0

    def get_device_info_by_index(self, i):
        if int(i) == _PROCESS_TAP_INDEX:
            return {'index': _PROCESS_TAP_INDEX, 'name': 'Systemton (Process Tap)',
                    'maxInputChannels': 2, 'maxOutputChannels': 0,
                    'defaultSampleRate': 48000, 'isLoopbackDevice': True}
        d = self._sd.query_devices(int(i))
        return {
            'index': int(i),
            'name': str(d.get('name', '')),
            'maxInputChannels': int(d.get('max_input_channels') or 0),
            'maxOutputChannels': int(d.get('max_output_channels') or 0),
            'defaultSampleRate': int(d.get('default_samplerate') or 48000),
            'isLoopbackDevice': 'blackhole' in str(d.get('name', '')).lower(),
        }

    def open(self, format=paFloat32, channels=1, rate=16000, input=True,
             frames_per_buffer=None, input_device_index=None, **kwargs):
        import sounddevice as sd
        if format == paInt16:
            dtype = 'int16'
        elif format == paInt32:
            dtype = 'int32'
        else:
            dtype = 'float32'
        geraet = (int(input_device_index) if input_device_index is not None else None)
        systemton = geraet == _PROCESS_TAP_INDEX
        if systemton:
            try:
                return _TapStream(rate, channels, format)
            except Exception:
                _hinweis(_systemton_hinweis())
                geraet = _blackhole_index(self)
                if geraet is None:
                    raise
        if not systemton and geraet is not None:
            systemton = 'blackhole' in self.get_device_info_by_index(geraet)['name'].lower()
        try:
            roh = sd.RawInputStream(device=geraet, channels=int(channels),
                                    samplerate=int(rate), dtype=dtype,
                                    blocksize=int(frames_per_buffer or 0) or 0)
            try:
                roh.start()
            except Exception:
                roh.close()
                raise
        except Exception:
            _hinweis(_systemton_hinweis() if systemton else _mikrofon_hinweis())
            raise
        return _Stream(roh, echo=not systemton, rate=int(rate), channels=int(channels), dtype=dtype)

    def get_default_input_device_info(self):
        try:
            idx = self._sd.default.device[0]
            if idx is None or idx < 0:
                return None
            return self.get_device_info_by_index(idx)
        except Exception:
            return None

    def terminate(self):
        pass


PyAudio = _Pa


class Macos:
    def ausfuehren(self, name):
        import runpy
        if name not in ("aufnahmepegel", "wiedergabesitzungen", "diktat_geraet"):
            raise ValueError("Unbekanntes Audio-Hilfsmodul")
        return runpy.run_module("plattform.audio._" + name + ".macos", run_name="__main__")

    def pyaudio_modul(self):
        return sys.modules[__name__]

    def hilfsmodul(self, name):
        from importlib import import_module
        if name not in ("aufnahmepegel", "wiedergabesitzungen", "diktat_geraet"):
            raise ValueError("Unbekanntes Audio-Hilfsmodul")
        return import_module("plattform.audio._" + name + ".macos")

    def binde(self, name, namensraum):
        return globals()[name]

    def modul(self):
        return sys.modules[__name__]


def make_pa():
    return _Pa()


def list_input_devices(pa):
    out = []
    for i in range(pa.get_device_count()):
        d = pa.get_device_info_by_index(i)
        if d["maxInputChannels"] > 0 and not d.get("isLoopbackDevice", False):
            out.append((i, d["name"], int(d["defaultSampleRate"]),
                        int(d["maxInputChannels"])))
    return out


def list_loopback_devices(pa):
    out = ([(_PROCESS_TAP_INDEX, 'Systemton (Process Tap)')]
           if _process_taps_verfuegbar() else [])
    for i in range(pa.get_device_count()):
        d = pa.get_device_info_by_index(i)
        if d["maxInputChannels"] > 0 and "blackhole" in d["name"].lower():
            out.append((i, d["name"]))
    return out


def default_mic_index(pa):
    try:
        info = pa.get_default_input_device_info()
        if info and not info.get('isLoopbackDevice'):
            return info['index']
        if info:
            for i in range(pa.get_device_count()):
                d = pa.get_device_info_by_index(i)
                if d.get('maxInputChannels', 0) > 0 and not d.get('isLoopbackDevice'):
                    return d['index']
    except Exception:
        pass
    _hinweis(_mikrofon_hinweis())
    return None


def default_loopback_index(pa):
    if _process_taps_verfuegbar():
        return _PROCESS_TAP_INDEX
    index = _blackhole_index(pa)
    if index is None:
        _hinweis(_systemton_hinweis())
    return index


def _blackhole_index(pa):
    geraete = [(i, n) for i, n in list_loopback_devices(pa) if i != _PROCESS_TAP_INDEX]
    for i, name in geraete:
        if "2ch" in name.lower():
            return i
    return geraete[0][0] if geraete else None


def signal(hoehe=880, dauer_ms=90):
    try:
        import numpy as np
        import sounddevice as sd
        rate = 44100
        t = np.linspace(0.0, dauer_ms / 1000.0,
                        int(rate * dauer_ms / 1000.0), endpoint=False)
        ton = (0.3 * np.sin(2 * np.pi * hoehe * t)).astype(np.float32)
        sd.play(ton, rate)
    except Exception:
        pass


def _macos_version():
    try:
        import platform
        roh = (platform.mac_ver()[0] or '').strip()
    except Exception:
        return 0, 0
    teile = roh.split('.')
    def ziffer(i):
        return int(teile[i]) if len(teile) > i and teile[i].isdigit() else 0
    return ziffer(0), ziffer(1)


def _process_taps_verfuegbar():
    import importlib.util
    if importlib.util.find_spec('catap') is None:
        return False
    major, minor = _macos_version()
    return major > 14 or (major == 14 and minor >= 2)


def _blackhole_verfuegbar():
    try:
        return _blackhole_index(make_pa()) is not None
    except Exception:
        return False


def _freigabe_name(name):
    return 'Diktat' if name == 'Diktat' else 'Transkription'


def _systemton_hinweis():
    from plattform._macos_hinweise import app_name
    return ('Der Systemton kann nicht aufgenommen werden. Bitte unter '
            'Systemeinstellungen → Datenschutz & Sicherheit → '
            'Bildschirm- & Systemaudioaufnahme ' + _freigabe_name(app_name()) + ' '
            'freigeben (macOS 14.2 oder neuer) und neu starten; andernfalls '
            'wird der Systemton automatisch ausgeschaltet.')


def _mikrofon_hinweis():
    from plattform._macos_hinweise import app_name
    return ('Das Mikrofon ist nicht verfügbar. Bitte unter '
            'Systemeinstellungen → Datenschutz & Sicherheit → Mikrofon '
            + _freigabe_name(app_name()) + ' freigeben und neu starten.')


def mikrofon_freigabe_sichern():
    try:
        from AVFoundation import AVCaptureDevice, AVMediaTypeAudio
        status = int(AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio))
        if status == 3:
            return True
        if status == 0:
            def fertig(erlaubt):
                if not erlaubt:
                    _hinweis(_mikrofon_hinweis())
            AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                AVMediaTypeAudio, fertig)
            return None
    except Exception:
        return None
    _hinweis(_mikrofon_hinweis())
    return False


def systemton_quelle(on_hinweis=None):
    if _process_taps_verfuegbar():
        return 'catap'
    if _blackhole_verfuegbar():
        return 'blackhole'
    if on_hinweis:
        on_hinweis(_systemton_hinweis())
    return None


def systemton_prozess_tap_probe(sekunden=3):
    if not _process_taps_verfuegbar():
        return False, 'catap fehlt oder macOS ist aelter als 14.2'
    import time
    stream = None
    try:
        stream = _TapStream(48000, 2, paFloat32)
        ende = time.monotonic() + sekunden
        while time.monotonic() < ende:
            stream.read(2400)
        stream.close()
        return True, ''
    except Exception as exc:
        return False, type(exc).__name__ + ': Process-Tap-Aufnahme fehlgeschlagen'
    finally:
        if stream is not None:
            try:
                stream.close()
            except Exception:
                pass


def probe_aufnehmen(sekunden, ziel):
    if sekunden <= 0:
        raise ValueError("Die Aufnahmedauer muss positiv sein.")
    import time
    import wave
    import numpy as np
    import sounddevice as sd
    pa = make_pa()
    geraet = default_mic_index(pa)
    if geraet is None:
        raise RuntimeError("Kein Mikrofon gefunden.")
    info = pa.get_device_info_by_index(geraet)
    rate = int(info["defaultSampleRate"])
    kanaele = int(info["maxInputChannels"]) or 1
    bloecke = []

    def callback(indata, frames, zeit, status):
        mono = indata.mean(axis=1) if getattr(indata, "ndim", 1) > 1 else indata
        bloecke.append(np.asarray(mono, dtype=np.float32))

    with sd.InputStream(device=geraet, channels=kanaele, samplerate=rate,
                        dtype='float32', callback=callback):
        time.sleep(sekunden)
    if not bloecke:
        raise RuntimeError("Die Probe hat keine Audiodaten geliefert.")
    ton = np.concatenate(bloecke).astype(np.float32)
    if rate != 16000:
        idx = np.linspace(0, len(ton) - 1, max(1, int(len(ton) * 16000 / rate)))
        ton = ton[np.round(idx).astype(int)]
    with wave.open(ziel, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes((np.clip(ton, -1, 1) * 32767).astype(np.int16).tobytes())
    return ziel
