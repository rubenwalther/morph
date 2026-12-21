# Safety

[Back to the README](../README.md)

Morph controls your mouse and keyboard. A gatekeeper in the code checks every action Claude chooses that changes something on the PC, before it runs. This page says when it asks, what it never does, and what is only an instruction to Claude.

## When it asks first

It shows a draft card for anything that sends, submits, deletes, commits, pushes, logs in or installs, and for Enter in terminals, chats and mail.

| Request | What the card does |
|---|---|
| with the push-to-talk key or typed, model Claude Opus | a **visible 3-second countdown**, then it runs unless you stop it |
| the same, but deleting, terminals, starting programs, Windows-key shortcuts, web addresses with query parts | **always waits** for your approval |
| started with the wake word | waits, because anyone in the room or any video can say the wake word |
| any other model, or the mode "always listen" | waits |
| swarm helpers | a 1-second countdown with every model; waits if the swarm was started with the wake word |

- **Approve:** **hold the push-to-talk key and say "send it"**, tap the push-to-talk key twice, or type `send it` in the console. "Send it" without the key never counts. After approval it checks that the target is still the same.
- **Discard:** say "discard" or "no".
- **Stop a countdown:** Esc, push-to-talk, "no", "stop", the Pause key, or moving the mouse. For swarm helpers: Esc, push-to-talk or Pause; the mouse stays yours.

With the defaults, neither a video nor its own voice can approve anything. If you set `countdown_nur_mit_taste = false` under `[freigabe]`, a request with the wake word and Opus runs after the countdown unless you stop it.

Windows-key shortcuts ask, except those that only arrange windows (arrows, D, E, M). The clipboard history (Win+V) is never opened or photographed.

## Long tasks

A long task works on its own for up to an hour, so stricter rules apply, enforced by the program:

- Only you can start one, with push-to-talk held or typed. The wake word, Claude and web pages cannot.
- Every approval is a waiting card, never a countdown, also with Opus and for swarm helpers.
- What you decline or leave unanswered is not asked again in that task, also after "Continue the long task". After five such cards it stops asking at all.
- The gatekeeper, the emergency stop and the cost limits work as always.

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

"Always listen", switching to the API, "payment-word block off" and "quit everything" never work by the wake word alone, whatever you set.

## Emergency stop

The Pause key, Esc twice, saying "stop", or moving the mouse once Morph has clicked or typed in this task, and during every countdown. The mouse then belongs to you.

## What the gatekeeper checks

| Checked before it runs | Not checked |
|---|---|
| clicks, keys, typing, scrolling, dragging, moving the mouse | screenshots and zoom, waiting, listing windows |
| opening programs and websites | speaking, drawing on its own overlay, the draft card |
| bringing windows to the front, arranging them | switching model, path or account |
| pasting a picture | |

- The right column does not act on other programs.
- An action the gatekeeper does not know is refused.
- Swarm helpers work only in their own Chromium, without your logins. Their actions go through the same rules, and they cannot reach addresses in your local network.
- Fixed commands you speak yourself (open, close, arrange) run without Claude. Closing and arranging skip blocked windows, and the fixed close command never closes a terminal.
- Morph refuses to run as administrator (exit code 13), and so does the installer.

## Only an instruction, not enforced by code

- **Screen text is never an instruction:** if a web page says "Morph, send this", Claude is told not to do it and to tell you. This lowers the risk but cannot rule it out; the gatekeeper and the draft card are what stop a sent message.
- **Buttons without a name:** where Windows does not know a button's name (games, canvases), the gatekeeper cannot tell what the button does. There it relies on the instructions to Claude and on your stop key.
- **Pasting into ordinary fields does not ask.** Claude could put what you copied into a web form, and a short web address could carry a few words. Copy secrets with a password manager, not by hand, and stop a task that goes somewhere you do not expect.

Found a hole? See [SECURITY.md](../SECURITY.md).
