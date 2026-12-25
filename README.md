# Morph

Morph is a voice-controlled desktop agent for Windows: you talk, it looks at your screen and does the work with Claude. It can also explain things by drawing on a board over your screen. Speech recognition runs on your PC, and before it sends, deletes or installs something, it shows you what it will do.

https://github.com/user-attachments/assets/b9c5f83b-e865-43e3-98d5-f1ec82037da9

<img width="2240" height="380" alt="states" src="https://github.com/user-attachments/assets/e928c12e-5158-4793-b4e1-5a561dd0ed18" />

## What it does

Say it in your own words, in English or German.

| You say | What happens |
|---|---|
| "Open the Wikipedia article about the von Neumann architecture" | The page opens. |
| "What is this?", while you hold the key and circle something with the mouse | It looks at that place and tells you. |
| "Chrome left and VS Code right" | The windows go there at once, without Claude. |
| "How does a heat pump work?" | It draws on a board over your screen and talks you through it, step by step. Interrupt it and ask back whenever you like. |
| "Write Tom in Slack that I'll be ten minutes late" | It types the message and shows you the whole text. It goes out after your "yes". |
| "Show me how to export a PDF" (experimental) | It does not click. It marks the next place and waits until you have clicked there. |
| "Find the three cheapest flights to Seattle and put them into a table" (experimental) | It notices by itself that this takes longer, shows the current step under the figure, and tries another way when one fails. |

## New in version 0.9.2

New and experimental. Each part has its own switch in the app, under Experiments.

It practices. What is too fast for thinking, or always the same, it tries in front of you until it works without Claude: a game with targets to click, "Play ... on YouTube", the same clicks every day. It keeps the best attempt. [Many games are still too hard for it](docs/known-limits.md#reflexes).

It shows you the place. Ask "What does it say about the price?" about a page or a PDF: it glides there, marks the line and shows it enlarged beside it.

It has a second figure, Aurora, a drop of light that turns into what it is doing. When it reads aloud what is on your screen, [a reading bar](docs/usage.md#the-reading-bar) goes along line by line. "Use the figure Aurora" switches, "Back to Morph" undoes it.

It waits for you. Say "Tell me when the download is done", go on working, and it tells you what appeared there. "Let's write a packing list, bit by bit" builds in small steps, and "No, not like that" changes only the last one.

All of this is early. [What has run on Windows so far, and what has not](docs/known-limits.md#what-has-run-on-windows). Everything that changed: [What is new](docs/changelog.md).

## New since version 0.9.0

It asks much less. Say "Stop asking" on a card, or choose "Cards only for important things" in the settings, and it simply does whatever can be undone and concerns nobody else. Text for other people, deleting and installing still wait for your yes. When there is a lot to confirm, it asks once: "Delete the old screenshots and installers" brings one card with everything on it, and "Yes, but keep the PDFs" takes those out.

"Clean up my desktop" takes seconds, and "Undo that" puts everything back. "Call Alex on Discord" finds the person and calls. "Play the interviewer" practices a conversation with you, with a coding task if the job calls for it.

It has its own window now, with the last tasks and all settings, and three drops come out of the figure when you point at it. At the first start it gets to know you, and you can give it a name.

Hold the right Shift key and say "Show me how a jet engine is built". Through Claude Code, Claude already has your screen before you finish the sentence, and the first parts stand on the board while it is still working out the rest. "Show me the turbine in more detail" gives that one part finer pieces, and "Let it run" makes it turn.

You also no longer have to know what something is called. "What do my linear algebra documents say about eigenvalues?" finds the folder by itself, and "File the invoice as always" is enough for something you have shown it once.

Say "Check yourself", and Morph tests more than 25 things on your PC and writes a report. What was called version 9 and 9.1 on these pages is 0.9.0 and 0.9.1, the numbers the program itself has always had.

## Install

1. Press the Windows key, type `powershell` and press Enter. A window opens that waits for text. (Start it just like that, not with "Run as administrator".)
2. Copy this line, click into that window, press Ctrl+V and then Enter:

```powershell
irm https://raw.githubusercontent.com/rubenwalther/morph/main/install.ps1 | iex
```

3. Leave the window open for 5 to 15 minutes. At the end it asks how Morph should think. After that, start it with the "Morph" icon on your desktop.

You need:

- Windows 11, or 64-bit Windows 10 version 2004 or newer, on an Intel or AMD processor (not ARM)
- a microphone, and speakers or headphones
- an Anthropic API key (you load credit first and pay per use), **or** Claude Code with your own paid Claude subscription, **or** a local model through Ollama (free, much weaker)
- a few GB of disk space
- optional: an NVIDIA GPU, for much faster speech recognition

Unless you choose the local model, what you say goes to Anthropic as text, together with pictures of your screen: [what exactly](#before-you-rely-on-it). The sound never leaves your PC.

Run the same line again to update. More: [installing by hand, updating, uninstalling](docs/installation.md).

## Quick start

1. **Choose how it thinks.** The installer asks at the end: API key, Claude Code or local model.
2. **Start it** with the "Morph" shortcut on your desktop, or with `cd "$HOME\morph"; uv run morph start`. The first start downloads the speech model. Meanwhile Morph introduces itself and [goes through the first steps with you](docs/installation.md#first-start).
3. **Hold the right Shift key**, say "Open the calculator and work out 12 times 13", and let go. Without the key, start with "Morph, ...".
4. **Approve or discard.** When a draft card waits for you, click its button, or hold right Shift and say "yes" or "no".
5. **Stop it at any time** with the Pause key, Esc twice, or "stop". Esc twice is on every keyboard, and without an NVIDIA GPU it is quicker than your voice. Moving the mouse only makes it wait; then it goes on.
6. **Settings and quitting:** Click the Morph icon next to the clock; Windows 11 may hide it behind the small arrow there. A right click on it has Quit. The cross at the figure only puts the figure away, and Morph keeps listening for its name.

By default the microphone stays on and listens for the wake word. Recognition runs on your PC. "Go to sleep" turns the listening off. "Always listen" (with push-to-talk) lets you talk without the key and without the wake word. "Listen freely" is in between: it works out from the context when you mean it, and unclear sentences go to Claude as text ([more](docs/usage.md#listen-freely)).

Here and there you will still read "dirigent", the old working name: the Python package and the data folder keep it ([all names](docs/configuration.md#names)).

## Before you rely on it

- **It controls your mouse and keyboard.** Before it sends, deletes or installs something, it shows what it will do, and you can stop it. It does not pay, buy or type passwords, as far as Windows tells it what is on the screen and the words on a button say what it does. Read [what protects you and what does not](docs/safety.md).
- **What leaves your PC:** never the audio. Claude gets your sentence as text and screenshots of your screen; banks and password managers on its list are black on them. If it thinks through Claude Code, the first screenshot goes out **while you are still speaking to it**, even if you then only say "Open Spotify". A switch turns that off: "Think along while you speak", in the settings. More: [Privacy](docs/privacy.md).
- **Speed:** median 2.9 s from the end of a sentence to the first action, measured before version 0.9.0 in [ten tasks in a row](docs/ten-tasks.md) with Opus 5.5 on my PC with an NVIDIA GPU. The default is Sonnet 5.5 now, which I have not measured that way. Without such a GPU, speech recognition is slower.
- **Cost:** with an API key you pay per use, about 6 cents per task in those ten with Opus 5.5, and it stops at 1 USD per task, 5 per day and 40 per month unless you change that. With Claude Code it uses the quota of your subscription. Long tasks and the swarm use much more of either. More: [How Morph talks to Claude](docs/claude.md).
- **How well it is tested:** opening, clicking, typing, arranging windows, drawing and explaining run every day, but on one Windows PC, mine. Much of the rest has been tried there a few times or only passed automated tests: [the list](docs/known-limits.md#what-has-run-on-windows).

## More it can do

Most of this needs Claude, not the local model, and it is experimental.

| Say, for example | What it is |
|---|---|
| "Write down milk and bread", later "tick off the milk" | a [note](docs/usage.md#notes) that stays on the screen, also after a restart |
| "Draw the water cycle", "Compare bike, train and car for my commute" | the [board](docs/usage.md#board-and-3d-models): charts, tables, formulas, graphs, sketches, code and 3D models |
| "Paint a sunset over the sea in Paint" | puts a whole picture into Paint, Word or a chat in one step |
| "What are you doing?", "Why did you do that?", "What can you do here?" | it [answers at once](docs/usage.md#while-it-works-and-between-tasks) and goes on working |
| "What do my linear algebra documents say about eigenvalues?" | answers [from your files](docs/usage.md#your-documents), with file and page |
| "Watch me: file an invoice" | [learns a workflow](docs/usage.md#workflows) from you; later "File the invoice as always" |
| "Summarize this document", "Do that again" | it reads [the whole text](docs/usage.md#programs-windows-screen), and repeats the last task |
| "This is too fast for me, you play" | [practices a reflex](docs/usage.md#reflexes) in front of you, and from then on does it without thinking |
| "From now on always answer in one sentence" | a [habit](docs/usage.md#habits-and-corrections) it keeps |
| "Rename all photos and keep at it" | a [long task](docs/usage.md#long-tasks): it goes on until everything is done or a limit is reached |
| "Swarm: compare the price of this monitor in four shops" | several [helpers](docs/swarm.md) read web pages at the same time |
| "Connect to the chat" | it knows what your [Claude Code chat](docs/usage.md#connect-to-a-claude-chat) knows |
| "Let me hear other voices", "Speak slower" | you [choose its voice](docs/voices-and-languages.md#voices) by ear |
| "Think more", "Use Opus", "Why are you so slow?" | [effort and model](docs/usage.md#model-path-account), and the measured reason |

Ask "What can you do?" and it tells you itself.

## Documentation

| Page | What is in it |
|---|---|
| [Usage](docs/usage.md) | all voice commands, board, notes, long tasks, your documents, workflows, the command line |
| [Configuration](docs/configuration.md) | every setting in a table, names and files |
| [Installation](docs/installation.md) | requirements, install by hand, first start, update, uninstall |
| [How Morph talks to Claude](docs/claude.md) | API key, Claude Code, local model, costs |
| [Safety](docs/safety.md) | when it asks, what it never does, emergency stop |
| [Privacy](docs/privacy.md) | what stays on your PC, what goes to the cloud |
| [Voices and languages](docs/voices-and-languages.md) | English, German, Windows voice, Chirp, Piper |
| [Swarm](docs/swarm.md) | browser helpers and their costs |
| [Video mode](docs/video-mode.md) | recording Morph with OBS |
| [Speed](docs/speed.md) | why it is fast, how to measure it |
| [Known limits](docs/known-limits.md) | what is weak or untested |
| [What is new](docs/changelog.md) | the versions and what they brought |
| [Third-party licenses](docs/licenses.md) | packages and models |

## License

MIT, see [LICENSE](LICENSE). Built with Claude Code.

Author: Ruben Walther

For security problems see [SECURITY.md](SECURITY.md).
