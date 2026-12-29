"""Find buttons that Windows names differently than the user, or not at all. Pure logic without
Windows, so it can be tested anywhere.

"Entmute mich": in Discord the button is called "Stummschalten" and is a toggle that is on right
now. In Paint and in the Explorer it is often only an icon. sequence.py goes on in order, and every
way leads through the same gatekeeper as an ordinary click:
1. exactly this name (uia.search, as always: nothing is added here, and it does not get faster by
   it)
2. ranked(): everything else that Windows knows (uia.survey): other words for it, the tooltip, the
   internal id, the group around it
3. shortcut_for(): the keyboard shortcut that this program has for it
4. the magnifier (eyes.magnify): all buttons without a name enlarged and with a number, then Claude
   chooses

What worked is kept in ButtonMemory (knoepfe.json in the data folder) and comes first the next time.

routine_matching.py and habits.py do not fit for this: the one recognises whole routines by the
sentence (and keeps only checksums), the other is what the user sets.
"""

from __future__ import annotations

import contextlib
import functools
import json
import re
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..common.configuration import write_atomically
from ..safety.gatekeeper import (
    ASK_IF_UNNAMED,
    BUTTON_ROLES,
    CONTAINER_ROLES,
    HOST_APPS,
    WRITING_APPS,
    Target,
    find_word,
    normalized,
)

if TYPE_CHECKING:
    from ..common.configuration import Rules
    from .uia import Element

# from this many points on Morph clicks by itself, and only if the second one is at least MARGIN
# points behind
STRONG, MARGIN = 70, 4
MAX_ICONS = 24  # at most this many buttons the magnifier shows
FORGETS_AFTER_DAYS, MAX_REMEMBERED, WRONG_WITHIN_S = 180, 200, 180.0

# -- comparing labels -----------------------------------------------------------------------------
# What Windows appends to the name without changing it: "Speichern unter...", "Speichern Strg+S",
# "Suchen (Strg+F)", "Aktualisieren (F5)". Never "(Test)", "(D:)" or "(1)": that is another target
_WITH_KEYS = r"(?:(?:strg|ctrl|alt|umschalt|shift|win)\s?\+\s?)+\S{1,8}"
_SUFFIX = re.compile(
    rf"(?:\s*(?:\.\.\.|:|\((?:{_WITH_KEYS}|f\d\d?|esc|entf|del|enter|eingabe(?:taste)?|return|"
    rf"einfg|pos1|leertaste|rücktaste)\)|{_WITH_KEYS}))+$"
)
# "Stummschalten (m)" and "Stummschalten Tastenkombination „m“" are the names on YouTube
_KEY_BEHIND = re.compile(
    r"\s*(?:\([a-z]\)|,?\s*(?:tastenkombination|tastenkürzel|tastaturkürzel|"
    r"keyboard shortcut)\b.*)$"
)


def core_name(name: str) -> str:
    return _SUFFIX.sub("", normalized(name)).strip()


def shortcut_in(name: str) -> str:
    found = _SUFFIX.search(normalized(name))
    return (
        re.sub(r"[\s().:]", "", found[0]).replace("strg", "ctrl").replace("umschalt", "shift")
        if found
        else ""
    )


@functools.lru_cache(maxsize=4096)
def words_only(text: str) -> str:
    """Only the words, "ß" like "ss" (Claude writes "Schliessen", Windows "Schließen")."""
    text_low = _KEY_BEHIND.sub("", core_name(text)).replace("ß", "ss").replace("’", "'")
    return " ".join(re.sub(r"[^\w' ]+|_", " ", text_low).split())


def has_word(text: str) -> bool:
    """Is there a word?

    Icon fonts name their sign from the private range, that tells nobody anything.
    """
    return re.search(r"\w", text or "") is not None


# Toggles and pairs: what the button is called that switches it off (zu) or on (auf), and what it is
# called plainly (ding). Added to that, what holds afterwards (zu, auf).
PAIRS: dict[str, dict[str, Any]] = {
    "ton": {
        "zu": "mute|muten|stumm|stummschalten|stumm schalten|mich stummschalten|mute me|mute self|"
        "mute microphone|mute mic|mute my microphone|mute my mic|mute audio|mute my audio|"
        "turn off microphone|turn off mic|microphone off|mic off|"
        "mikrofon stummschalten|mikrofon stumm schalten|mikro stummschalten|mikrofon ausschalten|"
        "mikrofon deaktivieren|mikrofon aus|mikro aus|mikro ausschalten|ton aus|ton ausschalten|"
        "audio stummschalten",
        "auf": "unmute|unmute me|unmute self|unmute microphone|unmute mic|unmute my microphone|"
        "unmute my mic|unmute audio|unmute my audio|turn on microphone|turn on mic|"
        "microphone on|mic on|entmute|entmuten|entstummen|"
        "stummschaltung aufheben|stummschaltung deaktivieren|stummschaltung aus|"
        "stummschaltung beenden|mikrofon einschalten|mikrofon aktivieren|mikrofon an|mikro an|"
        "mikro einschalten|"
        "stummschaltung des mikrofons aufheben|mikrofon stummschaltung aufheben|ton an|ton ein|"
        "ton einschalten|audio aktivieren|laut schalten",
        "ding": "mikrofon|mikro|microphone|mic|stummschaltung|mute unmute|toggle mute",
        "ist": ("stumm", "nicht stumm"),
    },
    "kopfhoerer": {
        "zu": "deafen|taub schalten|taubschalten|taub stellen|ein und ausgabe deaktivieren|"
        "audioausgabe deaktivieren|kopfhörer aus|kopfhörer stummschalten",
        "ist": ("taub geschaltet", "nicht taub geschaltet"),
        "auf": "undeafen|taubschaltung aufheben|ein und ausgabe aktivieren|"
        "audioausgabe aktivieren|kopfhörer an|kopfhörer einschalten",
        "ding": "kopfhörer|headphones|headset|toggle deafen",
    },
    "kamera": {
        "zu": "kamera ausschalten|kamera deaktivieren|kamera aus|video ausschalten|"
        "video deaktivieren|video beenden|stop video|turn off camera|turn camera off|"
        "turn off video|camera off",
        "ist": ("Kamera aus", "Kamera an"),
        "auf": "kamera einschalten|kamera aktivieren|kamera an|video einschalten|video aktivieren|"
        "video starten|start video|turn on camera|turn camera on|turn on video|camera on",
        "ding": "kamera|camera|webcam",
    },
    "wiedergabe": {
        "zu": "pause|pausieren|anhalten|wiedergabe anhalten|wiedergabe pausieren",
        "auf": "play|wiedergabe|wiedergeben|abspielen|fortsetzen|resume|wiedergabe fortsetzen",
        "ding": "play pause|wiedergabe pause",
        "ist": ("angehalten", "läuft"),
    },
    "vollbild": {
        "zu": "vollbild beenden|vollbildmodus beenden|exit full screen|exit fullscreen|"
        "leave full screen",
        "auf": "vollbild|vollbildmodus|ganzer bildschirm|fullscreen|full screen|enter full screen|"
        "enter fullscreen",
        "ding": "",
        "ist": ("kein Vollbild", "Vollbild"),
    },
    "uebertragung": {
        "zu": "freigabe beenden|bildschirmübertragung beenden|übertragung beenden|stop sharing|"
        "stop presenting|stop streaming|bildschirmfreigabe beenden",
        "ist": ("wird nicht geteilt", "wird geteilt"),
        "auf": "bildschirm teilen|bildschirm freigeben|bildschirm übertragen|"
        "deinen bildschirm übertragen|deinen bildschirm teilen|share screen|"
        "share your screen|share my screen|jetzt präsentieren|present now",
        "ding": "bildschirmfreigabe|screen share",
    },
}
# on means here: muted. "Kamera ausschalten" as a toggle on the other hand does not say what "on"
# means
TOGGLE_NAMES = re.compile(r"^(?:mute|deafen|stumm|taub|toggle)")
# if "Stummschaltung aufheben" is written there, it is muted, even if the toggle reports "on"
LABEL_IS_ACTION = frozenset({"ton", "kopfhoerer"})

# The same thing, other words. What does not do the same is listed apart ("Speichern" and "Speichern
# unter", "Löschen" and "Entfernen")
CONCEPTS = {
    "einstellungen": "einstellungen|settings|preferences|zahnrad|zahnrädchen|gear|"
    "benutzereinstellungen|user settings|einstellungen öffnen|open settings",
    "suchen": "suchen|suche|search|find|finden|suchfeld|search box",
    "schliessen": "schliessen|close|zumachen|dismiss|kreuz|x",
    "minimieren": "minimieren|minimize",
    "maximieren": "maximieren|maximize",
    "mehr": "mehr|more|drei punkte|mehr optionen|weitere optionen|more options|weitere aktionen|"
    "more actions|mehr anzeigen|see more|overflow",
    "menue": "menü|menu|hauptmenü|main menu|hamburger",
    "zurueck": "zurück|back|go back|zurückgehen",
    "vor": "vorwärts|vor|forward|go forward",
    "weiter": "weiter|next|continue|fortfahren",
    "naechstes": "nächster titel|nächstes|nächster|next track|next song|skip forward|"
    "nächstes video|next|überspringen",
    "voriges": "vorheriger titel|vorheriges|vorheriger|voriger titel|previous track|previous song|"
    "previous",
    "anhang": "anhang|anhängen|anfügen|büroklammer|datei anhängen|datei anfügen|dateien anhängen|"
    "attach|attach file|attach files|attachment|attachments|add attachment",
    "emoji": "emoji|emojis|smiley|emoji auswählen|emojis öffnen|select emoji|open emoji picker|"
    "emoji picker",
    "senden": "senden|send|abschicken|absenden|nachricht senden|send message|papierflieger",
    "neuer_chat": "neuer chat|new chat|neue nachricht|new message|verfassen|compose",
    "auflegen": "auflegen|anruf beenden|gespräch beenden|leave call|hang up|end call|leave|"
    "trennen|verbindung trennen|disconnect|verlassen|anruf verlassen|"
    "gespräch verlassen|leave the call|huddle verlassen|leave huddle|"
    "meeting verlassen|besprechung verlassen|leave meeting",
    "anruf": "anrufen|anruf|sprachanruf|sprachanruf starten|voice call|start voice call|call|"
    "telefonhörer|audioanruf|audioanruf starten|audio call|start audio call|"
    "anruf starten|start call|huddle starten|start huddle|start a huddle",
    "videoanruf": "videoanruf|videoanruf starten|video call|start video call",
    "sprachnachricht": "sprachnachricht|sprachnachricht aufnehmen|voice message|"
    "record voice message",
    "rueckgaengig": "rückgängig|rückgängig machen|undo",
    "wiederholen": "wiederholen|wiederherstellen|redo",
    "kopieren": "kopieren|copy",
    "einfuegen": "einfügen|paste",
    "ausschneiden": "ausschneiden|cut",
    "umbenennen": "umbenennen|rename",
    "loeschen": "löschen|delete|papierkorb|trash",
    "speichern": "speichern|save|diskette",
    "speichern_unter": "speichern unter|save as",
    "drucken": "drucken|print",
    "aktualisieren": "aktualisieren|refresh|reload|neu laden",
    "teilen": "teilen|share",
    "herunterladen": "herunterladen|download",
    "hochladen": "hochladen|upload",
    "bearbeiten": "bearbeiten|edit",
    "favorit": "favorit|favoriten|stern|star|zu favoriten hinzufügen|add to favorites",
    "gefaellt": "gefällt mir|like|daumen hoch|thumbs up",
    "zufall": "zufall|zufallswiedergabe|zufällige wiedergabe|shuffle|shuffle aktivieren|"
    "enable shuffle",
    "schleife": "schleife|wiederholung|repeat|loop|wiederholen aktivieren|enable repeat",
    "lautstaerke": "lautstärke|volume|lautsprecher|speaker",
    "neuer_ordner": "neuer ordner|new folder|ordner erstellen",
    "neuer_tab": "neuer tab|new tab|tab hinzufügen|add new tab",
    "nach_oben": "nach oben|übergeordneter ordner|up|eine ebene höher",
    "ansicht": "ansicht|view",
    "sortieren": "sortieren|sort",
    "eigenschaften": "eigenschaften|properties",
    "details": "details|detailbereich|details pane",
    "vorschau": "vorschau|vorschaufenster|preview pane|preview",
    "fuellen": "füllen|farbe füllen|mit farbe füllen|farbeimer|eimer|fill|fill with color|"
    "paint bucket|bucket",
    "bleistift": "bleistift|pencil|stift",
    "pinsel": "pinsel|brush|brushes",
    "radierer": "radierer|radiergummi|eraser",
    "pipette": "pipette|farbauswahl|farbe auswählen|color picker|eyedropper",
    "lupe": "lupe|bildschirmlupe|magnifier",
    "auswahl": "auswahl|auswählen|select|selection",
    "zuschneiden": "zuschneiden|crop",
    "drehen": "drehen|rotate",
    "groesse": "grösse ändern|grösse|resize|grösse ändern und zerren|resize and skew",
    "farben": "farben bearbeiten|edit colors|edit color|farbe bearbeiten|farbrad|color wheel",
    "ebenen": "ebenen|layers|ebene",
    "vergroessern": "vergrössern|zoom in",
    "verkleinern": "verkleinern|zoom out",
    "schwarz": "schwarz|black",
    "weiss": "weiss|white",
    "rot": "rot|red",
    "gelb": "gelb|yellow",
    "gruen": "grün|green",
    "blau": "blau|blue",
    "orange": "orange",
    "lila": "lila|violett|purple",
    "braun": "braun|brown",
    "grau": "grau|gray|grey",
    "tuerkis": "türkis|turquoise|cyan",
    "rosa": "rosa|pink",
}
# label -> {(concept, side)}; side "" for everything that is not a pair
WORDS: dict[str, set[tuple[str, str]]] = {}
for _concept, _list in CONCEPTS.items():
    for _word in _list.split("|"):
        WORDS.setdefault(_word, set()).add((_concept, ""))
for _concept, _sides in PAIRS.items():
    for _side in ("zu", "auf", "ding"):
        for _word in filter(None, _sides[_side].split("|")):
            WORDS.setdefault(_word, set()).add((_concept, _side))
_BY_CONCEPT: dict[str, list[tuple[str, str]]] = {}
for _word, _all in WORDS.items():
    for _concept, _side in _all:
        _BY_CONCEPT.setdefault(_concept, []).append((_word, _side))
for _labels in _BY_CONCEPT.values():
    _labels.sort(key=lambda x: -len(x[0]))
# What stands around the name when somebody describes a button, and what stands in ids without
# saying anything
_FILLER = frozenset(
    """
        der die das den dem ein eine einen the a an knopf button btn taste schaltfläche symbol icon
        schalter toggle switch image img umschalten öffnen open anzeigen show klick click ctl cmd id
        item control element action primary tool werkzeug oben unten links rechts top bottom left
        right mein meine meinen my
        """.split()
)
_ABOUT_OTHERS = frozenset("von für alle alles of for all everyone".split())
# if one of these words stands before or after the label, the button does something else
_DIFFERENT = frozenset(
    """
        nicht nie kein keine ohne aufheben beenden rückgängig unter alle alles als für von not don't
        never without stop as all undo for of from everyone
        """.split()
)

# Which way does the user want it? From their own sentence ("Entmute mich"), because the label often
# names only the toggle
_MIC = r"(?:mikro\w*|mic|microphone|ton|audio|sound)"
_ON, _OFF = (
    r"\s+(?:bitte\s+|wieder\s+)*(?:(?:an|ein)(?:schalt\w*|mach\w*|stell\w*)?|on|aktivier\w*)\b",
    r"\s+(?:bitte\s+)?(?:aus(?:schalt\w*|mach\w*|stell\w*)?|off|deaktivier\w*)\b",
)
_WANTS_WORDS = {
    "ton": (
        rf"\b(?:mute|mut|muten|mutest)\b|\bstumm\s*(?:schalt|stell|mach)\w*|\b(?:schalt|stell|"
        rf"mach)\w*\s+(?:\w+\s+){{0,3}}stumm\b|\b{_MIC}{_OFF}|\bturn\s+(?:off\s+(?:my\s+|"
        rf"the\s+)?{_MIC}|(?:my\s+|the\s+)?{_MIC}\s+off)\b|\bsilence\b",
        rf"\b(?:ent-?\s?mut\w*|un-?\s?mut\w*|entstumm\w*)\b|"
        rf"\bstummschaltung\s+(?:\w+\s+){{0,2}}(?:auf|aus|weg|beend\w*|deaktivier\w*|aufheb\w*)\b|"
        rf"\bnicht\s+mehr\s+stumm\b|\b{_MIC}{_ON}|"
        rf"\bturn\s+(?:on\s+(?:my\s+|the\s+)?{_MIC}|(?:my\s+|the\s+)?{_MIC}\s+(?:back\s+)?on)\b",
    ),
    "kopfhoerer": (
        r"\bdeafen\b|\btaub\s*(?:schalt|stell)\w*",
        r"\bundeafen\b|\btaubschaltung\s+(?:auf|aus|weg)\w*|\bnicht\s+mehr\s+taub\b",
    ),
    "kamera": (
        rf"\b(?:kamera|webcam|camera){_OFF}|\bturn\s+(?:off\s+(?:my\s+|the\s+)?camera|(?:my\s+|"
        rf"the\s+)?camera\s+off)\b",
        rf"\b(?:kamera|webcam|camera){_ON}|\bturn\s+(?:on\s+(?:my\s+|the\s+)?camera|(?:my\s+|"
        rf"the\s+)?camera\s+(?:back\s+)?on)\b",
    ),
}
_WANTS = {pair: (re.compile(off), re.compile(on)) for pair, (off, on) in _WANTS_WORDS.items()}
# here it matters what holds afterwards: whoever believes to be muted and is not speaks in front of
# everybody
EXACT = frozenset(_WANTS)


def direction(sentence: str, pair: str) -> str:
    """ "zu" (muted, off) or "auf" if the sentence says it clearly; "" otherwise, also if it names
    both.
    """
    if pair not in _WANTS:
        return ""
    text_low = " ".join(re.sub(r"[^\w' ,-]+", " ", normalized(sentence).replace("ß", "ss")).split())
    on = _WANTS[pair][1].search(text_low)
    off = _WANTS[pair][0].search(_WANTS[pair][1].sub(" ", text_low))
    return "" if bool(on) == bool(off) else "auf" if on else "zu"


@functools.lru_cache(maxsize=4096)
def concepts(text: str, wanted: bool = False) -> frozenset[tuple[str, str]]:
    """What this label stands for: {("ton", "zu")}, also "der Mute-Button".

    wanted: these are Claude's words, then also "Mikrofon wieder einschalten"; a label with more
    words ("Stummschalten von Max") means something else.
    """
    text_low = words_only(text)
    if known := WORDS.get(text_low) or WORDS.get(
        " ".join(word for word in text_low.split() if word not in _FILLER)
    ):
        return frozenset(known)
    return (
        frozenset((concept, way) for concept in _WANTS if (way := direction(text, concept)))
        if wanted and len(text_low.split()) <= 6 and not set(text_low.split()) & _ABOUT_OTHERS
        else frozenset()
    )


_CALLS = re.compile(r"(?<!\w)(?:\w*anruf\w*|call|ring|huddle|verlassen|leave|beitreten|join)(?!\w)")
_REACHES_OTHERS = frozenset(
    {
        "anruf",
        "videoanruf",
        "sprachnachricht",
        "senden",
        "auflegen",
        "teilen",
        "hochladen",
        "loeschen",
        "uebertragung",
        "ton",
        "kopfhoerer",
        "kamera",
    }
)


def may_click_instead(role: str, *labels: str) -> bool:
    """May Morph click here if something else lay at this spot before the card?

    An entry, a link or a field only opens something. A button only if it is surely harmless
    ("Einstellungen", "Suchen"): never what reaches somebody, takes something away or lets others
    hear and see the user ("Sprachanruf starten", "Server verlassen", "Kamera einschalten"), even if
    that needs no card otherwise.
    """
    names = {name for text in labels for name, _ in concepts(text)}
    return not names & _REACHES_OTHERS and (
        role
        in (
            "listitem",
            "treeitem",
            "tabitem",
            "edit",
            "combobox",
            "document",
            "text",
            "list",
            "tree",
        )
        or role == "hyperlink"
        and not _CALLS.search(" ".join(map(words_only, labels)))
        or bool(names)
    )


def places_call(label: str) -> bool:
    """Does this button call somebody ("Sprachanruf starten", "Video call")?

    Not "Anrufe" (the list) and not "Anruf mit Lea" (it is running already).
    """
    return bool({name for name, _ in concepts(label)} & {"anruf", "videoanruf"})


def toggle_of(wanted: str) -> str:
    """The toggle it is about ("ton"), otherwise ''."""
    return next((concept for concept, _ in sorted(concepts(wanted, True)) if concept in PAIRS), "")


def side_of(wanted: str) -> str:
    """ "Entmuten" wants "auf", "Mute" wants "zu", "Mikrofon" does not say."""
    sides = {side for concept, side in concepts(wanted, True) if concept in PAIRS}
    return sides.pop() if len(sides) == 1 and not sides & {"ding", ""} else ""


def memory_key(wanted: str) -> str:
    """Under this word Morph remembers how it was found: "Entmuten" and "Mute" are one button."""
    concept = sorted(concepts(wanted, True))
    return toggle_of(wanted) or (concept[0][0] if len(concept) == 1 else words_only(wanted))


# -- the state ------------------------------------------------------------------------------------
def _state(text: str, toggle: bool | None) -> tuple[str, str]:
    for name, side in sorted(concepts(text)):
        if name not in PAIRS:
            continue
        if side == "ding":
            return name, "" if toggle is None else "auf" if toggle else "zu"
        # "Mute" pressed: muted. "Stummschaltung aufheben" pressed: muted too, because the label
        # says what a click would do
        if toggle:
            return name, "zu" if side == "zu" and TOGGLE_NAMES.match(
                words_only(text)
            ) or side == "auf" and name in LABEL_IS_ACTION else ""
        if toggle is None or side == "zu" or name not in LABEL_IS_ACTION:
            return name, "auf" if side == "zu" else "zu"
        return name, ""
    return "", ""


def state_of(element: Any) -> tuple[str, str]:
    """(toggle, what holds right now): ("ton", "zu") means muted.

    ("ton", "") means: Windows does not say.
    """
    name, how = _state(element.name, element.toggle)
    if not how and element.help_text:  # "Mikrofon", and the tooltip says "Mikrofon ausschalten"
        name2, how2 = _state(element.help_text, element.toggle)
        if how2 and (not name or name2 == name):
            return name2, how2
    return name, how


def in_words(name: str, how: str) -> str:
    return PAIRS[name]["ist"][how == "auf"] if name in PAIRS and how else ""


# -- how well does a button fit? ------------------------------------------------------------------
@dataclass(frozen=True)
class Match:
    element: Any  # uia.Element
    points: int
    reason: str  # for Claude; names from the screen are put in only by sequence.py


def words_of_id(automation_id: str) -> str:
    """ "MuteToggleButton" -> "mute", "btn-search" -> "search".

    Random ids (":r5:", "a1b2c3") give nothing that anybody looks for.
    """
    text_low = re.sub(
        r"(?<=[a-zäöü])(?=[A-ZÄÖÜ])|(?<=[A-Z])(?=[A-Z][a-z])|[^A-Za-zÄÖÜäöüß]+",
        " ",
        automation_id or "",
    ).lower()
    return " ".join(word for word in text_low.split() if len(word) > 1 and word not in _FILLER)


@functools.lru_cache(maxsize=256)
def _contains(wanted: str) -> re.Pattern:
    """What is wanted itself or another word for it, as a whole word in a longer label."""
    words = {words_only(wanted)} | {
        word
        for concept, _ in concepts(wanted, True)
        for word, _ in _BY_CONCEPT[concept]
        if len(word) > 2
    }
    return re.compile(
        r"(?<!\w)(?:"
        + "|".join(
            re.escape(word)
            for word in sorted(words, key=lambda word: (word != words_only(wanted), -len(word)))
        )
        + r")(?!\w)"
    )


def _similarity(wanted: str, label: str) -> tuple[int, str]:
    wanted_words, label_words = words_only(wanted), words_only(label)
    if not wanted_words or not label_words:
        return 0, ""
    if wanted_words == label_words:
        return 100, "heisst genau so"
    concepts_a, concepts_b = concepts(wanted, True), concepts(label)
    same = {concept for concept, _ in concepts_a} & {concept for concept, _ in concepts_b}
    if same:
        return (92 if concepts_a & concepts_b else 90), "ein anderes Wort dafür" if same - set(
            PAIRS
        ) or concepts_a & concepts_b else "derselbe Schalter"
    words_a, words_b = wanted_words.split(), label_words.split()
    if len(words_b) > 8:  # a whole sentence is content, not a label
        return 0, ""
    if found := _contains(wanted).search(label_words):
        rest = [word for word in words_b if word not in found[0].split() and word not in _FILLER]
        if not rest:
            return 88, "ein anderes Wort dafür"
        return (30 if set(rest) & _DIFFERENT - set(words_a) else 60), "enthält das Wort"
    if len(words_a) > 1 and set(words_a) - _FILLER and set(words_a) - _FILLER <= set(words_b):
        return 55, "enthält die Wörter"
    return 0, ""


def _points(wanted: str, element: Any) -> tuple[int, str]:
    """The best of everything Windows says about this element.

    Where it comes from makes a difference: the name is meant, the id is only a hint.
    """
    points, reason = _similarity(wanted, element.name)
    out = [(points, reason)]
    if element.help_text:
        points, reason = _similarity(wanted, element.help_text)
        out.append((points - 5, f"sein Tooltip, {reason}"))
    if not has_word(element.name):
        for text, minus, source in (
            (words_of_id(element.automation_id), 18, "seine interne Kennung"),
            (words_of_id(element.class_name), 32, "seine interne Klasse"),
        ):
            points, reason = _similarity(wanted, text)
            out.append((points - minus, f"{source}, {reason}"))
    return max(out)


_ME = re.compile(r"\b(?:mich|mir|mein\w*|ich|me|my|myself|i)\b")
_OWN = re.compile(
    r"\b(?:benutzerbereich|user area|eigen\w*|own|self|mich|mikrofon|mikro|microphone|mic|"
    r"sprachsteuerung|voice controls|anrufsteuerung|call controls|besprechungssteuerung|"
    r"meeting controls)\b"
)


def ranked(
    wanted: str,
    elements: list,
    roles: Iterable[str] | None = None,
    sentence: str = "",
    remembered: dict | None = None,
    frame: tuple = (),
) -> list[Match]:
    """The buttons that could be meant, the most likely first.

    sentence: what the user said, to tell two equal ones apart.
    """
    out, words = [], set(words_only(f"{wanted} {sentence}").split())
    for element in elements:
        if (
            not (element.visible and element.enabled)
            or roles is not None
            and element.role not in roles
        ):
            continue
        points, reason = _points(wanted, element)
        if remembered and (points_there := fits(remembered, element, elements, frame)) > points:
            points, reason = points_there, "so ging es letztes Mal"
        if points <= 25:
            continue
        if element.role in ("button", "splitbutton", "checkbox"):
            points += 2
        group = {word for word in words_only(element.group).split() if len(word) > 3}
        if group & words:
            points, reason = points + 5, f"{reason}, und die Gruppe passt zum Satz"
        elif _ME.search(normalized(sentence)) and _OWN.search(
            words_only(f"{element.group} {element.name}")
        ):
            points, reason = points + 5, f"{reason}, und es ist sein eigener"
        out.append(Match(element, points, reason))
    out.sort(key=lambda match: -match.points)
    return _without_duplicates(out)


def _inside(first: Element, second: Element) -> bool:
    if not (first.rect and second.rect):
        return abs(first.x - second.x) <= 3 and abs(first.y - second.y) <= 3
    return all(x >= y - 2 for x, y in zip(first.rect[:2], second.rect[:2], strict=False)) and all(
        x <= y + 2 for x, y in zip(first.rect[2:], second.rect[2:], strict=False)
    )


def _without_duplicates(matches: list[Match]) -> list[Match]:
    """A button inside a button that fits equally well is not a second target."""
    out: list[Match] = []
    for match in matches:
        if not any(
            _inside(match.element, kept.element) or _inside(kept.element, match.element)
            for kept in out
        ):
            out.append(match)
    return out


def clear_winner(matches: list[Match]) -> Match | None:
    """The one that is clicked without asking back: clear enough and clearly ahead of the next."""
    return (
        matches[0]
        if matches
        and matches[0].points >= STRONG
        and (len(matches) == 1 or matches[0].points - matches[1].points >= MARGIN)
        else None
    )


# -- what can be said about a button without a name -----------------------------------------------
def neighbours(element: Any, elements: Sequence[Any]) -> tuple[str, str]:
    """The names on the left and right in the same row: "zwischen «Stummschalten» und
    «Einstellungen»".
    """
    if not element.rect:
        return "", ""
    on_left = on_right = None
    for other in elements:
        if (
            other is element
            or not other.visible
            or not other.rect
            or not has_word(other.name + other.help_text)
            or not element.rect[1] <= other.y <= element.rect[3]
            or other.role in ("document", "pane")
        ):
            continue
        if other.rect[2] <= element.x and (on_left is None or other.x > on_left.x):
            on_left = other
        elif other.rect[0] >= element.x and (on_right is None or other.x < on_right.x):
            on_right = other

    def label(neighbour: Element | None) -> str:
        if neighbour is None:
            return ""
        return neighbour.name if has_word(neighbour.name) else neighbour.help_text

    return label(on_left), label(on_right)


def describe(
    element: Any,
    elements: Sequence[Any] = (),
    clean: Callable[..., str] = lambda text, at_most=60: text[:at_most],
) -> str:
    """For the list to Claude, behind kind and name: what else helps, and only that.

    clean: makes foreign text harmless (deeds.one_line).
    """
    out = []
    name, how = state_of(element)
    if how:
        out.append(in_words(name, how))
    elif element.toggle is not None:
        out.append("an" if element.toggle else "aus")
    elif element.selected:
        out.append("gewählt")
    if element.help_text and words_only(element.help_text) != words_only(element.name):
        out.append(f"Tooltip '{clean(element.help_text)}'")
    if not has_word(element.name):
        if id_words := words_of_id(element.automation_id):
            out.append(f"Kennung '{clean(id_words, 40)}'")
        on_left, on_right = neighbours(element, elements)
        if on_left or on_right:
            out.append(
                " und ".join(
                    x
                    for x in (
                        f"rechts von '{clean(on_left, 30)}'" if on_left else "",
                        f"links von '{clean(on_right, 30)}'" if on_right else "",
                    )
                    if x
                )
            )
        if element.group:
            out.append(f"in '{clean(element.group, 30)}'")
    return "".join(f", {x}" for x in out)


def icons(elements: list) -> list[int]:
    """Which of them (numbers) are only an icon and belong under the magnifier: small, visible,
    without a name and without a tooltip.
    """
    return [
        i
        for i, element in enumerate(elements)
        if element.visible
        and element.enabled
        and element.role not in ("edit", "combobox", "document", "pane", "slider")
        and not has_word(element.name)
        and not has_word(element.help_text)
        and element.rect
        and 6 <= element.rect[2] - element.rect[0] <= 140
        and 6 <= element.rect[3] - element.rect[1] <= 140
    ]


# -- keyboard shortcuts that a program has for it -------------------------------------------------
# To the best of our knowledge (as of 2026), not looked up. Only what sends, deletes or closes
# nothing (hanging up only where the shortcut does nothing without a call), and only combinations
# that type no character in a text field. The gatekeeper sees every key as usual.
_TEAMS = {
    "ton": "ctrl+shift+m",
    "kamera": "ctrl+shift+o",
    "suchen": "ctrl+e",
    "auflegen": "ctrl+shift+h",
}
# ctrl+shift+m mutes a chat there, not the microphone
_WHATSAPP = {"suchen": "ctrl+f", "neuer_chat": "ctrl+n"}
SHORTCUTS = {
    "discord.exe": {
        "ton": "ctrl+shift+m",
        "kopfhoerer": "ctrl+shift+d",
        "suchen": "ctrl+f",
        "emoji": "ctrl+e",
        "anhang": "ctrl+shift+u",
    },
    # in a huddle; ctrl+shift+h would start one without a huddle, that is why it is not here
    "slack.exe": {"ton": "ctrl+shift+space"},
    "ms-teams.exe": _TEAMS,
    "teams.exe": _TEAMS,
    "zoom.exe": {"ton": "alt+a", "kamera": "alt+v"},
    "whatsapp.exe": _WHATSAPP,
    "whatsapp.root.exe": _WHATSAPP,
    "whatsappdesktop.exe": _WHATSAPP,
    "spotify.exe": {
        "naechstes": "ctrl+right",
        "voriges": "ctrl+left",
        "zufall": "ctrl+s",
        "schleife": "ctrl+r",
        "suchen": "ctrl+k",
    },
    "mspaint.exe": {
        "rueckgaengig": "ctrl+z",
        "wiederholen": "ctrl+y",
        "groesse": "ctrl+w",
        "speichern": "ctrl+s",
        "vergroessern": "ctrl+pageup",
        "verkleinern": "ctrl+pagedown",
        "vollbild": "F11",
    },
    "explorer.exe": {
        "neuer_ordner": "ctrl+shift+n",
        "umbenennen": "F2",
        "nach_oben": "alt+up",
        "zurueck": "alt+left",
        "vor": "alt+right",
        "aktualisieren": "F5",
        "suchen": "ctrl+f",
        "neuer_tab": "ctrl+t",
        "vorschau": "alt+p",
        "details": "alt+shift+p",
    },
}
_WRITING = {"rueckgaengig": "ctrl+z", "wiederholen": "ctrl+y", "speichern": "ctrl+s"}
_MEET = re.compile(r"^(?:google )?meet(?:$| [-\u2013\u2014])")


def shortcut_for(process: str, title: str, wanted: str) -> str:
    """The keyboard shortcut for this button in this program, otherwise ''."""
    program, what = process.lower(), memory_key(wanted)
    if _MEET.match(normalized(title)):
        return {"ton": "ctrl+d", "kamera": "ctrl+e"}.get(what, "")
    return SHORTCUTS.get(program, {}).get(what) or (
        _WRITING.get(what, "") if program in WRITING_APPS else ""
    )


# -- the gatekeeper learns more -------------------------------------------------------------------
def stricter(target: Target, meant: str, rules: Rules) -> Target:
    """Windows does not name the button, but Claude is looking for "Senden" or "Kaufen": then this
    word counts for the gatekeeper. Only in this direction: the gatekeeper never takes Claude's
    word that a button without a name is harmless.
    """
    if (
        not has_word(meant)
        or has_word(target.element)
        or has_word(target.visible)
        or target.role not in ASK_IF_UNNAMED | BUTTON_ROLES | CONTAINER_ROLES
    ):
        return target
    word = (
        find_word(meant, rules.nie_druecken)
        or next((part for part in rules.nie_druecken_teile if part in normalized(meant)), "")
        or find_word(meant, rules.erst_fragen)
    )
    # A click on a mere "document" or "pane" counts as content for the gatekeeper: here it is the
    # wanted button
    return (
        replace(
            target,
            visible=meant,
            role=target.role if target.role in ASK_IF_UNNAMED - {"document"} else "custom",
        )
        if word
        else target
    )


# -- what worked ----------------------------------------------------------------------------------
def traits_of(element: Any, elements: list, frame: tuple = ()) -> dict:
    """How Morph recognises this button again.

    If it has a name, that is enough; otherwise id, size, neighbours and how far it is from the
    nearest corner of the window.
    """
    traits = {"typ": element.role}
    if has_word(element.name):
        return traits | {"name": element.name[:80]}
    # without digits: otherwise perhaps another one at every start
    if re.fullmatch(r"[A-Za-z][A-Za-z_-]{2,60}", element.automation_id or ""):
        traits["kennung"] = element.automation_id
    if element.rect:
        left, top, right, bottom = element.rect
        traits["gross"] = [right - left, bottom - top]
        if frame:
            traits["ecke"] = min(
                (
                    [x, y, dx, dy]
                    for x, dx in (("links", element.x - frame[0]), ("rechts", frame[2] - element.x))
                    for y, dy in (("oben", element.y - frame[1]), ("unten", frame[3] - element.y))
                ),
                key=lambda corner: corner[2] + corner[3],
            )
    if any(neighbours_there := neighbours(element, elements)):
        traits["nachbarn"] = [x[:60] for x in neighbours_there]
    return traits


def fits(traits: dict, element: Any, elements: list, frame: tuple = ()) -> int:
    """Is this the remembered button? Points as in _points, 0 means no."""
    if element.role != traits.get("typ"):
        return 0
    if traits.get("name"):
        return 96 if words_only(element.name) == words_only(traits["name"]) else 0
    if has_word(element.name):
        return 0
    traits_now = traits_of(element, elements, frame)
    if (
        "gross" in traits
        and "gross" in traits_now
        and any(abs(a - b) > 3 for a, b in zip(traits["gross"], traits_now["gross"], strict=False))
    ):
        return 0
    if traits.get("kennung"):
        return 94 if traits["kennung"] == traits_now.get("kennung") else 0
    corner = (
        "ecke" in traits
        and "ecke" in traits_now
        and traits["ecke"][:2] == traits_now["ecke"][:2]
        and all(
            abs(a - b) <= 6
            for a, b in zip(traits["ecke"][2:], traits_now["ecke"][2:], strict=False)
        )
    )
    return (
        90
        if corner
        else 84
        if traits.get("nachbarn")
        and traits["nachbarn"] == traits_now.get("nachbarn")
        and all(traits["nachbarn"])
        else 0
    )


_BROWSER_AT_END = re.compile(
    r"(?:\s[-\u2013\u2014]\s(?:google chrome|chromium|brave|microsoft edge|mozilla firefox|opera|"
    r"vivaldi|arc|persönlich|personal|privates surfen|inprivate))+$"
)
_NOT_THE_PAGE = re.compile(r"^\(\d+\+?\)\s*|\s(?:und|and) \d+ (?:weitere seiten?|more pages?)$")


def program_key(target: Target, browsers: Iterable[str] = ()) -> str:
    """Under this name Morph remembers something.

    Store apps all run in the same frame: only the title says which one it is. In the browser
    (browsers: rules.browser) it counts only for this page, by the end of its title: Alt+S saves on
    one and sends on the other.
    """
    program = target.process.lower()
    if program in browsers:
        title = _NOT_THE_PAGE.sub("", _BROWSER_AT_END.sub("", normalized(target.title)))
        return f"{program} {re.split(r' [-\u2013\u2014|·] ', title)[-1].strip()[:40]}"
    return (
        f"{program} {normalized(re.split(' [-|] ', target.title)[-1])[:40]}"
        if program in HOST_APPS
        else program
    )


class ButtonMemory:
    """Per program: how a button was found that did not exist under the wanted name. On disk are
    only program, search word and label or place of the button.

    It counts only once the task is finished (finish): if Claude found another one at the second
    try, the last one counts. If the user says "Nein, falsch" right afterwards, it is gone again.
    """

    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time) -> None:
        self.path, self.clock, self._lock = path, clock, threading.RLock()
        # "discord.exe|ton" -> {"taste": ...} or {"merkmal": {...}}, with "zeit" and "mal"
        self.entries: dict[str, dict] = {}
        # (program, key, wanted): this button Morph did not find by itself in this task
        self._searched: tuple | None = None
        self._actions_since = 0  # so many actions since this search, itself included
        self._new: dict[str, dict] = {}
        self._last: list[str] = []
        self._when = -1e9
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path else {}
            limit = clock() - FORGETS_AFTER_DAYS * 86400
            self.entries = (
                {
                    key: value
                    for key, value in raw.items()
                    if isinstance(value, dict)
                    and (
                        isinstance(value.get("taste"), str)
                        or isinstance(value.get("merkmal"), dict)
                    )
                    and float(value.get("zeit") or 0) > limit
                }
                if isinstance(raw, dict)
                else {}
            )
        except (OSError, ValueError, TypeError):
            pass

    @property
    def searching(self) -> bool:
        """Did Morph fail to find a button in this task, and is it Claude's turn now?"""
        return self._searched is not None

    @staticmethod
    def _key(process: str, wanted: str) -> str:
        return f"{process.lower()}|{memory_key(wanted)[:60]}"

    def way(self, process: str, wanted: str) -> dict | None:
        with self._lock:
            key = self._key(process, wanted)
            return self._new.get(key) or self.entries.get(key)

    def remember(self, process: str, wanted: str, **way: Any) -> None:
        """Morph itself found it by a detour: merkmal=..., taste=..."""
        with self._lock:
            self._new[self._key(process, wanted)] = way

    def not_found(self, process: str, wanted: str) -> None:
        """Now it is Claude's turn. What Claude takes next was probably meant."""
        with self._lock:
            self._searched, self._actions_since = (
                (process.lower(), self._key(process, wanted), wanted),
                0,
            )

    def meant(self, process: str) -> str:
        """What was last looked for in vain in this program.

        In the browser it holds on every page: at most this makes the gatekeeper ask more often
        (stricter), never less, and some titles change all the time.
        """
        return (
            self._searched[2]
            if self._searched is not None
            and self._searched[0].split(" ")[0] == process.lower().split(" ")[0]
            else ""
        )

    def just_now(self, process: str) -> str:
        """Like meant, but only as long as nothing else was done since the search: then what was not
        found belongs on the card.
        """
        return self.meant(process) if self._actions_since <= 1 else ""

    def chosen(self, process: str, traits: dict) -> None:
        """Claude took a number from the list or the magnifier."""
        with self._lock:
            if self._searched is not None and self._searched[0] == process.lower():
                self._new[self._searched[1]] = {"merkmal": traits}

    def action(self, name: str, process: str = "", combination: str = "") -> None:
        """Every action afterwards.

        If Claude pressed a key combination instead, and that was the last one, it was the
        replacement (that is how it went with Discord).
        """
        with self._lock:
            if self._searched is None:
                return
            self._actions_since += 1
            key = self._searched[1]
            if (
                name == "key"
                and self._searched[0] == process.lower()
                and key not in self._new
                and _can_replace(combination)
            ):
                self._new[key] = {"taste": combination, "_vielleicht": True}
            elif self._new.get(key, {}).get("_vielleicht"):
                del self._new[key]

    def finish(self) -> None:
        """The task is finished: what was found out counts."""
        with self._lock:
            new, self._new, self._searched = self._new, {}, None
            if not new:
                return
            for key, way in new.items():
                way = {x: y for x, y in way.items() if x != "_vielleicht"}
                old = self.entries.pop(key, {})
                same = {x: y for x, y in old.items() if x in ("taste", "merkmal")} == way
                self.entries[key] = way | {
                    "zeit": round(self.clock()),
                    "mal": old.get("mal", 0) + 1 if same else 1,
                }
            self._last, self._when = list(new), self.clock()
            self.entries = dict(list(self.entries.items())[-MAX_REMEMBERED:])
            self._save()

    def was_wrong(self) -> None:
        """The user objected right afterwards."""
        with self._lock:
            self._new, self._searched = {}, None
            if self.clock() - self._when < WRONG_WITHIN_S and any(
                self.entries.pop(key, None) for key in self._last
            ):
                self._save()
            self._last = []

    def _save(self) -> None:
        if self.path is None:
            return
        with contextlib.suppress(OSError):
            write_atomically(self.path, json.dumps(self.entries, ensure_ascii=False, indent=1))


# Keys that never stand for a button: copy, paste, select all, search, page, switch or close windows
_NEVER_REPLACEMENT = frozenset(
    {
        "ctrl+a",
        "ctrl+c",
        "ctrl+v",
        "ctrl+x",
        "ctrl+z",
        "ctrl+f",
        "ctrl+k",
        "ctrl+l",
        "ctrl+w",
        "ctrl+q",
        "alt+f4",
        "alt+tab",
        "ctrl+tab",
        "ctrl+shift+tab",
        "ctrl+home",
        "ctrl+end",
    }
)


def _can_replace(combination: str) -> bool:
    key = re.sub(r"\s+", "", combination.lower()).replace("control", "ctrl").replace("strg", "ctrl")
    return (
        re.fullmatch(r"(?:(?:ctrl|alt|shift)\+){1,3}(?:[a-z0-9]|f\d\d?)", key) is not None
        and key not in _NEVER_REPLACEMENT
        and not re.fullmatch(r"shift\+[a-z0-9]", key)
    )
