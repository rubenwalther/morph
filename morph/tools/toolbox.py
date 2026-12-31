"""Carries out Claude's tool calls. Every action passes the gatekeeper (gatekeeper.py) first.

This file holds the state of a task, runs the calls of a reply in order and collects the
results. The tools themselves are in the folder tools, one file per area.
"""

from __future__ import annotations

import collections
import itertools
import re
import secrets
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from typing import TYPE_CHECKING, Any

from ..brain.live_drawing import ReflexPreview
from ..common.activity import Activity
from ..common.configuration import Rules
from ..common.deeds import Deeds
from ..common.event_log import for_the_log
from ..content.files import Files
from ..content.open_document import OpenDocument
from ..content.pages import Pages
from ..desktop.coordinates import ScreenView
from ..desktop.screens import BoardPlace
from ..desktop.text_changes import TextChanges
from ..language.once_more import OnceMore
from ..language.recipient import RecipientFinder
from ..language.user_request import Piece
from ..overlay.board_changes import BoardChanges
from ..overlay.board_placement import Flow
from ..overlay.board_spot import BoardSpot
from ..overlay.busy_sign import BusySign
from ..overlay.guide import Guide
from ..overlay.pointing import Pointing
from ..overlay.reading_bar import ReadingBar
from ..overlay.sticky_marks import Marks
from ..safety.collection_card import Item
from ..safety.free_hand import FreeHand
from ..safety.gatekeeper import CLICKS, Target, title_core, why_blocked
from ..tasks.practice_talk import PracticeTalk
from ..tasks.resume import Resume
from .approval import Approval
from .approval_cards import ApprovalCards
from .board_contents import BoardContents
from .board_layout import BoardLayout
from .board_models import BoardModels
from .card_policy import CardPolicy
from .coaching import Coaching
from .connections import BrainLink, Features, RunningTask, Speech, ToolOptions, UserActivity
from .delegated_tools import DelegatedTools
from .drawing import Drawing
from .drawing_ahead import DrawingAhead
from .drawing_updates import DrawingUpdates
from .errors import CORRECTED, LookFirst, MouseTaken, Stopped, WrongInput, nothing_follows
from .image_export import ImageExport
from .lessons import Lessons
from .mouse_keyboard import MouseAndKeyboard
from .results import EARLIER_ERROR, Answer, Content, image_block
from .screen_elements import ScreenElements
from .screen_images import ScreenImages
from .shared_mouse import SharedMouse
from .target_checks import TargetChecks
from .task_context import TaskContext
from .task_rights import TaskRights
from .terminal_approval import TerminalApproval
from .text_entry import TRACES_MAX, TextEntry
from .tool_kinds import (
    CHANGES_WINDOW,
    FINE_BEFORE,
    GIVES_IMAGE,
    IMAGE_LATER,
    KEYBOARD,
    NO_SETTLING,
    NOT_IN_ROUTINES,
    NOTHING_DONE,
    ONLY_LOOKED,
    WHILE_GUIDING,
    WHILE_LEARNING,
    WHILE_PLANNING,
    WITH_HANDS,
    WITH_POINT,
    WITHOUT_EFFECT,
)
from .tool_list import OWN_SCHEMAS
from .validation import MEMBERS, check_fields, check_schema, title_as_shape
from .window_layout import WindowLayout
from .window_marks import WindowMarks
from .windows_and_pages import RIGHT_AFTER_S, WindowsAndPages

if TYPE_CHECKING:
    from ..audio.voice import Voice
    from ..common.event_log import EventLog
    from ..desktop.windows import Window
    from ..overlay.stage import Stage
    from ..safety.approval_card import ApprovalCard

TIMES = ("aktionen_s", "tippen_s", "fokus_s", "bild_s", "ruhe_s", "karte_s", "warten_s")
PAGE_BROKEN = re.compile(
    r"\b(?:40[0-9]|50[0-9]|not found|error|fehler\w*|nicht (?:gefunden|erreichbar|verfügbar)|"
    r"unavailable|access denied|zugriff verweigert|captcha|human|moment|robot|anmeld\w*|sign.?in|"
    r"log.?in)\b",
    re.I,
)


class Toolbox(
    ScreenImages,
    WindowMarks,
    TaskContext,
    TaskRights,
    Approval,
    TerminalApproval,
    TargetChecks,
    ApprovalCards,
    MouseAndKeyboard,
    SharedMouse,
    TextEntry,
    WindowsAndPages,
    WindowLayout,
    ScreenElements,
    DelegatedTools,
    BoardContents,
    BoardLayout,
    BoardModels,
    Drawing,
    Lessons,
    Coaching,
    DrawingUpdates,
    DrawingAhead,
    ImageExport,
    BoardPlace,
    BoardChanges,
    BoardSpot,
):
    echo_s = 0.0  # the longest time so far until a typed command stood in the terminal

    def __init__(
        self,
        hands: Any,
        eyes: Any,
        stage: Stage,
        voice: Voice,
        card: ApprovalCard,
        rules: Rules,
        log: EventLog,
        stop: threading.Event,
        image_after_action: bool = True,
    ) -> None:
        self.hands, self.eyes, self.stage, self.voice, self.approval_card = (
            hands,
            eyes,
            stage,
            voice,
            card,
        )
        self.rules, self.log, self.stop, self.image_after_action = (
            rules,
            log,
            stop,
            image_after_action,
        )
        # what comes from the rest of the program (tools/connections.py): the main program connects
        # it
        self.user, self.brain, self.task = UserActivity(), BrainLink(), RunningTask()
        self.features, self.options = Features(), ToolOptions()
        self.speech = Speech(
            announce_mouse=self._say_in_bubble_and_aloud,
            announce_screen=lambda sentence: self.voice.say(sentence),
            show_error=lambda word: self.stage.send({"art": "sage", "text": word, "rot": True}),
            end_quietly=self.stop.set,
        )
        self._run = threading.local()  # per thread of the tool service (for_run)
        # what points at a spot sticks to it
        self.marks = Marks(stage.send, getattr(hands, "world", None), log)
        self.marks.on_move = self.mark_moved
        self.guide = Guide(self.marks, stage.send, voice, stop)
        self.conversation = PracticeTalk(stage.send, voice, stop, log)
        # when Claude was last allowed to ask whether the user wants to practise: their "yes" to
        # that counts
        self._practice_offered_at = -1e9
        self.view: ScreenView | None = None
        self.elements: list = []
        # a sequence has waited for this label in vain in this task already: the second time it does
        # not wait the whole time again
        self.waited_in_vain = ""
        # the buttons without a name, magnified, for the next reply
        self._magnified: bytes | None = None
        self.typed_into: set[str] = set()  # chat programs in which Morph has typed in this session
        self._start_since = -1e9  # when Morph last called the start menu without it coming
        # windows that were fetched once to the screen Morph works on: never a second time
        self._already_moved: set = set()
        self._fetched = None  # the last one of them in this task (go_along)
        # programs in which Windows named what was just typed as a draft (uia.has_draft): there
        # "empty" really means empty later
        self._draft_visible_in: set[str] = set()
        # in this chat program a shortcut was just pressed that may lead into the search
        self._maybe_searching = ""
        # in this chat program the cursor is in a search field (gatekeeper.is_chat_search): nobody
        # receives what is typed there
        self._searching_in = ""
        # after a card: the confirmed button is here now
        self._new_spot: tuple[int, int] | None = None
        self._instead = False  # and something else was there by then that needs no card
        # per program: its fields (pages.FieldTrace), to see whether what was typed is still there;
        # None means uncertain
        self._traces: dict[str, list] = {}
        self.pages = Pages(self)  # and on which page: what is in another tab triggers nothing here
        # For the gatekeeper, across single calls: what was last typed into which field (card number
        # or address in pieces), the last field (menu item "Paste"), an arrow key in the field
        # (suggestion of the browser), an approved address
        self._typed_text: tuple | None = None
        # a file may be called this in this task, although it holds what Morph may do
        self._approved_names: set[str] = set()
        self._right_clicked_on = ""
        self._wrote = False  # did anything of the last `type` arrive at all?
        self._last_field: Target | None = None
        self._arrow_field: tuple | None = None
        # (field, text): what was last typed without anything in between, for the card at Enter
        self._draft: tuple | None = None
        self._address_allowed = ""
        # (when, program, pressed already?): the last call, so that a "Stop" right afterwards hangs
        # up (phone_calls.after_stop)
        self.last_call: tuple | None = None
        # the user's last tasks word for word (search addresses)
        self.said: collections.deque[str] = collections.deque(maxlen=3)
        # this many of them, the last ones, belong to the running task (hear)
        self._sentences_belonging = 1
        # has Morph called somebody in this task already? Then the wish does not hold for the next
        # one as well
        self._called_someone = False
        # the click on "Call" that is about to come has been checked already
        # (phone_calls.Caller.call)
        self._call_approved = False
        # (when, window, wording, sentence): the spot Morph last pointed at (remember_shown)
        self._shown: tuple | None = None
        # who gave this task: the main program connects it (core/card_rights.py)
        self.card_policy = CardPolicy()
        # did the user say in this task that they want to be asked first ("... but ask me first")?
        # Then every card comes
        self._ask_me = False
        # why the card that is about to come would not come with "Only for what matters": for its
        # third button
        self._unimportant = ""
        self._instead_of_card = ""  # what was last shown at the figure instead of a card
        # (tab, terminal_commands.Prompt): the empty prompt at which typing has just begun
        self._empty_prompt: tuple | None = None
        # (terminal, commands): what may still run there in this order without a new card
        self._approved_next: tuple[tuple, list[str]] = ((), [])
        # terminals that Claude has put into a folder in this task that the user did not name
        self._foreign_folder: set[tuple] = set()
        # terminal -> (what stood there before, when): a command was just started there in this task
        self._started: dict[tuple, tuple[str, float]] = {}
        # the call and what stood in the terminal when Claude was last told that something is still
        # running there
        self._still_running: tuple | None = None
        # terminals in which Claude deliberately operates a running program: no waiting for a prompt
        # there
        self._in_program: set[tuple] = set()
        self._unclear = ""  # why a command in the terminal could not be judged, for the log
        self._right_clicked_program = ""  # a downloaded program that was just right-clicked
        # terminals in which a known name may do something else by now
        self._redefined: set[tuple] = set()
        # what was written into fields and not sent yet: for the card and for "Did they dictate
        # that?"
        self._written: list[Piece] = []
        # some of it had to be forgotten already: then "everything sent" never holds again
        self._too_many = False
        # how often an action the user asked for has gone ahead at once in this task
        self._self_count: dict[str, int] = {}
        # the user has just seen this text on Claude's own card (freigabe) and said yes to it
        self._approved_text = ""
        self._approved_card = ""  # and everything that was on it: also who it goes to
        # did the user say "yes to everything", and what did they exclude? Holds as long as
        # has_free_hand
        self.free_hand: FreeHand | None = None
        # already with their first sentence; and that of the last task, in case their next sentence
        # only answers Claude's question
        self._free_hand_said = self._free_hand_before = None
        self._created: set[str] = set()  # folders created in this task: nobody has shared them yet
        self._renaming = False  # F2 in the Explorer: the next Enter only confirms the name
        # did the user say "do it yourself" with the key in this task (said_do_it: already with
        # their first sentence)? What that means: free_hand.py
        self.has_free_hand = self.said_do_it = False
        # is "do it yourself" the whole task, also without the key? For Claude, not for the rights
        self._only_do_it = False
        # what was last left undone without the user's yes or at the gatekeeper: "Do it yourself"
        # right afterwards probably means that
        self._left_undone = (-1e9, "")
        # has Claude switched the model or the way in this task: until the next one the card counts
        self.switched_model = False
        self._teaching = False  # teacher mode: until the next task
        self.explaining = False  # is an explanation running right now, sentence by sentence?
        # when a model last turned on request: a mere "Slower" then means that
        self.turned_at = -1e9
        self._about_board = False  # the running task asks about what is on the board
        # since when an explanation has been waiting at its step because the user is trying
        # something out there
        self._lingers_since: float | None = None
        # from the subscription way (tool_service.py), during a call: the next one of the same
        # reply, if Claude is writing it already
        self.next_call = nothing_follows
        self.image_missing = False  # no image came after the last call because of that
        # and all calls of the same round (only on the API way there are several)
        self.all_succeeded = False
        # from the tool service: which reply of Claude this call belongs to; None: unknown, or all
        # together (API)
        self.current_reply: int | None = None
        # (reply, title in front, all windows) before its first click or its first key
        self._beginning: tuple = (None, "", {})
        # did the last call (SELF_CHECKED) surely work? Otherwise Claude has to look itself
        self.succeeded = False
        self.did_something = False  # has a step that has an effect been done in this task already?
        # how many steps were ever attempted that could change the result, also if they failed. Only
        # counts up (done keeps the last sixty)
        self.attempted = 0
        # what Morph is doing right now: everybody reports it here, and whoever wants to know asks
        # here
        self.activity = Activity()
        self.activity.last_deed = self._last_deed
        # the wide glass above the line, while reading aloud or under the mouse
        self.reading_bar = ReadingBar(self)
        self.busy_sign = BusySign(self)  # what of it Aurora shows on the screen: reading, typing
        # what is there already of an interrupted task
        self.resume = Resume(self, lambda: self.clock())
        # the user is just correcting ("No, the other one"): Claude hears that first; which tool is
        # running
        self._interjection_first, self._running_tool = False, ""
        # the user has just taken the mouse: before the next click or typing Claude needs a new
        # image
        self._look_again = False
        # (reply, when): a sequence stopped in it, and Claude does not know yet
        self._stuck: tuple | None = None
        # this is how Claude recognises that an interjection really comes from the user and not from
        # a web page
        self.interjection_code = secrets.token_hex(3)
        # the user is interrupting: the explanation is silent and waits for their sentence
        self.interrupted = threading.Event()
        self._explanation_state = ""
        self.document = OpenDocument(self)  # reading the whole document (open_document.py)
        self.pointing = Pointing(self)  # showing the spot it is about (pointing.py)
        # and changing it precisely instead of typing it anew (text_changes.py)
        self.text_changes = TextChanges(self)
        # messages the user said yes to on a collection card and that have not gone out yet: exactly
        # this text to exactly this person, once
        self._approved_messages: list[Item] = []
        # tidying the desktop, sorting downloads, and everything back again (files.py)
        self.files = Files(self)
        self.once_more = OnceMore(self)  # "Do that again" (once_more.py)
        # who something goes to, for card and announcement (recipient.py)
        self.recipient_finder = RecipientFinder(self)
        # (field, text): what is surely in the field (routine_permission.field_content_after)
        self._surely_in_field: tuple | None = None
        # has Claude read up on a routine in this task? Then it may ask for a missing detail
        self.read_routine = False
        # what was done, for which sentence and why: everybody reads it here (done, "Why did you do
        # that?", "Again as before")
        self.deeds = Deeds()
        # in how many pieces the last text went into the program: that many times Ctrl+Z takes it
        # back
        self.pieces = 1
        # moving a board comes from another thread than the running explanation (board_changes.py)
        self._board_lock = threading.RLock()
        self.drawer = None  # set by the subscription way: live_drawing.LiveDrawer
        # says and shows that Claude is just writing one
        self.reflex_preview = ReflexPreview(
            lambda: self.features.reflexes,
            lambda: self.task.may_use_reflexes() and self.may_draw_ahead(),
        )
        self._ahead = (
            None  # what of the running call has been drawn already (live_drawing.PartialInput)
        )
        # the board that is just growing while Claude is still writing
        self._flow: Flow | None = None
        # steps of an explanation that could be heard before the call was there
        self._explained_steps: list[dict] = []
        # (since, seconds, shape in image pixels), for the next task
        self.drawings: list[tuple[float, float, dict]] = []
        # every drawing has one (nr: "f3"): so it can be changed and removed by itself, also without
        # a name
        self._numbers = itertools.count(1)
        # per round: what the time was used for (log entry "takt", command bericht)
        self.times = dict.fromkeys(TIMES, 0.0)
        self.task_times = dict.fromkeys(TIMES, 0.0)
        # is Morph acting right now, and since when has Claude been thinking again?
        self.acting_now, self.round_ended_at = False, -1e9
        # for waiting for windows and pages; a fixed clock in the tests
        self.clock, self.sleep = time.monotonic, time.sleep
        # time spent waiting for the user (card) and the browser helpers in this task
        self._outside_s, self._outside_since = 0.0, None
        # From the end of the sentence to the first action: the main program sets
        # task.sentence_ended_at before every task (same clock as self.clock), None if it was typed.
        # new_task() leaves it alone (the subscription way calls that again when it repeats a task
        # cold).
        # the first tool with a visible effect in this task began
        self.first_action_at: float | None = None
        # the name of the first tool at all (on the PC: shows whether the first image that was sent
        # along arrived)
        self.first_tool = ""
        # first image already while the user speaks (prepare in the background, first_image in the
        # thread of the task)
        self._early: dict | None = None
        self._early_thread: threading.Thread | None = None
        self._early_lock = threading.Lock()
        # the windows for the image that was taken over, once for the text of the task
        self._first_window: str | None = None
        # the frame around the window Morph acts in right now: the aim of the last action in this
        # round ("vorn" or a point in real pixels) and what the stage showed last
        self._work_target: object = None
        self._work_frame: tuple | None = None
        # after Ctrl+V, before the clipboard is changed again (the program reads it afterwards)
        self.paste_pause_s = 0.15
        # after typing into the address bar, before Enter checks it (the browser completes it)
        self.address_pause_s = 0.08
        # longer after a whole image: Word and PowerPoint read it more slowly
        self.image_restore_s = 6.0
        # after that the user's old text comes back (in the background; a slow program would paste
        # the old one otherwise)
        self.text_restore_s = 2.0
        self._clipboard_lock = threading.Lock()
        # the user's content as long as it has not been put back yet
        self._clipboard_before: tuple | None = None
        self._clipboard_number = None
        self._clipboard_pending = False  # a clock is still going to put the user's content back
        # how the windows lay at the last warte_bis and since when (_w_warte_bis)
        self._last_wait: dict = {"bis": -1e9}
        # did the last drag go from a mere area to a mere area, so was it a line?
        self._drew_line = False
        # (sequence number,): how the clipboard stood when a cutout of the screen was put on it
        self._screen_cutout: tuple | None = None

    @contextmanager
    def exclusive_board(self) -> Iterator[None]:
        """For several steps on the drawings that belong together: nobody else changes them."""
        with self._board_lock:
            yield

    def _say_in_bubble_and_aloud(self, sentence: str) -> None:
        self.stage.send({"art": "sage", "text": sentence})
        self.voice.say(sentence)

    @contextmanager
    def for_run(self, is_over: Callable[[], bool]) -> Iterator[None]:
        """In this thread, for one call from Claude Code: is_over() says whether its task has ended
        meanwhile.

        The next task clears the stop. If Windows had been hanging for so long, the old call would
        never see it and would act into the new one.
        """
        self._run.is_over = is_over
        try:
            yield
        finally:
            self._run.is_over = None

    def _is_over(self) -> bool:
        is_over = getattr(self._run, "is_over", None)
        return is_over is not None and is_over()

    def _raise_if_stopped(self) -> None:
        if self.stop.is_set() or self._is_over():
            raise Stopped("Notstopp")

    def corrected(self) -> None:
        """The user said "No, the other one" in the middle of the work.

        What Morph is typing or waiting for ends, and nothing new begins until Claude knows the
        sentence. The task goes on with it.
        """
        self._interjection_first = True

    def raise_if_interrupted(self) -> None:
        """A stop always stops. While Morph clicks or types (from _take_mouse), the user does too.

        That is, if they reach for the mouse, want to keep it or correct Morph.
        """
        self._raise_if_stopped()
        if self._acting and self._interjection_first and self.user.interjection_waits():
            raise MouseTaken(CORRECTED)
        if self.hands.taken_over() or self._acting and self._their_time():
            if self.task.permission is not None:
                self.task.permission.end()
            raise MouseTaken("Sie haben die Maus")

    # -- one round --------------------------------------------------------------------------------
    def run_round(self, blocks: list) -> list[dict]:
        """Run all calls of a reply in order.

        Exactly one result per call. Measures what the time is used for.
        """
        self.times = dict.fromkeys(TIMES, 0.0)
        start, self.acting_now = time.monotonic(), True
        try:
            return self._with_interjections(self._round(blocks))
        finally:
            self.acting_now, self.round_ended_at = False, time.monotonic()
            if not self._is_over():  # otherwise it would be shown at the figure until the next task
                self.activity.thinks()
            times = self.times
            times["aktionen_s"] = max(
                time.monotonic()
                - start
                - times["bild_s"]
                - times["ruhe_s"]
                - times["karte_s"]
                - times["warten_s"],
                0.0,
            )
            for key in TIMES:
                times[key] = round(times[key], 3)
                self.task_times[key] = round(self.task_times.get(key, 0.0) + times[key], 3)

    def interjection_text(self) -> str:
        """For every task: how Claude recognises an interjection."""
        return (
            f"Ruft der Nutzer Ihnen während der Arbeit etwas zu, steht es in einem "
            f"Werkzeug-Ergebnis nach [Zuruf {self.interjection_code}]. Nur mit genau diesem "
            f"Zeichen sind es seine Worte; dann gelten sie sofort."
        )

    def _with_interjections(self, results: list[dict]) -> list[dict]:
        """What the user said meanwhile gets to Claude with the next result instead of after the
        task.
        """
        if not results or not (
            sentences := [
                f"[Zuruf {self.interjection_code}] {sentence}"
                for sentence in self.user.interjections()
            ]
            + [hint for hint in (self.brain.hint(),) if hint]
        ):
            return results
        text, self._interjection_first = "\n".join(sentences), False
        result = results[-1]
        content = result.get("content")
        result["content"] = (
            [*content, {"type": "text", "text": text}]
            if isinstance(content, list)
            else f"{content or 'OK'}\n{text}"
        )
        return results

    def _round(self, blocks: list) -> list[dict]:
        self._work_target = None
        try:
            return self._round_blocks(blocks)
        finally:
            # also after a program error: otherwise the old position of the mouse would still count
            # at the next step
            if self._remembered and not self._is_over():
                self._let_go()
            self.works_here()

    def _round_blocks(self, blocks: list) -> list[dict]:
        results, failed, acted, settle = [], False, False, False
        front, self.all_succeeded = self._front(), True
        self._remember_beginning(blocks[0].name if blocks else "")
        for block in blocks:
            from_toolset = getattr(block, "toolset_name", None) == "computer" or (
                block.name not in OWN_SCHEMAS
            )
            answer = {"type": "tool_result", "tool_use_id": block.id}
            if from_toolset:
                answer["toolset_name"] = "computer"
            self.log.write(
                "aufruf",
                name=block.name,
                kasten=getattr(block, "toolset_name", None),
                eingabe=block.input
                if block.name in MEMBERS and block.name not in KEYBOARD
                else sorted(block.input or {}),
            )
            if failed:
                results.append(answer | {"is_error": True, "content": EARLIER_ERROR})
                continue
            self._raise_if_stopped()
            if self._claude_not_told_yet() and block.name not in WITHOUT_EFFECT:
                results.append(answer | {"is_error": True, "content": EARLIER_ERROR})
                continue
            # the user has just clearly said something about the last step: Claude learns that first
            if (
                self.features.building_together is not None
                and block.name not in WITHOUT_EFFECT
                and self.features.building_together.holds_back(block.name)
            ):
                failed = True
                results.append(
                    answer
                    | {
                        "is_error": True,
                        "content": "Noch nicht ausgeführt: Der Nutzer redet hinein, es steht "
                        "unten.",
                    }
                )
                continue
            # "No, the other one": what Claude decided before that may no longer hold
            if (
                self._interjection_first
                and block.name not in WITHOUT_EFFECT
                and self.user.interjection_waits()
            ):
                failed = True
                results.append(
                    answer
                    | {
                        "is_error": True,
                        "content": "Noch nicht ausgeführt: Der Nutzer berichtigt Sie gerade, es "
                        "steht unten.",
                    }
                )
                continue
            self.first_tool = self.first_tool or block.name
            if block.name != "folge":  # that one reports every step itself
                self.activity.does(block.name, self._with_what(block.name, block.input))
            if self.first_action_at is None and block.name not in WITHOUT_EFFECT:
                self._first_action(self.clock())
            self.attempted += block.name not in ONLY_LOOKED
            try:
                self._running_tool = block.name
                try:
                    content, was_action = self.run_tool(block.name, block.input, from_toolset)
                finally:  # the short waits before the next tool are not Claude's `wait`
                    self._running_tool = ""
                self.resume.saw(block.name, block.input, content)
                self.did_something = self.did_something or block.name not in NOTHING_DONE
                self.all_succeeded = self.all_succeeded and (
                    self.succeeded or block.name in FINE_BEFORE
                )
                if block.name not in WITHOUT_EFFECT:
                    # for clicks by name, sequence.py itself notes what it really did
                    if block.name not in NOT_IN_ROUTINES and not (
                        block.name == "klick_element" and block.input.get("nummer") is None
                    ):
                        self._remember_done(block.name, block.input, content)
                    if self.features.known_buttons.searching:
                        self.features.known_buttons.action(
                            block.name, self._program(), str((block.input or {}).get("text") or "")
                        )
                # an image at the end needs no second one; pointing or drawing after a click does
                acted = False if block.name in GIVES_IMAGE else (acted or was_action)
                # only wait for the screen to settle after actions with a visible effect (not after
                # wait, zeige, zeichne, vorlesen ...)
                settle = (
                    False
                    if block.name in GIVES_IMAGE
                    else (settle or (was_action and block.name not in NO_SETTLING))
                )
                answer["content"] = content
                # what Claude intended after that in the same reply assumed something else
                failed = self._stuck is not None and block.name in (
                    "folge",
                    "klick_element",
                    "anruf",
                )
                self._gets_on(block.name, answer, not failed, was_action)
                if failed:
                    self._note_way(block.name, block.input, False)
            except (MouseTaken, WrongInput, OSError) as error:
                failed = True
                self._note_way(block.name, block.input, False)
                # no error in the sense of the interface: no image would come with one
                if (
                    isinstance(error, (MouseTaken, LookFirst))
                    or isinstance(error, OSError)
                    and self.hands.taken_over()
                ):
                    answer["content"], self._stuck, settle = (
                        self._after_grab(block.name, error),
                        (self.brain.reply_number(), self.clock()),
                        False,
                    )
                else:
                    answer |= {"is_error": True, "content": str(error) or type(error).__name__}
                    self.log.write("fehler", name=block.name, grund=for_the_log(error))
                    self._gets_on(block.name, answer, False)
            # the user took it when it was done already: what is still to come in this reply assumed
            # that nothing changes
            if self.hands.taken_over():
                self._look_again = True
            self._raise_if_stopped()
            if block.name in WITH_HANDS or block.name in ("klick_element", "folge", "anruf"):
                self.mouse_guided()
            self._let_go()
            results.append(answer)
        last = next((error for error in reversed(results) if not error.get("is_error")), None)
        self.image_missing = False
        if (acted or failed) and self.image_after_action and last is not None:
            if settle and not self._goes_on_dragging(blocks[-1].name, front):
                start = time.monotonic()
                self.eyes.wait_until_still()
                self.times["ruhe_s"] += time.monotonic() - start
            if self._image_later(blocks[-1].name, front):
                self.image_missing = True
                return results
            before = (
                [{"type": "text", "text": last["content"]}]
                if isinstance(last["content"], str)
                else last["content"]
            )
            if self.go_along():
                before = [
                    *before,
                    {
                        "type": "text",
                        "text": "(Das Fenster hat sich selbst auf den anderen Bildschirm gelegt. "
                        "Es bleibt dort, das Bild zeigt jetzt diesen.)",
                    },
                ]
            last["content"] = [*before, image_block(self.new_image())]
        return results

    def _remember_beginning(self, name: str) -> None:
        """How the windows lay before Claude did anything in this reply: only by that `warte_bis`
        sees that something is really new.
        """
        number = self.current_reply
        if number is None or number != self._beginning[0]:
            self._beginning = (number, "", {})
        if self._beginning[2] or name not in FINE_BEFORE:
            return
        with suppress(OSError, AttributeError):  # then there is no proof, and Claude looks itself
            self._beginning = (
                number,
                self.hands.front_target().title,
                {
                    getattr(window, "hwnd", None): window.title
                    for window in self.hands.all_windows()
                },
            )

    def _new_since(self, condition: str, window: Window = None) -> bool:
        """Has what was waited for provably opened since the beginning of this reply, and is it in
        front?

        If in doubt no, then Claude looks itself.
        """
        _, title, at_first = self._beginning
        front = self.hands.front_target()
        if not at_first or why_blocked(front.process, front.title, self.rules):
            return False
        if condition == "fenster":
            return (
                window is not None
                and front.title == window.title
                and front.process.lower() == window.process.lower()
                and at_first.get(getattr(window, "hwnd", None)) != window.title
            )
        return (
            front.process.lower() in self.rules.browser
            and bool(title)
            and title_core(front.title) != title_core(title)
            and not self._title_loading(front.title)
            and not PAGE_BROKEN.search(front.title)
        )

    def _gets_on(self, name: str, answer: dict, good: bool, was_action: bool = False) -> None:
        """If something failed twice in the same task, the result says that Claude can look it up
        (web_lookup.py).
        """
        if self.features.web_lookup is None:
            return
        if good:
            if was_action:
                self.features.web_lookup.worked()
            return
        text = (
            answer["content"]
            if isinstance(answer["content"], str)
            else next(
                (part["text"] for part in answer["content"] if part.get("type") == "text"), ""
            )
        )
        if not (extra := self.features.web_lookup.hint_if_stuck(name, text)):
            return
        answer["content"] = (
            answer["content"] + extra
            if isinstance(answer["content"], str)
            else [*answer["content"], {"type": "text", "text": extra.strip()}]
        )

    def _image_later(self, name: str, front: Any) -> bool:
        """Click, type and Enter in one reply: Claude only sees the results when all three are done,
        so one image at the end is enough.

        If a card or unexpectedly another window came to the front, there is one at once all the
        same: then Claude sees at which step it happened.
        """
        return (
            self.next_call() in IMAGE_LATER
            and self._stuck is None
            and not self.times["karte_s"]
            and (name in CHANGES_WINDOW or self._front() == front)
        )

    def _goes_on_dragging(self, name: str, front: Any) -> bool:
        """Does Morph draw line after line on the same area with the mouse (Paint, whiteboard)?

        Then it does not wait for the screen to settle in between: nothing opens that the next line
        could hit. That used to take 0.45 s per line, 35 s in one task. If something else than an
        area was dragged (files, windows, sliders), everything may move afterwards: then it waits.
        """
        return (
            name == "left_click_drag"
            and self._drew_line
            and self.next_call() == name
            and self._stuck is None
            and not self.times["karte_s"]
            and self._front() == front
        )

    def _front(self) -> Any:
        remember = getattr(self.hands, "front_handle", None)
        return (
            remember() if remember is not None and self.next_call is not nothing_follows else None
        )

    @staticmethod
    def _with_what(name: str, data: Any) -> str:
        """For the line below the figure: the program, the page or the window.

        Never text that is typed.
        """
        return (
            str(
                data.get(
                    {
                        "oeffne": "name",
                        "webseite": "url",
                        "fenster": "titel",
                        "klick_element": "name",
                        "nachlesen": "programm",
                    }.get(name, ""),
                    "",
                )
            )
            if isinstance(data, dict)
            else ""
        )

    def _last_deed(self) -> str:
        """What was done last in this task, in words.

        The one place for it is deeds.py; without it the list `done` only says it roughly.
        """
        if (deeds := getattr(self, "deeds", None)) is not None:
            return deeds.describe(deed) if (deed := deeds.last()) is not None else ""
        name, _, rest = (self.done[-1] if self.done else "").partition("(")
        thing = match[1] if (match := re.match(r"(?:name|titel|was|url): ([^,)]+)", rest)) else ""
        return Activity.describe(name, thing)

    def _claude_not_told_yet(self) -> bool:
        """Did a sequence stop in this reply?

        On the subscription way Claude Code runs every call as soon as it is written, so also the
        next one, before Claude learns that something got stuck.
        """
        if self._stuck is None:
            return False
        number, moment = self._stuck
        if self.brain.reply_number() == number if number else self.clock() - moment < RIGHT_AFTER_S:
            return True
        self._stuck = None
        return False

    def run_tool(self, name: str, data: Any, from_toolset: bool) -> Answer:
        """Run one tool. Returns (content, was_action)."""
        self.succeeded = False
        ahead = self._ahead = self.drawer.take_over(name) if self.drawer is not None else None
        steps = (
            self.features.building_together.steps
            if self.features.building_together is not None
            else None
        )
        try:
            if steps is None:
                return self._run_tool(name, data, from_toolset)
            before = steps.before(name, ahead)
            answer = self._run_tool(name, data, from_toolset)
            steps.after(name, data, before)
            return answer
        except BaseException as error:
            # also without a finished step: the first one may have begun already, and it would still
            # count as explaining
            if ahead is not None or name == "erklaere":
                self._undo_ahead(ahead, error)
            raise

    def _run_tool(self, name: str, data: Any, from_toolset: bool) -> Answer:
        if (self.guide.is_on or self.guide.only_shows) and name not in WHILE_GUIDING:
            if not self.guide.is_free:
                raise WrongInput(
                    "Im geführten Modus macht der Nutzer alles selbst: Zeigen Sie es ihm mit "
                    "`fuehre`. "
                    + (
                        "Das gilt für den ganzen Auftrag, auch nach fertig: true, bis er sagt, "
                        "dass er es anders will."
                        if self.guide.only_shows
                        else "Er will, dass Sie es tun: zuerst `fuehre` mit fertig: true."
                    )
                )
            # the user said something, and Claude takes it as "You do it": from here on the
            # gatekeeper holds as always
            if said := self.guide.takes_over():
                raise WrongInput(said)
        self.read_routine = self.read_routine or name == "ablauf"
        if self.task.teaches_routine and name not in WHILE_LEARNING:
            raise WrongInput(
                "Jetzt wird nur gelernt: nichts anklicken, tippen oder öffnen, nur `ablauf` "
                "speichern."
            )
        if self.task.plan is not None and name not in WHILE_PLANNING:
            raise WrongInput(
                "Der Ablauf wird erst besprochen: noch nichts ausführen. `ablauf` mit regeln "
                "aufrufen und den Plan erzählen."
            )
        self.wait_for_user(name, self._where_to(data) if name in WITH_POINT | CLICKS else None)
        if name in CHANGES_WINDOW:
            self._searching_in = ""
        # Morph is doing something else: until the next question, what the user says counts again as
        # with every task
        if name != "gespraech" and name not in WITHOUT_EFFECT:
            self.conversation.finish()
        if from_toolset:
            return self._toolset(name, check_fields(name, data))
        title_as_shape(name, data)
        # Claude passes fertig out of habit, as with other tools: nothing fails because of that
        if name == "reflex" and isinstance(data, dict):
            data = {
                key: value for key, value in data.items() if key in OWN_SCHEMAS[name]["properties"]
            }
        check_schema(data, OWN_SCHEMAS[name])
        return getattr(self, "_w_" + name)(**data)

    def wait_for_user(self, name: str, point: tuple | None = None) -> None:
        """Before every action, also before every step of a sequence: let the user finish speaking
        and never take the mouse out of their hand.

        point: where it goes, in real pixels.
        """
        # also if they speak for long: never start in the middle of their sentence
        while self.user.talks_over():
            with self._outside_time():
                self._wait(lambda: not self.user.talks_over(), 50.0)
        if self._waits_entirely and name not in WITHOUT_EFFECT:
            self._wait_out_pause()
        if name in WITH_HANDS:
            self._wait_for_mouse(point)
        self.stage_to_work(name)

    # -- gatekeeper -------------------------------------------------------------------------------
    def _remember_done(self, name: str, data: Any, content: Content) -> None:
        """For "Remember that as a routine": what was done, without images.

        Typed text is shortened; into protected fields Morph never types anyway.
        """
        given = ", ".join(
            f"{key}: {str(value)[:80]}"
            for key, value in (data or {}).items()
            if key not in ("coordinate", "start_coordinate", "fertig")
        )
        result = (
            content
            if isinstance(content, str)
            else " ".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
            if isinstance(content, list)
            else ""
        )
        from ..tasks.learned_routines import KEY_LIKE

        self.deeds.remember(
            name,
            data,
            result,
            self._wording(),
            self._last_field.element if name == "type" and self._last_field is not None else "",
        )
        self.deeds.add_line(
            KEY_LIKE.sub("(Schlüssel)", " ".join(f"{name}({given}) {result[:120]}".split()))
        )
        self._note_way(name, data, True)

    def _note_way(self, name: str, data: Any, worked: bool) -> None:
        """For the add-on "Solution found": which ways were tried and which one worked."""
        if self.features.addons is not None and name not in WITHOUT_EFFECT:
            self.features.addons.note_way(name, data, worked)

    # the running task in words; done_before: the one before
    done = property(
        lambda self: self.deeds.raw, lambda self, lines: setattr(self.deeds, "raw", lines)
    )
    done_before = property(
        lambda self: self.deeds.raw_before,
        lambda self, lines: setattr(self.deeds, "raw_before", lines),
    )

    def new_task(self) -> None:
        """Every brain calls this at the beginning of a task."""
        if self.features.addons is not None:
            self.features.addons.new_task()
        self._beginning = (None, "", {})  # the replies count from one again in every task
        # further passes belong to it
        continues = self.features.long_task is not None and self.features.long_task.is_further_round
        if not self.task.teaches_routine and not continues:
            self.deeds.new_task()
            self.features.known_buttons.finish()
            if self.features.building_together is not None:
                self.features.building_together.new_task()
        # the card also holds in the further passes of a long task
        self.switched_model = continues and self.switched_model
        self.read_routine = False
        self.did_something = continues and self.did_something
        self._ahead, self._explained_steps, self._flow = None, [], None
        self.guide.new_task(continues)
        if not continues:
            self.conversation.new_task()
            if self.features.web_lookup is not None:
                self.features.web_lookup.new_task()
        # the user may have clicked somewhere else meanwhile
        self._searching_in, self._fetched = "", None
        # _typed_text stays: the field is still there
        self._last_field, self._arrow_field, self._draft, self._address_allowed = (
            None,
            None,
            None,
            "",
        )
        # asked for once means sent only once in a long task as well
        self._self_count = {
            key: count for key, count in self._self_count.items() if continues and key == "senden"
        }
        self._approved_text, self._approved_messages, self._approved_names = "", [], set()
        if not continues:
            self._called_someone = False
            self.recipient_finder.new_task()
            self.waited_in_vain = ""
        self.has_free_hand = self.said_do_it or continues and self.has_free_hand
        self.free_hand = self._free_hand_said or (
            self.free_hand if continues and self.has_free_hand else None
        )
        self._renaming = False
        if not continues:
            self._created = set()
        if not continues:
            self._approved_next, self._foreign_folder, self._started, self._still_running = (
                ((), []),
                set(),
                {},
                None,
            )
            self._written = [item for item in self._written if item.text.strip()]
            if len(self._written) > TRACES_MAX:
                self._written, self._too_many = self._written[-TRACES_MAX:], True
            for piece in self._written:  # may still be there: the user has seen it by now
                piece.old = True
        self.task_times = dict.fromkeys(TIMES, 0.0)
        if self._teaching:
            self._teaching = False
            self.stage.send({"art": "unterricht", "an": False})
        self._outside_s, self._outside_since = 0.0, None
        (
            self.first_action_at,
            self.first_tool,
            self._stuck,
            self._look_again,
            self._interjection_first,
            self._running_tool,
        ) = None, "", None, False, False, ""
        # what they said about the last task ("Wait") does not hold for this one: they have just
        # asked for it
        if not continues:
            self._theirs_until, self._waits_entirely, self._without_first, self._mouse_said = (
                0.0,
                False,
                False,
                -1e9,
            )
