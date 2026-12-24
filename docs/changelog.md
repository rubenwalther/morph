# What is new

[Back to the README](../README.md)

"What is new?" ("Was ist neu?") and "Which version are you?" ("Welche Version bist du?") give you the short form by voice.

## Version 9.1

Tried by hand on one Windows 11 PC, where most of it worked; not every part yet. "Check yourself" tries the new buttons on your PC.

- **One window for everything.** A click on the icon in the taskbar shows what it is doing, the last tasks with "Again", all settings and the log. "Make yourself bigger" and "Bigger text" work, too ([the app](usage.md#tray-app)).
- **It gets to know you.** At the first start it goes through eight short steps with you, by voice or in its window, and you try each one right away. "Set yourself up again" repeats it ([first start](installation.md#first-start)).
- **Give it a name.** "Call yourself Nova" makes that the wake word and the name in everything it says and shows. "Call me Alex" tells it yours, and in German it can say "du" ([names](usage.md#names)).
- **Everything also works with the mouse.** Move the pointer to the figure, and three drops come out of it: settings (or stop, while it works), typing and the microphone. Drag it anywhere, and it stays there. The card has buttons like "Send" and "No", and boards, notes and speech bubbles get a small cross. Morph can never press these buttons itself ([how that is made sure](safety.md#clicks-on-the-overlay)).
- **You see whether it listens.** Say its name and the figure listens while you are still talking (needs speech recognition on the GPU). A small crossed-out microphone on it means that only the key works.
- **"Cards only for important things."** One setting, or "Stop asking" on a card, and it just does what can be undone and concerns nobody else. Its name then counts like the key, a spoken "yes" is enough, and "Just do it, stop asking" means what it says. Text for others, deleting, paying and installing [still ask](safety.md#cards-only-for-important-things). Searching and opening apps never ask.
- **One card for everything.** "Delete the old screenshots and installers from my downloads" collects first and asks once. "Yes, but keep the PDFs" takes them out. It all goes to the Recycle Bin, and "Undo that" brings it back.
- **"Clean up my desktop"** takes seconds, without a card, and can be undone ([more](usage.md#tidying-up-files)).
- **You never have to know the right sentence.** Say it your way. If it still needs your yes, it asks "Shall I?" and shows a button.
- **"Call Alex on Discord"** finds the person and presses the button by name. "Stop" while it is ringing hangs up.
- **Fewer cards for addresses.** Well-known sites no longer ask; forms, sign-ins and redirects there still do. An address that only pretends to be such a site, with a backslash in it, used to open without a card. It now waits for your yes.
- **It says who gets it.** The card and a short spoken line name the person or conversation before anything goes into a chat or mail. What Claude writes on Instagram, X, LinkedIn or in a forum waits for your yes, also where Windows does not name the button.
- **It finds buttons that are only a symbol.** "Unmute me in Discord" works although the button there is called "Mute", and never mutes you by accident.
- **"Get off my monitor" and "Move here" mean it.** It stays there until you say something else. Your screens have the right names, also "top" and "bottom", and a task stays on the screen where it began ([screens](usage.md#screens)).
- **It says why your PC is out of RAM** and offers to close a program. "Shut yourself down" first asks "Just me, or everything?".
- **"Load the whole folder."** Claude gets all of it and answers without searching, faster and without missing a passage ([your documents](usage.md#your-documents)).
- **It changes only what you asked for in a text file,** and "Undo that" brings back the old text.
- **3D models run smoothly and fit together,** and it no longer thinks out loud.
- **Boards sit still,** also when it turns the page: a few fixed sizes, everything big in the middle, never on top of what the drawing points at. Move them with the mouse or say "Make it bigger" or "Use the whole screen" ([more](usage.md#with-the-mouse)).
- **Practice a conversation.** "Play the interviewer for my interview at ..." or "Quiz me on chapter three": one question at a time, a coding task if the job calls for it, and "Thanks, that's enough" brings short, honest feedback ([more](usage.md#practice-a-conversation)).

## Version 9

New in this version has run on one Windows 11 PC so far: the self-check there passed 27 of 28 points. Most of the rest has only passed automated tests. Say "Check yourself" and Morph tests itself on your PC.

- **It starts while you are still talking** (with Claude Code). Before you finish your sentence, Claude has the screenshot, the names of the open windows and what came before, and waits for the end. Nothing is clicked, said or shown until then. So a screenshot goes to Claude even if you then only say "Open Spotify". One line turns this off: [`vorausdenken = false`](privacy.md#while-you-speak).
- **You watch the drawing grow** (with Claude Code). The first shape, the first step of a lesson and each part of a 3D model appear as soon as they are ready, not only when Claude has written everything.
- **Just say what you want.** You no longer have to know what something is called:
  - "What do my linear algebra documents say about eigenvalues?" finds the folder by itself. It asks once whether it is the right one, and lets go of it by itself.
  - "File the invoice as always" runs what you have shown it. If something worked twice, it offers once to remember it.
  - "Where do I change the resolution?" only shows you the place, "No, you do it" makes it click.
  - "I'm recording now" and "Don't talk so much" work, too.
- **It can explain itself.** "Why did you do that?", "What did you just do?" and "What can you do here?" are answered at once, without Claude.
- **It reads the whole document,** not only what you can see: "Summarize this document".
- **"Do that again"** repeats the last task, also changed: "The same, but with Chrome". It never sends or deletes blindly.
- **It asks less.** What your own sentence says, like "Click Commit changes" or a message you dictate word for word, it shows for a second and then does. Otherwise hold the key and say "yes", and it goes ahead at once. A message that Claude worded waits for you, with the whole text on the card. Deleting and installing still ask.
- **Fewer cards in a terminal.** Commands that only read, and commands you named yourself, wait for no yes. For a list that Claude puts together there is one card. `git push` and everything that deletes or overwrites still ask.
- **Approve without the key, if you want that.** "Morph, do it anyway" approves a waiting card while only music or nothing plays on your PC. It is off, and [Safety](safety.md#approving-without-the-key) says what stays risky.
- **It keeps at long tasks by itself.** "Find the three cheapest flights to Seattle and put them into a table": it notices that this takes longer, says what it is going to do, tries another way when one fails, and looks at the result before it says it is done. "Keep at it" is about what is running or has just ended.
- **You always see what it is doing.** A short line under the figure says it, and "What are you doing?" is answered at once while the work goes on.
- **Several steps in one go.** Where Claude already knows the next buttons and fields, in menus, forms or a terminal, it hands over up to twelve steps at once. Morph does them one by one, checks each and stops at the first difference.
- **It thinks hard only when you ask for it.** "Think more" now counts for what you are working on and then wears off; before, it stayed on for good and made everything slow. "Draw it in more detail" or "Take your time" gives this one task more care. While it thinks harder than usual, the light in the figure is deep blue. If an older version left the level turned up, it goes back to the fastest at the first start, and Morph tells you.
- **"Why are you so slow?"** It names the real reason from its own measurements. "Compare your models" shows which one is fastest for what on your PC.
- **3D models hold together.** Roofs sit on houses and pipes reach their parts. "Show me the turbine in more detail" replaces that part with finer ones and leaves the rest alone.
- **The board waits for your criticism.** "That's wrong" or "Put a generator on it" no longer wipes it. It stays until something else is drawn or you need the window under it.
- **3D models run.** Say "Let it run": turbines and gears turn, pistons go up and down, and in pipes you see which way it flows. "Faster", "Slower" and "Hold it" work at once. Your PC works out the motion itself, without Claude, and only when you ask for it.
- **Its drawings are yours.** "Copy the board" and "Paste the model here" put a picture where you need it, without Claude.
- **Line breaks no longer send.** Text with several lines goes into a chat in one piece, and only a separate Enter sends it.
- **Video mode works at once**, also in the middle of a task.
- **Say a whole sentence in the other language** and you get the answer in that language: voice, board and card. After that your setting applies again. By voice this needs an NVIDIA GPU.
- **"Check yourself".** For about a minute it tests more than 25 things on your PC, without Claude, and writes a report you can read and share.
- **The swarm works without an API key.** If Morph thinks through Claude Code and there is no key, the helpers use your subscription too, and it says so.
- **You see which helper works where.** Each swarm window has a frame with its helper's name.
- **A new look.** Dark is the default. "Make the board light" switches to a light one, and "Use the classic board" brings back the handwriting. Under the board, the sentence starts out pale and gets stronger word by word as it is spoken.
- **Notes join in.** "Tick off the milk" and "Cross out the second one" work at once, without Claude, and "Do everything on my list" makes it work through a note and tick off what is done.
- **You see who has the mouse.** While Morph moves it, a thin skin of its liquid lies around the pointer, whether that is an arrow, a hand or a text cursor. Take the mouse, and the skin flows back into the figure. [`zeiger = false`](configuration.md#buehne-the-figure-and-the-board) turns it off.
- **Two screens.** The board stays on its screen, also when the mouse is on the other one. "Board to the other screen", "Board here" or "Show it on the left" moves it, and "Move Brave to the left screen" moves a window.
- **It is called Morph everywhere now:** shortcut, taskbar, windows and messages. `uv run morph start` starts it. The installer replaces the old "Dirigent" shortcuts, and the old command still works.
- **Choose its voice by ear.** "Let me hear other voices" plays a few, then "The second one" is enough. "Speak slower" works, too. It downloads a voice only after your yes ([voices](voices-and-languages.md#voices)).
- **Opus 5.6.** "Use Opus" now means Opus 5.6 if Morph thinks through Claude Code. In a small test it drew richer 3D models than 5.5. If you had chosen Opus before, it switches once at the first start and tells you. "Use Opus 5.5" goes back.
- **Everyday moves at once.** "Go to Chrome", "Scroll down", "New tab", "Louder", "Pause the music" and "What time is it?" work without Claude, so they are instant and cost nothing.
- **If you lose sight of it,** say "I can't see you": it comes to the middle of the screen with the mouse, and if you say it again, its display starts afresh.
- **Sturdier start.** Only one Morph runs at a time. A full disk or a line you wrote by hand no longer damages your `einstellungen.toml`. If the tray app is gone, Morph quits too instead of listening on unseen.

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
