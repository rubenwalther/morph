# Privacy

[Back to the README](../README.md)

In short: the audio stays on your PC, and Claude gets text and screenshots. **Since version 0.9.0 the first screenshot goes to Claude [while you are still speaking](#while-you-speak)**, if Morph thinks through Claude Code.

| What | Where it goes |
|---|---|
| Your voice, the wake word, fixed commands | stay on your PC. Recognition is local (faster-whisper), audio is never sent. While you say it, a screenshot may already go out ([when](#while-you-speak)). |
| Your task as text, screenshots of the screen it works on, window titles, button names | to Anthropic, during a task and, through Claude Code, [while you say it](#while-you-speak). Blocked windows are blacked out first. |
| Pictures of its board that you copy | stay in the clipboard of this PC, not in its history or cloud. Claude gets such a picture only when it looks at its own drawing. |
| Your notes | with every task to Anthropic: the text of visible notes; of hidden ones only the name and the number of entries |
| Your documents, while you ask about them | to Anthropic: the text of the whole folder with every question about it, if it is small enough: up to 80,000 characters, or 300,000 if you said "Load the whole folder". For a larger one: the list of files, excerpts of up to six matching pages, or one whole page. A page of a PDF also goes as a picture when Claude looks at it. With Claude Code, the text stays in Anthropic's cache for an hour, so that it does not have to be read again. A task about something else gets none of it; while you keep the folder loaded, only its name. |
| A whole document or page, when you ask about it | its text goes to Anthropic, also the part you cannot see. It comes from Windows or, if the program names the file and it is in the [places for your documents](configuration.md#ordner-your-documents), from the file itself. Blocked windows, password and card fields are left out; card and account numbers, keys and what follows a word like "password:" are masked. A file whose name sounds like passwords is never read whole. |
| Looking into a folder or tidying it up ("What's on drive D?", "Clean up my desktop") | the names, sizes and dates of the files in it go to Anthropic, never what is in them. Hidden files are left out, and folders with keys, sign-ins or browser profiles are never opened. |
| Showing or explaining a workflow | the recorded steps ([what is in them](usage.md#workflows)) go to Anthropic once as text, with a screenshot like any task, to turn them into instructions. Later the names and purposes of your workflows go with every task, the steps when a workflow is used. |
| Your habits | to Anthropic with every task |
| The name you gave Morph, and yours if you told it | to Anthropic with every task; both are in `einstellungen.toml`. The log only says that they changed |
| Connected to a chat | with every task, the whole conversation of that chat goes to Anthropic again, through Claude Code. It came from there, but it counts toward your quota each time. |
| "Tell the chat ...", "Ask the chat ..." | your sentence goes to Anthropic (a small Claude delivers it) and to the chat on your PC. The chat's reply goes the same way back. |
| A chat that uses Morph | what you say to it with push-to-talk, and the screenshots you allow, become part of that chat and go where the chat goes |
| Your clicks and keys while Morph shows you how or a mark is on the screen | stay on your PC and are only counted, never stored. Claude gets the result of the step ("clicked on the mark", "clicked somewhere else", "typed something") and a new screenshot. |
| Looking something up | the question goes to Anthropic, and from there to a web search; the pages it opens see an ordinary visit from your PC. Names, paths, file names, addresses, numbers and keys are removed from the question first, by patterns ([limits](known-limits.md#looking-things-up-papers-changing-itself)) |
| A paper you ask about | its text goes to Anthropic, and the figures Claude looks at. arXiv sees that the PDF is downloaded; if the paper is open in the browser at another address, that site does |
| Pages the swarm helpers read | to Anthropic, or to Google if you chose Gemini for the swarm |
| Text of the spoken answers | stays on your PC with the Windows voice or Piper; goes to Google only with a Google Cloud key (Chirp voice) |
| Pictures while it [watches along](usage.md#watching-along) | stay in memory on your PC, never on the disk, and are gone when it stops. Blocked windows are black before anything is kept or compared; if the window itself is blocked, it does not look. To Anthropic goes, when the watching begins, one picture of the watched window, and later, each time something new has come to rest there, the changed part of it as it was and as it is, the whole window smaller, and up to 1,800 characters of new text from it (with the title the window had at the start and has now, if the page in it changed): twelve times in a row at most, then once every 25 seconds. What it tells you is one sentence from there, and that sentence stands in the next request to Claude, too. When you ask what that was just now, a sheet of the last pictures. |
| Your tasks and screenshots, with the local model | stay on your PC |
| The log in `%LOCALAPPDATA%\Dirigent` | stays on your PC. It has no screenshots; typed text and heard words are kept only as their length, except with `--debug`. Why something went wrong is there as a keyword and with measured numbers (which self-check failed, why a reflex broke off, why a word took long to recognize, why nothing followed after its name). It does name your GPU, programs, the buttons Morph was about to click and the websites the helpers opened, and when a window was not found, the titles of the open ones. |
| Whether the resting figure covers your text | when another window lies under it, Morph looks at that screen by itself, and every few seconds at the small spot under the figure. Only where something is counts, not what; blocked windows are black. The picture is not stored and stays on your PC |
| Which programs are making sound | read from Windows all the time, so it doesn't [talk over a video](usage.md#how-much-it-talks); only how loud, never the sound itself, and it stays on your PC |
| The recent tasks in the app window | only in memory, gone when Morph is switched off; the log shows them only as their length |

## Files on your PC

These are in the data folder `%LOCALAPPDATA%\Dirigent`, as plain text and not encrypted:

| File | What is in it |
|---|---|
| `merkzettel.json` | your notes, also the last ones you put away |
| `modelle.json` | the last 60 3D models it built. With every task Claude gets the titles of the last twelve, the part names of the last four and the measurements of the model that is still on the board, and a whole model when it reuses one. |
| `langer_auftrag.json` | goal and steps of the last long task or persistent task |
| `ablaeufe.json` | your workflows, also the last ones you removed |
| `gewohnheiten.json` | your habits |
| `knoepfe.json` | how it found a button that a program names differently or not at all: the program, the word it looked for, and the shortcut or the label and place of the button. Also whom you meant when it asked, for example that "Alex" in Discord is called "alexkaa" there |
| `leiser.json` | only while it talks over a video: how loud the other programs were, so nothing stays quiet after a crash. Gone right after |
| `addons.json` | which [add-ons](usage.md#add-ons) are on, their controls, and when each was last shown. What a moment was about, for example a folder, is only there as a code |
| `arbeitsplatz.json` | the workspaces you asked it to remember: program, window title and position of each window. Blocked windows are left out. Say "Forget the workspace ..." to remove one |
| `erstprobe.json` | which of the three steps at the first start are done, and whether you want to keep a slow speech model. Never what you said |
| `schlank.json` | whether you knew Morph before version 1.0, so that an update switches nothing off |
| `kennenlernen.json` | whether you have been through the first steps, and how far. No names |
| `korrekturen.jsonl` | your corrections: what you said, what Morph did and answered, what you meant. This file is never sent. When it gets big, the older part moves to `korrekturen.alt`. |
| `unterlagen.json` | the folders you allowed, with path and the name you use. "Forget the folder" removes one, and the text kept of it. |
| `dateien.jsonl` | what it moved and renamed the last 40 times, with the old and the new place, so "Undo that" also works after a restart. This file is never sent, and the log has only numbers. |
| `ordner\` | the text of the last five folders you asked about, so it does not have to be read again. "Folder mode off" does not delete it, "Forget the folder" does. |
| `nachgelesen.json` | what it read up on and what helped: the question without anything personal, the short instructions and the page. Kept for 30 days of use |
| `papers\` | the last eight papers it downloaded, as PDF |
| `wuensche.json` | your wish list: what Morph could not do yet. Goes to Anthropic only when Claude looks at the list of settings |
| `vorschlaege.json` | when it last [suggested](usage.md#it-makes-suggestions) something, and which of its tools you said no to, each with one general word for the occasion, such as "download". Never what it was about. |
| `wiederholt.json` | checksums of tasks that worked, so Morph notices when you do something twice. Never what you said. |
| `verbindung\morph.json` | only with `an = true` under `[verbinden]`: port and secret for chats on this PC, new at every start, removed when Morph quits |
| `pruefbericht.txt` | what "Check yourself" found: works or not, times, places in the code, Windows version, GPU, screens, microphone, voice and model. No window titles, no sentences, no keys. Never sent by Morph; `pruefbericht-vorher.txt` is the one before. |
| `probe_bild.jpg`, `probe_buehne.jpg` | screenshots, only if you ran `uv run morph check`: the last one of each step, with blocked windows blacked out |
| `absturz.txt`, `absturz_buehne.txt`, `absturz_app.txt` | after a crash: where in the code each part of the program was, no text of yours |
| `stresstest.json` | memory numbers of the last `check memory`, nothing about you. Never sent. |

You can delete any of them while Morph is not running. `uv run morph uninstall` removes the whole folder. Do not put passwords in notes, habits or workflows.

`uv run morph connect` also adds an entry called `morph` to your Claude settings. It holds the command that starts the bridge to Morph and no secret. Titles of your chats are read from Claude Code's own files (`%USERPROFILE%\.claude\projects`); Morph never writes there. What you tell a chat, and what it replies, is not in the log.

## The microphone

By default it is on all the time and listens for the wake word. There is no separate wake-word model: the sentence is recognized on your PC, and the wake word is searched in the text. Until you say it or hold the key, nothing you say leaves the PC, with three exceptions: after "always listen", every sentence is a task and can go to Anthropic; after "listen freely", unclear sentences do ([below](#listen-freely)); and for about 12 seconds after a question of its own, Morph takes your next sentence as the answer.

Say "go to sleep" to stop listening. To use only the key, say "only listen to the key", or choose "Only the key" in the app window under Settings, Listening. The microphone is then closed until you hold it.

### Listen freely

Off by default. After "listen freely" ("Hör frei zu"), the PC sorts out what is surely not meant for Morph. What it cannot decide goes to Anthropic as one short text question, also as long as it only shows a dot and does not act:

- **What goes out:** the sentence (up to 700 characters), how long ago you last had to do with Morph, your last sentence to it, its last question, the name of the program in front ("Chrome", never the window title) and whether that is another AI, and whether you were quiet or talking to someone else before. A sentence from the last 12 seconds goes along if it stayed unclear whom it was for, or if you went on talking before that was decided.
- **What never goes out this way:** pictures, window titles, the course of the conversation, and the words of a sentence that was judged not to be for Morph, also not later.
- **When nothing goes out:** during calls and meetings and for a minute after, while another program is using the microphone, while anything is playing in the room, with the microphone off, in full-screen games, while it is quiet, and with the local model. Whether another program uses the microphone it reads from Windows' own list (Settings, Privacy, Microphone).
- **You see it every time:** a small ring appears on the figure as soon as a sentence goes out.
- **How often:** at most 40 questions an hour. They count toward your Claude subscription or cost API credit, a tenth of a cent or so each.
- **In the log:** one line per stretch of speech with the verdict, the reason as one fixed word, how sure and how fast. Never the words, nor how many.

## While you speak

Only on the Claude Code path, and on by default since version 0.9.0, also if you updated from an older version. In the [three steps at the first start](installation.md#first-start) nothing goes out at all, unless a task is already running. While Morph introduces itself after them, nothing goes out this way before the step with your first task, which says so.

- **When:** as soon as you speak with the key held, after the wake word, or in answer to a question of its own. In the modes "always listen" and "listen freely", a sentence without the key and without the wake word does not start it.
- **What goes to Anthropic before you have finished:** a screenshot, with blocked windows blacked out, and everything a task sends along: the names of the open windows, what you said and it answered in the last ten minutes, your visible notes, your habits, the names of your workflows and 3D models.
- **Even if nothing comes of it:** the screenshot has already gone out when your sentence turns out to be a fixed command like "Open Spotify", or when you break off.
- **Not your words:** they follow only when the sentence is complete and meant for Claude.

To turn it off, use the switch "Think along while you speak" in the app window, under Settings, What it thinks with. It is also there at the first start, on the last page of the three steps, before your first task. A task then sends its first screenshot when your sentence is complete. In `einstellungen.toml` it is the line `vorausdenken` in the section `[gehirn]`: change that line instead of adding a second `[gehirn]` further down.

## When idle

- **API path:** Morph sends nothing.
- **Claude Code path:** Morph starts up to two Claude Code processes in advance, and they wait for your task. Morph sends them nothing [until you speak](#while-you-speak), but whether Claude Code itself contacts Anthropic when it starts (login check, settings, updates) has not been checked. Turn this off with `vorwaermen = false` under `[gehirn]`.

## Downloads

At first use the speech model comes from Hugging Face. Chromium comes from Playwright, Piper voices if you set them up or say yes when Morph offers one, and Ollama models when you pull them. These are ordinary downloads; nothing from your PC is uploaded.
