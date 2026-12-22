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
| Pages the swarm helpers read | to Anthropic, or to Google if you chose Gemini for the swarm |
| Text of the spoken answers | stays on your PC with the Windows voice or Piper; goes to Google only with a Google Cloud key (Chirp voice) |
| Your requests and screenshots, with the local model | stay on your PC |
| The log in `%LOCALAPPDATA%\Dirigent` | stays on your PC. It has no screenshots; typed text and heard words are kept only as their length, except with `--debug`. |

## Files on your PC

These are in the data folder `%LOCALAPPDATA%\Dirigent`, as plain text and not encrypted:

| File | What is in it |
|---|---|
| `merkzettel.json` | your notes, also the last ones you put away |
| `langer_auftrag.json` | goal and steps of the last long task or persistent request |
| `ablaeufe.json` | your workflows, also the last ones you removed |
| `gewohnheiten.json` | your habits |
| `korrekturen.jsonl` | your corrections: what you said, what Morph did and answered, what you meant. This file is never sent. When it gets big, the older part moves to `korrekturen.alt`. |
| `ordner\` | the text of the last five folders you used in folder mode, so it does not have to be read again. "Folder mode off" does not delete it. |
| `stresstest.json` | memory numbers of the last `check memory`, nothing about you. Never sent. |

You can delete any of them while Morph is not running. `uv run dirigent uninstall` removes the whole folder. Do not put passwords in notes, habits or workflows.

## The microphone

By default it is on all the time and listens for the wake word. There is no separate wake-word model: the sentence is recognized on your PC, and the wake word is searched in the text. Until you say it or hold the key, nothing you say leaves the PC.

Say "go to sleep" to stop listening, or set `immer_zuhoeren = false` under `[ohr]` to use only the key.

## When idle

- **API path:** Morph sends nothing.
- **Claude Code path:** Morph starts the next Claude Code process in advance, and it waits for your request. Morph sends it nothing until then, but whether Claude Code itself contacts Anthropic when it starts (login check, settings, updates) has not been checked. Turn this off with `vorwaermen = false` under `[gehirn]`.

## Downloads

At first use the speech model comes from Hugging Face. Chromium comes from Playwright, the Piper voice if you set it up, and Ollama models when you pull them. These are ordinary downloads; nothing from your PC is uploaded.
