"""Knöpfe finden, die Windows anders nennt als der Nutzer, oder gar nicht. Reine Logik ohne Windows, darum überall testbar.

"Entmute mich": In Discord heisst der Knopf "Stummschalten" und ist ein Schalter, der gerade an ist. In Paint und im Explorer ist er oft nur ein Symbol. folge.py geht
der Reihe nach vor, und jeder Weg führt durch denselben Pförtner wie ein gewöhnlicher Klick:
1. genau dieser Name (uia.suche, wie immer: Hier kommt nichts dazu, und schneller wird es dadurch auch nicht)
2. rang(): alles, was Windows sonst noch weiss (uia.umschau): andere Wörter dafür, der Tooltip, die interne Kennung, die Gruppe darum herum
3. taste(): das Tastenkürzel, das dieses Programm dafür hat
4. die Lupe (augen.lupe): alle Knöpfe ohne Namen vergrössert und mit Nummer, dann wählt Claude
Was geklappt hat, steht in Gemerkt (knoepfe.json im Datenordner) und kommt beim nächsten Mal zuerst dran.

gelernt.py und gewohnheiten.py passen dafür nicht: Das eine erkennt ganze Abläufe am Satz (und hebt nur Prüfsummen auf), das andere ist, was der Nutzer selbst festlegt.
"""
from __future__ import annotations

import functools
import json
import re
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path

from .konfig import _schreibe_ganz
from .pfoertner import BEHAELTER, HUELLEN, KNOPF_TYPEN, SCHREIBPROGRAMME, UNBENANNT_FRAGEN, glatt, hat_wort

STARK, ABSTAND = 70, 4  # ab so vielen Punkten klickt er von selbst, und nur, wenn der Zweite so viel dahinter liegt
SYMBOL_MAX = 24  # so viele Knöpfe zeigt die Lupe höchstens
VERGISST_TAGE, MERKT, FALSCH_S = 180, 200, 180.0

# -- Aufschriften vergleichen ------------------------------------------------------------------------------------------------------
# Was Windows hinter den Namen hängt und nichts daran ändert: "Speichern unter...", "Speichern Strg+S", "Suchen (Strg+F)", "Aktualisieren (F5)". Nie "(Test)", "(D:)" oder "(1)": Das ist ein anderes Ziel
_MIT = r"(?:(?:strg|ctrl|alt|umschalt|shift|win)\s?\+\s?)+\S{1,8}"
_ANHANG = re.compile(rf"(?:\s*(?:\.\.\.|:|\((?:{_MIT}|f\d\d?|esc|entf|del|enter|eingabe(?:taste)?|return|einfg|pos1|leertaste|rücktaste)\)|{_MIT}))+$")
# "Stummschalten (m)" und "Stummschalten Tastenkombination „m“" heissen auf YouTube so
_TASTE_DAHINTER = re.compile(r"\s*(?:\([a-z]\)|,?\s*(?:tastenkombination|tastenkürzel|tastaturkürzel|keyboard shortcut)\b.*)$")


def kern(name: str) -> str:
    return _ANHANG.sub("", glatt(name)).strip()


def kuerzel_in(name: str) -> str:
    m = _ANHANG.search(glatt(name))
    return re.sub(r"[\s().:]", "", m[0]).replace("strg", "ctrl").replace("umschalt", "shift") if m else ""


@functools.lru_cache(maxsize=4096)
def platt(text: str) -> str:
    """Nur die Wörter, "ß" wie "ss" (Claude schreibt "Schliessen", Windows "Schließen")."""
    t = _TASTE_DAHINTER.sub("", kern(text)).replace("ß", "ss").replace("’", "'")
    return " ".join(re.sub(r"[^\w' ]+|_", " ", t).split())


def benannt(text: str) -> bool:
    """Steht da ein Wort? Symbolschriften nennen ihr Zeichen aus dem privaten Bereich, das sagt niemandem etwas."""
    return re.search(r"\w", text or "") is not None


# Schalter und Paare: wie der Knopf heisst, der es ausmacht (zu) oder anmacht (auf), und wie er bloss heisst (ding). Dazu, was danach gilt (zu, auf).
PAARE = {
    "ton": {"zu": "mute|muten|stumm|stummschalten|stumm schalten|mich stummschalten|mute me|mute self|mute microphone|mute mic|mute my microphone|mute my mic|mute audio|mute my audio|turn off microphone|turn off mic|microphone off|mic off|"
                  "mikrofon stummschalten|mikrofon stumm schalten|mikro stummschalten|mikrofon ausschalten|mikrofon deaktivieren|mikrofon aus|mikro aus|mikro ausschalten|ton aus|ton ausschalten|audio stummschalten",
            "auf": "unmute|unmute me|unmute self|unmute microphone|unmute mic|unmute my microphone|unmute my mic|unmute audio|unmute my audio|turn on microphone|turn on mic|microphone on|mic on|entmute|entmuten|entstummen|"
                   "stummschaltung aufheben|stummschaltung deaktivieren|stummschaltung aus|stummschaltung beenden|mikrofon einschalten|mikrofon aktivieren|mikrofon an|mikro an|mikro einschalten|"
                   "stummschaltung des mikrofons aufheben|mikrofon stummschaltung aufheben|ton an|ton ein|ton einschalten|audio aktivieren|laut schalten",
            "ding": "mikrofon|mikro|microphone|mic|stummschaltung|mute unmute|toggle mute", "ist": ("stumm", "nicht stumm")},
    "kopfhoerer": {"zu": "deafen|taub schalten|taubschalten|taub stellen|ein und ausgabe deaktivieren|audioausgabe deaktivieren|kopfhörer aus|kopfhörer stummschalten", "ist": ("taub geschaltet", "nicht taub geschaltet"),
                   "auf": "undeafen|taubschaltung aufheben|ein und ausgabe aktivieren|audioausgabe aktivieren|kopfhörer an|kopfhörer einschalten", "ding": "kopfhörer|headphones|headset|toggle deafen"},
    "kamera": {"zu": "kamera ausschalten|kamera deaktivieren|kamera aus|video ausschalten|video deaktivieren|video beenden|stop video|turn off camera|turn camera off|turn off video|camera off", "ist": ("Kamera aus", "Kamera an"),
               "auf": "kamera einschalten|kamera aktivieren|kamera an|video einschalten|video aktivieren|video starten|start video|turn on camera|turn camera on|turn on video|camera on", "ding": "kamera|camera|webcam"},
    "wiedergabe": {"zu": "pause|pausieren|anhalten|wiedergabe anhalten|wiedergabe pausieren", "auf": "play|wiedergabe|wiedergeben|abspielen|fortsetzen|resume|wiedergabe fortsetzen", "ding": "play pause|wiedergabe pause", "ist": ("angehalten", "läuft")},
    "vollbild": {"zu": "vollbild beenden|vollbildmodus beenden|exit full screen|exit fullscreen|leave full screen", "auf": "vollbild|vollbildmodus|ganzer bildschirm|fullscreen|full screen|enter full screen|enter fullscreen",
                 "ding": "", "ist": ("kein Vollbild", "Vollbild")},
    "uebertragung": {"zu": "freigabe beenden|bildschirmübertragung beenden|übertragung beenden|stop sharing|stop presenting|stop streaming|bildschirmfreigabe beenden", "ist": ("wird nicht geteilt", "wird geteilt"),
                     "auf": "bildschirm teilen|bildschirm freigeben|bildschirm übertragen|deinen bildschirm übertragen|deinen bildschirm teilen|share screen|share your screen|share my screen|jetzt präsentieren|present now", "ding": "bildschirmfreigabe|screen share"}}
SCHALTERNAMEN = re.compile(r"^(?:mute|deafen|stumm|taub|toggle)")  # an heisst hier: stumm. "Kamera ausschalten" als Schalter sagt dagegen nicht, was "an" bedeutet
HANDLUNG = frozenset({"ton", "kopfhoerer"})  # steht dort "Stummschaltung aufheben", ist er stumm, auch wenn der Schalter "an" meldet

# Dasselbe Ding, andere Wörter. Was nicht dasselbe tut, steht getrennt ("Speichern" und "Speichern unter", "Löschen" und "Entfernen")
BEGRIFFE = {
    "einstellungen": "einstellungen|settings|preferences|zahnrad|zahnrädchen|gear|benutzereinstellungen|user settings|einstellungen öffnen|open settings", "suchen": "suchen|suche|search|find|finden|suchfeld|search box",
    "schliessen": "schliessen|close|zumachen|dismiss|kreuz|x", "minimieren": "minimieren|minimize", "maximieren": "maximieren|maximize",
    "mehr": "mehr|more|drei punkte|mehr optionen|weitere optionen|more options|weitere aktionen|more actions|mehr anzeigen|see more|overflow", "menue": "menü|menu|hauptmenü|main menu|hamburger",
    "zurueck": "zurück|back|go back|zurückgehen", "vor": "vorwärts|vor|forward|go forward", "weiter": "weiter|next|continue|fortfahren",
    "naechstes": "nächster titel|nächstes|nächster|next track|next song|skip forward|nächstes video|next|überspringen", "voriges": "vorheriger titel|vorheriges|vorheriger|voriger titel|previous track|previous song|previous",
    "anhang": "anhang|anhängen|anfügen|büroklammer|datei anhängen|datei anfügen|dateien anhängen|attach|attach file|attach files|attachment|attachments|add attachment", "emoji": "emoji|emojis|smiley|emoji auswählen|emojis öffnen|select emoji|open emoji picker|emoji picker",
    "senden": "senden|send|abschicken|absenden|nachricht senden|send message|papierflieger", "neuer_chat": "neuer chat|new chat|neue nachricht|new message|verfassen|compose",
    "auflegen": "auflegen|anruf beenden|gespräch beenden|leave call|hang up|end call|leave|trennen|verbindung trennen|disconnect|verlassen|anruf verlassen|gespräch verlassen|leave the call|huddle verlassen|leave huddle|meeting verlassen|besprechung verlassen|leave meeting",
    "anruf": "anrufen|anruf|sprachanruf|sprachanruf starten|voice call|start voice call|call|telefonhörer|audioanruf|audioanruf starten|audio call|start audio call|anruf starten|start call|huddle starten|start huddle|start a huddle", "videoanruf": "videoanruf|videoanruf starten|video call|start video call", "sprachnachricht": "sprachnachricht|sprachnachricht aufnehmen|voice message|record voice message",
    "rueckgaengig": "rückgängig|rückgängig machen|undo", "wiederholen": "wiederholen|wiederherstellen|redo", "kopieren": "kopieren|copy", "einfuegen": "einfügen|paste", "ausschneiden": "ausschneiden|cut", "umbenennen": "umbenennen|rename",
    "loeschen": "löschen|delete|papierkorb|trash", "speichern": "speichern|save|diskette", "speichern_unter": "speichern unter|save as", "drucken": "drucken|print", "aktualisieren": "aktualisieren|refresh|reload|neu laden",
    "teilen": "teilen|share", "herunterladen": "herunterladen|download", "hochladen": "hochladen|upload", "bearbeiten": "bearbeiten|edit", "favorit": "favorit|favoriten|stern|star|zu favoriten hinzufügen|add to favorites",
    "gefaellt": "gefällt mir|like|daumen hoch|thumbs up", "zufall": "zufall|zufallswiedergabe|zufällige wiedergabe|shuffle|shuffle aktivieren|enable shuffle", "schleife": "schleife|wiederholung|repeat|loop|wiederholen aktivieren|enable repeat",
    "lautstaerke": "lautstärke|volume|lautsprecher|speaker", "neuer_ordner": "neuer ordner|new folder|ordner erstellen", "neuer_tab": "neuer tab|new tab|tab hinzufügen|add new tab", "nach_oben": "nach oben|übergeordneter ordner|up|eine ebene höher",
    "ansicht": "ansicht|view", "sortieren": "sortieren|sort", "eigenschaften": "eigenschaften|properties", "details": "details|detailbereich|details pane", "vorschau": "vorschau|vorschaufenster|preview pane|preview",
    "fuellen": "füllen|farbe füllen|mit farbe füllen|farbeimer|eimer|fill|fill with color|paint bucket|bucket", "bleistift": "bleistift|pencil|stift", "pinsel": "pinsel|brush|brushes", "radierer": "radierer|radiergummi|eraser",
    "pipette": "pipette|farbauswahl|farbe auswählen|color picker|eyedropper", "lupe": "lupe|bildschirmlupe|magnifier", "auswahl": "auswahl|auswählen|select|selection", "zuschneiden": "zuschneiden|crop", "drehen": "drehen|rotate",
    "groesse": "grösse ändern|grösse|resize|grösse ändern und zerren|resize and skew", "farben": "farben bearbeiten|edit colors|edit color|farbe bearbeiten|farbrad|color wheel", "ebenen": "ebenen|layers|ebene", "vergroessern": "vergrössern|zoom in", "verkleinern": "verkleinern|zoom out",
    "schwarz": "schwarz|black", "weiss": "weiss|white", "rot": "rot|red", "gelb": "gelb|yellow", "gruen": "grün|green", "blau": "blau|blue", "orange": "orange", "lila": "lila|violett|purple", "braun": "braun|brown", "grau": "grau|gray|grey",
    "tuerkis": "türkis|turquoise|cyan", "rosa": "rosa|pink"}
WOERTER: dict[str, set[tuple[str, str]]] = {}  # Aufschrift -> {(Begriff, Seite)}; Seite "" bei allem, was kein Paar ist
for _name, _liste in BEGRIFFE.items():
    for _wort in _liste.split("|"):
        WOERTER.setdefault(_wort, set()).add((_name, ""))
for _name, _seiten in PAARE.items():
    for _seite in ("zu", "auf", "ding"):
        for _wort in filter(None, _seiten[_seite].split("|")):
            WOERTER.setdefault(_wort, set()).add((_name, _seite))
_NACH_BEGRIFF: dict[str, list[tuple[str, str]]] = {}
for _wort, _alle in WOERTER.items():
    for _name, _seite in _alle:
        _NACH_BEGRIFF.setdefault(_name, []).append((_wort, _seite))
for _alle in _NACH_BEGRIFF.values():
    _alle.sort(key=lambda x: -len(x[0]))
# Was um den Namen herum steht, wenn man einen Knopf beschreibt, und was in Kennungen steht, ohne etwas zu sagen
_DRUMHERUM = frozenset("der die das den dem ein eine einen the a an knopf button btn taste schaltfläche symbol icon schalter toggle switch image img umschalten öffnen open anzeigen show klick click ctl cmd id item control element action primary tool werkzeug "
                       "oben unten links rechts top bottom left right mein meine meinen my".split())
_FREMD = frozenset("von für alle alles of for all everyone".split())
_ANDERS = frozenset("nicht nie kein keine ohne aufheben beenden rückgängig unter alle alles als für von not don't never without stop as all undo for of from everyone".split())  # davor oder dahinter tut der Knopf etwas anderes

# In welche Richtung will er es? Aus seinem eigenen Satz ("Entmute mich"), denn die Aufschrift nennt oft nur den Schalter
_MIK = r"(?:mikro\w*|mic|microphone|ton|audio|sound)"
_AN, _AUS = r"\s+(?:bitte\s+|wieder\s+)*(?:(?:an|ein)(?:schalt\w*|mach\w*|stell\w*)?|on|aktivier\w*)\b", r"\s+(?:bitte\s+)?(?:aus(?:schalt\w*|mach\w*|stell\w*)?|off|deaktivier\w*)\b"
_WILL = {
    "ton": (rf"\b(?:mute|mut|muten|mutest)\b|\bstumm\s*(?:schalt|stell|mach)\w*|\b(?:schalt|stell|mach)\w*\s+(?:\w+\s+){{0,3}}stumm\b|\b{_MIK}{_AUS}|\bturn\s+(?:off\s+(?:my\s+|the\s+)?{_MIK}|(?:my\s+|the\s+)?{_MIK}\s+off)\b|\bsilence\b",
            rf"\b(?:ent-?\s?mut\w*|un-?\s?mut\w*|entstumm\w*)\b|\bstummschaltung\s+(?:\w+\s+){{0,2}}(?:auf|aus|weg|beend\w*|deaktivier\w*|aufheb\w*)\b|\bnicht\s+mehr\s+stumm\b|\b{_MIK}{_AN}|"
            rf"\bturn\s+(?:on\s+(?:my\s+|the\s+)?{_MIK}|(?:my\s+|the\s+)?{_MIK}\s+(?:back\s+)?on)\b"),
    "kopfhoerer": (r"\bdeafen\b|\btaub\s*(?:schalt|stell)\w*", r"\bundeafen\b|\btaubschaltung\s+(?:auf|aus|weg)\w*|\bnicht\s+mehr\s+taub\b"),
    "kamera": (rf"\b(?:kamera|webcam|camera){_AUS}|\bturn\s+(?:off\s+(?:my\s+|the\s+)?camera|(?:my\s+|the\s+)?camera\s+off)\b",
               rf"\b(?:kamera|webcam|camera){_AN}|\bturn\s+(?:on\s+(?:my\s+|the\s+)?camera|(?:my\s+|the\s+)?camera\s+(?:back\s+)?on)\b")}
_WILL = {k: tuple(re.compile(x) for x in v) for k, v in _WILL.items()}
GENAU = frozenset(_WILL)  # hier kommt es darauf an, was danach gilt: Wer sich stumm glaubt und es nicht ist, redet vor allen


def richtung(satz: str, paar: str) -> str:
    """"zu" (stumm, aus) oder "auf", wenn der Satz es eindeutig sagt; "" sonst, auch wenn er beides nennt."""
    if paar not in _WILL:
        return ""
    t = " ".join(re.sub(r"[^\w' ,-]+", " ", glatt(satz).replace("ß", "ss")).split())
    auf = _WILL[paar][1].search(t)
    zu = _WILL[paar][0].search(_WILL[paar][1].sub(" ", t))
    return "" if bool(auf) == bool(zu) else "auf" if auf else "zu"


@functools.lru_cache(maxsize=4096)
def begriffe(text: str, gesucht: bool = False) -> frozenset[tuple[str, str]]:
    """Wofür diese Aufschrift steht: {("ton", "zu")}, auch "der Mute-Button". gesucht: Das sind Claudes Worte, dann auch "Mikrofon wieder einschalten"; eine Aufschrift mit mehr
    Wörtern ("Stummschalten von Max") meint etwas anderes."""
    t = platt(text)
    if (da := WOERTER.get(t) or WOERTER.get(" ".join(w for w in t.split() if w not in _DRUMHERUM))):
        return frozenset(da)
    return frozenset((p, r) for p in _WILL if (r := richtung(text, p))) if gesucht and len(t.split()) <= 6 and not set(t.split()) & _FREMD else frozenset()


_RUFT = re.compile(r"(?<!\w)(?:\w*anruf\w*|call|ring|huddle|verlassen|leave|beitreten|join)(?!\w)")
_HINAUS = frozenset({"anruf", "videoanruf", "sprachnachricht", "senden", "auflegen", "teilen", "hochladen", "loeschen", "uebertragung", "ton", "kopfhoerer", "kamera"})


def statt_des_andern(typ: str, *aufschriften: str) -> bool:
    """Darf er hier klicken, wenn an dieser Stelle vor der Karte noch etwas anderes lag? Ein Eintrag, ein Link oder ein Feld öffnet nur etwas. Ein Knopf nur, wenn er sicher harmlos ist ("Einstellungen",
    "Suchen"): nie, was jemanden trifft, etwas wegnimmt oder wonach ihn andere hören und sehen ("Sprachanruf starten", "Server verlassen", "Kamera einschalten"), auch wenn das sonst keine Karte braucht."""
    namen = {name for text in aufschriften for name, _ in begriffe(text)}
    return not namen & _HINAUS and (typ in ("listitem", "treeitem", "tabitem", "edit", "combobox", "document", "text", "list", "tree") or typ == "hyperlink" and not _RUFT.search(" ".join(map(platt, aufschriften))) or bool(namen))


def ruft_an(aufschrift: str) -> bool:
    """Ruft dieser Knopf jemanden an ("Sprachanruf starten", "Video call")? Nicht "Anrufe" (die Liste) und nicht "Anruf mit Lea" (sie läuft schon)."""
    return bool({name for name, _ in begriffe(aufschrift)} & {"anruf", "videoanruf"})


def paar(gesucht: str) -> str:
    """Der Schalter, um den es geht ("ton"), sonst ''."""
    return next((b for b, _ in sorted(begriffe(gesucht, True)) if b in PAARE), "")


def seite(gesucht: str) -> str:
    """"Entmuten" will "auf", "Mute" will "zu", "Mikrofon" sagt es nicht."""
    seiten = {s for b, s in begriffe(gesucht, True) if b in PAARE}
    return seiten.pop() if len(seiten) == 1 and not seiten & {"ding", ""} else ""


def schluessel(gesucht: str) -> str:
    """Unter diesem Wort merkt er sich, wie er es gefunden hat: "Entmuten" und "Mute" sind derselbe Knopf."""
    b = sorted(begriffe(gesucht, True))
    return paar(gesucht) or (b[0][0] if len(b) == 1 else platt(gesucht))


# -- der Zustand -------------------------------------------------------------------------------------------------------------------
def _ist(text: str, schalter: bool | None) -> tuple[str, str]:
    for name, seite in sorted(begriffe(text)):
        if name not in PAARE:
            continue
        if seite == "ding":
            return name, "" if schalter is None else "auf" if schalter else "zu"
        if schalter:  # "Mute" gedrückt: stumm. "Stummschaltung aufheben" gedrückt: auch, die Aufschrift sagt, was ein Klick täte
            return name, "zu" if seite == "zu" and SCHALTERNAMEN.match(platt(text)) or seite == "auf" and name in HANDLUNG else ""
        if schalter is None or seite == "zu" or name not in HANDLUNG:
            return name, "auf" if seite == "zu" else "zu"
        return name, ""
    return "", ""


def ist(e) -> tuple[str, str]:
    """(Schalter, was gerade gilt): ("ton", "zu") heisst stumm. ("ton", "") heisst: Windows sagt es nicht."""
    name, wie = _ist(e.name, e.schalter)
    if not wie and e.hilfe:  # "Mikrofon", und der Tooltip sagt "Mikrofon ausschalten"
        n2, w2 = _ist(e.hilfe, e.schalter)
        if w2 and (not name or n2 == name):
            return n2, w2
    return name, wie


def in_worten(name: str, wie: str) -> str:
    return PAARE[name]["ist"][wie == "auf"] if name in PAARE and wie else ""


# -- wie gut passt ein Knopf? ------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Treffer:
    e: object  # uia.Element
    punkte: int
    grund: str  # für Claude; Namen vom Bildschirm setzt erst folge.py ein


def worte_der_kennung(kennung: str) -> str:
    """"MuteToggleButton" -> "mute", "btn-search" -> "search". Zufällige Kennungen (":r5:", "a1b2c3") ergeben nichts, was jemand sucht."""
    t = re.sub(r"(?<=[a-zäöü])(?=[A-ZÄÖÜ])|(?<=[A-Z])(?=[A-Z][a-z])|[^A-Za-zÄÖÜäöüß]+", " ", kennung or "").lower()
    return " ".join(w for w in t.split() if len(w) > 1 and w not in _DRUMHERUM)


@functools.lru_cache(maxsize=256)
def _darin(gesucht: str) -> re.Pattern:
    """Das Gesuchte selbst oder ein anderes Wort dafür, als ganzes Wort in einer längeren Aufschrift."""
    worte = {platt(gesucht)} | {w for n, _ in begriffe(gesucht, True) for w, _ in _NACH_BEGRIFF[n] if len(w) > 2}
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in sorted(worte, key=lambda w: (w != platt(gesucht), -len(w)))) + r")(?!\w)")


def _aehnlich(gesucht: str, aufschrift: str) -> tuple[int, str]:
    a, b = platt(gesucht), platt(aufschrift)
    if not a or not b:
        return 0, ""
    if a == b:
        return 100, "heisst genau so"
    ba, bb = begriffe(gesucht, True), begriffe(aufschrift)
    gleich = {n for n, _ in ba} & {n for n, _ in bb}
    if gleich:
        return (92 if ba & bb else 90), "ein anderes Wort dafür" if gleich - set(PAARE) or ba & bb else "derselbe Schalter"
    wa, wb = a.split(), b.split()
    if len(wb) > 8:  # ein ganzer Satz ist Inhalt, keine Aufschrift
        return 0, ""
    if (m := _darin(gesucht).search(b)):
        rest = [w for w in wb if w not in m[0].split() and w not in _DRUMHERUM]
        if not rest:
            return 88, "ein anderes Wort dafür"
        return (30 if set(rest) & _ANDERS - set(wa) else 60), "enthält das Wort"
    if len(wa) > 1 and set(wa) - _DRUMHERUM and set(wa) - _DRUMHERUM <= set(wb):
        return 55, "enthält die Wörter"
    return 0, ""


def _punkte(gesucht: str, e) -> tuple[int, str]:
    """Das Beste aus allem, was Windows zu diesem Element sagt. Woher es kommt, macht einen Unterschied: Der Name ist gemeint, die Kennung nur ein Hinweis."""
    p, grund = _aehnlich(gesucht, e.name)
    aus = [(p, grund)]
    if e.hilfe:
        p, grund = _aehnlich(gesucht, e.hilfe)
        aus.append((p - 5, f"sein Tooltip, {grund}"))
    if not benannt(e.name):
        for text, minus, woher in ((worte_der_kennung(e.kennung), 18, "seine interne Kennung"), (worte_der_kennung(e.klasse), 32, "seine interne Klasse")):
            p, grund = _aehnlich(gesucht, text)
            aus.append((p - minus, f"{woher}, {grund}"))
    return max(aus)


_ICH = re.compile(r"\b(?:mich|mir|mein\w*|ich|me|my|myself|i)\b")
_EIGEN = re.compile(r"\b(?:benutzerbereich|user area|eigen\w*|own|self|mich|mikrofon|mikro|microphone|mic|sprachsteuerung|voice controls|anrufsteuerung|call controls|besprechungssteuerung|meeting controls)\b")


def rang(gesucht: str, elemente: list, typen=None, satz: str = "", gemerkt: dict | None = None, rahmen: tuple = ()) -> list[Treffer]:
    """Die Knöpfe, die gemeint sein könnten, der wahrscheinlichste zuerst. satz: was der Nutzer sagte, für den Unterschied zwischen zwei gleichen."""
    aus, worte = [], set(platt(f"{gesucht} {satz}").split())
    for e in elemente:
        if not (e.sichtbar and e.an) or typen is not None and e.typ not in typen:
            continue
        p, grund = _punkte(gesucht, e)
        if gemerkt and (g := passt(gemerkt, e, elemente, rahmen)) > p:
            p, grund = g, "so ging es letztes Mal"
        if p <= 25:
            continue
        if e.typ in ("button", "splitbutton", "checkbox"):
            p += 2
        gruppe = {w for w in platt(e.gruppe).split() if len(w) > 3}
        if gruppe & worte:
            p, grund = p + 5, f"{grund}, und die Gruppe passt zum Satz"
        elif _ICH.search(glatt(satz)) and _EIGEN.search(platt(f"{e.gruppe} {e.name}")):
            p, grund = p + 5, f"{grund}, und es ist sein eigener"
        aus.append(Treffer(e, p, grund))
    aus.sort(key=lambda t: -t.punkte)
    return _ohne_doppelte(aus)


def _drin(a, b) -> bool:
    if not (a.rechteck and b.rechteck):
        return abs(a.x - b.x) <= 3 and abs(a.y - b.y) <= 3
    return all(x >= y - 2 for x, y in zip(a.rechteck[:2], b.rechteck[:2])) and all(x <= y + 2 for x, y in zip(a.rechteck[2:], b.rechteck[2:]))


def _ohne_doppelte(treffer: list[Treffer]) -> list[Treffer]:
    """Ein Knopf in einem Knopf, der gleich gut passt, ist kein zweites Ziel."""
    aus: list[Treffer] = []
    for t in treffer:
        if not any(_drin(t.e, a.e) or _drin(a.e, t.e) for a in aus):
            aus.append(t)
    return aus


def eindeutig(treffer: list[Treffer]) -> Treffer | None:
    """Der eine, auf den er ohne Rückfrage klickt: klar genug und klar vor dem nächsten."""
    return treffer[0] if treffer and treffer[0].punkte >= STARK and (len(treffer) == 1 or treffer[0].punkte - treffer[1].punkte >= ABSTAND) else None


# -- was von einem Knopf ohne Namen zu sagen ist -----------------------------------------------------------------------------------
def nachbarn(e, elemente: list) -> tuple[str, str]:
    """Die Namen links und rechts in derselben Zeile: "zwischen «Stummschalten» und «Einstellungen»"."""
    if not e.rechteck:
        return "", ""
    links = rechts = None
    for a in elemente:
        if a is e or not a.sichtbar or not a.rechteck or not benannt(a.name + a.hilfe) or not e.rechteck[1] <= a.y <= e.rechteck[3] or a.typ in ("document", "pane"):
            continue
        if a.rechteck[2] <= e.x and (links is None or a.x > links.x):
            links = a
        elif a.rechteck[0] >= e.x and (rechts is None or a.x < rechts.x):
            rechts = a
    return tuple((n.name if benannt(n.name) else n.hilfe) if n is not None else "" for n in (links, rechts))


def beschreibe(e, elemente: list = (), rein=lambda t, n=60: t[:n]) -> str:
    """Für die Liste an Claude, hinter Art und Name: was sonst noch weiterhilft, und nur das. rein: macht fremden Text unschädlich (taten.einzeilig)."""
    aus = []
    name, wie = ist(e)
    if wie:
        aus.append(in_worten(name, wie))
    elif e.schalter is not None:
        aus.append("an" if e.schalter else "aus")
    elif e.gewaehlt:
        aus.append("gewählt")
    if e.hilfe and platt(e.hilfe) != platt(e.name):
        aus.append(f"Tooltip '{rein(e.hilfe)}'")
    if not benannt(e.name):
        if (k := worte_der_kennung(e.kennung)):
            aus.append(f"Kennung '{rein(k, 40)}'")
        links, rechts = nachbarn(e, elemente)
        if links or rechts:
            aus.append(" und ".join(x for x in (f"rechts von '{rein(links, 30)}'" if links else "", f"links von '{rein(rechts, 30)}'" if rechts else "") if x))
        if e.gruppe:
            aus.append(f"in '{rein(e.gruppe, 30)}'")
    return "".join(f", {x}" for x in aus)


def symbole(elemente: list) -> list[int]:
    """Welche davon (Nummern) nur ein Symbol sind und unter die Lupe gehören: klein, sichtbar, ohne Namen und ohne Tooltip."""
    return [i for i, e in enumerate(elemente) if e.sichtbar and e.an and e.typ not in ("edit", "combobox", "document", "pane", "slider") and not benannt(e.name) and not benannt(e.hilfe)
            and e.rechteck and 6 <= e.rechteck[2] - e.rechteck[0] <= 140 and 6 <= e.rechteck[3] - e.rechteck[1] <= 140]


# -- Tastenkürzel, die ein Programm dafür hat --------------------------------------------------------------------------------------
# Nach bestem Wissen (Stand 2026), nicht nachgeschlagen und unter Windows nicht geprüft. Nur, was nichts sendet, löscht oder schliesst (auflegen nur, wo das Kürzel ohne Anruf nichts
# tut), und nur Kombinationen, die in einem Textfeld kein Zeichen tippen. Der Pförtner sieht jede Taste wie sonst auch.
_TEAMS = {"ton": "ctrl+shift+m", "kamera": "ctrl+shift+o", "suchen": "ctrl+e", "auflegen": "ctrl+shift+h"}
_WHATSAPP = {"suchen": "ctrl+f", "neuer_chat": "ctrl+n"}  # ctrl+shift+m stellt dort einen Chat stumm, nicht das Mikrofon
KUERZEL = {
    "discord.exe": {"ton": "ctrl+shift+m", "kopfhoerer": "ctrl+shift+d", "suchen": "ctrl+f", "emoji": "ctrl+e", "anhang": "ctrl+shift+u"},
    "slack.exe": {"ton": "ctrl+shift+space"},  # im Huddle; Strg+Umschalt+H startete ohne Huddle einen, darum steht es nicht hier
    "ms-teams.exe": _TEAMS, "teams.exe": _TEAMS, "zoom.exe": {"ton": "alt+a", "kamera": "alt+v"},
    "whatsapp.exe": _WHATSAPP, "whatsapp.root.exe": _WHATSAPP, "whatsappdesktop.exe": _WHATSAPP,
    "spotify.exe": {"naechstes": "ctrl+right", "voriges": "ctrl+left", "zufall": "ctrl+s", "schleife": "ctrl+r", "suchen": "ctrl+k"},
    "mspaint.exe": {"rueckgaengig": "ctrl+z", "wiederholen": "ctrl+y", "groesse": "ctrl+w", "speichern": "ctrl+s", "vergroessern": "ctrl+pageup", "verkleinern": "ctrl+pagedown", "vollbild": "F11"},
    "explorer.exe": {"neuer_ordner": "ctrl+shift+n", "umbenennen": "F2", "nach_oben": "alt+up", "zurueck": "alt+left", "vor": "alt+right", "aktualisieren": "F5", "suchen": "ctrl+f", "neuer_tab": "ctrl+t", "vorschau": "alt+p",
                     "details": "alt+shift+p"}}
_SCHREIBEN = {"rueckgaengig": "ctrl+z", "wiederholen": "ctrl+y", "speichern": "ctrl+s"}
_MEET = re.compile(r"^(?:google )?meet(?:$| [-\u2013\u2014])")


def taste(prozess: str, titel: str, gesucht: str) -> str:
    """Das Tastenkürzel für diesen Knopf in diesem Programm, sonst ''."""
    p, was = prozess.lower(), schluessel(gesucht)
    if _MEET.match(glatt(titel)):
        return {"ton": "ctrl+d", "kamera": "ctrl+e"}.get(was, "")
    return KUERZEL.get(p, {}).get(was) or (_SCHREIBEN.get(was, "") if p in SCHREIBPROGRAMME else "")


# -- der Pförtner erfährt mehr -----------------------------------------------------------------------------------------------------
def strenger(lage, gemeint: str, regeln):
    """Nennt Windows den Knopf nicht, aber Claude sucht "Senden" oder "Kaufen": Dann gilt für den Pförtner dieses Wort. Nur in diese Richtung: Dass ein Knopf ohne Namen harmlos sei, glaubt er Claude nie."""
    if not benannt(gemeint) or benannt(lage.element) or benannt(lage.sichtbar) or not (lage.typ in UNBENANNT_FRAGEN | KNOPF_TYPEN | BEHAELTER):
        return lage
    wort = hat_wort(gemeint, regeln.nie_druecken) or next((t for t in regeln.nie_druecken_teile if t in glatt(gemeint)), "") or hat_wort(gemeint, regeln.erst_fragen)
    # Ein Klick auf ein blosses "document" oder "pane" gilt dem Pförtner als Inhalt: Hier ist es der gesuchte Knopf
    return replace(lage, sichtbar=gemeint, typ=lage.typ if lage.typ in UNBENANNT_FRAGEN - {"document"} else "custom") if wort else lage


# -- Was geklappt hat --------------------------------------------------------------------------------------------------------------
def merkmal(e, elemente: list, rahmen: tuple = ()) -> dict:
    """Woran er diesen Knopf wiedererkennt. Hat er einen Namen, genügt der; sonst Kennung, Grösse, Nachbarn und wie weit er von der nächsten Ecke des Fensters weg liegt."""
    m = {"typ": e.typ}
    if benannt(e.name):
        return m | {"name": e.name[:80]}
    if re.fullmatch(r"[A-Za-z][A-Za-z_-]{2,60}", e.kennung or ""):  # ohne Ziffern: sonst vielleicht bei jedem Start eine andere
        m["kennung"] = e.kennung
    if e.rechteck:
        l, o, r, u = e.rechteck
        m["gross"] = [r - l, u - o]
        if rahmen:
            m["ecke"] = min(([x, y, dx, dy] for x, dx in (("links", e.x - rahmen[0]), ("rechts", rahmen[2] - e.x)) for y, dy in (("oben", e.y - rahmen[1]), ("unten", rahmen[3] - e.y))), key=lambda k: k[2] + k[3])
    if any(n := nachbarn(e, elemente)):
        m["nachbarn"] = [x[:60] for x in n]
    return m


def passt(m: dict, e, elemente: list, rahmen: tuple = ()) -> int:
    """Ist das der gemerkte Knopf? Punkte wie in _punkte, 0 heisst nein."""
    if e.typ != m.get("typ"):
        return 0
    if m.get("name"):
        return 96 if platt(e.name) == platt(m["name"]) else 0
    if benannt(e.name):
        return 0
    da = merkmal(e, elemente, rahmen)
    if "gross" in m and "gross" in da and any(abs(a - b) > 3 for a, b in zip(m["gross"], da["gross"])):
        return 0
    if m.get("kennung"):
        return 94 if m["kennung"] == da.get("kennung") else 0
    ecke = "ecke" in m and "ecke" in da and m["ecke"][:2] == da["ecke"][:2] and all(abs(a - b) <= 6 for a, b in zip(m["ecke"][2:], da["ecke"][2:]))
    return 90 if ecke else 84 if m.get("nachbarn") and m["nachbarn"] == da.get("nachbarn") and all(m["nachbarn"]) else 0


_BROWSER_AM_ENDE = re.compile(r"(?:\s[-\u2013\u2014]\s(?:google chrome|chromium|brave|microsoft edge|mozilla firefox|opera|vivaldi|arc|persönlich|personal|privates surfen|inprivate))+$")
_NICHT_DIE_SEITE = re.compile(r"^\(\d+\+?\)\s*|\s(?:und|and) \d+ (?:weitere seiten?|more pages?)$")


def programm(lage, browser=()) -> str:
    """Unter diesem Namen merkt er sich etwas. Store-Apps laufen alle im selben Rahmen: Dort sagt erst der Titel, welche es ist. Im Browser (browser: regeln.browser) gilt es nur für diese Seite,
    nach dem Ende ihres Titels: Alt+S speichert auf der einen und sendet auf der anderen."""
    p = lage.prozess.lower()
    if p in browser:
        titel = _NICHT_DIE_SEITE.sub("", _BROWSER_AM_ENDE.sub("", glatt(lage.titel)))
        return f"{p} {re.split(r' [-\u2013\u2014|·] ', titel)[-1].strip()[:40]}"
    return f"{p} {glatt(re.split(' [-|] ', lage.titel)[-1])[:40]}" if p in HUELLEN else p


class Gemerkt:
    """Je Programm: wie er einen Knopf gefunden hat, den es unter dem gesuchten Namen nicht gab. Auf der Platte stehen nur Programm, Suchwort und Aufschrift oder Lage des Knopfs.

    Gelten soll es erst, wenn der Auftrag zu Ende ist (fertig): Fand Claude beim zweiten Versuch einen anderen, zählt der letzte. Sagt der Nutzer gleich danach "Nein, falsch", ist es wieder weg."""

    def __init__(self, pfad: Path | None = None, uhr=time.time):
        self.pfad, self.uhr, self._sperre = pfad, uhr, threading.RLock()
        self.alle: dict[str, dict] = {}  # "discord.exe|ton" -> {"taste": ...} oder {"merkmal": {...}}, dazu "zeit" und "mal"
        self._sucht: tuple | None = None  # (Schlüssel): Diesen Knopf fand er in diesem Auftrag nicht von selbst
        self._seither = 0  # so viele Handlungen seit dieser Suche, sie selbst mitgezählt
        self._neu: dict[str, dict] = {}
        self._zuletzt: list[str] = []
        self._wann = -1e9
        try:
            roh = json.loads(pfad.read_text(encoding="utf-8")) if pfad else {}
            grenze = uhr() - VERGISST_TAGE * 86400
            self.alle = {k: v for k, v in roh.items() if isinstance(v, dict) and (isinstance(v.get("taste"), str) or isinstance(v.get("merkmal"), dict)) and float(v.get("zeit") or 0) > grenze} if isinstance(roh, dict) else {}
        except (OSError, ValueError, TypeError):
            pass

    @property
    def sucht(self) -> bool:
        """Fand er in diesem Auftrag einen Knopf nicht, und ist jetzt Claude dran?"""
        return self._sucht is not None

    @staticmethod
    def _kennung(prozess: str, gesucht: str) -> str:
        return f"{prozess.lower()}|{schluessel(gesucht)[:60]}"

    def weg(self, prozess: str, gesucht: str) -> dict | None:
        with self._sperre:
            k = self._kennung(prozess, gesucht)
            return self._neu.get(k) or self.alle.get(k)

    def merke(self, prozess: str, gesucht: str, **weg) -> None:
        """Er selbst fand ihn auf einem Umweg: merkmal=..., taste=..."""
        with self._sperre:
            self._neu[self._kennung(prozess, gesucht)] = weg

    def nicht_gefunden(self, prozess: str, gesucht: str) -> None:
        """Jetzt ist Claude dran. Was er als Nächstes nimmt, war wohl gemeint."""
        with self._sperre:
            self._sucht, self._seither = (prozess.lower(), self._kennung(prozess, gesucht), gesucht), 0

    def gemeint(self, prozess: str) -> str:
        """Wonach er in diesem Programm zuletzt vergeblich suchte. Im Browser auf jeder Seite: Damit fragt der Pförtner höchstens mehr (strenger), und mancher Titel ändert sich ständig."""
        return self._sucht[2] if self._sucht is not None and self._sucht[0].split(" ")[0] == prozess.lower().split(" ")[0] else ""

    def eben(self, prozess: str) -> str:
        """Wie gemeint, aber nur, solange er seit der Suche nichts anderes tat: Dann gehört auf die Karte, was er nicht fand."""
        return self.gemeint(prozess) if self._seither <= 1 else ""

    def gewaehlt(self, prozess: str, m: dict) -> None:
        """Claude nahm eine Nummer aus der Liste oder der Lupe."""
        with self._sperre:
            if self._sucht is not None and self._sucht[0] == prozess.lower():
                self._neu[self._sucht[1]] = {"merkmal": m}

    def handlung(self, name: str, prozess: str = "", kombi: str = "") -> None:
        """Jede Handlung danach. Drückte Claude stattdessen eine Tastenkombination, und war das die letzte, war sie der Ersatz (so ging es mit Discord)."""
        with self._sperre:
            if self._sucht is None:
                return
            self._seither += 1
            k = self._sucht[1]
            if name == "key" and self._sucht[0] == prozess.lower() and k not in self._neu and _ersatz(kombi):
                self._neu[k] = {"taste": kombi, "_vielleicht": True}
            elif self._neu.get(k, {}).get("_vielleicht"):
                del self._neu[k]

    def fertig(self) -> None:
        """Der Auftrag ist zu Ende: Was er dabei herausfand, gilt."""
        with self._sperre:
            neu, self._neu, self._sucht = self._neu, {}, None
            if not neu:
                return
            for k, v in neu.items():
                v = {x: y for x, y in v.items() if x != "_vielleicht"}
                alt = self.alle.pop(k, {})
                gleich = {x: y for x, y in alt.items() if x in ("taste", "merkmal")} == v
                self.alle[k] = v | {"zeit": round(self.uhr()), "mal": alt.get("mal", 0) + 1 if gleich else 1}
            self._zuletzt, self._wann = list(neu), self.uhr()
            self.alle = dict(list(self.alle.items())[-MERKT:])
            self._sichere()

    def war_falsch(self) -> None:
        """Er widersprach gleich danach."""
        with self._sperre:
            self._neu, self._sucht = {}, None
            if self.uhr() - self._wann < FALSCH_S and any(self.alle.pop(k, None) for k in self._zuletzt):
                self._sichere()
            self._zuletzt = []

    def _sichere(self) -> None:
        if self.pfad is None:
            return
        try:
            _schreibe_ganz(self.pfad, json.dumps(self.alle, ensure_ascii=False, indent=1))
        except OSError:
            pass


# Tasten, die nie für einen Knopf stehen: kopieren, einfügen, alles auswählen, suchen, blättern, Fenster wechseln oder schliessen
_NIE_ERSATZ = frozenset({"ctrl+a", "ctrl+c", "ctrl+v", "ctrl+x", "ctrl+z", "ctrl+f", "ctrl+k", "ctrl+l", "ctrl+w", "ctrl+q", "alt+f4", "alt+tab", "ctrl+tab", "ctrl+shift+tab", "ctrl+home", "ctrl+end"})


def _ersatz(kombi: str) -> bool:
    k = re.sub(r"\s+", "", kombi.lower()).replace("control", "ctrl").replace("strg", "ctrl")
    return re.fullmatch(r"(?:(?:ctrl|alt|shift)\+){1,3}(?:[a-z0-9]|f\d\d?)", k) is not None and k not in _NIE_ERSATZ and not re.fullmatch(r"shift\+[a-z0-9]", k)
