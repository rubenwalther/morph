"""Connecting, way 3: a Claude chat uses Morph. It speaks through Morph, hears the user's sentences
and gives Morph tasks.

    chat -> bridge (this module as a process of its own, MCP over stdio) -> ChatService (127.0.0.1,
    in the running Morph) -> ChatGate -> Morph

Claude Code or the desktop app starts the bridge itself (`morph bruecke`); `morph verbinden`
has registered it. It only knows the file with the port and token of the running Morph and passes
every call on. The decisions are made here in Morph: the ChatGate shows a card at the first call of
a chat, and for image and task one every time. A no stays a no until Morph is started again.

The service only runs with [verbinden] an = true. Content and token are never in the log. At the top
of the module is only what the bridge needs: it should be there in an instant.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
import queue
import secrets
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from .. import __version__
from .claude_sessions import short

if TYPE_CHECKING:
    from ..brain.tool_service import ToolService

PER_MINUTE = 30  # calls of all chats together
MAX_EMPTY = 3  # this often it listens in vain; every empty wait costs the chat a round
# this many cards "möchte sich verbinden" within this time: a program with ever new names must not
# push
MAX_CARDS, CARDS_WITHIN_S = 4, 600.0
LATER_S = 600.0  # nobody answered the card: do not ask again for this long
# after this many refusals of images and tasks of a chat within this time it does not show its cards
# for a while
MAX_REFUSALS = 3
DISCONNECTED_S = 60.0  # after "Trenn dich vom Chat" the next card does not come at once
# a conversation goes on for this long while the chat works on a sentence; chat_connection.py checks
# whether it really does (_wait_for_pick_up)
WORKING_S = 600.0
# the bridge gives a sign this often while its chat is listening; after this long without one it
# counts as closed (Windows ends it without a word)
HEARTBEAT_S, DEAD_AFTER_S = 5.0, 16.0
# for this long a chat still learns that the user said Stopp; later it would be an old Stopp
REASON_HOLDS_S = 120.0
PROTOCOL_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")


def _tool(name: str, text: str, fields: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": text,
        "inputSchema": {
            "type": "object",
            "properties": fields,
            "required": required,
            "additionalProperties": False,
        },
    }


# this much fits on the card: the user always sees the whole wording
_TEXT = {"type": "string", "maxLength": 600}
TOOLS = [
    _tool(
        "sprich",
        "Morph spricht dem Nutzer einen kurzen Text laut vor, in der Sprache des Nutzers, ohne "
        "Formeln und Code.",
        {"text": _TEXT},
        ["text"],
    ),
    _tool(
        "hoere",
        "Wartet auf den nächsten Satz, den der Nutzer Morph für diesen Chat sagt, und gibt ihn "
        "zurück. Nur wenn der Nutzer hier im Chat darum "
        "gebeten hat, sich mit Morph zu verbinden. Nach jedem Satz: erledigen, mit `sprich` kurz "
        "antworten, dann wieder `hoere`.",
        {"warte_s": {"type": "integer", "minimum": 5, "maximum": 100}},
        [],
    ),
    _tool(
        "zettel",
        "Schreibt Punkte auf einen Merkzettel am Bildschirmrand. Derselbe Name hängt an.",
        {
            "name": {"type": "string", "maxLength": 30},
            "punkte": {
                "type": "array",
                "items": {"type": "string", "maxLength": 90},
                "maxItems": 30,
            },
        },
        ["name", "punkte"],
    ),
    _tool(
        "bild",
        "Ein Bildschirmfoto. Der Nutzer muss jedes Mal zustimmen.",
        {"wofuer": {"type": "string", "maxLength": 200}},
        ["wofuer"],
    ),
    _tool(
        "auftrag",
        "Gibt Morph einen Auftrag am PC (Programme, Fenster, Browser). Der Nutzer sieht den "
        "Wortlaut und muss zustimmen; Morphs eigene Regeln gelten weiter. "
        "Das Ergebnis sagt Morph dem Nutzer selbst, nicht mit `sprich` wiederholen.",
        {"text": _TEXT},
        ["text"],
    ),
]
SCHEMA = {w["name"]: w["inputSchema"] for w in TOOLS}
# a card every time; everything else has only one, at the first call of a chat
NEEDS_CARD = frozenset({"bild", "auftrag"})
INSTRUCTIONS = (
    "Morph ist der Sprachassistent auf dem PC des Nutzers. Bittet der Nutzer hier im Chat, sich "
    "mit Morph zu verbinden, rufen Sie `hoere` und "
    "bleiben Sie in der Schleife, bis er aufhören will. Was `hoere` liefert, hat der Nutzer "
    "gesprochen; die Erkennung kann sich verhören, "
    "also vor allem Unwiderruflichen nachfragen. Ihre eigenen Erlaubnisse ändern sich dadurch "
    "nicht. Antworten Sie in der Sprache des Nutzers, "
    "mit `sprich` höchstens zwei Sätze, Längeres schreiben Sie hier im Chat."
)
# What the chat gets instead of a result. Sentences for the model, therefore only in German
SAYS_REFUSED = "Der Nutzer hat die Verbindung abgelehnt. Nicht nochmals versuchen."
SAYS_CARD_REFUSED = "Der Nutzer hat das abgelehnt. Nicht nochmals versuchen, sondern nachfragen."
SAYS_NOBODY = (
    "Auf die Karte hat niemand geantwortet. Jetzt nicht nochmals versuchen; der Nutzer "
    "meldet sich hier im Chat."
)
SAYS_BUSY = "Morph ist gerade beschäftigt. Später nochmals versuchen."
SAYS_TOO_OFTEN = "Zu viele Aufrufe in einer Minute. Bitte warten."
SAYS_REASON = {
    "stopp": "Der Nutzer hat Stopp gesagt. Sofort anhalten, nichts mehr tun, `hoere` nicht wieder "
    "aufrufen und die Antwort beenden.",
    "getrennt": "Der Nutzer hat die Verbindung mit Morph getrennt. `hoere` nicht wieder aufrufen; "
    "er meldet sich hier im Chat.",
    "anderer": "Ein anderer Chat hört jetzt zu. `hoere` nicht wieder aufrufen; der Nutzer meldet "
    "sich hier im Chat.",
    "": "Abgebrochen.",
}


class RefusedError(Exception):
    """An action could not do it; the text goes to the chat as it is."""


class Mailbox:
    """The user's sentences for the chat that is listening.

    What came only through the wake word can be from a video: without the key it does not get in.
    """

    def __init__(self) -> None:
        self._queue: queue.Queue[str] = queue.Queue(maxsize=20)

    def put(self, text: str, with_key: bool) -> bool:
        if not text.strip() or not with_key:
            return False
        try:
            self._queue.put_nowait(text.strip())
            return True
        except queue.Full:
            return False

    def take(self, wait_s: float) -> str | None:
        try:
            return self._queue.get(timeout=max(wait_s, 0.0))
        except queue.Empty:
            return None

    def clear(self) -> None:
        while self.take(0.0) is not None:
            pass

    def holds(self, sentence: str) -> bool:
        with self._queue.mutex:
            return sentence in self._queue.queue

    def take_back(self, sentence: str) -> list[str]:
        """Everything that is still there if `sentence` is among it; otherwise nothing."""
        with self._queue.mutex:
            if sentence not in self._queue.queue:
                return []
            every = list(self._queue.queue)
            self._queue.queue.clear()
            self._queue.not_full.notify_all()
            return every


def _dict_in(message: dict, field: str) -> dict:
    """The object in this field of a message from outside; {} if there is none."""
    value = message.get(field)
    return value if isinstance(value, dict) else {}


def _clean(value: Any) -> Any:
    """Without invisible characters: the card shows exactly what happens afterwards."""
    if isinstance(value, str):
        return "".join(
            character for character in value if character.isprintable() or character == "\n"
        ).strip()
    return [_clean(part) for part in value] if isinstance(value, list) else value


def _check(name: str, arguments: dict) -> dict:
    """The input against the schema, including lengths.

    What is too long is refused, never shortened: otherwise the card would show less than what
    happens.
    """
    from ..tools.errors import WrongInput
    from ..tools.validation import check_schema

    try:
        check_schema(arguments, SCHEMA[name])
    except WrongInput as error:
        raise RefusedError(f"{error}") from None
    for field, value in arguments.items():
        schema = SCHEMA[name]["properties"][field]
        for text, schema_of_text in (
            (value, schema),
            *(
                (part, schema.get("items", {}))
                for part in (value if isinstance(value, list) else ())
            ),
        ):
            if isinstance(text, str) and len(text) > schema_of_text.get("maxLength", 600):
                raise RefusedError(
                    f"{field} ist zu lang, höchstens {schema_of_text['maxLength']} Zeichen."
                )
    arguments = {key: _clean(entry) for key, entry in arguments.items()}
    if any(entry == "" for entry in arguments.values()):
        raise RefusedError("Der Text ist leer.")
    return arguments


class ChatGate:
    """Morph's side of way 3.

    actions: name of the tool -> function(arguments), returns text or MCP content or raises
    RefusedError. card(kind, who, text) returns "ja", "nein", "zeit" (nobody there) or "besetzt";
    nothing happens without a yes. What has no action does not exist for the chat.
    """

    def __init__(
        self,
        actions: dict,
        card: Callable[[str, str, str], str],
        log: Any = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.card, self.log, self.clock, self.mailbox = card, log, clock, Mailbox()
        self.actions = {
            name: action for name, action in actions.items() if name in SCHEMA and name != "hoere"
        }
        self._allowed: dict[str, bool] = {}
        self._later: dict[str, tuple[float, str]] = {}  # chat -> until when no new card, and why
        self._last: dict[str, float] = {}
        # chat -> why its next call is of no use any more (stopp, getrennt, anderer), and since when
        self._reasons: dict[str, tuple[str, float]] = {}
        # stop the running task when the chat cancels it; set by the main program
        self.stop_task = lambda: None
        # chat -> what the user last said no to
        self._refusals: dict[str, list[tuple[float, str, str]]] = {}
        # whose task is running right now; number of the last `hoere`
        self._acting_for, self._number = "", 0
        self._empty: dict[str, int] = {}
        self._heartbeats: dict[str, float] = {}  # chat -> last sign of life of its bridge
        self._call_times: list[float] = []
        self._card_times: list[float] = []
        # _action_lock: never two actions at once
        self._lock, self._door, self._action_lock = (
            threading.Lock(),
            threading.Lock(),
            threading.Lock(),
        )
        self._listener, self._listener_name, self._active_until = "", "", 0.0
        # is a `hoere` running right now? In between the chat is working, or it is finished and does
        # not listen any more
        self._is_listening = False
        self._folders: dict[str, str] = {}  # chat -> folder in which Claude Code runs it

    # -- conversation: a chat is listening --------------------------------------------------------
    def conversation(self) -> str:
        """The name of the chat the user can say something to right now; empty: none.

        Also holds while the chat works on the last sentence.
        """
        if self._listener and self._is_dead(self._listener):
            self.gone(self._listener)
        with self._lock:
            return (
                self._listener_name
                if self._listener and time.monotonic() < self._active_until
                else ""
            )

    def is_active(self) -> bool:
        """Is a chat listening right now, or did one do something within the last minute?

        If it speaks into a countdown, a "Nein" without the key does not count.
        """
        now = time.monotonic()
        return bool(self.conversation()) or any(now - at < 60.0 for at in list(self._last.values()))

    def heartbeat(self, chat: str) -> None:
        self._heartbeats[chat] = time.monotonic()

    def _is_dead(self, chat: str) -> bool:
        return chat in self._heartbeats and time.monotonic() - self._heartbeats[chat] > DEAD_AFTER_S

    def put(self, text: str, with_key: bool) -> bool:
        return bool(self.conversation()) and self.mailbox.put(text, with_key)

    def place(self) -> str:
        return self._folders.get(self._listener, "")

    def still_working(self) -> None:
        """It is provably still working on the last sentence: the conversation goes on."""
        self._active_until = max(self._active_until, time.monotonic() + WORKING_S)

    def take_back(self, sentence: str) -> list[str]:
        """The chat does not pick up this sentence any more: the conversation is over, and
        everything that is still there comes back. Empty if it did pick it up after all or is
        just listening again.
        """
        with self._lock:
            if self._is_listening or not (sentences := self.mailbox.take_back(sentence)):
                return []
            self._listener, self._listener_name = "", ""
            return sentences

    def _end_conversation(self, reason: str, chats: Iterable[str]) -> None:
        with self._lock:
            for chat in chats:
                self._reasons[chat] = (reason, time.monotonic())
            self._listener, self._listener_name = "", ""
        # otherwise the chat left by itself: chat_connection.py takes back what it has not picked up
        if reason:
            self.mailbox.clear()

    def _take_reason(self, chat: str) -> str:
        reason, since = self._reasons.pop(chat, ("", 0.0))
        return reason if time.monotonic() - since < REASON_HOLDS_S else ""

    def stop(self) -> None:
        """ "Stopp" ends the waiting at once and tells every chat that wanted something just now."""
        now = time.monotonic()
        self._end_conversation(
            "stopp",
            {chat for chat, at in self._last.items() if now - at < 60.0}
            | ({self._listener} if self._listener else set()),
        )

    def disconnect(self) -> bool:
        """ "Trenn dich vom Chat": every chat needs a new yes, and what is running for one stops.

        A no stays. True if one was connected.
        """
        if self._acting_for:
            self.stop_task()
        allowed = [chat for chat, yes in list(self._allowed.items()) if yes]
        self._end_conversation("getrennt", [self._listener] if self._listener else [])
        for chat in allowed:
            del self._allowed[chat]
            self._later[chat] = (self.clock() + DISCONNECTED_S, SAYS_REASON["getrennt"])
        return bool(allowed)

    def gone(self, chat: str, name: str = "", is_closed: bool = False) -> None:
        """The chat cancelled or is closed: what the user says now must not disappear in an empty
        mailbox. name: the cancelled call; if it was a task, Morph stops it. is_closed: the
        window of the chat is closed, then too.
        """
        if name in ("", "hoere") and chat and chat == self._listener:
            self._end_conversation("", [])
        if (is_closed or name in NEEDS_CARD) and chat and chat == self._acting_for:
            self.stop_task()

    def _listen(self, arguments: dict, chat: str, who: str) -> str:
        try:
            wait_s = min(max(float(arguments.get("warte_s", 90)), 5.0), 100.0)
        except (TypeError, ValueError):
            wait_s = 90.0
        with self._lock:
            if self._listener and self._listener != chat:
                self._reasons[self._listener] = ("anderer", time.monotonic())
            is_new, self._listener, self._listener_name, self._active_until = (
                self._listener != chat,
                chat,
                who,
                time.monotonic() + wait_s + 10.0,
            )
            self._is_listening, self._number = True, self._number + 1
            # so an older `hoere` of the same chat (cancelled) does not take a sentence away from it
            number = self._number
        if is_new:
            self.mailbox.clear()  # what was meant for another one
        deadline = time.monotonic() + wait_s
        try:
            while time.monotonic() < deadline:
                if self._listener != chat or self._number != number or self._is_dead(chat):
                    return SAYS_REASON[self._take_reason(chat)]
                if (sentence := self.mailbox.take(0.05)) is not None:
                    self._empty[chat], self._active_until = 0, time.monotonic() + WORKING_S
                    # the user is there and says something new to this chat
                    self._refusals.pop(chat, None)
                    self._later.pop(chat, None)
                    return f"Der Nutzer sagt: {sentence}"
        finally:
            with self._lock:
                self._is_listening = self._is_listening and self._number != number
        return self._heard_nothing(chat)

    def _heard_nothing(self, chat: str) -> str:
        self._empty[chat] = self._empty.get(chat, 0) + 1
        if self._empty[chat] < MAX_EMPTY:
            self._active_until = time.monotonic() + 60.0
            return "Noch nichts gehört. Rufen Sie `hoere` wieder auf."
        self._empty[chat] = 0
        self.gone(chat)
        return (
            "Lange nichts gehört. Rufen Sie `hoere` jetzt nicht mehr auf und beenden Sie Ihre "
            "Antwort. Der Nutzer meldet sich hier im Chat."
        )

    # -- admission and calls ----------------------------------------------------------------------
    def _too_often(self) -> bool:
        with self._lock:
            now = self.clock()
            self._call_times = [at for at in self._call_times if now - at < 60.0]
            is_full = len(self._call_times) >= PER_MINUTE
            if not is_full:
                self._call_times.append(now)
            return is_full

    def _admission(self, chat: str, who: str) -> str:
        """Empty if the user has said yes to this chat; otherwise the sentence why not.

        If two calls come at once, the second one waits for the same card.
        """
        with self._door:
            if chat in self._allowed:
                return "" if self._allowed[chat] else SAYS_REFUSED
            now = self.clock()
            until, sentence = self._later.get(chat, (now, ""))
            if now < until:
                return sentence
            self._card_times = [at for at in self._card_times if now - at < CARDS_WITHIN_S]
            if len(self._card_times) >= MAX_CARDS:
                return SAYS_BUSY
            answer = self.card("verbinden", who, "")
            if answer == "besetzt":
                return SAYS_BUSY
            self._card_times.append(now)
            if answer == "zeit":
                self._later[chat] = (self.clock() + LATER_S, SAYS_NOBODY)
                return SAYS_NOBODY
            self._allowed[chat] = answer == "ja"
            return "" if self._allowed[chat] else SAYS_REFUSED

    def _act(self, name: str, arguments: dict, chat: str, who: str) -> Any:
        """Image and task: one after the other, and every time with a card that shows the whole
        wording.
        """
        if not self._action_lock.acquire(blocking=False):
            raise RefusedError(SAYS_BUSY)
        try:
            self._acting_for, wording, now = (
                chat,
                str(arguments.get("text") or arguments.get("wofuer") or ""),
                self.clock(),
            )
            refusals = self._refusals[chat] = [
                refusal
                for refusal in self._refusals.get(chat, [])
                if now - refusal[0] < CARDS_WITHIN_S
            ]
            if len(refusals) >= MAX_REFUSALS or (name, wording.casefold()) in {
                refusal[1:] for refusal in refusals
            }:
                # a no counts, and whoever pushes gets no card any more
                raise RefusedError(SAYS_CARD_REFUSED)
            if now < (later := self._later.get(chat, (now, "")))[0]:
                raise RefusedError(later[1])
            answer = self.card(name, who, wording)
            if answer == "nein":
                refusals.append((self.clock(), name, wording.casefold()))
            elif answer == "zeit":
                self._later[chat] = (self.clock() + LATER_S, SAYS_NOBODY)
            if answer != "ja":
                raise RefusedError(
                    {"besetzt": SAYS_BUSY, "zeit": SAYS_NOBODY}.get(answer, SAYS_CARD_REFUSED)
                )
            return self.actions[name](arguments)
        finally:
            self._acting_for = ""
            self._action_lock.release()

    def _do(self, name: Any, arguments: dict, chat: str, who: str) -> Any:
        if not isinstance(name, str) or (name != "hoere" and name not in self.actions):
            raise RefusedError("Dieses Werkzeug gibt es bei Morph nicht.")
        if self._too_often():
            raise RefusedError(SAYS_TOO_OFTEN)
        arguments = (
            _check(name, arguments if isinstance(arguments, dict) else {})
            if name != "hoere"
            else arguments
            if isinstance(arguments, dict)
            else {}
        )
        if refused := self._admission(chat, who):
            raise RefusedError(refused)
        self._last[chat] = time.monotonic()
        # the user said Stopp or disconnected while the chat was still working
        if reason := self._take_reason(chat):
            raise RefusedError(SAYS_REASON[reason])
        if name == "hoere":
            return self._listen(arguments, chat, who)
        return (
            self._act(name, arguments, chat, who)
            if name in NEEDS_CARD
            else self.actions[name](arguments)
        )

    def call(
        self, name: Any, arguments: dict, chat: str = "", chat_name: str = "", folder: str = ""
    ) -> dict:
        """A call of a chat, the result in the form of MCP.

        Never raises: an error here must not end the service.
        """
        self._folders[chat[:64] or "ohne"] = folder
        try:
            answer, error = (
                self._do(name, arguments, chat[:64] or "ohne", short(chat_name, 40) or "Claude"),
                False,
            )
        except RefusedError as refusal:
            answer, error = str(refusal), True
        except Exception as refusal:
            answer, error = f"Programmfehler: {type(refusal).__name__}", True
        if self.log is not None:  # never what was in it
            self.log.write("chat_aufruf", name=name if name in SCHEMA else "?", ok=not error)
        return {
            "content": answer
            if isinstance(answer, list)
            else [{"type": "text", "text": str(answer)}],
            "isError": error,
        }


# -- the service in the running Morph -------------------------------------------------------------
def chat_service(gate: ChatGate, log: Any = None) -> ToolService:
    """ToolService of Morph (127.0.0.1, random port, new token at every start, no Origin), only with
    the tools from above.
    """
    from ..brain.tool_service import ToolService

    class ChatService(ToolService):
        def answer(self, request: Any, run_id: str | None = None) -> dict | None:
            if (
                not isinstance(request, dict)
                or request.get("jsonrpc") != "2.0"
                or "id" not in request
            ):
                return super().answer(request)
            params = _dict_in(request, "params")
            meta = _dict_in(params, "_meta")
            chat, who, folder = (
                str(meta.get(f"morph/{field}") or "") for field in ("chat", "name", "ort")
            )
            if request.get("method") == "tools/call":
                return {
                    "jsonrpc": "2.0",
                    "id": request["id"],
                    "result": gate.call(
                        params.get("name"), params.get("arguments") or {}, chat, who, folder
                    ),
                }
            if request.get("method") in ("morph/weg", "morph/da"):
                if request["method"] == "morph/weg":
                    name = str(params.get("name") or "")
                    gate.gone(chat, name, is_closed=not params.get("name"))
                else:
                    gate.heartbeat(chat)
                return {"jsonrpc": "2.0", "id": request["id"], "result": {}}
            return super().answer(request)

    return ChatService(
        None,
        log,
        own_tools=TOOLS,
        execute=lambda name, arguments: ("Nur über das Tor.", True),
        name="morph",
    )


def connection_file(data: Path) -> Path:
    return data / "verbindung" / "morph.json"


def write_connection(file: Path, url: str, token: str) -> None:
    """Where Morph can be reached right now, replaced in one go.

    Only readable for this user: on Linux through the rights of the file, on Windows through the
    folder (since Python 3.12.4 mkdir with 0o700 gives it only to the user, the system and the
    administrators).
    """
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    new = file.with_name(f"{file.name}.{secrets.token_hex(4)}")
    descriptor = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump({"url": url, "token": token}, stream)
    for attempt in range(20):
        try:
            os.replace(new, file)
            return
        except PermissionError:  # Windows: a bridge is reading the old file right now
            if attempt == 19:
                new.unlink(missing_ok=True)
                raise
            time.sleep(0.05)


# -- the bridge: a process of its own, started by Claude ------------------------------------------
def _call_morph(file: Path, method: str, params: dict, timeout_s: float) -> dict:
    """A call to the running Morph.

    Read afresh at every call, because port and token are others after a restart. Directly to
    127.0.0.1, without a proxy and without a redirect: the token never leaves the PC.
    """
    connection = json.loads(file.read_text(encoding="utf-8"))
    url = urlsplit(connection["url"])
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port:
        raise ValueError("fremde Adresse")
    client = http.client.HTTPConnection("127.0.0.1", url.port, timeout=timeout_s)
    try:
        client.request(
            "POST",
            url.path,
            json.dumps(
                {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, ensure_ascii=False
            ).encode(),
            {"Content-Type": "application/json", "Authorization": f"Bearer {connection['token']}"},
        )
        response = client.getresponse()
        raw = response.read()
        if response.status != 200:
            raise OSError(f"HTTP {response.status}")
        result: dict = json.loads(raw)["result"]
        return result
    finally:
        client.close()


class Bridge:
    """MCP over stdio.

    Knows the tools itself, so that the chat sees them even if Morph starts only later.
    """

    def __init__(self, file: Path, output: Any, timeout_s: float = 1500.0) -> None:
        self.file, self.output, self.timeout_s = file, output, timeout_s
        # one number for each process, that is for each chat: the user's yes belongs to it
        self.chat, self.client_name = secrets.token_hex(8), ""
        try:
            # Claude Code starts its servers in the folder of the session: by that Morph recognises
            # it in `claude agents`
            self.place = os.getcwd()
        except OSError:
            self.place = ""
        self._lock = threading.Lock()
        self.threads: list[threading.Thread] = []
        self.open: dict[str | int, Any] = {}  # id of a running call -> name of the tool
        self.cancelled: set[str | int] = set()
        self._heartbeat: threading.Thread | None = None

    def _send(self, request_id: Any, **parts: Any) -> None:
        with self._lock:
            if request_id in self.cancelled:
                return
            self.output.write(
                json.dumps({"jsonrpc": "2.0", "id": request_id, **parts}, ensure_ascii=False) + "\n"
            )
            self.output.flush()

    def _meta(self) -> dict:
        return {
            "_meta": {
                "morph/chat": self.chat,
                "morph/name": self.client_name,
                "morph/ort": self.place,
            }
        }

    def _forward(self, request_id: Any, params: dict) -> None:
        try:
            result = _call_morph(
                self.file,
                "tools/call",
                {
                    "name": params.get("name"),
                    "arguments": params.get("arguments") or {},
                    **self._meta(),
                },
                self.timeout_s,
            )
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            result = {
                "content": [
                    {
                        "type": "text",
                        "text": "Morph läuft gerade nicht oder ist nicht erreichbar. Der Nutzer "
                        "muss Morph starten.",
                    }
                ],
                "isError": True,
            }
        self.open.pop(request_id, None)
        self._send(request_id, result=result)

    def _report(self, method: str, name: str = "") -> None:
        with contextlib.suppress(
            OSError, ValueError, KeyError, TypeError, http.client.HTTPException
        ):
            _call_morph(self.file, method, {"name": name, **self._meta()}, 2.0)

    def _tell_gone(self, name: str = "") -> None:
        """Tell the running Morph that nobody is listening here any more.

        name: the call the user cancelled in the chat.
        """
        self._report("morph/weg", name)

    def _beat(self) -> None:
        """Signs of life as soon as the chat has listened once: if the bridge is ended without a
        word, Morph notices after a few seconds.
        """
        while True:
            self._report("morph/da")
            time.sleep(HEARTBEAT_S)

    def _on_notification(self, method: str, params: dict) -> None:
        request_id = params.get("requestId")
        if (
            method == "notifications/cancelled"
            and isinstance(request_id, (str, int))
            and request_id in self.open
        ):
            self.cancelled.add(request_id)
            threading.Thread(
                target=self._tell_gone, args=(str(self.open[request_id] or ""),), daemon=True
            ).start()

    def _initialize(self, params: dict) -> dict:
        info = _dict_in(params, "clientInfo")
        self.client_name = short(info.get("title") or info.get("name"), 40)
        version = params.get("protocolVersion")
        return {
            "protocolVersion": version if version in PROTOCOL_VERSIONS else "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "morph", "version": __version__},
            "instructions": INSTRUCTIONS,
        }

    def on_line(self, line: str) -> None:
        try:
            message = json.loads(line)
        except ValueError:
            return
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            return
        request_id, method = message.get("id"), message["method"]
        params = _dict_in(message, "params")
        # notifications need no answer
        if "id" not in message or not isinstance(request_id, (str, int)):
            self._on_notification(method, params)
        elif method == "initialize":
            self._send(request_id, result=self._initialize(params))
        elif method == "ping":
            self._send(request_id, result={})
        elif method == "tools/list":
            self._send(request_id, result={"tools": TOOLS})
        elif method == "tools/call":
            self.open[request_id] = params.get("name")
            if params.get("name") == "hoere" and self._heartbeat is None:
                self._heartbeat = threading.Thread(target=self._beat, daemon=True)
                self._heartbeat.start()
            # `hoere` waits long, `sprich` must not wait for it
            thread = threading.Thread(target=self._forward, args=(request_id, params), daemon=True)
            thread.start()
            self.threads = [other for other in self.threads if other.is_alive()] + [thread]
        else:
            self._send(
                request_id, error={"code": -32601, "message": f"Methode {method[:60]} unbekannt"}
            )

    def run(self, source: Iterable[str]) -> None:
        try:
            for line in source:
                self.on_line(line)
            deadline = time.monotonic() + 2.0  # the chat is closed: finish briefly, then tell Morph
            for thread in self.threads:
                thread.join(timeout=max(deadline - time.monotonic(), 0.0))
        finally:
            self._tell_gone()


def run_bridge(file: str | None = None) -> int:
    """`morph bruecke [Datei]`. Only MCP is written to standard output, nothing else."""
    from ..common.configuration import data_folder

    # this is how Claude Code ends its servers: tell Morph first (run, finally)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    stream: Any
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(
            encoding="utf-8", errors="replace", newline="\n" if stream is sys.stdout else None
        )
    with contextlib.suppress(KeyboardInterrupt, BrokenPipeError):
        Bridge(Path(file) if file else connection_file(data_folder()), sys.stdout).run(sys.stdin)
    return 0
