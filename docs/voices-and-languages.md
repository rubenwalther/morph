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

Swiss German is untested.

## Voices

Every voice only speaks its own language.

| Voice | Where it runs | How to get it |
|---|---|---|
| **Windows voice** (default) | on your PC, free | included in Windows for its own language |
| **Chirp** | Google Cloud | `uv run dirigent key google`, voice in `stimme` under `[mund]` |
| **Piper** | on your PC, free | `uv sync --extra piper`, voice in `piper` under `[mund]` |
| **Silent** | | `an = false` under `[mund]`, or [video mode](video-mode.md) |

`uv run dirigent check voice` lets you hear the current one.

- **Windows voice:** on Windows in another language an English voice may be missing. Add it under Settings, Time & language, Language, English, with "Text-to-speech". Without one, the default Windows voice reads the English text.
- **Chirp:** the voice follows the language, `de-DE-Chirp3-HD-Algenib` becomes `en-US-Chirp3-HD-Algenib` in English.
- **Piper:** you can use any Piper voice, for example `"de_DE-thorsten-high"` (the default, German only). It speaks only when the start of its name (`de_` or `en_`) matches the language. No English Piper voice is set by default, so in English the Windows voice speaks.
- **Check the license of a Piper voice yourself** before you use or share recordings; this project does not bundle or vouch for any voice.
