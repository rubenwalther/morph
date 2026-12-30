"""What gets in the way between tasks: sentences that got lost during the work, a "ja" that nobody
took, questions about Morph itself.

- If the user speaks while a task is running, the sentence is noted and carried out afterwards. They
  may no longer be watching by then, so there is never a countdown for it, always the card that
  waits (only_card). "Stopp" and the mouse clear what is noted.
- If a sentence is not enough to do something right away, Morph asks briefly: "Soll ich?" (offer).
  An ordinary "Ja" is enough. Where it certainly has to come from the user, there is also a card
  with Yes and No to click (_show_buttons): it never demands a particular sentence or the key. A
  "ja" without the key never gives a task the rights of the key.
- After asking back it briefly listens for the answer without its name. What comes there without the
  key has the same rights as after its name.

A thread of its own only for catching up. morph: the main program (__main__.Dirigent).
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from typing import Any

from ..audio import language_choice, unanswered_calls, voices
from ..audio.misheard import meant
from ..audio.voice import wants_to_hear
from ..brain import effort, own_manual
from ..common import configuration, naming, texts
from ..common.texts import T
from ..desktop import phone_calls
from ..graphics import motion
from ..language import mouse_talk, quick_actions
from ..language.help_topics import OFFERED_COMMANDS, only_wants_to_know
from ..language.understanding import (
    I_MEANT,
    Command,
    changes_setting,
    do_not_send,
    is_clear_yes,
    is_rather_not,
    is_to_wait,
    is_yes_to_offer,
    is_yes_without_key,
    means_stop,
    no_to_offer,
    norm,
    only_acknowledges,
    only_real_key,
    only_wants_to_stop,
    only_with_key,
    switches,
    understand,
    without_wake_word,
    without_wake_words,
)
from ..safety.card_exemptions import OVERHEARD, wants_to_be_asked
from ..safety.free_hand import FreeHand, do_it_yourself, means_it, stop_asking, yes_to_everything
from .habits import interjection_kind

MAX_NOTED = 5
STALE_S = 600  # for this long after the sentence it still carries it out; later it asks first
# only "Stopp, nimm die andere" starts so fast that the sentence still counts as just said;
# everything else that was noted: never a countdown
JUST_SAID_S = 3
OFFER_S = 60
NO_QUESTION = ("", -1e9)  # Morph._open_question
# the answer may begin this much earlier: the ear counts the lead-in before it as well
LEAD_IN_S = 1.5
# no echo of its voice lasts this long: what can still be heard then comes from the user
ECHO_S = 0.6
# and for this long a clear yes or no to its offer if it listens freely (is_clear_answer)
CLEAR_S = 20
QUESTION_S = 12  # after asking back: for this long a sentence without its name counts as the answer
FRESH_S = 600  # for this long Claude still knows what it was about (brain: history)
ANSWERED_HERE = frozenset(
    {
        "hilfe",
        "stand",
        "warum",
        "langsam",
        "version",
        "dank",
        "still",
        "lassen",
        "dran",
        "stimme",
        "grund",
        "hier",
        "knapp",
        "eigene",
        "bleib",
        "abseits",
    }
)
# At once while a task is running: only shows something, or makes it safer. Everything else is noted
AT_ONCE = ANSWERED_HERE | {
    "kosten",
    "kontingent",
    "speicher",
    "wischen",
    "videomodus",
    "denken",
    "aussehen",
    "groesse",
    "schlaf",
}
ALSO_AT_ONCE = frozenset(
    {
        ("zettel", "an"),
        ("zettel", "aus"),
        ("zettel", "griff"),
        ("persistent", "aus"),
        ("ohr", "morph"),
        ("ohr", "taste"),
        ("zahlwoerter", "an"),
        ("karten", "immer"),
        ("karten", "wichtig"),
        ("karten", "erklaert"),
        ("karten", "knapp"),
        ("chat", "aus"),
        ("chat", "stand"),
        # quick_actions.applies only lets them through while it is merely talking
        *(("sofort", x) for x in quick_actions.ALONGSIDE),
    }
)
# in the middle of the work, without having asked anything
MERE_YES = frozenset({"ja", "ja ja", "jo", "jep", "ja klar", "ja genau", "yes", "yeah", "yep"})
HOLD_ON_S = 45  # "Warte mal" to its question: for this long it still counts then
# there "Mikrofon aus" means the one of the meeting
MEETINGS = ("zoom", "teams", "webex", "google meet", "meet -")


# This is how a question at the end sounds, not one in the middle of a task ("Nach Art oder nach
# Datum?")
_ANYTHING_ELSE = re.compile(
    r"\b(?:sonst|noch (?:etwas|was|mehr)|weiteres|als nächstes|anything|something else|what else|"
    r"else|next)\b"
)
# this is how an answer begins ("Nach Grösse", "In den Ordner Uni"), not a task
_WHERE_TO = frozenset("nach in ins im auf unter zu zum zur by into to on under per".split())
_ANSWER_WORDS = frozenset(
    """
        ja nein jo klar genau gut ok okay gern gerne bitte lieber eher also dann nur und oder beides
        beide beiden alle alles egal mach machen tu es das die der den dem so erste ersten zweite
        zweiten dritte dritten letzte letzten eins zwei drei a b c yes no yeah sure please both all
        either just only and or do it that this go ahead the first second third last one two three
        """.split()
)


def _is_question(text: str) -> bool:
    return text.rstrip(' "»”)').endswith("?")


class Everyday:
    def __init__(self, morph: Any) -> None:
        self.morph = morph
        # (when, sentence, with key, only said after a stop, confirmed)
        self.noted: list[tuple[float, str, bool, bool, bool]] = []
        # (when, what it then does, the sentence as it was heard, only_with_key() of it)
        self.offer: tuple[float, str, str, str] | None = None
        self.question_until = 0.0
        self.was_noted = False  # the running task had been noted: never a countdown
        self.last_outcome, self.since = "fertig", time.monotonic()
        # _only_yes: it waits for a yes or no, for nothing else
        self._question_coming = self._catches_up = self._only_yes = False
        # since this question another sentence has been said already: people are talking in the
        # room, or a video is running
        self._is_noisy = False
        # this sentence was not a misheard command if they say it again right away
        self._literal = ("", -1e9)
        # the sentence that is coming through once more got a spoken yes: it may change settings but
        # never has the rights of the key
        self.approved = False
        self.direct = False
        # a sentence that was already meant for it comes through once more: never to a Claude chat
        # that is listening
        self.is_replaying = False
        # while something noted is starting: how many emergency stops there had been before
        self._stops_before: int | None = None
        self._thread: threading.Thread | None = None
        # what the user said during the running task and Claude does not know yet
        self._additions: list[str] = []
        self._hurry = False  # "Schneller!", and Claude does not know it yet
        # "Denk mehr nach" in the middle of the task, and Claude does not know it yet
        self._more_care = False
        self._stay = False  # "Bleib dran", and Claude does not know it yet
        # "Mach selber" in the middle of the task, and Claude does not know it yet
        self._by_itself = False
        self._free_hand: FreeHand | None = (
            None  # likewise "Ja zu allem, nur nichts löschen" (free_hand.FreeHand)
        )
        self._offer_question = ""  # how it put the offer into words
        # the question for which Yes and No are there to click: (what it then does, until when, does
        # it belong to the offer?, the task at whose end it asks)
        self._buttons: tuple | None = None
        # it has just asked something while it goes on working (ask_on_the_side): the next sentence
        # is probably the answer
        self._side_question = False
        # _own_lock: only where the main program has none of its own (tests)
        self._lock, self._own_lock = threading.Lock(), threading.Lock()
        # showing the card of a question and taking it away never overlap: otherwise the one that
        # takes it away thinks a real card is up, and this one stays for ever
        self._buttons_lock = threading.RLock()

    @property
    def _building(self) -> Any:
        """Building together (building_together.py); None if the experiment is off."""
        tools = getattr(self.morph, "tools", None)
        return None if tools is None else tools.features.building_together

    # -- one sentence -----------------------------------------------------------------------------
    def takes(self, command: Command, text: str, with_key: bool, direct: bool) -> bool:
        """From the main program, before everything else: True if the sentence is dealt with here.

        with_key is card_exemptions.LIKE_KEY if it was said without the key and counts like that all
        the same (Morph.like_key), and card_exemptions.OVERHEARD if its name was not said either
        (free_talk.py).
        """
        try:
            return self._takes(command, text, with_key, direct)
        finally:
            self.check_buttons()

    def _takes(self, command: Command, text: str, with_key: bool, direct: bool) -> bool:
        # the answer to "Wie soll ich heissen?"
        if (
            introduction := getattr(self.morph, "_introduction", None)
        ) is not None and introduction.takes(
            command, text, with_key is True, direct, with_key is OVERHEARD
        ):
            return True
        # "Die zweite", after it has played other voices
        if with_key is not OVERHEARD and voices.choice_of(self.morph).takes(text, with_key):
            return True
        # right after "Geh weg": "Nein, auf den anderen"
        if (
            (with_key or direct or getattr(self.morph, "_with_wake_name", False))
            and (tools := getattr(self.morph, "tools", None)) is not None
            and hasattr(tools, "away_sentence")
            and not self.morph.is_busy()
            and (
                where := tools.away_sentence(
                    norm(without_wake_word(text, self.morph.config["ohr"]["weckwoerter"]) or text)
                )
            )
        ):
            self.morph.go(where)
            return True
        self.direct = direct  # for an answer that is neither yes nor no (FollowUp.hear)
        # "Warum?" after "Der Arbeitsspeicher Ihres PCs ist fast voll"
        if direct and self.morph._asked_about_memory(text):
            return True
        # what counts is when they began to answer
        morph, is_open, was_asked = (
            self.morph,
            self.expects_answer(),
            self.morph.began() < self.question_until,
        )
        # also while its question can still be heard
        waits = is_open or was_asked or self._question_coming
        offer, self.offer, until, self.question_until, self._question_coming = (
            self.offer,
            None,
            self.question_until,
            0.0,
            False,
        )
        only_yes, self._only_yes, is_noisy, self._is_noisy = (
            self._only_yes and was_asked,
            False,
            self._is_noisy,
            False,
        )
        answer, self._side_question = self._side_question and was_asked, False
        # certainly said to it; otherwise it is only listening because it has just asked something
        by_name = with_key or getattr(morph, "_with_wake_name", False)
        if command.kind in ("stopp", "tafel", "raum", "farbe") or morph.copies_on_the_side(command):
            return False
        # an answer that is neither yes nor no (no_modes.FollowUp)
        if (
            offer is not None
            and time.monotonic() - offer[0] < OFFER_S
            and (on_answer := getattr(offer[1], "on_answer", None))
            and on_answer(command, text, with_key)
        ):
            morph._open_question = NO_QUESTION
            return True
        # "Ja, mach weiter" to "Weiter?"
        if (
            offer is not None
            and offer[1] == "weiter"
            and morph.tools.explaining
            and re.fullmatch(r"(?:\w+ ){0,3}(?:weiter|go on|continue)(?: \w+){0,2}", norm(text))
        ):
            morph.tools.go_on()
            return True
        if offer is not None and self._yes_to(offer, text):
            is_clear = (
                by_name
                or is_yes_without_key(text, is_noisy)
                or not is_noisy
                and self._switched(offer, text) == "an"
            )
            # direct: in the mode "immer" every "Ja" from the room would otherwise still count later
            # on
            if is_clear and (
                with_key is True
                or with_key
                and not self._needs_real_key(offer[1])
                or direct
                and offer[3] != "immer"
                or with_key is OVERHEARD
                and offer[3] == ""
            ):
                # it was meant after all: next time it counts as misheard again
                self._literal = ("", -1e9)
                self._accept(offer[1], with_key, not with_key and offer[3] == "einstellung")
                return True
            self.offer = offer
            if is_clear:  # a clear yes that is not enough here: the button for it is there
                morph.reply(T("angebot.klick"))
                self._show_buttons(offer[1], self._offer_question)
                return True
            if only_yes:
                self._keep_waiting(offer, until, is_noisy)
            if direct:
                self._show_buttons(offer[1], f"{T('angebot.mich')} {self._offer_question}".strip())
            morph.log.write("ignoriert", grund="kein deutliches Ja, ohne Taste und Weckwort")
            return True
        if self._no_to(
            offer,
            text,
            only_yes and not is_noisy and not by_name,
            with_key,
            direct,
            is_noisy and not by_name,
        ):
            return True
        if only_yes and not by_name and not (morph.always_listens() or with_key is OVERHEARD):
            # they say their sentence once more: they meant it literally
            if offer is not None and offer[2] and norm(text) == norm(offer[2]):
                self._accept(offer[2], False)
                return True
            # only the question is off the table, not whatever else is running
            if command.kind in ("lassen", "still"):
                return self._answer_here(command)
            if command.kind != "schlaf" or is_noisy:
                # people talking in the room: it goes on waiting for its yes
                self._keep_waiting(offer, until, True)
                # or an answer after all, only not the way it knows it: once it is there to click,
                # silently, instead of the sentence vanishing without a trace
                if offer is not None and not is_noisy and self._buttons is None:
                    self._show_buttons(
                        offer[1], f"{T('angebot.mich')} {self._offer_question}".strip()
                    )
                morph.log.write("ignoriert", grund="weder Ja noch Nein auf seine Frage")
                return True
        rest = without_wake_word(text, morph.config["ohr"]["weckwoerter"])
        if (
            rest == ""
            and with_key
            and not waits
            and not self.answers_claude(text)
            and morph.called_by_name(text)
        ):
            return True
        rest = rest or text
        # "Sei mal fertig" while it is practising
        if (
            direct
            and (reflexes := getattr(morph, "everyday_reflexes", None)) is not None
            and reflexes.hears(rest)
        ):
            return True
        # "Ich brauche sie noch fünf Minuten", "Jetzt darfst du"
        if (
            direct
            and command.kind in ("frei", "weiter")
            and morph.is_busy()
            and self._mouse_word(rest)
        ):
            return True
        if command.kind == "frei" and direct and is_to_wait(rest):
            return self._hold_on(offer, only_yes, is_noisy, waits)
        # "Okay", "Aha": no task. It used to clear the board for that, and Claude looked for what
        # there was to do
        if (
            command.kind == "frei"
            and not waits
            and (
                only_acknowledges(rest)
                and not self._claude_asked()
                or morph.is_busy()
                and direct
                and (
                    is_yes_to_offer(rest) and not do_it_yourself(rest)
                    if self._is_explaining()
                    else norm(rest) in MERE_YES
                )
            )
        ):
            if direct and morph.is_busy():
                morph.tools.go_on()  # in an explanation it goes on
            # otherwise the bubble shows what it is saying right now
            if direct and not morph.is_only_talking():
                morph.bubble(T("blase.okay"))
            morph.log.write("ignoriert", grund="nur zur Kenntnis genommen")
            return True
        if morph.is_busy():
            return self._while_busy(command, text, with_key, direct, answer)
        (
            self._additions,
            self._hurry,
            self._more_care,
            self._stay,
            self._by_itself,
            self._free_hand,
        ) = [], False, False, False, False, None
        # right after a task that took them too long
        if (
            command.kind == "frei"
            and by_name
            and time.monotonic() - self.since < 180
            and interjection_kind(
                without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text
            )
            == "eile"
        ):
            morph.hurry_up()
            # maybe it becomes a reflex
            if (
                reflexes := getattr(morph, "everyday_reflexes", None)
            ) is not None and reflexes.faster(rest):
                return True
            morph.reply(T("eile.ab_jetzt"))
            return True
        # "Hör auf zu fragen", and something has just been left undone: they mean that, not an
        # explanation of why it asks
        finish_it = (
            command.kind == "warum" and with_key and stop_asking(rest) and self._something_undone()
        )
        self.was_noted, self.last_outcome, self.since = self._catches_up, "fertig", time.monotonic()
        if finish_it:
            morph.run_task(rest)
            return True
        if (
            command.kind == "warum"
            and stop_asking(rest)
            and by_name
            and not morph.only_important()
            and not was_asked
        ):
            self._offer("Karten nur bei Wichtigem", T("karten.anbieten"), level="immer")
            return True
        if command.kind == "weiter":
            return self._go_on(text, with_key)
        if (
            command.kind == "frei"
            and direct
            and not (is_open or was_asked)
            and self._misheard(text, with_key)
        ):
            return True
        # "Doch nicht" from a video undoes nothing
        if (direct or is_open or command.kind not in ANSWERED_HERE) and self._is_for_claude(
            command, text
        ):
            morph.run_task(text)
            return True
        if command.kind == "bleib":
            return self._stay_on_it(command, with_key, by_name or was_asked)
        # in the mode "immer" a video says "Danke" or "Vergiss es" too
        if command.kind in ANSWERED_HERE and not (direct or is_open or with_key is OVERHEARD):
            morph.log.write("ignoriert", grund=f"{command.kind}, nicht an ihn gerichtet")
            return True
        # they are annoyed: do not ask for the key on top of that
        if command.kind == "karten" and direct and self._only_important_already(command):
            morph.reply(T("karten.schon"))
            return True
        if self.is_closed(command, with_key):
            # if Claude is waiting for an answer, the next "Ja" belongs to it
            return self._without_key(command, text, not was_asked and with_key is not OVERHEARD)
        if command.kind in ANSWERED_HERE:
            return self._answer_here(command)
        return False

    def _is_explaining(self) -> bool:
        """Is it in the middle of an explanation on the board?"""
        return bool(getattr(getattr(self.morph, "tools", None), "explaining", False))

    def _claude_asked(self) -> bool:
        """Did its last answer end with a question?

        Then "Okay" or "Gut" is still an answer to it as well.
        """
        history: Any = getattr(getattr(self.morph, "brain", None), "history", None)
        return (
            bool(history)
            and time.monotonic() - history[-1][0] < FRESH_S
            and _is_question(str(history[-1][2]))
        )

    def is_clear_answer(self, text: str, since: float) -> bool:
        """For free_talk.py: is this clearly the answer to its open question, a yes or no to its
        offer or the choice it asked for? since: when the sentence began, never before the
        question. Only reads.
        """
        offer = self.offer
        if (
            offer is not None
            and offer[0] - LEAD_IN_S <= since < offer[0] + CLEAR_S
            and (self._yes_to(offer, text) or no_to_offer(text) is not None)
        ):
            return True
        return (
            self.question_until - QUESTION_S - LEAD_IN_S <= since < self.question_until
            and self.only_answers(text)
        )

    def answers_claude(self, text: str) -> bool:
        """ "Ja", "Die zweite": is this short sentence probably the answer to Claude's last
        question?

        Then what it has drawn for it stays.
        """
        return self._claude_asked() and len(text.split()) <= 5

    def only_answers(self, text: str) -> bool:
        """Is this only the answer to its question in the middle of the task ("Nach Art oder nach
        Datum?", "Nach Datum"), so still the same task? Whether a "Ja zu allem" goes on counting
        depends on it. Never after "Soll ich sonst noch etwas tun?" and never with something new
        ("Benenn die Fotos um"). If in doubt no: then its card simply comes again.
        """
        if not self.answers_claude(text):
            return False
        question = norm(
            re.split(r"(?<=[.!?:])\s|\n", str(self.morph.brain.history[-1][2]).strip())[-1]
        )
        words = norm(
            without_wake_word(text, self.morph.config["ohr"]["weckwoerter"]) or text
        ).split()
        return (
            not _ANYTHING_ELSE.search(question)
            and bool(words)
            and (
                words[0] in _WHERE_TO
                or all(
                    word in _ANSWER_WORDS or word.isdigit() or word in question.split()
                    for word in words
                )
            )
        )

    def _hold_on(self, offer: tuple | None, only_yes: bool, is_noisy: bool, is_open: bool) -> bool:
        """ "Warte mal": after its question it waits longer, in the middle of an explanation it
        stands still until it goes on with "Weiter", and if it is working, it pauses.
        """
        morph, tools = self.morph, self.morph.tools
        if morph.is_busy() and self._is_explaining():
            tools.linger()
            tools.interrupted.clear()
        # only a clear stop ends it: it touches nothing any more until the user says something, and
        # then the same task goes on
        elif morph.is_busy():
            tools.mouse_is_theirs(1e9, entirely=True)
            morph.bubble(T("karte.ich_warte"))
        elif is_open:
            if offer is not None:
                offer = (time.monotonic(), *offer[1:])
            self._keep_waiting(offer, time.monotonic() + HOLD_ON_S, is_noisy)
            self._only_yes = only_yes
            morph.bubble(T("karte.ich_warte"))
        else:
            morph.bubble(T("blase.okay"))
        return True

    def _mouse_word(self, sentence: str) -> bool:
        """Do they only say who has the mouse and keyboard now?

        Claude hears everything that says more, and it has the tool `maus` for that.
        """
        tools = self.morph.tools
        if (
            not hasattr(tools, "mouse_is_the_topic")
            or (meant := mouse_talk.interpret(sentence, tools.mouse_is_the_topic())) is None
        ):
            return False
        if meant[0] == "noch":
            tools.mouse_is_theirs(meant[1])
            self.morph.bubble(
                T("maus.noch", n=round(meant[1] / 60)) if meant[1] >= 90 else T("karte.ich_warte")
            )
        elif not tools.mouse_is_free():
            return False
        else:
            self.morph.bubble(T("maus.weiter"))
        return True

    def _can_interject(self) -> bool:
        """Does a sentence in the middle of the task reach Claude (interjections)?

        Not while it has not done anything yet: there is nothing to lose, and starting again is
        faster. Not with the local model, not while learning and planning and not in a routine with
        a yes; and otherwise it would go on searching for minutes with the helpers and the old
        sentence.
        """
        morph, tools = self.morph, self.morph.tools
        return bool(getattr(tools, "first_tool", "")) and not (
            morph.stop.is_set()
            or morph.way == "lokal"
            or tools.task.plan is not None
            or tools.task.teaches_routine
            or tools.task.permission is not None
            or getattr(morph.chat, "task_from_chat", False)
            or getattr(tools, "_running_tool", "") == "schwarm"
        )

    def _keep_waiting(self, offer: tuple | None, until: float, is_noisy: bool) -> None:
        self.offer, self._only_yes, self._is_noisy, self.question_until, self.morph._awake_until = (
            offer,
            True,
            is_noisy,
            until,
            until,
        )
        # one sees that it goes on listening
        self.morph.figure.awake(max(until - time.monotonic(), 0.0))

    def _no_to(
        self,
        offer: tuple | None,
        text: str,
        without_no: bool,
        with_key: bool,
        direct: bool,
        only_no: bool,
    ) -> bool:
        """ "Nein", "Nein, ich meinte Seite 14" and, right after the question, also "Ich meinte
        Seite 14". True: dealt with. only_no: people are talking in the room, then "Nein, ich meinte
        ..." does not become a task.
        """
        morph = self.morph
        if offer is None or time.monotonic() - offer[0] >= OFFER_S:
            return False
        no = no_to_offer(text)
        if (
            no is None
            and not offer[2]
            and is_rather_not(without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text)
        ):
            no = ""
        if no is None and self._switched(offer, text) == "aus":
            no = ""
        if no is None and without_no and (match := I_MEANT.match(text)):
            no = match[1].strip()
        if no is None or no and only_no:
            return False
        # mode "immer", the question was longer ago: a sentence like any other, and a mere "Nein"
        # only ends the offer
        if not (with_key or direct or with_key is OVERHEARD):
            return not no
        morph._open_question = NO_QUESTION
        if not (no or offer[2]):
            morph.reply(T("angebot.gut"))
            return True
        if not no:  # they meant their sentence literally: do not ask again
            self._literal = (norm(offer[2]), time.monotonic())
        # the ordinary way: if something is running by now, it is noted
        self._accept(no or offer[2], with_key)
        return True

    def is_locked(self, command: Command) -> bool:
        """Does this command need the key? What has just got a spoken yes may change settings
        too.
        """
        level = self._ask_level(command)
        return bool(level) and not (self.approved and level == "einstellung")

    def is_closed(self, command: Command, with_key: Any) -> bool:
        """Does this command stay closed the way it was just said?

        If its sentence only counts like one with the key (LIKE_KEY), everything works except what
        needs the real one.
        """
        # without its name it changes no setting and closes nothing, even where its name is
        # otherwise enough or it only makes things safer: it can be the television
        if with_key is OVERHEARD and command.kind != "ordner":
            return bool(only_with_key(command)) or changes_setting(command)
        return with_key is not True and (
            only_real_key(command) if with_key else self.is_locked(command)
        )

    def _only_important_already(self, command: Command) -> bool:
        return command.parts[:1] == ("wichtig",) and self.morph.only_important()

    def _needs_real_key(self, sentence: str) -> bool:
        """Does the yes to what it has offered need the real key or a click?"""
        return (
            bool(sentence.needs_real_key)
            if hasattr(sentence, "needs_real_key")
            else only_real_key(
                understand(sentence, wake_words=self.morph.config["ohr"]["weckwoerter"])
            )
        )

    def _something_undone(self) -> bool:
        """Has something just been left undone without a yes, or did the last task stop?"""
        undone = getattr(self.morph.tools, "something_undone", None)
        return (
            undone is not None
            and undone()
            or self.last_outcome == "gestoppt"
            and time.monotonic() - self.since < 180
        )

    def _replay(self, text: str, with_key: bool, confirmed: bool = False) -> None:
        self.is_replaying, self.approved = True, confirmed
        try:
            self.morph._handle_sentence(text, with_key)
        finally:
            self.is_replaying = self.approved = self.morph._sentence_overheard = False

    def _misheard(self, text: str, with_key: bool) -> bool:
        """ "Voice of" sounds like "Voice off": harmless and unambiguous ones are done right away,
        otherwise it asks. If they say the same sentence again right away, they mean it
        literally, and Claude gets it. Only "Tafel kleiner" and "Denk mehr nach" are said twice
        because one wants it twice.
        """
        morph, rest = (
            self.morph,
            without_wake_word(text, self.morph.config["ohr"]["weckwoerter"]) or text,
        )
        before, when = self._literal
        hit = None if norm(rest) == before and time.monotonic() - when < OFFER_S else meant(rest)
        self._literal = ("", -1e9)
        if hit is None:
            return False
        sentence, right_away = hit
        if not (right_away and with_key and understand(sentence).kind in ("tafel", "denken")):
            self._literal = (norm(rest), time.monotonic())
        morph.log.write("verhoert", befehl=sentence, sofort=right_away and with_key)
        if right_away and with_key:
            self._replay(sentence, True)
        else:
            self._offer(sentence, T("angebot.meinten", satz=sentence), rest)
        return True

    @staticmethod
    def _yes_to(offer: tuple | None, text: str) -> bool:
        return (
            offer is not None
            and time.monotonic() - offer[0] < OFFER_S
            and (
                is_yes_to_offer(text)
                or is_clear_yes(text)
                or Everyday._switched(offer, text) == "an"
            )
        )

    @staticmethod
    def _switched(offer: Any, text: str) -> str:
        """ "Soll ich es einschalten?" "Ja, schalt es ein": what does that mean for this offer
        (understanding.switches)? Empty if it switches nothing on.
        """
        name = getattr(offer[1], "setting_name", "")
        return switches(text, name) if name else ""

    def is_asking(self) -> bool:
        """Is a question of its own open right now ("Soll ich das gleich tun?")? Also while it is
        still being read out.
        """
        now = time.monotonic()
        return (
            self._question_coming
            or now < self.question_until
            or (self.offer is not None and now - self.offer[0] < OFFER_S)
        )

    def is_for_offer(self, text: str) -> bool:
        """A "ja" or "nein" to what it has just offered, and the answer to its question belong to
        it, even if a Claude chat is listening.
        """
        is_open = self.offer is not None and time.monotonic() - self.offer[0] < OFFER_S
        return (
            self.is_replaying
            or time.monotonic() < self.question_until
            or is_open
            and (
                is_yes_to_offer(text)
                or no_to_offer(text) is not None
                or bool(self._switched(self.offer, text))
            )
        )

    def _is_for_claude(self, command: Command, text: str) -> bool:
        """ "Zeig meine Notizen" without sticky notes probably means OneNote, "Mikrofon aus" in a
        Zoom lecture the one of Zoom, "Egal" after "Analysis oder Physik?" is an answer.
        """
        if self.morph.no_modes.leave_to_claude(command):
            return True
        # "Doch nicht", and nothing is running: it is about what it has just done
        if command.kind == "lassen" and is_rather_not(text):
            return True
        if command.kind == "lassen" and "egal" in text.lower():
            history: Any = getattr(getattr(self.morph, "brain", None), "history", None)
            return (
                bool(history)
                and time.monotonic() - history[-1][0] < 120
                and _is_question(history[-1][2])
            )
        # "Warum dauert das so lange?", and it has not done anything for a while: something on the
        # screen is meant
        if command.kind == "langsam" and not re.search(
            r"\b(?:du|dir|you|morph|morph)\b", text, re.I
        ):
            entry = effort.last_task(self.morph.log.lines)[0]
            return entry is None or effort.age_s(entry) > 300
        # "Dauert das noch lange?", and it is doing nothing right now: a download, an installation
        if command.kind == "dran" and re.search(r"\b(?:lange?|longer)\b", text, re.I):
            return True
        if command.kind == "zettel" and command.parts[0] == "an" and "notiz" in text.lower():
            return not getattr(getattr(self.morph, "notes", None), "by_name", True)
        return (
            command.kind == "schlaf"
            and re.search(r"mi[ck]ro", text, re.I) is not None
            and any(self.morph.hands.find_window(name) for name in MEETINGS)
        )

    def _go_on(self, text: str, with_key: bool) -> bool:
        """ "Mach weiter" wakes it if it is asleep; otherwise it goes on with the last task instead
        of only saying "Wieder da", also later on, as long as something is there of an
        interrupted one (resume.py).
        """
        morph = self.morph
        history = getattr(getattr(morph, "brain", None), "history", None)
        if (
            morph.figure.asleep
            or (not history or time.monotonic() - history[-1][0] > FRESH_S)
            and not morph.tools.resume.open()
        ):
            return False
        if morph.long_work.was_left_unfinished():  # it did not finish: go on there, with its plan
            return self._stay_on_it(
                Command("bleib", text),
                with_key,
                with_key or getattr(morph, "_with_wake_name", False),
            )
        morph.run_task(text)
        return True

    def _stay_on_it(self, command: Command, with_key: bool, is_meant: bool) -> bool:
        """ "Bleib dran, bis alles fertig ist", and nothing is running: the last task goes on where
        it stopped. Without the key only with its name, and then every card waits. If there is
        none, with the key it is a task like any other ("Bleib dran, bis du die Rechnung hast").
        """
        morph = self.morph
        if not is_meant:  # every television channel says "Bleiben Sie dran" too
            morph.log.write("ignoriert", grund="Bleib dran, nicht an ihn gerichtet")
            return True
        if morph.long_work.last_task() is None or morph.way == "lokal":
            if command.parts and with_key:
                morph.run_task(command.text)
                return True
            morph.reply(T("dauer.lokal" if morph.way == "lokal" else "lang.woran"))
            return True
        morph.run_task(command.text, command)
        return True

    def _without_key(self, command: Command, text: str, offers: bool = True) -> bool:
        """Changing settings and closing never by its name alone (a video can say that as well): it
        asks briefly, and a yes or a click is enough. Never pass it on to Claude, it would try it
        itself otherwise. offers False: Claude is waiting for an answer, and the next "Ja"
        belongs to it. Then only the click counts for this one.
        """
        morph, level = self.morph, self._ask_level(command)
        morph.log.write("ignoriert", grund=f"{command.kind} ohne Taste")
        question = self.question_for(command, text)
        # and it is still switched off
        if (instead := morph.not_yet_on.offer_instead(command, text)) is not None:
            text, question, level = instead, instead.question, instead.ask_level
        reason, program = getattr(morph, "_why_not_like_key", ("", ""))
        # otherwise its name is enough: this time it is because of what is running on the PC
        if (
            reason in ("ton", "titel")
            and program
            and level == "immer"
            and not only_real_key(command)
        ):
            question = (
                f"{T('angebot.ton', programm=program.removesuffix('.exe').capitalize())} {question}"
            )
        if offers:
            self._offer(text, question, level=level)
        else:
            morph.reply(question)
            self._show_buttons(text, question, alone=True)
        return True

    def question_for(self, command: Command, text: str, at_most: int = 120) -> str:
        """The question for a fixed command that still needs a yes: one of its own where there is
        one (soll.*), otherwise the sentence itself. at_most: if the sentence comes from Claude,
        it has to be there in full.
        """
        first = command.parts[0] if command.parts and isinstance(command.parts[0], str) else ""
        own_text = f"soll.{command.kind}.{first}"
        return (
            T(own_text)
            if own_text in texts.TEXTS
            else T(
                "angebot.umstellen",
                satz=(without_wake_word(text, self.morph.config["ohr"]["weckwoerter"]) or text)[
                    :at_most
                ],
            )
        )

    # -- Yes and No to click ----------------------------------------------------------------------
    def _yes_is_enough(self, sentence: str) -> bool:
        """Does a spoken yes count for this question as well if it certainly comes from the user
        (Morph.like_key)?
        """
        morph = self.morph
        return (
            morph.only_important()
            and not morph.maybe_overheard()
            and not morph._sentence_overheard
            and not morph.chat.needs_cards()
            and not self._needs_real_key(sentence)
        )

    def _show_buttons(
        self, sentence: str, question: str, alone: bool = False, until: float | None = None
    ) -> None:
        """A card with the question and with Yes and No.

        It holds nothing up: if they say something else, if a task begins or a real card comes, it
        is gone. A click on it counts like the key, because Morph's own clicks never count there
        (controls.py). alone: it does not belong to the offer, a "Ja" would mean something else.
        """
        morph, card = self.morph, self.morph.approval_card
        lock = getattr(card, "_one_at_a_time", None) or self._own_lock
        with self._buttons_lock:
            if not lock.acquire(blocking=False):  # a real card is up already and goes first
                return
            try:
                self._buttons = this = (
                    sentence,
                    time.monotonic() + OFFER_S if until is None else until,
                    not alone,
                    getattr(morph, "work", None),
                )
                speaking = getattr(morph.voice, "speaking", None)
                morph.stage.send(
                    {
                        "art": "karte",
                        "rest": "",
                        "aktion": question or str(sentence),
                        "ziel": "",
                        "inhalt": "",
                        "hinweis": T("bedien.sagen")
                        if (
                            self._yes_is_enough(sentence)
                            or getattr(sentence, "ask_level", "immer") != "immer"
                        )
                        and not alone
                        else T("angebot.klick_genuegt"),
                        "tasten": [],
                        # spricht: it is about to say it. For that long Aurora stays below the
                        # card (web/aurora_arbeit.js)
                        "fest": False,
                        **({"spricht": True} if speaking is not None and speaking.is_set() else {}),
                        "tut": texts.keeping_language(lambda answer: self._clicked(this, answer)),
                    }
                )
            finally:
                lock.release()

    def remove_buttons(self, judged: tuple | None = None) -> None:
        """judged: only if the card still belongs to this question, otherwise whichever is up."""
        if self._buttons is None:
            return
        morph = self.morph
        lock = getattr(morph.approval_card, "_one_at_a_time", None) or self._own_lock
        with self._buttons_lock:
            if judged is not None and self._buttons is not judged:
                return
            self._buttons = None
            # otherwise a real card is in its place already, and that one stays
            if not lock.acquire(blocking=False):
                return
            try:
                morph.stage.send({"art": "karte_weg"})
            finally:
                lock.release()
        morph.figure.send_again()

    def check_buttons(self) -> None:
        """After every sentence and from the key loop: if the question is off the table, its card
        goes too. If it asks at the end of a task, the thread of that task is still running for a
        moment: that one does not count as a new one.
        """
        if (buttons := self._buttons) is not None and (
            time.monotonic() > buttons[1]
            or self.morph.is_busy()
            and self.morph.work is not buttons[3]
            or buttons[2]
            and (self.offer is None or self.offer[1] is not buttons[0])
        ):
            self.remove_buttons(buttons)

    def _clicked(self, this: tuple, answer: str) -> None:
        """They clicked Yes or No on the card for a question."""
        morph = self.morph
        with getattr(morph, "_sentence_lock", None) or self._own_lock:
            # clicked twice, or they said something at the same moment
            if self._buttons is not this:
                return
            self.remove_buttons(this)
            morph._sentence_end_now = morph._sentence_number = None
            if is_offer := self.offer is not None and self.offer[1] is this[0]:
                self._question_coming, self.question_until = False, 0.0
            morph.log.write("angebot_klick", was=answer)
            if answer == "ja":
                self.offer = None if is_offer else self.offer
                self._accept(this[0], True)
            elif is_offer or getattr(this[0], "on_answer", None) is not None:
                # the ordinary way: maybe it asks about the next folder, or a plan is off the table
                # with it
                morph._handle_sentence(T("bedien.nein"), True)

    def _ask_level(self, command: Command) -> str:
        # they have released this folder with the key once before
        if (
            command.kind == "ordner"
            and command.parts[:1] == ("an",)
            and self.morph.no_modes.is_released(command.parts[1], command.parts[2:] != ("ganz",))
        ):
            return ""
        return only_with_key(command, configuration.settings_need_key(self.morph.config))

    def _offer(
        self,
        sentence: str,
        question: str,
        heard: str = "",
        level: str | None = None,
        says: Callable[[str], object] | None = None,
    ) -> None:
        """Asks whether it should do `sentence` and then listens briefly: a spoken "Ja, genau" is
        enough, without the key and without its name. What allows it more than before (level
        "immer") is also on a card to click, and the spoken yes only counts where it certainly
        comes from the user; otherwise no ear is opened for it either.
        """
        level = (
            self._ask_level(
                understand(sentence, wake_words=self.morph.config["ohr"]["weckwoerter"])
            )
            if level is None
            else level
        )
        # the "Ja" to it stays in this language
        self.offer, self.morph._last_language = (
            (time.monotonic(), sentence, heard, level),
            texts.current_language(),
        )
        (says or self.morph.reply)(question)
        # if they answer with something other than yes or no ("Erst nachher", "Welche denn?"),
        # Claude knows to what (toolbox.eben)
        self.morph._open_question = (question, time.monotonic())
        self._offer_question = question
        if level == "immer" or getattr(sentence, "has_button", False):
            self._show_buttons(sentence, question)
        self._question_coming = self._only_yes = level != "immer" or self._yes_is_enough(sentence)
        self._is_noisy = False
        if getattr(self.morph.voice, "muted", False) or not getattr(
            self.morph.voice, "is_on", True
        ):
            self.voice_done()

    def _accept(self, sentence: str, with_key: bool, confirmed: bool = False) -> None:
        """Carry out the sentence as if they had just said it: without the key with its name in
        front, then the limits of that count as well. If it becomes a task for Claude ("Schliess
        Word", and Word is not open), every card waits for a yes of its own instead of counting
        down.
        """
        self.morph._open_question = NO_QUESTION  # answered
        if (action := getattr(sentence, "action", None)) is not None:
            action(with_key)
            return
        # never as if they had said its name
        self._replay(
            sentence
            if with_key or with_key is OVERHEARD
            else f"{self.morph.wake_name()}, {sentence}",
            with_key,
            confirmed,
        )

    # -- while a task is running ------------------------------------------------------------------
    def _while_busy(
        self, command: Command, text: str, with_key: bool, direct: bool, is_answer: bool = False
    ) -> bool:
        """is_answer: it has just asked something while it goes on working.

        "Egal" and "Nein, lieber Business" then stop nothing, they are the answer.
        """
        morph = self.morph
        if command.kind == "leer":
            return True
        # Claude learns it with the next result and knows that its name was not said (interjections)
        if with_key is OVERHEARD:
            return self._add(text, with_key)
        # they are building together, and nobody is talking on the PC
        if not direct and (building := self._building) is not None and building.hears(text, False):
            return True
        # mode "immer": maybe a video. Only the bubble, and it says how it works after all
        if not direct:
            morph.log.write("ignoriert", grund="Auftrag läuft noch")
            unanswered_calls.show(morph, T("blase.noch_dran_weck", weck=morph.wake_name()))
            return True
        if is_answer and command.kind in ("frei", "lassen", "zettel"):
            return self._add(text, with_key)
        # before all fixed commands: otherwise "Zieh es durch" would mean staying on it
        if (with_key or getattr(morph, "_with_wake_name", False)) and stop_asking(
            sentence := without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text
        ):
            # "Stop asking": the "Stop" alone had halted it already, the opposite was meant. It goes
            # on right afterwards
            if morph.stop.is_set():
                return self.note_for_later(text, with_key)
            if self._finish_alone(sentence, with_key):
                return True
        if command.kind == "bleib":
            if not (with_key or getattr(morph, "_with_wake_name", False)):
                return self._while_busy(command, text, False, False)
            self._stay = True
            morph.long_work.stay()
            morph.tools.interrupted.clear()
            unanswered_calls.show(morph, T("blase.bleib"))
            return True
        # "Abbrechen", "Vergiss es": the running task is meant, not what is running beside it
        if command.kind == "lassen":
            morph.emergency_stop(only_task=True)
            return True
        rest = without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text
        # "Hör auf zu fragen": it does it instead of explaining why it asks
        if (
            command.kind == "warum"
            and (with_key or getattr(morph, "_with_wake_name", False))
            and self._finish_alone(rest, with_key)
        ):
            return True
        # "Keine Karten mehr", and it is like that already: they mean the ones in this task
        if (
            command.kind == "karten"
            and self._only_important_already(command)
            and (with_key or getattr(morph, "_with_wake_name", False))
        ):
            if not self._finish_alone("Hör auf zu fragen", with_key):
                morph.reply(T("karten.schon"))
            return True
        if (
            (command.kind in AT_ONCE or (command.kind, *command.parts[:1]) in ALSO_AT_ONCE)
            and not self.is_closed(command, with_key)
            and not morph.no_modes.leave_to_claude(command)
            and not (command.kind == "schlaf" and self._is_for_claude(command, text))
        ):
            morph.tools.interrupted.clear()  # answered briefly, the explanation goes on
            if command.kind == "videomodus":
                morph.video_mode_now(command.parts[0] == "an")
                return True
            if command.kind == "chat":
                morph.chat.command(command)
                return True
            if command.kind == "denken":
                return self._think_midway(command)
            # they do not want the explanation any more: otherwise it would simply go on talking at
            # the next step
            if (
                command.kind in ("wischen", "still")
                or command.kind == "abseits"
                and command.parts[0] in ("weg", "ganz")
            ) and self._is_explaining():
                morph.stop_quietly()
            return (
                self._answer_here(command)
                if command.kind in ANSWERED_HERE
                else morph.run_fixed(command)
            )
        if command.kind == "weiter":  # it is at it already
            # interrupted in the middle of an explanation: it goes on with this sentence
            if not morph.tools.go_on() and not self._is_explaining():
                unanswered_calls.show(morph, T("blase.noch_dran"))
            else:
                unanswered_calls.watch_of(morph).something_follows()
            return True
        # "Nicht so schnell": it is talking right now, so it is about the voice. If the model is
        # moving, the sentence did not get this far
        if (
            command.kind == "frei"
            and self._is_explaining()
            and (speed_word := motion.sentence_about(rest))
            and speed_word[0] == "bloss"
        ):
            morph.tools.interrupted.clear()
            voices.choice_of(morph).set_speed(speed_word[2])
            return True
        how = ""
        # said to it, not only in the room
        if command.kind == "frei" and (with_key or getattr(morph, "_with_wake_name", False)):
            if not morph.no_modes.switches_role(rest):
                if self._finish_alone(rest, with_key):
                    return True
                how = interjection_kind(rest)
            # now, not only with the next result: at the next `fuehre` the program is about to click
            # itself (guide.take_over)
            elif not with_key:
                self._drop_rights()
        if how == "eile":  # is about this task, not about one after it
            self._hurry = True
            morph.hurry_up()
            morph.tools.interrupted.clear()
            unanswered_calls.show(morph, T("blase.eile"))
            return True
        # "Nein, grösser", and it is building right now: it changes the last thing and goes on
        # instead of starting again
        if (
            (building := self._building) is not None
            and command.kind == "frei"
            and not (morph.is_only_talking() or morph.interrupts())
            and building.hears_name(rest, how == "anders", bool(with_key))
        ):
            return True
        talks = morph.is_only_talking() or morph.interrupts()
        # "Nein, ich meinte die andere": it pauses, hears that first and goes on with everything
        # that is there already, instead of starting again
        is_correction = how == "anders" and not talks and self._can_interject()
        if starts_again := how == "anders" and not is_correction:
            morph.emergency_stop(only_task=True)
        # it is only explaining: this sentence goes first, and without "Das mache ich danach"
        if talks:
            morph.stop_quietly()
        if not self.note_for_later(
            text, with_key, self.approved, in_front=talks or bool(starts_again)
        ):
            return False
        if talks or starts_again:  # comes right away, not only afterwards
            return True
        # maybe it is about what it is working on: Claude learns it at once
        if is_addition := command.kind == "frei" and (
            with_key or getattr(morph, "_with_wake_name", False)
        ):
            with self._lock:
                self._additions.append(text)
            if is_correction:
                morph.tools.corrected()
            # "Warte mal", and now they say what they want
            if getattr(morph.tools, "_waits_entirely", False):
                morph.tools.mouse_is_free()
        # only show it: saying it aloud would disturb every time
        unanswered_calls.show(
            morph, T("blase.zuruf" if is_addition else "blase.vorgemerkt", satz=rest[:80])
        )
        return True

    def _finish_alone(self, sentence: str, with_key: bool) -> bool:
        """ "Mach selber", "Nein, mach du das" while it is working: it goes on instead of stopping
        and starting again. The sentence says nothing new, so the task loses nothing by it even
        without the key. With the key, what can be undone runs without a yes for the rest
        (toolbox.set_free_hand).
        """
        morph, tools = self.morph, self.morph.tools
        free_hand = yes_to_everything(sentence)
        # without the key Claude only hears that it should do it itself: there are no more rights
        # for that
        if free_hand is not None and not with_key and stop_asking(sentence):
            free_hand = None
        # without the key, or with a new task on top: like any other sentence
        if free_hand is not None and not (with_key and free_hand.nothing_else):
            return False
        if (
            free_hand is None
            and do_it_yourself(sentence) not in ("ja", "fast", "frag")
            or morph.is_only_talking()
            or morph.interrupts()
            or morph.way == "lokal"
            or tools.task.plan is not None
            or tools.task.teaches_routine
            or tools.task.permission is not None
            or getattr(morph.chat, "task_from_chat", False)
        ):
            return False
        if with_key:
            tools.set_free_hand(True, *([free_hand] if free_hand is not None else []))
        self._by_itself, self._free_hand, self._by_itself_with_key = (
            self._by_itself or free_hand is None,
            free_hand or self._free_hand,
            with_key,
        )
        tools.interrupted.clear()
        unanswered_calls.show(
            morph,
            T("blase.selber")
            if free_hand is None
            else T("blase.zu_allem_unklar")
            if free_hand.unclear
            else T("blase.zu_allem"),
        )
        return True

    _by_itself_with_key = False

    def does_it_itself(self) -> bool:
        """ "Mach du das" while Claude was still thinking, and now it wants to show it: it does it
        itself. If the sentence came without the key, the task does not inherit its rights, as in
        the middle of a guided tour.
        """
        if not self._by_itself:
            return False
        if not self._by_itself_with_key:
            self._drop_rights()
        return True

    def _think_midway(self, command: Command) -> bool:
        """ "Denk mehr nach" while it is working: Claude Code does not change the level in the
        middle of a task (subscription_brain.py), so Claude learns it in words, and for everything
        that follows on from it the level really counts. Less means: cut it short.
        """
        morph, now = self.morph, self.morph.thinking().level
        morph.run_fixed(command)
        new = morph.thinking_depth.current() or morph.config["gehirn"]["gruendlichkeit"]
        if effort.rank(new) < effort.rank(now):
            self._hurry = True
            morph.hurry_up()
        self._more_care = effort.rank(new) > effort.rank(now)
        return True

    def _add(self, text: str, with_key: bool) -> bool:
        """The answer to a question on the side: Claude gets it with the next result of a tool."""
        if not self.note_for_later(text, with_key):
            return False
        with self._lock:
            self._additions.append(text)
        unanswered_calls.show(
            self.morph,
            T(
                "blase.zuruf",
                satz=(without_wake_word(text, self.morph.config["ohr"]["weckwoerter"]) or text)[
                    :80
                ],
            ),
        )
        return True

    def ask_on_the_side(self, question: str) -> None:
        """A question that holds nothing up: it asks it, listens briefly without its name and goes
        on working meanwhile. Without an answer its own suggestion counts.
        """
        self.offer = None  # a "Ja" now belongs to this question
        self._side_question = self._question_coming = True
        self._only_yes = self._is_noisy = False
        if question:
            self.morph._speak(question)
        if (
            not question
            or getattr(self.morph.voice, "muted", False)
            or not getattr(self.morph.voice, "is_on", True)
        ):
            self.voice_done()

    def interjections(self) -> list[str]:
        """For Claude, with the next result of a tool: what the user said about this task while it
        was running. What goes along here does not come again afterwards. If no tool ran any
        more, it stays noted and comes right afterwards.
        """
        morph, tools = self.morph, self.morph.tools
        building = self._building
        if (
            not (
                self._additions
                or building is not None
                and building.open
                or self._hurry
                or self._more_care
                or self._stay
                or self._by_itself
                or self._free_hand
            )
            or morph.stop.is_set()
            or morph.way == "lokal"
            or tools.task.plan is not None
            or tools.task.teaches_routine
            or tools.task.permission is not None
            or getattr(morph.chat, "task_from_chat", False)
        ):
            return []
        with self._lock:
            (
                additions,
                self._additions,
                hurry,
                self._hurry,
                more_care,
                self._more_care,
                stay,
                self._stay,
            ) = self._additions, [], self._hurry, False, self._more_care, False, self._stay, False
            by_itself, self._by_itself, free_hand, self._free_hand = (
                self._by_itself,
                False,
                self._free_hand,
                None,
            )
            included = [noted for noted in self.noted if noted[1] in additions and not noted[3]]
            self.noted = [noted for noted in self.noted if noted not in included]
        # called in while building (building_together.py)
        calls = building.take() if building is not None else []
        if (
            included
            and not all(noted[2] for noted in included)
            or not all(call.with_key for call in calls)
        ):
            # said without the key, maybe by a video: cards wait for a yes instead of counting down
            self._drop_rights(any(noted[2] is OVERHEARD for noted in included))
        else:
            for sentence in (
                without_wake_word(noted[1], morph.config["ohr"]["weckwoerter"]) or noted[1]
                for noted in included
            ):
                # "Frag mich aber, bevor du ...": from now on every card again
                if wants_to_be_asked(sentence):
                    tools._ask_me = True
                if (more := yes_to_everything(sentence)) is not None:
                    tools.set_free_hand(True, more)
                    free_hand = more if free_hand is None else free_hand.also(more)
                elif means_it(sentence):
                    tools.set_free_hand(True)
        for noted in included:
            tools.resume.add(
                without_wake_word(noted[1], morph.config["ohr"]["weckwoerter"]) or noted[1]
            )
        # what they called in without its name never counts as asked for or dictated
        tools.hear(
            *(noted[1] for noted in included if noted[2] is not OVERHEARD),
            *(call.sentence for call in calls if call.has_name),
            belongs=True,
        )
        if included or hurry or stay or by_itself or free_hand:
            morph.log.write(
                "zuruf",
                saetze=len(included),
                eile=hurry,
                **({"bleib": True} if stay else {}),
                **({"selber": True} if by_itself else {}),
            )
        wake_words, lines = (
            morph.config["ohr"]["weckwoerter"],
            building.lines(calls) if calls else [],
        )
        asking = {
            noted[1]
            for noted in included
            if wants_to_hear(without_wake_word(noted[1], wake_words) or noted[1])
        }
        if asking and (stream := getattr(morph, "stream", None)) is not None:
            stream.expect_answer()
        lines += [
            f"Der Nutzer redet hinein: «{noted[1]}». Ihren Namen sagte er nicht. Passt es zu "
            f"diesem Auftrag, ändern Sie sofort, was Sie tun, ohne zu fragen. Passt es nicht, war "
            f"es nicht für Sie: Machen Sie weiter wie geplant, "
            "ohne ein Wort darüber. Etwas Neues beginnen, öffnen, senden oder löschen Sie "
            "deswegen nie."
            for noted in included
            if noted[2] is OVERHEARD
        ]
        return (
            lines
            + [
                "Der Nutzer sagt gerade: "
                f"«{without_wake_word(noted[1], wake_words) or noted[1]}». "
                "Gilt es diesem Auftrag, ändern Sie sofort, was Sie tun. Ist es etwas Neues, "
                "erledigen Sie es gleich danach. Nicht nachfragen, ob es gilt."
                + (
                    " Fragt er etwas, antworten Sie gleich in einem Satz, noch vor dem nächsten "
                    "Handgriff: Den hört er sofort. Fragt er, wie weit Sie sind: was erledigt ist "
                    "und was noch fehlt."
                    if noted[1] in asking
                    else ""
                )
                + (" " + effort.care_text() if effort.wants_care(noted[1]) else "")
                for noted in included
                if noted[2] is not OVERHEARD
            ]
            + (
                [
                    "Der Nutzer will, dass es schneller geht: ab jetzt der kürzeste Weg, ohne "
                    "langes Nachdenken und ohne Zwischensätze."
                ]
                if hurry
                else [
                    f"Der Nutzer will, dass Sie für diesen Auftrag gründlicher nachdenken. "
                    f"{effort.care_text()}"
                ]
                if more_care
                else []
            )
            + (
                [
                    "Der Nutzer will, dass Sie an diesem Auftrag dranbleiben, bis alles getan "
                    "ist: Melden Sie mit `stand`, was noch offen ist. Klappt ein Weg nicht, "
                    "nehmen Sie einen anderen. Mehr erlaubt ist "
                    "deswegen nichts."
                ]
                if stay
                else []
            )
            + (
                [
                    "Der Nutzer sagt: Machen Sie es selbst. Bringen Sie diesen Auftrag ohne "
                    "Rückfrage zu Ende und bitten Sie ihn um keinen Klick. Was hinausgeht oder "
                    "löscht, zeigt ihm das Programm von selbst."
                ]
                if by_itself
                else []
            )
            + ([tools.free_hand_text(free_hand)] if free_hand is not None else [])
        )

    def _drop_rights(self, overheard: bool = False) -> None:
        """The running task loses the rights of the key.

        The persistent mode does not go off because of it. overheard: someone talked into it without
        its name, then it also loses the ones that its name gives (Morph.maybe_overheard).
        """
        morph = self.morph
        morph._keeps_at_it = morph._keeps_at_it or morph._without_limits()
        morph._task_with_key = False
        morph._task_overheard = morph._task_overheard or overheard
        morph.tools.set_free_hand(False)

    def interjection_waits(self) -> bool:
        """Have they just said something about the running task that Claude does not know yet?

        Then a sequence halts before the next step (sequence.py).
        """
        building = self._building
        return bool(self._additions) or building is not None and building.is_waiting()

    def ask_to_go_on(self) -> None:
        """The explanation is waiting because they tried something out, and now it is quiet: ask
        softly once, and listen for "Ja" or "Weiter".
        """
        self.offer = (time.monotonic(), "weiter", "", "")
        self._question_coming, self._only_yes, self._is_noisy = True, False, False
        self.morph._speak(T("frage.weiter"))
        if getattr(self.morph.voice, "muted", False) or not getattr(
            self.morph.voice, "is_on", True
        ):
            self.voice_done()

    def note_for_later(
        self,
        text: str,
        with_key: bool,
        confirmed: bool = False,
        ask_first: bool = False,
        in_front: bool = False,
    ) -> bool:
        """confirmed: this sentence has just got a spoken yes.

        Never read from self.approved, because helpers and chats call this from threads of their own
        as well. ask_first: it is not certain that it was meant for Morph; as after a long time it
        asks first. in_front: it has just stopped for this, so before everything else.
        """
        if len(self.noted) >= MAX_NOTED and not in_front:
            return False
        self.morph.log.write(
            "vorgemerkt", taste="frei" if with_key is OVERHEARD else with_key, laenge=len(text)
        )
        # the thread only ends under the same lock: so no sentence is ever left lying
        with self._lock:
            # the stop key while this sentence was being handled: stopped() may be clearing up right
            # now, then it would get into the list afterwards
            if self.morph.taken_back():
                return True
            self.noted.insert(
                0 if in_front else len(self.noted),
                (
                    -1e9 if ask_first else time.monotonic(),
                    text,
                    with_key,
                    self.morph.stop.is_set(),
                    confirmed,
                ),
            )
            if self._thread is None:
                self._thread = threading.Thread(target=self._catch_up, daemon=True)
                self._thread.start()
        return True

    def stop_and(self, text: str, with_key: bool, own: bool) -> bool:
        """ "Stopp, nimm die andere Vorlesung": stop at once, as with "Stopp" alone, and then the
        whole sentence as a new task.
        """
        morph = self.morph
        rest = without_wake_word(text, morph.config["ohr"]["weckwoerter"])
        sentence = rest if rest is not None else text
        # at a card it is the answer to that
        not_sending = (
            do_not_send(sentence) and not own and morph.is_busy() and not morph.approval_card.open
        )
        if not (means_stop(sentence) or not_sending) or own and morph.said_stop_itself():
            return False
        only_stops, early = (
            not_sending or only_wants_to_stop(sentence),
            getattr(morph, "_early_stop", (None,))[0],
        )
        # what was transcribed of this sentence stopped it, and maybe it is done with it by now
        already = early is not None and early == getattr(morph, "_sentence_number", None)
        # even if it is only ringing any more
        works = (
            morph.is_busy()
            or morph.approval_card.open
            or morph.voice.speaking.is_set()
            or phone_calls.just_called(getattr(morph, "tools", None))
        )
        if not (already or works or only_stops and self._something_runs()):
            return False
        if not already and not (works and morph.stop.is_set()):
            morph.emergency_stop()
        if (with_key or rest is not None) and len(norm(sentence).split()) >= 3 and not only_stops:
            self.note_for_later(sentence, with_key)
        return True

    def _something_runs(self) -> bool:
        """It is doing nothing, and still there is something to stop: the model on the board, or the
        counting while getting to know each other if the voice is off.
        """
        introduction, tools = (
            getattr(self.morph, "_introduction", None),
            getattr(self.morph, "tools", None),
        )
        reflexes = getattr(self.morph, "everyday_reflexes", None)
        # it is watching beside them (watching.py)
        if (watcher := getattr(self.morph, "watcher", None)) is not None and watcher.is_on:
            return True
        return (
            introduction is not None
            and introduction.counting
            or tools is not None
            and motion.is_moving(tools)
            or reflexes is not None
            and reflexes.is_reading_along
        )

    def stopped(self) -> None:
        """Emergency stop: the user wants peace, so nothing more afterwards either, and no sentence
        from the room counts as an answer any more.
        """
        with self._lock:
            (
                self.noted,
                self._additions,
                self._hurry,
                self._more_care,
                self._stay,
                self._by_itself,
                self._free_hand,
            ) = [], [], False, False, False, False, None
        if (building := self._building) is not None:
            building.stopped()
        self.nothing_open()
        # also a card that belongs to no offer: check_buttons would leave it until its time is up
        self.remove_buttons()

    def nothing_open(self) -> None:
        """No offer and no question waits for a "Ja" any more, and without its name no sentence
        counts any more.
        """
        self.offer, self._question_coming, self._side_question, self.question_until = (
            None,
            False,
            False,
            0.0,
        )
        self.morph._awake_until = 0

    def is_overtaken(self) -> bool:
        """Did an emergency stop come while something noted was just starting?

        Then it does not begin any more (otherwise the task would clear the stop).
        """
        return self._stops_before is not None and self._stops_before != getattr(
            self.morph, "_stops", 0
        )

    def _next_noted(self) -> int | None:
        """Which of the noted sentences is next; None: none right now.

        What was said before the introduction began waits until it is over. Otherwise it would take
        a task for the sentence with which the user is to try out the microphone, and the task
        would be gone without a word.
        """
        introduction = getattr(self.morph, "_introduction", None)
        since = introduction.began_at if introduction and introduction.is_running else -1e18
        return next((i for i, noted in enumerate(self.noted) if noted[0] >= since), None)

    def _catch_up(self) -> None:
        """Waits until the running task is over, then one after the other."""
        morph = self.morph
        while True:
            with self._lock:
                if not self.noted:
                    self._thread = None
                    return
            work = getattr(morph, "work", None)
            if work is not None and work.is_alive():
                work.join()
                continue
            with getattr(morph, "_sentence_lock", None) or self._own_lock:
                if morph.is_busy():  # the user was faster: afterwards
                    continue
                with self._lock:
                    nothing_now = bool(self.noted) and self._next_noted() is None
                # first it hangs up the call that the stop meant (phone_calls.after_stop)
                if not (
                    getattr(getattr(morph, "approval_card", None), "open", False)
                    or getattr(morph, "_hangs_up_soon", False)
                    or nothing_now
                ):
                    self._next()
                    continue
            # the card of a chat is open: what was said before is never an answer to it
            time.sleep(0.05)

    def _next(self) -> None:
        morph, self._stops_before = self.morph, getattr(self.morph, "_stops", 0)
        try:
            # a helper or a chat may be noting something at this very moment: that must not get lost
            # here
            with self._lock:
                # emergency stop at exactly this moment: nothing there any more
                if (index := self._next_noted()) is None:
                    return
                when, text, with_key, after_stop, confirmed = self.noted.pop(index)
                stale = time.monotonic() - when > STALE_S and not (
                    self.last_outcome == "gestoppt" and not after_stop
                )
                too_old: list[str] = []
                if stale and when > 0:  # really long ago, then everything after it as well
                    too_old, self.noted = [noted[1] for noted in self.noted], []
            not_coming = ""
            if too_old:  # it only asks about the first one: say what does not come any more
                morph.log.write("ignoriert", grund="vorgemerkt, zu lange her", saetze=len(too_old))
                not_coming = T("vorgemerkt.weg", satz="; ".join(too_old)[:160]).rstrip(" .") + ". "
            # after a misheard "Stopp" (core/sentences.py, _not_a_stop_after_all), and by now it is
            # done
            if text == T("fort.weiter") and morph.tools.resume.rest is None:
                if not_coming:
                    morph.bubble(not_coming.strip())
                return
            if self.last_outcome == "gestoppt" and not after_stop:  # then nothing goes on by itself
                morph.log.write("ignoriert", grund="vorgemerkt, dann angehalten", laenge=len(text))
                morph.bubble(T("vorgemerkt.weg", satz=text[:80]))
            # maybe they are not even there any more: here no "Ja" from the room is enough
            elif stale:
                # the microphone hears it too
                self._offer(
                    text,
                    # in one with the question: a bubble of its own would be replaced at once
                    not_coming
                    + T(
                        "vorgemerkt.alt",
                        satz=without_wake_words(text[:120], morph.config["ohr"]["weckwoerter"]),
                    ),
                    level="immer",
                )
            else:
                self._carry_out(text, with_key, time.monotonic() - when > JUST_SAID_S, confirmed)
        except Exception as error:  # never let the thread die silently
            morph.log.write("fehler_satz", grund=repr(error)[:300])
        finally:
            if self.is_overtaken():
                morph.stop.set()  # the emergency stop came when the task was starting already
                # also what it asked on the way
                self.offer, self._question_coming, self.question_until = None, False, 0.0
                morph.voice.silence()
            self._stops_before = None

    def _carry_out(
        self, text: str, with_key: bool, long_ago: bool, confirmed: bool = False
    ) -> None:
        """As if just said, but without pretending that the user is there right now (_last_seen)."""
        morph, last_seen = self.morph, getattr(self.morph, "_last_seen", -1e9)
        # by now quiet, in a call or set differently
        if with_key is OVERHEARD and not morph.free_still_counts():
            morph.log.write("ignoriert", grund="frei gesagt, gilt nicht mehr")
            return
        morph._sentence_end_now = morph._sentence_number = None
        self._catches_up = long_ago
        # "Und die zweite" still belongs to what was just running
        language = language_choice.for_sentence(
            text, getattr(morph, "_last_language", None) or texts.base_language()
        )
        try:
            with texts.in_language(language):
                self._replay(
                    text if with_key or with_key is OVERHEARD else f"{morph.wake_name()}, {text}",
                    with_key,
                    confirmed,
                )
        finally:
            self._catches_up, morph._last_seen = False, last_seen

    # -- asking back ------------------------------------------------------------------------------
    def task_ended(self, outcome: str, text: str) -> None:
        """Before the last sentence of a task.

        If it ends with a question, it then listens briefly for the answer.
        """
        self.last_outcome = outcome
        self._question_coming, self._only_yes = outcome == "fertig" and _is_question(text), False
        if (building := self._building) is not None:
            # they said it at the last step, and Claude was done already
            if rest := building.task_ended(outcome != "fertig", self._question_coming):
                self.note_for_later(rest, False, in_front=True)
            # they are building together: it goes on listening for a moment, even without its name
            elif building.afterwards:
                self._question_coming = True
        if self._question_coming and (
            getattr(self.morph.voice, "muted", False)
            or not getattr(self.morph.voice, "is_on", True)
        ):
            self.voice_done()

    def voice_done(self) -> None:
        """The voice is silent: only now does the time for the answer begin, otherwise it would be
        listening to itself.
        """
        morph = self.morph
        if not self._question_coming or morph.voice.speaking.is_set():
            return
        self._question_coming, self.question_until = False, time.monotonic() + QUESTION_S
        if getattr(morph, "ear", None) is not None and morph._ear_should_listen():
            morph._awake_from, morph._awake_until = (
                self._asked_since() - LEAD_IN_S,
                self.question_until,
            )
            morph.figure.awake(QUESTION_S)

    def asked_at(self) -> float | None:
        """When it began the question whose answer it is waiting for, also while it is still being
        read out; None if there is none.
        """
        waits = self._question_coming or time.monotonic() < self.question_until
        return self._asked_since() if waits else None

    def _asked_since(self) -> float:
        """When it began to ask: at the last sentence, or the one before it if that was a question
        too. If the voice is off, the question is only there now.
        """
        since, is_first = time.monotonic(), True
        for said in reversed(tuple(getattr(self.morph.voice, "said", ()))):
            if (
                not isinstance(said, tuple)
                or not isinstance(said[0], float)
                or not (is_first or str(said[1]).rstrip().endswith("?"))
            ):
                break
            since, is_first = said[0], False
        return since

    def expects_answer(self) -> bool:
        """Then in the mode "immer" a single word counts as well ("Ja", "Analysis")."""
        return time.monotonic() < self.question_until or (
            self.offer is not None and time.monotonic() - self.offer[0] < OFFER_S
        )

    def is_users_turn(self) -> bool:
        """Is the user speaking right now, or is Morph waiting for their word?

        Then no card of a chat may come in between: their "Ja, mach" would go to it.
        """
        morph = self.morph
        recognising = getattr(getattr(morph, "ear", None), "recognising_key", None)
        talk_key = getattr(morph, "talk_key", None)
        return (
            self.expects_answer()
            or self._question_coming
            or bool(callable(talk_key) and talk_key())
            or bool(recognising is not None and recognising.is_set())
        )

    # -- what it answers itself -------------------------------------------------------------------
    def _answer_here(self, command: Command) -> bool:
        morph = self.morph
        if command.kind in ("grund", "hier", "knapp", "eigene"):
            return bool(morph.no_modes.answer(command))
        if command.kind == "abseits":
            morph.go(command.parts[0])
        elif command.kind in ("dank", "still", "lassen"):
            if command.kind == "still":
                morph.voice.silence()
            morph.bubble(
                T(
                    {"dank": "blase.gern", "still": "blase.still", "lassen": "blase.okay"}[
                        command.kind
                    ]
                )
            )
            print(T("kon.fest", satz=command.kind), flush=True)
        # "Kann ich dich umbenennen?"
        elif (
            command.kind == "hilfe"
            and command.parts[0] == "name"
            and naming.RENAME.search(norm(command.text))
        ):
            self._ask_name()
        elif command.kind == "hilfe":
            self._help(
                command.parts[0],
                command.parts[1],
                merely=only_wants_to_know(
                    norm(
                        without_wake_word(command.text, morph.config["ohr"]["weckwoerter"])
                        or command.text
                    )
                ),
            )
        elif command.kind == "langsam":
            sentence, action = self.why_slow()
            self._offer(action, sentence) if action else morph.reply(sentence)
        elif command.kind == "stimme" and command.parts[0] not in ("an", "aus"):
            return voices.choice_of(morph).command(command)
        elif command.kind == "stimme":
            morph.reply(self.switch_voice(command.parts[0] == "an"))
        elif command.kind == "dran":
            morph.reply(
                T("bedien.mikro.aus", taste=morph.approval_card.key_name)
                if morph.figure.asleep and re.search(r"\b(?:hörst|hear)\b", norm(command.text))
                else (
                    morph.tools.activity.sentence()
                    or T("dran.arbeit", s=round(time.monotonic() - self.since))
                )
                if morph.is_busy()
                else T("dran.da")
                if re.search(
                    r"\b(?:hörst|hear|there|wach|bist\s+du\s+(?:noch\s+)?(?:da|dran))\b",
                    norm(command.text),
                )
                else (
                    watcher.sentence()
                    if (watcher := getattr(morph, "watcher", None)) is not None
                    else ""
                )
                or T("dran.nichts")
            )
        # and right away what makes it rarer
        elif command.kind == "warum" and not (
            morph.only_important()
            or morph.maybe_overheard()
            or stop_asking(command.text)
            or do_it_yourself(command.text) == "frag"
        ):
            self._offer(
                "Karten nur bei Wichtigem",
                f"{self.why(command.text)} {T('karten.anbieten')}",
                level="immer",
            )
        else:
            morph.reply(
                self.status()
                if command.kind == "stand"
                else own_manual.version_sentence()
                if command.kind == "version"
                else self.why(command.text)
            )
        return True

    def _ask_name(self) -> None:
        """It asks what it should be called, and the answer is the name.

        Without the key only one without a catch: it could be a word from the room.
        """
        from ..app.introduction import KEEP, wished_name
        from ..language.no_modes import FollowUp

        morph = self.morph

        def answer(command: Command, text: str, with_key: bool) -> bool:
            raw = without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text
            if command.kind == "frei" and KEEP.match(norm(raw)):
                morph.reply(T("kennen.name.bleibt", ich=morph.wake_name()))
                return True
            name = (
                wished_name(raw)
                if command.kind == "frei"
                and no_to_offer(raw) is None
                and not is_rather_not(raw)
                and not is_yes_to_offer(raw)
                else ""
            )
            return (
                bool(name)
                and (
                    with_key or not naming.check(name, naming.user_name(morph.config.values)).reason
                )
                and naming.fixed_sentence(morph, Command("name", text, ("dich", name)))
            )

        self._offer(
            FollowUp("", lambda with_key: self._ask_name(), answer), T("name.frage"), level=""
        )

    def _help(self, topic: str, how: str, merely: bool = False) -> None:
        """merely: they only want to know what it is."""
        morph = self.morph
        if not topic:
            if not morph.is_busy():
                self._show_list()
            morph.reply(T("hilfe.alles"))
            return
        command = OFFERED_COMMANDS.get(topic, ("", ""))[how == "aus"]
        if command and not merely:
            self._offer(command, f"{T(f'hilfe.{topic}')} {T('angebot.soll')}")
        else:
            morph.reply(T(f"hilfe.{topic}"))

    def _show_list(self) -> None:
        tools = self.morph.tools
        try:
            if tools.view is None:
                tools.new_image()
            tools._w_zeichne(
                [
                    {"form": "tafel", "text": T("hilfe.titel")},
                    {"form": "liste", "art": "punkte", "eintraege": T("hilfe.liste").split("|")},
                ],
                dauer_s=120,
            )
        except Exception as error:  # only for showing, it is said all the same
            self.morph.log.write("hilfe_zeigen", grund=repr(error)[:200])

    def status(self) -> str:
        """ "Welches Modell nutzt du?", "Hörst du immer zu?": what counts right now."""
        morph, brain = self.morph, self.morph.config["gehirn"]
        name = (
            "Opus 5." + match[1]
            if (match := re.search(r"opus-5-([56])", brain["modell"]))
            else next(
                (name for name in ("opus", "sonnet", "haiku", "fable") if name in brain["modell"]),
                brain["modell"],
            ).capitalize()
        )
        hears = (
            T("stand.hoert_immer")
            if morph.always_listens()
            else T(
                "stand.hoert_frei" if morph.acts_freely() else "stand.hoert_frei_zeigt",
                weck=morph.wake_name(),
            )
            if morph.listens_freely()
            else T("stand.hoert_weck", weck=morph.wake_name())
            if morph.config["ohr"]["immer_zuhoeren"]
            else T("stand.hoert_taste")
        )
        sentence = T(
            "stand.satz",
            modell=name if morph.way != "lokal" else str(brain.get("lokal_modell", "Ollama")),
            weg=T(f"stand.weg.{morph.way}"),
            stufe=effort.rank(morph.thinking_depth.current() or brain["gruendlichkeit"]) + 1,
            hoert=hears,
        )
        folder = getattr(morph, "folder", None)
        switched_on = [
            name
            for name, is_on in (
                (T("persistent.menue"), configuration.is_persistent(morph.config)),
                (
                    T("app.videomodus_an").rsplit(" ", 1)[0],
                    (morph.config.values.get("buehne") or {}).get("videomodus") is True,
                ),
                (getattr(folder, "name", ""), folder is not None and folder.is_open),
            )
            if is_on
        ]
        return sentence + (" " + T("stand.an", was=", ".join(switched_on)) if switched_on else "")

    def why_slow(self) -> tuple[str, str]:
        """ "Warum bist du so langsam?": (the true reason from its own measurements, what it does on
        a "Ja" or "").
        """
        morph, choice = self.morph, self.morph.thinking()
        quota = getattr(morph, "subscription_state", None)
        if morph.way == "abo" and isinstance(quota, dict) and quota.get("status") == "rejected":
            from ..brain.subscription_brain import quota_sentence

            return quota_sentence(quota), ""
        if morph.way == "lokal":
            from ..brain.subscription_brain import find_claude

            return (
                (f"{T('tempo.lokal')} {T('tempo.lokal.frage')}", "Schalte auf Abo")
                if find_claude()
                else (T("tempo.lokal"), "")
            )
        if morph.is_busy():
            seconds, phase = (
                max(round(time.monotonic() - self.since), 1),
                str(getattr(getattr(morph, "brain", None), "phase", "") or ""),
            )
            if phase == "ueberlast":
                return T("blase.denkt.ueberlast"), ""
            if effort.rank(choice.level) > 0:
                return T(
                    "tempo.laeuft.stufe", stufe=effort.rank(choice.level) + 1, s=seconds
                ), "Schneller"
            if phase.partition(":")[2] in effort.DRAWS:
                return T("tempo.laeuft.zeichnen", s=seconds), ""
            steps = len(morph.tools.done)
            return T("tempo.laeuft.schritte", n=steps) if steps >= 4 else T(
                "tempo.laeuft.denken", s=seconds
            ), ""
        entry, sentence, usual = effort.last_task(morph.log.lines)
        if entry is None:
            return T("tempo.nichts"), ""
        is_short = (
            getattr(getattr(getattr(morph, "memory", None), "last", None), "ram", "gut") != "gut"
        )
        name, values = effort.slowest_part(entry, sentence, is_short)
        text = T(f"tempo.{name}", **values)
        if name == "stufe":
            now = morph.thinking_depth.current() or morph.config["gehirn"]["gruendlichkeit"]
            return (
                (f"{text} {T('tempo.stufe.frage')}", "Denk wieder normal")
                if effort.rank(now) > 0
                else (f"{text} {T('tempo.stufe.vorbei')}", "")
            )
        return text + (
            " " + T("tempo.mittel", m=f"{usual:.0f}") if usual and name != "normal" else ""
        ), ""

    def why(self, sentence: str = "") -> str:
        """ "Warum fragst du immer?": the reason, and what makes it rarer.

        "Hör auf zu fragen" asks nothing: what stays is enough there.
        """
        morph, is_enough = (
            self.morph,
            bool(stop_asking(sentence)) or do_it_yourself(sentence) == "frag",
        )
        if morph.only_important() and not morph.maybe_overheard():
            return T("karten.wichtig" if is_enough else "warum.wichtig")
        if is_enough:
            return T("warum")
        more = (
            "warum.immer"
            if morph.always_listens()
            else "warum.frei"
            if morph.maybe_overheard()
            else "warum.countdown"
            if "opus" in morph.config["gehirn"]["modell"] and morph.way != "lokal"
            else ""
        )
        return f"{T('warum')} {T(more) if more else ''}".strip()

    def switch_voice(self, is_on: bool) -> str:
        """ "Stimme aus" / "Stimme an", remembered in [mund] an.

        Off: the speech bubble shows what it would say.
        """
        morph = self.morph
        morph.config["mund"]["an"] = morph.voice.is_on = is_on
        # only the video mode mutes it: so it should talk in the video too, and not just until the
        # next time
        if is_on and morph.voice.muted:
            morph.voice.muted = morph._mute_afterwards = False
            morph.config.values.setdefault("buehne", {})["video_stumm"] = False
            configuration.save_value(
                configuration.ROOT / "einstellungen.toml", "buehne", "video_stumm", False
            )
        configuration.save_value(configuration.ROOT / "einstellungen.toml", "mund", "an", is_on)
        morph.log.write("einstellung", art="stimme", wert=is_on)
        return T("stimme.an" if is_on else "stimme.aus")
