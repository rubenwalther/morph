# Speed

[Back to the README](../README.md)

## Measured

One real session on my PC with an NVIDIA GPU: 10 tasks in English, Claude Opus 5.5 through Claude Code.

| | |
|---|---|
| Done | 10 of 10, one of them needed a correction |
| End of my sentence to the first action | median 2.9 s, slowest 12.1 s (it writes a whole picture before the first visible step) |
| Time per task | median 5.5 s |
| Cost per task | median about 6 cents at API prices; it ran on my subscription, so nothing was charged |

All numbers: [ten tasks](ten-tasks.md). Without an NVIDIA GPU it is slower, see [Known limits](known-limits.md).

## Measure it yourself

1. Say "stopwatch on" ("Stoppuhr an"). A stopwatch at the left edge of the screen runs from the end of your sentence to the first action and keeps the last eight tasks and their median.
2. Work as usual.
3. `uv run dirigent report measure` lists the tasks since then: count, how many Claude reported as done, median, fastest and slowest time to the first action, cost per task.

`uv run dirigent report 3` shows where the seconds of the last three tasks went.

## Why it is fast

It starts while you are still talking.

| What | How |
|---|---|
| **Transcribes while you speak** (NVIDIA GPU) | a first partial transcript after 1.5 s and one in every short pause. If nothing was said after the last pause, no second recognition run is needed. |
| **Ends the sentence sooner** | without push-to-talk, after 0.45 s of silence instead of 0.8 s, when the transcript covers everything and does not end on a word like "and" or "the" |
| **Takes the first screenshot early** | while you are still talking; used if the screen has not changed and it is at most 2 s old |
| **Claude Code is already running** | the next process is started and waiting before you speak |
| **Talks while Claude is still writing** | each sentence goes to the voice as soon as the next one begins, and the sound for the next sentence is made while you hear the current one. The speech bubble shows a sentence when you hear it. Not with the local model or an older Claude Code. |
| **Waits for readiness** | goes on as soon as a window, a page title or the screen is ready, not after fixed seconds |
| **Pastes text** | 20 characters or more go through the clipboard instead of key by key; your clipboard is restored |
| **Fixed commands** | "Open Spotify" or "Chrome left and VS Code right" run without a model |

The switches for these are in [Configuration](configuration.md): `mitschreiben`, `vorab_bild`, `vorwaermen`, `einfuegen_ab`.
