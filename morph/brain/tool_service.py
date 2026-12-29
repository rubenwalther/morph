"""MCP service for the subscription way: Claude Code calls Morph's tools over HTTP.

It runs inside the Morph process, so every action passes the same gatekeeper, the same approval card
and the same stage as on the API way. Only 127.0.0.1, a random port, and nothing without the secret
token in the header (401). Requests with an Origin header, that is from a browser, are refused, so
that no web page can talk to the service. Standard library only. Protocol: MCP Streamable HTTP,
JSON-RPC 2.0 over POST, answers as application/json.

The same class serves the browser helpers on the subscription way: each gets a service of its own
with its own token that offers only its browser tools (`own_tools`) and hands every call to its
helper (`execute`).
"""

from __future__ import annotations

import hmac
import json
import re
import secrets
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any

from .. import __version__
from ..common.event_log import place_of
from ..tools.errors import Stopped, nothing_follows
from ..tools.results import EARLIER_ERROR, image_block
from ..tools.tool_list import ONLY_MORPH, OWN_SCHEMAS, OWN_TOOLS
from ..tools.validation import MEMBERS

# Claude Code waits this long for a tool. Without it, it gives up on an HTTP service after exactly
# 60 s ("The operation timed out.", measured on 24.12.2026 with 2.1.357) while everything goes on
# here: the browser helpers needed 97, 134 and 128 s that day, and each time Claude had given them
# up before the results came. The same happened with every card that was up for more than a minute
# more helpers than places may take long; "Stopp" ends it at any time
TOOL_TIMEOUT_MS = 4 * 3_600_000

SCREEN_TOOLS = tuple(n for n, f in MEMBERS.items() if "gesperrt" not in f)
MAX_BODY = 1 << 20
BODY_TIMEOUT_S = 10.0  # a client that announces a body has to send it within this time
RUN_HEADER = "X-Dirigent-Lauf"
FULL_IMAGE = {"screenshot", "bildschirm", "warte_bis"}
DESCRIPTIONS = {
    "screenshot": "Bildschirmfoto. Alle Koordinaten beziehen sich in Pixeln auf das letzte volle "
    "Bild.",
    "zoom": "Vergrösserter Ausschnitt region=[x0, y0, x1, y1] in Pixeln des letzten vollen "
    "Bildes, zum genauen Lesen.",
    "left_click": "Linksklick bei coordinate=[x, y] (Pixel des letzten Bildes). text: "
    "Zusatztasten wie 'shift' oder 'ctrl'.",
    "right_click": "Rechtsklick bei coordinate=[x, y].",
    "middle_click": "Mittelklick bei coordinate=[x, y].",
    "double_click": "Doppelklick bei coordinate=[x, y].",
    "triple_click": "Dreifachklick bei coordinate=[x, y], markiert eine Zeile oder einen Absatz.",
    "left_click_drag": "Mit gedrückter linker Taste von start_coordinate nach coordinate ziehen "
    "(Zeichnen, Verschieben).",
    "mouse_move": "Maus nach coordinate=[x, y] bewegen, ohne zu klicken.",
    "scroll": "Rollen bei coordinate: scroll_direction up, down, left oder right, scroll_amount "
    "Schritte.",
    "type": "Text tippen, dort wo der Cursor steht. Umbrüche im Text schicken in Chats und "
    "Formularen nichts ab, das macht erst key Return. Nie, um in einem Text etwas zu "
    "löschen oder ein Wort zu ersetzen, auch nicht in dem, was Sie eben tippten: "
    "`text_aendern`.",
    "key": "Taste oder Kürzel drücken, z.B. 'Return', 'ctrl+s', 'alt+Tab'. repeat: wie oft.",
    "hold_key": "Taste für duration Sekunden halten.",
    "wait": "Kurz blind warten, duration Sekunden, höchstens 1.5. Worauf Sie warten (Fenster, "
    "Seite, Ruhe), sagt warte_bis: "
    "es kommt zurück, sobald es so weit ist, mit neuem Bild.",
    "cursor_position": "Nennt die Position des Mauszeigers im letzten Bild.",
}


def full_names(text: str) -> str:
    """All texts for Claude call a tool by its short name, `folge` for example, which is its name on
    the API way. In Claude Code it is mcp__dirigent__folge, and the short name sometimes only
    gave "No such tool available". So every text gets the name that can be called.
    """
    return re.sub(
        r"`([a-z_]+)`",
        lambda match: (
            f"`mcp__dirigent__{match[1]}`"
            if match[1] in OWN_SCHEMAS or match[1] in SCREEN_TOOLS
            else match[0]
        ),
        text,
    )


def do_nothing(*args: object) -> None:
    """Nobody wants to know what was done."""


def _field_schema(kind: str) -> dict:
    kind = kind.rstrip("?")
    if kind == "punkt":
        return {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    if kind == "bereich":
        return {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}
    return {"type": "string"} if kind == "text" else {"type": "number"}


def tool_descriptions() -> list[dict]:
    """The tools for tools/list: the screen tools from mitglieder.toml and Morph's own."""
    found = []
    for name in SCREEN_TOOLS:
        fields = MEMBERS[name]
        found.append(
            {
                "name": name,
                "description": full_names(DESCRIPTIONS.get(name, name)),
                "inputSchema": {
                    "type": "object",
                    "properties": {field: _field_schema(kind) for field, kind in fields.items()},
                    "required": [field for field, kind in fields.items() if not kind.endswith("?")],
                    "additionalProperties": False,
                },
            }
        )
    for tool in OWN_TOOLS:
        found.append(
            {
                "name": tool["name"],
                "description": full_names(tool["description"]),
                "inputSchema": json.loads(
                    full_names(json.dumps(tool["input_schema"], ensure_ascii=False))
                ),
            }
        )
    return found


def mcp_content(content: Any) -> list[dict]:
    """The result of Toolbox.run_round as MCP content: text stays text, images become image with
    mimeType.
    """
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    found = []
    for block in content or []:
        if block.get("type") == "text":
            found.append({"type": "text", "text": block["text"]})
        elif block.get("type") == "image":
            found.append(
                {
                    "type": "image",
                    "data": block["source"]["data"],
                    "mimeType": block["source"]["media_type"],
                }
            )
    return found or [{"type": "text", "text": "OK"}]


# at most this many actions per reply, counted over the whole task: the emergency brake for one that
# never ends
CALLS_PER_TURN = 8


class ToolService:
    def __init__(
        self,
        tools: Any,
        log: Any = None,
        max_calls: int = 80,
        own_tools: list[dict] | None = None,
        execute: Callable[[str, dict], tuple[str, bool]] | None = None,
        name: str = "dirigent",
    ) -> None:
        """own_tools and execute(name, arguments) -> (text, is_error): tools of its own instead of
        Morph's (browser helpers).
        """
        self.tools, self.log, self.max_calls = tools, log, max_calls
        self._own_tools, self._execute, self.name = own_tools, execute, name
        self.token = secrets.token_urlsafe(32)
        # set as soon as the task has to stop; subscription_brain.py then ends Claude Code
        self.stopped = ""
        # stopped because the task had too many actions (then it says so)
        self.limit_reached = False
        # turns: how many replies had actions; several actions in the same reply count as one
        self.calls = self.turns = 0
        self._counted: int | None = None
        # calls that are running right now (after a timeout perhaps a card that is still open)
        self.active = 0
        # id of the Claude Code that has the task (subscription_brain.py): no other one ever acts,
        # not even one that has just ended
        self.run_id = ""
        # (id of the call, name, input, result), from the subscription way, after every call and
        # before its answer: is the task done with it?
        self.done: Callable[..., None] = do_nothing
        # subscription_brain.Reply of the running task: what else is Claude writing in the same
        # reply?
        self.current_reply: Any = None
        # the reply in which an image was put off until the next step (Toolbox.image_missing)
        self._image_missing_since: int | None = None
        self._failed_reply: int | None = None  # the reply in which a step failed
        # id -> read_ahead.Gate: whoever began before the sentence was finished waits there
        self.gates: dict = {}
        self._lock = threading.Lock()  # never two actions at once
        service = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: object) -> None:  # nothing on the console
                pass

            def _send(self, code: int, data: dict | list | None = None) -> None:
                raw = json.dumps(data, ensure_ascii=False).encode() if data is not None else b""
                self.send_response(code)
                if data is not None:
                    self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _is_allowed(self) -> bool:
                if self.path.split("?")[0] != "/mcp":
                    self._send(404)
                    return False
                if self.headers.get("Origin"):
                    self._send(403)
                    return False
                expected = f"Bearer {service.token}".encode()
                if not hmac.compare_digest(
                    (self.headers.get("Authorization") or "").encode(), expected
                ):
                    self._send(401)
                    return False
                return True

            def _body(self) -> bytes | None:
                """Read the whole body, even if the request is rejected afterwards.

                Unread bytes would be taken for the next request on this connection, and Windows
                drops the answer if a connection is closed with some left. None: too long or
                missing.
                """
                size = self.headers.get("Content-Length") or "0"
                if size.isdecimal() and int(size) <= MAX_BODY:
                    self.connection.settimeout(BODY_TIMEOUT_S)
                    try:
                        return self.rfile.read(int(size))
                    except OSError:
                        pass
                    finally:
                        self.connection.settimeout(None)
                self.close_connection = True
                return None

            def do_POST(self) -> None:  # noqa: N802
                body = self._body()
                if not self._is_allowed():
                    return
                if not body:
                    return self._send(413 if body is None else 400)
                try:
                    request = json.loads(body)
                except ValueError:
                    return self._send(
                        400,
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32700, "message": "Parse error"},
                        },
                    )
                run_id = self.headers.get(RUN_HEADER)
                if isinstance(request, list):
                    answers = [
                        one
                        for one in (service.answer(item, run_id) for item in request)
                        if one is not None
                    ]
                    return self._send(200, answers) if answers else self._send(202)
                answer = service.answer(request, run_id)
                return self._send(202) if answer is None else self._send(200, answer)

            def do_GET(self) -> None:  # noqa: N802 - no event stream from this side
                if self._is_allowed():
                    self.send_response(405)
                    self.send_header("Allow", "POST")
                    self.send_header("Content-Length", "0")
                    self.end_headers()

            do_DELETE = do_GET  # noqa: N815

        class Server(ThreadingHTTPServer):
            # Claude Code closes connections abruptly: not an error
            def handle_error(self, request: Any, client_address: Any) -> None:
                import sys

                if not isinstance(
                    sys.exc_info()[1],
                    (ConnectionResetError, ConnectionAbortedError, BrokenPipeError),
                ):
                    super().handle_error(request, client_address)

        self._server = Server(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        self._thread: threading.Thread | None = None

    # -- life cycle -------------------------------------------------------------------------------
    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/mcp"

    def start(self) -> ToolService:
        if self._thread is None:
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
        return self

    def close(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            self._server.shutdown()
        self._server.server_close()

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def new_task(self, wait_s: float | None = None) -> bool:
        """Back to zero.

        If a call of the last task still hangs (the lock is taken), it waits at most wait_s and then
        returns False: the brain takes a new service instead of hanging itself.
        """
        if not self._lock.acquire(timeout=-1 if wait_s is None else max(wait_s, 0.0)):
            return False
        try:
            (
                self.stopped,
                self.calls,
                self.limit_reached,
                self._image_missing_since,
                self._failed_reply,
            ) = "", 0, False, None, None
            self.turns, self._counted = 0, None
        finally:
            self._lock.release()
        return True

    def cancel(self, reason: str) -> None:
        """The task is over: further calls of Claude Code are refused.

        Without the lock, so that this never waits.
        """
        self.stopped = self.stopped or reason

    def client_config(self, run_id: str = "") -> dict:
        """Content of the --mcp-config file for Claude Code.

        run_id tells the service which Claude Code a call comes from.
        """
        headers = {"Authorization": f"Bearer {self.token}"} | (
            {RUN_HEADER: run_id} if run_id else {}
        )
        return {
            "mcpServers": {
                self.name: {
                    "type": "http",
                    "url": self.url,
                    "headers": headers,
                    "timeout": TOOL_TIMEOUT_MS,
                }
            }
        }

    # -- JSON-RPC ---------------------------------------------------------------------------------
    def answer(self, request: Any, run_id: str | None = None) -> dict | None:
        if (
            not isinstance(request, dict)
            or request.get("jsonrpc") != "2.0"
            or not isinstance(request.get("method"), str)
        ):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request"},
            }
        method, request_id, params = (
            request["method"],
            request.get("id"),
            request.get("params") or {},
        )
        if "id" not in request:  # a notification, no answer
            return None

        def ok(result: object) -> dict:
            return {"jsonrpc": "2.0", "id": request_id, "result": result}

        if method == "initialize":
            return ok(
                {
                    "protocolVersion": params.get("protocolVersion") or "2025-06-18",
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": self.name, "version": __version__},
                }
            )
        if method == "ping":
            return ok({})
        if method == "tools/list":
            return ok(
                {
                    "tools": self._helper_tools()
                    if self._execute is not None
                    else self._own_tools
                    if self._own_tools is not None
                    else tool_descriptions()
                }
            )
        if method == "tools/call":
            # the same id as in the stream of Claude Code (checked with 2.1.353)
            call_id = (params.get("_meta") or {}).get("claudecode/toolUseId")
            return ok(
                self.call(
                    params.get("name"),
                    params.get("arguments") or {},
                    run_id,
                    call_id if isinstance(call_id, str) else None,
                )
            )
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"Methode {method} unbekannt"},
        }

    def _helper_tools(self) -> list[dict]:
        return [tool for tool in self._own_tools or [] if tool.get("name") not in ONLY_MORPH]

    @staticmethod
    def _error(text: str) -> dict:
        return {"content": [{"type": "text", "text": text}], "isError": True}

    def call(
        self, name: Any, arguments: Any, run_id: str | None = None, call_id: str | None = None
    ) -> dict:
        """call_id: the id of this call in the stream of Claude Code."""
        if self._execute is not None:
            return self._call_own(self._execute, name, arguments)
        # before the lock: what waits here never holds up a task
        if run_id and (gate := self.gates.get(run_id)) is not None:
            waited: dict = gate.wait(name, arguments if isinstance(arguments, dict) else {})
            return waited
        result = self._call(name, arguments, run_id, call_id)
        if not run_id or run_id == self.run_id:
            self.done(call_id, name, arguments if isinstance(arguments, dict) else {}, result)
        return result

    # -- several calls in one reply ---------------------------------------------------------------
    # Claude Code sends them one after the other, and Claude sees the results only when all of them
    # are there. For Claude it should still be as on the API way (Toolbox._round_blocks): one image
    # at the end, and after an error nothing runs that relied on that step.
    def _before(self, name: str, call_id: str | None) -> tuple[int | None, dict | None]:
        """(which reply this is, what goes back instead of the action or None)."""
        number = (
            self.current_reply.reply_of(call_id)
            if self.current_reply is not None and call_id
            else None
        )
        if number is not None and number == self._failed_reply:
            return number, self._error(EARLIER_ERROR)
        # the announced step never arrived
        if (
            self._image_missing_since is not None
            and number != self._image_missing_since
            and name not in FULL_IMAGE
        ):
            return number, self._with_image(
                "Noch nicht ausgeführt: Nach Ihrer letzten Handlung fehlte noch das Bild, hier "
                "ist es. Stimmt der Schritt noch, rufen Sie ihn nochmals auf."
            )
        return number, None

    def _after(self, name: str, number: int | None, result: dict) -> dict:
        """No bundle ends without a fresh image, not even if its last step fails or makes none
        itself.
        """
        if result["isError"] and number is not None:
            self._failed_reply = number
        if self.tools.image_missing:
            self._image_missing_since = number
        elif self._image_missing_since is not None:
            if name != "zoom" and any(block["type"] == "image" for block in result["content"]):
                self._image_missing_since = None
            else:  # Anthropic accepts no image with an error: then the error is given as text
                text = " ".join(
                    block["text"] for block in result["content"] if block["type"] == "text"
                )
                return self._with_image(f"Nicht ausgeführt: {text}" if result["isError"] else text)
        return result

    def _with_image(self, text: str) -> dict:
        self._image_missing_since = None
        try:
            image = mcp_content([image_block(self.tools.new_image())])
        except Exception as error:  # video mode or Windows gives none right now
            if self.log:
                self.log.write("fehler_bild_danach", grund=repr(error)[:200])
            return self._error(f"{text} Zuerst mcp__dirigent__screenshot.")
        return {"content": [{"type": "text", "text": text}, *image], "isError": False}

    def _call(
        self, name: Any, arguments: Any, run_id: str | None, call_id: str | None = None
    ) -> dict:
        with self._lock:
            if run_id and run_id != self.run_id:
                return self._error("Angehalten: Dieser Auftrag ist vorbei. Nicht weitermachen.")
            if self.stopped:
                return self._error(
                    f"Angehalten: {self.stopped}. Nicht weitermachen, kurz sagen, was erledigt ist."
                )
            if name not in SCREEN_TOOLS and name not in OWN_SCHEMAS:
                return self._error(
                    f"Werkzeug '{name}' gibt es nicht. Vorhanden: "
                    f"{', '.join(SCREEN_TOOLS + tuple(OWN_SCHEMAS))}"
                )
            self.calls += 1
            number, instead = self._before(name, call_id)
            # what is in the same reply counts once: solving a board in eight moves at a time must
            # not end in the middle of the game
            if number is None or number != self._counted:
                self.turns, self._counted = self.turns + 1, number
            if self.turns > self.max_calls or self.calls > CALLS_PER_TURN * self.max_calls:
                self.stopped, self.limit_reached = (
                    f"mehr als {self.max_calls} Aktionen in einem Auftrag",
                    True,
                )
                return self._error(f"Angehalten: {self.stopped}.")
            if instead is not None:
                return instead
            block = SimpleNamespace(
                type="tool_use",
                id=f"mcp_{self.calls}",
                name=name,
                input=arguments if isinstance(arguments, dict) else {},
            )
            if name in SCREEN_TOOLS:
                block.toolset_name = "computer"
            self.active += 1
            self.tools.current_reply = number
            if number is not None:
                reply = self.current_reply
                self.tools.next_call = lambda: reply.following(call_id)
            try:
                with self.tools.for_run(lambda: bool(run_id) and run_id != self.run_id):
                    result = self.tools.run_round([block])[0]
            except Stopped as error:
                self.stopped = str(error)
                return self._error(f"Angehalten: {error}. Nicht weitermachen.")
            except Exception as error:  # never let the service die
                if self.log:
                    self.log.write(
                        "programmfehler", grund=repr(error)[:300], stelle=place_of(error)
                    )
                return self._error(f"Programmfehler: {type(error).__name__}")
            finally:
                self.active -= 1
                self.tools.next_call, self.tools.current_reply = nothing_follows, None
            content = mcp_content(result.get("content"))
            # words of the program; what other tools read out stays as it is
            if name == "reflex" or result.get("is_error"):
                content = [
                    part | {"text": full_names(part["text"])} if part["type"] == "text" else part
                    for part in content
                ]
            return self._after(
                name, number, {"content": content, "isError": bool(result.get("is_error"))}
            )

    def _call_own(
        self, execute: Callable[[str, dict], tuple[str, bool]], name: Any, arguments: Any
    ) -> dict:
        """For the helpers: only the tools from `own_tools`, never one of Morph's (mouse, keyboard)
        and never one from ONLY_MORPH, even if it were on the list.
        """
        names = [tool["name"] for tool in self._helper_tools()]
        with self._lock:
            if self.stopped:
                return self._error(f"Angehalten: {self.stopped}. Nicht weitermachen.")
            if name not in names:
                return self._error(
                    f"Werkzeug '{name}' gibt es hier nicht. Vorhanden: {', '.join(names)}"
                )
            self.calls += 1
            if self.calls > self.max_calls:
                self.stopped = f"mehr als {self.max_calls} Schritte"
                return self._error(f"Angehalten: {self.stopped}.")
            try:
                text, is_error = execute(name, arguments if isinstance(arguments, dict) else {})
            except Stopped as error:
                self.stopped = str(error)
                return self._error(f"Angehalten: {error}. Nicht weitermachen.")
            except Exception as error:  # never let the service die
                if self.log:
                    self.log.write("programmfehler", grund=repr(error)[:300], wo="helferdienst")
                return self._error(f"Programmfehler: {type(error).__name__}")
            return {"content": [{"type": "text", "text": str(text)}], "isError": bool(is_error)}
