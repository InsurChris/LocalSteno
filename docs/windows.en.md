# LocalSteno on Windows

*[Deutsche Fassung](windows.md)*

LocalSteno runs on Windows 10 and 11, 64-bit. You do not need administrator rights: everything is set up inside your own user profile.

## Set up

1. Install [Python](https://www.python.org/downloads/windows/) 3.11 to 3.14 (recommended: 3.12 or 3.13), 64-bit (with the “py launcher” or on `PATH`).
2. Put the program folder where it should stay, preferably not in a synchronised cloud folder.
3. Double-click `Installieren.cmd`. If Windows reports an unknown publisher, that is because the file is not signed.

The script creates its own Python environment in `%LOCALAPPDATA%\LocalSteno\venv`, downloads the packages it needs and checks at the end that everything is ready. Afterwards the Start menu contains “Live-Transkription” and “Diktat” under “LocalSteno”.

With an NVIDIA graphics card the script asks whether to download the acceleration (over 1 GB, NVIDIA license). You can do that later with `Installieren.cmd -Cuda ja`. Internet is only needed for this setup and the one-time download of the recognition model at first start; after that, live transcription and dictation work completely offline.

## Live transcription

As system audio, choose the device your call really runs through, i.e. headphones or speakers. If you plugged in a headset after starting, “↻ Devices” reloads the list. Transcripts are saved in your documents folder under `Transkripte` by default.

## Dictation

Dictation appears as a dot in the system tray next to the clock. Hold the dictation key, speak, let go, and the text appears in the active window. The default is the decimal key on the number pad; right-click the dot and choose “Settings → Dictation key” to pick any other key. The chosen key no longer types its own character in other programs.

Dictation pastes via the clipboard and restores its previous content afterwards. With “Recognise long dictations while speaking” it works section by section, so even long dictations are ready shortly after you let go. “Start with Windows” starts it with Windows, optionally with key detection only, so the model only uses memory at the first dictation.

**Learning.** Correct a misheard word in the text, select the corrected passage and press **Ctrl + your chosen dictation key** (default: Ctrl + keypad decimal; the menu always shows the active shortcut). With standalone modifier keys (Right Alt, Right Ctrl or Windows key), no learning shortcut is available on Windows. In the “Learn corrections” window, tick what should be replaced automatically from now on; the pairs are added to `namenskorrekturen.txt` or `personennamen.txt`.

## Word lists and templates

The “Templates …” button in live transcription opens `%LOCALAPPDATA%\LocalSteno\prompts\`. It contains the word lists `namenskorrekturen.txt`, `personennamen.txt`, `fachbegriffe.txt` and `halluzinationen.txt` as well as the summary templates as Markdown files. What belongs in each file is explained in the [README](../README.en.md#word-lists-and-your-own-templates).

## Optional: speaker post-processing with NVIDIA NeMo

With a local NeMo environment, LocalSteno can assign speakers again more precisely after the conversation, using NVIDIA NeMo (`SortformerEncLabelModel`). The audio only travels through memory to the helper process and is not saved as a file; post-processing runs memory-friendly on the CPU. You need a separate Python environment with NeMo and a Sortformer model as a `.nemo` file – specifically **`nvidia/Nemotron-3-Diarization`** (`Nemotron-3-Diarization.nemo`, up to 8 speakers, OpenMDW-1.1) or **`nvidia/diar_streaming_sortformer_4spk-v2.1`** (`diar_streaming_sortformer_4spk-v2.1.nemo`, up to 4 speakers). Enter both in `%LOCALAPPDATA%\LocalSteno\nemotron-pfade.json`:

```json
{
  "python": "C:\\NeMo\\venv\\Scripts\\python.exe",
  "modell": "C:\\NeMo\\Nemotron-3-Diarization.nemo"
}
```

Alternatively set the environment variables `TRANSKRIPT_NEMOTRON_PY` and `TRANSKRIPT_NEMOTRON_MODELL`. Live transcription then lets you tick “Reassign speakers after the meeting (NeMo)”. If something is missing, the checkbox stays greyed out; if post-processing fails, the previous assignment is kept.

## If something does not work

- **Self-check:** in the program folder run `%LOCALAPPDATA%\LocalSteno\venv\Scripts\python.exe pruefen.py`. The output lists missing parts.
- **No system audio:** choose the device the call really runs through and click “↻ Devices”.
- **Dictation does not paste into a program:** if the target program runs as administrator, Windows does not let normal programs send input to it.
- **Program logs** (without conversation content): `%LOCALAPPDATA%\LocalSteno\logs`

## Remove

Quit dictation from its menu and switch off automatic start there. Then delete the program folder, the Start menu folder “LocalSteno” and `%LOCALAPPDATA%\LocalSteno`. Recognition models are in `%USERPROFILE%\.cache\huggingface`.
