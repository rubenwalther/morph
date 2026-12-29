"""What the user allowed for one task: "do it yourself" or "yes to everything"."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..safety import card_exemptions, safe_file_commands
from ..safety.free_hand import (
    FreeHand,
    hits_place,
    kinds_in,
    means_it,
    only_that,
    yes_to_everything,
)
from ..safety.gatekeeper import (
    ALT,
    BUTTON_ROLES,
    CLICKS,
    CTRL,
    DEL,
    DOWNLOADED,
    ENTER,
    F4,
    PASTE_KEYS,
    PASTE_LABEL,
    RUNNABLE,
    SHIFT,
    TERMINAL_NAME,
    Target,
    field_id,
    is_address_bar,
    key_steps,
    normalized,
)

if TYPE_CHECKING:
    from ..safety.gatekeeper import Verdict

# For Claude, with "Cards: only for what matters", in every task that surely comes from the user
WITHOUT_ASKING = (
    "Was sich zurücknehmen lässt, tun Sie ohne Rückfrage und ohne `freigabe`; wo es "
    "ein Ja braucht, fragt das Programm von selbst."
)
UNDONE_S = 600  # this long Morph still knows what was left undone last ("Do it yourself")


class TaskRights:
    """Decides whether an action is covered by what the user allowed in advance."""

    # -- "do it yourself" (free_hand.py) ----------------------------------------------------------
    def set_free_hand(self, on: bool, free_hand: FreeHand | None = None) -> None:
        """Set "do it yourself" or "yes to everything" (free_hand) for the rest of this task.

        Said with the key, at a card or in the middle of the work. If something is added later
        without the key, it is over. What the user once excluded stays excluded, even if they only
        say "do it yourself" afterwards.
        """
        if on != self.has_free_hand or free_hand is not None:
            self.log.write(
                "freie_hand",
                an=on,
                **(
                    {
                        "zu_allem": True,
                        "ausser": sorted(free_hand.except_for | free_hand.places),
                        "unklar": len(free_hand.unclear),
                    }
                    if free_hand is not None
                    else {}
                ),
            )
        self.has_free_hand = self.said_do_it = on
        self.free_hand = (
            None
            if not on
            else free_hand
            if self.free_hand is None
            else self.free_hand.also(free_hand)
            if free_hand is not None
            else self.free_hand
        )
        self._free_hand_said = self.free_hand
        if on and self.features.long_task is not None:
            self.features.long_task.user_is_back()

    def note_free_hand(self, sentence: str, with_key: bool, answer: bool = False) -> None:
        """From the main program, right before every task: the user's own sentence.

        "" for chats, routines and suggestions. answer: they only answer Claude's question ("The
        second one"): that is still the same task, and their "yes to everything" still holds.
        """
        self._only_do_it, self._ask_me, self._instead_of_card = (
            only_that(sentence),
            card_exemptions.wants_to_be_asked(sentence),
            "",
        )
        self.files.sentence = sentence
        self._free_hand_said = (
            (yes_to_everything(sentence) or (self._free_hand_before if answer else None))
            if with_key
            else None
        )
        self.said_do_it = with_key and (means_it(sentence) or self._free_hand_said is not None)
        self._free_hand_before = None

    def free_hand_over(self) -> None:
        """The task is over.

        Neither its rights nor the hint for Claude hold for the next sentence, not even while the
        user is still speaking it (read_ahead.py).
        """
        self._free_hand_before = self.free_hand if self._is_free() else None
        self.has_free_hand = self.said_do_it = self._only_do_it = False
        self.free_hand = self._free_hand_said = None
        self.files.sentence = ""

    def _valid_free_hand(self) -> FreeHand | None:
        """The user's "yes to everything" while it holds, under the same conditions as "do it
        yourself".

        With "Cards: only for what matters" they need not say it first; what they excluded stays
        excluded.
        """
        return (
            self.free_hand
            if self.free_hand is not None and (self._is_free() or self._is_theirs())
            else FreeHand()
            if self._is_theirs()
            else None
        )

    def _is_local(self) -> bool:
        return self.card_policy.model_and_way()[1] == "lokal"

    def _others_may_speak(self) -> bool:
        """Can anybody but the user have a say (others_may_speak), or is that unknown?"""
        try:
            return bool(self.card_policy.others_may_speak())
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return True

    def _is_theirs(self) -> bool:
        """With "Cards: only for what matters": does this task surely come from the user?

        By the key, the keyboard, a click, or Morph's name under the conditions of
        Morph.like_key. Never for chats, never with "always listen", not in a routine with a yes
        (there only what it covers counts), not with the local model, not after Claude switched
        itself, and not if the user wants to be asked.
        """
        try:
            return (
                self.card_policy.only_important is not None
                and bool(self.card_policy.only_important())
                and not self.card_policy.others_may_speak()
                and bool(self.card_policy.with_talk_key())
                and not self.switched_model
                and self.task.permission is None
                and not self._ask_me
                and not self._is_local()
            )
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False

    disk = safe_file_commands.Disk  # an imitation in the tests

    def _disk(self) -> safe_file_commands.Disk | None:
        """What is where on this PC, if it matters right now."""
        return (
            self.disk(created=set(self._created)) if self._valid_free_hand() is not None else None
        )

    def _kinds(self, action: str, data: dict, target: Target, what: str = "") -> set[str]:
        """What this action does, in the words with which the user can exclude something
        (free_hand.py).

        Judged by the key, the button or the gatekeeper's verdict.
        """
        found, explorer = set(), target.process.lower() == "explorer.exe"
        if action in ("key", "hold_key"):
            steps = key_steps(data.get("text") or "") or []
            if explorer and any(step in PASTE_KEYS for step in steps):
                found |= {"verschieben", "kopieren"}
            if explorer and any(step == frozenset({113}) for step in steps):  # F2
                found.add("umbenennen")
            if any(DEL in step for step in steps) and (
                explorer or target.role in ("listitem", "treeitem", "dataitem")
            ):
                found.add("loeschen")
            if any(step == frozenset({ALT, F4}) for step in steps):
                found.add("schliessen")
        elif action == "left_click_drag":
            found |= {"verschieben", "kopieren"} if explorer else set()
        elif action in CLICKS:
            found |= (
                kinds_in(f"{target.element} {target.visible}")
                if target.role in BUTTON_ROLES and len(f"{target.element}{target.visible}") <= 160
                else set()
            )
            if explorer and PASTE_LABEL.match(normalized(target.element)):
                found |= {"verschieben", "kopieren"}
        elif action == "dateien":
            found |= set(data.get("arten") or ())
        elif action == "oeffne":
            found |= {"starten"} | (
                {"terminal"}
                if TERMINAL_NAME.search(normalized(str(data.get("name", ""))))
                else set()
            )
        return found

    def _excluded(self, action: str, data: dict, target: Target, verdict: Verdict) -> bool:
        """Did the user say "yes to everything, except ...", and is this what they excluded?

        Then Morph always asks, even where it would never show a card otherwise.
        """
        if (free_hand := self._valid_free_hand()) is None:
            return False
        kinds = self._kinds(action, data, target)
        if action == "dateien":  # every name it affects is in there
            return (
                bool(kinds & free_hand.except_for)
                or bool(free_hand.unclear)
                or hits_place(free_hand, list(data.get("pfade") or ()), many=False)
            )
        tidies = (
            bool(kinds & {"verschieben", "kopieren", "umbenennen"})
            and target.process.lower() == "explorer.exe"
        )
        if (
            bool(kinds & free_hand.except_for)
            or bool(verdict.sends)
            and "senden" in free_hand.except_for
            or not tidies
        ):
            return (
                bool(kinds & free_hand.except_for)
                or bool(verdict.sends)
                and "senden" in free_hand.except_for
            )
        places = [target, *([data["ablage"]] if isinstance(data.get("ablage"), Target) else [])]
        # on the desktop itself Windows does not name it
        names = [
            name
            for x in places
            for name in (
                x.title,
                x.element,
                "Desktop" if normalized(x.title) in ("", "program manager") else "",
            )
        ]
        # the Explorer does not show whether "IMG_2041" is a photo
        return bool(free_hand.unclear) or hits_place(
            free_hand,
            names,
            many=action == "key" or bool(free_hand.places - {"desktop", "downloads"}),
        )

    def _tidies(self, action: str, data: dict, target: Target) -> bool:
        """After "yes to everything": steps in the Explorer that only tidy files.

        These are the ones for which the gatekeeper would ask otherwise: selecting several (Ctrl or
        Shift with a click), and Enter after a new name. If the name exists already, the Explorer
        itself asks.
        """
        if (
            (free_hand := self._valid_free_hand()) is None
            or target.process.lower() != "explorer.exe"
            or not target.readable
            or target.password
        ):
            return False
        if (
            action == "left_click"
            and target.role in ("listitem", "dataitem")
            and (key_steps(data.get("text") or "") or [])
            in ([frozenset({CTRL})], [frozenset({SHIFT})])
        ):
            return free_hand.covers({"verschieben"})
        if (
            not self._renaming
            or target.role != "edit"
            or is_address_bar(target, self.rules)
            or not free_hand.covers({"umbenennen"})
        ):
            return False
        before = data.get("davor")
        name = (
            (
                before[1]
                if isinstance(before, tuple) and len(before) == 2 and before[0] == field_id(target)
                else ""
            )
            + (data.get("text", "") if action == "type" else "")
        ).rstrip("\r\n")
        only_enter = (
            action == "type"
            or action == "key"
            and key_steps(data.get("text") or "") == [frozenset({ENTER})]
        )
        return (
            only_enter
            and bool(name.strip())
            and not re.search(r'[\\/:*?"<>|\r\n]', name)
            and not RUNNABLE.search(name)
            and not DOWNLOADED.search(name)
        )

    def _is_free(self) -> bool:
        """Does "do it yourself" hold right now?

        Never where somebody else has a say ("always listen", chats, noted sentences, routines with
        a yes), not with the local model, and no longer once Claude has switched itself. In a long
        task it does: there of all places Morph should not wait.
        """
        try:
            return (
                self.has_free_hand
                and not self.card_policy.others_may_speak()
                and not self.switched_model
                and self.task.permission is None
                and not self._is_local()
            )
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False

    def _harmless_is_free(self) -> bool:
        """Does what can be undone, and neither sends, deletes, starts nor pays, go ahead without a
        card?

        In persistent mode, if the user is present and asked for it with the key, and after "do it
        yourself".
        """
        return (
            self.brain.is_persistent()
            or self._without_fuss()
            or self._is_free()
            or self._is_theirs()
        )

    @staticmethod
    def free_hand_text(free_hand: FreeHand) -> str:
        """For Claude: what the user's "yes to everything" means, with their own words for the
        exception.
        """
        return (
            f"Der Nutzer sagt für diesen ganzen Auftrag Ja («{free_hand.sentence[:200]}»): Fragen "
            f"Sie nicht nach und tun Sie, was sich zurücknehmen lässt, auch Dateien verschieben, "
            f"umbenennen, kopieren und Ordner anlegen; "
            "`freigabe` nur noch, wenn ein Knopf ohne Namen etwas abschicken, löschen oder kosten "
            "könnte. Dateien ordnen Sie mit `dateien`, nur anderswo im Terminal, mit einfachen "
            "Befehlen ohne -Force (mkdir, Move-Item, Rename-Item), nie etwas überschreiben. Was "
            "er ausnimmt, tun Sie nicht. Löschen, Senden, Installieren und Bezahlen "
            "deckt sein Ja nie, das zeigt ihm das Programm von selbst."
        )

    def _do_it_yourself_text(self) -> str:
        """For Claude, if the whole task is "do it yourself": what is meant is in no image.

        And what "yes to everything" means for this task.
        """
        if not self._only_do_it:
            return (
                self.free_hand_text(self._free_hand_said)
                if self._free_hand_said is not None
                else WITHOUT_ASKING
                if self._is_theirs()
                else ""
            )
        since, what = self._left_undone
        return (
            "Er sagt damit: Tun Sie es selbst. Gemeint ist, was Sie ihm zuletzt überlassen, nur "
            "erklärt, gefragt oder nicht getan haben"
            + (f"; zuletzt liegen blieb «{what}»" if self.clock() - since < UNDONE_S else "")
            + ". Tun Sie es jetzt mit Ihren Werkzeugen, bis es fertig ist, ohne Rückfrage, und "
            "bitten Sie ihn um keinen Klick und keinen Satz. Was hinausgeht oder löscht, zeigt "
            "ihm das Programm von selbst. "
            "Ist es wirklich gesperrt, sagen Sie ihm in einem Satz, warum."
        )
