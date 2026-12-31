"""Connects ear, routing, brain, hands, eyes, stage and voice, and starts them.

How it is put together:

- The class holds the state of the running program. What it can do is spread over the other files in
  this folder, one per area: each is a class without an __init__ of its own, and Dirigent inherits
  from all of them.
- __init__ builds the parts in the order in which they need each other, one method per part: stage,
  hands, eyes, tools, memory, brain, figure. The parts do not know Dirigent; they get the functions
  they may ask.
- run loads the speech recognition, opens the microphone and then takes one sentence after the
  other. Each task runs in a thread of its own (task_run.py).
"""

from __future__ import annotations

import errno
import os
import queue
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from ..audio import audio_inputs, language_choice, voices
from ..common import configuration, naming
from ..common.event_log import place_of
from ..common.texts import TEXTS, T, translate
from ..overlay.going_away import GoingAway, Silence
from .after_update import AfterUpdate
from .api_keys import build_client, read_key, start_client
from .appearance import Appearance
from .being_addressed import BeingAddressed
from .brain_connection import BrainConnection
from .browser_helpers import BrowserHelpers
from .built_on_demand import BuiltOnDemand
from .card_rights import CardRights
from .console import key_label, say
from .early_start import EarlyStart
from .exit_codes import EXIT_REASON
from .feature_switches import FeatureSwitches
from .fixed_commands import FixedCommands
from .folders import Folders
from .guided_talk import GuidedTalk
from .key_loop import KeyLoop
from .listening_modes import ListeningModes
from .long_tasks import LongTasks
from .memory_messages import MemoryMessages
from .microphones import Microphones
from .plan_consent import PlanConsent
from .quiet_mode import QuietMode
from .reflex_runs import ReflexRuns
from .routines import Routines
from .sentences import Sentences
from .settings_by_claude import SettingsByClaude
from .settings_changes import SettingsChanges
from .shutdown import Shutdown
from .speaking import Speaking
from .stage_presence import StagePresence
from .stopping import Stopping
from .stopwatch import Stopwatch
from .surroundings import Surroundings
from .task_run import TaskRun
from .thinking_depth import ThinkingDepth
from .window_commands import WindowCommands

if TYPE_CHECKING:
    from pathlib import Path

    from ..audio.hearing import Ear
    from ..common.configuration import Config
    from ..desktop.windows import Window


class Morph(
    FeatureSwitches,
    SettingsChanges,
    SettingsByClaude,
    ThinkingDepth,
    AfterUpdate,
    BrainConnection,
    BuiltOnDemand,
    BrowserHelpers,
    MemoryMessages,
    ReflexRuns,
    LongTasks,
    TaskRun,
    CardRights,
    QuietMode,
    Speaking,
    StagePresence,
    ListeningModes,
    BeingAddressed,
    GuidedTalk,
    FixedCommands,
    PlanConsent,
    Routines,
    Folders,
    Surroundings,
    WindowCommands,
    Sentences,
    EarlyStart,
    Appearance,
    Microphones,
    Stopwatch,
    Shutdown,
    Stopping,
    KeyLoop,
):
    """Connects ear, routing, brain, hands, eyes, stage and voice."""

    # a routine that is just being talked through or waits for the yes (routine_permission.Plan)
    plan = None
    # what the user often wants runs at once (everyday_reflexes.py), while [versuche] reflexe is on
    everyday_reflexes = None
    # what is missing for thinking (installation.missing_setup) if the app started Morph all the
    # same: then it asks for it in the conversation (introduction.py, step "denken")
    missing_connection: str | None = None
    _stopped_how = "sag"  # with what the user is halting it: esc, pause, knopf, otherwise said
    # [lernen] umstellen: self_adjusting.SelfAdjusting while the experiment is on (set_up_learning)
    self_adjusting = None

    def __init__(self, config: Config, typed_only: bool = False, debug: bool = False) -> None:
        from ..common.event_log import EventLog
        from ..desktop import windows

        self.config, self.windows, self.typed_only = config, windows, typed_only
        from ..common import texts

        # [ohr] sprache: what Morph says and shows, and what the recognition hears
        texts.set_language(configuration.language(config))
        naming.apply(config.values)  # what it is called, and how it addresses the user
        # [pfoertner] zahlwoerter: one switch for all that hold config.rules (eyes, tools, helpers);
        # on by default
        config.rules.switches.number_words = configuration.blocks_number_words(config)
        data = configuration.data_folder()
        self.log = EventLog(
            data / f"protokoll-{time.strftime('%Y-%m')}.jsonl", echo=say if debug else None
        )
        self.debug = debug
        self.missing_connection = config.missing_connection
        # None: without a key on the subscription or local; the API and helpers over the API say so
        # then
        self.client = (
            start_client(config) if self.missing_connection is None else build_client(config)
        )
        if self.client is None and self.missing_connection is None:
            say(T("kon.ohne_api", weg=config["gehirn"]["weg"]))
        self.stop = threading.Event()
        self._build_stage(config, data)
        self._build_hands(config)
        self._mark_own_windows()
        self._build_eyes(config)
        self._build_tools(config, data)
        self._build_memory(config, data)
        self._connect_long_task(config)
        self._build_brain(config, data)
        self._prepare_ways(config)
        self._connect_figure(config, data)
        self._build_watchers(config, debug)
        self._build_figure(config)
        self._listen_to_stage()

    def _build_stage(self, config: Config, data: Path) -> None:
        """The overlay, the figure on it and the voice."""
        from ..audio.voice import CharacterCounter, Voice
        from ..common import texts
        from ..overlay.stage import Stage

        self.stage = Stage(True, self.log, memory_file=data / "buehne3d.json")
        self.stage.send({"art": "tafel", "ton": configuration.appearance(config)})
        self.show_skin()
        self.stage.send(
            {"art": "zeiger", "an": (config.values.get("buehne") or {}).get("zeiger") is not False}
        )
        self.controls.show_size()  # how large the figure is, and where it was last
        self.reflex_card.start()
        piper = data / "piper" / f"{config['mund'].get('piper', 'de_DE-thorsten-high')}.onnx"
        self.voice = Voice(
            config["mund"]["stimme"],
            read_key("google"),
            CharacterCounter(data / "zeichen.json", config["mund"]["zeichen_je_monat"]),
            on_level=lambda level: self.stage.send({"art": "pegel", "wert": round(level, 2)}),
            on=config["mund"]["an"],
            piper_model=piper,
            language=texts.current_language,
        )
        # which voice was chosen, per language, and how fast
        voices.connect(self.voice, config)
        self._sentence_lock = threading.Lock()
        self._quiet = Silence()  # quiet since the figure was sent away with its cross

    def _build_hands(self, config: Config) -> None:
        """Mouse, keyboard, the approval card and what is typed into it."""
        from ..common import texts
        from ..desktop import uia, windows
        from ..desktop.apps import AppDirectory
        from ..safety.approval_card import ApprovalCard
        from .real_hands import RealHands

        if config["tasten"]["sprechen"] not in windows.TALK_KEYS:
            raise SystemExit(T("kon.taste_geht_nicht", taste=config["tasten"]["sprechen"]))
        self.talk_key = windows.TalkKey(config["tasten"]["sprechen"])
        self.hand = windows.Hand(
            config["tasten"]["sprechen"], config["tasten"]["stopp"], talk_key=self.talk_key
        )
        # how far, how fast, and whether Windows saw an input meanwhile: so it can be shown
        # afterwards whether it was a hand
        self.hand.report = lambda **was: self.log.write("maus_bewegt", **was)
        self.apps = AppDirectory(config["seiten"])
        self.sentences: queue.Queue = queue.Queue()
        self.card_mail: queue.Queue = queue.Queue()
        self.approval_card = ApprovalCard(
            self.stage,
            self.voice,
            self.card_mail,
            self.talk_key,
            self.stop,
            config["freigabe"]["warten_s"],
            config["freigabe"]["bedenkzeit_s"],
            self.log,
            key_name=lambda: texts.key_name(config["tasten"]["sprechen"]),
            esc=lambda: windows.is_pressed("esc"),
            countdown_s=config["freigabe"].get("countdown_s", 3),
            talking=lambda: self.ear is not None and self.ear.talking(),
            echoes=lambda: self.ear is not None and self.ear.echoes(),
            deaf=lambda: self.ear is not None and self.ear.deaf(),
        )
        self.hands = RealHands(self.hand, self.apps, config, self._own_pids)
        # it only reports the real number once it is running
        self.stage.on_pid = uia.OWN_PIDS.add
        # built now: later two threads would ask for it at the same time, and there would be two
        self.for_app.is_connected  # noqa: B018
        self.stage.on_reflex_card = lambda message: self.reflex_card.reported("hier", message)
        # what is clicked or typed on the stage
        self.stage.on_click = lambda click: self.controls.take(click)
        self.approval_card.is_typing = lambda: self.controls.is_typing()
        self.approval_card.other_question = lambda: self.everyday.is_asking()
        self.approval_card.other_keys = lambda: (
            self.hands.world.inputs().keys
            if config["tasten"]["sprechen"] in windows.ALSO_FOR_TYPING
            else 0
        )

    def _mark_own_windows(self) -> None:
        """Which windows are its own: it never clicks or types there, and never photographs them."""
        from ..desktop import uia, windows

        uia.OWN_PIDS |= self.stage.pid | {os.getpid()}
        app_pid = os.environ.get("DIRIGENT_APP_PID", "")
        # the app in the taskbar (menu "Switch off", "End", typing): Claude must never click or type
        # there
        if app_pid.isdigit():
            uia.APP_PIDS.add(int(app_pid))
        # the gatekeeper recognises the window by it, also in Windows Terminal
        windows.kernel32.SetConsoleTitleW("Morph läuft (nicht anfassen)")
        # in Windows Terminal a hidden window, owned by the terminal
        console_window = windows.kernel32.GetConsoleWindow()
        uia.OWN_HWNDS |= {
            handle
            for handle in (
                console_window,
                console_window and windows.user32.GetAncestor(console_window, 3),
                console_window and windows.root(console_window),
            )
            if handle
        }

    def _build_eyes(self, config: Config) -> None:
        """Screenshots, and the curtain that keeps the figure out of them."""
        from ..desktop.eyes import Eyes

        self.eyes = Eyes(self._visible_windows, config.rules, self.hand.cursor)
        from ..desktop.coordinates import image_tokens

        self.eyes.image_tokens = image_tokens(config["gehirn"].get("bild_tokens", 1600))
        self.eyes.on_brightness = self._brightness
        # [augen] bildschirm, fresh every time
        self.eyes.choice = lambda: configuration.work_screen(self.config)
        # video mode: the figure is visible in recordings, never on Claude's images
        from ..desktop.stage_picture import StagePhotographer
        from ..desktop.video_mode import Curtain

        self.curtain = Curtain(self.stage, self.log, gone=self._video_mode_off)
        self.eyes.curtain = self.curtain.for_photo
        self.eyes.photographer = StagePhotographer(self.stage, self.log)
        # the stage is still starting: wait longer for its answer
        if (config.values.get("buehne") or {}).get("videomodus") is True:
            threading.Thread(target=self.curtain.at_start, daemon=True).start()
            # no voice in the video, also after a restart in video mode
            self.voice.muted = configuration.is_muted_in_video(config)

    def _build_tools(self, config: Config, data: Path) -> None:
        """The tools Claude can call, with notes, models, files and buttons."""
        from ..tools.toolbox import Toolbox

        self.tools = Toolbox(
            self.hands,
            self.eyes,
            self.stage,
            self.voice,
            self.approval_card,
            config.rules,
            self.log,
            self.stop,
            config["gehirn"]["bild_nach_aktion"],
        )
        from ..graphics.saved_models import SavedModels
        from ..overlay.card_window import CardWindow
        from ..overlay.sticky_notes import StickyNotes

        self.tools.card_window = CardWindow(
            self.stage,
            self.log,
            on_click=lambda click: self.controls.take(click),
            in_video=lambda: self.curtain.is_on,
        )

        self.notes = self.tools.features.notes = StickyNotes(
            data / "merkzettel.json", self.stage.send
        )
        self.set_up_board_layout()
        self.tools.features.models = SavedModels(data / "modelle.json")
        from ..content.files import Journal

        self.tools.files.journal, self.tools.files.is_from_user = (
            Journal(data / "dateien.jsonl"),
            self.from_the_user,
        )
        self.tools.files.show_folder, self.tools.files.opener, self.tools.files.is_on_screen = (
            self.show_folder,
            self.show_file,
            self.folder_is_visible,
        )
        self.set_up_writing()
        self.set_up_pointing()
        from ..desktop.buttons import ButtonMemory

        self.tools.features.known_buttons = ButtonMemory(data / "knoepfe.json")
        # what is still there from yesterday; the stage keeps it until it is loaded
        self.notes.report()

    def _build_memory(self, config: Config, data: Path) -> None:
        """What lasts longer than one task: long tasks, documents, routines, habits, the chat."""
        from ..tasks.long_task import LongTask

        self.long_task = self.tools.features.long_task = LongTask(
            lambda text: self.brain.run_task(text),
            self.stop,
            self.notes,
            self.log,
            data / "langer_auftrag.json",
            config.values.get("dauer"),
            # also what helpers cost
            spent=lambda: self.cost_book.today_total(),
        )
        from ..content.documents import DocumentFolder
        from ..content.open_document import allowed_folders
        from ..tasks.learned_routines import LearnedRoutines

        self.folder = self.tools.features.folder = DocumentFolder(
            data, report=self._folder_was_read, log=self.log
        )
        self.tools.document.roots = lambda: allowed_folders(self.config, self.folder)
        self.routines = self.tools.features.routines = LearnedRoutines(data / "ablaeufe.json")
        from ..tasks.habits import Habits

        self.habits = self.tools.features.habits = Habits(data / "gewohnheiten.json")
        # up to 9.1 "Don't talk so much" was a habit, now it is [mund] redet
        if any(x in self.habits.entries for x in TEXTS["knapp.gewohnheit"]):
            self.habits.switch("knapp.gewohnheit", False)
            config["mund"]["redet"] = "wenig"
            configuration.save_value(
                configuration.ROOT / "einstellungen.toml", "mund", "redet", "wenig"
            )
        from ..chats.chat_connection import ChatConnection

        self._chat = ChatConnection(
            self
        )  # connecting with a Claude chat; its service only starts in run()
        self._corrections = data / "korrekturen.jsonl"
        self.recording = None  # while the user is showing something: learned_routines.Recording

    def _connect_long_task(self, config: Config) -> None:
        """What a long task asks the main program."""
        self.long_task.without_limits = self._without_limits
        # connected: harmless things too only with a card
        self.tools.brain.is_persistent = lambda: (
            self._without_limits() and self._task_with_key is True and not self.chat.needs_cards()
        )
        # questions that belong to it: at the end of an explanation, a missing detail in a routine,
        # "it is not in the folder, shall I do it anyway?"
        self.long_task.think_harder, self.long_task.may_ask_back = (
            self._think_harder,
            lambda: (
                self.tools._teaching
                or self._routine_running
                or self.tools.read_routine
                or self.folder.is_open
            ),
        )
        self._routine_running = False

        def show_round(number: int, usd: float) -> None:
            self._quota_empty = False
            if self.long_task.is_persistent:
                self._show_persistent(number, usd)

        def say_quota_empty(seconds: float) -> None:
            self._quota_empty = True
            self.bubble(T("persistent.kontingent", min=round(seconds / 60)))

        def say_card_waits(seconds: float) -> None:
            self.bubble(T("dauer.auf_ja", min=max(1, round(seconds / 60))))

        self.long_task.show_round = show_round
        self.long_task.report_waiting = say_quota_empty
        self.long_task.report_card_wait = say_card_waits
        self.tools.activity.send, self.tools.activity.is_thorough = (
            self.stage.send,
            self._thinks_deeply,
        )
        self.tools.busy_sign.is_on = lambda: configuration.skin(self.config)["wer"] == "aurora"
        self.long_task.activity, self.long_task.becomes_long, self.long_task.ask_aside = (
            self.tools.activity,
            self._gets_long,
            self._ask_in_passing,
        )
        self.long_task.short = lambda: self._task_in_short
        self.long_task.outside_time, self.long_task.done, self.long_task.should_stay = (
            self.tools.outside_time,
            lambda: len(self.tools.done),
            lambda: self.long_work.stays,
        )
        self.long_task.attempted = lambda: self.tools.attempted
        self.tools.brain.hint = self.long_work.remind
        paste_from = config["gehirn"].get("einfuegen_ab", 20)
        self.tools.options.paste_from = (
            int(paste_from)
            if isinstance(paste_from, int) and not isinstance(paste_from, bool)
            else 20
        )

    def _build_brain(self, config: Config, data: Path) -> None:
        """Claude, the costs, and the sentences it speaks while Claude is still writing."""
        from ..brain.api_brain import ApiBrain
        from ..common.costs import CostBook

        self.brain = ApiBrain(
            self.client,
            self.tools,
            config,
            CostBook(
                data / "kosten.json",
                *(config["kosten"][limit] for limit in ("je_auftrag", "je_tag", "je_monat")),
            ),
            self.log,
            report=self.tools.activity.thought,
        )
        self.cost_book = self.brain.cost_book
        from ..brain.sentence_stream import SentenceStream

        # speaks while Claude is still writing
        self.stream = self.brain.stream = SentenceStream(self._claude_says)
        self.stream.prepare_audio, self.stream.show_thought = (
            self._prepare_voice,
            self.tools.activity.thought,
        )
        # the user interrupted: the task ends without a word, their sentence comes right after it
        self._ends_quietly = False
        self.tools.speech.end_quietly = self.stop_quietly
        self.tools.user.is_talking = self.stream.is_user_talking = self.voice.must_wait = (
            self.user_is_talking
        )
        # what it said about a place it pointed to (pointing.py) is not repeated by the final
        # sentence
        self.tools.speech.already_said = self.stream.mark_as_spoken
        self.tools.user.talks_over, self.tools.speech.claude_speaks = (
            lambda: self.interrupts() or self.controls.is_typing(),
            self.claude_speaks,
        )
        (
            self.tools.user.interjections,
            self.tools.user.wants_it_fast,
            self.tools.speech.ask_to_go_on,
        ) = self.everyday.interjections, self.in_a_hurry, self.everyday.ask_to_go_on
        self.notes.connect(self.stage, self.tools, self.long_task)
        # "I need the mouse for a moment": afterwards it listens briefly, also without its name
        self.tools.speech.announce_mouse = self.everyday.ask_on_the_side
        self.tools.user.interjection_waits, self.tools.brain.reply_number = (
            self.everyday.interjection_waits,
            lambda: (
                0 if getattr(self.brain, "without_partial", False) else self.stream.reply_number
            ),
        )
        self.tools.brain.do_instead_of_showing = self.everyday.does_it_itself
        self.tools.brain.thinking_choice, self.tools.speech.meant_as = self.thinking, self.meant_as
        from ..language.no_modes import NoModes

        # documents, routines by their meaning, showing or doing: without knowing a name for it
        self._no_modes = self.tools.features.no_modes = NoModes(self, data)
        conversation = self.tools.conversation  # practising a conversation (practice_talk.py)
        conversation.talking, conversation.ear_is_open, conversation.key_hint = (
            self._still_answering,
            lambda: self.ear is None or self._ear_should_listen(),
            lambda: T("gespraech.taste"),
        )
        # what Claude wrote before this action: the reason for "Why did you do that?"
        self.tools.deeds.thought = lambda: self.stream.text_so_far()
        self._old_level = self._try_step(
            "denkstufe", lambda: self.check_base_level(data / "denkstufe.json"), 0
        )
        self._new_opus = self._try_step("opus", lambda: self.check_opus(data / "opus.json"), False)
        self._old_screen = self._try_step(
            "schirm", lambda: self.check_screen(data / "schirm.json"), ""
        )

    def _prepare_ways(self, config: Config) -> None:
        """The ways to think, what Claude may change, and the add-ons."""
        # "abo" is made at the first switch (it starts the tool service for Claude Code)
        self.ways = {"api": self.brain}
        self.way = "api"
        self.work: threading.Thread | None = None
        self.ear = None
        self.tools.brain.change_setting, self.tools.brain.use_folder = (
            self.claude_changes,
            self.folder_for_claude,
        )
        self.set_up_addons()
        # with Opus a countdown instead of a card, fresh every time
        self.tools.card_policy.model_and_way = lambda: (self.config["gehirn"]["modell"], self.way)
        self.connect_cards()
        self.tools.options.click_pause_s, self.tools.options.shows_frame = (
            configuration.click_pause(config),
            (config.values.get("buehne") or {}).get("rahmen") is not False,
        )
        self._try_step("lernen", self.set_up_learning)

    def _connect_figure(self, config: Config, data: Path) -> None:
        """Where the figure and the board go, and when they stay out of the way."""
        self.tools.figure.in_a_task, self.tools.speech.announce_screen, self.eyes.stays_on = (
            self.is_busy,
            self._speak,
            self.tools.stays_on,
        )
        # where it goes when it is sent away
        self.tools.figure.going_away, self.tools.figure.user_is_watching = (
            GoingAway(data / "weggehen.json"),
            self.user_is_watching,
        )
        # where the board goes (board_spot.py)
        (
            self.tools.figure.board_is_fixed,
            self.tools.figure.video_plays,
            self.tools.figure.card_is_open,
        ) = self._board_is_fixed, self._video_sounds, lambda: self.approval_card.open
        self.tools.figure.screen_is_filled, self.tools.figure.others_see_it = (
            self.windows.full_screen,
            lambda: (self.config.values.get("buehne") or {}).get("videomodus") is True,
        )
        self.tools.figure.in_a_meeting = self.meeting_is_open
        # after "Come here" it lives again where it was last dragged
        self.tools.figure.usual_spot = lambda: self.controls._remembered()
        self.tools._home, self.tools.figure.remember_home, self.tools.figure.chosen_by_user = (
            self.controls.home(),
            self.controls.lives_on,
            self.controls.chosen_by_user,
        )
        self.tools.figure.usual_screen = lambda: self.controls._home_data().get("auf")
        self.tools.figure.has_fixed_spot = lambda: (
            (self.config.values.get("buehne") or {}).get("stammplatz") is True
        )

    def _build_watchers(self, config: Config, debug: bool) -> None:
        """What runs beside the tasks: memory, watching, helpers, suggestions."""
        self.set_up_voice_approval()
        # did the running task come with the talk key held or typed, or does it count like that
        # (like_key)? (run_task sets it)
        self._task_with_key = False
        from ..self_checks.memory_watch import MemoryWatch

        self.memory = MemoryWatch(
            self._free_memory,
            self._say_memory,
            self.log,
            is_tight=lambda: (
                self.way == "lokal" or bool(self._swarm_leader and self._swarm_leader.is_running)
            ),
            stage=lambda: self.stage.pid,
        )
        self.memory.start()
        self.watcher = None
        self.set_up_watching()
        # helpers in the browser, only built when first used (that loads Playwright)
        self._swarm_leader = None
        self.tools.brain.run_helpers = self.run_helpers
        self._load_building_together(config)
        self.set_up_one_step_further()
        self._try_step("vorschlagen", self.set_up_suggestions)
        if debug:

            def show_thoughts(text: str) -> None:
                say("  denkt: " + " ".join(text.split())[:600])

            self.brain.on_thinking = show_thoughts
            self._show_thoughts = show_thoughts
        self._try_step("reflexe", self.set_up_reflexes)
        self._try_step("nochaus", self.not_yet_on.update)

    def _build_figure(self, config: Config) -> None:
        """What the figure shows, and the last connections that need everything else."""
        from ..desktop import windows
        from ..overlay.figure import Figure

        self.figure = Figure(
            self.stage.send,
            key=self.talk_key,
            task=self.is_busy,
            sounding=self.voice.sounding.is_set,
            card=lambda: self.approval_card.open,
            preparing=lambda: (
                self.voice.speaking.is_set()
                or bool(self.ear and self.ear.recognising_key.is_set())
                or self._sentence_is_coming()
            ),
        )
        self.figure.is_meant = self.is_talking_to_it
        # it is the user's turn or the quota is empty: the figure rests instead of working
        self.figure.is_waiting = lambda: self.tools.guide.is_waiting or self._is_resting()
        self.voice.on_speaking = self._speaking_changed
        self.connect_voice()
        self.tools.speech.show_error = self._show_error
        # stopwatch: the same number as bis_aktion_s in the log
        self.tools.brain.on_first_action = self._halt_stopwatch
        self._stopwatch = None
        from ..overlay.circled_area import Collector

        self.circles = Collector()  # the user's strokes with the talk key held
        self.stage.on_circled = self.circles.add
        self.mouse_path = windows.MousePath()
        if config["gehirn"].get("weg", "api") in ("abo", "lokal"):
            self.switch_way(config["gehirn"]["weg"])

    def _own_pids(self) -> set[int]:
        """The processes of Morph itself: the stage, the second one for a card, the add-ons."""
        addons = self.addons.pids if self.addons is not None else set()
        cards = self.tools.card_window.pids if self.tools.card_window is not None else set()
        return self.stage.pid | self.reflex_card.pids | cards | {os.getpid()} | addons

    def _visible_windows(self) -> list[Window]:
        """For blacking out.

        The window of the app is called like Morph: therefore it counts who owns it, not the title.
        """
        from ..desktop import uia

        everything = self.windows.all_windows(self._own_pids(), untitled=True)
        if not uia.APP_PIDS:
            return everything
        return [
            replace(window, title=configuration.OWN_TITLES[1])
            if uia.pid_of(window.hwnd) in uia.APP_PIDS
            else window
            for window in everything
        ]

    # is the action after watching running right now ("and then ...")? Set by watching.py
    _after_waiting = False
    watcher = None  # watching.Watcher while "Watching" is on under "Experiments"

    def _give_up(self, reason: str, short: str) -> None:
        say("  ! " + reason)
        self.figure.loading = False
        self.bubble(short, red=True)
        for step in [
            *(getattr(brain, "close", None) for brain in self.ways.values()),
            self.stage.end,
        ]:
            try:
                if step is not None:
                    step()
            except Exception as error:  # noqa: BLE001
                self.log.write("fehler_beenden", schritt="aufgeben", grund=repr(error)[:200])
        raise SystemExit(EXIT_REASON)

    def _try_step(self, part: str, action: Callable[[], Any], otherwise: Any = None) -> Any:
        """Run a part at the start that Morph also works without.

        If it fails, that is in the log, and the rest goes on.
        """
        try:
            return action()
        except Exception as error:  # noqa: BLE001
            self.log.write("fehler_start", teil=part, grund=repr(error)[:200], wo=place_of(error))
            return otherwise

    def _after_ready(self) -> None:
        """Say what is left to say after "Ready"."""

        def greet_newcomer() -> None:
            if not self.first_try.ready():
                self.introduction.offer_when_ready()

        def start_addons() -> None:
            if self.addons:
                self.addons.after_start()

        for part, action in (
            ("einstellungen", self._say_wrong_settings),
            ("video", self._video_hint),
            ("alte_stufe", self._say_old_level),
            ("app", self._say_old_app),
            ("kennenlernen", greet_newcomer),
            ("addons", start_addons),
        ):
            self._try_step(part, action)

    def _say_wrong_settings(self) -> None:
        """Say which line in einstellungen.toml is wrong (config_repair.py).

        Once per start; in the app it is shown as long as it is so.
        """
        if not (findings := self.config.findings):
            return
        self.log.write("einstellungen_falsch", zeilen=[finding.line for finding in findings])
        # there it does not speak by itself
        if any(finding.is_loud for finding in findings) and not self.first_try.is_running:
            # 0: a whole section is missing there
            lines = [finding.line for finding in findings if finding.is_loud and finding.line]
            self.voice.say(
                T(
                    "kon.konfig.gesagt_mehr"
                    if len(lines) > 1
                    else "kon.konfig.gesagt"
                    if lines
                    else "kon.konfig.gesagt_fehlt",
                    n=len(lines),
                    zeile=lines[0] if lines else 0,
                )
            )

    @staticmethod
    def prepare_sentences() -> None:
        """Build all patterns, about 0.1 s, which would otherwise happen at the first sentence.

        It happens while the speech recognition is loading.
        """
        try:
            from ..audio.misheard import meant
            from ..graphics import saved_models  # noqa: F401
            from ..language import intents, once_more, quick_actions  # noqa: F401
            from ..language.understanding import understand

            for sentence in ("Was steht da?", "What does it say there?"):
                understand(sentence)
                meant(sentence)
                language_choice.for_sentence(sentence, "de")
        except Exception:  # noqa: BLE001 - only a head start
            pass

    def run(self) -> None:
        threading.Thread(target=self.prepare_sentences, daemon=True).start()
        self._try_step("bildschirm", self.report_screen)
        self.figure.loading = True
        self.bubble(T("blase.lade"))
        threading.Thread(target=self.watch_keys, daemon=True).start()
        self._try_step("chat", self.chat.start_service)  # only with [verbinden] an = true
        if not self.typed_only:
            # whoever is new sees how far the speech recognition is while it is still loading
            self._try_step("erstprobe", self.first_try.at_startup, False) or self._try_step(
                "kennenlernen", self.introduction.at_startup, False
            )
            # typing and the window of the app work already now, and also without a microphone
            threading.Thread(target=self.read_console, daemon=True).start()
        if self.typed_only:
            self._take_typed()
            return
        recogniser, how = self._load_speech_recognition()
        ear = self._open_ear(recogniser, how)
        self._start_listening(ear)
        self._say_ready(ear, how)
        while True:
            self._take_next(ear)

    def _take_typed(self) -> None:
        """Without a microphone: one task per line, an empty line ends it."""
        self.figure.loading = False
        self.bubble(T("blase.bereit"))
        say(T("kon.bereit_tippen"))
        self._after_ready()
        for line in sys.stdin:
            if not line.strip():
                break
            self.take_sentence(line.strip(), True)

    def _load_speech_recognition(self) -> tuple[Any, str]:
        """The speech recognition, and how it runs (German, from hearing.load_recogniser)."""
        from ..audio.hearing import load_recogniser, model_is_here, why_not_loading

        cpu_model = self.config["ohr"].get("modell_cpu", "small")
        while True:
            try:
                return load_recogniser(
                    self.config["ohr"]["modell"],
                    lambda sentence: say(translate(sentence)),
                    cpu_model,
                    on_state=self.first_try.loading_started,
                    on_without_card=self._hears_without_card,
                    language=configuration.language(self.config),
                )
            except Exception as error:
                # first: then it is not the internet's fault, and a restart does not help either
                if why := why_not_loading(error):
                    self.log.write("fehler_erkennung_laden", art=why, grund=repr(error)[:200])
                    self._give_up(
                        T(
                            f"kon.{why}_fehlt",
                            fehler=type(error).__name__,
                            name=getattr(error, "name", None) or "?",
                        ),
                        T(f"blase.{why}_fehlt"),
                    )
                if model_is_here(cpu_model) or getattr(error, "errno", None) == errno.ENOSPC:
                    raise
                # the first start without internet: it could not be downloaded
                self.log.write("fehler_sprachmodell", grund=repr(error)[:200])
                if not self.first_try.wants_retry():  # there is a button for it there
                    self._give_up(
                        T("kon.kein_sprachmodell", fehler=type(error).__name__),
                        T("blase.kein_sprachmodell"),
                    )

    def _open_ear(self, recogniser: Any, how: str) -> Ear:
        """The ear with everything it reports to."""
        from ..audio.hearing import Ear

        self.ear = Ear(
            recogniser,
            self.config["ohr"],
            self.talk_key,
            on_level=lambda level: self.stage.send({"art": "pegel", "wert": round(level, 2)}),
            speaking=self.voice.speaking,
            on_hint=self._hint,
            sounding=self.voice.sounding,
            too_long=self._too_long,
            on_error=lambda error: self.log.write("fehler_ohr", grund=repr(error)[:200]),
            on_part=self.partial_sentence,
            on_pause=self.pause_in_sentence,
            on_end=self.sentence_ended,
            on_nothing=self.no_sentence,
        )
        self.ear.on_cpu = "Prozessor" in how  # how: German from hearing.load_recogniser
        self.ear.on_too_slow = self._recognition_too_slow
        self.ear.on_full_card, self.ear.report = self._graphics_card_full, self.log.write
        self.ear.countdown_runs = lambda: self.approval_card.counting
        self.ear.worth_early, self.ear.on_speaking = self.can_think_ahead, self.think_ahead
        self.ear.may_interrupt, self.ear.on_name, self.ear.is_meant = (
            lambda: self.voice.speaking.is_set() or self.is_busy(),
            self.called,
            self.is_talking_to_it,
        )

        def not_understood() -> None:
            # whoever only circles does not have to say anything
            if not (
                self.circles.has_any()
                or self.first_try.key_was_unclear()
                or self.introduction.key_was_unclear()
            ):
                self.bubble(T("blase.nichts_verstanden"))

        self.ear.on_not_understood = not_understood
        # writing along only on the graphics card (too slow on the processor); off with [ohr]
        # mitschreiben = false
        self.ear.transcribes_along = "Grafikkarte" in how and bool(
            self.config["ohr"].get("mitschreiben", True)
        )
        self.set_bilingual()
        return self.ear

    def _start_listening(self, ear: Ear) -> None:
        if self.always_listens() or self.listens_freely():
            # mode "always" and "free": it also listens if immer_zuhoeren (for "Morph") is off
            ear.listening.set()
        self._wait_for_microphone()
        self._try_step(
            "mikrofon_wache", lambda: audio_inputs.InputWatch(self._microphones_changed).start()
        )
        self._try_step("gemeint", self.set_up_addressed)

    def _say_ready(self, ear: Ear, how: str) -> None:
        """On the console, at the figure and aloud."""
        say(T("kon.mikrofon", name=ear.device_name()))
        self.log.write(
            "mikrofon",
            name=ear.device_name(),
            standard=(audio_inputs.connected_inputs() or ((), ""))[1],
            fest=str(self.config["ohr"].get("mikrofon") or ""),
        )
        say(
            T(
                "kon.bereit",
                wie=translate(how),
                mit=T("kon.mitschreiben") if ear.transcribes_along else "",
                stimme=self._try_step("stimme", self.voice.shown_name, "?"),
                taste=key_label(self.config["tasten"]["sprechen"]),
                immer=self._how_it_listens(),
            )
        )
        self.figure.loading = False
        # otherwise it is speaking already, or the page shows it
        if not (
            self.first_try.is_running
            and self.first_try.is_window_open is not False
            or self.introduction.is_running
        ):
            if self.is_without_card:
                self.bubble(T("ohr.ohne_karte"), readable=True)
                self.voice.say(T("ohr.ohne_karte"))
            else:
                self.bubble(T("blase.bereit"))
                self.voice.say(T("bereit"))
        self._try_step("stimmen", lambda: voices.after_start(self))
        if self.is_persistent():
            say(T("persistent.start"))
            self._show_persistent()
        self._after_ready()

    def _how_it_listens(self) -> str:
        """For the console: what it reacts to without the talk key."""
        name = self.wake_name()
        if self.always_listens():
            return T("kon.immer_modus", weck=name)
        if self.listens_freely():
            return T("kon.frei_modus" if self.acts_freely() else "kon.frei_zeigt", weck=name)
        return T("kon.immer_weck", weck=name) if self.config["ohr"]["immer_zuhoeren"] else ""

    def _take_next(self, ear: Ear) -> None:
        """The next sentence from the ear, if one came within half a second."""
        try:
            # with a time limit, otherwise Ctrl+C does not work on Windows
            text, with_key, recognition_s, *rest = ear.sentences.get(timeout=0.5)
        except queue.Empty:
            return
        try:
            # dictated for long: gladly, but as after the wake word, in case the key was stuck
            if with_key and len(rest) > 3 and rest[3] in ear.without_key_rights:
                text, with_key = f"{self.wake_name()}, {text}", False
            self.take_sentence(
                text,
                with_key,
                recognition_s,
                own=bool(rest and rest[0]),
                sentence_end=rest[1] if len(rest) > 1 else None,
                how=rest[2] if len(rest) > 2 else "",
                number=rest[3] if len(rest) > 3 else None,
            )
        except Exception as error:  # noqa: BLE001 - an error in one sentence must not silence the ear
            self.log.write("fehler_satz", grund=repr(error)[:300])
            say(T("kon.fehler", fehler=repr(error)))
        finally:
            # only now has it reached the card (Ear.talking): no countdown runs out before that
            ear.sentences.task_done()
