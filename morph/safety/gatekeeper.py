"""The gatekeeper decides before every action: allowed, ask first, or forbidden.

Pure logic without Windows, so it can be tested anywhere. The model only suggests, the decision is
made here. In doubt the user is asked. One limit remains: if a program does not tell Windows what a
button is called (games, drawing surfaces), the gatekeeper cannot recognise it. There it depends on
the instructions to the model and on the user's stop key.

Every action that changes something on the PC comes here: clicks, keys, typing, scrolling, dragging,
moving the mouse, opening programs and pages, bringing up and arranging windows, pasting pictures.
An action it does not know is forbidden.

From top to bottom: the lists and patterns; Target (what Windows says about a place) and Verdict;
what kind of field or page it is; Morph's own rules; then check, the only way in, and one function
per kind of action: keys, clicks, files, commands, calls, programs, addresses, typing, buttons.
"""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field, replace
from urllib.parse import SplitResult, parse_qsl, unquote, urlsplit

from ..common.configuration import PACKAGE, ROOT, Rules

ALLOWED, ASK, FORBIDDEN = "erlaubt", "fragen", "verboten"
CLICKS = {
    "left_click",
    "right_click",
    "middle_click",
    "double_click",
    "triple_click",
    "left_click_drag",
    "klick_element",
}
BUTTON_LIKE = {
    "",
    "button",
    "splitbutton",
    "menuitem",
    "hyperlink",
    "checkbox",
    "listitem",
    "tabitem",
    "image",
    "custom",
    "group",
    "text",
    "dataitem",
    "treeitem",
    "pane",
}
RUNNABLE = re.compile(r"\.(exe|bat|cmd|ps1|msi|vbs|js|lnk|reg|scr|com|jar|py)\b", re.I)
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b")
CARD_DIGITS = re.compile(r"(?:\d[ -]?){13,19}")
# The same numbers spread over several lines: a single-line field drops pasted line breaks, and then
# they would stand there in full
DIGIT_RUN = re.compile(r"\d(?:[ \r\n-]*\d)+")
IBAN_ACROSS_LINES = re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?:[ \r\n]*\d){11,26}(?!\d)")
# Keys as sets of key codes, so spelling and order do not matter ("windows+r" is "r+super")
TAB, ENTER, ESC, SPACE, SHIFT, CTRL, ALT, SUPER, DEL, F4, INS, UP, DOWN = (
    9,
    13,
    27,
    32,
    16,
    17,
    18,
    91,
    46,
    115,
    45,
    38,
    40,
)
HARMLESS_KEYS = {frozenset({TAB}), frozenset({ESC}), frozenset({SHIFT, TAB})}
# moving something there means sharing it
SHARED = re.compile(
    r"\\\\|netzwerk|network|freigabe|geteilt|shared|onedrive|dropbox|google drive|meine ablage|"
    r"my drive|icloud|sharepoint|polybox|nextcloud|owncloud|switchdrive|pcloud|syncthing|megasync|"
    r"proton drive",
    re.I,
)
# Only between these folders does Morph move files without a card in persistent mode. OneDrive names
# them in the language of Windows
USER_FOLDERS = frozenset(
    {
        "desktop",
        "dokumente",
        "documents",
        "downloads",
        "bilder",
        "pictures",
        "musik",
        "music",
        "videos",
    }
)
RECYCLE_BIN = re.compile(r"papierkorb|recycle|trash|gelöscht|geloescht|deleted", re.I)
ASK_SHORTCUTS = {
    frozenset({SUPER, 82}): "Ausführen-Fenster",
    frozenset({SUPER, 88}): "Systemmenü",
    frozenset({SUPER, 76}): "Sperren",
    frozenset({CTRL, SHIFT, ESC}): "Task-Manager",
    frozenset({CTRL, ESC}): "Startmenü",
    frozenset({CTRL, ALT, DEL}): "Sicherheitsmenü",
    frozenset({SUPER}): "Startmenü",
}
# Windows key: only what arranges or shows windows goes without asking (arrows, D, E, M)
FREE_WITH_SUPER = {37, 38, 39, 40, 68, 69, 77}
START_FIELD = ("suche von windows", "edit", "")  # see field_id
# These only open something to look at: the start menu and its search (Enter there is checked by
# _check_start_search), settings, quick settings, notifications, task view, snipping, task manager.
# Only as the last key: whatever followed in the same sequence would already hit the other window,
# and nobody has looked at that one yet
OPENS_START = frozenset(
    {frozenset({SUPER}), frozenset({CTRL, ESC}), frozenset({SUPER, 83}), frozenset({SUPER, 81})}
)
ONLY_SHOWS = OPENS_START | {
    frozenset({SUPER, 73}),
    frozenset({SUPER, 65}),
    frozenset({SUPER, 78}),
    frozenset({SUPER, TAB}),
    frozenset({SUPER, SHIFT, 83}),
    frozenset({CTRL, SHIFT, ESC}),
}
# The clipboard history (Win+V) shows everything the user has copied, passwords included: never open
# it
CLIPBOARD_HISTORY = frozenset({SUPER, 86})
PASTE_KEYS = {frozenset({CTRL, 86}), frozenset({SHIFT, INS}), frozenset({CTRL, SHIFT, 86})}
TERMINALS = {
    "windowsterminal.exe",
    "powershell.exe",
    "pwsh.exe",
    "cmd.exe",
    "conhost.exe",
    "openconsole.exe",
    "wezterm-gui.exe",
    "alacritty.exe",
    "mintty.exe",
    "wt.exe",
    "wsl.exe",
    "bash.exe",
    "ubuntu.exe",
    "debian.exe",
    "git-bash.exe",
    "putty.exe",
    "kitty.exe",
    "hyper.exe",
    "tabby.exe",
    "warp.exe",
    "powershell_ise.exe",
    "conemu.exe",
    "conemu64.exe",
    "conemuc64.exe",
    "cmder.exe",
    "mobaxterm.exe",
    "termius.exe",
    "ghostty.exe",
    "rio.exe",
    "securecrt.exe",
    "xshell.exe",
}
# Opened by name, these are treated like a terminal: whatever is entered there runs something
TERMINAL_NAME = re.compile(
    r"(?<![a-z])(?:power\s?shell\w*|pwsh|cmd|command prompt|eingabeaufforderung|"
    r"(?:windows\s?)?terminal|wt|wsl|(?:git\s?)?bash|"
    r"ubuntu|debian|putty|regedit|registrierungs-?editor|registry editor|mintty|alacritty|wezterm|"
    r"(?:anaconda|developer) prompt)(?![a-z])"
)
# Always blocked, even with an older regeln.toml (install.ps1 never replaces it): the clipboard
# history
ALWAYS_BLOCKED = frozenset({"textinputhost.exe"})
BROWSER_ALT = frozenset({68, 69, 70})  # Alt+D, E and F belong to the browser: address bar and menu
# The Windows search: Enter starts what it found
START_SEARCH = frozenset(
    {"searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "searchapp.exe"}
)
# Here Enter is only a new paragraph, whatever the document is called
WRITING_APPS = frozenset(
    {
        "notepad.exe",
        "notepad++.exe",
        "wordpad.exe",
        "winword.exe",
        "onenote.exe",
        "soffice.bin",
        "obsidian.exe",
    }
)
# here "format" means fonts, cells and indents, never a drive
DOCUMENT_APPS = WRITING_APPS | {"excel.exe", "powerpnt.exe", "code.exe", "cursor.exe"}
DOTTED_NAME = re.compile(r"(?<![\w.])[\w-]+(?:\.[\w-]+)*\.[a-z]\w{0,4}(?![\w.])")
MAIL_APPS = {"outlook.exe", "olk.exe", "thunderbird.exe", "hxoutlook.exe", "hxmail.exe"}
MAIL_TITLE = re.compile(
    r"(?<!\w)(?:gmail|outlook|posteingang|inbox|(?:e-?)?mail|proton mail|webmail)(?!\w)"
)
# Chats in which Shift+Enter surely only makes a new line: as a program, or in the browser by the
# title of the page or the name of the field
CHAT_APPS = frozenset(
    {
        "slack.exe",
        "discord.exe",
        "whatsapp.exe",
        "whatsapp.root.exe",
        "whatsappdesktop.exe",
        "telegram.exe",
        "ms-teams.exe",
        "teams.exe",
        "signal.exe",
        "claude.exe",
        "chatgpt.exe",
        "messenger.exe",
        "instagram.exe",
        "zoom.exe",
        "webex.exe",
        "skype.exe",
        "element.exe",
        "threema.exe",
    }
)
CHAT_TITLE = re.compile(
    r"(?:^|[-\u2013\u2014|·] |\) )(?:slack|discord|whatsapp(?: web| business)?|claude|chatgpt|"
    r"(?:google )?gemini|(?:microsoft )?copilot|microsoft teams|messenger|"
    r"telegram(?: web)?)(?= [-\u2013\u2014|·]|$)"
)
# Pages where what is written goes to other people, even if Windows names neither field nor button.
# Only their name as a piece of its own at the start or end of the title counts ("Instagram \u2022
# Direct", "(3) Messages | LinkedIn", "Home / X"), never in the middle of a sentence ("Instagram
# explained - YouTube")
SOCIAL_SITE = re.compile(
    r"(?:instagram|facebook|linkedin|xing|reddit|mastodon|bluesky|tiktok|snapchat|twitter|"
    r"pinterest|tumblr|quora|gutefrage|stack overflow|nextdoor|disqus|messenger)(?:\.\w+)?"
)
FORUM = re.compile(
    r"(?:^|: |\s)r/\w+| on reddit\b|\w*forum\b|\bforen\b|\b(?:community|message ?board|"
    r"diskussionen|discussions)\b|\b(?:issue|pull request|discussion) #?\d+"
)
NOT_A_FORUM = re.compile(
    r"wikipedia|youtube|google[ -]suche|google search|bing|duckduckgo|(?:google )?(?:docs|maps|"
    r"drive)|netflix|spotify"
)
AI_APPS = frozenset({"claude.exe", "chatgpt.exe"})
# a frame with another program inside, often a chat
HOST_APPS = frozenset({"applicationframehost.exe", "msedgewebview2.exe"})
# in an unknown program perhaps a terminal, where pasting runs something too
COMMAND_FIELD = re.compile(r"befehl|command|konsole|console|shell|eingabeaufforderung")
# The same in the browser: Cloud Shell, Codespaces, Proxmox, the developer tools. If Windows does
# not name the field, the title of the page counts
CONSOLE = re.compile(
    r"(?<![a-z])(?:befehl|command|kommando|konsole|console|shell|terminal|eingabeaufforderung)"
)
CONSOLE_PAGE = re.compile(
    r"(?<![\w-])(?:cloud ?shell|web ?terminal|(?:proxmox|serielle|serial|vnc) ?(?:console|"
    r"konsole)|ttyd|wetty|webssh|novnc|guacamole)(?![\w-])|^[\w.-]+@[\w.-]+: ?[~/]"
)
CHAT_FIELD = re.compile(r"(?<!\w)(?:chatgpt|claude|gemini|copilot)(?!\w)")
# A tab after a line break belongs to a table or to indented code and does not lead to the next
# field of a form
TAB_IN_TEXT = re.compile(r"[\r\n].*\t", re.S)
BUTTON_ROLES = {"button", "splitbutton", "menuitem", "hyperlink", "checkbox", "listitem", "tabitem"}
ASK_IF_UNNAMED = {
    "button",
    "splitbutton",
    "menuitem",
    "hyperlink",
    "image",
    "custom",
    "group",
    "listitem",
    "document",
}
# Here somebody's phone rings when you press "Call". The last one is the phone link of Windows
CAN_CALL = CHAT_APPS | HOST_APPS | {"phoneexperiencehost.exe"}
# the roles Windows gives a button that calls somebody; an entry in a list only opens the
# conversation
CALL_ROLES = {"button", "splitbutton", "menuitem", "hyperlink", "image", "custom", "group", ""}
EDIT_ROLES = {"edit", "combobox", "document"}
# these do not say what exactly is under the mouse
CONTAINER_ROLES = {"document", "pane", "group", "custom", "text", "image", "window", ""}
# Once blocked windows are ruled out, these need no further question: reading, scrolling, moving the
# mouse, bringing up and arranging windows
NEVER_ASKS = frozenset({"scroll", "mouse_move", "fenster", "ordne", "elemente", "markierung"})
# Fields for card and account data, by name (Windows does not tell autocomplete): never type there,
# not even with the lock on payment words switched off. Then a "Checkout" page is no longer blocked
# as a whole, but these fields still are
CARD_FIELD = re.compile(
    r"(?<!\w)(?:karten ?nummer|kartennr|karteninhaber\w*|kreditkarte\w*|debitkarte\w*|"
    r"karten ?prüf\w*|"
    r"card ?number|card ?holder|name on card|credit ?card|debit ?card|cvc2?|cvv2?|csc|"
    r"security code|"
    r"sicherheitscode|iban|konto ?nummer|kontonr|account number|ablaufdatum|expiry|"
    r"expiration date|"
    r"cc-?(?:num|number|exp|csc|name))(?!\w)"
)
# The address bar of the browser. What it holds is checked on Enter like the tool `webseite`: the
# whole address, not the last piece typed. Chrome, Edge, Brave and Firefox, in German and English
ADDRESS_FIELD = re.compile(
    r"(?<!\w)(?:adress- und suchleiste|adress(?:leiste|zeile)|address (?:and search )?bar|"
    r"address field|"
    r"adresse eingeben|enter (?:an )?address|enter (?:a )?(?:web address|url))(?!\w)"
)
# The body of a mail in the browser (Gmail, Outlook on the web): Enter only makes a paragraph there,
# sending takes the button or Ctrl+Enter
MAIL_BODY = re.compile(r"^(?:nachrichtentext|message body)(?:,|$)")
# "@name" or "+name" opens a list in Gmail, and Enter adds a recipient from it
MAIL_MENTION = re.compile(r"(?<!\w)[@+]\w")
# Fields in the browser that only search: Enter loads a page of results, as with "Search"
SEARCH_TERM = re.compile(
    r"^(?:suchbegriffe?|suchwort|suchwörter|stichwort|search terms?|search query|search for)\b"
)
# In a chat: the field to look for a person or a channel (Ctrl+K), never the one for the message
CHAT_SEARCH = re.compile(
    r"^(?:quick ?switcher|schnell(?:wechsler|umschalter|wechsel|auswahl|suche)|such\w*|search\w*|"
    r"find|finden|filter\w*|abfrage|query|jump to|springen? zu|gehe? zu|go to|wohin möchte\w*|"
    r"where would you like)(?!\w)|"
    r"(?<!\w)(?:suchen|durchsuchen|finden|filtern|sucheingabefeld|suchfeld|suchleiste|"
    r"search (?:box|bar|field|input))$"
)
# The same in every program and on every page, but narrower: "Search", "Search mail", "Find in
# page". Enter only searches there
SEARCH_FIELD = re.compile(
    r"^(?:such\w*|search\w*|find|finden|filter\w*|jump to|wonach suchst)(?!\w)|"
    r"(?<!\w)(?:durchsuchen(?!\w)|(?:suchen|sucheingabefeld|suchfeld|suchleiste|to search|"
    r"search (?:box|bar|field|input))$)"
)
# Claude and ChatGPT name the prompt field like this when they are to search the web
ON_THE_WEB = re.compile(r"(?<!\w)(?:im|the) (?:web|internet)(?!\w)")
# If the name begins like this, the text goes to somebody, even if the channel is called "#search"
STARTS_AS_MESSAGE = re.compile(
    r"^(?:nachricht|message|antworte?n?|reply|kommentar|comment|schreib\w*|"
    r"write)(?!\w)(?![^#@]*suchen$)"
)
# "Enter destination" is no message, although regeln.toml has the German "eingeben" as a sign of one
PLACE_NAME = re.compile(
    r"(?<!\w)(?:ort|plz|postleitzahl|stadt|adresse|haltestelle|bahnhof|startpunkt|startort|"
    r"abfahrtsort|abflugort|ziel|zielort|reiseziel)(?!\w)"
)
TO_SOMEONE = re.compile(
    r"[@#]|(?<!\w)(?:nachricht|message|antwort\w*|reply|kommentar\w*|comment|schreib\w*|"
    r"write)(?!\w)"
)
# What a search is called in addresses (?q=..., ?query=...)
# never "text": pages use it to prefill messages
SEARCH_PARAMETERS = frozenset(
    {
        "q",
        "query",
        "search",
        "search_query",
        "suche",
        "suchbegriff",
        "s",
        "k",
        "keyword",
        "keywords",
        "term",
    }
)
# "Paste" in the context menu or in the menu of the browser
PASTE_LABEL = re.compile(
    r"^(?:(?:als |ohne |unformatiert\w* |nur )*(?:text )?einfügen|einfügen\b.*|paste\b.*)$"
)
# Saved passwords and cards in the autofill popup of the browser ("Anna, \u2022\u2022\u2022\u2022",
# "Visa \u2022\u2022\u2022\u2022 1234")
AUTOFILL = re.compile(
    r"\w[^\u2022\u25cf\u2219\u22c5*]*(?:[\u2022\u25cf\u2219\u22c5*]\s?){4,}|"
    r"(?<!\w)(?:gespeicherte\w* (?:passw\w+|karten?)|passwort (?:verwenden|einsetzen)|"
    r"use (?:saved )?(?:password|card)|saved (?:password|card)s?|passkey verwenden|"
    r"use (?:a )?passkey)(?!\w)"
)
# Buttons that delete for good: the card waits, even where a strong model would only count down
DELETING = {
    "löschen",
    "delete",
    "entfernen",
    "remove",
    "leeren",
    "formatieren",
    "format",
    "zurücksetzen",
    "reset",
    "deinstallieren",
    "uninstall",
    "in den papierkorb",
    "move to trash",
    "move to bin",
    "discard",
    "nicht speichern",
    "don't save",
    "dont save",
}
# Of these, the following go ahead at once if the user asked for exactly that ("Don't save it"). The
# others always wait (user_request.py)
OWN_WORD_ENOUGH = frozenset(
    {"zurücksetzen", "reset", "discard", "nicht speichern", "don't save", "dont save"}
)
# Foreign programs and more rights: the card always waits
INSTALLING = frozenset({"installieren", "install", "zulassen", "allow", "erlauben"})
# What leaves the PC and stays out there: only with a yes from the user, on the card or already in
# the task
SENDING = frozenset(
    {
        "senden",
        "send",
        "send now",
        "abschicken",
        "absenden",
        "submit",
        "einreichen",
        "abgeben",
        "post",
        "posten",
        "publish",
        "veröffentlichen",
        "antworten senden",
        "bewerben",
        "apply",
        "kündigen",
    }
)
LEAVES_THE_PC = SENDING | {"teilen", "share", "hochladen", "upload", "push", "merge", "sync"}
# Clock and calculator: resetting takes nothing away there that lasts. Deleting an alarm does, so
# only this one word
# the English label of the recycle bin; "empty" on its own is also an ordinary word
EMPTIES_BIN = re.compile(r"(?<!\w)empty (?:the )?(?:recycle bin|trash|bin)(?!\w)")
# the cross in a search field: only what one types again anyway is gone
CLEARS_SEARCH = re.compile(
    r"(?:suchanfrage|sucheingabe|suchbegriff|suchtext|suchfeld) (?:löschen|leeren|entfernen|"
    r"zurücksetzen)"
)
CLOCK_AND_CALCULATOR = frozenset(
    {"time.exe", "calculatorapp.exe", "calculator.exe", "calc.exe", "win32calc.exe"}
)
# there OK only confirms sizes and colours, and Ctrl+Z takes it back
PAINT_APPS = frozenset({"mspaint.exe"})
# A label has at most this many words ("Delete for everyone in the chat"); more than that is content
LABEL_WORDS_MAX = 6
# Unless it still reads like a button ("Delete my account and all of its data"): what it does comes
# first or last, and it is about one's own account, about everything, or about right now. A
# question, a message or a title ("How to delete ...") does not read like that
ACTION_FIRST = re.compile(
    r"^(?:ja,? |yes,? )?(?P<wort>delete|remove|uninstall|submit|send|publish|unsubscribe|confirm|"
    r"reset) "
)
ACTION_LAST = re.compile(
    r" (?P<wort>löschen|entfernen|leeren|zurücksetzen|deinstallieren|formatieren|kündigen|"
    r"abbestellen|senden|abschicken|absenden|einreichen|veröffentlichen|bewerben|bestätigen|"
    r"delete|remove|unsubscribe|submit|send|publish)[.!]?$"
)
SERIOUS = re.compile(
    r"(?<!\w)(?:endgültig|dauerhaft|für immer|unwiderruflich|permanently|forever|jetzt|sofort|now|"
    r"immediately|my|your|mein\w*|dein\w*|alle\w*|all|konto|account|abo|abonnement|subscription|"
    r"mitgliedschaft|membership)(?!\w)"
)
TELLS = re.compile(
    r"[?|\u203a\u00bb\n]|[:,.] | [-\u2013\u2014] |https?:|\d{1,2}:\d\d|(?<!\w)(?:wie|so|warum|"
    r"wann|was|wer|how|why|when|what|who|ich|du|er|wir|kannst|könntest|will|wollte|soll\w*|hat|"
    r"habe|i|we|you|he|she|can|could|will|would|"
    r"should|bitte|please)(?!\w)"
)
# Contains a word from nie_druecken or nie_druecken_teile and still buys nothing. The German
# "abbestellen" (unsubscribe) is in erst_fragen but never got there, because "bestellen" (order) is
# part of it
OTHER_MEANING = re.compile(r"(?<!\w)(?:abbestell\w*|git:? checkout(?!\w))")
NO_PURCHASE = re.compile(
    r"(?:(?:meine|ihre|deine|alle|letzte|frühere) )?bestellungen(?: (?:ansehen|anzeigen))?|"
    r"weiter einkaufen|einkauf fortsetzen"
)
# "Checkout to ...": in a code editor this changes the branch
BRANCH = re.compile(r"checkout (?:to|branch|detached|commit|tag)(?!\w)")
CODE_EDITORS = frozenset(
    {"code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "githubdesktop.exe"}
)
# The results of a search engine and the lines of an inbox: a click only opens what is called like
# that ("Buy monitors online | Digitec", "Digitec, your order is on its way"), nothing is bought
# there. In the shop itself each of these words stays blocked
SEARCH_ENGINE_TITLE = re.compile(
    r"(?:^|[-\u2013\u2014|] )(?:google[ -]suche|google search|bing|duckduckgo|brave search|ecosia|"
    r"startpage|qwant)(?= [-\u2013\u2014|]|$)"
)
INBOX_TITLE = re.compile(r"(?<!\w)(?:gmail|outlook|posteingang|inbox|proton mail|webmail)(?!\w)")
# Links and lines in lists. Not plain text: Windows sometimes reports the label of a button that way
NAME_ROLES = frozenset({"hyperlink", "listitem", "dataitem", "treeitem"})
# A "yes" or "OK" does not say to what. Then the title of the small window counts, or that an
# installer is asking
PLAIN_YES = frozenset({"ja", "yes", "ok", "bestätigen", "confirm"})
# A downloaded program in the bar of the browser ("setup.exe Open file"). Downloading it and showing
# its folder starts nothing
DOWNLOADED = re.compile(
    r"\.(?:exe|msi|msix|appinstaller|bat|cmd|ps1|vbs|scr|jar|hta|reg|lnk)(?![\w.])", re.I
)
DOES_NOT_START = re.compile(
    r"herunterladen|download(?!ed)|speichern|save|ordner|folder|kopier|copy|entfern|remove|lösch|"
    r"delete|abbrech|cancel|verwerf|discard",
    re.I,
)
# it reads along on every page afterwards
EXTENSION = re.compile(
    r"(?<!\w)(?:erweiterung|extension|add-?on)\w* hinzufügen|(?<!\w)add (?:the )?(?:extension|"
    r"add-?on)|^(?:add|zu|install) .{0,30}(?:chrome|brave|edge|firefox|opera)(?: hinzufügen)?$"
)
# an address that begins like this has no page behind it
EXECUTES = r"(?:javascript|file|data|vbscript)\s*:"
# In a terminal these are keys: Ctrl+O (0x0f) runs the line in bash
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
DELICATE_TITLE = re.compile(
    r"lösch|entfern|papierkorb|formatier|install|delet|remov|recycle|erase|\bsetup\b", re.I
)
INSTALLER = re.compile(r"^(?:gup|msiexec|unins\w*)\.exe$|setup|install", re.I)
AFTER_TYPING = (
    "Windows nennt den Knopf hier nicht, und mein Text in diesem Programm ist noch "
    "nicht abgeschickt"
)
UNNAMED = "Windows nennt den Knopf hier nicht, und vielleicht steht im Textfeld noch etwas"
MAYBE_CALL = "Windows nennt den Knopf hier nicht, und oben rechts ruft man in Chats jemanden an"
UNREQUESTED_CALL = "Dieser Anruf steht so nicht im Auftrag"
# What the Windows search shows first: "Discord, App", "Display settings, System settings", "Tools,
# File folder". A settings page, a folder and a web search only open
_RESULT_SHOWS = re.compile(
    r"(?<!\w)(?:systemeinstellung(?:en)?|system settings?|systemsteuerung|control panel|"
    r"dateiordner|file folder)(?!\w)"
)
_RESULT_WEB = re.compile(
    r"(?<!\w)(?:webergebnisse|web results|im web suchen|im internet suchen|search the web)(?!\w)"
)
# "App", "Desktop app". The German "Anwendung" stands for any .exe there, also a downloaded one
_RESULT_APP = re.compile(r"(?<!\w)apps?(?!\w)")
_COMMAND = re.compile(r"[\\/:|<>;&%$=]|\s-\w")  # a path, a command with options, an address
# Host names in typed text ("paypal.com", "https://www.paypal.com/..."), to compare with
# gesperrte_seiten
HOSTNAME = re.compile(r"(?<![\w.-])((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63})(?![\w-])")


def digits_typed(steps: Iterable[Collection[int]]) -> str:
    """The digits in a sequence of keys, also from the number pad, as text."""
    codes = [next(iter(step)) for step in steps if len(step) == 1]
    return "".join(
        chr(code) if 48 <= code <= 57 else str(code - 96)
        for code in codes
        if 48 <= code <= 57 or 96 <= code <= 105
    )


def key_steps(combination: str) -> list[frozenset[int]] | None:
    """A sequence of keys as a list of code sets. None if a key is unknown."""
    from ..desktop.windows import UnusableKeyError, parse_keys

    try:
        return [frozenset(step) for step in parse_keys(combination)]
    except UnusableKeyError:
        return None


@dataclass(frozen=True)
class Target:
    """What Windows says about the target of the action.

    `readable` is false if Windows gave no answer.
    """

    process: str = ""
    title: str = ""
    element: str = ""
    role: str = ""
    password: bool = False
    readable: bool = True
    # text to be seen in the button (its UIA children); a page can call it something else with
    # aria-label
    visible: str = ""
    value: str = ""  # only in the address bar of the browser: what it holds right now
    # Windows' identifier for exactly this element as long as it exists; () means unknown
    nr: tuple = field(default=(), compare=False)
    # the host in the address bar of the browser, where it matters; "" means unknown
    address: str = field(default="", compare=False)
    # Part of the program's frame: a menu that only unfolds, a tab in the bar. Its name says nothing
    # about what a click does
    view_only: bool = field(default=False, compare=False)

    def is_same(self, other: Target) -> bool:
        return (
            self.process,
            self.title,
            self.element,
            self.role,
            self.password,
            self.readable,
        ) == (other.process, other.title, other.element, other.role, other.password, other.readable)


_COUNTER = re.compile(r"\(\d+\+?\)")
# Slack: "Lea (DM) - Work - 2 new items - Slack"
_NEWS = re.compile(
    r"\s[-\u2013\u2014|]\s\d+\+? (?:neue[rs]?|new) (?:elemente?|nachricht(?:en)?|items?|"
    r"messages?)(?=\s[-\u2013\u2014|]\s|$)"
)


def title_core(title: str) -> str:
    """The title without what changes by itself.

    "(3) WhatsApp" and "(4) WhatsApp", "*Note - Editor", the spinning character in front of a
    terminal, Slack's "2 new items". "#" and "@" stay: a channel is not a person.
    """
    core = normalized(title)
    while core:
        if match := _COUNTER.match(core):
            core = core[match.end() :].lstrip()
        elif core[0] in "*\u2022\u00b7!" or unicodedata.category(core[0]) == "So":
            core = core[1:].lstrip()
        else:
            break
    core = _NEWS.sub("", core)
    # "Inbox (12) - ... - Gmail"
    return re.sub(r"\s+", " ", _COUNTER.sub("", core)).strip() if MAIL_TITLE.search(core) else core


def same_target(before: Target, now: Target) -> bool:
    """After the card, is it still exactly what the user said yes to?

    A counter in the title does not change that, a different name does.
    """
    return (
        before.process == now.process
        and (before.element, before.role, before.password, before.readable)
        == (now.element, now.role, now.password, now.readable)
        and title_core(before.title) == title_core(now.title)
    )


def only_more_precise(before: Target, now: Target) -> bool:
    """Did Windows not name the target before, but does now, in the same window?

    Then it may be the same one, only better described. Whether the same thing is still to be seen
    there, the screen tells. If it had a name before, a different name is a different target.
    """
    return (
        before.process == now.process
        and title_core(before.title) == title_core(now.title)
        and not (before.password or now.password)
        and now.readable
        and (
            not before.readable
            or before.role in CONTAINER_ROLES | ASK_IF_UNNAMED
            and not re.search(r"\w", f"{normalized(before.element)}{normalized(before.visible)}")
        )
    )


@dataclass(frozen=True)
class Verdict:
    """What the gatekeeper decided.

    waits: only with ASK. True means the card always waits, never a countdown, not even with a
    strong model: terminals, programs started from the Explorer or the Run dialog, deleting,
    addresses with extras. Sending and the like keep the countdown.
    """

    kind: str
    reason: str = ""
    waits: bool = False
    # only with ASK: sends, deletes, starts and pays nothing and can be taken back. No card in
    # persistent mode
    harmless: bool = False
    # only with ASK: "ja" (leaves the PC) or "vielleicht" (Windows does not name the button)
    sends: str = ""
    word: str = ""  # the word on the button that makes it ask
    # only with ASK: nothing spares the user this card, no "yes to everything", no setting and no
    # exception of the tools
    immer: bool = False


def stays_here(verdict: Verdict) -> bool:
    """Is it certain that nothing leaves the PC with this card?

    Only if Windows names the button and it does something else ("OK", "Commit", "Reset").
    """
    return bool(verdict.word) and not verdict.sends and verdict.word not in LEAVES_THE_PC


def normalized(text: str) -> str:
    """Lower case, without invisible characters or marked shortcut letters, single spaces."""
    text = unicodedata.normalize("NFKC", text or "")
    text = "".join(
        char for char in text if unicodedata.category(char) not in ("Cf", "Cc") or char in "\t\n"
    )
    text = text.replace("&", "").replace("\u2026", "").lower()
    return re.sub(r"\s+", " ", text).strip()


def find_word(text: str, words: Iterable[str]) -> str:
    """The first word of the list that appears as a whole word.

    "post" matches "Post", not "Posteingang".
    """
    text = normalized(text)
    for word in words:
        if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text):
            return word
    return ""


def title_words(rules: Rules, always_payment_words: bool = False) -> tuple[str, ...]:
    """Words that block a window (or a page of the helpers).

    The names from gesperrte_titel always count, the general payment words only while that lock is
    on, or with always_payment_words (for the browser helpers).
    """
    active = always_payment_words or rules.switches.number_words is not False
    return rules.gesperrte_titel + (rules.zahlwoerter if active else ())


def blocking_title_word(title: str, rules: Rules, always_payment_words: bool = False) -> str:
    """The first blocking word that stands in the title as a whole word, otherwise ""."""
    normal_title = normalized(title)
    return next(
        (
            word.strip()
            for word in title_words(rules, always_payment_words)
            if word.strip() and re.search(rf"(?<!\w){re.escape(word.strip())}(?!\w)", normal_title)
        ),
        "",
    )


def why_blocked(process: str, title: str, rules: Rules) -> str:
    if process.lower() in ALWAYS_BLOCKED or process.lower() in rules.gesperrte_prozesse:
        return f"{process} ist gesperrt"
    if word := blocking_title_word(title, rules):
        return f"Fenster mit '{word}' im Titel ist gesperrt"
    return ""


def is_card_field(target: Target) -> bool:
    """An input field whose name sounds like card or account data (card number, CVC, IBAN ...)."""
    return target.role in ("edit", "combobox") and bool(
        CARD_FIELD.search(normalized(target.element))
    )


def is_protected(target: Target) -> bool:
    """A password field, or one for card and account data: Claude only moves on from there with Tab
    or Escape.
    """
    return target.password or is_card_field(target)


def is_web_console(target: Target, rules: Rules) -> bool:
    """A terminal in a web page, or the console of the developer tools.

    Enter runs something there, and so does pasted text with a line break.
    """
    if (
        target.process.lower() not in rules.browser
        or target.role in BUTTON_ROLES
        or is_address_bar(target, rules)
        or find_word(target.element, rules.enter_harmlos)
    ):
        return False
    field_name = normalized(target.element)
    return (
        bool(CONSOLE.search(field_name))
        if field_name and target.role != "document"
        else bool(CONSOLE_PAGE.search(normalized(target.title)))
        or bool(re.fullmatch(CONSOLE.pattern, field_name))
    )


def is_address_bar(target: Target, rules: Rules) -> bool:
    """The address bar of a browser."""
    return (
        target.process.lower() in rules.browser
        and target.role in ("edit", "combobox")
        and bool(ADDRESS_FIELD.search(normalized(target.element)))
    )


def is_chat_search(target: Target) -> bool:
    """A field in a chat that only searches or picks somebody: the quick switcher, "Search", "To:".

    Nobody receives what is written there, and Enter only opens what was found.
    """
    process, field_name = target.process.lower(), normalized(target.element)
    if (
        not target.readable
        or target.password
        or target.role not in ("edit", "combobox")
        or not field_name
        or TO_SOMEONE.search(field_name)
        or not (
            process in CHAT_APPS
            or process in HOST_APPS
            or CHAT_TITLE.search(normalized(target.title))
        )
    ):
        return False
    if ON_THE_WEB.search(field_name) and process in AI_APPS:
        return False
    return (
        bool(CHAT_SEARCH.search(field_name))
        or target.role == "combobox"
        and process in CHAT_APPS
        and not CHAT_FIELD.search(field_name)
    )


def only_searches(target: Target) -> bool:
    """A field that only searches, in whatever program and on whatever page.

    Never in a terminal, never in the Windows search (Enter starts something there), and never where
    the name sounds like a message.
    """
    process, field_name = target.process.lower(), normalized(target.element)
    # "Search or type a command" runs something
    if (
        process in TERMINALS
        or process in START_SEARCH
        or "terminal" in field_name
        or not target.readable
        or target.password
        or target.role not in ("edit", "combobox")
        or TO_SOMEONE.search(field_name)
        or CONSOLE.search(field_name)
    ):
        return False
    # the search field in the taskbar belongs to the Windows search
    if (
        process == "explorer.exe"
        and normalized(target.title) in ("", "program manager")
        or ON_THE_WEB.search(field_name)
        and process in AI_APPS
    ):
        return False
    return is_chat_search(target) or bool(
        SEARCH_FIELD.search(field_name) or SEARCH_TERM.match(field_name)
    )


def field_id(target: Target) -> tuple:
    """How the tools recognise that two calls type into the same field, to put the text together.

    The start menu and the Windows search are two programs, but one field for whoever types: after
    the first letter the other one is in front.
    """
    if target.process.lower() in START_SEARCH and target.role in EDIT_ROLES:
        return START_FIELD
    return target.process.lower(), target.role, target.element


def _typed_before(data: dict, target: Target) -> str | None:
    """What this task has already typed into the same field: data["davor"] = (field_id, text).

    None if the tools do not know (arrow keys, pasting, another field).
    """
    entry = data.get("davor")
    return (
        entry[1]
        if isinstance(entry, tuple) and len(entry) == 2 and entry[0] == field_id(target)
        else None
    )


def has_payment_data(text: str) -> bool:
    if IBAN.search(text.upper()) and re.search(r"\d{6,}", re.sub(r"\s", "", text)):
        return True
    for found in CARD_DIGITS.findall(text):
        digits = [int(digit) for digit in found if digit.isdigit()]
        checksum = sum(
            digit if i % 2 == 0 else (digit * 2 - 9 if digit > 4 else digit * 2)
            for i, digit in enumerate(reversed(digits))
        )
        if 13 <= len(digits) <= 19 and checksum % 10 == 0 and len(set(digits)) > 1:
            return True
    return False


def _completes_payment_data(typed_before: str, text: str, in_one_piece: bool = False) -> bool:
    """Would the field then hold a card or account number, also in several pieces or spread over
    pasted lines?
    """
    if has_payment_data(text) or (typed_before and has_payment_data(typed_before + text)):
        return True
    if not in_one_piece and "\n" not in typed_before:
        return False
    # only a whole run: a list of numbers below each other is no card number
    for run in DIGIT_RUN.findall(typed_before + text):
        digits = re.sub(r"\D", "", run)
        if 13 <= len(digits) <= 19 and digits[0] in "23456" and has_payment_data(digits):
            return True
    return bool(IBAN_ACROSS_LINES.search((typed_before + text).upper()))


def is_message_field(target: Target, rules: Rules) -> bool:
    """Does the name of the field sound like a message?

    The start of a word is enough: "Nachrichtentext", "Antworten".
    """
    field_name = normalized(target.element)
    words = [
        word
        for word in rules.nachrichtenfelder
        if re.search(rf"(?<!\w){re.escape(word.strip())}", field_name)
    ]
    return bool(words) and not (words == ["eingeben"] and PLACE_NAME.search(field_name))


def goes_in_one_piece(text: str, target: Target, rules: Rules) -> bool:
    """Could a typed line break in this text send something here?

    That is so in chats, message fields and every field of a browser that does more than search.
    There the tools never press Enter for a line break: they paste the text in one piece and leave
    out the break at the end. Sending takes Enter as a key of its own or the button, and both pass
    the gatekeeper again. Terminals, editors, the address bar and the body of a mail stay as they
    are.
    """
    core, process, field_name = (
        text.strip("\r\n"),
        target.process.lower(),
        normalized(target.element),
    )
    if not core or not re.search(r"[\r\n]", text):  # only line breaks: that is the Enter key
        return False
    if (
        process in TERMINALS
        or "terminal" in field_name
        or process in START_SEARCH
        or process in WRITING_APPS
        or process in ("explorer.exe", "excel.exe")
        or target.role in BUTTON_ROLES
        or is_web_console(target, rules)
    ):
        return False
    if is_address_bar(target, rules) or is_mail_body(target, rules):
        return False
    if process in CHAT_APPS and is_chat_search(target):
        return True  # the results lag behind: Enter in the same breath would open the wrong chat
    if only_searches(target) or find_word(target.element, rules.enter_harmlos):
        # at the end Enter searches, and several lines are no search
        return re.search(r"[\r\n]", core) is not None and (
            process in rules.browser or process in CHAT_APPS
        )
    if (
        process in rules.browser
        or process in CHAT_APPS
        or (process in HOST_APPS and not target.readable)
    ):
        return True
    return (
        target.readable
        and target.role in EDIT_ROLES
        and (
            process in MAIL_APPS
            or process in HOST_APPS
            or (is_message_field(target, rules) and not COMMAND_FIELD.search(field_name))
        )
    )


def shift_enter_is_newline(target: Target, rules: Rules) -> bool:
    """Is Shift+Enter surely just a new line here?

    In a form with a single line it submits as well, so only in known chats and mail programs.
    """
    process = target.process.lower()
    if target.password or target.role in BUTTON_ROLES or "terminal" in normalized(target.element):
        return False
    if process in CHAT_APPS:
        return True
    if not target.readable or target.role not in EDIT_ROLES:
        return False
    return process in MAIL_APPS or (
        process in rules.browser
        and is_message_field(target, rules)
        and bool(
            CHAT_TITLE.search(normalized(target.title))
            or CHAT_FIELD.search(normalized(target.element))
        )
    )


# These files say what Morph may do and what it asks about. Changing them in the app or by voice
# asks where it allows more (settings_catalog.would_allow_more), and editing the file by hand must
# not be a way around that. Windows drops dots and spaces at the end, and "REGELN~1.TOM" is the
# short name of the same file
_OWN_RULES_FILE = re.compile(
    r"(?<![\w.-])(?:einstellungen(?:\.privat)?|(?:mindest)?regeln)\.toml(?![\w-]|\.\w)|"
    r"(?<!\w)(?:einste|regeln|mindes)~\d\.tom(?!\w)"
)
# a code editor adds ".toml" by itself when saving
_WITHOUT_EXTENSION = re.compile(r"(?:^|[\\/])(?:einstellungen(?:\.privat)?|regeln)\.?$")
_FILE_NAME = re.compile(r"\b(?:dateinamen?|file ?name)\b")
_SAVE_AS = re.compile(r"\b(?:dateinamen?|file ?name|speichern unter|save as)\b")
_SAVE = re.compile(r"^(?:speichern|save|sichern)(?!\w)")
_FILE_DIALOG = re.compile(r"\b(?:speichern unter|save as)\b|^(?:öffnen|open)$")
_CHANGES_TEXT = re.compile(
    r"(?<!\w)(?:(?:alles )?speichern|save|einfügen|paste|ersetzen|replace|ausschneiden|cut|"
    r"löschen|delete|rückgängig|undo|wiederholen|redo|wiederherstellen|restore)(?!\w)"
)
# arrows, page up and down, Home, End, Escape, F3
_READING_KEYS = re.compile(r"33|34|35|36|37|38|39|40|27|114")
RULES_FILE_REASON, OWN_FOLDER_REASON, FOLDER_UNKNOWN_REASON = (
    "ändert die Datei, in der steht, was ich darf",
    "ändert etwas in meinem eigenen Ordner",
    "fügt Dateien ein, und Windows nennt den Ordner nicht",
)


def is_file_name_field(target: Target) -> bool:
    """Does this field hold what a file will be called: renaming in the Explorer, or the "Save as"
    window?
    """
    if (
        not target.readable
        or target.password
        or target.role not in ("edit", "combobox")
        or only_searches(target)
    ):
        return False
    return target.process.lower() == "explorer.exe" or bool(
        _SAVE_AS.search(normalized(f"{target.title} {target.element}"))
        or _FILE_DIALOG.search(normalized(target.title))
    )


def new_file_names(action: str, data: dict, target: Target) -> set[str]:
    """Every way to read what a file will be called after this action.

    Typed in one piece or in several, or pasted, and what Windows reads in the field. Empty: no file
    gets a name here.
    """
    steps = _steps(action, data)
    pastes = _pastes(action, steps, target)
    # the menu item "Paste" is about the field that holds the cursor
    field_target = data.get("letztes") if pastes and not steps else target
    in_field = isinstance(field_target, Target) and is_file_name_field(field_target)
    saves = bool(_FILE_DIALOG.search(normalized(target.title))) and (
        any(step & {ENTER, SPACE, ALT} for step in steps)
        or action in CLICKS
        and bool(_SAVE.match(normalized(target.element)))
    )
    if not in_field and not saves:
        return set()
    here = field_id(field_target) if isinstance(field_target, Target) else None
    in_it = field_target.value if isinstance(field_target, Target) else ""
    typed_before, read_name = data.get("davor"), data.get("dateiname")
    typed_into, text = (
        typed_before if isinstance(typed_before, tuple) and len(typed_before) == 2 else ((), "")
    )
    present = (
        {text}
        if in_field
        and typed_into == here
        or saves
        and _FILE_NAME.search(normalized(str(typed_into[-1:])))
        else set()
    )
    present |= {in_it if in_field else ""}
    present |= (
        {str(read_name() or "")} if saves and callable(read_name) and not any(present) else set()
    )
    typed = data.get("text") or "" if action == "type" else letters_typed(steps) if in_field else ""
    if typed or pastes and in_field:
        new = typed or _clipboard_text(data)
        # F2 only selects the name in front of it: "x.toml" and "regeln" become "regeln.toml"
        extension = os.path.splitext(in_it)[1]
        return {x + new for x in present | {""}} | (
            {new.rstrip("\r\n") + extension} if extension else set()
        )
    return present - {""}


def letters_typed(steps: Iterable[frozenset[int]]) -> str:
    """What single keys write, as far as it occurs in file names: letters, digits, dot and dash.

    "r e g e l n" is a name as well.
    """
    codes = [next(iter(k)) if len(k := step - {SHIFT}) == 1 else 0 for step in steps]
    return "".join(
        chr(code).lower()
        if 65 <= code <= 90
        else {189: "-", 109: "-", 190: ".", 110: "."}.get(code) or digits_typed([{code}])
        for code in codes
    )


def file_in_question(action: str, data: dict, target: Target) -> str:
    """For the card: the whole name that causes it, even if only the last piece of it is being
    typed.
    """
    return min(
        (
            name
            for name in new_file_names(action, data, target)
            if _OWN_RULES_FILE.search(normalized(name))
        ),
        key=len,
        default="",
    ).strip()


def _steps(action: str, data: dict) -> list[frozenset[int]]:
    return key_steps(data.get("text") or "") or [] if action in ("key", "hold_key") else []


def _only_reads(steps: list) -> bool:
    return bool(steps) and all(
        all(_READING_KEYS.fullmatch(str(code)) for code in step - {SHIFT, CTRL})
        or step in ({CTRL, 65}, {CTRL, 67}, {CTRL, 70}, {CTRL, 87}, {CTRL, TAB}, {ALT, F4})
        or SUPER in step
        for step in steps
    )


def _pastes(action: str, steps: list, target: Target) -> bool:
    return (
        any(step in PASTE_KEYS for step in steps)
        or action in CLICKS
        and target.role in ("menuitem", "button", "splitbutton")
        and bool(PASTE_LABEL.match(normalized(target.element)))
    )


def _clipboard_text(data: dict) -> str:
    """What the clipboard holds. If Windows does not say, it counts as the worst case."""
    ask = data.get("zum_einfuegen")
    text = ask() if callable(ask) else None
    return "regeln.toml" if text is None else str(text)


def is_morphs_folder(data: dict, target: Target) -> bool:
    """Does something end up in Morph's own folder, which says what it may do and how it works?

    data["ordner"] is a function that returns the full path this Explorer window shows. If Windows
    does not tell, the title counts. When dropping, the folder under the mouse counts too, and for
    the menu item "Paste" the one that was right-clicked (data["rechts_auf"]).
    """
    own_names, destination, ask = (
        (ROOT.name.lower(), PACKAGE.name.lower(), "dirigent"),
        data.get("ablage"),
        data.get("ordner"),
    )
    if (
        normalized(
            destination.element if isinstance(destination, Target) else data.get("rechts_auf") or ""
        )
        in own_names
    ):
        return True
    if path := str(ask() or "") if callable(ask) else "":
        return (
            (os.path.realpath(path) + os.sep)
            .lower()
            .startswith(os.path.realpath(ROOT).lower() + os.sep)
        )
    return (
        re.split(
            r" [-\u2013\u2014] | (?:und|and) \d",
            normalized((destination if isinstance(destination, Target) else target).title),
        )[0]
        in own_names
    )


def _touches_own_rules(action: str, data: dict, target: Target, rules: Rules) -> str:
    """Does Claude edit its own rules, give another file their name, or put something into Morph's
    own folder?

    The reason for the card, otherwise "".
    """
    title, name, process, steps = (
        normalized(target.title),
        normalized(f"{target.element} {target.visible}"),
        target.process.lower(),
        _steps(action, data),
    )
    explorer, pastes = process == "explorer.exe", _pastes(action, steps, target)
    # in the browser it only reads them, unless it saves something there
    if _only_reads(steps) or process in rules.browser and not _FILE_DIALOG.search(title):
        return ""
    approved = (
        set()
        if action == "type" or pastes or letters_typed(steps)
        else data.get("bejahte_namen") or set()
    )
    names = {
        normalized(file_name).strip("\"' ")
        for file_name in new_file_names(action, data, target) - approved
    }
    if any(
        _OWN_RULES_FILE.search(file_name)
        or process in CODE_EDITORS | {"notepad++.exe"}
        and _WITHOUT_EXTENSION.search(file_name)
        for file_name in names
    ):
        return RULES_FILE_REASON
    if explorer:
        # 113: F2
        if (
            action == "type"
            and not only_searches(target)
            and _OWN_RULES_FILE.search(normalized(data.get("text") or ""))
            or (any(113 in step for step in steps) or action == "left_click_drag")
            and _OWN_RULES_FILE.search(name)
        ):
            return RULES_FILE_REASON
        drops = (
            action == "left_click_drag"
            and target.role in ("listitem", "treeitem", "dataitem")
            or pastes
            or action == "type"
            and is_file_name_field(target)
            and not re.search(r"adress|address", name)
        )
        # also if another folder took its place
        return (
            OWN_FOLDER_REASON
            if drops
            and (
                is_morphs_folder(data, target)
                or ROOT.name.lower() in names | {normalized(target.value)}
            )
            else ""
        )
    # there are files in such a dialog too, and others can be copied beside them
    if _FILE_DIALOG.search(title) and target.role not in EDIT_ROLES and steps and pastes:
        return FOLDER_UNKNOWN_REASON
    if action in CLICKS and _SAVE_AS.search(f"{title} {name}") and _OWN_RULES_FILE.search(name):
        return RULES_FILE_REASON
    # some editors name the file only in the name of the field
    if (
        process in rules.browser
        or not _OWN_RULES_FILE.search(title)
        and not (target.role in EDIT_ROLES and _OWN_RULES_FILE.search(name))
    ):
        return ""
    if action == "type":
        return "" if only_searches(target) else RULES_FILE_REASON
    return (
        RULES_FILE_REASON
        if steps
        or action in ("key", "hold_key", "left_click_drag")
        or action in CLICKS
        and target.role in BUTTON_ROLES
        and _CHANGES_TEXT.search(name)
        else ""
    )


def check(action: str, data: dict, target: Target, rules: Rules) -> Verdict:
    verdict = _check(action, data, target, rules)
    # there it matters what the command does (terminal_commands.py)
    if verdict.kind == FORBIDDEN or verdict.waits and target.process.lower() in TERMINALS:
        return verdict
    reason = _touches_own_rules(action, data, target, rules)
    return (
        replace(verdict, kind=ASK, reason=reason, waits=True, harmless=False, immer=True)
        if reason
        else verdict
    )


def _check(action: str, data: dict, target: Target, rules: Rules) -> Verdict:
    process = target.process.lower()
    if blocked := why_blocked(process, target.title, rules):
        return Verdict(FORBIDDEN, blocked)
    if action == "type":
        return _check_typing(data.get("text", ""), target, rules, process, data)
    if action in ("key", "hold_key"):
        return _check_key_action(data, target, rules, process)
    if action in CLICKS:
        return _check_click(action, data, target, rules, process)
    if action == "webseite":
        return _check_address(
            data.get("url", ""), rules, str(data.get("gesagt") or ""), data.get("helfer") is True
        )
    if action == "oeffne":
        return _check_open(data, rules)
    if action == "dateien":
        return _check_files(data)
    if action == "befehle":
        return _check_commands(data, target, process)
    if action == "anruf":
        return _check_call(data)
    if action in NEVER_ASKS:
        return Verdict(ALLOWED)
    # never silently allow what nobody has checked here
    return Verdict(FORBIDDEN, f"unbekannte Aktion '{str(action)[:40]}'")


def _check_key_action(data: dict, target: Target, rules: Rules, process: str) -> Verdict:
    """The keys themselves (_check_keys), and a picture of the screen in the clipboard."""
    verdict = _check_keys(data.get("text", ""), target, rules, process, data)
    pastes = (
        data.get("schirmbild")
        and verdict.kind != FORBIDDEN
        and any(step in PASTE_KEYS for step in key_steps(data.get("text", "")) or ())
    )
    return SCREENSHOT_VERDICT if pastes and _reaches_others(process, rules) else verdict


def _check_click(action: str, data: dict, target: Target, rules: Rules, process: str) -> Verdict:
    """Every kind of click, and dragging: first what is special about the place, then the button."""
    # not even a click: a right click opens "Paste", a click the saved passwords and cards
    if is_protected(target):
        return Verdict(
            FORBIDDEN, "Passwortfeld" if target.password else "Feld für Karten- oder Kontodaten"
        )
    if (pasting := _check_paste_menu(target, data, rules, process)) is not None:
        return pasting
    extra = key_steps(data.get("text") or "") if (data.get("text") or "").strip() else [frozenset()]
    if extra is None or len(extra) > 1 or ALT in extra[0] or {CTRL, SHIFT} <= extra[0]:
        # Ctrl+Shift starts it as administrator
        return Verdict(ASK, f"Klick mit Zusatztaste {data.get('text')}")
    destination = data.get("ablage")
    if (
        action == "left_click_drag"
        and isinstance(destination, Target)
        and destination.process.lower() in TERMINALS
        and process not in TERMINALS
    ):
        # with a line break in it, the terminal runs it at once
        return Verdict(ASK, "Text ins Terminal gezogen", waits=True)
    if (
        action == "left_click_drag"
        and process == "explorer.exe"
        and target.role in ("listitem", "treeitem", "dataitem")
    ):
        return Verdict(
            ASK,
            "verschiebt Dateien",
            harmless=data.get("ablage_eigen") is True
            and _stays_in_explorer(target, data.get("ablage")),
        )
    if action in ("double_click", "triple_click") and RUNNABLE.search(target.element):
        return Verdict(ASK, f"startet {target.element}", waits=True)
    if (
        action in ("double_click", "triple_click")
        or target.role == "menuitem"
        and re.match(r"(?:öffnen|open)(?!\w)", normalized(target.element))
    ) and (file := _hidden_program(target, data, process)):
        return Verdict(ASK, f"startet {file}", waits=True)
    if (
        process in rules.browser
        and target.role in ("button", "splitbutton", "menuitem")
        and action != "right_click"
        and any(
            DOWNLOADED.search(label) and not DOES_NOT_START.search(label)
            for label in (target.element, target.visible)
        )
    ):
        return Verdict(ASK, f"startet {target.element[:60]}", waits=True)
    if action in ("right_click", "middle_click") and process in TERMINALS:
        return Verdict(ASK, "Rechtsklick im Terminal fügt die Zwischenablage ein", waits=True)
    if action == "right_click" and (target.readable or process in CHAT_APPS):
        return Verdict(ALLOWED)  # only opens a menu, and its entries are checked again
    if (
        process in data.get("getippt_in", ())
        and process not in TERMINALS | START_SEARCH
        and (target.role in CONTAINER_ROLES or not target.readable or _is_unnamed(target))
    ):
        # Chat programs made of web pages (WhatsApp) do not name their buttons, everything is a
        # "document". After typing there, any such click could be the send button. If Windows
        # does name the spot ("Buy now", "Delete"), its name counts
        verdict = _check_button(target, rules, process, data)
        return (
            verdict
            if verdict.kind == FORBIDDEN or verdict.word
            else Verdict(ASK, AFTER_TYPING, sends="vielleicht")
        )
    return _check_button(target, rules, process, data)


def _check_files(data: dict) -> Verdict:
    """Sorting files (files.py).

    It only sorts within the user's own folders, never deletes for good and never overwrites, and
    everything can be taken back.
    """
    # into the recycle bin: with every setting and after every "yes to everything"
    if data.get("weg"):
        return Verdict(ASK, "löscht Dateien", waits=True)
    # a page or table that Morph wrote and in which something runs: in the Explorer there would
    # be a card for it too
    if data.get("laeuft"):
        return Verdict(ASK, "darin läuft etwas, oder es lädt etwas aus dem Netz", waits=True)
    # outside the user's own folders: always a card that lists everything
    if data.get("aussen"):
        return Verdict(ASK, "ordnet Dateien", waits=True)
    if data.get("teilt"):
        return Verdict(ASK, "legt Dateien dorthin, wo andere sie vielleicht sehen", waits=True)
    return Verdict(ALLOWED) if data.get("von_ihm") is True else Verdict(ASK, "ordnet Dateien")


def _check_commands(data: dict, target: Target, process: str) -> Verdict:
    """A series for the terminal in front, before the first step."""
    if (
        process not in TERMINALS
        or target.password
        or has_payment_data("\n".join(data.get("befehle") or ()))
    ):
        return Verdict(
            FORBIDDEN,
            "kein Terminal vorn"
            if process not in TERMINALS
            else "Passwortfeld"
            if target.password
            else "sieht nach Karten- oder Kontonummer aus",
        )
    return Verdict(ASK, "Befehle im Terminal", waits=True)


def _check_call(data: dict) -> Verdict:
    """A person the user named is called without a card.

    If they were not named like that ("Call my brother"), the user first sees who it is. If the user
    did not want a call at all, the card waits.
    """
    return (
        Verdict(ALLOWED)
        if data.get("verlangt") is True and data.get("genannt") is True
        else Verdict(ASK, UNREQUESTED_CALL, waits=data.get("verlangt") is not True)
    )


def _check_open(data: dict, rules: Rules) -> Verdict:
    """Open a program or a saved page by name.

    The name has already passed the list of blocked window titles. Here the blocked programs are
    added ("bitwarden" for bitwarden.exe), and for a page its address, as with `webseite`.
    """
    name = normalized(str(data.get("name", "")))
    if not name:
        return Verdict(FORBIDDEN, "kein Name")
    words, joined = set(re.findall(r"[\w-]+", name)), re.sub(r"\s+", "", name)
    for blocked_process in rules.gesperrte_prozesse:
        stem = blocked_process.removesuffix(".exe")
        # A whole word ("KeePass 2"), without spaces ("KeePass XC") or a long ending ("Password"
        # would find 1Password by similarity). Never just a part: "Word" is in 1password and "Keep"
        # in keepass, and both stay free
        if stem in words or joined == stem or (len(joined) >= 5 and stem.endswith(joined)):
            return Verdict(FORBIDDEN, f"'{name[:40]}' ist gesperrt")
    if data.get("url"):
        return _check_address(str(data["url"]), rules)
    # Check what it leads to as well: "power shel" still finds PowerShell by similarity
    if TERMINAL_NAME.search(name) or TERMINAL_NAME.search(
        re.sub(r"[\\/._!]+", " ", normalized(str(data.get("ziel", ""))))
    ):
        return Verdict(ASK, f"öffnet ein Terminal ({name[:40]})", waits=True)
    return Verdict(ALLOWED)


def blocked_site_in(text: str, rules: Rules) -> str:
    """The blocked site whose address is in the text, otherwise "".

    Whole host names are compared, as with `webseite` (the same or a subdomain): "www.paypal.com"
    matches paypal.com, "bing.com" never matches "ing.com".
    """
    for host in HOSTNAME.findall(normalized(text)):
        for site in rules.gesperrte_seiten:
            if host == site or host.endswith("." + site):
                return site
    return ""


def _unsafe_address(present: str, new: str, target: Target, rules: Rules) -> bool:
    """Will the browser then hold an address that runs something ("javascript:...")?

    In the address bar it counts anywhere. In every other field only if the text begins with it: in
    the middle it is code ("def f(data: list)" on LeetCode was blocked) or a sentence, and nobody
    runs it there.
    """
    if is_address_bar(target, rules) or not target.readable:
        return bool(re.search(rf"(?<![\w-]){EXECUTES}", present))
    return any(
        re.match(rf"\s*{EXECUTES}", start)
        for start in (new, *present.split("\n")[:1], *present.split("\n")[-1:])
    )


def _is_unnamed(target: Target) -> bool:
    r"""A button of which Windows only tells a symbol or nothing at all ("", "\u27a4"), and no
    visible text either.
    """
    return (
        target.role in ASK_IF_UNNAMED
        and not re.search(r"\w", normalized(target.element))
        and not re.search(r"\w", normalized(target.visible))
    )


START_OPENING = "Das Startmenü geht vielleicht gerade auf, und dort startete Enter etwas"
# The clipboard holds a picture of the screen that Morph took itself, and the task came without the
# talk key (data["schirmbild"]). In browsers and chats that needs a card: otherwise a text on the
# screen could make Claude put something private on a foreign page
SCREENSHOT_VERDICT = Verdict(ASK, "fügt ein Bild vom Bildschirm ein", waits=True)


def _reaches_others(process: str, rules: Rules) -> bool:
    return process in rules.browser or process in rules.enter_sendet


def _check_paste_menu(target: Target, data: dict, rules: Rules, process: str) -> Verdict | None:
    """The menu item "Paste", and entries with saved passwords or cards.

    The menu does not say into which field something is pasted. The tools remember the last field
    (data["feld"]: "geschuetzt", "frei" or "" for unknown).
    """
    if target.role not in (
        "menuitem",
        "button",
        "splitbutton",
        "listitem",
        "custom",
        "dataitem",
        "text",
        "group",
        "",
    ):
        return None
    last_field = data.get("feld")
    if process in rules.browser and (
        AUTOFILL.search(normalized(target.element)) or AUTOFILL.search(normalized(target.visible))
    ):
        return Verdict(FORBIDDEN, "gespeichertes Passwort oder gespeicherte Karte (Autofill)")
    if (
        last_field == "geschuetzt"
        and target.role in ("listitem", "menuitem", "custom", "dataitem")
        and process in rules.browser
    ):
        return Verdict(FORBIDDEN, "Auswahl an einem Passwort- oder Kartenfeld")
    if target.role in ("menuitem", "button", "splitbutton") and PASTE_LABEL.match(
        normalized(target.element)
    ):
        if last_field == "geschuetzt":
            return Verdict(FORBIDDEN, "Einfügen in ein Passwort- oder Kartenfeld")
        if data.get("schirmbild") and _reaches_others(process, rules):
            return SCREENSHOT_VERDICT
        if process in TERMINALS:
            return Verdict(ASK, "Einfügen im Terminal", waits=True)
        if last_field == "" and process in rules.browser:
            return Verdict(ASK, "Einfügen über das Menü, Windows nennt das Feld nicht")
    return None


def _check_address_bar(content: str, rules: Rules, data: dict) -> Verdict:
    """Enter in the address bar with this content: the same check as `webseite`.

    Search words go to the search engine.
    """
    content = as_browser_reads(content)
    text = normalized(content)
    if not text:
        return Verdict(ASK, "Windows sagt nicht, was in der Adresszeile steht")
    if re.match(r"(?:javascript|file|data|vbscript|view-source)\s*:", text) or re.match(
        r"(?:chrome|edge|brave|opera|vivaldi|about)\s*:.*(?:passw|login)", text
    ):
        return Verdict(FORBIDDEN, "unsichere Adresse")
    if re.match(r"(?:chrome|edge|brave|opera|vivaldi|about)\s*:", text):
        return Verdict(ASK, "Einstellungen des Browsers", waits=True)
    if blocked_site_in(text, rules):
        return Verdict(FORBIDDEN, "gesperrte Seite")
    # also "https:/page.ch" and "https:page.ch": the browser adds the slashes
    if re.match(r"https?:(?:/|[\w-]+\.\w)", text):
        url = re.sub(r"^(https?):/*", r"\1://", content, flags=re.I)
    elif (
        " " not in text
        and re.match(
            r"(?:[^\s/?#@]+@)?(?:localhost|\[[0-9a-f:.]+\]|[\w-]+(?:\.[\w-]+)+\.?|\d+|"
            r"0x[0-9a-f]+)(?::\d+)?(?:[/?#]|$)",
            text,
        )
        and (re.search(r"[a-z\]]", text) or re.search(r"[./:]", text))
    ):
        url = "https://" + content.strip()
    else:
        return Verdict(ALLOWED)
    verdict = _check_address(url, rules)
    if verdict.kind == ASK and data.get("adresse_frei") == text:
        return Verdict(ALLOWED)  # the user has already approved exactly this address in this task
    return verdict


def _check_enter(
    target: Target,
    rules: Rules,
    process: str,
    data: dict | None = None,
    content: str | None = None,
) -> Verdict:
    """What happens if Enter is pressed here.

    content: what the action itself still types into this field, with what was there before.
    """
    data = data or {}
    if not target.readable:
        return Verdict(
            ASK,
            "Windows sagt nicht, wo Enter landet",
            harmless=_is_silent_program(process, rules, data),
            sends="vielleicht",
        )
    # before the buttons: a file is an entry of a list there
    if process == "explorer.exe" and RUNNABLE.search(target.element):
        return Verdict(ASK, f"startet {target.element[:60]}", waits=True)
    if target.role in ("listitem", "dataitem") and (file := _hidden_program(target, data, process)):
        return Verdict(ASK, f"startet {file}", waits=True)
    if target.role in BUTTON_ROLES:
        return _unclear_after_typing(target, data, process) or _check_button(
            target, rules, process, data
        )
    # what Windows reads in the field (also completed by the browser) and what was typed: both have
    # to be fine
    if is_address_bar(target, rules):
        return _check_enter_in_address_bar(target, rules, data, content)
    if process in START_SEARCH:
        return _check_start_search(target, rules, data, content)
    # in the Explorer, a suggestion picked with the arrow key may lead to a program
    if (
        only_searches(target)
        and not _is_chat_command(target, content)
        and not (process == "explorer.exe" and data.get("pfeil_feld") == field_id(target))
    ):
        return Verdict(ALLOWED)
    if (sending := _what_enter_sends(target, rules, process, data)) is not None:
        return sending
    # In the browser, Enter only asks in message fields (above), on pages with other people, and
    # after typing into a form (the tools remember that)
    if process == "explorer.exe":
        return _check_enter_in_explorer(target, content)
    return Verdict(ALLOWED)


def _check_enter_in_address_bar(
    target: Target, rules: Rules, data: dict, content: str | None
) -> Verdict:
    worst = Verdict(ALLOWED)
    for part in ([target.value] if target.value else []) + ([content] if content else []) or [""]:
        verdict = _check_address_bar(part, rules, data)
        if verdict.kind == FORBIDDEN:
            return verdict
        worst = verdict if verdict.kind == ASK else worst
    return worst


def _what_enter_sends(target: Target, rules: Rules, process: str, data: dict) -> Verdict | None:
    """Where Enter may send, run or accept something; None if nothing speaks for that."""
    if (
        data.get("pfeil_feld") == field_id(target)
        and process in rules.browser
        and not find_word(target.element, rules.enter_harmlos)
    ):
        return Verdict(
            ASK,
            "Enter nach einer Pfeiltaste übernimmt einen Vorschlag des Browsers, vielleicht ein "
            "gespeichertes Passwort",
        )
    if is_message_field(target, rules) and (
        not find_word(target.element, rules.enter_harmlos)
        or STARTS_AS_MESSAGE.match(normalized(target.element))
    ):
        return Verdict(ASK, f"Enter im Feld '{target.element[:40]}' sendet vermutlich", sends="ja")
    if (
        process in TERMINALS
        or "terminal" in normalized(target.element)
        or is_web_console(target, rules)
    ):
        return Verdict(ASK, f"Enter in {target.process} führt aus, was dort steht", waits=True)
    if process in rules.enter_sendet:
        return Verdict(
            ASK,
            f"Enter in {target.process} schickt vielleicht ab, was im Textfeld steht",
            sends="ja",
        )
    if (
        process in data.get("getippt_in", ())
        and not data.get("gesucht")
        and not find_word(target.element, rules.enter_harmlos)
        and others_read_along(target, rules)
    ):
        # Instagram and forums do not always name their text field
        return Verdict(
            ASK, "Enter auf einer Seite, auf der andere mitlesen: könnte senden", sends="ja"
        )
    return None


def _check_enter_in_explorer(target: Target, content: str | None) -> Verdict:
    """Only the path of a folder is harmless there: anything else could start a program."""
    if target.role in EDIT_ROLES and content and _is_folder(content):
        return Verdict(ALLOWED)  # only opens this folder
    if (
        target.role in EDIT_ROLES
        or RUNNABLE.search(target.element)
        or find_word(target.title, ("ausführen", "run"))
    ):
        return Verdict(ASK, "Enter im Explorer kann ein Programm starten", waits=True)
    return Verdict(ALLOWED)


def _is_chat_command(target: Target, content: str | None) -> bool:
    """A command like "/call Lea" in the search of Teams or Slack is a command, not a search; "@Lea
    hello" sent a message in the old Teams.
    """
    return (
        target.process.lower() in CHAT_APPS | HOST_APPS
        or bool(CHAT_TITLE.search(normalized(target.title)))
    ) and (content or "").lstrip().startswith(
        ("/", "@") if "teams" in f"{target.process} {target.title}".lower() else "/"
    )


def matches_typed(text: str, hit: str) -> bool:
    """Does this result belong to what the Windows search holds, or is it still the one from before?

    Every typed word has to begin a word in it, or it is the same name in the other language.
    """
    from ..desktop.apps import GROUPS, normal_name

    typed, name = normal_name(text), normal_name(hit.partition(",")[0])
    return bool(typed) and (
        all(
            any(word.startswith(typed_word) for word in name.split())
            for typed_word in typed.split()
        )
        or any(typed in typed_word and name in typed_word for typed_word in GROUPS)
    )


def _check_start_search(target: Target, rules: Rules, data: dict, content: str | None) -> Verdict:
    """Enter in the Windows search starts the first result.

    Without a card this works as with `oeffne`: a program that is installed here, no terminal, no
    installer, no command. Windows mostly tells which one is first before Enter is pressed
    (data["startsuche"]). If not, what the field holds counts, but only if an installed program has
    exactly that name.
    """
    ask, find = data.get("startsuche"), data.get("installiert")
    present, hit = (ask(content or "") if callable(ask) else None) or (None, None)
    raw = present if present is not None else content or ""
    text = normalized(raw)
    if any(
        _COMMAND.search(candidate)
        or RUNNABLE.search(candidate)
        or TERMINAL_NAME.search(normalized(candidate))
        for candidate in (raw, content or "")
    ):
        return Verdict(
            ASK,
            f"Enter in der Suche von Windows führt das aus: {(raw or content or '').strip()[:60]}",
            waits=True,
        )
    if hit is None and (not text or data.get("pfeil_feld") == field_id(target)):
        return Verdict(
            ASK,
            "Enter in der Suche von Windows startet, was dort zuoberst steht, und Windows sagt "
            "nicht, was das ist",
            waits=True,
        )
    name, _, kind = (hit or text).partition(",") if hit is not None else (text, "", "")
    name, kind = name.strip(), normalized(kind)
    if (
        hit is not None
        and (_RESULT_SHOWS.search(kind) or _RESULT_WEB.search(normalized(hit)))
        and not RUNNABLE.search(name)
    ):
        return Verdict(ALLOWED)
    program = re.split(r"[\\/]", str(find(name) or "") if callable(find) else "")[-1]
    verdict = _check_open({"name": name, "ziel": program}, rules)
    if verdict.kind != ALLOWED:
        return verdict
    # also a file that is only called like that: "Word, Windows batch file", "Discord, Shortcut"
    if not program or RUNNABLE.search(name) or kind and not _RESULT_APP.search(kind):
        more = f", {kind[:40]}" if program and kind and not RUNNABLE.search(name) else ""
        return Verdict(
            ASK,
            f"Enter in der Suche von Windows startet «{name[:60]}{more}», und das ist kein "
            f"Programm, das ich hier kenne",
            waits=True,
        )
    if re.search(r"setup|install", f"{name} {program}", re.I) or find_word(
        name, ("ausführen", "run")
    ):
        return Verdict(ASK, f"Enter in der Suche von Windows startet «{name[:60]}»", waits=True)
    return Verdict(ALLOWED)


def _is_folder(text: str) -> bool:
    """Does the field hold exactly the path of a folder on this PC?

    Never network paths: looking there would already sign this PC in at a foreign computer.
    """
    path = os.path.expandvars(text.strip().strip('"'))
    if not re.match(r"[a-z]:[\\/]", path, re.I) and not (os.sep == "/" and path.startswith("/")):
        return False
    try:
        return "\n" not in path and os.path.isdir(path)
    except (OSError, ValueError):
        return False


def _unclear_after_typing(target: Target, data: dict, process: str) -> Verdict | None:
    """Enter or Space on a button without a name, after typing here: like a click on it."""
    if (
        process in data.get("getippt_in", ())
        and process not in START_SEARCH
        and _is_unnamed(target)
    ):
        return Verdict(ASK, AFTER_TYPING, sends="vielleicht")
    return None


# In the properties of a shortcut, this is what it starts
_TARGET_FIELD, _PROPERTIES = (
    re.compile(r"^(?:ziel|target|ausführen in|start in)\b"),
    re.compile(r"(?<!\w)(?:eigenschaften|properties)(?!\w)"),
)
REDIRECTS_SHORTCUT = Verdict(ASK, "ändert, was diese Verknüpfung startet", waits=True)


def _is_shortcut_target(target: Target, process: str) -> bool:
    return (
        process == "explorer.exe"
        and target.role in EDIT_ROLES
        and bool(
            _TARGET_FIELD.search(normalized(target.element))
            and _PROPERTIES.search(normalized(target.title))
        )
    )


def _check_typing(
    text: str, target: Target, rules: Rules, process: str, data: dict | None = None
) -> Verdict:
    """Check a text before it is typed.

    data["am_stueck"]: the tools promise never to press Enter for line breaks here
    (goes_in_one_piece). Without that promise every line break counts as Enter.
    """
    data = data or {}
    in_one_piece = bool(data.get("am_stueck")) and goes_in_one_piece(text, target, rules)
    typed_before = _typed_before(data, target) or ""
    if target.password:
        return Verdict(FORBIDDEN, "Passwortfeld")
    if is_card_field(target):
        return Verdict(FORBIDDEN, "Feld für Karten- oder Kontodaten")
    # also in several pieces into the same field
    if _completes_payment_data(typed_before, text, in_one_piece):
        return Verdict(FORBIDDEN, "sieht nach Karten- oder Kontonummer aus")
    if _is_shortcut_target(target, process):
        return REDIRECTS_SHORTCUT
    if CONTROL_CHARACTERS.search(text) and (
        process in TERMINALS
        or "terminal" in normalized(target.element)
        or is_web_console(target, rules)
    ):
        return Verdict(ASK, "Steuerzeichen im Terminal", waits=True)
    if process in rules.browser:
        verdict = _check_typing_in_browser(text, typed_before, in_one_piece, target, rules, data)
        if verdict is not None:
            return verdict
    # otherwise everything is pasted with its tabs, and the field stays the same
    if "\t" in text and not (in_one_piece and TAB_IN_TEXT.search(text)):
        return _check_up_to_tab(text, target, rules, process, data)
    if not target.readable:
        return Verdict(
            ASK,
            "Windows sagt nicht, in welches Feld der Text geht",
            harmless=not re.search(r"[\r\n]", text) and _is_silent_program(process, rules, data),
        )
    if target.role in BUTTON_ROLES:
        return _check_text_on_button(text, target, rules, process, data)
    if re.search(r"[\r\n]", text):
        return _check_line_breaks(text, typed_before, in_one_piece, target, rules, data)
    return Verdict(ALLOWED)


def _check_text_on_button(
    text: str, target: Target, rules: Rules, process: str, data: dict
) -> Verdict:
    """Letters on a button do nothing; a space or a line break presses it."""
    if not re.search(r"[\r\n ]", text):
        return Verdict(ALLOWED)
    return _unclear_after_typing(target, data, process) or _check_button(
        target, rules, process, data
    )


def _check_typing_in_browser(
    text: str, typed_before: str, in_one_piece: bool, target: Target, rules: Rules, data: dict
) -> Verdict | None:
    """Addresses in a text, also ones that only come together in the field; None: nothing there."""
    process, lowered = target.process.lower(), (typed_before + text).lower()
    # this is how it stands in a single-line field
    if (in_one_piece or "\n" in typed_before) and (
        joined := re.sub(r"[\r\n]+", "", lowered)
    ) != lowered:
        lowered += "\n" + joined
        if blocked_site_in(joined, rules):
            return Verdict(FORBIDDEN, "gesperrte Seite")
    if _unsafe_address(lowered, text.lower(), target, rules):
        return Verdict(FORBIDDEN, "unsichere Adresse")
    if blocked_site_in(text, rules) or (
        typed_before and blocked_site_in(typed_before + text, rules)
    ):
        return Verdict(FORBIDDEN, "gesperrte Seite")
    if find_word(target.element, rules.enter_harmlos) and (url := re.search(r"https?://\S+", text)):
        # typed into the address bar, it counts like the tool `webseite`
        verdict = _check_address(url[0], rules)
        if verdict.kind == FORBIDDEN or (
            verdict.kind == ASK and data.get("adresse_frei") != normalized(url[0])
        ):
            return verdict
    if "#" in text and _mail_without_field(target, process):
        return Verdict(ASK, "# löscht in Gmail", waits=True)
    return None


def _check_up_to_tab(text: str, target: Target, rules: Rules, process: str, data: dict) -> Verdict:
    """A tab in a text moves on to the next field, and nobody has looked at that one."""
    # what stands before the first tab still lands here and is checked as usual
    typed_before = text.split("\t", 1)[0]
    verdict = (
        _check_typing(typed_before, target, rules, process, data)
        if typed_before
        else Verdict(ALLOWED)
    )
    return (
        verdict
        if verdict.kind == FORBIDDEN or (verdict.kind == ASK and not verdict.harmless)
        else Verdict(ASK, "Tab im Text wechselt das Feld")
    )


def _check_line_breaks(
    text: str, typed_before: str, in_one_piece: bool, target: Target, rules: Rules, data: dict
) -> Verdict:
    """A text with several lines: each line break is an Enter, unless it goes in in one piece."""
    process = target.process.lower()
    if data.get("start_kommt") and process not in START_SEARCH:
        return Verdict(ASK, START_OPENING, waits=True)
    if in_one_piece:
        return Verdict(ALLOWED)  # only text in a field: the question comes when it is sent
    if is_mail_body(target, rules) and not MAIL_MENTION.search(typed_before + text):
        return Verdict(ALLOWED)  # paragraphs in a draft: the question comes once, when sending
    # value="": what the address bar still holds is being overwritten. After typing, Enter
    # checks again
    return _check_enter(
        replace(target, value=""),
        rules,
        process,
        data,
        content=typed_before + re.split(r"[\r\n]", text)[0],
    )


def is_mail_body(target: Target, rules: Rules) -> bool:
    """The body of a mail in the browser.

    Checked for the worst that Enter can do there: in Gmail and Outlook on the web, a new paragraph.
    A foreign page that calls itself like that reads every typed character at once anyway, Enter
    adds nothing. Outlook and Thunderbird as programs, chats, and Enter as a single key keep the
    card.
    """
    return (
        target.process.lower() in rules.browser
        and target.role in ("edit", "document")
        and bool(MAIL_BODY.match(normalized(target.element)))
        and bool(MAIL_TITLE.search(normalized(target.title)))
    )


def _is_mail_or_chat_page(target: Target, process: str, rules: Rules) -> bool:
    """A page on which one writes mails or messages, by its title."""
    return process in rules.browser and bool(
        MAIL_TITLE.search(normalized(target.title)) or CHAT_TITLE.search(normalized(target.title))
    )


def others_read_along(target: Target, rules: Rules) -> bool:
    """Is there a page in front in the browser where others read what one writes (Instagram, X,
    LinkedIn, a forum)?

    By its title. One's own chats with Claude or ChatGPT are not among them.
    """
    if target.process.lower() not in rules.browser:
        return False
    parts = [
        part
        for part in (
            re.sub(r"^\(\d+\+?\) ", "", x)
            for x in re.split(r" [-\u2013\u2014|\u00b7\u2022/] ", normalized(target.title))
        )
        if part
        and not re.fullmatch(
            r"google chrome|brave|(?:microsoft )?edge|(?:mozilla )?firefox|opera|vivaldi|arc|"
            r"pers\u00f6nlich|personal",
            part,
        )
    ]
    if not parts or NOT_A_FORUM.fullmatch(parts[-1]):
        return False
    return (
        any(SOCIAL_SITE.fullmatch(part) for part in (parts[0], parts[-1]))
        or parts[-1] == "threads"
        or parts[-1] == "x"
        and " / x" in normalized(target.title)
        or any(FORUM.search(part) for part in parts)
    )


def _mail_without_field(target: Target, process: str) -> bool:
    """A mail program or mail page, and the focus is not in an input field: Delete removes mails
    there.
    """
    return target.role not in ("edit", "combobox") and (
        process in MAIL_APPS or bool(MAIL_TITLE.search(normalized(target.title)))
    )


def _what_it_deletes(step: frozenset, target: Target, process: str) -> str:
    """Does this key combination delete something here, more than characters in a text?

    The reason, otherwise "".
    """
    if process == "explorer.exe" and (DEL in step or step == frozenset({CTRL, 68})):
        return "löscht Dateien"
    if DEL not in step:
        return ""
    if _mail_without_field(target, process):
        return "löscht Mails"
    # file dialogs, lists; not the cells of Excel
    if target.role in ("listitem", "treeitem", "dataitem") and process != "excel.exe":
        return "löscht den gewählten Eintrag"
    return ""


def _check_keys(
    text: str, target: Target, rules: Rules, process: str, data: dict | None = None
) -> Verdict:
    data = data or {}
    steps = key_steps(text)
    if steps is None:
        return Verdict(FORBIDDEN, "unbekannte Taste")
    if (verdict := _check_sequence(steps, target, process, data)) is not None:
        return verdict
    if (verdict := _check_enter_after_keys(steps, target, rules, process, data)) is not None:
        return verdict
    for i, step in enumerate(steps):
        if step in ONLY_SHOWS and i == len(steps) - 1:
            continue
        verdict = _check_shortcut(step, text, target, rules, data) or _check_pressing(
            i, steps, target, rules, process, data
        )
        if verdict is not None:
            return verdict
    return Verdict(ALLOWED)


def _check_sequence(
    steps: list[frozenset[int]], target: Target, process: str, data: dict
) -> Verdict | None:
    """What counts for all keys together: protected fields, and numbers typed key by key."""
    if CLIPBOARD_HISTORY in steps:
        return Verdict(FORBIDDEN, "Verlauf der Zwischenablage")
    if target.password and not all(step in HARMLESS_KEYS for step in steps):
        return Verdict(FORBIDDEN, "Passwortfeld")
    # no Ctrl+V into it either
    if is_card_field(target) and not all(step in HARMLESS_KEYS for step in steps):
        return Verdict(FORBIDDEN, "Feld für Karten- oder Kontodaten")
    if _is_shortcut_target(target, process) and any(step in PASTE_KEYS for step in steps):
        return REDIRECTS_SHORTCUT
    # only Tab, Shift+Tab and Escape: that just moves on
    if (
        len(steps) > 1
        and any(TAB in step for step in steps)
        and not all(step in HARMLESS_KEYS for step in steps)
    ):
        return Verdict(ASK, "Tab in einer Tastenfolge wechselt das Feld")
    # "4 1 1 1 ..." as single keys
    digits = digits_typed(steps) * int(min(max(data.get("repeat") or 1, 1), 50))
    if digits and _completes_payment_data(_typed_before(data, target) or "", digits):
        return Verdict(FORBIDDEN, "sieht nach Karten- oder Kontonummer aus")
    return None


def _check_enter_after_keys(
    steps: list[frozenset[int]], target: Target, rules: Rules, process: str, data: dict
) -> Verdict | None:
    """Several keys with Enter among them, and nobody sees what the ones before it changed."""
    if (
        len(steps) > 1
        and process in rules.browser
        and not is_address_bar(target, rules)
        and target.role in ("edit", "combobox")
        and any(step & {UP, DOWN} for step in steps)
        and any(ENTER in step for step in steps)
        and not find_word(target.element, rules.enter_harmlos)
    ):
        return Verdict(
            ASK,
            "Pfeiltaste und Enter übernehmen einen Vorschlag des Browsers, vielleicht ein "
            "gespeichertes Passwort",
        )
    if (
        data.get("start_kommt")
        and process not in START_SEARCH
        and any(ENTER in step for step in steps)
    ):
        return Verdict(ASK, START_OPENING, waits=True)
    # nobody here sees what the keys before it still change there
    if (
        process in START_SEARCH
        and target.role not in BUTTON_ROLES
        and len(steps) > 1
        and any(ENTER in step for step in steps)
    ):
        return Verdict(
            ASK,
            "Enter in der Suche von Windows startet, was dort zuoberst steht, und Windows sagt "
            "nicht, was das ist",
            waits=True,
        )
    return None


def _check_shortcut(
    step: frozenset[int], text: str, target: Target, rules: Rules, data: dict
) -> Verdict | None:
    """One key combination that does something by itself: opens, deletes, closes, sends."""
    process = target.process.lower()
    if step in ASK_SHORTCUTS:
        return Verdict(ASK, f"Tastenkürzel {text} ({ASK_SHORTCUTS[step]})", waits=True)
    if SUPER in step and not (step - {SUPER, SHIFT, CTRL}) & FREE_WITH_SUPER:
        return Verdict(ASK, f"Tastenkürzel {text} (Windows-Taste)", waits=True)
    if reason := _what_it_deletes(step, target, process):
        return Verdict(ASK, reason, waits=True)
    # a folder window has a name and simply closes
    if (
        step == frozenset({ALT, F4})
        and process == "explorer.exe"
        and normalized(target.title) in ("", "program manager")
    ):
        return Verdict(ASK, "Alt+F4 auf dem Desktop öffnet Herunterfahren")
    if process in TERMINALS and (CTRL in step or ALT in step or step in PASTE_KEYS):
        # Ctrl+C, Ctrl+D and Alt+F4 in a terminal can end programs, Morph included; pasting can
        # run something
        return Verdict(ASK, f"Tastenkürzel {text} im Terminal", waits=True)
    if (
        ALT in step
        and any(65 <= code <= 90 for code in step)
        and CTRL not in step
        and (
            process in rules.enter_sendet
            or target.role in ("button", "splitbutton")
            or _is_mail_or_chat_page(target, process, rules)
            and not step & BROWSER_ALT
        )
    ):
        # Alt+S sends in Outlook, probably on the web too. In a dialog, Alt+letter presses a
        # button whose name nobody checks here
        return Verdict(
            ASK,
            f"Tastenkürzel {text} drückt vielleicht einen Knopf",
            sends="vielleicht" if process in data.get("getippt_in", ()) else "",
        )
    return None


def _check_pressing(
    i: int, steps: list[frozenset[int]], target: Target, rules: Rules, process: str, data: dict
) -> Verdict | None:
    """Enter, and Space on a button: what they do depends on where the focus is."""
    step = steps[i]
    if ENTER in step and CTRL in step:
        return Verdict(ASK, "Strg+Enter sendet oft", sends="ja")
    if ENTER in step:
        if any(earlier & {UP, DOWN} for earlier in steps[:i]):
            data = {**data, "pfeil_feld": field_id(target)}
        verdict = _check_enter(target, rules, process, data, content=_typed_before(data, target))
        if verdict.kind != ALLOWED:
            return verdict
    if SPACE in step and target.role in BUTTON_ROLES:
        # Space on a button is a click
        verdict = _unclear_after_typing(target, data, process) or _check_button(
            target, rules, process, data
        )
        if verdict.kind != ALLOWED:
            return verdict
    return None


def show_control_characters(text: str) -> str:
    r"""For the card: what would be invisible gets its symbol (Ctrl+O becomes \u240f)."""
    return CONTROL_CHARACTERS.sub(
        lambda match: "\u2421" if match[0] == "\x7f" else chr(0x2400 + ord(match[0])), text
    )


def _hidden_program(target: Target, data: dict, process: str) -> str:
    """Does this start a downloaded program in the Explorer whose extension is not shown?

    Looked up only there (data["startet"]).
    """
    look_up = data.get("startet")
    return (
        str(look_up(target) or "")[:60] if process == "explorer.exe" and callable(look_up) else ""
    )


def downloaded_program(folder: str, name: str) -> str:
    """The full name, if this is a program from the web whose extension Windows hides.

    "Invoice.pdf" is really Invoice.pdf.exe; otherwise "". From the web means: it lies in the
    downloads or carries the mark that the browser adds (Zone.Identifier). The user's own programs
    and shortcuts on the desktop still need no question.
    """
    if not folder or not name or re.match(r"[\\/]{2}", folder):
        return ""
    try:
        for file in os.listdir(folder):
            stem, extension = os.path.splitext(file)
            if (
                name.lower() in (stem.lower(), file.lower())
                and DOWNLOADED.search(extension)
                and (
                    re.search(r"[\\/](?:downloads?|temp|tmp)(?:[\\/]|$)", folder, re.I)
                    or os.path.exists(os.path.join(folder, file) + ":Zone.Identifier")
                )
            ):
                return file
    except OSError:
        pass
    return ""


def _stays_in_explorer(source: Target, destination: Target | None) -> bool:
    """Dragging a file from one folder to another can be taken back.

    Dragged onto a web page, into a mail or chat, onto a program or into the recycle bin, it would
    be sending, starting or deleting.
    """
    # the tree on the left also shows other folders than the window; and never drag Morph's own
    # folder away
    if source.role == "treeitem" or source.element.strip().lower() == ROOT.name.lower():
        return False
    return (
        isinstance(destination, Target)
        and destination.readable
        and destination.process.lower() == "explorer.exe"
        and destination.role in ("listitem", "treeitem", "list", "tree", "pane", "tabitem")
        and not any(
            pattern.search(x)
            for x in (source.element, source.title, destination.element, destination.title)
            for pattern in (RECYCLE_BIN, SHARED)
        )
        and not RUNNABLE.search(destination.element)
    )


def is_user_folder(path: str) -> bool:
    """Does this folder, with links resolved, really lie in the user's desktop, documents,
    downloads, pictures, music or videos?

    Never the startup folder, AppData or anything else. If OneDrive has redirected them, only they
    themselves count: Windows does not tell whether a folder inside is shared.
    """
    real = os.path.realpath(path)
    parts = os.path.relpath(real, os.path.realpath(os.path.expanduser("~"))).lower().split(os.sep)
    in_cloud = parts[0].startswith("onedrive")
    parts = parts[1:] if in_cloud else parts
    return (
        os.path.isdir(real)
        and bool(parts)
        and parts[0] in USER_FOLDERS
        and not (in_cloud and len(parts) > 1)
        and not any(
            part.startswith(".") or SHARED.search(part) or RECYCLE_BIN.search(part)
            for part in parts
        )
        and not (real + os.sep).lower().startswith(os.path.realpath(ROOT).lower() + os.sep)
    )


def _onedrive_folder(path: str) -> str:
    """The OneDrive folder in which this path really lies ("onedrive", "onedrive - company"),
    otherwise empty.
    """
    first = (
        os.path.relpath(os.path.realpath(path), os.path.realpath(os.path.expanduser("~")))
        .lower()
        .split(os.sep)[0]
    )
    return first if first.startswith("onedrive") else ""


def moves_within_own_folders(source: str, destination: str, target: Target) -> bool:
    """Does the file surely come from an ordinary folder of the user and end up in one?

    source and destination are what the two Explorer windows show. The name in the window is not
    enough: Windows shows "Google Chrome" without .lnk, and "Homework" can be shared with others.
    Moving to OneDrive means uploading, also into an ordinary folder: without a card only within the
    same OneDrive.
    """
    if not source or not destination:
        return False
    goal = destination
    if target.role == "listitem":
        same = [
            entry
            for entry in os.listdir(destination)
            if entry.lower() == target.element.lower()
            or os.path.splitext(entry)[0].lower() == target.element.lower()
        ]
        if len(same) != 1:
            return False
        goal = os.path.join(destination, same[0])
    elif target.role not in ("list", "pane"):
        return False
    return (
        is_user_folder(source)
        and is_user_folder(goal)
        and os.path.realpath(goal) != os.path.realpath(source)
        and _onedrive_folder(goal) in ("", _onedrive_folder(source))
    )


def _is_silent_program(process: str, rules: Rules, data: dict | None) -> bool:
    """A program that tells Windows nothing about its buttons and in which a wrong click does no
    harm (a calculator emulator).

    Only what regeln.toml lists under stumme_programme: an unknown silent program could be a chat or
    a shop.
    """
    return (
        process in rules.stumme_programme
        and process not in rules.browser
        and process not in rules.enter_sendet
        and process not in TERMINALS
        and process not in (data or {}).get("getippt_in", ())
    )


# "Replace the file in the destination" in the Explorer: what was there is gone afterwards. The
# button is not in erst_fragen, because "Replace" is something ordinary in Word
OVERWRITES = re.compile(r"(?<!\w)(?:ersetzen|überschreiben|replace|overwrite)(?!\w)")


def _check_button(target: Target, rules: Rules, process: str, data: dict | None = None) -> Verdict:
    # in the browser: only ask after typing (see check)
    if not target.readable and process not in rules.browser:
        return Verdict(
            ASK,
            "Windows sagt nicht, was hier liegt",
            harmless=_is_silent_program(process, rules, data),
        )
    # in a web page, the page decides what is called a menu
    if target.view_only and not (target.role == "menuitem" and process in rules.browser):
        return Verdict(ALLOWED)
    name = normalized(target.element)
    if process in START_SEARCH and target.role in BUTTON_ROLES and RUNNABLE.search(name):
        return Verdict(ASK, f"startet {target.element[:60]}", waits=True)
    if name and (
        process == "explorer.exe"
        and normalized(target.title)
        and target.role in ("listitem", "treeitem")
        or process in MAIL_APPS
        and (
            target.role == "treeitem"
            or target.role in ("listitem", "dataitem")
            and len(name.split()) >= 4
        )
    ):
        # This is what a file, a folder or a mail is called ("Orders 2026", "Digitec, your order is
        # on its way"), not a button: whatever does something there is a menu item or a button.
        # Programs have been checked already. Not in the taskbar: its jump lists also have entries
        # that do something
        return Verdict(ALLOWED)
    if (
        process == "explorer.exe"
        and target.role in BUTTON_ROLES - {"listitem"}
        and OVERWRITES.search(f"{name} {normalized(target.visible)}")
    ):
        return Verdict(ASK, "überschreibt Dateien", waits=True)
    if target.role in BUTTON_LIKE or target.role in ASK_IF_UNNAMED:
        verdict = _check_label(name, target, rules, process) or _check_label_words(
            name, target, rules, process
        )
        if verdict is not None:
            return verdict
    if (
        target.role in CALL_ROLES
        and (
            process in CAN_CALL
            or process in rules.browser
            and CHAT_TITLE.search(normalized(target.title))
        )
        and (verdict := _check_call_button(target, data)) is not None
    ):
        return verdict
    # no click sends anything here, but a button without a name may start or close something
    if process in TERMINALS | START_SEARCH:
        return (
            Verdict(ASK, "Windows sagt nicht, was hier liegt")
            if target.role in BUTTON_ROLES
            and not re.search(r"\w", f"{name}{normalized(target.visible)}")
            else Verdict(ALLOWED)
        )
    if process in rules.enter_sendet and target.role in ASK_IF_UNNAMED and not name:
        return Verdict(ASK, UNNAMED, sends="vielleicht")
    return Verdict(ALLOWED)


def _check_label(name: str, target: Target, rules: Rules, process: str) -> Verdict | None:
    """What a button must never be called, and what always asks: extensions, emptying the bin."""
    # The name (aria-label) and the visible text, both in full: a page can call "Buy now"
    # "Next", or hide it behind long filler
    for text in (name, normalized(target.visible)):
        if word := _never_word(text[:160], rules, target):
            return Verdict(FORBIDDEN, f"Knopf '{target.element[:60]}' ({word})")
        # ask with long content (lists, paragraphs), never with buttons
        if len(text) > 160 and (word := _never_word(text, rules, target)):
            return Verdict(
                ASK
                if target.role in ("text", "listitem", "dataitem", "treeitem", "pane", "document")
                else FORBIDDEN,
                f"Knopf '{target.element[:60]}' ({word})",
            )
    if (
        process in rules.browser
        and target.role in BUTTON_ROLES
        and any(EXTENSION.search(label) for label in (name, normalized(target.visible)))
    ):
        return Verdict(ASK, f"installiert eine Erweiterung ({target.element[:40]})", waits=True)
    if target.role in BUTTON_ROLES and any(
        EMPTIES_BIN.search(label) for label in (name, normalized(target.visible))
    ):
        return Verdict(ASK, f"Knopf '{target.element[:60]}' (empty)", waits=True, word="empty")
    return None


def _check_label_words(name: str, target: Target, rules: Rules, process: str) -> Verdict | None:
    """A word in the label for which regeln.toml says "ask first"."""
    # Long texts are content, not a label; a button has a short name.
    for text in (name, normalized(target.visible)):
        # a whole sentence is a title, or a chat in a list
        short = (
            target.role in ("button", "splitbutton", "menuitem", "checkbox", "image", "custom")
            or (len(text) <= 60 and len(text.split()) <= LABEL_WORDS_MAX)
            or (target.role == "hyperlink" and len(text.split()) <= LABEL_WORDS_MAX)
        )
        # "run.py", "delete.ts", "www.post.ch": the name of a file or a site does not say what
        # the click does
        if target.role in NAME_ROLES | {"tabitem", "text"} and not DOWNLOADED.search(text):
            text = DOTTED_NAME.sub(" ", text)
        if (
            word := find_word(
                text,
                rules.erst_fragen
                if process not in DOCUMENT_APPS
                else [
                    label_word for label_word in rules.erst_fragen if label_word != "formatieren"
                ],
            )
            if short
            else _button_word_in(text)
        ):
            if (
                CLEARS_SEARCH.fullmatch(text)
                or (text in ("zurücksetzen", "reset") and process in CLOCK_AND_CALCULATOR)
                or (
                    text == "ok"
                    and process in PAINT_APPS
                    and not DELICATE_TITLE.search(target.title)
                )
            ):
                continue
            start = process == "explorer.exe" and word in ("ausführen", "run")
            # what it does may only be in the visible label, not in the name
            both = f"{name} {normalized(target.visible)}"
            delicate = find_word(both, INSTALLING) or (
                word in PLAIN_YES
                and process not in rules.browser
                and (DELICATE_TITLE.search(target.title) or INSTALLER.search(process))
            )
            # this is how one cancels a subscription too
            return Verdict(
                ASK,
                f"Knopf '{target.element[:60]}' ({word})",
                waits=bool(find_word(both, DELETING))
                or start
                or bool(delicate)
                or word in ("abbestellen", "unsubscribe"),
                sends="ja" if find_word(both, SENDING) else "",
                word=word,
            )
    return None


def _check_call_button(target: Target, data: dict | None) -> Verdict | None:
    """A button that calls somebody."""
    from ..desktop.buttons import places_call

    wanted = (data or {}).get("anruf_gewollt")
    # it rings at the other end at once: like the tool `anruf`
    if (places_call(target.element) or places_call(target.visible)) and not (
        callable(wanted) and wanted()
    ):
        return Verdict(ASK, UNREQUESTED_CALL, waits=True)
    return None


def _button_word_in(text: str) -> str:
    """The word that turns a long label into a button, otherwise ""."""
    if len(text) > 120 or len(text.split()) > 14 or TELLS.search(text) or not SERIOUS.search(text):
        return ""
    match = ACTION_FIRST.search(text) or ACTION_LAST.search(text)
    return match["wort"] if match else ""


# "Place your order" is "Place order"
_FILLER = re.compile(
    r"(?<!\w)(?:your|my|our|the|this|dein\w*|mein\w*|ihre?n?|unsere?n?|die|den|das|diese[ns]?) "
)


def _never_word(text: str, rules: Rules, target: Target) -> str:
    """The word because of which Morph never clicks here, otherwise "".

    It does not count where people surely only talk about it.
    """
    text = OTHER_MEANING.sub(" ", text)
    word = next(
        (
            candidate
            for variant in (text, _FILLER.sub("", text))
            if (
                candidate := find_word(variant, rules.nie_druecken)
                or next((x for x in rules.nie_druecken_teile if x in variant), "")
            )
        ),
        "",
    )
    return (
        ""
        if word
        and (
            NO_PURCHASE.fullmatch(text)
            or target.process.lower() in CODE_EDITORS
            and BRANCH.match(text)
            or _is_just_a_title(text, target, rules)
        )
        else word
    )


def _is_just_a_title(text: str, target: Target, rules: Rules) -> bool:
    """A result of a search engine or a mail in the list, with a title of several words.

    In an open mail, links like "Pay invoice now" stay blocked.
    """
    title, name = normalized(target.title), len(text.split())
    return target.process.lower() in rules.browser and (
        name >= 3
        and target.role in NAME_ROLES
        and bool(SEARCH_ENGINE_TITLE.search(title))
        or name >= 4
        and target.role in NAME_ROLES - {"hyperlink"}
        and bool(INBOX_TITLE.search(title))
    )


def _site_name(host: str) -> str:
    """The name of a site: "www.digitec.ch" and "www.digitec.co.uk" are "digitec",
    "digitec.foreign.example" is "foreign".
    """
    parts = host.lower().rstrip(".").split(".")
    if (
        len(parts) > 2
        and len(parts[-1]) == 2
        and parts[-2] in ("co", "com", "org", "net", "ac", "gov", "edu")
    ):
        parts = parts[:-1]
    return parts[-2] if len(parts) > 1 else ""


def _only_their_words(url_parts: SplitResult, spoken: str) -> bool:
    """A search (?q=...) on a site the user has just named, with nothing but the user's own words.

    "Search Digitec for a monitor": then nothing from the screen is in it. A site the user did not
    name asks: otherwise a text in the browser could have the user's last sentences ("my test was
    positive") sent to a foreign address. Other parameters (?id=, ?confirm=) ask too, and so does
    everything after the #.
    """
    if (
        url_parts.fragment
        or not url_parts.query
        or len(url_parts.query) > 120
        or len(url_parts.path) > 60
    ):
        return False
    parameters = parse_qsl(url_parts.query, keep_blank_values=True)
    words = re.findall(r"\w+", normalized(spoken))
    if (
        not parameters
        or not all(k.lower() in SEARCH_PARAMETERS for k, _ in parameters)
        or has_payment_data(url_parts.query)
        or _site_name(url_parts.hostname or "") not in words
    ):
        return False
    # only words: something could be hidden in dots and dashes as well
    if not all(re.fullmatch(r"\w+(?:[ .,'+-]\w+)*", normalized(value)) for _, value in parameters):
        return False

    # numbers exactly, words also inflected ("Monitor" for "Monitore")
    def is_theirs(word: str) -> bool:
        return word in words or (
            len(word) >= 4
            and word.isalpha()
            and any(
                len(typed_word) >= 4
                and abs(len(typed_word) - len(word)) <= 2
                and (typed_word.startswith(word) or word.startswith(typed_word))
                for typed_word in words
            )
        )

    return all(
        is_theirs(word) for _, value in parameters for word in re.findall(r"\w+", normalized(value))
    )


def _named_by_user(url_parts: SplitResult, host: str, spoken: str) -> bool:
    """The user's own page on this PC, still being built: "Open localhost 3000".

    Only the user can name it, with its port, and only the start page opens: behind a path or a ?
    there could be something that sets off an action. Other devices in the network (router, printer)
    stay blocked.
    """
    return (
        host in ("localhost", "127.0.0.1")
        and bool(re.search(r"(?<!\w)lo[ck]al\s?host(?!\w)|127\.0\.0\.1", spoken, re.I))
        and (url_parts.port is None or str(url_parts.port) in re.findall(r"\d+", spoken))
        and url_parts.path in ("", "/")
        and not url_parts.query
        and not url_parts.fragment
    )


# Not forbidden, only the wrong way: Claude can go on by itself here. Before, it was told that the
# user has to do this, even for "ms-settings:sound"
WAYS_OUT = {
    "nur Webseiten mit http oder https": "`webseite` öffnet nur Seiten im Netz. Programme und die "
    "Windows-Einstellungen öffnen Sie mit `oeffne` und ihrem "
    "Namen, danach klicken Sie weiter; Dateien und Ordner im "
    "Explorer.",
    "keine gültige Adresse": "Schreiben Sie die Adresse richtig, oder suchen Sie danach.",
    "Adresse mit Anmeldedaten": "Öffnen Sie dieselbe Adresse ohne Namen und Passwort darin.",
    "kein Terminal vorn": "Holen Sie das Terminal zuerst mit `fenster` (platz vorn) nach vorn.",
    "kein Name": "Geben Sie den Namen an.",
    "unbekannte Taste": "Schreiben Sie die Taste anders, etwa Return, Escape oder ctrl+s.",
}


def way_out(verdict: Verdict) -> str:
    """What Claude can do itself instead, if something does not work this way but is not forbidden.

    "": it is forbidden and stays with the user.
    """
    return WAYS_OUT.get(verdict.reason, "") if verdict.kind == FORBIDDEN else ""


def as_browser_reads(url: str) -> str:
    r"""The way a browser reads the address.

    In front of ? and # a backslash is a slash ("https://evil.example\\.google.com" leads to
    evil.example), and line breaks are dropped.
    """
    url = re.sub(r"[\t\r\n]", "", url).strip()
    front = re.split(r"[?#]", url, maxsplit=1)[0]
    return front.replace("\\", "/") + url[len(front) :]


# Somebody else reads along here even on a known site: forms, pages and scripts that anybody can
# create, logins that return to a foreign app, and redirects
READ_BY_OTHERS = re.compile(r"(?:^|\.)(?:forms|sites|script|login|customervoice)\.")
READ_BY_OTHERS_PATH = re.compile(
    r"/formresponse(?![\w-])|/macros/|/oauth|^/(?:url|redirect|translate|l|amp/.*)/?$", re.I
)


def _is_known(host: str, rules: Rules) -> bool:
    """A site from freie_seiten or one of its subdomains, except those that may belong to somebody
    else.
    """
    return any(
        host == site or host.endswith("." + site) and not READ_BY_OTHERS.search(host)
        for site in rules.freie_seiten
    )


def _leads_on(url_parts: SplitResult, rules: Rules) -> bool:
    """Does this known site perhaps pass the extra part on to a foreign one?

    By its path, or because it contains a foreign address itself ("redirect_uri=https%3A%2F%2F...").
    An address that is only searched for goes nowhere.
    """
    extra = f"{url_parts.query}#{url_parts.fragment}"
    for _ in range(4):
        extra = unquote(extra)
    return (
        bool(READ_BY_OTHERS_PATH.search(unquote(url_parts.path)))
        or url_parts.path != "/search"
        and not all(
            _is_known(linked_host, rules)
            for linked_host in re.findall(r"https?:[\\/]+([^\\/?#&\s]*)", extra.lower())
        )
    )


def _real_host(host: str) -> str:
    r"""The host for the card.

    With a Cyrillic "\u0456", "g\u0456thub.com" looks like the real one: then the card shows what
    the browser really calls.
    """
    if all(not char.isalpha() or unicodedata.name(char, "").startswith("LATIN") for char in host):
        return host
    try:
        return host.encode("idna").decode()
    except UnicodeError:
        return host.encode("ascii", "backslashreplace").decode()


def _check_address(url: str, rules: Rules, spoken: str = "", helper: bool = False) -> Verdict:
    """Check a web address.

    helper: a browser helper of the swarm. It only knows its part of the task and sees neither the
    screen nor an account of the user, so hardly anything can leave in an address that is not
    already in the task. That is why it opens every ordinary address without a card: before, there
    were fourteen such cards in one afternoon.
    """
    try:
        url_parts, raw = urlsplit(as_browser_reads(url)), urlsplit(url.strip()).netloc
        host = (url_parts.hostname or "").lower().rstrip(".")
        _ = url_parts.port
    except ValueError:
        return Verdict(FORBIDDEN, "keine gültige Adresse")
    if url_parts.scheme not in ("http", "https") or not host:
        return Verdict(FORBIDDEN, "nur Webseiten mit http oder https")
    if any(host == site or host.endswith("." + site) for site in rules.gesperrte_seiten):
        return Verdict(FORBIDDEN, f"{host} ist gesperrt")
    if "@" in url_parts.netloc + raw:
        return Verdict(FORBIDDEN, "Adresse mit Anmeldedaten")
    # a name with something else in it: it is not certain what the browser makes of it
    if not re.fullmatch(r"[\w.-]+|[\da-f:.]+", host):
        return Verdict(FORBIDDEN, "keine gültige Adresse")
    if is_internal(host):
        return (
            Verdict(ALLOWED)
            if _named_by_user(url_parts, host, spoken)
            else Verdict(FORBIDDEN, "Adresse im eigenen Netz")
        )
    free = (
        _is_known(host, rules)
        and not _leads_on(url_parts, rules)
        or host.removeprefix("www.") in SEARCH_ENGINES
        and url_parts.path == "/search"
        and not url_parts.fragment
    )
    if (
        len(url_parts.path) > 200
        or len(host) > 80
        or len(url_parts.query) + len(url_parts.fragment) > 300
    ):
        return Verdict(ASK, "lange Adresse, darin könnten Daten stecken", waits=True)
    if helper:
        return _check_helper_address(url_parts, host)
    if (
        not free
        and spoken
        and not DATA_CHUNK.search(f"{host}{url_parts.path}")
        and _only_their_words(url_parts, spoken)
    ):
        return Verdict(ALLOWED)
    if not free and (
        url_parts.query
        or url_parts.fragment
        or len(url_parts.path) > (120 if READABLE_PATH.fullmatch(url_parts.path) else 60)
        or DATA_CHUNK.search(f"{host}{url_parts.path}")
    ):
        return Verdict(
            ASK,
            f"{_real_host(host)} mit Zusätzen in der Adresse, darin könnten Daten stecken",
            waits=True,
        )
    return Verdict(ALLOWED)


def _check_helper_address(url_parts: SplitResult, host: str) -> Verdict:
    """For a browser helper: only what does something at once, or carries data out, asks."""
    extra = unquote(f"{url_parts.query}#{url_parts.fragment}")
    if PROGRAM_FILE.search(unquote(url_parts.path)):
        return Verdict(ASK, f"{_real_host(host)} lädt ein Programm herunter", waits=True)
    if (url_parts.query or url_parts.fragment) and (
        ACTING_PATH.search(unquote(url_parts.path)) or ACTING_PARAMETER.search(extra)
    ):
        return Verdict(
            ASK,
            f"{_real_host(host)}: Diese Adresse löst vielleicht gleich etwas aus",
            waits=True,
        )
    if has_payment_data(extra) or MAIL_ADDRESS.search(f"{unquote(url_parts.path)}?{extra}"):
        return Verdict(
            ASK,
            f"{_real_host(host)} mit Zusätzen in der Adresse, darin könnten Daten stecken",
            waits=True,
        )
    return Verdict(ALLOWED)


# Short addresses that rather carry data than the name of a page: "=" in the path, or a long piece
# of letters and digits
DATA_CHUNK = re.compile(r"=|(?<![\w])(?=\w*\d)(?=\w*[a-z])\w{24,}", re.I)
# only their page of results: nobody but the search engine reads what is written there
SEARCH_ENGINES = frozenset({"bing.com", "ecosia.org", "startpage.com", "qwant.com"})
# The headline of an article as an address ("/ai/openai-brings-skydive-to-the-mac"): small words
# with hyphens, at most the date in digits. Almost every news page is this long
READABLE_PATH = re.compile(
    r"(?:/(?:\d{1,4}|[a-z]{1,20}\d{0,3}(?:-(?:[a-z]{1,20}\d{0,3}|\d{1,8}))*(?:\.(?:html?|php|"
    r"aspx?))?))+/?"
)
# What can do something as soon as it opens, if there is more in the address ("/unsubscribe?u=...",
# "?action=delete"), and what downloads a program at once. Only for the helpers: everybody else asks
# about any extra part
_ACTS = (
    r"(?:unsubscribe|abmelden|abbestellen|confirm|bestaetigen|bestätigen|verify|activate|"
    r"aktivieren|delete|loeschen|löschen|cancel|kuendigen|kündigen|subscribe|abonnieren|sign-?up|"
    r"register|registrieren|log-?in|sign-?in|anmelden|"
    r"oauth\w*|authorize|checkout|bestellen|kaufen|buy|order|vote|submit|absenden|formresponse)"
)
ACTING_PATH = re.compile(rf"/{_ACTS}(?:\.\w+)?(?:/|$)", re.I)
ACTING_PARAMETER = re.compile(
    rf"(?:^|[&#?])(?:(?:action|do|cmd|op|task)=[\w-]*{_ACTS}|add[-_]?to[-_]?cart=)", re.I
)
PROGRAM_FILE = re.compile(r"\.(?:exe|msi|msix|appx|bat|cmd|ps1|scr|vbs|jar|apk|dmg|pkg)$", re.I)
MAIL_ADDRESS = re.compile(r"[\w.+-]+@[\w-]+\.\w{2,}")


def is_internal(host: str) -> bool:
    """A computer in the user's own network or this PC itself (localhost, .local, 192.168.*, 10.*,
    127.*, 169.254.* ...).
    """
    host = host.lower().rstrip(".")
    return (
        host == "localhost"
        or host.endswith((".localhost", ".local", ".lan", ".internal", ".home.arpa"))
        or _is_internal_ip(host)
    )


def _is_internal_ip(host: str) -> bool:
    import ipaddress

    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        # numbers like 2130706433 or 0x7f.1: in doubt internal
        return bool(re.fullmatch(r"[\d.]+|0x[\da-f.x]+", host))
    return not address.is_global
