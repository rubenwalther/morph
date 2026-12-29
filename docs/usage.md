# Usage

[Back to the README](../README.md)

| You | Morph |
|---|---|
| hold push-to-talk (right Shift), speak, release | carries out the task |
| "Morph, ..." | same, without the key |

Say anything in your own words. The fixed commands below run without a model, in under a second. Both languages work at any time, so "stop" always stops.

**On at the start** is what runs reliably every day: working on your PC, looking, answering and showing, the board, notes, your documents, files with undo, watching along. **Off at first** are reflexes, browser helpers, workflows, thinking one step ahead, persistent mode, listening freely, starting while you talk, practicing a conversation, suggestions, papers, looking things up, building together, boards that rearrange, calling people, Claude chats and add-ons. Just ask for one of them: Morph says that it is still switched off, offers to turn it on, and then does what you asked for. All of them are on one page, Settings, Experiments, with an example each ([the list](configuration.md#on-at-the-start-off-at-first)). If you updated from version 0.9, nothing was switched off.

## Approve and stop

| You say or press | In German | What happens |
|---|---|---|
| push-to-talk + "yes", "okay", "do it", or tap the key twice | "ja", "okay", "mach" | approves the card, and it goes ahead at once |
| push-to-talk + "Do it yourself", "You do it" | "Mach selber", "Mach du das" | approves the card and stops asking about [what can be undone](safety.md#when-it-asks-first) until this task is done; also in the middle of a task, or when it left something to you |
| push-to-talk + "Yes to everything, just don't delete" | "Ja zu allem, nur nichts löschen" | the same, and it may also move, rename and copy files, as long as nothing is overwritten. Sending, deleting and installing [still ask](safety.md#yes-to-everything) |
| push-to-talk + "Stop asking", "Just do it" | "Hör auf zu fragen", "Mach einfach" | approves the card, whatever it is about, and for the rest of this task the same as "yes to everything" |
| push-to-talk + "Cards only for important things", or the button "Stop asking" on a card | "Karten nur bei Wichtigem", "Nicht mehr fragen" | from now on, cards only come [for important things](safety.md#cards-only-for-important-things). "Cards every time" turns it back |
| "Morph, do it anyway", without the key | "Morph, mach es trotzdem" | approves a waiting card, only if you [turned that on](safety.md#approving-without-the-key) |
| "discard" / "no" | "verwerfen" / "nein" | discards the draft |
| push-to-talk + what should be different, "No, write Tuesday instead of Monday" | "Nein, schreib Dienstag statt Montag" | Claude changes it and shows you the new draft |
| press push-to-talk during a countdown | | pauses it: say "yes", "no" or what should be different |
| "Wait a second" | "Warte kurz" | the draft stays open; a countdown stops and then waits for your yes |
| Pause key, Esc twice, "stop" | "Stopp" | stops immediately, without a word |
| move the mouse | | never ends a task. If you reach for it while Morph clicks, drags or types, it lets go at once, waits until your hand rests, looks again and goes on; a countdown turns into a card that waits for your yes |
| "I still need it for five minutes", "Not yet", "Now you can" | "Ich brauche sie noch fünf Minuten", "Warte noch", "Jetzt darfst du" | in your own words, while it works: it leaves mouse and keyboard to you, does what works without them, and then says that it needs them. After "I need the mouse for a moment" you don't need its name |

Often there is nothing to approve: what you ask for in so many words ("click Commit changes", "send it", "don't save it"), or a message you dictate word for word, is only shown for a second and then done. A message that Claude worded always waits for your yes. Commands for a terminal that you say or type yourself run the same way, and a list that Claude puts together needs one yes for all. All rules: [Safety](safety.md#when-it-asks-first).

## With the mouse

Nothing needs your voice. A click on these buttons never takes the focus from the program you are working in, except when you want to type.

| Point at | What appears |
|---|---|
| the figure | three drops: settings, typing and the microphone. While it works, the top one is "Stop" instead of the settings. And a small cross: one click and the figure slips into the edge of the screen, as with "Go away", and it is quiet from then on. It keeps working, a card and a board stay, but it says nothing aloud and only listens to its name and the push-to-talk key. What it would have said it writes: it looks out for a moment, shows the text and leaves again. Call it and everything is as before; "What did you say?" gets you the whole text. Move away and all of it is gone. Or drag the figure: that is where it stays from then on, also after a restart, and across the edge it goes to the [other screen](#screens) |
| a board, a drawing, a mark, a note, the speech bubble, the helpers, the stopwatch | a small cross that closes it; at the cross you read what goes. A note is only put away: "Bring back my note". The speech bubble stays as long as the pointer is on it |
| a board | besides the cross: drag it anywhere to move it, also across the edge to the other screen, or drag a corner to any shape: what is on it [arranges itself](#board-and-3d-models) |
| the card | its buttons are always there: "Send" (or "Delete", "Run", "Yes") and "No", or "Cancel" while it counts down. Each names its shortcut, so you can also do it without the mouse |

What you type counts as if you had said it with push-to-talk held. The line opens next to the figure. Press Enter or click the arrow to send it off, Esc to close it; afterwards you are back in the program you came from. While the field is open, Morph does not touch mouse or keyboard. Light in the figure means it listens. A small mark appears on it only when something is different from usual: a crossed-out microphone when you switched it off or it has no sound (then its light is grey, and only the key works), a pink one while it listens to every sentence. One click on the microphone switches it off, another one on again.

## While it works, and between tasks

Experimental. During a task, start with "Morph, ..." or hold push-to-talk. A sentence without either is not kept, unless you are [building something together](#build-something-together).

| You say | In German | What happens |
|---|---|---|
| anything, while it is still working | | Claude hears it with its next step: if it is about the current task, that changes at once; if it is something new, it comes right after. When there is no next step, it is done after the current task. Up to five sentences wait; for a sixth it says that it did not get through. Cards for it wait for your yes. A few fixed commands, such as cost, notes or questions about Morph, run at once |
| "Faster!" / "Hurry up" | "Schneller!" / "Beeil dich" | keeps going, but thinks as little as possible for five minutes and takes the shortest way. Also works right after a task |
| "Stop, take the other lecture" / "No, I meant the other one" / "Do it differently" | "Stopp, nimm die andere Vorlesung" / "Nein, ich meinte die andere" / "Mach es anders" | "Stop, ..." ends the task and starts again with what you said. "No, ..." corrects it: it does nothing more until Claude has heard you, and goes on with everything it already has; if it is drawing or writing, only the last step changes |
| "Cancel" / "Never mind" | "Abbrechen" / "Vergiss es" | stops the task and drops what was waiting to be done. A focus, or something it promised to report, keeps going; "Stop" ends that, too |
| "Wait a moment" | "Warte mal" | while it works: it touches nothing more until you say something, then the same task goes on |
| "Keep going", "You can go on", "Didn't you want to write that file?" | "Mach weiter", "Du darfst weitermachen" | goes on with the last task, for example after "Stop" or an error, in whatever words. For half an hour Claude still knows what you asked for, what is done, what its plan says is open, and what the helpers and pages it read already said |
| an answer to a question it asked | | for about 12 seconds you need neither the key nor the wake word |
| "What can you do?", "Can you listen without the key?", "How do I turn on video mode?", "Which model are you using?", "Why do you always ask?" | "Was kannst du alles?", "Kannst du ohne Taste zuhören?", "Wie stelle ich den Videomodus ein?", "Welches Modell nutzt du?", "Warum fragst du immer?" | answers at once, without a model |
| "Yes, that's what I meant", after it asked "Did you mean ...?" or "Shall I do that?" | "Ja genau, das meinte ich" | does it; for about 12 seconds you need neither the key nor the wake word, but it has to be a clear yes: "okay" or "right" is not enough. What lets it do more than before, like "always listen" or persistent mode, also shows Yes and No to click; a spoken yes needs push-to-talk there |
| "No" / "No, I meant ..." | "Nein" / "Nein, ich meinte ..." | leaves it, or Claude gets your sentence as you said it / takes the new one |
| "Do that again" / "The same, but with Chrome" | "Mach das nochmal" / "Dasselbe, aber mit Chrome" | repeats the last task, changed if you like. Sending and deleting are never repeated blindly: a card waits |
| "Why did you do that?" / "What did you just do?" | "Warum hast du das gemacht?" / "Was hast du gemacht?" | names its last action and the reason, without Claude. If it kept no reason, it says so |
| "What can you do here?" | "Was kannst du hier?" | three things that fit the program in front |
| "Don't talk so much" / "Talk normally again" | "Red nicht so viel" / "Red wieder normal" | from now on only answers, results and questions for you are spoken, in one short sentence; the rest appears next to the figure / back to normal ([how much it talks](#how-much-it-talks)) |
| push-to-talk + "Voice off" / "Voice on" | "Stimme aus" / "Stimme an" | it doesn't talk at all, everything appears as text next to the figure / it talks as much as before |
| "Don't talk over my videos" / "You can talk over videos again" | "Red nicht in meine Videos rein" / "Du kannst wieder in Videos reinreden" | while something is playing on the PC, it only writes (on by default) / it talks anyway |
| "Let me hear other voices" / "Speak slower" | "Lass mich andere Stimmen hören" / "Sprich langsamer" | plays other voices to choose from / speaks slower ([more](voices-and-languages.md#voices)) |
| "Be quiet" | "Sei still" | only stops what it is saying now |

**Long sentences:** you can hold push-to-talk for up to 45 seconds. After 19 seconds the key might be stuck, so such a task counts like one with "Morph, ...": it runs, but every approval is a waiting card, and it cannot approve a card itself.

What waited never runs with a countdown, and after ten minutes it asks first.

### How much it talks

In the app under **Voice**: *Normal*, *Little* or *Not at all*. Or tell it in your own words.

**It doesn't talk over things.** While a video, a call or a game can be heard on the PC, it writes what it would say next to the figure, in larger text that stays long enough to read and then disappears. You can turn this off in the app under Settings, Voice. You still hear:

- the answer to something you asked or wanted explained, if it comes within two minutes; after that it is text, because you have probably moved on. A short answer while something plays in full screen is text, too
- cards and questions without which your task would stand still, and countdowns, because something is about to happen
- what you would not notice otherwise, such as a stuck push-to-talk key

Meanwhile the video gets quieter, and goes back to exactly where it was. Calls stay as loud as they are. "Done", progress and suggestions are never spoken over a video.

A short sound does not count as a video: something has to be heard for two seconds. If a sentence is due in just that moment, it waits until it knows. After a video goes quiet it keeps writing for five seconds, after a call for thirty, because someone may only be thinking.

### Build something together

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first). Ask for something that grows in parts, in your own words: "Let's sketch together how a website gets to me", "Write me a packing list, bit by bit". It then builds in small steps you can watch, one right after the other, and does not wait for a yes.

- **Talk over it.** "No, not like that", "bigger", "it was better before": it changes exactly the last step, or takes it back, and keeps building. What counts is the step you could see when you started talking, even if two more have appeared since.
- **Without its name** that works once you said you are doing it together, or with "always listen": while it builds and for about 12 seconds after. It shows "I'm listening" when that starts. It needs a quiet PC: while a video, music or a call is playing, only sentences with its name or the key count. A remark that does not fit is ignored, and it keeps building.
- **Too fast to follow?** Say so in your own words ("explain what you are doing as you go", "not so fast"). Then it says one short sentence for each step, what comes now and why, and the next step waits until you have heard it (or read it, if the voice is off). To have it always: "Explain while building", below "Build together" under Settings, Experiments.
- **"Take that back"** works for whatever it did last: a drawing, text, files, windows, otherwise Ctrl+Z. Up to 20 steps. Some things have no safe way back, such as a click in another program; it says so.
- **Such a remark never allows anything.** After one, everything that needs a card waits for your yes.
- "Stop", Escape and the stop key end it at once, and it no longer listens without its name.

The switch is "Build together" under Settings, Experiments.

### It makes suggestions

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first). You do not have to know everything it can do. If something fits what is going on, it offers it in half a sentence when the task is done: a large download has just started, and it asks "Shall I tell you when it's finished?". "Yes" is enough, without its name, and so is "Yes, that would be great". If it cannot tell whether you meant it, the question stays there to click. Any other answer ("later", "only if it takes long") goes to Claude together with the question. Claude notices this during the task you gave it, so it only happens after a task, never out of the blue, and costs no extra round.

- **At most one every twenty minutes**, and never while a video, a call or a game is running, somebody is talking, a card is waiting, you are building something together, a focus is running, it is reading along, you sent it away or video mode is on. Then it is dropped. All its offers share this pause, also "Shall I remember how?" and the ones for [reflexes](#reflexes); only a reflex that broke just now may be asked about sooner.
- **A no is for good**: it never offers the same thing again. It counts for that occasion, not for everything the tool can do; two different ones close the tool. "Not now" ("Jetzt nicht") only means later. What you said no to is listed in `vorschlaege.json` in the data folder, by the name of the tool and a word for the occasion (`zuschauen:download`); delete the file to start over.
- A yes allows nothing new. Everything goes through the same approvals.
- Switch it off with "Make suggestions" under Settings, Experiments, or say so in your own words.

### It thinks one step ahead

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first) ("Think one step ahead" under Settings, Experiments, or say it in your own words). "Open the video" then means: open it, play it, full screen. "Find me the invoice" ends with the invoice open. It only adds what can be undone right away and concerns nobody else, so it never sends, buys, deletes, installs, downloads or signs in because of this, and everything still goes through the same approvals. "Just open it" keeps it to that.

### It starts while you talk

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first), only with an NVIDIA GPU. "Morph, open Spotify and then ...": the program opens while you are still talking. This is only for opening a program or a saved site, getting a window, and scrolling, and only at the start of a longer sentence with its name or the key. If you end with "no, never mind", or the whole sentence turns out differently, it puts the window back into the taskbar; it closes nothing, and a page it opened stays as a tab. The switch is "Start while you talk" under Settings, Experiments. If it could have started early and did not, the log says why (`frueh_nicht`), for example because the program was already in front.

## Programs, windows, screen

| You say | In German | What happens |
|---|---|---|
| "Open Spotify", "Close Paint" | "Öffne Spotify", "Schliesse Paint" | opens or closes a program |
| "Chrome left and VS Code right", "Arrange the windows side by side" | "Chrome links und VS Code rechts", "Ordne die Fenster nebeneinander" | arranges windows |
| "Work on the left screen" / "... right ..." / "... top ..." / "... main screen" / "Follow the mouse" | "Arbeite auf dem linken Bildschirm" | keeps screenshots, overlay, new programs and pages on that screen from now on. If you name a screen inside a task ("open the editor on the main screen"), it only counts for that task |
| "Clean up my desktop", "Sort my downloads", "Put the screenshots into one folder" / "Undo that" | "Räum meinen Desktop auf", "Sortier meine Downloads", "Tu die Screenshots in einen Ordner" / "Mach das rückgängig" | sorts your files into folders, without a card, and puts everything back if you want ([more](#tidying-up-files)) |
| "Call Alex on Discord", "Video call Lea on WhatsApp" / "Hang up" | "Ruf Alex auf Discord an", "Ruf Lea auf WhatsApp per Video an" / "Leg auf" | calls in Discord, WhatsApp, Teams or Slack, without Claude: finds the person, opens the conversation and presses the button once that conversation is really open. If several people have that name and you wrote to none or more than one of them lately, it asks which one, and remembers. If nobody has exactly that name, it asks before it calls someone with a similar one. "Stop" while it is ringing hangs up. |
| "Unmute me" / "Mute me" | "Entmute mich" / "Mute mich" | your microphone in Discord, Teams, Zoom or Slack, also from another program; if it already is as you want, nothing is pressed. If Windows does not say whether you are muted, Claude looks at the picture first, so "Mute me" never unmutes you |
| "Read this aloud" | "Lies vor" | reads the selected text aloud |
| "Summarize this document", "Read the whole page" | "Fass das Dokument zusammen", "Lies die ganze Seite" | takes the whole text, not only what you can see: from Windows, from the open file, or, if there is no text to get, by making the window large, scrolling through it both ways and putting everything back |
| "Delete the unnecessary lines in this file", "Replace Monday with Tuesday everywhere", "Write at nine instead of at eight" / "Undo that" | "Lösch die unnötigen Zeilen in dieser Datei", "Ersetz überall Montag durch Dienstag", "Schreib um neun statt um acht" / "Mach das rückgängig" | changes only that, in Notepad, Notepad++, Word and code editors and in the text fields of chats, mail and web pages, also in what it has just typed itself, and leaves the rest letter by letter. In Notepad and in text fields it selects just the word and replaces it. It neither saves nor sends by itself |
| "Wipe that away", "Clear the board" | "Wisch weg", "Alles weg" | removes all drawings; notes stay. If you ask for more ("Wipe the board and draw a car"), Claude does it |
| "Make it bigger" / "Smaller" / "Use the whole screen" / "Move it to the middle" / "Back to how it was" | "Mach das grösser" / "Kleiner" / "Nutz den ganzen Bildschirm" / "Schieb das in die Mitte" / "Wieder wie vorher" | changes the board that is there, at once and with everything on it, also in the middle of an explanation. Without a board, these sentences mean what they always mean and go to Claude |
| "Board bottom right" / "Make the board smaller" / "Board anywhere" | "Tafel unten rechts" / "Tafel kleiner" / "Tafel wo Platz ist" | the same, and the next boards go there too, until "Board anywhere" or a restart |
| "Board to the other screen" / "Board here" / "Show it on the left" | "Tafel auf den anderen Bildschirm" / "Tafel hierher" / "Zeig es links" | moves the board to that screen; "here" is the screen with the mouse. Without this it stays where it is, also when the mouse moves to another screen |
| "Move Brave to the left screen" | "Schieb Brave auf den linken Bildschirm" | moves the window of a program to another screen |
| "Make the board light" / "Make the board dark" / "Use the classic board" | "Mach die Tafel hell" / "Mach die Tafel dunkel" / "Nimm die klassische Tafel" | changes how the board, the notes and the cards look, also what is there already, and keeps it |
| "Copy the board" / "Copy the model" / "Take a picture of it" | "Kopier die Tafel" / "Kopier das Modell" / "Mach ein Bild davon" | puts a picture of what it drew into the clipboard, without Claude; it stays there until you paste it |
| "Paste the model here" | "Füg das Modell hier ein" | pastes that picture right where you are writing, without Claude; your clipboard comes back afterwards. "Put your model into my Word document" goes to Claude and works too |
| "Hide my notes" / "Show my notes" | "Merkzettel weg" / "Merkzettel zeigen" | hides or shows your notes, nothing is lost |
| "Delete my notes" / "Bring back my note" | "Merkzettel löschen", "Einkaufszettel löschen" / "Hol den Zettel zurück" | puts notes away or restores the last one; works without a model, so also when your quota is used up |

You can also circle something with the mouse while you hold push-to-talk and ask "what is this?".

### Screens

- **Names:** left, right, top, bottom, or "top left" with four, the way they really stand. You can use them wherever you name a screen.
- **A task stays on the screen where it began**, and so does the next one right after it. New programs and pages open there. If something it needs is already open on another screen, it goes there and says so. If you point at something ("What is this?"), it looks where the mouse is.
- **"Go away", "Get off my monitor", "You're in the way"** (German: "Geh weg", "Du bist im Weg"), also in rougher words: the figure slips into the edge and is gone, also while it works for you: on the other screen if nobody needs that one, otherwise right here. If it has something to say, it looks out there and leaves again. Its name brings it back. So does the mouse: move it to the very edge where the figure disappeared, and a small piece of it bulges out. Click it, or take hold and pull the figure out; it stays where you let go. Said while a card is in your way, it also means no.
- **Want it differently? Say so right after:** "No, to the other one", "Completely gone", "Make yourself small", "Not that small". It remembers that, one way for videos and games and one for everything else, until you say "Forget that". "Go to the top screen" sends it there in full size. Send it away twice while you are watching something, and from then on it leaves by itself when a video or a full-screen program starts, and comes back when that is over. "Come back" during the video ends that.
- **"Make yourself small"** ("Mach dich klein"): small and pale at the edge. "Small when idle" in the app window does that whenever it has nothing to do.
- **"Move here", "Come over here", "Stay here"** (German: "Komm hierher", "Komm zur Maus", "Bleib hier") is the opposite: the figure comes to the screen with your mouse, sits down next to it, and stays on that screen, also while it works on another one, until you tell it something else. It only leaves to point at something or to show a card where it works, and then comes back. "Move this here" means a window or the board, not the figure.
- **Drag the figure to the other screen** and it lives there from then on, also after a restart and while it works on another one. A board it stands next to comes along. The other way round it is only a visit: when you move a board to the other screen, the figure stays there as long as the board does, and then goes back to where it lives. To let it follow you again, say "Come back" while it is at home there. If that screen is gone, it goes along with you until the screen is back.
- **A fixed home:** "Home at the bottom center" in the app window (off by default). The figure then rests above the taskbar, listens, thinks and speaks there, and returns after it has pointed, clicked or drawn. Drag it away, and that is its new home.
- **Where it rests** it does not sit on your text: when another window comes up under it, or text appears there because you scroll or a page loads, it looks once and moves to the nearest free spot, also next to a board that stays. Call it later, and it rests there again. That look [stays on your PC](privacy.md). Where you put it yourself, it stays, whatever is underneath.
- **A window is moved at most once.** Some programs go back to the place they remember right after they open. Morph then does not pull them over again, but goes there with the figure before it talks. What was already open stays where it is, also a program that was only sitting next to the clock.

With a chosen screen ("Work on the left screen"), a browser window on another screen is not moved: pages open in a new browser window on the chosen screen, or as a tab if the browser already has a window there.

## Files and folders

### Looking into folders

"What's in my downloads?", "Look at the photos on drive D" (German: "Was liegt in meinen Downloads?", "Schau mal bei den Fotos auf D"). While Morph works in a folder for you, that folder opens in Explorer, so you see what it sees, and afterwards what it did. It is always one single window. When it moves something and the target folder is already open in front of you, nothing opens. And it does not open over a full-screen program, a game or a video you are watching. Next to the figure you read where it is, for example "Downloads, 48 files".

It can look into every folder on the built-in drives of this PC, not only your own. Never into folders with keys or sign-ins, browser profiles, password managers and its own data, and not on network drives or USB sticks. It reads the names, sizes and dates, not the files themselves.

### Tidying up files

"Clean up my desktop" is enough. Claude sees the list of what is there and decides by itself which folders make sense; Morph then moves everything in one go and says what it did. It does not ask first, because it can take all of it back. You can also say how you want it: "Sort my downloads by month", "Rename the invoices so I can find them", "Put the PDFs into Documents, in a folder called Uni".

- **Without a card in your own folders:** Desktop, Downloads, Documents, Pictures, Music and Videos, wherever Windows really keeps them (OneDrive moves them), and the folders in them. **In any other folder** on the built-in drives, one card shows every file and where it would go, and one yes is enough ("Yes, except the PDFs" works, too). Never in folders of Windows or of a program, not on network drives or USB sticks, and hidden files stay hidden.
- **Tidying up never deletes or overwrites anything.** If a name is taken, the new file gets a number. A file that is open in a program stays where it is, and Morph tells you which one. File endings never change, and programs keep their names.
- **"Undo that"** puts everything back and removes the folders it made, if they are empty. Whatever you have put in their place yourself in the meantime stays where it is. This also works after "Stop", after a restart and days later; then say what you mean: "Undo the cleanup" ("Mach das Aufräumen rückgängig").
- **Shortcuts and folders that are already there** stay where they are unless you ask. Icons that Windows shows for all users of the PC, and the Recycle Bin, are not in your desktop folder, so they stay, too.
- **Where the icons end up** is up to Windows: new folders appear in the first free spots, and the gaps stay, unless "Auto arrange icons" is on (right-click the desktop, "View"). After "Undo that" the files are back, but not every icon has to be in its old spot.
- **A card still comes** if the task did not come from you (a connected chat, or "always listen" without the key), if files would go up into OneDrive, or into a folder that others may see. If Windows cannot tell whether a folder in OneDrive is shared, name it yourself ("into the folder Homework"), and it does not ask.

### Writing a file

"Write that into a TXT on my desktop" is one step, and the file opens. Text files only (txt, md, csv, html, tex, json). A taken name gets a number; only its own file that you have not changed is replaced. "Undo that" puts it in the Recycle Bin. If something runs in it (a script, formulas), a card asks before it opens.

### Deleting files

"Delete the old screenshots and installers in my downloads", "Get rid of the duplicate downloads" (German: "Lösch die alten Screenshots und Installer aus meinen Downloads"). Morph first collects everything and then shows **one card**: how many files, and the groups with number and size. Every file is a small sheet; click a group to see the names. One yes is enough for all of them.

- **Always the Recycle Bin, never for good.** If a file does not fit in there, or is only in the cloud, it stays and Morph says so. It works in the same folders as tidying up, only for single files, not for whole folders. Duplicates are compared by their content, and one always stays.
- **"Yes, except the PDFs"**, "Everything but the screenshots", "Leave the invoice" ("Ja, ausser die PDFs", "Lass die Rechnung drin") takes something out, shows the new number for a moment and starts. With the mouse you can click a single file to leave it out, and click it again to take it back in. If it is not clear what you mean, the card asks again, with fewer files or the same ones, never with more.
- **Your yes covers exactly this list.** A file that changes after the card came up stays where it is. If something is added later, there is a new card.
- **"Undo that"**, or the "Undo" button that stays next to the figure for a few seconds, brings everything back from the Recycle Bin. Saying it also works after a restart, as long as you have not emptied it.

## Board and 3D models

Ask it to draw something and it uses a board: flow charts, cycles and trees, message exchanges, tables, lists, bar and ring charts, timelines, sketches, 3D models, graphs, formulas (LaTeX, including the ugly ones), matrices, code and arrays. Claude decides what fits; Morph does the layout and the math. A board has one of a few fixed sizes and looks for a place where it covers nothing you need: not the line you are typing in, not a running video, not what it is about, and as little as possible of the text in the front window. First free space on this screen, then the other screen if nothing important is there, then smaller at the edge. What belongs to something on the screen stands beside it; an explanation in its own right may be large in the middle. The figure beside it keeps off your text too, and makes itself small where there is no room. Once it stands, it stays; only if you start typing underneath does it slide aside, once. "Board bottom right" goes before all of that, also for the next boards. A board you drag stays where you put it, with everything that still comes onto it; the next one looks for its own place again, unless you say that they should stay there. For example: "Draw the water cycle", "Compare bike, train and car for my commute", "Draw one Newton step for x squared minus 2".

**3D models:** "Show me how a jet engine is built", "Draw a water molecule in 3D", "Cut the Earth open", "Take a ball bearing apart". Claude builds it from simple solids, Morph draws, turns and labels it. The solids are grey, and one color marks the part it is about. Anything that rises and falls over a plane becomes a landscape: "Show me how a neural network learns", "Our route over the pass", "Profit by price and advertising". Claude names a formula or a few heights and what lies or stands on it, Morph works out the surface, lets a path run downhill by itself, and looks at it from the side where nothing hides what matters. While it stands, these work at once and without Claude, with push-to-talk or "Morph, ...":

| You say | In German | What happens |
|---|---|---|
| "Turn it around" | "Dreh es" | one full turn |
| "Turn it slower" / "Turn it much faster" / "Turn it at normal speed" | "Dreh es langsamer" / "Dreh es viel schneller" / "Dreh es normal" | changes the speed, also in the middle of a turn, and keeps it for this model. Right after a turn "Slower" is enough |
| "Cut it open" / "Take it apart" / "Put it back together" | "Schneid es auf" / "Zieh es auseinander" / "Setz es zusammen" | shows the inside / every part on its own / whole again |
| "From above", "Show it from the side", "From behind" | "Von oben", "Zeig es von der Seite", "Von hinten" | looks at it from there |
| "Zoom in on the turbine" / "Zoom out" | "Zoom auf die Turbine" / "Zoom raus" | flies to that part and makes what is in front of it see-through / the whole model again |

Say "Let it run" (German: "Lass es laufen") and turbines, gears, pistons and clocks move for a minute; "Faster", "Slower" and "Hold it" work too. Morph works out which way and how fast: gears by their teeth, clock hands at the real ratio.

Ask back about a part, for example "I didn't get the combustion chamber, explain it again", and the model stays up: Claude flies to that part, adds detail to it or changes it, and goes on explaining there. It does not build the thing again. Morph remembers the last 60 models by their title, also after a restart, so "Show me the jet engine again, but with one shaft more" starts from the one it has. With a new title Claude saves the changed one next to the old one. A model has at most 90 parts.

**One part in more detail:** "Show me the digester in more detail" ("Mach den Faulturm genauer"). Claude replaces that part with several finer ones, Morph fits them into its place, flies there and leaves the rest standing. From far away the part keeps its one name, up close every piece has its own. "Zoom out" and "Zoom in on the digester" work as before, and the model stays that detailed.

**Parts hold together:** Claude says what sits on what and what a pipe connects, Morph works out the exact place. If a scene stands on a ground plate, it also closes small gaps by itself: what floats just above something comes down onto it, and pipes that end just short of a part reach it. Planets, atoms, machines, clouds and air pockets stay where they are.

It is a teaching model, not a construction drawing: proportions are Claude's estimate, and there is no export to CAD.

**Boards use their space** (an experiment, [off at first](configuration.md#on-at-the-start-off-at-first)): drag a corner, or say it in your own words, for example "Make that narrow and put it on the right" or "Make it bigger". On a narrow board everything stands below each other, lists and tables take shorter lines, a timeline runs down. On a wide one the text stands on the left and the picture on the right. A large board adds details, small and gray: the number, the exception or the reason you would otherwise ask for. Words glide to their new place while you drag. A board never gets so small that you cannot read it. This also works in the middle of an explanation: what is still to come finds its new place. Only while Claude is still writing, the board grows and shrinks as a whole, and arranges itself when it is done. To switch it off, use "Boards use their space" under "Experiments" in the app window, or `tafel_ordnet` under [`[buehne]`](configuration.md#buehne-the-figure-and-the-board).

**How it looks:** dark by default, light, or classic with the handwriting on the board from before. Say "Make the board light", or choose it in the app window under "Look". "Make yourself bigger" and "Bigger text" ("Mach dich grösser", "Grössere Schrift") change the size of the figure and of the text. While a board is up, "Light mode" or just "Dark" is enough. The setting is `aussehen` under [`[buehne]`](configuration.md#buehne-the-figure-and-the-board).

**Another figure: Aurora.** "Use the figure Aurora" ("Nimm die Figur Aurora"), or "Figure" in the app window under "Look"; "Back to Morph" undoes it, both at once and without a restart. Aurora lives at the bottom of the screen, in the middle above the taskbar. Drag it away, and it flies back; drag it to another screen, and it lives there, in the same place. Morph returns to where it lived before. There it rests, listens, thinks and talks, and what it is doing stands above it. It only takes off to point, click and explain, and then returns home; a small drop shows where that is. When a film or a game fills the screen, it slips into the bottom edge until you call it. "Go away" and the cross work as usual. Its movement (arc, drop, stream) and its color can be chosen in the same place, and so can the very quiet plop when it comes home from a flight. That one is never heard during a call, a recording or a video, or while the voice is off. It needs a GPU with WebGL 2; without one, the drawn figure stays.

**The board works like a teacher's board:** ask to change, add or take away one thing, and everything else stays: "Make the box red", "Add salt to the list", "Take the arrow away". Follow-up questions like "And why?" keep the board, and an explanation that belongs to it continues there as long as there is room. "Make the yeast red" works at once and without Claude if exactly one thing on the board has that name. A new topic, another task or "Wipe that away" clears it.

**Teacher mode (experimental):** ask it to explain anything, for example "How does a heat pump work?" or "Explain backpropagation to me". It talks you through it step by step and draws each step while it speaks. What it is talking about stays bright, the rest steps back, and a full board turns to a new page. It ends with a question so you can check whether you got it. It can be wrong like any language model: check numbers and facts that matter. The board stays for about five minutes, so you can answer or ask back. "Stop" ends it at once, "Wipe that away" clears the board.

**Talk over it whenever you like.** Hold push-to-talk (or say "Morph, ...") and it goes quiet in the middle of the sentence. With the wake word this happens as soon as it recognizes its name in what you are saying (only with speech recognition on the GPU, otherwise after your sentence). While you are speaking to it, it does not start a new sentence either: the text already appears, the voice waits. What you say next replaces the explanation, the board stays, and Claude knows which step you interrupted. "Go on" ("Mach weiter") makes it say that sentence again and continue. Short words do not replace it: after "Okay" it goes on, "Wait" ("Warte mal") holds it until you say "Go on", and "Louder" or "Slower" take effect while it keeps explaining. A short tap without a word just ends the explanation.

**Try things out in between.** "Turn it around", "Cut it open", "Zoom in on the turbine", "Make the shaft red" or "Board smaller" during a lesson: it stays at this step and leaves the board to you. Say "Go on" ("Weiter") when you are done. After eight quiet seconds it asks once, and a "yes" without the key is enough. After two more minutes without an answer the lesson ends and the board stays.

**The board stays** until something else is drawn, you need a window under it, or its time is up. So you can criticise it ("That's wrong, the blades are too short") or add to it ("Put a generator on it"), and Morph works on what is there.

**Marks on the screen (experimental):** when Morph points at several places one after another, one mark travels from place to place and changes its shape on the way. A mark belongs to the window under it, and to the button or field if Windows reports it. Move the window and the mark goes along. If the window is covered, the mark hides and comes back once the place is free; after half a minute it is gone. If you scroll, resize or switch the tab and Morph can no longer be sure of the place, the mark fades out. "Wipe that away" or "stop" removes all marks.

## Notes

"Write down milk and bread", then later "add eggs", "tick off the milk", "tick off the second one" or "cross out the second one", which work at once and without Claude. "Do everything on my list" ("Arbeite den Zettel ab") makes Morph work through it and tick off what is done, and "Show me your steps" ("Zeig mir deine Schritte") puts its own current steps on a note. A note stays at the top right across tasks and restarts until you ask to remove it, also when everything on it is ticked off. Up to five notes with 30 entries each. Claude gets the text of your visible notes with every task; of hidden ones it gets only the name and the number of entries.

## Long tasks

Experimental, not with the local model. Just say what should be there at the end: "Find the three cheapest flights to Seattle and put them into a table". Morph notices by itself that it takes longer. It shows the current step under the figure ("2 of 3: Compare prices"), says in half a sentence what it is doing or how far it is once it has really been at it for a while (about 20 seconds; a few clicks get no announcement and no note), tries another way when one fails, and looks at the result itself before it says it is done.

- **Under the figure** you see in a few small pale words what it is doing: "opens swiss.com", "clicks «Save»", or that it "thinks hard" when it thinks more than usual. What Claude writes for itself between two steps, such as "The window is still covered", appears there too and is never spoken. What it types never appears there. From three steps on, the whole list is on a note until the task is done.
- **"What are you doing?"** ("Was machst du gerade?", "Wie weit bist du?") is answered at once, without Claude, and the work goes on. Any other question while it works is answered with its next step, not at the end.
- **It asks on the side.** If something is unclear, it asks and says what it will take otherwise, and keeps working. Your answer needs neither the key nor the wake word for about 12 seconds.
- **"Keep at it"** ("Bleib dran", "Gib nicht auf", "Zieh das durch", "Mach das ganz fertig") is about what is running or has just ended, also without push-to-talk.
- **Say it right away if you like:** "Rename all photos and keep at it", "... and don't stop until it works", "Long task: rename all photos" ("Langer Auftrag: ..."). They all do the same, with push-to-talk held or typed. The limits are under [`[dauer]`](configuration.md#dauer-long-tasks).
- **None of this allows anything more.** Every approval stays as it is ([details](safety.md#long-tasks)).
- **Started with the wake word**, a task ends after the usual time. If something is left, Morph asks once whether to keep at it.
- "Stop" ends it, moving the mouse only makes it wait. "Go on" or "Keep at it" picks up the plan where it was, "Continue the long task" ("Langer Auftrag weiter") also after a restart.

## Watching along

Experimental. Morph looks on while you do something else and talk to it about other things.

| You say, in your own words | In German | What happens |
|---|---|---|
| "Tell me when the download is done", "Let me know when that has finished rendering" | "Sag mir, wenn der Download fertig ist", "Gib Bescheid, wenn das gerendert hat" | it waits, for minutes or hours, and tells you **exactly once** what is there now: "Lea answers: 15:02, please, and asks whether you'll take the reservation" |
| "Tell me every time the chat asks me something" | "Sag mir jedes Mal Bescheid, wenn der Chat mich etwas fragt" | tells you each new one and goes on watching until you say "Stop" or the time is up. It only tells you; it does nothing by itself each time |
| "When the video is over, open my notes", "... and then open it" | "Wenn das Video vorbei ist, öffne meine Notizen", "... und dann mach sie auf" | does that afterwards, as a task of its own. Whatever needs a card waits for your yes and never runs by itself, because you may not be looking |
| "Watch along" / "What was that just now?" | "Schau mit" / "Was war das eben?" | keeps the last different pictures of the window you work in, up to three minutes back, and answers from a sheet with several of them |
| "Stop", Escape twice, a click on "Stop" | "Stopp", ein Klick auf "Beenden" | ends it at once |

You can see it: Morph sits on the top edge of the window it watches, a small star runs around it once, and then only its edge is lit. If another window covers it, the light is below the figure itself. Point at the figure and its top drop stops it.

In a longer task it uses the same: If something has to finish first, such as an installation, it does what it can, waits beside you, and then goes on by itself where it left off.

How it notices, cheapest first:

1. Without a picture: the file in your downloads is complete, a window opens or closes, a text appears or disappears, a program goes silent.
2. A progress bar is full or gone, or something new appears in the window and then holds still for two seconds. It compares the whole window on your PC, at most once per second. Each place comes to rest on its own, so an ad, a film or a camera picture next to it does not hold it up, and what flickers all the time (a spinner, a cursor, an ad) does not count as new.
3. Only then does Claude (the smallest model) get one question, without any tools. It sees how the window looked when you asked and how it looks now, cut to the place that changed and large enough to read, and the new text if Windows reads it out. It answers with yes, no or not sure, and with the sentence you hear.

It asks again after every new change that holds still, also after many times no. There is a limit: twelve questions in a row, then one more every 25 seconds. Once half of them are used, a place that already got several noes has to hold still for eight seconds, and the last two are kept for a new place. Where nothing ever holds still, it asks after 15 seconds, and then at growing intervals of up to five minutes, or as soon as a new line of text stays there, if Windows reads it out. If something went on at that place while Claude was answering yes, Claude looks a second time before you hear it.

If Claude cannot tell three times, or does not answer three times, Morph says so once and goes on watching. If it has happened and now it is your turn (accept a game, sign, join the call), that counts as a yes. If it failed or stopped with a message for you ("not enough space on C"), Claude looks again a few seconds later, and if it stays that way, you hear that too, it goes on watching, and nothing you planned for afterwards starts because of it.

When a text says that it is done, Claude still reads what is there now, for the sentence you hear. That takes a few seconds, twelve at most. While it waits for a text, it also asks about the picture now and then (at most four questions in a row, then one every five minutes), because a covered browser can keep showing Windows an old text.

If it cannot see what it is waiting for, it says so once instead of waiting in silence, and goes on as soon as it can: the window gives neither a picture nor text, it is minimized, another tab or page is open in it, something blocked is open there, or the window has been completely covered for a minute and nothing in it moves. What stands there in the meantime never counts. If it waits for silence or for a download, it does not need the window and says nothing about it.

If only the page in the same tab changes, that can be the result you wait for, or something else you clicked on. Then nothing it reads there counts by itself: Claude looks at the picture, and as long as it does not see it there, Morph treats it as another page and tells you.

The message comes in the next pause, even in the middle of another task or a reflex, and it is on the screen right away. If someone talks over it, it comes again, and after the third time it stands in the speech bubble. If nobody was at the PC, it is shown once more when you are back. "Stop" ends the waiting, too, and then the speech bubble says what it was waiting for.

It waits for up to three things at once, four hours unless you say otherwise. To turn it off: "Watching along" in the app window, under Settings, What it may do alone.

## Showing where it says so

Experimental. Ask about a page, a PDF or a long text, in your own words: "What does it say about the price?", "Explain this page to me", "Where does it say that?" (German: "Was steht da zum Preis?", "Erklär mir diese Seite", "Wo steht das?"). While Morph answers, you see the place it is talking about:

- **It glides there** if the place is out of view, so you see whether it is further up or down, without touching your mouse. If the program does not tell Windows its text, it uses the mouse wheel, on the pictures it took while reading.
- **It marks the place on the page itself.** An enlarged picture grows out of it and sits next to it, never on top, with an arrow back to the place, and the figure stands beside it and points. Only a heading or a slide gets just the arrow. Ask for the same place again, and the picture gets bigger; "without the picture" ("ohne Bild") leaves it out. A single thing it circles, like a button, is shown the same way.
- **It talks, and leaves you time to read.** The picture stays for some seconds after the last word, longer for a longer passage, and as long as your mouse is on it. The mark on the page stays a little longer. A click or a turn of the wheel ends it at once. With the next sentence it goes on to the next place.
- **The page stays there,** because that is usually where you want to be. If you only want a quick answer while reading something else ("Just quickly, what does it cost?"), it glides back to where you were, unless you have scrolled or clicked yourself.
- **It keeps in mind what it showed you.** The mark is gone with your next sentence, but for ten minutes Claude still knows the place, so "Translate that", "And below that?" or "Put that on the note" work without naming it again. The same goes for something it just [reported](#watching-along).

- **The answer itself, very short,** can stand on a label at the edge of the picture ("200 francs per claim"), also a short translation.

You can interrupt it like any explanation, and "Stop" ends it at once. It only talks, without moving anything, during a full-screen video, a game or a presentation, while a video plays in front, while you are typing or scrolling, and on blocked pages. Claude decides whether showing helps; for something you are already looking at, it just answers. It never clicks, types or sends anything for this.

Turn it off in the app window under Settings, Look, "Show where it says so", or with `zeigen = false`.

### The reading bar

Only with the figure Aurora: a wide lens over one line of text, with that line large in it.

- **While it reads aloud.** Select text and say "Read this aloud", or ask it to read you something that is on the screen. If Windows knows where the text is, the bar glides along with the voice, line by line. Scroll, and it finds the next sentence again. A sentence you cannot see right now is only read.
- **Under your mouse.** Ask for it in your own words ("Give me the reading bar", German: "Gib mir den Lesestab"). It lies on the line closest to the mouse, also in a scanned PDF, until you have had enough: say so, or "Stop".

Clicking, scrolling and selecting work right through it. When another window comes to the front, it is gone; under the mouse it comes back with its window. It never appears in a blocked window. The picture in it stays on this PC and goes only to the overlay.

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
- While it runs, Morph cannot click or type, even if Claude tries. Whether a question needs an answer, a mark on the screen or this mode, Claude decides from what you mean, not from the words. Want it to take over? Say so in your own words, with push-to-talk or "Morph, ...": it carries on at the same step. "You do it" ("Mach du das") works at once; cards still apply.
- If nothing happens for four minutes, it stops waiting.

## Reflexes

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first), not with the local model. New: with the real Claude it has learned a rebuilt block game and a rebuilt sequence of clicks on Linux; on Windows it has played a grid of targets and a block game so far, not always well. Some things are too fast to think about each time, others are always the same clicks. Morph practices those in front of you until they work without thinking. Ask in your own words: "Can you play this for me?", "I do these five clicks every day, can you learn them?" ("Kannst du das für mich spielen?").

- **Straight away.** If something needs many quick clicks of the same kind (hit the targets, a grid, a reaction game), Claude writes a very short program in its first answer and it runs at once, about ten clicks a second instead of one round with Claude per click. "Play this as fast as you can, for twenty seconds" is enough. It says "I'm writing myself a reflex" as soon as Claude starts, the label beside the figure counts while it runs, and at the end you hear the number, or why it did not work and what it does next. It only practices if that is not good enough.
- **Steering.** For a game in which you steer something, Claude only names the colors: this is me, go there, stay away from that. Morph finds out on its own which key moves the figure where, also when a tap makes it rise or jump, when it glides on, moves in steps from lane to lane, follows the mouse, or crawls on by itself and a key only turns it. In every picture it works out a few hundred ways about a second ahead and takes the one that collects the most and hits nothing. When a round is lost, it starts the next one itself and goes on until the time is up; the number you hear is the average per game and the best one.
- **Moving targets.** It aims at where the target will be when the click arrives, from the speed it measured, and does not click the same one again until it has seen whether the first click hit.
- **Copying words and finding pairs** work, too: it reads the word on the page, types it and waits for the next one; it turns over a card, remembers what it looks like and finds the other one, until no card is left face down.
- **Practicing.** Claude writes a small program for it and Morph tries it right away in the window in front. After every attempt it measures itself, by points, by time or by how far off each move was, and Claude improves it, for as long as it keeps getting better: after four attempts in a row without progress it stops and says so. Ask "Can you do better?" and it goes on by itself, round after round, and says in half a sentence what it tries next. Before the first attempt it says in one sentence what it is up to and what counts as good here ("I'm practicing getting bigger"), and at the end the number ("Practiced: from 3 to 11 points per game"); if you mean something else, just say so, and the old numbers no longer count. If the game shows a number for it, Morph reads that number from the screen itself and goes by it, not by something it made up. The card beside the figure shows this: for clicks one line where every dot is a move, full when it is right, otherwise with a stroke for how far off it was; for a game the curve of its points. When it works, a small star appears.
- **It tries things out on its own.** Before the first attempt at a game you steer, it presses the obvious keys once (space, arrows, a few letters), clicks and moves the mouse, for about twelve seconds, and remembers what each does. After an attempt it plays short stretches with other distances and thresholds, every one a bar on the card, for a minute and a half to three minutes, and keeps what was better twice. Only then does Claude come back and change the approach. "Stop" ends all of this at once. If you say something else while it practices, the attempt ends a few seconds later and what you said counts from the next one.
- **When a game is over**, it notices, lets go of everything and, while practicing or steering, starts the next one: with the button Claude named, the only button that appeared, the key the page names, the space bar or a click into the game. If more than one button is there, Claude looks at the picture first; one with a price on it is never pressed. It counts each game on its own. On the card an attempt that was lost early says "Lost" and never counts as a time. If it cannot find out how, it stops and says so.
- **"Learned" only with proof.** After practicing it says it learned something only if the best attempt was measurably better than the first one, or if it reached the number you named. In a game you steer, the same program scores three points one time and nine the next, so there it only counts what chance does not explain; you may hear "That may still be chance." Otherwise you hear that it got no better. If nothing it can measure happened, it says that. If you saw that it was good, say so, and it keeps it.
- **Where the card stands.** Never over the game while there is room elsewhere: beside it, else on the other screen. If the game fills the only screen, one narrow line stays in the calmest corner (attempt, value, best so far, "Stop"), and the whole card comes between two attempts or when you point at the line. Drag the card or the line, and it stays there next time too.
- **Which version stays** is decided by what you say about a run ("that was good", "that was worse"), then by the score on the screen, with misses counted against it, never by speed alone. Up to three earlier versions are kept, so a worse new one does not cost you the good one. If a new reflex still wastes a lot of time or misses often, Morph may offer to practice it, at most once in twenty minutes with everything else it offers; after a "no" never again.
- **Afterwards** it runs without Claude, at once and without using your quota: say its name, or, with that window in front, just "Play for me" or "You take over". A small star shows that it is a reflex and not thinking; if it took longer than three seconds last time, the label with its name, the count and "Stop" is there at once, otherwise after about a second. If the window is not open or looks different, it says so or Claude takes over.
- **Stopping.** "Stop", Escape once, the stop key, the button on the label, moving the mouse or another window coming to the front all stop it within one frame, and keys it was holding are let go. An attempt ends after a minute by default, or as soon as nothing changes on the screen any more although it keeps pressing keys; a learned reflex after 15 minutes at the latest.
- **What it can do** there: look at colors, read a board as a grid, find a small picture again, recognize when two pictures are the same, read a button's text or a word; press and hold keys, click, drag and wait. Only in the one window it was learned in. It never runs in chats, mail, terminals or on payment pages, never types into password fields, and stops instead of asking where a card would come ([details](safety.md#reflexes)).
- **The collection** is in the app window under Settings, Reflexes: try one, rename it (click on the name), repair a broken one, forget it. Everyday reflexes and those that read along are there, too. "Forget the block game" works by voice as well.

### What such a program looks like

Claude takes the one that fits and puts in the colors and places it sees. The names in quotes are places in the window it gives along (`felder`): the playing field, the word, the cards as a grid.

Steer something: its own color, what to collect, what to avoid. One line is enough; everything else Morph measures itself.

```python
steuere("feld", ich=(40, 110, 240), hin=(250, 200, 30), weg=[(220, 50, 50)])
```

Hit what appears or moves about:

```python
while True:
    f = flecken("feld")
    if f:
        klick(f[0])
        warte_neu(f[0], 0.3)
    else:
        warte_neu("feld", 1)
```

Read words and type them; if they are only painted, Claude gives the words along:

```python
while True:
    tippe("wort")
```

```python
for w in ["haus", "baum"]:
    tippe(w, wo="wort")
```

Remember: turn over cards and find the pairs. `deck_auf` gives a number for what lies there, the same one for the same picture, and `verdeckt` names the cards that are still face down:

```python
zu, wo, sicher = verdeckt("karten"), {}, []
while zu or sicher:
    a = sicher.pop() if sicher else zu.pop()
    n = deck_auf(a)
    if n in wo:
        deck_auf(wo[n])
    elif zu:
        b = zu.pop()
        m = deck_auf(b)
        if m != n:
            wo[n] = a
            if m in wo:
                sicher.append(b)
            else:
                wo[m] = b
    if not zu and not sicher:
        zu, wo = verdeckt("karten"), {}
```

It is under Settings, Experiments. Switched off, nothing of it is loaded.

## Practice a conversation

New, [off at first](configuration.md#on-at-the-start-off-at-first), tested with Claude Code and played answers, [hardly on Windows](known-limits.md#what-has-run-on-windows). Not with the local model. Say it in your own words: "Play the interviewer for my interview at Nordwind", "Quiz me on linear algebra", "Let's practice the call with my landlord" (German: "Spiel den Interviewer für mein Gespräch bei Nordwind", "Frag mich zu Lineare Algebra ab"). Claude never starts it by itself: only when you talk about practicing or hold the key, because during it every sentence in the room counts as yours.

- If your CV, the job ad or your notes are open, or you name them, Claude reads them first and asks about what is in them.
- It asks one question at a time and listens without the key and without the wake word. Stop to think as long as you like in the middle of a sentence; after a finished sentence it waits a moment, and if you go on talking before its next question, it listens again. With push-to-talk, letting go of the key ends the answer.
- It reacts to what you said and follows up when an example, a number or your own part is missing.
- **A coding task.** If programming belongs to the job, one comes after the first questions; "Give me a coding question" ("Gib mir eine Coding-Frage") gets you one right away. The task stands on the board. Solve it in your editor or on the page you have open, or say yes when it offers to open one on LeetCode. It watches your screen (a picture with everything you say, otherwise every 90 seconds), asks about your idea, the running time and edge cases, and does not give away the solution. Being quiet while you type is fine, and "Done" means the task, not the conversation.
- "Pardon?" repeats the question. Anything else you ask for in between ("Morph, open the job ad") gets done, then it asks again.
- "Thanks, that's enough" ends it with feedback: two things that were good, two to improve, and an example of a stronger answer, and what it saw of your code. "Stop" ends it at once, without a word. For ten minutes after that you can still ask "How could I have answered the second question better?"

While it runs, everything said in the room counts as your answer, so turn off the TV. If you have set it to listen only with push-to-talk, it stays that way, and it tells you so with the first question.

## Persistent mode

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first), not with the local model.

| You say | In German | What happens |
|---|---|---|
| "Persistent mode on" / "Persistent mode off" | "Persistent-Modus an" / "Persistent-Modus aus" | from now on every task with push-to-talk or typed runs until it is done; also in the tray menu, and kept after a restart |

Normally a task ends when Claude stops. In persistent mode Morph starts another pass until the work is reported as done. When one way fails it takes another, and when nothing moves it thinks harder for this task. A plain question is still answered in one go. A task where you circle something runs as usual.

- **No limit on time, passes and cost per task.** This can use up a lot of credits or quota. The daily and monthly limits under [`[kosten]`](configuration.md#kosten-cost-limits-in-usd) still apply to API credits.
- **Not the same as listening all the time:** for that, say "always listen" with push-to-talk ([more](#listening)). Sentences without the key stay ordinary tasks, also in persistent mode.
- **Quota used up:** with Claude Code it waits and tries again every ten minutes, for up to ten hours.
- **You can see it:** the figure flies a figure eight as a line and then stays violet, with color flowing through it, and a label counts the passes.
- **It asks as before** when it sends or deletes something. The few steps it takes without a card are listed under [Safety](safety.md#persistent-mode).
- **It can still give up**, and then says why: after 12 passes without progress, after more than 12 errors in a row, after 500 passes, or at once when waiting does not help (not logged in, no credit, Claude refuses).
- **Stop it** as always: "stop", the Pause key or Esc twice. If you need the mouse for a moment, just take it: it waits. "Continue the long task" picks it up again.

## Your documents

Experimental, not with the local model. Ask about your own files, for example the notes of a lecture. There is nothing to switch on.

| You say | In German | What happens |
|---|---|---|
| "What do my linear algebra documents say about eigenvalues?" | "Was steht in meinen Analysis-Unterlagen zur Taylorreihe?" | finds the folder, reads it and answers from it |
| "Study with my documents on linear algebra" | "Lern mit meinen Unterlagen zu Lineare Algebra" | keeps the folder at hand and asks where to start |
| "Load the whole folder", "Load the folder Physics" | "Lade den ganzen Ordner", "Lade den Ordner Physik" | takes in the whole folder and keeps it: the one you name, the one in Explorer, or the one already open |
| "Read this folder" | "Lies diesen Ordner" | the same with the folder in the front Explorer window |
| "Forget the folder Physics" | "Vergiss den Ordner Physik" | next time it asks again |

The first time it asks: "Do you mean the folder ...?" Click Yes, or hold push-to-talk and say it, because afterwards Morph reads the files and gives them to Claude. From then on your question is enough. You need no fixed sentence: tell Claude in your own words which folder to read, switch to, put away or forget ("Get all my physics stuff into your head"), and it does it. Claude uses the terms and notation of your documents, names file and page, and puts ugly formulas on the board. If the answer is not in there, it is told to say so.

- **It lets go by itself:** follow-up questions still use the folder, a task in between gets nothing from it. After three other tasks in a row or 20 minutes without a question about it, the folder is put away.
- **All of it at once:** if the folder is small enough, Claude gets it whole with every question about it, instead of searching. That is faster and misses less: in a test with 13 files, answers took 1.5 to 3 seconds instead of 5 to 8, and the search had missed a sentence that was there. The limit is about 300,000 characters (a script of 100 to 150 pages) for a folder you load yourself, 80,000 if you only ask about your documents. Morph tells you when a folder is too big; then it looks up the right passages for each question. The first question after loading a big folder uses noticeably more of your quota, the ones after it little.
- **A folder you loaded with "Load the folder" stays** until you say "Forget the folder" ("Vergiss den Ordner"), or until a restart. If you asked for it in your own words, it is put away 20 minutes after it was last needed; Claude still knows about it for two hours and loads it again when your question is about it. Say "Load the folder" again if you changed files in it.
- **Where it looks:** Desktop, Documents, Downloads and OneDrive, four levels deep, or the places you set under [`[ordner]`](configuration.md#ordner-your-documents). "Analysis two" also finds "Analysis II". If several folders fit, it asks which one. You can also type a full path.
- **What it reads:** PDF, Word (`.docx`), PowerPoint (`.pptx`), Markdown, text, LaTeX, notebooks and code. The first time takes a while, later it reads only what changed.
- **What it skips:** hidden files, files whose names look like passwords or keys (Morph can tell you which ones), links that lead out of the folder, files over 80 MB. It stops at 1500 files.

## Workflows

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first), not with the local model. Teach Morph something once, then ask for it by name.

| You say | In German | What happens |
|---|---|---|
| "Watch me: file an invoice" | "Schau zu: Rechnung ablegen" | watches while you show it; hold push-to-talk to say what matters |
| "Done" / "Cancel" | "Fertig" / "Abbrechen" | learns what you showed / forgets it; hold push-to-talk or say "Morph, done" |
| "Learn the workflow file an invoice: save the attachment, then move it to the folder of that month" | "Lern den Ablauf Rechnung ablegen: zuerst den Anhang speichern, dann in den Ordner des Monats legen" | you explain it instead of showing it |
| "Remember that as a workflow file an invoice" | "Merk dir das als Ablauf Rechnung ablegen" | keeps what Morph did in the last task |
| "File the invoice as always", "Run the workflow file an invoice for October" | "Leg die Rechnung ab wie immer", "Mach den Ablauf Rechnung ablegen für Oktober" | does it; what comes after the name is for this time only |
| "Show my workflows" | "Welche Abläufe kannst du?" | lists them |
| "Forget the workflow file an invoice" / "Bring back the workflow file an invoice" | "Vergiss den Ablauf Rechnung ablegen" / "Hol den Ablauf Rechnung ablegen zurück" | removes or restores one |

While Morph watches, a sign on the screen says so and counts the steps. "Stop" also ends it, and then nothing is learned. It ends by itself after 120 steps, or with the first step after 15 minutes, and learns what it has.

| Recorded | Not recorded |
|---|---|
| clicks, with the name of the button, the program and the window title | single keystrokes |
| shortcuts, Enter, Escape, Delete, function keys | fields for passwords, PINs, codes, keys, cards and accounts, and numbers that look like cards or accounts; also short number codes in fields without a name and text that looks like a key |
| the text in an ordinary field after you changed it (at most 160 characters) | blocked windows, Morph's own windows |
| what you tell Morph meanwhile, with push-to-talk | scrolling, where you drag something to, pictures of the screen |

Claude turns this into instructions in words and shows the steps on the board. What is different each time (month, file, name) becomes a blank: if you do not say it and it is not on the screen, Morph asks. A workflow is not a macro: no clicks are replayed. Claude looks at the screen, follows the steps and uses quota like any task.

**Talked through first, then one yes.** With push-to-talk or typed, "Run the workflow ..." starts with a short run-through: the steps, what it will send or delete, and how it decides. Correct it ("No, only the ones from today") and you get a new one. Click Yes, or hold the key and say "Do it" ("Mach"), and it runs without further cards for exactly what was agreed. With "Cards: only for what matters", a clear "Yes" without the key is enough within 20 seconds ([when it counts](safety.md#workflows-and-habits)). At the end it tells you what it sent or deleted. Everything that was not agreed still shows a card ([the limits](safety.md#workflows-and-habits)). With cards for everything, the wake word alone runs it with cards as before.

**It offers to remember.** If a task with several steps worked the same way twice, Morph asks once whether to keep it. A "no" is final. With [everyday reflexes](#everyday-reflexes) switched on, it asks at the third time instead, and offers a reflex or a workflow, whichever fits.

Teaching, forgetting and bringing back need push-to-talk or typing. Up to 60 workflows with 30 steps each.

## Everyday reflexes

Experimental, part of "Reflexes" under Settings, Experiments. For what you want often: open a site and search, play a song, always the same clicks. Morph learns the way once and from then on does it at once, without Claude.

- **It offers one.** When you want something for the third time, even with different content (another song, another word to look up), Claude decides whether it suits a reflex, and Morph asks once. A "no" is final for that thing. Or ask yourself, in any words: "Can you do that faster?", "Learn that".
- **It practices** briefly in front of you, with your content and then with another one to see that it works in general. Every better attempt is saved right away; a worse one never replaces it. "That's enough" or "Stop" ends it, and the best attempt stays. Whatever would need your yes is not done while practicing.
- **After that, just say what you want**, in your own words and with new content: "Play Bohemian Rhapsody on YouTube". A small star jumps out from behind the figure for a moment (without the [Reflexes add-on](#add-ons): the word "Reflex"). If it is not sure what you mean, the sentence goes to Claude as always, who can start the reflex too, and Morph remembers that way of saying it.
- **What the program knows to send, delete or allow something keeps its card**, and inside a reflex that card always waits for your yes, never a countdown.
- **If it breaks** because something looks different, it says so and asks whether to repair it or just do it this time. Without an answer Claude finishes the job as usual. Repairing changes the old reflex instead of starting over.
- "Forget the YouTube reflex" and "Call it music" work too, and so does getting the last forgotten one back.

**Reading along.** Some reflexes only show. Ask for example "Help me in this game, show me the next move": Morph keeps reading the board or the numbers in the window, works out the next step on your PC and marks it on the screen, again and again. The mouse stays yours, and you can keep talking to it. "You do it" lets it make the moves itself, "just show me" switches back, and so does taking the mouse. It pauses while another window is in front and ends with "stop", Esc or the stop key. It does not check the rules of a game; that is up to you. It does nothing to get around or hide from cheat protection.

## Habits and corrections

Experimental.

| You say | In German | What happens |
|---|---|---|
| "From now on always answer in one sentence" | "Ab jetzt immer: antworte in einem Satz" | goes with every task from now on |
| "Show my habits" | "Welche Gewohnheiten hast du?" | lists them with numbers |
| "Forget habit 2" / "Forget all habits" | "Vergiss die Gewohnheit 2" / "Vergiss alle Gewohnheiten" | removes one or all |
| "That was wrong, I meant the other folder" | "Das war falsch, ich meinte den anderen Ordner" | an ordinary task, and also noted in a file |

Up to 40 habits, set and removed with push-to-talk or typed. They change how Claude does things, never what is blocked or needs a card.

Corrections are noted in `korrekturen.jsonl` on your PC: what you said, what Morph did and answered, and what you meant. Morph does not learn from that file by itself. It is there so you can see where it goes wrong.

## Looking things up

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first). If something fails twice, or Morph does not know a program, it reads up on the web by itself, says so in half a sentence and carries on. The line under the figure shows the page it is reading. Before something big it asks: "Shall I have a look at that first?" You can also ask for it: "Read up on how to hollow out a cylinder in Blender, then do it."

The reading is done by a second Claude Code with the same account. It can search and open pages, nothing else: no mouse, no screenshots, no files. Before the question leaves, Morph removes names, paths, file names, addresses and numbers from it. What comes back is treated as content from the web and allows nothing that was not allowed before. "Stop", Escape and the stop key end it at once.

If it worked, Morph asks once whether it should remember how. What it read stays on your PC for 30 days, so it does not look up the same thing twice.

## Changing itself

Experimental, on by default. Say what bothers you, in your own words: "Click a bit slower", "Get rid of that frame", "You're too loud", "Give me more time on the cards", "Don't spend more than two dollars a day". Claude finds the setting or the habit, and Morph says what it changed. "Undo that" or "No, like before" takes the last change back, no matter whether it came from your voice, the menu or the settings window. Whatever allows it more or costs more, it asks first, even if you are only going back.

If there is no setting for what you want, it says so and writes it on a wish list. You find the list in the settings window under Experiments. It never changes its own program code.

## Papers

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first). With a PDF or an arXiv page in front: "Explain this paper to me." Morph reads all of it, says in one sentence what is claimed, shows on the board how it works and why one should believe it, and says what is weak. It names pages, and it shows the figures and tables cut out of the PDF. Then ask on: "And why did they do that?", "What does table 2 say?" For twenty minutes it keeps the paper at hand; with other tasks in between Claude only learns its title, so that any question about it is understood, however you put it.

It finds the paper in the browser or in a PDF program, by part of the file name in your Desktop, Documents and Downloads folders, or by its arXiv number.

## Connect to a Claude chat

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first), and [not tried on Windows yet](known-limits.md#what-has-run-on-windows). For chats of Claude Code on the same PC, in a terminal, and probably also in VS Code and in the Code tab of the Claude desktop app ([not checked yet](known-limits.md)). There are three ways, and each works without the others.

Connecting, telling and asking need push-to-talk, typing or a click on Yes, also the answer to "Which chat?". Disconnecting and listing the chats work without the key.

**1. Morph knows what the chat knows.** Needs Morph on the Claude Code path ("Use my subscription").

| You say | In German | What happens |
|---|---|---|
| "Connect to the chat" | "Verbinde dich mit dem Chat" | connects if exactly one chat is open (or was used in the last 24 hours), otherwise reads out a numbered list |
| "The second one" / "2" / "Physics" | "Den zweiten" / "2" / "Physik" | answers "Which chat?" |
| "Connect to the physics chat" | "Verbinde dich mit dem Physik-Chat" | picks a chat by a word from its title |
| "Which chats are open?" | "Welche Chats sind offen?" | reads out up to four chats |
| "Disconnect from the chat" | "Trenn dich vom Chat" | back to normal; a restart, or changing the path or the account, disconnects, too |

Then ask as usual, for example "What did we decide about problem three?". For every task Morph makes a fresh copy of the chat, so it knows the latest messages. The chat itself does not change and does not notice. A small blue sign above the figure shows the title of the chat.

**2. Morph talks to the chat.**

| You say | In German | What happens |
|---|---|---|
| "Tell the chat to run the tests, too" | "Sag dem Chat, er soll auch die Tests laufen lassen" | sends the message and reads the reply aloud |
| "Ask the chat how far it is" | "Frag den Chat, wie weit er ist" | the same with a question |
| "Tell the physics chat ..." | "Sag dem Physik-Chat, ..." | picks one of several open chats |

The chat must be running. Morph waits up to five minutes for the reply, and you can go on working with it meanwhile. "Stop" ends the waiting; the message stays sent.

**3. The chat uses Morph.** Set it up once in PowerShell in the program folder:

```powershell
uv run morph connect
```

It shows exactly what it will write and asks first: once for Claude Code, and separately for the Claude desktop app if it finds its settings file. Then restart Morph (and the desktop app), and write in the chat: "Connect to Morph". From then on:

- What you say with push-to-talk goes to the chat, and the chat answers through Morph's voice. The sign above the figure says which chat is listening.
- To talk to Morph itself, start with its name ("Morph, open Spotify"), also with the key held. "Stop", "Disconnect from the chat", notes, moving the board, "Wipe that away" and "Go to sleep" go to Morph without the name.
- If the chat has stopped listening, Morph notices and does what you said itself. If it cannot tell, it asks you first.
- The chat can also write notes, ask for a screenshot and give Morph a task. For [every screenshot and every task](safety.md#connected-to-a-chat) you see a card.

This is the only way that also works for ordinary chats in the desktop app. Chats in the browser or on the phone cannot be connected. `uv run morph connect off` switches it off again.

## Add-ons

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first) ([which have run on Windows](known-limits.md#what-has-run-on-windows)). Extras for the figure and the screen, each one on its own: Settings, Add-ons shows a tile for each, with a switch, "Preview" and at most three controls. For a preview the app window steps aside to the taskbar and comes back by itself; fetch it earlier, or say "Stop", and the preview ends. You can also just tell Morph, in your own words: "Turn off the black hole", "Make the focus a bit darker".

| Add-on | What it does |
|---|---|
| Focus | "I need to concentrate for half an hour": everything goes dark except the window in front, on every screen. If you switch to another window, the light follows. While it rests, the figure becomes an eclipse whose ring of light is the clock; call it, and it comes forward. Until then it says little on its own: confirmations are only written, your answers and what you are waiting for you still hear. When the time is up it says so. "Stop", "make it bright again", Escape twice or the stop button end it earlier. |
| Remember the workspace | "Remember how my windows are now, call it studying", and later "Put everything back like for studying". It moves the windows that are open; what is closed it can open first. If a window now shows something else than back then, or is missing, it says so. One sentence brings back how it was before. |
| Folder glance | When it looks at or tidies a folder for you and the folder does not open in Explorer, because a video is playing or a film fills the screen, a small list shows for a few seconds what it found and where it goes. Not in games or presentations. |
| Black hole | When it reads a whole folder (twelve files or more) for the first time, the lines fall into the figure as light. |
| Golden seam | When it fails at a long task, the figure gets a crack. When the same task works later, the crack heals with gold. |
| Solution found | When at least two ways failed and another one worked, it shows all of them. |
| Reflexes | Four moments. Learned: the line of all attempts and the time before and after, with a short sound. Used: just a small star. Broken: the line tears while it asks whether to repair it. Repaired: the crack is filled with gold. With the figure Aurora it is a fine ring of light around it instead: it grows with every step that already works while practicing, closes once every step was measured and worked (a step that needs your yes each time never runs while practicing, so the ring stays open there), flits around it when a reflex runs, and stays open and yellow when one breaks. |

The last four come by themselves, but never while you talk, type or a card is waiting, nor in full screen, and only as often as set. Black hole, golden seam and solution found also wait while a video plays. While a focus runs, none of them appears. The sound stays off when the voice is off, in video mode without sound and while you talk; a control turns it off for good.

An add-on runs in a process of its own, without network access, and clicks go through it. If one breaks or hangs, only that process ends, it is turned off, and everything else keeps running. Screenshots for Claude and screen recordings never show add-ons, also not in video mode. If animations are off in Windows, you only see a gentle glow.

## Listening

| You say | In German | What happens |
|---|---|---|
| "Go to sleep" / "Wake up" | "Schlaf" / "Weiter" | stops / resumes listening for the wake word |
| "Always listen", "Hands-free mode on", "Listen without the key" / "Only listen for the wake word" / "Only listen to the key" | "Hör immer zu", "Freihand-Modus an", "Hör ohne Taste zu" / "Nur noch auf das Weckwort" / "Hör nur auf die Taste" | the first: from then on every sentence is a task, no key needed (a single stray word is ignored); saying this needs push-to-talk / the second: only sentences with the wake word count / the third: the microphone stays closed until you hold the key |
| "Listen freely" / "Free listening off" | "Hör frei zu" / "Freies Zuhören aus" | you just talk, and it works out from the context when you mean it ([below](#listen-freely)); turning it on needs push-to-talk or a click |
| "Switch to German" / "Switch to English" | "Auf Deutsch umstellen" / "Auf Englisch umstellen" | changes the language and keeps it |

If it hears nothing, or takes too long: Settings, Listening, "Check microphone, key and voice" in the app window takes you through the [three steps of the first start](installation.md#first-start) again. They show the level, what it understood and how many seconds that took.

### Listen freely

New and experimental, tried with played sentences and the real Claude ([what has run on Windows](known-limits.md#what-has-run-on-windows)). "Listen freely", or "Free: it notices when you mean it" in the app window under Settings, Listening.

- **You just talk.** What is meant for Morph follows from the sentence and the situation: what it just did, showed or asked, and how long ago that was. There is no list of phrases to learn. Its name, the key and "Stop" work as always.
- **At first it only shows.** A small dot sits on the edge of the figure: a ring while it is unsure, a full dot when it thinks you mean it. It does nothing yet, so you can see for a few days how often it is right. Then turn on "Act without its name" in the same place; only a click or the key can do that.
- **Your PC sorts out first** what is surely not for it: during calls and meetings and for a minute after, while another program is using the microphone (dictation, another AI), while anything is playing in the room, very long speech, and whatever follows right after talk that was not for it.
- **The rest goes to Claude as a short question,** also while it only shows: the sentence and a few words about the situation, never a picture ([what exactly](privacy.md#listen-freely)). No answer within two and a half seconds means it does nothing.
- **In doubt it does nothing.** If it missed you, say its name. If it got you wrong, say "Stop". In an independent check it missed a third of what was meant for it ([numbers](known-limits.md)).
- **A task without its name has fewer rights.** Before sending, deleting and paying a card always waits, and a bare "yes" does not count there: say "Morph, send it", hold the key, or click. More rights, like persistent mode, need a click ([more](safety.md#listen-freely)).
- **Not** with the local model, in full-screen games, or while it is quiet. While it speaks itself, only its name, the key and "Stop" count.

## Names

| You say | In German | What happens |
|---|---|---|
| "Call yourself Nova" | "Nenn dich Nova" | that is its name and wake word from now on. It still listens for the old one until it has recognized the new one once. It objects to names that are short or sound like everyday words, and suggests better ones; you can insist. If Claude comes up with a name you did not say, it asks you first |
| "Call me Alex" | "Nenn mich Alex" | what it calls you |
| | "Sag du zu mir" / "Sag Sie zu mir" | informal or formal German |
| "Set yourself up again" | "Richte dich neu ein" | goes through [the first steps](installation.md#first-start) once more: key, names, voice, look, stopping |

## Model, path, account

| You say | In German | What happens |
|---|---|---|
| "Use Opus" / "Use Sonnet" / "Use Haiku" | "Nimm Opus" ... | switches the model |
| "Use Opus 5.6" / "Use Opus 5.5" | "Nimm Opus 5.6" / "Nimm Opus 5.5" | exactly this one. "Use Opus" is Opus 5.6 through Claude Code and Opus 5.5 with API credits, because Morph does not know the price of 5.6 yet |
| "Use Fable" (experimental) | "Nimm Fable" | the strongest model for hard cases, twice the price of Opus; only you can switch it on, and it always waits for your approval, never the countdown |
| "Think more" / "Think less" | "Denk mehr nach" / "Denk weniger nach" | thinks harder or less hard about what you are working on, by one level; if you had turned the effort up, "Think less" takes it back to normal; after 10 minutes without a follow-up, or half an hour, it is back to normal by itself. While it works, Claude hears it with its next step |
| "Set effort to medium" / "... high" / "... extra high" / "... max" | "Denk mittel" / "Denk gründlich" / "Denk extra gründlich" / "Denk maximal" | the same with a certain level; "Think normally again" ("Denk wieder normal") ends it, "Think faster" ("Denk schnell") is the lowest |
| "Draw it in more detail", "Make it nicer", "Think carefully and explain ...", "..., take your time" | "Zeichne es detailreicher", "Mach es schöner", "Überleg gut und erklär mir ...", "..., nimm dir Zeit" | takes more time for this task and what follows directly: more parts, more care, and it builds on what is already on the board. Then it is fast again |
| "Always think harder" | "Denk ab jetzt immer gründlich" | changes the level for everything and keeps it. Simple tasks (open, close, click, scroll) always run on the fastest level |
| "Why are you so slow?", "Why does this take so long?" | "Warum bist du so langsam?", "Warum dauert das so lange?" | names the real reason from its own measurements, without Claude: thinking effort, a drawing, many steps, waiting for you, tight memory, quota. If it can change something, it offers to; "Yes" is enough |
| "Compare your models" | "Vergleich deine Modelle" | runs a few fixed test tasks on Haiku, Sonnet and Opus and shows a small table with time, correct answers and cost; about 10 minutes, only with Claude Code, clicks nothing. "Stop" ends it early |
| "Fast mode on" | "Schnellmodus an" | fast mode (Opus only) |
| "Switch to the API" / "Use my subscription" / "Go local" | "Schalte auf API" / "Schalte auf Abo" / "Schalte auf lokal" | switches between API, Claude Code and Ollama |
| "Use the second account" / "Switch to my private account" | "Nimm das Zweitkonto" / "Zurück aufs private Konto" | switches the account (API key or Claude Code folder) |
| "What did that cost?" | "Was hat das gekostet?" | cost of the last task and of today |
| "How much quota is left?" | "Wie viel Kontingent habe ich noch?" | how much of the 5-hour window and of the week is used and when each renews, as of the last task on your Claude subscription; on the API it tells you the cost |

## Swarm

Experimental, [off at first](configuration.md#on-at-the-start-off-at-first).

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
| "What is using my RAM?" | "Was braucht so viel Speicher?" | which programs use the most. When RAM gets low, Morph says it by itself and offers to close one: only after your yes, and like the X at the top right, so the program can still ask whether to save. "Why?" tells you more |
| "Check yourself" | "Prüf dich" | Morph checks itself on your PC for about a minute and writes a report ([details](#check-yourself)) |
| "Which microphone?" | "Welches Mikrofon?" | says which microphone Morph listens through, which one Windows uses by default if that is a different one, and which others are there. "Which microphone are you using right now?" works too |
| "Use the new microphone" / "Use the default microphone" | "Nimm das neue Mikrofon" / "Nimm das Standardmikrofon" | switches; by name too ("Nimm das Mikrofon Rode"), and Morph remembers it |
| "Stopwatch on" / "Stopwatch off" | "Stoppuhr an" / "Stoppuhr aus" | shows the time from the end of your sentence to the first action |
| "Video mode on" / "Video mode off", "I'm recording now" / "I'm done recording" | "Videomodus an" / "Videomodus aus", "Ich nehme jetzt auf" / "Ich bin fertig mit Filmen" | makes the figure visible in screen recordings, voice off |
| "Show me your settings" | "Zeig mir deine Einstellungen" | opens the settings in the app window, like the settings button at the figure; needs the tray app |
| "Start with Windows from now on", "Debug mode on", "Show me your report", "Copy your log", "Open your log folder" | "Starte ab jetzt mit Windows", "Debug-Modus an", "Zeig mir deinen Bericht", "Kopier dein Protokoll", "Öffne deinen Protokollordner" | everything the tray menu and the app window have also works by voice, in your own words; needs the tray app |
| "Talk a bit faster", "Turn off that skin around the mouse", "Use F8 as the push-to-talk key" | "Red etwas schneller", "Mach die Haut um die Maus weg", "Nimm F8 als Sprechtaste" | changes any other setting of the app window. If it would allow Morph more or could cost more, it asks first |
| push-to-talk + "I'd rather type" | "Ich möchte dir lieber tippen" | opens the field for typing at the figure |
| push-to-talk + "Restart yourself" / "Show me your log" | "Starte dich neu" / "Zeig mir dein Protokoll" | restarts Morph / opens its log; needs the tray app |
| "Shut yourself down", "Morph, quit" | "Beende dich", "Morph beenden" | asks "Just me, or everything?". Without an answer nothing ends, and everything needs the push-to-talk key or a click |
| "Quit everything" | "Alles beenden" | quits Morph and the tray app |

Some of these need the push-to-talk key, see [settings by voice](safety.md#settings-by-voice).

## Check yourself

Experimental ([what it found on Windows so far](known-limits.md#what-has-run-on-windows)). Say "Check yourself" (German: "Prüf dich"), type it, or choose it in the tray menu or the log. For about a minute, Morph then tests more than 25 things on your PC: screenshots and blocked windows, the overlay and video mode, the board and a 3D model on your GPU, copying the board, a board on two screens, clicking on every screen, several steps in one go, commands in the terminal your PC uses and in the old console window, typing and pasting, dragging, Escape and the stop key, microphone, speech recognition, telling German from English, voice, sorting a few test files in a folder of its own and undoing it, which programs make sound, how much memory each program uses, what your screens are called, whether the app window opens and comes to the front, and whether Claude Code is ready. Claude is not asked and nothing about your PC is sent. Only with the Chirp voice, its own test sentences go to Google, like everything it says.

- **Leave the mouse and keyboard alone until it is done.** If you move the mouse, it waits, and after the second time it leaves out the rest that needs it. "Stop" or the stop key ends the check at any time.
- **It works in its own test window** that covers one screen, and in none of your programs. Afterwards the clipboard, the mouse, your settings and what is on your board are as before. If the clipboard holds something it could not put back completely, such as files, it leaves out the tests that need it.
- **The report** is `pruefbericht.txt` in the data folder (`%LOCALAPPDATA%\Dirigent`): what works, what does not and where in the code, how long it took, and your Windows version, GPU, screens, microphone and model. There are no window titles, no spoken sentences and no keys in it, but read it before you share it. At the end Morph asks whether to open the folder; later, "Show your check report" ("Zeig deinen Prüfbericht") does it. The previous report stays next to it as `pruefbericht-vorher.txt`.

It cannot tell whether you hear the voice, whether colors and fonts look right, or whether other programs behave like its test window.

## What the figure tells you

Morph is a drop of dark liquid. While it listens, rings run to its middle and its surface ripples with your voice: with push-to-talk, and without it as soon as it recognizes its name in what you are saying, until your sentence is over (with speech recognition on the GPU; otherwise only after its name alone). While it thinks, it churns; while it speaks, a line of light follows its voice. When something changes, it shows it by moving: it stretches into a line, flies a path and gathers again.

**Aurora** says the same with its shape: a round pearl is there, a rippling one listens, three circling drops think (the harder, the faster), a band running from left to right talks, an open yellow ring waits for your yes, a flat red lens is stopped, two halves mean an error, and a short drop with a tip points exactly there. At work it becomes what it is doing, and only for as long as that lasts: a line of light runs down a window it is reading as a whole and reaches the bottom once it has everything, a frame closes around the exact spot it shows you or travels along with something it drags, a text cursor marks where it is typing (a frame around the field where Windows does not say), and when it asks, it opens into the edge of the card. While it listens, thinks or talks with the card still open, and while a reflex draws its ring, it stands below the card as itself. Meanwhile its small drop stays at home; that is where you find its buttons. A yes still only comes from the card's own buttons, by voice or with your key, never from the light around it. The magnifier next to a spot is a lens of its light: light runs over the words it means, around a button or an icon the lens is round, and when it goes on to the next place in the same answer, the lens glides there. It sets out as soon as it is clear what comes next, so it is usually in place when it begins; if nothing comes of it, it flies home.

| You see | It means |
|---|---|
| it flies a figure eight as a line, then stays violet with color flowing through it | persistent mode is on; it flies again at every new pass |
| the line draws a folder | folder mode was switched on |
| small drops split off, one per helper | the swarm is working |
| amber with a question mark | a card waits for your yes; without the question mark its countdown is running |
| red, with a shake | something went wrong |
| a flat puddle, with a stop sign | stopped; without the sign it is asleep ("sleep"), and "continue" wakes it |
| it grows a tip | it draws there, or shows you where to click |
| it sits on the edge of a window, the edge is lit | it [watches along](#watching-along) |
| its edge lights up and a ring runs outward | it is done; after 20 seconds or more the line also draws a tick |
| golden light | the most expensive model (Fable) is chosen |
| it splits into two drops that circle and meet again | connected to a Claude chat |
| the line draws a moon, then it stays blue with a small moon | the quota of your Claude subscription is used up; it goes back to normal with the next task that works |
| a small ring or dot on its edge | "[listen freely](#listen-freely)" is on: ring, it is unsure whether you mean it; dot, it thinks you do |
| a somersault | it is still thinking; it does that now and then when an answer takes longer |

**Who has the mouse?** While Morph moves it, a thin skin of its liquid lies around the pointer. As soon as you move the mouse yourself, when it has gone on without the mouse for a few seconds, or when the task ends, the skin flows back into the figure. It takes the mouse without asking, but not while you are clearly using mouse or keyboard yourself: then it first does what works without them, and says "I need the mouse for a moment" when nothing else is left. The setting is `zeiger` under [`[buehne]`](configuration.md#buehne-the-figure-and-the-board).

**Can't find it?** Say "I can't see you" ("Ich sehe dich nicht mehr"): it comes to the middle of the screen with the mouse. If you say it again within a minute and a half, its display starts afresh. If the display crashes or hangs, it starts again by itself; what was on the board is gone then, your notes stay.

When Morph clicks, a soft ring spreads where it clicked, and a drag leaves a short trail. If animations are turned off in Windows, the figure does not fly or somersault, marks jump instead of gliding and the ring stands still.

## Tray app

The "Morph" shortcut puts an icon in the taskbar. A click on it opens the app window, and so does the settings button at the figure:

- **Home:** what Morph is doing right now, a field for typing a task, Stop while it works, and the last task. Behind it is the list of recent tasks with "Again". That list is only in memory and gone once Morph is switched off.
- **Settings:** everything that changes something in daily use, with a search. A change applies at once and can be undone; if something is missing for it, it says what. While Morph is off, a change waits for the next start. Under Experiments is everything that is still off, each with what it does, how much it has been tried, what it needs, "Turn on" and "Try it".
- **Reflexes:** what it can do [without thinking](#reflexes), each with a line of its own, to try, rename or forget. Behind the settings.
- **Log:** everything Morph writes, errors in red, with a search, copying and a field for commands.

The window opens by itself once Morph is ready. If you close it, it stays closed at the next start. Should it ever take the app down with it, it does not open by itself either: Morph says so once, everything you need is in the menu, and a click on the icon tries the window again. It loads nothing from the internet. Morph never clicks in it, and in the pictures Claude gets, it is black.

After a new version, the app in the taskbar replaces itself: the new one starts next to the old one, and only when it is up does the old one close. If it does not come up, the old one keeps running, and Morph says so.

A right click on the icon has start, emergency stop, restart, switch off, the log, "Check yourself", debug mode, setup and quit. If the window cannot open, for example because Qt WebEngine is missing, Morph says so, and this menu also has the settings, typing a task and starting with Windows.

## Command line

Run these in the program folder (`cd "$HOME\morph"`). Every command has an English and a German name; both work in either language. `uv run morph --help` lists them in the selected language.

| Command | German name | What it does |
|---|---|---|
| `uv run morph start` | | starts in the console |
| `uv run morph start --type` | | starts without microphone, you type |
| `uv run morph start --debug` | | shows every step and gatekeeper decision |
| `uv run morph check [step]` | `pruefen` | checks step by step |
| `uv run morph setup api\|claude-code\|local` | `einrichten` | chooses how it thinks |
| `uv run morph key anthropic\|anthropic_second\|google\|gemini` | `schluessel` | stores a key in the Windows Credential Manager |
| `uv run morph hotkey` | `taste` | chooses the push-to-talk key |
| `uv run morph report 3` | `bericht` | the last three tasks: what they did, cost, where the time went |
| `uv run morph report measure` | `bericht messung` | the tasks since "stopwatch on": median time to the first action, cost per task |
| `uv run morph connect` / `connect off` | `verbinden` / `verbinden aus` | lets Claude chats use Morph, asks first ([details](#connect-to-a-claude-chat)) |
| `uv run morph uninstall` | `deinstallieren` | removes shortcuts, keys and the data folder |

Steps of `check`: system, screenshot, overlay, mic, recognition, key, voice, uia, probe, calculator, memory, self.

`check self` (`pruefen selbst`) is the same as saying "[Check yourself](#check-yourself)", for when Morph is not running. All other steps up to the key step run one after the other with plain `check`, and some of them need you to speak or look.

`check memory` (`pruefen speicher`) is a stress test: it recognizes many sentences, draws many boards and opens up to four helper windows, and measures memory before and after. It takes a few minutes, does not call Claude, and stops when memory gets low.
