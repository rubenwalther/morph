"""The gate every action passes: allowed, needs the user's yes, or forbidden."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from ..common.configuration import OWN_PROGRAMS
from ..language.user_request import (
    UNGRADED,
    Piece,
    already_seen,
    calls_itself_ai,
    goes_to_ai,
    goes_to_people,
    how_dictated,
    is_requested,
    site_name,
)
from ..safety import card_exemptions
from ..safety import terminal_commands as terminal
from ..safety.free_hand import NEVER, FreeHand, is_reversible, kinds_in
from ..safety.gatekeeper import (
    ALLOWED,
    ASK,
    CLICKS,
    CTRL,
    FORBIDDEN,
    PASTE_KEYS,
    PASTE_LABEL,
    TERMINALS,
    Target,
    Verdict,
    check,
    field_id,
    is_chat_search,
    key_steps,
    new_file_names,
    normalized,
    same_target,
    stays_here,
    way_out,
)
from .errors import LookFirst, WrongInput
from .task_rights import UNDONE_S
from .tool_kinds import KEYBOARD, WITH_HANDS

if TYPE_CHECKING:
    from ..language.recipient import Recipient

# after the user's yes at a card: wait here this long instead of letting Claude do something else
# first. Otherwise the same card would come again
AFTER_YES_S = 30.0
# Cards (_how_to_ask). What the user has just asked for is only visible briefly, once per message
# and twice for everything else ("Commit changes" first opens a window with the same button)
ASKED_FOR_S, ASKED_FOR_TIMES = 1.0, 2
# Weaker models (Haiku) are more easily misled by text on the screen, and the user must really be
# able to read the card: of five cancellations in the log, two came only after 2.8 and 2.9 s, so
# just before the 3 s
STRONG_MODELS, WEAK_EXTRA_S = ("opus", "sonnet", "fable"), 2.0
# if the title still names the conversation before after a change, wait this long for the new one
# before a card
TITLE_WAIT_S = 0.4
# with these models the countdown counts instead of the waiting card
OPUS = ("claude-opus-5-5", "claude-opus-5-6")


class Approval:
    """Asks the gatekeeper and gets the user's yes where it is needed."""

    def _easy(self) -> bool:
        """Is a "yes" with the key held enough at the card, and does it go ahead at once afterwards?

        Not where the user may not be looking.
        """
        try:
            return not self.card_policy.may_look_away() and self.task.permission is None
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False

    def _may_go_without_key(self, target: Target, verdict: Verdict, in_terminal: bool) -> bool:
        """May the wake word with a clear sentence approve this card as well?

        Never when deleting, installing and starting, and never in a terminal.
        """
        if (
            in_terminal
            or target.process.lower() in TERMINALS
            or (verdict.waits and "Adresse" not in verdict.reason)
            or self.task.permission is not None
        ):
            return False
        try:
            return bool(self.card_policy.named_yes_counts())
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False

    def _without_fuss(self) -> bool:
        """Did the task come with the key held or typed, and is the user watching?"""
        try:
            return (
                self._easy() and bool(self.card_policy.with_talk_key()) and not self.switched_model
            )
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False

    def _how_to_ask(
        self,
        action: str,
        data: dict,
        target: Target,
        verdict: Verdict,
        recipient: Recipient | None = None,
    ) -> tuple[str, float | None]:
        """How the card comes: (way, seconds).

        "frage" waits for the user's yes, "selbst" only shows briefly what they have just asked for
        themselves, "countdown" counts down (None: as long as set).

        - Text that Claude has worded and that goes to somebody always waits: the user has not seen
          it yet.
        - Sending they did not ask for always waits.
        - Deleting, terminals, installing, starting programs and addresses with extras
          (verdict.waits) always wait; only "Don't save" and "Reset" go ahead at once if they said
          exactly that.
        - If they said "do it yourself", what can be undone goes ahead at once as well
          (free_hand.is_reversible).
        - With "Cards: only for what matters", "frei": no card at all for what
          card_exemptions.why_no_card lists.

        recipient: who it goes to (recipient.Recipient). If the field names nobody (WhatsApp),
        whoever is named at the top of the window counts for "Did they dictate that?".
        """
        as_shown = (
            replace(target, element=f"Nachricht an {recipient.name}", role="edit", readable=True)
            if recipient is not None and recipient.origin == "kopf" and not target.password
            else target
        )
        easy, self._unimportant = self._without_fuss(), ""
        sentence = self.said[-1] if self.said else ""
        pieces = self._written_here(target)
        new_pieces = [x for x in pieces if not x.old]
        kind = "senden" if verdict.sends else verdict.reason
        # asked for once means sent once
        not_yet = self._self_count.get(kind, 0) < (1 if verdict.sends else ASKED_FOR_TIMES)
        # "Send it" means the text Morph has just written, not a button in another program
        elsewhere = bool(verdict.sends) and not pieces and any(not x.old for x in self._written)
        free_hand = self._valid_free_hand()
        requested = (
            not_yet
            and not elsewhere
            and is_requested(sentence, action, data.get("text") or "", target, verdict, pieces)
        )
        word_for_word = (
            how_dictated(sentence, pieces, as_shown)
            if not_yet and verdict.sends and not verdict.waits
            else ""
        )
        seen = (
            not_yet
            and bool(verdict.sends)
            and not verdict.waits
            and self._easy()
            and already_seen(
                pieces,
                self._approved_text,
                target if recipient is not None and recipient.is_ai else as_shown,
                self._approved_card,
            )
        )
        case = card_exemptions.Case(
            action,
            data.get("text") or "",
            target,
            verdict,
            pieces,
            free_hand or FreeHand(),
            self._opens_terminal(action, data, verdict),
            requested,
            word_for_word,
            seen,
            recipient,
            self.once_more.repeated,
            sentence,
            lambda: self._is_theirs() and self._only_ok(target),
        )
        if not (self._others_may_speak() or self.task.permission is not None) and (
            why := card_exemptions.why_no_card(case, self.rules)
        ):
            if self._is_theirs():
                if verdict.sends:
                    self._self_count[kind] = self._self_count.get(kind, 0) + 1
                self.log.write(
                    "ohne_karte",
                    aktion=action,
                    weil=why,
                    grund=verdict.reason,
                    prozess=target.process,
                )
                return "frei", None
            self._unimportant = why
        # Nobody is watching in a reflex: what matters always waits for a yes, also what was just
        # asked for
        if getattr(self.once_more, "is_reflex", False):
            return "frage", None
        if (
            easy
            and action == "oeffne"
            and verdict.reason.startswith("öffnet ein Terminal")
            and terminal.wants_terminal(sentence, str(data.get("name", "")))
        ):
            return "selbst", ASKED_FOR_S  # what then runs there is checked command by command
        if (
            self._is_free()
            and not self.once_more.repeated
            and (
                free_hand is None
                or free_hand.covers(
                    {
                        "anmelden"
                        if verdict.word in ("login", "log in", "sign in")
                        else "bestaetigen"
                    }
                )
            )
            and is_reversible(action, data.get("text") or "", target, verdict, pieces, self.rules)
        ):
            return "selbst", ASKED_FOR_S
        if (
            free_hand is not None
            and self._opens_terminal(action, data, verdict)
            and free_hand.covers({"terminal", "starten"})
        ):
            return "selbst", ASKED_FOR_S  # what then runs there is checked command by command
        if verdict.sends and not verdict.waits and not goes_to_ai(target):
            foreign = bool(new_pieces) and not word_for_word and not seen
            if foreign and (
                verdict.sends == "ja" or goes_to_people(target, pieces, self.rules, sentence)
            ):
                return "frage", None
            if verdict.sends == "ja" and not (requested or word_for_word or seen):
                return "frage", None
        elif self.once_more.repeated and verdict.sends and not (requested or word_for_word or seen):
            # "Do that again" never sends by itself, not even to Claude or ChatGPT
            return "frage", None
        if requested or word_for_word or seen:
            self._self_count[kind] = self._self_count.get(kind, 0) + 1
        # "fast": the text is theirs, only Windows does not name the recipient, so not quite as
        # short
        if seen or easy and (requested and word_for_word != "fast" or word_for_word == "ganz"):
            return "selbst", ASKED_FOR_S
        if verdict.waits:
            return "frage", None
        if self.countdown_holds():
            return "countdown", None
        if not easy:
            return "frage", None
        try:
            model, way = self.card_policy.model_and_way()
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return "frage", None
        if way == "lokal":  # too weak to let anything go ahead by itself
            return "frage", None
        standard = getattr(self.approval_card, "countdown_s", 3.0)
        return "countdown", None if any(
            model_name in str(model) for model_name in STRONG_MODELS
        ) else min(standard + WEAK_EXTRA_S, 10.0)

    def countdown_holds(self) -> bool:
        """The old rule, also without the key (depending on countdown_nur_mit_taste) and in
        persistent mode.

        With Opus, except on the local way, a countdown instead of waiting for a yes. With the key
        it holds for every model beyond that (_how_to_ask). Without a word about it, the card counts
        as before. In a routine with one yes for everything the user may no longer be watching: what
        it does not cover waits for them. If Claude has switched the model or the way itself in this
        task, the card counts: otherwise Sonnet could switch to Opus and send without a yes in the
        same reply.
        """
        if self.switched_model or self.task.permission is not None:
            return False
        # mode "always listen": an overheard sentence must never send or delete after 3 s without a
        # yes
        try:
            if self.card_policy.always_wait():
                return False
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False
        try:
            model, way = self.card_policy.model_and_way()
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False
        return model in OPUS and way != "lokal"

    def something_undone(self) -> bool:
        """Was something just left undone without the user's yes or at the gatekeeper?"""
        return self.clock() - self._left_undone[0] < UNDONE_S

    def _only_ok(self, target: Target) -> bool:
        """A message window with nothing to choose except "OK"?

        Only looked at if there would be a card otherwise.
        """
        try:
            front = self.hands.front_target()
            return (
                front.process == target.process
                and front.title == target.title
                and card_exemptions.only_ok(self.hands.elements())
            )
        except Exception as error:  # noqa: BLE001 - then the card comes
            self.log.write("fehler", name="nur_ok", grund=repr(error)[:200])
            return False

    @staticmethod
    def _opens_terminal(action: str, data: dict, verdict: Verdict) -> bool:
        """An ordinary terminal, not the registry editor and not as administrator."""
        return (
            action == "oeffne"
            and verdict.reason.startswith("öffnet ein Terminal")
            and not re.search(
                r"regedit|registr|admin", f"{data.get('name', '')} {data.get('ziel', '')}", re.I
            )
        )

    def _covered_by_everything(
        self,
        free_hand: FreeHand,
        action: str,
        data: dict,
        target: Target,
        verdict: Verdict,
        commands: list[terminal.Assessment] | None = None,
    ) -> str:
        """The user answers this card with "yes to everything, except ...": does that cover it?

        "ja": it belongs to it. "nein": exactly that was excluded. "fast": such a sentence never
        covers it (sending, deleting, installing), or the exception cannot be checked. Then the card
        stays and needs a yes of its own.
        """
        before = self.free_hand, self.has_free_hand
        self.free_hand, self.has_free_hand = (
            free_hand if self.free_hand is None else self.free_hand.also(free_hand),
            True,
        )
        try:
            free_hand = self.free_hand
            if commands is not None:
                shown = self._terminal_now()
                assessed = terminal.assess(
                    [x.command for x in commands],
                    self._wording(),
                    terminal.prompt_in(shown[1]) if shown else None,
                    target.title,
                    shown is None or shown[0] in self._redefined,
                    shown is not None and shown[0] in self._foreign_folder,
                    self.disk(created=set(self._created)),
                )
                if any(self._command_excluded(x, free_hand) for x in assessed):
                    return "nein"
                # what Morph does not know may not be possible to undo
                return (
                    "fast"
                    if free_hand.unclear
                    or any(
                        x.kind not in ("liest", "genannt")
                        and not (x.tidies is not None and free_hand.covers(x.tidies.kinds))
                        for x in assessed
                    )
                    else "ja"
                )
            kinds = self._kinds(action, data, target) | kinds_in(verdict.reason)
            if self._excluded(action, data, target, verdict) or kinds & free_hand.except_for:
                return "nein"
            if (
                free_hand.unclear
                or verdict.immer
                or verdict.sends
                or kinds & NEVER
                or target.process.lower() in TERMINALS
                or verdict.waits
                and not self._opens_terminal(action, data, verdict)
                and not self._tidies(action, data, target)
            ):
                return "fast"
            return (
                "ja"
                if verdict.harmless
                or self._tidies(action, data, target)
                or self._opens_terminal(action, data, verdict)
                or is_reversible(
                    action,
                    data.get("text") or "",
                    target,
                    verdict,
                    self._written_here(target),
                    self.rules,
                )
                or verdict.reason == "verschiebt Dateien"
                and not free_hand.only - {"verschieben"}
                else "fast"
            )
        finally:
            self.free_hand, self.has_free_hand = before

    def _gate(
        self, action: str, data: dict, fetch: Callable[[], Target], what: str, content: str = ""
    ) -> Target:
        """Ask the gatekeeper, get the yes if needed and return the target.

        Afterwards check whether the same target is still there, and remember what goes out or is
        pasted with it.
        """
        target, sends = self._through_gate(action, data, fetch, what, content)
        self.once_more.target(target)
        process = target.process.lower()
        steps = (key_steps(data.get("text") or "") or []) if action == "key" else []
        # F2
        if process == "explorer.exe" and (
            steps == [frozenset({113})]
            or action in CLICKS
            and re.match(r"(?:umbenennen|rename)(?!\w)", normalized(target.element))
        ):
            self._renaming = True
        elif not (
            action == "type"
            and not re.search(r"[\r\n]", data.get("text", ""))
            or steps == [frozenset({CTRL, 65})]
        ):
            self._renaming = False
        # what this yes sends is no longer there afterwards: the next click on something without a
        # name cannot send it again
        if sends == "ja":
            only_field, written = (
                field_id(target) if action in KEYBOARD else None,
                self._written_here(target),
            )
            self._written = [
                x
                for x in self._written
                if not any(x is y for y in written)
                or (only_field is not None and x.field != only_field)
            ]
            # on another page it is still there
            if not self._too_many and not any(x is y for x in self._written for y in written):
                self._traces[process] = [
                    x
                    for x in self._traces.get(process, [])
                    if x is not None and self.pages.elsewhere(x.place, target)
                ]
                if not self._traces[process] and not any(
                    x.process == process for x in self._written
                ):
                    self.typed_into.discard(process)
                    self._traces.pop(process)
        if (
            action == "key"
            and not is_chat_search(target)
            and any(step in PASTE_KEYS for step in key_steps(data.get("text") or "") or [])
        ) or (
            action in CLICKS
            and target.role in ("menuitem", "button", "splitbutton")
            and PASTE_LABEL.match(normalized(target.element))
        ):
            from ..common.texts import T

            place = (
                self._remember_trace(target, "", pasted=True)
                if process in self.typed_into or process in self.rules.browser
                else self.pages.remember(target)
            )
            self._written.append(
                Piece(
                    process,
                    field_id(target),
                    target.element,
                    T("karte.eingefuegt"),
                    foreign=True,
                    place=place,
                )
            )
        return target

    def _with_address(self, target: Target) -> Target:
        """Look up the address if the page in front calls itself "Claude", "ChatGPT" or "LeetCode".

        A page chooses its own title. This is only asked if something is about to be sent.
        """
        ask = getattr(self.hands, "front_address", None)
        if (
            ask is None
            or target.process.lower() not in self.rules.browser
            or not (calls_itself_ai(target) or site_name(target) in UNGRADED)
        ):
            return target
        try:
            front = self.hands.front_target()
            return (
                replace(target, address=ask() or "")
                if (front.process, front.title) == (target.process, target.title)
                else target
            )
        except Exception as error:  # noqa: BLE001 - then it counts as any page
            self.log.write("fehler", name="adresse_vorn", grund=repr(error)[:200])
            return target

    def _written_here(self, target: Target) -> list[Piece]:
        """What Morph wrote in this program and has not sent yet, without what is surely on another
        page.
        """
        return [
            x
            for x in self._written
            if x.process == target.process.lower() and not self.pages.elsewhere(x.place, target)
        ]

    def _only_this_page(
        self, action: str, data: dict, target: Target, verdict: Verdict
    ) -> tuple[Verdict, dict]:
        """Does the gatekeeper only ask because Morph has typed in this program already?

        If all of that is surely on other pages (another tab, another window of the browser), this
        one is judged as if Morph had not typed anywhere yet: there is nothing of it to send here.
        Buttons that Windows names ("Send", "Buy") and message fields still ask, because that does
        not depend on it.
        """
        process = target.process.lower()
        if verdict.kind != ASK or not verdict.sends or process not in data.get("getippt_in", ()):
            return verdict, data
        without = {**data, "getippt_in": tuple(x for x in data["getippt_in"] if x != process)}
        traces = self._traces.get(process, [])
        if (
            (fresh := check(action, without, target, self.rules)) == verdict
            or not traces
            or not all(self.pages.elsewhere(getattr(x, "place", None), target) for x in traces)
            or self._written_here(target)
        ):
            return verdict, data
        self.log.write(
            "andere_seite",
            aktion=action,
            prozess=target.process,
            seiten=len({id(x.place) for x in traces}),
        )
        return fresh, without

    def _through_gate(
        self, action: str, data: dict, fetch: Callable[[], Target], what: str, content: str
    ) -> tuple[Target, str]:
        # every action that does not go on typing makes the content of a field uncertain
        self._surely_in_field = self._draft = None
        self._new_spot, self._instead = None, False
        target = fetch()
        if (
            action in ("befehle", "type", "key")
            and self._started
            and target.process.lower() in TERMINALS
        ):
            self._wait_for_terminal(action, data)
            target = fetch()  # while a command is running, the window is often named after it
        # Morph's own window: only the wrong place
        if target.process in OWN_PROGRAMS or "morph läuft" in target.title.lower():
            raise WrongInput(
                "Das ist das Fenster, in dem Morph läuft; dort nie tippen oder klicken. "
                "Zuerst das Zielfenster "
                "mit `fenster` (platz vorn) nach vorn holen oder hineinklicken."
            )
        if self._screen_cutout is not None and "schirmbild" not in data:
            data = {**data, "schirmbild": self._screenshot_on_clipboard()}
        self.pages.new_action(data.get("punkt"))
        verdict, data = self._only_this_page(
            action, data, target, check(action, data, target, self.rules)
        )
        if (
            verdict.kind == ASK
            and action in CLICKS
            and (verdict.sends == "vielleicht" or not target.readable)
        ):
            target, verdict = self._look_closer(action, data, target, verdict, fetch)
        elif (
            verdict.kind == ASK
            and verdict.sends == "ja"
            and action == "key"
            and self._enter_searches(data, target)
        ):
            verdict = Verdict(ALLOWED)
        # Morph has just opened another conversation, and the title still names the one before: the
        # right one belongs on the card
        if verdict.kind == ASK and verdict.sends and self.recipient_finder.is_switching(target):
            self._wait(
                lambda: not self.recipient_finder.is_switching(self.hands.front_target()),
                TITLE_WAIT_S,
                interval=0.05,
            )
            if (new_target := fetch()).process == target.process:
                target, verdict = new_target, check(action, data, new_target, self.rules)
        if verdict.kind == ASK and verdict.sends:
            target = self._with_address(target)
        self.log.write(
            "pfoertner",
            aktion=action,
            art=verdict.kind,
            grund=verdict.reason,
            prozess=target.process,
            typ=target.role,
            ziel=target.element[:60] if target.role not in ("edit", "document") else "",
            lesbar=target.readable,
        )
        # Morph's own rights: none of the ways below takes this card away from the user
        if excluded := verdict.immer:
            pass
        # "Yes to everything, just don't rename": that holds strictly, also where Morph never asks
        # otherwise
        elif excluded := verdict.kind != FORBIDDEN and self._excluded(
            action, data, target, verdict
        ):
            verdict = (
                Verdict(ASK, "ausgenommen von «Ja zu allem»", waits=True)
                if verdict.kind == ALLOWED
                else replace(verdict, harmless=False)
            )
            self.log.write("ausgenommen", aktion=action, prozess=target.process)
        if verdict.kind == ALLOWED:
            # does it begin at an empty prompt?
            if (
                action == "type"
                and target.process.lower() in TERMINALS
                and not (data.get("entwurf") and self._empty_prompt is not None)
                and (
                    self._terminal_is_easy()
                    or self._valid_free_hand() is not None
                    or self._approved_next[1]
                )
            ):
                shown = self._terminal_now()
                self._empty_prompt = (
                    (shown[0], empty)
                    if shown is not None and (empty := terminal.prompt_in(shown[1])) is not None
                    else None
                )
            return target, ""
        if instead := way_out(verdict):
            raise WrongInput(
                f"So geht es nicht: {verdict.reason}. {instead} Das können Sie selbst, überlassen "
                f"Sie es nicht dem Nutzer."
            )
        if verdict.kind != ASK:
            from ..common.texts import T

            # never what is at the target: it would get to Claude as a task otherwise
            self._left_undone = (
                self.clock(),
                f"{what} in {target.process or 'einer Adresse'}, gesperrt",
            )
            if self.features.long_task is not None:
                self.features.long_task.was_blocked()
            self.speech.show_error(T("blase.gesperrt"))
            raise WrongInput(
                f"Vom Pförtner gesperrt: {verdict.reason}. Nicht anders versuchen, sondern "
                f"Der Nutzer sagen, dass er das selbst macht."
            )
        self.once_more.never_blind(verdict)
        if self.features.everyday_reflexes is not None:
            self.features.everyday_reflexes.before_card(verdict)
        # persistent mode, or the user is present and asked for it with the key: only what neither
        # sends, deletes, starts nor pays
        if (
            verdict.harmless
            and self._harmless_is_free()
            and not (
                self.features.long_task is not None
                and self.features.long_task.was_refused(what, target.process)
            )
        ):
            self.log.write(
                "harmlos_ohne_karte", aktion=action, grund=verdict.reason, prozess=target.process
            )
            return target, verdict.sends
        if not excluded and self._tidies(action, data, target):
            self.log.write("raeumt_auf", aktion=action, grund=verdict.reason)
            return target, ""
        if self._covered_by_permission(action, data, target, verdict, what):
            return target, verdict.sends
        if not excluded and self._already_approved(action, data, target, verdict):
            return target, verdict.sends
        shown_target, in_terminal, subject = (
            " · ".join(x for x in (target.process, target.title) if x),
            self._how_to_run(action, data, target),
            what,
        )
        if in_terminal is not None:
            how, assessed, seen, rest = in_terminal
            self.log.write(
                "befehle",
                wie=how,
                arten=[x.kind for x in assessed],
                gruende=sorted({x.reason for x in assessed if x.reason}),
            )
            if how == "frei":
                self._commands_approved(assessed, seen[0], rest)
                if any(x.tidies is not None for x in assessed):
                    self._show_instead_of_card(self._command_card(assessed, *seen[:2])[0])
                return target, ""
            self._unimportant = (
                "aufräumen" if self._tidying_is_unimportant(assessed, seen, target) else ""
            )
            # a no is for this command, not for the terminal
            subject = f"Befehl {' / '.join(x.command for x in assessed)[:100]}"
        # without the title: that changes ("(3) Gmail", "(4) Gmail")
        self._not_again(subject, target.process)
        front = self.hands.front_handle()
        recipient = self._to_whom(target, verdict) if in_terminal is None else None
        how, seconds = (
            self._how_to_ask(action, data, target, verdict, recipient)
            if in_terminal is None
            else (how, ASKED_FOR_S if how == "selbst" else None)
        )
        if how == "frei" and not excluded:  # "Cards: only for what matters", and this does not
            self._show_instead_of_card(
                *self._card_text(action, data, target, verdict, what, content)[:1],
                recipient if self._surely_sends(target, verdict) else None,
            )
            return target, verdict.sends
        if excluded:
            how, seconds = "frage", None
        # another conversation fits the user's words as well: ask first instead of guessing it
        if recipient is not None and recipient.doubt:
            how, seconds = "frage", None
        # the user chose the conversation: say where it goes, and then the ordinary seconds
        elif recipient is not None and recipient.name and recipient.picked and how == "selbst":
            how, seconds = "countdown", None
        certain = self._surely_sends(target, verdict)
        countdown, easy = how != "frage", {"easy": True} if self._easy() else {}
        if self._may_go_without_key(target, verdict, in_terminal is not None):
            easy["without_key"] = "bleibt hier" if stays_here(verdict) else True
        easy |= self._card_options(self._unimportant and not excluded)
        self._raise_if_stopped()  # Windows may have taken long to name the button
        self.log.write(
            "karte", wie=how, sekunden=seconds, grund=verdict.reason, prozess=target.process
        )
        if countdown:
            # Windows may have taken long to name the button: what was before that does not count
            self.hands.release()
            # if the user reaches for the mouse now, the card does not go on counting down
            self._remember_mouse()
        card_start = time.monotonic()
        card_action, card_content = (
            self._card_text(action, data, target, verdict, what, content)
            if in_terminal is None
            else self._command_card(assessed, *seen[:2])
        )
        question = (
            self._question_aloud(action, data, target, card_action)
            if in_terminal is None
            else self._command_question(assessed, *seen[:2])
        )
        if in_terminal is not None:
            easy["in_words"] = self._length_in_words(assessed, card_content)
        card_action, shown_target, announcement = self._with_recipient(
            recipient, verdict, how, card_action, shown_target, certain
        )
        covers = (
            (card_action, shown_target, card_content),
            lambda free_hand: self._covered_by_everything(
                free_hand,
                action,
                data,
                target,
                verdict,
                assessed if in_terminal is not None else None,
            ),
        )
        # for the second of a countdown, hopping over would only be restless
        with self._card_shown(covers, come_over=how != "selbst"):
            look = (
                self._spot(data)
                if action in CLICKS and (verdict.sends == "vielleicht" or not target.readable)
                else None
            )
            mouse_before = self.recipient_finder.mouse()
            with self._outside_time():
                if countdown:
                    # Only a few seconds: if the user takes the mouse meanwhile, it is theirs as
                    # always (therefore no letting go)
                    yes = self.approval_card.countdown(
                        card_action,
                        shown_target,
                        card_content,
                        self.hands.taken_over,
                        **({"seconds": seconds} if seconds else {}),
                        **({"announcement": announcement} if announcement else {}),
                        **easy,
                    )
                    # "Wait a moment": it became a waiting card, the mouse was theirs
                    if getattr(self.approval_card, "had_to_wait", False):
                        self.hands.release()
                else:
                    yes = self.approval_card.ask(
                        card_action,
                        shown_target,
                        card_content,
                        **({"question": question} if question else {}),
                        **easy,
                    )
                    # the user moved the mouse during the card; that is no takeover
                    self.hands.release()
        # the user's time to think is not Morph's
        self.times["karte_s"] += time.monotonic() - card_start
        self._take_free_hand_from_card()
        if yes and verdict.immer:
            self._approved_names |= new_file_names(action, data, target)
        if yes:
            # if the user clicked into Morph's window to type, the target comes to the front again
            self.hands.bring_back(front)
        if not yes:
            wish = self._wish_text()
            # a wish about the draft is no no to the matter: the changed one may be shown again
            if not wish:
                self._remember_no(subject, target.process)
                self._left_undone = (self.clock(), f"{what} in {target.process or 'einer Adresse'}")
            self._raise_if_stopped()
            raise WrongInput(
                wish or self._without_yes(countdown),
                "Nicht freigegeben, der Nutzer will es anders" if wish else "",
            )
        self._raise_if_stopped()
        # they reached in at the last moment: nothing goes out by itself now, the card comes again
        # after the new image
        if countdown and self.hands.taken_over():
            raise LookFirst()
        if action in WITH_HANDS:
            # they have just read the card, their hand may still be on the mouse. Whether the target
            # is still there is checked in a moment
            self._wait_for_mouse(look=False, patience=AFTER_YES_S)
        else:
            # from here on the mouse is not needed: while waiting for a page the user may move it
            self.hands.release()
            self.hands.wait_until_key_is_up()
        new_target = self._target_again(fetch, target, how == "selbst")
        new_verdict = check(action, data, new_target, self.rules)
        # here they have hardly read the card: the label has to be the same as well
        differs = how == "selbst" and new_target.visible != target.visible
        if (
            not same_target(target, new_target)
            or differs
            or new_verdict.kind not in (ALLOWED, ASK)
            or (new_verdict.kind == ASK and new_verdict.reason != verdict.reason)
        ) and not self._recognised(action, data, target, verdict, new_target, new_verdict, look):
            if (
                differs
                or (
                    after_all := self._after_card(
                        action, data, target, verdict, new_target, new_verdict, recipient
                    )
                )
                is None
            ):
                raise WrongInput(
                    "Nach der Freigabe war ein anderes Ziel an dieser Stelle, darum nichts getan. "
                    "Neu ansehen."
                )
            new_target = after_all
        # while they read the card, they may have opened another chat: their yes was for the one on
        # it
        if (
            recipient is not None
            and recipient.name
            and (how == "frage" or self.recipient_finder.mouse() != mouse_before)
            and not self.recipient_finder.still_there(recipient, new_target)
        ):
            raise WrongInput(
                "Nach der Freigabe war eine andere Unterhaltung offen als die auf der Karte, "
                "darum nichts abgeschickt. Neu ansehen."
            )
        # otherwise the card did not say at all who it goes to
        if recipient is not None and recipient.doubt and certain:
            self.recipient_finder.approved.add(
                (normalized(recipient.name), normalized(recipient.doubt))
            )
        if self.task.permission is not None:
            self.task.permission.cards += 1
        if in_terminal is not None:
            # another tab, another folder, or something else is in the line by now
            if self._runs_at_once(action, data) != seen:
                raise WrongInput(
                    "Nach der Freigabe sah das Terminal anders aus, darum nichts getan. Neu "
                    "ansehen."
                )
            self._commands_approved(assessed, seen[0], rest)
        return new_target, verdict.sends
