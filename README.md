# Morph

Morph is a voice-controlled desktop agent for Windows: you talk, it looks at your screen and does the work with Claude.

https://github.com/user-attachments/assets/bd75e1ca-2dfb-4a66-a958-2f2de6185124

<img width="2240" height="380" alt="states" src="https://github.com/user-attachments/assets/e928c12e-5158-4793-b4e1-5a561dd0ed18" />

## Install

In a normal PowerShell window, not as administrator:

```powershell
irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex
```

You need:

- Windows 11, or 64-bit Windows 10 version 2004 or newer
- a microphone
- an Anthropic API key, **or** Claude Code with your own Claude account, **or** a local model through Ollama (free, much weaker)
- a few GB of disk space
- optional: an NVIDIA GPU, for much faster speech recognition

Run the same line again to update. More: [installing by hand, updating, uninstalling](docs/installation.md).

## Quick start

1. **Choose how it thinks.** The installer asks at the end: API key, Claude Code or local model.
2. **Start it** with the "Dirigent" shortcut on your desktop, or with `cd "$HOME\morph"; uv run dirigent start`. The first start downloads the speech model.
3. **Hold the right Shift key**, say "Open the calculator and work out 12 times 13", and let go. Without the key, start with "Morph, ...".
4. **Approve or discard.** When a draft card waits for you, hold right Shift and say "send it", or say "discard".
5. **Stop it at any time** with the Pause key, Esc twice, or "stop".

By default the microphone stays on and listens for the wake word. Recognition runs on your PC. "Go to sleep" turns the listening off.

"Dirigent" is the working name of Morph. The command and the shortcut still use it ([all names](docs/configuration.md#names)).

## Features

- **Sees and acts:** clicks, types, scrolls, opens programs and websites, arranges windows.
- **Shows and draws:** points at things on your screen, circles them and explains them.
- **Paints:** puts whole pictures into Paint, Word or a chat in one step.
- **Fast:** median 2.9 s from the end of a sentence to the first action, on my PC with an NVIDIA GPU ([10 tasks, all numbers](docs/ten-tasks.md)).
- **Local speech recognition:** the audio never leaves your PC, Claude gets only the text.
- **Asks first:** before it sends, deletes or installs something, it shows what it will do, and you can stop it.
- **Keeps out:** no paying, no buying, no passwords, as far as Windows tells it what is on the screen. Banks and password managers on its list are black for Claude.
- **Browser swarm (experimental):** up to four helpers research in parallel.
- **English and German.**

Morph controls your mouse and keyboard. Read [what protects you and what does not](docs/safety.md) before you rely on it.

## Documentation

| Page | What is in it |
|---|---|
| [Usage](docs/usage.md) | all voice commands and the command line |
| [Configuration](docs/configuration.md) | every setting in a table, names and files |
| [Installation](docs/installation.md) | requirements, install by hand, first start, update, uninstall |
| [How Morph talks to Claude](docs/claude.md) | API key, Claude Code, local model, costs |
| [Safety](docs/safety.md) | when it asks, what it never does, emergency stop |
| [Privacy](docs/privacy.md) | what stays on your PC, what goes to the cloud |
| [Voices and languages](docs/voices-and-languages.md) | English, German, Windows voice, Chirp, Piper |
| [Swarm](docs/swarm.md) | browser helpers and their costs |
| [Video mode](docs/video-mode.md) | recording Morph with OBS |
| [Speed](docs/speed.md) | why it is fast, how to measure it |
| [Known limits](docs/known-limits.md) | what is weak or untested |
| [Third-party licenses](docs/licenses.md) | packages and models |

## License

MIT, see [LICENSE](LICENSE). Built with Claude Code.

Author: Ruben Walther

I will answer issues from February 9, 2027. For security problems see [SECURITY.md](SECURITY.md).
