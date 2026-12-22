# Configuration

[Back to the README](../README.md)

Most settings can be changed by voice or in the tray menu. Everything else is in `einstellungen.toml` in the program folder. Restart Morph after editing it.

## Names

Morph is the name of the project. "Dirigent" (German for "conductor") was the working name, and the code still uses it.

| Name | What it is |
|---|---|
| Morph | the project, the figure and the wake word |
| `dirigent` | the command and the Python package |
| "Dirigent" | the desktop shortcut and the tray app |
| `einstellungen.toml` | your settings (German for "settings") |
| `regeln.toml` | the safety lists (German for "rules"): blocked windows, programs and sites, and `stumme_programme`, the programs in which [persistent mode](safety.md#persistent-mode) may click without knowing the buttons |
| `%USERPROFILE%\morph` | the program folder |
| `%LOCALAPPDATA%\Dirigent` | the data folder: log, cost book, tray app settings, notes, workflows, habits, corrections, text of folders read in folder mode ([details](privacy.md#files-on-your-pc)) |

API keys are in none of these files. They are in the Windows Credential Manager.

## Changing a setting

- By voice, for example "Use Opus" or "Video mode on" ([all commands](usage.md)). Morph writes the new value into `einstellungen.toml` itself.
- In the file: the section names and comments are German, the tables below explain every key.
- The program cannot change `regeln.toml`. You can, for example to add your bank.
- Updating with the install line never overwrites either file.

## `[gehirn]`: how it thinks

| Key | Default | Meaning |
|---|---|---|
| `weg` | `"api"` | `"api"` (pay per use), `"abo"` (Claude Code with your account) or `"lokal"` (Ollama) |
| `konto` | `"privat"` | `"privat"` or `"second"` (a second account) |
| `lokal_modell` | `"qwen2.5vl:3b"` | the Ollama model for `"lokal"` |
| `modell` | `"claude-sonnet-5-5"` | or `"claude-opus-5-5"` (smarter, about twice the price), `"claude-haiku-5-5"` (very cheap, weaker), `"claude-fable-5-2"` (experimental, twice the price of Opus) |
| `gruendlichkeit` | `"low"` | thinking effort: `"low"`, `"medium"`, `"high"`, `"xhigh"` or `"max"`; higher is slower and uses more of your quota or credits |
| `schnell` | `false` | fast mode, twice the price, Opus only |
| `bild_nach_aktion` | `true` | sends a new screenshot right after each action |
| `bild_tokens` | `1600` | size of the screenshots for Claude, 400 to 4784 |
| `einfuegen_ab` | `20` | pastes text of this length or longer instead of typing it; `0` always types |
| `max_runden` | `40` | most rounds per task |
| `vorwaermen` | `true` | starts the next Claude Code process in advance |
| `vorab_bild` | `true` | takes the first screenshot while you are still talking |

More: [How Morph talks to Claude](claude.md), [Speed](speed.md).

## `[kosten]`: cost limits in USD

| Key | Default | Meaning |
|---|---|---|
| `je_auftrag` | `1.00` | per task; in a long task and in persistent mode per pass |
| `je_tag` | `5.00` | per day |
| `je_monat` | `40.00` | per month |

They apply to the API, not to Claude Code ([details](claude.md#costs)). The daily and monthly limits also stop a request in persistent mode.

## `[tasten]`: keys

| Key | Default | Meaning |
|---|---|---|
| `sprechen` | `"rshift"` | push-to-talk; choose another one with `uv run dirigent hotkey` |
| `stopp` | `"pause"` | emergency stop; Esc twice always works too |

## `[ohr]`: listening

| Key | Default | Meaning |
|---|---|---|
| `sprache` | `"en"` | `"en"` English or `"de"` German, for everything it says and shows |
| `immer_zuhoeren` | `true` | listens for the wake word; `false` uses only the key |
| `modus` | `"morph"` | `"morph"`: only sentences with the wake word; `"immer"`: every sentence is a request |
| `weckwoerter` | `["morph", "dirigent"]` | the wake words, in lower case |
| `woerter` | `""` | names the recognition should know, separated by commas |
| `modell` | `"large-v3-turbo"` | speech model on an NVIDIA GPU |
| `modell_cpu` | `"small"` | speech model without an NVIDIA GPU |
| `mitschreiben` | `true` | transcribes while you speak (NVIDIA GPU only) |
| `mikrofon` | `""` | part of the microphone's name; empty follows the default microphone of Windows, also when you plug in another one while Morph runs |

## `[mund]`: speaking

| Key | Default | Meaning |
|---|---|---|
| `an` | `true` | `false` turns the voice off, the speech bubble then shows what it would say; "Voice off" and "Voice on" change this line |
| `stimme` | `"de-DE-Chirp3-HD-Algenib"` | Google Chirp voice, only with a Google key; follows the language |
| `zeichen_je_monat` | `400000` | most characters per month for the Chirp voice |
| `piper` | `"de_DE-thorsten-high"` | Piper voice, only if Piper is installed |

More: [Voices and languages](voices-and-languages.md).

## `[freigabe]`: approval

| Key | Default | Meaning |
|---|---|---|
| `warten_s` | `120` | how long a draft waits for you, in seconds |
| `bedenkzeit_s` | `5` | how long you can still cancel after "send it" |
| `countdown_s` | `3` | length of the countdown with Opus |
| `countdown_nur_mit_taste` | `true` | countdown only for requests with the push-to-talk key or typed ones |
| `einstellungen_nur_mit_taste` | `true` | changing settings and closing windows by voice needs the push-to-talk key |

Read [Safety](safety.md) before you change the last two.

## `[schwarm]`: browser helpers

| Key | Default | Meaning |
|---|---|---|
| `weg` | `"api"` | `"api"`, `"abo"` (one Claude Code per helper) or `"gemini"` |
| `max_helfer` | `4` | 1 to 4 |
| `modell` | `"claude-haiku-5-5"` | the model the helpers think with |
| `gruendlichkeit` | `"low"` | thinking effort of the helpers |
| `je_helfer` | `"auto"` | cost cap per helper: automatic for each model, or a number in USD |
| `fenster_offen_min` | `30` | how many minutes the helper windows stay open afterwards |
| `text_max` | `5000` | how many characters of a page a helper sees |
| `gemini_modell` | `""` | name of a Gemini Flash model, for `"gemini"` |
| `gemini_preis_ein` | `0.5` | assumed price in USD per million input tokens, check Google's list |
| `gemini_preis_aus` | `3.0` | assumed price in USD per million output tokens, check Google's list |

More: [Swarm](swarm.md).

## `[dauer]`: long tasks

Experimental, see [long tasks](usage.md#programs-windows-screen) and [persistent mode](usage.md#persistent-mode). After a limit it stops and tells you what is still open.

| Key | Default | Meaning |
|---|---|---|
| `immer` | `false` | `true`: persistent mode. Every request with push-to-talk or typed runs until it is done, and the three limits below do not apply. "Persistent mode on" and the tray menu change this line. |
| `minuten` | `60` | time limit in minutes, checked between rounds (at most 480) |
| `durchgaenge` | `20` | how many times it starts again (at most 100) |
| `usd` | `5.0` | cost limit per long task for API credits, swarm helpers included; the limits under `[kosten]` apply as well |

## `[ordner]`: folder mode

Experimental and optional.

| Key | Default | Meaning |
|---|---|---|
| `wurzeln` | `[]` | the places where it looks for the folder you name, four levels deep; empty means Desktop, Documents, Downloads and OneDrive |

Your own places replace the default ones. It finds folders inside them, not the places themselves. Write paths with `/`. If you updated from an older version, add the section yourself:

```toml
[ordner]
wurzeln = ["~/Documents", "D:/Lectures"]
```

More: [Folder mode](usage.md#folder-mode).

## `[verbinden]`: connect to a Claude chat

Experimental and optional.

| Key | Default | Meaning |
|---|---|---|
| `an` | `false` | `true`: Claude chats on this PC can reach Morph ([way 3](usage.md#connect-to-a-claude-chat)). `uv run dirigent connect` switches it on, `uv run dirigent connect off` switches it off. |

While it is `false`, Morph does not open anything for other programs. Connecting to a chat by voice (ways 1 and 2) works without it.

## `[pfoertner]`: gatekeeper

| Key | Default | Meaning |
|---|---|---|
| `zahlwoerter` | `true` | blocks windows with payment words in the title ([details](safety.md#payment-words)) |

## `[buehne]`: the figure

| Key | Default | Meaning |
|---|---|---|
| `videomodus` | `false` | shows the figure in screen recordings |
| `video_stumm` | `true` | no voice in video mode |
| `video_untertitel` | `true` | shows what you said as a caption in video mode |

More: [Video mode](video-mode.md).

## `[augen]`: which screen

| Key | Default | Meaning |
|---|---|---|
| `bildschirm` | `"maus"` | `"maus"` (the screen under the mouse), `"links"` (left), `"rechts"` (right), `"haupt"` (main) or a number, counted from 0 |

## `[seiten]`: your sites

One line per site, name and address. "Open YouTube" then opens it directly:

```toml
[seiten]
youtube = "https://www.youtube.com/"
```
