# How Morph talks to Claude

[Back to the README](../README.md)

| Path | Setting | You need | You pay | Limits |
|---|---|---|---|---|
| **Anthropic API** (default) | `weg = "api"` | an API key | per use | cost limits in Morph |
| **Claude Code** | `weg = "abo"` | Claude Code, logged in by you | your Claude subscription | only the quota of your subscription |
| **Local model** | `weg = "lokal"` | Ollama and a model | nothing | much weaker and slower |

The setting is under `[gehirn]` in `einstellungen.toml`. By voice: "Switch to the API", "Use my subscription", "Go local". On the command line: `uv run morph setup api|claude-code|local`.

You can start without an API key on the Claude Code and local paths. Switching to the API then tells you that the key is missing. A swarm over the API takes your Claude subscription instead if Morph itself works through Claude Code, says so, and stays there; otherwise it tells you, too.

## The API

`uv run morph key anthropic` stores your key in the Windows Credential Manager, never in a file. Morph sends every API request directly to Anthropic.

## Costs

- **API:** the limits per task, day and month ([`[kosten]`](configuration.md#kosten-cost-limits-in-usd)) are checked before every request to Claude. A request that is already running can end slightly above the limit.
- **Claude Code:** Morph has **no cost limit of its own** here. Usage counts toward the quota of your Claude subscription.
- "What did that cost?" tells you the cost of the last task and of today.

## Claude Code

If you install the unmodified Claude Code yourself and log in with your own account, Morph can use it instead of the API. It only starts the `claude` program as a subprocess. It never reads, copies or stores Claude login data, and it removes the Anthropic key and token variables from that subprocess's environment, so Claude Code uses your own login.

> Whether using your subscription this way is allowed is decided by Anthropic's terms for Claude Code (including its legal and compliance page), not by this project. Read them before you switch, and use the API key if in doubt.

How it is started (`befehl()` in `morph/brain/subscription_brain.py`):

```
claude -p --output-format stream-json --verbose --no-session-persistence
       --mcp-config <file> --strict-mcp-config --tools "" --allowedTools "mcp__dirigent__*"
       --permission-mode dontAsk --system-prompt-file <file> --model <model> [--effort <level>]
       [--include-partial-messages]
```

| Option | Why |
|---|---|
| `--tools ""` | none of Claude Code's built-in tools: no shell, no file editing, no web fetch |
| `--strict-mcp-config` with `--allowedTools "mcp__dirigent__*"` | only Morph's own tools, and every one goes through the same gatekeeper as on the API path |
| `--permission-mode dontAsk` | nothing is prompted; a tool that is not allowed above is refused |
| `--include-partial-messages` | sentences and drawings arrive while Claude is still writing them |
| `--input-format stream-json --replay-user-messages` | only for the processes started in advance (two at most); if this task needs another effort, one `apply_flag_settings` line goes in before the message |

While Morph is [connected to a chat](usage.md#connect-to-a-claude-chat), it adds `--resume <id> --fork-session --system-prompt-snapshot off`: a copy of the chat that is not saved, with Morph's own instructions instead of the chat's. Nothing is started in advance then.

To [tell or ask a chat](usage.md#connect-to-a-claude-chat) something, Morph starts one more, short-lived Claude Code that delivers the message. Its only tools are `ListAgents` and `SendMessage`, and it runs on Haiku. It counts toward the quota of your Claude subscription, also while Morph itself uses the API.

Morph never uses `bypassPermissions` or `--dangerously-skip-permissions`. Swarm helpers on this path start Claude Code the same way, with only their own browser tools (`morph/helpers/swarm_cli.py`).

## A second account

Say "Use the second account", or set `konto = "second"` under `[gehirn]`.

| Path | What the second account uses |
|---|---|
| API | the key `anthropic_second` (`uv run morph key anthropic_second`). If it is missing, Morph says so and never uses the first account's key instead. |
| Claude Code | the separate folder `~/.claude-second` (`CLAUDE_CONFIG_DIR`), where you log in yourself. Morph only checks that it exists. |

## Claude can switch, too

Claude itself can change the model, the path and the account, for example when you ask in your own words. It is told to do that only when you ask, but that is an instruction, not a check in the code.

- A switch to the API means paid use from the next task on, with the cost limits. Morph says so and shows it, right away and again at the end of the task.
- A switch to Claude Code means no cost limit from Morph.
- After Claude switches the model or the path, the rest of that task always uses the waiting draft card, never the countdown.

## The local model

Your tasks and screenshots stay on the PC. The model is set with `lokal_modell` under `[gehirn]`; check its license first ([licenses](licenses.md)). It is much weaker and slower than Claude, see [Known limits](known-limits.md).
