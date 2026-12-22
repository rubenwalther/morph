# Morph

Morph is a voice-controlled desktop agent for Windows: you talk, it looks at your screen and does the work with Claude. It can also explain things by drawing on a board over your screen. Speech recognition runs on your PC, and before it sends, deletes or installs something, it shows you what it will do.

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

By default the microphone stays on and listens for the wake word. Recognition runs on your PC. "Go to sleep" turns the listening off. "Always listen" (with push-to-talk) lets you talk without the key and without the wake word.

"Dirigent" is the working name of Morph. The command and the shortcut still use it ([all names](docs/configuration.md#names)).

## Features

What it does:

- **Sees and acts:** clicks, types, scrolls, opens programs and websites, arranges windows.
- **Shows and draws:** points at things on your screen, circles them and explains them.
- **Board:** formulas (LaTeX), matrices, graphs, tables, lists, bar charts, timelines, diagrams, sketches, 3D models that turn, open up and let you fly to a part, and code, on a dark board over your screen. It looks for free space itself, or you say "Board bottom right" or "Make the board smaller", also in the middle of an explanation.
- **Teacher mode (experimental):** ask "How does a heat pump work?" and it explains step by step, one spoken sentence per step while the drawing appears. At the end it asks you a question.
- **Shows you how (experimental):** "Show me how to export a PDF" marks the place, waits until you clicked there yourself, and glides on to the next one.
- **Marks that stay put (experimental):** a mark on your screen moves along with its window, hides while covered and fades when Morph is no longer sure of the place.
- **Notes:** "Write down milk and bread", later "tick off the milk". A note stays on the screen across requests and restarts. "Delete my notes" works without a model, so also when your Claude quota is used up.
- **Paints:** puts whole pictures into Paint, Word or a chat in one step.
- **Browser swarm (experimental):** up to four helpers research in parallel.
- **Long tasks (experimental):** "Long task: sort my downloads by subject" keeps going until everything is done or a [limit](docs/configuration.md#dauer-long-tasks) is reached. Whatever needs your approval still waits for your yes.
- **Persistent mode (experimental):** after "Persistent mode on", every request you make with push-to-talk or by typing runs until it is done, with no limit on time or cost per task (your daily and monthly API limits still apply). The figure turns violet. For a single request, just say "keep trying until you find it".
- **Folder mode (experimental):** "Folder mode Linear Algebra" answers from that folder only, in its terms and notation, and names file and page.
- **Learns workflows (experimental):** say "Watch me: file an invoice", show it, say "done". Later: "Run the workflow file an invoice for October". It talks you through it first, and one yes with push-to-talk covers [what you agreed on](docs/safety.md#workflows-and-habits).
- **Habits (experimental):** "From now on always answer in one sentence".
- **Connects to a Claude chat (experimental):** with push-to-talk, "Connect to the chat", and it knows what your Claude Code chat knows. "Ask the chat how far it is" talks to it. After `uv run dirigent connect`, a chat can also [speak and listen through Morph](docs/usage.md#connect-to-a-claude-chat).
- **Everyday things (experimental):** what you say during a task is done afterwards, a card can be approved in your own words ("yes, do it"), Morph answers questions about itself, and "Voice off" mutes it ([details](docs/usage.md#while-it-works-and-between-requests)).

How it works:

- **Fast:** median 2.9 s from the end of a sentence to the first action, on my PC with an NVIDIA GPU ([10 tasks, all numbers](docs/ten-tasks.md)).
- **Local speech recognition:** the audio never leaves your PC. Claude gets the text, and screenshots while it works ([privacy](docs/privacy.md)).
- **Model and effort by voice:** "Use Opus", "Think more", "Set effort to max" (five levels, higher is slower and uses more). "Use Fable" is experimental and costs twice as much as Opus.
- **Asks first:** before it sends, deletes or installs something, it shows what it will do, and you can stop it.
- **Keeps out:** no paying, no buying, no passwords, as far as Windows tells it what is on the screen. Banks and password managers on its list are black for Claude.
- **Watches memory:** checks free RAM and NVIDIA GPU memory before it starts something big, starts fewer swarm helpers when space is short, and unloads the local model when memory gets low. `uv run dirigent check memory` is a stress test for your PC.
- **English and German.**

The board, teacher mode, "Show me how", notes, long tasks, persistent mode, folder mode and workflows need Claude, not the local model. The board, teacher mode, notes, long tasks and the memory check are not systematically tested on Windows yet. Persistent mode, folder mode, workflows, habits, "Show me how", the moving marks, the figure's new looks, the chat connection and the everyday things have not been run on Windows at all ([known limits](docs/known-limits.md)).

Morph controls your mouse and keyboard. Read [what protects you and what does not](docs/safety.md) before you rely on it.

## Documentation

| Page | What is in it |
|---|---|
| [Usage](docs/usage.md) | all voice commands, board, notes, long tasks, persistent mode, folder mode, workflows, the command line |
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
| [What is new](docs/changelog.md) | the versions and what they brought |
| [Third-party licenses](docs/licenses.md) | packages and models |

## License

MIT, see [LICENSE](LICENSE). Built with Claude Code.

Author: Ruben Walther

I will answer issues from February 9, 2027. For security problems see [SECURITY.md](SECURITY.md).
