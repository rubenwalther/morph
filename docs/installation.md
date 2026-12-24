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
- "GPU" in these pages always means NVIDIA. With AMD or Intel graphics, recognition runs on the CPU: slower, only after you finished speaking, with a smaller speech model. If two sentences in a row take longer than 3 seconds, Morph switches to the next smaller one by itself.

## The install line

```powershell
irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex
```

What it does:

1. checks that Windows is 64-bit and new enough, and refuses to run as administrator,
2. installs uv if it is missing,
3. puts the code into `%USERPROFILE%\morph`,
4. installs the packages, with an NVIDIA GPU the GPU packages first (and the CPU packages if those fail),
5. installs Chromium for the swarm and a desktop shortcut,
6. asks how Morph should think. Enter skips the question; when PowerShell cannot ask, it prints the steps.

What it leaves alone:

- If `%USERPROFILE%\morph` already exists and does not contain Morph, it stops and changes nothing there.
- It never overwrites your `einstellungen.toml` or your `regeln.toml`. A different new `regeln.toml` is saved as `regeln.neu.toml` next to yours; you compare and merge it yourself.
- It removes only its own temporary download folder.

## Update

Quit the tray app (tray icon, Quit), then run the install line again. Extras you added yourself (Piper, Gemini) stay.

The shortcuts are called "Morph" since version 9. The installer replaces the older ones named "Dirigent", also in autostart. If you update with git, run `uv run python -m dirigent.app verknuepfung` once for that. The command `dirigent` still works.

Your `einstellungen.toml` stays as it is, so settings that are new in a version are not in it. The defaults in [Configuration](configuration.md) then apply. Since version 9 this includes [`vorausdenken`](privacy.md#while-you-speak): through Claude Code, a screenshot goes to Claude while you are still speaking. To change that, add the line yourself.

If you installed with git: Morph writes some voice settings into `einstellungen.toml`, so keep your changes while pulling with `git stash`, `git pull`, `git stash pop`, then `uv sync` with the same extras. Quit the tray app before and open it again afterwards.

## First start

If nothing is set up yet, Morph asks instead of stopping:

```
How should Morph think?
  [1] With credits: an API key from Anthropic, you pay only for what is used (key from console.anthropic.com)
  [2] With your own Claude subscription, through the program Claude Code (install it and log in once)
  [3] Entirely on this PC, with Ollama: free and without an account, but much weaker and slower
  [q] Quit
```

| Choice | What happens |
|---|---|
| 1 | asks for the key without showing it and stores it in the Windows Credential Manager |
| 2 | only checks that Claude Code is installed, never reads its login. If it is missing, it shows how to install it and changes nothing. |
| 3 | switches to the local model and tells you how to get Ollama and the model |

Started from the tray app, Morph asks the same thing itself, as one of the first steps below: say it or click it. A key never goes into that window. For it, a small separate dialog opens, and the key is typed hidden there too.

Change it later with `uv run morph setup api|claude-code|local`, in the app window under "What it thinks with", or by voice ("Switch to the API", "Use my subscription", "Go local").

**Then you get to know each other.** The first time it runs, Morph introduces itself and goes through eight short steps with you, in less than three minutes. You try each one instead of reading about it: hold the key and talk, give it a name and call it, say how it should address you, choose its voice and its look, give it a first small task, stop it while it counts, and say no to a practice card that looks like the real ones. Its window always shows the step you are talking about, and a click there does the same as saying it. "Skip", "Back" and "Later" work at any time. Close the window, and it goes on by voice alone. While speech recognition is still downloading, you start with the mouse, and the key comes as soon as it can hear. If the microphone does not work, it says what is wrong. "Set yourself up again" (or "Set up …" in the tray menu) repeats it. If you have used Morph before, it only offers this once.

## Install by hand

In PowerShell:

1. **Get the code:** `git clone https://github.com/rubenwalther/morph.git; cd morph`
2. **Install uv** (if missing): `irm https://astral.sh/uv/install.ps1 | iex`, then open a new PowerShell window.
3. **Install the packages:** `uv sync` (1 to 2 GB, 5 to 15 minutes), with the extras you want.
4. **Chromium for the swarm:** `uv run playwright install chromium` (about 150 MB).
5. **Choose how it thinks**, or let the first start ask.
6. **Check step by step:** `uv run morph check`. It stops at the first failing step and tells you why.
7. **Start:** `uv run morph start`, or without microphone `uv run morph start --type`. Then say or type "Check yourself": it tests everything on your PC in about a minute and writes a report ([details](usage.md#check-yourself)).
8. **Desktop shortcut and tray app:** `uv run python -m dirigent.app verknuepfung`.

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

## Uninstall

Quit the tray app first (tray icon, Quit). Then in PowerShell:

```powershell
cd "$HOME\morph"; uv run morph uninstall
```

It asks first, then removes the "Morph" shortcuts (desktop, Start menu, autostart), Morph's keys in the Windows Credential Manager and the data folder `%LOCALAPPDATA%\Dirigent`. It cannot delete the folder it runs from, so it prints that command at the end.

<details>
<summary>By hand, step by step</summary>

1. Quit the tray app completely (tray icon, Quit).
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
