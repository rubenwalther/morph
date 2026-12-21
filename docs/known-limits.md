# Known limits

[Back to the README](../README.md)

**Platform**

- Windows only (64-bit). English and German; the log file and the comments in `einstellungen.toml` are in German.
- It sees one screen per image and switches; there are no screenshots across several screens in one step.

**Speech**

- Without an NVIDIA GPU, recognition is slower. On the author's laptop the large speech model took 12 to 20 s per sentence on the CPU. The small model, the default without an NVIDIA GPU, has not been measured there yet.
- Push-to-talk is the reliable way. Recognition of the wake word "Morph" and the English Windows voice have not been measured. Swiss German and noisy rooms are untested.
- The fixed English commands are tested against the text the recognition delivers, not against audio.

**Drawing and teacher mode**

- The board and the experimental teacher mode have been tested in Chromium on Linux with five screen sizes and 80 everyday and university questions, answered by Claude Sonnet 5.6 with Morph's own instructions. They have not been tested on Windows yet.
- Formulas are typeset by Morph itself, not by a LaTeX engine: fractions, roots, sums, limits, accents, `cases`, matrices and `aligned` work, rare commands appear as plain words. Letters the handwriting font does not have (Greek, for example) come from a Windows font.
- What is on the board comes from a language model and can be wrong. Morph checks only what it calculates itself (matrix products, graphs from an expression).
- Notes are saved as plain text in `merkzettel.json` in the data folder, the goal and steps of the last long task in `langer_auftrag.json`. Do not put passwords there.
- Long tasks are experimental and have only been tested with a simulated model. Claude itself reports what is done; Morph does not check whether that is true.
- The limits of a long task (time, passes and cost under `[dauer]`) are checked between passes. A pass that is already running finishes, retries after an error can go past them, and "Continue the long task" starts them anew. Keeping the PC awake during a long task has not worked reliably yet.
- Morph looks for a quiet spot on the last screenshot. It does not know which window matters to you, so a board can still cover something you need. "Wipe that away" removes it.

**Models**

- Fable (`claude-fable-5-2`) is experimental: it costs twice as much as Opus, and whether your Claude plan includes it in Claude Code has not been checked.
- The local model is much weaker and slower than Claude: in the only run on the author's PC, one step with qwen2.5vl:7b took longer than the 180 s limit, because the model only partly fit into an 8 GB GPU.
- The swarm over Claude Code and over Gemini is only tested against fakes.
- On the Claude Code path it is unverified whether a waiting Claude Code process already counts against your usage (turn it off with `vorwaermen = false` under `[gehirn]`), and whether Claude Code accepts the early screenshot. If it does not, that task runs once without pre-warming and later tasks are pre-warmed without the image.

**Safety**

- The gatekeeper's bank list is a list of names: a bank whose window title and address it does not know is not blocked. Add yours to `regeln.toml`.
- Where Windows does not name a button, the gatekeeper cannot judge it.
- Pasting into ordinary fields does not ask ([details](safety.md#only-an-instruction-not-enforced-by-code)).

**Testing**

- The test suite (`python -m pytest tests`, runs on Linux) uses fakes for Windows, the microphone, Claude, Claude Code, Ollama and the browser. The Windows parts themselves (mouse, keyboard, windows, overlay, microphone, clipboard) have only been tried on the author's own PCs.
- Newest and least tried on Windows: transcribing while you speak, the early screenshot and the video mode.
- The one-line installer has run on a fresh Windows account and on a laptop without an NVIDIA GPU, where Morph then worked through Claude Code. The question at its end, the first-start question in the console and the tray app's setup dialog are covered by tests only against fakes on Linux.
