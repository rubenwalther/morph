# Configuration

[Back to the README](../README.md)

Most settings can be changed by voice or in the app window. Everything else is in `einstellungen.toml` in the program folder. Restart Morph after editing it. If a line is wrong, it uses the default for that line, never anything less strict, and [says which line it is](installation.md#if-it-does-not-start).

## Names

Morph is the name of the project. "Dirigent" (German for "conductor") was the working name. The data folder and your stored keys keep it, so that an update finds your settings and notes.

| Name | What it is |
|---|---|
| Morph | the project, the figure and the wake word, unless you [give it another name](usage.md#names) |
| "Morph" | the desktop shortcut and the tray app |
| `morph` | the command, as in `uv run morph start`; the earlier name `dirigent` works, too |
| `morph` | the Python package. The small folder `dirigent` beside it only forwards, for shortcuts and connected chats made before 0.9.2.1 |
| `dirigent` | the name your keys have in the Windows Credential Manager |
| `einstellungen.toml` | your settings (German for "settings") |
| `regeln.toml` | the safety lists (German for "rules"): blocked windows, programs and sites, and `stumme_programme`, the programs in which [persistent mode](safety.md#persistent-mode) may click without knowing the buttons |
| `%USERPROFILE%\morph` | the program folder |
| `%LOCALAPPDATA%\Dirigent` | the data folder: log, cost book, tray app settings, notes, workflows, habits, corrections, the folders you allowed and their text ([details](privacy.md#files-on-your-pc)) |

API keys are in none of these files. They are in the Windows Credential Manager.

## Changing a setting

- By voice, for example "Use Opus" or "Video mode on" ([all commands](usage.md)). Morph writes the new value into `einstellungen.toml` itself.
- With the mouse: in the app window, under Settings ([the app](usage.md#tray-app)). Every change there applies at once, or it says why not.
- In the file: a few technical settings are only here. The names are still German, the comments and the tables below explain every key.
- Experiments are commented out in the file (`# reflexe = false`). Such a line shows the default of the version you installed; what counts is the default of the version you are running, and a later one may change it. What you switch in the app, or write there without the `#`, is your choice and stays through every update.
- The program cannot change `regeln.toml`. You can, for example to add your bank. What ships as blocked stays blocked, even if your file is older or you delete it there. Only the lists that allow something (`freie_seiten`, `enter_harmlos`, `stumme_programme`) apply exactly as they are in your file.
- Updating with the install line never overwrites either file.

## On at the start, off at first

A new installation starts with what runs reliably every day. Everything else is there and one step away: ask for it in your own words, and Morph says that it is still switched off, offers to turn it on, and then does what you asked for. Or turn it on in the app under Settings, Experiments: each one says what it does, how much it has been tried, what it needs, and has an example. What allows it more than before needs a click or the push-to-talk key for that yes, never just its name. Only persistent mode also starts by name, and only with [cards only for important things](safety.md#cards-only-for-important-things).

| On at the start | Off at first |
|---|---|
| working on your PC: programs, windows, clicking, typing, [cards](safety.md#when-it-asks-first) | [reflexes](usage.md#reflexes), [browser helpers](swarm.md), [workflows](usage.md#workflows), [thinking one step ahead](usage.md#it-thinks-one-step-ahead), [persistent mode](usage.md#persistent-mode) |
| looking, answering, [showing the place](usage.md#showing-where-it-says-so), ["Show me how"](usage.md#show-me-how) | [listening freely](usage.md#listen-freely), [starting while you talk](usage.md#it-starts-while-you-talk), [practicing a conversation](usage.md#practice-a-conversation), [suggestions](usage.md#it-makes-suggestions) |
| the [board](usage.md#board-and-3d-models), 3D models, [notes](usage.md#notes), [your documents](usage.md#your-documents) | [papers](usage.md#papers), [looking things up](usage.md#looking-things-up), [building together](usage.md#build-something-together), boards that rearrange by their space |
| [files](usage.md#files-and-folders) with undo, [watching along](usage.md#watching-along), [long tasks](usage.md#long-tasks), habits, changing itself | [calling people](usage.md#programs-windows-screen), [Claude chats](usage.md#connect-to-a-claude-chat), [add-ons](usage.md#add-ons) |

**If you updated from version 0.9**, nothing was switched off: your `einstellungen.toml` stays yours, and without the line `schlank = true` everything that was on stays on. To start lean anyway, start the new version once and then add that line under `[versuche]`. What you switched yourself always counts.

## `[gehirn]`: how it thinks

| Key | Default | Meaning |
|---|---|---|
| `weg` | `"api"` | `"api"` (pay per use), `"abo"` (Claude Code with your account) or `"lokal"` (Ollama) |
| `konto` | `"privat"` | `"privat"` or `"second"` (a second account) |
| `lokal_modell` | `"qwen2.5vl:3b"` | the Ollama model for `"lokal"` |
| `modell` | `"claude-sonnet-5-5"` | or `"claude-opus-5-5"` (smarter, about twice the price), `"claude-opus-5-6"` (the newest Opus; Morph does not know its price yet and counts it on the high side), `"claude-haiku-5-5"` (very cheap, weaker), `"claude-fable-5-2"` (experimental, twice the price of Opus) |
| `gruendlichkeit` | `"low"` | thinking effort: `"low"`, `"medium"`, `"high"`, `"xhigh"` or `"max"`; higher is slower and uses more of your quota or credits. This is the level for everything; "Think more" raises it only for a while ([Speed](speed.md#thinking-effort)). Simple tasks always use `"low"` |
| `schnell` | `false` | fast mode, twice the price, Opus only |
| `bild_nach_aktion` | `true` | sends a new screenshot right after each action |
| `bild_tokens` | `1600` | size of the screenshots for Claude, 400 to 4784 |
| `einfuegen_ab` | `20` | pastes text of this length or longer instead of typing it; `0` always types, except several lines in chats and web forms, where a typed line break would send |
| `max_runden` | `40` | most rounds per task |
| `vorwaermen` | `true` | starts the next Claude Code process in advance |
| `vorab_bild` | `true` | takes the first screenshot while you are still talking |
| `vorausdenken` | `true` | Claude Code path: Claude gets the screenshot and the situation while you are still talking, [also when your sentence turns out to be a fixed command](privacy.md#while-you-speak); uses a little more of your quota and keeps a second Claude Code waiting. Needs `vorwaermen` and `vorab_bild` |
| `mitzeichnen` | `true` | Claude Code path: shows drawings and lessons while Claude is still writing them; `false` shows them when it has finished |

More: [How Morph talks to Claude](claude.md), [Speed](speed.md).

## `[kosten]`: cost limits in USD

| Key | Default | Meaning |
|---|---|---|
| `je_auftrag` | `1.00` | per task; in a long task and in persistent mode per pass |
| `je_tag` | `5.00` | per day |
| `je_monat` | `40.00` | per month |

They apply to the API, not to Claude Code ([details](claude.md#costs)). The daily and monthly limits also stop a task in persistent mode.

## `[tasten]`: keys

| Key | Default | Meaning |
|---|---|---|
| `sprechen` | `"rshift"` | push-to-talk; choose another one with `uv run morph hotkey` |
| `stopp` | `"pause"` | emergency stop; Esc twice always works too |

## `[nutzer]`: you

| Key | Default | Meaning |
|---|---|---|
| `name` | `""` | what it calls you; "Call me Alex" changes this line |
| `anrede` | `"sie"` | how formal its German is: `"sie"` or `"du"` ("Sag du zu mir"). English stays the same |

## `[ohr]`: listening

| Key | Default | Meaning |
|---|---|---|
| `name` | `""` | the name you gave it and what it listens for; "Call yourself Nova" changes this line. Empty: the first of the wake words |
| `name_vorher` | `""` | written by Morph: what it still listens for until it has recognized the new name once |
| `name_klingt` | `""` | written by Morph: other spellings of the name that the recognition has produced |
| `sprache` | `"en"` | `"en"` English or `"de"` German, for everything it says and shows |
| `immer_zuhoeren` | `true` | listens for the wake word; `false` uses only the key |
| `modus` | `"morph"` | `"morph"`: only sentences with the wake word; `"immer"`: every sentence is a task; `"frei"`: it works out from the context when you mean it ("Listen freely"), and unclear sentences go to Claude as a short text question ([more](usage.md#listen-freely)) |
| `frei_handeln` | `false` | only with `modus = "frei"`: `false` shows a dot when it thinks you mean it, `true` also acts |
| `weckwoerter` | `["morph", "dirigent"]` | the wake words while `name` is empty, in lower case |
| `woerter` | `""` | names the recognition should know, separated by commas |
| `modell` | `"large-v3-turbo"` | speech model on an NVIDIA GPU |
| `modell_cpu` | `"small"` | speech model without an NVIDIA GPU. The [first start](installation.md#first-start) measures one sentence and may offer `"base"`, which is faster and mishears more |
| `mitschreiben` | `true` | transcribes while you speak (NVIDIA GPU only) |
| `zweisprachig` | `true` | recognizes whole sentences in the other language (NVIDIA GPU only); set `false` if German is taken for English or the other way round |
| `mikrofon` | `""` | part of the microphone's name; empty follows the default microphone of Windows, also when you plug in another one while Morph runs |

## `[mund]`: speaking

| Key | Default | Meaning |
|---|---|---|
| `an` | `true` | `false` turns the voice off, the speech bubble then shows what it would say; "Voice off" and "Voice on" change this line |
| `redet` | `"normal"` | `"wenig"`: it only speaks answers, results and questions for you, in one short sentence; the rest is text. "Talk less" and "Talk normally again" change this line |
| `nicht_hineinreden` | `true` | while a video, a call or a game is playing, it writes instead of talking ([what you still hear](usage.md#how-much-it-talks)); `false`: it talks over it |
| `stimme` | `"de-DE-Chirp3-HD-Algenib"` | Google Chirp voice, only with a Google key; follows the language |
| `zeichen_je_monat` | `400000` | most characters per month for the Chirp voice |
| `piper` | `"de_DE-thorsten-high"` | Piper voice, only if Piper is installed |
| `stimme_de` | `""` | the voice you chose for German ("Let me hear other voices"); empty: Google with a key, otherwise Piper, otherwise Windows |
| `stimme_en` | `""` | the same for English |
| `tempo` | `"1.0"` | how fast it speaks, from 0.65 to 1.6, in quotes; "Speak slower" and "Speak faster" change it |
| `lautstaerke` | `100` | how loud it speaks, 10 to 100 percent; music and videos stay as they are; "You're too loud" |

More: [Voices and languages](voices-and-languages.md).

## `[freigabe]`: approval

| Key | Default | Meaning |
|---|---|---|
| `warten_s` | `120` | how long a draft waits for you, in seconds |
| `bedenkzeit_s` | `5` | how long you can still cancel after "send it" in long tasks, "always listen" and connected chats; everywhere else it goes ahead at once |
| `countdown_s` | `3` | length of the countdown; two seconds more with Haiku. What you asked for yourself always takes one second |
| `karten` | `"immer"` | when a card comes: `"immer"` (always) or `"wichtig"` ("Cards only for important things", also in the menu, in the settings and as "Stop asking" on the card itself). With `"wichtig"`, what can be undone and affects nobody else runs without a card, and a sentence with "Morph" in front counts like one with the key held, while nothing on the PC is talking ([what counts as important](safety.md#cards-only-for-important-things)) |
| `erklaeren` | `true` | a card says in plain words what will happen: "Deletes «build» with everything in it", also for commands in the terminal. This takes no extra time, nobody is asked for it. `false` ("Cards without explanation") makes the card as short as possible |
| `countdown_nur_mit_taste` | `true` | countdown only for tasks with the push-to-talk key or typed ones; `false` also lets tasks with the wake word count down, only with Opus |
| `ja_ohne_taste` | `false` | `true`: "Morph, do it anyway" approves a waiting card without the key, while only music or nothing plays on the PC ([what remains risky](safety.md#approving-without-the-key)) |
| `einstellungen_nur_mit_taste` | `true` | changing settings and closing windows by voice needs the push-to-talk key |

Read [Safety](safety.md) before you change the last three.

## `[schwarm]`: browser helpers

| Key | Default | Meaning |
|---|---|---|
| `an` | `false` | `true`: "Swarm: ..." works, and Claude sends helpers by itself when it pays off. `false`: it only offers to turn them on |
| `weg` | `"api"` | `"api"`, `"abo"` (one Claude Code per helper) or `"gemini"` |
| `max_helfer` | `4` | 1 to 8; only as many start as free memory allows |
| `modell` | `"claude-haiku-5-5"` | the model the helpers think with |
| `gruendlichkeit` | `"low"` | thinking effort of the helpers |
| `je_helfer` | `"auto"` | cost cap per helper: automatic for each model, or a number in USD |
| `fenster_behalten` | `false` | `false`: each helper window closes as soon as its result is in; filled-in forms stay. `true`: they stay open |
| `fenster_offen_min` | `30` | how many minutes windows that stay are kept open |
| `text_max` | `5000` | how many characters of a page a helper sees |
| `gemini_modell` | `""` | name of a Gemini Flash model, for `"gemini"` |
| `gemini_preis_ein` | `0.5` | assumed price in USD per million input tokens, check Google's list |
| `gemini_preis_aus` | `3.0` | assumed price in USD per million output tokens, check Google's list |

More: [Swarm](swarm.md).

## `[dauer]`: long tasks

Experimental, see [long tasks](usage.md#long-tasks) and [persistent mode](usage.md#persistent-mode). After a limit it stops and tells you what is still open.

| Key | Default | Meaning |
|---|---|---|
| `immer` | `false` | `true`: persistent mode. Every task with push-to-talk or typed runs until it is done, and the three limits below do not apply. "Persistent mode on" and the tray menu change this line. |
| `minuten` | `60` | time limit in minutes, checked between passes (at most 480) |
| `durchgaenge` | `20` | how many times it starts again (at most 100) |
| `usd` | `5.0` | cost limit per long task for API credits, swarm helpers included; the limits under `[kosten]` apply as well |

## `[ordner]`: your documents

Experimental and optional.

| Key | Default | Meaning |
|---|---|---|
| `wurzeln` | `[]` | the places where it looks for the folder you name, four levels deep; empty means Desktop, Documents, Downloads and OneDrive |

Your own places replace the default ones. It finds folders inside them, not the places themselves. Write paths with `/`. If you updated from an older version, add the section yourself:

```toml
[ordner]
wurzeln = ["~/Documents", "D:/Lectures"]
```

More: [Your documents](usage.md#your-documents).

## `[verbinden]`: connect to a Claude chat

Experimental and optional.

| Key | Default | Meaning |
|---|---|---|
| `an` | `false` | `true`: Claude chats on this PC can reach Morph ([way 3](usage.md#connect-to-a-claude-chat)). `uv run morph connect` switches it on, `uv run morph connect off` switches it off. |

While it is `false`, Morph does not open anything for other programs. Connecting to a chat by voice (ways 1 and 2) has its own switch, `chat` under [`[versuche]`](#versuche-experiments).

## `[versuche]`: experiments

Each one can be switched by itself, here or in the app window; what is [off at first](#on-at-the-start-off-at-first) is under Experiments there. Turned off, nothing of it is loaded, and Claude only knows its name, so that it can offer it. In the file these lines are [commented out](#changing-a-setting) until you switch one.

| Key | Default | Meaning |
|---|---|---|
| `schlank` | `true` | experiments and what is hardly tried yet are [off at first](#on-at-the-start-off-at-first). Without this line (a file from version 0.9) they stay on as before |
| `zuschauen` | `true` | "Tell me when the download is done", "Watch along" ([details](usage.md#watching-along)) |
| `ohne_blinzeln` | `true` | in [video mode](video-mode.md) the figure stays in recordings while Morph takes its own screenshots; `false`: it hides for a moment each time |
| `austausch` | `false` | [building together](usage.md#build-something-together): small steps, talking over it, taking back the last step. `false`: the tool for it does not exist |
| `erklaeren` | `false` | while building together: one short sentence for each step, what and why; the next step waits until it is said |
| `frueh` | `false` | [opens a program while you are still talking](usage.md#it-starts-while-you-talk); needs an NVIDIA GPU. `false`: only after the sentence |
| `vorschlagen` | `false` | [makes suggestions](usage.md#it-makes-suggestions): after a task it offers something it can do that fits right now, at most every twenty minutes. `false`: the tool for it does not exist |
| `von_selbst` | `false` | [thinks one step ahead](usage.md#it-thinks-one-step-ahead): "open the video" also plays it in full screen |
| `datei_schreiben` | `true` | [writes a text file in one step](usage.md#writing-a-file) and opens it. `false`: it types into Notepad and goes through the save dialog, as before |
| `zeigen` | `true` | [shows where it says so](usage.md#showing-where-it-says-so): glides to the place it is talking about, marks it and shows it enlarged beside it. `false`: it only says the answer, and Claude hears nothing about it |
| `reflexe` | `false` | [Reflexes](usage.md#reflexes): practices what is too fast or always the same until it works without thinking. `false`: nothing of it is loaded. |
| `ablaeufe` | `false` | [workflows](usage.md#workflows): "Watch me: file an invoice", and from then on one sentence is enough |
| `gespraech` | `false` | [practicing a conversation](usage.md#practice-a-conversation): "Play the interviewer" |
| `anrufe` | `false` | calling someone in Discord, WhatsApp, Teams or Slack: "Call Alex on Discord" |
| `chat` | `false` | [connecting to a Claude chat](usage.md#connect-to-a-claude-chat) by voice: "Connect to the chat" |

## `[addons]`: extras

| Key | Default | Meaning |
|---|---|---|
| `an` | `false` | Experimental. The [add-ons](usage.md#add-ons): Focus, remembering your workspace, and a few rare animations. `false`: none of them is loaded. Which ones are on, and their controls, is not in this file but in the app under Settings, Add-ons (`addons.json` in the data folder). |

## `[pfoertner]`: gatekeeper

| Key | Default | Meaning |
|---|---|---|
| `zahlwoerter` | `true` | blocks windows with payment words in the title ([details](safety.md#payment-words)) |

## `[buehne]`: the figure and the board

| Key | Default | Meaning |
|---|---|---|
| `videomodus` | `false` | shows the figure in screen recordings |
| `video_stumm` | `true` | no voice in video mode |
| `video_untertitel` | `true` | shows what you said as a caption in video mode |
| `aussehen` | `"dunkel"` | how the board, the notes and the cards look: `"dunkel"` (dark), `"hell"` (light) or `"klassisch"` (the handwritten board from before, everything else dark) |
| `schrift` | `1.0` | text size on the card, the speech bubble, the notes and in the app window: `1.0`, `1.15` or `1.3`; "Bigger text" |
| `figur` | `1.0` | how large the figure and its buttons are: `0.8`, `1.0`, `1.25` or `1.5`; "Make yourself bigger" |
| `skin` | `"morph"` | which figure it is: `"morph"` or `"aurora"` ([Aurora](usage.md#board-and-3d-models)); "Use the figure Aurora" |
| `klein` | `false` | `true`: when it has nothing to do and nothing to say, the figure gets small and pale at the edge |
| `stammplatz` | `false` | `true`: the figure lives at the bottom center above the taskbar and returns there after pointing, clicking and drawing; drag it away, and that is its new home |
| `zeiger` | `true` | While Morph moves the mouse, a thin skin of its liquid lies around the pointer; it is gone as soon as you take over. `false`: never |
| `rahmen` | `true` | a thin frame around the window it is working in |
| `tafel_ordnet` | `false` | what is on a board arranges itself by the space it has: narrow stacks it, wide puts it side by side, large adds details. `false`: a board only grows and shrinks as a whole |

More: [Video mode](video-mode.md).

## `[aurora]`: only for the figure Aurora

| Key | Default | Meaning |
|---|---|---|
| `bewegung` | `"bogen"` | how it takes off and returns home: `"bogen"` (an arc), `"tropfen"` (a drop that tears off) or `"strom"` (it pours out and gathers again) |
| `look` | `"auto"` | its color: `"auto"` (Pearl when it is light, Aurora when it is dark), `"perle"` or `"aurora"` |
| `plopp` | `true` | a very quiet plop when it comes home from a flight; never during a call, a recording or a video, or while the voice is off |

## `[hand]`: how it clicks

| Key | Default | Meaning |
|---|---|---|
| `klickpause_s` | `0.0` | how many seconds it points at the spot before it clicks, 0 to 3; "Click a bit slower" |

## `[lernen]`: experiments

`false` switches one off completely: it is not loaded.

| Key | Default | Meaning |
|---|---|---|
| `nachlesen` | `false` | [looks things up](usage.md#looking-things-up) on the web when it gets stuck |
| `papier` | `false` | [reads and explains papers](usage.md#papers) |
| `umstellen` | `true` | [changes itself](usage.md#changing-itself) the way you tell it to, takes it back, and keeps a wish list |

## `[augen]`: which screen

| Key | Default | Meaning |
|---|---|---|
| `bildschirm` | `"maus"` | `"maus"` (the screen under the mouse), `"links"` (left), `"rechts"` (right), `"oben"` (top), `"unten"` (bottom), `"mitte"` (middle), two of them for a corner (`"links oben"`), `"haupt"` (main) or a number, counted from 0 |

## `[seiten]`: your sites

One line per site, name and address. "Open YouTube" then opens it directly:

```toml
[seiten]
youtube = "https://www.youtube.com/"
```
