"""Does this message say the same? Claude waits for «1 Upload abgeschlossen», the program writes
«Upload fertig» or «1 Element hochgeladen» (sequence.py, `dann`).

Only for short messages, and strictly: numbers, names and whether it is finished, still running or
failed have to match. In doubt it is a no, then Morph goes on waiting.
"""

from __future__ import annotations

import re

from ..safety.gatekeeper import normalized

# Concept: words for it; with + the word also means that it is finished
_CONCEPTS = {
    "fertig": "+abgeschlossen +fertig +beendet +erledigt +vollständig +erfolgreich +complete "
    "+completed +done +finished +successful +successfully",
    "hochladen": "upload uploads hochladen +hochgeladen +uploaded uploading",
    "herunterladen": "download downloads herunterladen +heruntergeladen +downloaded downloading",
    "speichern": "speichern speichere +gespeichert +gesichert save +saved saving",
    "senden": "senden sende +gesendet +versendet +verschickt +abgeschickt +zugestellt send +sent "
    "sending +delivered",
    "löschen": "löschen +gelöscht +entfernt delete +deleted +removed deleting",
    "kopieren": "kopieren +kopiert copy +copied copying",
    "verschieben": "verschieben +verschoben +moved moving",
    "installieren": "installieren installation +installiert install +installed installing",
    "aktualisieren": "aktualisieren aktualisierung +aktualisiert update updates +updated updating",
    "erstellen": "erstellen +erstellt +angelegt +created creating",
    "exportieren": "export exportieren +exportiert +exported exporting",
    "importieren": "import importieren +importiert +imported importing",
    "verbinden": "verbinden verbindung +verbunden connection +connected connecting",
    "veröffentlichen": "veröffentlichen +veröffentlicht publish +published publishing",
    "sache": "datei dateien element elemente objekt objekte file files item items",
}
_WORD = {
    word.lstrip("+"): (concept, word[0] == "+")
    for concept, words in _CONCEPTS.items()
    for word in words.split()
}
_FILLER = frozenset(
    """
        der die das den dem ein eine einen wurde wurden ist sind war waren hat haben alle the a an
        is are was were has have been all your ihre ihr deine dein jetzt now
        """.split()
)
_IN_PROGRESS = re.compile(
    r"\b(?:wird|werden|läuft|lädt|bitte warten|verbleib\w*|noch \d+|remaining|pending|please wait|"
    r"in progress|loading)\b|(?<!\d)\d{1,2}(?:[.,]\d+)? ?%|\d (?:von|of) \d|(?:\u2026|\.\.\.)\s*$|"
    r"\b(?:upload|download|sav|send|delet|copy|mov|install|updat|creat|export|import|connect|"
    r"publish|process|verarbeit)(?:ing|et|ung)\b",
    re.I,
)
_FAILED = re.compile(
    r"\b(?:fehlgeschlagen|gescheitert|fehler\w*|abgebrochen|konnten? nicht|nicht möglich|error|"
    r"failed|failure|cancell?ed|couldn['\u2019]?t|could not|unable)\b",
    re.I,
)
_NO_MESSAGE = re.compile(
    r"\?|\b(?:nicht|kein\w*|nie|not|no|never|wenn|falls|sobald|if|when|once|nach|after|bevor|"
    r"before)\b",
    re.I,
)


def in_progress(text: str) -> bool:
    """Does it look as if something were still going on there ("Wird hochgeladen ...", "45 %")?"""
    return len(text) <= 160 and bool(_IN_PROGRESS.search(text))


def _taken_apart(text: str) -> tuple[set[str], bool, set[str], set[str]]:
    """(concepts, finished?, numbers, all other words)"""
    concepts, is_done, numbers, rest = set(), False, set(), set()
    for word in re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", normalized(text)):
        if word[0].isdigit():
            numbers.add(word)
        elif word in _WORD:
            concepts.add(_WORD[word][0])
            is_done = is_done or _WORD[word][1]
        elif word not in _FILLER:
            rest.add(word)
    return concepts - {"fertig"}, is_done, numbers, rest


def _is_short(text: str) -> bool:
    return 0 < len(text) <= 120 and len(text.split()) <= 12


def means_the_same(wanted: str, text: str) -> bool:
    """Does this message mean the same as the wanted one?"""
    if normalized(wanted) == normalized(text):
        return bool(normalized(wanted))
    if (
        wanted.rstrip().endswith("*")
        or not _is_short(text)
        or _NO_MESSAGE.search(text)
        or _FAILED.search(text)
        or _FAILED.search(wanted)
        or in_progress(text) != in_progress(wanted)
    ):
        return False
    (
        (wanted_concepts, wanted_done, wanted_numbers, wanted_rest),
        (concepts, is_done, numbers, rest),
    ) = _taken_apart(wanted), _taken_apart(text)
    matter = wanted_concepts - {"sache"}
    return (
        bool(matter)
        and wanted_done == is_done
        and matter <= concepts
        and wanted_rest <= rest
        and (not wanted_numbers or not numbers or wanted_numbers == numbers)
    )


def has_failed(wanted: str, text: str) -> bool:
    """Is Morph waiting for something to be finished, and it says there that exactly this did not
    work?
    """
    if not _is_short(text) or not _FAILED.search(text) or _FAILED.search(wanted):
        return False
    wanted_parts, parts = _taken_apart(wanted), _taken_apart(text)
    return wanted_parts[1] and bool((wanted_parts[0] - {"sache"}) & parts[0])
