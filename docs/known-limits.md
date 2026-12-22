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
- Long tasks are experimental and have only been tested with a simulated model. Claude itself reports what is done; Morph does not check whether that is true. This also goes for persistent mode.
- The limits of a long task (time, passes and cost under `[dauer]`) are checked before every pass. A pass that is already running finishes, and "Continue the long task" starts them anew. Whether the PC stays awake during a long task has not been confirmed yet; a closed lid always puts it to sleep.
- Morph looks for a quiet spot on the last screenshot. It does not know which window matters to you, so a board can still cover something you need. "Wipe that away" removes it.

**Persistent mode, folder mode, workflows and habits**

All of this is new and experimental. So far there are only automated tests on Linux, with fakes for Windows, the microphone and Claude. Nobody has used it on Windows yet.

- Persistent mode can use up your quota or a full day's API limit on a single request, and more passes do not guarantee a result.
- It recognizes a used-up quota by the message Claude Code gives. That has only been tested with a simulated message.
- While a long task is paused, a request in persistent mode that you stop halfway cannot be continued later. The paused long task stays.
- Whether you want one request to run until it is done is guessed from your words ("keep trying", "until you find it", "don't give up"). It can guess wrong in both directions.
- Folder mode searches by words, not by meaning: a question in other words than the files use may find nothing. Scanned pages without text cannot be searched, only looked at.
- For Word, Markdown, text and code files, the "page" Morph names is a section it cut itself, not a printed page. Old `.doc` and `.ppt` files and Excel files are not read.
- "Read this folder" asks Explorer for the path; with several tabs open it only knows the name and searches the usual places. That search ends after four seconds. A folder somewhere else: type its path, or set `wurzeln` under [`[ordner]`](configuration.md#ordner-folder-mode).
- Workflows are instructions for the model, not macros. Claude can take a different path from one time to the next, and every run costs as much as an ordinary request.
- The recorder knows only what Windows says about a click. In programs without named buttons it notes "a place without a name", and Claude has to work out the rest from what you say.
- Habits are instructions, too: Claude can forget one. Corrections are only written down, nothing changes by itself.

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
- Newest and least tried on Windows: persistent mode, folder mode, workflows and habits (not at all yet), then transcribing while you speak, the early screenshot, the video mode, notes, long tasks and the memory guard. The guard sees GPU memory only on NVIDIA cards, and its figure per swarm helper is an assumption, not a measurement.
- The one-line installer has run on a fresh Windows account and on a laptop without an NVIDIA GPU, where Morph then worked through Claude Code. The question at its end, the first-start question in the console and the tray app's setup dialog are covered by tests only against fakes on Linux.
