"""Everything the tools get from the rest of the program, in one place and with a name.

The tools object is built before most of its surroundings exist. The main program therefore
connects them afterwards, in core/orchestrator.py and in the files next to it. Each group below is
one attribute of the tools object (``tools.user``, ``tools.speech`` and so on), so that it is clear
at the place where something is used that it comes from outside.

Every field has a default that is safe on its own: nobody speaks, nothing is connected, no part is
switched on. What a task may do without asking is not here but in card_policy.py, with strict
defaults.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..desktop.buttons import ButtonMemory
from ..graphics.saved_models import SavedModels
from ..overlay.going_away import GoingAway
from .card_policy import never

if TYPE_CHECKING:
    from ..addon_host.addons import Addons
    from ..brain.head_start import HeadStart
    from ..brain.web_lookup import WebLookup
    from ..common.experiments import ExperimentOffers
    from ..content.documents import DocumentFolder
    from ..content.papers import Papers
    from ..language.no_modes import NoModes
    from ..language.offers import Offers
    from ..language.one_step_further import OneStepFurther
    from ..overlay.sticky_notes import StickyNotes
    from ..reflex.everyday_reflexes import EverydayReflexes
    from ..reflex.reflexes import Reflexes
    from ..safety.routine_permission import Permission, Plan
    from ..tasks.building_together import BuildingTogether
    from ..tasks.habits import Habits
    from ..tasks.learned_routines import LearnedRoutines
    from ..tasks.long_task import LongTask
    from ..tasks.self_adjusting import SelfAdjusting
    from ..tasks.watching import Watcher

# Inserting text at once instead of typing it, from this many characters
PASTE_FROM = 20


def nothing(*_: object) -> None:
    """For actions nobody has connected."""


@dataclass
class UserActivity:
    """``tools.user``: what the user does and says while a task runs."""

    # What they called in during this task, each sentence only once
    interjections: Callable[[], list[str]] = list
    # Is one waiting? Then a sequence of steps stops before the next one.
    interjection_waits: Callable[[], bool] = never
    # Do they hold the talk key, or is their sentence being recognised right now?
    is_talking: Callable[[], bool] = never
    # Do they interrupt what Claude only said? Then nothing new begins until their sentence is here.
    talks_over: Callable[[], bool] = never
    # Did they just say "faster"?
    wants_it_fast: Callable[[], bool] = never


@dataclass
class Speech:
    """``tools.speech``: what the main program does when the tools have something to say."""

    # What the next sentences are for ("antwort" is wanted, even next to music): a "with" block
    meant_as: Callable[[str], AbstractContextManager] = nullcontext
    # Ask "Shall I go on?" and listen for the answer
    ask_to_go_on: Callable[[], None] = nothing
    # Claude is about to be heard with this sentence: which language does it really answer in?
    claude_speaks: Callable[[str], None] = nothing
    # This sentence has been heard already, so the final answer does not repeat it
    already_said: Callable[[str], None] = nothing
    # Say that Morph needs the mouse, and listen for a moment afterwards, even without the name
    announce_mouse: Callable[[str], None] = nothing
    # Say that the work moved to another screen
    announce_screen: Callable[[str], None] = nothing
    # The gatekeeper blocked something: show it at the figure
    show_error: Callable[[str], None] = nothing
    # The task ends without the user having said anything about it
    end_quietly: Callable[[], None] = nothing


@dataclass
class BrainLink:
    """``tools.brain``: what the tools know about Claude and hand on for it."""

    # How hard to think about this task (effort.EffortChoice)
    thinking_choice: Callable[[], Any] | None = None
    # Which reply of Claude is coming in right now, counted from 1; 0 means unknown
    reply_number: Callable[[], int] = lambda: 0
    # What the program tells Claude with the next result (long_work.remind)
    hint: Callable[[], str] = str
    # (setting, value) -> sentence for Claude
    change_setting: Callable[..., str] | None = None
    # (load, put away or forget; name) -> sentence for Claude
    use_folder: Callable[..., str] | None = None
    # (task, helpers, parts=..., keep_open=...) -> text for Claude: several browser helpers at once
    # (swarm.py)
    run_helpers: Callable[..., str] | None = None
    # Is persistent mode on for this task, so that harmless things need no card?
    is_persistent: Callable[[], bool] = never
    # Did the user want it done rather than shown (everyday.does_it_itself)?
    do_instead_of_showing: Callable[[], bool] = never
    # (seconds since the end of the sentence): the first visible action begins
    on_first_action: Callable[[float], None] | None = None


@dataclass
class RunningTask:
    """``tools.task``: what holds only for the task that is running."""

    # A routine is only being talked through before it starts
    plan: Plan | None = None
    # The yes to exactly this routine, for this one run
    permission: Permission | None = None
    # The user is teaching a routine with this task: its name
    teaches_routine: str | bool = False
    # When the user stopped speaking (clock of the tools); None if the task was typed
    sentence_ended_at: float | None = None
    # When Claude's last answer ended with a question: a "yes" right after it answers that question
    asked_back_at: float = -1e9
    # The silent message that was in the bubble when the task came
    just_shown: str = ""
    # Does the task come from the user, so that reflexes may run?
    may_use_reflexes: Callable[[], bool] = lambda: True


@dataclass
class Features:
    """``tools.features``: parts of Morph with a file or a switch of their own. None means off."""

    notes: StickyNotes | None = None
    # Three-dimensional models on the board; without a file they are kept for this session only
    models: SavedModels = field(default_factory=SavedModels)
    # How Morph found buttons that Windows names differently or not at all
    known_buttons: ButtonMemory = field(default_factory=ButtonMemory)
    long_task: LongTask | None = None
    folder: DocumentFolder | None = None
    routines: LearnedRoutines | None = None
    habits: Habits | None = None
    reflexes: Reflexes | None = None
    everyday_reflexes: EverydayReflexes | None = None
    addons: Addons | None = None
    # Watches the screen and tells the user when something happens
    watcher: Watcher | None = None
    # What Claude should know about Morph itself with every sentence
    no_modes: NoModes | None = None
    # What Morph could do but is still switched off
    not_yet_on: ExperimentOffers | None = None
    # The last steps, how to take them back, and what the user calls in while building together
    building_together: BuildingTogether | None = None
    # "Open the video" also means playing it
    one_step_further: OneStepFurther | None = None
    suggestions: Offers | None = None
    # What Morph began while the user was still speaking
    early_start: HeadStart | None = None
    web_lookup: WebLookup | None = None
    self_adjusting: SelfAdjusting | None = None
    papers: Papers | None = None


@dataclass
class FigurePlace:
    """``tools.figure``: where Morph's figure and its board may be on the screen."""

    # Fullscreen, or a video is playing in front
    user_is_watching: Callable[[], bool] = never
    # Where the user last dragged the figure to, as a share of the screen, and on which screen
    usual_spot: Callable[[], Any] = nothing
    usual_screen: Callable[[], Any] = nothing
    # (corner of the screen): does the figure stand there because the user wants it there?
    chosen_by_user: Callable[[Any], bool] = lambda _: False
    # Setting [buehne] stammplatz
    has_fixed_spot: Callable[[], bool] = never
    # (corner of the screen or None): it lives there from now on, also after a restart
    remember_home: Callable[[Any], None] = nothing
    # Is a task running? The stage is also laid out at the start and after a change of settings.
    in_a_task: Callable[[], bool] = lambda: True
    # Where it goes when it is sent away, and what it learned about that
    going_away: GoingAway = field(default_factory=GoingAway)
    # Video mode or a presentation: the board stays at its fixed place
    board_is_fixed: Callable[[], bool] = never
    # Can a video be heard right now?
    video_plays: Callable[[], bool] = never
    card_is_open: Callable[[], bool] = never
    # Does the program in front fill the whole screen (film, presentation)?
    screen_is_filled: Callable[[], bool] = never
    # Is the figure part of recordings and shared screens (video mode)?
    others_see_it: Callable[[], bool] = never
    in_a_meeting: Callable[[], bool] = never


@dataclass
class ToolOptions:
    """``tools.options``: settings the tools read while they work."""

    # [hand] klickpause_s: rest before a click
    click_pause_s: float = 0.0
    # [buehne] rahmen: the frame around the window Morph works in
    shows_frame: bool = True
    # [gehirn] einfuegen_ab: from this many characters text is inserted at once; 0 switches it off
    paste_from: int = PASTE_FROM
    # [buehne] tafel_ordnet: the content of a board arranges itself by the space it has
    arranges_board: bool = True
