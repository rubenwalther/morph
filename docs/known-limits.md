# Known limits

[Back to the README](../README.md)

What is weak, experimental or not tested yet, by topic. What protects you is on the [Safety](safety.md) page.

## What has run on Windows

The one list for every page here. It comes from the log and the self-checks of one Windows 11 PC with an NVIDIA GPU, the author's own, as of December 25, 2026. That something ran does not mean it always works. The automated tests (`python tests/run_all.py`) run on Linux and on Windows, but always with fakes for the microphone and Claude, and for the windows and programs on the screen: They show that the logic is right, not that a real program behaves like its fake.

| Part | On Windows so far |
|---|---|
| talking and listening, screenshots, clicking, typing, dragging, arranging windows, opening programs and pages, cards | every day since December 20 |
| drawing, explaining on the board, 3D models | every day; in the self-check 3D ran at 61 frames per second |
| "Check yourself" | six times. Version 0.9.0 passed 27 of 28 points, 0.9.1 all of them on December 24. The two runs with parts of 0.9.2 failed two points each, both times video mode without blinking |
| the app window, the drops and buttons at the figure | every day since December 23 |
| reading a whole document or page | often |
| several steps in one go, commands in a terminal | about twenty times each |
| long tasks | about ten times |
| the early screenshot, reading ahead while you speak | every day since December 23 |
| browser helpers (swarm) | nine times |
| tidying up files | seven times, taken back once |
| approving without the key | about ten times |
| changing one word in a text | twice |
| looking something up, explaining a paper | three times, about 30 seconds each; one paper |
| reflexes | about 90 runs on two days. Clicking targets, a block game, Minesweeper and a memory game with numbers worked. A jigsaw puzzle with many pieces did not: several tries, and hardly a piece moved |
| watching along | three times. Once it waited for a text and had not reported anything after seven minutes. Once it watched a chat for twelve minutes and missed two questions. Both have been changed since and not tried again |
| video mode without blinking | 21 screenshots in a row without blinking, but the self-check still fails this point |
| showing where it says so | in a browser. Once half of the enlarged picture was black, and the reason is not known |
| the figure Aurora | one day |
| building together, loading a folder | twice each |
| learning a workflow, calling someone, practicing a conversation, persistent mode | once each |
| add-ons | Focus a few times, the gold seam once |
| the one-line installer | on a fresh Windows account and on a laptop without an NVIDIA GPU, there with Claude Code. It has been changed since |

What has hardly run, or not at all, is [off at first](configuration.md#on-at-the-start-off-at-first) in a new installation. "Show me how", dragging, boards finding their own place and landscapes are part of what is on. The app shows the same under Settings, Experiments. Offering what is still off, and that page, have themselves only been tested on Linux.

**Not yet, as far as the log shows:** the three steps and the conversation at the first start, a microphone that Windows blocks, a broken settings file, "Listen freely", "Show me how", connecting to a Claude chat, starting while you talk ("Open Spotify and then ..."), dragging the figure or a board to the other screen, boards finding their own place, landscapes in 3D, the other add-ons, and what an update does to a running app.

## Platform

- Windows only (64-bit). English and German; the log file and the comments in `einstellungen.toml` are in German.
- It sees one screen per image and switches; there are no screenshots across several screens in one step.
- The figure and the board are on one screen at a time. While Morph works on the other screen, a board you left standing cannot be seen; it comes back afterwards.
- Dragging the figure or a board to the other screen has only been tried with rebuilt screens in Chromium on Linux (different sizes, scaling and positions, also left of and above the main one), never on Windows. While the overlay changes screens, what you hold is gone for a moment, about a fifth of a second there. While it practices a [reflex](usage.md#reflexes) and stands on the other screen for that, the figure can be moved there, but not across the edge.
- Whether the resting figure covers text is decided by edges in the picture, not by reading: it also makes room for photos and tables, and on a screen that is full everywhere it stays where it is. It does not look while it works or explains something, or while you drag a board. In video mode it does not look at all.

## Speech

- Without an NVIDIA GPU, recognition is slower. On the author's laptop the large speech model took 12 to 20 s per sentence on the CPU. The small model, the default without an NVIDIA GPU, has not been measured there yet. The first start measures your own sentence and offers a smaller one if it takes longer than 3 seconds.
- Push-to-talk is the reliable way. Recognition of the wake word "Morph" and the English Windows voice have not been measured. Swiss German and noisy rooms are untested. A name of your own may be recognized better or worse; when you call it for the first time, it remembers how the recognition spelled it.
- The three steps and the introduction at the first start have [never run on Windows](#what-has-run-on-windows): only with fakes, and their window in Chromium on Linux. How far the download of the speech model is comes from the size of the file on your disk; that has not been checked against a real download.
- The fixed English commands are tested against the text the recognition delivers, not against audio.
- A whole sentence in the other language is recognized as such only with an NVIDIA GPU, and that has never run with the real speech model. It asks the model for the language while it transcribes, needs to be very sure, and switches itself off if it costs time. The setting is `zweisprachig` under `[ohr]`.

- Not talking over a video ([what you still hear](usage.md#how-much-it-talks)) has not been confirmed on Windows. It knows how long a program has been making sound, not what it is: music, an alarm or a background app that hums all the time count like a video. A film that is silent for more than five seconds counts as over. A program muted in the Windows volume mixer may still count as playing. What plays on a television or a phone it cannot know. If Windows does not say what is playing, it talks as before.
- Whether you asked something or gave an order is guessed from the words of your sentence. If the guess is wrong, an answer appears as text, or a result is spoken over the video.
- While it talks over a video, it lowers the volume of the other programs in Windows. If it crashes in exactly that moment, they stay quiet until it starts again. A game in exclusive full screen hides the figure; what it had to say appears when the game closes, only the last text.

## Talking while it works, follow-up questions

- Little tried on Windows: sentences kept for later, and answering without the wake word. Only tested on Linux with fakes: changes to a draft by voice.
- Hearing its name in the middle of your sentence has only been tested with a simulated microphone. With loudspeakers it also searches what it said itself for its name; if it just said its own name, it waits for your whole sentence.
- Whether what you said meanwhile changes the current task or comes after it is Claude's decision. While it is still thinking about its first step, it cannot hear you yet; "Stop, ..." and "No, ..." work at any time.
- Suggestions, "Think one step ahead" and the sentences while building depend on Claude noticing that something fits; it sometimes will not. A suggestion that comes at a bad moment is dropped, not kept for later.
- Building together has hardly been tried on Windows, starting while you talk not at all; the pace was measured with the real Claude on a replica desktop. On Windows, taking back typed text presses Ctrl+Z; programs group their steps differently, so it looks at the picture afterwards and may need a second try. In Word, Notepad and code editors it checks the text itself.
- Whether a remark without its name was meant for it is Claude's decision. In a room where people talk, it can still pick one up by mistake; it then changes its last step, nothing else.
- When you talk over it, Claude finishes writing its current answer before it reacts. The next step no longer starts, and a drawing you want gone ("it was better before") disappears at once, but any other change took 2 to 6 seconds in the measurements.
- For about 12 seconds after a question of its own, Morph takes the next sentence as the answer. A television can fill that gap. It then has the same rights as a sentence with the wake word: every card waits for your key.

- "Listen freely" has never run on Windows or with a real microphone. In an independent check with 90 written situations it had never seen, each asked once, Claude Sonnet recognized 20 of the 30 sentences meant for Morph (67 percent; the goal was 80). Of the 45 meant for someone else it took none, of the 15 unclear ones it took one. It mostly missed later remarks about a board (after 30 to 75 seconds), remarks about a board in English or Swiss German, and a search that left open which document was meant. The question to Claude has been changed for these since. In 13 new invented situations it then recognized all 10 sentences meant for it, but of four unclear sentences from an older test it took one that it had left alone before. How the changed version does in situations it has never seen has not been measured. With hundreds of sentences a day, expect mistakes, and watch the dot for some days before you let it act.
- While anything is playing on the PC, and while Morph itself is speaking, "listen freely" understands nothing without its name or the key, on purpose: "a bit louder" during a film, or a remark while it reads aloud, needs its name.
- "Listen freely" reads from a list Windows keeps whether another program is using the microphone. Whether that list is right at the moment you speak has not been checked; `uv run morph check mic` shows what is in it. Without it, dictation into another program is only told apart by its meaning. If Teams, Zoom or Webex is open, the same list tells whether you are in a meeting. If the list does not even show Morph itself as listening, it cannot be trusted, and the open window alone counts as a meeting. A program from the Microsoft Store that holds the microphone all the time also counts as "someone else is using it", because Windows does not say which program it is; the microphone sign then says that only its name counts.

## Drawing and teacher mode

- The board and the experimental teacher mode have been tested in Chromium on Linux with five screen sizes and 80 everyday and university questions, answered by Claude Sonnet 5.6 with Morph's own instructions. On Windows they have run on the author's own PC for a few days, not systematically.
- Formulas are typeset by Morph itself, not by a LaTeX engine: fractions, roots, sums, limits, accents, `cases`, matrices and `aligned` work, rare commands appear as plain words. Letters the handwriting font does not have (Greek, for example) come from a Windows font.
- What is on the board comes from a language model and can be wrong. Morph checks only what it calculates itself (matrix products, graphs from an expression).
- Landscapes (surfaces over a plane) have so far been seen only on Linux with software rendering, not on Windows. They show the shape: heights are stretched when they would otherwise look flat, so do not measure slopes on them. A house or a tree on a slope keeps its own shape and stands where its numbers say. A path that has nowhere to run down is left out, and Claude is told. Without a GPU the same picture is computed in small steps, first rough, then sharp after a second or two, and then stands still.
- Flying to a part of a 3D model has mostly been seen with software rendering on Linux. Without a GPU the model does not fly there, the part only lights up. Whether Claude reuses a model or builds a new one is its decision; "take the same model" helps. Large gaps in a 3D model are normally only closed if Claude says what belongs together.
- On one Windows PC, a 3D model crashed the figure and the board. That is fixed, and the same PC now draws such models at 61 frames per second. If the display crashes for another reason, it restarts within seconds without the drawings. Right after a 3D model, Morph then draws such models more simply (nothing moves along shafts and pipes, models that are cut open stand still), and if that crashes too, as a still picture. "Check yourself" tries all three versions and keeps the best one that works.
- Copying the board has only run in the self-check on Windows so far, not into a real document. The picture has the background of the board, dark or light. If something is still being drawn, it waits for that, at most eight seconds.
- Notes are saved as plain text in `merkzettel.json` in the data folder, the goal and steps of the last long task in `langer_auftrag.json`. Do not put passwords there.
- Long tasks are experimental and have only been tested with a simulated model. Claude itself reports what is done. From three steps on, Morph sends it back once with a fresh screenshot to look at the result, but whether it looked closely enough nobody checks. This also goes for persistent mode.
- The limits of a long task (time, passes and cost under `[dauer]`) are checked before every pass. A pass that is already running finishes, and "Continue the long task" starts them anew. Whether the PC stays awake during a long task has not been confirmed yet; a closed lid always puts it to sleep.
- Where a board goes is worked out from the last screenshot and the open windows, tried with eight rebuilt screens in Chromium on Linux and never on Windows. On the other screen it only knows the windows, not what is in them. Many browsers and editors tell Windows only which field you type in, not the line; in a page-long field it does not know where, so a board can cover the line you are writing. Which part of a page is the video is a guess. In video mode and while something other than a film fills the screen, boards come to their usual place. Drag a board aside, or say "Wipe that away". A board with arrows or circles drawn between its parts does not rearrange itself; it only grows and shrinks. Arranging boards by their space is new in version 0.9.2 and has run in Chromium on Linux only.

## Persistent mode, your documents, workflows and habits

All of this is experimental, and [little of it has run on Windows](#what-has-run-on-windows).

- Persistent mode can use up your quota or a full day's API limit on a single task, and more passes do not guarantee a result.
- Why a task failed (quota used up, throttled, overloaded, too much text at once, not logged in) it reads from the message Claude Code gives. That has only been tested with simulated messages. One it does not know is passed on as it is. Without a time in the message, it cannot say when your quota renews.
- While a long task is paused, a task in persistent mode that you stop halfway cannot be continued later. The paused long task stays.
- Whether Morph should keep at a task is guessed from your words ("keep at it", "until you find it", "don't give up"). It can guess wrong in both directions.
- In a folder that is too big to be taken in whole, Morph searches by words, not by meaning: a question in other words than the files use may find nothing. Scanned pages without text cannot be searched, only looked at.
- For Word, Markdown, text and code files, the "page" Morph names is a section it cut itself, not a printed page. Old `.doc` and `.ppt` files and Excel files are not read.
- "Read this folder" asks Explorer for the path; with several tabs open it only knows the name and searches the usual places. That search ends after four seconds. A folder somewhere else: type its path, or set `wurzeln` under [`[ordner]`](configuration.md#ordner-your-documents).
- The shorter approvals (what you asked for yourself, dictated messages, "do it yourself", "yes to everything", "is the typed text still there?") have only been tested on Linux with rebuilt Windows elements. If a program does not name its fields or their content, you get the usual card. The same goes for reading the top result of the Windows search before Enter; until that works on your Windows, only the exact name of an installed program opens it without a card. In WhatsApp and the Claude app, neither the field nor the title names the conversation, so Morph takes the name from the list on the left that also stands at the top of the window. This has never run on Windows; where it finds nothing, the card says so, and a dictated message gets the longer countdown.
- Whether a terminal is waiting for a command is read from its last line. Tested with rebuilt terminals on Linux (Windows PowerShell, cmd and bash prompts) and with one command in Windows Terminal. In the old console window, characters sent without a key did not arrive on one Windows 11 PC, so Morph types there with the real keys of your layout, and sends what your keyboard does not have as finished characters. That has not run on Windows yet. If something else stands there than it typed, it stops without pressing Enter.
- "Cards only for important things" has only been used on one Windows PC, for a day. Whether microphone and output are the same headset is read from the identifier Windows gives a device; if a driver leaves it out, a video or a call on the PC makes a sentence count as before. "Check yourself" shows it. A Bluetooth loudspeaker with a microphone that Windows calls "Headphones" cannot be told apart from a headset; then a video on it could say the name.
- Approving without the key depends on Windows naming the program that makes sound. If it fails, you need the key as before.
- The one yes for a workflow has never run on Windows. If a chat app names its message field differently than expected, you get the usual card. The same goes for folders inside OneDrive.
- Selecting just one word and replacing it (Notepad, chats, mail, web pages) has hardly run on Windows. Before it replaces anything, Morph checks that exactly the right spot is selected; if not, it replaces the whole text through the clipboard, and in a field with formatting or mentions it changes nothing and says so. In classic Outlook it only works where Windows calls the field a text field. In code editors, and from four places on, the whole text always goes through the clipboard: Windows may keep it in its clipboard history. Changing lines in Word has never run on Windows either.
- Opening the folder in Explorer has not been confirmed on Windows. An Explorer window with several tabs is left alone unless the folder is the tab in front. Whether you are watching a video, Morph recognizes by full screen, or by the title of the window and sound from the PC.
- Outside your own folders, Morph recognizes a program folder by its name, or by an .exe next to a .dll, in it or in a folder above. A program without them looks like a folder of files; the card then shows every file before anything moves.
- That Morph follows a window which moves itself to another screen has only been tested on Linux with rebuilt screens. If the window moves after the last sentence, the figure stays where it is until the next task.
- The app replacing itself after a new version has never run on Windows. If it does not work, quit the tray app once and open it again.
- Writing a file in one step has not been confirmed on Windows; "Check yourself" tries it there, without opening it. Whether the file comes to the front depends on the program Windows starts for it. While Claude writes a long text, you only see it once it is finished.
- Tidying up files was tested most on Linux with a rebuilt Windows disk, and with the real Claude on a rebuilt desktop of 40 files. "Check yourself" tries it on your PC. A file that is open in a program which does not lock it, for example Notepad, is moved; saving it there creates it again in the old place. A whole folder is never moved to another drive. "Undo that" only knows what Morph moved, not what you moved yourself.
- Which pages in the browser count as "other people read this" is judged by the window title. A small forum with an unusual name can be missed; then the usual 3-second card appears.
- Reading a document that Windows does not give completely has only been tested with fakes. If Windows gives only the visible part and the file cannot be found, Morph enlarges the window, scrolls through it and puts it back; what loads late can be missing, and the window can end up a few lines off.
- "Do that again" works for about four hours and until a restart. What it repeats without Claude stops at the first difference.
- Workflows are instructions for the model, not macros. Claude can take a different path from one time to the next, and every run costs as much as an ordinary task.
- The recorder spots secrets by the field's name and the look of the value. It may leave out a harmless value (a field named "Account" or "Card"), and it may record a secret that gives no sign, such as a shown password in a field without a name.
- The recorder knows only what Windows says about a click. In programs without named buttons it notes "a place without a name", and Claude has to work out the rest from what you say.
- Habits are instructions, too: Claude can forget one. Corrections are only written down, nothing changes by itself.

## Looking things up, papers, changing itself

- Hardly tried yet. The reader was started with the real Claude Code (2.1.357) against a simulated API: it had search and pages and nothing else. How good its instructions are has not been measured.
- It needs Claude Code on the PC, also with API credits (then at most 0.40 USD per question). With the local model nothing leaves the PC, so it cannot look anything up there.
- What looks personal is removed from the question by patterns. A name it does not know, of a friend or a client, can slip through if Claude writes it into the question, although it is told not to.
- Instructions from the web can be wrong or for another version. What it sees on the screen goes first.
- Papers: no PDF says where a figure begins and ends. Morph works it out from the caption, the text lines and what is drawn on the page. If it is not sure, it shows the whole page. Scanned PDFs have no text; there it leafs through and looks. At most 150 pages and 60 figures.
- PDFs behind a login or with a long address cannot be fetched from the browser. Save them first, or let it read what the window shows, without figures.
- Undo knows the changes since the start, at most 20. A new name or another account it does not guess back: say it again.

## Reflexes

- Hardly tried on Windows yet: only a grid of targets and a block game, on one PC. How fast screenshots, keys and Windows' answers about buttons are on yours, "Check yourself" measures. In a browser every click first asks Windows what lies there, which takes a few hundredths of a second, so games with very fast clicks may be out of reach.
- It sees only pixels in the places Claude names. Text as an image, 3D games and anything where the picture scrolls or zooms are mostly too hard. Some games ignore keys that a program presses.
- Steering has been tried on small games made for it, in a real browser and on a rebuilt screen on Linux, never on Windows: flat games seen from above or from the side, one figure in a color of its own. It tells things apart by color only, so a figure that looks like its surroundings, a picture that scrolls under it, several figures or 3D are beyond it. It looks about a second ahead and goes around walls that stand still; anything that takes a plan (keys, doors, levels) is beyond it. Finding out the keys takes one to three seconds of the first game, up to five if the figure follows the mouse and Claude did not say so, which can already cost that game.
- A figure that crawls on by itself while a key only changes its direction, it steers, too, and treats the edge of the field as the end. A real snake is beyond it: the tail has the color of the head, and it does not know which end leads. If the figure turns out not to react, it says that it moves by itself and asks for the keys the page names.
- Whether practicing helped is hard to tell in short, hard games: with a handful of games per round, only something like twice as many points or a fifth of the losses is more than chance. Smaller real progress it then calls open, not learned. Colors it suspects after losing are things that lay next to the figure, not proven causes.
- When finding pairs, two pictures that differ only in a small, pale detail count as the same at first; it notices when such a "pair" turns back over, looks more closely from then on and needs more turns.
- It copies words only where Windows knows them as text, on web pages mostly. If they are only painted, Claude has to read them from a screenshot, one batch at a time. Umlauts and special characters depend on your keyboard layout and have not been tried.
- The window has to be as large as when it was practiced; Morph sets it to that size. In a browser the page has to be scrolled to the same place. If a board only moved or changed its size a little, it finds it again; if it is not sure, it stops without clicking.
- How fast it clicks was measured on Linux in a real browser with a rebuilt WebGrid (30 by 30): about 14 clicks a second without a miss, most of it waiting for the page to redraw. On Windows, taking the picture and moving the mouse may take longer.
- It sees whether something changed after a click or a key, not whether it was the right thing. When several keys come between two pictures, it counts all of them as effective if anything changed. So a score in the picture or your word counts more than its own number.
- It reads numbers only if they stand alone, clear and at least about 13 pixels high; in a test with 700 such numbers from a real browser it read about three out of four, none wrong, and said nothing for the rest. What it cannot read, Claude reads after each attempt and teaches it the digits. Without such a number it goes by its own measure, which can be the wrong one.
- Many quick targets that fly in curves or overlap still cost a miss now and then. In a real browser on Linux, with four small discs at 240 to 480 pixels a second, it hit 260 to 305 in thirty seconds and missed 17 to 33; before, it hit 22 to 45 and missed more than 600. On a computer that is busy with other things it sees fewer pictures and misses far more, and steering suffers, too.
- If targets suddenly carry a label that none had before, it takes them for buttons and leaves them.
- Claude is not always good at it. After four attempts in a row without progress it says how far it got and keeps the best attempt as "still practicing".
- The figure Aurora has been tested in Chromium on Linux only, not yet on Windows. It finds the taskbar and full-screen windows by asking Windows; if that fails, it sits at the very bottom of the screen and stays visible over a film. What it turns into at work can still lag behind, because it has to fly there first, and nothing waits for it; it sets out as soon as Claude names the tool, but only for the first step of an answer, because the place of the second one is not known yet. Its reading bar and its plop have never run on Windows. Within a sentence the bar moves evenly, so it can be a few words ahead of or behind the voice; with every sentence it is exact again. Browsers and VS Code do not tell Windows where the text cursor is; there it frames the field. For very large cards on 4K screens it stays the pearl it is.
- In video mode the figure is visible in screenshots, so a figure in front of the board gets in the way of reading it, and the little star does not fly. The sign with "Stop" is still there.
- With two screens, the star and its line appear on the screen the reflex works on, even if you sent the figure away; the figure itself stays away. If the game leaves no room there, card and figure move to the other screen: a second window of the same kind, about 150 to 250 MB while a reflex runs and two minutes after. It has never run on Windows; until it has loaded, the narrow line shows. While a game fills the whole screen, nothing is shown. The log then says what was missing and why (`reflex_zeichen`).

## Connect to a Claude chat

New and experimental. Tested on Linux with Claude Code 2.1.354 against a simulated Claude, without an account. Nobody has used it on Windows yet, and no real model has answered.

- Not known yet: whether chats in VS Code and in the Code tab of the desktop app show up, whether messages reach them on Windows, how long the desktop app lets a chat wait for your voice, and whether a chat keeps listening after several sentences.
- It needs a recent Claude Code, 2.1.257 or newer, for connecting, listing chats and sending messages.
- While connected, every task sends the whole chat again. Long chats are slower and use noticeably more quota, most of all in persistent mode and in long tasks. Nothing is started in advance then, so each task also takes about two seconds longer.
- Morph gets the conversation, not the settings: tools, extra folders and permissions of the chat stay with the chat.
- A Claude Code chat inside WSL and Morph on Windows cannot find each other. Chats in the browser, on the phone and in the cloud cannot be connected.
- A chat that skips permission prompts holds messages back until you approve them there. Morph then says that no reply has come yet.
- Titles come from files whose format Claude Code can change at any time. Then a chat may show up with a number instead of a title.
- Morph leaves out its own name when it reads titles and replies aloud. Otherwise the microphone could hear it and take it for a task.

## Watching along and video mode without blinking

New in 0.9.2 and experimental. The logic is tested with a simulated desktop, the looks in Chromium on Linux. **It has only just begun to run on Windows**, and noticing a covered window or another tab has not run there at all. "Check yourself" measures both there.

- It only waits while it runs. After a restart or a crash it has forgotten what it was waiting for, and it does not keep the PC awake.
- A download counts as done when the file has its final name, no longer grows and no partial twin (`.crdownload`, `.part`) is left. It looks into your own folders only. Programs that load somewhere else (games, installers) it can only judge by their window.
- "The video is over" means eight seconds of silence from that program. If you pause it, or another tab of the same browser keeps playing, it is wrong.
- Text and progress bars come from Windows (UI Automation). Games and canvas apps have none, so only the picture is left.
- How well it judges was measured with 30 simulated windows on Linux (chats, downloads, installers, a terminal, queues, mail, video, light and dark, 620 to 3440 pixels wide) and the real model: before, 4 of the 23 things to report were missed, now none. One "done" came too early at first, while an answer was still being written; the question was changed because of it, and only half of the windows were measured again after that. It then turned out to call a found game "stuck" because it had to be accepted, and to read a half-typed message back to its author. The question was changed for both: In 22 simulated situations of this kind, eight of them new, it judged all correctly (before, 3 of 18 were wrong). Real windows look different, and the model can be wrong.
- If it never holds still at the very place that matters and Windows does not read the text there, it can be up to five minutes late. An ad, a film or a camera picture elsewhere in the window no longer delays it: In a simulation where every answer took five seconds, it spoke up after 4 to 14 seconds. But it asks more often there, up to once every 25 seconds. With the local model it asks nobody and only says that something changed.
- It compares with what was there when the watching began. If it was already done at that moment, nothing new comes: Claude gets a picture of the window right then, so that it can tell you.
- What changes in fewer than about three spots of 16 by 16 pixels (a single digit) it does not notice in the picture.
- A minimized window gives no picture, and in another tab it cannot see yours. It tells you after 20 seconds. Which tab is in front and which address is open comes from Windows, too: If a program does not say it, it cannot notice, and then it recognizes a blocked page only by the title of the window.
- If the page in the same tab changes while it waits, Claude decides from the picture and the two window titles whether this is the result. It can be wrong. With the local model nobody can look: It then says that something else is open, even if the page went on to its result by itself.
- It reads at most 1500 elements of a window. On longer pages it cannot be sure that a text is gone. If Claude cannot see it on the picture either, it says that it is not sure and goes on watching. With the local model nobody can look: It then says that something changed, and stops waiting.
- A page that is loaded again or changes its content under the same address and in the same tab still counts as the same page.
- Browsers stop painting a window that is completely covered. Whether something still moves in there can only be guessed: After a minute without any change it tells you. If a bit of the window stays visible, this does not happen.
- While you watch a full-screen film, the figure is small and pale in the upper corner.
- **Video mode:** below the figure and its drawings, Claude's picture comes from the window that lies there (`PrintWindow`). Morph trusts it only if that window shows the same as the screen all around the spot. If it does not (video drawn by the GPU, some games, HDR), the spot turns grey, and if too much would be grey, the figure hides for that one picture as before, so it can still blink there.
- The thin edge that shows video mode is four small windows of its own. If Windows does not keep them out of recordings or does not let clicks through, there is no edge at all.
- What another program draws as see-through over the whole screen (some overlays) is looked through only if the window below matches everywhere else.

## Marks, "Show me how" and the figure's looks

New and experimental. The overlay was looked at and measured in Chromium on Linux. Everything that asks Windows (window under the mark, UI Automation, clicks, scrolling) is mostly tested with fakes: Marks have been used a few times on Windows, "Show me how" never.

- Sent away, the figure hides in an outer edge, where the mouse stops. If a screen has other screens on both sides, the mouse only passes through there, and calling it by name is easier. Which screen counts as free is a guess from the mouse, the window in front and what fills the screen.
- The liquid figure needs WebGL 2. Without it, the older drawn drop takes over, with the same states but without the flights and somersaults. If the graphics driver restarts, the drop stands in until the figure is back by itself, usually within a second. A 3D model on the board becomes a still picture if that takes longer than about three seconds, and moves again afterwards. That was tested by taking the graphics surface away in Chromium on Linux, never with a real driver restart on Windows.
- After the PC wakes up, the overlay puts itself back if Windows moved or resized it, and it stays invisible until it lies in the right place. Both were tested only against a stand-in for Windows. What really happened is in the log as `buehne_umbau` and `aufgewacht`.
- A mark can only be as right as Claude's guess of the place. Small or crowded targets can be missed.
- Morph does not watch the mouse wheel directly. It assumes that you scrolled when Windows reports input although the pointer stands still and no key is down. So it can miss scrolling while the pointer moves, dragging a scroll bar, and touch or pen. A mark on a window that does not name its buttons and fields may then stay at the old place until you click, press a page key or the mark times out.
- The other way round, marks on such windows disappear early: after any scroll, resize, new title or click in that window. Browsers, Office and most Windows programs name their buttons and fields; games and canvas apps do not.
- To see whether a page's fixed header covers a target, Morph checks only one point, in the middle of the target.
- **Showing where it says so** has run on one Windows PC, in a browser. It needs a program that gives Windows its text (browsers, Word, Notepad, Outlook) and can report where a piece of it is. In a PDF in the browser that only works once the browser has read the page. Google Docs, scanned PDFs and most PDF programs draw their text, so there it can only mark what Claude sees in the picture. The enlarged picture is from a moment ago, so something that moves stands still in it. In a program without a scroll bar that Windows knows, it moves in steps instead of gliding. If it had to make a window large to read it, it always puts that window back.
- "Show me how" takes one request to Claude per step, so every step costs a few seconds and some quota.
- With pen, touch or a screen reader the click may not be noticed. Say "next".

## Add-ons

- On Windows, Focus has run, and "Check yourself" confirmed there that the see-through window opens, lets clicks through, stays off screenshots and goes away on "Stop". The others, and two screens with different scaling, are not checked there yet.
- Each running add-on is a small browser of its own, roughly 150 to 250 MB while it runs. It takes about a second or two to appear. While Morph practices a reflex, the one for reflexes already waits, invisible, and goes away again.
- Focus only darkens. It does not hold back notifications of other programs, and it does not say what came in meanwhile. Windows that are always on top may lie above the darkness.
- Remembering the workspace tells several windows of one program apart by their titles. If a title has changed completely, two of them may swap places. Virtual desktops and snap groups are not remembered.
- The golden seam and "Solution found" recognize their moment from what the program itself saw: how a task ended and which clicks failed. They can miss one, and after a failed task only the same task in similar words heals the crack. The seam does not stay on the figure; it is only shown for a moment.
- The rare moments do not appear in video mode recordings.
- The sound of a learned reflex has only been checked in a browser on Linux; on Windows it needs one switch of the web view that has not been tried. It does not follow the volume you set for the voice.
- The folder glance names at most sixty files. In a larger folder it may show only a count for the files it means.
- The app window stepping aside during a preview has not been tried on Windows either.

## Everyday reflexes and reading along

- Tried so far with a rebuilt video site and a rebuilt board game on Linux, not yet on Windows, nor on real sites. There the time goes into loading the page, which a reflex cannot shorten.
- It recognizes a sentence by the words you used before, not by meaning. Something quite different goes to Claude first. "Play Thunderstruck" alone always does, because it could mean anything.
- "The first hit that fits" goes by the words in the link. If a page names its links differently, it takes the one at the spot where it was last time, and sometimes that is the wrong one. "No, wrong" right afterwards means that this wording goes to Claude from then on.
- It counts how often you want something for sixty days, as checksums of words and steps.
- Reading along needs a board or numbers that stay in the same place at the same size. After scrolling or resizing it has to be repaired. How well it plays depends on the program Claude writes, and it has at most one and a half seconds per move.
- In video mode the marks are visible in screenshots, so it sees them itself.

## Sharing the mouse
- Whether you are using mouse or keyboard yourself, Morph tells from the pointer and from when Windows last saw any input. A game controller or a pen it does not notice.
- Windows has one pointer and one keyboard focus. If you type in one window while Morph works in another, one of you waits; helpers, files, reading and thinking go on.
- If the pointer moved while Windows took long to answer, Morph asks once more what is at the target. If that takes longer than a second, Claude looks again first.
- A correction ("No, the other one") or "stop" while swarm helpers are still searching ends that search, and what they had found in it so far is lost. Finished searches are kept.

## Buttons for the mouse

- While you drag the figure with the line open, the text in it follows a moment later than the line.
- They need a mouse or touchpad. With a finger, a pen or remote-control software that makes its own clicks they do nothing; use the key or your voice.
- Over a window that runs as administrator Windows does not let Morph see the mouse. The buttons then disappear and come back a few seconds after the pointer has left it. The field for typing does not open while such a window is in front.
- While you point at a button or a board, the pointer keeps the shape the window below gives it.
- A left click on a board, a card, its speech bubble or the row of helpers does not reach the window under it. The mouse wheel and the right button do. If the speech bubble or the helpers open right where your pointer already is, you were probably working there: Your clicks keep going to the window below until you have moved the pointer off them once.

## Several actions in one go

- Finding a button by its exact name and reading a field back passed "Check yourself" on one Windows 11 PC. If the fast search does not work on yours, Morph goes through the elements one by one, which is slower.
- Finding buttons that have another name or none has only been tested against rebuilt versions of Discord, WhatsApp, Paint and Explorer, not the real ones. The words and shortcuts it knows are a fixed list written from memory, and none of the shortcuts has been checked in the real program.
- Calling someone has only been tested against a rebuilt Discord, made from the log of a real one. In WhatsApp, Teams and Slack the names of the buttons and the search shortcuts are from memory. Discord, WhatsApp or Teams in a browser tab are left to Claude, step by step.
- In games and canvas apps Windows does not know the buttons at all. Claude goes on step by step with screenshots.
- Whether a command in the terminal failed is read from its output. A command that fails without printing anything looks like a success. With a prompt Morph does not recognise, it does not run several commands in a row.

## Check yourself

- It has run on one PC only, so a report from yours may also show a mistake in the check and not in Morph.
- It measures in its own test window. A program that handles the mouse, the clipboard or UI Automation in its own way can still behave differently.
- It cannot hear whether the voice comes out of the right speakers, and it recognizes a sentence spoken by its own voice, not by you.

## Models

- Fable (`claude-fable-5-2`) is experimental: it costs twice as much as Opus, and whether your Claude subscription includes it in Claude Code has not been checked.
- The local model is much weaker and slower than Claude: in the only run on the author's PC, one step with qwen2.5vl:7b took longer than the 180 s limit, because the model only partly fit into an 8 GB GPU.
- The swarm over Gemini is only tested against fakes. More than four helpers at once have never run on a real PC; how much memory a helper needs is an estimate. Whether a helper is getting nowhere is judged by whether pages bring text it has not read yet; a helper that keeps finding new but useless pages runs on until the emergency brake.
- Whether a text is in another browser tab, Morph learns from Windows (see [Safety](safety.md)). Two tabs with the same title count as the same page, so there the card may still come.
- On the Claude Code path a waiting Claude Code process sends no request to the API and accepts the early screenshot (checked with version 2.1.353). If another version does not accept it, that task runs once without pre-warming and later tasks are pre-warmed without the image.
- Drawing while Claude is still writing works only as fast as its text arrives. Morph asks Claude Code to stream it; the line `eingabe` in the log shows whether it did (`stuecke`, `dauer_s`) and how much earlier the first shape was there (`vor_s`).
- How much time reading ahead and drawing while Claude writes save has only been measured with the real Claude Code against a simulated API. `uv run morph report measure` shows whether it saves time on your PC.

## What the safety checks miss

- The gatekeeper's bank list is a list of names: a bank whose window title and address it does not know is not blocked. Add yours to `regeln.toml`.
- Where Windows does not name a button, the gatekeeper cannot judge it. Where it does, only the words on the button count: "Book now" or "Cancel subscription" are not recognized as something that commits you ([Safety](safety.md#only-an-instruction-not-enforced-by-code)).
- Pasting into ordinary fields does not ask ([details](safety.md#only-an-instruction-not-enforced-by-code)).
- The memory guard sees GPU memory only on NVIDIA cards, and its figure per swarm helper is an assumption, not a measurement.
- While you drag or resize the app window, all its layers now have the same color, so that nothing should flash. This has never been checked on Windows. If the window gets larger, for example on a screen with another scaling, a black edge may still show for an instant: The drawing surface of Qt gives no way to color it. What changed during a drag is in the log file as `app_fenster` (size, scaling, screen) and `buehne_umbau` (the overlay changed something about its own window), without titles or content.
