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
3. `uv run morph report measure` lists the tasks since then: count, how many Claude reported as done, median, fastest and slowest time to the first action, cost per task, and how much the head start from reading ahead saved.

`uv run morph report 3` shows where the seconds of the last three tasks went.

## Why it is fast

It starts while you are still talking.

| What | How |
|---|---|
| **Transcribes while you speak** (NVIDIA GPU) | a first partial transcript after 1.5 s (or as soon as it heard its name) and one in every short pause; up to six more, half a second apart, while a sentence begins like "open ...". If nothing was said after the last pause, no second recognition run is needed. |
| **Ends the sentence sooner** | without push-to-talk, after 0.45 s of silence instead of 0.8 s, when the transcript covers everything and does not end on a word like "and" or "the" |
| **Takes the first screenshot early** | while you are still talking; used if the screen has not changed and it is at most 2 s old |
| **Claude Code is already running** | the next process is started and waiting before you speak; a different effort does not need a new one |
| **Claude reads ahead** (Claude Code path) | as soon as you speak with the key held, or it has heard its wake word, Claude gets the screenshot, the open windows and what came before, and then waits for your sentence. It never sees half a sentence, and nothing is clicked, said or shown before you have finished. If it is not ready in time, your task runs as usual in a second waiting Claude Code. |
| **Draws while Claude is still writing** (Claude Code path) | the first shape is on the board as soon as Claude starts on the next one, a 3D model grows part by part, and a lesson begins with its first step while Claude is writing the others. The board grows along, and what is there stays where it is. A single drawing in one piece still has to wait until it is finished. |
| **Talks while Claude is still writing** | each sentence goes to the voice as soon as the next one begins, and the sound for the next sentence is made while you hear the current one. The speech bubble shows a sentence when you hear it. Not with the local model or an older Claude Code. |
| **Waits for readiness** | goes on as soon as a window, a page title or the screen is ready, not after fixed seconds. If the window it expects does not come and nothing moves for 2.5 seconds, it looks at what is there instead of waiting to the end |
| **Several actions in one go** | where Claude already knows the names of the next buttons and fields (menus, dialogs, forms, the same step for a whole list), it hands over up to twelve steps at once. The program finds each target by name, waits for it, checks every step itself and only asks Claude again, with a fresh screenshot, when something does not fit. Each step saved is one round trip less, about two seconds. A button that is not there under this name it looks for under other names, only after a moment, so an ordinary click stays as fast as it was. |
| **Ends without another round** (Claude Code path) | once everything is said and drawn, the task is over. Claude is not asked again just to say "OK". The same goes for opening a program, a page or a window, and for a click that opens a new page or window, if the program itself sees that it is there |
| **One picture at the end** | several actions in one answer get one screenshot after the last one, not one each. Drawing with the mouse, stroke by stroke in Paint, it does not pause in between |
| **Writes files directly** | a list or note as a file is one step instead of about ten through Notepad and the save dialog ([more](usage.md#writing-a-file)) |
| **Pastes text** | 20 characters or more, and text with several lines in chats and web forms, go through the clipboard instead of key by key; your clipboard is restored |
| **Fixed commands** | "Open Spotify" or "Chrome left and VS Code right" run without a model |

## Thinking effort

How long Claude thinks is the biggest lever, so Morph chooses the effort for each task itself, without asking Claude:

| Task | Effort |
|---|---|
| simple: open, close, click, scroll, arrange, the time | always the fastest |
| "Draw it in more detail", "Make it nicer", "..., take your time" | high, for this task and what follows directly; Claude is told that care comes before speed, and it builds on what is already on the board |
| after "Think more" or "Set effort to max" | that level, for what you are working on: until 10 minutes pass without a follow-up, at most 30 minutes |
| everything else | the level in `gruendlichkeit`, by default the fastest |

While it thinks harder than usual, the light inside the figure turns deep blue. If nothing happens for about 8 seconds, the speech bubble says once why.

Hard tasks do not get a higher effort by themselves: whether that helps is not measured yet. "Compare your models" ("Vergleich deine Modelle") measures it on your PC, and it also shows which model is fastest for what.

## When it is slow

Ask "Why are you so slow?" The answer comes from the log, not from Claude. In 344 tasks on my PC, the time lost beyond the usual 2.9 s went to these causes (one task that thought for 7 minutes on the highest level is left out):

| Cause | Share |
|---|---|
| Claude thinks for long although it is on the fastest level | 30% |
| the effort was set high | 14% |
| a drawing or an explanation is written down completely before it appears | 14% |
| looking something up first, then a second round with Claude | 22% |
| a long answer | 10% |
| many steps | 6% |
| Claude Code not ready yet, slow speech recognition | 4% |

`uv run morph report 3` names the model, the effort and the reason for it for the last three tasks.

The switches for these are in [Configuration](configuration.md): `mitschreiben`, `vorab_bild`, `vorwaermen`, `vorausdenken`, `mitzeichnen`, `einfuegen_ab`.
