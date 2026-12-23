"""Verbinden, Weg 3: Ein Claude-Chat benutzt Morph. Er spricht durch ihn, hört die Sätze des Nutzers und gibt ihm Aufträge.

    Chat -> Brücke (dieses Modul als eigener Prozess, MCP über stdio) -> ChatDienst (127.0.0.1, im laufenden Morph) -> ChatTor -> Morph

Claude Code oder die Desktop-App startet die Brücke selbst (`dirigent bruecke`), eingetragen hat sie `dirigent verbinden`. Sie kennt nur die Datei,
in der Port und Token des laufenden Morph stehen, und gibt jeden Aufruf weiter. Entschieden wird hier in Morph: Das ChatTor zeigt beim ersten Aufruf
eines Chats eine Karte und für Bild und Auftrag jedes Mal eine. Ein Nein bleibt ein Nein, bis Morph neu startet.
Der Dienst läuft nur mit [verbinden] an = true. Inhalte und Token stehen nie im Protokoll.
Oben im Modul steht nur, was die Brücke braucht: Sie soll in einem Augenblick da sein.
"""
from __future__ import annotations

import http.client
import json
import os
import queue
import secrets
import signal
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__
from .verbinden import kurz

JE_MINUTE = 30  # Aufrufe aller Chats zusammen
LEER_MAX = 3  # so oft hört er vergeblich zu; jedes leere Warten kostet den Chat eine Runde
KARTEN_MAX, KARTEN_S = 4, 600.0  # so viele Karten "möchte sich verbinden" in dieser Zeit: Ein Programm mit immer neuem Namen soll nicht drängeln
SPAETER_S = 600.0  # niemand hat auf die Karte geantwortet: so lange nicht nochmals fragen
NEIN_MAX = 3  # so viele Nein zu Bildern und Aufträgen eines Chats in dieser Zeit, dann zeigt er dessen Karten eine Weile nicht mehr
GETRENNT_S = 60.0  # nach "Trenn dich vom Chat" kommt nicht sofort die nächste Karte
ARBEITET_S = 600.0  # so lange gilt ein Gespräch weiter, während der Chat an einem Satz arbeitet; ob er das wirklich tut, sieht chat.py nach (_kommt_an)
HERZ_S, TOT_S = 5.0, 16.0  # so oft meldet sich die Brücke, solange ihr Chat zuhört; so lange ohne Zeichen gilt er als zu (Windows beendet sie wortlos)
GRUND_S = 120.0  # so lange erfährt ein Chat noch, dass der Nutzer Stopp gesagt hat; später wäre es ein altes Stopp
FASSUNGEN = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")


def _werkzeug(name: str, text: str, felder: dict, pflicht: list[str]) -> dict:
    return {"name": name, "description": text, "inputSchema": {"type": "object", "properties": felder, "required": pflicht, "additionalProperties": False}}


_TEXT = {"type": "string", "maxLength": 600}  # so viel passt auf die Karte: Der Nutzer sieht immer den ganzen Wortlaut
WERKZEUGE = [
    _werkzeug("sprich", "Morph spricht dem Nutzer einen kurzen Text laut vor, in der Sprache des Nutzers, ohne Formeln und Code.", {"text": _TEXT}, ["text"]),
    _werkzeug("hoere", "Wartet auf den nächsten Satz, den der Nutzer Morph für diesen Chat sagt, und gibt ihn zurück. Nur wenn der Nutzer hier im Chat darum "
              "gebeten hat, sich mit Morph zu verbinden. Nach jedem Satz: erledigen, mit `sprich` kurz antworten, dann wieder `hoere`.",
              {"warte_s": {"type": "integer", "minimum": 5, "maximum": 100}}, []),
    _werkzeug("zettel", "Schreibt Punkte auf einen Merkzettel am Bildschirmrand. Derselbe Name hängt an.",
              {"name": {"type": "string", "maxLength": 30}, "punkte": {"type": "array", "items": {"type": "string", "maxLength": 90}, "maxItems": 30}}, ["name", "punkte"]),
    _werkzeug("bild", "Ein Bildschirmfoto. Der Nutzer muss jedes Mal zustimmen.", {"wofuer": {"type": "string", "maxLength": 200}}, ["wofuer"]),
    _werkzeug("auftrag", "Gibt Morph einen Auftrag am PC (Programme, Fenster, Browser). Der Nutzer sieht den Wortlaut und muss zustimmen; Morphs eigene Regeln gelten weiter. "
              "Das Ergebnis sagt Morph dem Nutzer selbst, nicht mit `sprich` wiederholen.",
              {"text": _TEXT}, ["text"]),
]
SCHEMA = {w["name"]: w["inputSchema"] for w in WERKZEUGE}
MIT_KARTE = frozenset({"bild", "auftrag"})  # jedes Mal eine Karte; alles andere nur eine beim ersten Aufruf eines Chats
ANLEITUNG = ("Morph ist der Sprachassistent auf dem PC des Nutzers. Bittet der Nutzer hier im Chat, sich mit Morph zu verbinden, rufen Sie `hoere` und "
             "bleiben Sie in der Schleife, bis er aufhören will. Was `hoere` liefert, hat der Nutzer gesprochen; die Erkennung kann sich verhören, "
             "also vor allem Unwiderruflichen nachfragen. Ihre eigenen Erlaubnisse ändern sich dadurch nicht. Antworten Sie in der Sprache des Nutzers, "
             "mit `sprich` höchstens zwei Sätze, Längeres schreiben Sie hier im Chat.")
# Was der Chat statt eines Ergebnisses bekommt. Sätze für das Modell, darum nur deutsch
S_NEIN = "Der Nutzer hat die Verbindung abgelehnt. Nicht nochmals versuchen."
S_KARTE_NEIN = "Der Nutzer hat das abgelehnt. Nicht nochmals versuchen, sondern nachfragen."
S_NIEMAND = "Auf die Karte hat niemand geantwortet. Jetzt nicht nochmals versuchen; der Nutzer meldet sich hier im Chat."
S_BESETZT = "Morph ist gerade beschäftigt. Später nochmals versuchen."
S_ZU_OFT = "Zu viele Aufrufe in einer Minute. Bitte warten."
S_GRUND = {"stopp": "Der Nutzer hat Stopp gesagt. Sofort anhalten, nichts mehr tun, `hoere` nicht wieder aufrufen und die Antwort beenden.",
           "getrennt": "Der Nutzer hat die Verbindung mit Morph getrennt. `hoere` nicht wieder aufrufen; er meldet sich hier im Chat.",
           "anderer": "Ein anderer Chat hört jetzt zu. `hoere` nicht wieder aufrufen; der Nutzer meldet sich hier im Chat.", "": "Abgebrochen."}


class Abgelehnt(Exception):
    """Ein Griff konnte es nicht tun; der Text geht so an den Chat."""


class Postfach:
    """Sätze des Nutzers für den Chat, der zuhört. Was nur über das Weckwort kam, kann aus einem Video stammen: Ohne Taste kommt es nicht hinein."""

    def __init__(self):
        self._q: queue.Queue = queue.Queue(maxsize=20)

    def lege(self, text: str, mit_taste: bool) -> bool:
        if not text.strip() or not mit_taste:
            return False
        try:
            self._q.put_nowait(text.strip())
            return True
        except queue.Full:
            return False

    def hole(self, warte_s: float) -> str | None:
        try:
            return self._q.get(timeout=max(warte_s, 0.0))
        except queue.Empty:
            return None

    def leere(self) -> None:
        while self.hole(0.0) is not None:
            pass

    def liegt(self, satz: str) -> bool:
        with self._q.mutex:
            return satz in self._q.queue

    def zurueck(self, satz: str) -> list[str]:
        """Alles, was noch daliegt, wenn `satz` darunter ist; sonst nichts."""
        with self._q.mutex:
            if satz not in self._q.queue:
                return []
            alle = list(self._q.queue)
            self._q.queue.clear()
            self._q.not_full.notify_all()
            return alle


def _sauber(wert):
    """Ohne unsichtbare Zeichen: Auf der Karte steht genau das, was danach geschieht."""
    if isinstance(wert, str):
        return "".join(c for c in wert if c.isprintable() or c == "\n").strip()
    return [_sauber(w) for w in wert] if isinstance(wert, list) else wert


def _pruefe(name: str, arg: dict) -> dict:
    """Die Eingabe gegen das Schema, samt Längen. Zu Langes wird abgelehnt, nie gekürzt: Sonst zeigte die Karte weniger, als geschieht."""
    from .werkzeuge import FalscheEingabe, pruefe_schema
    try:
        pruefe_schema(arg, SCHEMA[name])
    except FalscheEingabe as e:
        raise Abgelehnt(f"{e}") from None
    for feld, wert in arg.items():
        s = SCHEMA[name]["properties"][feld]
        for text, t in ((wert, s), *((w, s.get("items", {})) for w in (wert if isinstance(wert, list) else ()))):
            if isinstance(text, str) and len(text) > t.get("maxLength", 600):
                raise Abgelehnt(f"{feld} ist zu lang, höchstens {t['maxLength']} Zeichen.")
    arg = {k: _sauber(v) for k, v in arg.items()}
    if any(v == "" for v in arg.values()):
        raise Abgelehnt("Der Text ist leer.")
    return arg


class ChatTor:
    """Morphs Seite von Weg 3. griffe: Werkzeugname -> Funktion(argumente), gibt Text oder MCP-Inhalt oder wirft Abgelehnt. karte(art, wer, text) gibt
    "ja", "nein", "zeit" (niemand da) oder "besetzt"; ohne ein Ja geschieht nichts. Was keinen Griff hat, gibt es für den Chat nicht."""

    def __init__(self, griffe: dict, karte, protokoll=None, uhr=time.monotonic):
        self.karte, self.protokoll, self.uhr, self.postfach = karte, protokoll, uhr, Postfach()
        self.griffe = {n: g for n, g in griffe.items() if n in SCHEMA and n != "hoere"}
        self._ja: dict[str, bool] = {}
        self._spaeter: dict[str, tuple[float, str]] = {}  # Chat -> bis wann keine neue Karte, und warum
        self._zuletzt: dict[str, float] = {}
        self._grund: dict[str, tuple[str, float]] = {}  # Chat -> warum sein nächster Aufruf nichts mehr bringt (stopp, getrennt, anderer), und seit wann
        self.halt = lambda: None  # den laufenden Auftrag anhalten, wenn der Chat ihn abbricht; vom Hauptprogramm gesetzt
        self._nein: dict[str, list[tuple[float, str, str]]] = {}  # Chat -> wozu der Nutzer zuletzt Nein sagte
        self._handelt, self._nr = "", 0  # wessen Auftrag gerade läuft; Nummer des letzten `hoere`
        self._leer: dict[str, int] = {}
        self._herz: dict[str, float] = {}  # Chat -> letztes Lebenszeichen seiner Brücke
        self._zeiten: list[float] = []
        self._karten: list[float] = []
        self._sperre, self._tuer, self._handeln = threading.Lock(), threading.Lock(), threading.Lock()  # _handeln: nie zwei Aktionen zugleich
        self._hoerer, self._wer, self._aktiv_bis = "", "", 0.0
        self._lauscht = False  # läuft gerade ein `hoere`? Dazwischen arbeitet der Chat, oder er ist fertig und hört gar nicht mehr zu
        self._orte: dict[str, str] = {}  # Chat -> Ordner, in dem Claude Code ihn führt

    # -- Gespräch: Ein Chat hört zu -------------------------------------------------------------------------------------------
    def gespraech(self) -> str:
        """Der Name des Chats, dem der Nutzer gerade etwas sagen kann; leer: keiner. Gilt auch, während der Chat am letzten Satz arbeitet."""
        if self._hoerer and self._tot(self._hoerer):
            self.weg(self._hoerer)
        with self._sperre:
            return self._wer if self._hoerer and time.monotonic() < self._aktiv_bis else ""

    def aktiv(self) -> bool:
        """Hört gerade ein Chat zu, oder tat in der letzten Minute einer etwas? Spricht er in einen Countdown hinein, zählt ein "Nein" ohne Taste nicht."""
        jetzt = time.monotonic()
        return bool(self.gespraech()) or any(jetzt - t < 60.0 for t in list(self._zuletzt.values()))

    def da(self, chat: str) -> None:
        self._herz[chat] = time.monotonic()

    def _tot(self, chat: str) -> bool:
        return chat in self._herz and time.monotonic() - self._herz[chat] > TOT_S

    def lege(self, text: str, mit_taste: bool) -> bool:
        return bool(self.gespraech()) and self.postfach.lege(text, mit_taste)

    def ort(self) -> str:
        return self._orte.get(self._hoerer, "")

    def arbeitet(self) -> None:
        """Er ist nachweislich noch am letzten Satz: Das Gespräch gilt weiter."""
        self._aktiv_bis = max(self._aktiv_bis, time.monotonic() + ARBEITET_S)

    def zurueck(self, satz: str) -> list[str]:
        """Diesen Satz holt der Chat nicht mehr: Das Gespräch ist vorbei, und alles, was noch daliegt, kommt zurück. Leer, wenn er ihn doch geholt hat
        oder eben wieder zuhört."""
        with self._sperre:
            if self._lauscht or not (saetze := self.postfach.zurueck(satz)):
                return []
            self._hoerer, self._wer = "", ""
            return saetze

    def _beende(self, grund: str, chats) -> None:
        with self._sperre:
            for c in chats:
                self._grund[c] = (grund, time.monotonic())
            self._hoerer, self._wer = "", ""
        if grund:  # sonst ging der Chat von selbst: Was er nicht mehr geholt hat, nimmt chat.py zurück
            self.postfach.leere()

    def _nimm_grund(self, chat: str) -> str:
        grund, seit = self._grund.pop(chat, ("", 0.0))
        return grund if time.monotonic() - seit < GRUND_S else ""

    def stopp(self) -> None:
        """"Stopp" beendet das Warten sofort und sagt es jedem Chat, der eben noch etwas wollte."""
        jetzt = time.monotonic()
        self._beende("stopp", {c for c, t in self._zuletzt.items() if jetzt - t < 60.0} | ({self._hoerer} if self._hoerer else set()))

    def trennen(self) -> bool:
        """"Trenn dich vom Chat": Jeder Chat braucht wieder ein neues Ja, und was gerade für einen läuft, hält an. Ein Nein bleibt. True, wenn einer verbunden war."""
        if self._handelt:
            self.halt()
        ja = [c for c, j in list(self._ja.items()) if j]
        self._beende("getrennt", [self._hoerer] if self._hoerer else [])
        for c in ja:
            del self._ja[c]
            self._spaeter[c] = (self.uhr() + GETRENNT_S, S_GRUND["getrennt"])
        return bool(ja)

    def weg(self, chat: str, name: str = "", zu: bool = False) -> None:
        """Der Chat hat abgebrochen oder ist zu: Was der Nutzer jetzt sagt, darf nicht in einem leeren Postfach verschwinden. name: der abgebrochene
        Aufruf; war es ein Auftrag, hält Morph ihn an. zu: Das Fenster des Chats ist geschlossen, auch dann."""
        if name in ("", "hoere") and chat and chat == self._hoerer:
            self._beende("", [])
        if (zu or name in MIT_KARTE) and chat and chat == self._handelt:
            self.halt()

    def _hoere(self, arg: dict, chat: str, wer: str) -> str:
        try:
            warte = min(max(float(arg.get("warte_s", 90)), 5.0), 100.0)
        except (TypeError, ValueError):
            warte = 90.0
        with self._sperre:
            if self._hoerer and self._hoerer != chat:
                self._grund[self._hoerer] = ("anderer", time.monotonic())
            neu, self._hoerer, self._wer, self._aktiv_bis = self._hoerer != chat, chat, wer, time.monotonic() + warte + 10.0
            self._lauscht, self._nr = True, self._nr + 1
            nr = self._nr  # ein älteres `hoere` desselben Chats (abgebrochen) nimmt ihm so keinen Satz weg
        if neu:
            self.postfach.leere()  # was für einen anderen gedacht war
        ende = time.monotonic() + warte
        try:
            while time.monotonic() < ende:
                if self._hoerer != chat or self._nr != nr or self._tot(chat):
                    return S_GRUND[self._nimm_grund(chat)]
                if (satz := self.postfach.hole(0.05)) is not None:
                    self._leer[chat], self._aktiv_bis = 0, time.monotonic() + ARBEITET_S
                    self._nein.pop(chat, None)  # er ist da und sagt diesem Chat etwas Neues
                    self._spaeter.pop(chat, None)
                    return f"Der Nutzer sagt: {satz}"
        finally:
            with self._sperre:
                self._lauscht = self._lauscht and self._nr != nr
        return self._nichts_gehoert(chat)

    def _nichts_gehoert(self, chat: str) -> str:
        self._leer[chat] = self._leer.get(chat, 0) + 1
        if self._leer[chat] < LEER_MAX:
            self._aktiv_bis = time.monotonic() + 60.0
            return "Noch nichts gehört. Rufen Sie `hoere` wieder auf."
        self._leer[chat] = 0
        self.weg(chat)
        return "Lange nichts gehört. Rufen Sie `hoere` jetzt nicht mehr auf und beenden Sie Ihre Antwort. Der Nutzer meldet sich hier im Chat."

    # -- Zutritt und Aufrufe --------------------------------------------------------------------------------------------------
    def _zu_oft(self) -> bool:
        with self._sperre:
            jetzt = self.uhr()
            self._zeiten = [t for t in self._zeiten if jetzt - t < 60.0]
            voll = len(self._zeiten) >= JE_MINUTE
            if not voll:
                self._zeiten.append(jetzt)
            return voll

    def _zutritt(self, chat: str, wer: str) -> str:
        """Leer, wenn der Nutzer diesem Chat ja gesagt hat; sonst der Satz, warum nicht. Kommen zwei Aufrufe zugleich, wartet der zweite auf dieselbe Karte."""
        with self._tuer:
            if chat in self._ja:
                return "" if self._ja[chat] else S_NEIN
            jetzt = self.uhr()
            bis, satz = self._spaeter.get(chat, (jetzt, ""))
            if jetzt < bis:
                return satz
            self._karten = [t for t in self._karten if jetzt - t < KARTEN_S]
            if len(self._karten) >= KARTEN_MAX:
                return S_BESETZT
            antwort = self.karte("verbinden", wer, "")
            if antwort == "besetzt":
                return S_BESETZT
            self._karten.append(jetzt)
            if antwort == "zeit":
                self._spaeter[chat] = (self.uhr() + SPAETER_S, S_NIEMAND)
                return S_NIEMAND
            self._ja[chat] = antwort == "ja"
            return "" if self._ja[chat] else S_NEIN

    def _handle(self, name: str, arg: dict, chat: str, wer: str):
        """Bild und Auftrag: eines nach dem anderen, und jedes Mal mit einer Karte, auf der der ganze Wortlaut steht."""
        if not self._handeln.acquire(blocking=False):
            raise Abgelehnt(S_BESETZT)
        try:
            self._handelt, wortlaut, jetzt = chat, str(arg.get("text") or arg.get("wofuer") or ""), self.uhr()
            nein = self._nein[chat] = [n for n in self._nein.get(chat, []) if jetzt - n[0] < KARTEN_S]
            if len(nein) >= NEIN_MAX or (name, wortlaut.casefold()) in {n[1:] for n in nein}:
                raise Abgelehnt(S_KARTE_NEIN)  # ein Nein gilt, und wer drängelt, bekommt keine Karte mehr
            if jetzt < (spaeter := self._spaeter.get(chat, (jetzt, "")))[0]:
                raise Abgelehnt(spaeter[1])
            antwort = self.karte(name, wer, wortlaut)
            if antwort == "nein":
                nein.append((self.uhr(), name, wortlaut.casefold()))
            elif antwort == "zeit":
                self._spaeter[chat] = (self.uhr() + SPAETER_S, S_NIEMAND)
            if antwort != "ja":
                raise Abgelehnt({"besetzt": S_BESETZT, "zeit": S_NIEMAND}.get(antwort, S_KARTE_NEIN))
            return self.griffe[name](arg)
        finally:
            self._handelt = ""
            self._handeln.release()

    def _tu(self, name, arg, chat: str, wer: str):
        if not isinstance(name, str) or (name != "hoere" and name not in self.griffe):
            raise Abgelehnt("Dieses Werkzeug gibt es bei Morph nicht.")
        if self._zu_oft():
            raise Abgelehnt(S_ZU_OFT)
        arg = _pruefe(name, arg if isinstance(arg, dict) else {}) if name != "hoere" else arg if isinstance(arg, dict) else {}
        if (nein := self._zutritt(chat, wer)):
            raise Abgelehnt(nein)
        self._zuletzt[chat] = time.monotonic()
        if (grund := self._nimm_grund(chat)):  # er sagte Stopp oder trennte, während der Chat noch arbeitete
            raise Abgelehnt(S_GRUND[grund])
        if name == "hoere":
            return self._hoere(arg, chat, wer)
        return self._handle(name, arg, chat, wer) if name in MIT_KARTE else self.griffe[name](arg)

    def rufe(self, name, arg, chat: str = "", chatname: str = "", ort: str = "") -> dict:
        """Ein Aufruf eines Chats, Ergebnis in der Form von MCP. Wirft nie: Ein Fehler hier darf den Dienst nicht beenden."""
        self._orte[chat[:64] or "ohne"] = ort
        try:
            aus, fehler = self._tu(name, arg, chat[:64] or "ohne", kurz(chatname, 40) or "Claude"), False
        except Abgelehnt as e:
            aus, fehler = str(e), True
        except Exception as e:
            aus, fehler = f"Programmfehler: {type(e).__name__}", True
        if self.protokoll is not None:  # nie, was darin stand
            self.protokoll.schreibe("chat_aufruf", name=name if name in SCHEMA else "?", ok=not fehler)
        return {"content": aus if isinstance(aus, list) else [{"type": "text", "text": str(aus)}], "isError": fehler}


# -- Der Dienst im laufenden Morph -----------------------------------------------------------------------------------------------
def chat_dienst(tor: ChatTor, protokoll=None):
    """McpDienst aus Morph (127.0.0.1, zufälliger Port, neues Token bei jedem Start, kein Origin), nur mit den Werkzeugen von oben."""
    from .mcp_dienst import McpDienst

    class ChatDienst(McpDienst):
        def antwort(self, anfrage, lauf=None):
            if not isinstance(anfrage, dict) or anfrage.get("jsonrpc") != "2.0" or "id" not in anfrage:
                return super().antwort(anfrage)
            p = anfrage.get("params") if isinstance(anfrage.get("params"), dict) else {}
            m = p.get("_meta") if isinstance(p.get("_meta"), dict) else {}
            chat, wer, ort = (str(m.get(f"morph/{n}") or "") for n in ("chat", "name", "ort"))
            if anfrage.get("method") == "tools/call":
                return {"jsonrpc": "2.0", "id": anfrage["id"], "result": tor.rufe(p.get("name"), p.get("arguments"), chat, wer, ort)}
            if anfrage.get("method") in ("morph/weg", "morph/da"):
                tor.weg(chat, str(p.get("name") or ""), zu=not p.get("name")) if anfrage["method"] == "morph/weg" else tor.da(chat)
                return {"jsonrpc": "2.0", "id": anfrage["id"], "result": {}}
            return super().antwort(anfrage)

    return ChatDienst(None, protokoll, liste=WERKZEUGE, ausfuehren=lambda n, a: ("Nur über das Tor.", True), name="morph")


def verbindungsdatei(daten: Path) -> Path:
    return daten / "verbindung" / "morph.json"


def verbindung_schreiben(datei: Path, url: str, token: str) -> None:
    """Wo Morph gerade zu erreichen ist, ersetzt in einem Zug. Nur für den eigenen Benutzer lesbar: Unter Linux über die Rechte der Datei, unter Windows
    über den Ordner (mkdir mit 0o700 gibt ihn dort seit Python 3.12.4 nur dem Benutzer, dem System und den Administratoren)."""
    datei.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    neu = datei.with_name(f"{datei.name}.{secrets.token_hex(4)}")
    fd = os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"url": url, "token": token}, f)
    for versuch in range(20):
        try:
            os.replace(neu, datei)
            return
        except PermissionError:  # Windows: Eine Brücke liest die alte Datei gerade
            if versuch == 19:
                neu.unlink(missing_ok=True)
                raise
            time.sleep(0.05)


# -- Die Brücke: ein eigener Prozess, gestartet von Claude ---------------------------------------------------------------------------
def _an_morph(datei: Path, methode: str, params: dict, frist_s: float) -> dict:
    """Ein Aufruf an den laufenden Morph. Bei jedem Aufruf frisch gelesen, weil Port und Token nach einem Neustart andere sind.
    Direkt an 127.0.0.1, ohne Proxy und ohne Weiterleitung: Das Token verlässt den PC nie."""
    v = json.loads(datei.read_text(encoding="utf-8"))
    u = urlsplit(v["url"])
    if u.scheme != "http" or u.hostname != "127.0.0.1" or not u.port:
        raise ValueError("fremde Adresse")
    c = http.client.HTTPConnection("127.0.0.1", u.port, timeout=frist_s)
    try:
        c.request("POST", u.path, json.dumps({"jsonrpc": "2.0", "id": 1, "method": methode, "params": params}, ensure_ascii=False).encode(),
                  {"Content-Type": "application/json", "Authorization": f"Bearer {v['token']}"})
        r = c.getresponse()
        roh = r.read()
        if r.status != 200:
            raise OSError(f"HTTP {r.status}")
        return json.loads(roh)["result"]
    finally:
        c.close()


class Bruecke:
    """MCP über stdio. Kennt die Werkzeuge selbst, damit der Chat sie auch sieht, wenn Morph erst später startet."""

    def __init__(self, datei: Path, aus, frist_s: float = 1500.0):
        self.datei, self.aus, self.frist_s = datei, aus, frist_s
        self.chat, self.wer = secrets.token_hex(8), ""  # je Prozess, also je Chat, eine Nummer: Daran hängt das Ja des Nutzers
        try:
            self.ort = os.getcwd()  # Claude Code startet seine Server im Ordner der Sitzung: Daran erkennt Morph sie in `claude agents` wieder
        except OSError:
            self.ort = ""
        self._sperre, self.faeden, self.offen, self.abgebrochen = threading.Lock(), [], {}, set()
        self._herz: threading.Thread | None = None

    def _sende(self, kennung, **teil) -> None:
        with self._sperre:
            if kennung in self.abgebrochen:
                return
            self.aus.write(json.dumps({"jsonrpc": "2.0", "id": kennung, **teil}, ensure_ascii=False) + "\n")
            self.aus.flush()

    def _meta(self) -> dict:
        return {"_meta": {"morph/chat": self.chat, "morph/name": self.wer, "morph/ort": self.ort}}

    def _ruf(self, kennung, p: dict) -> None:
        try:
            erg = _an_morph(self.datei, "tools/call", {"name": p.get("name"), "arguments": p.get("arguments") or {}, **self._meta()}, self.frist_s)
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            erg = {"content": [{"type": "text", "text": "Morph läuft gerade nicht oder ist nicht erreichbar. Der Nutzer muss Morph starten."}], "isError": True}
        self.offen.pop(kennung, None)
        self._sende(kennung, result=erg)

    def _melde(self, was: str, name: str = "") -> None:
        try:
            _an_morph(self.datei, was, {"name": name, **self._meta()}, 2.0)
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            pass

    def _weg(self, name: str = "") -> None:
        """Dem laufenden Morph sagen, dass hier niemand mehr zuhört. name: der Aufruf, den der Nutzer im Chat abgebrochen hat."""
        self._melde("morph/weg", name)

    def _schlage(self) -> None:
        """Lebenszeichen, sobald der Chat einmal zugehört hat: Wird die Brücke wortlos beendet, merkt Morph es nach wenigen Sekunden."""
        while True:
            self._melde("morph/da")
            time.sleep(HERZ_S)

    def _mitteilung(self, methode: str, p: dict) -> None:
        kennung = p.get("requestId")
        if methode == "notifications/cancelled" and isinstance(kennung, (str, int)) and kennung in self.offen:
            self.abgebrochen.add(kennung)
            threading.Thread(target=self._weg, args=(str(self.offen[kennung] or ""),), daemon=True).start()

    def _anmelden(self, p: dict) -> dict:
        info = p.get("clientInfo") if isinstance(p.get("clientInfo"), dict) else {}
        self.wer = kurz(info.get("title") or info.get("name"), 40)
        fassung = p.get("protocolVersion")
        return {"protocolVersion": fassung if fassung in FASSUNGEN else "2025-06-18", "capabilities": {"tools": {}},
                "serverInfo": {"name": "morph", "version": __version__}, "instructions": ANLEITUNG}

    def zeile(self, z: str) -> None:
        try:
            a = json.loads(z)
        except ValueError:
            return
        if not isinstance(a, dict) or not isinstance(a.get("method"), str):
            return
        k, m, p = a.get("id"), a["method"], a.get("params") if isinstance(a.get("params"), dict) else {}
        if "id" not in a or not isinstance(k, (str, int)):  # Mitteilungen brauchen keine Antwort
            self._mitteilung(m, p)
        elif m == "initialize":
            self._sende(k, result=self._anmelden(p))
        elif m == "ping":
            self._sende(k, result={})
        elif m == "tools/list":
            self._sende(k, result={"tools": WERKZEUGE})
        elif m == "tools/call":
            self.offen[k] = p.get("name")
            if p.get("name") == "hoere" and self._herz is None:
                self._herz = threading.Thread(target=self._schlage, daemon=True)
                self._herz.start()
            f = threading.Thread(target=self._ruf, args=(k, p), daemon=True)  # `hoere` wartet lange, `sprich` darf dabei nicht warten
            f.start()
            self.faeden = [x for x in self.faeden if x.is_alive()] + [f]
        else:
            self._sende(k, error={"code": -32601, "message": f"Methode {m[:60]} unbekannt"})

    def lauf(self, ein) -> None:
        try:
            for z in ein:
                self.zeile(z)
            ende = time.monotonic() + 2.0  # der Chat ist zu: kurz fertig werden, dann Morph Bescheid sagen
            for f in self.faeden:
                f.join(timeout=max(ende - time.monotonic(), 0.0))
        finally:
            self._weg()


def starte(datei: str | None = None) -> int:
    """`dirigent bruecke [Datei]`. Auf der Standardausgabe steht nur MCP, sonst nichts."""
    from .konfig import datenordner
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # Claude Code beendet seine Server so: vorher Morph noch Bescheid sagen (lauf, finally)
    for strom in (sys.stdin, sys.stdout):
        strom.reconfigure(encoding="utf-8", errors="replace", newline="\n" if strom is sys.stdout else None)
    try:
        Bruecke(Path(datei) if datei else verbindungsdatei(datenordner()), sys.stdout).lauf(sys.stdin)
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    return 0
