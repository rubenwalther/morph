"""Finds out what a click or text would really hit, before anybody has to be asked."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from ..desktop import buttons, phone_calls
from ..desktop.sequence import CLICKABLE, ICON_ROLES, without_duplicates
from ..safety.gatekeeper import (
    AFTER_TYPING,
    AI_APPS,
    ALLOWED,
    ASK,
    CHAT_APPS,
    CLICKS,
    CONTAINER_ROLES,
    ENTER,
    HOST_APPS,
    MAIL_APPS,
    MAYBE_CALL,
    Target,
    Verdict,
    check,
    downloaded_program,
    key_steps,
    moves_within_own_folders,
    normalized,
    only_more_precise,
    same_target,
    title_core,
    why_blocked,
)

if TYPE_CHECKING:
    from ..language.recipient import Recipient

# after a card, look this often if Windows describes the target differently than before
LOOK_TIMES = 3
# a browser needs this long until it names a button when asked a second time; only where a card
# would come otherwise
AGAIN_S = 0.15


def _is_area(target: Target) -> bool:
    """Does Windows only name an area without a name here, so nothing about what is in it?"""
    return (
        target.readable
        and not target.password
        and target.role in CONTAINER_ROLES
        and not target.element.strip()
    )


class TargetChecks:
    """Looks more closely at a target that Windows does not name."""

    def _look_closer(
        self, action: str, data: dict, target: Target, verdict: Verdict, fetch: Callable[[], Target]
    ) -> tuple[Target, Verdict]:
        """Look more closely at a click that Windows does not name, before a card comes because of
        it.

        A second time, because the browser names many things only when asked again, and after the
        card it would be "another target". And if Morph has typed in this program, whether what was
        typed is still here at all (sent, another page).
        """
        # uia.target_at asks twice already for document and pane
        if target.role in ("group", "custom", "text", "image", "") or not target.readable:
            self.sleep(AGAIN_S)
            new = fetch()
            new_verdict = check(action, data, new, self.rules)
            if new.process == target.process:
                target, verdict = new, new_verdict
        all_traces, look_up = (
            self._traces.get(target.process.lower(), []),
            getattr(self.hands, "drafts", None),
        )
        # what is on another page does not make this one uncertain
        traces = (
            [
                x
                for x in all_traces
                if x is None or not self.pages.elsewhere(getattr(x, "place", None), target)
            ]
            if verdict.reason == AFTER_TYPING
            else []
        )
        if (
            verdict.kind == ASK
            and verdict.reason == AFTER_TYPING
            and traces
            and None not in traces
            and look_up is not None
            and data.get("punkt")
        ):
            try:
                present, empty = look_up(traces, *data["punkt"])
                self._traces[target.process.lower()] = [x for x in all_traces if x not in empty]
                if len(empty) == len(traces):
                    here = self._written_here(target)
                    self._written = [x for x in self._written if not any(x is y for y in here)]
                if not present:
                    self.log.write("entwurf_weg", prozess=target.process, leer=len(empty))
                    verdict = Verdict(ALLOWED)  # as before typing: there is nothing to send here
            except Exception as error:  # noqa: BLE001 - if in doubt, the card
                self.log.write("fehler", name="entwuerfe", grund=repr(error)[:200])
        if (
            verdict.kind == ASK
            and verdict.sends == "vielleicht"
            and self._nothing_to_send(target, data.get("punkt"))
        ):
            verdict = Verdict(ALLOWED)
        if (
            verdict.kind == ALLOWED
            and not buttons.has_word(target.element)
            and not buttons.has_word(target.visible)
            and self._maybe_call(target, data.get("punkt"))
        ):
            verdict = Verdict(ASK, MAYBE_CALL, sends="vielleicht")
        return target, verdict

    def _maybe_call(self, target: Target, point: Sequence[int] | None) -> bool:
        """Might this click start a call?

        There is nothing to send here, but chats have their buttons for a call at the top right. If
        Windows names none of them in this window, it may be the one under the mouse. If it names
        them (Discord, WhatsApp), it is another one, and no card is needed; neither if the user
        wanted a call.
        """
        process, search = target.process.lower(), getattr(self.hands, "search", None)
        if (
            process in AI_APPS
            or not (process in CHAT_APPS or phone_calls.program_of(process, target.title))
            or search is None
            or not point
            or self._call_wanted()
        ):
            return False
        try:
            if not (
                rectangle := getattr(self.hands, "working_window", lambda point: None)(tuple(point))
            ):
                return False
            _, left, top, right, bottom = rectangle
            if point[0] < left + (right - left) / 2 or point[1] > top + (bottom - top) * 0.15:
                return False
            return not any(
                buttons.places_call(found.name)
                for word in ("anruf", "call", "huddle")
                for found in search(word) or []
                if found.visible
            )
        except Exception as error:  # noqa: BLE001 - whatever failed, the strict answer holds
            self.log.write("fehler", name="vielleicht_anruf", grund=repr(error)[:200])
            return True

    def _focus_inside(self) -> Target | None:
        """Which field really has the cursor where Windows only names an area (uia.inner_focus);
        None: it does not say.
        """
        ask = getattr(self.hands, "inner_focus", None)
        try:
            return ask() if ask is not None else None
        except Exception as error:  # noqa: BLE001 - whatever failed, the strict answer holds
            self.log.write("fehler", name="fokus_drin", grund=repr(error)[:200])
            return None

    def _enter_searches(self, data: dict, target: Target) -> bool:
        """Does Enter only open a search result here?

        WhatsApp names only an area without a name as the focus. If the cursor is in the search
        field after all, Enter opens the hit. The window inside says so, otherwise the last click
        does, provided the text field is empty: if the click had missed, the text would be there
        now.
        """
        process = target.process.lower()
        if (
            process not in CHAT_APPS | HOST_APPS | MAIL_APPS
            or not _is_area(target)
            or key_steps(data.get("text") or "") != [frozenset({ENTER})]
        ):
            return False
        if (inside := self._focus_inside()) is not None:
            return self._is_chat_search_field(inside)
        try:
            return (
                self._searching_in == process
                and hasattr(self.hands, "has_draft")
                and self.hands.has_draft() is not True
            )
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False

    def _nothing_to_send(self, target: Target, point: Sequence[int] | None = None) -> bool:
        """Is there nothing in this chat that a click could send?

        True if every message field is empty and nothing is attached: Windows says so
        (uia.has_draft). If that is not certain, or if Morph has pasted something here itself (an
        image is in no field), the card stays. If Morph has written nothing here at all, clicking
        far away from the text field is enough: there is no send button there.
        """
        process, look_up = target.process.lower(), getattr(self.hands, "has_draft", None)
        if (
            look_up is None
            or not (process in CHAT_APPS or process in HOST_APPS or process in MAIL_APPS)
            or any(x.process == process and x.foreign for x in self._written)
        ):
            return False
        # Morph's text could not be read there even while typing: then "empty" means nothing
        if process not in self._draft_visible_in and any(
            trace is None or not trace.readable for trace in self._traces.get(process, [])
        ):
            return False
        try:
            present = look_up()
        except Exception as error:  # noqa: BLE001 - whatever failed, the strict answer holds
            self.log.write("fehler", name="entwurf", grund=repr(error)[:200])
            return False
        if present is False:
            self.log.write("entwurf_leer", prozess=target.process)
            return True
        if (
            present is None
            and point
            and process not in self.typed_into
            and not any(x.process == process for x in self._written)
            and not self._too_many
            and self._far_from_text_field(process, point)
        ):
            self.log.write("weit_vom_textfeld", prozess=target.process)
            return True
        return False

    def _far_from_text_field(self, process: str, point: Sequence[int]) -> bool:
        """Can there be no send button at this spot?

        If Windows names the text fields, their distance counts, otherwise where in the window the
        click is: nothing in the list on the left and in the bar at the top sends anything in any
        chat, nor does the history. In Claude and ChatGPT the field is in the middle at the
        beginning, in mail programs the button is at the top: there this is not enough.
        """
        try:
            near = self.hands.near_field(*point) if hasattr(self.hands, "near_field") else None
            if near is not None or process in MAIL_APPS:
                return near is False
            if not (
                rectangle := getattr(self.hands, "working_window", lambda point: None)(tuple(point))
            ):
                return False
            _, left, top, right, bottom = rectangle
            x, y = (point[0] - left) / max(right - left, 1), (point[1] - top) / max(bottom - top, 1)
            return x < 0.25 or y < 0.2 or process not in AI_APPS and y < 0.6
        except Exception as error:  # noqa: BLE001 - whatever failed, the strict answer holds
            self.log.write("fehler", name="feld_nah", grund=repr(error)[:200])
            return False

    def _spot(self, data: dict) -> object:
        """What can be seen where the click goes (eyes.stelle); None if that does not exist here."""
        look = getattr(self.eyes, "spot", None)
        return look(*data["punkt"]) if look is not None and data.get("punkt") else None

    def _target_again(self, fetch: Callable[[], Target], before: Target, visible: bool) -> Target:
        """The target after the card.

        If Windows describes it differently than before, look again briefly: some programs name a
        spot correctly only when asked a second time.
        """
        for i in range(LOOK_TIMES):
            now = fetch()
            if same_target(before, now) and not (visible and now.visible != before.visible):
                return now
            if i + 1 < LOOK_TIMES:
                self.sleep(AGAIN_S)
        return now

    def _recognised(
        self,
        action: str,
        data: dict,
        before: Target,
        verdict: Verdict,
        now: Target,
        new_verdict: Verdict,
        image: object,
    ) -> bool:
        """Windows did not name the button before the card but does now: is it still the one the
        user said yes to?

        Only if exactly the same can still be seen there and the name reveals nothing worse than
        what was on the card ("perhaps it sends the text").
        """
        if (
            action not in CLICKS
            or not only_more_precise(before, now)
            or not (
                new_verdict.kind == ALLOWED
                or new_verdict.kind == ASK
                and not new_verdict.waits
                and (new_verdict.reason == verdict.reason or verdict.sends and new_verdict.sends)
            )
        ):
            return False
        same = image is not None and self.eyes.same_spot(image, self._spot(data))
        self.log.write(
            "wiedererkannt" if same else "sieht_anders_aus",
            aktion=action,
            prozess=now.process,
            vorher=before.role,
            jetzt=now.role,
        )
        return same

    def _after_card(
        self,
        action: str,
        data: dict,
        before: Target,
        verdict: Verdict,
        now: Target,
        new_verdict: Verdict,
        recipient: Recipient | None = None,
    ) -> Target | None:
        """After the card something else is at this spot. What may be done all the same, in this
        order, otherwise None:

        1. Only the title of the window caught up, because Morph itself has just opened another
           conversation: it is the same target.
        2. The confirmed button is still there, only somewhere else: then it is hit there. If it
           sends, deletes or was asked about because of its label, only if Windows calls it the same
           element.
        3. Windows did not say before what it is, and what is there now needs no card: then Morph
           simply goes on. Never if the confirmed button had a name that counted, and never on
           something that affects somebody (buttons.may_click_instead: a call does not ask the
           gatekeeper).
        """
        if (
            action not in CLICKS
            or action == "left_click_drag"
            or not data.get("punkt")
            or why_blocked(now.process, now.title, self.rules)
        ):
            return None
        if (
            (now.element, now.role) == (before.element, before.role)
            and new_verdict.kind in (ALLOWED, ASK)
            and new_verdict.reason in ("", verdict.reason)
            and self.recipient_finder.caught_up(before, now, recipient)
        ):
            self.log.write("titel_nachgezogen", aktion=action, prozess=now.process)
            return now
        if (there := self._moved_elsewhere(action, data, before, verdict)) is not None:
            self.log.write("wiedergefunden", aktion=action, prozess=there.process, typ=there.role)
            return there
        uncertain = verdict.sends == "vielleicht" or not before.readable
        if (
            uncertain
            and not verdict.waits
            and new_verdict.kind == ALLOWED
            and now.readable
            and before.process == now.process
            and title_core(before.title) == title_core(now.title)
            and buttons.may_click_instead(now.role, now.element, now.visible)
        ):
            self.log.write(
                "stattdessen",
                aktion=action,
                prozess=now.process,
                vorher=before.role,
                jetzt=now.role,
            )
            self._instead = True
            return now
        return None

    def _moved_elsewhere(
        self, action: str, data: dict, before: Target, verdict: Verdict
    ) -> Target | None:
        """The confirmed button, found again by its name (self._new_spot: where).

        Only if there is exactly one with this name and of the same kind.
        """
        search, name = getattr(self.hands, "search", None), before.element
        if (
            search is None
            or not buttons.has_word(name)
            or before.role not in CLICKABLE | ICON_ROLES
        ):
            return None
        hits = without_duplicates(
            [
                found
                for found in search(name) or []
                if found.role == before.role
                and found.visible
                and found.enabled
                and normalized(found.name) == normalized(name)
                and (self.view is None or self.view.contains(found.x, found.y))
            ]
        )
        if len(hits) != 1:
            return None
        place = hits[0].x, hits[0].y
        there = buttons.stricter(
            self.hands.target_at(*place), data.get("gemeint") or "", self.rules
        )
        new_verdict = check(action, {**data, "punkt": place}, there, self.rules)
        delicate = verdict.waits or bool(verdict.word) or verdict.sends == "ja"
        if (
            not same_target(before, there)
            or there.visible != before.visible
            or new_verdict.kind not in (ALLOWED, ASK)
            or new_verdict.kind == ASK
            and new_verdict.reason != verdict.reason
            or delicate
            and not (before.nr and before.nr == there.nr)
        ):
            return None
        self._new_spot = place
        return there

    def _call_wanted(self) -> bool:
        """For the gatekeeper, if a button would call somebody: did the user ask for a call in this
        task?
        """
        return self._call_approved or phone_calls.is_wanted(self)[0]

    def _own_folder(self, from_x: int, from_y: int, x: int, y: int, drop: Target) -> bool:
        """Do both Explorer windows show ordinary folders of the user?

        If in doubt no, then the card comes.
        """
        folder_at = getattr(self.hands, "folder_at", None)
        try:
            if folder_at is None:
                return False
            source, destination = folder_at(from_x, from_y), folder_at(x, y)
            return moves_within_own_folders(source, destination, drop) or self._may_go_there(
                source, destination, drop
            )
        except (OSError, ValueError):
            return False

    def _may_go_there(self, source: str, destination: str, drop: Target) -> bool:
        """After "yes to everything", also out of and into other folders of the user on this PC
        (safe_file_commands.Disk), not only desktop, documents and so on.
        """
        if (
            (disk := self._disk()) is None
            or not self._valid_free_hand().covers({"verschieben"})
            or not source
            or not destination
        ):
            return False
        folder = destination
        if drop.role == "listitem":
            same_name = [
                entry for entry in os.listdir(destination) if entry.lower() == drop.element.lower()
            ]
            if len(same_name) != 1 or not disk.is_folder(
                folder := os.path.join(destination, same_name[0])
            ):
                return False
        elif drop.role not in ("list", "pane"):
            return False
        return (
            disk.is_allowed(source, content_only=True)
            and disk.is_allowed(folder, target=True)
            and disk.cloud(folder) in ("", disk.cloud(source))
        )

    def _hidden_program(self, target: Target, point: Sequence[int] | None = None) -> str:
        """A downloaded program whose extension the Explorer does not show
        (gatekeeper.downloaded_program).

        At this point, otherwise the selected one. The gatekeeper asks about it only in the
        Explorer.
        """
        hands = self.hands
        try:
            if point is not None:
                return (
                    downloaded_program(hands.folder_at(*point), target.element)
                    if hasattr(hands, "folder_at")
                    else ""
                )
            return next(
                (
                    name
                    for path in (hands.selection() if hasattr(hands, "selection") else ())
                    if (name := downloaded_program(*os.path.split(path)))
                ),
                "",
            )
        except (OSError, ValueError, TypeError):
            return ""

    def _for_names(self) -> dict:
        """For the gatekeeper, when a file is about to get a name or something arrives in the
        Explorer.

        It could be Morph's own rules (gatekeeper._touches_own_rules). Windows is only asked when it
        matters.
        """
        return {
            "ordner": self._windows_says("front_folder"),
            "dateiname": self._windows_says("typed_file_name"),
            "zum_einfuegen": self._to_paste,
            "bejahte_namen": self._approved_names,
        }

    def _windows_says(self, name: str, *where: Any) -> Callable[[], str]:
        """() -> what Windows says about it, "" if nothing."""

        def ask() -> str:
            try:
                return str(getattr(self.hands, name, lambda *where: "")(*where) or "")
            except Exception as error:  # noqa: BLE001 - whatever failed, the strict answer holds
                self.log.write("fehler", name=name, grund=repr(error)[:200])
                return ""

        return ask

    def _to_paste(self) -> str | None:
        """The text on the clipboard; "": there is none on it. None: Windows does not say."""
        try:
            kind, content = self.hands.read_clipboard()
        except (OSError, AttributeError, TypeError, ValueError):
            return None
        return (
            str(content["text"] if kind == "reich" else content)
            if kind in ("text", "reich")
            else ""
        )
