# Safety

[Back to the README](../README.md)

Morph controls your mouse and keyboard. A gatekeeper in the code checks every action Claude chooses that changes something on the PC, before it runs. This page says when it asks, what it never does, and what is only an instruction to Claude.

## When it asks first

In one sentence: what you asked for yourself, it does not ask again; what Claude came up with, it shows briefly; and text for other people that you have not seen yet always waits.

This is about anything that sends, submits, deletes, commits, pushes, logs in or installs, and about Enter in terminals, chats and mail. The table is for tasks with the push-to-talk key or typed ones:

| What it is about to do | What the card does, with every cloud model |
|---|---|
| exactly what your own sentence says: "Click Commit changes", "commit this", "don't save it", "send it", or a message you dictated word for word to a person whose name Windows shows in the chat | visible for **1 second**, then it runs unless you stop it |
| a message, mail or post that Claude worded | **waits**, with the whole text on the card |
| sending, submitting or posting that you did not ask for | **waits** |
| commands in a terminal | see [Commands in a terminal](#commands-in-a-terminal) |
| deleting, installing, allowing something, starting a program from Explorer or the Windows search, Windows-key shortcuts, web addresses with query parts | **always waits**, also if you asked for it. Exceptions: "Don't save" and "Reset", if you said exactly that |
| anything else, for example an "OK" button, "Sign in", a prompt to Claude or ChatGPT, a button that Windows does not name | a **visible countdown**: 3 seconds with Opus, Sonnet and Fable, 5 with Haiku |

Other tasks are stricter:

| Task | What the card does |
|---|---|
| started with the wake word | waits, because anyone in the room or any video can say the wake word |
| the local model | waits, except for what your own sentence says |
| the mode "always listen", a long task once you have been away for two minutes, a connected chat, a sentence said while it was still working | waits, needs "send it" instead of "yes", and leaves five seconds to cancel |
| swarm helpers | a 1-second countdown with every model while you are there; deleting, installing and addresses with extra parameters always wait for your yes; everything waits if you have not used push-to-talk or typed for two minutes, if the swarm was started with the wake word, and in the mode "always listen" |

- **How it knows what you asked for:** the program, not Claude, compares your own sentence of this task with the name Windows gives for the button or the recipient. Text on the screen and what Claude claims play no part. Only a clear command counts: no question, no "not", "if" or "or", no word that merely occurs in the sentence. The button must not do more than you said ("Commit and push" is not "commit"), and what it shows must match its name. It counts once for sending. In doubt the card comes as usual.
- **Why Haiku gets five seconds:** smaller models are easier to mislead with text on the screen, so you should have time to read the card. In the recorded use so far, two of five cancelled countdowns were stopped after 2.8 and 2.9 seconds.
- **Approve:** **hold the push-to-talk key and say "yes"**, "okay" or "do it", tap the key twice, or type `yes` in the console. It then goes ahead at once; Esc, "stop" and the mouse stop whatever can still be stopped, and it checks that the target is still the same. A question is never a yes: "Send it?" or "Is that right?" approves nothing and stops a running countdown. "Looks good" alone is not a yes either. Nothing counts without the key, unless you turn on [approval by voice alone](#approving-without-the-key). The card must already be on the screen when you press the key, and Morph's own voice never counts, even with the key held.
- **A long draft** gets a wider card with up to three columns. If it still does not fit, a yellow bar says how many characters are not shown. Your yes covers those, too, so read them in the program first.
- **Discard:** say "discard" or "no". What you say after "no" with the key held goes to Claude as a change to the draft, and the new draft is shown again.
- **Stop a countdown:** Esc, the Pause key, moving the mouse, or saying so. Pressing push-to-talk pauses it: then say "yes" or "no", or what should be different. Any sentence with "no", "not", "don't", "stop", "wrong" or "cancel" in it counts, also without the key. "Wait" alone and every other sentence Morph hears, short or long, turn it into a card that waits for your yes. Only a clear "go on" or "yes, send it" lets it run. For swarm helpers: Esc, push-to-talk or Pause; the mouse stays yours.
- **It never runs out while you are speaking.** Morph first finishes hearing the sentence, also if you talk over its own voice, and starts counting only when its own voice is silent. If the talking goes on for more than six seconds, the card waits for your yes. The same goes for the five seconds after your approval where they still exist; approve a second time and it runs even if someone, or a TV, keeps talking. This needs a microphone that is listening; with the voice off, use Esc, push-to-talk or the mouse. If the microphone stops delivering sound (unplugged, asleep), the card waits for your yes.

With the defaults, neither a video nor its own voice can approve anything. If you set `countdown_nur_mit_taste = false` under `[freigabe]`, a task with the wake word and Opus runs after the countdown unless you stop it.

These things look like sending or deleting, but do not ask:

- **A click on something Windows does not name**, after Morph has typed in that program, asks only while that text may still be there. If the field is empty, the page is a different one or you have already approved sending it, there is nothing left to send.
- **"Reset" in the Clock and the Calculator** and "OK" in Paint: nothing lasting is lost. Everywhere else they ask.
- **Opening a folder** by typing its path in Explorer, and Alt+F4 in an Explorer window. Anything else in that field asks, because it could start a program.

- **Text with several lines** in a chat or a web form: Morph pastes it in one piece and never presses Enter for a line break, so the text only sits in the field. Pressing Enter afterwards is a step of its own, and in chats its card shows the whole text. If your clipboard holds a picture or a file, it uses Shift+Enter in chats it knows, and types nothing in fields it does not know.
- **Paragraphs in a mail draft** in Gmail or Outlook on the web: Enter in the text of a mail only starts a new line. Sending the mail still shows a card. Text with an "@name" in it asks, because Enter could add that person.
- **A search on a website that you named**, with an address that contains only words you said yourself in your last three tasks ("Search Digitec for a monitor" opens `digitec.ch/search?q=monitor`). A site you did not name, one word that is not yours, or any field that is not a search asks as before.

Several actions in one go follow the same rules: every single step passes the gatekeeper, a card in the middle waits for you, and "stop", your mouse and what you say count between any two steps. Morph only clicks what Windows lists as a button, field, menu item or link under exactly the name Claude gave. If two things have that name, if another window comes to the front, or if a field does not hold what was typed, it stops there and looks again instead of guessing. Several commands in a terminal share one card that lists all of them; it runs them one by one, waits until each is done and stops at the first error.

Windows-key shortcuts ask, except those that only arrange windows (arrows, D, E, M). The clipboard history (Win+V) is never opened or photographed.

## Approving without the key

Off by default. With `ja_ohne_taste = true` under `[freigabe]`, a waiting card also accepts "Morph, do it anyway", "Morph, yes, do it" or "Morph, send it" without the push-to-talk key. The wake word and a whole, clear sentence are both needed, said while this card is already on the screen. "Yes" alone is not enough.

- **Never for** deleting, installing, starting programs, terminals, and never for cards from connected chats, swarm helpers, long tasks, workflows or sentences that had to wait. Paying, passwords and card data are blocked anyway.
- **Not while something on the PC could be talking.** Windows tells which program makes sound. Music programs (Spotify, Apple Music, Windows Media Player, foobar2000 and others) are fine, a browser only if all its windows clearly show a music site such as YouTube Music or Spotify. Morph asks Windows for the address and the tabs. If it only gets the title, that is enough for harmless cards, but sending needs the key. A video, a call or a player blocks it, and Morph says so: "Something is playing in Brave. Please hold the key for that." If it cannot tell, it needs the key, too. Its own voice never counts.
- **The risk that remains:** Windows does not hear the room. Someone next to you, a phone, a television, or a song or podcast in a music program that happens to say the wake word and such a sentence could approve a card. A video in a background tab is only noticed if the browser marks the tab as playing. If that matters to you, leave it off.

## Commands in a terminal

For tasks with push-to-talk or typed. With the wake word, in a connected chat and in the mode "always listen", every command waits for your approval.

| Command | What happens |
|---|---|
| only reads, from a short checked list: `git status`, `git log`, `git diff`, `dir`, `ls`, `cd`, `pwd`, `cat` for ordinary files, `--version` and the like | runs without a card |
| one that you said or typed yourself in this task, with all its switches and targets | visible for 1 second, then it runs |
| a list Claude put together | **one card with all commands.** Your yes covers exactly these, in this order, in this terminal, until your next task. If Claude wants something else in between, it asks for that one |
| deletes, overwrites or ends something, uploads or publishes something (`git push`, `npm publish`, `curl` with a file), administrator rights, registry, services, shutting down, running something from the internet or from Downloads, anything that looks like a key or password | **always a card**, also if you said it yourself. It says what is risky; before a `git push` the card lists the commits that go out |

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

- Only you can allow a folder: the first yes needs push-to-talk held or typed, and so does folder mode. After that your question is enough. "Forget the folder" takes it back.
- The folder tool only reads, and only files found inside the folder you named. Links that lead out of it are ignored, and Claude cannot give it a path of its own.
- A path you give must not be a network path (`\\server\share`), a system folder, `AppData` or a hidden folder.
- Files whose names look like passwords or keys are skipped. That goes by the name only: a password inside an ordinary document is read like the rest.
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

## Show me how

- From the first step of the [guide](usage.md#show-me-how) on, every tool that acts on the PC is refused by the program for the whole task, also after Claude has ended the guide. Only you can lift this, with a new task or a clear sentence like "Do it for me".
- To see whether you clicked in the right place, Morph checks 25 times a second whether a mouse button or a key was pressed, only while the guide waits. It works out "inside or outside the mark" and "something was typed". Which keys you press is never kept, logged or sent.
- While a mark is on the screen, it also checks at most ten times a second whether its window moved and whether someone scrolled. There is no hook into mouse or keyboard for this, and nothing runs when no mark is visible.
- For both, Morph asks Windows which keys and mouse buttons are down and keeps only counts, for example that a page key was pressed.
- While the guide waits, the mouse is yours: moving it does not stop Morph.

## What it never does

In any mode, within what Windows reports about the screen:

- pay, buy, order or create accounts; it never presses such buttons,
- type, paste or click into password fields or fields for card or account data (card number, CVC, IBAN ...),
- type card or account numbers, or use saved passwords or cards from the browser,
- look at or operate Windows security prompts and windows of the banks, payment services and password managers on its list. They are black on the screenshots Claude gets.

The list goes by window title and program; addresses are checked when a page is opened and in the address bar. It has Swiss, German, Austrian, British, US and international names, but it cannot know every bank. Add yours to `gesperrte_titel` in `regeln.toml`. The program cannot change that file.

## Payment words

Windows with general payment words in the title ("payment", "checkout", "billing", "bezahlen", "online banking" ...) are blocked too. That also blocks, for example, a mail with the subject "Payment received".

- "Payment-word block off" switches this part off: only with the push-to-talk key, typed, or in the tray menu.
- "Payment-word block on" switches it back on. It is kept as `zahlwoerter` under `[pfoertner]`.
- Banks, payment services, blocked sites, card, account and password fields and buy buttons stay blocked either way. Swarm helpers always block payment words.

## Settings by voice

By default, switching settings (also "Voice off" and "Voice on") and closing windows by voice needs the push-to-talk key (or typing, or the tray menu), so a video cannot reconfigure Morph (`einstellungen_nur_mit_taste = true` under `[freigabe]`). Without the key it asks "Shall I do that?", and a clear spoken "yes" within about 12 seconds is enough ("Yes", "Exactly", "That's what I meant", not "okay" or "right"). Once anything else was said in the room, it takes "Yes, that's what I meant", the wake word or the key. "Morph, yes" counts for up to a minute. That "yes" never counts as the key: if the sentence becomes a task for Claude, every card waits for its own yes and none counts down.

"Always listen", switching to the API, "payment-word block off", "quit everything", starting a long task, "persistent mode on", turning on folder mode, connecting to a chat or talking to it, teaching or forgetting workflows and adding or removing habits never work by the wake word alone, whatever you set, and a spoken "yes" is not enough either: they need the key.

You can also ask for a setting in your own words. Claude then picks one from a fixed list, and the program switches it after the task. If the task came without the key, or the setting lets Morph do more than before (always listening, persistent mode), the program asks you first, and for those two only a yes with push-to-talk held counts. A chat cannot switch anything this way.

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
