"""What one sees of a reflex is always where it reaches: the star, the strokes and the card while
practising.

All messages "reflex" go through here before the stage gets them (reflexes.Reflexes.sende,
reflexalltag, mitlesen):
- When one begins, the stage is on the screen with its window. There is only this one window for
  everything that Morph shows: if it was on the other screen, nothing could be seen here. If the
  figure was sent there, it stays away all the same (screens.signs_at): only the signs come, from
  the edge.
- If the program counts nothing while practising, the card shows what there certainly is: actions or
  hits, and how many per second.
- If something is missing all the same, the log says what and why (reflex_zeichen). What the page
  itself could not show it reports (web/reflexe.js, stage.SIGNS).

This only shows. How it practises and runs is in reflexes.py.
"""

from __future__ import annotations

import json
import textwrap
from typing import Any

from ..common.texts import T

# ENDS: for this long something still stands there afterwards, only then does the stage go back
BEGINS, ENDS = frozenset({"laeuft", "uebt", "kann"}), {"ende": 2.5, "kann": 4.0, "weg": 0.3}
# in the middle of the field stood a button, or instead of the field something else (Outcome.warum):
# the game is over
OVER = frozenset({"knopf", "ersetzt"})
PARTS, REASONS = (
    frozenset({"Stern", "Striche", "Pille", "Karte"}),
    frozenset(
        {
            "anderer Bildschirm",
            "kein Handgriff gemeldet",
            "nicht gezeichnet",
            "kein Platz",
            "Bühne ausgeblendet",
        }
    ),
)


def read(text: str) -> dict | None:
    """What the page could not show: {"was", "fehlt", "grund"}, only known words; None for
    everything else.
    """
    try:
        data = json.loads(text)
        found = {
            "was": data["was"],
            "fehlt": [part for part in data["fehlt"] if part in PARTS],
            "grund": data["grund"],
        }
    except (ValueError, TypeError, KeyError):
        return None
    return (
        found
        if found["was"] in ("laeuft", "uebt", "kann")
        and found["fehlt"]
        and found["grund"] in REASONS
        else None
    )


class ReflexSigns:
    """morph: the main program."""

    def __init__(self, morph: Any) -> None:
        self.morph = morph

    def send(self, message: dict) -> None:
        what = message.get("was")
        try:
            if what in BEGINS:
                self.morph.tools.signs_at(message.get("meidet"))
                self._missing(what)
            message = self._counted(self._labelled(message))
        except Exception as error:  # noqa: BLE001  showing never holds up a reflex
            self.morph.log.write("fehler", name="reflexzeichen", grund=repr(error)[:200])
        # where card and label are so that they do not cover the game (reflex_card.py)
        card = getattr(self.morph, "reflex_card", None)
        (card or self.morph.stage).send(message)
        if what in ENDS:
            self.morph.tools.signs_over(ENDS[what])

    def _missing(self, what: str) -> None:
        """What is certain beforehand."""
        morph, everything = (
            self.morph,
            ["Pille", "Stern", "Striche"] if what != "uebt" else ["Karte", "Stern", "Striche"],
        )
        reason, missing = "", everything
        if (is_missing := getattr(morph.stage, "is_missing", None)) is not None and is_missing():
            reason = "keine Bühne"
        elif getattr(morph, "_in_a_game", False):
            reason = "Vollbildspiel"
        elif getattr(getattr(morph, "curtain", None), "is_on", False) and what != "kann":
            # they would be in the recording, and it would see them itself in the field it is
            # reading
            reason, missing = "Videomodus", ["Stern", "Striche"]
        if reason:
            morph.log.write("reflex_zeichen", was=what, fehlt=missing, grund=reason)

    @staticmethod
    def _labelled(message: dict) -> dict:
        """What else is on the narrow line and the card: the best so far, stop, and what it is
        working towards (darauf, such as "grösser werden"). If it is missing, nothing is there.
        """
        if message.get("was") != "uebt":
            return message
        goal = textwrap.shorten(str(message.get("darauf") or ""), 120, placeholder="…")
        return {
            **message,
            "worte": {
                **(message.get("worte") or {}),
                "bisher": T("reflex.bisher"),
                "stopp": T("reflex.stopp"),
                "verloren": T("reflex.verloren"),
                "verloren_nach": T("reflex.verloren_nach"),
            },
            **({"ziel_zeile": T("reflex.ziel_ist", was=goal)} if goal else {}),
        }

    def _counted(self, message: dict) -> dict:
        """With every attempt what it really did: if its program counts nothing itself, the card
        would otherwise be empty.
        """
        core = getattr(self.morph, "reflexes", None)
        practice = getattr(core, "practising", None) or {}
        attempts, draft = practice.get("versuche") or [], practice.get("entwurf") or {}
        goal = draft.get("ziel")
        if (
            message.get("was") == "uebt"
            and attempts
            and len(attempts) == len(message.get("davor") or ())
            and draft.get("titel") in (None, message.get("titel"))
        ):
            message = {
                **message,
                "davor": [
                    {
                        **entry,
                        **(self._numbers(attempt) if message.get("form") == "punkte" else {}),
                        **self._lost(attempt, goal),
                    }
                    for entry, attempt in zip(message["davor"], attempts, strict=False)
                ],
            }
        if message.get("was") == "uebt" and message.get("form") == "punkte":
            return {
                **message,
                "worte": {
                    **(message.get("worte") or {}),
                    "je_sekunde": T("reflex.je_sekunde"),
                    "haende": T("reflex.haende_in"),
                    "treffer": T("reflex.treffer_in"),
                },
            }
        if message.get("was") == "versuch" and attempts and len(attempts) == message.get("nr"):
            return {**message, **self._numbers(attempts[-1]), **self._lost(attempts[-1], goal)}
        return message

    @staticmethod
    def _lost(attempt: Any, goal: Any) -> dict:
        """Was the attempt over early because the game was lost?

        Then its time is none that one compares with others. If the measuring says so itself
        (verloren), that holds. Otherwise only where it is certain: the game showed in the middle of
        the attempt that it is over, and it was not at the goal yet. Where there is none, how far it
        got is a score and no defeat.
        """
        if (is_lost := getattr(attempt, "verloren", None)) is None:
            is_lost = (
                getattr(attempt, "ending", "") == "steht"
                and getattr(attempt, "why", "") in OVER
                and len(getattr(attempt, "games", ())) < 2
                and (
                    attempt.points < goal
                    if attempt.points is not None and goal is not None
                    else attempt.working < len(attempt.grips)
                )
            )
        return {"verloren": True} if is_lost else {}

    @staticmethod
    def _numbers(attempt: Any) -> dict:
        numbers = {
            "haende": getattr(attempt, "hands", 0),
            "treffer": getattr(attempt, "effective", None),
        }
        # if practising calculated the points itself from what had an effect, they are no points of
        # the program: the card shows this number as "je Sekunde", the same in every round
        return (
            numbers | {"punkte": None, "je_s": attempt.points}
            if getattr(attempt, "is_derived", False)
            else numbers
        )
