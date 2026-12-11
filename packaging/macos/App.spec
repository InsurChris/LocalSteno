# -*- mode: python ; coding: utf-8 -*-
# Baut Transkription.app oder Diktat.app, je nach Umgebungsvariable LOCALSTENO_APP.
import os
import re
import subprocess
import sys

import mlx
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

APP = os.environ.get("LOCALSTENO_APP", "Transkription")
if APP not in ("Transkription", "Diktat"):
    raise SystemExit("LOCALSTENO_APP muss Transkription oder Diktat sein")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(SPECPATH)))
BAU = os.path.join(ROOT, "packaging", "macos", "build")
DIKTAT = APP == "Diktat"
os.makedirs(BAU, exist_ok=True)

mlx_lib = os.path.join(list(mlx.__path__)[0], "lib")
binaer = [(os.path.join(mlx_lib, n), z) for n in ("mlx.metallib", "libjaccl.dylib")
          for z in (".", os.path.join("mlx", "lib")) if os.path.exists(os.path.join(mlx_lib, n))]
binaer += collect_dynamic_libs("catap") + collect_dynamic_libs("sherpa_onnx")

# Apple Intelligence ist optional: Ohne passendes Xcode-SDK läuft die App ohne diese Quelle.
hilfe = os.path.join(BAU, "apple-ki")
try:
    subprocess.run(["swiftc", "-O", "-target", "arm64-apple-macos26.0", "-o", hilfe,
                    os.path.join(ROOT, "plattform", "rechenwerk", "apple_ki.swift")],
                   check=True, capture_output=True)
    binaer.append((hilfe, "apple_ki"))
except (OSError, subprocess.CalledProcessError):
    print("Hinweis: ohne Apple-Intelligence-Hilfsprogramm gebaut")

daten = (collect_data_files("faster_whisper") + collect_data_files("mlx_whisper")
         + collect_data_files("docx"))

# Optionaler Mac-Sprecher-Nachlauf (diar_stdin + VBx-Offline-Modelle, CC-BY-4.0, Ton nur ueber stdin).
# Eingerichtet per packaging/macos/diar_einrichten.sh; fehlt er, baut die App sauber ohne ihn.
if not DIKTAT:
    diar_helfer = os.path.join(ROOT, "packaging", "macos", "diar", "diar_stdin")
    diar_modelle = os.path.join(ROOT, "packaging", "macos", "diar", "modelle", "speaker-diarization")
    diar_pflicht = ("Segmentation.mlmodelc", "Embedding.mlmodelc", "FBank.mlmodelc",
                    "PldaRho.mlmodelc", "plda-parameters.json", "xvector-transform.json",
                    ".fluidaudio-revision")
    if (os.path.isfile(diar_helfer) and os.path.isdir(diar_modelle)
            and all(os.path.exists(os.path.join(diar_modelle, t)) for t in diar_pflicht)):
        binaer.append((diar_helfer, "diar"))
        daten += [
            (diar_modelle, os.path.join("diar_modelle", "speaker-diarization")),
            (os.path.join(ROOT, "packaging", "macos", "diar_lizenzen"), "diar_lizenzen"),
        ]
        print("Hinweis: mit diar_stdin und VBx-Offline-Modellen gebaut")
    else:
        print("Hinweis: ohne diar_stdin gebaut (optionaler Sprecher-Nachlauf)")

versteckt = [
    "plattform.pfade.macos", "plattform.autostart.macos", "plattform.gpu.macos",
    "plattform.einfuegen.macos", "plattform.einfuegen._abstand", "plattform.hotkey.macos",
    "plattform.audio.macos", "plattform.audio._echo", "plattform.audio._aufnahmepegel.macos",
    "plattform.audio._diktat_geraet.macos", "plattform.audio._wiedergabesitzungen.macos",
    "plattform.rechenwerk.macos", "plattform.rechenwerk._macos_nemotron",
    "plattform.rechenwerk._macos_apple_ki", "plattform.rechenwerk._selbsttest_erkennung",
    "mlx._reprlib_fix", "mlx.__array_api_info", "mlx_whisper", "faster_whisper", "sounddevice",
    "pynput.keyboard._darwin", "catap", "AVFoundation", "sherpa_onnx",
    "sherpa_onnx.lib._sherpa_onnx", "docx",
]
if DIKTAT:
    versteckt += ["diktat_abschnitte", "diktat_einfuegen", "diktat_geraet", "diktat_hotkey",
                  "diktat_lernen", "diktat_nutzung", "diktat_vorschau", "diktat_oberflaeche"]

with open(os.path.join(ROOT, "transkript_core.py"), encoding="utf-8") as f:
    FASSUNG = re.search(r'^APP_VERSION = "([0-9.]+)"', f.read(), re.M).group(1)
ANZEIGE = "Diktat" if DIKTAT else "Live-Transkription"
KENNUNG = "io.github.localsteno." + ("diktat" if DIKTAT else "transkription")

a = Analysis(
    [os.path.join(ROOT, "diktat", "diktat.py") if DIKTAT else os.path.join(ROOT, "transkript_gui.py")],
    pathex=[ROOT] + ([os.path.join(ROOT, "diktat")] if DIKTAT else []),
    binaries=binaer,
    datas=daten,
    hiddenimports=versteckt,
    hookspath=[os.path.join(ROOT, "packaging", "macos")],
)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=APP, upx=False, console=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name=APP)
sys.path.insert(0, ROOT)
import sprache  # noqa: E402  Texte der Freigabe-Dialoge in der Sprache beim Bauen
if sprache.englisch():
    MIKRO = ANZEIGE + " needs the microphone to turn speech into text."
    SYSTEMTON = ("Live transcription needs the system audio to write down the other side. "
                 "The audio is not saved.")
else:
    MIKRO = ANZEIGE + " braucht das Mikrofon, um Sprache in Text umzuwandeln."
    SYSTEMTON = ("Die Live-Transkription braucht den Systemton, um die Gegenseite mitzuschreiben. "
                 "Der Ton wird nicht gespeichert.")
app = BUNDLE(
    coll, name=APP + ".app", icon=os.path.join(BAU, APP + ".icns"), bundle_identifier=KENNUNG,
    info_plist={
        "CFBundleDisplayName": ANZEIGE, "CFBundleName": ANZEIGE,
        "CFBundleShortVersionString": FASSUNG, "CFBundleVersion": FASSUNG,
        "LSMinimumSystemVersion": "14.2",
        "NSMicrophoneUsageDescription": MIKRO,
        "NSAudioCaptureUsageDescription": SYSTEMTON,
    })
