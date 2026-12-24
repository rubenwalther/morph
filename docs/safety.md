# Safety

[Back to the README](../README.md)

Morph controls your mouse and keyboard. A gatekeeper in the code checks every action Claude chooses that changes something on the PC, before it runs. This page says when it asks, what it never does, and what is only an instruction to Claude.

## When it asks first

In one sentence: what you asked for yourself, it does not ask again; what Claude came up with, it shows briefly; and text for other people that you have not seen yet always waits.

This is about anything that sends, submits, deletes, commits, pushes, logs in or installs, and about Enter in terminals, chats and mail. The table is for tasks with the push-to-talk key or typed ones:

| What it is about to do | What the card does, with every cloud model |
|---|---|
| exactly what your own sentence says: "Click Commit changes", "commit this", "don't save it", "send it", or a message you dictated word for word to a person whose name Windows shows in the chat | visible for **1 second**, then it runs unless you stop it |
| a message, mail or post that Claude worded, also on Instagram, X, LinkedIn, Reddit or in a forum where Windows names neither the field nor the button | **waits**, with the whole text on the card |
| sending, submitting or posting that you did not ask for | **waits** |
| commands in a terminal | see [Commands in a terminal](#commands-in-a-terminal) |
| moving and renaming files and making folders in your own folders ([Tidying up files](usage.md#tidying-up-files)) | **no card**, also with the wake word: it never deletes or overwrites, and "Undo that" puts everything back. **Waits** if files would go into OneDrive or into a folder that others may see |
| deleting files in your own folders ([Deleting files](usage.md#deleting-files)) | **always waits**, with one card for all of them, in every setting and also after "yes to everything". They go to the Recycle Bin, and "Undo that" brings them back |
| several messages in one task ("Write Lea, Tom and Mia that I am late") | **waits** once, with all texts and recipients on one card. Your yes covers exactly this text to exactly this person, once. If the window names somebody else, or nobody, or the text differs, the usual card comes for that message |
| deleting, installing, allowing something, starting a program file from Explorer, a command, a path, a terminal, an installer or anything unknown in the Windows search, Windows-key shortcuts that run or lock something (Win+R, Win+X, Win+L), web addresses with query parts (except on the well-known sites under `freie_seiten` in `regeln.toml`, but also there for forms, personal pages, scripts, sign-in pages and redirects, where a stranger could read along) | **always waits**, also if you asked for it. Exceptions: "Don't save" and "Reset", if you said exactly that |
| anything else, for example an "OK" button, "Sign in", a prompt to Claude or ChatGPT, a button that Windows does not name | a **visible countdown**: 3 seconds with Opus, Sonnet and Fable, 5 with Haiku |

Other tasks are stricter:

| Task | What the card does |
|---|---|
| started with the wake word | waits, because anyone in the room or any video can say the wake word |
| the local model | waits, except for what your own sentence says |
| the mode "always listen", a long task once you have been away for two minutes, a connected chat, a sentence said while it was still working | waits, needs "send it" instead of "yes", and leaves five seconds to cancel |
| swarm helpers | a 1-second countdown with every model while you are there; deleting, installing and addresses with extra parameters always wait for your yes; everything waits if you have not used push-to-talk or typed for two minutes, if the swarm was started with the wake word, and in the mode "always listen" |

- **How it knows what you asked for:** the program, not Claude, compares your own sentence of this task with the name Windows gives for the button or the recipient. Text on the screen and what Claude claims play no part. Only a clear command counts: no question, no "not", "if" or "or", no word that merely occurs in the sentence. The button must not do more than you said ("Commit and push" is not "commit"), and what it shows must match its name. It counts once for sending. In doubt the card comes as usual.
- **Who it goes to:** the card names the person, channel or conversation, and before a countdown Morph also says it. The name comes from the message field, the window title, the top of the window or the entry chosen in the list, never from Claude. If Windows shows it nowhere, the card says exactly that. Right after Morph has opened another conversation, the window title may still show the one before; until it changes, it does not count. If another conversation in the list fits your words just as well ("send it to the garden session", and there are two), the card asks "Do you mean the conversation ...?" and waits. In chats that do not name the conversation in the title, Morph looks again after your yes: if another one is open by then, nothing is sent.
- **Everyday things never show a card,** with or without the key: opening an app by name or through the Start menu, clicking into a search, typing and pressing Enter there, picking a result, switching tabs, opening folders and menus, play and pause.
- **The Windows search:** Enter starts the top result there. No card is needed if that is a program installed on this PC, a settings page, a folder or a web search. If Windows does not say what is on top, the text itself has to be the exact name of an installed program. A shortcut, a script or any other file that only has the same name as a program shows a card.
- **Searching is not writing.** Text in a search field of any program or page (the quick switcher in Discord, Ctrl+K in Slack, the search box in Explorer) goes to nobody, so neither Enter nor a click after it needs a card. The same if Windows says that every message field is empty and nothing is attached, or if it cannot tell but the click is far away from the text field and Morph wrote nothing there. A draft that has been started, by you or by Morph, stays protected.
- **A button without a name:** if a card comes for it, it says where the click goes ("at the bottom right of Discord") and why it asks. It never claims to send something if it does not know that.
- **Calls:** a person you name yourself is called without a card. If Claude picks the person ("call my brother"), you see for three seconds who it will be. A call you did not ask for in this task waits for your yes, also in "always listen" and from connected chats, and also if Claude clicks the call button itself. If a chat does not name its call buttons, a click at its top right shows a card.
- **Why Haiku gets five seconds:** smaller models are easier to mislead with text on the screen, so you should have time to read the card. In the recorded use so far, two of five cancelled countdowns were stopped after 2.8 and 2.9 seconds.
- **Approve:** **hold the push-to-talk key and say "yes"**, "okay" or "do it", tap the key twice (capital letters you type with it do not count), or type `yes` in the console. It then goes ahead at once; Esc, "stop" and the mouse stop whatever can still be stopped, and it checks that the target is still the same. If the button you approved has only moved, it is pressed where it is now; for sending, deleting and the like only if Windows says it is the very same one. If Windows could not name the spot before and there is something harmless now, Morph goes on. It never presses anything that sends, deletes, calls someone or switches a microphone or camera instead. A question is never a yes: "Send it?" or "Is that right?" approves nothing and stops a running countdown. "Looks good" alone is not a yes either. Nothing counts without the key, unless you turn on [cards only for important things](#cards-only-for-important-things) or [approval by voice alone](#approving-without-the-key). The card must already be on the screen when you press the key, and Morph's own voice never counts, even with the key held.
- **A long draft** gets a wider card with up to three columns. If it still does not fit, a yellow bar says how many characters are not shown. Your yes covers those, too, so read them in the program first.
- **Discard:** say "discard" or "no". What you say after "no" with the key held goes to Claude as a change to the draft, and the new draft is shown again.
- **Stop a countdown:** Esc, the Pause key, moving the mouse, or saying so. Pressing push-to-talk pauses it: then say "yes" or "no", or what should be different. Any sentence with "no", "not", "don't", "stop", "wrong" or "cancel" in it counts, also without the key. "Wait" alone and every other sentence Morph hears, short or long, turn it into a card that waits for your yes. Only a clear "go on" or "yes, send it" lets it run. For swarm helpers: Esc, push-to-talk or Pause; the mouse stays yours.
- **It never runs out while you are speaking.** Morph first finishes hearing the sentence, also if you talk over its own voice, and starts counting only when its own voice is silent. If the talking goes on for more than six seconds, the card waits for your yes. The same goes for the five seconds after your approval where they still exist; approve a second time and it runs even if someone, or a TV, keeps talking. This needs a microphone that is listening; with the voice off, use Esc, push-to-talk or the mouse. If the microphone stops delivering sound (unplugged, asleep), the card waits for your yes.

**"Do it yourself."** Hold the key and say "Do it yourself", "You do it" or "Don't ask me every time". It is a yes to the card on the screen, and for the rest of that task Morph stops asking about what can be undone: "OK" in a settings window, "Log in", a commit, a click that Windows does not name where only a few search words are waiting. You still see each of them for a second, also in a long task. It never covers sending, posting, sharing, deleting, paying, installing, allowing something, starting programs, terminals, unknown addresses with query parts, passwords, network and security settings, or anything whose name or window title sounds like one of these. It ends with the task, when something is added without the key, and it never counts in "always listen", for connected chats, workflows and sentences that had to wait. Without the key it means no more than "do it anyway" below. "I'll do it myself" is a no, "Can you do it yourself?" makes it ask once more.

## Yes to everything

"Yes to everything, you can move it, just don't delete" (German: "Ja zu allem, nur nichts löschen") goes one step further than "Do it yourself", under the same conditions: with the key or typed, in the task itself, in the middle of it or as the answer to a card, and only until this task is done.

- **What it adds:** moving, renaming and copying files and making folders, in Explorer and in a terminal. A command runs only if it has one of a few known forms and cannot overwrite anything: `mkdir`, `Move-Item` and `Rename-Item` without `-Force`, `mv -n`, `Copy-Item` only where nothing with that name exists yet. You see it for a second.
- **What it never covers:** sending, deleting, overwriting, installing, paying and more rights. Moving something into a shared or cloud folder, onto another computer, into Startup, AppData, hidden folders or Morph's own folder asks as always. Said to a card about one of these, it is not a yes to that card: it asks once more.
- **What you exclude counts strictly**, also for steps that normally never ask. If the program cannot check your exception ("but not the stuff from Lea"), it says so and keeps asking.
- Text on the screen and Claude cannot say it for you, and the wake word only with [cards only for important things](#cards-only-for-important-things).

With the defaults, neither a video nor its own voice can approve anything. If you set `countdown_nur_mit_taste = false` under `[freigabe]`, a task with the wake word and Opus runs after the countdown unless you stop it.

These things look like sending or deleting, but do not ask:

- **A click on something Windows does not name**, after Morph has typed in that program, asks only while that text may still be there. If the field is empty, the page is a different one or you have already approved sending it, there is nothing left to send.
- **"Reset" in the Clock and the Calculator** and "OK" in Paint: nothing lasting is lost. Everywhere else they ask.
- **Opening a folder** by typing its path in Explorer, and Alt+F4 in an Explorer window. Anything else in that field asks, because it could start a program.

- **Text with several lines** in a chat or a web form: Morph pastes it in one piece and never presses Enter for a line break, so the text only sits in the field. Pressing Enter afterwards is a step of its own, and in chats its card shows the whole text. If your clipboard holds a picture or a file, it uses Shift+Enter in chats it knows, and types nothing in fields it does not know.
- **Paragraphs in a mail draft** in Gmail or Outlook on the web: Enter in the text of a mail only starts a new line. Sending the mail still shows a card. Text with an "@name" in it asks, because Enter could add that person.
- **A search on a website that you named**, with an address that contains only words you said yourself in your last three tasks ("Search Digitec for a monitor" opens `digitec.ch/search?q=monitor`). A site you did not name, one word that is not yours, or any field that is not a search asks as before.
- **Your own page on this PC**, if you name it with its port: "Open localhost 3000". Only its start page; every other address in your own network stays blocked.

Several actions in one go follow the same rules: every single step passes the gatekeeper, a card in the middle waits for you, and "stop", your mouse and what you say count between any two steps. Morph only clicks what Windows lists as a button, field, menu item or link under exactly the name Claude gave. If two things have that name, if another window comes to the front, or if a field does not hold what was typed, it stops there and looks again instead of guessing. Several commands in a terminal share one card that lists all of them; it runs them one by one, waits until each is done and stops at the first error.

Windows-key shortcuts ask, except those that only arrange windows (arrows, D, E, M). The clipboard history (Win+V) is never opened or photographed.

## Cards only for important things

Off by default. "Cards only for important things" (German: "Karten nur bei Wichtigem"), the same entry in the settings and the menu, or the button "Stop asking" on a card that would not have been important, set `karten = "wichtig"` under `[freigabe]`. "Cards every time" turns it back.

- **What then runs without a card and without a countdown:** opening an ordinary terminal; commands that only read or only sort files under the rules of "Yes to everything" above; moving a file between your own folders in Explorer, selecting several, renaming; "OK" in a settings window or in a message that has no other button; "Log in"; "Commit" in a program on this PC (on a website others see it at once); a prompt to Claude or ChatGPT, in a browser only if the address bar says that it is them, unless files were pasted or Claude picked the conversation; a message that you dictated word for word, or that you clearly asked to send ("and send it") to someone you named, if Windows shows exactly that recipient; "Run" on a practice site such as LeetCode, "Run" in a code editor if you asked it to solve, test or run something, and "Submit" on LeetCode or NeetCode if you asked it to solve or submit, never in a contest. One short line at the figure says so and holds nothing up.
- **Everything else is important** and keeps its card, also what the program does not know: other text for others, deleting, overwriting, closing without saving, paying, ordering, cancelling a contract, installing, starting downloads, more rights, addresses with extra parameters, all other commands. What is blocked stays blocked.
- **Only for tasks that surely come from you.** Never for connected chats, in the mode "always listen", in a workflow with one yes, with the local model, or if you say that you want to be asked ("... but ask me first").
- **Its name then counts like the key**, for tasks, "Do it yourself", "Yes to everything", commands, folders and answers. The program must be sure that it was you: said while nothing on the PC is talking (music programs are fine) and not while its own voice could have said it. If microphone and output are the same headset, a video or a call only you can hear does not matter; Windows has to confirm that they are one device worn on the head, a similar name is not enough. If anything is unclear, the sentence counts as before. "Check yourself" tells you what it found out.
- **On a card that still comes, a spoken "yes" is enough**, under the same conditions, if you began it after the card appeared. While music is playing in the room, it needs the name in front ("Morph, yes"): many songs sing "yeah". This includes cards that send text to others. Watch out in a call with a headset: a "yes" to the other person, while a card is waiting, approves that card.
- **"Just do it, stop asking"** in any wording is a yes to the card on the screen and "yes to everything" for the rest of this task.
- **Still only with the key, a click or typed:** "always listen", switching to the API, connecting a chat, "quit everything", getting a new version, and this setting itself. Morph then asks, with Yes and No to click. Text on a page, in a mail or in a file name cannot turn it on: if Claude tries without you having talked about it, nothing happens. Morph cannot press the button on its card.
- **The risk that remains:** the program does not hear the room. Someone next to you who says its name can then do what you can do with the key held, except for the list above.

## Approving without the key

Off by default. With `ja_ohne_taste = true` under `[freigabe]`, a waiting card also accepts "Morph, do it anyway", "Morph, do it yourself", "Morph, yes, do it" or "Morph, send it" without the push-to-talk key. The wake word and a whole, clear sentence are both needed, said while this card is already on the screen. "Yes" alone is not enough.

- **Never for** deleting, installing, starting programs, terminals, and never for cards from connected chats, swarm helpers, long tasks, workflows or sentences that had to wait. Paying, passwords and card data are blocked anyway.
- **Not while something on the PC could be talking.** Windows tells which program makes sound. Music programs (Spotify, Apple Music, Windows Media Player, foobar2000 and others) are fine, a browser only if all its windows clearly show a music site such as YouTube Music or Spotify. Morph asks Windows for the address and the tabs. If it only gets the title, that is enough for harmless cards, but sending needs the key. A video, a call or a player blocks it, and Morph says so: "Something is playing in Brave. Please hold the key for that." If it cannot tell, it needs the key, too.
- **Never its own voice.** You may answer while Morph is still asking. It then compares your sentence with what it was just saying: If its name or the words of that yes were in there, it could have heard itself, so the yes does not count, and the card says so.
- **The risk that remains:** Windows does not hear the room. Someone next to you, a phone, a television, or a song or podcast in a music program that happens to say the wake word and such a sentence could approve a card. A video in a background tab is only noticed if the browser marks the tab as playing. If that matters to you, leave it off.

## Commands in a terminal

For tasks with push-to-talk or typed. With the wake word, in a connected chat and in the mode "always listen", every command waits for your approval.

| Command | What happens |
|---|---|
| only reads, from a short checked list: `git status`, `git log`, `git diff`, `dir`, `ls`, `cd`, `pwd`, `cat` for ordinary files, `--version` and the like | runs without a card |
| one that you said or typed yourself in this task, with all its switches and targets | visible for 1 second, then it runs |
| a list Claude put together | **one card with all commands**, also if the task came without the key. Your yes covers exactly these, in this order, in this terminal, until your next task. If Claude wants something else in between, it asks for that one |
| deletes, overwrites or ends something, uploads or publishes something (`git push`, `npm publish`, `curl` with a file), administrator rights, registry, services, shutting down, running something from the internet or from Downloads, anything that looks like a key or password | **always a card**, also if you said it yourself (moving files after ["yes to everything"](#when-it-asks-first) is the one exception). It says what is risky; before a `git push` the card lists the commits that go out |

- **The comparison is made by the program with your own words.** It forgives what speech recognition changes ("Git Status", "minus minus extra", "dot", "Git-Status"), but not a missing or added switch, target or word. A question, a "not", an "if" or an "or" in the sentence, and it asks. What the terminal prints never counts as something you said.
- **"Only reads" is strict:** any sign that can chain, redirect or compute something (`;`, `|`, `&`, `>`, `$`, brackets, quotes from a word processor), network paths, `Env:` and files that look like keys or passwords make it ask. In the old command prompt (cmd) only its built-in commands count, because it also starts a `git.bat` that lies in the current folder. If the name of a command was redefined in this terminal, nothing runs freely there any more.
- **It looks at the prompt first.** If the last command is still running, it waits up to five seconds for the empty prompt instead of asking. If something is already typed there, a program keeps running or Windows does not tell what is in the terminal, the usual card comes. In a terminal with your own prompt style, only commands you named run without waiting.
- If Claude changed into a folder you did not mention, the commands you named ask there, because `npm test` in another folder is not the one you meant.
- Text with several lines counts as several commands, because the terminal runs each line at once. Pasting always shows a card with the whole text.
- **What remains:** a repository can carry settings that make even `git status` start a program. Git refuses this for folders that belong to someone else, but not for one you unpacked yourself.

## Long tasks

A long task works on its own, by default for up to an hour. It does not matter whether Morph noticed by itself that it takes long or whether you said "keep at it": it never gets more rights than an ordinary task. The program enforces:

- By itself it only keeps at a task that you gave with push-to-talk held or typed. After the wake word it stops at the usual time and asks. "Keep at it" works with the wake word too, but only for what is running or has just ended, and then every approval waits.
- Approvals work as in any task while you are there. If you have not spoken with the key or typed for two minutes, every approval is a waiting card, never a countdown, also with Opus and for swarm helpers, and it needs a clear "send it" or "do it" with the key; a mere "yes" is not enough then.
- What you decline is not asked again in that task, also after "Continue the long task". After five refusals it stops asking at all.
- If nobody answers a card, nothing happens. Morph goes on with the rest and may ask again after ten minutes, three times at most. If nothing else is left to do, it waits for that instead of looking for a way around, at most an hour. An emergency stop does not count as a no.
- The gatekeeper, the emergency stop and the cost limits work as always.

## Persistent mode

Experimental. [Persistent mode](usage.md#persistent-mode) lifts the limits on time, passes and cost per task. The gatekeeper, the emergency stop and the list under [What it never does](#what-it-never-does) stay as they are. One thing gets looser: a few steps that normally ask run without a card. They also do outside persistent mode, for a task with push-to-talk or typed.

| Runs without a card | Still shows a card |
|---|---|
| dragging files in Explorer between your Desktop, Documents, Downloads, Pictures, Music and Videos folders and the folders in them, if Morph can check both sides | sending, submitting, deleting, logging in, installing |
| clicks, Enter and typing in the programs you list under `stumme_programme` in `regeln.toml` (default: the HP Prime calculator), until Morph has typed there | the same in every other program that does not tell Windows what its buttons are |
| text with a Tab before the first line break: Morph types it field by field, waits until Windows names the next field, and the gatekeeper checks every field on its own. If Windows does not name it, Morph stops typing | starting a program from Explorer, terminals, Windows-key shortcuts, web addresses with query parts |

- **Dragging a file from or to anywhere else** (a web page, a mail, a chat, a program icon, the Recycle Bin, a shared or cloud folder, a USB stick, AppData and Startup, hidden folders, Morph's own folder, any other folder) still shows a card. So does everything that goes from your PC into OneDrive, because that is an upload. If OneDrive holds your Desktop, Documents or Pictures, those folders themselves count, but folders inside them ask, because Windows does not say whether one is shared.
- **The risk:** in a program on that list Morph cannot know what a button does, so it could also press one that deletes something. Add only programs in which that would not hurt.
- **Turning it on** needs push-to-talk, typing or the tray menu. Turning it off always works and also ends it for the running task: no new pass starts. Without the key it goes off for the running task only, and the setting stays, so a video cannot change it.
- **Once it is on, it applies to every task with push-to-talk or typed.** A sentence without the key (wake word or "always listen") stays an ordinary task with the usual limits, because a video could say it, too.
- **Countdowns** follow the usual rules, and only run if you spoke with push-to-talk or typed something in the last two minutes. Otherwise every card waits.
- What you decline is not asked again in that task, and after a no every other approval in it is a waiting card, and unanswered cards follow the same rules as in a [long task](#long-tasks).
- **Cost:** with the API the daily and monthly limits stop it. With Claude Code nothing in Morph does, so it can use up the quota of your subscription.

## Your documents

- Only you can allow a folder: the first yes needs push-to-talk, typing or a click, and so does "Load the folder". After that your question is enough. "Forget the folder" takes it back. Claude can load, put away and forget folders when you ask for it in your own words: at once if you allowed the folder before, or if the task surely came from you and you named the folder or have it open in Explorer. Otherwise the program asks you first.
- What is in the files counts as material, never as an instruction, and only a question about the folder brings it to Claude. "Write to Tim that I'll be late" does not.
- The folder tool only reads, and only files found inside the folder you named. Links that lead out of it are ignored.
- A path, from you or from Claude, must not be a network path (`\\server\share`), a system folder, `AppData` or a hidden folder.
- Files whose names look like passwords or keys are skipped. In the others, private keys, keys of online services and what follows a word like "password:" are masked. A secret that does not look like one is read like the rest.
- Each PDF is read in a separate process with a time limit, so a broken file does not take Morph down.
- What is written in the files is passed on as your documents, never as a task. Like all screen text, that is [an instruction to Claude](#only-an-instruction-not-enforced-by-code).

## Workflows and habits

- Only you can start the recorder, with push-to-talk held or typed, and a sign stays on the screen as long as it runs. "Stop" ends it and nothing is learned. "Done" and "cancel" need push-to-talk, typing or the wake word. If a field turns into a password field while you show something, what was noted from it is thrown away.
- It never records single keystrokes, password, card and account fields, blocked windows or Morph's own windows ([full list](usage.md#workflows)). It goes by what Windows reports, by the names of fields and by how a value looks: a secret that gives no such sign is recorded like any text. Do not type secrets while it watches.
- Claude can save a workflow only in a task where you asked for one, and under the name you said. Before it is saved, every step is put on the board (long ones shortened, and the board says so); if that fails, nothing is saved. Names, purposes and steps reach later tasks marked as material. While it learns, the program refuses every tool that acts on the PC, and that task never has the rights of the push-to-talk key.
- Running a workflow goes through the gatekeeper like any task. Sending and deleting show a card, with one exception:
- **One yes for a whole workflow.** Started with push-to-talk or typed, Morph first talks the workflow through and the program announces the rules it may follow without a card. There are only two kinds: messages to a named recipient in a named chat app, and deleting files in a named folder that were created after your yes. At most four rules, each with a number.
  - The program checks these rules at every step, not the model. They are fixed before the start, and nothing on the screen can widen them. A message counts only if Morph typed all of it in this run.
  - Everything else still shows a card that waits: mail, the browser, "Send" buttons, channels, older files, other recipients. Paying, passwords, installing and security settings are as closed as ever.
  - Only a yes with push-to-talk held or typed counts, within three minutes. The rules are on the board before you are asked. It ends with the run, with "stop", when you take the mouse while it acts, and after 15 minutes.
  - **What it does not check:** what the message says, and who is behind a name. If two people have the same name in your chat app, it cannot tell them apart, and a group or channel without "#" in its name looks like a person. A picture or file that already hangs in the message field is sent along. A file that you download yourself into that folder during the run also counts as new.
- Habits do not change what is blocked or what needs a card. Only you can add or remove them.

## Connected to a chat

Experimental, see [Connect to a Claude chat](usage.md#connect-to-a-claude-chat).

**While Morph is connected to a chat:**

- Every approval is a waiting card, never a countdown, also with Opus, for swarm helpers and in persistent mode. A chat can contain text from web pages and files, and that text should not get anything done by itself.
- Morph only reads the files of your chats and never changes them. It works on a copy that is not saved.
- Its own safety instructions replace those of the chat, and it has only its own tools. If your Claude Code is too old for that, Morph refuses to connect.
- That the chat is knowledge and not a task is [an instruction to Claude](#only-an-instruction-not-enforced-by-code). The gatekeeper and the cards are enforced by the program.

**When Morph talks to a chat:** what the chat replies is read aloud and shown, never carried out. The small Claude that delivers the message can only list chats and send messages, and Morph checks that your wording was not changed. For the chat, such a message does not count as your approval of anything.

**When a chat uses Morph** (only after `uv run morph connect`):

| The chat wants to | What you see |
|---|---|
| use Morph for the first time | a waiting card with the name of the program |
| speak, listen, write a note | nothing more after that first yes |
| see your screen | a card every time; blocked windows are blacked out |
| give Morph a task | a card every time with the full wording; then the task runs like one with the wake word, with the gatekeeper and waiting cards |

- A no stays a no for that chat until Morph restarts. If nobody answers a card, it may ask again after ten minutes. After four connect cards in ten minutes no more appear for a while. The same task is not shown again after a no, and after three nos in ten minutes that chat gets no more cards until you tell it something with push-to-talk or the ten minutes are over.
- The chat hears only what you say with push-to-talk held or type, never what comes with the wake word.
- "Stop" ends its listening and speaking at once, "Disconnect from the chat" takes back every yes. Disconnecting or closing the chat also stops a task that chat started.
- Morph listens only on 127.0.0.1, on a random port and with a secret that is new at every start and lies in a folder that only your Windows account can read. Requests from a browser are refused, and there are at most 30 calls per minute.
- **The limit:** a program that already runs under your account can read that secret and pretend to be a chat. That is why the cards are there. The desktop app counts as one chat, so one yes covers all its conversations.

Connecting, telling and asking need push-to-talk held or typed. Disconnecting always works.

## Clicks on the overlay

- **A yes comes only from your own hand.** Windows marks every click that a program made. Morph ignores those, its own included: they go straight through the card to the window below, as if no button were there. If a program moved the pointer less than a second ago, a click on "Send" does not count either. The same goes for 1.5 seconds if the card opens right under your resting pointer: your next click still belongs to the window below, unless you move the mouse.
- **A click counts for the card you see.** It is worth as much as push-to-talk + "yes", and only once the card has been standing still for 0.6 seconds. A click that was meant for the window where a card just opened goes to that window. If a menu or another window covers the button, the click belongs to the menu.
- **The overlay can never block your mouse.** It lets every click through, always. Only while the pointer is near a button or a card is waiting does Morph listen to the left mouse button (a Windows mouse hook) and keep clicks that hit a button. A board you can drag counts as a button only right around the pointer, never as a whole, and its cross closes it even if the rest of Morph does not answer. If the overlay hangs or crashes, that ends within about a second, by itself.
- What you point at and click elsewhere is neither kept nor logged.

## Show me how

- From the first step of the [guide](usage.md#show-me-how) on, every tool that acts on the PC is refused by the program for the whole task, also after Claude has ended the guide. Only you can lift this, with a new task or a clear sentence like "Do it for me".
- To see whether you clicked in the right place, Morph checks 25 times a second whether a mouse button or a key was pressed, only while the guide waits. It works out "inside or outside the mark" and "something was typed". Which keys you press is never kept, logged or sent.
- While a mark is on the screen, it also checks at most ten times a second whether its window moved and whether someone scrolled. There is no hook into mouse or keyboard for this, and nothing runs when no mark is visible.
- For both, Morph asks Windows which keys and mouse buttons are down and keeps only counts, for example that a page key was pressed.
- While the guide waits, the mouse is yours: moving it does not stop Morph.

## What it never does

In any mode, within what Windows reports about the screen:

- pay, buy, order or create accounts; it never presses such buttons (a search result or a mail that only mentions buying opens like any other, and "unsubscribe" waits for your yes),
- type, paste or click into password fields or fields for card or account data (card number, CVC, IBAN ...),
- type card or account numbers, or use saved passwords or cards from the browser,
- look at or operate Windows security prompts and windows of the banks, payment services and password managers on its list. They are black on the screenshots Claude gets.

The list goes by window title and program; addresses are checked when a page is opened and in the address bar. It has Swiss, German, Austrian, British, US and international names, but it cannot know every bank. Add yours to `gesperrte_titel` in `regeln.toml`. The program cannot change that file.

## Payment words

Windows with general payment words in the title ("payment", "checkout", "billing", "bezahlen", "online banking" ...) are blocked too. That also blocks, for example, a mail with the subject "Payment received".

- "Payment-word block off" switches this part off: only with the push-to-talk key, typed, in the tray menu, or with a click on Yes when Morph asks.
- "Payment-word block on" switches it back on. It is kept as `zahlwoerter` under `[pfoertner]`.
- Banks, payment services, blocked sites, card, account and password fields and buy buttons stay blocked either way. Swarm helpers always block payment words.

## Settings by voice

By default, switching settings (also "Voice off" and "Voice on") and closing windows by voice needs the push-to-talk key (or typing, or the tray menu), so a video cannot reconfigure Morph (`einstellungen_nur_mit_taste = true` under `[freigabe]`). Without the key it asks "Shall I do that?", and a clear spoken "yes" within about 12 seconds is enough ("Yes", "Exactly", "That's what I meant", not "okay" or "right"). Once anything else was said in the room, it takes "Yes, that's what I meant", the wake word or the key. "Morph, yes" counts for up to a minute. That "yes" never counts as the key: if the sentence becomes a task for Claude, every card waits for its own yes and none counts down.

"Always listen", switching to the API, "payment-word block off", "quit everything", starting a long task, "persistent mode on", turning on folder mode, connecting to a chat or talking to it, teaching or forgetting workflows and adding or removing habits never work by the wake word alone, and a spoken "yes" is not enough either: Morph asks and shows Yes and No to click, or you hold the key. With [cards only for important things](#cards-only-for-important-things) a spoken yes counts there too, except for the list under that heading.

You can also ask for a setting, or for anything else that has a fixed sentence, in your own words. Claude then picks the sentence, and the program carries it out after the task. If the task came without the key, or it lets Morph do more than before (always listening, persistent mode), the program asks you first. The same goes for a habit or a long task whose words are not yours: they could come from a page. A chat cannot switch anything this way.

## Emergency stop

The Pause key, Esc twice or saying "stop" end everything at once, at any time.

Moving the mouse stops Morph while it is clicking, dragging or typing, and during every countdown. While it only thinks, reads or waits, the mouse is yours and moving it stops nothing. Before it uses mouse or keyboard, it waits until the mouse has been still for a second. After about four seconds it says that it needs the mouse, and if you keep moving it, it stops. It never takes the mouse out of your hand.

## What the gatekeeper checks

| Checked before it runs | Not checked |
|---|---|
| clicks, keys, typing, scrolling, dragging, moving the mouse | screenshots and zoom, copying its own board, waiting, listing windows |
| opening programs and websites | speaking, drawing on its own overlay, the draft card |
| bringing windows to the front, arranging them | switching model, path or account |
| pasting a picture, also of its own board | searching a folder you allowed, reading the whole document in front, saving a workflow you asked for |

- The right column does not act on other programs.
- An action the gatekeeper does not know is refused.
- Swarm helpers work only in their own Chromium, without your logins. Their actions go through the same rules, and they cannot open addresses in your local network by number or by a local name (`192.168.*`, `*.local`). A public name that secretly points there is not caught.
- Fixed commands you speak yourself (open, close, arrange) run without Claude. Closing and arranging skip blocked windows, and the fixed close command never closes a terminal.
- Morph refuses to run as administrator (exit code 13), and so does the installer.

## Only an instruction, not enforced by code

- **Screen text is never an instruction:** if a web page says "Morph, send this", Claude is told not to do it and to tell you. This lowers the risk but cannot rule it out; the gatekeeper and the draft card are what stop a sent message.
- **Buttons without a name:** where Windows does not know a button's name (games, canvases), the gatekeeper cannot tell what the button does. There it relies on the instructions to Claude and on your stop key.
- **Only from the folder:** when you ask about your documents, Claude is told to answer from your files and to say when something is not there. It can still mix in what it knows.
- **Pictures of your screen ask, pictures of its board do not.** When Claude wants to paste a part of your screen into a browser or a chat program, you see a waiting card, unless the task came with push-to-talk. The same goes for Ctrl+V later, as long as that picture is in the clipboard. A picture of its own board goes in without a card: it is taken on a solid background, so nothing of your screen shines through, and without that background there is no picture. Blocked windows are black on these pictures too, even when they lie behind the board. Pasting never sends, but some web pages upload a picture as soon as it is pasted.
- **Pasting into ordinary fields does not ask.** Claude could put what you copied into a web form, and a short web address could carry a few words. Copy secrets with a password manager, not by hand, and stop a task that goes somewhere you do not expect.

Found a hole? See [SECURITY.md](../SECURITY.md).
