# Linux test checklist

*[Deutsche Fassung](linux-testcheckliste.md)*

This list walks once through everything LocalSteno should do on Linux: setup, live transcription, dictation including learning, pasting on X11 and Wayland, everyday use and the interface language. For each item enter **ok**, **error** (with the message) or **not checked**. Please only test with your own or invented sentences and do not copy conversation content into issues.

## 0. Note the environment

```sh
lsb_release -ds; uname -m; echo "$XDG_SESSION_TYPE $XDG_CURRENT_DESKTOP"; gnome-shell --version
python3 --version; pactl info | grep -i server; nvidia-smi -L; id -nG
```

Ideally do two runs: once in a Wayland session, once in “Ubuntu on Xorg” if the login screen offers it.

## 1. Set up

| No | Step | Expected | Result |
|---|---|---|---|
| 1.1 | `./packaging/linux/installieren.sh` as a normal user | asks before sudo, ends with “Fertig” (done) | |
| 1.2 | Note duration and download size | | |
| 1.3 | `./packaging/linux/start.sh --pruefen` | “Result: ready” / “Ergebnis: bereit”, no MISSING / FEHLT | |
| 1.4 | Both entries in the application menu | start without a terminal | |
| 1.5 | `sudo ./packaging/linux/installieren.sh` | stops with a hint | |
| 1.6 | Run the script a second time | runs through, nothing twice | |

## 2. Live transcription

| No | Step | Expected | Result |
|---|---|---|---|
| 2.1 | Open the window, speak into the microphone, play a video | both level bars move | |
| 2.2 | Without the consent tick | recording cannot start | |
| 2.3 | First start of a recording | question with the model size, “No” downloads nothing | |
| 2.4 | Two minutes: speak yourself and play a voice recording | “Me” and “Other side” separated correctly | |
| 2.5 | Switch headphones during the recording | hint, recording continues or recovers | |
| 2.6 | Stop, open the transcript | file complete, consent tick off again | |
| 2.7 | `find ~ -newermt '-15 min' -name '*.wav' 2>/dev/null` | no audio file from LocalSteno | |
| 2.8 | “Separate several speakers” with two voices | downloads 40 MB, other side A and B | |
| 2.9 | Transcribe an audio file (wav and mp3) | transcript is created | |
| 2.10 | Summary with Ollama running | appears below the transcript | |
| 2.11 | Export as a Word file | can be opened | |
| 2.12 | NVIDIA: compute on graphics card, `nvidia-smi` alongside | memory in use, faster than the processor | |
| 2.13 | Record for 30 minutes | text does not fall further and further behind | |
| 2.14 | Only with NVIDIA and NeMo: create `nemotron-pfade.json`, tick “Reassign speakers after the meeting” | post-processing reassigns, no audio file on disk (`find ~ -newermt '-15 min' -name '*.wav'`) | |
| 2.15 | “Record my own microphone audio” and “Measuring mode” after a restart | both ticks off again | |

## 3. Dictation key

| No | Step | Expected | Result |
|---|---|---|---|
| 3.1 | Start Dictation, icon in the tray | visible, menu opens | |
| 3.2 | Which way applies? Lines `HAKEN` and hints in `~/.local/share/LocalSteno/logs/diktat_lauf.log` | portal, evdev or diktat-toggle | |
| 3.3 | Portal (GNOME 48 or later, KDE): confirm the dialog, hold the key, speak, let go | recording starts and ends with the key | |
| 3.4 | Decline the portal | understandable hint, program keeps running | |
| 3.5 | Own shortcut for `diktat-toggle` (without group `input`) | first press starts, second stops | |
| 3.6 | Only if wanted: with group `input`, choose a key in the menu | chosen key applies immediately | |
| 3.7 | Does a process run as root? `ps -eo user,args \| grep -i diktat` | no | |
| 3.8 | Learning: correct a word, select it, press the learning shortcut (suggested Ctrl + F9) | “Learn corrections” window; the ticked pair is then in `namenskorrekturen.txt` | |
| 3.9 | Long dictation (two minutes) with “Recognise long dictations while speaking” | text appears a few seconds after letting go | |

## 4. Pasting

| No | Target | X11 | Wayland without extra right | Wayland with `rechte-einfuegen.sh` |
|---|---|---|---|---|
| 4.1 | Text editor | | text on the clipboard | |
| 4.2 | Firefox, text field | | | |
| 4.3 | LibreOffice Writer | | | |
| 4.4 | Terminal | | | only with `LOCALSTENO_EINFUEGEN=terminal` |
| 4.5 | Umlauts, ß, €, quotation marks | | | |
| 4.6 | Previous clipboard content comes back | | | |
| 4.7 | `rechte-einfuegen.sh --entfernen`, restart | | `/dev/uinput` no longer writable | |

## 5. Everyday use

| No | Step | Expected | Result |
|---|---|---|---|
| 5.1 | Switch on automatic start, log out and in | Dictation runs | |
| 5.2 | Start Dictation a second time | no second instance | |
| 5.3 | Suspend and wake up | key and microphone keep working | |
| 5.4 | Network off, use both programs and a summary with Ollama | everything works offline, models are downloaded | |
| 5.5 | `python tests_laufen.py` and `python tests_laufen.py --sprache en` with the installed environment | all green | |
| 5.6 | Remove as described | nothing left in the menu or autostart | |

## 6. Interface language

| No | Step | Expected | Result |
|---|---|---|---|
| 6.1 | First start with English system language (`LANG=en_US.UTF-8`) | interface in English | |
| 6.2 | Live transcription: set “Interface” to German, restart both programs | both in German | |
| 6.3 | Dictation: Settings → Interface language → English, restart both | both in English | |
| 6.4 | English: create a summary | headings and text in English | |
| 6.5 | English: messages without a microphone or without the portal | in English, nothing German except proper names | |
