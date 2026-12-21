# Privacy

[Back to the README](../README.md)

| What | Where it goes |
|---|---|
| Your voice, the wake word, fixed commands | stay on your PC. Recognition is local (faster-whisper), audio is never sent. |
| Your request as text, screenshots of the screen it works on, window titles, button names | to Anthropic, only during a task. Blocked windows are blacked out first. On the Claude Code path the same goes through Claude Code. |
| Pages the swarm helpers read | to Anthropic, or to Google if you chose Gemini for the swarm |
| Text of the spoken answers | stays on your PC with the Windows voice or Piper; goes to Google only with a Google Cloud key (Chirp voice) |
| Your requests and screenshots, with the local model | stay on your PC |
| The log in `%LOCALAPPDATA%\Dirigent` | stays on your PC. It has no screenshots; typed text and heard words are kept only as their length, except with `--debug`. |

## The microphone

By default it is on all the time and listens for the wake word. There is no separate wake-word model: the sentence is recognized on your PC, and the wake word is searched in the text. Until you say it or hold the key, nothing you say leaves the PC.

Say "go to sleep" to stop listening, or set `immer_zuhoeren = false` under `[ohr]` to use only the key.

## When idle

- **API path:** Morph sends nothing.
- **Claude Code path:** Morph starts the next Claude Code process in advance, and it waits for your request. Morph sends it nothing until then, but whether Claude Code itself contacts Anthropic when it starts (login check, settings, updates) has not been checked. Turn this off with `vorwaermen = false` under `[gehirn]`.

## Downloads

At first use the speech model comes from Hugging Face. Chromium comes from Playwright, the Piper voice if you set it up, and Ollama models when you pull them. These are ordinary downloads; nothing from your PC is uploaded.
