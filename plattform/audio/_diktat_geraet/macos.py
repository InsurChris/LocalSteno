"""Ton unter macOS (diktat_geraet)."""
import hashlib


def kennung(name):
    return hashlib.sha256(str(name or "").encode("utf-8")).hexdigest()[:8]


def standard_aufnahmegeraet_name():
    try:
        import sounddevice as sd
        idx = sd.default.device[0]
        if idx is None or idx < 0:
            return None
        d = sd.query_devices(int(idx))
        return str(d.get('name', '')) or None
    except Exception:
        return None


def eingaenge(pa):
    gefunden = []
    for i in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(i)
        if info.get("maxInputChannels", 0) > 0 and not info.get("isLoopbackDevice", False):
            gefunden.append((int(info.get("index", i)), str(info.get("name", ""))))
    return gefunden


def fest_finden(pa, wunsch):
    wunsch = str(wunsch or "").strip()
    if not wunsch:
        return None
    liste = eingaenge(pa)
    if wunsch.isdigit():
        nummer = int(wunsch)
        return nummer if any(i == nummer for i, _ in liste) else None
    klein = wunsch.casefold()
    for i, name in liste:
        if klein in name.casefold():
            return i
    return None
