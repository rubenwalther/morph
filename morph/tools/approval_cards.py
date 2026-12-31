"""The cards that ask for a yes: text, recipient and content, also for several at once."""

from __future__ import annotations

import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from ..common.deeds import one_line
from ..language.recipient import is_meant, spoken_name
from ..safety import card_exemptions
from ..safety import terminal_commands as terminal
from ..safety.collection_card import TEXTS_MAX, Collection, Item
from ..safety.commands_in_words import aloud
from ..safety.free_hand import FreeHand, is_harmless_draft, is_tidying_draft, kinds_in
from ..safety.gatekeeper import (
    ASK,
    CHAT_APPS,
    CLICKS,
    CTRL,
    ENTER,
    PASTE_KEYS,
    SHIFT,
    START_SEARCH,
    TERMINALS,
    Target,
    check,
    field_id,
    file_in_question,
    has_payment_data,
    key_steps,
    show_control_characters,
)
from .errors import WrongInput
from .results import Answer

if TYPE_CHECKING:
    from ..language.recipient import Recipient
    from ..safety.gatekeeper import Verdict


CTRL_C = frozenset({CTRL, ord("C")})
# What these do in Windows Terminal; another one may use them for something else
TERMINAL_TABS = {
    frozenset({CTRL, SHIFT, ord("T")}): "neuer_tab",
    frozenset({CTRL, SHIFT, ord("W")}): "tab_zu",
}
# as many keys in a row can still be said
KEYS_ALOUD = 3


class ApprovalCards:
    """Writes the approval cards and reads the user's answers to them."""

    def collection_card(
        self, action: str, data: dict, collection: Collection, shown_target: str
    ) -> None:
        """One card and one yes for everything that belongs together.

        It comes with every setting and also after "yes to everything", never as a countdown.
        Afterwards the collection only holds what the user said yes to; if they do not, WrongInput
        comes with the sentence for Claude.
        """
        if (
            action == "dateien"
            and (verdict := check(action, data, Target(), self.rules)).kind != ASK
        ):
            raise WrongInput(f"Vom Pförtner gesperrt: {verdict.reason}.")
        self._not_again(action, "sammelkarte")
        what, content, kind = (
            collection.action(),
            collection.content(),
            {"papierkorb": "loeschen", "verschieben": "verschieben"}.get(collection.kind, "senden"),
        )
        how = ({"easy": True} if self._easy() else {}) | self._card_options("")
        self._raise_if_stopped()
        self.log.write(
            "sammelkarte",
            art=collection.kind,
            zahl=len(collection.items),
            gruppen=len(collection.groups()),
        )
        front, start = self.hands.front_handle(), time.monotonic()
        # "Yes to everything" covers neither deleting nor sending: that is what this card is for
        covers = (
            (what, shown_target, content),
            lambda free_hand: "nein" if kind in free_hand.except_for else "fast",
        )
        with self._card_shown(covers), self._outside_time():
            yes = self.approval_card.ask(what, shown_target, content, collection=collection, **how)
        self.hands.release()
        self.times["karte_s"] += time.monotonic() - start
        self._take_free_hand_from_card()
        if not yes:
            wish = self._wish_text()
            if not wish:
                self._remember_no(action, "sammelkarte")
            self.raise_if_interrupted()
            raise WrongInput(
                wish or self._without_yes(False),
                "Nicht freigegeben, der Nutzer will es anders" if wish else "",
            )
        self.hands.bring_back(front)
        self.raise_if_interrupted()

    def _already_approved(self, action: str, data: dict, target: Target, verdict: Verdict) -> bool:
        """Was exactly this message to exactly this person on the collection card?

        Then it goes out once without another card. If the text does not quite fit, or if the window
        names somebody else or nobody, the ordinary card comes.
        """
        if (
            not self._approved_messages
            or verdict.sends != "ja"
            or verdict.waits
            or action not in ("key", *CLICKS)
            or not self._surely_sends(target, verdict)
        ):
            return False
        pieces = [x for x in self._written_here(target) if x.text.strip()]
        text = "".join("".join(x.text for x in pieces).split())
        draft = data.get("entwurf")
        if (
            not text
            or len({x.field for x in pieces}) != 1
            or any(x.old or x.foreign or not x.exact for x in pieces)
            or draft
            and "".join(draft[1].split()) != text
        ):
            return False
        recipient = self._to_whom(target, verdict)
        if recipient is None or not recipient.name or recipient.doubt:
            return False
        message = next(
            (
                message
                for message in self._approved_messages
                if "".join(message.text.split()) == text and is_meant(message.name, recipient.name)
            ),
            None,
        )
        self.log.write("sammelkarte_gilt", gilt=message is not None)
        if message is None:
            return False
        self._approved_messages.remove(message)
        self._show_instead_of_card("", recipient)
        return True

    def _card_options(self, unimportant: object) -> dict:
        """What this card accepts besides the key.

        A spoken "yes" without key and name (also where text goes to others; afterwards it goes
        ahead at once, because the user is present), and the button "Don't ask any more".
        """
        try:
            return (
                {"voice_counts": True, "easy": True} if self.card_policy.spoken_yes_counts() else {}
            ) | (
                {"unimportant": True}
                if unimportant
                and self.card_policy.only_important is not None
                and not self.card_policy.only_important()
                and not self.switched_model
                else {}
            )
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return {}

    def _tidying_is_unimportant(
        self, assessed: list[terminal.Assessment], seen: tuple, target: Target
    ) -> bool:
        """Would these commands run without a card with "Cards: only for what matters"?

        For the third button.
        """
        if (
            self.card_policy.only_important is None
            or self.card_policy.only_important()
            or self._others_may_speak()
        ):
            return False
        tab, prompt, commands = seen
        return card_exemptions.commands_need_no_card(
            terminal.assess(
                commands,
                self._wording(),
                prompt,
                target.title,
                tab in self._redefined,
                tab in self._foreign_folder,
                self.disk(created=set(self._created)),
            ),
            self.free_hand or FreeHand(),
        )

    def _show_instead_of_card(self, what: str, recipient: Recipient | None = None) -> None:
        """Show a short line at the figure where a card would come otherwise.

        It waits for nothing and interrupts nothing: if Morph is speaking, what it says is there.
        The same line twice would only be restless.
        """
        from ..common.texts import T, card_sentence

        sentence = (
            T("karte.ansage_ki" if recipient.is_ai else "karte.ansage", name=recipient.name)
            if recipient is not None and recipient.name
            else card_sentence(what, soon=True)
        )
        speaking = getattr(self.voice, "speaking", None)
        if sentence != self._instead_of_card and not (speaking is not None and speaking.is_set()):
            self._instead_of_card = sentence
            self.stage.send({"art": "sage", "text": sentence})

    def _to_whom(self, target: Target, verdict: Verdict) -> Recipient | None:
        """Who it goes to (recipient.Recipient), if a message goes out with this card; otherwise
        None.
        """
        pieces = self._written_here(target)
        # a click into the unknown, and Morph has written nothing here
        if not verdict.sends or verdict.sends == "vielleicht" and not pieces:
            return None
        try:
            return self.recipient_finder.recipient(target, pieces)
        except Exception as error:  # the card comes all the same, only without the name  # noqa: BLE001
            self.log.write("fehler", name="an_wen", grund=repr(error)[:200])
            return None

    def _surely_sends(self, target: Target, verdict: Verdict) -> bool:
        """Is it known that this sends something?

        By the name of the button or the field, or because what Morph has just written is there. A
        button that Windows does not name sends something at most perhaps: then the card does not
        say who it goes to either.
        """
        return verdict.sends == "ja" and (
            bool(verdict.word)
            or not verdict.reason.startswith("Enter in ")
            or any(x.text.strip() for x in self._written_here(target))
        )

    @staticmethod
    def _with_recipient(
        recipient: Recipient | None,
        verdict: Verdict,
        how: str,
        what: str,
        shown_target: str,
        surely: bool = True,
    ) -> tuple[str, str, str]:
        """Add the recipient: (action, line below, what is said before the countdown).

        The card says who it goes to, or that Windows does not name them. It is announced if the
        card goes ahead by itself; if the user has just named the recipient and it only shows
        briefly, Morph is silent. If it is not even known whether something is sent, it only says
        which conversation is open.
        """
        from ..common.texts import T

        if recipient is None:
            return what, shown_target, ""
        if not surely:
            return (
                what,
                f"{shown_target} · {T('karte.offen', name=recipient.name)}"
                if recipient.name
                else shown_target,
                "",
            )
        if not recipient.name:
            unknown = T("karte.an_unbekannt_ki" if recipient.is_ai else "karte.an_unbekannt")
            return (
                what,
                f"{shown_target} · {unknown}",
                "",
            )
        if recipient.doubt:
            return (
                T("aktion.meinen", name=recipient.name),
                f"{shown_target} · {T('karte.passt_auch', name=recipient.doubt)}",
                "",
            )
        announcement = (
            ""
            if how == "frage" or how == "selbst" and recipient.named
            else T(
                "karte.ansage_ki" if recipient.is_ai else "karte.ansage",
                name=spoken_name(recipient.name),
            )
        )
        if verdict.sends == "ja" and not verdict.waits:
            return T("aktion.abschicken_an", name=recipient.name), shown_target, announcement
        return what, f"{shown_target} · {T('karte.an', name=recipient.name)}", announcement

    @contextmanager
    def _card_shown(self, covers: tuple, come_over: bool = True) -> Iterator[None]:
        """As long as a card is open: the figure comes to it, and "yes to everything" knows this
        card.

        Both end with the card, also after an error. Otherwise the figure would stay on the other
        screen.
        """
        if come_over:
            self.to_the_card(True)
        self.approval_card.covers_card = covers
        try:
            yield
        finally:
            self.approval_card.covers_card = None
            self.to_the_card(False)

    def _take_free_hand_from_card(self) -> None:
        """If the user answered the card with "do it yourself" or "yes to everything", it holds for
        everything after it too.

        Only with the key or typed (approval_card.ApprovalCard.do_it_yourself and free_hand).
        """
        if isinstance(free_hand := getattr(self.approval_card, "free_hand", None), FreeHand):
            self.set_free_hand(True, free_hand)
        if getattr(self.approval_card, "do_it_yourself", False) is True and not self.has_free_hand:
            self.set_free_hand(True)

    def _card_text(
        self, action: str, data: dict, target: Target, verdict: Verdict, what: str, content: str
    ) -> tuple[str, str]:
        """Action and content of the card: in words what happens, and the whole text Morph wrote for
        all that goes out.
        """
        from ..common.texts import T, card_texts, window_name

        pieces = [x for x in self._written_here(target) if x.text.strip() and x.arrived]
        if verdict.sends and any(not x.old for x in pieces):
            pieces = [x for x in pieces if not x.old]
        several = len({x.field for x in pieces}) > 1
        exact = all(x.exact for x in pieces)
        text = (
            "\n\n".join(
                f"{x.name.strip()[:40]}: {x.text.strip()}"
                if several and x.name.strip()
                else x.text.strip()
                for x in pieces
            )
            if verdict.sends
            else ""
        )
        text = text if exact or not text else f"{T('karte.getippt')}\n{text}"
        process = target.process.lower()
        if verdict.immer:  # why it comes is at the top: the name alone does not show it
            return card_texts(what, "")[0], "\n\n".join(
                x
                for x in (
                    card_texts("", "", verdict.reason)[1],
                    file_in_question(action, data, target) or (content if action == "type" else ""),
                )
                if x
            )
        if verdict.reason.startswith("löscht") or verdict.reason == "# löscht in Gmail":
            return card_texts("Löschen", "", verdict.reason)
        if verdict.reason.startswith("startet "):
            # if Windows hides the extension, it is shown here
            return card_texts(
                "Programm starten",
                max(
                    target.element.strip(), verdict.reason.removeprefix("startet ").strip(), key=len
                ),
            )
        if (
            process in TERMINALS
            and what == "Taste"
            and any(step in PASTE_KEYS for step in key_steps(data.get("text") or "") or [])
        ):
            # a terminal runs several lines at once when they are pasted
            return card_texts("Im Terminal ausführen", self._clipboard_for_card(), verdict.reason)
        if process in TERMINALS and what in ("Taste", "Tippen"):
            return card_texts(
                "Im Terminal ausführen", show_control_characters(content), verdict.reason
            )
        draft = data.get("entwurf") if action == "key" else None
        only_enter = action == "key" and key_steps(data.get("text") or "") == [frozenset({ENTER})]
        if only_enter and (
            process in START_SEARCH
            or verdict.sends == "ja"
            and not self._surely_sends(target, verdict)
            and not (draft and draft[0] == field_id(target))
        ):
            return T("aktion.enter_in", name=window_name(target.process, target.title)), card_texts(
                "", "", verdict.reason
            )[1]
        if verdict.sends == "ja" and action in ("key", "type") and not verdict.waits:
            if draft and draft[0] == field_id(target) and not text:
                text = draft[1]
            return card_texts(
                "Abschicken",
                "\n".join(x for x in (text, content.strip() if action == "type" else "") if x),
                verdict.reason,
            )
        if what == "Klick":
            button = target.element.strip()
            # the sentence above names the button already, below it is only what goes out
            if button:
                return card_texts(
                    f"Klick auf «{button if len(button) <= 40 else button[:39] + '…'}»",
                    text,
                    "" if verdict.word else verdict.reason,
                )
            # otherwise it would only say something about sending, while the user asked for a
            # completely different button
            missing = (
                T("karte.gesucht", name=one_line(just_now, 40)) + " "
                if self.features.known_buttons.searching
                and (just_now := self.features.known_buttons.just_now(self._program()))
                else ""
            )
            return T(
                "aktion.klick_dort", name=self._place_in_words(data.get("punkt"), target)
            ), missing + (
                (f"{T('karte.unklar_text')}\n\n{text}" if text else T("karte.unklar"))
                if verdict.sends
                else card_texts("", "", verdict.reason)[1]
            )
        # action and reason in Morph's language, the content stays
        return card_texts(what, text if what == "Taste" else content, verdict.reason)

    def _question_aloud(self, action: str, data: dict, target: Target, card_action: str) -> str:
        """The question that names what it is about. "": the usual one already does, or the card
        has to say more.
        """
        from ..common.texts import T

        if not self.card_policy.explains():
            return ""
        if action in ("oeffne", "webseite"):
            if site := (urlsplit(data.get("url") or "").hostname or "").removeprefix("www."):
                does = T("tun.seite", was=aloud(site))
            else:
                does = T("tun.oeffnet", was=aloud(data.get("name", "")))
        elif action == "key" and card_action in (T("aktion.taste"), T("aktion.terminal")):
            does = self._keys_in_words(data.get("text") or "", target)
        else:
            does = ""
        return T("karte.sage.tun", tun=does) if does else ""

    @staticmethod
    def _keys_in_words(keys: str, target: Target) -> str:
        from ..common.texts import T, shortcut_name

        steps, process = key_steps(keys) or [], target.process.lower()
        in_terminal = process in TERMINALS
        # in a terminal these run something: what it is stands on the card
        if in_terminal and any(ENTER in step or step in PASTE_KEYS for step in steps):
            return ""
        if not 0 < len(steps) <= KEYS_ALOUD:
            return ""
        if in_terminal and steps == [CTRL_C]:
            return T("tun.abbruch")
        if process == "windowsterminal.exe" and len(steps) == 1 and steps[0] in TERMINAL_TABS:
            return T(f"tun.{TERMINAL_TABS[steps[0]]}")
        name = shortcut_name(keys).replace("+", " ")
        return T("tun.terminal_tasten" if in_terminal else "tun.tasten", was=name)

    def _place_in_words(self, point: Sequence[int] | None, target: Target) -> str:
        """Which spot is meant, in words: "at the top right in Discord"."""
        from ..common.texts import T, window_name

        program, frame = window_name(target.process, target.title), None
        try:
            frame = (
                getattr(self.hands, "working_window", lambda point: None)(tuple(point))
                if point
                else None
            )
        except Exception as error:  # noqa: BLE001 - then only the program is named
            self.log.write("fehler", name="wo", grund=repr(error)[:200])
        if not frame or not point:
            return T("karte.wo_unbekannt", programm=program)
        _, left, top, right, bottom = frame
        column = min(max(int(3 * (point[0] - left) / max(right - left, 1)), 0), 2)
        row = min(max(int(3 * (point[1] - top) / max(bottom - top, 1)), 0), 2)
        place = "_".join(
            x for x in (("oben", "", "unten")[row], ("links", "", "rechts")[column]) if x
        )
        return (
            T("karte.wo", wo=T(f"tafel.{place}"), programm=program)
            if place
            else T("karte.wo_mitte", programm=program)
        )

    def _covered_by_permission(
        self, action: str, data: dict, target: Target, verdict: Verdict, what: str
    ) -> bool:
        """Is this covered by the one yes to this routine (routine_permission.py)?

        A no of the user in this task goes first.
        """
        if self.task.permission is None or (
            self.features.long_task is not None
            and self.features.long_task.was_refused(what, target.process)
        ):
            return False
        # once more at the end: between the last look and now they may have taken the mouse
        self.raise_if_interrupted()
        rule = self.task.permission.covers(
            action, data, target, verdict, getattr(self.hands, "selection", lambda: ())
        )
        self.log.write(
            "erlaubnis",
            aktion=action,
            grund=verdict.reason,
            prozess=target.process,
            **({"regel": str(rule)} if rule else {"fehlt": self.task.permission.missing}),
        )
        return rule is not None

    def _wish_text(self) -> str:
        """Did the user say at the card what should be different (with the talk key or typed)?

        The sentence for Claude, otherwise "".
        """
        wish = getattr(self.approval_card, "wish", "")
        return (
            f"Nicht freigegeben. Der Nutzer sagt dazu: «{wish[:500]}». Richten Sie sich danach. "
            f"Soll etwas anders sein, ändern Sie es und führen Sie die Aktion dann wieder aus, "
            f"das Programm zeigt ihm den neuen Entwurf."
            if wish
            else ""
        )

    def _without_yes(self, countdown: bool) -> str:
        # nobody there: never pass that on as a no
        if getattr(self.approval_card, "reason", "") == "zeit":
            return (
                "Der Nutzer hat nicht geantwortet. Nicht nochmals versuchen und nichts wegräumen: "
                "Lassen Sie den Entwurf stehen und sagen Sie in einem Satz, dass er noch "
                'da ist und dass "schick es ab" genügt.'
            )
        return (
            f"Der Nutzer hat {'abgebrochen' if countdown else 'das nicht freigegeben'}. Nicht "
            f"nochmals versuchen, kurz nachfragen, was er stattdessen will."
        )

    def _not_again(self, action: str, shown_target: str) -> None:
        """In a long task, a no holds for the whole task.

        Keeping at it never means asking until the user says yes.
        """
        if self.features.long_task is not None and (
            reason := self.features.long_task.already_refused(action, shown_target)
        ):
            self.log.write("dauer_schon_nein", aktion=action)
            raise WrongInput(
                f"{reason}. Jetzt nicht nochmals und nicht auf einem anderen Weg versuchen: in "
                f"`stand` unter wartet schreiben (oder in offen lassen, wenn es später nochmals "
                f"gefragt werden darf) und mit dem Rest weitermachen."
            )

    def _remember_no(self, action: str, shown_target: str) -> None:
        if self.features.long_task is not None:
            self.features.long_task.refuse(
                action, shown_target, getattr(self.approval_card, "reason", "") or "nein"
            )

    def _nothing_there(self, what: str) -> bool:
        """Claude's own card wants to send something, but the chat in front holds neither text nor
        attachment.

        Then Claude is only guessing what a button without a name does. What really goes out is
        checked by the gatekeeper at the click and at Enter.
        """
        process = self.hands.front_target().process.lower()
        try:
            return (
                "senden" in kinds_in(what)
                and process in CHAT_APPS
                and not any(x.process == process for x in self._written)
                and hasattr(self.hands, "has_draft")
                and self.hands.has_draft() is False
            )
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False

    def _show_messages(self, messages: list[dict]) -> Answer:
        """Several messages of one task: all texts and recipients on one card.

        Nothing is sent here; when they are sent, _already_approved checks each one.
        """
        items = tuple(
            Item(" ".join(message["an"].split())[:60], text=message["text"].strip())
            for message in messages
        )
        if any(not item.name or not item.text for item in items) or len(set(items)) < len(items):
            raise WrongInput("Jede Nachricht braucht an und text, und keine steht zweimal da.")
        if sum(len(item.text) + 40 * item.text.count("\n") for item in items) > TEXTS_MAX:
            raise WrongInput(
                f"Alle Texte zusammen höchstens {TEXTS_MAX} Zeichen, eine neue Zeile zählt wie "
                f"40: Auf der Karte muss jeder ganz zu lesen sein. In zwei Karten aufteilen."
            )
        if has_payment_data("\n".join(item.text for item in items)):
            raise WrongInput(
                "Darin steht etwas, das nach einer Karten- oder Kontonummer aussieht. Das "
                "schreibt der Nutzer selbst."
            )
        self.collection_card("nachrichten", {}, collection := Collection("nachrichten", items), "")
        self._approved_messages = [*self._approved_messages, *collection.items]
        left_out = ", ".join(one_line(item.name, 40) for item in collection.taken_out)
        without = f" Nicht dabei, die schreiben Sie nicht: {left_out}." if left_out else ""
        approved = ", ".join(one_line(item.name, 40) for item in collection.items)
        return (
            f"Freigegeben: {approved}.{without} Schreiben und senden Sie jede jetzt genau so, "
            "Wort für Wort, ohne weitere `freigabe`.",
            False,
        )

    def _w_freigabe(
        self, aktion: str = "", ziel: str = "", inhalt: str = "", nachrichten: list | None = None
    ) -> Answer:
        if nachrichten:
            return self._show_messages(nachrichten)
        if not aktion.strip():
            raise WrongInput("freigabe braucht aktion, ziel und inhalt, oder nachrichten.")
        self._not_again(aktion, "karte")
        text, free_hand = f"{aktion} {ziel} {inhalt}", self._valid_free_hand()
        if self._nothing_there(f"{aktion} {ziel}"):
            self.log.write("freigabe_ohne_text")
            return (
                "Keine Karte: Im Chat, der vorn ist, steht weder Text noch Anhang, es gibt also "
                "nichts abzuschicken. Tun Sie den Handgriff direkt. Geht später ein Text hinaus, "
                "zeigt ihn das Programm dem Nutzer von selbst, "
                "mit dem ganzen Wortlaut."
            ), False
        if (
            self._is_free()
            and (
                free_hand is None
                or not free_hand.unclear
                and not kinds_in(text) & free_hand.except_for
            )
            and is_harmless_draft(text)
            or free_hand is not None
            and (
                is_tidying_draft(text, free_hand)
                or self._is_theirs()
                and card_exemptions.draft_needs_no_card(text, free_hand)
            )
        ):
            self.log.write("freigabe_unnoetig", laenge=len(inhalt))
            return (
                "Keine Karte nötig: Der Nutzer will, dass Sie es selbst tun. Führen Sie es gleich "
                "aus; wo es ein Ja braucht, fragt das Programm von selbst.",
                False,
            )
        easy = self._easy()
        covers = (
            (aktion, ziel, inhalt),
            lambda other: (
                "nein"
                if kinds_in(text) & other.except_for
                else "ja"
                if not other.unclear and (is_harmless_draft(text) or is_tidying_draft(text, other))
                else "fast"
            ),
        )
        options = self._card_options(
            not self._others_may_speak()
            and card_exemptions.draft_needs_no_card(text, free_hand or FreeHand())
        )
        with self._card_shown(covers), self._outside_time():
            yes = self.approval_card.ask(
                aktion, ziel, inhalt, **({"easy": True} if easy else {}) | options
            )
        self.hands.release()
        self._take_free_hand_from_card()
        wish = "" if yes else self._wish_text()
        if not yes and not wish:
            self._remember_no(aktion, "karte")
        self._approved_card = f"{aktion} {ziel} {inhalt}"
        # if exactly this text is in the field later, nobody asks again when it is sent
        self._approved_text = inhalt if yes and easy else ""
        self.raise_if_interrupted()
        return (
            "Freigegeben, nur für genau diese eine Aktion."
            if yes
            else wish or "Nicht freigegeben. Nicht ausführen.",
            False,
        )
