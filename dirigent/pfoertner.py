"""Der Pförtner entscheidet vor jeder Aktion: erlaubt, erst fragen oder verboten.

Reine Logik ohne Windows, darum überall testbar. Das Modell schlägt nur vor, hier fällt der Entscheid. Im Zweifel
wird gefragt. Grenze, die bleibt: Sagt ein Programm Windows nicht, wie ein Knopf heisst (Spiele, Zeichenflächen),
kann der Pförtner ihn nicht erkennen; dort hängt es an der Anweisung an das Modell und an Ihrer Stopp-Taste.
Jede Aktion, die etwas am PC verändert (Klicks, Tasten, Tippen, Rollen, Ziehen, Maus bewegen, Programme und Seiten öffnen,
Fenster holen und anordnen, Bild einfügen), kommt hierher. Eine Aktion, die er nicht kennt, ist verboten.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

from .konfig import Regeln

ERLAUBT, FRAGEN, VERBOTEN = "erlaubt", "fragen", "verboten"
KLICKS = {"left_click", "right_click", "middle_click", "double_click", "triple_click", "left_click_drag", "klick_element"}
KNOEPFE = {"", "button", "splitbutton", "menuitem", "hyperlink", "checkbox", "listitem", "tabitem", "image", "custom",
           "group", "text", "dataitem", "treeitem", "pane"}
STARTBAR = re.compile(r"\.(exe|bat|cmd|ps1|msi|vbs|js|lnk|reg|scr|com|jar|py)\b", re.I)
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b")
ZIFFERN = re.compile(r"(?:\d[ -]?){13,19}")
# Tasten als Mengen von Tastencodes, unabhängig von Schreibweise und Reihenfolge ("windows+r" = "r+super").
TAB, ENTER, ESC, SPACE, SHIFT, CTRL, ALT, SUPER, DEL, F4 = 9, 13, 27, 32, 16, 17, 18, 91, 46, 115
HARMLOS = {frozenset({TAB}), frozenset({ESC}), frozenset({SHIFT, TAB})}
FRAGE_KUERZEL = {frozenset({SUPER, 82}): "Ausführen-Fenster", frozenset({SUPER, 88}): "Systemmenü", frozenset({SUPER, 76}): "Sperren",
                 frozenset({CTRL, SHIFT, ESC}): "Task-Manager",
                 frozenset({CTRL, ALT, DEL}): "Sicherheitsmenü", frozenset({SUPER}): "Startmenü"}
TERMINALS = {"windowsterminal.exe", "powershell.exe", "pwsh.exe", "cmd.exe", "conhost.exe", "openconsole.exe", "wezterm-gui.exe",
             "alacritty.exe", "mintty.exe", "wt.exe"}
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
# Hostnamen in getipptem Text ("paypal.com", "https://www.paypal.com/..."), für den Vergleich mit gesperrte_seiten
HOSTNAME = re.compile(r"(?<![\w.-])((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63})(?![\w-])")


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

    def gleich(self, andere: "Lage") -> bool:
        return (self.prozess, self.titel, self.element, self.typ, self.passwort, self.lesbar) == (
            andere.prozess, andere.titel, andere.element, andere.typ, andere.passwort, andere.lesbar)


@dataclass(frozen=True)
class Entscheid:
    art: str
    grund: str = ""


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
    if prozess.lower() in regeln.gesperrte_prozesse:
        return f"{prozess} ist gesperrt"
    if (wort := titel_wort(titel, regeln)):
        return f"Fenster mit '{wort}' im Titel ist gesperrt"
    return ""


def kartenfeld(lage: Lage) -> bool:
    """Ein Eingabefeld, dessen Name nach Karten- oder Kontodaten klingt (Kartennummer, CVC, IBAN ...)."""
    return lage.typ in ("edit", "combobox") and bool(KARTENFELD.search(glatt(lage.element)))


def zahlungsdaten(text: str) -> bool:
    if IBAN.search(text.upper()) and re.search(r"\d{6,}", re.sub(r"\s", "", text)):
        return True
    for fund in ZIFFERN.findall(text):
        z = [int(c) for c in fund if c.isdigit()]
        summe = sum(d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(reversed(z)))
        if 13 <= len(z) <= 19 and summe % 10 == 0 and len(set(z)) > 1:
            return True
    return False


def pruefe(aktion: str, daten: dict, lage: Lage, regeln: Regeln) -> Entscheid:
    prozess = lage.prozess.lower()
    sperre = gesperrt(prozess, lage.titel, regeln)
    if sperre:
        return Entscheid(VERBOTEN, sperre)
    if aktion == "type":
        return _tippen(daten.get("text", ""), lage, regeln, prozess)
    if aktion in ("key", "hold_key"):
        return _tasten(daten.get("text", ""), lage, regeln, prozess)
    if aktion in KLICKS:
        if lage.passwort:
            return Entscheid(ERLAUBT)  # ins Feld klicken darf er, tippen nie
        zusatz = schritte(daten.get("text") or "") if (daten.get("text") or "").strip() else [frozenset()]
        if zusatz is None or len(zusatz) > 1 or ALT in zusatz[0] or {CTRL, SHIFT} <= zusatz[0]:
            return Entscheid(FRAGEN, f"Klick mit Zusatztaste {daten.get('text')}")  # Strg+Umschalt startet als Admin
        if aktion == "left_click_drag" and prozess == "explorer.exe" and lage.typ in ("listitem", "treeitem", "dataitem"):
            return Entscheid(FRAGEN, "verschiebt Dateien")
        if aktion == "double_click" and STARTBAR.search(lage.element):
            return Entscheid(FRAGEN, f"startet {lage.element}")
        if aktion == "right_click" and lage.lesbar:
            return Entscheid(ERLAUBT)  # öffnet nur ein Menü, dessen Einträge wieder geprüft werden
        if prozess in daten.get("getippt_in", ()) and (lage.typ in BEHAELTER or not lage.lesbar or
                                                       (lage.typ in UNBENANNT_FRAGEN and not glatt(lage.element))):
            # Chat-Programme aus Webseiten (WhatsApp) nennen ihre Knöpfe nicht, alles heisst "document". Nachdem er dort
            # getippt hat, könnte jeder solche Klick der Senden-Knopf sein.
            return Entscheid(FRAGEN, "Klick nach dem Tippen in einem Chat, Windows nennt den Knopf nicht: könnte senden")
        return _knopf(lage, regeln, prozess)
    if aktion == "webseite":
        return _adresse(daten.get("url", ""), regeln)
    if aktion == "oeffne":
        return _oeffne(daten, regeln)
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
    return Entscheid(ERLAUBT)


def gesperrte_seite_im_text(text: str, regeln: Regeln) -> str:
    """Die gesperrte Seite, deren Adresse im Text steht, sonst ''. Verglichen werden ganze Hostnamen wie bei `webseite`
    (gleich oder Unterdomain): "www.paypal.com" trifft paypal.com, "bing.com" trifft nie "ing.com"."""
    for host in HOSTNAME.findall(glatt(text)):
        for s in regeln.gesperrte_seiten:
            if host == s or host.endswith("." + s):
                return s
    return ""


def _enter(lage: Lage, regeln: Regeln, prozess: str) -> Entscheid:
    """Was passiert, wenn hier Enter gedrückt wird."""
    if not lage.lesbar:
        return Entscheid(FRAGEN, "Windows sagt nicht, wo Enter landet")
    if lage.typ in KNOPF_TYPEN:
        return _knopf(lage, regeln, prozess)
    feld = glatt(lage.element)
    if any(re.search(rf"(?<!\w){re.escape(w.strip())}", feld) for w in regeln.nachrichtenfelder) and \
            not hat_wort(lage.element, regeln.enter_harmlos):  # Wortanfang genügt: "Nachrichtentext", "Antworten"
        return Entscheid(FRAGEN, f"Enter im Feld '{lage.element[:40]}' sendet vermutlich")
    if prozess in regeln.enter_sendet or "terminal" in glatt(lage.element):
        return Entscheid(FRAGEN, f"Enter in {lage.prozess} sendet oder führt aus")
    # Enter im Browser fragt nur noch in Nachrichtenfeldern (oben) und nach Tippen in ein Formular (Werkzeuge merken das)
    if prozess == "explorer.exe" and (lage.typ in EDIT_TYPEN or STARTBAR.search(lage.element) or hat_wort(lage.titel, ("ausführen", "run"))):
        return Entscheid(FRAGEN, "Enter im Explorer kann ein Programm starten")
    return Entscheid(ERLAUBT)


def _tippen(text: str, lage: Lage, regeln: Regeln, prozess: str) -> Entscheid:
    if lage.passwort:
        return Entscheid(VERBOTEN, "Passwortfeld")
    if kartenfeld(lage):
        return Entscheid(VERBOTEN, "Feld für Karten- oder Kontodaten")
    if zahlungsdaten(text):
        return Entscheid(VERBOTEN, "sieht nach Karten- oder Kontonummer aus")
    klein = text.lower()
    if prozess in regeln.browser:
        if re.search(r"(?<![\w-])(javascript|file|data|vbscript)\s*:", klein):
            return Entscheid(VERBOTEN, "unsichere Adresse")
        if gesperrte_seite_im_text(text, regeln):
            return Entscheid(VERBOTEN, "gesperrte Seite")
        if hat_wort(lage.element, regeln.enter_harmlos) and (url := re.search(r"https?://\S+", text)):
            e = _adresse(url[0], regeln)  # in die Adresszeile getippt gilt wie webseite
            if e.art != ERLAUBT:
                return e
    if "\t" in text:
        return Entscheid(FRAGEN, "Tab im Text wechselt das Feld")
    if not lage.lesbar:
        return Entscheid(FRAGEN, "Windows sagt nicht, in welches Feld der Text geht")
    if lage.typ in KNOPF_TYPEN:
        return _knopf(lage, regeln, prozess) if re.search(r"[\r\n ]", text) else Entscheid(ERLAUBT)
    if re.search(r"[\r\n]", text):
        return _enter(lage, regeln, prozess)
    return Entscheid(ERLAUBT)


def _tasten(text: str, lage: Lage, regeln: Regeln, prozess: str) -> Entscheid:
    folge = schritte(text)
    if folge is None:
        return Entscheid(VERBOTEN, f"unbekannte Taste in {text!r}")
    if lage.passwort and not all(s in HARMLOS for s in folge):
        return Entscheid(VERBOTEN, "Passwortfeld")
    if kartenfeld(lage) and not all(s in HARMLOS for s in folge):  # auch kein Strg+V hinein
        return Entscheid(VERBOTEN, "Feld für Karten- oder Kontodaten")
    if len(folge) > 1 and any(TAB in s for s in folge):
        return Entscheid(FRAGEN, "Tab in einer Tastenfolge wechselt das Feld")
    for s in folge:
        if s in FRAGE_KUERZEL:
            return Entscheid(FRAGEN, f"Tastenkürzel {text} ({FRAGE_KUERZEL[s]})")
        if prozess == "explorer.exe" and DEL in s:
            return Entscheid(FRAGEN, "löscht Dateien")
        if s == frozenset({ALT, F4}) and prozess == "explorer.exe":
            return Entscheid(FRAGEN, "Alt+F4 auf dem Desktop öffnet Herunterfahren")
        if prozess in TERMINALS and (CTRL in s or ALT in s):
            # Strg+C, Strg+D, Alt+F4 im Terminal können Programme beenden, auch den Dirigenten selbst
            return Entscheid(FRAGEN, f"Tastenkürzel {text} im Terminal")
        if ENTER in s and CTRL in s:
            return Entscheid(FRAGEN, "Strg+Enter sendet oft")
        if ENTER in s:
            e = _enter(lage, regeln, prozess)
            if e.art != ERLAUBT:
                return e
        if SPACE in s and lage.typ in KNOPF_TYPEN:
            e = _knopf(lage, regeln, prozess)  # Leertaste auf einem Knopf ist ein Klick
            if e.art != ERLAUBT:
                return e
    return Entscheid(ERLAUBT)


def _knopf(lage: Lage, regeln: Regeln, prozess: str) -> Entscheid:
    if not lage.lesbar and prozess not in regeln.browser:  # im Browser: nur nach dem Tippen fragen (Regel in pruefe)
        return Entscheid(FRAGEN, "Windows sagt nicht, was hier liegt")
    name = glatt(lage.element)[:160]
    if lage.typ in KNOEPFE or lage.typ in UNBENANNT_FRAGEN:
        if (wort := hat_wort(name, regeln.nie_druecken)) or (wort := next((t for t in regeln.nie_druecken_teile if t in name), "")):
            return Entscheid(VERBOTEN, f"Knopf '{lage.element[:60]}' ({wort})")
        # Lange Texte sind Inhalt, keine Beschriftung; ein Knopf heisst kurz.
        kurz = len(lage.element) <= 60 or lage.typ in ("button", "splitbutton", "menuitem", "hyperlink")
        if kurz and (wort := hat_wort(name, regeln.erst_fragen)):
            return Entscheid(FRAGEN, f"Knopf '{lage.element[:60]}' ({wort})")
    if prozess in regeln.enter_sendet and lage.typ in UNBENANNT_FRAGEN and not name:
        return Entscheid(FRAGEN, "Knopf ohne lesbaren Namen in einem Chat-Programm")
    return Entscheid(ERLAUBT)


def _adresse(url: str, regeln: Regeln) -> Entscheid:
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
    if host == "localhost" or host.endswith((".local", ".lan", ".internal", ".home.arpa")) or _intern(host):
        return Entscheid(VERBOTEN, "Adresse im eigenen Netz")
    frei = any(host == s or host.endswith("." + s) for s in regeln.freie_seiten)
    if len(t.path) > 200 or len(host) > 80 or len(t.query) + len(t.fragment) > 300:
        return Entscheid(FRAGEN, "lange Adresse, darin könnten Daten stecken")
    if not frei and (t.query or t.fragment or len(t.path) > 60):
        return Entscheid(FRAGEN, f"{host} mit Zusätzen in der Adresse, darin könnten Daten stecken")
    return Entscheid(ERLAUBT)


def _intern(host: str) -> bool:
    import ipaddress
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return bool(re.fullmatch(r"[\d.]+|0x[\da-f.x]+", host))  # Zahlenformen wie 2130706433 oder 0x7f.1: im Zweifel intern
    return not ip.is_global
