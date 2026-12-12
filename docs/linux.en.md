# LocalSteno on Linux

*[Deutsche Fassung](linux.md)*

> **Tested on a real computer with Ubuntu 26.04.1 LTS.** Live transcription with several speakers and NeMo post-processing, summary, Word export, offline use, dictation and learning have all been tested. Your feedback using the [test checklist](linux-testcheckliste.en.md) still helps a lot.

The targets are Ubuntu 24.04 LTS and 26.04 LTS with GNOME on x86_64 (glibc 2.34 or later, Python 3.11 to 3.14, recommended: 3.12 or 3.13). Other distributions work too if you install the equivalents of the packages listed below.

## Set up

```sh
cd LocalSteno
./packaging/linux/installieren.sh
```

The script runs as a normal user and asks before installing missing system packages with `sudo apt`. It creates its own Python environment in `~/.local/share/LocalSteno/venv` and adds “Live-Transkription” and “Diktat” to the application menu. Internet is only needed for this setup and the one-time download of the recognition model; after that both programs work completely offline.

| Option | Effect |
|---|---|
| `--ohne-sudo` | do not install system packages, only point them out |
| `--cuda` / `--ohne-cuda` | download NVIDIA packages or leave them out, without asking |
| `--ja` | answer yes to all questions, including NVIDIA |

System packages needed: `python3-venv pulseaudio-utils xclip xdotool wl-clipboard wtype libxcb-cursor0 libegl1 libxkbcommon-x11-0 libpulse0`

## Audio

PulseAudio or PipeWire with `pipewire-pulse` is needed; Ubuntu 24.04 and 26.04 ship both. LocalSteno reads system audio from the “monitor” of the output device, i.e. exactly what you are hearing.

## Dictation and the dictation key

Dictation works on the “hold the key, speak, let go” principle and pastes the text into the active window. How it gets the key depends on your session and permissions:

1. **GlobalShortcuts portal (Wayland, default without the `input` group):** the desktop asks once which key should apply; F9 is suggested, and Ctrl + F9 for learning. No special rights are needed. The desktop has to offer the portal, as far as we know GNOME 48 and later, KDE Plasma and Hyprland. Ubuntu 24.04 ships GNOME 46, where one of the following options applies. Ubuntu 26.04 ships a GNOME with the portal. There you change the key later under “Settings → Apps → Dictation → Global Shortcuts”; the “Dictation key” menu item of dictation opens exactly this page.
2. **Read the keyboard directly (evdev):** only if your user is in the group `input`. When `/dev/input` is readable, LocalSteno automatically uses this path for standalone modifier keys (Right Ctrl, Right Alt, Right Super) because GNOME does not accept them in the portal; keys that type a character (such as the numpad decimal key) stay on the portal instead so holding them does not type characters into the active window. Switching the key in the menu switches automatically between portal and direct reading; set `LOCALSTENO_TASTATUR_DIREKT=0` to always force the portal. **Note:** Under `evdev`, LocalSteno does not suppress the key — so the Super key also opens the GNOME overview/search.
3. **Your own shortcut:** in the system settings, assign a shortcut to `<program folder>/packaging/linux/diktat-toggle`. Press once to start dictation, press again to stop it.

We recommend option 1 or 3. The group `input` (`sudo usermod -aG input "$USER"`, then log in again) allows *every* program you start to read all keystrokes. LocalSteno itself never runs with administrator rights.

With “Recognise long dictations while speaking”, dictation works section by section, so even long texts are ready shortly after you let go. **Learning:** correct a misheard word, select the corrected passage and press the learning shortcut (suggested via the portal: Ctrl + F9; on the direct `evdev` path: **Ctrl + dictation key**, unless a Ctrl key is your dictation key). Whatever you tick in the “Learn corrections” window is added to `namenskorrekturen.txt` or `personennamen.txt`.

## Pasting on Wayland and X11

On X11, `xdotool` pastes the text. On every path, dictation afterwards restores the previous **text content** of the clipboard (images or files on the clipboard are not preserved on Linux). Wayland does not allow normal programs to send keystrokes. On Sway or Hyprland, `wtype` helps. On GNOME, this script sets up the right to create a virtual keyboard:

```sh
./packaging/linux/rechte-einfuegen.sh              # undo: --entfernen
```

It only allows sending keys, not reading them. Without this right the text is on the clipboard and you paste it yourself with Ctrl + V.

Terminals expect Ctrl + Shift + V. On X11 the program detects terminals by itself, on Wayland it does not. If you mostly dictate into a terminal, start dictation with `LOCALSTENO_EINFUEGEN=terminal`.

## Word lists and templates

The “Templates …” button in live transcription opens `~/.local/share/LocalSteno/prompts/`. It contains the word lists `namenskorrekturen.txt`, `personennamen.txt`, `fachbegriffe.txt` and `halluzinationen.txt` as well as the summary templates as Markdown files. What belongs in each file is explained in the [README](../README.en.md#word-lists-and-your-own-templates). You install and start Ollama or LM Studio for summaries yourself.

## Optional: speaker post-processing with NVIDIA NeMo

With a CUDA-capable NVIDIA graphics card and a local NeMo environment, LocalSteno can assign speakers again more precisely after the conversation, using NVIDIA NeMo (`SortformerEncLabelModel`). The audio only travels through memory to the helper process and is not saved as a file; post-processing runs memory-friendly on the CPU (enabling it on Linux currently checks for a CUDA-capable NVIDIA graphics card). You need a separate Python environment with NeMo and a Sortformer model as a `.nemo` file – specifically **`nvidia/Nemotron-3-Diarization`** (`Nemotron-3-Diarization.nemo`, up to 8 speakers, OpenMDW-1.1) or **`nvidia/diar_streaming_sortformer_4spk-v2.1`** (up to 4 speakers). Tested on Ubuntu 26.04.1 LTS is NeMo from the `main` branch of `NVIDIA-NeMo/Speech` (not PyPI 3.0.0) together with `nvidia/diar_streaming_sortformer_4spk-v2.1`; for up to 8 speakers you can point the same entry to `nvidia/Nemotron-3-Diarization`. Enter both in `~/.local/share/LocalSteno/nemotron-pfade.json`:

```json
{
  "python": "/opt/nemo/venv/bin/python",
  "modell": "/opt/nemo/diar_streaming_sortformer_4spk-v2.1.nemo"
}
```

Alternatively set the environment variables `TRANSKRIPT_NEMOTRON_PY` and `TRANSKRIPT_NEMOTRON_MODELL`. You can then tick “Reassign speakers after the meeting (NeMo)”. If post-processing fails, the previous assignment is kept.

## Other differences

- The overlay with the provisional dictation text is only available on X11.
- GNOME only shows tray icons with an extension; Ubuntu ships it.

## If something does not work

`./packaging/linux/start.sh --pruefen` lists missing parts. Program logs (without conversation content) are in `~/.local/share/LocalSteno/logs`.

## Remove

Switch off automatic start in dictation, then delete the program folder, `~/.local/share/LocalSteno` and `~/.local/share/applications/io.github.localsteno.*.desktop`. Recognition models are in `~/.cache/huggingface`.
