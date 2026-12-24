"""Sagt diese Meldung dasselbe? Claude wartet auf «1 Upload abgeschlossen», das Programm schreibt «Upload fertig» oder «1 Element hochgeladen» (folge.py, `dann`).

Nur für kurze Meldungen, und streng: Zahlen, Namen und ob es fertig ist, noch läuft oder scheiterte, müssen stimmen. Im Zweifel heisst es nein, dann wartet er weiter.
"""
from __future__ import annotations

import re

from .pfoertner import glatt

# Begriff: Wörter dafür; mit + heisst das Wort zugleich, dass es fertig ist
_BEGRIFFE = {
    "fertig": "+abgeschlossen +fertig +beendet +erledigt +vollständig +erfolgreich +complete +completed +done +finished +successful +successfully",
    "hochladen": "upload uploads hochladen +hochgeladen +uploaded uploading", "herunterladen": "download downloads herunterladen +heruntergeladen +downloaded downloading",
    "speichern": "speichern speichere +gespeichert +gesichert save +saved saving", "senden": "senden sende +gesendet +versendet +verschickt +abgeschickt +zugestellt send +sent sending +delivered",
    "löschen": "löschen +gelöscht +entfernt delete +deleted +removed deleting", "kopieren": "kopieren +kopiert copy +copied copying", "verschieben": "verschieben +verschoben +moved moving",
    "installieren": "installieren installation +installiert install +installed installing", "aktualisieren": "aktualisieren aktualisierung +aktualisiert update updates +updated updating",
    "erstellen": "erstellen +erstellt +angelegt +created creating", "exportieren": "export exportieren +exportiert +exported exporting", "importieren": "import importieren +importiert +imported importing",
    "verbinden": "verbinden verbindung +verbunden connection +connected connecting", "veröffentlichen": "veröffentlichen +veröffentlicht publish +published publishing",
    "sache": "datei dateien element elemente objekt objekte file files item items",
}
_WORT = {w.lstrip("+"): (b, w[0] == "+") for b, worte in _BEGRIFFE.items() for w in worte.split()}
_FUELL = frozenset("der die das den dem ein eine einen wurde wurden ist sind war waren hat haben alle the a an is are was were has have been all your ihre ihr deine dein jetzt now".split())
_LAEUFT = re.compile(r"\b(?:wird|werden|läuft|lädt|bitte warten|verbleib\w*|noch \d+|remaining|pending|please wait|in progress|loading)\b|(?<!\d)\d{1,2}(?:[.,]\d+)? ?%|\d (?:von|of) \d|(?:\u2026|\.\.\.)\s*$|"
                     r"\b(?:upload|download|sav|send|delet|copy|mov|install|updat|creat|export|import|connect|publish|process|verarbeit)(?:ing|et|ung)\b", re.I)
_GESCHEITERT = re.compile(r"\b(?:fehlgeschlagen|gescheitert|fehler\w*|abgebrochen|konnten? nicht|nicht möglich|error|failed|failure|cancell?ed|couldn['\u2019]?t|could not|unable)\b", re.I)
_KEINE_MELDUNG = re.compile(r"\?|\b(?:nicht|kein\w*|nie|not|no|never|wenn|falls|sobald|if|when|once|nach|after|bevor|before)\b", re.I)


def laeuft(text: str) -> bool:
    """Sieht es so aus, als wäre dort noch etwas im Gang ("Wird hochgeladen ...", "45 %")?"""
    return len(text) <= 160 and bool(_LAEUFT.search(text))


def _zerlegt(text: str) -> tuple[set[str], bool, set[str], set[str]]:
    """(Begriffe, fertig?, Zahlen, alle übrigen Wörter)"""
    begriffe, fertig, zahlen, rest = set(), False, set(), set()
    for wort in re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", glatt(text)):
        if wort[0].isdigit():
            zahlen.add(wort)
        elif wort in _WORT:
            begriffe.add(_WORT[wort][0])
            fertig = fertig or _WORT[wort][1]
        elif wort not in _FUELL:
            rest.add(wort)
    return begriffe - {"fertig"}, fertig, zahlen, rest


def _kurz(text: str) -> bool:
    return 0 < len(text) <= 120 and len(text.split()) <= 12


def gleichbedeutend(gesucht: str, text: str) -> bool:
    """Heisst diese Meldung dasselbe wie die gesuchte?"""
    if glatt(gesucht) == glatt(text):
        return bool(glatt(gesucht))
    if gesucht.rstrip().endswith("*") or not _kurz(text) or _KEINE_MELDUNG.search(text) or _GESCHEITERT.search(text) or _GESCHEITERT.search(gesucht) or laeuft(text) != laeuft(gesucht):
        return False
    (a, a_fertig, a_zahl, a_rest), (b, b_fertig, b_zahl, b_rest) = _zerlegt(gesucht), _zerlegt(text)
    sache = a - {"sache"}
    return bool(sache) and a_fertig == b_fertig and sache <= b and a_rest <= b_rest and (not a_zahl or not b_zahl or a_zahl == b_zahl)


def gescheitert(gesucht: str, text: str) -> bool:
    """Wartet er darauf, dass etwas fertig wird, und da steht, dass genau das nicht ging?"""
    if not _kurz(text) or not _GESCHEITERT.search(text) or _GESCHEITERT.search(gesucht):
        return False
    a, b = _zerlegt(gesucht), _zerlegt(text)
    return a[1] and bool((a[0] - {"sache"}) & b[0])
