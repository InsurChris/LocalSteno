# LocalSteno

*[Deutsche Fassung](README.md)* · **Full guide as PDF: [LocalSteno-Guide-EN.pdf](docs/LocalSteno-Guide-EN.pdf)** · [Anleitung auf Deutsch (PDF)](docs/LocalSteno-Anleitung-DE.pdf)

LocalSteno turns speech into text entirely on your own computer. It consists of two companion apps that share settings, word lists and recognition models:

- **Live transcription** writes down conversations as they happen. Your own voice comes in through the microphone (“Me”), the other side's voice through the sound your computer plays (“Other side”), for example from a video call. If you like, a local language model summarises the conversation afterwards.
- **Dictation** types for you in any program: hold a key, speak, let go, and the text appears in the active window.

Both programs use [Whisper](https://github.com/openai/whisper) and run on Windows, macOS and Linux. There is no account, no cloud and no usage tracking.

**Install:** [Windows](docs/windows.en.md) · [macOS](docs/macos.en.md) · [Linux](docs/linux.en.md) · [Overview & models](#install)

![Live transcription in dark mode with an invented conversation](docs/bilder/live-transkription-en.png)

> **Status:** pre-release 0.9.0. Windows, macOS (Apple silicon) and Linux (Ubuntu 26.04 LTS) have been tested on real hardware. Live speaker separation runs via `sherpa-onnx` on all three platforms; optional post-meeting speaker reassignment uses NeMo on Windows/Linux and optionally `diar_stdin` (FluidAudio VBx-Offline, strictly via in-memory `stdin` pipe, requires Swift 6.2 to build) on macOS. The interface is available in English and German; English, German and many other languages are recognised.

## Internet for setup only, offline afterwards

LocalSteno needs the internet only during setup and for one-time downloads: the Python packages, the Whisper recognition model, the small speaker model if you use it and, if you want summaries, a local language model via Ollama or LM Studio. Before downloading a recognition model, the program asks and tells you the size.

Everyday use is then completely offline: live transcription, dictation and summaries with the local language model work without an internet connection. No data leaves your computer, and there is no telemetry; even that of the bundled libraries is switched off.

## Live transcription

After starting, choose the microphone and system audio. The two level bars show immediately whether audio is coming in. Once you have ticked that everyone involved agrees, recording starts and the transcript fills up line by line, split into “Me” and “Other side”. LocalSteno saves it continuously as a Markdown file in your documents folder; you don't have to do anything for that. LocalSteno only remembers the consent checkbox if you explicitly click “Save settings”; it is then already set at the next start. After every recording it is cleared again.

After stopping you can have a **summary** created. The type of conversation (meeting, consultation, training, task list, e-mail draft, phone note) determines the structure, and an **extra instruction** controls only this one summary, for example “Only what concerns the schedule”. LocalSteno checks the summary against the transcript and marks numbers, years and dates that do not appear there. Invented approvals or agreements cause the summary to be discarded and created again.

LocalSteno can also:

- transcribe existing audio and video files,
- tell several people apart in the system audio (Other side A, B, C …),
- filter out sentences Whisper invents during pauses,
- create a cleaned-up, easy-to-read transcript alongside the original transcript,
- export to Word, Markdown and text.

**Conversations in the same room.** A meeting in one room can be transcribed as well: everyone then speaks into the one microphone. Speaker separation is not yet mature in this case, because all voices arrive on the same audio track. For conversations on screen, LocalSteno separates cleanly, because microphone and system audio are two separate channels.

## Dictation

Dictation sits as a small dot in the system tray or menu bar. It works on the push-to-talk principle: while you hold the dictation key it listens; when you let go it recognises the text and pastes it into the window where your cursor is.

![Dictation in dark mode: menu, settings and the “Learn corrections” window](docs/bilder/diktat-en.png)

- **Custom key.** The default is the decimal key on the number pad, on a Mac also fn + Delete. In the menu under “Settings → Dictation key” you can choose a custom key, which helps especially on laptops without a number pad. On Linux with Wayland, the system assigns the key through a dialog; on X11 and with read access to the keyboard, the chosen key applies directly (details in the [Linux guide](docs/linux.en.md)).
- **Long dictations.** With “Recognise long dictations while speaking”, dictation works section by section while you are still talking. After you let go, even several minutes of text appear almost instantly.
- **Pasting without losing the clipboard.** Dictation pastes via the clipboard and restores its previous content afterwards (on Linux, the previous **text content**; images or files on the clipboard are not preserved on Linux). If the target window has disappeared in the meantime, the text stays on the clipboard so nothing is lost.
- **Learning.** If Whisper misheard a word, correct it in the text, select the corrected passage and press **Ctrl + your chosen dictation key** on Windows (default: Ctrl + keypad decimal; with standalone modifier keys such as Right Alt, Right Ctrl or Windows key, no learning shortcut is available on Windows). On Linux the system assigns a shortcut of its own (suggested: Ctrl + F9; on the direct `evdev` path **Ctrl + dictation key** works too, unless a Ctrl key is your dictation key), and on a Mac you press **Control + dictation key** or choose “Learn correction from selection” in the menu. Dictation compares your selection with the last dictation and shows the pairs it found in the “Learn corrections” window. Whatever you tick is added automatically to the right word list (`namenskorrekturen.txt` for terms, `personennamen.txt` for names) and automatically corrected from then on, in dictation and in live transcription.
- **Privacy.** By default, no dictation audio files or dictation logs are written to disk. For the learning feature, the last dictated text stays in memory for up to 10 minutes by default (can be switched off in the menu). If you want to keep audio and text on disk for a few days for troubleshooting, you have to switch that on explicitly in the menu.

## Word lists and your own templates

Everything you can customise is a plain text file in your user folder. The **“Templates …”** button in live transcription opens this folder directly:

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\LocalSteno\prompts\` |
| macOS | `~/Library/Application Support/LocalSteno/prompts/` |
| Linux | `~/.local/share/LocalSteno/prompts/` |

**The three word lists** apply to live transcription and dictation alike. Lines starting with `#` are comments. The file names are the same in both languages.

- `namenskorrekturen.txt` corrects mishearings, one pair per line as `Wrong = Right`, for example `Sample Works Inc Corp = Sample Works Inc.` or `Project Nort Star = Project North Star`. Only enter unambiguous word groups, no everyday words. For personal names there is the optional file `personennamen.txt`, built the same way.
- `fachbegriffe.txt` passes your own terms to recognition as a hint, one per line, for example `requirements specification` or `Project North Star`. A few frequent terms work better than long lists.
- `halluzinationen.txt` collects sentences Whisper invents during silence (typically closing credits such as “Subtitles by …”). A line applies as soon as it appears anywhere in an utterance, so prefer long and unambiguous entries. The well-known cases are already built in.

**Your own language model, your own templates.** For summaries you choose the model freely: any model in [Ollama](https://ollama.com), a model in [LM Studio](https://lmstudio.ai) or another local server with an OpenAI-compatible interface, and Apple Intelligence on a Mac. How the summary is written is defined in Markdown files in the same folder (with the English interface `01-standard.en.md`, `02-meeting.en.md` and so on). You can edit these templates freely or create your own. The easiest way is to copy an existing one and change it: at the top, between two `---` lines, are `name:` and `description:`, below that the instruction to the model with the placeholder `{transkript}` for the transcript. The new template appears in “Type of conversation” at the next start. Frequently used extra instructions can be kept with “Save …”; they are stored in `anweisungen.en.md`.

## Speaker separation

- **Standard (all systems):** live speaker separation tells several voices in the system audio apart using [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) and a small speaker model (3D-Speaker, about 40 MB). The model is downloaded the first time you switch the feature on and checked against a fixed checksum. This runs on any computer, even without a graphics card.
- **Optional post-processing with NVIDIA NeMo (Windows and Linux):** after the conversation, NVIDIA NeMo with the model `SortformerEncLabelModel` can assign speakers again more precisely. The audio is passed to the helper process through an in-memory buffer (`stdin`) and never written to disk as a file; post-processing runs memory-friendly on the CPU (enabling it currently requires a local NeMo environment, with a CUDA-capable NVIDIA graphics card on Linux). Point LocalSteno to this environment with `nemotron-pfade.json` in the data folder (`python` and `modell`) or with the environment variables `TRANSKRIPT_NEMOTRON_PY` and `TRANSKRIPT_NEMOTRON_MODELL`. The [Windows](docs/windows.en.md) and [Linux](docs/linux.en.md) guides show an example. If post-processing fails, the live assignment is simply kept.
- **Optional post-processing on macOS (`diar_stdin`, FluidAudio VBx-Offline):** after the conversation, the hardened Swift helper `diar_stdin` reassigns speakers on Apple silicon in strict offline mode (CC-BY-4.0 weights, ~21 MB, pinned revision with SHA-256 verification). Just like on Windows and Linux, audio is passed solely through an in-memory `stdin` pipe — no audio file is ever written to disk. Apple CoreML only creates a compiled model cache at `~/Library/Caches/diar_stdin/` (~45 MB, contains no audio) on first run. Building the optional helper requires **Swift 6.2 (Xcode 26)** (`./packaging/macos/diar_einrichten.sh --download` or `./packaging/macos/installieren.sh --mit-diar`); without Xcode 26 the helper is skipped cleanly and live speaker separation (`sherpa-onnx`) stays fully functional. See [docs/macos.en.md](docs/macos.en.md) for details.

## Install

Download the repository as a ZIP or clone it with `git clone`, and put the folder where it should stay.

| System | You need | Set up | Guide |
|---|---|---|---|
| Windows 10/11 | Python 3.11 to 3.14 (recommended: 3.12 or 3.13) | double-click `Installieren.cmd` | [docs/windows.en.md](docs/windows.en.md) |
| macOS 14.2 or later, Apple silicon | Python 3.11 to 3.13 (recommended: 3.12 or 3.13) | `packaging/macos/installieren.sh` | [docs/macos.en.md](docs/macos.en.md) |
| Linux (Ubuntu 24.04 / 26.04 LTS) | Python 3.11 to 3.14 (recommended: 3.12 or 3.13) | `packaging/linux/installieren.sh` | [docs/linux.en.md](docs/linux.en.md) |

The packages take about 1 to 2 GB, on a Mac about 5 GB including the two apps it builds. The recognition model comes on top:

| Model | Download | Meant for |
|---|---|---|
| `small` | 0.5 GB | computers without a graphics card (default there) |
| `medium` | 1.5 GB | in between |
| `turbo` | 1.6 GB | NVIDIA card or Apple silicon (default there) |
| `large-v3` | 3.1 GB | highest accuracy, needs a fast graphics card |

Without a graphics card the processor does the work. That works, but takes longer.

**Interface and recognition language.** LocalSteno follows the system language: German on German systems, English everywhere else. You can switch the interface in live transcription under “Interface” and in the dictation menu under “Interface language”; the choice applies to both programs from the next start. Recognition starts with the interface language by default and can be changed independently and saved permanently in live transcription (“Language”) and in the dictation menu (“Settings → Recognition language”). Summaries are written in the interface language.

## Privacy and the law

*The following is general information, not legal advice. Laws differ between countries; please check what applies where you and the other participants are.*

**What happens technically.** In normal operation, no audio is written to any storage medium. Audio stays briefly in memory, is recognised there and then discarded; only the recognised text is saved.

**Recording laws.** Many jurisdictions regulate recording conversations. Some require the consent of only one party, others of everyone involved (“two-party” or “all-party consent”, for example in several US states). In Germany, § 201 of the Criminal Code penalises recording the non-public spoken word *on a sound carrier*. Since normal operation creates no audio file, the prevailing view in German legal literature is that this is not a recording in that sense, but there is no supreme court ruling yet on temporary buffers in AI live transcription. Wherever you are, please note:

1. The two optional switches “Record my own microphone audio” and “Measuring mode” really do create an audio file. Anyone switching them on is recording, and recording laws apply directly. Both switches are off at every start and after every recording.
2. Data protection law applies to the saved text transcripts regardless of recording laws. In the EU, the clearest and safest legal basis under the GDPR is the **informed consent** of everyone involved (Art. 6(1)(a); for special categories such as health data, Art. 9(2)(a)). In addition, the Bavarian data protection authority (BayLDA, 15th activity report 2025, chapter 13.1) found that a transient live transcription without permanent audio storage can, in individual cases, also rest on **legitimate interest** (Art. 6(1)(f)), but only where transcription is strictly necessary, everyone has been informed beforehand (Art. 13), anyone can object effectively even during the conversation (Art. 21), and no special categories of data such as health data are involved (Art. 9).

**In practice:** tell everyone involved openly beforehand, obtain consent and keep transcripts as short and lean as possible. LocalSteno supports this with the checkbox “Everyone involved has consented”, without which no recording starts. If you save the checkbox with “Save settings”, it remains your responsibility to actually obtain consent for every conversation.

## Limits

- Speech recognition makes mistakes, including with names, numbers and negations. Check anything important.
- Speaker separation is an estimate, especially for meetings in one room over one microphone.
- So far, the summary check for invented duties only understands German wording; approvals, agreements, numbers, years and dates are checked in both languages.
- There are no ready-made installers or automatic updates yet.

## Contributing and license

Please report bugs and wishes as an issue, see [CONTRIBUTING.md](CONTRIBUTING.md). Please report security issues privately, see [SECURITY.md](SECURITY.md).

The source code is under the [MIT License](LICENSE). Packages and models have their own licenses, see [THIRD_PARTY.md](THIRD_PARTY.md).
