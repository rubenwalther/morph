# Usage

[Back to the README](../README.md)

| You | Morph |
|---|---|
| hold push-to-talk (right Shift), speak, release | carries out the request |
| "Morph, ..." | same, without the key |

Say anything in your own words. The fixed commands below run without a model, in under a second. Both languages work at any time, so "stop" always stops.

## Approve and stop

| You say or press | In German | What happens |
|---|---|---|
| push-to-talk + "send it" | "abschicken" | approves a draft |
| "discard" / "no" | "verwerfen" / "nein" | discards the draft |
| Pause key, Esc twice, "stop", move the mouse | "Stopp" | stops immediately |

## Programs, windows, screen

| You say | In German | What happens |
|---|---|---|
| "Open Spotify", "Close Paint" | "Öffne Spotify", "Schliesse Paint" | opens or closes a program |
| "Chrome left and VS Code right", "Arrange the windows side by side" | "Chrome links und VS Code rechts", "Ordne die Fenster nebeneinander" | arranges windows |
| "Work on the left screen" / "... right ..." / "... main screen" / "Follow the mouse" | "Arbeite auf dem linken Bildschirm" | keeps screenshots, overlay, new programs and pages on that screen |
| "Read this aloud" | "Lies vor" | reads the selected text aloud |
| "Wipe that away" | "Wisch weg" | removes all drawings; notes stay |
| "Hide my notes" / "Show my notes" | "Merkzettel weg" / "Merkzettel zeigen" | hides or shows your notes, nothing is lost |

A browser window on another screen is not moved: pages open in a new browser window on the chosen screen, or as a tab if the browser already has a window there.

Ask it to draw something and it uses a board: flow charts, cycles and trees, message exchanges, tables, lists, bar and ring charts, timelines, sketches, graphs, formulas (LaTeX, including the ugly ones), matrices, code and arrays. Claude decides what fits; Morph does the layout and the math and looks for a quiet spot on your screen. For example: "Draw the water cycle", "Compare bike, train and car for my commute", "Draw one Newton step for x squared minus 2".

**Teacher mode (experimental):** ask it to explain anything, for example "How does a heat pump work?" or "Explain backpropagation to me". It talks you through it step by step and draws each step while it speaks. What it is talking about stays bright, the rest steps back, and a full board turns to a new page. It ends with a question so you can check whether you got it. It can be wrong like any language model: check numbers and facts that matter. The board stays for about five minutes, so you can answer or ask back. "Stop" ends it at once, "Wipe that away" clears the board.

**Notes:** "Write down milk and bread", then later "add eggs", "tick off the milk" or "take off number two". A note stays at the top right across requests and restarts until you ask to remove it, and even then "bring the note back" works. Up to five notes with 30 entries each.

**Long tasks (experimental, not with the local model):** "Long task: sort my downloads by subject" (German: "Langer Auftrag: ..."), with push-to-talk held or typed. Morph keeps going until everything is done, tries another way when one fails, does not ask questions, and shows its progress on a note. Sending, deleting and everything else that needs your approval still waits for you, always as a card, never as a countdown; what you decline or do not answer is not asked again. Moving the mouse or "stop" pauses it, "Continue the long task" ("Langer Auftrag weiter") goes on, also after a restart. Limits are under [`[dauer]`](configuration.md#dauer-long-tasks).

You can also circle something with the mouse while you hold push-to-talk and ask "what is this?".

## Listening

| You say | In German | What happens |
|---|---|---|
| "Go to sleep" / "Wake up" | "Schlaf" / "Weiter" | stops / resumes listening for the wake word |
| "Always listen" / "Only listen for the wake word" | "Hör immer zu" / "Nur noch auf das Weckwort" | every sentence is a request / only sentences with the wake word |
| "Switch to German" / "Switch to English" | "Auf Deutsch umstellen" / "Auf Englisch umstellen" | changes the language and keeps it |

## Model, path, account

| You say | In German | What happens |
|---|---|---|
| "Use Opus" / "Use Sonnet" / "Use Haiku" | "Nimm Opus" ... | switches the model |
| "Use Fable" (experimental) | "Nimm Fable" | the strongest model for hard cases, twice the price of Opus; only you can switch it on, and it always waits for your approval, never the countdown |
| "Think harder" / "Think faster" | "Denk gründlich" / "Denk schnell" | thinking effort |
| "Fast mode on" | "Schnellmodus an" | fast mode (Opus only) |
| "Switch to the API" / "Use my subscription" / "Go local" | "Schalte auf API" / "Schalte auf Abo" / "Schalte auf lokal" | switches between API, Claude Code and Ollama |
| "Use the second account" / "Switch to my private account" | "Nimm das Zweitkonto" / "Zurück aufs private Konto" | switches the account (API key or Claude Code folder) |
| "What did that cost?" | "Was hat das gekostet?" | cost of the last task and of today |

## Swarm

| You say | In German | What happens |
|---|---|---|
| "Swarm: ..." | "Schwarm: ..." | sends browser helpers |
| "Close the helpers" | "Helfer schliessen" | closes their windows |
| "Swarm via subscription" / "Swarm over the API" / "Swarm with Gemini" | "Schwarm übers Abo" ... | which path the helpers use |
| "Swarm with Haiku" / "Swarm with Sonnet" / "Swarm with Opus" | "Schwarm mit Haiku" ... | which model the helpers use (the main model stays) |

## Everything else

| You say | In German | What happens |
|---|---|---|
| "Payment-word block on" / "Payment-word block off" | "Zahlwörter-Sperre an" / "Zahlwörter-Sperre aus" | blocks or frees windows with payment words in the title ([details](safety.md#payment-words)) |
| "Stopwatch on" / "Stopwatch off" | "Stoppuhr an" / "Stoppuhr aus" | shows the time from the end of your sentence to the first action |
| "Video mode on" / "Video mode off" | "Videomodus an" / "Videomodus aus" | makes the figure visible in screen recordings, voice off |
| "Morph, quit" | "Dirigent beenden" | quits Morph |
| "Quit everything" | "Alles beenden" | quits Morph and the tray app |

Some of these need the push-to-talk key, see [settings by voice](safety.md#settings-by-voice).

## Tray app

The "Dirigent" shortcut puts an icon in the taskbar. Its menu has start, stop, log, last reports, model, brain, listening mode, video mode and the payment-word block.

## Command line

Run these in the program folder (`cd "$HOME\morph"`). Every command has an English and a German name; both work in either language. `uv run dirigent --help` lists them in the selected language.

| Command | German name | What it does |
|---|---|---|
| `uv run dirigent start` | | starts in the console |
| `uv run dirigent start --type` | | starts without microphone, you type |
| `uv run dirigent start --debug` | | shows every step and gatekeeper decision |
| `uv run dirigent check [step]` | `pruefen` | checks step by step |
| `uv run dirigent setup api\|claude-code\|local` | `einrichten` | chooses how it thinks |
| `uv run dirigent key anthropic\|anthropic_second\|google\|gemini` | `schluessel` | stores a key in the Windows Credential Manager |
| `uv run dirigent hotkey` | `taste` | chooses the push-to-talk key |
| `uv run dirigent report 3` | `bericht` | the last three tasks: what they did, cost, where the time went |
| `uv run dirigent report measure` | `bericht messung` | the tasks since "stopwatch on": median time to the first action, cost per task |
| `uv run dirigent uninstall` | `deinstallieren` | removes shortcuts, keys and the data folder |

Steps of `check`: system, screenshot, overlay, mic, recognition, key, voice, uia, probe, calculator.
