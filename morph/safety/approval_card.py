"""Show a draft and wait for the user's yes, spoken with the talk key held.

"Yes", "Okay" or "Do it" is enough, and then it goes ahead at once (`easy`). Where the user may not
be looking or somebody else can have a say ("always listen", long tasks, connected chats, helpers,
tasks noted for later, routines with one yes), it takes "send it" as before, and afterwards there
are some seconds left to cancel. What is said without the key never approves anything: so neither a
video nor Morph's own voice can set anything off. Stopping always works. With "Cards: only for what
matters", a spoken "yes" is enough at every card of the user's own task (`voice_counts`): the main
program checks that it surely comes from the user (core/card_rights.py) and then passes it in as if
they had held the key.

If a whole collection is on the card (collection_card.py), "Yes, except the PDFs" takes something
off: if that is clear, the new number is shown for a moment (EXCEPT_S, a "no" still stops it that
long), and the rest goes ahead. Otherwise it asks again, never with more than before.

The countdown does not wait for a yes: the card counts down for a moment, then the action is done if
nothing cancels it. When it is used and how long it counts is decided in tools/approval.py. What is
forbidden stays forbidden, the gatekeeper decides that first.
"""

from __future__ import annotations

import queue
import re
import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from ..common.texts import T, action_without_name, card_sentence
from ..language.understanding import (
    almost_yes,
    approval_word,
    brakes,
    is_easy_yes,
    is_question,
    is_unclear,
    norm,
    urges,
    wanted_change,
)
from .collection_card import CLICK
from .free_hand import MEANS_IT, FreeHand, do_it_yourself, yes_to_everything
from .gatekeeper import TERMINALS

if TYPE_CHECKING:
    from ..audio.other_sounds import SoundWatch
    from ..audio.voice import Voice
    from ..common.event_log import EventLog
    from ..overlay.stage import Stage
    from .collection_card import Collection

Card = tuple[str, str, str]  # action, target, content

# In these programs the content of the card is code: fixed width, so that l, I and 1 can be told
# apart
EDITORS = {
    "code.exe",
    "cursor.exe",
    "devenv.exe",
    "idea64.exe",
    "webstorm64.exe",
    "clion64.exe",
    "pycharm64.exe",
}
# Only there does the content of the card name the button or the key; otherwise it is the text of a
# message or a task
HAND_ACTION = re.compile(r"\b(?:klick|click|taste|key)\b", re.I)
# The countdown never runs out while somebody speaks: at most this long, then the card waits for a
# yes
TALK_MAX_S, TALK_TAIL_S = 6.0, 0.3
# If the user stopped the countdown with the key, a double tap only counts after this: whoever
# presses it several times in a hurry wants to stop, not to agree
PAUSE_S = 1.0
# highlighted in the hint of the card, together with the name of the talk key
KEY_WORDS = ("Escape", "Sprechtaste", "push-to-talk")


def fixed_width(action: str, target: str) -> bool:
    """The card shows commands and code in fixed width, everything else (mails, messages, forms) in
    normal type.
    """
    process = target.split(" · ")[0].strip().lower()
    return (
        process in TERMINALS
        or process in EDITORS
        or "terminal" in action_without_name(action).lower()
    )


class DoubleTap:
    """Tapping the talk key twice.

    Long presses (speaking) do not count, and none while the user is writing: the right Shift key
    also makes capital letters. others(): how often they have pressed another key so far.
    """

    def __init__(
        self,
        key: Callable[[], bool],
        short: float = 0.45,
        gap: float = 0.7,
        not_before: float = 0.0,
        others: Callable[[], int] = lambda: 0,
    ) -> None:
        self.key, self.short, self.gap, self.counts_from = (
            key,
            short,
            gap,
            time.monotonic() + not_before,
        )
        self.was_down = key()
        self.down_since: float | None = None
        self.taps: list[float] = []
        self.others, self.seen_others = others, others()

    def __call__(self) -> bool:
        pressed, now = self.key(), time.monotonic()
        if pressed and not self.was_down:
            self.down_since = now if now >= self.counts_from else None
        if not pressed and self.was_down and self.down_since is not None:
            short = now - self.down_since <= self.short
            self.taps = [tap for tap in self.taps if now - tap <= self.gap] + [now] if short else []
            self.down_since = None
        self.was_down = pressed
        # last: if the letter came in the same look as the Shift key, the key belongs to it
        if (count := self.others()) != self.seen_others:
            self.seen_others = count
            self.forget()
        return len(self.taps) >= 2

    def forget(self) -> None:
        self.down_since, self.taps = None, []


class ApprovalCard:
    # what the user wants to be different about the draft, word for word ("No, write Tuesday"); only
    # with the key or typed
    wish = ""
    # did they say "do it yourself" with the key? Then it also holds for the rest of the task
    do_it_yourself = False
    # did they say "yes to everything, just don't delete" with the key? That holds for the rest of
    # the task too
    free_hand: FreeHand | None = None
    # from the tools: ((action, target, content), (FreeHand) -> "ja", "nein" or "fast"). Does what
    # is on exactly this card belong to such a yes?
    covers_card: tuple[Card, Callable[[FreeHand], str]] | None = None
    # the question of this card if it names what will happen (commands_in_words.py)
    _question = ""
    # so many characters at the start of its content are plain words about the command below
    _in_words = 0
    # A card may wait until that of a chat is closed: this one does not answer that one
    _card_now: Card | None = None
    had_to_wait = False  # the countdown became a waiting card ("Wait a moment")
    _insisted = False  # they had already said yes, only somebody went on talking
    # is something running out by itself right now (countdown, time for second thoughts)? Then the
    # main program passes every sentence in here
    counting = False
    # from the main program (other_sounds.SoundWatch), only with [freigabe] ja_ohne_taste
    listener: SoundWatch | None = None
    wake_name: Callable[[], str] | None = (
        None  # from the main program: () -> "Morph", for the hint on the card
    )
    # from the main program: is the user writing in the input field right now (controls.py)? There
    # Escape means "never mind"
    is_typing = staticmethod(lambda: False)
    # is another question of Morph's open right now (everyday.is_asking)? Then a mere "yes" can be
    # meant for that one, and this card needs a clear word
    other_question: Callable[[], bool] = staticmethod(lambda: False)
    # from the main program: how often they have pressed a key that writes something
    other_keys = staticmethod(lambda: 0)
    # is there a card right now that "Morph, do it anyway" may approve? The main program decides
    # whether it counts
    works_without_key = False
    _without_key = False
    # an easy card: the talk key only pauses its countdown, whoever they are talking to
    _key_pauses = False
    # may something leave the PC with this card? Then it is not enough that a browser plays music
    # only by its title (other_sounds.py)
    leaves_the_pc = True
    # were they holding the talk key already before this card came? What they say with it is meant
    # for something else
    _old_press = False
    # is a spoken "yes" without the key and without Morph's name enough at this card ("Cards: only
    # for what matters")? The main program decides whether it counts
    voice_counts = False
    # from the main program: did the task come without Morph's name, so that at the card its name
    # with a clear word counts ("Morph, send it")?
    name_is_enough = staticmethod(lambda: False)
    # would this card not have come with "Cards: only for what matters"? Then it has a third button
    # "Don't ask any more"
    unimportant = False
    _easy = False  # is "Yes" enough at this card, and does it go ahead at once afterwards?
    # since when the card has been waiting or counting: a "send it" from before was meant for
    # another one
    since = -1e9
    right_away = False  # they clicked on "Don't ask any more" during the countdown (controls.py)
    # everything that is on this card together (collection_card.Collection); after "except the PDFs"
    # only the rest is in it
    collection: Collection | None = None
    # after "Yes, except the PDFs" they see for this long what is left before it goes ahead
    EXCEPT_S = 1.2
    # from the main program: why their yes has just not counted. It is then shown at the top of the
    # card's hint, silently: Morph's voice would interrupt their next attempt
    why = ""

    def __init__(
        self,
        stage: Stage,
        voice: Voice,
        sentences: queue.Queue,
        key_pressed: Callable[[], bool],
        stop: threading.Event,
        wait_s: int,
        second_thoughts_s: int,
        log: EventLog,
        key_name: str | Callable[[], str] | None = None,
        esc: Callable[[], bool] = lambda: False,
        countdown_s: float = 3,
        talking: Callable[[], bool] = lambda: False,
        echoes: Callable[[], bool] = lambda: False,
        deaf: Callable[[], bool] = lambda: False,
    ) -> None:
        """Connect the card with the stage, the voice and the ear.

        key_name: name of the talk key in sentences ("the right Shift key"), as text or as a call
        (then in the language that applies right now); without it: "die Sprechtaste" / "the
        push-to-talk key". talking(): is somebody speaking (Ear.talking)? echoes(): can Morph's own
        voice still be heard (Ear.echoes)? deaf(): does the microphone deliver nothing right now
        (Ear.deaf)?
        """
        self.talking, self.echoes, self.deaf, self._last_talk = talking, echoes, deaf, -1e9
        self.stage, self.voice, self.sentences, self.key, self.stop = (
            stage,
            voice,
            sentences,
            key_pressed,
            stop,
        )
        self._key_name, self.esc = key_name, esc
        self.wait_s, self.second_thoughts_s, self.log = wait_s, second_thoughts_s, log
        try:
            seconds = float(countdown_s)
        except (TypeError, ValueError):
            seconds = 3.0
        self.countdown_s = min(max(seconds, 1.0), 10.0) if seconds == seconds else 3.0
        # never two cards at once: a yes might be meant for the wrong one (chats ask from threads of
        # their own)
        self._one_at_a_time = threading.RLock()
        self.open = False
        self.reason = ""  # why the last card got no yes: "nein", "zeit" (nobody there) or "stopp"

    @property
    def key_name(self) -> str:
        name = self._key_name
        try:
            name = name() if callable(name) else name
        except Exception:  # noqa: BLE001 - whatever failed, the card needs a name
            name = None
        return name if isinstance(name, str) and name else T("karte.sprechtaste")

    def _clear(self) -> None:
        # before everything else: otherwise a sentence from just now would still count for the card
        # before and approve this one
        self.since = time.monotonic()
        # _excludes_this: "Yes to everything, just not that" is a no to this card and still holds
        # for the rest
        self.free_hand, self.right_away, self._excludes_this = None, False, False
        self.wish, self.do_it_yourself, self.had_to_wait, self._insisted, self._old_press = (
            "",
            False,
            False,
            False,
            False,
        )
        while True:  # an old "send it" or "no" must never count for the new card
            try:
                self.sentences.get_nowait()
            except queue.Empty:
                break

    def ask(
        self,
        action: str,
        target: str,
        content: str,
        easy: bool = False,
        without_key: bool | str = False,
        voice_counts: bool = False,
        unimportant: bool = False,
        collection: Collection | None = None,
        question: str = "",
        in_words: int = 0,
    ) -> bool:
        """Show a card and wait for the answer.

        easy: with the key held, "Yes", "Okay" or "Do it" is enough, and then it goes ahead at once.
        without_key: this card may also be approved by the wake word with a clear sentence
        ([freigabe] ja_ohne_taste); the main program checks whether that counts. "bleibt hier":
        surely nothing leaves the PC with it. voice_counts, unimportant, collection: see above.
        question: said aloud instead of the usual one, because it names what will happen.
        in_words: so many characters at the start of the content are plain words, no command.
        """
        with self._one_at_a_time:
            self._key_pauses = easy
            if self.other_question():  # then the card asks for the clear word from the beginning
                easy = voice_counts = False
            self.voice_counts, self.unimportant = voice_counts, unimportant
            self._easy, self._without_key, self.leaves_the_pc = (
                easy,
                bool(without_key),
                without_key != "bleibt hier",
            )
            self._card_now, self.collection = (action, target, content), collection
            self._question, self._in_words = question, in_words
            try:
                yes = self._ask_open(action, target, content)
            finally:
                self.collection, self._question, self._in_words = None, "", 0
            # the card is closed already: the new number is shown at the figure
            if (
                yes
                and collection is not None
                and collection.taken_out
                and collection.kind != "papierkorb"
            ):
                self.stage.send({"art": "sage", "text": collection.sentence()})
            return yes

    def _ask_open(self, action: str, target: str, content: str) -> bool:
        self._clear()
        self.open, self.reason = True, "nein"
        try:
            # after a stop no card flashes up any more, and Morph asks nothing
            yes = not self.stop.is_set() and self._ask(action, target, content)
            self.reason = "" if yes else "stopp" if self.stop.is_set() else self.reason
            # the card stays beside it and shows the progress; the rest comes from files.py
            if (
                yes
                and (collection := self.collection) is not None
                and collection.kind == "papierkorb"
            ):
                self.stage.send(
                    {
                        "art": "sammlung",
                        "tu": "los",
                        "id": collection.id,
                        "ids": collection.numbers(),
                    }
                )
            return yes
        finally:
            self.open = self.counting = self.voice_counts = self.unimportant = False
            self.stage.send({"art": "karte_weg"})

    def _ask(self, action: str, target: str, content: str, paused: bool = False) -> bool:
        """paused: the user has just stopped the countdown with the key and is probably talking
        already. Then Morph says nothing.
        """
        if not self._without_key or self.listener is None:
            return self._wait_for_yes(action, target, content, paused)
        with self.listener.meanwhile():
            self.works_without_key = True
            try:
                return self._wait_for_yes(action, target, content, paused)
            finally:
                self.works_without_key = False

    def _takes_out(self, text: str) -> str:
        """The user takes something off the collection.

        "los": clear, the rest counts as approved. "nochmal": the card asks again, smaller or the
        same. "nein", or "" (the sentence says nothing about it).
        """
        items_now = self.collection
        if items_now is None or (result := items_now.take_out(text)) is None:
            return ""
        how, rest = result
        self.log.write(
            "freigabe_ausser", wie=how, vorher=len(items_now.items), nachher=len(rest.items)
        )
        items_now.items, items_now.taken_out = rest.items, rest.taken_out
        return how

    def _wait_for_yes(self, action: str, target: str, content: str, paused: bool) -> bool:
        self.why = ""
        # the app then shows amber (app.state_from_line reads both languages)
        print(T("kon.karte", aktion=action), flush=True)
        short_key_name = self.key_name.removeprefix("die ")
        # otherwise it counts since the countdown began: the recording starts with the press that
        # stopped it, and their "yes" is meant for this card
        if not paused:
            self.since = time.monotonic()
        # action, target and content come as they are shown (tools and swarm translate their own
        # parts first, texts.card_texts); the content is often exactly the text that is typed and
        # therefore stays word for word
        sentence = card_sentence(action)
        hint_text = (
            "karte.angehalten"
            if paused
            else "karte.hinweis_stimme"
            if self.voice_counts
            else "karte.hinweis_leicht"
            if self._easy
            else "karte.hinweis"
        )
        name_hint = (
            " " + T("karte.hinweis_name", weck=self.wake_name())
            if self.works_without_key
            and self.wake_name is not None
            and not paused
            and not self.voice_counts
            else ""
        )
        if self.wake_name is not None and self.name_is_enough() is True:
            name_hint = " " + T("karte.hinweis_mit_namen", weck=self.wake_name())
        card = {
            "art": "karte",
            "rest": T("karte.rest"),
            "aktion": sentence,
            "ziel": target,
            "inhalt": content,
            "hinweis": (hint := T(hint_text, taste=short_key_name))[:1].upper()
            + hint[1:]
            + name_hint,
            "fest": fixed_width(action, target),
            **self._words_first(),
            "tasten": [short_key_name.removeprefix("the "), *KEY_WORDS],
            **({"unwichtig": True} if self.unimportant else {}),
            **self._extras(short_key_name),
        }
        self.stage.send(card)
        # never prompt "yes": Morph's own word could otherwise be at the start of the recording
        if not paused:
            how_to = T("karte.bereit_kurz", taste=short_key_name)
            self.voice.say(
                (self._question or card_sentence(action, spoken=True))
                if self._easy
                else f"{self._question} {how_to}"
                if self._question
                else T("karte.bereit", aktion=action, taste=short_key_name)
            )
        deadline = time.monotonic() + self.wait_s
        double_tap, esc_before = (
            DoubleTap(self.key, not_before=PAUSE_S if paused else 0.0, others=self.other_keys),
            self.esc(),
        )
        while time.monotonic() < deadline:
            if self.stop.is_set():
                return False
            if self.why:
                why, self.why = self.why, ""
                # highlighted like a key
                self.stage.send(
                    {
                        **card,
                        "hinweis": f"{why} {card['hinweis']}",
                        "tasten": [why.rstrip("."), *card["tasten"]],
                        "warum": why,
                    }
                )
            if self._old_press:
                self.since, self._old_press = time.monotonic(), self.key()
            esc, yes, is_typing = self.esc(), double_tap(), self.is_typing()
            if is_typing:
                double_tap.forget()
            if esc and not esc_before and not is_typing:
                self.do_it_yourself = False  # also a "do it yourself" from just now at this card
                self.log.write("freigabe_antwort", wort="nein", taste="escape")
                self.voice.say(T("karte.verworfen"))
                return False
            esc_before = esc
            if yes and not is_typing:
                self.log.write("freigabe_antwort", wort="ja", taste="doppeltipp")
                return self._after_yes(action, target, content)
            try:
                text, with_key, _ = self.sentences.get(timeout=0.03)
            except queue.Empty:
                continue
            description = action_without_name(action)
            # they clicked on an entry: off the list or back on it. The card stays open
            if self.collection is not None and self.collection.click(text):
                self.log.write("freigabe_ausser", wie="klick", nachher=len(self.collection.items))
                action, content = self.collection.action(), self.collection.content()
                card = {
                    **card,
                    "aktion": card_sentence(action),
                    "inhalt": content,
                    **self._extras(short_key_name),
                }
                self.stage.send(
                    {
                        "art": "sammlung",
                        "tu": "posten",
                        "id": self.collection.id,
                        "ids": self.collection.numbers(),
                    }
                )
                # what they began to say before was meant for the old list
                self.since, deadline = time.monotonic(), time.monotonic() + self.wait_s
                continue
            if excepted := self._takes_out(text) if with_key else "":
                if excepted == "nein":
                    self.log.write("freigabe_antwort", wort="nein", taste=with_key)
                    return False
                assert self.collection is not None  # something was taken off it
                smaller = self.collection.action() != action
                action, content = self.collection.action(), self.collection.content()
                if excepted == "los":
                    return self._second_thoughts(action, target, content, text)
                card = {
                    **card,
                    "aktion": card_sentence(action),
                    "inhalt": content,
                    **self._extras(short_key_name, text),
                }
                # what they said to the larger card does not count for the smaller one
                self._drop_old_yes()
                self.stage.send(card)
                self.voice.say(
                    T("sammel.nochmal", rest=self.collection.how_many())
                    if smaller
                    else T("sammel.unklar")
                )
                self.since, deadline = time.monotonic(), time.monotonic() + self.wait_s
                continue
            before, word = (
                self.free_hand,
                self._answer_word(
                    text,
                    with_key,
                    f"{description} {content}" if HAND_ACTION.search(description) else description,
                ),
            )
            self.log.write(
                "freigabe_antwort",
                wort=word or "anderes",
                taste=with_key,
                gehoert=text[:30] if len(text) <= 30 else "(lang)",
            )
            if word == "nein":
                self.do_it_yourself = False
                return False
            if word == "ja" and with_key:
                return self._after_yes(action, target, content)
            if word == "warte":  # they are still reading: the card stays, and the time starts again
                deadline = time.monotonic() + self.wait_s
            if word != "gespraech":
                suffix = "_leicht" if self._easy and word != "ja" else ""
                # "yes to everything", but it never covers this one: after that Morph only asks
                # about things like this
                if self.free_hand is not None and self.free_hand is not before:
                    self.voice.say(T("karte.eigenes_ja"))
                    continue
                self.voice.say(
                    T(
                        {
                            "ja": "karte.halten",
                            "warte": "karte.ich_warte",
                            "fast": f"karte.fast{suffix}",
                        }.get(word, f"karte.nicht_verstanden{suffix}"),
                        taste=self.key_name if word == "ja" else short_key_name,
                    )
                )
        self.reason = "zeit"
        self.voice.say(T("karte.verfallen"))
        return False

    def _answer_word(self, text: str, with_key: bool, card: str) -> str:
        """What the sentence means for the waiting card.

        "ja", "nein", "warte", "fast" (agreed, but did not say "send it"), "gespraech" (somebody is
        talking in the room, that is no answer) or "". Remembers a wish about the draft.
        """
        word = approval_word(text, card)
        # "Yes, except the PDFs" is like a yes: without the key it is not enough here
        if (
            not with_key
            and self.collection is not None
            and self.collection.take_out(text) is not None
        ):
            return "ja"
        # without the key only a short no counts: "No, I think that was yesterday" is meant for
        # somebody else
        if not with_key:
            # "Morph, yes": they learn that it takes the key
            return (
                "gespraech"
                if (word == "nein" and len(norm(text)) > 30) or (not word and brakes(text))
                else word or ("ja" if is_easy_yes(text) else "")
            )
        do_it_yourself_said, free_hand = do_it_yourself(text), yes_to_everything(text)
        # "Yes, do the damn thing, stop asking me": yes to exactly this card, even where "yes to
        # everything" is never enough, and no more questions for the rest of this task
        if do_it_yourself_said == "ja" and free_hand is not None:
            self.do_it_yourself = True
            # at the card of a chat or a helper there is no rest that belongs to the user
            if self._covers() is not None:
                self._remember(free_hand)
            return "ja"
        if free_hand is not None:
            if (covers := self._covers()) is None:  # the card of a chat, a helper or a plan
                self.do_it_yourself = self.do_it_yourself or do_it_yourself_said in MEANS_IT
                return "fast"
            self._remember(free_hand)
            if (word := covers(free_hand)) == "nein":
                self.wish, self._excludes_this = text.strip(), True
            return word
        self.do_it_yourself = self.do_it_yourself or do_it_yourself_said in MEANS_IT
        if word in ("ja", "warte"):
            return word
        # "No, you do it", "Can't you do that yourself?": it probably means yes, but it is not
        # certain. Discarding it would be the opposite
        if do_it_yourself_said in ("fast", "frag", "klingt"):
            return "fast"
        if (self._easy or self.voice_counts) and word != "nein" and self._mere_yes(text):
            return "ja"
        if word != "nein" and urges(text):  # "You do that", "I already said yes"
            return "fast"
        self.wish = wanted_change(text)
        if word == "nein" or self.wish or brakes(text):  # "Add kind regards": it is not this draft
            return "nein"
        return "fast" if almost_yes(text) else ""

    def _words_first(self) -> dict:
        """For the page: where the plain words end and the command begins."""
        return {"worte": self._in_words} if self._in_words else {}

    def _mere_yes(self, text: str) -> bool:
        """ "Yes" or "Okay", and it can only be meant for this card: a question of Morph's may have
        come up since the card opened.
        """
        return is_easy_yes(text) and not self.other_question()

    def _extras(self, key: str = "", heard: str = "") -> dict:
        """For a collection: what is on it, how one could say it, and what they have just said."""
        if (collection := self.collection) is None:
            return {}
        # the page puts in what belongs there
        example, places = collection.example() if key else "", {x: f"{{{x}}}" for x in "abc"}
        how_to_say = {
            "muster": T("sammel.sagen", **places)
            if self.voice_counts
            else (hint := T("sammel.sagen_taste", taste=key, **places))[:1].upper() + hint[1:],
            "bsp": example,
        }
        return {
            "sammlung": {
                **collection.data(),
                **({"sagen": how_to_say} if example else {}),
                **({"gehoert": " ".join(heard.split())[:200]} if heard else {}),
            }
        }

    def _remember(self, free_hand: FreeHand) -> None:
        self.free_hand = free_hand if self.free_hand is None else self.free_hand.also(free_hand)

    def _covers(self) -> Callable[[FreeHand], str] | None:
        return (
            self.covers_card[1]
            if self.covers_card is not None and self.covers_card[0] == self._card_now
            else None
        )

    def _said_no(self) -> bool:
        """During the time for second thoughts, did they say or type "no" or "wait", also in the
        middle of a sentence, or ask something ("Is that right?")?

        Also without the key, it only makes things safer. Every sentence that is already there
        counts: one from the TV may stand before their "no".
        """
        while True:
            try:
                text = self.sentences.get_nowait()[0]
            except queue.Empty:
                return False
            # "Yes. Except the PDFs."
            if (
                brakes(text)
                or is_question(text)
                or self.collection is not None
                and (text.startswith(CLICK) or self.collection.take_out(text) is not None)
            ):
                return True

    def _after_yes(self, action: str, target: str, content: str) -> bool:
        """Their yes at an easy card counts at once.

        Only what they said or pressed against it at that moment goes first.
        """
        if self.collection is not None and not self.collection.items:  # they took everything off
            self.voice.say(T("karte.verworfen"))
            return False
        if not self._easy:
            return self._second_thoughts(action, target, content)
        if self.stop.is_set() or self.esc() or self._said_no():
            return self._taken_back()
        return True

    def _taken_back(self) -> bool:
        """They said yes and took it back at once.

        Then what they allowed along with the yes ("do it yourself", "yes to everything") no longer
        counts either.
        """
        self.do_it_yourself, self.free_hand = False, None
        self.voice.say(T("karte.abgebrochen"))
        return False

    def _second_thoughts(self, action: str, target: str, content: str, heard: str = "") -> bool:
        """heard: "Yes, except the PDFs".

        Then it is shown for a moment what is left, even where a plain yes would count at once.
        """
        duration = (
            min(self.EXCEPT_S, self.second_thoughts_s)
            if heard and self._easy
            else self.second_thoughts_s
        )
        self.stage.send(
            {
                "art": "karte",
                "rest": T("karte.rest"),
                "aktion": T("karte.wird_ausgefuehrt", aktion=action),
                "ziel": target,
                "inhalt": content,
                "hinweis": T("karte.taste_bricht_ab"),
                "sekunden": duration,
                "fest": fixed_width(action, target),
                **self._words_first(),
                "tasten": [*KEY_WORDS],
                **self._extras(heard=heard),
            }
        )
        released, deadline = False, time.monotonic() + duration
        self._last_talk, self.counting = -1e9, True
        # never in the middle of their "stop"
        while time.monotonic() < deadline or (
            not self._insisted and (self._still_talking() or not self.sentences.empty())
        ):
            # they talk and talk: ask once more. Their second yes counts even if somebody goes on
            # speaking (TV)
            if time.monotonic() >= deadline + TALK_MAX_S:
                self._insisted = True
                return self._wait_after_all(action, target, content, False)
            self._still_talking()
            pressed = self.key()
            if self.stop.is_set() or self.esc() or (released and pressed) or self._said_no():
                return self._taken_back()
            released = released or not pressed
            time.sleep(0.03)
        return not self._said_no() or self._taken_back()  # what has just arrived

    # -- Countdown (when: tools/approval.py) ------------------------------------------------------
    def countdown(
        self,
        action: str,
        target: str,
        content: str,
        taken_over: Callable[[], bool] = lambda: False,
        seconds: float | None = None,
        easy: bool = False,
        without_key: bool | str = False,
        announcement: str = "",
        voice_counts: bool = False,
        unimportant: bool = False,
        in_words: int = 0,
    ) -> bool:
        """No waiting for a yes: the card says what is about to happen, with a bar running out, then
        True.

        Cancelled (False) by the emergency stop, Escape, or a spoken or typed "no", "discard" or
        "stop". If the user takes the mouse, and with every other sentence that does not mean "go
        on", it becomes a waiting card. The talk key, also if it is held already, cancels; with
        `easy` it only pauses: then what they say counts, "Yes" or "No, ...". Nothing is spoken
        meanwhile, and it only begins once Morph's own voice is silent: as long as it can be heard,
        a "no" without the key would be missed.

        seconds: only for this card (asked for by the user, and helpers of the swarm: 1 s), 1 to 10.
        announcement: a short sentence before it, who it goes to; it only counts after that.
        in_words: see ask.
        """
        with self._one_at_a_time:
            self._key_pauses = easy
            if self.other_question():  # then the card asks for the clear word from the beginning
                easy = voice_counts = False
            self.voice_counts, self.unimportant = voice_counts, unimportant
            self._easy, self._without_key, self.leaves_the_pc = (
                easy,
                bool(without_key),
                without_key != "bleibt hier",
            )
            self._card_now, self._in_words = (action, target, content), in_words
            try:
                return self._countdown_open(
                    action, target, content, taken_over, seconds, announcement
                )
            finally:
                self._in_words = 0

    def _countdown_open(
        self,
        action: str,
        target: str,
        content: str,
        taken_over: Callable[[], bool],
        seconds: float | None,
        announcement: str = "",
    ) -> bool:
        self._clear()
        self.open, self.reason = True, "nein"
        try:
            if self.stop.is_set():
                self.reason = "stopp"
                return False
            seconds_now = (
                self.countdown_s if seconds is None else min(max(float(seconds), 1.0), 10.0)
            )
            # already now: if they call "no" into the announcement, it is meant for it
            self.counting = True
            if announcement:
                self.voice.say(announcement)
            reason = self._wait_for_silence(taken_over)
            self._drop_old_yes()
            self.since, self._old_press = time.monotonic(), self.key()
            yes = self._countdown(action, target, content, taken_over, seconds_now, reason)
            # "Yes to everything", and then at the same card "No, stop" or Escape: they took it back
            if not yes and not self._excludes_this:
                self.do_it_yourself, self.free_hand = False, None
            self.reason = "" if yes else "stopp" if self.stop.is_set() else self.reason
            return yes
        finally:
            self.open = self.counting = self.voice_counts = self.unimportant = False
            self.stage.send({"art": "karte_weg"})

    def _wait_for_silence(self, taken_over: Callable[[], bool]) -> str:
        """Wait until Morph's own voice is done.

        It would miss a "no" over its own voice, so it only counts after that. If the user
        interferes meanwhile, it returns with what: if they only tapped, the key is up again right
        away.
        """
        while self._speaking_itself():
            if reason := self._interrupted(taken_over):
                return reason
            time.sleep(0.03)
        return ""

    def _drop_old_yes(self) -> None:
        """Until now the card was not to be seen: an "okay" from just now was not meant for it.

        Everything else stays, a "no" stops it.
        """
        rest = []
        while not self.sentences.empty():
            rest.append(self.sentences.get_nowait())
        for sentence in rest:
            if approval_word(sentence[0]) != "ja" and not is_easy_yes(sentence[0]):
                self.sentences.put(sentence)

    def _speaking_itself(self) -> bool:
        speaking = getattr(self.voice, "speaking", None)
        return bool(speaking is not None and speaking.is_set()) or self.echoes()

    def _still_talking(self) -> bool:
        """Is somebody talking, or has it only just arrived?

        The tail covers the way from the ear to here.
        """
        if self.talking():
            self._last_talk = time.monotonic()
        return time.monotonic() - self._last_talk < TALK_TAIL_S

    def _wait_after_all(self, action: str, target: str, content: str, with_key: bool | str) -> bool:
        """The countdown becomes a waiting card: now it takes their yes."""
        self.log.write("freigabe_antwort", wort="warte", taste=with_key)
        self.had_to_wait, self.counting = True, False
        return self._ask(action, target, content, paused=with_key == "sprechtaste")

    def _interrupted(self, taken_over: Callable[[], bool]) -> str:
        if self.stop.is_set():
            return "stopp"
        if self.esc():
            return "escape"
        if self.key():
            return "sprechtaste"
        if taken_over():
            return "maus"
        return ""

    def _countdown(
        self,
        action: str,
        target: str,
        content: str,
        taken_over: Callable[[], bool],
        seconds: float,
        already: str = "",
    ) -> bool:
        """already: what they interfered with during the announcement before (_wait_for_silence)."""
        # the app then shows amber
        print(T("kon.karte_countdown", s=f"{seconds:g}", aktion=action), flush=True)
        self.stage.send(
            {
                "art": "karte",
                "rest": T("karte.rest"),
                "aktion": card_sentence(action, soon=True),
                "ziel": target,
                "inhalt": content,
                "hinweis": T("karte.countdown_hinweis"),
                "sekunden": seconds,
                "fest": fixed_width(action, target),
                **self._words_first(),
                "tasten": [*KEY_WORDS],
                **({"unwichtig": True} if self.unimportant else {}),
            }
        )
        deadline, shown, self._last_talk = time.monotonic() + seconds, False, -1e9
        while True:
            # check first, then look at the clock: the last look counts
            reason = already or self._interrupted(taken_over)
            if reason == "sprechtaste" and self._key_pauses:
                return self._wait_after_all(action, target, content, reason)
            # no no and no stop: it does not go on counting but waits for their word. Nothing leaves
            # the PC by itself then
            if reason == "maus":
                return self._wait_after_all(action, target, content, reason)
            if reason:
                self.log.write("freigabe_antwort", wort="abgebrochen", taste=reason)
                if reason != "stopp":
                    self.voice.say(T("karte.abgebrochen"))
                return False
            # the microphone is gone or is being reopened: a "no" would never arrive. Or the display
            # is just restarting: nobody sees what is about to happen
            if self.deaf() or self.stage.card_is_missing():
                return self._wait_after_all(action, target, content, False)
            # an announcement in the middle of it (swarm): start over afterwards
            if self._speaking_itself():
                return self._countdown(
                    action, target, content, taken_over, seconds, self._wait_for_silence(taken_over)
                )
            if time.monotonic() >= deadline:
                if not self._still_talking() and self.sentences.empty():
                    break
                # they talk and talk: in doubt never by itself
                if time.monotonic() >= deadline + TALK_MAX_S:
                    return self._wait_after_all(action, target, content, False)
                if not shown:
                    shown = True
                    self.stage.send(
                        {
                            "art": "karte",
                            "rest": T("karte.rest"),
                            "aktion": card_sentence(action),
                            "ziel": target,
                            "inhalt": content,
                            "hinweis": T("karte.hoert_zu"),
                            "fest": fixed_width(action, target),
                            **self._words_first(),
                            "tasten": [*KEY_WORDS],
                        }
                    )
            else:
                self._still_talking()
            try:
                text, with_key, _ = self.sentences.get(timeout=0.03)
            except queue.Empty:
                continue
            # clicked on "Don't ask any more": they do not want to watch it run out as well
            if self.right_away and not brakes(text):
                self.log.write("freigabe_antwort", wort="ja", taste="klick")
                return True
            # "Yes" while it counts: what should it still wait for?
            if (
                with_key
                and self.voice_counts
                and (self._mere_yes(text) or approval_word(text) == "ja")
            ):
                if (
                    free_hand := yes_to_everything(text)
                ) is not None and self._covers() is not None:
                    self._remember(free_hand)
                self.log.write("freigabe_antwort", wort="ja", taste=True)
                return True
            # typed while it counts: it goes on counting, unless they excluded exactly this
            if (
                with_key
                and (covers := self._covers()) is not None
                and (free_hand := yes_to_everything(text)) is not None
            ):
                self._remember(free_hand)
                if covers(free_hand) != "nein":
                    continue
                self.wish, self._excludes_this = text.strip(), True
                self.log.write("freigabe_antwort", wort="abgebrochen", taste=True)
                self.voice.say(T("karte.abgebrochen"))
                return False
            # not by itself any more: now it takes their yes, as with every waiting card
            if approval_word(text) == "warte":
                return self._wait_after_all(action, target, content, with_key)
            # cancelling also counts without the key and in the middle of a sentence ("No, write
            # Tuesday"): it only makes things safer
            if brakes(text):
                self.wish = wanted_change(text) if with_key else ""
                self.log.write(
                    "freigabe_antwort",
                    wort="abgebrochen",
                    taste=with_key,
                    gehoert=text[:30] if len(text) <= 30 else "(lang)",
                )
                self.voice.say(T("karte.abgebrochen"))
                return False
            if is_unclear(text):
                return self._wait_after_all(action, target, content, with_key)
        self.log.write("freigabe_antwort", wort="countdown", taste="")
        return True
