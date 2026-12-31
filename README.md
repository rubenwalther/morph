# Morph

[![Windows](https://github.com/rubenwalther/morph/actions/workflows/windows.yml/badge.svg)](https://github.com/rubenwalther/morph/actions/workflows/windows.yml)

https://github.com/user-attachments/assets/b9c5f83b-e865-43e3-98d5-f1ec82037da9

Morph is a voice assistant for Windows. Hold a key and say what you want. It looks at your screen and does it with mouse and keyboard, or explains it on a board over your screen. Claude does the thinking; speech recognition runs on your PC.

Python 3.12, Qt WebEngine (PySide6), Win32 through ctypes, UI Automation, faster-whisper, plain JavaScript. For developers: [how it is built](#how-it-is-built), [how it is tested](#how-it-is-tested), [security model](#security-model).

<img width="2240" height="380" alt="states" src="https://github.com/user-attachments/assets/e928c12e-5158-4793-b4e1-5a561dd0ed18" />

## Five tasks that work

They need only what [has run every day](docs/known-limits.md#what-has-run-on-windows) on the author's PC. Say them your way, in English or German.

| You say | What happens |
|---|---|
| "Open the calculator and work out 12 times 13" | It opens it and types. |
| "Open the Wikipedia article about the von Neumann architecture" | The page opens. |
| "Chrome left and VS Code right" | The windows go there at once, without Claude. |
| "Write that I am ten minutes late" | It types that into the open chat. A card shows it first. |
| "How does a heat pump work?" | It draws on the board and talks you through it. Interrupt it whenever you like. |

## How it protects you

- **You see it first.** Before it sends, deletes or installs something, a card shows what it will do. Deleting, installing and any text you have not seen yet wait for your yes. What you asked for word for word goes ahead after a second.
- **You can stop it at any time:** Esc twice, the Pause key, or "stop". Move the mouse, and it lets go.
- **It does not pay, buy or type passwords,** as far as Windows says what is on the screen and a button says what it does. Windows of the banks and password managers on its list are black for it.

None of this is a guarantee: [what protects you and what does not](docs/safety.md).

## What leaves your PC

- **Never the sound.**
- **Your sentence as text and pictures of your screen** go to Anthropic. If it thinks through Claude Code, the first picture goes out **while you are still speaking to it**, even if you then only say "Open Spotify". The switch "Think along while you speak" in the settings turns that off.
- **Neither of the two,** if you choose the local model.

The microphone stays on and listens for "Morph, ...", on your PC. "Go to sleep" turns that off. More: [Privacy](docs/privacy.md).

## What you need

- Windows 11, or 64-bit Windows 10 version 2004 or newer, on an Intel or AMD processor (not ARM)
- a microphone, and speakers or headphones
- a few GB of disk space
- one way for it to think:
  - Claude Code with your own paid Claude subscription, **or**
  - an Anthropic API key. You load credit first and pay per use. It stops at 1 USD per task, 5 per day and 40 per month unless you change that, **or**
  - a local model through Ollama. It is free and much weaker: [what works without Claude](docs/claude.md#the-local-model)

You do not need an NVIDIA GPU. Without one, a smaller speech model runs on the processor, and a sentence takes longer. The first start measures it on your PC, and offers a smaller model if it takes too long.

## How it is tested

- **The suite.** More than 17,000 automated checks in 280 files, each file in a process of its own. They run the real program against stand-ins for Windows, the microphone and Claude; the pages of the overlay run in a real Chromium. `ruff` and `mypy` check the whole program on every push.
- **On Windows.** The same suite runs on a Windows machine at GitHub on every push (the badge at the top). A fence around the tests blocks everything that would reach outside: a test that forgot its stand-in fails, instead of moving the mouse or closing a window. Before the suite starts, the fence has to prove that it holds.
- **Random tests.** `tests/zufall.py` starts the real main program and throws random events at it, at bad moments: sentences, clicks, stops, crashes of Claude, windows that vanish. The clock runs faster. After every burst it checks what must always hold: it comes to rest, nothing happens after "stop", no lock stays taken, no sentence is lost, the clipboard is back, the overlay shows what the program believes, and the next sentence is accepted. It also records the order in which locks are taken, and reports two threads that could block each other even if they did not this time.
- **On your PC.** "Check yourself" tests more than 25 things with the real microphone, screen and keyboard and writes a report.

```powershell
uv run --with pytest python tests/run_all.py        # the suite, every file in its own process
uv run python tests/zufall.py --start 1 --runs 50   # fifty random runs
```

What the tests cannot tell is in [Known limits](docs/known-limits.md): whether something feels right, and what only a real microphone or GPU shows.

## Install

1. Press the Windows key, type `powershell` and press Enter. A window opens that waits for text. (Start it just like that, not with "Run as administrator".)
2. Copy this line, click into that window, press Ctrl+V and then Enter:

```powershell
irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex
```

3. Leave the window open for 5 to 15 minutes. At the end it asks how Morph should think. After that, start it with the "Morph" icon on your desktop.

Run the same line again to update. More: [installing by hand, updating, uninstalling](docs/installation.md).

## First start

1. **Three steps to click.** It checks the microphone, lets you hold the key and say one sentence, and plays its voice. You can skip each of them. The first time it downloads a speech model and shows how far it is. [More](docs/installation.md#first-start).
2. **Hold the right Shift key**, say "Open the calculator and work out 12 times 13", and let go.
3. **Approve or discard.** When a card waits for you, click its button, or hold right Shift and say "yes" or "no".
4. **Settings and quitting:** click the Morph icon next to the clock. Windows 11 may hide it behind the small arrow there. A right click on it has "Quit everything". The cross at the figure only puts the figure away, and Morph keeps listening for its name.

"What can you do?" lists more. "Check yourself" tests more than 25 things on your PC and writes a report.

## How it is built

One Python process listens, thinks and acts. A second one draws the transparent overlay, so a stuck drawing never holds up the rest.

```mermaid
flowchart LR
  you([You]) -->|"voice, or typed"| hearing
  subgraph pc [Your PC]
    hearing["audio/hearing.py<br>talk key, wake word, Whisper"] --> understanding["language/understanding.py<br>stop, approval, fixed commands"]
    understanding --> orchestrator["core/orchestrator.py<br>connects everything"]
    orchestrator --> brain["brain/<br>Claude or a local model"]
    brain -->|tool calls| toolbox["tools/<br>carries them out"]
    toolbox --> gatekeeper{"safety/gatekeeper.py<br>allowed, ask, forbidden"}
    gatekeeper -->|ask| card["safety/approval_card.py<br>shows it to you"]
    gatekeeper -->|allowed| hands["desktop/<br>mouse, keyboard, windows"]
    card -->|your yes| hands
    hands --> eyes["desktop/eyes.py<br>screenshot after the action"]
    eyes --> brain
    orchestrator --> stage["overlay/, web/<br>figure, board, cards"]
    orchestrator --> voice["audio/voice.py<br>speech"]
  end
  brain <-->|"text and screenshots"| claude[(Claude)]
```

| Folder | What is in it |
|---|---|
| `morph/safety/` | the gatekeeper, the approval card, and what a yes covers |
| `morph/brain/` | Claude, over the API or Claude Code, and the local model |
| `morph/audio/`, `morph/language/` | hearing and speaking; what a sentence means, decided without a model |
| `morph/desktop/` | windows, mouse, keyboard, screenshots, and what Windows says about a program |
| `morph/overlay/`, `morph/graphics/` | figure, board and notes; 3D models, formulas and curves |
| `morph/reflex/`, `morph/tasks/`, `morph/helpers/` | reflexes; workflows, watching and long tasks; browser helpers |
| `morph/core/` | the main program, split by topic: starting a task, speaking, stopping, settings |
| `morph/tools/` | the tools Claude can call, and the checks before each of them |
| `morph/web/` | the overlay and the app window: plain JavaScript and CSS, no framework, no build step |
| `tests/` | the test suite, with the stand-ins for Windows, the microphone and Claude |

Fixed commands ("Chrome left", "stop") run without a model; only if one of them breaks does Claude get the sentence. The Windows calls are plain `ctypes` with declared argument types.

## Security model

The model is not trusted. What it reads on the screen may be written by a stranger, so the rules are in the code, not in the prompt:

1. **One gate.** Every action Claude chooses that changes something on the PC passes `gatekeeper.py`. From the action, the window in front and what Windows says about the target it answers: allowed, ask, or forbidden. An action it does not know is forbidden. Browser helpers, reflexes and connected chats go through the same gate.
2. **Your words decide, not the model's.** Whether you asked for exactly this is decided by comparing your own sentence with the name Windows gives the button or the recipient. What Claude claims plays no part.
3. **Text from outside is data.** Pages, files, mails and chats are marked as such and cannot give permissions or change settings.
4. **A yes counts for one thing.** It needs the key, a click, or your voice under narrow conditions. It covers this one target, which is checked again right before the action.
5. **Some things are always forbidden:** password and card fields, buttons that pay or buy, and the windows of the banks and password managers on its list.
6. **Add-ons get only what they are given.** They run in a process of their own, with an environment from a list of allowed variables.

Attacks that once got through are tests now: [`tests/test_haerten.py`](tests/test_haerten.py) and the files `tests/test_angriffe*.py`.

Limits of this model, and what is only an instruction to Claude: [Safety](docs/safety.md). Problems: [SECURITY.md](SECURITY.md).

## Known limits

- Windows only, English and German.
- What has run every day, what a few times and what never, on one PC, is listed in [what has run on Windows](docs/known-limits.md#what-has-run-on-windows).
- It needs Claude for anything beyond the fixed commands; the local model is much weaker.
- Banks, password managers and what is on their windows are found by a list of names. A program that is not on the list and does not tell Windows about its fields is not recognised.
- Voice approval cannot tell voices apart.

## Experiments

There is more in it that has not proven itself yet: things it tries, learns or does on its own. What has hardly been tried is [off at first](docs/configuration.md#on-at-the-start-off-at-first). Ask for it, and it offers to turn it on. Click the Morph icon next to the clock, open the settings and choose Experiments. Each part has its own switch there, and you can turn it off again at any time. What each one does is in [Usage](docs/usage.md), what has run on Windows so far and what has not is in [Known limits](docs/known-limits.md#what-has-run-on-windows).

## Documentation

| Page | What is in it |
|---|---|
| [Usage](docs/usage.md) | all voice commands, board, notes, long tasks, your documents, workflows, the command line |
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

Here and there you will still read "dirigent", the old working name: the data folder and your stored keys keep it ([all names](docs/configuration.md#names)).

## How it was made

The idea, the decisions about behaviour and safety, and the testing on a real PC are mine. Most of the code was written with the help of Claude Code.

Author: Ruben Walther

## License

MIT, see [LICENSE](LICENSE).

