# LocalSteno on a Mac

*[Deutsche Fassung](macos.md)*

LocalSteno needs a Mac with Apple silicon and macOS 14.2 or later; earlier versions cannot record system audio. Recognition runs on the Apple chip (Metal) and is therefore fast even without a separate graphics card.

## Set up

1. Install Python 3.11 to 3.13 (recommended: 3.12 or 3.13), for example from [python.org](https://www.python.org/downloads/macos/).
2. Open Terminal, change to the program folder and run `./packaging/macos/installieren.sh`.

The script builds the two apps “Transkription” and “Diktat” on your Mac and puts them in `~/Applications`. This takes a few minutes. If the Xcode tools with the SDK for macOS 26 are installed, Apple Intelligence can write summaries too. Internet is only needed for this setup and the one-time download of the recognition model; after that both apps work completely offline.

## Permissions

macOS asks for some permissions at first start. You can find them later under “System Settings → Privacy & Security”:

| Program | Permission | What for |
|---|---|---|
| both | Microphone | your voice |
| Transkription | Screen & System Audio Recording | the other side's audio; the screen itself is not recorded |
| Diktat | Input Monitoring | detect the dictation key |
| Diktat | Accessibility (from macOS 27 “Device Control and Data Access”) | paste the text |

The apps are only signed for your Mac (“ad hoc”). After a rebuild, macOS therefore asks for the permissions again. With your own code signing certificate this does not happen: `LOCALSTENO_SIGNATUR="Name of the certificate" ./packaging/macos/installieren.sh`.

## Live transcription

Without headphones the microphone picks up the speaker. LocalSteno removes this echo; headphones still give a better result. Post-meeting speaker reassignment is still disabled / in preparation on a Mac in this release (0.9.0, a solution without audio files on disk will follow later); live speaker separation works just as on the other systems. Besides Ollama and LM Studio, the built-in Apple Intelligence can write summaries.

## Dictation

Dictation sits as a dot in the menu bar. Hold the dictation key, speak, let go. The default is fn + Delete or the period on the number pad; in the menu under “Settings → Dictation key” you can choose, for example, the right Option or Command key or a custom key. Dictation pastes via the clipboard and restores its previous content. With “Recognise long dictations while speaking”, even a long text is ready shortly after you let go.

**Learning.** If Whisper misheard a word, correct it in the text, select the corrected passage and press **Control + dictation key**. This works with any dictation key you chose; if your dictation key is itself a Control key, use the menu item instead. Alternatively choose “Learn correction from selection” in the menu while the program with the selection stays in front. In the “Learn corrections” window, tick what should be replaced automatically from now on; the pairs are added to `namenskorrekturen.txt` or `personennamen.txt`. Dictation briefly copies the selection with Command + C and needs the “Accessibility” permission for that (from macOS 27 “Device Control and Data Access”), which it already has for pasting. You can switch learning off under “Settings → Learn with Control + dictation key”.

## Word lists and templates

The “Templates …” button in live transcription opens `~/Library/Application Support/LocalSteno/prompts/`. It contains the word lists `namenskorrekturen.txt`, `personennamen.txt`, `fachbegriffe.txt` and `halluzinationen.txt` as well as the summary templates as Markdown files. What belongs in each file is explained in the [README](../README.en.md#word-lists-and-your-own-templates).

## If something does not work

- **No system audio:** check the “Screen & System Audio Recording” permission for “Transkription” and restart the app.
- **Dictation does not paste:** check the “Accessibility” or “Device Control and Data Access” permission for “Diktat”. After you switch it on, the app restarts itself.
- **Program logs** (without conversation content): `~/Library/Application Support/LocalSteno/logs`

## Remove

Switch off automatic start in dictation, delete both apps from `~/Applications` and the folder `~/Library/Application Support/LocalSteno`. Recognition models are in `~/.cache/huggingface`.
