# Known limits

[Back to the README](../README.md)

What is weak, experimental or not tested yet, by topic. What protects you is on the [Safety](safety.md) page.

## Platform

- Windows only (64-bit). English and German; the log file and the comments in `einstellungen.toml` are in German.
- It sees one screen per image and switches; there are no screenshots across several screens in one step.
- The figure and the board are on one screen at a time. While Morph works on the other screen, a board you left standing cannot be seen; it comes back afterwards.

## Speech

- Without an NVIDIA GPU, recognition is slower. On the author's laptop the large speech model took 12 to 20 s per sentence on the CPU. The small model, the default without an NVIDIA GPU, has not been measured there yet.
- Push-to-talk is the reliable way. Recognition of the wake word "Morph" and the English Windows voice have not been measured. Swiss German and noisy rooms are untested. A name of your own may be recognized better or worse; when you call it for the first time, it remembers how the recognition spelled it.
- The introduction at the first start has been tested with fakes and its window in Chromium on Linux, not yet on Windows.
- The fixed English commands are tested against the text the recognition delivers, not against audio.
- A whole sentence in the other language is recognized as such only with an NVIDIA GPU, and that has never run with the real speech model. It asks the model for the language while it transcribes, needs to be very sure, and switches itself off if it costs time. The setting is `zweisprachig` under `[ohr]`.

## Talking while it works, follow-up questions

- Little tried on Windows: sentences kept for later, and answering without the wake word. Only tested on Linux with fakes: changes to a draft by voice.
- Hearing its name in the middle of your sentence has only been tested with a simulated microphone. With loudspeakers it also searches what it said itself for its name; if it just said its own name, it waits for your whole sentence.
- Whether what you said meanwhile changes the current task or comes after it is Claude's decision. While it is still thinking about its first step, it cannot hear you yet; "Stop, ..." and "No, ..." work at any time.
- For about 12 seconds after a question of its own, Morph takes the next sentence as the answer. A television can fill that gap. It then has the same rights as a sentence with the wake word: every card waits for your key.

## Drawing and teacher mode

- The board and the experimental teacher mode have been tested in Chromium on Linux with five screen sizes and 80 everyday and university questions, answered by Claude Sonnet 5.6 with Morph's own instructions. On Windows they have run on the author's own PC for a few days, not systematically.
- Formulas are typeset by Morph itself, not by a LaTeX engine: fractions, roots, sums, limits, accents, `cases`, matrices and `aligned` work, rare commands appear as plain words. Letters the handwriting font does not have (Greek, for example) come from a Windows font.
- What is on the board comes from a language model and can be wrong. Morph checks only what it calculates itself (matrix products, graphs from an expression).
- Flying to a part of a 3D model has mostly been seen with software rendering on Linux. Without a GPU the model does not fly there, the part only lights up. Whether Claude reuses a model or builds a new one is its decision; "take the same model" helps. Large gaps in a 3D model are normally only closed if Claude says what belongs together.
- On one Windows PC, a 3D model crashed the figure and the board. That is fixed, and the same PC now draws such models at 61 frames per second. If the display crashes for another reason, it restarts within seconds without the drawings. Right after a 3D model, Morph then draws such models more simply (nothing moves along shafts and pipes, models that are cut open stand still), and if that crashes too, as a still picture. "Check yourself" tries all three versions and keeps the best one that works.
- Copying the board has only run in the self-check on Windows so far, not into a real document. The picture has the background of the board, dark or light. If something is still being drawn, it waits for that, at most eight seconds.
- Notes are saved as plain text in `merkzettel.json` in the data folder, the goal and steps of the last long task in `langer_auftrag.json`. Do not put passwords there.
- Long tasks are experimental and have only been tested with a simulated model. Claude itself reports what is done. From three steps on, Morph sends it back once with a fresh screenshot to look at the result, but whether it looked closely enough nobody checks. This also goes for persistent mode.
- The limits of a long task (time, passes and cost under `[dauer]`) are checked before every pass. A pass that is already running finishes, and "Continue the long task" starts them anew. Whether the PC stays awake during a long task has not been confirmed yet; a closed lid always puts it to sleep.
- A board always comes to its usual place. It keeps clear only what the drawing itself points at, so it can cover something else you need. Drag it aside, or say "Wipe that away". What is on a board does not rearrange itself when you make the board bigger, it only grows.

## Persistent mode, your documents, workflows and habits

All of this is experimental. So far there are only automated tests on Linux, with fakes for Windows, the microphone and Claude. On Windows, persistent mode has run once for about a minute, the rest not at all.

- Persistent mode can use up your quota or a full day's API limit on a single task, and more passes do not guarantee a result.
- It recognizes a used-up quota by the message Claude Code gives. That has only been tested with a simulated message.
- While a long task is paused, a task in persistent mode that you stop halfway cannot be continued later. The paused long task stays.
- Whether Morph should keep at a task is guessed from your words ("keep at it", "until you find it", "don't give up"). It can guess wrong in both directions.
- In a folder that is too big to be taken in whole, Morph searches by words, not by meaning: a question in other words than the files use may find nothing. Scanned pages without text cannot be searched, only looked at.
- For Word, Markdown, text and code files, the "page" Morph names is a section it cut itself, not a printed page. Old `.doc` and `.ppt` files and Excel files are not read.
- "Read this folder" asks Explorer for the path; with several tabs open it only knows the name and searches the usual places. That search ends after four seconds. A folder somewhere else: type its path, or set `wurzeln` under [`[ordner]`](configuration.md#ordner-your-documents).
- The shorter approvals (what you asked for yourself, dictated messages, "do it yourself", "yes to everything", "is the typed text still there?") have only been tested on Linux with rebuilt Windows elements. If a program does not name its fields or their content, you get the usual card. The same goes for reading the top result of the Windows search before Enter; until that works on your Windows, only the exact name of an installed program opens it without a card. In WhatsApp and the Claude app, neither the field nor the title names the conversation, so Morph takes the name from the list on the left that also stands at the top of the window. This has never run on Windows; where it finds nothing, the card says so, and a dictated message gets the longer countdown.
- Whether a terminal is waiting for a command is read from its last line. Tested with rebuilt terminals on Linux (Windows PowerShell, cmd and bash prompts) and with one command in Windows Terminal. In the old console window, characters sent without a key did not arrive on one Windows 11 PC, so Morph types there with the real keys of your layout, and sends what your keyboard does not have as finished characters. That has not run on Windows yet. If something else stands there than it typed, it stops without pressing Enter.
- "Cards only for important things" has only been used on one Windows PC, for a day. Whether microphone and output are the same headset is read from the identifier Windows gives a device; if a driver leaves it out, a video or a call on the PC makes a sentence count as before. "Check yourself" shows it. A Bluetooth loudspeaker with a microphone that Windows calls "Headphones" cannot be told apart from a headset; then a video on it could say the name.
- Approving without the key depends on Windows naming the program that makes sound. This has never run on Windows. If it fails, you need the key as before.
- The one yes for a workflow has never run on Windows. If a chat app names its message field differently than expected, you get the usual card. The same goes for folders inside OneDrive.
- Changing single lines in Notepad and code editors goes through the clipboard: Windows may keep the text of the file in its clipboard history. Changing them in Word has never run on Windows; if Windows does not mark exactly the right spot, Morph changes nothing and says so.
- Tidying up files has only been tested on Linux with a rebuilt Windows disk, and with the real Claude on a rebuilt desktop of 40 files. "Check yourself" tries it on your PC. A file that is open in a program which does not lock it, for example Notepad, is moved; saving it there creates it again in the old place. A whole folder is never moved to another drive. "Undo that" only knows what Morph moved, not what you moved yourself.
- Which pages in the browser count as "other people read this" is judged by the window title. A small forum with an unusual name can be missed; then the usual 3-second card appears.
- Reading a whole document has only been tested with fakes. If Windows gives only the visible part and the file cannot be found, Morph enlarges the window, scrolls through it and puts it back; what loads late can be missing, and the window can end up a few lines off.
- "Do that again" works for about four hours and until a restart. What it repeats without Claude stops at the first difference.
- Workflows are instructions for the model, not macros. Claude can take a different path from one time to the next, and every run costs as much as an ordinary task.
- The recorder spots secrets by the field's name and the look of the value. It may leave out a harmless value (a field named "Account" or "Card"), and it may record a secret that gives no sign, such as a shown password in a field without a name.
- The recorder knows only what Windows says about a click. In programs without named buttons it notes "a place without a name", and Claude has to work out the rest from what you say.
- Habits are instructions, too: Claude can forget one. Corrections are only written down, nothing changes by itself.

## Connect to a Claude chat

New and experimental. Tested on Linux with Claude Code 2.1.354 against a simulated Claude, without an account. Nobody has used it on Windows yet, and no real model has answered.

- Not known yet: whether chats in VS Code and in the Code tab of the desktop app show up, whether messages reach them on Windows, how long the desktop app lets a chat wait for your voice, and whether a chat keeps listening after several sentences.
- It needs a recent Claude Code, 2.1.257 or newer, for connecting, listing chats and sending messages.
- While connected, every task sends the whole chat again. Long chats are slower and use noticeably more quota, most of all in persistent mode and in long tasks. Nothing is started in advance then, so each task also takes about two seconds longer.
- Morph gets the conversation, not the settings: tools, extra folders and permissions of the chat stay with the chat.
- A Claude Code chat inside WSL and Morph on Windows cannot find each other. Chats in the browser, on the phone and in the cloud cannot be connected.
- A chat that skips permission prompts holds messages back until you approve them there. Morph then says that no reply has come yet.
- Titles come from files whose format Claude Code can change at any time. Then a chat may show up with a number instead of a title.
- Morph leaves out its own name when it reads titles and replies aloud. Otherwise the microphone could hear it and take it for a task.

## Marks, "Show me how" and the figure's looks

New and experimental. The overlay was looked at and measured in Chromium on Linux. Everything that asks Windows (window under the mark, UI Automation, clicks, scrolling) is only tested with fakes and has never run on Windows.

- The liquid figure needs WebGL 2. Without it, or if the graphics driver gives up, the older drawn drop takes over, with the same states but without the flights and somersaults.
- A mark can only be as right as Claude's guess of the place. Small or crowded targets can be missed.
- Morph does not watch the mouse wheel directly. It assumes that you scrolled when Windows reports input although the pointer stands still and no key is down. So it can miss scrolling while the pointer moves, dragging a scroll bar, and touch or pen. A mark on a window that does not name its buttons and fields may then stay at the old place until you click, press a page key or the mark times out.
- The other way round, marks on such windows disappear early: after any scroll, resize, new title or click in that window. Browsers, Office and most Windows programs name their buttons and fields; games and canvas apps do not.
- To see whether a page's fixed header covers a target, Morph checks only one point, in the middle of the target.
- "Show me how" takes one request to Claude per step, so every step costs a few seconds and some quota.
- With pen, touch or a screen reader the click may not be noticed. Say "next".

## Buttons for the mouse

- New. The buttons were tried on the real overlay page in Chromium on Linux, with a rebuilt Windows underneath, not yet on a real Windows PC. The field for typing has never been opened with the real Qt. While you drag the figure with the line open, the text in it follows a moment later than the line.
- They need a mouse or touchpad. With a finger, a pen or remote-control software that makes its own clicks they do nothing; use the key or your voice.
- Over a window that runs as administrator Windows does not let Morph see the mouse. The buttons then disappear and come back a few seconds after the pointer has left it. The field for typing does not open while such a window is in front.
- While you point at a button or a board, the pointer keeps the shape the window below gives it.
- A left click on a board belongs to the board and does not reach the window under it.

## Several actions in one go

- Finding a button by its exact name and reading a field back passed "Check yourself" on one Windows 11 PC. If the fast search does not work on yours, Morph goes through the elements one by one, which is slower.
- Finding buttons that have another name or none has only been tested against rebuilt versions of Discord, WhatsApp, Paint and Explorer, not the real ones. The words and shortcuts it knows are a fixed list written from memory, and none of the shortcuts has been checked in the real program.
- Calling someone has only been tested against a rebuilt Discord, made from the log of a real one. In WhatsApp, Teams and Slack the names of the buttons and the search shortcuts are from memory. Discord, WhatsApp or Teams in a browser tab are left to Claude, step by step.
- In games and canvas apps Windows does not know the buttons at all. Claude goes on step by step with screenshots.
- Whether a command in the terminal failed is read from its output. A command that fails without printing anything looks like a success. With a prompt Morph does not recognise, it does not run several commands in a row.

## Check yourself

- It has never run on Windows itself, so the first reports may also show mistakes in the check and not in Morph.
- It measures in its own test window. A program that handles the mouse, the clipboard or UI Automation in its own way can still behave differently.
- It cannot hear whether the voice comes out of the right speakers, and it recognizes a sentence spoken by its own voice, not by you.

## Models

- Fable (`claude-fable-5-2`) is experimental: it costs twice as much as Opus, and whether your Claude subscription includes it in Claude Code has not been checked.
- The local model is much weaker and slower than Claude: in the only run on the author's PC, one step with qwen2.5vl:7b took longer than the 180 s limit, because the model only partly fit into an 8 GB GPU.
- The swarm over Claude Code and over Gemini is only tested against fakes.
- On the Claude Code path a waiting Claude Code process sends no request to the API and accepts the early screenshot (checked with version 2.1.353). If another version does not accept it, that task runs once without pre-warming and later tasks are pre-warmed without the image.
- Drawing while Claude is still writing works only as fast as its text arrives. Morph asks Claude Code to stream it; the line `eingabe` in the log shows whether it did (`stuecke`, `dauer_s`) and how much earlier the first shape was there (`vor_s`).
- Reading ahead while you speak and drawing while Claude writes have been tested with the real Claude Code against a simulated API, not yet in everyday use. `uv run morph report measure` shows whether it saves time on your PC.

## What the safety checks miss

- The gatekeeper's bank list is a list of names: a bank whose window title and address it does not know is not blocked. Add yours to `regeln.toml`.
- Where Windows does not name a button, the gatekeeper cannot judge it.
- Pasting into ordinary fields does not ask ([details](safety.md#only-an-instruction-not-enforced-by-code)).

## What has been tested

- The test suite (`python -m pytest tests`, runs on Linux) uses fakes for Windows, the microphone, Claude, Claude Code, Ollama and the browser. The Windows parts themselves (mouse, keyboard, windows, overlay, microphone, clipboard) have only been tried on the author's own PCs.
- The self-check of version 9 passed 27 of 28 points on the author's Windows 11 PC on December 23, 2026: screenshots, blocked windows, the board on two screens, copying it, 3D models, clicking, typing, pasting, several steps in one go, dragging, the stop key, microphone, voice and speech recognition.
- Not used on Windows in everyday work yet: most of what is new in [version 9](changelog.md), asking about your documents, workflows, habits, the chat connection, the moving marks and "Show me how". Little tried there: transcribing while you speak, the early screenshot, the video mode, the board, lessons and 3D models, notes, interrupting it, the swarm over the API, long tasks, persistent mode and the memory guard. The guard sees GPU memory only on NVIDIA cards, and its figure per swarm helper is an assumption, not a measurement.
- The one-line installer has run on a fresh Windows account and on a laptop without an NVIDIA GPU, where Morph then worked through Claude Code. The question at its end, the first-start question in the console and the tray app's setup dialog are covered by tests only against fakes on Linux.
- The app window has run in a real browser against a stand-in for Qt, not yet in the real window on Windows.
