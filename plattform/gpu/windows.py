"""Grafikkarte unter Windows."""
import os
from plattform._weiche import aktuelle_plattform as _aktuelle_plattform


from plattform._bindung import binde as _binde
class WindowsGpu:
    def binde(self, name, namensraum):
        return _binde(globals()[name], namensraum)
    def modul(self):
        import sys
        return sys.modules[__name__]


def register_cuda_dlls():
    if _aktuelle_plattform() != "windows":
        return
    try:
        import importlib.util
        spec = importlib.util.find_spec("nvidia")
        if not spec or not spec.submodule_search_locations:
            return
        dll_dirs = []
        for base in spec.submodule_search_locations:
            for root, _dirs, files in os.walk(base):
                if any(f.lower().endswith(".dll") for f in files):
                    dll_dirs.append(root)
        for d in dll_dirs:
            try:
                os.add_dll_directory(d)
            except Exception:
                pass
        if dll_dirs:
            os.environ["PATH"] = os.pathsep.join(dll_dirs) + os.pathsep + os.environ.get("PATH", "")
    except Exception:
        pass
