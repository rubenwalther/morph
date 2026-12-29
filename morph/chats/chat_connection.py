"""Connecting inside the main program: the sentences for it, the question "Welcher Chat?", reading
out, the cards and the service for way 3.

What concerns Claude Code is in claude_sessions.py, what a chat may do with Morph in chat_bridge.py.
Here are only the connections to voice, stage, card and task. Principles:
- Nothing holds up the ear: everything that starts Claude Code or waits for it runs in a thread of
  its own, and "Stopp" ends it at once.
- What a chat answers is read out and shown, never carried out.
- As long as it is connected, every card waits for the yes (needs_cards): the foreign history can
  contain text that a web page wrote.
- The log never contains what was written or answered. The console only shows the spoken sentence,
  as with every task.
"""

from __future__ import annotations

import base64
import contextlib
import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ..audio import language_choice
from ..common import configuration, texts
from ..common.texts import T
from .claude_sessions import Session, short

if TYPE_CHECKING:
    from pathlib import Path

    from ..brain.tool_service import ToolService
    from .chat_bridge import ChatGate
    from .claude_sessions import MessengerState

CHOICE_S = 60.0  # "den zweiten" counts as an answer to "Welcher Chat?" for this long
# "verbinde dich mit dem zweiten Chat" counts for the list read out last for this long
LIST_S = 180.0
ANSWER_S = 300.0  # it waits this long for the answer of a chat
# a chat that is listening picks up a sentence at once; if it is still working, look again this
# often; otherwise wait this long
AT_ONCE_S, LOOK_AGAIN_S, PICK_UP_S = 1.0, 15.0, 20.0
# this many messages may wait for an answer at the same time; each keeps a small Claude Code open
MAX_WAITING = 3
MAX_READ_OUT = 700  # characters; the rest is in the chat
MESSENGER_MODEL = "claude-haiku-5-5"  # it only copies
NONE_OF_THEM = {
    "keinen",
    "keiner",
    "keins",
    "egal",
    "nein",
    "abbrechen",
    "vergiss es",
    "none",
    "neither",
    "no",
    "never mind",
    "nevermind",
}
# What counts for Morph itself even in a conversation with a chat; everything else goes to the chat,
# unless "Morph" is in front of it
OWN_COMMANDS = ("chat", "wischen", "zettel", "schlaf", "leer")


class _StoppedError(Exception):
    """The user said Stopp while it was still looking for the chat."""


class ChatConnection:
    def __init__(self, morph: Any) -> None:
        self.morph = morph
        self.session: Session | None = None  # way 1: connected with this chat
        self.task_from_chat = False  # way 3: the running task comes from a chat
        self.gate: ChatGate | None = None
        self.service: ToolService | None = None
        self._list: tuple[list[Session], float] = ([], -1e9)
        # open question: the choice, since when, what happens then
        self._question: tuple[list[Session], float, tuple] | None = None
        # one for each stretch of time: after "Stopp" the next thing gets a new one
        self._stop = threading.Event()
        # two messages shortly after each other arrive in this order
        self._send_lock = threading.Lock()
        self._waiting = 0
        self._shown: tuple = (False, "")
        # counts "Verbinde dich" and "Trenn dich": only the last one holds, even if the one before
        # is still searching
        self._choice = 0
        # versions of Claude Code that can do everything that is needed
        self._new_enough: set[tuple] = set()

    # -- state ------------------------------------------------------------------------------------
    def needs_cards(self) -> bool:
        """Does the waiting card count for every approval, never a countdown and never "without a
        card"?
        """
        return (
            self.session is not None
            or self.task_from_chat
            or bool(self.gate is not None and self.gate.is_active())
        )

    def show(self) -> None:
        """The sign at the figure: which chat it is connected with or which one is listening right
        now. Sends only changes.
        """
        listener = self.gate.conversation() if self.gate is not None else ""
        text = (
            T("chat.schild_hoert", name=short(listener, 22))
            if listener
            else short(self.session.title, 26)
            if self.session is not None
            else ""
        )
        if (new := (bool(text), text)) != self._shown:
            self._shown = new
            self.morph.stage.send({"art": "chat", "an": new[0], "text": text})

    def release(self) -> bool:
        """End way 1 without saying anything (also when the way or the account changes: the chat
        belongs to Claude Code and to this account).
        """
        was_connected, self.session, self._question, self._choice = (
            self.session is not None,
            None,
            None,
            self._choice + 1,
        )
        brain = getattr(self.morph, "ways", {}).get("abo")
        if was_connected and brain is not None and hasattr(brain, "connect"):
            brain.connect(None)
        if was_connected:
            self.morph.log.write("chat", was="getrennt")
        self.show()
        return was_connected

    def stop(self) -> None:
        """From the emergency stop: waiting and listening end at once. The connection itself
        stays.
        """
        self._question = None
        old, self._stop = self._stop, threading.Event()
        old.set()
        if self.gate is not None:
            self.gate.stop()
        self.show()

    # -- sentences --------------------------------------------------------------------------------
    def command(self, intent: Any) -> None:
        """A fixed command from understanding.chat_command. Returns at once."""
        action, *rest = intent.parts
        self._question = None
        if action == "aus":
            was_connected = self.release()
            was_listening = self.gate.disconnect() if self.gate is not None else False
            self.show()
            self._answer(T("chat.aus" if was_connected or was_listening else "chat.war_aus"))
            if was_connected:
                self.morph.warm_up()
        elif action == "stand":
            self._answer(
                T("chat.stand", titel=self.session.title)
                if self.session is not None
                else T("chat.war_aus")
            )
        elif action == "an" and self.morph.way != "abo":
            self.morph.everyday._offer("Schalte auf Abo", T("chat.braucht_abo"))
        elif action in ("sag", "frag") and not rest[0]:
            self.morph.ask_user(T("chat.was"))
        else:
            self._choice += action == "an"
            self._thread(
                self._say_list
                if action == "liste"
                else self._connect_to
                if action == "an"
                else self._say_to_chat,
                *((action,) if action in ("sag", "frag") else ()),
                *rest,
            )

    def takes(self, intent: Any, text: str, with_key: bool) -> bool:
        """Does this sentence belong to a chat?

        First as an answer to "Welcher Chat?", then as a sentence for the chat that is listening.
        """
        if (
            self._question is not None
            and intent.kind in ("frei", "leer")
            and self._was_chosen(text, with_key)
        ):
            return True
        if (
            not with_key
            or self.gate is None
            or intent.kind in OWN_COMMANDS
            or not self.gate.conversation()
        ):
            return False
        from ..language.understanding import without_wake_word

        # "Morph, ..." is meant for Morph itself
        if without_wake_word(text, self.morph.config["ohr"]["weckwoerter"]) is not None:
            return False
        is_taken = self.gate.put(text, with_key)
        self.morph.bubble(T("chat.an_chat" if is_taken else "chat.voll"))
        if is_taken:
            self._thread(self._wait_for_pick_up, text.strip())
        return True

    def _wait_for_pick_up(self, sentence: str) -> None:
        """Does the chat pick up this sentence?

        At once if it is listening; afterwards if it is still working on the last one. If it is
        finished without listening again, it tells nobody, and every sentence used to disappear here
        for ten minutes. That is why Claude Code is asked: if the chat is no longer busy there,
        Morph does the sentence itself. If Claude Code does not know it (desktop app), it waits
        briefly and then asks.
        """
        stop, gate = getattr(threading.current_thread(), "stop", self._stop), self.gate
        if gate is None:
            return

        def picked_up(seconds: float) -> bool:
            deadline = time.monotonic() + seconds
            while gate.mailbox.holds(sentence):
                if stop.wait(0.05):
                    return True
                if time.monotonic() >= deadline:
                    return False
            return True

        if picked_up(AT_ONCE_S):
            return
        while (chat_state := self._chat_state()) == "busy":
            gate.still_working()
            if picked_up(LOOK_AGAIN_S):
                return
        if (
            not chat_state
            and picked_up(PICK_UP_S)
            or not (rest := gate.take_back(sentence))
            or stop.is_set()
        ):
            return
        self.show()
        self.morph.log.write("chat", was="hoert_nicht_mehr", sicher=bool(chat_state))
        if chat_state:
            self.morph.bubble(T("chat.selbst"))
            for pending in rest:
                self.morph.everyday.note_for_later(pending, True)
        else:
            self._answer(T("chat.hoert_nicht"))
            self.morph.everyday.note_for_later(" ".join(rest), True, ask_first=True)

    def _chat_state(self) -> str:
        """The chat that listened last: "busy" (it is working), "idle" (it is finished or closed) or
        "" (cannot be found out). Several in the same folder: as long as one of them is working,
        it could be that one.
        """
        import os

        from ..brain.subscription_brain import environment, find_claude
        from . import claude_sessions

        if self.gate is None or not self.gate.conversation():
            return "idle"
        folder, claude, env = (
            self.gate.place(),
            find_claude(),
            environment(self.morph.config["gehirn"].get("konto", "privat")),
        )
        if not folder or not claude:
            return ""
        if tuple(claude) not in self._new_enough:
            if not claude_sessions.knows_snapshot_option(claude, env):
                return ""
            self._new_enough.add(tuple(claude))

        def is_same(other: object) -> bool:
            return isinstance(other, str) and os.path.normcase(
                os.path.realpath(other)
            ) == os.path.normcase(os.path.realpath(folder))

        states = {
            str(entry.get("status"))
            for entry in claude_sessions.running_sessions(claude, env).values()
            if is_same(entry.get("cwd"))
        }
        return "busy" if "busy" in states else "idle" if states == {"idle"} else ""

    def _was_chosen(self, text: str, with_key: bool) -> bool:
        from ..language.understanding import norm, without_wake_word
        from .claude_sessions import answer_to_question

        if self._question is None:
            return False
        entries, since, then = self._question
        if time.monotonic() - since > CHOICE_S:
            self._question = None
            return False
        normalized = norm(without_wake_word(text, self.morph.config["ohr"]["weckwoerter"]) or text)
        session = None if normalized in NONE_OF_THEM else answer_to_question(normalized, entries)
        if session is None and normalized not in NONE_OF_THEM:
            return False

        def take(key_pressed: bool = True) -> None:
            self._question = None
            self._thread(then[0], session, *then[1:])

        if session is not None and not with_key:  # only the user decides who reads along: a click
            from ..language.no_modes import FollowUp

            self.morph.everyday._offer(
                FollowUp("", take, needs_real_key=True),
                T("soll.chat", titel=session.title),
                level="immer",
                says=self._answer,
            )
            return True
        self._question = None
        if session is None:
            self.morph.bubble(T("chat.keiner_gewaehlt"))
        else:
            take()
        return True

    def _answer(self, sentence: str) -> None:
        """Like Morph.reply, only without the wake word in the voice: the title of a chat ("Morph
        bauen") is foreign text.
        """
        print(T("kon.fest", satz=sentence), flush=True)
        self.morph.bubble(sentence)
        self.morph.voice.say(self._without_wake_word(sentence))

    def _go_on(self) -> None:
        """In a thread from here, after every wait for Claude Code: if the user has said Stopp
        meanwhile, nothing more of it happens.
        """
        if getattr(threading.current_thread(), "stop", self._stop).is_set():
            raise _StoppedError

    def _thread(self, action: Callable[..., None], *parts: Any) -> None:
        def run() -> None:
            try:
                action(*parts)
            except _StoppedError:
                pass
            except Exception as error:  # never end in silence
                # without text: the message could be in it
                self.morph.log.write("programmfehler", grund=type(error).__name__, wo="chat")
                self._answer(T("programmfehler", name=type(error).__name__))

        thread: Any = threading.Thread(target=texts.keeping_language(run), daemon=True)
        thread.choice = self._choice
        # the state of now: a stop after this also counts while it is still searching
        thread.stop = self._stop
        thread.start()

    # -- which chat? ------------------------------------------------------------------------------
    def _claude_code(self, why: str = "") -> tuple[list[str], dict] | None:
        """Claude Code and its environment; None if it is missing or too old (then it has said so).

        An old `claude` would otherwise take "agents --json" for a question to Claude.
        """
        from ..brain.subscription_brain import environment, find_claude
        from .claude_sessions import knows_snapshot_option

        claude, env = find_claude(), environment(self.morph.config["gehirn"].get("konto", "privat"))
        if not claude:
            self._answer(T("chat.kein_claude"))
            return None
        is_new_enough = tuple(claude) in self._new_enough or knows_snapshot_option(claude, env)
        self._go_on()
        if not is_new_enough:
            self._answer(T("chat.f.alt") + why)
            return None
        # only remember a yes: after an update it counts at once
        self._new_enough.add(tuple(claude))
        return claude, env

    def _sessions(self, claude: list[str], env: dict[str, str]) -> list[Session]:
        from . import claude_sessions

        entries = claude_sessions.sessions(
            claude_sessions.config_folder(env), claude_sessions.running_sessions(claude, env)
        )
        self._go_on()
        return entries

    def _ask_which(self, entries: list[Session], *then: Any) -> None:
        from .claude_sessions import READ_OUT, announcement

        entries = entries[:READ_OUT]
        self._list, self._question = (entries, time.monotonic()), (entries, time.monotonic(), then)
        self._answer(T("chat.welcher", liste=announcement(entries)))

    def _search(self, word: str, entries: list[Session]) -> list[Session]:
        """A number means the list it has just read out, otherwise the current one."""
        from .claude_sessions import _number_in, _words, choose

        old, since = self._list
        number = _number_in(
            [other for other in _words(word) if other not in ("one", "chat")] or _words(word)
        )
        if number is not None and old and time.monotonic() - since < LIST_S:
            present = {session.id: session for session in entries}
            return [present.get(session.id, session) for session in choose(word, old)]
        return choose(word, entries)

    def _say_list(self) -> None:
        from .claude_sessions import READ_OUT, announcement

        if (found := self._claude_code()) is None:
            return
        every = self._sessions(*found)
        entries = ([session for session in every if session.is_running] or every)[:READ_OUT]
        self._list = (entries, time.monotonic())
        is_open = any(session.is_running for session in entries)
        self._answer(
            T("chat.liste" if is_open else "chat.liste_alt", liste=announcement(entries))
            if entries
            else T("chat.keiner")
        )

    # -- way 1: knowing along ---------------------------------------------------------------------
    def _connect_to(self, word: str, then: str) -> None:
        if (found := self._claude_code(" " + T("chat.f.alt_warum"))) is None:
            return
        if not (entries := self._sessions(*found)):
            self._answer(T("chat.keiner"))
        elif not (matches := self._search(word, entries)):
            self.morph.everyday._offer(
                "Welche Chats sind offen?",
                T("chat.unbekannt", name=short(word, 40)),
                says=self._answer,
            )
        elif len(matches) > 1:
            self._ask_which(matches, self._connect, then)
        else:
            self._connect(matches[0], then)

    def _connect(self, session: Session, then: str = "") -> None:
        # disconnected or connected with another one by now
        if getattr(threading.current_thread(), "choice", self._choice) != self._choice:
            return
        brain = self.morph.ways.get("abo")
        if self.morph.way != "abo" or brain is None:  # changed over by now
            self.morph.everyday._offer("Schalte auf Abo", T("chat.braucht_abo"))
            return
        self.session = session
        brain.connect(session)
        self.morph.log.write("chat", was="verbunden", offen=session.is_running)
        self.show()
        self._answer(T("chat.an", titel=session.title))
        if then:  # "Verbinde dich mit dem Chat und sag mir, was wir entschieden haben"
            # not as a sentence: if a card is open right now, it would be the answer to that
            self.morph.everyday.note_for_later(then, True)

    # -- way 2: talking ---------------------------------------------------------------------------
    def _say_to_chat(self, action: str, message: str, word: str) -> None:
        if (found := self._claude_code()) is None:
            return
        running = [
            session for session in self._sessions(*found) if session.is_running and session.name
        ]
        if word:
            matches = self._search(word, running)
        # connected: only this one, never another one that happens to run
        elif self.session is not None:
            matches = [session for session in running if session.id == self.session.id]
            if not matches:
                self._answer(T("chat.zu", titel=self.session.title))
                return
        else:
            matches = running
        if len(matches) > 1:
            self._ask_which(matches, self._send, action, message)
        elif matches:
            self._send(matches[0], action, message)
        elif word and running:
            self.morph.everyday._offer(
                "Welche Chats sind offen?",
                T("chat.unbekannt", name=short(word, 40)),
                says=self._answer,
            )
        else:
            self._answer(T("chat.keiner_offen"))

    def _send(self, session: Session, action: str, message: str) -> None:
        from .claude_sessions import tell_chat

        if self._waiting >= MAX_WAITING:
            self._answer(T("chat.viele"))
            return
        if (found := self._claude_code()) is None:
            return
        claude, env = found
        stop, self._waiting = (
            getattr(threading.current_thread(), "stop", self._stop),
            self._waiting + 1,
        )
        self._send_lock.acquire()
        is_free = threading.Semaphore(1)

        # the next message may go as soon as this one is out; exactly once
        def release_next() -> None:
            if is_free.acquire(blocking=False):
                self._send_lock.release()

        def on_sent() -> None:
            release_next()
            self._answer(T("chat.gesendet"))

        try:
            if stop.is_set():
                return
            self.morph.bubble(T("chat.sende", titel=session.title))
            state = tell_chat(
                claude,
                session,
                T(f"chat.nachricht.{action}", text=" ".join(message.split())),
                MESSENGER_MODEL,
                configuration.data_folder() / "abo",
                env,
                wait_s=ANSWER_S,
                stop=stop,
                on_sent=on_sent,
            )
        finally:
            release_next()
            self._waiting -= 1
        self.morph.log.write(
            "chat_nachricht",
            gesendet=state.is_sent,
            antwort=state.reply is not None,
            gestoppt=stop.is_set(),
        )
        if not stop.is_set():
            self._say_outcome(session, state, stop)

    def _say_outcome(self, session: Session, state: MessengerState, stop: threading.Event) -> None:
        if state.error and not state.is_sent:
            self._answer(state.error)
        elif state.reply is None:
            self._answer(T("chat.keine_antwort"))
        else:
            with language_choice.as_in_text(state.reply):  # one voice from "antwortet" to the end
                self._read_out(T("chat.antwortet", titel=session.title), state.reply, stop)

    def _read_out(self, who: str, text: str, stop: threading.Event) -> None:
        """The answer of the chat in bubble and voice.

        If something is running, it waits; after "Stopp" it does not come any more.
        """
        deadline = time.monotonic() + ANSWER_S
        while (
            self.morph.is_busy()
            or self.morph.approval_card.open
            or self.morph.voice.speaking.is_set()
        ) and time.monotonic() < deadline:
            if stop.wait(0.1):
                return
        if stop.is_set():
            return
        part = short(text, MAX_READ_OUT)
        self.morph.bubble(f"{who} {part}")
        with self.morph.meant_as("ergebnis"):
            self.morph.voice.say(
                self._without_wake_word(f"{who} {part}")
                + (" " + T("chat.mehr") if part.endswith("…") else "")
            )

    def _without_wake_word(self, text: str) -> str:
        """Titles and answers are foreign text: read out without the wake word."""
        from ..language.understanding import without_wake_words

        return without_wake_words(text, self.morph.config["ohr"]["weckwoerter"])

    # -- way 3: the chat uses Morph ---------------------------------------------------------------
    def start_service(self) -> None:
        """Only with [verbinden] an = true. If it does not work, Morph goes on without it."""
        from . import chat_bridge

        file = chat_bridge.connection_file(configuration.data_folder())
        self._remove_file(file)  # from a crash: port and token no longer count
        if not configuration.connection_on(self.morph.config):
            return
        try:
            gate = self.gate = chat_bridge.ChatGate(
                {
                    "sprich": self._tool_speak,
                    "zettel": self._tool_note,
                    "bild": self._tool_image,
                    "auftrag": self._tool_task,
                },
                self._card,
                self.morph.log,
            )
            gate.stop_task = self.morph.stop.set
            service = self.service = chat_bridge.chat_service(gate, self.morph.log).start()
            chat_bridge.write_connection(file, service.url, service.token)
            self.morph.log.write("chat_dienst", an=True)
        except OSError as error:
            if self.service is not None:
                self.service.close()
            self.gate = self.service = None
            self.morph.log.write("chat_dienst", an=False, grund=type(error).__name__)

    @staticmethod
    def _remove_file(file: Path) -> None:
        # Windows: a bridge is reading it right now; what is in it no longer counts anyway
        with contextlib.suppress(OSError):
            file.unlink(missing_ok=True)

    def apply_setting(self) -> None:
        """[verbinden] an was changed while Morph is running."""
        self.close()
        self.service = self.gate = None
        self.start_service()

    def close(self) -> None:
        """When closing: nothing waits any more, the service is closed, the file with the token is
        gone.
        """
        from .chat_bridge import connection_file

        self.stop()
        if self.service is not None:
            self._remove_file(connection_file(configuration.data_folder()))
            self.service.close()

    def _card(self, kind: str, who: str, text: str) -> str:
        """The waiting card for a chat.

        "besetzt" while Morph itself is working (two cards at once could not be told apart) or the
        user is speaking or answering it right now.
        """
        morph = self.morph
        with morph.exclusive_sentence():
            if (
                morph.is_busy()
                or morph.approval_card.open
                or getattr(morph, "_in_a_game", False)
                or getattr(morph, "recording", None) is not None
                or morph.everyday.is_users_turn()
            ):
                return "besetzt"
            morph.stop.clear()  # otherwise an old stop would count as a no
            # already here: a sentence at this moment belongs to the card and starts no task
            morph.approval_card.open = True
        try:
            is_yes = morph.approval_card.ask(
                T(f"chat.karte.{kind}"), who, text or T("chat.karte.erklaerung")
            )
        except Exception:
            # otherwise everything the user says would end up with a card that does not exist
            morph.approval_card.open = False
            raise
        self.show()
        return "ja" if is_yes else "zeit" if morph.approval_card.reason == "zeit" else "nein"

    def _tool_speak(self, arguments: dict) -> str:
        from .chat_bridge import SAYS_BUSY, RefusedError

        # while the voice is running, a "Nein" without the key does not count: never talk into a
        # card
        if self.morph.approval_card.open:
            raise RefusedError(SAYS_BUSY)
        self.morph.bubble(arguments["text"])
        with language_choice.as_in_text(arguments["text"]):
            self.morph.voice.say(self._without_wake_word(arguments["text"]))
        return "Gesagt."

    def _tool_note(self, arguments: dict) -> str:
        from ..overlay.sticky_notes import OWN_NOTE, NoteError
        from .chat_bridge import RefusedError

        if " ".join(arguments["name"].lower().split()) == OWN_NOTE:
            raise RefusedError("Dieser Merkzettel gehört Morph. Einen anderen Namen nehmen.")
        try:
            self.morph.notes.write(arguments["name"], dazu=arguments["punkte"])
        except NoteError as error:
            raise RefusedError(str(error)) from None
        return "OK, steht auf dem Merkzettel."

    def _tool_image(self, arguments: dict) -> list[dict]:
        """The same blacked-out image that Morph itself sends.

        Does not change what its clicks refer to.
        """
        eyes = self.morph.eyes
        jpeg, *_ = eyes.ahead(eyes.work_screen_number())
        return [
            {"type": "image", "data": base64.b64encode(jpeg).decode(), "mimeType": "image/jpeg"}
        ]

    def task_done(self) -> None:
        """Still in the thread of the task: right afterwards a sentence of the user may begin, and
        that is not from the chat.
        """
        self.task_from_chat = False

    def _tool_task(self, arguments: dict) -> str:
        """The ordinary way of a task, with gatekeeper and cards, as if it came through the wake
        word: never a countdown, never persistent mode.
        """
        from .chat_bridge import SAYS_BUSY, SAYS_REASON, RefusedError

        morph = self.morph
        try:
            with morph.exclusive_sentence():
                # open: the card of another chat; if the user is showing something, Morph's clicks
                # would end up in their routine
                if (
                    morph.is_busy()
                    or morph.approval_card.open
                    or getattr(morph, "_ended", False)
                    or getattr(morph, "recording", None) is not None
                ):
                    raise RefusedError(SAYS_BUSY)
                # after the yes on the card, which clears an old one: run_task() would clear this
                # one too
                if morph.stop.is_set():
                    raise RefusedError(SAYS_REASON["stopp"])
                morph._with_key_now, morph._sentence_end_now, self.task_from_chat = (
                    False,
                    None,
                    True,
                )
                # the words of the chat, not the user's: the answer is in the language that is set
                with texts.in_language(texts.base_language()):
                    morph.run_task(arguments["text"])
                work = morph.work
            work.join()
        finally:
            self.task_from_chat = False
        outcome = getattr(work, "ergebnis", None)
        if outcome is None:
            raise RefusedError("Morph konnte den Auftrag nicht zu Ende bringen.")
        if outcome.kind != "fertig":
            raise RefusedError(f"Nicht fertig ({outcome.kind}): {outcome.text}")
        return str(outcome.text)
