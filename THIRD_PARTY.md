# Fremde Bestandteile

Dieses Repository enthält nur Quelltext. Pakete und Modelle lädt jeder Nutzer selbst von den genannten Anbietern. Angaben nach Auskunft der Anbieter, Stand Dezember 2026, ohne Gewähr und keine Rechtsberatung.

**Wer fertige Programmpakete weitergibt** (App, Installer, Image), verteilt diese Bestandteile mit und muss deren Bedingungen selbst erfüllen. Das betrifft vor allem Qt, pynput und soxr (LGPL), die NVIDIA-Pakete und PyAV: Die Binärpakete von PyAV enthalten FFmpeg samt Codec-Bibliotheken, darunter libx264 und libx265 unter der GPL-2.0-or-later. Ein weitergegebenes Paket mit diesen Bibliotheken unterliegt damit der GPL (u. a. Quelltextangebot); wer das vermeiden will, baut PyAV gegen ein FFmpeg ohne GPL-Bestandteile.

## Übernommener Quelltext

Teile von `plattform/einfuegen/windows.py` sind aus [OpenWhispr](https://github.com/OpenWhispr/openwhispr) übertragen. `plattform/hotkey/windows.py` und der Wiederanlauf von Tonquellen in `transkript_core.py` folgen Ideen von dort.

```
MIT License

Copyright (c) 2024 OpenWhispr Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Python-Pakete

| Paket | Lizenz | System |
|---|---|---|
| PySide6-Essentials, shiboken6 (Qt) | LGPL-3.0 oder GPL-2.0/3.0 | alle |
| faster-whisper | MIT | alle |
| ctranslate2 | MIT | alle |
| onnxruntime | MIT (sendet ab Werk Nutzungsdaten; LocalSteno schaltet das ab) | alle |
| tokenizers, huggingface-hub | Apache-2.0 | alle |
| av (PyAV) | BSD-3-Clause; Binärpakete enthalten FFmpeg (LGPL/GPL je nach Bauweise) und libx264/libx265 (GPL-2.0-or-later) | alle |
| webrtcvad-wheels | MIT | alle |
| soxr | LGPL-2.1 oder neuer | alle |
| numpy | BSD-3-Clause und weitere | alle |
| sherpa-onnx | Apache-2.0 | alle |
| python-docx / lxml | MIT / BSD-3-Clause | alle |
| PyAudioWPatch | Apache-2.0 | Windows |
| mlx, mlx-whisper | MIT | macOS |
| sounddevice, catap, PyObjC | MIT | macOS |
| pynput | LGPL-3.0 | macOS |
| PyInstaller | GPL-2.0-or-later mit Ausnahme für erzeugte Programme (Werkzeug zum Bauen der Mac-App; die Ausnahme erlaubt beliebige Lizenz der gebauten App) | macOS (nur beim Bauen) |
| SoundCard | BSD-3-Clause | Linux |
| evdev-binary | BSD-3-Clause | Linux |
| dbus-next | MIT | Linux |
| nvidia-cublas-cu12, nvidia-cudnn-cu12, nvidia-cuda-runtime-cu12 | NVIDIA, proprietär | optional |

Weitere Pakete kommen als Abhängigkeiten dieser Pakete mit.

## Optionale macOS-Komponenten (Sprecher-Nachlauf `diar_stdin`)

Nur wenn du den optionalen Sprecher-Nachlauf am Mac über `packaging/macos/diar_einrichten.sh` baust, linkt Swift folgende Drittkomponenten in den Helfer `diar_stdin` (vollständige Lizenztexte und Hinweise in `packaging/macos/diar_lizenzen/`):

| Komponente | Quelle / Stand | Lizenz |
|---|---|---|
| FluidAudio (Trait `Diarizer`, unverändert gelinkt) | [FluidInference/FluidAudio](https://github.com/FluidInference/FluidAudio) @ `ee78635d23d52379117554ba72358b65a0612447` | Apache-2.0 |
| fastcluster (eingebettet in FluidAudio) | Daniel Müllner / Google Inc. | BSD-2-Clause |
| VBx-Portierung (eingebettet in FluidAudio) | Copyright 2021–2024 BUT Speech@FIT | Apache-2.0 |

## Modelle

| Modell | Quelle | Lizenz |
|---|---|---|
| Whisper (Ursprung) | OpenAI | MIT (GitHub), bei Hugging Face je Modell MIT oder Apache-2.0 |
| small, medium, large-v3 für faster-whisper | `Systran/faster-whisper-*` | MIT |
| turbo für faster-whisper | `mobiuslabsgmbh/faster-whisper-large-v3-turbo` | MIT |
| large-v3 für Apple-Chips | `mlx-community/whisper-large-v3-mlx` | MIT |
| turbo, medium, small für Apple-Chips | `mlx-community/whisper-*` | dort keine Angabe; umgewandelte Whisper-Modelle |
| Sprechermodell ERes2Net | [3D-Speaker](https://github.com/modelscope/3D-Speaker), geladen von sherpa-onnx | Apache-2.0 |
| Sprecher-Nachlauf, nur bei eigener Einrichtung (Windows/Linux), Beispiel der Anleitungen | `nvidia/diar_streaming_sortformer_4spk-v2.1` (über NVIDIA NeMo, Apache-2.0) | NVIDIA Open Model License |
| alternativ, ebenfalls nur bei eigener Einrichtung | `nvidia/Nemotron-3-Diarization` | OpenMDW-1.1 |
| Sprecher-Nachlauf am Mac (VBx-Offline, ~21 MB, optional über `diar_einrichten.sh`) | `FluidInference/speaker-diarization-coreml` @ `df2625ac79a7ac6b65ad868fee6d80f320da4232` (ausschließlich `Segmentation`, `FBank`, `Embedding`, `PldaRho`, `plda-parameters.json`, `xvector-transform.json`, `config.json`, `provenance.json`) | CC-BY-4.0 |
| Zusammenfassung | vom Nutzer gewähltes Modell | je nach Modell |

LocalSteno lädt und bündelt keine NVIDIA-Modelle; wer sie einrichtet, nimmt deren Bedingungen selbst an.

**Namensnennung VBx-Offline-Modelle (CC-BY-4.0, siehe `packaging/macos/diar_lizenzen/VBx-Offline-Modelle-CC-BY-4.0.md`):**
- pyannote – `pyannote/speaker-diarization-community-1` (Segmentierung, Pipeline), CC-BY-4.0
- WeSpeaker – ResNet34-Sprecher-Embedding (VoxCeleb), CC-BY-4.0
- BUT Speech@FIT (Brno University of Technology) – PLDA- und x-Vektor-Transformation (`plda.npz`, `xvec_transform.npz`), Copyright (c) Brno University of Technology / BUT Speech@FIT, CC-BY-4.0 laut https://huggingface.co/BUT-FIT/diarizen-wavlm-large-s80-md/blob/6285693ddd5b38e8229acb93f864f3d04a82bee1/plda/LICENSE (das übrige Repository steht unter CC-BY-NC-4.0 und wird nicht genutzt)
- Fluid Inference – modifizierte Core-ML-Konvertierungen der genannten Originale (modified Core ML conversions)

Die MIT-Lizenz des Programmcodes gilt nicht für diese Modelle. Legacy-Gewichte (`pyannote_segmentation`, `wespeaker*`) und Sortformer-/NVIDIA-Modelle werden im Mac-Nachlauf nicht geladen oder gebündelt.

Ist ein Hunspell-Wörterbuch installiert (etwa durch LibreOffice), liest das Programm es mit. Es liegt nicht bei.
