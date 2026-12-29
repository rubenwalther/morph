# Swarm

[Back to the README](../README.md)

Say "Swarm: ..." ("Schwarm: ..."), for example "Swarm: compare the price of this monitor in four shops". Browser helpers work in parallel in their own Chromium windows, not logged in anywhere. You get a short spoken summary.

Four work at the same time by default, up to eight if you set it (`max_helfer`, or "use eight helpers"). If free memory is not enough for that many, fewer start and it says so. If there are more parts than helpers, the next part starts as soon as a window is free.

The swarm is experimental and [off at first](configuration.md#on-at-the-start-off-at-first): say "Swarm: ..." and Morph offers to turn it on. Over Gemini it is only tested against fakes.

## What the helpers think with

| You say | Setting under `[schwarm]` |
|---|---|
| "Swarm over the API" (default) | `weg = "api"` |
| "Swarm via subscription" | `weg = "abo"` |
| "Swarm with Gemini" | `weg = "gemini"`, needs `uv sync --extra gemini`, `uv run morph key gemini` and `gemini_modell` |
| "Swarm with Haiku" (default) / "Swarm with Sonnet" / "Swarm with Opus" | `modell` |

When Claude starts the helpers as part of a task, it splits the work itself and answers from what they found. With "Swarm: ..." the splitting and the summary are two extra calls to your main model.

**No API key?** If Morph itself thinks through Claude Code, the helpers use your subscription as well: it says so and changes `weg` to `"abo"` for good. Otherwise it tells you that the key is missing.

## Costs

Before it starts, it tells you the model, the estimated and the maximum cost; in full only the first time each day, after that in a few words.

| Model | Cap per helper (`je_helfer = "auto"`) |
|---|---|
| Haiku | 0.15 USD |
| Sonnet | 0.40 USD |
| Opus | 0.75 USD |

- The caps are estimated, not measured: enough for all 20 rounds with Haiku and at least about 8 with Opus.
- The limits per task, day and month apply as well. If the caps do not fit under them, each helper gets its share of what is left, and the announcement says so.
- A helper that stops at a cap or limit is named in the spoken result ("Helper 2 used up its budget ...").
- On the Claude Code path there is no money cap and no fixed number of steps: a helper works as long as it gets somewhere. It stops when eight steps in a row bring nothing new. An emergency brake at 150 steps or 30 minutes per helper remains, and longer work uses more of your subscription's quota.

## When a helper has to stop

Two steps before any limit (cost cap, rounds, time, or getting nowhere) the helper is told, and it hands in what it has, with sources and with what is still missing. If it does not, the result lists the pages it read, with excerpts. If that is not enough for the task, Claude sends helpers again, only for the missing part.

## Windows

Each helper window closes as soon as its result is in. A window with a form a helper filled in stays, so that you can check and send it. To keep them all, say so ("keep the windows") or set `fenster_behalten = true`; they then stay for 30 minutes (`fenster_offen_min`). "Close the helpers" closes them right away.

Helpers open ordinary web pages without asking. What still asks: [Safety](safety.md).

All settings: [Configuration](configuration.md#schwarm-browser-helpers). Safety rules for helpers: [Safety](safety.md).
