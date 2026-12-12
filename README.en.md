# LocalSteno

*[Deutsche Fassung](README.md)* · **Full guide as PDF: [LocalSteno-Guide-EN.pdf](docs/LocalSteno-Guide-EN.pdf)** · [Anleitung auf Deutsch (PDF)](docs/LocalSteno-Anleitung-DE.pdf)

LocalSteno turns speech into text entirely on your own computer. It consists of two companion apps that share settings, word lists and recognition models:

- **Live transcription** writes down conversations as they happen. Your own voice comes in through the microphone (“Me”), the other side's voice through the sound your computer plays (“Other side”), for example from a video call. If you like, a local language model summarises the conversation afterwards.
- **Dictation** types for you in any program: hold a key, speak, let go, and the text appears in the active window.

Both programs use [Whisper](https://github.com/openai/whisper) and run on Windows, macOS and Linux. There is no account, no cloud and no usage tracking.

**Install:** [Windows](docs/windows.en.md) · [macOS](docs/macos.en.md) · [Linux](docs/linux.en.md) · [Overview & models](#install)

![Live transcription in dark mode with an invented conversation](docs/bilder/live-transkription-en.png)

> **Status:** pre-release 0.9.0 – tested on real hardware with Windows, macOS (Apple silicon) and Ubuntu Linux. The interface is available in English and German; English, German and many other languages are recognised.

**Why I built LocalSteno.** I wanted to take notes during conversations and dictate text in everyday work without sending audio or content to any cloud, so I originally built this tool for my own use. As pre-release 0.9.0, LocalSteno is ready for daily use, though not polished in every corner yet. If you give it a try, I would love to hear about your experience, questions or bug reports in [GitHub Issues](https://github.com/InsurChris/LocalSteno/issues).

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
- **Learning.** If Whisper misheard a word, correct it in the text, select the passage and trigger learning with your shortcut (on a Mac also from the menu). Dictation compares your selection with the last dictation and suggests matching corrections in the “Learn corrections” window; whatever you tick is remembered permanently for both dictation and live transcription. Shortcuts and platform details are covered in the [Windows](docs/windows.en.md), [macOS](docs/macos.en.md) and [Linux](docs/linux.en.md) guides.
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

When several people speak on the other side of a call, LocalSteno automatically groups their turns by speaker (Other side A, B, C …):

- **Live during the conversation (all systems):** works out of the box on any computer, even without a graphics card. The first time you switch it on, LocalSteno makes a one-time download of a small speaker model (about 40 MB, verified by checksum) powered by [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx).
- **Optional post-meeting pass (higher accuracy):** after stopping, LocalSteno can reassign speakers across the full conversation more precisely – on Windows and Linux optionally with a local NVIDIA NeMo setup (`nvidia/Nemotron-3-Diarization` for up to 8 speakers or `nvidia/diar_streaming_sortformer_4spk-v2.1` for up to 4 speakers), and on a Mac optionally with a dedicated offline helper for Apple silicon. Even here, no audio file is ever written to disk: the audio stays in memory and is discarded afterwards. If the extra pass fails or is not set up, the live assignment is simply kept. Setup details are in the [Windows](docs/windows.en.md), [macOS](docs/macos.en.md) and [Linux](docs/linux.en.md) guides.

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

In normal operation, no audio is written to disk: LocalSteno processes speech exclusively in memory and saves only the text transcript. An audio file is created only if you explicitly enable “Record my own microphone audio” or “Measuring mode”; both switches reset to off after every recording and on every restart.

**In practice:** tell everyone involved openly beforehand, obtain their consent and keep transcripts as lean as possible. The checkbox “Everyone involved has consented” supports this – no recording starts without it. For a detailed legal and data protection overview (recording laws, GDPR, supervisory guidance; not legal advice), see **[Privacy and the law](docs/privacy.en.md)**.

## Limits

- Speech recognition makes mistakes, including with names, numbers and negations. Check anything important.
- Speaker separation is an estimate, especially for meetings in one room over one microphone.
- Summaries are written by an AI language model. It may omit, misweight or invent content; the built-in check does not catch everything. Check every summary against the transcript before sharing it or relying on it.
- So far, the summary check for invented duties only understands German wording; approvals, agreements, numbers, years and dates are checked in both languages.
- There are no ready-made installers or automatic updates yet.

## Contributing and license

Please share bugs, feature wishes, questions or feedback via [GitHub Issues](https://github.com/InsurChris/LocalSteno/issues); see [CONTRIBUTING.md](CONTRIBUTING.md) as well. Please report security issues privately, see [SECURITY.md](SECURITY.md).

The source code is under the [MIT License](LICENSE). Packages and models have their own licenses, see [THIRD_PARTY.md](THIRD_PARTY.md).

Legal notice / Imprint: [froehlich-versichert.com/impressum](https://froehlich-versichert.com/impressum)
