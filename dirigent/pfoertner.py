"""Der Pförtner entscheidet vor jeder Aktion: erlaubt, erst fragen oder verboten.

Reine Logik ohne Windows, darum überall testbar. Das Modell schlägt nur vor, hier fällt der Entscheid. Im Zweifel
wird gefragt. Grenze, die bleibt: Sagt ein Programm Windows nicht, wie ein Knopf heisst (Spiele, Zeichenflächen),
kann der Pförtner ihn nicht erkennen; dort hängt es an der Anweisung an das Modell und an Ihrer Stopp-Taste.
Jede Aktion, die etwas am PC verändert (Klicks, Tasten, Tippen, Rollen, Ziehen, Maus bewegen, Programme und Seiten öffnen,
Fenster holen und anordnen, Bild einfügen), kommt hierher. Eine Aktion, die er nicht kennt, ist verboten.
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from .konfig import WURZEL, Regeln

ERLAUBT, FRAGEN, VERBOTEN = "erlaubt", "fragen", "verboten"
KLICKS = {"left_click", "right_click", "middle_click", "double_click", "triple_click", "left_click_drag", "klick_element"}
KNOEPFE = {"", "button", "splitbutton", "menuitem", "hyperlink", "checkbox", "listitem", "tabitem", "image", "custom",
           "group", "text", "dataitem", "treeitem", "pane"}
STARTBAR = re.compile(r"\.(exe|bat|cmd|ps1|msi|vbs|js|lnk|reg|scr|com|jar|py)\b", re.I)
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b")
ZIFFERN = re.compile(r"(?:\d[ -]?){13,19}")
# Dieselben Nummern über mehrere Zeilen verteilt: In einem einzeiligen Feld fallen eingefügte Umbrüche weg, dann stünden sie ganz da
ZIFFERNLAUF = re.compile(r"\d(?:[ \r\n-]*\d)+")
IBAN_ZEILEN = re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?:[ \r\n]*\d){11,26}(?!\d)")
# Tasten als Mengen von Tastencodes, unabhängig von Schreibweise und Reihenfolge ("windows+r" = "r+super").
TAB, ENTER, ESC, SPACE, SHIFT, CTRL, ALT, SUPER, DEL, F4, INS, HOCH, RUNTER = 9, 13, 27, 32, 16, 17, 18, 91, 46, 115, 45, 38, 40
HARMLOS = {frozenset({TAB}), frozenset({ESC}), frozenset({SHIFT, TAB})}
GETEILT = re.compile(r"\\\\|netzwerk|network|freigabe|geteilt|shared|onedrive|dropbox|google drive|meine ablage|my drive|icloud|sharepoint|polybox|nextcloud|owncloud|switchdrive|pcloud|syncthing|megasync|proton drive", re.I)  # dorthin verschieben heisst teilen
# Nur zwischen diesen Ordnern verschiebt er im Persistent-Modus ohne Karte; OneDrive nennt sie nach der Sprache von Windows
NUTZERORDNER = frozenset({"desktop", "dokumente", "documents", "downloads", "bilder", "pictures", "musik", "music", "videos"})
PAPIERKORB = re.compile(r"papierkorb|recycle|trash|gelöscht|geloescht|deleted", re.I)
FRAGE_KUERZEL = {frozenset({SUPER, 82}): "Ausführen-Fenster", frozenset({SUPER, 88}): "Systemmenü", frozenset({SUPER, 76}): "Sperren",
                 frozenset({CTRL, SHIFT, ESC}): "Task-Manager", frozenset({CTRL, ESC}): "Startmenü",
                 frozenset({CTRL, ALT, DEL}): "Sicherheitsmenü", frozenset({SUPER}): "Startmenü"}
# Windows-Taste: ohne Rückfrage nur, was Fenster ordnet oder zeigt (Pfeile, D, E, M); alles andere fragt
SUPER_FREI = {37, 38, 39, 40, 68, 69, 77}
STARTFELD = ("suche von windows", "edit", "")  # feldkennung
# Damit geht nur etwas auf, das man ansieht: Startmenü und Suche (Enter dort prüft _startsuche), Einstellungen, Schnelleinstellungen, Mitteilungen, Taskansicht, Ausschnitt, Task-Manager. Nur als letzte
# Taste: Was in derselben Folge noch käme, träfe schon das andere Fenster, und das hat hier noch niemand angesehen
START_AUF = frozenset({frozenset({SUPER}), frozenset({CTRL, ESC}), frozenset({SUPER, 83}), frozenset({SUPER, 81})})
ZEIGT_NUR = START_AUF | {frozenset({SUPER, 73}), frozenset({SUPER, 65}), frozenset({SUPER, 78}), frozenset({SUPER, TAB}), frozenset({SUPER, SHIFT, 83}), frozenset({CTRL, SHIFT, ESC})}
# Der Verlauf der Zwischenablage (Win+V) zeigt alles, was der Nutzer kopiert hat, auch Passwörter: nie öffnen
VERLAUF = frozenset({SUPER, 86})
EINFUEGEN = {frozenset({CTRL, 86}), frozenset({SHIFT, INS}), frozenset({CTRL, SHIFT, 86})}
TERMINALS = {"windowsterminal.exe", "powershell.exe", "pwsh.exe", "cmd.exe", "conhost.exe", "openconsole.exe", "wezterm-gui.exe",
             "alacritty.exe", "mintty.exe", "wt.exe", "wsl.exe", "bash.exe", "ubuntu.exe", "debian.exe", "git-bash.exe", "putty.exe",
             "kitty.exe", "hyper.exe", "tabby.exe", "warp.exe", "powershell_ise.exe", "conemu.exe", "conemu64.exe", "conemuc64.exe", "cmder.exe", "mobaxterm.exe", "termius.exe",
             "ghostty.exe", "rio.exe", "securecrt.exe", "xshell.exe"}
# Beim Namen geöffnet (oeffne) wie ein Terminal behandelt: Dort führt jede Eingabe etwas aus
TERMINAL_NAME = re.compile(r"(?<![a-z])(?:power\s?shell\w*|pwsh|cmd|command prompt|eingabeaufforderung|(?:windows\s?)?terminal|wt|wsl|(?:git\s?)?bash|"
                           r"ubuntu|debian|putty|regedit|registrierungs-?editor|registry editor|mintty|alacritty|wezterm|(?:anaconda|developer) prompt)(?![a-z])")
# Immer gesperrt, auch mit einer älteren regeln.toml (install.ps1 ersetzt sie nie): der Verlauf der Zwischenablage
IMMER_GESPERRT = frozenset({"textinputhost.exe"})
BROWSER_ALT = frozenset({68, 69, 70})  # Alt+D, E und F gehören dem Browser: Adresszeile und Menü
# Die Suche von Windows: Enter startet dort das Gefundene
STARTSUCHE = frozenset({"searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "searchapp.exe"})
# Hier ist Enter nur ein neuer Absatz, wie das Dokument auch heisst
SCHREIBPROGRAMME = frozenset({"notepad.exe", "notepad++.exe", "wordpad.exe", "winword.exe", "onenote.exe", "soffice.bin", "obsidian.exe"})
DOKUMENTE = SCHREIBPROGRAMME | {"excel.exe", "powerpnt.exe", "code.exe", "cursor.exe"}  # hier heisst Formatieren Schrift, Zellen und Einzüge, nie ein Laufwerk
NAME_MIT_PUNKT = re.compile(r"(?<![\w.])[\w-]+(?:\.[\w-]+)*\.[a-z]\w{0,4}(?![\w.])")
MAIL = {"outlook.exe", "olk.exe", "thunderbird.exe", "hxoutlook.exe", "hxmail.exe"}
MAIL_TITEL = re.compile(r"(?<!\w)(?:gmail|outlook|posteingang|inbox|(?:e-?)?mail|proton mail|webmail)(?!\w)")
# Chats, in denen Umschalt+Enter sicher nur eine neue Zeile macht: als Programm, im Browser nach dem Titel der Seite oder dem Namen des Felds
CHAT_PROGRAMME = frozenset({"slack.exe", "discord.exe", "whatsapp.exe", "whatsapp.root.exe", "whatsappdesktop.exe", "telegram.exe", "ms-teams.exe", "teams.exe", "signal.exe", "claude.exe",
                            "chatgpt.exe", "messenger.exe", "instagram.exe", "zoom.exe", "webex.exe", "skype.exe", "element.exe", "threema.exe"})
CHAT_TITEL = re.compile(r"(?:^|[-\u2013\u2014|·] |\) )(?:slack|discord|whatsapp(?: web| business)?|claude|chatgpt|(?:google )?gemini|(?:microsoft )?copilot|microsoft teams|messenger|"
                        r"telegram(?: web)?)(?= [-\u2013\u2014|·]|$)")
# Seiten, auf denen Geschriebenes an andere geht, auch wenn Windows weder Feld noch Knopf nennt. Es zählt nur ihr Name als eigenes Stück am Anfang oder Schluss des Titels ("Instagram \u2022 Direct",
# "(3) Nachrichten | LinkedIn", "Startseite / X"), nie mitten in einem Satz ("Instagram einfach erklärt - YouTube")
LEUTE = re.compile(r"(?:instagram|facebook|linkedin|xing|reddit|mastodon|bluesky|tiktok|snapchat|twitter|pinterest|tumblr|quora|gutefrage|stack overflow|nextdoor|disqus|messenger)(?:\.\w+)?")
FORUM = re.compile(r"(?:^|: |\s)r/\w+| on reddit\b|\w*forum\b|\bforen\b|\b(?:community|message ?board|diskussionen|discussions)\b|\b(?:issue|pull request|discussion) #?\d+")
KEIN_FORUM = re.compile(r"wikipedia|youtube|google[ -]suche|google search|bing|duckduckgo|(?:google )?(?:docs|maps|drive)|netflix|spotify")
KI = frozenset({"claude.exe", "chatgpt.exe"})
HUELLEN = frozenset({"applicationframehost.exe", "msedgewebview2.exe"})  # Rahmen, in dem ein anderes Programm steckt, oft ein Chat
BEFEHLSFELD = re.compile(r"befehl|command|konsole|console|shell|eingabeaufforderung")  # in einem unbekannten Programm vielleicht ein Terminal: Dort führt auch Einfügen aus
# Dasselbe im Browser: Cloud Shell, Codespaces, Proxmox, die Entwicklerwerkzeuge. Nennt Windows das Feld nicht, zählt der Titel der Seite
KONSOLE = re.compile(r"(?<![a-z])(?:befehl|command|kommando|konsole|console|shell|terminal|eingabeaufforderung)")
KONSOLENSEITE = re.compile(r"(?<![\w-])(?:cloud ?shell|web ?terminal|(?:proxmox|serielle|serial|vnc) ?(?:console|konsole)|ttyd|wetty|webssh|novnc|guacamole)(?![\w-])|^[\w.-]+@[\w.-]+: ?[~/]")
CHAT_FELD = re.compile(r"(?<!\w)(?:chatgpt|claude|gemini|copilot)(?!\w)")
# Ein Tab hinter einem Umbruch gehört zu einer Tabelle oder zu eingerücktem Code und führt nicht ins nächste Feld eines Formulars
TAB_IM_TEXT = re.compile(r"[\r\n].*\t", re.S)
KNOPF_TYPEN = {"button", "splitbutton", "menuitem", "hyperlink", "checkbox", "listitem", "tabitem"}
UNBENANNT_FRAGEN = {"button", "splitbutton", "menuitem", "hyperlink", "image", "custom", "group", "listitem", "document"}
RUFT = CHAT_PROGRAMME | HUELLEN | {"phoneexperiencehost.exe"}  # hier klingelt es bei jemandem, wenn man auf "Anrufen" drückt; das letzte ist die Smartphone-Verbindung von Windows
RUFT_TYPEN = {"button", "splitbutton", "menuitem", "hyperlink", "image", "custom", "group", ""}  # so nennt Windows einen Knopf, der jemanden anruft; ein Eintrag der Liste öffnet nur das Gespräch
EDIT_TYPEN = {"edit", "combobox", "document"}
BEHAELTER = {"document", "pane", "group", "custom", "text", "image", "window", ""}  # sagen nicht, was genau unter der Maus liegt
# Nach der Sperrliste (gesperrte Fenster) ohne weitere Rückfrage: lesen, rollen, Maus bewegen, Fenster holen und anordnen
OHNE_RUECKFRAGE = frozenset({"scroll", "mouse_move", "fenster", "ordne", "elemente", "markierung"})
# Felder für Karten- und Kontodaten nach ihrem Namen (Windows nennt kein autocomplete): nie tippen, auch mit
# "Zahlwörter-Sperre aus" (dann ist eine Seite "Checkout" nicht mehr als ganzes Fenster gesperrt, diese Felder aber schon)
KARTENFELD = re.compile(r"(?<!\w)(?:karten ?nummer|kartennr|karteninhaber\w*|kreditkarte\w*|debitkarte\w*|karten ?prüf\w*|"
                        r"card ?number|card ?holder|name on card|credit ?card|debit ?card|cvc2?|cvv2?|csc|security code|"
                        r"sicherheitscode|iban|konto ?nummer|kontonr|account number|ablaufdatum|expiry|expiration date|"
                        r"cc-?(?:num|number|exp|csc|name))(?!\w)")
# Die Adresszeile des Browsers: Was dort steht, wird beim Enter geprüft wie das Werkzeug `webseite` (ganze Adresse, nicht das
# letzte getippte Stück). Chrome, Edge, Brave, Firefox, deutsch und englisch.
ADRESSFELD = re.compile(r"(?<!\w)(?:adress- und suchleiste|adress(?:leiste|zeile)|address (?:and search )?bar|address field|"
                        r"adresse eingeben|enter (?:an )?address|enter (?:a )?(?:web address|url))(?!\w)")
# Der Text einer Mail im Browser (Gmail, Outlook im Web): Dort macht Enter nur einen Absatz, senden tut erst der Knopf oder Strg+Enter
MAILTEXT = re.compile(r"^(?:nachrichtentext|message body)(?:,|$)")
# "@Name" oder "+Name" öffnet in Gmail eine Liste, aus der Enter einen Empfänger hinzufügt
MAIL_ERWAEHNT = re.compile(r"(?<!\w)[@+]\w")
# Felder im Browser, die nur suchen: dort lädt Enter wie bei "Suchen" eine Trefferseite
SUCHBEGRIFF = re.compile(r"^(?:suchbegriffe?|suchwort|suchwörter|stichwort|search terms?|search query|search for)\b")
# In einem Chat: das Feld, in dem man eine Person oder einen Kanal sucht (Strg+K), nie das für die Nachricht
SUCHT_DORT = re.compile(r"^(?:quick ?switcher|schnell(?:wechsler|umschalter|wechsel|auswahl|suche)|such\w*|search\w*|find|finden|filter\w*|abfrage|query|jump to|springen? zu|gehe? zu|go to|wohin möchte\w*|where would you like)(?!\w)|"
                        r"(?<!\w)(?:suchen|durchsuchen|finden|filtern|sucheingabefeld|suchfeld|suchleiste|search (?:box|bar|field|input))$")
# Dasselbe in jedem Programm und auf jeder Seite, enger gefasst: "Suche", "Downloads durchsuchen", "Search mail", "Find in page". Enter sucht dort nur
SUCHT = re.compile(r"^(?:such\w*|search\w*|find|finden|filter\w*|jump to|wonach suchst)(?!\w)|(?<!\w)(?:durchsuchen(?!\w)|(?:suchen|sucheingabefeld|suchfeld|suchleiste|to search|search (?:box|bar|field|input))$)")
IM_WEB = re.compile(r"(?<!\w)(?:im|the) (?:web|internet)(?!\w)")  # bei Claude und ChatGPT heisst so das Feld für den Prompt, wenn sie im Netz suchen sollen
# Beginnt der Name so, geht der Text an jemanden, auch wenn der Kanal "#suche" heisst
AN_VORN = re.compile(r"^(?:nachricht|message|antworte?n?|reply|kommentar|comment|schreib\w*|write)(?!\w)(?![^#@]*suchen$)")
# "Zielort eingeben" ist keine Nachricht, auch wenn "eingeben" in regeln.toml dafür steht
ANGABE = re.compile(r"(?<!\w)(?:ort|plz|postleitzahl|stadt|adresse|haltestelle|bahnhof|startpunkt|startort|abfahrtsort|abflugort|ziel|zielort|reiseziel)(?!\w)")
AN_JEMANDEN = re.compile(r"[@#]|(?<!\w)(?:nachricht|message|antwort\w*|reply|kommentar\w*|comment|schreib\w*|write)(?!\w)")
# So heisst die Suche in Adressen (?q=..., ?query=...)
SUCHFELDER = frozenset({"q", "query", "search", "search_query", "suche", "suchbegriff", "s", "k", "keyword", "keywords", "term"})  # nie "text": damit füllen Seiten Nachrichten vor
# "Einfügen" / "Paste" im Kontextmenü oder im Menü des Browsers
EINFUEGE_NAME = re.compile(r"^(?:(?:als |ohne |unformatiert\w* |nur )*(?:text )?einfügen|einfügen\b.*|paste\b.*)$")
# Gespeicherte Passwörter und Karten im Autofill-Fenster des Browsers ("Anna, ••••••••", "Visa •••• 1234")
AUTOFILL = re.compile(r"\w[^\u2022\u25cf\u2219\u22c5*]*(?:[\u2022\u25cf\u2219\u22c5*]\s?){4,}|(?<!\w)(?:gespeicherte\w* (?:passw\w+|karten?)|passwort (?:verwenden|einsetzen)|"
                      r"use (?:saved )?(?:password|card)|saved (?:password|card)s?|passkey verwenden|use (?:a )?passkey)(?!\w)")
# Knöpfe, die endgültig löschen: mit Opus die wartende Karte statt des Countdowns
LOESCHEN = {"löschen", "delete", "entfernen", "remove", "leeren", "formatieren", "format", "zurücksetzen", "reset", "deinstallieren",
            "uninstall", "in den papierkorb", "move to trash", "move to bin", "discard", "nicht speichern", "don't save", "dont save"}
# Diese davon laufen gleich, wenn der Nutzer selbst genau das verlangt hat ("Speicher es nicht"); die übrigen warten immer (verlangt.py)
SELBST_GENUEGT = frozenset({"zurücksetzen", "reset", "discard", "nicht speichern", "don't save", "dont save"})
# Fremde Programme und mehr Rechte: immer die wartende Karte
EINRICHTEN = frozenset({"installieren", "install", "zulassen", "allow", "erlauben"})
# Was nach aussen geht und dort bleibt: nur mit einem Ja des Nutzers, sei es an der Karte oder schon in seinem Auftrag
SENDET = frozenset({"senden", "send", "send now", "abschicken", "absenden", "submit", "einreichen", "abgeben", "post", "posten", "publish", "veröffentlichen",
                    "antworten senden", "bewerben", "apply", "kündigen"})
HINAUS = SENDET | {"teilen", "share", "hochladen", "upload", "push", "merge", "sync"}
# Zeit und Rechnen: Zurücksetzen nimmt dort nichts weg, was bleibt. Einen Wecker löschen schon, darum nur dieses Wort
LEERT = re.compile(r"(?<!\w)empty (?:the )?(?:recycle bin|trash|bin)(?!\w)")  # das englische "Papierkorb leeren"; "empty" allein ist auch ein gewöhnliches Wort
LEERT_SUCHE = re.compile(r"(?:suchanfrage|sucheingabe|suchbegriff|suchtext|suchfeld) (?:löschen|leeren|entfernen|zurücksetzen)")  # das Kreuz im Suchfeld: Weg ist nur, was man gleich neu tippt
ZEIT_UND_RECHNEN = frozenset({"time.exe", "calculatorapp.exe", "calculator.exe", "calc.exe", "win32calc.exe"})
MALEN = frozenset({"mspaint.exe"})  # dort bestätigt OK nur Grössen und Farben, und Strg+Z nimmt es zurück
WORTE_MAX = 6  # so viele Wörter hat eine Beschriftung höchstens ("Für alle Teilnehmer löschen"), mehr ist Inhalt
# Ausser es liest sich auch dann wie ein Knopf ("Konto und alle gespeicherten Daten endgültig löschen", "Delete my account and all of its data"): vorn oder hinten, was es tut, und dazu,
# dass es um das eigene Konto, um alles oder um jetzt geht. Eine Frage, eine Nachricht oder ein Titel ("So löschen Sie ...") tut das nicht
TUT_VORN = re.compile(r"^(?:ja,? |yes,? )?(?P<wort>delete|remove|uninstall|submit|send|publish|unsubscribe|confirm|reset) ")
TUT_HINTEN = re.compile(r" (?P<wort>löschen|entfernen|leeren|zurücksetzen|deinstallieren|formatieren|kündigen|abbestellen|senden|abschicken|absenden|einreichen|veröffentlichen|bewerben|bestätigen|"
                        r"delete|remove|unsubscribe|submit|send|publish)[.!]?$")
TUT_ERNST = re.compile(r"(?<!\w)(?:endgültig|dauerhaft|für immer|unwiderruflich|permanently|forever|jetzt|sofort|now|immediately|my|your|mein\w*|dein\w*|alle\w*|all|konto|account|abo|abonnement|subscription|"
                       r"mitgliedschaft|membership)(?!\w)")
ERZAEHLT = re.compile(r"[?|\u203a\u00bb\n]|[:,.] | [-\u2013\u2014] |https?:|\d{1,2}:\d\d|(?<!\w)(?:wie|so|warum|wann|was|wer|how|why|when|what|who|ich|du|er|wir|kannst|könntest|will|wollte|soll\w*|hat|habe|i|we|you|he|she|can|could|will|would|"
                      r"should|bitte|please)(?!\w)")
# Was ein Wort aus nie_druecken oder nie_druecken_teile enthält und doch nichts kauft. "Abbestellen" steht in erst_fragen, kam dort aber nie an, weil "bestellen" darin steckt
MEINT_ANDERES = re.compile(r"(?<!\w)(?:abbestell\w*|git:? checkout(?!\w))")
KEIN_KAUF = re.compile(r"(?:(?:meine|ihre|deine|alle|letzte|frühere) )?bestellungen(?: (?:ansehen|anzeigen))?|weiter einkaufen|einkauf fortsetzen")
BRANCH = re.compile(r"checkout (?:to|branch|detached|commit|tag)(?!\w)")  # "Checkout to...": In einem Editor wechselt das den Branch
SCHREIBT_CODE = frozenset({"code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "githubdesktop.exe"})
# Die Treffer einer Suchmaschine und die Zeilen im Posteingang: Ein Klick öffnet dort nur, was so heisst ("Monitore online kaufen | Digitec", "Digitec, Ihre Bestellung ist unterwegs"), gekauft wird dort nichts.
# Im Shop selbst bleibt jedes dieser Wörter gesperrt
SUCHMASCHINE = re.compile(r"(?:^|[-\u2013\u2014|] )(?:google[ -]suche|google search|bing|duckduckgo|brave search|ecosia|startpage|qwant)(?= [-\u2013\u2014|]|$)")
POSTEINGANG = re.compile(r"(?<!\w)(?:gmail|outlook|posteingang|inbox|proton mail|webmail)(?!\w)")
NAMEN = frozenset({"hyperlink", "listitem", "dataitem", "treeitem"})  # Links und Zeilen in Listen; blosser Text nicht, denn so nennt Windows manchmal die Aufschrift eines Knopfs
# Ein "Ja" oder "OK" sagt nicht, wozu: Dann zählt der Titel des kleinen Fensters davor, oder dass ein Installationsprogramm fragt
BEJAHT = frozenset({"ja", "yes", "ok", "bestätigen", "confirm"})
# Ein heruntergeladenes Programm in der Leiste des Browsers ("setup.exe Datei öffnen"); herunterladen und im Ordner zeigen startet nichts
GELADENES = re.compile(r"\.(?:exe|msi|msix|appinstaller|bat|cmd|ps1|vbs|scr|jar|hta|reg|lnk)(?![\w.])", re.I)
STARTET_NICHT = re.compile(r"herunterladen|download(?!ed)|speichern|save|ordner|folder|kopier|copy|entfern|remove|lösch|delete|abbrech|cancel|verwerf|discard", re.I)
ERWEITERUNG = re.compile(r"(?<!\w)(?:erweiterung|extension|add-?on)\w* hinzufügen|(?<!\w)add (?:the )?(?:extension|add-?on)|^(?:add|zu|install) .{0,30}(?:chrome|brave|edge|firefox|opera)(?: hinzufügen)?$")  # sie liest danach jede Seite mit
FUEHRT_AUS = r"(?:javascript|file|data|vbscript)\s*:"  # so beginnt eine Adresse, hinter der keine Seite steht
STEUERZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # im Terminal sind das Tasten: Strg+O (0x0f) führt in bash die Zeile aus
HEIKLER_TITEL = re.compile(r"lösch|entfern|papierkorb|formatier|install|delet|remov|recycle|erase|\bsetup\b", re.I)
INSTALLIERT = re.compile(r"^(?:gup|msiexec|unins\w*)\.exe$|setup|install", re.I)
NACH_TIPPEN = "Windows nennt den Knopf hier nicht, und mein Text in diesem Programm ist noch nicht abgeschickt"
OHNE_NAMEN = "Windows nennt den Knopf hier nicht, und vielleicht steht im Textfeld noch etwas"
VIELLEICHT_ANRUF = "Windows nennt den Knopf hier nicht, und oben rechts ruft man in Chats jemanden an"
UNVERLANGT = "Dieser Anruf steht so nicht im Auftrag"
# Was die Suche von Windows zuoberst zeigt: "Discord, App", "Display settings, System settings", "Tools, Dateiordner". Eine Seite der Einstellungen, ein Ordner und die Suche im Netz gehen nur auf
_ERGEBNIS_ZEIGT = re.compile(r"(?<!\w)(?:systemeinstellung(?:en)?|system settings?|systemsteuerung|control panel|dateiordner|file folder)(?!\w)")
_ERGEBNIS_NETZ = re.compile(r"(?<!\w)(?:webergebnisse|web results|im web suchen|im internet suchen|search the web)(?!\w)")
_ERGEBNIS_APP = re.compile(r"(?<!\w)apps?(?!\w)")  # "App", "Desktop-App". "Anwendung" heisst dort jede .exe, auch eine heruntergeladene
_BEFEHL = re.compile(r"[\\/:|<>;&%$=]|\s-\w")  # ein Pfad, ein Befehl mit Zusätzen, eine Adresse
# Hostnamen in getipptem Text ("paypal.com", "https://www.paypal.com/..."), für den Vergleich mit gesperrte_seiten
HOSTNAME = re.compile(r"(?<![\w.-])((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63})(?![\w-])")


def tasten_text(folge) -> str:
    """Die Ziffern in einer Tastenfolge (auch vom Ziffernblock), als Text."""
    codes = [next(iter(s)) for s in folge if len(s) == 1]
    return "".join(chr(c) if 48 <= c <= 57 else str(c - 96) for c in codes if 48 <= c <= 57 or 96 <= c <= 105)


def schritte(kombi: str) -> list[frozenset[int]] | None:
    """Tastenfolge als Liste von Code-Mengen; None, wenn eine Taste unbekannt ist."""
    from .windows import TastenFehler, zerlege
    try:
        return [frozenset(s) for s in zerlege(kombi)]
    except TastenFehler:
        return None


@dataclass(frozen=True)
class Lage:
    """Was Windows über das Ziel der Aktion sagt. `lesbar` ist falsch, wenn Windows keine Antwort gab."""
    prozess: str = ""
    titel: str = ""
    element: str = ""
    typ: str = ""
    passwort: bool = False
    lesbar: bool = True
    sichtbar: str = ""  # Text, der im Knopf zu sehen ist (UIA-Kinder); eine Seite kann ihn mit aria-label anders benennen
    wert: str = ""  # nur in der Adresszeile des Browsers: was gerade darin steht
    nr: tuple = field(default=(), compare=False)  # Kennung von Windows für genau dieses Element, solange es das gibt; () heisst unbekannt
    adresse: str = field(default="", compare=False)  # der Rechner in der Adresszeile des Browsers, wo es auf ihn ankommt (werkzeuge._mit_adresse); "" heisst unbekannt
    nur_ansicht: bool = field(default=False, compare=False)  # gehört zum Rahmen des Programms: ein Menü, das nur aufklappt, ein Tab in der Leiste (uia._nur_ansicht). Wie es heisst, sagt nichts darüber, was ein Klick tut

    def gleich(self, andere: "Lage") -> bool:
        return (self.prozess, self.titel, self.element, self.typ, self.passwort, self.lesbar) == (
            andere.prozess, andere.titel, andere.element, andere.typ, andere.passwort, andere.lesbar)


_ZAEHLER = re.compile(r"\(\d+\+?\)")
_NEUES = re.compile(r"\s[-\u2013\u2014|]\s\d+\+? (?:neue[rs]?|new) (?:elemente?|nachricht(?:en)?|items?|messages?)(?=\s[-\u2013\u2014|]\s|$)")  # Slack: "Lea (DM) - Arbeit - 2 neue Elemente - Slack"


def titel_kern(titel: str) -> str:
    """Der Titel ohne das, was sich von selbst ändert: "(3) WhatsApp" und "(4) WhatsApp", "*Notiz - Editor", das drehende Zeichen vor einem Terminal, Slacks "2 neue Elemente". "#" und "@" bleiben:
    Ein Kanal ist keine Person."""
    t = glatt(titel)
    while t:
        if m := _ZAEHLER.match(t):
            t = t[m.end():].lstrip()
        elif t[0] in "*\u2022\u00b7!" or unicodedata.category(t[0]) == "So":
            t = t[1:].lstrip()
        else:
            break
    t = _NEUES.sub("", t)
    return re.sub(r"\s+", " ", _ZAEHLER.sub("", t)).strip() if MAIL_TITEL.search(t) else t  # "Posteingang (12) - ... - Gmail"


def dasselbe_ziel(vorher: Lage, jetzt: Lage) -> bool:
    """Ist es nach der Karte noch genau das, wozu der Nutzer Ja sagte? Ein Zähler im Titel ändert daran nichts, ein anderer Name schon."""
    return vorher.prozess == jetzt.prozess and (vorher.element, vorher.typ, vorher.passwort, vorher.lesbar) == (jetzt.element, jetzt.typ, jetzt.passwort, jetzt.lesbar) and \
        titel_kern(vorher.titel) == titel_kern(jetzt.titel)


def nur_genauer(vorher: Lage, jetzt: Lage) -> bool:
    """Nannte Windows das Ziel vorher nicht, und jetzt doch, im selben Fenster? Dann ist es vielleicht dasselbe, nur besser beschrieben: Ob dort noch dasselbe zu sehen ist, sagt der Bildschirm
    (werkzeuge._wiedererkannt). Hiess es vorher schon etwas, ist ein anderer Name ein anderes Ziel."""
    return vorher.prozess == jetzt.prozess and titel_kern(vorher.titel) == titel_kern(jetzt.titel) and not (vorher.passwort or jetzt.passwort) and jetzt.lesbar and \
        (not vorher.lesbar or vorher.typ in BEHAELTER | UNBENANNT_FRAGEN and not re.search(r"\w", f"{glatt(vorher.element)}{glatt(vorher.sichtbar)}"))


@dataclass(frozen=True)
class Entscheid:
    """warten: nur bei FRAGEN. True heisst immer die wartende Karte, auch mit Opus nie der Countdown (Terminals, Programme aus dem
    Explorer oder Ausführen starten, Löschen, Adressen mit Zusätzen). Senden und Ähnliches behält den Countdown."""
    art: str
    grund: str = ""
    warten: bool = False
    harmlos: bool = False  # nur bei FRAGEN: sendet, löscht, startet und zahlt nichts und lässt sich zurücknehmen. Im Persistent-Modus ohne Karte
    sendet: str = ""  # nur bei FRAGEN: "ja" (geht nach aussen) oder "vielleicht" (Windows nennt den Knopf nicht)
    wort: str = ""  # das Wort im Knopf, wegen dem er fragt
    immer: bool = False  # nur bei FRAGEN: Diese Karte nimmt ihm nichts ab, kein "Ja zu allem", keine Einstellung und keine Ausnahme der Werkzeuge


def bleibt_hier(e: Entscheid) -> bool:
    """Geht mit dieser Karte sicher nichts nach aussen? Nur, wenn Windows den Knopf nennt und er etwas anderes tut ("OK", "Commit", "Zurücksetzen")."""
    return bool(e.wort) and not e.sendet and e.wort not in HINAUS


def glatt(text: str) -> str:
    """Klein, ohne unsichtbare Zeichen, ohne Tastenkürzel am Rand, einfache Leerzeichen."""
    text = unicodedata.normalize("NFKC", text or "")
    text = "".join(z for z in text if unicodedata.category(z) not in ("Cf", "Cc") or z in "\t\n")
    text = text.replace("&", "").replace("\u2026", "").lower()
    return re.sub(r"\s+", " ", text).strip()


def hat_wort(text: str, woerter) -> str:
    """Erstes Listenwort, das als ganzes Wort vorkommt ('post' trifft 'Post', nicht 'Posteingang')."""
    text = glatt(text)
    for wort in woerter:
        if re.search(rf"(?<!\w){re.escape(wort)}(?!\w)", text):
            return wort
    return ""


def titelwoerter(regeln: Regeln, immer_zahlwoerter: bool = False) -> tuple[str, ...]:
    """Wörter, die ein Fenster (oder eine Seite der Helfer) sperren: die Namen aus gesperrte_titel immer, die allgemeinen
    Zahlwörter nur, solange die Zahlwörter-Sperre an ist (oder mit immer_zahlwoerter, so für die Helfer des Schwarms)."""
    an = immer_zahlwoerter or getattr(getattr(regeln, "schalter", None), "zahlwoerter", True) is not False
    return regeln.gesperrte_titel + (tuple(getattr(regeln, "zahlwoerter", ())) if an else ())


def titel_wort(titel: str, regeln: Regeln, immer_zahlwoerter: bool = False) -> str:
    """Das erste sperrende Wort, das als ganzes Wort im Titel steht, sonst ''."""
    t = glatt(titel)
    return next((w.strip() for w in titelwoerter(regeln, immer_zahlwoerter)
                 if w.strip() and re.search(rf"(?<!\w){re.escape(w.strip())}(?!\w)", t)), "")


def gesperrt(prozess: str, titel: str, regeln: Regeln) -> str:
    if prozess.lower() in IMMER_GESPERRT or prozess.lower() in regeln.gesperrte_prozesse:
        return f"{prozess} ist gesperrt"
    if (wort := titel_wort(titel, regeln)):
        return f"Fenster mit '{wort}' im Titel ist gesperrt"
    return ""


def kartenfeld(lage: Lage) -> bool:
    """Ein Eingabefeld, dessen Name nach Karten- oder Kontodaten klingt (Kartennummer, CVC, IBAN ...)."""
    return lage.typ in ("edit", "combobox") and bool(KARTENFELD.search(glatt(lage.element)))


def geschuetzt(lage: Lage) -> bool:
    """Passwortfeld oder Feld für Karten- und Kontodaten: Dort tut Claude nichts ausser mit Tab oder Escape weitergehen."""
    return lage.passwort or kartenfeld(lage)


def konsole(lage: Lage, regeln: Regeln) -> bool:
    """Ein Terminal in einer Webseite oder die Konsole der Entwicklerwerkzeuge: Dort führt Enter aus, und Eingefügtes mit Umbruch auch."""
    if lage.prozess.lower() not in regeln.browser or lage.typ in KNOPF_TYPEN or adressfeld(lage, regeln) or hat_wort(lage.element, regeln.enter_harmlos):
        return False
    feld = glatt(lage.element)
    return bool(KONSOLE.search(feld)) if feld and lage.typ != "document" else bool(KONSOLENSEITE.search(glatt(lage.titel))) or bool(re.fullmatch(KONSOLE.pattern, feld))


def adressfeld(lage: Lage, regeln: Regeln) -> bool:
    """Die Adresszeile eines Browsers."""
    return lage.prozess.lower() in regeln.browser and lage.typ in ("edit", "combobox") and bool(ADRESSFELD.search(glatt(lage.element)))


def suchfeld(lage: Lage) -> bool:
    """Ein Feld in einem Chat, in dem man nur sucht oder jemanden aussucht: der Quick Switcher, "Suchen", "An:". Was dort steht, bekommt niemand, und Enter öffnet nur das Gefundene."""
    p, feld = lage.prozess.lower(), glatt(lage.element)
    if not lage.lesbar or lage.passwort or lage.typ not in ("edit", "combobox") or not feld or AN_JEMANDEN.search(feld) or not (p in CHAT_PROGRAMME or p in HUELLEN or CHAT_TITEL.search(glatt(lage.titel))):
        return False
    if IM_WEB.search(feld) and p in KI:
        return False
    return bool(SUCHT_DORT.search(feld)) or lage.typ == "combobox" and p in CHAT_PROGRAMME and not CHAT_FELD.search(feld)


def sucht(lage: Lage) -> bool:
    """Ein Feld, in dem man nur sucht, gleich in welchem Programm und auf welcher Seite. Nie in einem Terminal, nie in der Suche von Windows (dort startet Enter etwas) und nie, wo der Name nach einer Nachricht klingt."""
    p, feld = lage.prozess.lower(), glatt(lage.element)
    if p in TERMINALS or p in STARTSUCHE or "terminal" in feld or not lage.lesbar or lage.passwort or lage.typ not in ("edit", "combobox") or AN_JEMANDEN.search(feld) or KONSOLE.search(feld):  # "Search or type a command" führt aus
        return False
    if p == "explorer.exe" and glatt(lage.titel) in ("", "program manager") or IM_WEB.search(feld) and p in KI:  # das Suchfeld in der Taskleiste gehört zur Suche von Windows
        return False
    return suchfeld(lage) or bool(SUCHT.search(feld) or SUCHBEGRIFF.match(feld))


def feldkennung(lage: Lage) -> tuple:
    """Woran die Werkzeuge erkennen, dass zwei Aufrufe ins selbe Feld tippen (für den zusammengesetzten Text). Startmenü und Suche von Windows sind zwei Programme, aber für den, der tippt, ein Feld: Nach dem
    ersten Buchstaben ist das andere vorn."""
    if lage.prozess.lower() in STARTSUCHE and lage.typ in EDIT_TYPEN:
        return STARTFELD
    return lage.prozess.lower(), lage.typ, lage.element


def _davor(daten: dict, lage: Lage) -> str | None:
    """Was in diesem Auftrag schon ins selbe Feld getippt wurde (Werkzeuge: daten["davor"] = (feldkennung, Text)). None, wenn die
    Werkzeuge es nicht wissen (Pfeiltasten, Einfügen, anderes Feld)."""
    d = daten.get("davor")
    return d[1] if isinstance(d, tuple) and len(d) == 2 and d[0] == feldkennung(lage) else None


def zahlungsdaten(text: str) -> bool:
    if IBAN.search(text.upper()) and re.search(r"\d{6,}", re.sub(r"\s", "", text)):
        return True
    for fund in ZIFFERN.findall(text):
        z = [int(c) for c in fund if c.isdigit()]
        summe = sum(d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(reversed(z)))
        if 13 <= len(z) <= 19 and summe % 10 == 0 and len(set(z)) > 1:
            return True
    return False


def _zahlung(davor: str, text: str, stueck: bool = False) -> bool:
    """Steht danach eine Karten- oder Kontonummer im Feld, auch in mehreren Stücken oder über eingefügte Zeilen verteilt?"""
    if zahlungsdaten(text) or (davor and zahlungsdaten(davor + text)):
        return True
    if not stueck and "\n" not in davor:
        return False
    for lauf in ZIFFERNLAUF.findall(davor + text):  # nur ein ganzer Lauf: Eine Liste von Zahlen untereinander ist keine Kartennummer
        ziffern = re.sub(r"\D", "", lauf)
        if 13 <= len(ziffern) <= 19 and ziffern[0] in "23456" and zahlungsdaten(ziffern):
            return True
    return bool(IBAN_ZEILEN.search((davor + text).upper()))


def _nachrichtenfeld(lage: Lage, regeln: Regeln) -> bool:
    """Heisst das Feld nach einer Nachricht? Wortanfang genügt: "Nachrichtentext", "Antworten"."""
    feld = glatt(lage.element)
    worte = [w for w in regeln.nachrichtenfelder if re.search(rf"(?<!\w){re.escape(w.strip())}", feld)]
    return bool(worte) and not (worte == ["eingeben"] and ANGABE.search(feld))


def am_stueck(text: str, lage: Lage, regeln: Regeln) -> bool:
    """Könnte ein getippter Umbruch dieses Textes hier etwas abschicken? In Chats, Nachrichtenfeldern und jedem Feld im Browser, das nicht nur sucht. Dort
    drücken die Werkzeuge für Umbrüche nie Enter: Sie fügen den Text am Stück ein und lassen den Umbruch am Ende weg. Abgeschickt wird nur mit Enter als
    eigener Taste oder mit dem Knopf, beides geht nochmals durch den Pförtner. Terminals, Editoren, Adresszeile und Mailtext bleiben, wie sie sind."""
    kern, p, feld = text.strip("\r\n"), lage.prozess.lower(), glatt(lage.element)
    if not kern or not re.search(r"[\r\n]", text):  # nur Umbrüche: Das ist die Taste Enter
        return False
    if p in TERMINALS or "terminal" in feld or p in STARTSUCHE or p in SCHREIBPROGRAMME or p in ("explorer.exe", "excel.exe") or lage.typ in KNOPF_TYPEN or konsole(lage, regeln):
        return False
    if adressfeld(lage, regeln) or mailtext(lage, regeln):
        return False
    if p in CHAT_PROGRAMME and suchfeld(lage):
        return True  # die Treffer hinken nach: Enter im selben Atemzug öffnete den falschen Chat
    if sucht(lage) or hat_wort(lage.element, regeln.enter_harmlos):
        return re.search(r"[\r\n]", kern) is not None and (p in regeln.browser or p in CHAT_PROGRAMME)  # am Ende sucht Enter, mehrere Zeilen sind keine Suche
    if p in regeln.browser or p in CHAT_PROGRAMME or (p in HUELLEN and not lage.lesbar):
        return True
    return lage.lesbar and lage.typ in EDIT_TYPEN and (p in MAIL or p in HUELLEN or (_nachrichtenfeld(lage, regeln) and not BEFEHLSFELD.search(feld)))


def umschalt_enter(lage: Lage, regeln: Regeln) -> bool:
    """Macht Umschalt+Enter hier sicher nur eine neue Zeile? In einem einzeiligen Formular schickt auch das ab, darum nur in bekannten Chats und Mailprogrammen."""
    p = lage.prozess.lower()
    if lage.passwort or lage.typ in KNOPF_TYPEN or "terminal" in glatt(lage.element):
        return False
    if p in CHAT_PROGRAMME:
        return True
    if not lage.lesbar or lage.typ not in EDIT_TYPEN:
        return False
    return p in MAIL or (p in regeln.browser and _nachrichtenfeld(lage, regeln) and bool(CHAT_TITEL.search(glatt(lage.titel)) or CHAT_FELD.search(glatt(lage.element))))


# In diesen Dateien steht, was er darf und wonach er fragt. Umstellen in der App oder mit einem Satz fragt, wo es mehr erlaubt (einstellungen.gibt_mehr): Von Hand in der Datei geht es nicht daran vorbei.
# Punkte und Leerzeichen am Schluss lässt Windows weg, und "REGELN~1.TOM" ist der kurze Name derselben Datei
_EIGENE_RECHTE = re.compile(r"(?<![\w.-])(?:einstellungen(?:\.privat)?|(?:mindest)?regeln)\.toml(?![\w-]|\.\w)|(?<!\w)(?:einste|regeln|mindes)~\d\.tom(?!\w)")
_OHNE_ENDUNG = re.compile(r"(?:^|[\\/])(?:einstellungen(?:\.privat)?|regeln)\.?$")  # ein Programm für Code hängt ".toml" beim Speichern selbst an
_DATEINAME = re.compile(r"\b(?:dateinamen?|file ?name)\b")
_SPEICHERT_UNTER = re.compile(r"\b(?:dateinamen?|file ?name|speichern unter|save as)\b")
_SPEICHERN = re.compile(r"^(?:speichern|save|sichern)(?!\w)")
_DATEIFENSTER = re.compile(r"\b(?:speichern unter|save as)\b|^(?:öffnen|open)$")
_AENDERT_TEXT = re.compile(r"(?<!\w)(?:(?:alles )?speichern|save|einfügen|paste|ersetzen|replace|ausschneiden|cut|löschen|delete|rückgängig|undo|wiederholen|redo|wiederherstellen|restore)(?!\w)")
_NUR_LESEN = re.compile(r"33|34|35|36|37|38|39|40|27|114")  # Pfeile, Bild, Pos1, Ende, Escape, F3
RECHTE_DATEI, MEIN_ORDNER, ORDNER_UNKLAR = "ändert die Datei, in der steht, was ich darf", "ändert etwas in meinem eigenen Ordner", "fügt Dateien ein, und Windows nennt den Ordner nicht"


def dateifeld(lage: Lage) -> bool:
    """Steht in diesem Feld, wie eine Datei gleich heisst: beim Umbenennen im Explorer, im Fenster "Speichern unter"?"""
    if not lage.lesbar or lage.passwort or lage.typ not in ("edit", "combobox") or sucht(lage):
        return False
    return lage.prozess.lower() == "explorer.exe" or bool(_SPEICHERT_UNTER.search(glatt(f"{lage.titel} {lage.element}")) or _DATEIFENSTER.search(glatt(lage.titel)))


def neue_namen(aktion: str, daten: dict, lage: Lage) -> set[str]:
    """Jede Lesart davon, wie eine Datei nach dieser Handlung heisst: am Stück, in Stücken oder über die Zwischenablage hineingeschrieben, und was Windows im Feld liest. Leer: Hier bekommt keine einen Namen."""
    folge = _folge(aktion, daten)
    fuegt_ein = _fuegt_ein(aktion, folge, lage)
    feld = daten.get("letztes") if fuegt_ein and not folge else lage  # der Menüpunkt "Einfügen" gilt dem Feld, in dem der Cursor steht
    im_feld = isinstance(feld, Lage) and dateifeld(feld)
    speichert = bool(_DATEIFENSTER.search(glatt(lage.titel))) and (any(s & {ENTER, SPACE, ALT} for s in folge) or aktion in KLICKS and bool(_SPEICHERN.match(glatt(lage.element))))
    if not im_feld and not speichert:
        return set()
    davor, lies = daten.get("davor"), daten.get("dateiname")
    kennung, text = davor if isinstance(davor, tuple) and len(davor) == 2 else ((), "")
    steht = {text} if im_feld and kennung == feldkennung(feld) or speichert and _DATEINAME.search(glatt(str(kennung[-1:]))) else set()
    steht |= {feld.wert if im_feld else ""}
    steht |= {str(lies() or "")} if speichert and callable(lies) and not any(steht) else set()
    getippt = daten.get("text") or "" if aktion == "type" else als_text(folge) if im_feld else ""
    if getippt or fuegt_ein and im_feld:
        neu = getippt or _zum_einfuegen(daten)
        endung = os.path.splitext(feld.wert)[1]  # F2 wählt nur den Namen davor aus: Aus "x.toml" und "regeln" wird "regeln.toml"
        return {x + neu for x in steht | {""}} | ({neu.rstrip("\r\n") + endung} if endung else set())
    return steht - {""}


def als_text(folge) -> str:
    """Was einzelne Tasten schreiben, soweit es in einem Dateinamen vorkommt: Buchstaben, Ziffern, Punkt und Strich. "r e g e l n" ist auch ein Name."""
    codes = [next(iter(k)) if len(k := s - {SHIFT}) == 1 else 0 for s in folge]
    return "".join(chr(c).lower() if 65 <= c <= 90 else {189: "-", 109: "-", 190: ".", 110: "."}.get(c) or tasten_text([{c}]) for c in codes)


def gemeinte_datei(aktion: str, daten: dict, lage: Lage) -> str:
    """Für die Karte: der ganze Name, wegen dem sie kommt, auch wenn er gerade nur das letzte Stück davon tippt."""
    return min((n for n in neue_namen(aktion, daten, lage) if _EIGENE_RECHTE.search(glatt(n))), key=len, default="").strip()


def _folge(aktion: str, daten: dict) -> list[frozenset[int]]:
    return schritte(daten.get("text") or "") or [] if aktion in ("key", "hold_key") else []


def _liest_nur(folge: list) -> bool:
    return bool(folge) and all(all(_NUR_LESEN.fullmatch(str(c)) for c in s - {SHIFT, CTRL}) or s in ({CTRL, 65}, {CTRL, 67}, {CTRL, 70}, {CTRL, 87}, {CTRL, TAB}, {ALT, F4}) or SUPER in s for s in folge)


def _fuegt_ein(aktion: str, folge: list, lage: Lage) -> bool:
    return any(s in EINFUEGEN for s in folge) or aktion in KLICKS and lage.typ in ("menuitem", "button", "splitbutton") and bool(EINFUEGE_NAME.match(glatt(lage.element)))


def _zum_einfuegen(daten: dict) -> str:
    """Was in der Zwischenablage liegt. Sagt Windows es nicht, zählt es als das Schlimmste."""
    frage = daten.get("zum_einfuegen")
    text = frage() if callable(frage) else None
    return "regeln.toml" if text is None else str(text)


def mein_ordner(daten: dict, lage: Lage) -> bool:
    """Kommt hier etwas in den Ordner von Morph selbst, wo steht, was er darf und wie er arbeitet? daten["ordner"]: () -> der ganze Pfad, den dieses Fenster des Explorers zeigt; sagt Windows ihn nicht, gilt der
    Titel. Beim Ablegen zählt auch der Ordner unter der Maus, beim Menüpunkt "Einfügen" der, auf den er rechts klickte (daten["rechts_auf"])."""
    meine, nach, frage = (WURZEL.name.lower(), Path(__file__).parent.name.lower()), daten.get("ablage"), daten.get("ordner")
    if glatt(nach.element if isinstance(nach, Lage) else daten.get("rechts_auf") or "") in meine:
        return True
    if pfad := str(frage() or "") if callable(frage) else "":
        return (os.path.realpath(pfad) + os.sep).lower().startswith(os.path.realpath(WURZEL).lower() + os.sep)
    return re.split(r" [-\u2013\u2014] | (?:und|and) \d", glatt((nach if isinstance(nach, Lage) else lage).titel))[0] in meine


def _eigene_rechte(aktion: str, daten: dict, lage: Lage, regeln: Regeln) -> str:
    """Schreibt er in einem Editor an seinen eigenen Regeln, gibt er einer anderen Datei ihren Namen, oder legt er etwas in seinen eigenen Ordner? Der Grund für die Karte, sonst ''."""
    titel, name, p, folge = glatt(lage.titel), glatt(f"{lage.element} {lage.sichtbar}"), lage.prozess.lower(), _folge(aktion, daten)
    explorer, fuegt_ein = p == "explorer.exe", _fuegt_ein(aktion, folge, lage)
    if _liest_nur(folge) or p in regeln.browser and not _DATEIFENSTER.search(titel):  # im Browser liest er sie bloss, ausser er speichert dort etwas
        return ""
    bejaht = set() if aktion == "type" or fuegt_ein or als_text(folge) else daten.get("bejahte_namen") or set()
    namen = {glatt(n).strip("\"' ") for n in neue_namen(aktion, daten, lage) - bejaht}
    if any(_EIGENE_RECHTE.search(n) or p in SCHREIBT_CODE | {"notepad++.exe"} and _OHNE_ENDUNG.search(n) for n in namen):
        return RECHTE_DATEI
    if explorer:
        if aktion == "type" and not sucht(lage) and _EIGENE_RECHTE.search(glatt(daten.get("text") or "")) or (any(113 in s for s in folge) or aktion == "left_click_drag") and _EIGENE_RECHTE.search(name):  # 113: F2
            return RECHTE_DATEI
        legt_ab = aktion == "left_click_drag" and lage.typ in ("listitem", "treeitem", "dataitem") or fuegt_ein or aktion == "type" and dateifeld(lage) and not re.search(r"adress|address", name)
        return MEIN_ORDNER if legt_ab and (mein_ordner(daten, lage) or WURZEL.name.lower() in namen | {glatt(lage.wert)}) else ""  # auch, wenn ein anderer Ordner an seine Stelle käme
    if _DATEIFENSTER.search(titel) and lage.typ not in EDIT_TYPEN and folge and fuegt_ein:  # auch dort liegen Dateien, zu denen man andere kopieren kann
        return ORDNER_UNKLAR
    if aktion in KLICKS and _SPEICHERT_UNTER.search(f"{titel} {name}") and _EIGENE_RECHTE.search(name):
        return RECHTE_DATEI
    if p in regeln.browser or not _EIGENE_RECHTE.search(titel) and not (lage.typ in EDIT_TYPEN and _EIGENE_RECHTE.search(name)):  # manche Editoren nennen die Datei nur im Namen des Felds
        return ""
    if aktion == "type":
        return "" if sucht(lage) else RECHTE_DATEI
    return RECHTE_DATEI if folge or aktion in ("key", "hold_key", "left_click_drag") or aktion in KLICKS and lage.typ in KNOPF_TYPEN and _AENDERT_TEXT.search(name) else ""


def pruefe(aktion: str, daten: dict, lage: Lage, regeln: Regeln) -> Entscheid:
    e = _pruefe(aktion, daten, lage, regeln)
    if e.art == VERBOTEN or e.warten and lage.prozess.lower() in TERMINALS:  # dort zählt, was der Befehl tut (befehle.py)
        return e
    grund = _eigene_rechte(aktion, daten, lage, regeln)
    return replace(e, art=FRAGEN, grund=grund, warten=True, harmlos=False, immer=True) if grund else e


def _pruefe(aktion: str, daten: dict, lage: Lage, regeln: Regeln) -> Entscheid:
    prozess = lage.prozess.lower()
    sperre = gesperrt(prozess, lage.titel, regeln)
    if sperre:
        return Entscheid(VERBOTEN, sperre)
    if aktion == "type":
        return _tippen(daten.get("text", ""), lage, regeln, prozess, daten)
    if aktion in ("key", "hold_key"):
        e = _tasten(daten.get("text", ""), lage, regeln, prozess, daten)
        fuegt_ein = daten.get("schirmbild") and e.art != VERBOTEN and any(s in EINFUEGEN for s in schritte(daten.get("text", "")) or ())
        return SCHIRMBILD if fuegt_ein and _geht_hinaus(prozess, regeln) else e
    if aktion in KLICKS:
        if geschuetzt(lage):  # auch kein Klick: Ein Rechtsklick öffnet "Einfügen", ein Klick die gespeicherten Passwörter und Karten
            return Entscheid(VERBOTEN, "Passwortfeld" if lage.passwort else "Feld für Karten- oder Kontodaten")
        if (e := _einfuegen_menue(lage, daten, regeln, prozess)) is not None:
            return e
        zusatz = schritte(daten.get("text") or "") if (daten.get("text") or "").strip() else [frozenset()]
        if zusatz is None or len(zusatz) > 1 or ALT in zusatz[0] or {CTRL, SHIFT} <= zusatz[0]:
            return Entscheid(FRAGEN, f"Klick mit Zusatztaste {daten.get('text')}")  # Strg+Umschalt startet als Admin
        nach = daten.get("ablage")
        if aktion == "left_click_drag" and isinstance(nach, Lage) and nach.prozess.lower() in TERMINALS and prozess not in TERMINALS:
            return Entscheid(FRAGEN, "Text ins Terminal gezogen", warten=True)  # mit einem Umbruch darin führt es ihn gleich aus
        if aktion == "left_click_drag" and prozess == "explorer.exe" and lage.typ in ("listitem", "treeitem", "dataitem"):
            return Entscheid(FRAGEN, "verschiebt Dateien", harmlos=daten.get("ablage_eigen") is True and _nur_im_explorer(lage, daten.get("ablage")))
        if aktion in ("double_click", "triple_click") and STARTBAR.search(lage.element):
            return Entscheid(FRAGEN, f"startet {lage.element}", warten=True)
        if (aktion in ("double_click", "triple_click") or lage.typ == "menuitem" and re.match(r"(?:öffnen|open)(?!\w)", glatt(lage.element))) and (datei := _startet(lage, daten, prozess)):
            return Entscheid(FRAGEN, f"startet {datei}", warten=True)
        if prozess in regeln.browser and lage.typ in ("button", "splitbutton", "menuitem") and aktion != "right_click" and \
                any(GELADENES.search(t) and not STARTET_NICHT.search(t) for t in (lage.element, lage.sichtbar)):
            return Entscheid(FRAGEN, f"startet {lage.element[:60]}", warten=True)
        if aktion in ("right_click", "middle_click") and prozess in TERMINALS:
            return Entscheid(FRAGEN, "Rechtsklick im Terminal fügt die Zwischenablage ein", warten=True)
        if aktion == "right_click" and (lage.lesbar or prozess in CHAT_PROGRAMME):
            return Entscheid(ERLAUBT)  # öffnet nur ein Menü, dessen Einträge wieder geprüft werden
        if prozess in daten.get("getippt_in", ()) and prozess not in TERMINALS | STARTSUCHE and (lage.typ in BEHAELTER or not lage.lesbar or _ohne_namen(lage)):
            # Chat-Programme aus Webseiten (WhatsApp) nennen ihre Knöpfe nicht, alles heisst "document". Nachdem er dort
            # getippt hat, könnte jeder solche Klick der Senden-Knopf sein. Nennt Windows die Stelle doch ("Jetzt kaufen", "Löschen"), gilt ihr Name.
            e = _knopf(lage, regeln, prozess, daten)
            return e if e.art == VERBOTEN or e.wort else Entscheid(FRAGEN, NACH_TIPPEN, sendet="vielleicht")
        return _knopf(lage, regeln, prozess, daten)
    if aktion == "webseite":
        return _adresse(daten.get("url", ""), regeln, str(daten.get("gesagt") or ""), daten.get("helfer") is True)
    if aktion == "oeffne":
        return _oeffne(daten, regeln)
    if aktion == "dateien":  # dateien.py ordnet nur in den eigenen Ordnern des Nutzers, löscht nie endgültig und überschreibt nie, und alles lässt sich zurücknehmen
        if daten.get("weg"):  # in den Papierkorb: bei jeder Einstellung und nach jedem "Ja zu allem" (werkzeuge.sammelkarte)
            return Entscheid(FRAGEN, "löscht Dateien", warten=True)
        if daten.get("laeuft"):  # eine Seite oder Tabelle, die er selbst schrieb und in der etwas läuft: im Explorer käme dafür auch eine Karte
            return Entscheid(FRAGEN, "darin läuft etwas, oder es lädt etwas aus dem Netz", warten=True)
        if daten.get("aussen"):  # ausserhalb seiner eigenen Ordner: immer eine Karte mit allem darauf
            return Entscheid(FRAGEN, "ordnet Dateien", warten=True)
        if daten.get("teilt"):
            return Entscheid(FRAGEN, "legt Dateien dorthin, wo andere sie vielleicht sehen", warten=True)
        return Entscheid(ERLAUBT) if daten.get("von_ihm") is True else Entscheid(FRAGEN, "ordnet Dateien")
    if aktion == "befehle":  # eine Folge für das vordere Terminal, vor dem ersten Schritt (werkzeuge.befehle_freigeben)
        if prozess not in TERMINALS or lage.passwort or zahlungsdaten("\n".join(daten.get("befehle") or ())):
            return Entscheid(VERBOTEN, "kein Terminal vorn" if prozess not in TERMINALS else "Passwortfeld" if lage.passwort else "sieht nach Karten- oder Kontonummer aus")
        return Entscheid(FRAGEN, "Befehle im Terminal", warten=True)
    if aktion == "anruf":  # Eine Person, die er selbst nannte, ruft er ohne Karte an. Nannte er sie nicht so ("Ruf meinen Bruder an"), sieht er zuerst, wen es trifft; wollte er gar keinen Anruf, wartet sie
        return Entscheid(ERLAUBT) if daten.get("verlangt") is True and daten.get("genannt") is True else Entscheid(FRAGEN, UNVERLANGT, warten=daten.get("verlangt") is not True)
    if aktion in OHNE_RUECKFRAGE:
        return Entscheid(ERLAUBT)
    return Entscheid(VERBOTEN, f"unbekannte Aktion '{str(aktion)[:40]}'")  # nie still erlauben, was hier niemand geprüft hat


def _oeffne(daten: dict, regeln: Regeln) -> Entscheid:
    """Programm oder gespeicherte Seite beim Namen öffnen. Der Name als Fenstertitel ging oben schon durch die Sperrliste;
    hier dazu die gesperrten Programme ("bitwarden" für bitwarden.exe) und für eine Seite deren Adresse wie bei `webseite`."""
    name = glatt(str(daten.get("name", "")))
    if not name:
        return Entscheid(VERBOTEN, "kein Name")
    woerter, zusammen = set(re.findall(r"[\w-]+", name)), re.sub(r"\s+", "", name)
    for p in regeln.gesperrte_prozesse:
        stamm = p.removesuffix(".exe")
        # ganzes Wort ("KeePass 2"), ohne Leerzeichen ("KeePass XC") oder ein langes Ende ("Password" findet 1Password über
        # die Ähnlichkeitssuche); nie bloss ein Teil ("Word" steckt in 1password, "Keep" in keepass: beide bleiben frei)
        if stamm in woerter or zusammen == stamm or (len(zusammen) >= 5 and stamm.endswith(zusammen)):
            return Entscheid(VERBOTEN, f"'{name[:40]}' ist gesperrt")
    if daten.get("url"):
        return _adresse(str(daten["url"]), regeln)
    # Das Ziel mitprüfen: "power shel" findet über die Ähnlichkeitssuche doch PowerShell
    if TERMINAL_NAME.search(name) or TERMINAL_NAME.search(re.sub(r"[\\/._!]+", " ", glatt(str(daten.get("ziel", ""))))):
        return Entscheid(FRAGEN, f"öffnet ein Terminal ({name[:40]})", warten=True)
    return Entscheid(ERLAUBT)


def gesperrte_seite_im_text(text: str, regeln: Regeln) -> str:
    """Die gesperrte Seite, deren Adresse im Text steht, sonst ''. Verglichen werden ganze Hostnamen wie bei `webseite`
    (gleich oder Unterdomain): "www.paypal.com" trifft paypal.com, "bing.com" trifft nie "ing.com"."""
    for host in HOSTNAME.findall(glatt(text)):
        for s in regeln.gesperrte_seiten:
            if host == s or host.endswith("." + s):
                return s
    return ""


def _unsichere_adresse(steht: str, neu: str, lage: Lage, regeln: Regeln) -> bool:
    """Steht im Browser danach eine Adresse da, die etwas ausführt ("javascript:...")? In der Adresszeile zählt sie überall. In jedem anderen Feld nur, wenn der Text damit beginnt: Mitten darin ist es Code
    ("def f(data: list)" auf LeetCode war gesperrt) oder ein Satz, und dort führt es niemand aus."""
    if adressfeld(lage, regeln) or not lage.lesbar:
        return bool(re.search(rf"(?<![\w-]){FUEHRT_AUS}", steht))
    return any(re.match(rf"\s*{FUEHRT_AUS}", t) for t in (neu, *steht.split("\n")[:1], *steht.split("\n")[-1:]))


def _ohne_namen(lage: Lage) -> bool:
    """Ein Knopf, von dem Windows nur ein Symbol oder gar nichts nennt ("", "➤"), und auch kein sichtbarer Text."""
    return lage.typ in UNBENANNT_FRAGEN and not re.search(r"\w", glatt(lage.element)) and not re.search(r"\w", glatt(lage.sichtbar))


START_KOMMT = "Das Startmenü geht vielleicht gerade auf, und dort startete Enter etwas"
# In der Zwischenablage liegt ein Ausschnitt vom Bildschirm, den er selbst gemacht hat, und der Auftrag kam ohne Sprechtaste (daten["schirmbild"]):
# In Browser und Chats nur mit Karte. Ein Text am Bildschirm könnte ihn sonst dazu bringen, Privates auf eine fremde Seite zu legen
SCHIRMBILD = Entscheid(FRAGEN, "fügt ein Bild vom Bildschirm ein", warten=True)


def _geht_hinaus(prozess: str, regeln: Regeln) -> bool:
    return prozess in regeln.browser or prozess in regeln.enter_sendet


def _einfuegen_menue(lage: Lage, daten: dict, regeln: Regeln, prozess: str) -> Entscheid | None:
    """Menüpunkt "Einfügen" und Einträge mit gespeicherten Passwörtern oder Karten. Das Menü selbst sagt nicht, in welches Feld
    eingefügt wird; das letzte Feld merken sich die Werkzeuge (daten["feld"]: "geschuetzt", "frei" oder "" für unbekannt)."""
    if lage.typ not in ("menuitem", "button", "splitbutton", "listitem", "custom", "dataitem", "text", "group", ""):
        return None
    feld = daten.get("feld")
    if prozess in regeln.browser and (AUTOFILL.search(glatt(lage.element)) or AUTOFILL.search(glatt(lage.sichtbar))):
        return Entscheid(VERBOTEN, "gespeichertes Passwort oder gespeicherte Karte (Autofill)")
    if feld == "geschuetzt" and lage.typ in ("listitem", "menuitem", "custom", "dataitem") and prozess in regeln.browser:
        return Entscheid(VERBOTEN, "Auswahl an einem Passwort- oder Kartenfeld")
    if lage.typ in ("menuitem", "button", "splitbutton") and EINFUEGE_NAME.match(glatt(lage.element)):
        if feld == "geschuetzt":
            return Entscheid(VERBOTEN, "Einfügen in ein Passwort- oder Kartenfeld")
        if daten.get("schirmbild") and _geht_hinaus(prozess, regeln):
            return SCHIRMBILD
        if prozess in TERMINALS:
            return Entscheid(FRAGEN, "Einfügen im Terminal", warten=True)
        if feld == "" and prozess in regeln.browser:
            return Entscheid(FRAGEN, "Einfügen über das Menü, Windows nennt das Feld nicht")
    return None


def _adresszeile(inhalt: str, regeln: Regeln, daten: dict) -> Entscheid:
    """Enter in der Adresszeile mit diesem Inhalt: dieselbe Prüfung wie `webseite`. Suchwörter gehen an die Suchmaschine."""
    inhalt = wie_der_browser(inhalt)
    text = glatt(inhalt)
    if not text:
        return Entscheid(FRAGEN, "Windows sagt nicht, was in der Adresszeile steht")
    if re.match(r"(?:javascript|file|data|vbscript|view-source)\s*:", text) or re.match(r"(?:chrome|edge|brave|opera|vivaldi|about)\s*:.*(?:passw|login)", text):
        return Entscheid(VERBOTEN, "unsichere Adresse")
    if re.match(r"(?:chrome|edge|brave|opera|vivaldi|about)\s*:", text):
        return Entscheid(FRAGEN, "Einstellungen des Browsers", warten=True)
    if gesperrte_seite_im_text(text, regeln):
        return Entscheid(VERBOTEN, "gesperrte Seite")
    if re.match(r"https?:(?:/|[\w-]+\.\w)", text):  # auch "https:/seite.ch" und "https:seite.ch": Der Browser ergänzt die Striche
        url = re.sub(r"^(https?):/*", r"\1://", inhalt, flags=re.I)
    elif " " not in text and re.match(r"(?:[^\s/?#@]+@)?(?:localhost|\[[0-9a-f:.]+\]|[\w-]+(?:\.[\w-]+)+\.?|\d+|0x[0-9a-f]+)(?::\d+)?(?:[/?#]|$)", text) \
            and (re.search(r"[a-z\]]", text) or re.search(r"[./:]", text)):
        url = "https://" + inhalt.strip()
    else:
        return Entscheid(ERLAUBT)
    e = _adresse(url, regeln)
    if e.art == FRAGEN and daten.get("adresse_frei") == text:
        return Entscheid(ERLAUBT)  # genau diese Adresse hat der Nutzer in diesem Auftrag schon freigegeben
    return e


def _enter(lage: Lage, regeln: Regeln, prozess: str, daten: dict | None = None, inhalt: str | None = None) -> Entscheid:
    """Was passiert, wenn hier Enter gedrückt wird. inhalt: was die Aktion selbst noch in dieses Feld tippt, samt dem davor."""
    daten = daten or {}
    if not lage.lesbar:
        return Entscheid(FRAGEN, "Windows sagt nicht, wo Enter landet", harmlos=_stummes_programm(prozess, regeln, daten), sendet="vielleicht")
    if prozess == "explorer.exe" and STARTBAR.search(lage.element):  # vor den Knöpfen: eine Datei ist dort ein Listeneintrag
        return Entscheid(FRAGEN, f"startet {lage.element[:60]}", warten=True)
    if lage.typ in ("listitem", "dataitem") and (datei := _startet(lage, daten, prozess)):
        return Entscheid(FRAGEN, f"startet {datei}", warten=True)
    if lage.typ in KNOPF_TYPEN:
        return _unklar_nach_tippen(lage, daten, prozess) or _knopf(lage, regeln, prozess, daten)
    if adressfeld(lage, regeln):  # was Windows im Feld liest (auch vom Browser ergänzt) und was getippt wurde: beides muss gehen
        schlimmster = Entscheid(ERLAUBT)
        for teil in ([lage.wert] if lage.wert else []) + ([inhalt] if inhalt else []) or [""]:
            e = _adresszeile(teil, regeln, daten)
            if e.art == VERBOTEN:
                return e
            schlimmster = e if e.art == FRAGEN else schlimmster
        return schlimmster
    if prozess in STARTSUCHE:
        return _startsuche(lage, regeln, daten, inhalt)
    if sucht(lage) and not _befehl_im_chat(lage, inhalt) and not (prozess == "explorer.exe" and daten.get("pfeil_feld") == feldkennung(lage)):  # im Explorer führt ein Vorschlag, den man mit dem Pfeil wählt, vielleicht zu einem Programm
        return Entscheid(ERLAUBT)
    if daten.get("pfeil_feld") == feldkennung(lage) and prozess in regeln.browser and not hat_wort(lage.element, regeln.enter_harmlos):
        return Entscheid(FRAGEN, "Enter nach einer Pfeiltaste übernimmt einen Vorschlag des Browsers, vielleicht ein gespeichertes Passwort")
    if _nachrichtenfeld(lage, regeln) and (not hat_wort(lage.element, regeln.enter_harmlos) or AN_VORN.match(glatt(lage.element))):
        return Entscheid(FRAGEN, f"Enter im Feld '{lage.element[:40]}' sendet vermutlich", sendet="ja")
    if prozess in TERMINALS or "terminal" in glatt(lage.element) or konsole(lage, regeln):
        return Entscheid(FRAGEN, f"Enter in {lage.prozess} führt aus, was dort steht", warten=True)
    if prozess in regeln.enter_sendet:
        return Entscheid(FRAGEN, f"Enter in {lage.prozess} schickt vielleicht ab, was im Textfeld steht", sendet="ja")
    if prozess in daten.get("getippt_in", ()) and not daten.get("gesucht") and not hat_wort(lage.element, regeln.enter_harmlos) and unter_leuten(lage, regeln):
        return Entscheid(FRAGEN, "Enter auf einer Seite, auf der andere mitlesen: könnte senden", sendet="ja")  # Instagram und Foren nennen ihr Textfeld nicht immer
    # Enter im Browser fragt nur noch in Nachrichtenfeldern (oben), auf Seiten mit anderen Leuten und nach Tippen in ein Formular (Werkzeuge merken das)
    if prozess == "explorer.exe" and lage.typ in EDIT_TYPEN and inhalt and _ist_ordner(inhalt):
        return Entscheid(ERLAUBT)  # öffnet nur diesen Ordner
    if prozess == "explorer.exe" and (lage.typ in EDIT_TYPEN or STARTBAR.search(lage.element) or hat_wort(lage.titel, ("ausführen", "run"))):
        return Entscheid(FRAGEN, "Enter im Explorer kann ein Programm starten", warten=True)
    return Entscheid(ERLAUBT)


def _befehl_im_chat(lage: Lage, inhalt: str | None) -> bool:
    """"/call Lea" in der Suche von Teams oder Slack ist ein Befehl und sucht nicht; "@Lea Hallo" schickte im alten Teams eine Nachricht."""
    return (lage.prozess.lower() in CHAT_PROGRAMME | HUELLEN or bool(CHAT_TITEL.search(glatt(lage.titel)))) and (inhalt or "").lstrip().startswith(("/", "@") if "teams" in f"{lage.prozess} {lage.titel}".lower() else "/")


def passt_zum_text(text: str, treffer: str) -> bool:
    """Gehört dieser Treffer zu dem, was in der Suche von Windows steht, oder ist er noch der von vorher? Jedes getippte Wort muss ein Wort darin anfangen, oder es ist derselbe Name in der anderen Sprache."""
    from .apps import GRUPPEN, schluessel
    getippt, name = schluessel(text), schluessel(treffer.partition(",")[0])
    return bool(getippt) and (all(any(w.startswith(g) for w in name.split()) for g in getippt.split()) or any(getippt in g and name in g for g in GRUPPEN))


def _startsuche(lage: Lage, regeln: Regeln, daten: dict, inhalt: str | None) -> Entscheid:
    """Enter in der Suche von Windows startet das oberste Ergebnis. Ohne Karte geht das wie bei `oeffne`: ein Programm, das hier installiert ist, kein Terminal, kein Installer, kein Befehl. Welches zuoberst steht,
    sagt Windows meistens schon vor dem Enter (daten["startsuche"], werkzeuge._startsuche); sagt es das nicht, zählt, was im Feld steht, aber nur, wenn ein installiertes Programm genau so heisst."""
    frage, finde = daten.get("startsuche"), daten.get("installiert")
    steht, treffer = (frage(inhalt or "") if callable(frage) else None) or (None, None)
    roh = steht if steht is not None else inhalt or ""
    text = glatt(roh)
    if any(_BEFEHL.search(t) or STARTBAR.search(t) or TERMINAL_NAME.search(glatt(t)) for t in (roh, inhalt or "")):
        return Entscheid(FRAGEN, f"Enter in der Suche von Windows führt das aus: {(roh or inhalt or '').strip()[:60]}", warten=True)
    if treffer is None and (not text or daten.get("pfeil_feld") == feldkennung(lage)):
        return Entscheid(FRAGEN, "Enter in der Suche von Windows startet, was dort zuoberst steht, und Windows sagt nicht, was das ist", warten=True)
    name, _, art = (treffer or text).partition(",") if treffer is not None else (text, "", "")
    name, art = name.strip(), glatt(art)
    if treffer is not None and (_ERGEBNIS_ZEIGT.search(art) or _ERGEBNIS_NETZ.search(glatt(treffer))) and not STARTBAR.search(name):
        return Entscheid(ERLAUBT)
    ziel = re.split(r"[\\/]", str(finde(name) or "") if callable(finde) else "")[-1]
    e = _oeffne({"name": name, "ziel": ziel}, regeln)
    if e.art != ERLAUBT:
        return e
    if not ziel or STARTBAR.search(name) or art and not _ERGEBNIS_APP.search(art):  # auch eine Datei, die nur so heisst: "Word, Windows-Batchdatei", "Discord, Verknüpfung"
        mehr = f", {art[:40]}" if ziel and art and not STARTBAR.search(name) else ""
        return Entscheid(FRAGEN, f"Enter in der Suche von Windows startet «{name[:60]}{mehr}», und das ist kein Programm, das ich hier kenne", warten=True)
    if re.search(r"setup|install", f"{name} {ziel}", re.I) or hat_wort(name, ("ausführen", "run")):
        return Entscheid(FRAGEN, f"Enter in der Suche von Windows startet «{name[:60]}»", warten=True)
    return Entscheid(ERLAUBT)


def _ist_ordner(text: str) -> bool:
    """Steht im Feld genau der Pfad eines Ordners auf diesem PC? Netzpfade nie: Schon das Nachsehen meldete diesen PC bei einem fremden Rechner an."""
    pfad = os.path.expandvars(text.strip().strip('"'))
    if not re.match(r"[a-z]:[\\/]", pfad, re.I) and not (os.sep == "/" and pfad.startswith("/")):
        return False
    try:
        return "\n" not in pfad and os.path.isdir(pfad)
    except (OSError, ValueError):
        return False


def _unklar_nach_tippen(lage: Lage, daten: dict, prozess: str) -> Entscheid | None:
    """Enter oder Leertaste auf einem Knopf ohne Namen, nachdem er in diesem Programm getippt hat: wie der Klick darauf."""
    if prozess in daten.get("getippt_in", ()) and prozess not in STARTSUCHE and _ohne_namen(lage):
        return Entscheid(FRAGEN, NACH_TIPPEN, sendet="vielleicht")
    return None


# In den Eigenschaften einer Verknüpfung steht hier, was sie startet
_ZIEL_FELD, _EIGENSCHAFTEN = re.compile(r"^(?:ziel|target|ausführen in|start in)\b"), re.compile(r"(?<!\w)(?:eigenschaften|properties)(?!\w)")
BIEGT_UM = Entscheid(FRAGEN, "ändert, was diese Verknüpfung startet", warten=True)


def _verknuepfungsziel(lage: Lage, prozess: str) -> bool:
    return prozess == "explorer.exe" and lage.typ in EDIT_TYPEN and bool(_ZIEL_FELD.search(glatt(lage.element)) and _EIGENSCHAFTEN.search(glatt(lage.titel)))


def _tippen(text: str, lage: Lage, regeln: Regeln, prozess: str, daten: dict | None = None) -> Entscheid:
    """daten["am_stueck"]: Die Werkzeuge sichern zu, dass sie hier für Umbrüche nie Enter drücken (am_stueck). Ohne diese Zusage zählt jeder Umbruch als Enter."""
    daten = daten or {}
    stueck = bool(daten.get("am_stueck")) and am_stueck(text, lage, regeln)
    davor = _davor(daten, lage) or ""
    if lage.passwort:
        return Entscheid(VERBOTEN, "Passwortfeld")
    if kartenfeld(lage):
        return Entscheid(VERBOTEN, "Feld für Karten- oder Kontodaten")
    if _zahlung(davor, text, stueck):  # auch in mehreren Stücken ins selbe Feld
        return Entscheid(VERBOTEN, "sieht nach Karten- oder Kontonummer aus")
    if _verknuepfungsziel(lage, prozess):
        return BIEGT_UM
    if STEUERZEICHEN.search(text) and (prozess in TERMINALS or "terminal" in glatt(lage.element) or konsole(lage, regeln)):
        return Entscheid(FRAGEN, "Steuerzeichen im Terminal", warten=True)
    klein = (davor + text).lower()
    if prozess in regeln.browser:
        if (stueck or "\n" in davor) and (zusammen := re.sub(r"[\r\n]+", "", klein)) != klein:  # so steht es in einem einzeiligen Feld
            klein += "\n" + zusammen
            if gesperrte_seite_im_text(zusammen, regeln):
                return Entscheid(VERBOTEN, "gesperrte Seite")
        if _unsichere_adresse(klein, text.lower(), lage, regeln):
            return Entscheid(VERBOTEN, "unsichere Adresse")
        if gesperrte_seite_im_text(text, regeln) or (davor and gesperrte_seite_im_text(davor + text, regeln)):
            return Entscheid(VERBOTEN, "gesperrte Seite")
        if hat_wort(lage.element, regeln.enter_harmlos) and (url := re.search(r"https?://\S+", text)):
            e = _adresse(url[0], regeln)  # in die Adresszeile getippt gilt wie webseite
            if e.art == VERBOTEN or (e.art == FRAGEN and daten.get("adresse_frei") != glatt(url[0])):
                return e
        if "#" in text and _mail_ohne_feld(lage, prozess):
            return Entscheid(FRAGEN, "# löscht in Gmail", warten=True)
    if "\t" in text and not (stueck and TAB_IM_TEXT.search(text)):  # sonst wird alles samt Tab eingefügt, und das Feld bleibt
        davor = text.split("\t", 1)[0]  # was vor dem ersten Tab steht, landet noch hier und wird wie sonst geprüft
        e = _tippen(davor, lage, regeln, prozess, daten) if davor else Entscheid(ERLAUBT)
        return e if e.art == VERBOTEN or (e.art == FRAGEN and not e.harmlos) else Entscheid(FRAGEN, "Tab im Text wechselt das Feld")
    if not lage.lesbar:
        return Entscheid(FRAGEN, "Windows sagt nicht, in welches Feld der Text geht", harmlos=not re.search(r"[\r\n]", text) and _stummes_programm(prozess, regeln, daten))
    if lage.typ in KNOPF_TYPEN:
        if not re.search(r"[\r\n ]", text):
            return Entscheid(ERLAUBT)
        return _unklar_nach_tippen(lage, daten, prozess) or _knopf(lage, regeln, prozess, daten)
    if re.search(r"[\r\n]", text) and daten.get("start_kommt") and prozess not in STARTSUCHE:
        return Entscheid(FRAGEN, START_KOMMT, warten=True)
    if re.search(r"[\r\n]", text):
        if stueck:
            return Entscheid(ERLAUBT)  # nur Text im Feld: Gefragt wird beim Abschicken
        if mailtext(lage, regeln) and not MAIL_ERWAEHNT.search(davor + text):
            return Entscheid(ERLAUBT)  # Absätze im Entwurf: Gefragt wird einmal, beim Senden
        # wert="": Was jetzt noch in der Adresszeile steht, wird ja gerade überschrieben; nach dem Tippen prüft Enter nochmals
        return _enter(replace(lage, wert=""), regeln, prozess, daten, inhalt=davor + re.split(r"[\r\n]", text)[0])
    return Entscheid(ERLAUBT)


def mailtext(lage: Lage, regeln: Regeln) -> bool:
    """Das Textfeld einer Mail im Browser. Geprüft, was Enter dort im schlimmsten Fall tut: In Gmail und Outlook im Web ein neuer Absatz. Eine
    fremde Seite, die sich so nennt, liest jedes getippte Zeichen ohnehin sofort, Enter gibt ihr nichts dazu. Outlook und Thunderbird als
    Programme, Chats und Enter als einzelne Taste bleiben bei der Karte."""
    return lage.prozess.lower() in regeln.browser and lage.typ in ("edit", "document") and bool(MAILTEXT.match(glatt(lage.element))) and bool(MAIL_TITEL.search(glatt(lage.titel)))


def _post_im_browser(lage: Lage, prozess: str, regeln: Regeln) -> bool:
    """Eine Seite, auf der man Mails oder Nachrichten schreibt, nach ihrem Titel."""
    return prozess in regeln.browser and bool(MAIL_TITEL.search(glatt(lage.titel)) or CHAT_TITEL.search(glatt(lage.titel)))


def unter_leuten(lage: Lage, regeln: Regeln) -> bool:
    """Liegt im Browser eine Seite vorn, auf der andere lesen, was man schreibt (Instagram, X, LinkedIn, ein Forum)? Nach ihrem Titel; die eigenen Chats mit Claude oder ChatGPT gehören nicht dazu."""
    if lage.prozess.lower() not in regeln.browser:
        return False
    teile = [t for t in (re.sub(r"^\(\d+\+?\) ", "", x) for x in re.split(r" [-\u2013\u2014|\u00b7\u2022/] ", glatt(lage.titel))) if t and not re.fullmatch(r"google chrome|brave|(?:microsoft )?edge|(?:mozilla )?firefox|opera|vivaldi|arc|pers\u00f6nlich|personal", t)]
    if not teile or KEIN_FORUM.fullmatch(teile[-1]):
        return False
    return any(LEUTE.fullmatch(t) for t in (teile[0], teile[-1])) or teile[-1] == "threads" or teile[-1] == "x" and " / x" in glatt(lage.titel) or any(FORUM.search(t) for t in teile)


def _mail_ohne_feld(lage: Lage, prozess: str) -> bool:
    """Ein Mailprogramm oder eine Mailseite, und der Fokus ist nicht in einem Eingabefeld: Entf löscht dort Mails."""
    return lage.typ not in ("edit", "combobox") and (prozess in MAIL or bool(MAIL_TITEL.search(glatt(lage.titel))))


def _loescht(s: frozenset, lage: Lage, prozess: str) -> str:
    """Löscht diese Tastenkombination hier etwas (nicht nur Zeichen im Text)? Der Grund, sonst ''."""
    if prozess == "explorer.exe" and (DEL in s or s == frozenset({CTRL, 68})):
        return "löscht Dateien"
    if DEL not in s:
        return ""
    if _mail_ohne_feld(lage, prozess):
        return "löscht Mails"
    if lage.typ in ("listitem", "treeitem", "dataitem") and prozess != "excel.exe":  # Dateidialoge, Listen; Zellen in Excel nicht
        return "löscht den gewählten Eintrag"
    return ""


def _tasten(text: str, lage: Lage, regeln: Regeln, prozess: str, daten: dict | None = None) -> Entscheid:
    daten = daten or {}
    folge = schritte(text)
    if folge is None:
        return Entscheid(VERBOTEN, "unbekannte Taste")
    if VERLAUF in folge:
        return Entscheid(VERBOTEN, "Verlauf der Zwischenablage")
    if lage.passwort and not all(s in HARMLOS for s in folge):
        return Entscheid(VERBOTEN, "Passwortfeld")
    if kartenfeld(lage) and not all(s in HARMLOS for s in folge):  # auch kein Strg+V hinein
        return Entscheid(VERBOTEN, "Feld für Karten- oder Kontodaten")
    if _verknuepfungsziel(lage, prozess) and any(s in EINFUEGEN for s in folge):
        return BIEGT_UM
    if len(folge) > 1 and any(TAB in s for s in folge) and not all(s in HARMLOS for s in folge):  # nur Tab, Umschalt+Tab und Escape: Er geht bloss weiter
        return Entscheid(FRAGEN, "Tab in einer Tastenfolge wechselt das Feld")
    ziffern = tasten_text(folge) * int(min(max(daten.get("repeat") or 1, 1), 50))  # "4 1 1 1 ..." als einzelne Tasten
    if ziffern and _zahlung(_davor(daten, lage) or "", ziffern):
        return Entscheid(VERBOTEN, "sieht nach Karten- oder Kontonummer aus")
    if len(folge) > 1 and prozess in regeln.browser and not adressfeld(lage, regeln) and lage.typ in ("edit", "combobox") and \
            any(s & {HOCH, RUNTER} for s in folge) and any(ENTER in s for s in folge) and not hat_wort(lage.element, regeln.enter_harmlos):
        return Entscheid(FRAGEN, "Pfeiltaste und Enter übernehmen einen Vorschlag des Browsers, vielleicht ein gespeichertes Passwort")
    if daten.get("start_kommt") and prozess not in STARTSUCHE and any(ENTER in s for s in folge):
        return Entscheid(FRAGEN, START_KOMMT, warten=True)
    if prozess in STARTSUCHE and lage.typ not in KNOPF_TYPEN and len(folge) > 1 and any(ENTER in s for s in folge):  # was die Tasten davor dort noch ändern, sieht hier niemand
        return Entscheid(FRAGEN, "Enter in der Suche von Windows startet, was dort zuoberst steht, und Windows sagt nicht, was das ist", warten=True)
    for i, s in enumerate(folge):
        if s in ZEIGT_NUR and i == len(folge) - 1:
            continue
        if s in FRAGE_KUERZEL:
            return Entscheid(FRAGEN, f"Tastenkürzel {text} ({FRAGE_KUERZEL[s]})", warten=True)
        if SUPER in s and not (s - {SUPER, SHIFT, CTRL}) & SUPER_FREI:
            return Entscheid(FRAGEN, f"Tastenkürzel {text} (Windows-Taste)", warten=True)
        if (grund := _loescht(s, lage, prozess)):
            return Entscheid(FRAGEN, grund, warten=True)
        if s == frozenset({ALT, F4}) and prozess == "explorer.exe" and glatt(lage.titel) in ("", "program manager"):  # ein Ordnerfenster hat einen Namen und geht nur zu
            return Entscheid(FRAGEN, "Alt+F4 auf dem Desktop öffnet Herunterfahren")
        if prozess in TERMINALS and (CTRL in s or ALT in s or s in EINFUEGEN):
            # Strg+C, Strg+D, Alt+F4 im Terminal können Programme beenden, auch den Dirigenten selbst; Einfügen kann etwas ausführen
            return Entscheid(FRAGEN, f"Tastenkürzel {text} im Terminal", warten=True)
        if ALT in s and any(65 <= c <= 90 for c in s) and CTRL not in s and (prozess in regeln.enter_sendet or lage.typ in ("button", "splitbutton") or _post_im_browser(lage, prozess, regeln) and not s & BROWSER_ALT):
            # Alt+S sendet in Outlook, wohl auch im Web; in einem Dialog drückt Alt+Buchstabe einen Knopf, dessen Namen hier niemand prüft
            return Entscheid(FRAGEN, f"Tastenkürzel {text} drückt vielleicht einen Knopf", sendet="vielleicht" if prozess in daten.get("getippt_in", ()) else "")
        if ENTER in s and CTRL in s:
            return Entscheid(FRAGEN, "Strg+Enter sendet oft", sendet="ja")
        if ENTER in s:
            if any(vorher & {HOCH, RUNTER} for vorher in folge[:i]):
                daten = {**daten, "pfeil_feld": feldkennung(lage)}
            e = _enter(lage, regeln, prozess, daten, inhalt=_davor(daten, lage))
            if e.art != ERLAUBT:
                return e
        if SPACE in s and lage.typ in KNOPF_TYPEN:
            e = _unklar_nach_tippen(lage, daten, prozess) or _knopf(lage, regeln, prozess, daten)  # Leertaste auf einem Knopf ist ein Klick
            if e.art != ERLAUBT:
                return e
    return Entscheid(ERLAUBT)


def zeige_steuerzeichen(text: str) -> str:
    """Für die Karte: Was sonst unsichtbar wäre, bekommt sein Zeichen (Strg+O wird zu \u240f)."""
    return STEUERZEICHEN.sub(lambda m: "\u2421" if m[0] == "\x7f" else chr(0x2400 + ord(m[0])), text)


def _startet(lage: Lage, daten: dict, prozess: str) -> str:
    """Startet das im Explorer ein heruntergeladenes Programm, dessen Endung er nicht zeigt? Nachgesehen wird nur dort (daten["startet"], werkzeuge._versteckt)."""
    sieh_nach = daten.get("startet")
    return str(sieh_nach(lage) or "")[:60] if prozess == "explorer.exe" and callable(sieh_nach) else ""


def heruntergeladen(ordner: str, name: str) -> str:
    """Der ganze Name, wenn das im Explorer ein Programm aus dem Netz ist, dessen Endung Windows versteckt ("Rechnung.pdf" heisst Rechnung.pdf.exe), sonst "". Aus dem Netz: Es liegt bei den
    Downloads oder trägt das Zeichen, das der Browser anhängt (Zone.Identifier). Eigene Programme und Verknüpfungen auf dem Desktop fragen weiterhin nicht."""
    if not ordner or not name or re.match(r"[\\/]{2}", ordner):
        return ""
    try:
        for datei in os.listdir(ordner):
            stamm, endung = os.path.splitext(datei)
            if name.lower() in (stamm.lower(), datei.lower()) and GELADENES.search(endung) and (
                    re.search(r"[\\/](?:downloads?|temp|tmp)(?:[\\/]|$)", ordner, re.I) or os.path.exists(os.path.join(ordner, datei) + ":Zone.Identifier")):
                return datei
    except OSError:
        pass
    return ""


def _nur_im_explorer(von: Lage, nach) -> bool:
    """Eine Datei von einem Ordner in einen anderen ziehen lässt sich zurücknehmen. Auf eine Webseite, in eine Mail, einen Chat, auf ein
    Programm oder in den Papierkorb gezogen wäre es Senden, Starten oder Löschen."""
    if von.typ == "treeitem" or von.element.strip().lower() == WURZEL.name.lower():  # der Baum links zeigt auch andere Ordner als das Fenster; nie den eigenen wegziehen
        return False
    return isinstance(nach, Lage) and nach.lesbar and nach.prozess.lower() == "explorer.exe" and nach.typ in ("listitem", "treeitem", "list", "tree", "pane", "tabitem") and \
        not any(p.search(x) for x in (von.element, von.titel, nach.element, nach.titel) for p in (PAPIERKORB, GETEILT)) and not STARTBAR.search(nach.element)


def _nutzerordner(pfad: str) -> bool:
    """Liegt dieser Ordner wirklich (Verknüpfungen aufgelöst) in Desktop, Dokumente, Downloads, Bilder, Musik oder Videos des Nutzers? Autostart,
    AppData und alles andere nie. Hat OneDrive sie umgeleitet, gelten nur sie selbst: Windows sagt nicht, ob ein Unterordner dort geteilt ist."""
    echt = os.path.realpath(pfad)
    teile = os.path.relpath(echt, os.path.realpath(os.path.expanduser("~"))).lower().split(os.sep)
    wolke = teile[0].startswith("onedrive")
    teile = teile[1:] if wolke else teile
    return os.path.isdir(echt) and bool(teile) and teile[0] in NUTZERORDNER and not (wolke and len(teile) > 1) and \
        not any(t.startswith(".") or GETEILT.search(t) or PAPIERKORB.search(t) for t in teile) and not (echt + os.sep).lower().startswith(os.path.realpath(WURZEL).lower() + os.sep)


def _wolke(pfad: str) -> str:
    """Der OneDrive-Ordner, in dem dieser Pfad wirklich liegt ("onedrive", "onedrive - firma"), sonst leer."""
    erster = os.path.relpath(os.path.realpath(pfad), os.path.realpath(os.path.expanduser("~"))).lower().split(os.sep)[0]
    return erster if erster.startswith("onedrive") else ""


def eigener_ordner(von: str, nach: str, lage: Lage) -> bool:
    """Kommt die Datei sicher aus einem gewöhnlichen Ordner des Nutzers und landet in einem? von und nach: was die beiden Explorer-Fenster zeigen.
    Der Name im Fenster genügt nicht: Windows zeigt "Google Chrome" ohne .lnk, und "Abgaben" kann mit anderen geteilt sein. Nach OneDrive verschieben
    heisst hochladen, auch in einen gewöhnlichen Ordner: nur innerhalb desselben OneDrive ohne Karte."""
    if not von or not nach:
        return False
    ziel = nach
    if lage.typ == "listitem":
        gleiche = [e for e in os.listdir(nach) if e.lower() == lage.element.lower() or os.path.splitext(e)[0].lower() == lage.element.lower()]
        if len(gleiche) != 1:
            return False
        ziel = os.path.join(nach, gleiche[0])
    elif lage.typ not in ("list", "pane"):
        return False
    return _nutzerordner(von) and _nutzerordner(ziel) and os.path.realpath(ziel) != os.path.realpath(von) and _wolke(ziel) in ("", _wolke(von))


def _stummes_programm(prozess: str, regeln: Regeln, daten: dict | None) -> bool:
    """Ein Programm, das Windows nichts über seine Knöpfe sagt und in dem ein falscher Klick nichts anrichtet (Taschenrechner-Emulator).
    Nur was in regeln.toml unter stumme_programme steht: Ein unbekanntes stummes Programm könnte ein Chat oder ein Shop sein."""
    return prozess in regeln.stumme_programme and prozess not in regeln.browser and prozess not in regeln.enter_sendet and prozess not in TERMINALS and \
        prozess not in (daten or {}).get("getippt_in", ())


# "Datei im Ziel ersetzen" im Explorer: Was dort lag, ist danach weg. Der Knopf fehlt in erst_fragen, weil "Ersetzen" in Word etwas Gewöhnliches ist
UEBERSCHREIBT = re.compile(r"(?<!\w)(?:ersetzen|überschreiben|replace|overwrite)(?!\w)")


def _knopf(lage: Lage, regeln: Regeln, prozess: str, daten: dict | None = None) -> Entscheid:
    if not lage.lesbar and prozess not in regeln.browser:  # im Browser: nur nach dem Tippen fragen (Regel in pruefe)
        return Entscheid(FRAGEN, "Windows sagt nicht, was hier liegt", harmlos=_stummes_programm(prozess, regeln, daten))
    if lage.nur_ansicht and not (lage.typ == "menuitem" and prozess in regeln.browser):  # was in einer Webseite wie ein Menü heisst, bestimmt die Seite
        return Entscheid(ERLAUBT)
    name = glatt(lage.element)
    if prozess in STARTSUCHE and lage.typ in KNOPF_TYPEN and STARTBAR.search(name):
        return Entscheid(FRAGEN, f"startet {lage.element[:60]}", warten=True)
    if name and (prozess == "explorer.exe" and glatt(lage.titel) and lage.typ in ("listitem", "treeitem") or prozess in MAIL and (lage.typ == "treeitem" or lage.typ in ("listitem", "dataitem") and len(name.split()) >= 4)):
        # So heisst eine Datei, ein Ordner oder eine Mail ("Bestellungen 2026", "Digitec, Ihre Bestellung ist unterwegs"), kein Knopf: Was etwas tut, ist dort ein Menüpunkt oder ein Knopf. Programme prüfte pruefe
        # schon. Nicht in der Taskleiste: Ihre Sprunglisten haben auch Einträge, die etwas tun
        return Entscheid(ERLAUBT)
    if prozess == "explorer.exe" and lage.typ in KNOPF_TYPEN - {"listitem"} and UEBERSCHREIBT.search(f"{name} {glatt(lage.sichtbar)}"):
        return Entscheid(FRAGEN, "überschreibt Dateien", warten=True)
    if lage.typ in KNOEPFE or lage.typ in UNBENANNT_FRAGEN:
        # Der Name (aria-label) und der sichtbare Text, beide ganz: Eine Seite kann "Jetzt kaufen" als "Weiter" benennen oder hinter
        # langem Füllmaterial verstecken.
        for text in (name, glatt(lage.sichtbar)):
            if (wort := _nie_wort(text[:160], regeln, lage)):
                return Entscheid(VERBOTEN, f"Knopf '{lage.element[:60]}' ({wort})")
            if len(text) > 160 and (wort := _nie_wort(text, regeln, lage)):  # bei langem Inhalt (Listen, Absätze) fragen, bei Knöpfen nie
                return Entscheid(FRAGEN if lage.typ in ("text", "listitem", "dataitem", "treeitem", "pane", "document") else VERBOTEN,
                                 f"Knopf '{lage.element[:60]}' ({wort})")
        if prozess in regeln.browser and lage.typ in KNOPF_TYPEN and any(ERWEITERUNG.search(t) for t in (name, glatt(lage.sichtbar))):
            return Entscheid(FRAGEN, f"installiert eine Erweiterung ({lage.element[:40]})", warten=True)
        if lage.typ in KNOPF_TYPEN and any(LEERT.search(t) for t in (name, glatt(lage.sichtbar))):
            return Entscheid(FRAGEN, f"Knopf '{lage.element[:60]}' (empty)", warten=True, wort="empty")
        # Lange Texte sind Inhalt, keine Beschriftung; ein Knopf heisst kurz.
        for text in (name, glatt(lage.sichtbar)):
            kurz = lage.typ in ("button", "splitbutton", "menuitem", "checkbox", "image", "custom") or (len(text) <= 60 and len(text.split()) <= WORTE_MAX) or \
                (lage.typ == "hyperlink" and len(text.split()) <= WORTE_MAX)  # ein ganzer Satz ist ein Titel oder ein Chat in einer Liste
            if lage.typ in NAMEN | {"tabitem", "text"} and not GELADENES.search(text):  # "run.py", "delete.ts", "www.post.ch": Der Name einer Datei oder einer Seite sagt nicht, was der Klick tut
                text = NAME_MIT_PUNKT.sub(" ", text)
            if wort := hat_wort(text, regeln.erst_fragen if prozess not in DOKUMENTE else [w for w in regeln.erst_fragen if w != "formatieren"]) if kurz else _wie_ein_knopf(text):
                if LEERT_SUCHE.fullmatch(text) or (text in ("zurücksetzen", "reset") and prozess in ZEIT_UND_RECHNEN) or (text == "ok" and prozess in MALEN and not HEIKLER_TITEL.search(lage.titel)):
                    continue
                start = prozess == "explorer.exe" and wort in ("ausführen", "run")
                beide = f"{name} {glatt(lage.sichtbar)}"  # was er tut, sagt vielleicht nur die Aufschrift, nicht der Name
                heikel = hat_wort(beide, EINRICHTEN) or (wort in BEJAHT and prozess not in regeln.browser and (HEIKLER_TITEL.search(lage.titel) or INSTALLIERT.search(prozess)))
                return Entscheid(FRAGEN, f"Knopf '{lage.element[:60]}' ({wort})", warten=bool(hat_wort(beide, LOESCHEN)) or start or bool(heikel) or wort in ("abbestellen", "unsubscribe"),  # so kündigt man auch ein Abo
                                 sendet="ja" if hat_wort(beide, SENDET) else "", wort=wort)
    if lage.typ in RUFT_TYPEN and (prozess in RUFT or prozess in regeln.browser and CHAT_TITEL.search(glatt(lage.titel))):
        from .knoepfe import ruft_an
        gewollt = (daten or {}).get("anruf_gewollt")
        if (ruft_an(lage.element) or ruft_an(lage.sichtbar)) and not (callable(gewollt) and gewollt()):  # es klingelt sofort beim anderen: wie beim Werkzeug `anruf`
            return Entscheid(FRAGEN, UNVERLANGT, warten=True)
    if prozess in TERMINALS | STARTSUCHE:  # hier schickt kein Klick etwas ab; ein Knopf ohne Namen startet oder schliesst aber vielleicht etwas
        return Entscheid(FRAGEN, "Windows sagt nicht, was hier liegt") if lage.typ in KNOPF_TYPEN and not re.search(r"\w", f"{name}{glatt(lage.sichtbar)}") else Entscheid(ERLAUBT)
    if prozess in regeln.enter_sendet and lage.typ in UNBENANNT_FRAGEN and not name:
        return Entscheid(FRAGEN, OHNE_NAMEN, sendet="vielleicht")
    return Entscheid(ERLAUBT)


def _wie_ein_knopf(text: str) -> str:
    """Das Wort, das eine lange Beschriftung zum Knopf macht, sonst ''."""
    if len(text) > 120 or len(text.split()) > 14 or ERZAEHLT.search(text) or not TUT_ERNST.search(text):
        return ""
    m = TUT_VORN.search(text) or TUT_HINTEN.search(text)
    return m["wort"] if m else ""


_FUELLT = re.compile(r"(?<!\w)(?:your|my|our|the|this|dein\w*|mein\w*|ihre?n?|unsere?n?|die|den|das|diese[ns]?) ")  # "Place your order" ist "Place order"


def _nie_wort(text: str, regeln: Regeln, lage: Lage) -> str:
    """Das Wort, wegen dem er hier nie klickt, sonst ''. Wo sicher nur die Rede davon ist, zählt es nicht."""
    text = MEINT_ANDERES.sub(" ", text)
    wort = next((w for t in (text, _FUELLT.sub("", text)) if (w := hat_wort(t, regeln.nie_druecken) or next((x for x in regeln.nie_druecken_teile if x in t), ""))), "")
    return "" if wort and (KEIN_KAUF.fullmatch(text) or lage.prozess.lower() in SCHREIBT_CODE and BRANCH.match(text) or _nur_ein_titel(text, lage, regeln)) else wort


def _nur_ein_titel(text: str, lage: Lage, regeln: Regeln) -> bool:
    """Ein Treffer bei Google oder eine Mail in der Liste, mit einem Titel aus mehreren Wörtern. In einer offenen Mail bleiben Links wie "Rechnung jetzt bezahlen" gesperrt."""
    titel, n = glatt(lage.titel), len(text.split())
    return lage.prozess.lower() in regeln.browser and (n >= 3 and lage.typ in NAMEN and bool(SUCHMASCHINE.search(titel)) or n >= 4 and lage.typ in NAMEN - {"hyperlink"} and bool(POSTEINGANG.search(titel)))


def _seitenname(host: str) -> str:
    """"www.digitec.ch" und "www.digitec.co.uk" heissen "digitec", "digitec.fremd.example" heisst "fremd"."""
    teile = host.lower().rstrip(".").split(".")
    if len(teile) > 2 and len(teile[-1]) == 2 and teile[-2] in ("co", "com", "org", "net", "ac", "gov", "edu"):
        teile = teile[:-1]
    return teile[-2] if len(teile) > 1 else ""


def _nur_seine_worte(t, gesagt: str) -> bool:
    """Eine Suche (?q=...) auf einer Seite, die der Nutzer gerade selbst genannt hat, und mit nichts als seinen Worten: "Such auf Digitec nach einem
    Monitor". Dann steckt darin nichts vom Bildschirm. Eine Seite, die er nicht genannt hat, fragt: Sonst könnte ein Text im Browser seine letzten
    Sätze ("mein Test war positiv") an eine fremde Adresse schicken lassen. Andere Felder (?id=, ?confirm=) fragen auch, und alles hinter dem #."""
    if t.fragment or not t.query or len(t.query) > 120 or len(t.path) > 60:
        return False
    felder = parse_qsl(t.query, keep_blank_values=True)
    worte = re.findall(r"\w+", glatt(gesagt))
    if not felder or not all(k.lower() in SUCHFELDER for k, _ in felder) or zahlungsdaten(t.query) or _seitenname(t.hostname or "") not in worte:
        return False
    if not all(re.fullmatch(r"\w+(?:[ .,'+-]\w+)*", glatt(v)) for _, v in felder):  # nur Wörter: Auch in Punkten und Strichen liesse sich etwas verstecken
        return False

    def seins(w: str) -> bool:  # Zahlen genau, Wörter auch gebeugt ("Monitor" zu "Monitore")
        return w in worte or (len(w) >= 4 and w.isalpha() and any(len(g) >= 4 and abs(len(g) - len(w)) <= 2 and (g.startswith(w) or w.startswith(g)) for g in worte))
    return all(seins(w) for _, v in felder for w in re.findall(r"\w+", glatt(v)))


def _selbst_genannt(t, host: str, gesagt: str) -> bool:
    """"Öffne localhost 3000": die eigene Seite auf diesem PC, die er gerade baut. Nur er selbst kann sie nennen, mit ihrem Port, und geöffnet wird nur die Startseite: Hinter einem
    Pfad oder einem ? könnte etwas stecken, das dort etwas auslöst. Andere Geräte im Netz (Router, Drucker) bleiben gesperrt."""
    return host in ("localhost", "127.0.0.1") and bool(re.search(r"(?<!\w)lo[ck]al\s?host(?!\w)|127\.0\.0\.1", gesagt, re.I)) and (t.port is None or str(t.port) in re.findall(r"\d+", gesagt)) and \
        t.path in ("", "/") and not t.query and not t.fragment


# Kein Verbot, nur der falsche Weg: Hier kommt Claude selbst weiter. Vorher hiess es auch dann "das macht der Nutzer selbst" (im Protokoll achtmal bei `webseite`, etwa für "ms-settings:sound")
AUSWEGE = {
    "nur Webseiten mit http oder https": "`webseite` öffnet nur Seiten im Netz. Programme und die Windows-Einstellungen öffnen Sie mit `oeffne` und ihrem Namen, danach klicken Sie weiter; Dateien und Ordner im Explorer.",
    "keine gültige Adresse": "Schreiben Sie die Adresse richtig, oder suchen Sie danach.",
    "Adresse mit Anmeldedaten": "Öffnen Sie dieselbe Adresse ohne Namen und Passwort darin.",
    "kein Terminal vorn": "Holen Sie das Terminal zuerst mit `fenster` (platz vorn) nach vorn.",
    "kein Name": "Geben Sie den Namen an.",
    "unbekannte Taste": "Schreiben Sie die Taste anders, etwa Return, Escape oder ctrl+s.",
}


def ausweg(e: Entscheid) -> str:
    """Was Claude stattdessen selbst tun kann, wenn etwas so nicht geht, aber nicht verboten ist. "": Es ist verboten, das bleibt beim Nutzer."""
    return AUSWEGE.get(e.grund, "") if e.art == VERBOTEN else ""


def wie_der_browser(url: str) -> str:
    """So liest ein Browser die Adresse: Vor ? und # ist ein Rückstrich ein Schrägstrich ("https://boese.example\\.google.com" führt zu boese.example), und Umbrüche fallen weg."""
    url = re.sub(r"[\t\r\n]", "", url).strip()
    vorn = re.match(r"[^?#]*", url)[0]
    return vorn.replace("\\", "/") + url[len(vorn):]


# Hier liest auch auf einer bekannten Seite jemand anderes mit: Formulare, Seiten und Skripte, die jeder anlegen kann, Anmeldungen, die an eine fremde App zurückgeben, und Weiterleitungen
MITLESER = re.compile(r"(?:^|\.)(?:forms|sites|script|login|customervoice)\.")
MITLESER_PFAD = re.compile(r"/formresponse(?![\w-])|/macros/|/oauth|^/(?:url|redirect|translate|l|amp/.*)/?$", re.I)


def _bekannt(host: str, regeln: Regeln) -> bool:
    """Eine Seite aus freie_seiten oder eine ihrer Unterseiten, ausser denen, die jemand anderem gehören können."""
    return any(host == s or host.endswith("." + s) and not MITLESER.search(host) for s in regeln.freie_seiten)


def _fuehrt_weiter(t, regeln: Regeln) -> bool:
    """Reicht diese bekannte Seite den Zusatz vielleicht an eine fremde weiter? Nach ihrem Pfad, oder weil darin selbst eine fremde Adresse steht ("redirect_uri=https%3A%2F%2F..."). Eine
    Adresse, nach der er nur sucht, geht nirgends hin."""
    zusatz = f"{t.query}#{t.fragment}"
    for _ in range(4):
        zusatz = unquote(zusatz)
    return bool(MITLESER_PFAD.search(unquote(t.path))) or t.path != "/search" and not all(_bekannt(h, regeln) for h in re.findall(r"https?:[\\/]+([^\\/?#&\s]*)", zusatz.lower()))


def _wie_er_heisst(host: str) -> str:
    """Der Rechner für die Karte. Mit einem kyrillischen "і" sieht "gіthub.com" aus wie das echte: Dann steht dort, was der Browser wirklich aufruft."""
    if all(not z.isalpha() or unicodedata.name(z, "").startswith("LATIN") for z in host):
        return host
    try:
        return host.encode("idna").decode()
    except UnicodeError:
        return host.encode("ascii", "backslashreplace").decode()


def _adresse(url: str, regeln: Regeln, gesagt: str = "", helfer: bool = False) -> Entscheid:
    """helfer: ein Browser-Helfer aus dem Schwarm. Er kennt nur seinen Teilauftrag und sieht weder den Bildschirm noch ein Konto des Nutzers; in einer Adresse kann also kaum etwas hinausgehen, was nicht schon im Auftrag
    steht. Darum öffnet er jede gewöhnliche Adresse im Netz ohne Karte."""
    try:
        t, roh = urlsplit(wie_der_browser(url)), urlsplit(url.strip()).netloc
        host = (t.hostname or "").lower().rstrip(".")
        _ = t.port
    except ValueError:
        return Entscheid(VERBOTEN, "keine gültige Adresse")
    if t.scheme not in ("http", "https") or not host:
        return Entscheid(VERBOTEN, "nur Webseiten mit http oder https")
    if any(host == s or host.endswith("." + s) for s in regeln.gesperrte_seiten):
        return Entscheid(VERBOTEN, f"{host} ist gesperrt")
    if "@" in t.netloc + roh:
        return Entscheid(VERBOTEN, "Adresse mit Anmeldedaten")
    if not re.fullmatch(r"[\w.-]+|[\da-f:.]+", host):  # ein Name mit etwas anderem darin: Was der Browser daraus macht, ist nicht sicher
        return Entscheid(VERBOTEN, "keine gültige Adresse")
    if intern(host):
        return Entscheid(ERLAUBT) if _selbst_genannt(t, host, gesagt) else Entscheid(VERBOTEN, "Adresse im eigenen Netz")
    frei = _bekannt(host, regeln) and not _fuehrt_weiter(t, regeln) or host.removeprefix("www.") in SUCHMASCHINEN and t.path == "/search" and not t.fragment
    if len(t.path) > 200 or len(host) > 80 or len(t.query) + len(t.fragment) > 300:
        return Entscheid(FRAGEN, "lange Adresse, darin könnten Daten stecken", warten=True)
    if helfer:
        zusatz = unquote(f"{t.query}#{t.fragment}")
        if PROGRAMM_DATEI.search(unquote(t.path)):
            return Entscheid(FRAGEN, f"{_wie_er_heisst(host)} lädt ein Programm herunter", warten=True)
        if (t.query or t.fragment) and (TUT_ETWAS.search(unquote(t.path)) or TUT_ETWAS_FELD.search(zusatz)):
            return Entscheid(FRAGEN, f"{_wie_er_heisst(host)}: Diese Adresse löst vielleicht gleich etwas aus", warten=True)
        if zahlungsdaten(zusatz) or MAILADRESSE.search(f"{unquote(t.path)}?{zusatz}"):
            return Entscheid(FRAGEN, f"{_wie_er_heisst(host)} mit Zusätzen in der Adresse, darin könnten Daten stecken", warten=True)
        return Entscheid(ERLAUBT)
    if not frei and gesagt and not DATENSTUECK.search(f"{host}{t.path}") and _nur_seine_worte(t, gesagt):
        return Entscheid(ERLAUBT)
    if not frei and (t.query or t.fragment or len(t.path) > (120 if LESBARER_PFAD.fullmatch(t.path) else 60) or DATENSTUECK.search(f"{host}{t.path}")):
        return Entscheid(FRAGEN, f"{_wie_er_heisst(host)} mit Zusätzen in der Adresse, darin könnten Daten stecken", warten=True)
    return Entscheid(ERLAUBT)


# Kurze Adressen, die eher Daten tragen als einen Seitennamen: "=" im Pfad oder ein langes Stück aus Buchstaben und Ziffern
DATENSTUECK = re.compile(r"=|(?<![\w])(?=\w*\d)(?=\w*[a-z])\w{24,}", re.I)
SUCHMASCHINEN = frozenset({"bing.com", "ecosia.org", "startpage.com", "qwant.com"})  # nur ihre Trefferseite: Was dort steht, liest niemand ausser der Suchmaschine
# Die Überschrift eines Artikels als Adresse ("/ai/openai-bringt-skydive-auf-den-mac"): kleine Wörter mit Bindestrichen, höchstens das Datum in Ziffern. So lang ist fast jede Nachrichtenseite
LESBARER_PFAD = re.compile(r"(?:/(?:\d{1,4}|[a-z]{1,20}\d{0,3}(?:-(?:[a-z]{1,20}\d{0,3}|\d{1,8}))*(?:\.(?:html?|php|aspx?))?))+/?")
# Was schon beim Öffnen etwas tun kann, wenn dazu etwas in der Adresse steht ("/unsubscribe?u=...", "?action=delete"), und was gleich ein Programm lädt. Nur für die Helfer: Alle anderen fragen bei jedem Zusatz
_TUT = r"(?:unsubscribe|abmelden|abbestellen|confirm|bestaetigen|bestätigen|verify|activate|aktivieren|delete|loeschen|löschen|cancel|kuendigen|kündigen|subscribe|abonnieren|sign-?up|register|registrieren|log-?in|sign-?in|anmelden|" \
       r"oauth\w*|authorize|checkout|bestellen|kaufen|buy|order|vote|submit|absenden|formresponse)"
TUT_ETWAS = re.compile(rf"/{_TUT}(?:\.\w+)?(?:/|$)", re.I)
TUT_ETWAS_FELD = re.compile(rf"(?:^|[&#?])(?:(?:action|do|cmd|op|task)=[\w-]*{_TUT}|add[-_]?to[-_]?cart=)", re.I)
PROGRAMM_DATEI = re.compile(r"\.(?:exe|msi|msix|appx|bat|cmd|ps1|scr|vbs|jar|apk|dmg|pkg)$", re.I)
MAILADRESSE = re.compile(r"[\w.+-]+@[\w-]+\.\w{2,}")


def intern(host: str) -> bool:
    """Ein Rechner im eigenen Netz oder dieser PC selbst (localhost, .local, 192.168.*, 10.*, 127.*, 169.254.* ...)."""
    host = host.lower().rstrip(".")
    return host == "localhost" or host.endswith((".localhost", ".local", ".lan", ".internal", ".home.arpa")) or _intern(host)


def _intern(host: str) -> bool:
    import ipaddress
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return bool(re.fullmatch(r"[\d.]+|0x[\da-f.x]+", host))  # Zahlenformen wie 2130706433 oder 0x7f.1: im Zweifel intern
    return not ip.is_global
