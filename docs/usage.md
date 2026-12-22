# Usage

[Back to the README](../README.md)

| You | Morph |
|---|---|
| hold push-to-talk (right Shift), speak, release | carries out the request |
| "Morph, ..." | same, without the key |

Say anything in your own words. The fixed commands below run without a model, in under a second. Both languages work at any time, so "stop" always stops.

## Approve and stop

| You say or press | In German | What happens |
|---|---|---|
| push-to-talk + "send it", "yes, do it" | "abschicken", "ja, mach", "passt" | approves a draft |
| "discard" / "no" | "verwerfen" / "nein" | discards the draft |
| push-to-talk + what should be different, "No, write Tuesday instead of Monday" | "Nein, schreib Dienstag statt Montag" | Claude changes it and shows you the new draft |
| "Wait a second" | "Warte kurz" | the draft stays open; a countdown stops and then waits for your yes |
| Pause key, Esc twice, "stop" | "Stopp" | stops immediately, without a word |
| move the mouse | | stops it while it clicks, drags or types and during a countdown; otherwise it waits for you |

"Yes" or "okay" alone does not send anything. Morph then tells you what is missing.

## While it works, and between requests

Experimental. During a task, start with "Morph, ..." or hold push-to-talk. A sentence without either is not kept, also with "always listen".

| You say | In German | What happens |
|---|---|---|
| anything, while it is still working | | Claude hears it with its next step: if it is about the current request, that changes at once; if it is something new, it comes right after. When there is no next step, it is done after the current request. Up to five sentences wait; for a sixth it says that it did not get through. Cards for it wait for your yes. A few fixed commands, such as cost, notes or questions about Morph, run at once |
| "Faster!" / "Hurry up" | "Schneller!" / "Beeil dich" | keeps going, but thinks as little as possible for five minutes and takes the shortest way. Also works right after a request |
| "Stop, take the other lecture" / "No, I meant the other one" / "Do it differently" | "Stopp, nimm die andere Vorlesung" / "Nein, ich meinte die andere" / "Mach es anders" | stops and starts again with what you said |
| "Cancel" / "Never mind" | "Abbrechen" / "Vergiss es" | stops, and drops what was waiting |
| "Keep going" | "Mach weiter" | goes on with the last request, for example after an error |
| an answer to a question it asked | | for about 12 seconds you need neither the key nor the wake word |
| "What can you do?", "Can you listen without the key?", "How do I turn on video mode?", "Which model are you using?", "Why do you always ask?" | "Was kannst du alles?", "Kannst du ohne Taste zuhören?", "Wie stelle ich den Videomodus ein?", "Welches Modell nutzt du?", "Warum fragst du immer?" | answers at once, without a model |
| "Yes, that's what I meant", after it asked "Did you mean ...?" or "Shall I do that?" | "Ja genau, das meinte ich" | does it; for about 12 seconds you need neither the key nor the wake word, but it has to be a clear yes: "okay" or "right" is not enough. What lets it do more than before, like "always listen" or persistent mode, still needs push-to-talk + "yes" |
| "No" / "No, I meant ..." | "Nein" / "Nein, ich meinte ..." | leaves it, or Claude gets your sentence as you said it / takes the new one |
| push-to-talk + "Voice off" / "Voice on" | "Stimme aus" / "Stimme an" | turns its voice off or on, and keeps it that way |
| "Be quiet" | "Sei still" | only stops what it is saying now |

**Long sentences:** you can hold push-to-talk for up to 45 seconds. After 19 seconds the key might be stuck, so such a request counts like one with "Morph, ...": it runs, but every approval is a waiting card, and it cannot approve a card itself.

What waited never runs with a countdown, and after ten minutes it asks first. If you take the mouse, nothing that was waiting starts.

## Programs, windows, screen

| You say | In German | What happens |
|---|---|---|
| "Open Spotify", "Close Paint" | "Öffne Spotify", "Schliesse Paint" | opens or closes a program |
| "Chrome left and VS Code right", "Arrange the windows side by side" | "Chrome links und VS Code rechts", "Ordne die Fenster nebeneinander" | arranges windows |
| "Work on the left screen" / "... right ..." / "... main screen" / "Follow the mouse" | "Arbeite auf dem linken Bildschirm" | keeps screenshots, overlay, new programs and pages on that screen |
| "Read this aloud" | "Lies vor" | reads the selected text aloud |
| "Wipe that away", "Clear the board" | "Wisch weg", "Alles weg" | removes all drawings; notes stay. If you ask for more ("Wipe the board and draw a car"), Claude does it |
| "Board bottom right" / "Make the board smaller" / "Board anywhere" | "Tafel unten rechts" / "Tafel kleiner" / "Tafel wo Platz ist" | moves or resizes the board, also in the middle of an explanation; the next boards go there too, until "Board anywhere" or a restart |
| "Hide my notes" / "Show my notes" | "Merkzettel weg" / "Merkzettel zeigen" | hides or shows your notes, nothing is lost |
| "Delete my notes" / "Bring back my note" | "Merkzettel löschen", "Einkaufszettel löschen" / "Hol den Zettel zurück" | puts notes away or restores the last one; works without a model, so also when your quota is used up |

A browser window on another screen is not moved: pages open in a new browser window on the chosen screen, or as a tab if the browser already has a window there.

Ask it to draw something and it uses a board: flow charts, cycles and trees, message exchanges, tables, lists, bar and ring charts, timelines, sketches, 3D models, graphs, formulas (LaTeX, including the ugly ones), matrices, code and arrays. Claude decides what fits; Morph does the layout and the math and looks for a quiet spot on your screen. For example: "Draw the water cycle", "Compare bike, train and car for my commute", "Draw one Newton step for x squared minus 2".

**3D models:** "Show me how a jet engine is built", "Draw a water molecule in 3D", "Cut the Earth open", "Take a ball bearing apart". Claude builds it from simple solids, Morph draws, turns and labels it. While it stands, these work at once and without Claude, with push-to-talk or "Morph, ...":

| You say | In German | What happens |
|---|---|---|
| "Turn it around" | "Dreh es" | one full turn |
| "Turn it slower" / "Turn it much faster" / "Turn it at normal speed" | "Dreh es langsamer" / "Dreh es viel schneller" / "Dreh es normal" | changes the speed, also in the middle of a turn, and keeps it for this model. Right after a turn "Slower" is enough |
| "Cut it open" / "Take it apart" / "Put it back together" | "Schneid es auf" / "Zieh es auseinander" / "Setz es zusammen" | shows the inside / every part on its own / whole again |
| "From above", "Show it from the side", "From behind" | "Von oben", "Zeig es von der Seite", "Von hinten" | looks at it from there |
| "Zoom in on the turbine" / "Zoom out" | "Zoom auf die Turbine" / "Zoom raus" | flies to that part and makes what is in front of it see-through / the whole model again |

Ask back about a part, for example "I didn't get the combustion chamber, explain it again", and the model stays up: Claude flies to that part, adds detail to it or changes it, and goes on explaining there. It does not build the thing again. Morph remembers the last 60 models by their title, also after a restart, so "Show me the jet engine again, but with one shaft more" starts from the one it has. With a new title Claude saves the changed one next to the old one. A model has at most 40 parts.

It is a teaching model, not a construction drawing: proportions are Claude's estimate, and there is no export to CAD.

**The board works like a teacher's board:** ask to change, add or take away one thing, and everything else stays: "Make the box red", "Add salt to the list", "Take the arrow away". Follow-up questions like "And why?" keep the board, and an explanation that belongs to it continues there as long as there is room. "Make the yeast red" works at once and without Claude if exactly one thing on the board has that name. A new topic, another task or "Wipe that away" clears it.

**Teacher mode (experimental):** ask it to explain anything, for example "How does a heat pump work?" or "Explain backpropagation to me". It talks you through it step by step and draws each step while it speaks. What it is talking about stays bright, the rest steps back, and a full board turns to a new page. It ends with a question so you can check whether you got it. It can be wrong like any language model: check numbers and facts that matter. The board stays for about five minutes, so you can answer or ask back. "Stop" ends it at once, "Wipe that away" clears the board.

**Talk over it whenever you like.** Hold push-to-talk (or say "Morph, ...") and it goes quiet in the middle of the sentence. With the wake word this happens as soon as it recognizes its name in what you are saying (only with speech recognition on the graphics card, otherwise after your sentence). While you are speaking to it, it does not start a new sentence either: the text already appears, the voice waits. What you say next replaces the explanation, the board stays, and Claude knows which step you interrupted. "Go on" ("Mach weiter") makes it say that sentence again and continue. A short tap without a word just ends the explanation.

**Try things out in between.** "Turn it around", "Cut it open", "Zoom in on the turbine", "Make the shaft red" or "Board smaller" during a lesson: it stays at this step and leaves the board to you. Say "Go on" ("Weiter") when you are done. After eight quiet seconds it asks once, and a "yes" without the key is enough. After two more minutes without an answer the lesson ends and the board stays.

**Marks on the screen (experimental):** when Morph points at several places one after another, one mark travels from place to place and changes its shape on the way. A mark belongs to the window under it, and to the button or field if Windows reports it. Move the window and the mark goes along. If the window is covered, the mark hides and comes back once the place is free; after half a minute it is gone. If you scroll, resize or switch the tab and Morph can no longer be sure of the place, the mark fades out. "Wipe that away" or "stop" removes all marks.

**Notes:** "Write down milk and bread", then later "add eggs", "tick off the milk" or "take off number two". A note stays at the top right across requests and restarts until you ask to remove it, also when everything on it is ticked off. Up to five notes with 30 entries each. Claude gets the text of your visible notes with every request; of hidden ones it gets only the name and the number of entries.

**Long tasks (experimental, not with the local model):** "Long task: sort my downloads by subject" (German: "Langer Auftrag: ..."), with push-to-talk held or typed. Morph keeps going until everything is done, tries another way when one fails, does not ask questions, and shows its progress on a note. Sending, deleting and everything else that needs your approval still waits for you, always as a card, never as a countdown; what you decline is not asked again. "Stop" pauses it, moving the mouse only makes it wait, "Continue the long task" ("Langer Auftrag weiter") goes on, also after a restart. Limits are under [`[dauer]`](configuration.md#dauer-long-tasks); they do not apply while persistent mode is on.

You can also circle something with the mouse while you hold push-to-talk and ask "what is this?".

## Show me how

Experimental, not with the local model. Ask in your own words, for example "Show me how to export this as a PDF" or "Where do I have to click?" (German: "Zeig mir, wie das geht"). Morph does not click for you. It marks the next place, says one short sentence and waits. When you have clicked there or typed, Claude looks at the screen again and the mark glides to the next place. A small check mark ends it.

| You say meanwhile | In German | What happens |
|---|---|---|
| "Next" | "Weiter" | the step counts as done, Claude looks again |
| "Again" / "Where exactly?" | "Nochmal" / "Wo genau?" | says the sentence again, without Claude |
| "Go back" | "Zurück" | one step back |
| any question, with push-to-talk or "Morph, ..." | | Claude answers with the next step |
| "That's enough" / "Stop" | "Das reicht" / "Stopp" | ends it; "stop" at once |

- "Next", "again", "go back" and "done" work without the key and without the wake word while it runs. Everything else needs one of the two.
- If you click somewhere else, it says nothing, waits a moment and then looks again from where you are.
- While it runs, Morph cannot click or type, even if Claude tries. Say "Do it for me" ("Mach du das") with push-to-talk or "Morph, ..." to let it act; cards still apply.
- If nothing happens for four minutes, it stops waiting.

## Persistent mode

Experimental, not with the local model.

| You say | In German | What happens |
|---|---|---|
| "Persistent mode on" / "Persistent mode off" | "Persistent-Modus an" / "Persistent-Modus aus" | from now on every request with push-to-talk or typed runs until it is done; also in the tray menu, and kept after a restart |
| "Find the invoice from May, keep trying until you find it" | "Such die Rechnung vom Mai, bis du sie findest" | the same for this one request; push-to-talk or typed only |

Normally a request ends when Claude stops. In persistent mode Morph starts another pass until the work is reported as done. When one way fails it takes another, and when nothing moves it thinks harder for this request. A plain question is still answered in one go. A request where you circle something runs as usual.

- **No limit on time, passes and cost per task.** This can use up a lot of credits or quota. The daily and monthly limits under [`[kosten]`](configuration.md#kosten-cost-limits-in-usd) still apply to API credits.
- **Not the same as listening all the time:** for that, say "always listen" with push-to-talk ([more](#listening)). Sentences without the key stay ordinary requests, also in persistent mode.
- **Quota used up:** with Claude Code it waits and tries again every ten minutes, for up to ten hours.
- **You can see it:** the figure flies a figure eight as a line and then stays violet, with color flowing through it, and a label counts the rounds.
- **It asks as before** when it sends or deletes something. The few steps it takes without a card are listed under [Safety](safety.md#persistent-mode).
- **It can still give up**, and then says why: after 12 passes without progress, after more than 12 errors in a row, after 500 passes, or at once when waiting does not help (not logged in, no credit, Claude refuses).
- **Stop it** as always: "stop", the Pause key or Esc twice. If you need the mouse for a moment, just take it: it waits. "Continue the long task" picks it up again.

## Folder mode

Experimental, not with the local model. Morph answers questions from one folder on your PC, for example the notes of a lecture.

| You say | In German | What happens |
|---|---|---|
| "Folder mode Linear Algebra" / "Use only the folder Linear Algebra" | "Ordner-Modus Lineare Algebra" / "Nimm nur den Ordner Lineare Algebra" | finds the folder, reads it and answers from it |
| "Read this folder" | "Lies diesen Ordner" | reads the folder in the front Explorer window |
| "Folder mode" | "Ordner-Modus" | says which folder is on |
| "Folder mode off" | "Ordner-Modus aus" | back to normal; a restart turns it off, too |

Then ask as usual. Claude searches the folder, uses its terms and notation, names file and page, and puts ugly formulas on the board. If the answer is not in the folder, it is told to say so.

- **Where it looks:** Desktop, Documents, Downloads and OneDrive, four levels deep, or the places you set under [`[ordner]`](configuration.md#ordner-folder-mode). "Analysis two" also finds "Analysis II". If several folders fit, it asks for the parent folder. You can also type a full path.
- **What it reads:** PDF, Word (`.docx`), PowerPoint (`.pptx`), Markdown, text, LaTeX, notebooks and code. The first time takes a while, later it reads only what changed.
- **What it skips:** hidden files, files whose names look like passwords or keys (Morph can tell you which ones), links that lead out of the folder, files over 80 MB. It stops at 1500 files.

Everything else, like opening programs, works as before. Only you can turn it on, with push-to-talk or typed.

## Workflows

Experimental, not with the local model. Teach Morph something once, then ask for it by name.

| You say | In German | What happens |
|---|---|---|
| "Watch me: file an invoice" | "Schau zu: Rechnung ablegen" | watches while you show it; hold push-to-talk to say what matters |
| "Done" / "Cancel" | "Fertig" / "Abbrechen" | learns what you showed / forgets it; hold push-to-talk or say "Morph, done" |
| "Learn the workflow file an invoice: save the attachment, then move it to the folder of that month" | "Lern den Ablauf Rechnung ablegen: zuerst den Anhang speichern, dann in den Ordner des Monats legen" | you explain it instead of showing it |
| "Remember that as a workflow file an invoice" | "Merk dir das als Ablauf Rechnung ablegen" | keeps what Morph did in the last request |
| "Run the workflow file an invoice for October" | "Mach den Ablauf Rechnung ablegen für Oktober" | does it; what comes after the name is for this time only |
| "Show my workflows" | "Welche Abläufe kannst du?" | lists them |
| "Forget the workflow file an invoice" / "Bring back the workflow file an invoice" | "Vergiss den Ablauf Rechnung ablegen" / "Hol den Ablauf Rechnung ablegen zurück" | removes or restores one |

While Morph watches, a sign on the screen says so and counts the steps. "Stop" also ends it, and then nothing is learned. It ends by itself after 120 steps, or with the first step after 15 minutes, and learns what it has.

| Recorded | Not recorded |
|---|---|
| clicks, with the name of the button, the program and the window title | single keystrokes |
| shortcuts, Enter, Escape, Delete, function keys | fields for passwords, PINs, codes, keys, cards and accounts, and numbers that look like cards or accounts; also short number codes in fields without a name and text that looks like a key |
| the text in an ordinary field after you changed it (at most 160 characters) | blocked windows, Morph's own windows |
| what you tell Morph meanwhile, with push-to-talk | scrolling, where you drag something to, pictures of the screen |

Claude turns this into instructions in words and shows the steps on the board. What is different each time (month, file, name) becomes a blank: if you do not say it and it is not on the screen, Morph asks. A workflow is not a macro: no clicks are replayed. Claude looks at the screen, follows the steps and uses quota like any request.

**Talked through first, then one yes.** With push-to-talk or typed, "Run the workflow ..." starts with a short run-through: the steps, what it will send or delete, and how it decides. Correct it ("No, only the ones from today") and you get a new one. Hold the key and say "Do it" ("Mach"), and it runs without further cards for exactly what was agreed. At the end it tells you what it sent or deleted. Everything that was not agreed still shows a card ([the limits](safety.md#workflows-and-habits)). With the wake word alone it runs with cards as before.

Teaching, forgetting and bringing back need push-to-talk or typing. Up to 60 workflows with 30 steps each.

## Habits and corrections

Experimental.

| You say | In German | What happens |
|---|---|---|
| "From now on always answer in one sentence" | "Ab jetzt immer: antworte in einem Satz" | goes with every request from now on |
| "Show my habits" | "Welche Gewohnheiten hast du?" | lists them with numbers |
| "Forget habit 2" / "Forget all habits" | "Vergiss die Gewohnheit 2" / "Vergiss alle Gewohnheiten" | removes one or all |
| "That was wrong, I meant the other folder" | "Das war falsch, ich meinte den anderen Ordner" | an ordinary request, and also noted in a file |

Up to 40 habits, set and removed with push-to-talk or typed. They change how Claude does things, never what is blocked or needs a card.

Corrections are noted in `korrekturen.jsonl` on your PC: what you said, what Morph did and answered, and what you meant. Morph does not learn from that file by itself. It is there so you can see where it goes wrong.

## Connect to a Claude chat

Experimental, and so far not tried on Windows. For chats of Claude Code on the same PC, in a terminal, and probably also in VS Code and in the Code tab of the Claude desktop app ([not checked yet](known-limits.md)). There are three ways, and each works without the others.

Connecting, telling and asking need push-to-talk held or typed, also the answer to "Which chat?". Disconnecting and listing the chats work without the key.

**1. Morph knows what the chat knows.** Needs Morph on the Claude Code path ("Use my subscription").

| You say | In German | What happens |
|---|---|---|
| "Connect to the chat" | "Verbinde dich mit dem Chat" | connects if exactly one chat is open (or was used in the last 24 hours), otherwise reads out a numbered list |
| "The second one" / "2" / "Physics" | "Den zweiten" / "2" / "Physik" | answers "Which chat?" |
| "Connect to the physics chat" | "Verbinde dich mit dem Physik-Chat" | picks a chat by a word from its title |
| "Which chats are open?" | "Welche Chats sind offen?" | reads out up to four chats |
| "Disconnect from the chat" | "Trenn dich vom Chat" | back to normal; a restart, or changing the path or the account, disconnects, too |

Then ask as usual, for example "What did we decide about problem three?". For every request Morph makes a fresh copy of the chat, so it knows the latest messages. The chat itself does not change and does not notice. A small blue sign above the figure shows the title of the chat.

**2. Morph talks to the chat.**

| You say | In German | What happens |
|---|---|---|
| "Tell the chat to run the tests, too" | "Sag dem Chat, er soll auch die Tests laufen lassen" | sends the message and reads the reply aloud |
| "Ask the chat how far it is" | "Frag den Chat, wie weit er ist" | the same with a question |
| "Tell the physics chat ..." | "Sag dem Physik-Chat, ..." | picks one of several open chats |

The chat must be running. Morph waits up to five minutes for the reply, and you can go on working with it meanwhile. "Stop" ends the waiting; the message stays sent.

**3. The chat uses Morph.** Set it up once in PowerShell in the program folder:

```powershell
uv run dirigent connect
```

It shows exactly what it will write and asks first: once for Claude Code, and separately for the Claude desktop app if it finds its settings file. Then restart Morph (and the desktop app), and write in the chat: "Connect to Morph". From then on:

- What you say with push-to-talk goes to the chat, and the chat answers through Morph's voice. The sign above the figure says which chat is listening.
- To talk to Morph itself, start with its name ("Morph, open Spotify"), also with the key held. "Stop", "Disconnect from the chat", notes, moving the board, "Wipe that away" and "Go to sleep" go to Morph without the name.
- If the chat has stopped listening, Morph notices and does what you said itself. If it cannot tell, it asks you first.
- The chat can also write notes, ask for a screenshot and give Morph a task. For [every screenshot and every task](safety.md#connected-to-a-chat) you see a card.

This is the only way that also works for ordinary chats in the desktop app. Chats in the browser or on the phone cannot be connected. `uv run dirigent connect off` switches it off again.

## Listening

| You say | In German | What happens |
|---|---|---|
| "Go to sleep" / "Wake up" | "Schlaf" / "Weiter" | stops / resumes listening for the wake word |
| "Always listen", "Hands-free mode on", "Listen without the key" / "Only listen for the wake word" | "Hör immer zu", "Freihand-Modus an", "Hör ohne Taste zu" / "Nur noch auf das Weckwort" | the first: from then on every sentence is a request, no key needed (a single stray word is ignored); saying this needs push-to-talk / the second: only sentences with the wake word count |
| "Switch to German" / "Switch to English" | "Auf Deutsch umstellen" / "Auf Englisch umstellen" | changes the language and keeps it |

## Model, path, account

| You say | In German | What happens |
|---|---|---|
| "Use Opus" / "Use Sonnet" / "Use Haiku" | "Nimm Opus" ... | switches the model |
| "Use Fable" (experimental) | "Nimm Fable" | the strongest model for hard cases, twice the price of Opus; only you can switch it on, and it always waits for your approval, never the countdown |
| "Think more" / "Think less" | "Denk mehr nach" / "Denk weniger nach" | thinking effort one level up or down |
| "Set effort to medium" / "... high" / "... extra high" / "... max" | "Denk mittel" / "Denk gründlich" / "Denk extra gründlich" / "Denk maximal" | a certain level; "Think faster" ("Denk schnell") is the lowest |
| "Fast mode on" | "Schnellmodus an" | fast mode (Opus only) |
| "Switch to the API" / "Use my subscription" / "Go local" | "Schalte auf API" / "Schalte auf Abo" / "Schalte auf lokal" | switches between API, Claude Code and Ollama |
| "Use the second account" / "Switch to my private account" | "Nimm das Zweitkonto" / "Zurück aufs private Konto" | switches the account (API key or Claude Code folder) |
| "What did that cost?" | "Was hat das gekostet?" | cost of the last task and of today |
| "How much quota is left?" | "Wie viel Kontingent habe ich noch?" | how much of the 5-hour window and of the week is used and when each renews, as of the last request on your Claude plan; on the API it tells you the cost |

## Swarm

| You say | In German | What happens |
|---|---|---|
| "Swarm: ..." | "Schwarm: ..." | sends browser helpers |
| "Close the helpers" | "Helfer schliessen" | closes their windows |
| "Swarm via subscription" / "Swarm over the API" / "Swarm with Gemini" | "Schwarm übers Abo" ... | which path the helpers use |
| "Swarm with Haiku" / "Swarm with Sonnet" / "Swarm with Opus" | "Schwarm mit Haiku" ... | which model the helpers use (the main model stays) |

## Everything else

| You say | In German | What happens |
|---|---|---|
| "Payment-word block on" / "Payment-word block off" | "Zahlwörter-Sperre an" / "Zahlwörter-Sperre aus" | blocks or frees windows with payment words in the title ([details](safety.md#payment-words)) |
| "How much memory is free?" | "Wie viel Speicher ist frei?" | free RAM and NVIDIA GPU memory, and how much Morph uses |
| "Which microphone?" | "Welches Mikrofon?" | says which microphone Morph listens through, which one Windows uses by default if that is a different one, and which others are there. "Which microphone are you using right now?" works too |
| "Use the new microphone" / "Use the default microphone" | "Nimm das neue Mikrofon" / "Nimm das Standardmikrofon" | switches; by name too ("Nimm das Mikrofon Rode"), and Morph remembers it |
| "Stopwatch on" / "Stopwatch off" | "Stoppuhr an" / "Stoppuhr aus" | shows the time from the end of your sentence to the first action |
| "Video mode on" / "Video mode off" | "Videomodus an" / "Videomodus aus" | makes the figure visible in screen recordings, voice off |
| "Morph, quit" | "Dirigent beenden" | quits Morph |
| "Quit everything" | "Alles beenden" | quits Morph and the tray app |

Some of these need the push-to-talk key, see [settings by voice](safety.md#settings-by-voice).

## What the figure tells you

Morph is a drop of dark liquid. While it listens, rings run to its middle and its surface ripples with your voice. While it thinks, it churns; while it speaks, a line of light follows its voice. When something changes, it shows it by moving: it stretches into a line, flies a path and gathers again.

| You see | It means |
|---|---|
| it flies a figure eight as a line, then stays violet with color flowing through it | persistent mode is on; it flies again at every new round |
| the line draws a folder | folder mode was switched on |
| small drops split off, one per helper | the swarm is working |
| amber with a question mark | a card waits for your yes; without the question mark its countdown is running |
| red, with a shake | something went wrong |
| a flat puddle, with a stop sign | stopped; without the sign it is asleep ("sleep"), and "continue" wakes it |
| it grows a tip | it draws there, or shows you where to click |
| its edge lights up and a ring runs outward | it is done; after 20 seconds or more the line also draws a tick |
| golden light | the most expensive model (Fable) is chosen |
| it splits into two drops that circle and meet again | connected to a Claude chat |
| the line draws a moon, then it stays blue with a small moon | the quota of your Claude plan is used up; it goes back to normal with the next request that works |
| a somersault | it is still thinking; it does that now and then when an answer takes longer |

When Morph clicks, a soft ring spreads where it clicked, and a drag leaves a short trail. If animations are turned off in Windows, the figure does not fly or somersault, marks jump instead of gliding and the ring stands still.

## Tray app

The "Dirigent" shortcut puts an icon in the taskbar. Its menu has start, emergency stop, restart, switch off, typing a task, the log, the last reports, debug mode, model, path, account, listening mode, video mode, screen, the payment-word block, persistent mode, setup, start with Windows and quit.

## Command line

Run these in the program folder (`cd "$HOME\morph"`). Every command has an English and a German name; both work in either language. `uv run dirigent --help` lists them in the selected language.

| Command | German name | What it does |
|---|---|---|
| `uv run dirigent start` | | starts in the console |
| `uv run dirigent start --type` | | starts without microphone, you type |
| `uv run dirigent start --debug` | | shows every step and gatekeeper decision |
| `uv run dirigent check [step]` | `pruefen` | checks step by step |
| `uv run dirigent setup api\|claude-code\|local` | `einrichten` | chooses how it thinks |
| `uv run dirigent key anthropic\|anthropic_second\|google\|gemini` | `schluessel` | stores a key in the Windows Credential Manager |
| `uv run dirigent hotkey` | `taste` | chooses the push-to-talk key |
| `uv run dirigent report 3` | `bericht` | the last three tasks: what they did, cost, where the time went |
| `uv run dirigent report measure` | `bericht messung` | the tasks since "stopwatch on": median time to the first action, cost per task |
| `uv run dirigent connect` / `connect off` | `verbinden` / `verbinden aus` | lets Claude chats use Morph, asks first ([details](#connect-to-a-claude-chat)) |
| `uv run dirigent uninstall` | `deinstallieren` | removes shortcuts, keys and the data folder |

Steps of `check`: system, screenshot, overlay, mic, recognition, key, voice, uia, probe, calculator, memory.

`check memory` (`pruefen speicher`) is a stress test: it recognizes many sentences, draws many boards and opens up to four helper windows, and measures memory before and after. It takes a few minutes, does not call Claude, and stops when memory gets low.
