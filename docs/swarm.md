# Swarm

[Back to the README](../README.md)

Say "Swarm: ..." ("Schwarm: ..."), for example to compare prices in several shops. Up to four browser helpers work in parallel in their own Chromium windows, not logged in anywhere. You get a short spoken summary.

The swarm is experimental: over Claude Code and over Gemini it is only tested against fakes.

## What the helpers think with

| You say | Setting under `[schwarm]` |
|---|---|
| "Swarm over the API" (default) | `weg = "api"` |
| "Swarm via subscription" | `weg = "abo"` |
| "Swarm with Gemini" | `weg = "gemini"`, needs `uv sync --extra gemini`, `uv run morph key gemini` and `gemini_modell` |
| "Swarm with Haiku" (default) / "Swarm with Sonnet" / "Swarm with Opus" | `modell` |

Splitting the task and the summary use your main model.

**No API key?** If Morph itself thinks through Claude Code, the helpers use your subscription as well: it says so and changes `weg` to `"abo"` for good. Otherwise it tells you that the key is missing.

## Costs

Before it starts, it tells you the model, the estimated and the maximum cost.

| Model | Cap per helper (`je_helfer = "auto"`) |
|---|---|
| Haiku | 0.15 USD |
| Sonnet | 0.40 USD |
| Opus | 0.75 USD |

- The caps are estimated, not measured: enough for all 20 rounds with Haiku and at least about 8 with Opus.
- The limits per task, day and month apply as well. If the caps do not fit under them, each helper gets its share of what is left, and the announcement says so.
- A helper that stops at a cap or limit is named in the spoken result ("Helper 2 used up its budget ...").
- On the Claude Code path there is no money cap for helpers, only time and steps.

## Windows

The helper windows stay open for 30 minutes (`fenster_offen_min`). "Close the helpers" closes them right away.

All settings: [Configuration](configuration.md#schwarm-browser-helpers). Safety rules for helpers: [Safety](safety.md).
