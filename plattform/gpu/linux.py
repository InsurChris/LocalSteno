"""Grafikkarte unter Linux."""
def register_cuda_dlls():
    import ctypes
    import importlib.util
    import os
    try:
        spec = importlib.util.find_spec("nvidia")
    except (ImportError, ValueError):
        return None
    if not spec or not spec.submodule_search_locations:
        return None
    offen = []
    for base in spec.submodule_search_locations:
        for root, _dirs, files in os.walk(base):
            if os.path.basename(root) != "lib":
                continue
            offen += [os.path.join(root, f) for f in sorted(files) if ".so" in f]
    while offen:
        rest = []
        for pfad in offen:
            try:
                ctypes.CDLL(pfad, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                rest.append(pfad)
        if len(rest) == len(offen):
            break
        offen = rest
    return None

def geraet():
    try:
        import ctranslate2
        return ('cuda', 'float16') if ctranslate2.get_cuda_device_count() > 0 else ('cpu', 'int8')
    except (ImportError, RuntimeError):
        return 'cpu', 'int8'

class Linux:
    def binde(self, name, namensraum): return globals()[name]
    def modul(self):
        import sys
        return sys.modules[__name__]
