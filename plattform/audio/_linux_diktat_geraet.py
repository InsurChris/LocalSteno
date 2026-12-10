"""Ton: diktat_geraet unter Linux."""
import hashlib
def kennung(name): return hashlib.sha256(str(name or '').encode()).hexdigest()[:8]
def standard_aufnahmegeraet_name():
    try:
        import soundcard as sc
        m=sc.default_microphone()
        return None if getattr(m,'isloopback',False) else m.name
    except (ImportError,RuntimeError): return None
def eingaenge(pa):
    from .linux import list_input_devices
    return [(i,n) for i,n,r,c in list_input_devices(pa)]
def fest_finden(pa,wunsch):
    text=str(wunsch or '')
    return next((i for i,n in eingaenge(pa) if text and (str(i)==text or text.casefold() in n.casefold())),None)
