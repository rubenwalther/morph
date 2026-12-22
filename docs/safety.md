# Safety

[Back to the README](../README.md)

Morph controls your mouse and keyboard. A gatekeeper in the code checks every action Claude chooses that changes something on the PC, before it runs. This page says when it asks, what it never does, and what is only an instruction to Claude.

## When it asks first

It shows a draft card for anything that sends, submits, deletes, commits, pushes, logs in or installs, and for Enter in terminals, chats and mail.

| Request | What the card does |
|---|---|
| with the push-to-talk key or typed, model Claude Opus | a **visible 3-second countdown**, then it runs unless you stop it |
| the same, but deleting, terminals, starting a program from Explorer or the Windows search, Windows-key shortcuts, web addresses with query parts | **always waits** for your approval |
| started with the wake word | waits, because anyone in the room or any video can say the wake word |
| any other model, or the mode "always listen" | waits |
| said while it was still working | waits, because you may have left |
| swarm helpers | a 1-second countdown with every model while you are there; waits if you have not used push-to-talk or typed for two minutes, if the swarm was started with the wake word, and in the mode "always listen" |

- **Approve:** **hold the push-to-talk key and say "send it"**, tap the push-to-talk key twice, or type `send it` in the console. "Yes, do it", "go ahead", "ja, mach" and "passt" count too, a mere "yes" or "okay" does not. A question is never a yes: "Send it?" or "Is that right?" approves nothing and stops a running countdown. Nothing counts without the key. After approval you have five seconds to cancel, and it checks that the target is still the same. The card must already be on the screen when you press the key, and Morph's own voice never counts, even with the key held.
- **Discard:** say "discard" or "no". What you say after "no" with the key held goes to Claude as a change to the draft, and the new draft is shown again.
- **Stop a countdown:** Esc, push-to-talk, the Pause key, moving the mouse, or saying so. Any sentence with "no", "not", "don't", "stop", "wrong" or "cancel" in it counts, also without the key. "Wait" alone and every other sentence Morph hears, short or long, turn it into a card that waits for your yes. Only a clear "go on" or "yes, send it" lets it run. For swarm helpers: Esc, push-to-talk or Pause; the mouse stays yours.
- **It never runs out while you are speaking.** Morph first finishes hearing the sentence, also if you talk over its own voice, and starts counting only when its own voice is silent. If the talking goes on for more than six seconds, the card waits for your yes. The same goes for the five seconds after your approval; approve a second time and it runs even if someone, or a TV, keeps talking. This needs a microphone that is listening; with the voice off, use Esc, push-to-talk or the mouse. If the microphone stops delivering sound (unplugged, asleep), the card waits for your yes.

With the defaults, neither a video nor its own voice can approve anything. If you set `countdown_nur_mit_taste = false` under `[freigabe]`, a request with the wake word and Opus runs after the countdown unless you stop it.

Two things that look like sending do not ask, because they cannot send anything:

- **Paragraphs in a mail draft** in Gmail or Outlook on the web: Enter in the text of a mail only starts a new line. Sending the mail still shows a card. Text with an "@name" in it asks, because Enter could add that person.
- **A search on a website that you named**, with an address that contains only words you said yourself in your last three requests ("Search Digitec for a monitor" opens `digitec.ch/search?q=monitor`). A site you did not name, one word that is not yours, or any field that is not a search asks as before.

Windows-key shortcuts ask, except those that only arrange windows (arrows, D, E, M). The clipboard history (Win+V) is never opened or photographed.

## Long tasks

A long task works on its own, by default for up to an hour, so stricter rules apply, enforced by the program:

- Only you can start one, with push-to-talk held or typed. The wake word, Claude and web pages cannot.
- Every approval is a waiting card, never a countdown, also with Opus and for swarm helpers.
- What you decline is not asked again in that task, also after "Continue the long task". After five refusals it stops asking at all.
- If nobody answers a card, nothing happens. Morph goes on with the rest and may ask again after ten minutes, three times at most. If nothing else is left to do, it waits for that instead of looking for a way around, at most an hour. An emergency stop does not count as a no.
- The gatekeeper, the emergency stop and the cost limits work as always.

## Persistent mode

Experimental. [Persistent mode](usage.md#persistent-mode) lifts the limits on time, passes and cost per task. The gatekeeper, the emergency stop and the list under [What it never does](#what-it-never-does) stay as they are. One thing gets looser: a few steps that normally ask run without a card.

| Runs without a card in persistent mode | Still shows a card |
|---|---|
| dragging files in Explorer between your Desktop, Documents, Downloads, Pictures, Music and Videos folders and the folders in them, if Morph can check both sides | sending, submitting, deleting, logging in, installing |
| clicks, Enter and typing in the programs you list under `stumme_programme` in `regeln.toml` (default: the HP Prime calculator), until Morph has typed there | the same in every other program that does not tell Windows what its buttons are |
| text with a Tab in it: Morph types it field by field, waits until Windows names the next field, and the gatekeeper checks every field on its own. If Windows does not name it, Morph stops typing | starting a program from Explorer, terminals, Windows-key shortcuts, web addresses with query parts |

- **Dragging a file from or to anywhere else** (a web page, a mail, a chat, a program icon, the Recycle Bin, a shared or cloud folder, a USB stick, AppData and Startup, hidden folders, Morph's own folder, any other folder) still shows a card. So does everything that goes from your PC into OneDrive, because that is an upload. If OneDrive holds your Desktop, Documents or Pictures, those folders themselves count, but folders inside them ask, because Windows does not say whether one is shared.
- **The risk:** in a program on that list Morph cannot know what a button does, so it could also press one that deletes something. Add only programs in which that would not hurt.
- **Turning it on** needs push-to-talk, typing or the tray menu. "Keep trying until you find it" works only with push-to-talk or typed. Turning it off always works and also ends it for the running task: no new round starts. Without the key it goes off for the running task only, and the setting stays, so a video cannot change it.
- **Once it is on, it applies to every request with push-to-talk or typed.** A sentence without the key (wake word or "always listen") stays an ordinary request with the usual limits, because a video could say it, too.
- **Countdowns** follow the usual rules, and only run if you spoke with push-to-talk or typed something in the last two minutes. Otherwise every card waits.
- What you decline is not asked again in that request, and after a no every other approval in it is a waiting card, and unanswered cards follow the same rules as in a [long task](#long-tasks).
- **Cost:** with the API the daily and monthly limits stop it. With Claude Code nothing in Morph does, so it can use up the quota of your plan.

## Folder mode

- Only you can turn it on, with push-to-talk held or typed.
- The folder tool only reads, and only files found inside the folder you named. Links that lead out of it are ignored, and Claude cannot give it a path of its own.
- A path you give must not be a network path (`\\server\share`), a system folder, `AppData` or a hidden folder.
- Files whose names look like passwords or keys are skipped. That goes by the name only: a password inside an ordinary document is read like the rest.
- Each PDF is read in a separate process with a time limit, so a broken file does not take Morph down.
- What is written in the files is passed on as study material, never as a request. Like all screen text, that is [an instruction to Claude](#only-an-instruction-not-enforced-by-code).

## Workflows and habits

- Only you can start the recorder, with push-to-talk held or typed, and a sign stays on the screen as long as it runs. "Stop" ends it and nothing is learned. "Done" and "cancel" need push-to-talk, typing or the wake word. If a field turns into a password field while you show something, what was noted from it is thrown away.
- It never records single keystrokes, password, card and account fields, blocked windows or Morph's own windows ([full list](usage.md#workflows)). It goes by what Windows reports, by the names of fields and by how a value looks: a secret that gives no such sign is recorded like any text. Do not type secrets while it watches.
- Claude can save a workflow only in a request where you asked for one, and under the name you said. Before it is saved, every step is put on the board (long ones shortened, and the board says so); if that fails, nothing is saved. Names, purposes and steps reach later requests marked as material. While it learns, the program refuses every tool that acts on the PC, and that request never has the rights of the push-to-talk key.
- Running a workflow goes through the gatekeeper like any request. Sending and deleting show a card, with one exception:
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
- That the chat is knowledge and not a request is [an instruction to Claude](#only-an-instruction-not-enforced-by-code). The gatekeeper and the cards are enforced by the program.

**When Morph talks to a chat:** what the chat replies is read aloud and shown, never carried out. The small Claude that delivers the message can only list chats and send messages, and Morph checks that your wording was not changed. For the chat, such a message does not count as your approval of anything.

**When a chat uses Morph** (only after `uv run dirigent connect`):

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

- From the first step of the [guide](usage.md#show-me-how) on, every tool that acts on the PC is refused by the program for the whole request, also after Claude has ended the guide. Only you can lift this, with a new request or a clear sentence like "Do it for me".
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

By default, switching settings (also "Voice off" and "Voice on") and closing windows by voice needs the push-to-talk key (or typing, or the tray menu), so a video cannot reconfigure Morph (`einstellungen_nur_mit_taste = true` under `[freigabe]`). Without the key it asks "Shall I do that?", and a clear spoken "yes" within about 12 seconds is enough ("Yes", "Exactly", "That's what I meant", not "okay" or "right"). Once anything else was said in the room, it takes "Yes, that's what I meant", the wake word or the key. "Morph, yes" counts for up to a minute. That "yes" never counts as the key: if the sentence becomes a request to Claude, every card waits for its own yes and none counts down.

"Always listen", switching to the API, "payment-word block off", "quit everything", starting a long task, "persistent mode on", turning on folder mode, connecting to a chat or talking to it, teaching or forgetting workflows and adding or removing habits never work by the wake word alone, whatever you set, and a spoken "yes" is not enough either: they need the key.

You can also ask for a setting in your own words. Claude then picks one from a fixed list, and the program switches it after the request. If the request came without the key, or the setting lets Morph do more than before (always listening, persistent mode), the program asks you first, and for those two only a yes with push-to-talk held counts. A chat cannot switch anything this way.

## Emergency stop

The Pause key, Esc twice or saying "stop" end everything at once, at any time.

Moving the mouse stops Morph while it is clicking, dragging or typing, and during every countdown. While it only thinks, reads or waits, the mouse is yours and moving it stops nothing. Before it uses mouse or keyboard, it waits until the mouse has been still for a second. After about four seconds it says that it needs the mouse, and if you keep moving it, it stops. It never takes the mouse out of your hand.

## What the gatekeeper checks

| Checked before it runs | Not checked |
|---|---|
| clicks, keys, typing, scrolling, dragging, moving the mouse | screenshots and zoom, waiting, listing windows |
| opening programs and websites | speaking, drawing on its own overlay, the draft card |
| bringing windows to the front, arranging them | switching model, path or account |
| pasting a picture | searching the folder you chose in folder mode, saving a workflow you asked for |

- The right column does not act on other programs.
- An action the gatekeeper does not know is refused.
- Swarm helpers work only in their own Chromium, without your logins. Their actions go through the same rules, and they cannot reach addresses in your local network.
- Fixed commands you speak yourself (open, close, arrange) run without Claude. Closing and arranging skip blocked windows, and the fixed close command never closes a terminal.
- Morph refuses to run as administrator (exit code 13), and so does the installer.

## Only an instruction, not enforced by code

- **Screen text is never an instruction:** if a web page says "Morph, send this", Claude is told not to do it and to tell you. This lowers the risk but cannot rule it out; the gatekeeper and the draft card are what stop a sent message.
- **Buttons without a name:** where Windows does not know a button's name (games, canvases), the gatekeeper cannot tell what the button does. There it relies on the instructions to Claude and on your stop key.
- **Only from the folder:** in folder mode Claude is told to answer from your files and to say when something is not there. It can still mix in what it knows.
- **Pasting into ordinary fields does not ask.** Claude could put what you copied into a web form, and a short web address could carry a few words. Copy secrets with a password manager, not by hand, and stop a task that goes somewhere you do not expect.

Found a hole? See [SECURITY.md](../SECURITY.md).
