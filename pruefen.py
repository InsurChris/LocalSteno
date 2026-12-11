"""Selbstprüfung der Installation: Pakete, Ordner, Tongeräte, Rechengerät. Nimmt nichts auf.

Aufruf: python pruefen.py            Ausgabe je Punkt OK, HINWEIS oder FEHLT
        python pruefen.py --modell   lädt zusätzlich das empfohlene Modell und rechnet 1 s Stille
Endet mit 1, wenn etwas fehlt, ohne das die Programme nicht starten.
"""
import importlib
import os
import shutil
import sys

os.environ.setdefault("TRANSKRIPT_STARTWEICHE", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import anwendung
import modelle
import sprache

PAKETE = ["numpy", "faster_whisper", "webrtcvad", "soxr", "sherpa_onnx", "PySide6.QtWidgets", "docx"]
JE_SYSTEM = {
    "win32": ["pyaudiowpatch"],
    "darwin": ["mlx_whisper", "sounddevice", "catap", "pynput", "Quartz", "AVFoundation"],
    "linux": ["soundcard", "evdev", "dbus_next"],
}


def zeile(stand, text):
    anzeige = {"OK": "OK", "HINWEIS": "NOTE", "FEHLT": "MISSING"}[stand] if sprache.englisch() else stand
    print(f"{anzeige:8} {sprache.tr(text)}")
    return stand != "FEHLT"


def pakete_pruefen():
    gut = True
    for name in PAKETE + JE_SYSTEM.get(sys.platform, []):
        try:
            importlib.import_module(name)
        except Exception as fehler:
            # soundcard braucht beim Laden einen laufenden Tondienst, pynput eine Anzeige.
            hart = name not in ("soundcard", "pynput", "evdev")
            gut &= zeile("FEHLT" if hart else "HINWEIS", f"{name}: {type(fehler).__name__}: {fehler}")
    if gut:
        zeile("OK", "Python-Pakete")
    return gut


def linux_pruefen():
    wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
    zeile("OK", "Anzeige: " + ("Wayland" if wayland else "X11" if os.environ.get("DISPLAY") else "keine"))
    for programm in ("pactl",) + (("wl-copy", "wl-paste") if wayland else ("xclip", "xdotool")):
        if not shutil.which(programm):
            zeile("HINWEIS", f"{programm} fehlt, siehe docs/linux.md")
    if wayland and not os.access("/dev/uinput", os.W_OK):
        zeile("HINWEIS", "Das Diktat kann hier womöglich nicht selbst einfügen: "
                         "packaging/linux/rechte-einfuegen.sh")


def macos_pruefen():
    try:
        from plattform.rechenwerk import _macos_nemotron as mac_diar
        if mac_diar.nemotron_available():
            zeile("OK", "Sprecher-Nachlauf (diar_stdin + VBx-Offline)")
        else:
            zeile("HINWEIS", "Sprecher-Nachlauf (diar_stdin) nicht eingerichtet "
                             "(optional, siehe docs/macos.md)")
    except Exception as fehler:
        zeile("HINWEIS", f"Sprecher-Nachlauf nicht prüfbar: {type(fehler).__name__}: {fehler}")


def ton_pruefen():
    try:
        import transkript_core as core
        pa = core.make_pa()
        try:
            mikrofone = len(core.list_input_devices(pa))
            systemton = len(core.list_loopback_devices(pa))
        finally:
            core.pa_beenden(pa)
        zeile("OK" if mikrofone else "HINWEIS", f"Mikrofone: {mikrofone}")
        zeile("OK" if systemton else "HINWEIS", f"Quellen für den System-Ton: {systemton}")
    except Exception as fehler:
        zeile("HINWEIS", f"Tongeräte nicht lesbar: {type(fehler).__name__}: {fehler}")


def main(argv):
    modelle.nur_lokal_vorbereiten()
    print(f"{anwendung.NAME}, Python {sys.version.split()[0]}, {sys.platform}")
    gut = pakete_pruefen()
    try:
        zeile("OK", "Datenordner: " + anwendung.datenordner())
    except OSError as fehler:
        gut &= zeile("FEHLT", f"Datenordner nicht beschreibbar: {fehler}")
    if sys.platform.startswith("linux"):
        linux_pruefen()
    elif sys.platform == "darwin":
        macos_pruefen()
    if gut:
        ton_pruefen()
        grafik = modelle.grafik_vorhanden()
        name = modelle.empfohlenes_modell(grafik)
        zeile("OK", "Rechnen auf: " + ("Grafikkarte bzw. Apple-Chip" if grafik else "Prozessor"))
        zeile("OK", f"Empfohlenes Modell: {name} ("
                    + ("schon geladen" if modelle.lokaler_ordner(name) else "wird beim ersten Start geladen") + ")")
        if "--modell" in argv:
            import transkript_core as core
            _modell, geraet = core.load_model_auto(name, prefer_cuda=grafik)
            zeile("OK", f"Modell {name} rechnet auf {geraet}")
    print(sprache.tr("Ergebnis: " + ("bereit" if gut else "unvollständig")))
    return 0 if gut else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
