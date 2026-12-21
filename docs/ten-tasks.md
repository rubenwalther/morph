# 10 tasks from one real session (not a benchmark)

Everything I asked Morph between "Stopwatch on" and "Stopwatch off" while recording the launch video on 21 December 2026, in order, nothing left out. It shows what Morph does on one machine, not how it compares to anything else.

How it was measured: "Stopwatch on", then each task spoken once; the numbers come from `uv run dirigent report measure`.
Time to first action: from the end of my sentence (end of speech, or releasing push-to-talk) to the start of the first visible action (for a pure answer: until the answer is complete), as logged in `bis_aktion_s`.
Task time: from the start of the request until Morph reported it as done.
Cost: it ran on my Claude subscription through Claude Code, so no money was charged; the number is the equivalent API price that Claude Code reports, in USD.

Setup: Windows PC with an NVIDIA GPU (8 GB), speech recognition faster-whisper large-v3-turbo on the GPU, Claude Opus 5.5 through Claude Code, video mode on.

| # | Task (as recognized) | First action (s) | Task time (s) | Result | Cost (USD) |
|---|---|---|---|---|---|
| 1 | Open the Wikipedia article about the von Neumann architecture. | 1.78 | 4.3 | done | 0.045 |
| 2 | What is this? (I circled the diagram) | 2.98 | 2.5 | done | 0.031 |
| 3 | Can you explain it a bit more? | 2.81 | 4.9 | done | 0.040 |
| 4 | Can you please paint a sunset over the sea in Paint? | 1.72 | 12.9 | done | 0.090 |
| 5 | Please add a ship and maybe a small island with a tree. | 12.09 | 13.3 | done, but the ship looked wrong | 0.081 |
| 6 | That looks wrong and also the stuff to the right is not right. Please fix it and think a bit harder. (I circled it) | 8.28 | 20.6 | fixed | 0.144 |
| 7 | Now play me some good lo-fi type beat on YouTube. | 1.78 | 7.6 | done | 0.080 |
| 8 | Close the live chat please. | 1.75 | 4.8 | done | 0.065 |
| 9 | And also could you please explain visually what you can also do? | 4.33 | 6.1 | done | 0.044 |
| 10 | Why? | 3.01 | 2.6 | asked back what "why" refers to | 0.030 |
| | **Median** | **2.90** | **5.5** | **10 of 10** | **0.055** |
| | **Slowest / most expensive** | **12.09** | **20.6** | | **0.144** |
