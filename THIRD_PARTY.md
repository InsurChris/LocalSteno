# Fremde Bestandteile

Dieses Repository enthält nur Quelltext. Pakete und Modelle lädt jeder Nutzer selbst von den genannten Anbietern. Angaben nach Auskunft der Anbieter, Stand Dezember 2026, ohne Gewähr und keine Rechtsberatung.

**Wer fertige Programmpakete weitergibt** (App, Installer, Image), verteilt diese Bestandteile mit und muss deren Bedingungen selbst erfüllen. Das betrifft vor allem Qt, pynput und soxr (LGPL), die FFmpeg-Bibliotheken in PyAV und die NVIDIA-Pakete.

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
| av (PyAV) | BSD-3-Clause; enthält FFmpeg-Bibliotheken mit eigener Lizenz | alle |
| webrtcvad-wheels | MIT | alle |
| soxr | LGPL-2.1 oder neuer | alle |
| numpy | BSD-3-Clause und weitere | alle |
| sherpa-onnx | Apache-2.0 | alle |
| python-docx / lxml | MIT / BSD-3-Clause | alle |
| PyAudioWPatch | Apache-2.0 | Windows |
| mlx, mlx-whisper | MIT | macOS |
| sounddevice, catap, PyObjC | MIT | macOS |
| pynput | LGPL-3.0 | macOS |
| SoundCard | BSD-3-Clause | Linux |
| evdev | BSD-3-Clause | Linux |
| dbus-next | MIT | Linux |
| nvidia-cublas-cu12, nvidia-cudnn-cu12, nvidia-cuda-runtime-cu12 | NVIDIA, proprietär | optional |

Weitere Pakete kommen als Abhängigkeiten dieser Pakete mit.

## Modelle

| Modell | Quelle | Lizenz |
|---|---|---|
| Whisper (Ursprung) | OpenAI | MIT (GitHub), bei Hugging Face je Modell MIT oder Apache-2.0 |
| small, medium, large-v3 für faster-whisper | `Systran/faster-whisper-*` | MIT |
| turbo für faster-whisper | `mobiuslabsgmbh/faster-whisper-large-v3-turbo` | MIT |
| large-v3 für Apple-Chips | `mlx-community/whisper-large-v3-mlx` | MIT |
| turbo, medium, small für Apple-Chips | `mlx-community/whisper-*` | dort keine Angabe; umgewandelte Whisper-Modelle |
| Sprechermodell ERes2Net | [3D-Speaker](https://github.com/modelscope/3D-Speaker), geladen von sherpa-onnx | Apache-2.0 |
| Sprecher-Nachlauf, nur bei eigener Einrichtung | etwa `nvidia/Nemotron-3-Diarization` | OpenMDW-1.1 |
| Zusammenfassung | vom Nutzer gewähltes Modell | je nach Modell |

Ist ein Hunspell-Wörterbuch installiert (etwa durch LibreOffice), liest das Programm es mit. Es liegt nicht bei.
