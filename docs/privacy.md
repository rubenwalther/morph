# Privacy

[Back to the README](../README.md)

In short: the audio stays on your PC, and Claude gets text and screenshots. **Since version 9 the first screenshot goes to Claude [while you are still speaking](#while-you-speak)**, if Morph thinks through Claude Code.

| What | Where it goes |
|---|---|
| Your voice, the wake word, fixed commands | stay on your PC. Recognition is local (faster-whisper), audio is never sent. While you say it, a screenshot may already go out ([when](#while-you-speak)). |
| Your task as text, screenshots of the screen it works on, window titles, button names | to Anthropic, during a task and, through Claude Code, [while you say it](#while-you-speak). Blocked windows are blacked out first. |
| Pictures of its board that you copy | stay in the clipboard of this PC, not in its history or cloud. Claude gets such a picture only when it looks at its own drawing. |
| Your notes | with every task to Anthropic: the text of visible notes; of hidden ones only the name and the number of entries |
| Your documents, while you ask about them | to Anthropic: the text of the whole folder with every question about it, if it is small enough: up to 80,000 characters, or 300,000 if you said "Load the whole folder". For a larger one: the list of files, excerpts of up to six matching pages, or one whole page. A page of a PDF also goes as a picture when Claude looks at it. With Claude Code, the text stays in Anthropic's cache for an hour, so that it does not have to be read again. A task about something else gets none of it; while you keep the folder loaded, only its name. |
| A whole document or page, when you ask about it | its text goes to Anthropic, also the part you cannot see. It comes from Windows or, if the program names the file and it is in the [places for your documents](configuration.md#ordner-your-documents), from the file itself. Blocked windows, password and card fields are left out; card and account numbers, keys and what follows a word like "password:" are masked. A file whose name sounds like passwords is never read whole. |
| Tidying up a folder ("Clean up my desktop") | the names, sizes and dates of the files in it go to Anthropic, never what is in them. Hidden files are left out. |
| Showing or explaining a workflow | the recorded steps ([what is in them](usage.md#workflows)) go to Anthropic once as text, with a screenshot like any task, to turn them into instructions. Later the names and purposes of your workflows go with every task, the steps when a workflow is used. |
| Your habits | to Anthropic with every task |
| The name you gave Morph, and yours if you told it | to Anthropic with every task; both are in `einstellungen.toml`. The log only says that they changed |
| Connected to a chat | with every task, the whole conversation of that chat goes to Anthropic again, through Claude Code. It came from there, but it counts toward your quota each time. |
| "Tell the chat ...", "Ask the chat ..." | your sentence goes to Anthropic (a small Claude delivers it) and to the chat on your PC. The chat's reply goes the same way back. |
| A chat that uses Morph | what you say to it with push-to-talk, and the screenshots you allow, become part of that chat and go where the chat goes |
| Your clicks and keys while Morph shows you how or a mark is on the screen | stay on your PC and are only counted, never stored. Claude gets the result of the step ("clicked on the mark", "clicked somewhere else", "typed something") and a new screenshot. |
| Pages the swarm helpers read | to Anthropic, or to Google if you chose Gemini for the swarm |
| Text of the spoken answers | stays on your PC with the Windows voice or Piper; goes to Google only with a Google Cloud key (Chirp voice) |
| Your tasks and screenshots, with the local model | stay on your PC |
| The log in `%LOCALAPPDATA%\Dirigent` | stays on your PC. It has no screenshots; typed text and heard words are kept only as their length, except with `--debug`. It does name programs, the buttons Morph was about to click and the websites the helpers opened, and when a window was not found, the titles of the open ones. |
| The recent tasks in the app window | only in memory, gone when Morph is switched off; the log shows them only as their length |

## Files on your PC

These are in the data folder `%LOCALAPPDATA%\Dirigent`, as plain text and not encrypted:

| File | What is in it |
|---|---|
| `merkzettel.json` | your notes, also the last ones you put away |
| `modelle.json` | the last 60 3D models it built. With every task Claude gets the titles of the last twelve, the part names of the last four and the measurements of the model that is still on the board, and a whole model when it reuses one. |
| `langer_auftrag.json` | goal and steps of the last long task or persistent task |
| `ablaeufe.json` | your workflows, also the last ones you removed |
| `gewohnheiten.json` | your habits |
| `knoepfe.json` | how it found a button that a program names differently or not at all: the program, the word it looked for, and the shortcut or the label and place of the button. Also whom you meant when it asked, for example that "Alex" in Discord is called "alexkaa" there |
| `kennenlernen.json` | whether you have been through the first steps, and how far. No names |
| `korrekturen.jsonl` | your corrections: what you said, what Morph did and answered, what you meant. This file is never sent. When it gets big, the older part moves to `korrekturen.alt`. |
| `unterlagen.json` | the folders you allowed, with path and the name you use. "Forget the folder" removes one, and the text kept of it. |
| `dateien.jsonl` | what it moved and renamed the last 40 times, with the old and the new place, so "Undo that" also works after a restart. This file is never sent, and the log has only numbers. |
| `ordner\` | the text of the last five folders you asked about, so it does not have to be read again. "Folder mode off" does not delete it, "Forget the folder" does. |
| `wiederholt.json` | checksums of tasks that worked, so Morph notices when you do something twice. Never what you said. |
| `verbindung\morph.json` | only with `an = true` under `[verbinden]`: port and secret for chats on this PC, new at every start, removed when Morph quits |
| `pruefbericht.txt` | what "Check yourself" found: works or not, times, places in the code, Windows version, GPU, screens, microphone, voice and model. No window titles, no sentences, no keys. Never sent by Morph; `pruefbericht-vorher.txt` is the one before. |
| `probe_bild.jpg`, `probe_buehne.jpg` | screenshots, only if you ran `uv run morph check`: the last one of each step, with blocked windows blacked out |
| `absturz.txt`, `absturz_buehne.txt`, `absturz_app.txt` | after a crash: where in the code each part of the program was, no text of yours |
| `stresstest.json` | memory numbers of the last `check memory`, nothing about you. Never sent. |

You can delete any of them while Morph is not running. `uv run morph uninstall` removes the whole folder. Do not put passwords in notes, habits or workflows.

`uv run morph connect` also adds an entry called `morph` to your Claude settings. It holds the command that starts the bridge to Morph and no secret. Titles of your chats are read from Claude Code's own files (`%USERPROFILE%\.claude\projects`); Morph never writes there. What you tell a chat, and what it replies, is not in the log.

## The microphone

By default it is on all the time and listens for the wake word. There is no separate wake-word model: the sentence is recognized on your PC, and the wake word is searched in the text. Until you say it or hold the key, nothing you say leaves the PC, with two exceptions: after "always listen", every sentence is a task and can go to Anthropic; and for about 12 seconds after a question of its own, Morph takes your next sentence as the answer.

Say "go to sleep" to stop listening. To use only the key, say "only listen to the key", or choose "Only the key" in the app window under Settings, Listening. The microphone is then closed until you hold it.

## While you speak

Only on the Claude Code path, and on by default since version 9, also if you updated from an older version.

- **When:** as soon as you speak with the key held, after the wake word, or in answer to a question of its own. In the mode "always listen", a sentence without the key and without the wake word does not start it.
- **What goes to Anthropic before you have finished:** a screenshot, with blocked windows blacked out, and everything a task sends along: the names of the open windows, what you said and it answered in the last ten minutes, your visible notes, your habits, the names of your workflows and 3D models.
- **Even if nothing comes of it:** the screenshot has already gone out when your sentence turns out to be a fixed command like "Open Spotify", or when you break off.
- **Not your words:** they follow only when the sentence is complete and meant for Claude.

To turn it off, set this in `einstellungen.toml` and restart Morph. A task then sends its first screenshot when your sentence is complete:

```toml
[gehirn]
vorausdenken = false
```

## When idle

- **API path:** Morph sends nothing.
- **Claude Code path:** Morph starts up to two Claude Code processes in advance, and they wait for your task. Morph sends them nothing [until you speak](#while-you-speak), but whether Claude Code itself contacts Anthropic when it starts (login check, settings, updates) has not been checked. Turn this off with `vorwaermen = false` under `[gehirn]`.

## Downloads

At first use the speech model comes from Hugging Face. Chromium comes from Playwright, Piper voices if you set them up or say yes when Morph offers one, and Ollama models when you pull them. These are ordinary downloads; nothing from your PC is uploaded.
