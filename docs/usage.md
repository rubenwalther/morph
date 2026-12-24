# Usage

[Back to the README](../README.md)

| You | Morph |
|---|---|
| hold push-to-talk (right Shift), speak, release | carries out the task |
| "Morph, ..." | same, without the key |

Say anything in your own words. The fixed commands below run without a model, in under a second. Both languages work at any time, so "stop" always stops.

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
| move the mouse | | stops it while it clicks, drags or types and during a countdown; otherwise it waits for you |

Often there is nothing to approve: what you ask for in so many words ("click Commit changes", "send it", "don't save it"), or a message you dictate word for word, is only shown for a second and then done. A message that Claude worded always waits for your yes. Commands for a terminal that you say or type yourself run the same way, and a list that Claude puts together needs one yes for all. All rules: [Safety](safety.md#when-it-asks-first).

## With the mouse

Nothing needs your voice. A click on these buttons never takes the focus from the program you are working in, except when you want to type.

| Point at | What appears |
|---|---|
| the figure | three drops: settings, typing and the microphone. While it works, the top one is "Stop" instead of the settings. Move away and they are gone. If the figure is in your way, drag it: that is where it stays from then on, also after a restart |
| a board, a drawing, a mark, a note, the speech bubble, the helpers, the stopwatch | a small cross that closes it; at the cross you read what goes. A note is only put away: "Bring back my note" |
| a board | besides the cross: drag it anywhere to move it, or drag a corner to make it bigger or smaller. What is on it grows along |
| the card | its buttons are always there: "Send" (or "Delete", "Run", "Yes") and "No", or "Cancel" while it counts down. Each names its shortcut, so you can also do it without the mouse |

What you type counts as if you had said it with push-to-talk held. The line opens next to the figure. Press Enter or click the arrow to send it off, Esc to close it; afterwards you are back in the program you came from. While the field is open, Morph does not touch mouse or keyboard. Light in the figure means it listens. A small mark appears on it only when something is different from usual: a crossed-out microphone when you switched it off or it has no sound (then its light is grey, and only the key works), a pink one while it listens to every sentence. One click on the microphone switches it off, another one on again.

## While it works, and between tasks

Experimental. During a task, start with "Morph, ..." or hold push-to-talk. A sentence without either is not kept, also with "always listen".

| You say | In German | What happens |
|---|---|---|
| anything, while it is still working | | Claude hears it with its next step: if it is about the current task, that changes at once; if it is something new, it comes right after. When there is no next step, it is done after the current task. Up to five sentences wait; for a sixth it says that it did not get through. Cards for it wait for your yes. A few fixed commands, such as cost, notes or questions about Morph, run at once |
| "Faster!" / "Hurry up" | "Schneller!" / "Beeil dich" | keeps going, but thinks as little as possible for five minutes and takes the shortest way. Also works right after a task |
| "Stop, take the other lecture" / "No, I meant the other one" / "Do it differently" | "Stopp, nimm die andere Vorlesung" / "Nein, ich meinte die andere" / "Mach es anders" | stops and starts again with what you said |
| "Cancel" / "Never mind" | "Abbrechen" / "Vergiss es" | stops, and drops what was waiting |
| "Keep going" | "Mach weiter" | goes on with the last task, for example after an error |
| an answer to a question it asked | | for about 12 seconds you need neither the key nor the wake word |
| "What can you do?", "Can you listen without the key?", "How do I turn on video mode?", "Which model are you using?", "Why do you always ask?" | "Was kannst du alles?", "Kannst du ohne Taste zuhören?", "Wie stelle ich den Videomodus ein?", "Welches Modell nutzt du?", "Warum fragst du immer?" | answers at once, without a model |
| "Yes, that's what I meant", after it asked "Did you mean ...?" or "Shall I do that?" | "Ja genau, das meinte ich" | does it; for about 12 seconds you need neither the key nor the wake word, but it has to be a clear yes: "okay" or "right" is not enough. What lets it do more than before, like "always listen" or persistent mode, also shows Yes and No to click; a spoken yes needs push-to-talk there |
| "No" / "No, I meant ..." | "Nein" / "Nein, ich meinte ..." | leaves it, or Claude gets your sentence as you said it / takes the new one |
| "Do that again" / "The same, but with Chrome" | "Mach das nochmal" / "Dasselbe, aber mit Chrome" | repeats the last task, changed if you like. Sending and deleting are never repeated blindly: a card waits |
| "Why did you do that?" / "What did you just do?" | "Warum hast du das gemacht?" / "Was hast du gemacht?" | names its last action and the reason, without Claude. If it kept no reason, it says so |
| "What can you do here?" | "Was kannst du hier?" | three things that fit the program in front |
| "Don't talk so much" / "Talk normally again" | "Red nicht so viel" / "Red wieder normal" | shorter answers from now on / back to normal |
| push-to-talk + "Voice off" / "Voice on" | "Stimme aus" / "Stimme an" | turns its voice off or on, and keeps it that way |
| "Let me hear other voices" / "Speak slower" | "Lass mich andere Stimmen hören" / "Sprich langsamer" | plays other voices to choose from / speaks slower ([more](voices-and-languages.md#voices)) |
| "Be quiet" | "Sei still" | only stops what it is saying now |

**Long sentences:** you can hold push-to-talk for up to 45 seconds. After 19 seconds the key might be stuck, so such a task counts like one with "Morph, ...": it runs, but every approval is a waiting card, and it cannot approve a card itself.

What waited never runs with a countdown, and after ten minutes it asks first. If you take the mouse, nothing that was waiting starts.

## Programs, windows, screen

| You say | In German | What happens |
|---|---|---|
| "Open Spotify", "Close Paint" | "Öffne Spotify", "Schliesse Paint" | opens or closes a program |
| "Chrome left and VS Code right", "Arrange the windows side by side" | "Chrome links und VS Code rechts", "Ordne die Fenster nebeneinander" | arranges windows |
| "Work on the left screen" / "... right ..." / "... top ..." / "... main screen" / "Follow the mouse" | "Arbeite auf dem linken Bildschirm" | keeps screenshots, overlay, new programs and pages on that screen |
| "Clean up my desktop", "Sort my downloads", "Put the screenshots into one folder" / "Undo that" | "Räum meinen Desktop auf", "Sortier meine Downloads", "Tu die Screenshots in einen Ordner" / "Mach das rückgängig" | sorts your files into folders, without a card, and puts everything back if you want ([more](#tidying-up-files)) |
| "Call Alex on Discord", "Video call Lea on WhatsApp" / "Hang up" | "Ruf Alex auf Discord an", "Ruf Lea auf WhatsApp per Video an" / "Leg auf" | calls in Discord, WhatsApp, Teams or Slack, without Claude: finds the person, opens the conversation and presses the button once that conversation is really open. If several people have that name and you wrote to none or more than one of them lately, it asks which one, and remembers. If nobody has exactly that name, it asks before it calls someone with a similar one. "Stop" while it is ringing hangs up. |
| "Unmute me" / "Mute me" | "Entmute mich" / "Mute mich" | your microphone in Discord, Teams, Zoom or Slack, also from another program; if it already is as you want, nothing is pressed. If Windows does not say whether you are muted, Claude looks at the picture first, so "Mute me" never unmutes you |
| "Read this aloud" | "Lies vor" | reads the selected text aloud |
| "Summarize this document", "Read the whole page" | "Fass das Dokument zusammen", "Lies die ganze Seite" | takes the whole text, not only what you can see: from Windows, from the open file, or, if there is no text to get, by making the window large, scrolling through it both ways and putting everything back |
| "Delete the unnecessary lines in this file", "Replace Monday with Tuesday everywhere" / "Undo that" | "Lösch die unnötigen Zeilen in dieser Datei", "Ersetz überall Montag durch Dienstag" / "Mach das rückgängig" | changes only that, in Notepad, Notepad++, Word and code editors, and leaves the rest letter by letter; it does not save by itself |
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

### Screens

- **Names:** left, right, top, bottom, or "top left" with four, the way they really stand. You can use them wherever you name a screen.
- **A task stays on the screen where it began**, and so does the next one right after it. New programs and pages open there. If something it needs is already open on another screen, it goes there and says so. If you point at something ("What is this?"), it looks where the mouse is.
- **"Go away", "Get off my monitor", "You're in the way"** (German: "Geh weg", "Du bist im Weg"), also in rougher words: the figure goes to another screen and stays there, also while it works for you, and the mouse does not bring it back. It only comes over to point at something. With one screen, or sent away from both, it gets small and quiet at the edge. "Go to the top screen" sends it to a certain one. "Morph" or "Come back" ("Komm zurück") brings it back, and so does dragging it out of the corner. Said while a card is in your way, it also means no.
- **"Move here", "Come over here", "Stay here"** (German: "Komm hierher", "Komm zur Maus", "Bleib hier") is the opposite: the figure comes to the screen with your mouse, sits down next to it, and stays on that screen, also while it works on another one, until you tell it something else. It only leaves to point at something or to show a card where it works, and then comes back. "Move this here" means a window or the board, not the figure.

With a chosen screen ("Work on the left screen"), a browser window on another screen is not moved: pages open in a new browser window on the chosen screen, or as a tab if the browser already has a window there.

### Tidying up files

"Clean up my desktop" is enough. Claude sees the list of what is there and decides by itself which folders make sense; Morph then moves everything in one go and says what it did. It does not ask first, because it can take all of it back. You can also say how you want it: "Sort my downloads by month", "Rename the invoices so I can find them", "Put the PDFs into Documents, in a folder called Uni".

- **Only in your own folders:** Desktop, Downloads, Documents, Pictures, Music and Videos, wherever Windows really keeps them (OneDrive moves them), and the folders in them. Not on network drives or USB sticks, not in program folders, and hidden files stay hidden.
- **Tidying up never deletes or overwrites anything.** If a name is taken, the new file gets a number. A file that is open in a program stays where it is, and Morph tells you which one. File endings never change, and programs keep their names.
- **"Undo that"** puts everything back and removes the folders it made, if they are empty. Whatever you have put in their place yourself in the meantime stays where it is. This also works after "Stop", after a restart and days later; then say what you mean: "Undo the cleanup" ("Mach das Aufräumen rückgängig").
- **Shortcuts and folders that are already there** stay where they are unless you ask. Icons that Windows shows for all users of the PC, and the Recycle Bin, are not in your desktop folder, so they stay, too.
- **Where the icons end up** is up to Windows: new folders appear in the first free spots, and the gaps stay, unless "Auto arrange icons" is on (right-click the desktop, "View"). After "Undo that" the files are back, but not every icon has to be in its old spot.
- **A card still comes** if the task did not come from you (a connected chat, or "always listen" without the key), if files would go up into OneDrive, or into a folder that others may see. If Windows cannot tell whether a folder in OneDrive is shared, name it yourself ("into the folder Homework"), and it does not ask.

### Deleting files

"Delete the old screenshots and installers in my downloads", "Get rid of the duplicate downloads" (German: "Lösch die alten Screenshots und Installer aus meinen Downloads"). Morph first collects everything and then shows **one card**: how many files, and the groups with number and size. Every file is a small sheet; click a group to see the names. One yes is enough for all of them.

- **Always the Recycle Bin, never for good.** If a file does not fit in there, or is only in the cloud, it stays and Morph says so. It works in the same folders as tidying up, only for single files, not for whole folders. Duplicates are compared by their content, and one always stays.
- **"Yes, except the PDFs"**, "Everything but the screenshots", "Leave the invoice" ("Ja, ausser die PDFs", "Lass die Rechnung drin") takes something out, shows the new number for a moment and starts. With the mouse you can click a single file to leave it out, and click it again to take it back in. If it is not clear what you mean, the card asks again, with fewer files or the same ones, never with more.
- **Your yes covers exactly this list.** A file that changes after the card came up stays where it is. If something is added later, there is a new card.
- **"Undo that"**, or the "Undo" button that stays next to the figure for a few seconds, brings everything back from the Recycle Bin. Saying it also works after a restart, as long as you have not emptied it.

You can also circle something with the mouse while you hold push-to-talk and ask "what is this?".

## Board and 3D models

Ask it to draw something and it uses a board: flow charts, cycles and trees, message exchanges, tables, lists, bar and ring charts, timelines, sketches, 3D models, graphs, formulas (LaTeX, including the ugly ones), matrices, code and arrays. Claude decides what fits; Morph does the layout and the math. A board has one of a few fixed sizes, each with its own place: short notes at the right edge, drawings, explanations and 3D models in the middle. If the drawing points at something in the program below, the board stands beside it. For example: "Draw the water cycle", "Compare bike, train and car for my commute", "Draw one Newton step for x squared minus 2".

**3D models:** "Show me how a jet engine is built", "Draw a water molecule in 3D", "Cut the Earth open", "Take a ball bearing apart". Claude builds it from simple solids, Morph draws, turns and labels it. While it stands, these work at once and without Claude, with push-to-talk or "Morph, ...":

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

**How it looks:** dark by default, light, or classic with the handwriting on the board from before. Say "Make the board light", or choose it in the app window under "Look". "Make yourself bigger" and "Bigger text" ("Mach dich grösser", "Grössere Schrift") change the size of the figure and of the text. While a board is up, "Light mode" or just "Dark" is enough. The setting is `aussehen` under [`[buehne]`](configuration.md#buehne-the-figure-and-the-board).

**The board works like a teacher's board:** ask to change, add or take away one thing, and everything else stays: "Make the box red", "Add salt to the list", "Take the arrow away". Follow-up questions like "And why?" keep the board, and an explanation that belongs to it continues there as long as there is room. "Make the yeast red" works at once and without Claude if exactly one thing on the board has that name. A new topic, another task or "Wipe that away" clears it.

**Teacher mode (experimental):** ask it to explain anything, for example "How does a heat pump work?" or "Explain backpropagation to me". It talks you through it step by step and draws each step while it speaks. What it is talking about stays bright, the rest steps back, and a full board turns to a new page. It ends with a question so you can check whether you got it. It can be wrong like any language model: check numbers and facts that matter. The board stays for about five minutes, so you can answer or ask back. "Stop" ends it at once, "Wipe that away" clears the board.

**Talk over it whenever you like.** Hold push-to-talk (or say "Morph, ...") and it goes quiet in the middle of the sentence. With the wake word this happens as soon as it recognizes its name in what you are saying (only with speech recognition on the GPU, otherwise after your sentence). While you are speaking to it, it does not start a new sentence either: the text already appears, the voice waits. What you say next replaces the explanation, the board stays, and Claude knows which step you interrupted. "Go on" ("Mach weiter") makes it say that sentence again and continue. Short words do not replace it: after "Okay" it goes on, "Wait" ("Warte mal") holds it until you say "Go on", and "Louder" or "Slower" take effect while it keeps explaining. A short tap without a word just ends the explanation.

**Try things out in between.** "Turn it around", "Cut it open", "Zoom in on the turbine", "Make the shaft red" or "Board smaller" during a lesson: it stays at this step and leaves the board to you. Say "Go on" ("Weiter") when you are done. After eight quiet seconds it asks once, and a "yes" without the key is enough. After two more minutes without an answer the lesson ends and the board stays.

**The board stays** until something else is drawn, you need a window under it, or its time is up. So you can criticise it ("That's wrong, the blades are too short") or add to it ("Put a generator on it"), and Morph works on what is there.

**Marks on the screen (experimental):** when Morph points at several places one after another, one mark travels from place to place and changes its shape on the way. A mark belongs to the window under it, and to the button or field if Windows reports it. Move the window and the mark goes along. If the window is covered, the mark hides and comes back once the place is free; after half a minute it is gone. If you scroll, resize or switch the tab and Morph can no longer be sure of the place, the mark fades out. "Wipe that away" or "stop" removes all marks.

## Notes

"Write down milk and bread", then later "add eggs", "tick off the milk", "tick off the second one" or "cross out the second one", which work at once and without Claude. "Do everything on my list" ("Arbeite den Zettel ab") makes Morph work through it and tick off what is done, and "Show me your steps" ("Zeig mir deine Schritte") puts its own current steps on a note. A note stays at the top right across tasks and restarts until you ask to remove it, also when everything on it is ticked off. Up to five notes with 30 entries each. Claude gets the text of your visible notes with every task; of hidden ones it gets only the name and the number of entries.

## Long tasks

Experimental, not with the local model. Just say what should be there at the end: "Find the three cheapest flights to Seattle and put them into a table". Morph notices by itself that it takes longer. It says in half a sentence what it is going to do, shows the current step under the figure ("2 of 3: Compare prices"), tries another way when one fails, and looks at the result itself before it says it is done.

- **Under the figure** you see in a few small pale words what it is doing: "opens swiss.com", "clicks «Save»", or that it "thinks hard" when it thinks more than usual. What Claude writes for itself between two steps, such as "The window is still covered", appears there too and is never spoken. What it types never appears there. From three steps on, the whole list is on a note until the task is done.
- **"What are you doing?"** ("Was machst du gerade?", "Wie weit bist du?") is answered at once, without Claude, and the work goes on.
- **It asks on the side.** If something is unclear, it asks and says what it will take otherwise, and keeps working. Your answer needs neither the key nor the wake word for about 12 seconds.
- **"Keep at it"** ("Bleib dran", "Gib nicht auf", "Zieh das durch", "Mach das ganz fertig") is about what is running or has just ended, also without push-to-talk.
- **Say it right away if you like:** "Rename all photos and keep at it", "... and don't stop until it works", "Long task: rename all photos" ("Langer Auftrag: ..."). They all do the same, with push-to-talk held or typed. The limits are under [`[dauer]`](configuration.md#dauer-long-tasks).
- **None of this allows anything more.** Every approval stays as it is ([details](safety.md#long-tasks)).
- **Started with the wake word**, a task ends after the usual time. If something is left, Morph asks once whether to keep at it.
- "Stop" ends it, moving the mouse only makes it wait. "Go on" or "Keep at it" picks up the plan where it was, "Continue the long task" ("Langer Auftrag weiter") also after a restart.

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
- While it runs, Morph cannot click or type, even if Claude tries. "Where do I change the resolution?" ("Wo ändere ich die Auflösung?") also only shows. Say "No, you do it" or "Do it for me" ("Nein, mach du das") with push-to-talk or "Morph, ..." to let it act; cards still apply.
- If nothing happens for four minutes, it stops waiting.

## Practice a conversation

New, tested so far with Claude Code and played answers, not yet on Windows. Not with the local model. Say it in your own words: "Play the interviewer for my interview at Nordwind", "Quiz me on linear algebra", "Let's practice the call with my landlord" (German: "Spiel den Interviewer für mein Gespräch bei Nordwind", "Frag mich zu Lineare Algebra ab"). Claude never starts it by itself: only when you talk about practicing or hold the key, because during it every sentence in the room counts as yours.

- If your CV, the job ad or your notes are open, or you name them, Claude reads them first and asks about what is in them.
- It asks one question at a time and listens without the key and without the wake word. Stop to think as long as you like in the middle of a sentence; after a finished sentence it waits a moment, and if you go on talking before its next question, it listens again. With push-to-talk, letting go of the key ends the answer.
- It reacts to what you said and follows up when an example, a number or your own part is missing.
- **A coding task.** If programming belongs to the job, one comes after the first questions; "Give me a coding question" ("Gib mir eine Coding-Frage") gets you one right away. The task stands on the board. Solve it in your editor or on the page you have open, or say yes when it offers to open one on LeetCode. It watches your screen (a picture with everything you say, otherwise every 90 seconds), asks about your idea, the running time and edge cases, and does not give away the solution. Being quiet while you type is fine, and "Done" means the task, not the conversation.
- "Pardon?" repeats the question. Anything else you ask for in between ("Morph, open the job ad") gets done, then it asks again.
- "Thanks, that's enough" ends it with feedback: two things that were good, two to improve, and an example of a stronger answer, and what it saw of your code. "Stop" ends it at once, without a word. For ten minutes after that you can still ask "How could I have answered the second question better?"

While it runs, everything said in the room counts as your answer, so turn off the TV. If you have set it to listen only with push-to-talk, it stays that way, and it tells you so with the first question.

## Persistent mode

Experimental, not with the local model.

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
- **A folder you loaded stays** until you say "Forget the folder" ("Vergiss den Ordner"), or until a restart. Say "Load the folder" again if you changed files in it.
- **Where it looks:** Desktop, Documents, Downloads and OneDrive, four levels deep, or the places you set under [`[ordner]`](configuration.md#ordner-your-documents). "Analysis two" also finds "Analysis II". If several folders fit, it asks which one. You can also type a full path.
- **What it reads:** PDF, Word (`.docx`), PowerPoint (`.pptx`), Markdown, text, LaTeX, notebooks and code. The first time takes a while, later it reads only what changed.
- **What it skips:** hidden files, files whose names look like passwords or keys (Morph can tell you which ones), links that lead out of the folder, files over 80 MB. It stops at 1500 files.

## Workflows

Experimental, not with the local model. Teach Morph something once, then ask for it by name.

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

**Talked through first, then one yes.** With push-to-talk or typed, "Run the workflow ..." starts with a short run-through: the steps, what it will send or delete, and how it decides. Correct it ("No, only the ones from today") and you get a new one. Click Yes, or hold the key and say "Do it" ("Mach"), and it runs without further cards for exactly what was agreed. At the end it tells you what it sent or deleted. Everything that was not agreed still shows a card ([the limits](safety.md#workflows-and-habits)). With the wake word alone it runs with cards as before.

**It offers to remember.** If a task with several steps worked the same way twice, Morph asks once whether to keep it. A "no" is final.

Teaching, forgetting and bringing back need push-to-talk or typing. Up to 60 workflows with 30 steps each.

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

## Connect to a Claude chat

Experimental, and so far not tried on Windows. For chats of Claude Code on the same PC, in a terminal, and probably also in VS Code and in the Code tab of the Claude desktop app ([not checked yet](known-limits.md)). There are three ways, and each works without the others.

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

## Listening

| You say | In German | What happens |
|---|---|---|
| "Go to sleep" / "Wake up" | "Schlaf" / "Weiter" | stops / resumes listening for the wake word |
| "Always listen", "Hands-free mode on", "Listen without the key" / "Only listen for the wake word" / "Only listen to the key" | "Hör immer zu", "Freihand-Modus an", "Hör ohne Taste zu" / "Nur noch auf das Weckwort" / "Hör nur auf die Taste" | the first: from then on every sentence is a task, no key needed (a single stray word is ignored); saying this needs push-to-talk / the second: only sentences with the wake word count / the third: the microphone stays closed until you hold the key |
| "Switch to German" / "Switch to English" | "Auf Deutsch umstellen" / "Auf Englisch umstellen" | changes the language and keeps it |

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
| push-to-talk + "I'd rather type" | "Ich möchte dir lieber tippen" | opens the field for typing at the figure |
| push-to-talk + "Restart yourself" / "Show me your log" | "Starte dich neu" / "Zeig mir dein Protokoll" | restarts Morph / opens its log; needs the tray app |
| "Shut yourself down", "Morph, quit" | "Beende dich", "Morph beenden" | asks "Just me, or everything?". Without an answer nothing ends, and everything needs the push-to-talk key or a click |
| "Quit everything" | "Alles beenden" | quits Morph and the tray app |

Some of these need the push-to-talk key, see [settings by voice](safety.md#settings-by-voice).

## Check yourself

Experimental, and so far not tried on Windows. Say "Check yourself" (German: "Prüf dich"), type it, or choose it in the tray menu or the log. For about a minute, Morph then tests more than 25 things on your PC: screenshots and blocked windows, the overlay and video mode, the board and a 3D model on your GPU, copying the board, a board on two screens, clicking on every screen, several steps in one go, commands in the terminal your PC uses and in the old console window, typing and pasting, dragging, Escape and the stop key, microphone, speech recognition, telling German from English, voice, sorting a few test files in a folder of its own and undoing it, which programs make sound, how much memory each program uses, what your screens are called, whether the app window opens and comes to the front, and whether Claude Code is ready. Claude is not asked and nothing about your PC is sent. Only with the Chirp voice, its own test sentences go to Google, like everything it says.

- **Leave the mouse and keyboard alone until it is done.** If you move the mouse, it waits, and after the second time it leaves out the rest that needs it. "Stop" or the stop key ends the check at any time.
- **It works in its own test window** that covers one screen, and in none of your programs. Afterwards the clipboard, the mouse, your settings and what is on your board are as before. If the clipboard holds something it could not put back completely, such as files, it leaves out the tests that need it.
- **The report** is `pruefbericht.txt` in the data folder (`%LOCALAPPDATA%\Dirigent`): what works, what does not and where in the code, how long it took, and your Windows version, GPU, screens, microphone and model. There are no window titles, no spoken sentences and no keys in it, but read it before you share it. At the end Morph asks whether to open the folder; later, "Show your check report" ("Zeig deinen Prüfbericht") does it. The previous report stays next to it as `pruefbericht-vorher.txt`.

It cannot tell whether you hear the voice, whether colors and fonts look right, or whether other programs behave like its test window.

## What the figure tells you

Morph is a drop of dark liquid. While it listens, rings run to its middle and its surface ripples with your voice: with push-to-talk, and without it as soon as it recognizes its name in what you are saying, until your sentence is over (with speech recognition on the GPU; otherwise only after its name alone). While it thinks, it churns; while it speaks, a line of light follows its voice. When something changes, it shows it by moving: it stretches into a line, flies a path and gathers again.

| You see | It means |
|---|---|
| it flies a figure eight as a line, then stays violet with color flowing through it | persistent mode is on; it flies again at every new pass |
| the line draws a folder | folder mode was switched on |
| small drops split off, one per helper | the swarm is working |
| amber with a question mark | a card waits for your yes; without the question mark its countdown is running |
| red, with a shake | something went wrong |
| a flat puddle, with a stop sign | stopped; without the sign it is asleep ("sleep"), and "continue" wakes it |
| it grows a tip | it draws there, or shows you where to click |
| its edge lights up and a ring runs outward | it is done; after 20 seconds or more the line also draws a tick |
| golden light | the most expensive model (Fable) is chosen |
| it splits into two drops that circle and meet again | connected to a Claude chat |
| the line draws a moon, then it stays blue with a small moon | the quota of your Claude subscription is used up; it goes back to normal with the next task that works |
| a somersault | it is still thinking; it does that now and then when an answer takes longer |

**Who has the mouse?** While Morph moves it, a thin skin of its liquid lies around the pointer. As soon as you move the mouse yourself, or when the task ends, the skin flows back into the figure. The setting is `zeiger` under [`[buehne]`](configuration.md#buehne-the-figure-and-the-board).

**Can't find it?** Say "I can't see you" ("Ich sehe dich nicht mehr"): it comes to the middle of the screen with the mouse. If you say it again within a minute and a half, its display starts afresh. If the display crashes or hangs, it starts again by itself; what was on the board is gone then, your notes stay.

When Morph clicks, a soft ring spreads where it clicked, and a drag leaves a short trail. If animations are turned off in Windows, the figure does not fly or somersault, marks jump instead of gliding and the ring stands still.

## Tray app

The "Morph" shortcut puts an icon in the taskbar. A click on it opens the app window, and so does the settings button at the figure:

- **Home:** what Morph is doing right now, a field for typing a task, Stop while it works, and the last task. Behind it is the list of recent tasks with "Again". That list is only in memory and gone once Morph is switched off.
- **Settings:** everything that changes something in daily use, with a search. A change applies at once and can be undone; if something is missing for it, it says what. While Morph is off, a change waits for the next start.
- **Log:** everything Morph writes, errors in red, with a search, copying and a field for commands.

The window opens by itself once Morph is ready. If you close it, it stays closed at the next start. Should it ever take the app down with it, it does not open by itself either: Morph says so once, everything you need is in the menu, and a click on the icon tries the window again. It loads nothing from the internet. Morph never clicks in it, and in the pictures Claude gets, it is black.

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
