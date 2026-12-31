# Installation

[Back to the README](../README.md)

## Requirements

| | |
|---|---|
| Windows | 64-bit (x64): Windows 10 version 2004 (build 19041) or newer, or Windows 11. Not on ARM. |
| Sound | a microphone and speakers |
| Brain | an Anthropic API key, or Claude Code with your own account, or Ollama. You need only one. |
| Python | 3.12, installed by [uv](https://docs.astral.sh/uv/); the install line installs uv |
| Downloads | a few GB: packages, Chromium for the swarm, and the speech model at first use (about 1.6 GB with an NVIDIA GPU, about 0.5 GB without) |
| Optional | an NVIDIA GPU (CUDA), a Google Cloud key for the Chirp voice |

- Older Windows versions cannot hide the overlay from screenshots.
- Windows must allow desktop apps to use the microphone: Settings, Privacy & security, Microphone, "Let desktop apps access your microphone".
- "GPU" in these pages always means NVIDIA. With AMD or Intel graphics, recognition runs on the CPU: slower, only after you finished speaking, with a smaller speech model. The first start shows how long a sentence takes on your PC, and offers the next smaller model if it takes longer than 3 seconds. Later, after two such sentences in a row, Morph switches by itself, unless you said "Leave it".

## Opening PowerShell

Press the Windows key, type `powershell` and press Enter. That is the window meant by "in PowerShell", here and in Morph itself. Start it just like that, not with "Run as administrator". Copy a line from here, click into the window, press Ctrl+V and then Enter. A "new PowerShell window" is the same again: What you just installed is only found in a new one.

## The install line

In PowerShell:

```powershell
irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex
```

What it does:

1. checks that Windows is 64-bit and new enough, and refuses to run as administrator,
2. installs uv if it is missing,
3. puts the code into `%USERPROFILE%\morph`,
4. installs the packages, with an NVIDIA GPU the GPU packages first (and the CPU packages if those fail). If they do not load, it stops here and says what is missing,
5. sets the language to German if your Windows is in German and this is the first time (otherwise it is English; [change it later](voices-and-languages.md)), installs Chromium for the swarm and a desktop shortcut,
6. asks how Morph should think. Enter skips the question; when PowerShell cannot ask, it prints the steps.

What it leaves alone:

- If `%USERPROFILE%\morph` already exists and does not contain Morph, it stops and changes nothing there.
- It never overwrites your `einstellungen.toml` or your `regeln.toml`. Everything the new version blocks applies anyway. A different new `regeln.toml` is saved as `regeln.neu.toml` next to yours, in case you want the pages it newly allows.
- It removes only its own temporary download folder.

## Update

Quit Morph first: right-click its icon next to the clock, "Quit everything". Windows 11 may hide the icon behind the small arrow there. Then run the install line again. Extras you added yourself (Piper, Gemini) stay.

The shortcuts are called "Morph" since version 0.9.0. The installer replaces the older ones named "Dirigent", also in autostart. If you update with git, run `uv run python -m morph.app verknuepfung` once for that. The command `dirigent` still works.

Your `einstellungen.toml` stays as it is, so settings that are new in a version are not in it. The defaults in [Configuration](configuration.md) then apply. Since version 0.9.0 this includes [`vorausdenken`](privacy.md#while-you-speak): through Claude Code, a screenshot goes to Claude while you are still speaking. To change that, use the switch "Think along while you speak" in the app window.

If you installed with git: Morph writes some voice settings into `einstellungen.toml`, so keep your changes while pulling with `git stash`, `git pull`, `git stash pop`, then `uv sync` with the same extras. Quit the tray app before and open it again afterwards.

## First start

If nothing is set up yet, Morph asks instead of stopping:

```
How should Morph think?
With 1 and 2, what you say goes to Anthropic as text, together with pictures of your screen, never the sound. With 3, both stay on this PC.
  [1] With credits you load first: an API key from Anthropic, you pay only for what is used (key from console.anthropic.com)
  [2] With your own paid Claude subscription, through the program Claude Code (install it and log in once)
  [3] Entirely on this PC, with Ollama: free and without an account, but much weaker and slower
  [q] Quit
```

| Choice | What happens |
|---|---|
| 1 | asks for the key without showing it and stores it in the Windows Credential Manager |
| 2 | only checks that Claude Code is installed, never reads its login. If it is missing, it shows how to install it and changes nothing. Whether you are signed in shows with the first task that needs Claude, and the first steps ask you for one. If you are not, Morph brings you back to this question. |
| 3 | switches to the local model, once Ollama runs and has it. If not, it says how to get them. |

To prepare 2, in PowerShell: `irm https://claude.ai/install.ps1 | iex`, then open a new PowerShell window, type `claude`, sign in, and leave it with `/exit`. A free Claude account is not enough. To prepare 3: `winget install Ollama.Ollama`, start Ollama, then `ollama pull qwen2.5vl:3b` (about 3 GB). [What works without Claude](claude.md#the-local-model).

Started from the tray app, Morph asks the same thing itself, as one of the first steps below: say it or click it. A key never goes into that window. For it, a small separate dialog opens, and the key is typed hidden there too.

Change it later with `uv run morph setup api|claude-code|local`, in the app window under "What it thinks with", or by voice ("Switch to the API", "Use my subscription", "Go local").

**Then come three steps to click.** They are in the app window, and it does not talk by itself while they are open ([not yet tried on a real Windows PC](known-limits.md#what-has-run-on-windows)):

1. **Microphone.** A bar moves when you say something. If it does not, choose another microphone there.
2. **Talking.** Hold the key and say any sentence. It shows what it understood and how long that took, and does nothing with it. If it took longer than 3 seconds, it offers a smaller speech model: faster, but it mishears more often.
3. **Its voice.** Click, and it says one sentence.

It starts to listen only when the speech model is loaded. Until then the window shows what is loading and how far it is; you can already hear its voice. If the download fails, there is a button to try again. "Skip" and "Later" work at any time, and each step can be repeated, there or in the settings under Listening ("Check microphone, key and voice"). A sentence you say in these steps never leaves your PC. The exception: if a task is running or a card is waiting, what you say goes there, and the window says so.

The last page says that pictures of your screen go to Anthropic for a task, with a [switch for the early one](privacy.md#while-you-speak). "Later" takes you to that page, too.

**After that you can get to know each other.** That is an offer at the end of the three steps, not something you have to do. Morph introduces itself and goes through the rest with you. You try each thing instead of reading about it: give it a name and call it, say how it should address you, choose its voice and its look, give it a first small task, stop it while it counts, and say no to a practice card that looks like the real ones. Its window always shows the step you are talking about, and a click there does the same as saying it. Before the first task it says that pictures of your screen go to Anthropic, and there is a [switch for the early one](privacy.md#while-you-speak). "Skip", "Back" and "Later" work at any time. Close the window, and it goes on by voice alone. "Set yourself up again" (or "Set up …" in the tray menu) repeats it. If you have used Morph before, it only offers this once.

## Install by hand

In PowerShell:

1. **Get the code:** `git clone https://github.com/rubenwalther/morph.git; cd morph`
2. **Install uv** (if missing): `irm https://astral.sh/uv/install.ps1 | iex`, then open a new PowerShell window.
3. **Install the packages:** `uv sync` (1 to 2 GB, 5 to 15 minutes), with the extras you want.
4. **Chromium for the swarm:** `uv run playwright install chromium` (about 150 MB).
5. **Choose how it thinks**, or let the first start ask.
6. **Check step by step:** `uv run morph check`. It stops at the first failing step and tells you why.
7. **Start:** `uv run morph start`, or without microphone `uv run morph start --type`. Then say or type "Check yourself": it tests everything on your PC in about a minute and writes a report ([details](usage.md#check-yourself)).
8. **Desktop shortcut and tray app:** `uv run python -m morph.app verknuepfung`.

Extras for step 3. Combine them in one command, for example `uv sync --extra gpu --extra piper`:

| Command | What it adds |
|---|---|
| `uv sync --extra gpu` | speech recognition on an NVIDIA GPU |
| `uv sync --extra piper` | the free local voice Piper (GPL-licensed, so not installed by default, see [licenses](licenses.md)) |
| `uv sync --extra gemini` | lets swarm helpers think with Gemini |

Commands for step 5:

| Brain | Commands |
|---|---|
| API key (default) | `uv run morph setup api` or `uv run morph key anthropic`, paste the key, Enter |
| Claude Code | install it (`irm https://claude.ai/install.ps1 \| iex`), run `claude` once and log in, then `uv run morph setup claude-code` |
| Local model | `uv run morph setup local` |

Optional keys: `uv run morph key google` for the Chirp voice, `uv run morph key gemini` for a swarm with Gemini.

Single checks: `uv run morph check mic`, `uv run morph check voice` and so on (`uv run morph check --help`). Without an API key the key step passes when you use Claude Code or the local model.

## If it does not start

Morph says why, in the app window or in PowerShell, and does not try again by itself.

- **"einstellungen.toml, line 158: ..."** That line in the settings file is wrong. Morph starts anyway, uses the default for that line and says so. It never becomes less strict that way: a broken line cannot allow it more, and of two spending limits the lower one counts. A mistyped or missing heading, `[koste]` instead of `[kosten]`, counts as the one it was meant to be. If a whole section is gone, it says which one. The start page of the app shows the line and what applies there now, with a button that opens the file. Changing that setting in the app repairs the line too. If you would rather have a new file: rename it and run the install line again.
- **"regeln.toml, line ..."** This file holds what you blocked yourself. If a line there cannot be read, Morph does not start, because nobody knows what it was meant to block. The button opens it. Correct that line, save, and turn Morph on again.
- **"The speech recognition is installed but doesn't load"** Windows usually lacks the Microsoft Visual C++ runtime. Install [vc_redist.x64.exe](https://aka.ms/vs/17/release/vc_redist.x64.exe) from Microsoft (Windows asks for permission) and start again. If the installer stopped with this, run the install line again.
- **"Claude Code is not signed in"** Run `claude` once in PowerShell and sign in there. Morph never sees that login.
- **No microphone:** Windows, Settings, Privacy & security, Microphone. Desktop apps have to be allowed. Until then Morph keeps running, you can type to it, and the start page of the app has a button that opens this setting. It listens as soon as you allow it.

Anything else: "Copy your log" copies what it wrote, and problems can be reported under [Issues](https://github.com/rubenwalther/morph/issues). Read the log before you post it; it can contain what you said.

## Uninstall

Morph is not in the list of apps in the Windows settings. Quit it first (right-click its icon next to the clock, "Quit everything"). Then in PowerShell:

```powershell
cd "$HOME\morph"; uv run morph uninstall
```

It asks first, then removes the "Morph" shortcuts (desktop, Start menu, autostart), Morph's keys in the Windows Credential Manager and the data folder `%LOCALAPPDATA%\Dirigent`. It cannot delete the folder it runs from, so it prints that command at the end, and those for the browser and the speech model, which other programs may share.

<details>
<summary>By hand, step by step</summary>

1. Quit the tray app completely (tray icon, "Quit everything").
2. Optional, while the program folder is still there: remove the stored keys.
   ```powershell
   cd "$HOME\morph"
   uv run python -c "import keyring; [keyring.delete_password('dirigent', n) for n in ('anthropic', 'anthropic_second', 'google', 'gemini') if keyring.get_password('dirigent', n)]"
   ```
3. Remove the shortcuts:
   ```powershell
   foreach ($o in 'Desktop', 'Programs', 'Startup') { foreach ($n in 'Morph.lnk', 'Dirigent.lnk') { $p = Join-Path ([Environment]::GetFolderPath($o)) $n; if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p } } }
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

</details>

uv itself stays installed; see the uv documentation if you want to remove it as well.
