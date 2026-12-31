# What is new

[Back to the README](../README.md)

"What is new?" ("Was ist neu?") and "Which version are you?" ("Welche Version bist du?") give you the short form by voice.

What was called version 9 and 9.1 on this page is 0.9.0 and 0.9.1 now, as the program has always called itself. Versions 1 to 8 are older, 1.0.0 comes after them.

## Version 0.9.3

Repairs, most of them tested automatically only.

- **It no longer quits by itself.** Its own crash log could do that on Windows.
- **It listens faster:** a cough no longer blocks it for seconds.
- **Cards say what will happen,** in plain words, also for commands in the terminal.
- **Boards stay where they are,** only what is different is drawn again.
- **Circling works on every screen.**
- **Text typed into the Windows 11 editor** arrives as it was meant.
- **Reflexes keep their best run,** and nothing holds up the stop key.

## Version 0.9.2.1

Nothing new to use, the same program in a tidier house.

- **It no longer needs more memory the longer it runs.**
- **The package is called `morph` now,** sorted into folders. Settings, notes, reflexes, keys, shortcuts and connected chats stay.
- **Updating tidies up:** the old files go into `vorher`, your own add-ons come along.

## Version 0.9.2

Most of this is new and experimental; what you don't want you can turn off under Experiments. It has passed automated tests; only part of it has run on Windows, on one PC: [which parts](known-limits.md#what-has-run-on-windows).

- **Reflexes.** What is too fast to think about, or always the same, it practices in plain sight until it works without Claude: a game with targets to click, "Play ... on YouTube", the same clicks every day. In small games it steers a figure, finds out what the keys do, dodges and starts again after losing, but never presses a button with a price on it. It keeps the best attempt, and only says it got better when luck does not explain it. Many games are still [too hard for it](known-limits.md#reflexes) ([reflexes](usage.md#reflexes)).
- **It shows you where it says so.** Ask about a page or a PDF: it glides to the place, marks it, and shows it enlarged beside it ([more](usage.md#showing-where-it-says-so)).
- **It reads along.** In a game or a form it can keep reading the window and mark your next move until you say "Stop" ([more](usage.md#everyday-reflexes)).
- **"Tell me when the download is done."** It waits beside your work, compares before and now, and tells you what appeared there, once or every time. If it can no longer see the window, or is not sure, it says so ([watching along](usage.md#watching-along)).
- **You build together.** "Let's write a packing list, bit by bit": it works in small steps, and "No, not like that" changes only the last one ([more](usage.md#build-something-together)).
- **You can just talk.** "Listen freely": it works out from the context when you mean it. At first it only shows a dot ([more](usage.md#listen-freely)).
- **The mouse is yours.** Moving it no longer ends a task, only a running reflex: it lets go, waits, looks again and goes on. After an interruption it still knows what you wanted and what is done.
- **Boards find their own place,** where they hide nothing you need. Drag a corner: narrow stacks things, wide puts them side by side, large adds details. Landscapes stand there in 3D.
- **The figure keeps out of the way.** It sits on no text, moves to the other screen when you drag it there, and can have [a fixed home](usage.md#screens). One click on its cross, or "Go away", and it slips into the edge, quiet until you call its name.
- **It learns.** When it gets stuck, it reads up on the web and carries on. "Explain this paper" goes through the whole PDF with its figures. "Click a bit slower" changes it, "Back" undoes that.
- **It doesn't talk over your videos.** While one plays, it writes.
- **Files:** "Write that into a TXT on my desktop" is one step, and it can look in any folder you name.
- **Add-ons:** Focus, remembering your workspace, and a few rare moments, each with its own switch ([add-ons](usage.md#add-ons)).
- **Another figure,** Aurora ([more](usage.md#board-and-3d-models)). She turns into what Morph is doing: a line of light while it reads, a frame, the card. When it reads aloud, [the reading bar](usage.md#the-reading-bar) goes along line by line.
- **If the GPU drops out,** after a driver restart or sleep, the figure, boards and models come back by themselves.
- **It starts while you talk.** "Open Spotify and then ..." opens it before you have finished (needs an NVIDIA GPU).
- **Video mode** is made to no longer blink while it takes its own screenshots.
- **Safer after an update.** If you installed 0.9.0 and updated, your `regeln.toml` stayed the old one, and some checkout buttons ("Complete order") were missing in it. What ships as blocked now always applies. And a click on a card no longer reaches the window below.
- **A more honest first start.** It says that pictures of your screen go to Anthropic, and has a switch for the early one. It says "Connected" only after Claude has answered. If a settings file is broken, it names the line, and if the Visual C++ runtime is missing, it says that instead of blaming the internet.
- **For developers.** The code is in English now, split by topic, typed, and checked with `ruff` and `mypy`. Tests, log fields and settings still have German names. How it is built: [README](../README.md#how-it-is-built).

## Version 0.9.1

Tried by hand on one Windows 11 PC, where most of it worked.

- **One window for everything.** A click on the icon in the taskbar shows what it is doing, the last tasks with "Again", all settings and the log.
- **It gets to know you.** At the first start it goes through eight short steps with you, by voice or in its window. "Set yourself up again" repeats it ([first start](installation.md#first-start)).
- **Give it a name.** "Call yourself Nova" makes that the wake word and the name in everything it says and shows. "Call me Alex" tells it yours, and in German it can say "du" ([names](usage.md#names)).
- **Everything also works with the mouse.** Point at the figure, and three drops come out: settings (or stop), typing and the microphone. The card has buttons like "Send" and "No", and boards, notes and speech bubbles get a small cross. Morph can never press these buttons itself ([how that is made sure](safety.md#clicks-on-the-overlay)).
- **You see whether it listens.** Say its name and the figure listens while you talk (needs speech recognition on the GPU).
- **"Cards only for important things."** One setting, or "Stop asking" on a card, and it just does what can be undone and concerns nobody else. Text for others, deleting, paying and installing [still ask](safety.md#cards-only-for-important-things).
- **One card for everything.** "Delete the old screenshots and installers from my downloads" collects first and asks once. "Yes, but keep the PDFs" takes them out. It all goes to the Recycle Bin, and "Undo that" brings it back.
- **"Clean up my desktop"** takes seconds, without a card, and can be undone.
- **You never have to know the right sentence.** Say it your way. If it still needs your yes, it asks "Shall I?" and shows a button.
- **"Call Alex on Discord"** finds the person and presses the button by name. "Stop" while it is ringing hangs up.
- **Fewer cards for addresses.** Well-known sites no longer ask; forms, sign-ins and redirects there still do.
- **It says who gets it.** The card and a short spoken line name the person or conversation before anything goes into a chat or mail.
- **"Unmute me in Discord"** works although the button there is called "Mute", and never mutes you by accident.
- **"Get off my monitor" and "Move here" mean it.** It stays there, and a task stays on the screen where it began ([screens](usage.md#screens)).
- **It says why your PC is out of RAM** and offers to close a program.
- **"Load the whole folder."** Claude gets all of it and answers without searching ([your documents](usage.md#your-documents)).
- **It changes only what you asked for in a text file,** and "Undo that" brings back the old text.
- **Boards sit still,** also when it turns the page. Move them with the mouse or say "Make it bigger" or "Use the whole screen". 3D models run smoothly and fit together.
- **Practice a conversation.** "Play the interviewer for my interview at ..." or "Quiz me on chapter three": one question at a time, and "Thanks, that's enough" brings short, honest feedback ([more](usage.md#practice-a-conversation)).

## Version 0.9.0

Has run on one Windows 11 PC: the self-check there passed 27 of 28 points. Most of the rest has only passed automated tests.

- **It starts while you are still talking** (with Claude Code). Before you finish your sentence, Claude has the screenshot, the names of the open windows and what came before. Nothing is clicked, said or shown until then. So a screenshot goes to Claude even if you then only say "Open Spotify". [One switch](privacy.md#while-you-speak) turns this off.
- **You watch the drawing grow** (with Claude Code). The first shape, the first step of a lesson and each part of a 3D model appear as soon as they are ready.
- **Just say what you want.** You no longer have to know what something is called:
  - "What do my linear algebra documents say about eigenvalues?" finds the folder by itself.
  - "File the invoice as always" runs what you have shown it. If something worked twice, it offers once to remember it.
  - "Where do I change the resolution?" can show you the place, "No, you do it" makes it click.
- **It reads the whole document,** not only what you can see: "Summarize this document".
- **"Do that again"** repeats the last task, also changed: "The same, but with Chrome". It never sends or deletes blindly.
- **It asks less.** What your own sentence says, like "Click Commit changes" or a message you dictate word for word, it shows for a second and then does. A message that Claude worded waits for you, with the whole text on the card. Deleting and installing still ask.
- **Fewer cards in a terminal.** Commands that only read, and commands you named yourself, wait for no yes.
- **Approve without the key, if you want that.** It is off, and [Safety](safety.md#approving-without-the-key) says what stays risky.
- **It keeps at long tasks by itself.** It notices that something takes longer, says what it is going to do, tries another way when one fails, and looks at the result before it says it is done.
- **You always see what it is doing.** A short line under the figure says it.
- **It thinks hard only when you ask for it.** "Think more" now counts for what you are working on and then wears off.
- **"Why are you so slow?"** It names the real reason from its own measurements. "Compare your models" shows which one is fastest for what on your PC.
- **3D models hold together and run.** "Show me the turbine in more detail" replaces that part with finer ones. "Let it run": turbines and gears turn, and in pipes you see which way it flows.
- **The board waits for your criticism.** "That's wrong" or "Put a generator on it" no longer wipes it.
- **Say a whole sentence in the other language** and you get the answer in that language (by voice this needs an NVIDIA GPU).
- **"Check yourself".** For about a minute it tests more than 25 things on your PC, without Claude, and writes a report you can read and share.
- **A new look.** Dark is the default. "Make the board light" switches to a light one, and "Use the classic board" brings back the handwriting.
- **You see who has the mouse.** While Morph moves it, a thin skin of its liquid lies around the pointer.
- **Two screens.** "Board to the other screen", "Board here" or "Show it on the left" moves the board, and "Move Brave to the left screen" moves a window.
- **It is called Morph everywhere now.**
- **Opus 5.6.** "Use Opus" now means Opus 5.6 if Morph thinks through Claude Code. "Use Opus 5.5" goes back.

## Version 8

- **3D models on the board.** "Show me how a jet engine is built": it puts solids together, from boxes to gears, cuts the model open or pulls it apart, turns it and labels it. "Turn it around", "Turn it slower", "Cut it open", "Take it apart" and "From above" work without Claude. In a lesson it lights up the part it is talking about.
- **Models are kept and reused.** Ask back about a part and it flies there, makes the shell in front of it see-through and adds detail to the same model, instead of building everything again. "Zoom in on the turbine" and "Zoom out" work without Claude. It remembers the last 60 models, also after a restart.
- **Change one thing on the board.** "Make the box red" or "Take the list away": only that changes, everything else stays, also when you ask back: a follow-up explanation goes on at the same board. Changing a colour works without Claude. 3D models glide when you take them apart or add a part.
- **Sketches with many labels stay readable.** Labels no longer overlap. If there is no room next to a part, the label moves aside and points to it with a thin line.
- **Misheard commands.** "Voice of" sounds exactly like "Voice off": what is harmless and sounds the same, it does at once. For anything less clear, like "Video modus ran", it asks "Did you mean ...?". "Yes, that's what I meant" is enough, without the key; "No" gives Claude the sentence as you said it.
- **Fewer key presses.** Asked by voice to change a setting, it asks back once, and a spoken yes does it. What lets it do more than before still needs the key.
- **You can really interrupt it.** Push-to-talk stops it in the middle of a sentence, also in a lesson, and your new sentence comes next. "Go on" picks up where it was.
- **What you say while it works counts at once.** "Faster!" makes it think less from that moment on, "No, the other one" stops it and starts again, and anything else reaches Claude with its next step instead of waiting until the end. No more "I'm still working on the last task".
- **It lets you finish.** Say "Morph, ..." while it talks and it goes quiet as soon as it hears its name, not only after your whole sentence. If an answer gets ready while you are speaking, it waits until you are done. The work itself goes on.
- **In a lesson you hold the wheel.** Turn the model, cut it open or recolour something, and the lesson stays at this step until you say "Go on". After eight quiet seconds it asks once: "Shall I go on?" If you don't join in, it runs through as before.
- **It keeps quiet when you can see it anyway.** The video plays, the program is open: no "It is running now" on top of it, only a small check mark. "Stop" is silent too, so you can say it again right away.
- **It talks sooner.** It says the first sentence while Claude is still writing the rest, and the speech bubble appears together with the voice.
- **Settings in your own words.** "Think harder from now on" or "Go into the mode where you listen all the time": Claude can now switch fast mode, thinking effort, listening, voice, video mode and persistent mode for you. The program does it after the task, and asks you first when it would let Morph do more.
- **The mouse is yours while it thinks.** Moving it no longer ends the task. Morph waits until it is still, and says so when it needs it. While it clicks or types, moving the mouse stops it as before.
- **Safer.** "Show me how" stays hands-off for the whole task, moving files into OneDrive always asks, its own voice can never approve a card, and disconnecting a chat stops the task that chat started.
- **Workflows: one yes at the start.** Morph talks the workflow through first. After your yes with push-to-talk it runs without further cards, but only for the messages and files you agreed on. Everything else still asks.
- **"How much quota is left?"** It tells you how much of the 5-hour window and of the week is used and when each renews, as of the last task. More commands work without Claude, for example "Fast mode on" and "Switch to medium effort".
- **Fixed:** a question like "Send it?" could count as a yes, a sentence could vanish into a chat that no longer listened, and ordinary questions were sometimes taken for commands.
- **Shorter lessons.** The answer comes first, in one sentence, then the why.
- **It looks itself up.** Asked what it can do, how something works or what is new, Morph reads this documentation instead of guessing (not with the local model).

## Version 7

- **A new figure.** The drop is liquid now: it swings, tumbles and flies as a line when something changes, for example a figure eight for persistent mode.
- **Microphones.** It notices a new or missing microphone while it runs. "Use the new microphone", "Which microphone?".
- **Connected to a Claude chat** (experimental): it can know a chat, ask it, and a chat can speak through Morph.
- **"Show me how"**: it marks where to click and waits for you instead of clicking itself.
- **Fewer interruptions.** What you say during a task is kept for afterwards. Draft cards understand "yes, do it", "wait a second" and "No, write Tuesday". Push-to-talk works for up to 45 seconds.
- **Safer countdown.** Any unclear sentence stops it, and it does not run out while you are speaking.

## Version 6

- Persistent mode, workflows, folder mode, habits (all experimental).
- Moving and resizing the board by voice, thinking effort by voice, free memory by voice.

## Version 5

- Notes and long tasks.

## Version 4

- The board with formulas, graphs and tables, teacher mode, and Fable as an experimental model.

## Versions 1 to 3

- The first release: control Windows by voice, approve before anything leaves the PC, swarm of helpers, video mode, local speech recognition.
