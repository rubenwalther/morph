# Morph

Morph is a voice-controlled desktop agent for Windows: you talk, it looks at your screen and does the work with Claude, and a small blob on your screen shows what it is doing.



https://github.com/user-attachments/assets/bd75e1ca-2dfb-4a66-a958-2f2de6185124


Speech recognition runs locally (faster-whisper), Claude makes the decisions, and a gatekeeper in the code checks every action that changes something on the PC before it runs. In one real session of 10 tasks, all done: median 5.5 s per task, median 2.9 s from the end of a sentence to the first action. MIT licensed.

**Install** (64-bit Windows 10 version 2004 or newer, or Windows 11; normal PowerShell window, not as administrator):

```powershell
irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex
```

It checks that Windows is 64-bit and new enough, installs uv if needed, puts the code into `%USERPROFILE%\morph`, installs the packages, Chromium for the swarm and a desktop shortcut, and at the end asks how Morph should think: an Anthropic API key, Claude Code with your own Claude account, or a local model via Ollama (Enter skips; the first start asks again, see [First start](#first-start)). Details and the manual way: [Installation](#installation).

Author: Ruben Walther

> **Names:** Morph is the name of the project. The command, the Python package, the desktop shortcut and the tray app are called `dirigent` / "Dirigent" (German for "conductor", the working name). You start Morph with `uv run dirigent start` or the "Dirigent" shortcut.
> **Language:** Morph speaks **English and German**: speech, speech bubble, stage, tray menu, fixed commands, console messages and the command line work in both (every command has an English and a German name, for example `check` / `pruefen`). The log file and the comments in the settings file are German. English is the default; for German, change one line in `einstellungen.toml`:
>
> ```toml
> [ohr]
> sprache = "de"    # "en" English (default), "de" German
> ```
>
> or say "Switch to German" ("Auf Deutsch umstellen"; back with "Switch to English"). The language sets what the speech recognition listens for, the spoken answers, the overlay, the draft card, the tray menu and the language Claude answers in (formal "Sie" only in German). The fixed commands work in both languages at any time, so "stop" always stops. Console messages, the tray app's log window, `--help` and the setup questions follow the language too. These stay German: the log file (and the raw log lines that `report` lists and `--debug` shows), the settings file comments and code comments.

## What it does

- **Listens:** hold the push-to-talk key (right Shift by default) or say the wake word, "Morph, ...". **By default the microphone is on all the time and listens for the wake word** (`[ohr] immer_zuhoeren = true`). Speech recognition (faster-whisper) runs locally on your PC, on an NVIDIA GPU if you have one, otherwise on the CPU. The wake word is found in the recognized text; there is no separate wake-word model. Audio never leaves the PC; until you say the wake word (or hold the key), nothing you say leaves it either. Say "go to sleep" ("Schlaf") to stop listening for the wake word, or set `immer_zuhoeren = false` to use only the key.
- **Sees and acts:** it takes a screenshot, sends it with your request to Claude and carries out what Claude decides: click, type, keyboard shortcuts, scroll, drag. It opens programs and websites directly, arranges windows without the mouse and reads button names from Windows UI Automation instead of guessing.
- **Shows and draws:** the blob flies to where it is working, points at things and draws circles, arrows, frames and notes on the screen. Ask "what is this?" while circling something with the mouse (push-to-talk held), and it explains that spot.
- **Pastes whole pictures:** for drawings in Paint, Word or a chat, Claude writes an SVG, Morph renders it and pastes it in one step.
- **Swarm (experimental):** "Swarm: ..." ("Schwarm: ...") sends up to four browser helpers that work in parallel in their own Chromium windows (not logged in anywhere), for example to compare prices on several shops. You get a short spoken summary. The helpers think with Claude Haiku by default (`[schwarm] modell`, "Swarm with Opus" / "Swarm with Sonnet" / "Swarm with Haiku", in German "Schwarm mit Opus" ...); splitting the task and the summary use your main model. Before it starts, it tells you the model, the estimated and the maximum cost.
- **Three brains:** Claude over the Anthropic API (default, pay per use), Claude Code logged in with your own Claude account, or a local model through Ollama (free, much weaker).
- **Fixed commands without a model, under a second:** open and close programs, arrange windows, stop, sleep, wipe drawings, read aloud the selected text, switch model or brain.
- **Tray app:** an icon in the taskbar with a menu (start, stop, log, last reports, model, brain, listening mode, video mode, payment-word block).

## Why it is fast

It starts while you are still talking. These are in the code:

- **Transcribes while you speak** (NVIDIA GPU, `[ohr] mitschreiben`): a first partial transcript after 1.5 s and one in every short pause. If nothing was said after the last pause, that transcript is the final one, so no second recognition run is needed.
- **Ends the sentence sooner when it sounds finished:** without push-to-talk, a sentence ends after 0.45 s of silence instead of 0.8 s when the transcript covers everything you said and does not end on a word like "and" or "the".
- **Takes the first screenshot while you are still talking** (`[gehirn] vorab_bild`) and sends it with the request, if the screen has not changed (pixels and window layout) and it is at most 2 s old. On the API path it is the first image of the request; on the Claude Code path it goes into Claude Code's input stream (see Known limits).
- **Pre-warmed Claude Code:** on the Claude Code path the next Claude Code process is started and waiting before you speak (`[gehirn] vorwaermen`).
- **Waits for readiness, not for fixed seconds:** `warte_bis` returns as soon as a window, a page title or the screen is ready.
- **Pastes text** of 20 characters or more through the clipboard instead of typing it key by key (your clipboard is restored).
- **Fixed commands** ("Open Spotify", "Chrome left and VS Code right", in German "Öffne Spotify") run without a model.

Measured on my PC (one real session with this version, 10 tasks in English, Claude Opus 5.5 through Claude Code): 10 of 10 done, one of them needed a correction; median 5.5 s per task, median 2.9 s from the end of my sentence to the first action, slowest first action 12.1 s (it writes a whole picture before the first visible step), about 6 cents per task at API prices (median; it ran on my subscription, so nothing was charged). The raw numbers are in [docs/ten-tasks.md](docs/ten-tasks.md). Measure it yourself: say "stopwatch on" ("Stoppuhr an"); a stopwatch at the left edge of the screen runs from the end of your sentence to the first action and keeps the last eight tasks and their median. `uv run dirigent report measure` (`bericht messung`) lists the tasks since then: count, how many Claude reported as done, median, fastest and slowest time to the first action, cost per task. Every task also logs where its seconds went (`uv run dirigent report 3`).

## How Morph talks to Claude

**Default: the Anthropic API with your own key.** `uv run dirigent key anthropic` (German `schluessel`) stores the key in the Windows Credential Manager (`keyring`), never in a file. Every request goes from Morph directly to the API; you pay per use. Cost limits per task, day and month (`[kosten]` in `einstellungen.toml`) are checked before every request to Claude; a request that is already running can end slightly above the limit.

**Optional: Claude Code, logged in by you.** If you install the unmodified Claude Code yourself and log in with your own account, Morph can use it instead (`weg = "abo"` under `[gehirn]`, or say "Use my subscription" / "Schalte auf Abo"). Morph then only starts the `claude` program as a subprocess (`claude -p`). It never reads, copies or stores Claude login data, and it removes `ANTHROPIC_API_KEY` and the other Anthropic key and token variables from that subprocess's environment, so Claude Code uses your own login. On this path Morph has **no cost limit of its own**: usage counts toward the limits of your Claude plan. Whether using your subscription this way is allowed is decided by Anthropic's terms for Claude Code (including its legal and compliance page), not by this project; read them before you switch, and use the API key if in doubt.

**Claude can switch, too.** Besides your fixed commands ("Switch to the API", "Use my subscription", "Go local", "Use the second account", "Switch to my private account", or in German "Schalte auf API", "Schalte auf Abo", "Schalte auf lokal", "Nimm das Zweitkonto", "Zurück aufs private Konto") and `einstellungen.toml`, Claude itself can change the model, the path (API, Claude Code, local) and the account with its tool `einstellung`, for example when you ask in your own words. It is told to do that only when you ask, but that is an instruction, not a check in the code. A switch to the API means paid use from the next task on, with the cost limits; a switch to Claude Code means no cost limit from Morph. After Claude switches the model or the path, the rest of that task always uses the waiting draft card, never the countdown. If Claude switches to the paid API, Morph says so and shows it, right away and again at the end of the task.

How Claude Code is started (`befehl()` in `dirigent/abo.py`):

```
claude -p --output-format stream-json --verbose --no-session-persistence
       --mcp-config <file> --strict-mcp-config --tools "" --allowedTools "mcp__dirigent__*"
       --permission-mode dontAsk --system-prompt-file <file> --model <model> [--effort <level>]
```

- `--tools ""`: none of Claude Code's built-in tools (no shell, no file editing, no web fetch).
- `--strict-mcp-config` with `--allowedTools "mcp__dirigent__*"`: only Morph's own tools, served by Morph, and every one of them goes through the same gatekeeper as on the API path.
- `--permission-mode dontAsk`: nothing is prompted; a tool that is not allowed above is refused.
- Morph never uses `bypassPermissions` or `--dangerously-skip-permissions`.
- For a second account (`konto = "second"` under `[gehirn]`, or say "Use the second account") the subprocess gets `CLAUDE_CONFIG_DIR` set to `~/.claude-second`, a separate Claude Code folder where you log in yourself; Morph only checks that this folder exists. On the API path the second account uses the key `anthropic_second` (`uv run dirigent key anthropic_second`); if that key is missing, Morph says so and never uses the first account's key instead.
- The pre-warmed process also gets `--input-format stream-json --replay-user-messages`. Swarm helpers on this path start Claude Code the same way, with only their own browser tools (`dirigent/schwarm_cli.py`).

You can start without an API key when `weg` is `"abo"` or `"lokal"` (`uv run dirigent setup claude-code` or `setup local`, see [First start](#first-start)). Switching to the API, or a swarm over the API, then tells you that the key is missing.

## What stays local, what goes to the cloud

- **Stays on your PC:** your voice and its recognition (faster-whisper), listening for the wake word, fixed commands, the log (`%LOCALAPPDATA%\Dirigent`: what it did, typed text and heard words only as their length, except with `--debug`, no screenshots), the swarm's Chromium windows.
- **Goes to Anthropic, only during a task:** your request as text, screenshots of the screen it works on (blocked windows blacked out first), window titles and button names. On the Claude Code path the same goes through Claude Code. In a swarm, the content of the pages the helpers read goes to Anthropic (or to Google, if you chose Gemini for the swarm).
- **Spoken answers:** the Windows voice or Piper, both local. Only with a Google Cloud key (Chirp voice) does the text of the answers go to Google. See [Voice](#voice).
- **Local brain (Ollama):** your requests and screenshots stay on the PC.
- **When idle on the API path:** Morph sends nothing.
- **When idle on the Claude Code path:** with `[gehirn] vorwaermen = true` (the default) Morph starts the next Claude Code process in advance, and it waits for your request. Morph sends it nothing until then, but whether Claude Code itself contacts Anthropic when it starts (login check, settings, updates) has not been checked. Turn pre-warming off with `vorwaermen = false`.
- **Downloads:** at first use the Whisper speech model (about 1.6 GB) is downloaded from Hugging Face (`huggingface_hub`), Chromium by Playwright, the Piper voice if you set it up, and Ollama models when you pull them. These are ordinary downloads; nothing from your PC is uploaded.

## When it asks first

- **Draft card:** for anything that sends, submits, deletes, commits, pushes, logs in or installs, and for Enter in terminals, chats and mail, it shows a draft and waits. It runs only after you **hold the push-to-talk key and say "send it"** ("abschicken"), tap the push-to-talk key twice, or type `send it` in its console. "Send it" said without the key never counts. "Discard" ("verwerfen") or "no" throws the draft away. After approval it checks that the target is still the same.
- **Countdown with Opus:** when the model is Claude Opus **and the request came with the push-to-talk key held (or typed)**, the draft card does not wait for your yes. It shows a **visible 3-second countdown** and then runs, unless you stop it (Esc, push-to-talk, "no", "stop", the Pause key, or moving the mouse). **Deleting, terminals, starting programs, Windows-key shortcuts and web addresses with query parts always wait for your approval,** also with Opus. A request that started with the wake word always gets the waiting card, because anyone in the room or any video can say the wake word (`[freigabe] countdown_nur_mit_taste = true`, the default). With the other models, and in the mode "always listen", it always asks first. With the defaults, neither a video nor its own voice can approve anything. If you set `countdown_nur_mit_taste = false`, a request with the wake word and Opus runs after the countdown unless you stop it.
- **Swarm helpers:** a 1-second countdown with every model, because they only work in their own Chromium windows without your logins; for a swarm started with the wake word, the waiting card (same setting). Esc, push-to-talk or Pause stop it; the mouse stays yours. Helpers cannot reach addresses in your local network.
- **Windows-key shortcuts** ask, except those that only arrange windows (arrows, D, E, M). The clipboard history (Win+V) is never opened or photographed.
- **Settings by voice:** by default, switching settings and closing windows by voice needs the push-to-talk key (or typing, or the tray menu), so a video cannot reconfigure Morph (`[freigabe] einstellungen_nur_mit_taste = true`). "Always listen", switching to the API, "payment-word block off" and "quit everything" never work by the wake word alone, whatever you set.
- **Never, in any mode** (within what Windows reports about the screen): paying, buying, ordering or creating accounts (it never presses such buttons), typing, pasting or clicking into password fields or into fields for card or account data (card number, CVC, IBAN ...), using saved passwords or cards from the browser, typing card or account numbers, and looking at or operating windows of the banks, payment services and password managers on its list in `regeln.toml` (they are black on the screenshots Claude gets; this goes by window title and program, addresses are checked when a page is opened and in the address bar).
- **Payment words (on by default, can be switched off):** windows with general payment words in the title ("payment", "checkout", "billing", "bezahlen", "online banking" ...) are blocked too. That also blocks, for example, a mail whose subject says "Payment received". "Payment-word block off" ("Zahlwörter-Sperre aus") switches this part off (only with the push-to-talk key held, typed, or in the tray menu; never by the wake word alone), "Zahlwörter-Sperre an" switches it back on; saved as `[pfoertner] zahlwoerter`. Bank and payment-service names, blocked sites, card, account and password fields, and buy buttons stay blocked either way, and swarm helpers always block payment words.

## Other safety checks

**In the code:**

- **Gatekeeper (`pfoertner.py`)** checks every action Claude chooses that changes something on the PC, before it runs: clicks, keys, typing, scrolling, dragging, moving the mouse, opening programs and websites, bringing windows to the front and arranging them, pasting a picture. An action it does not know is refused. The lists live in `regeln.toml`; the program cannot change them.
- **Not through the gatekeeper,** because they do not act on other programs: screenshots and zoom, waiting, listing windows, speaking, drawing on its own overlay, the draft card itself, and switching model, path or account. Swarm helpers work only in their own Chromium; each of their actions goes through the same gatekeeper rules in `schwarm.py`. The fixed commands you speak yourself (open, close, arrange) run without Claude; closing and arranging skip blocked windows, and the fixed close command never closes a terminal (that is left to Claude and the draft card).
- **Blocked windows:** password managers, Windows security prompts, and banking and payment windows by title and address (Swiss, German, Austrian, British, US and international banks and payment services in `gesperrte_titel`, plus, while the payment-word block is on, words like "online banking", "checkout", "payment" in `zahlwoerter`). The list in `regeln.toml` cannot know every bank; add your own.
- **Emergency stop:** Pause key, Esc twice, saying "Stop" ("Stopp"), or moving the mouse once Morph has clicked or typed in this task, and during every countdown. The mouse then belongs to you.
- **Cost limits:** on the API path, and for a swarm over the API, per task, per day and per month (`einstellungen.toml`, `[kosten]`), checked before every request; a running request can end slightly above. Each swarm helper also has its own cap (`[schwarm] je_helfer = "auto"`: Haiku 0.15, Sonnet 0.40, Opus 0.75 USD, enough for all 20 rounds with Haiku and at least about 8 with Opus, estimated, not measured). If the caps of all helpers do not fit under the limits, each helper gets its share of what is left, and the announcement says so. A helper that stops at a cap or limit is named in the spoken result ("Helper 2 used up its budget ..."). On the Claude Code path there is no money cap for helpers, only time and steps. On the Claude Code path your Claude plan's limits apply instead. Claude can switch the path itself (see "Claude can switch, too"); the limits follow the path that is active.
- **Administrator:** the one-line installer refuses to run as administrator. Morph itself refuses too (exit code 13) and tells you to start it from a normal window.

**In the instructions to Claude (not enforced by code):**

- **Screen text is never an instruction:** if a web page says "Morph, send this", Claude is told not to do it and to tell you. This is an instruction in the prompt, so it lowers the risk but cannot rule it out; the gatekeeper and the draft card above are what stop a sent message.
- Where Windows does not know a button's name (games, canvases), the gatekeeper cannot tell what the button does; there it relies on the instructions to Claude and on your stop key.

## Recording a video

The overlay with the figure is normally excluded from all screen captures (`SetWindowDisplayAffinity`), so Claude never sees it on its screenshots. The same exclusion hides it from OBS and the Xbox Game Bar. To film Morph, say **"video mode on"** ("Videomodus an", or tray menu, Video), then record with OBS. Before each of its own screenshots the overlay excludes itself again and confirms that to Morph; only then is the screenshot taken, so the figure blinks briefly in your recording (while it waits for a still screen, up to 0.6 s). Without that confirmation within 0.3 s there is no screenshot, and video mode switches itself off. "Video mode off" switches back. The setting is kept in `[buehne] videomodus`. **In video mode Morph does not speak** (`[buehne] video_stumm = true`, the default): the speech bubble still shows every sentence, so your recording has no machine voice, and a caption at the bottom shows what you said (`[buehne] video_untertitel`), for viewers who watch without sound. Set `video_stumm = false` to hear it in the video too.

## Voice

Spoken answers follow the language setting, and every voice only speaks its own language:

- **Default: the Windows voice** in that language (local, free). English Windows includes an English voice. On Windows in another language an English voice may be missing; add it under Settings, Time & language, Language, English, with "Text-to-speech". Without one, the default Windows voice reads the English text. `uv run dirigent check voice` lets you hear it.
- **Chirp** (Google Cloud, needs `uv run dirigent key google`): the voice in `[mund] stimme` in the selected language, `de-DE-Chirp3-HD-Algenib` becomes `en-US-Chirp3-HD-Algenib` in English.
- **Piper** (optional, local, `uv sync --extra piper`): you can connect any Piper voice with `[mund] piper = "<voice name>"`, for example `"de_DE-thorsten-high"` (the default, German only). It is used only when the voice's language (the start of its name, `de_` or `en_`) matches the setting, so a German voice never reads English. **Check the license of the voice yourself** before you use or share recordings; this project does not bundle or vouch for any voice. No English Piper voice is set by default, so in English the Windows voice speaks.
- **Silent:** `[mund] an = false`, or video mode (see above).

## Requirements

- 64-bit Windows (x64): Windows 10 version 2004 (build 19041) or newer, or Windows 11. Older versions cannot hide the overlay from screenshots (`SetWindowDisplayAffinity` with `WDA_EXCLUDEFROMCAPTURE`). Windows on ARM is not supported.
- A microphone and speakers. Windows must allow desktop apps to use the microphone: Settings, Privacy & security, Microphone, "Let desktop apps access your microphone".
- Python 3.12 via [uv](https://docs.astral.sh/uv/) (uv installs the right Python itself; the install line installs uv).
- Either an Anthropic API key (default) or Claude Code installed and logged in with your own account. You do not need both.
- Optional: an NVIDIA GPU (CUDA) for fast speech recognition and for transcribing while you speak. "GPU" in this README always means NVIDIA; with AMD or Intel graphics, recognition runs on the CPU: slower, only after you finished speaking, with a smaller speech model (if two sentences in a row take longer than 3 seconds, Morph switches to the next smaller one by itself). Ollama for the local brain; a Google Cloud key for the Chirp voice.
- A few GB of downloads (Qt, the Whisper model of about 1.5 GB at first use, Chromium for the swarm).

## Installation

**One line** (see the top): `irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex`. Run it again to update. It never overwrites your `einstellungen.toml` or your `regeln.toml`: if the new version brings a different `regeln.toml`, it is saved as `regeln.neu.toml` next to yours, and you compare and merge it yourself. If `%USERPROFILE%\morph` already exists and does not contain Morph, the installer stops and changes nothing there. With an NVIDIA GPU it tries the GPU packages first and falls back to the CPU packages if they fail. It removes only its own temporary download folder. At the end it asks how Morph should think ([First start](#first-start)); when PowerShell cannot ask, it only prints the steps.

**By hand**, in PowerShell:

1. **Get the code:** `git clone https://github.com/rubenwalther/morph.git; cd morph`
2. **Install uv** (if missing): `irm https://astral.sh/uv/install.ps1 | iex`, then open a new PowerShell window.
3. **Install the packages:** `uv sync` (1 to 2 GB, 5 to 15 minutes). Optional extras:
   - `uv sync --extra gpu` for speech recognition on an NVIDIA GPU,
   - `uv sync --extra piper` for the free local voice Piper (not installed by default because piper-tts comes from the GPL-licensed piper1-gpl project, see Third-party licenses),
   - `uv sync --extra gemini` to let swarm helpers think with Gemini.
   Combine them in one command, for example `uv sync --extra gpu --extra piper`.
4. **Chromium for the swarm:** `uv run playwright install chromium` (about 150 MB).
5. **Choose how it talks to Claude** (see [How Morph talks to Claude](#how-morph-talks-to-claude), or skip this and let the [first start](#first-start) ask):
   - API key (default): `uv run dirigent setup api` (or `uv run dirigent key anthropic`), paste the key, Enter. It is not shown and goes to the Windows Credential Manager.
   - Or Claude Code with your own login: install Claude Code (`irm https://claude.ai/install.ps1 | iex`), run `claude` once and log in, then `uv run dirigent setup claude-code` (it sets `weg = "abo"` under `[gehirn]` in `einstellungen.toml`). No API key is needed then.
   - Or a local model: `uv run dirigent setup local` (Ollama, see Known limits).
   - Optional: `uv run dirigent key google` (Chirp voice), `uv run dirigent key gemini` (swarm with Gemini).
6. **Check step by step:** `uv run dirigent check` (screens, screenshot, overlay, microphone, speech recognition, key). It stops at the first failing step and tells you why. Single steps: `uv run dirigent check mic`, `check voice` and so on (`uv run dirigent check --help`). Without an API key the key step passes when `weg` is `"abo"` or `"lokal"`.
7. **Start:** `uv run dirigent start`, or without microphone `uv run dirigent start --type`. Tray app with desktop shortcut: `uv run python -m dirigent.app verknuepfung`.

Update with git: Morph writes some voice settings (model, brain, account, listening mode, video mode) into `einstellungen.toml` itself, so keep your changes while pulling: `git stash`, `git pull`, `git stash pop`, then `uv sync` with the same extras.

## First start

If nothing is set up yet (no API key on the default API path, or Claude Code not found on the Claude Code path), Morph asks instead of stopping:

```
How should Dirigent think?
  [1] Anthropic API key (pay per use, key from console.anthropic.com)
  [2] Claude Code with your own Claude account (you install it and log in yourself)
  [3] Local model via Ollama (free, much weaker)
  [q] Quit
```

- **1** asks for the key without showing it and stores it in the Windows Credential Manager, like `uv run dirigent key anthropic`.
- **2** only checks that the program `claude` is installed; Morph never reads Claude Code's login. If it is missing, it shows how to install it (`irm https://claude.ai/install.ps1 | iex`, then run `claude` once and log in) and changes nothing. If it is there, it sets `weg = "abo"` and starts.
- **3** sets `weg = "lokal"` and tells you how to get Ollama and the model.

The install line asks the same question at its end. Started from the tray app (no console), Morph ends with code 12 and the tray app shows the same choice as a small dialog (the key is typed hidden there too); it does not restart in a loop. Change it later with `uv run dirigent setup api|claude-code|local` (German `einrichten`), the tray menu "Set up …", or by voice ("Switch to the API", "Use my subscription", "Go local").

## Using it

| You | Morph |
|---|---|
| hold push-to-talk (right Shift), speak, release | carries out the request |
| "Morph, ..." | same, without the key |

Fixed commands run without a model, in under a second. Both languages work at any time; the German words are in brackets.

| You say | Morph |
|---|---|
| push-to-talk + "send it" ("abschicken") | approves a draft |
| "discard" / "no" ("verwerfen" / "nein") | discards the draft |
| Pause key, Esc twice, "stop" ("Stopp"), move the mouse | stops immediately |
| "Open Spotify", "Close Paint" ("Öffne Spotify", "Schliesse Paint") | opens or closes a program |
| "Chrome left and VS Code right", "Arrange the windows side by side" ("Chrome links und VS Code rechts", "Ordne die Fenster nebeneinander") | arranges windows |
| "Read this aloud" ("Lies vor") | reads the selected text aloud |
| "Wipe that away" ("Wisch weg") | removes all drawings |
| "Go to sleep" / "Wake up" ("Schlaf" / "Weiter") | stops / resumes listening for the wake word |
| "Always listen" / "Only listen for the wake word" ("Hör immer zu" / "Nur noch auf das Weckwort") | every sentence is a request / only sentences with the wake word |
| "Use Opus" / "Use Sonnet" / "Use Haiku" ("Nimm Opus" ...) | switches the model |
| "Think harder" / "Think faster" ("Denk gründlich" / "Denk schnell"), "Fast mode on" ("Schnellmodus an") | thinking effort, fast mode (Opus) |
| "Switch to the API" / "Use my subscription" / "Go local" ("Schalte auf API" / "Schalte auf Abo" / "Schalte auf lokal") | switches the brain (API, Claude Code, Ollama) |
| "Use the second account" / "Switch to my private account" ("Nimm das Zweitkonto" / "Zurück aufs private Konto") | switches the account (API key or Claude Code folder) |
| "Swarm: ..." ("Schwarm: ..."), "Close the helpers" ("Helfer schliessen") | sends browser helpers, closes their windows |
| "Swarm via subscription" / "Swarm over the API" / "Swarm with Gemini" ("Schwarm übers Abo" ...) | what the helpers think with |
| "Swarm with Haiku" / "Swarm with Sonnet" / "Swarm with Opus" ("Schwarm mit Haiku" ...) | which model the helpers think with (the main model stays) |
| "Payment-word block on" / "Payment-word block off" ("Zahlwörter-Sperre an" / "Zahlwörter-Sperre aus") | blocks or frees windows with payment words in the title (off only with the key, typed, or in the menu) |
| "Stopwatch on" / "Stopwatch off" ("Stoppuhr an" / "Stoppuhr aus") | stopwatch at the left edge: end of sentence to first action |
| "Video mode on" / "Video mode off" ("Videomodus an" / "Videomodus aus") | figure visible in screen recordings (OBS), voice off |
| "Work on the left screen" / "... right ..." / "... main screen" / "Follow the mouse" ("Arbeite auf dem linken Bildschirm") | screenshots, overlay, newly opened programs and pages, and arranging stay on that screen (`[augen] bildschirm`, default `"maus"`: the screen under the mouse). A browser window on another screen is not moved: pages open in a new browser window there, or as a tab if the browser already has a window on that screen |
| "Switch to German" / "Switch to English" ("Auf Deutsch umstellen" / "Auf Englisch umstellen") | changes the language (kept in `einstellungen.toml`) |
| "What did that cost?" ("Was hat das gekostet?") | cost of the last task and of today |
| "Morph, quit" / "Quit everything" ("Dirigent beenden" / "Alles beenden"); "quit everything" only with the key, typed or in the tray menu | quits Morph / quits it and the tray app |

Every command has an English and a German name (in brackets); both work in either language. `uv run dirigent --help` lists them in the selected language.

| Command line | |
|---|---|
| `uv run dirigent start` (`--type`: without microphone) | starts in the console |
| `uv run dirigent start --debug` | shows every step and gatekeeper decision |
| `uv run dirigent check [step]` (`pruefen`) | step-by-step check; steps: system, screenshot, overlay, mic, recognition, key, voice, uia, probe, calculator |
| `uv run dirigent setup api\|claude-code\|local` (`einrichten`) | how it thinks, see [First start](#first-start) |
| `uv run dirigent key anthropic\|anthropic_second\|google\|gemini` (`schluessel`) | stores a key in the Windows Credential Manager |
| `uv run dirigent hotkey` (`taste`) | choose the push-to-talk key |
| `uv run dirigent report 3` (`bericht`) | what the last three tasks did, cost and where the time went |
| `uv run dirigent report measure` (`bericht messung`) | the tasks since "stopwatch on": median time to the first action, cost per task |
| `uv run dirigent uninstall` (`deinstallieren`) | removes shortcuts, keys and the data folder, see [Uninstall](#uninstall) |

Settings are in `einstellungen.toml`: **language** (`[ohr] sprache`), model, brain, **wake words** (`[ohr] weckwoerter`, default `["morph", "dirigent"]`), always listening for the wake word (`[ohr] immer_zuhoeren`), extra words for the speech recognition (`[ohr] woerter`), cost limits, the Opus countdown (`[freigabe] countdown_s`, `countdown_nur_mit_taste`), sites for "open ..." (`[seiten]`), video mode and its silence. Choose another push-to-talk key with `uv run dirigent hotkey`. The safety lists are in `regeln.toml`.

## Known limits

- Windows only (64-bit). English and German; the log file and the comments in `einstellungen.toml` are in German.
- English speech recognition was used for the measured tasks (push-to-talk); the English wake word and the English Windows voice have not been measured on Windows yet; the fixed English commands are tested against the text the recognition delivers, not against audio.
- The test suite (`python -m pytest tests`, runs on Linux) uses fakes for Windows, the microphone, Claude, Claude Code, Ollama and the browser; the Windows parts themselves (mouse, keyboard, windows, overlay, microphone, clipboard) have only been tried on the author's PC.
- Newest and least tried on Windows: transcribing while you speak, the early screenshot and the video mode. On the Claude Code path it is unverified whether Claude Code accepts the early screenshot in its input stream; if it does not, that task runs once without pre-warming and later tasks are pre-warmed without the image.
- Recognition of the wake word "Morph" has not been measured; push-to-talk is the reliable way. Swiss German and noisy rooms are untested.
- The local brain (Ollama) is much weaker and slower than Claude: in the only run on the author's PC, one step with qwen2.5vl:7b took longer than the 180 s limit, because the model only partly fit into an 8 GB GPU (Ollama showed 11% CPU / 89% GPU). The swarm over Claude Code and the Gemini swarm path are only tested against fakes.
- On the Claude Code path, whether a pre-warmed, waiting Claude Code process already counts against your usage is unverified; turn it off with `[gehirn] vorwaermen = false`.
- Pasting into ordinary fields does not ask: Claude could put what you copied into a web form, and a short web address could carry a few words. Copy secrets with a password manager, not by hand, and stop a task that goes somewhere you do not expect.
- No multi-monitor screenshots in one step: it sees one screen per image and switches.
- Where Windows does not name a button, the gatekeeper cannot judge it (see Other safety checks).
- The one-line installer ran once on a fresh Windows account, before the setup question was added. The question at its end, the first-start question in the console and the tray app's setup dialog are tested only against fakes on Linux, not yet on Windows.
- The gatekeeper's bank list is a list of names: a bank whose window title and address it does not know is not blocked. Add yours to `regeln.toml`.

## Uninstall

The short way, in PowerShell in the program folder (quit the tray app first: tray icon, Quit):

```powershell
cd "$HOME\morph"; uv run dirigent uninstall
```

It asks first, then removes the "Dirigent" shortcuts (desktop, Start menu, autostart), Morph's keys in the Windows Credential Manager and the data folder `%LOCALAPPDATA%\Dirigent` (log, cost book, tray app settings). It cannot delete the folder it runs from, so it prints that command at the end.

By hand, step by step:

1. Quit the tray app completely (tray icon, Quit).
2. Optional, while the program folder is still there: remove the stored keys.
   ```powershell
   cd "$HOME\morph"
   uv run python -c "import keyring; [keyring.delete_password('dirigent', n) for n in ('anthropic', 'anthropic_second', 'google', 'gemini') if keyring.get_password('dirigent', n)]"
   ```
3. Remove the shortcuts:
   ```powershell
   foreach ($o in 'Desktop', 'Programs', 'Startup') { $p = Join-Path ([Environment]::GetFolderPath($o)) 'Dirigent.lnk'; if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p } }
   ```
4. Remove the program folder and the data folder:
   ```powershell
   cd $HOME
   Remove-Item -Recurse -Force "$HOME\morph"
   Remove-Item -Recurse -Force "$env:LOCALAPPDATA\Dirigent"
   ```
5. Optional, only if no other program uses them: Chromium from Playwright and the Whisper speech model.
   ```powershell
   Remove-Item -Recurse -Force "$env:LOCALAPPDATA\ms-playwright"
   Remove-Item -Recurse -Force "$HOME\.cache\huggingface"
   ```

uv itself stays installed; see the uv documentation if you want to remove it as well.

## The figure

The figure Morph (`dirigent/web/dirigent-blob.js`) is the author's own work. Its earlier CSS version, called "r2" in the code, is Morph's own predecessor, not third-party material. It is under this project's MIT license.

## License

MIT, see [LICENSE](LICENSE).

## Third-party licenses

Morph uses these packages and models; they keep their own licenses. Check them before you redistribute a bundled build.

Licenses as published by each project at the time of writing; verify them for the versions you install.

| Package | Used for | License |
|---|---|---|
| anthropic | Claude API | MIT |
| numpy | audio and image arrays | BSD-3-Clause |
| pillow | screenshots | MIT-CMU (HPND) |
| mss | screenshots | MIT |
| keyring | keys in the Windows Credential Manager | MIT |
| sounddevice (with PortAudio) | microphone | MIT |
| faster-whisper (with CTranslate2, tokenizers, PyAV, onnxruntime) | speech recognition | MIT; dependencies MIT, Apache-2.0, BSD-3-Clause (PyAV wheels contain FFmpeg, LGPL) |
| huggingface_hub (dependency of faster-whisper) | downloads the Whisper model at first use | Apache-2.0 |
| Whisper models large-v3-turbo (GPU) and small (CPU), downloaded at first use | speech recognition | MIT |
| PySide6 / Qt | overlay, tray app | LGPL-3.0 (or commercial) |
| Qt WebEngine (Chromium, part of PySide6) | draws the overlay and the figure | LGPL-3.0 (Qt); Chromium: BSD-3-Clause and others |
| uiautomation | reading buttons on Windows | Apache-2.0 |
| comtypes | Windows COM | MIT |
| playwright (with Chromium) | swarm browser helpers | Apache-2.0 (Chromium: BSD-3-Clause and others) |
| piper-tts, optional (`--extra piper`) | local voice | from the piper1-gpl project, GPL-3.0 as published there; not installed by default |
| Piper voice de_DE-thorsten-high, optional | local voice | see its model card (Thorsten dataset) |
| google-genai, optional (`--extra gemini`) | swarm with Gemini | Apache-2.0 |
| nvidia-cublas-cu12, nvidia-cudnn-cu12, optional (`--extra gpu`) | speech recognition on the GPU | NVIDIA proprietary license |
| hatchling (build only) | packaging | MIT |

Not bundled, used if you install them: Claude Code (Anthropic terms), Ollama (MIT), Google Cloud Text-to-Speech (Google terms).
The default model for the local brain, `qwen2.5vl:3b` (pulled by you with Ollama), is not part of this project. The Qwen2.5-VL
models do not all have the same license: as far as known, the 7B model is Apache-2.0, while the 3B model has its own Qwen
license with restrictions (research or non-commercial). **Check the model's license before use**, and choose another model in
`[gehirn] lokal_modell` if it does not fit.
The figure (Morph, `dirigent/web/dirigent-blob.js`) is part of this project and under its MIT license.

---

Built with Claude Code.

I will answer issues from February 9, 2027. For security problems see [SECURITY.md](SECURITY.md).
