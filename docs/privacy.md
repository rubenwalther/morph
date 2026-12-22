# Privacy

[Back to the README](../README.md)

| What | Where it goes |
|---|---|
| Your voice, the wake word, fixed commands | stay on your PC. Recognition is local (faster-whisper), audio is never sent. |
| Your request as text, screenshots of the screen it works on, window titles, button names | to Anthropic, only during a task. Blocked windows are blacked out first. On the Claude Code path the same goes through Claude Code. |
| Your notes | with every request to Anthropic: the text of visible notes; of hidden ones only the name and the number of entries |
| Folder mode, while it is on | to Anthropic: the folder's name and how many files and pages it has, with every request. When Claude looks something up: the list of files, excerpts of up to six matching pages, or one whole page, for a PDF also as a picture. The folder is never sent as a whole. |
| Showing or explaining a workflow | the recorded steps ([what is in them](usage.md#workflows)) go to Anthropic once as text, with a screenshot like any request, to turn them into instructions. Later the names and purposes of your workflows go with every request, the steps when a workflow is used. |
| Your habits | to Anthropic with every request |
| Connected to a chat | with every request, the whole conversation of that chat goes to Anthropic again, through Claude Code. It came from there, but it counts toward your quota each time. |
| "Tell the chat ...", "Ask the chat ..." | your sentence goes to Anthropic (a small Claude delivers it) and to the chat on your PC. The chat's reply goes the same way back. |
| A chat that uses Morph | what you say to it with push-to-talk, and the screenshots you allow, become part of that chat and go where the chat goes |
| Your clicks and keys while Morph shows you how or a mark is on the screen | stay on your PC and are only counted, never stored. Claude gets the result of the step ("clicked on the mark", "clicked somewhere else", "typed something") and a new screenshot. |
| Pages the swarm helpers read | to Anthropic, or to Google if you chose Gemini for the swarm |
| Text of the spoken answers | stays on your PC with the Windows voice or Piper; goes to Google only with a Google Cloud key (Chirp voice) |
| Your requests and screenshots, with the local model | stay on your PC |
| The log in `%LOCALAPPDATA%\Dirigent` | stays on your PC. It has no screenshots; typed text and heard words are kept only as their length, except with `--debug`. |

## Files on your PC

These are in the data folder `%LOCALAPPDATA%\Dirigent`, as plain text and not encrypted:

| File | What is in it |
|---|---|
| `merkzettel.json` | your notes, also the last ones you put away |
| `modelle.json` | the last 60 3D models it built. With every request Claude gets the titles of the last twelve, the part names of the last four and the measurements of the model that is still on the board, and a whole model when it reuses one. |
| `langer_auftrag.json` | goal and steps of the last long task or persistent request |
| `ablaeufe.json` | your workflows, also the last ones you removed |
| `gewohnheiten.json` | your habits |
| `korrekturen.jsonl` | your corrections: what you said, what Morph did and answered, what you meant. This file is never sent. When it gets big, the older part moves to `korrekturen.alt`. |
| `ordner\` | the text of the last five folders you used in folder mode, so it does not have to be read again. "Folder mode off" does not delete it. |
| `verbindung\morph.json` | only with `an = true` under `[verbinden]`: port and secret for chats on this PC, new at every start, removed when Morph quits |
| `stresstest.json` | memory numbers of the last `check memory`, nothing about you. Never sent. |

You can delete any of them while Morph is not running. `uv run dirigent uninstall` removes the whole folder. Do not put passwords in notes, habits or workflows.

`uv run dirigent connect` also adds an entry called `morph` to your Claude settings. It holds the command that starts the bridge to Morph and no secret. Titles of your chats are read from Claude Code's own files (`%USERPROFILE%\.claude\projects`); Morph never writes there. What you tell a chat, and what it replies, is not in the log.

## The microphone

By default it is on all the time and listens for the wake word. There is no separate wake-word model: the sentence is recognized on your PC, and the wake word is searched in the text. Until you say it or hold the key, nothing you say leaves the PC, with two exceptions: after "always listen", every sentence is a request and can go to Anthropic; and for about 12 seconds after a question of its own, Morph takes your next sentence as the answer.

Say "go to sleep" to stop listening. To use only the key, set `immer_zuhoeren = false` and `modus = "morph"` under `[ohr]`.

## When idle

- **API path:** Morph sends nothing.
- **Claude Code path:** Morph starts the next Claude Code process in advance, and it waits for your request. Morph sends it nothing until then, but whether Claude Code itself contacts Anthropic when it starts (login check, settings, updates) has not been checked. Turn this off with `vorwaermen = false` under `[gehirn]`.

## Downloads

At first use the speech model comes from Hugging Face. Chromium comes from Playwright, the Piper voice if you set it up, and Ollama models when you pull them. These are ordinary downloads; nothing from your PC is uploaded.
