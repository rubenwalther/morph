# Voices and languages

[Back to the README](../README.md)

## Languages

Morph speaks English (default) and German. Say "Switch to German" ("Auf Deutsch umstellen") or "Switch to English", or change one line in `einstellungen.toml`:

```toml
[ohr]
sprache = "de"    # "en" English (default), "de" German
```

| Follows the language | Works in both at any time | Always German |
|---|---|---|
| speech recognition, spoken answers, Claude's answers | the fixed voice commands | the log file |
| overlay, draft card, tray menu | the command names (`check` / `pruefen`) | the comments in `einstellungen.toml` |
| console, `--help`, setup questions | | the code comments |

**One sentence, one language.** Say a whole sentence in the other language and that task is answered in it: answer, voice, speech bubble, board, card and follow-up question. After that the setting applies again. "Mach einen Commit im neuen Tab" stays German, and short sentences like "Okay" or "Open Spotify" never switch anything.

- **Speech recognition** notices the other language only with an NVIDIA GPU and from about two seconds of speech. Without one it writes everything down in the selected language, so say "Switch to German" first. This part has only been tested against a stand-in, not with a real microphone.
- **What you hear and what it writes are separate.** "Explain this in German" is answered in German. "Write the email in German" gives you a German email, and Morph keeps talking the way you do.
- **Buttons keep their name.** In an English program Morph says "Commit changes", also in a German sentence.

Swiss German is untested.

## Voices

Every voice only speaks its own language, and one answer keeps one voice. The German Piper and Windows voices get common English words (Commit, Tab, GitHub) spelled the way they should sound; what you read stays correct.

| Voice | Where it runs | How to get it |
|---|---|---|
| **Windows voice** (default) | on your PC, free | included in Windows for its own language |
| **Chirp** | Google Cloud | `uv run morph key google`, voice in `stimme` under `[mund]` |
| **Piper** | on your PC, free | `uv sync --extra piper`, voice in `piper` under `[mund]` |
| **Silent** | | `an = false` under `[mund]`, or [video mode](video-mode.md) |

`uv run morph check voice` lets you hear the current one.

**Choose by ear:**

| You say | In German | What happens |
|---|---|---|
| "Let me hear other voices" | "Lass mich andere Stimmen hören" | plays two to four voices with the same sentence and a number |
| "The second one" / "Keep yours" | "Die zweite" / "Bleib bei deiner" | takes that one / leaves it as it is |
| "Use a female voice" / "Use a man's voice" | "Nimm eine Frauenstimme" / "Nimm eine Männerstimme" | changes at once if there is one on your PC |
| "Speak slower" / "Speak faster" | "Sprich langsamer" / "Sprich schneller" | changes how fast it speaks, and keeps it |
| "What voice are you using?" | "Welche Stimme hast du?" | says its name |

The choice counts for one language, so you can have one voice for German and another for English. If Morph could download a better one, it says which and how big it is, and starts only after your yes. Other Piper voices need `uv sync --extra piper` once.

- **Windows voice:** on Windows in another language an English voice may be missing. Add it under Settings, Time & language, Language, English, with "Text-to-speech". Without one, the default Windows voice reads the English text.
- **Chirp:** the voice follows the language, `de-DE-Chirp3-HD-Algenib` becomes `en-US-Chirp3-HD-Algenib` in English.
- **Piper:** you can use any Piper voice, for example `"de_DE-thorsten-high"` (the default, German only). It speaks only when the start of its name (`de_` or `en_`) matches the language. No English Piper voice is set by default, so in English the Windows voice speaks. To change that, put an `en_...onnx` file and its `.onnx.json` into the `piper` folder in the data folder, next to the German one.
- **Check the license of a Piper voice yourself** before you use or share recordings. Each voice has its own, in the file `MODEL_CARD` next to it in [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices), also the ones Morph offers. This project does not bundle or vouch for any voice.
