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
| "Board bottom right" / "Make the board smaller" / "Board anywhere" | "Tafel unten rechts" / "Tafel kleiner" / "Tafel wo Platz ist" | moves or resizes the board, also in the middle of an explanation; the next boards go there too, until "Board anywhere" or a restart |
| "Hide my notes" / "Show my notes" | "Merkzettel weg" / "Merkzettel zeigen" | hides or shows your notes, nothing is lost |
| "Delete my notes" / "Bring back my note" | "Merkzettel löschen", "Einkaufszettel löschen" / "Hol den Zettel zurück" | puts notes away or restores the last one; works without a model, so also when your quota is used up |

A browser window on another screen is not moved: pages open in a new browser window on the chosen screen, or as a tab if the browser already has a window there.

Ask it to draw something and it uses a board: flow charts, cycles and trees, message exchanges, tables, lists, bar and ring charts, timelines, sketches, graphs, formulas (LaTeX, including the ugly ones), matrices, code and arrays. Claude decides what fits; Morph does the layout and the math and looks for a quiet spot on your screen. For example: "Draw the water cycle", "Compare bike, train and car for my commute", "Draw one Newton step for x squared minus 2".

**Teacher mode (experimental):** ask it to explain anything, for example "How does a heat pump work?" or "Explain backpropagation to me". It talks you through it step by step and draws each step while it speaks. What it is talking about stays bright, the rest steps back, and a full board turns to a new page. It ends with a question so you can check whether you got it. It can be wrong like any language model: check numbers and facts that matter. The board stays for about five minutes, so you can answer or ask back. "Stop" ends it at once, "Wipe that away" clears the board.

**Notes:** "Write down milk and bread", then later "add eggs", "tick off the milk" or "take off number two". A note stays at the top right across requests and restarts until you ask to remove it, also when everything on it is ticked off. Up to five notes with 30 entries each. Claude gets the text of your visible notes with every request; of hidden ones it gets only the name and the number of entries.

**Long tasks (experimental, not with the local model):** "Long task: sort my downloads by subject" (German: "Langer Auftrag: ..."), with push-to-talk held or typed. Morph keeps going until everything is done, tries another way when one fails, does not ask questions, and shows its progress on a note. Sending, deleting and everything else that needs your approval still waits for you, always as a card, never as a countdown; what you decline is not asked again. Moving the mouse or "stop" pauses it, "Continue the long task" ("Langer Auftrag weiter") goes on, also after a restart. Limits are under [`[dauer]`](configuration.md#dauer-long-tasks); they do not apply while persistent mode is on.

You can also circle something with the mouse while you hold push-to-talk and ask "what is this?".

## Persistent mode

Experimental, not with the local model.

| You say | In German | What happens |
|---|---|---|
| "Persistent mode on" / "Persistent mode off" | "Persistent-Modus an" / "Persistent-Modus aus" | from now on every request with push-to-talk or typed runs until it is done; also in the tray menu, and kept after a restart |
| "Find the invoice from May, keep trying until you find it" | "Such die Rechnung vom Mai, bis du sie findest" | the same for this one request; push-to-talk or typed only |

Normally a request ends when Claude stops. In persistent mode Morph starts another pass until the work is reported as done. When one way fails it takes another, and when nothing moves it thinks harder for this request. A plain question is still answered in one go. A request where you circle something runs as usual.

- **No limit on time, passes and cost per task.** This can use up a lot of credits or quota. The daily and monthly limits under [`[kosten]`](configuration.md#kosten-cost-limits-in-usd) still apply to API credits.
- **Not the same as listening all the time:** for that, say "always listen" ([more](#listening)). Sentences without the key stay ordinary requests, also in persistent mode.
- **Quota used up:** with Claude Code it waits and tries again every ten minutes, for up to ten hours.
- **You can see it:** the figure turns violet with sparks circling around it, and a label counts the rounds.
- **It asks as before** when it sends or deletes something. The few steps it takes without a card are listed under [Safety](safety.md#persistent-mode).
- **It can still give up**, and then says why: after 12 passes without progress, after more than 12 errors in a row, after 500 passes, or at once when waiting does not help (not logged in, no credit, Claude refuses).
- **Stop it** as always: "stop", the Pause key, Esc twice, or move the mouse. "Continue the long task" picks it up again.

## Folder mode

Experimental, not with the local model. Morph answers questions from one folder on your PC, for example the notes of a lecture.

| You say | In German | What happens |
|---|---|---|
| "Folder mode Linear Algebra" / "Use only the folder Linear Algebra" | "Ordner-Modus Lineare Algebra" / "Nimm nur den Ordner Lineare Algebra" | finds the folder, reads it and answers from it |
| "Read this folder" | "Lies diesen Ordner" | reads the folder in the front Explorer window |
| "Folder mode" | "Ordner-Modus" | says which folder is on |
| "Folder mode off" | "Ordner-Modus aus" | back to normal; a restart turns it off, too |

Then ask as usual. Claude searches the folder, uses its terms and notation, names file and page, and puts ugly formulas on the board. If the answer is not in the folder, it is told to say so.

- **Where it looks:** Desktop, Documents, Downloads and OneDrive, four levels deep, or the places you set under [`[ordner]`](configuration.md#ordner-folder-mode). "Analysis two" also finds "Analysis II". If several folders fit, it asks for the parent folder. You can also type a full path.
- **What it reads:** PDF, Word (`.docx`), PowerPoint (`.pptx`), Markdown, text, LaTeX, notebooks and code. The first time takes a while, later it reads only what changed.
- **What it skips:** hidden files, files whose names look like passwords or keys, links that lead out of the folder, files over 80 MB. It stops at 1500 files.

Everything else, like opening programs, works as before. Only you can turn it on, with push-to-talk or typed.

## Workflows

Experimental, not with the local model. Teach Morph something once, then ask for it by name.

| You say | In German | What happens |
|---|---|---|
| "Watch me: file an invoice" | "Schau zu: Rechnung ablegen" | watches while you show it; hold push-to-talk to say what matters |
| "Done" / "Cancel" | "Fertig" / "Abbrechen" | learns what you showed / forgets it; these two work without the key |
| "Learn the workflow file an invoice: save the attachment, then move it to the folder of that month" | "Lern den Ablauf Rechnung ablegen: zuerst den Anhang speichern, dann in den Ordner des Monats legen" | you explain it instead of showing it |
| "Remember that as a workflow file an invoice" | "Merk dir das als Ablauf Rechnung ablegen" | keeps what Morph did in the last request |
| "Run the workflow file an invoice for October" | "Mach den Ablauf Rechnung ablegen für Oktober" | does it; what comes after the name is for this time only |
| "Show my workflows" | "Welche Abläufe kannst du?" | lists them |
| "Forget the workflow file an invoice" / "Bring back the workflow file an invoice" | "Vergiss den Ablauf Rechnung ablegen" / "Hol den Ablauf Rechnung ablegen zurück" | removes or restores one |

While Morph watches, a sign on the screen says so and counts the steps. "Stop" also ends it, and then nothing is learned. It ends by itself after 120 steps, or with the first step after 15 minutes, and learns what it has.

| Recorded | Not recorded |
|---|---|
| clicks, with the name of the button, the program and the window title | single keystrokes |
| shortcuts, Enter, Escape, Delete, function keys | fields for passwords, PINs, codes, keys, cards and accounts, and numbers that look like cards or accounts |
| the text in an ordinary field after you changed it (at most 160 characters) | blocked windows, Morph's own windows |
| what you tell Morph meanwhile, with push-to-talk | scrolling, where you drag something to, pictures of the screen |

Claude turns this into instructions in words and shows the steps on the board. What is different each time (month, file, name) becomes a blank: if you do not say it and it is not on the screen, Morph asks. A workflow is not a macro: no clicks are replayed. Claude looks at the screen, follows the steps and uses quota like any request. Sending and deleting still show a card.

Teaching, forgetting and bringing back need push-to-talk or typing. Up to 60 workflows with 30 steps each.

## Habits and corrections

Experimental.

| You say | In German | What happens |
|---|---|---|
| "From now on always answer in one sentence" | "Ab jetzt immer: antworte in einem Satz" | goes with every request from now on |
| "Show my habits" | "Welche Gewohnheiten hast du?" | lists them with numbers |
| "Forget habit 2" / "Forget all habits" | "Vergiss die Gewohnheit 2" / "Vergiss alle Gewohnheiten" | removes one or all |
| "That was wrong, I meant the other folder" | "Das war falsch, ich meinte den anderen Ordner" | an ordinary request, and also noted in a file |

Up to 40 habits, set and removed with push-to-talk or typed. They change how Claude does things, never what is blocked or needs a card.

Corrections are noted in `korrekturen.jsonl` on your PC: what you said, what Morph did and answered, and what you meant. Morph does not learn from that file by itself. It is there so you can see where it goes wrong.

## Listening

| You say | In German | What happens |
|---|---|---|
| "Go to sleep" / "Wake up" | "Schlaf" / "Weiter" | stops / resumes listening for the wake word |
| "Always listen", "Hands-free mode on", "Listen without the key" / "Only listen for the wake word" | "Hör immer zu", "Freihand-Modus an", "Hör ohne Taste zu" / "Nur noch auf das Weckwort" | every sentence is a request, no key needed / only sentences with the wake word |
| "Switch to German" / "Switch to English" | "Auf Deutsch umstellen" / "Auf Englisch umstellen" | changes the language and keeps it |

## Model, path, account

| You say | In German | What happens |
|---|---|---|
| "Use Opus" / "Use Sonnet" / "Use Haiku" | "Nimm Opus" ... | switches the model |
| "Use Fable" (experimental) | "Nimm Fable" | the strongest model for hard cases, twice the price of Opus; only you can switch it on, and it always waits for your approval, never the countdown |
| "Think more" / "Think less" | "Denk mehr nach" / "Denk weniger nach" | thinking effort one level up or down |
| "Set effort to medium" / "... high" / "... extra high" / "... max" | "Denk mittel" / "Denk gründlich" / "Denk extra gründlich" / "Denk maximal" | a certain level; "Think faster" ("Denk schnell") is the lowest |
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
| "How much memory is free?" | "Wie viel Speicher ist frei?" | free RAM and NVIDIA GPU memory, and how much Morph uses |
| "Stopwatch on" / "Stopwatch off" | "Stoppuhr an" / "Stoppuhr aus" | shows the time from the end of your sentence to the first action |
| "Video mode on" / "Video mode off" | "Videomodus an" / "Videomodus aus" | makes the figure visible in screen recordings, voice off |
| "Morph, quit" | "Dirigent beenden" | quits Morph |
| "Quit everything" | "Alles beenden" | quits Morph and the tray app |

Some of these need the push-to-talk key, see [settings by voice](safety.md#settings-by-voice).

## Tray app

The "Dirigent" shortcut puts an icon in the taskbar. Its menu has start, stop, log, last reports, model, brain, account, listening mode, video mode, screen, the payment-word block and persistent mode.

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

Steps of `check`: system, screenshot, overlay, mic, recognition, key, voice, uia, probe, calculator, memory.

`check memory` (`pruefen speicher`) is a stress test: it recognizes many sentences, draws many boards and opens up to four helper windows, and measures memory before and after. It takes a few minutes, does not call Claude, and stops when memory gets low.
