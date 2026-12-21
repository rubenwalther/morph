# 11 tasks I tried (not a benchmark)

Everyday tasks I tried on my own PC on 21 December 2026, each spoken once, in English. They show what Morph does on one machine, not how it compares to anything else. Several tasks came up spontaneously while recording, so this is a real session, not a curated set.

How it was measured: "Stopwatch on", then each task spoken once; the numbers come from `uv run dirigent bericht messung`.
Time to first action: from the end of my sentence (end of speech, or releasing push-to-talk) to the start of the first visible action, as logged in `bis_aktion_s`.
Total: until Claude reported the task as done.
Done: Claude reported it as done, and I watched each one on screen.
Cost: run on my Claude subscription through Claude Code, so no money was charged; the number is the equivalent API price that Claude Code reports, in USD.

Setup: Windows PC with an NVIDIA GPU (8 GB), speech recognition faster-whisper large-v3-turbo on the GPU, Claude Opus 5.5 through Claude Code, video mode on.

| # | Task (as spoken) | Time to first action (s) | Total (s) | Done | Cost (USD, API equivalent) |
|---|---|---|---|---|---|
| 1 | Work out 27 times 14 in the calculator. | 1.75 | 7.9 | yes | 0.088 |
| 2 | Paint the sunset over the sea in Paint. | 1.50 | 18.3 | yes | 0.116 |
| 3 | Search YouTube for lo-fi hip-hop and play the first video. | 1.70 | 8.2 | yes | 0.082 |
| 4 | Write three sentences about Zurich in Notepad. | 2.20 | 8.8 | yes | 0.104 |
| 5 | Turn the three sentences in Notepad into a bulleted list. | 3.61 | 34.5 | yes (21 rounds, inefficient) | 0.420 |
| 6 | Show me where to change the brush size in Paint. | 1.78 | 8.1 | yes | 0.078 |
| 7 | Could you fix the ship that's floating there? (it redrew the whole painting first) | 24.72 | 40.3 | yes | 0.194 |
| 8 | Open a Wikipedia page and explain to me what it is. | 2.03 | 8.7 | yes | 0.064 |
| 9 | What is this? (with a circle drawn around a photo) | 3.01 | 4.1 | yes | 0.043 |
| 10 | "Wipe your nose" (understood as "wipe your notes", cleared its drawings) | 2.41 | 3.1 | yes | 0.036 |
| 11 | Explain on the background why this is good compared to other AI tools. | 5.48 | 7.6 | yes | 0.048 |
| | **Median** | **2.20** | **8.2** | **11 of 11** (one with a misheard word) | **0.082** |
| | **Slowest** | **24.72** | **40.3** | | **0.420** |

Not in the table: a swarm run ("Swarm, compare three laptops under 1000 francs", four helpers on Claude Haiku over the API, 0.062 USD); I stopped it after 47 seconds to move its windows.
