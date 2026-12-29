"""How thoroughly Claude thinks about a task, and what it is that takes long.

On 22.12. a level said by voice held for good and for everything, even for "Mach das Fenster zu",
and nobody noticed (344 tasks in the log). Since then:
- "Denk mehr nach" means the running or the next task and what follows on from it (ThinkingDepth).
  Only "ab jetzt immer" changes the base level.
- Easy things (open, click, tidy) always get the fastest level, whatever else holds.
- Hard things do NOT get a higher level by themselves: whether that pays off has not been measured
  (model_comparison.py measures it). Every task writes model, level and reason to the log (event
  tempo). Logic only, without Windows and without Claude.
"""

from __future__ import annotations

import datetime as dt
import re
import statistics
import time
from collections.abc import Callable
from typing import Any, NamedTuple

from ..language.understanding import LEVELS, norm

# a level that was said still holds this long after the last task that used it
STILL_HOLDS_S = 600.0
AT_MOST_S = 1800.0  # and never longer than this after it was said
LONG_S = 8.0  # after thinking this long without a sign, the bubble says why, once
IN_SENTENCE = "high"  # "Überleg gut und erklär mir ..."
WRITES = frozenset({"dateien", "type"})  # here it writes a whole text before anything can be seen
# here Claude writes everything down first, and only then something can be seen
DRAWS = frozenset({"zeichne", "erklaere", "bild_einfuegen", "merkzettel"})

_DEEDS = (
    r"(?:öffne|schliess|schließ|beende|klick\w*|drück\w*|scroll\w*|spiel\w*|starte?|pausier\w*|"
    r"leg|stell|schieb|verschieb|ordne|minimier\w*|maximier\w*|wechs\w*|geh|lauter|leiser|wisch|"
    r"kopier\w*|füg|aktualisier\w*|markier\w*|"
    r"open|close|quit|click|press|play|start|pause|put|move|minimi[sz]e|maximi[sz]e|switch|"
    r"go(?!\s+on\b)|reload|refresh|next|louder|quieter|skip|mute|copy|paste|select)"
)
_POLITE = (
    r"(?:(?:kannst|könntest|würdest)\s+du|(?:can|could|would)\s+you|bitte|please|jetzt|now|"
    r"und|and|mal|mir)"
)
EASY = re.compile(
    rf"^(?:{_POLITE}\s+)*(?:{_DEEDS}\b|(?:mach|mache|tu|turn|make)\b.*\b(?:zu|auf|an|aus|weg|"
    rf"grösser|größer|kleiner|lauter|leiser|gross|klein|voll|up|down|on|off|bigger|smaller|away)$)"
    r"|^(?:wie\s+spät|wie\s?viel\s+uhr|welcher\s+tag|what\s+time|what\s+day)\b"
)
HARD = re.compile(
    r"\b(?:erklär\w*|warum|wieso|weshalb|versteh\w*|beweis\w*|rechne\w*|berechn\w*|lös(?:e|en|t|"
    r"ung\w*)?|herleit\w*|programmier\w*|code|debug\w*|3\s?d|dreidimensional\w*|zusammenfass\w*|"
    r"vergleich\w*|analysier\w*|entwirf|plane?|"
    r"explain|why|prove|proof|calculate|compute|solve|derive|summari[sz]e|compare|analy[sz]e|"
    r"plan)\b"
)
# "Überleg gut und ...", "..., nimm dir Zeit dafür": as a request to Morph, not "Ich denke mehr an
# sie" or "Denk dran, mehr Milch zu kaufen"
THOROUGH = re.compile(
    r"(?:^|[,.;:!]\s*|\b(?:und|bitte|and|please|dann|then)\s+)(?:(?:denke?|überlege?|"
    r"think)\b(?!\s+(?:dran|daran|an|about|of)\b)(?:\s+\w+){0,2}?\s+"
    r"(?:gründlich\w*|genau\w*|gut|länger|lange|mehr|sorgfältig\w*|scharf|hard|harder|carefully|"
    r"longer|more)\b|"
    r"(?:nimm|lass)\s+dir\s+(?:(?:dafür|dabei|damit|ruhig|gerne?|etwas|mehr|genug|"
    r"viel)\s+)*zeit\b|take\s+(?:your|more|some\s+more|as\s+much)\s+time\b)"
    r"|\b(?:darf|kann)\s+(?:dafür\s+)?ruhig\s+(?:etwas\s+)?(?:länger|dauern|zeit)|"
    r"\bruhig\s+(?:etwas\s+)?länger\b",
    re.I,
)
# "Zeichne es detailreicher", "Mach es schöner", "Mit mehr Details bitte": together with a word for
# building or explaining, or if there is nothing else in the sentence. "Ein schöner Abend" and
# "Schreib Tom, er soll es genauer zeichnen" do not count
FINER = re.compile(
    r"\b(?:detail(?:reicher|lierter|getreuer|liert|reich)\w*|(?:mehr|viele?n?|allen?)\s+details?|"
    r"genauer|ausführlicher|aufwendiger|(?:much\s+)?more\s+detailed|(?:very|highly)\s+detailed|"
    r"in\s+(?:more|great|full)\s+detail|"
    r"(?:more|lots\s+of|all\s+the)\s+details?|nicer|prettier|more\s+(?:precise(?:ly)?|"
    r"beautiful(?:ly)?|elaborate))\b",
    re.I,
)
NICER = re.compile(r"(?<!\bein )(?<!\beinen )(?<!\bmein )\bschöner\b(?!\s+[A-ZÄÖÜ])")
BUILDS = re.compile(
    r"\b(?:zeichn|skizzier|mal|mach|bau|gestalt|zeig|stell|erklär|draw|sketch|paint|make|build|"
    r"show|explain|design|render)\w*\b",
    re.I,
)
FILLER = frozenset(
    """
        und bitte jetzt noch noch viel etwas ein bisschen einfach aber das es ruhig mit nochmal
        nochmals mal and please now even much a bit with it
        """.split()
)
_TO_OTHERS = re.compile(
    r"^(?:schreibe?|schicke?|sage?|antworte|write|send|tell|reply|text)\s+(?!mir\b|das\b|es\b|"
    r"den\s+text\b|die\b|einen?\b|me\b|it\b|a\b|the\b)",
    re.I,
)
FOLLOW_UP = re.compile(
    r"^(?:und|noch|auch|jetzt\s+noch|aber|warum|wieso|was\s+ist\s+mit|and|also|but|why|"
    r"what\s+about)\b",
    re.I,
)


def wants_care(text: str) -> bool:
    """Does the user ask in this sentence for something thorough, exact or beautiful?"""
    text = text.strip()
    if _TO_OTHERS.search(text) or len(text.split()) > 60:
        return False
    if THOROUGH.search(text):
        return True
    match = FINER.search(text) or NICER.search(text)
    return bool(
        match
        and (
            BUILDS.search(text)
            or all(
                word in FILLER
                for word in norm(text[: match.start()] + " " + text[match.end() :]).split()
            )
        )
    )


def care_text() -> str:
    """Goes to Claude with such a task only: the instructions ask for speed and few shapes, and for
    everything else that stays right.
    """
    from ..tools.tool_list import _SHAPE

    most_parts = _SHAPE["properties"]["teile"]["maxItems"]
    return (
        f"Hier geht Sorgfalt vor Tempo: Der Nutzer wartet gern länger, und beim Zeichnen gelten "
        f"«Tempo zählt» und die empfohlenen Zahlen für Formen und Teile nicht (ein Modell darf "
        f"bis {most_parts} Teile haben). "
        "Was davon schon dasteht, bauen Sie aus (vorlage, statt), statt neu anzufangen; "
        "gesprochene Sätze bleiben kurz."
    )


class EffortChoice(NamedTuple):
    level: str | None
    reason: str = ""  # grundstufe, gesagt, im Satz, leicht, eilig, kommt nicht voran
    kind: str = ""  # leicht, schwer or ""

    @property
    def wants_care(self) -> bool:
        """The user asked for thoroughness, now or just before: then the message to Claude says so
        too (care_text).
        """
        return self.reason in ("im Satz", "gesagt") and rank(self.level) >= rank(IN_SENTENCE)


def rank(level: object) -> int:
    return LEVELS.index(level) if level in LEVELS else 0


def higher(first: str | None, second: str | None) -> str | None:
    return first if rank(first) >= rank(second) else second


def kind_of(text: str) -> str:
    """Easy is only what is easy for sure: a short action or the time of day.

    "" if in doubt, also for "Mach weiter".
    """
    normalized = norm(text)
    if HARD.search(normalized):
        return "schwer"
    return "leicht" if len(normalized.split()) <= 12 and EASY.match(normalized) else ""


class ThinkingDepth:
    """The level that was said, for as long as it is meant.

    base_level: () -> the level in [gehirn] gruendlichkeit.
    """

    def __init__(
        self, base_level: Callable[[], str | None], clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.base_level, self.clock = base_level, clock
        self._level: str | None = None
        self._since = self._until = 0.0
        self._in_use = False  # the running task thinks more thoroughly because of it
        # asked for within a task ("Zeichne es detailreicher"): over as soon as it is about
        # something else
        self._only_for_this = False

    def set_level(self, level: str | None, only_for_this: bool = False) -> None:
        now = self.clock()
        self._level, self._since, self._until, self._only_for_this = (
            level,
            now,
            now + STILL_HOLDS_S,
            only_for_this,
        )

    def reset(self) -> None:
        self._level, self._in_use = None, False

    def current(self) -> str | None:
        if self._level is not None and self.clock() >= self._until and not self._in_use:
            self._level = None
        return self._level

    def without_sentence(self) -> EffortChoice:
        """What holds while the sentence is still missing (read_ahead.py already sends everything
        else): the level that was said if it is meant for everything, otherwise the base level.
        """
        said = None if self._only_for_this else self.current()
        return (
            EffortChoice(said, "gesagt") if said else EffortChoice(self.base_level(), "grundstufe")
        )

    def choose(self, text: str, is_on_board: bool = False) -> EffortChoice:
        """Before every task, without Claude.

        is_on_board: the user talks about what is on the board right now.
        """
        self._in_use = False
        kind, said = kind_of(text), self.current()
        if wants_care(text):
            level = higher(IN_SENTENCE, said or self.base_level())
            if said is None or self._only_for_this:  # "Und warum?" afterwards still belongs to it
                self.set_level(level, only_for_this=True)
            self._in_use = True
            return EffortChoice(level, "im Satz", kind)
        if kind == "leicht":
            return EffortChoice("low", "leicht", kind)
        if (
            said is not None
            and self._only_for_this
            and not (is_on_board or FOLLOW_UP.search(text) and len(text.split()) <= 12)
        ):
            self._level = said = None
        if said is not None:
            self._in_use = True
            return EffortChoice(said, "gesagt", kind)
        return EffortChoice(self.base_level(), "grundstufe", kind)

    def task_done(self) -> None:
        """After every task: one that used the level keeps it alive for a while, an easy one does
        not.
        """
        if self._in_use and self._level is not None:
            self._until = min(self.clock() + STILL_HOLDS_S, self._since + AT_MOST_S)
        self._in_use = False


def choice_for(tools: Any, config: Any) -> EffortChoice:
    """For the brains: what holds for this task.

    Without the main program (tests, comparison) it is the base level.
    """
    if (question := tools.brain.thinking_choice) is not None:
        choice: EffortChoice = question()
        return choice
    if tools.user.wants_it_fast():
        return EffortChoice("low", "eilig")
    return EffortChoice(config["gehirn"].get("gruendlichkeit"), "grundstufe")


def care_for(tools: Any) -> str:
    """The sentence for the message to Claude if this task needs care, otherwise ""."""
    question = tools.brain.thinking_choice
    return care_text() if question is not None and question().wants_care else ""


# -- "Warum bist du so langsam?" ------------------------------------------------------------------
# Claude needs this long for the first sign on the fastest level (median of 328 tasks)
USUAL_S = 2.0


def slowest_part(
    entry: dict, sentence: dict | None = None, is_ram_short: bool = False
) -> tuple[str, dict]:
    """(key in texts.py without "tempo.", values) from an entry tempo: what took the most time in
    this task. sentence: the entry that belongs to it.
    """

    def seconds(name: str) -> float:
        measured = entry.get(name)
        return float(measured) if isinstance(measured, (int, float)) else 0.0

    start = (
        seconds("start_s") if seconds("start_s") > 1 or entry.get("vorgewaermt") is False else 0.0
    )
    thinking, is_drawing = (
        max(seconds("erstes_s") - start - USUAL_S, 0.0),
        entry.get("erstes_werkzeug") in DRAWS,
    )
    rounds, is_high = int(seconds("runden")), rank(entry.get("stufe")) > 0
    shares = {
        "stufe" if is_high else "denken": thinking
        + (max(seconds("modell_s") - seconds("erstes_s"), 0.0) / 2 if is_high else 0.0),
        "speicher" if is_ram_short else "start": start,
        "zeichnen": max(
            seconds("bis_aktion_s") - max(seconds("bis_antwort_s"), seconds("erstes_s")), 0.0
        )
        if is_drawing
        else 0.0,
        "schritte": max(seconds("modell_s") - seconds("erstes_s"), 0.0) if rounds >= 4 else 0.0,
        "karte": seconds("karte_s"),
        # while explaining this is its own voice
        "fenster": seconds("warten_s")
        + seconds("ruhe_s")
        + (0.0 if is_drawing else seconds("aktionen_s")),
        "erkennung": max(float((sentence or {}).get("seit_satzende_s") or 0.0) - 1.0, 0.0),
    }
    name = max(shares, key=shares.__getitem__)
    if shares[name] < 1.5:
        name = "normal"
    shown = {
        "start": start,
        "speicher": start,
        "stufe": seconds("erstes_s"),
        "denken": seconds("erstes_s"),
        "erkennung": float((sentence or {}).get("seit_satzende_s") or 0.0),
    }.get(name, shares.get(name, 0.0))
    if seconds("ueberlast"):  # this is certain
        return "ueberlast", {"n": int(seconds("ueberlast")) + 1}
    return name, {
        "s": max(round(seconds("bis_aktion_s") if name == "normal" else shown), 2),
        "n": rounds,
        "stufe": rank(entry.get("stufe")) + 1,
    }


def _time_of(entry: dict) -> float:
    try:
        return dt.datetime.fromisoformat(str(entry.get("zeit"))).timestamp()
    except ValueError:
        return 0.0


def age_s(entry: dict) -> float:
    return time.time() - _time_of(entry)


def last_task(lines: list[dict]) -> tuple[dict | None, dict | None, float | None]:
    """(last entry tempo, its sentence, usual time until the first action) from the lines of the
    log.
    """
    i = next(
        (i for i in range(len(lines) - 1, -1, -1) if lines[i].get("ereignis") == "tempo"), None
    )
    values = [
        line["bis_aktion_s"]
        for line in lines
        if line.get("ereignis") == "tempo" and isinstance(line.get("bis_aktion_s"), (int, float))
    ]
    if i is None:
        return None, None, None
    # what the user said while the task was running was not the task
    began = _time_of(lines[i]) - float(lines[i].get("gesamt_s") or 0.0) + 0.5
    sentence = next(
        (
            line
            for line in reversed(lines[:i])
            if line.get("ereignis") in ("satz", "tempo") and _time_of(line) <= began
        ),
        None,
    )
    return (
        lines[i],
        sentence if sentence and sentence["ereignis"] == "satz" else None,
        statistics.median(values) if len(values) >= 3 else None,
    )


def bubble_text(phase: str, level: str | None) -> tuple[str, dict]:
    """What the bubble says after LONG_S: (key, values).

    phase: the last sign from the brain (phase of the Run or of the ApiBrain).
    """
    if phase == "ueberlast":
        return "blase.denkt.ueberlast", {}
    if phase.partition(":")[2] in DRAWS:
        return "blase.denkt.zeichnet", {}
    if phase.partition(":")[2] in WRITES:
        return "blase.denkt.schreibt", {}
    if rank(level) > 0:
        return "blase.denkt.gruendlich", {"stufe": rank(level) + 1}
    return "blase.denkt.start" if phase == "startet" else "blase.denkt.lange", {}
