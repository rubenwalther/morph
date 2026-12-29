"""The spoken yes to a whole routine, without the talk key (core/plan_consent.py)."""

import contextlib
import queue
import threading
import time
from types import SimpleNamespace

import pytest
from test_erlaubnis import AN_LEA, Lauf, schlaegt_vor, sendet
from test_karten_wichtig import MUSIK, STILL, UNBEKANNT, VIDEO

from morph.common import texts
from morph.common.texts import T
from morph.core import plan_consent


@pytest.fixture(autouse=True)
def short_pause(monkeypatch):
    texts.set_language("de")
    monkeypatch.setattr(plan_consent, "STOP_PAUSE_S", 0.15)
    yield
    texts.set_language("de")


class Ear(SimpleNamespace):
    """The microphone: when each sentence began, and whether somebody is speaking right now."""

    def __init__(self):
        super().__init__(
            listening=threading.Event(), began_at={}, spoken_over=(), sentences=queue.Queue()
        )
        self.recognising_key = threading.Event()
        self.speaking = self.echo = False
        self._number = 0

    def talking(self):
        return self.speaking

    def echoes(self):
        return self.echo

    def is_recording(self, nr):
        return False

    def deaf(self):
        return False


class TalkKey:
    is_stuck, since = False, None

    def __call__(self):
        return False


class Room:
    """Morph after it has talked a routine through, with somebody in the room."""

    def __init__(self, cards="wichtig", sound=STILL, routine=(AN_LEA,), then=(sendet,)):
        self.run = Lauf(schlaegt_vor(*routine), *then)
        self.morph = self.run.d
        self.morph.config["freigabe"]["karten"] = cards
        self.morph.config["ohr"]["immer_zuhoeren"] = True
        self.morph.ear = Ear()
        self.sound = sound
        self.call = ""
        self.morph.approval_card.listener = SimpleNamespace(
            in_the_room=lambda since: self.sound,
            since=lambda since: self.sound,
            only_in_headset=lambda since: False,
            call_app=lambda: self.call,
            meanwhile=contextlib.nullcontext,
        )
        self.morph.approval_card.key_name = "F9"
        self.morph.talk_key = TalkKey()
        self.count_voice_cuts(self.morph.voice)
        self.spoken_since = []
        self.morph.voice.words_since = lambda when: self.spoken_since
        self.morph.hands.all_windows = lambda: []
        self.run.sagt("Mach den Ablauf Bericht melden")
        self.sentences = 100

    @staticmethod
    def count_voice_cuts(voice):
        """Like the real Voice.silence: whoever announced something can tell it was cut short."""
        silence, voice.cuts = voice.silence, 0

        def still():
            voice.cuts += 1
            silence()

        voice.silence = still

    def hear(self, sentence, ago=0.0, own_voice=False):
        """Spoken without the talk key; it began that many seconds ago."""
        self.sentences += 1
        self.morph.ear.began_at[self.sentences] = time.monotonic() - ago
        now = time.monotonic()
        self.morph.take_sentence(
            sentence, False, own=own_voice, sentence_end=now, number=self.sentences
        )

    def said(self):
        return self.morph.voice.said

    def bubbles(self):
        return [p["text"] for p in self.morph.stage.post if p.get("art") == "sage"]

    def permission(self):
        """The permission of the task that started, or None if none did within a second."""
        for _ in range(100):
            if self.run.d.auftraege[-1][2] is not None:
                self.morph.work.join(5)
                return self.run.d.auftraege[-1][2]
            time.sleep(0.01)
        return None


@pytest.mark.parametrize(
    "sentence",
    ["Ja", "Ja, mach", "Yes, please", "Dirigent, mach", "Dirigent, los", "Dirigent, okay"],
)
def test_a_clear_yes_right_after_the_announcement_starts_it(sentence):
    room = Room()
    room.hear(sentence)
    assert room.said()[-1].startswith("Gut, ich fange an. Ohne Karte: in Slack an «Lea Muster»")
    assert len(room.morph.auftraege) == 1  # not yet: first there is time for a "stop"
    permission = room.permission()
    assert [rule.shown for rule in permission.rules] == ["Lea Muster"]
    assert room.morph.karten.fragen == [] and ("taste", "Return", 1) in room.morph.tools.hands.tat


@pytest.mark.parametrize("sound", [VIDEO, UNBEKANNT])
@pytest.mark.parametrize("sentence", ["Ja", "Dirigent, ja"])
def test_a_yes_that_a_video_may_have_said_does_not_count(sound, sentence):
    room = Room(sound=sound)
    room.hear(sentence)
    assert room.permission() is None and room.morph.plan is not None
    reason = (
        T("karten.ton", programm="Brave") if sound == VIDEO else T("karten.ton_unklar", taste="F9")
    )
    assert reason in room.bubbles() + room.said()
    if sentence == "Ja":  # perhaps not the user at all: Morph shows it, but does not answer aloud
        assert reason not in room.said()


def test_music_needs_the_name():
    room = Room(sound=MUSIK)
    room.hear("Ja")
    assert room.permission() is None and T("karten.musik", programm="Spotify") in room.bubbles()
    room.hear("Dirigent, ja")
    assert room.permission() is not None


@pytest.mark.parametrize("sentence", ["Ja", "Dirigent, ja"])
def test_during_a_call_no_spoken_yes_counts(sentence):
    room = Room()
    room.call = "teams.exe"
    room.hear(sentence)
    assert room.permission() is None
    assert T("plan.in_call", programm="Teams") in room.bubbles() + room.said()


def test_his_own_voice_does_not_count():
    room = Room()
    room.morph.ear.echo = True
    room.spoken_since = [room.said()[-1]]  # "Nach Ihrem Ja geht ohne Karte nur ..."
    room.hear("Dirigent, ja")
    assert room.permission() is None and T("karte.zugleich") in room.said()


def test_a_yes_from_before_the_end_of_the_announcement_is_asked_again():
    room = Room()
    room.hear("Dirigent, ja", ago=5)
    assert room.said()[-1].startswith(T("plan.ask_again")) and "«Lea Muster»" in room.said()[-1]
    assert room.permission() is None
    room.hear("Ja")  # and now it counts, still by voice
    assert room.permission() is not None


def test_after_the_window_a_yes_needs_the_question_again():
    room = Room()
    room.morph.plan.announced_at -= plan_consent.ANSWER_WINDOW_S + 1
    room.morph._awake_until = 0
    before = list(room.said())
    room.hear("Ja")  # perhaps to somebody else in the room
    assert room.permission() is None and room.said() == before
    room.hear("Dirigent, ja")
    assert room.said()[-1].startswith(T("plan.ask_again")) and room.permission() is None
    room.hear("Ja")
    assert room.permission() is not None


@pytest.mark.parametrize(
    "silence",
    [lambda morph: morph.fall_silent(), lambda morph: morph._go_quiet()],
    ids=["talked over", "bubble closed"],
)
def test_an_announcement_cut_short_was_not_heard(silence):
    room = Room()
    morph = room.morph
    morph.voice.speaking.set()
    morph._plan_waits_for_silence(morph.plan)
    silence(morph)
    morph._speaking_changed(False)
    assert morph.plan.announced_at is None
    room.hear("Dirigent, ja")
    assert room.said()[-1].startswith(T("plan.ask_again")) and room.permission() is None


def test_the_time_for_the_yes_begins_when_the_voice_ends():
    room = Room()
    morph = room.morph
    morph.voice.speaking.set()
    morph._plan_waits_for_silence(morph.plan)
    assert morph.plan.announced_at is None
    morph.voice.speaking.clear()
    morph._speaking_changed(False)
    assert (
        time.monotonic() - morph.plan.announced_at < 1
        and morph._awake_until > time.monotonic() + 15
    )


@pytest.mark.parametrize("sentence", ["Stopp", "Dirigent, nein", "Dirigent, warte"])
def test_it_can_be_stopped_before_it_starts(sentence, monkeypatch):
    monkeypatch.setattr(plan_consent, "STOP_PAUSE_S", 0.5)
    room = Room()
    room.hear("Ja")
    room.hear(sentence)
    assert room.permission() is None
    assert (room.morph.plan is None) is (sentence != "Dirigent, warte")


def test_it_waits_while_somebody_speaks_and_gives_up(monkeypatch):
    monkeypatch.setattr(plan_consent, "START_PATIENCE_S", 0.5)
    room = Room()
    room.morph.ear.speaking = True
    room.hear("Ja")
    assert room.permission() is None and T("plan.not_started") in room.bubbles()
    assert room.morph.plan is not None  # a click still starts it


def test_the_key_starts_at_once_also_during_the_pause(monkeypatch):
    monkeypatch.setattr(plan_consent, "STOP_PAUSE_S", 0.4)
    room = Room()
    room.hear("Ja")
    room.run.sagt("Mach")
    assert room.permission() is not None
    time.sleep(0.6)
    assert len(room.morph.auftraege) == 2  # and not a second time


def test_yes_but_is_a_correction():
    room = Room(then=(schlaegt_vor({**AN_LEA, "ziel": "Ben Muster"}),))
    room.hear("Ja, aber an Ben Muster")
    room.morph.work.join(5)
    text, planning, permission = room.morph.auftraege[-1]
    assert planning and permission is None and "Ben Muster" in text


def test_a_video_cannot_correct_the_plan():
    room = Room(sound=VIDEO)
    room.hear("Schreib es an alle im Büro")
    assert len(room.morph.auftraege) == 1 and room.morph.plan.rules is not None


@pytest.mark.parametrize("sentence", ["Ja", "Dirigent, ja"])
@pytest.mark.parametrize("why", ["cards always", "always listen", "chat"])
def test_otherwise_it_needs_the_key_or_a_click(sentence, why, monkeypatch):
    room = Room(cards="immer" if why == "cards always" else "wichtig")
    if why == "always listen":
        room.morph.config["ohr"]["modus"] = "immer"
    elif why == "chat":
        monkeypatch.setattr(type(room.morph.chat), "needs_cards", lambda self: True)
    room.hear(sentence)
    assert room.permission() is None


def test_a_sentence_judged_to_be_meant_never_gives_the_permission():
    """Free listening: Claude decided the sentence was probably for Morph. That is no yes."""
    from morph.safety.card_exemptions import OVERHEARD

    room = Room()
    room.sentences += 1
    room.morph.ear.began_at[room.sentences] = time.monotonic()
    room.morph.take_sentence("Ja", OVERHEARD, number=room.sentences)
    assert room.permission() is None


def test_without_rules_it_says_that_cards_will_come():
    room = Room(routine=())
    room.morph.plan.rules = ()
    room.hear("Ja")
    assert room.said()[-1] == T("plan.starting_with_cards")
    assert room.permission().rules == ()


# -- Found by the review of 2026-12-27 -------------------------------------------------------------
@pytest.mark.parametrize("sentence", ["Okay", "Genau", "Mach schon", "Das meinte ich"])
def test_without_the_name_only_a_clear_yes_counts(sentence):
    room = Room()
    room.hear(sentence)
    assert room.permission() is None and T("plan.clear_yes") in room.bubbles()


@pytest.mark.parametrize("sentence", ["Dirigent, frag nicht mehr", "Dirigent, hör auf zu fragen"])
def test_ask_no_more_is_no_yes_to_the_plan(sentence):
    room = Room()
    room.hear(sentence)
    assert room.permission() is None


def test_a_yes_just_before_the_end_is_not_lost_silently():
    room = Room()
    room.morph.plan.announced_at = time.monotonic()
    room.hear("Ja", ago=1)
    assert room.permission() is None and T("plan.too_early") in room.bubbles()
    room.hear("Soll ich es so machen? Ja", ago=2, own_voice=True)  # both voices in one recording
    assert T("karte.zugleich") in room.bubbles()


@pytest.mark.parametrize("sentence", ["Nein", "Nein, an Ben Muster", "Warte", "Essen ist fertig"])
@pytest.mark.parametrize("speaking", [True, False])
def test_whatever_is_said_before_the_start_calls_it_off(sentence, speaking, monkeypatch):
    monkeypatch.setattr(plan_consent, "STOP_PAUSE_S", 0.4)
    room = Room(then=(None, None))
    room.hear("Ja")
    if speaking:  # Morph is still repeating what it will do
        room.morph.voice.speaking.set()
    room.hear(sentence)
    room.morph.voice.speaking.clear()
    assert room.permission() is None
    assert (room.morph.plan is None) is (sentence == "Nein")


def test_the_echo_of_the_confirmation_does_not_call_it_off(monkeypatch):
    monkeypatch.setattr(plan_consent, "STOP_PAUSE_S", 0.4)
    room = Room()
    room.hear("Ja")
    room.spoken_since = [room.said()[-1]]
    room.hear("Gut ich fange an ohne Karten in Slack an Lea Muster", own_voice=True)
    assert room.permission() is not None


def test_a_no_inside_the_echo_calls_it_off(monkeypatch):
    monkeypatch.setattr(plan_consent, "STOP_PAUSE_S", 0.4)
    room = Room()
    room.hear("Ja")
    room.spoken_since = [room.said()[-1]]
    room.hear("Ohne Karte in Slack an Lea Muster senden nein", own_voice=True)
    assert room.permission() is None


def test_a_sound_during_the_pause_does_not_let_a_correction_pass_unheard(monkeypatch):
    monkeypatch.setattr(plan_consent, "STOP_PAUSE_S", 0.4)
    room = Room()
    room.hear("Ja")
    room.sound = VIDEO
    room.hear("Nein, an Ben Muster")
    assert room.permission() is None


def test_closing_the_bubble_calls_the_start_off():
    room = Room()
    room.hear("Ja")
    room.morph._go_quiet()
    assert room.permission() is None


def test_a_yes_to_a_later_question_is_not_for_the_plan():
    room = Room()
    asked = []
    room.morph.everyday.takes = lambda command, text, *rest: asked.append(text) or True
    room.morph.everyday.offer = (time.monotonic(), "etwas anderes", "", "")
    room.hear("Dirigent, ja")
    room.run.sagt("Ja")  # with the key neither
    assert room.permission() is None and len(asked) == 2


def test_a_question_at_the_very_moment_of_the_plan_counts_as_the_later_one():
    """The clock of Windows moves in steps of 16 ms, so both can carry the same time."""
    room = Room()
    room.morph.everyday.takes = lambda *_: True
    room.morph.everyday.offer = (room.morph.plan.since, "etwas anderes", "", "")
    room.hear("Dirigent, ja")
    assert room.permission() is None


def test_a_deaf_microphone_is_not_silence(monkeypatch):
    monkeypatch.setattr(plan_consent, "START_PATIENCE_S", 0.5)
    room = Room()
    room.hear("Ja")
    room.morph.ear.deaf = lambda: True
    assert room.permission() is None and room.morph.plan is not None


def test_a_stop_while_the_routine_starts_is_not_erased():
    """The start of a task clears the stop. One that came after the yes must survive that."""
    room = Room()
    morph = room.morph
    begin = morph._plan_begins

    def stopped_right_then(plan, text, **more):
        morph.emergency_stop()
        begin(plan, text, **more)

    morph._plan_begins = stopped_right_then
    room.hear("Ja")
    time.sleep(0.6)
    morph.work.join(5)
    assert morph.stop.is_set() and ("taste", "Return", 1) not in morph.tools.hands.tat


def test_if_the_start_fails_morph_says_so(monkeypatch):
    unhandled = []
    monkeypatch.setattr(threading, "excepthook", unhandled.append)
    room = Room()

    def broken(*args, **kwargs):
        raise RuntimeError("broken")

    room.morph._plan_begins = broken
    room.hear("Ja")
    assert room.permission() is None and len(unhandled) == 1
    assert T("plan.not_started") in room.bubbles()


def test_a_task_that_came_without_the_name_says_so_to_claude():
    from morph.tools.task_context import UNCALLED

    room = Room()
    assert UNCALLED not in room.morph.tools.knowledge_text()
    room.morph.tools.card_policy.without_name = lambda: True
    assert UNCALLED in room.morph.tools.knowledge_text()
