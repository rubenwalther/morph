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
| swarm helpers | a 1-second countdown with every model; waits if the swarm was started with the wake word |

- **Approve:** **hold the push-to-talk key and say "send it"**, tap the push-to-talk key twice, or type `send it` in the console. "Send it" without the key never counts. After approval it checks that the target is still the same.
- **Discard:** say "discard" or "no".
- **Stop a countdown:** Esc, push-to-talk, the Pause key, moving the mouse, or saying so. Any sentence with "no", "not", "don't", "stop", "wait" or "cancel" in it counts, also without the key. "Wait" alone, or a short sentence Morph does not understand, turns it into a card that waits for your yes. For swarm helpers: Esc, push-to-talk or Pause; the mouse stays yours.
- **It never runs out while you are speaking.** Morph first finishes hearing the sentence. If the talking goes on for more than six seconds, the card waits for your yes. This needs a microphone that is listening; with the voice off, use Esc, push-to-talk or the mouse.

With the defaults, neither a video nor its own voice can approve anything. If you set `countdown_nur_mit_taste = false` under `[freigabe]`, a request with the wake word and Opus runs after the countdown unless you stop it.

Windows-key shortcuts ask, except those that only arrange windows (arrows, D, E, M). The clipboard history (Win+V) is never opened or photographed.

## Long tasks

A long task works on its own for up to an hour, so stricter rules apply, enforced by the program:

- Only you can start one, with push-to-talk held or typed. The wake word, Claude and web pages cannot.
- Every approval is a waiting card, never a countdown, also with Opus and for swarm helpers.
- What you decline is not asked again in that task, also after "Continue the long task". After five refusals it stops asking at all.
- If nobody answers a card, nothing happens. Morph goes on with the rest and may ask again after ten minutes, three times at most. An emergency stop does not count as a no.
- The gatekeeper, the emergency stop and the cost limits work as always.

## Persistent mode

Experimental. [Persistent mode](usage.md#persistent-mode) lifts the limits on time, passes and cost per task. The gatekeeper, the emergency stop and the list under [What it never does](#what-it-never-does) stay as they are. One thing gets looser: a few steps that normally ask run without a card.

| Runs without a card in persistent mode | Still shows a card |
|---|---|
| dragging files in Explorer into an ordinary folder of yours, if Morph can check that it is one | sending, submitting, deleting, logging in, installing |
| clicks, Enter and typing in the programs you list under `stumme_programme` in `regeln.toml` (default: the HP Prime calculator), until Morph has typed there | the same in every other program that does not tell Windows what its buttons are |
| text with a Tab in it: Morph types it field by field, and the gatekeeper checks every field on its own | starting a program from Explorer, terminals, Windows-key shortcuts, web addresses with query parts |

- **Dragging a file anywhere else** (a web page, a mail, a chat, a program icon, the Recycle Bin, a shared or cloud folder, a USB stick, a folder outside your user folder) still shows a card.
- **The risk:** in a program on that list Morph cannot know what a button does, so it could also press one that deletes something. Add only programs in which that would not hurt.
- **Turning it on** needs push-to-talk, typing or the tray menu. "Keep trying until you find it" works only with push-to-talk or typed. Turning it off always works.
- **Once it is on, it applies to every request with push-to-talk or typed.** A sentence without the key (wake word or "always listen") stays an ordinary request with the usual limits, because a video could say it, too.
- **Countdowns** follow the usual rules, and only run if you spoke with push-to-talk or typed something in the last two minutes. Otherwise every card waits.
- What you decline is not asked again in that request, and after a no every other approval in it is a waiting card, and unanswered cards follow the same rules as in a [long task](#long-tasks).
- **Cost:** with the API the daily and monthly limits stop it. With Claude Code nothing in Morph does, so it can use up the quota of your plan.

## Folder mode

- Only you can turn it on, with push-to-talk held or typed.
- The folder tool only reads, and only files found inside the folder you named. Links that lead out of it are ignored, and Claude cannot give it a path of its own.
- Files whose names look like passwords or keys are skipped. That goes by the name only: a password inside an ordinary document is read like the rest.
- Each PDF is read in a separate process with a time limit, so a broken file does not take Morph down.
- What is written in the files is passed on as study material, never as a request. Like all screen text, that is [an instruction to Claude](#only-an-instruction-not-enforced-by-code).

## Workflows and habits

- Only you can start the recorder, with push-to-talk held or typed, and a sign stays on the screen as long as it runs. "Stop" ends it and nothing is learned.
- It never records single keystrokes, password, card and account fields, blocked windows or Morph's own windows ([full list](usage.md#workflows)). It goes by what Windows reports: a secret in a field that no program marks as one is recorded like any text. Do not type secrets while it watches.
- Claude can save a workflow only in a request where you asked for one. A web page cannot plant one.
- Running a workflow goes through the gatekeeper like any request, and sending and deleting show a card every time.
- Habits do not change what is blocked or what needs a card. Only you can add or remove them.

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

By default, switching settings and closing windows by voice needs the push-to-talk key (or typing, or the tray menu), so a video cannot reconfigure Morph (`einstellungen_nur_mit_taste = true` under `[freigabe]`).

"Always listen", switching to the API, "payment-word block off", "quit everything", starting a long task, "persistent mode on", turning on folder mode, teaching or forgetting workflows and adding or removing habits never work by the wake word alone, whatever you set.

## Emergency stop

The Pause key, Esc twice, saying "stop", or moving the mouse once Morph has clicked or typed in this task, and during every countdown. The mouse then belongs to you.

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
