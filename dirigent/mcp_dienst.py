"""MCP-Dienst für den Abo-Weg: Claude Code ruft die Werkzeuge des Dirigenten über HTTP auf.

Läuft im Dirigent-Prozess, damit jede Aktion durch denselben Pförtner, dieselbe Entwurfskarte und dieselbe Bühne geht wie
auf dem API-Weg. Nur 127.0.0.1, zufälliger Port, ohne das geheime Token im Header gibt es nichts (401). Anfragen mit
einem Origin-Header (also aus einem Browser) werden abgelehnt, damit keine Webseite den Dienst ansprechen kann.
Nur Standardbibliothek. Protokoll: MCP Streamable HTTP, JSON-RPC 2.0 per POST, Antwort als application/json.

Dieselbe Klasse dient den Helfern des Schwarms auf dem Abo-Weg: jeder Helfer bekommt einen eigenen Dienst mit eigenem Token,
der nur seine Browser-Werkzeuge anbietet (`liste`) und jeden Aufruf an seinen Helfer gibt (`ausfuehren`).
"""
from __future__ import annotations

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from . import __version__
from .protokoll import stelle
from .werkzeuge import EIGENE, EIGENE_NAMEN, MITGLIEDER, NUR_DIRIGENT, Gestoppt

KASTEN = tuple(n for n, f in MITGLIEDER.items() if "gesperrt" not in f)
MAX_KOERPER = 1 << 20
BESCHREIBUNG = {
    "screenshot": "Bildschirmfoto. Alle Koordinaten beziehen sich in Pixeln auf das letzte volle Bild.",
    "zoom": "Vergrösserter Ausschnitt region=[x0, y0, x1, y1] in Pixeln des letzten vollen Bildes, zum genauen Lesen.",
    "left_click": "Linksklick bei coordinate=[x, y] (Pixel des letzten Bildes). text: Zusatztasten wie 'shift' oder 'ctrl'.",
    "right_click": "Rechtsklick bei coordinate=[x, y].",
    "middle_click": "Mittelklick bei coordinate=[x, y].",
    "double_click": "Doppelklick bei coordinate=[x, y].",
    "triple_click": "Dreifachklick bei coordinate=[x, y], markiert eine Zeile oder einen Absatz.",
    "left_click_drag": "Mit gedrückter linker Taste von start_coordinate nach coordinate ziehen (Zeichnen, Verschieben).",
    "mouse_move": "Maus nach coordinate=[x, y] bewegen, ohne zu klicken.",
    "scroll": "Rollen bei coordinate: scroll_direction up, down, left oder right, scroll_amount Schritte.",
    "type": "Text tippen, dort wo der Cursor steht.",
    "key": "Taste oder Kürzel drücken, z.B. 'Return', 'ctrl+s', 'alt+Tab'. repeat: wie oft.",
    "hold_key": "Taste für duration Sekunden halten.",
    "wait": "Kurz blind warten, duration Sekunden, höchstens 1.5. Worauf Sie warten (Fenster, Seite, Ruhe), sagt warte_bis: "
            "es kommt zurück, sobald es so weit ist, mit neuem Bild.",
    "cursor_position": "Nennt die Position des Mauszeigers im letzten Bild.",
}


def _feld_schema(art: str) -> dict:
    art = art.rstrip("?")
    if art == "punkt":
        return {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    if art == "bereich":
        return {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}
    return {"type": "string"} if art == "text" else {"type": "number"}


def werkzeugliste() -> list[dict]:
    """Die Werkzeuge für tools/list: Bildschirm-Werkzeuge aus mitglieder.toml, dazu die eigenen."""
    aus = []
    for name in KASTEN:
        felder = MITGLIEDER[name]
        aus.append({"name": name, "description": BESCHREIBUNG.get(name, name),
                    "inputSchema": {"type": "object", "properties": {f: _feld_schema(a) for f, a in felder.items()},
                                    "required": [f for f, a in felder.items() if not a.endswith("?")], "additionalProperties": False}})
    for w in EIGENE:
        aus.append({"name": w["name"], "description": w["description"], "inputSchema": w["input_schema"]})
    return aus


def mcp_inhalt(inhalt) -> list[dict]:
    """Ergebnis aus Werkzeuge.runde in MCP-Inhalt: Text bleibt Text, Bilder werden image mit mimeType."""
    if isinstance(inhalt, str):
        return [{"type": "text", "text": inhalt}]
    aus = []
    for b in inhalt or []:
        if b.get("type") == "text":
            aus.append({"type": "text", "text": b["text"]})
        elif b.get("type") == "image":
            aus.append({"type": "image", "data": b["source"]["data"], "mimeType": b["source"]["media_type"]})
    return aus or [{"type": "text", "text": "OK"}]


class McpDienst:
    def __init__(self, werkzeuge, protokoll=None, max_aufrufe: int = 80, liste: list[dict] | None = None, ausfuehren=None,
                 name: str = "dirigent"):
        """liste und ausfuehren(name, argumente) -> (text, fehler): eigene Werkzeuge statt der des Dirigenten (Helfer)."""
        self.werkzeuge, self.protokoll, self.max_aufrufe = werkzeuge, protokoll, max_aufrufe
        self._liste, self._ausfuehren, self.name = liste, ausfuehren, name
        self.token = secrets.token_urlsafe(32)
        self.gestoppt = ""  # gesetzt, sobald der Auftrag anhalten muss; abo.py beendet dann Claude Code
        self.grenze = False  # gestoppt, weil der Auftrag zu viele Aktionen hatte (dann sagt er das so)
        self.aufrufe = 0
        self.aktiv = 0  # Aufrufe, die gerade laufen (nach einer Zeitgrenze etwa noch eine offene Karte)
        self._sperre = threading.Lock()  # nie zwei Aktionen gleichzeitig
        dienst = self

        class Bearbeiter(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):  # nichts auf die Konsole
                pass

            def _sende(self, code: int, daten: dict | None = None) -> None:
                roh = json.dumps(daten, ensure_ascii=False).encode() if daten is not None else b""
                self.send_response(code)
                if daten is not None:
                    self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def _erlaubt(self) -> bool:
                if self.path.split("?")[0] != "/mcp":
                    self._sende(404)
                    return False
                if self.headers.get("Origin"):
                    self._sende(403)
                    return False
                soll = f"Bearer {dienst.token}".encode()
                if not hmac.compare_digest((self.headers.get("Authorization") or "").encode(), soll):
                    self._sende(401)
                    return False
                return True

            def do_POST(self):  # noqa: N802
                if not self._erlaubt():
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if not 0 < n <= MAX_KOERPER:
                        return self._sende(413 if n else 400)
                    anfrage = json.loads(self.rfile.read(n))
                except (ValueError, OSError):
                    return self._sende(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                if isinstance(anfrage, list):
                    antworten = [a for a in (dienst.antwort(x) for x in anfrage) if a is not None]
                    return self._sende(200, antworten) if antworten else self._sende(202)
                antwort = dienst.antwort(anfrage)
                return self._sende(202) if antwort is None else self._sende(200, antwort)

            def do_GET(self):  # noqa: N802  kein Ereignis-Strom vom Dienst aus
                if self._erlaubt():
                    self.send_response(405)
                    self.send_header("Allow", "POST")
                    self.send_header("Content-Length", "0")
                    self.end_headers()

            do_DELETE = do_GET

        class Server(ThreadingHTTPServer):
            def handle_error(self, request, client_address):  # Claude Code schliesst Verbindungen hart: kein Fehler
                import sys
                if not isinstance(sys.exc_info()[1], (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
                    super().handle_error(request, client_address)

        self._server = Server(("127.0.0.1", 0), Bearbeiter)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        self._faden: threading.Thread | None = None

    # -- Lebenslauf ---------------------------------------------------------------------------------------------------
    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/mcp"

    def start(self) -> "McpDienst":
        if self._faden is None:
            self._faden = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._faden.start()
        return self

    def ende(self) -> None:
        if self._faden is not None and self._faden.is_alive():
            self._server.shutdown()
        self._server.server_close()

    def lebt(self) -> bool:
        return self._faden is not None and self._faden.is_alive()

    def neuer_auftrag(self, warte_s: float | None = None) -> bool:
        """Zurück auf null. Hängt noch ein Aufruf des letzten Auftrags (die Sperre ist besetzt), wartet er höchstens warte_s
        und gibt dann False: Das Hirn nimmt dann einen neuen Dienst, statt selbst zu hängen."""
        if not self._sperre.acquire(timeout=-1 if warte_s is None else max(warte_s, 0.0)):
            return False
        try:
            self.gestoppt, self.aufrufe, self.grenze = "", 0, False
        finally:
            self._sperre.release()
        return True

    def abbrechen(self, grund: str) -> None:
        """Der Auftrag ist vorbei: weitere Aufrufe von Claude Code werden abgelehnt. Ohne Sperre, damit es nie wartet."""
        self.gestoppt = self.gestoppt or grund

    def konfig(self) -> dict:
        """Inhalt der --mcp-config-Datei für Claude Code."""
        return {"mcpServers": {self.name: {"type": "http", "url": self.url, "headers": {"Authorization": f"Bearer {self.token}"}}}}

    # -- JSON-RPC -----------------------------------------------------------------------------------------------------
    def antwort(self, anfrage) -> dict | None:
        if not isinstance(anfrage, dict) or anfrage.get("jsonrpc") != "2.0" or not isinstance(anfrage.get("method"), str):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
        methode, kennung, params = anfrage["method"], anfrage.get("id"), anfrage.get("params") or {}
        if "id" not in anfrage:  # Mitteilung, keine Antwort
            return None

        def ok(ergebnis):
            return {"jsonrpc": "2.0", "id": kennung, "result": ergebnis}

        if methode == "initialize":
            return ok({"protocolVersion": params.get("protocolVersion") or "2025-06-18", "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": self.name, "version": __version__}})
        if methode == "ping":
            return ok({})
        if methode == "tools/list":
            return ok({"tools": self._helferliste() if self._ausfuehren is not None else
                       self._liste if self._liste is not None else werkzeugliste()})
        if methode == "tools/call":
            return ok(self.rufe(params.get("name"), params.get("arguments") or {}))
        return {"jsonrpc": "2.0", "id": kennung, "error": {"code": -32601, "message": f"Methode {methode} unbekannt"}}

    def _helferliste(self) -> list[dict]:
        return [w for w in self._liste or [] if w.get("name") not in NUR_DIRIGENT]

    @staticmethod
    def _fehler(text: str) -> dict:
        return {"content": [{"type": "text", "text": text}], "isError": True}

    def rufe(self, name, argumente) -> dict:
        if self._ausfuehren is not None:
            return self._rufe_eigen(name, argumente)
        with self._sperre:
            if self.gestoppt:
                return self._fehler(f"Angehalten: {self.gestoppt}. Nicht weitermachen, kurz sagen, was erledigt ist.")
            if name not in KASTEN and name not in EIGENE_NAMEN:
                return self._fehler(f"Werkzeug '{name}' gibt es nicht. Vorhanden: {', '.join(KASTEN + tuple(EIGENE_NAMEN))}")
            self.aufrufe += 1
            if self.aufrufe > self.max_aufrufe:
                self.gestoppt, self.grenze = f"mehr als {self.max_aufrufe} Aktionen in einem Auftrag", True
                return self._fehler(f"Angehalten: {self.gestoppt}.")
            block = SimpleNamespace(type="tool_use", id=f"mcp_{self.aufrufe}", name=name, input=argumente if isinstance(argumente, dict) else {})
            if name in KASTEN:
                block.toolset_name = "computer"
            self.aktiv += 1
            try:
                ergebnis = self.werkzeuge.runde([block])[0]
            except Gestoppt as e:
                self.gestoppt = str(e)
                return self._fehler(f"Angehalten: {e}. Nicht weitermachen.")
            except Exception as e:  # nie den Dienst sterben lassen
                if self.protokoll:
                    self.protokoll.schreibe("programmfehler", grund=repr(e)[:300], stelle=stelle(e))
                return self._fehler(f"Programmfehler: {type(e).__name__}")
            finally:
                self.aktiv -= 1
            return {"content": mcp_inhalt(ergebnis.get("content")), "isError": bool(ergebnis.get("is_error"))}

    def _rufe_eigen(self, name, argumente) -> dict:
        """Für die Helfer: nur die Werkzeuge aus `liste`, nie eines des Dirigenten (Maus, Tastatur) und nie eines aus
        NUR_DIRIGENT, selbst wenn es in `liste` stünde."""
        namen = [w["name"] for w in self._helferliste()]
        with self._sperre:
            if self.gestoppt:
                return self._fehler(f"Angehalten: {self.gestoppt}. Nicht weitermachen.")
            if name not in namen:
                return self._fehler(f"Werkzeug '{name}' gibt es hier nicht. Vorhanden: {', '.join(namen)}")
            self.aufrufe += 1
            if self.aufrufe > self.max_aufrufe:
                self.gestoppt = f"mehr als {self.max_aufrufe} Schritte"
                return self._fehler(f"Angehalten: {self.gestoppt}.")
            try:
                text, fehler = self._ausfuehren(name, argumente if isinstance(argumente, dict) else {})
            except Gestoppt as e:
                self.gestoppt = str(e)
                return self._fehler(f"Angehalten: {e}. Nicht weitermachen.")
            except Exception as e:  # nie den Dienst sterben lassen
                if self.protokoll:
                    self.protokoll.schreibe("programmfehler", grund=repr(e)[:300], wo="helferdienst")
                return self._fehler(f"Programmfehler: {type(e).__name__}")
            return {"content": [{"type": "text", "text": str(text)}], "isError": bool(fehler)}
