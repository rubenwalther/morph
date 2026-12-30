"""Who is speaking, and whether that is enough to answer an approval card."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from ..common import configuration
from ..common.texts import T
from .console import say

if TYPE_CHECKING:
    from ..safety.routine_permission import Permission


class CardRights:
    """Decides whether a sentence counts like the talk key, and when a card has to wait."""

    def connect_cards(self) -> None:
        """What the tools have to know about the task and the user before they show a card or leave
        it out.
        """
        policy = self.tools.card_policy
        policy.from_chat = lambda: self.chat.task_from_chat
        policy.others_may_speak = self.others_may_speak
        policy.may_look_away = self.strict
        policy.with_talk_key = lambda: self._task_with_key is True
        policy.without_name = lambda: self._task_overheard
        # a card instead of a countdown: with "always listen", and after the wake word
        # (countdown_nur_mit_taste)
        policy.always_wait = self.only_card
        policy.only_important = self.only_important
        policy.explains = lambda: configuration.explains_cards(self.config)
        policy.spoken_yes_counts = lambda: (
            self.only_important() and not self.maybe_overheard() and not self.chat.needs_cards()
        )
        self.approval_card.name_is_enough = lambda: (
            self._task_overheard and not self.always_listens() and not self.chat.needs_cards()
        )

    def set_cards(self, how: str) -> str:
        """Fixed command "Cards only for what matters" / "Cards always"; remembered in [freigabe]
        karten, holds at once.

        Also in the menu, in the settings and on the card itself ("Don't ask any more").
        """
        self.config.values.setdefault("freigabe", {})["karten"] = how
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "freigabe", "karten", how
        ):
            say(T("kon.tabelle_fehlt", tabelle="freigabe"))
        self.log.write("einstellung", art="karten", wert=how)
        self.set_up_voice_approval()
        return T("karten.wichtig" if self.only_important() else "karten.immer")

    def explain_cards(self, on: bool) -> str:
        """Fixed command "Cards with explanation" / "Cards without explanation"; remembered in
        [freigabe] erklaeren, holds from the next card on.
        """
        self.config.values.setdefault("freigabe", {})["erklaeren"] = on
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "freigabe", "erklaeren", on
        ):
            say(T("kon.tabelle_fehlt", tabelle="freigabe"))
        self.log.write("einstellung", art="karten_erklaeren", wert=on)
        return T("karten.erklaert" if on else "karten.knapp")

    def stop_asking(self) -> None:
        """The user clicked "Don't ask any more" on an unimportant card (controls.py: only a real
        click, never one by Morph).

        So they are sitting in front of it: the running task counts as theirs.
        """
        self._task_with_key = self._task_with_key or not self.others_may_speak()
        self._last_seen = time.monotonic()
        self.bubble(self.set_cards("wichtig"))

    def _only_card_without_key(self) -> bool:
        """Is [freigabe] countdown_nur_mit_taste on (default), and did the running task come without
        the talk key and not typed?

        Then it came through the wake word, which a video can say too.
        """
        # noted and carried out only now: perhaps the user is no longer watching
        if self.everyday.was_noted and not self._their_own_words():
            return True
        return (
            configuration.countdown_needs_key(self.config)
            and getattr(self, "_task_with_key", False) is not True
        )

    def strict(self) -> bool:
        """Is the user perhaps not watching, or can somebody else join in? For Approval._easy.

        Then every card stays as it always was: "send it" instead of "yes", and after that the time
        to think. That is so for long tasks and persistent mode, routines with one yes, "always
        listen", noted sentences and chats.
        """
        long_task = getattr(self, "long_task", None)
        # selbst: an ordinary task that took longer. As long as the user is watching, that changes
        # nothing
        return (
            bool(
                long_task is not None
                and (long_task.is_running or long_task.is_ordinary and not self._is_present())
            )
            or self.others_may_speak()
        )

    def others_may_speak(self) -> bool:
        """The same without the long tasks: only the user begins those, with the key or typed, and
        the commands they named in them count there too.
        """
        return bool(
            self.maybe_overheard()
            or self.everyday.was_noted
            and not self._their_own_words()
            or self.chat.needs_cards()
            or self.routine_permission() is not None
        )

    def routine_permission(self) -> Permission | None:
        """The yes to the routine that is running right now, if there is one."""
        tools = getattr(self, "tools", None)
        return None if tools is None else tools.task.permission

    # -- who is speaking? ("Cards: only for what matters", card_exemptions.py) --------------------
    def only_important(self) -> bool:
        """Is [freigabe] karten = "wichtig": cards only for what matters?

        What that is stands in card_exemptions.py.
        """
        return configuration.card_mode(self.config) == "wichtig"

    def _their_own_words(self) -> bool:
        """Did the running task surely come from the user, and do they only want to be asked for
        what matters?

        That also counts if the task was noted and its turn comes only now.
        """
        return self.only_important() and getattr(self, "_task_with_key", False) is True

    def like_key(self, text: str, own: bool) -> bool:
        """Does this sentence, said without the key, count like one with the key all the same?

        This is the one place for it; from it follow tasks, "do it yourself", "yes to everything",
        commands in the terminal, a folder and the answer at a card. It needs: "Cards: only for what
        matters"; Morph's name before it or the conversation right after it (_still_awake); and that
        it surely was the user (_surely_the_user). Never with "always listen" and never while a chat
        is connected. Otherwise the sentence counts as before. What needs the real key even so
        stands in understanding.only_real_key.

        Such a sentence is passed on with the value LIKE_KEY instead of True: where the real key is
        needed, it says "is True".
        """
        from ..language.understanding import without_wake_word

        self._why_not_like_key = ("", "")
        if (
            not self.only_important()
            or self.always_listens()
            or self._sentence_overheard
            or self.chat.needs_cards()
        ):
            return False
        rest = without_wake_word(text, self.config["ohr"]["weckwoerter"])
        if not (rest or rest is None and self._counts_without_name(text)):
            return False
        # it only still listens because they have just built together (building_together.py): that
        # never gives a right
        if (
            rest is None
            and (building := self.tools.features.building_together) is not None
            and building.afterwards
        ):
            return False
        reason, program = self._why_not_like_key = (
            self._surely_the_user(rest or text, own)
            if rest or not (call := self._in_a_call())[0]
            else call
        )
        self.log.write(
            "wie_taste",
            gilt=not reason,
            **({"grund": reason, "programm": program} if reason else {}),
        )
        return not reason

    def _surely_the_user(self, sentence: str, own: bool) -> tuple[str, str]:
        """("", "") means: this sentence surely came from the user, neither from Morph's own voice
        nor from a video, a call or a game.

        Otherwise the reason ("stimme", "ton", "unbekannt") and the program. What only sounds in the
        headset with the microphone is not heard by the microphone (other_sounds.py). If something
        cannot be found out, it says "unbekannt", never "probably them".
        """
        since, listener = (
            getattr(self.ear, "began_at", {}).get(getattr(self, "_sentence_number", None)),
            getattr(self.approval_card, "listener", None),
        )
        if since is None or listener is None:
            return "unbekannt", ""
        if self._could_be_its_own_voice(sentence, since, own):
            return "stimme", ""
        sound, program = listener.in_the_room(since)
        return (
            ("", "")
            if sound in ("still", "musik")
            else ("ton" if sound in ("ton", "titel") else "unbekannt", program)
        )

    def _in_a_call(self) -> tuple[str, str]:
        """Is the user in a call or a meeting? ("anruf", the program), otherwise ("", "");
        ("unbekannt", "") if that cannot be found out.

        With a headset nothing of it can be heard in the room, and yet a plain "yes" is then rather
        meant for the other person: it needs Morph's name.
        """
        from ..audio.other_sounds import meeting

        listener: Any = getattr(self.approval_card, "listener", None)
        try:
            if who := listener.call_app() if hasattr(listener, "call_app") else "":
                return "anruf", who
            return next(
                (
                    ("anruf", window.process)
                    for window in self.hands.all_windows()
                    if meeting(window.process, window.title) == "raum"
                ),
                ("", ""),
            )
        except Exception as error:  # noqa: BLE001
            self.log.write("fehler", name="im_gespraech", grund=repr(error)[:200])
            return "unbekannt", ""

    def _answer_without_key(self, text: str, own: bool) -> str | None:
        """Answer a card without the key: the sentence, if it counts as though the user had held it.

        For "Cards: only for what matters" or after a task without Morph's name (free_talk.py). "":
        it was meant as a yes but does not count, and the card says silently why. None: no such
        sentence, then everything goes on as before.

        A "yes" and a correction ("No, write Tuesday instead of Monday") do not need Morph's name
        either (approval_card.voice_counts), everything else does. That also holds where text goes
        to others: the card stays there, only the key is not needed. If music is playing in the
        room, the yes needs the name too: almost every song sings "Yeah", "Okay" and "Do it". The
        same while they are on the phone.
        """
        from ..language.understanding import approval_word, corrects, is_easy_yes, without_wake_word
        from ..safety.free_hand import yes_to_everything

        card, number = self.approval_card, getattr(self, "_sentence_number", None)
        # after a task without Morph's name it holds with every setting for cards
        if (
            not (self.only_important() or self._task_overheard)
            or self.always_listens()
            or self.chat.needs_cards()
            or (since := getattr(self.ear, "began_at", {}).get(number)) is None
        ):
            return None
        rest = without_wake_word(text, self.config["ohr"]["weckwoerter"])
        sentence = text if rest is None else rest
        # also "Yes, except the PDFs"
        yes = bool(sentence) and (
            is_easy_yes(sentence)
            or approval_word(sentence) == "ja"
            or yes_to_everything(sentence) is not None
            or getattr(card, "collection", None) is not None
            and card.collection.take_out(sentence) is not None
        )
        # the task came without Morph's name, perhaps from the television: then a plain "yes" is
        # never enough
        if yes and self._task_overheard and rest is None:
            self.log.write("ja_ohne_taste", gilt=False, ja=True, grund="ohne Namen")
            card.why = T("karte.nur_mit_namen", weck=self.wake_name())
            return ""
        # a correction never approves anything: the changed draft comes again
        if not sentence or not (
            getattr(card, "voice_counts", False) or self._task_overheard
            if yes
            else rest is not None or getattr(card, "voice_counts", False) and corrects(sentence)
        ):
            return None
        early = since < getattr(card, "since", 1e9)
        reason, program = ("zu früh", "") if early else self._surely_the_user(sentence, own)
        if (
            not reason
            and rest is None
            and (sound := card.listener.in_the_room(since))[0] == "musik"
        ):
            reason, program = "musik", sound[1]
        if not reason and rest is None and yes:
            reason, program = self._in_a_call()
        self.log.write(
            "ja_ohne_taste",
            gilt=not reason,
            ja=yes,
            **({"grund": reason, "programm": program} if reason else {}),
        )
        if not reason:
            if self.voice.speaking.is_set():
                # they have answered: they need not hear the question of the card to its end
                self.fall_silent()
            return sentence
        if not yes:  # a no without the key halts it anyway
            return None
        card.why = (
            T("karte.zu_frueh")
            if early
            else T("karte.zugleich")
            if reason == "stimme"
            else T("karten.anruf", programm=program.removesuffix(".exe").capitalize())
            if reason == "anruf"
            else T("karten.musik", programm=program.removesuffix(".exe").capitalize())
            if reason == "musik"
            else T(
                "karten.ton",
                programm=program.removesuffix(".exe").capitalize(),
                taste=card.key_name,
            )
            if reason == "ton"
            else T("karten.ton_unklar", taste=card.key_name)
        )
        return ""

    def _microphone_name(self) -> str:
        """The name under which the recording runs; by it other_sounds.py finds the device."""
        return self.ear.device_name() if self.ear is not None else ""

    def from_the_user(self) -> bool:
        """Does the running task come from the user themselves?

        Not where a connected chat joins in, and in mode "always listen" only with the key:
        otherwise the television may have said it. What was noted and their own routines are theirs.
        For files (files.py), where everything can be taken back.
        """
        return not self.chat.needs_cards() and (
            not self.maybe_overheard() or self._task_with_key is True
        )

    def may_go_without_key(self) -> bool:
        """May it go without the key? For Approval._may_go_without_key.

        Never in a long task, a connected chat, a routine with one yes and never for what was noted.
        "Always listen" does not matter, because the wake word is needed there too.
        """
        long_task = getattr(self, "long_task", None)
        return not (
            long_task is not None
            and long_task.is_running
            or self.everyday.was_noted
            or self.chat.needs_cards()
        )

    def _yes_with_name(self, text: str, own: bool) -> bool | None:
        """Take "Morph, do it anyway" to a waiting card, without the talk key.

        True: it counts. None: it was meant like that but does not count; Morph shows or says why
        and what helps. False: no such sentence, or a card that always needs the key. It must have
        been said while exactly this card was there, never by its own voice and never while
        something is running on the PC that could have said it.
        """
        from ..language.understanding import (
            approval_word,
            brakes,
            from_wake_word,
            is_yes_with_name,
            without_wake_word,
        )

        card, wake_words = self.approval_card, self.config["ohr"]["weckwoerter"]
        rest, since = (
            without_wake_word(text, wake_words),
            getattr(self.ear, "began_at", {}).get(getattr(self, "_sentence_number", None)),
        )
        if (
            rest is None
            and own
            and since is not None
            and not (brakes(text) or approval_word(text))
            and from_wake_word(text, wake_words) is not None
            and not self._could_be_its_own_voice("", since, True)
        ):
            # without a headset: both voices are in the same sentence, and it is not certain what
            # was wanted
            card.why = T("karte.zugleich")
            return None
        if (
            since is None
            or rest is None
            or not is_yes_with_name(rest)
            or getattr(card, "works_without_key", False) is not True
        ):
            return False
        early, own_voice = (
            since < getattr(card, "since", 1e9),
            self._could_be_its_own_voice(rest, since, own),
        )
        if self.voice.speaking.is_set():
            # they have answered: they need not hear the question of the card to its end
            self.fall_silent()
        if early or own_voice:
            self.log.write(
                "ja_ohne_taste",
                gilt=False,
                grund="begann vor der Karte" if early else "vielleicht die eigene Stimme",
                eigen=own,
            )
            card.why = T("karte.zu_frueh" if early else "karte.zugleich")
            return None
        sound, program = card.listener.since(since)
        self.log.write(
            "ja_ohne_taste",
            ton=sound,
            programm=program,
            fehler=getattr(card.listener, "error", ""),
        )
        # music only by its title: the page could claim that itself
        if (
            sound in ("still", "musik")
            or sound == "titel"
            and not getattr(card, "leaves_the_pc", True)
        ):
            return True
        key = card.key_name
        name = program.removesuffix(".exe").capitalize()
        card.why = (
            T("karte.ton", programm=name, taste=key)
            if sound in ("ton", "titel")
            else T("karte.ton_unklar", taste=key)
        )
        self.voice.say(card.why)
        return None

    def _could_be_its_own_voice(self, rest: str, since: float, own: bool) -> bool:
        """Could this yes (empty: its name) come out of Morph's own loudspeaker?

        That it was speaking meanwhile does not mean so yet: whoever answers into the question of
        the card always meets its voice. What counts is what it said meanwhile. If that is not
        known, it may have been itself.
        """
        from ..audio.hearing import ECHO_S
        from ..audio.voice import could_be_own_voice

        if not (own or self.ear.echoes() or self.voice.speaking.is_set()):
            return False
        words_since = getattr(self.voice, "words_since", None)
        said: Any = words_since(since - ECHO_S - 0.3) if callable(words_since) else None
        only_in_headset = getattr(
            getattr(self.approval_card, "listener", None), "only_in_headset", None
        )
        # its sound only comes out of the headset that holds the microphone; word for word the same
        # never counts all the same
        if only_in_headset is not None and only_in_headset(since) is True:
            return bool(said) and could_be_own_voice(rest, said, self.config["ohr"]["weckwoerter"])
        return (
            said is None
            or own
            and not said
            or could_be_own_voice(rest, said, self.config["ohr"]["weckwoerter"])
        )

    def only_card(self) -> bool:
        """Must a card wait instead of a countdown? For Approval.countdown_holds.

        Always in mode "always listen" (a sentence that was overheard must never send or delete
        after 3 s without a yes), otherwise by _only_card_without_key.
        """
        long_task = getattr(self, "long_task", None)
        # the user is not there: never without their yes
        long = (
            long_task is not None
            and long_task.is_at_it
            and not (
                (long_task.is_persistent or long_task.is_ordinary)
                and self._is_present()
                and not long_task.progress.refused
            )
        )
        # also for its helpers: what the yes does not cover waits
        with_yes = self.routine_permission() is not None
        # perhaps they said it hours ago: are they still there?
        after_waiting = self._after_waiting and not self._is_present()
        return (
            after_waiting
            or long
            or with_yes
            or self.maybe_overheard()
            or self._only_card_without_key()
            or self.chat.needs_cards()
        )
