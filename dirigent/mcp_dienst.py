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
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from . import __version__
from .protokoll import stelle
from .werkzeuge import EIGENE, EIGENE_NAMEN, MITGLIEDER, NUR_DIRIGENT, VORIGER_FEHLER, Gestoppt, bildblock, nichts_folgt

# So lange wartet Claude Code auf ein Werkzeug. Ohne Angabe hört er bei einem Dienst über HTTP nach genau 60 s auf ("The operation timed out."), nachgemessen am 24.12.2026 mit 2.1.357, während hier alles
# weiterläuft: Der Schwarm brauchte an dem Tag 97, 134 und 128 s, und jedes Mal hatte Claude ihn schon aufgegeben, bevor die Ergebnisse kamen. Dasselbe geschah an jeder Karte, die länger als eine Minute stand
WERKZEUG_FRIST_MS = 4 * 3_600_000  # ein Schwarm mit mehr Teilen als Plätzen darf lange dauern; "Stopp" hält ihn jederzeit an

KASTEN = tuple(n for n, f in MITGLIEDER.items() if "gesperrt" not in f)
MAX_KOERPER = 1 << 20
LAUF = "X-Dirigent-Lauf"
VOLLES_BILD = {"screenshot", "bildschirm", "warte_bis"}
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
    "type": "Text tippen, dort wo der Cursor steht. Umbrüche im Text schicken in Chats und Formularen nichts ab, das macht erst key Return. Nie, um in einem Text etwas zu löschen oder ein Wort zu ersetzen, auch nicht in dem, was Sie eben tippten: `text_aendern`.",
    "key": "Taste oder Kürzel drücken, z.B. 'Return', 'ctrl+s', 'alt+Tab'. repeat: wie oft.",
    "hold_key": "Taste für duration Sekunden halten.",
    "wait": "Kurz blind warten, duration Sekunden, höchstens 1.5. Worauf Sie warten (Fenster, Seite, Ruhe), sagt warte_bis: "
            "es kommt zurück, sobald es so weit ist, mit neuem Bild.",
    "cursor_position": "Nennt die Position des Mauszeigers im letzten Bild.",
}


def volle_namen(text: str) -> str:
    """Alle Texte an Claude nennen ein Werkzeug kurz, `folge` etwa: So heisst es auf dem API-Weg. Bei Claude Code heisst es mcp__dirigent__folge, und unter dem kurzen Namen kam manchmal nur "No such tool available" zurück.
    Dass es so ist, stand in ABO_ZUSATZ, der kurze Name aber 46 Mal im Rest. Darum steht hier überall der, unter dem man es rufen kann."""
    return re.sub(r"`([a-z_]+)`", lambda m: f"`mcp__dirigent__{m[1]}`" if m[1] in EIGENE_NAMEN or m[1] in KASTEN else m[0], text)


def nichts(*a) -> None:
    """Niemand will wissen, was getan ist."""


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
        aus.append({"name": name, "description": volle_namen(BESCHREIBUNG.get(name, name)),
                    "inputSchema": {"type": "object", "properties": {f: _feld_schema(a) for f, a in felder.items()},
                                    "required": [f for f, a in felder.items() if not a.endswith("?")], "additionalProperties": False}})
    for w in EIGENE:
        aus.append({"name": w["name"], "description": volle_namen(w["description"]), "inputSchema": json.loads(volle_namen(json.dumps(w["input_schema"], ensure_ascii=False)))})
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


JE_ZUG = 8  # so viele Aktionen höchstens je Antwort, über den ganzen Auftrag gerechnet: die Notbremse gegen eine, die nicht endet

class McpDienst:
    def __init__(self, werkzeuge, protokoll=None, max_aufrufe: int = 80, liste: list[dict] | None = None, ausfuehren=None,
                 name: str = "dirigent"):
        """liste und ausfuehren(name, argumente) -> (text, fehler): eigene Werkzeuge statt der des Dirigenten (Helfer)."""
        self.werkzeuge, self.protokoll, self.max_aufrufe = werkzeuge, protokoll, max_aufrufe
        self._liste, self._ausfuehren, self.name = liste, ausfuehren, name
        self.token = secrets.token_urlsafe(32)
        self.gestoppt = ""  # gesetzt, sobald der Auftrag anhalten muss; abo.py beendet dann Claude Code
        self.grenze = False  # gestoppt, weil der Auftrag zu viele Aktionen hatte (dann sagt er das so)
        self.aufrufe = self.zuege = 0  # zuege: wie viele Antworten mit Aktionen; mehrere Aktionen in derselben zählen als eine
        self._gezaehlt = None
        self.aktiv = 0  # Aufrufe, die gerade laufen (nach einer Zeitgrenze etwa noch eine offene Karte)
        self.lauf = ""  # Kennung des Claude Code, der gerade den Auftrag hat (abo.py): Ein anderer handelt nie, auch kein eben beendeter
        self.getan = nichts  # (Kennung des Aufrufs, Name, Eingabe, Ergebnis), vom Abo-Weg, nach jedem Aufruf und vor der Antwort darauf: Ist der Auftrag damit fertig?
        self.antwort_da = None  # abo.Antwort des laufenden Auftrags: Was schreibt Claude in derselben Antwort noch?
        self._ohne_bild: int | None = None  # die Antwort, in der ein Bild auf den nächsten Schritt verschoben ist (werkzeuge._bild_spaeter)
        self._gescheitert: int | None = None  # die Antwort, in der ein Schritt nicht ging
        self.schranken: dict = {}  # Kennung -> voraus.Schranke: Wer vor dem fertigen Satz anfing, wartet dort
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
                lauf = self.headers.get(LAUF)
                if isinstance(anfrage, list):
                    antworten = [a for a in (dienst.antwort(x, lauf) for x in anfrage) if a is not None]
                    return self._sende(200, antworten) if antworten else self._sende(202)
                antwort = dienst.antwort(anfrage, lauf)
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
            self.gestoppt, self.aufrufe, self.grenze, self._ohne_bild, self._gescheitert = "", 0, False, None, None
            self.zuege, self._gezaehlt = 0, None
        finally:
            self._sperre.release()
        return True

    def abbrechen(self, grund: str) -> None:
        """Der Auftrag ist vorbei: weitere Aufrufe von Claude Code werden abgelehnt. Ohne Sperre, damit es nie wartet."""
        self.gestoppt = self.gestoppt or grund

    def konfig(self, lauf: str = "") -> dict:
        """Inhalt der --mcp-config-Datei für Claude Code. lauf: So erkennt der Dienst, von welchem Claude Code ein Aufruf kommt."""
        kopf = {"Authorization": f"Bearer {self.token}"} | ({LAUF: lauf} if lauf else {})
        return {"mcpServers": {self.name: {"type": "http", "url": self.url, "headers": kopf, "timeout": WERKZEUG_FRIST_MS}}}

    # -- JSON-RPC -----------------------------------------------------------------------------------------------------
    def antwort(self, anfrage, lauf: str | None = None) -> dict | None:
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
            ruf = (params.get("_meta") or {}).get("claudecode/toolUseId")  # dieselbe Kennung wie im Strom von Claude Code (mit 2.1.353 nachgesehen)
            return ok(self.rufe(params.get("name"), params.get("arguments") or {}, lauf, ruf if isinstance(ruf, str) else None))
        return {"jsonrpc": "2.0", "id": kennung, "error": {"code": -32601, "message": f"Methode {methode} unbekannt"}}

    def _helferliste(self) -> list[dict]:
        return [w for w in self._liste or [] if w.get("name") not in NUR_DIRIGENT]

    @staticmethod
    def _fehler(text: str) -> dict:
        return {"content": [{"type": "text", "text": text}], "isError": True}

    def rufe(self, name, argumente, lauf: str | None = None, ruf: str | None = None) -> dict:
        """ruf: Kennung dieses Aufrufs im Strom von Claude Code."""
        if self._ausfuehren is not None:
            return self._rufe_eigen(name, argumente)
        if lauf and (schranke := self.schranken.get(lauf)) is not None:  # vor der Sperre: Was hier wartet, hält nie einen Auftrag auf
            return schranke.warte(name, argumente if isinstance(argumente, dict) else {})
        ergebnis = self._rufe(name, argumente, lauf, ruf)
        if not lauf or lauf == self.lauf:
            self.getan(ruf, name, argumente if isinstance(argumente, dict) else {}, ergebnis)
        return ergebnis

    # -- Mehrere Aufrufe in einer Antwort ---------------------------------------------------------------------------------
    # Claude Code schickt sie einzeln und nacheinander, und Claude sieht die Ergebnisse erst, wenn alle da sind. Für Claude soll es trotzdem sein wie auf
    # dem API-Weg (werkzeuge._runde_bloecke): ein Bild am Schluss, und nach einem Fehler läuft nichts mehr, was von diesem Schritt ausging.
    def _davor(self, name: str, ruf: str | None) -> tuple[int | None, dict | None]:
        """(die wievielte Antwort, was statt der Handlung zurückgeht oder None)."""
        nr = self.antwort_da.antwort_von(ruf) if self.antwort_da is not None and ruf else None
        if nr is not None and nr == self._gescheitert:
            return nr, self._fehler(VORIGER_FEHLER)
        if self._ohne_bild is not None and nr != self._ohne_bild and name not in VOLLES_BILD:  # der angekündigte Schritt kam nie an
            return nr, self._mit_bild("Noch nicht ausgeführt: Nach Ihrer letzten Handlung fehlte noch das Bild, hier ist es. Stimmt der Schritt noch, rufen Sie ihn nochmals auf.")
        return nr, None

    def _danach(self, name: str, nr: int | None, ergebnis: dict) -> dict:
        """Kein Bündel endet ohne frisches Bild, auch nicht, wenn sein letzter Schritt scheitert oder selbst keines macht."""
        if ergebnis["isError"] and nr is not None:
            self._gescheitert = nr
        if self.werkzeuge.bild_fehlt:
            self._ohne_bild = nr
        elif self._ohne_bild is not None:
            if name != "zoom" and any(b["type"] == "image" for b in ergebnis["content"]):
                self._ohne_bild = None
            else:  # zu einem Fehler nimmt Anthropic kein Bild an: Dann steht er als Text da
                text = " ".join(b["text"] for b in ergebnis["content"] if b["type"] == "text")
                return self._mit_bild(f"Nicht ausgeführt: {text}" if ergebnis["isError"] else text)
        return ergebnis

    def _mit_bild(self, text: str) -> dict:
        self._ohne_bild = None
        try:
            bild = mcp_inhalt([bildblock(self.werkzeuge.neues_bild())])
        except Exception as e:  # der Videomodus oder Windows gibt gerade keines her
            if self.protokoll:
                self.protokoll.schreibe("fehler_bild_danach", grund=repr(e)[:200])
            return self._fehler(f"{text} Zuerst mcp__dirigent__screenshot.")
        return {"content": [{"type": "text", "text": text}, *bild], "isError": False}

    def _rufe(self, name, argumente, lauf: str | None, ruf: str | None = None) -> dict:
        with self._sperre:
            if lauf and lauf != self.lauf:
                return self._fehler("Angehalten: Dieser Auftrag ist vorbei. Nicht weitermachen.")
            if self.gestoppt:
                return self._fehler(f"Angehalten: {self.gestoppt}. Nicht weitermachen, kurz sagen, was erledigt ist.")
            if name not in KASTEN and name not in EIGENE_NAMEN:
                return self._fehler(f"Werkzeug '{name}' gibt es nicht. Vorhanden: {', '.join(KASTEN + tuple(EIGENE_NAMEN))}")
            self.aufrufe += 1
            nr, statt = self._davor(name, ruf)
            if nr is None or nr != self._gezaehlt:  # was in derselben Antwort steht, zählt einmal: Wer ein Brett in acht Zügen auf einmal löst, soll nicht mitten im Spiel aufhören müssen
                self.zuege, self._gezaehlt = self.zuege + 1, nr
            if self.zuege > self.max_aufrufe or self.aufrufe > JE_ZUG * self.max_aufrufe:
                self.gestoppt, self.grenze = f"mehr als {self.max_aufrufe} Aktionen in einem Auftrag", True
                return self._fehler(f"Angehalten: {self.gestoppt}.")
            if statt is not None:
                return statt
            block = SimpleNamespace(type="tool_use", id=f"mcp_{self.aufrufe}", name=name, input=argumente if isinstance(argumente, dict) else {})
            if name in KASTEN:
                block.toolset_name = "computer"
            self.aktiv += 1
            self.werkzeuge.antwort_jetzt = nr
            if nr is not None:
                antwort = self.antwort_da
                self.werkzeuge.folgt = lambda: antwort.folgt(ruf)
            try:
                with self.werkzeuge.fuer_lauf(lambda: bool(lauf) and lauf != self.lauf):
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
                self.werkzeuge.folgt, self.werkzeuge.antwort_jetzt = nichts_folgt, None
            inhalt = mcp_inhalt(ergebnis.get("content"))
            if name == "reflex" or ergebnis.get("is_error"):  # Worte des Programms; was andere Werkzeuge vorlesen, bleibt, wie es dasteht
                inhalt = [b | {"text": volle_namen(b["text"])} if b["type"] == "text" else b for b in inhalt]
            return self._danach(name, nr, {"content": inhalt, "isError": bool(ergebnis.get("is_error"))})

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
