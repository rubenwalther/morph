"""Tempo: wie gründlich Claude bei diesem Auftrag denkt, und woran es liegt, wenn etwas dauert.

Anlass (22.12., 344 Aufträge im Protokoll): Eine per Stimme gesagte Denkstufe galt für immer und für alles, auch für "Mach das Fenster zu", und
niemand sah es. Seither gilt:
- "Denk mehr nach" meint den laufenden oder nächsten Auftrag und was daran anschliesst (Denktiefe). Nur "ab jetzt immer" ändert die Grundstufe.
- Leichtes (öffnen, klicken, ordnen) denkt immer auf der schnellsten Stufe, auch in dieser Zeit und auch bei hoher Grundstufe.
- Schweres bekommt von selbst KEINE höhere Stufe: Ob sich das lohnt, ist nicht gemessen (vergleich.py misst es).
Jeder Auftrag schreibt Modell, Stufe und Grund ins Protokoll (Ereignis tempo). Reine Logik, ohne Windows und ohne Claude.
"""
from __future__ import annotations

import datetime as dt
import re
import statistics
import time
from typing import NamedTuple

from .weiche import STUFEN, norm

BEZUG_S = 600.0  # so lange nach dem letzten Auftrag, der davon zehrte, gilt eine gesagte Stufe noch
HOECHSTENS_S = 1800.0  # und nie länger als das, seit er es sagte
LANGE_S = 8.0  # überlegt er so lange ohne ein Zeichen, sagt die Blase einmal, warum
IM_SATZ = "high"  # "Überleg gut und erklär mir ..."
SCHREIBEND = frozenset({"dateien", "type"})  # hier schreibt er einen ganzen Text, bevor man etwas sieht
ZEICHNEND = frozenset({"zeichne", "erklaere", "bild_einfuegen", "merkzettel"})  # hier schreibt Claude zuerst alles auf, dann sieht man etwas

_WERK = (r"(?:öffne|schliess|schließ|beende|klick\w*|drück\w*|scroll\w*|spiel\w*|starte?|pausier\w*|leg|stell|schieb|verschieb|ordne|minimier\w*|maximier\w*|wechs\w*|geh|lauter|leiser|wisch|kopier\w*|füg|aktualisier\w*|markier\w*|"
         r"open|close|quit|click|press|play|start|pause|put|move|minimi[sz]e|maximi[sz]e|switch|go(?!\s+on\b)|reload|refresh|next|louder|quieter|skip|mute|copy|paste|select)")
_HOEFLICH = r"(?:(?:kannst|könntest|würdest)\s+du|(?:can|could|would)\s+you|bitte|please|jetzt|now|und|and|mal|mir)"
LEICHT = re.compile(rf"^(?:{_HOEFLICH}\s+)*(?:{_WERK}\b|(?:mach|mache|tu|turn|make)\b.*\b(?:zu|auf|an|aus|weg|grösser|größer|kleiner|lauter|leiser|gross|klein|voll|up|down|on|off|bigger|smaller|away)$)"
                    r"|^(?:wie\s+spät|wie\s?viel\s+uhr|welcher\s+tag|what\s+time|what\s+day)\b")
SCHWER = re.compile(r"\b(?:erklär\w*|warum|wieso|weshalb|versteh\w*|beweis\w*|rechne\w*|berechn\w*|lös(?:e|en|t|ung\w*)?|herleit\w*|programmier\w*|code|debug\w*|3\s?d|dreidimensional\w*|zusammenfass\w*|vergleich\w*|analysier\w*|entwirf|plane?|"
                    r"explain|why|prove|proof|calculate|compute|solve|derive|summari[sz]e|compare|analy[sz]e|plan)\b")
# "Überleg gut und ...", "..., nimm dir Zeit dafür": als Bitte an ihn, nicht "Ich denke mehr an sie" oder "Denk dran, mehr Milch zu kaufen"
GRUENDLICH = re.compile(r"(?:^|[,.;:!]\s*|\b(?:und|bitte|and|please|dann|then)\s+)(?:(?:denke?|überlege?|think)\b(?!\s+(?:dran|daran|an|about|of)\b)(?:\s+\w+){0,2}?\s+"
                        r"(?:gründlich\w*|genau\w*|gut|länger|lange|mehr|sorgfältig\w*|scharf|hard|harder|carefully|longer|more)\b|"
                        r"(?:nimm|lass)\s+dir\s+(?:(?:dafür|dabei|damit|ruhig|gerne?|etwas|mehr|genug|viel)\s+)*zeit\b|take\s+(?:your|more|some\s+more|as\s+much)\s+time\b)"
                        r"|\b(?:darf|kann)\s+(?:dafür\s+)?ruhig\s+(?:etwas\s+)?(?:länger|dauern|zeit)|\bruhig\s+(?:etwas\s+)?länger\b", re.I)
# "Zeichne es detailreicher", "Mach es schöner", "Mit mehr Details bitte": zusammen mit einem Wort fürs Bauen und Erklären,
# oder wenn sonst nichts im Satz steht. "Ein schöner Abend" und "Schreib Tom, er soll es genauer zeichnen" sind es nicht
FEINER = re.compile(r"\b(?:detail(?:reicher|lierter|getreuer|liert|reich)\w*|(?:mehr|viele?n?|allen?)\s+details?|genauer|ausführlicher|aufwendiger|(?:much\s+)?more\s+detailed|(?:very|highly)\s+detailed|in\s+(?:more|great|full)\s+detail|"
                    r"(?:more|lots\s+of|all\s+the)\s+details?|nicer|prettier|more\s+(?:precise(?:ly)?|beautiful(?:ly)?|elaborate))\b", re.I)
SCHOENER = re.compile(r"(?<!\bein )(?<!\beinen )(?<!\bmein )\bschöner\b(?!\s+[A-ZÄÖÜ])")
BAUT = re.compile(r"\b(?:zeichn|skizzier|mal|mach|bau|gestalt|zeig|stell|erklär|draw|sketch|paint|make|build|show|explain|design|render)\w*\b", re.I)
FUELL = frozenset("und bitte jetzt noch noch viel etwas ein bisschen einfach aber das es ruhig mit nochmal nochmals mal and please now even much a bit with it".split())
_AN_ANDERE = re.compile(r"^(?:schreibe?|schicke?|sage?|antworte|write|send|tell|reply|text)\s+(?!mir\b|das\b|es\b|den\s+text\b|die\b|einen?\b|me\b|it\b|a\b|the\b)", re.I)
ANSCHLUSS = re.compile(r"^(?:und|noch|auch|jetzt\s+noch|aber|warum|wieso|was\s+ist\s+mit|and|also|but|why|what\s+about)\b", re.I)


def will_sorgfalt(text: str) -> bool:
    """Verlangt er in diesem Satz, dass es gründlich, genau oder schön wird?"""
    text = text.strip()
    if _AN_ANDERE.search(text) or len(text.split()) > 60:
        return False
    if GRUENDLICH.search(text):
        return True
    m = FEINER.search(text) or SCHOENER.search(text)
    return bool(m and (BAUT.search(text) or all(w in FUELL for w in norm(text[:m.start()] + " " + text[m.end():]).split())))


def sorgfalt_text() -> str:
    """Geht mit einem solchen Auftrag an Claude, sonst nie: Die Anweisung verlangt Tempo und wenige Formen, und das bleibt für alles andere richtig."""
    from .werkzeuge import _FORM
    teile = _FORM["properties"]["teile"]["maxItems"]
    return (f"Hier geht Sorgfalt vor Tempo: Der Nutzer wartet gern länger, und beim Zeichnen gelten «Tempo zählt» und die empfohlenen Zahlen für Formen und Teile nicht (ein Modell darf bis {teile} Teile haben). "
            "Was davon schon dasteht, bauen Sie aus (vorlage, statt), statt neu anzufangen; gesprochene Sätze bleiben kurz.")


class Wahl(NamedTuple):
    stufe: str | None
    grund: str = ""  # grundstufe, gesagt, im Satz, leicht, eilig, kommt nicht voran
    art: str = ""  # leicht, schwer oder ""

    @property
    def sorgfalt(self) -> bool:
        """Er verlangte Gründlichkeit, jetzt oder eben: Dann sagt es auch die Nachricht an Claude (sorgfalt_text)."""
        return self.grund in ("im Satz", "gesagt") and rang(self.stufe) >= rang(IM_SATZ)


def rang(stufe) -> int:
    return STUFEN.index(stufe) if stufe in STUFEN else 0


def hoeher(a, b):
    return a if rang(a) >= rang(b) else b


def art_von(text: str) -> str:
    """Leicht ist nur, was sicher leicht ist: eine kurze Handlung oder die Uhrzeit. Im Zweifel "", auch bei "Mach weiter"."""
    t = norm(text)
    if SCHWER.search(t):
        return "schwer"
    return "leicht" if len(t.split()) <= 12 and LEICHT.match(t) else ""


class Denktiefe:
    """Die gesagte Stufe, solange sie gemeint ist. grundstufe: () -> Stufe aus [gehirn] gruendlichkeit."""

    def __init__(self, grundstufe, uhr=time.monotonic):
        self.grundstufe, self.uhr = grundstufe, uhr
        self._stufe, self._seit, self._bis = None, 0.0, 0.0
        self._zehrt = False  # der laufende Auftrag denkt wegen ihr gründlicher
        self._nur_dazu = False  # in einem Auftrag verlangt ("Zeichne es detailreicher"): vorbei, sobald es um etwas anderes geht

    def sag(self, stufe: str, nur_dazu: bool = False) -> None:
        jetzt = self.uhr()
        self._stufe, self._seit, self._bis, self._nur_dazu = stufe, jetzt, jetzt + BEZUG_S, nur_dazu

    def aus(self) -> None:
        self._stufe, self._zehrt = None, False

    def gilt(self) -> str | None:
        if self._stufe is not None and self.uhr() >= self._bis and not self._zehrt:
            self._stufe = None
        return self._stufe

    def ohne_satz(self) -> Wahl:
        """Was gilt, solange der Satz noch fehlt (voraus.py schickt schon alles andere): die gesagte Stufe, wenn sie allem gilt, sonst die Grundstufe."""
        gesagt = None if self._nur_dazu else self.gilt()
        return Wahl(gesagt, "gesagt") if gesagt else Wahl(self.grundstufe(), "grundstufe")

    def waehle(self, text: str, steht_da: bool = False) -> Wahl:
        """Vor jedem Auftrag, ohne Claude. steht_da: Er redet von dem, was gerade an der Tafel steht."""
        self._zehrt = False
        art, gesagt = art_von(text), self.gilt()
        if will_sorgfalt(text):
            stufe = hoeher(IM_SATZ, gesagt or self.grundstufe())
            if gesagt is None or self._nur_dazu:  # "Und warum?" danach gehört noch dazu
                self.sag(stufe, nur_dazu=True)
            self._zehrt = True
            return Wahl(stufe, "im Satz", art)
        if art == "leicht":
            return Wahl("low", "leicht", art)
        if gesagt is not None and self._nur_dazu and not (steht_da or ANSCHLUSS.search(text) and len(text.split()) <= 12):
            self._stufe = gesagt = None
        if gesagt is not None:
            self._zehrt = True
            return Wahl(gesagt, "gesagt", art)
        return Wahl(self.grundstufe(), "grundstufe", art)

    def fertig(self) -> None:
        """Nach jedem Auftrag: Wer davon zehrte, hält sie noch eine Weile am Leben, Leichtes nicht."""
        if self._zehrt and self._stufe is not None:
            self._bis = min(self.uhr() + BEZUG_S, self._seit + HOECHSTENS_S)
        self._zehrt = False


def wahl_fuer(werkzeuge, k) -> Wahl:
    """Für die Hirne: was für diesen Auftrag gilt. Ohne Hauptprogramm (Tests, Vergleich) die Grundstufe."""
    if (frage := getattr(werkzeuge, "denkwahl", None)) is not None:
        return frage()
    if getattr(werkzeuge, "eilig", lambda: False)():
        return Wahl("low", "eilig")
    return Wahl(k["gehirn"].get("gruendlichkeit"), "grundstufe")


def sorgfalt_fuer(werkzeuge) -> str:
    """Der Satz für die Nachricht an Claude, wenn dieser Auftrag gründlich gewünscht ist, sonst ""."""
    frage = getattr(werkzeuge, "denkwahl", None)
    return sorgfalt_text() if frage is not None and frage().sorgfalt else ""


# -- "Warum bist du so langsam?" -------------------------------------------------------------------------------------------------------
UEBLICH_S = 2.0  # so lange braucht Claude auf der schnellsten Stufe bis zum ersten Zeichen (Median über 328 Aufträge)


def woran(z: dict, satz: dict | None = None, ram_knapp: bool = False) -> tuple[str, dict]:
    """(Schlüssel in texte.py ohne "tempo.", Werte) aus einem Eintrag tempo: wofür in diesem Auftrag am meisten Zeit draufging. satz: der Eintrag dazu."""
    def f(name):
        w = z.get(name)
        return float(w) if isinstance(w, (int, float)) else 0.0
    start = f("start_s") if f("start_s") > 1 or z.get("vorgewaermt") is False else 0.0
    denken, zeichnet = max(f("erstes_s") - start - UEBLICH_S, 0.0), z.get("erstes_werkzeug") in ZEICHNEND
    runden, hoch = int(f("runden")), rang(z.get("stufe")) > 0
    anteile = {
        "stufe" if hoch else "denken": denken + (max(f("modell_s") - f("erstes_s"), 0.0) / 2 if hoch else 0.0),
        "speicher" if ram_knapp else "start": start,
        "zeichnen": max(f("bis_aktion_s") - max(f("bis_antwort_s"), f("erstes_s")), 0.0) if zeichnet else 0.0,
        "schritte": max(f("modell_s") - f("erstes_s"), 0.0) if runden >= 4 else 0.0,
        "karte": f("karte_s"),
        "fenster": f("warten_s") + f("ruhe_s") + (0.0 if zeichnet else f("aktionen_s")),  # beim Erklären ist das seine Stimme
        "erkennung": max(float((satz or {}).get("seit_satzende_s") or 0.0) - 1.0, 0.0),
    }
    name = max(anteile, key=anteile.get)
    if anteile[name] < 1.5:
        name = "normal"
    s = {"start": start, "speicher": start, "stufe": f("erstes_s"), "denken": f("erstes_s"), "erkennung": float((satz or {}).get("seit_satzende_s") or 0.0)}.get(name, anteile.get(name, 0.0))
    if f("ueberlast"):  # das weiss er sicher
        return "ueberlast", {"n": int(f("ueberlast")) + 1}
    return name, {"s": max(round(f("bis_aktion_s") if name == "normal" else s), 2), "n": runden, "stufe": rang(z.get("stufe")) + 1}


def _zeit(z: dict) -> float:
    try:
        return dt.datetime.fromisoformat(str(z.get("zeit"))).timestamp()
    except ValueError:
        return 0.0


def alter_s(z: dict) -> float:
    return time.time() - _zeit(z)


def letzter(zeilen: list[dict]) -> tuple[dict | None, dict | None, float | None]:
    """(letzter Eintrag tempo, der Satz dazu, üblich bis zur ersten Handlung) aus den Zeilen des Protokolls."""
    i = next((i for i in range(len(zeilen) - 1, -1, -1) if zeilen[i].get("ereignis") == "tempo"), None)
    werte = [z["bis_aktion_s"] for z in zeilen if z.get("ereignis") == "tempo" and isinstance(z.get("bis_aktion_s"), (int, float))]
    if i is None:
        return None, None, None
    begann = _zeit(zeilen[i]) - float(zeilen[i].get("gesamt_s") or 0.0) + 0.5  # was er während des Auftrags noch sagte, war nicht der Auftrag
    satz = next((z for z in reversed(zeilen[:i]) if z.get("ereignis") in ("satz", "tempo") and _zeit(z) <= begann), None)
    return zeilen[i], satz if satz and satz["ereignis"] == "satz" else None, statistics.median(werte) if len(werte) >= 3 else None


def blase(phase: str, stufe) -> tuple[str, dict]:
    """Was die Blase nach LANGE_S sagt: (Schlüssel, Werte). phase: was vom Hirn zuletzt kam (abo.Lauf.phase, hirn.Hirn.phase)."""
    if phase == "ueberlast":
        return "blase.denkt.ueberlast", {}
    if phase.partition(":")[2] in ZEICHNEND:
        return "blase.denkt.zeichnet", {}
    if phase.partition(":")[2] in SCHREIBEND:
        return "blase.denkt.schreibt", {}
    if rang(stufe) > 0:
        return "blase.denkt.gruendlich", {"stufe": rang(stufe) + 1}
    return "blase.denkt.start" if phase == "startet" else "blase.denkt.lange", {}
