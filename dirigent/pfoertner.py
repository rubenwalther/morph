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
from dataclasses import dataclass, replace
from urllib.parse import parse_qsl, urlsplit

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
# Die Suche von Windows: Enter startet dort das Gefundene
STARTSUCHE = frozenset({"searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "searchapp.exe"})
# Hier ist Enter nur ein neuer Absatz, wie das Dokument auch heisst
SCHREIBPROGRAMME = frozenset({"notepad.exe", "notepad++.exe", "wordpad.exe", "winword.exe", "onenote.exe", "soffice.bin", "obsidian.exe"})
MAIL = {"outlook.exe", "olk.exe", "thunderbird.exe", "hxoutlook.exe", "hxmail.exe"}
MAIL_TITEL = re.compile(r"(?<!\w)(?:gmail|outlook|posteingang|inbox|(?:e-?)?mail|proton mail|webmail)(?!\w)")
# Chats, in denen Umschalt+Enter sicher nur eine neue Zeile macht: als Programm, im Browser nach dem Titel der Seite oder dem Namen des Felds
CHAT_PROGRAMME = frozenset({"slack.exe", "discord.exe", "whatsapp.exe", "whatsapp.root.exe", "whatsappdesktop.exe", "telegram.exe", "ms-teams.exe", "teams.exe", "signal.exe", "claude.exe",
                            "chatgpt.exe", "messenger.exe", "instagram.exe", "zoom.exe", "webex.exe", "skype.exe", "element.exe", "threema.exe"})
CHAT_TITEL = re.compile(r"(?:^|[-\u2013\u2014|·] |\) )(?:slack|discord|whatsapp(?: web| business)?|claude|chatgpt|(?:google )?gemini|(?:microsoft )?copilot|microsoft teams|messenger|"
                        r"telegram(?: web)?)(?= [-\u2013\u2014|·]|$)")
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
# Ein "Ja" oder "OK" sagt nicht, wozu: Dann zählt der Titel des kleinen Fensters davor, oder dass ein Installationsprogramm fragt
BEJAHT = frozenset({"ja", "yes", "ok", "bestätigen", "confirm"})
# Ein heruntergeladenes Programm in der Leiste des Browsers ("setup.exe Datei öffnen"); herunterladen und im Ordner zeigen startet nichts
GELADENES = re.compile(r"\.(?:exe|msi|msix|appinstaller|bat|cmd|ps1|vbs|scr|jar|hta|reg|lnk)(?![\w.])", re.I)
STARTET_NICHT = re.compile(r"herunterladen|download(?!ed)|speichern|save|ordner|folder|kopier|copy|entfern|remove|lösch|delete|abbrech|cancel|verwerf|discard", re.I)
ERWEITERUNG = re.compile(r"(?<!\w)(?:erweiterung|extension|add-?on)\w* hinzufügen|(?<!\w)add (?:the )?(?:extension|add-?on)|^(?:add|zu|install) .{0,30}(?:chrome|brave|edge|firefox|opera)(?: hinzufügen)?$")  # sie liest danach jede Seite mit
STEUERZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # im Terminal sind das Tasten: Strg+O (0x0f) führt in bash die Zeile aus
HEIKLER_TITEL = re.compile(r"lösch|entfern|papierkorb|formatier|install|delet|remov|recycle|erase|\bsetup\b", re.I)
INSTALLIERT = re.compile(r"^(?:gup|msiexec|unins\w*)\.exe$|setup|install", re.I)
NACH_TIPPEN = "Klick nach dem Tippen in einem Chat, Windows nennt den Knopf nicht: könnte senden"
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

    def gleich(self, andere: "Lage") -> bool:
        return (self.prozess, self.titel, self.element, self.typ, self.passwort, self.lesbar) == (
            andere.prozess, andere.titel, andere.element, andere.typ, andere.passwort, andere.lesbar)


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


def feldkennung(lage: Lage) -> tuple:
    """Woran die Werkzeuge erkennen, dass zwei Aufrufe ins selbe Feld tippen (für den zusammengesetzten Text)."""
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
    return any(re.search(rf"(?<!\w){re.escape(w.strip())}", feld) for w in regeln.nachrichtenfelder)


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
    if hat_wort(lage.element, regeln.enter_harmlos) or (p in regeln.browser and SUCHBEGRIFF.match(feld)):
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


def pruefe(aktion: str, daten: dict, lage: Lage, regeln: Regeln) -> Entscheid:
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
        if aktion == "right_click" and lage.lesbar:
            return Entscheid(ERLAUBT)  # öffnet nur ein Menü, dessen Einträge wieder geprüft werden
        if prozess in daten.get("getippt_in", ()) and (lage.typ in BEHAELTER or not lage.lesbar or _ohne_namen(lage)):
            # Chat-Programme aus Webseiten (WhatsApp) nennen ihre Knöpfe nicht, alles heisst "document". Nachdem er dort
            # getippt hat, könnte jeder solche Klick der Senden-Knopf sein. Nennt Windows die Stelle doch ("Jetzt kaufen", "Löschen"), gilt ihr Name.
            e = _knopf(lage, regeln, prozess, daten)
            return e if e.art == VERBOTEN or e.wort else Entscheid(FRAGEN, NACH_TIPPEN, sendet="vielleicht")
        return _knopf(lage, regeln, prozess, daten)
    if aktion == "webseite":
        return _adresse(daten.get("url", ""), regeln, str(daten.get("gesagt") or ""))
    if aktion == "oeffne":
        return _oeffne(daten, regeln)
    if aktion == "befehle":  # eine Folge für das vordere Terminal, vor dem ersten Schritt (werkzeuge.befehle_freigeben)
        if prozess not in TERMINALS or lage.passwort or zahlungsdaten("\n".join(daten.get("befehle") or ())):
            return Entscheid(VERBOTEN, "kein Terminal vorn" if prozess not in TERMINALS else "Passwortfeld" if lage.passwort else "sieht nach Karten- oder Kontonummer aus")
        return Entscheid(FRAGEN, "Befehle im Terminal", warten=True)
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


def _ohne_namen(lage: Lage) -> bool:
    """Ein Knopf, von dem Windows nur ein Symbol oder gar nichts nennt ("", "➤"), und auch kein sichtbarer Text."""
    return lage.typ in UNBENANNT_FRAGEN and not re.search(r"\w", glatt(lage.element)) and not re.search(r"\w", glatt(lage.sichtbar))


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
    text = glatt(inhalt)
    if not text:
        return Entscheid(FRAGEN, "Windows sagt nicht, was in der Adresszeile steht")
    if re.match(r"(?:javascript|file|data|vbscript|view-source)\s*:", text) or re.match(r"(?:chrome|edge|brave|opera|vivaldi|about)\s*:.*(?:passw|login)", text):
        return Entscheid(VERBOTEN, "unsichere Adresse")
    if re.match(r"(?:chrome|edge|brave|opera|vivaldi|about)\s*:", text):
        return Entscheid(FRAGEN, "Einstellungen des Browsers", warten=True)
    if gesperrte_seite_im_text(text, regeln):
        return Entscheid(VERBOTEN, "gesperrte Seite")
    if re.match(r"https?://", text):
        url = inhalt.strip()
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
        return _unklar_nach_tippen(lage, daten, prozess) or _knopf(lage, regeln, prozess)
    if adressfeld(lage, regeln):  # was Windows im Feld liest (auch vom Browser ergänzt) und was getippt wurde: beides muss gehen
        schlimmster = Entscheid(ERLAUBT)
        for teil in ([lage.wert] if lage.wert else []) + ([inhalt] if inhalt else []) or [""]:
            e = _adresszeile(teil, regeln, daten)
            if e.art == VERBOTEN:
                return e
            schlimmster = e if e.art == FRAGEN else schlimmster
        return schlimmster
    if daten.get("pfeil_feld") == feldkennung(lage) and prozess in regeln.browser and not hat_wort(lage.element, regeln.enter_harmlos):
        return Entscheid(FRAGEN, "Enter nach einer Pfeiltaste übernimmt einen Vorschlag des Browsers, vielleicht ein gespeichertes Passwort")
    if _nachrichtenfeld(lage, regeln) and not hat_wort(lage.element, regeln.enter_harmlos) and not (prozess in regeln.browser and SUCHBEGRIFF.match(glatt(lage.element))):
        return Entscheid(FRAGEN, f"Enter im Feld '{lage.element[:40]}' sendet vermutlich", sendet="ja")
    if prozess in TERMINALS or "terminal" in glatt(lage.element) or konsole(lage, regeln):
        return Entscheid(FRAGEN, f"Enter in {lage.prozess} sendet oder führt aus", warten=True)
    if prozess in regeln.enter_sendet:
        return Entscheid(FRAGEN, f"Enter in {lage.prozess} sendet oder führt aus",
                         warten=prozess in STARTSUCHE, sendet="" if prozess in STARTSUCHE else "ja")
    # Enter im Browser fragt nur noch in Nachrichtenfeldern (oben) und nach Tippen in ein Formular (Werkzeuge merken das)
    if prozess == "explorer.exe" and lage.typ in EDIT_TYPEN and inhalt and _ist_ordner(inhalt):
        return Entscheid(ERLAUBT)  # öffnet nur diesen Ordner
    if prozess == "explorer.exe" and (lage.typ in EDIT_TYPEN or STARTBAR.search(lage.element) or hat_wort(lage.titel, ("ausführen", "run"))):
        return Entscheid(FRAGEN, "Enter im Explorer kann ein Programm starten", warten=True)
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
    if prozess in daten.get("getippt_in", ()) and _ohne_namen(lage):
        return Entscheid(FRAGEN, "Knopf ohne lesbaren Namen nach dem Tippen: könnte senden", sendet="vielleicht")
    return None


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
    if STEUERZEICHEN.search(text) and (prozess in TERMINALS or "terminal" in glatt(lage.element) or konsole(lage, regeln)):
        return Entscheid(FRAGEN, "Steuerzeichen im Terminal", warten=True)
    klein = (davor + text).lower()
    if prozess in regeln.browser:
        if (stueck or "\n" in davor) and (zusammen := re.sub(r"[\r\n]+", "", klein)) != klein:  # so steht es in einem einzeiligen Feld
            klein += "\n" + zusammen
            if gesperrte_seite_im_text(zusammen, regeln):
                return Entscheid(VERBOTEN, "gesperrte Seite")
        if re.search(r"(?<![\w-])(javascript|file|data|vbscript)\s*:", klein):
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
        return _unklar_nach_tippen(lage, daten, prozess) or _knopf(lage, regeln, prozess)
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
    if len(folge) > 1 and any(TAB in s for s in folge):
        return Entscheid(FRAGEN, "Tab in einer Tastenfolge wechselt das Feld")
    ziffern = tasten_text(folge) * int(min(max(daten.get("repeat") or 1, 1), 50))  # "4 1 1 1 ..." als einzelne Tasten
    if ziffern and _zahlung(_davor(daten, lage) or "", ziffern):
        return Entscheid(VERBOTEN, "sieht nach Karten- oder Kontonummer aus")
    if len(folge) > 1 and prozess in regeln.browser and not adressfeld(lage, regeln) and lage.typ in ("edit", "combobox") and \
            any(s & {HOCH, RUNTER} for s in folge) and any(ENTER in s for s in folge) and not hat_wort(lage.element, regeln.enter_harmlos):
        return Entscheid(FRAGEN, "Pfeiltaste und Enter übernehmen einen Vorschlag des Browsers, vielleicht ein gespeichertes Passwort")
    for s in folge:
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
        if ALT in s and any(65 <= c <= 90 for c in s) and CTRL not in s and (prozess in regeln.enter_sendet or lage.typ in ("button", "splitbutton")):
            # Alt+S sendet in Outlook; in einem Dialog drückt Alt+Buchstabe einen Knopf, dessen Namen hier niemand prüft
            return Entscheid(FRAGEN, f"Tastenkürzel {text} drückt vielleicht einen Knopf")
        if ENTER in s and CTRL in s:
            return Entscheid(FRAGEN, "Strg+Enter sendet oft", sendet="ja")
        if ENTER in s:
            e = _enter(lage, regeln, prozess, daten, inhalt=_davor(daten, lage))
            if e.art != ERLAUBT:
                return e
        if SPACE in s and lage.typ in KNOPF_TYPEN:
            e = _unklar_nach_tippen(lage, daten, prozess) or _knopf(lage, regeln, prozess)  # Leertaste auf einem Knopf ist ein Klick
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


def _knopf(lage: Lage, regeln: Regeln, prozess: str, daten: dict | None = None) -> Entscheid:
    if not lage.lesbar and prozess not in regeln.browser:  # im Browser: nur nach dem Tippen fragen (Regel in pruefe)
        return Entscheid(FRAGEN, "Windows sagt nicht, was hier liegt", harmlos=_stummes_programm(prozess, regeln, daten))
    name = glatt(lage.element)
    if lage.typ in KNOEPFE or lage.typ in UNBENANNT_FRAGEN:
        # Der Name (aria-label) und der sichtbare Text, beide ganz: Eine Seite kann "Jetzt kaufen" als "Weiter" benennen oder hinter
        # langem Füllmaterial verstecken.
        for text in (name, glatt(lage.sichtbar)):
            if (wort := _nie_wort(text[:160], regeln)):
                return Entscheid(VERBOTEN, f"Knopf '{lage.element[:60]}' ({wort})")
            if len(text) > 160 and (wort := _nie_wort(text, regeln)):  # bei langem Inhalt (Listen, Absätze) fragen, bei Knöpfen nie
                return Entscheid(FRAGEN if lage.typ in ("text", "listitem", "dataitem", "treeitem", "pane", "document") else VERBOTEN,
                                 f"Knopf '{lage.element[:60]}' ({wort})")
        if prozess in regeln.browser and lage.typ in KNOPF_TYPEN and any(ERWEITERUNG.search(t) for t in (name, glatt(lage.sichtbar))):
            return Entscheid(FRAGEN, f"installiert eine Erweiterung ({lage.element[:40]})", warten=True)
        # Lange Texte sind Inhalt, keine Beschriftung; ein Knopf heisst kurz.
        for text in (name, glatt(lage.sichtbar)):
            kurz = lage.typ in ("button", "splitbutton", "menuitem", "checkbox", "image", "custom") or (len(text) <= 60 and len(text.split()) <= WORTE_MAX) or \
                (lage.typ == "hyperlink" and len(text.split()) <= WORTE_MAX)  # ein ganzer Satz ist ein Titel oder ein Chat in einer Liste
            if wort := hat_wort(text, regeln.erst_fragen) if kurz else _wie_ein_knopf(text):
                if (text in ("zurücksetzen", "reset") and prozess in ZEIT_UND_RECHNEN) or (text == "ok" and prozess in MALEN and not HEIKLER_TITEL.search(lage.titel)):
                    continue
                start = prozess == "explorer.exe" and wort in ("ausführen", "run")
                beide = f"{name} {glatt(lage.sichtbar)}"  # was er tut, sagt vielleicht nur die Aufschrift, nicht der Name
                heikel = hat_wort(beide, EINRICHTEN) or (wort in BEJAHT and prozess not in regeln.browser and (HEIKLER_TITEL.search(lage.titel) or INSTALLIERT.search(prozess)))
                return Entscheid(FRAGEN, f"Knopf '{lage.element[:60]}' ({wort})", warten=bool(hat_wort(beide, LOESCHEN)) or start or bool(heikel),
                                 sendet="ja" if hat_wort(beide, SENDET) else "", wort=wort)
    if prozess in regeln.enter_sendet and lage.typ in UNBENANNT_FRAGEN and not name:
        return Entscheid(FRAGEN, "Knopf ohne lesbaren Namen in einem Chat-Programm", sendet="vielleicht")
    return Entscheid(ERLAUBT)


def _wie_ein_knopf(text: str) -> str:
    """Das Wort, das eine lange Beschriftung zum Knopf macht, sonst ''."""
    if len(text) > 120 or len(text.split()) > 14 or ERZAEHLT.search(text) or not TUT_ERNST.search(text):
        return ""
    m = TUT_VORN.search(text) or TUT_HINTEN.search(text)
    return m["wort"] if m else ""


def _nie_wort(text: str, regeln: Regeln) -> str:
    return hat_wort(text, regeln.nie_druecken) or next((t for t in regeln.nie_druecken_teile if t in text), "")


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


def _adresse(url: str, regeln: Regeln, gesagt: str = "") -> Entscheid:
    try:
        t = urlsplit(url.strip())
        host = (t.hostname or "").lower().rstrip(".")
        _ = t.port
    except ValueError:
        return Entscheid(VERBOTEN, "keine gültige Adresse")
    if t.scheme not in ("http", "https") or not host:
        return Entscheid(VERBOTEN, "nur Webseiten mit http oder https")
    if any(host == s or host.endswith("." + s) for s in regeln.gesperrte_seiten):
        return Entscheid(VERBOTEN, f"{host} ist gesperrt")
    if "@" in t.netloc:
        return Entscheid(VERBOTEN, "Adresse mit Anmeldedaten")
    if intern(host):
        return Entscheid(VERBOTEN, "Adresse im eigenen Netz")
    frei = any(host == s or host.endswith("." + s) for s in regeln.freie_seiten)
    if len(t.path) > 200 or len(host) > 80 or len(t.query) + len(t.fragment) > 300:
        return Entscheid(FRAGEN, "lange Adresse, darin könnten Daten stecken", warten=True)
    if not frei and gesagt and not DATENSTUECK.search(f"{host}{t.path}") and _nur_seine_worte(t, gesagt):
        return Entscheid(ERLAUBT)
    if not frei and (t.query or t.fragment or len(t.path) > 60 or DATENSTUECK.search(f"{host}{t.path}")):
        return Entscheid(FRAGEN, f"{host} mit Zusätzen in der Adresse, darin könnten Daten stecken", warten=True)
    return Entscheid(ERLAUBT)


# Kurze Adressen, die eher Daten tragen als einen Seitennamen: "=" im Pfad oder ein langes Stück aus Buchstaben und Ziffern
DATENSTUECK = re.compile(r"=|(?<![\w])(?=\w*\d)(?=\w*[a-z])\w{24,}", re.I)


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
