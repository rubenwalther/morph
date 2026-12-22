"""Gehirn über das Abo: Claude Code (claude -p) denkt, die Werkzeuge kommen über den MCP-Dienst aus diesem Prozess.

Dieselbe Schnittstelle wie hirn.Hirn: auftrag(text) gibt ein Ergebnis, `verlauf` und `melde` wie dort.
Kosten gehen nicht ins Kostenbuch, sie zählen zum Abo-Kontingent; was Claude Code als Kosten nennt, steht nur im Protokoll.
Am PC unter Windows gelaufen (Messungen 21.12. um 10:08 und 11:27, das zweite Mal mit Vorwärmen); die Tests hier laufen
mit Attrappen von claude -p (siehe tests/test_abo.py).

Vorwärmen (21.12., Messung am PC: 1.8 bis 2.1 s Start von Claude Code je Auftrag): `vorwaermen()` startet den nächsten
Claude Code schon im Leerlauf, mit denselben Optionen und dazu `--input-format stream-json`. Er wartet auf seine erste
Nachricht über stdin; der Auftrag geht dann als eine JSON-Zeile hinein, danach wird stdin geschlossen ("Closing the stream
tells the CLI to finish the current turn and exit", Text in Claude Code 2.1.353). Nie zwei Aufträge im selben Prozess.
UNGEPRÜFT mit echtem Claude Code: ob er beim Start schon etwas an Anthropic schickt (die Hilfe nennt nur, dass Nachrichten eine
Runde beginnen; Anmeldung, Einstellungen und "background prefetches" beim Start sind möglich) und wie viel vom Start er vor der
ersten Nachricht erledigt ("the first user message initializes with defaults"). Das zeigt am PC `start_s` im Protokoll.
Passt der vorgewärmte nicht mehr (Modell, Konto, Gründlichkeit, Dienst) oder ist er gestorben, läuft der Auftrag wie früher:
Claude Code wird erst jetzt gestartet und bekommt den Auftrag als Text.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import math
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .hirn import SYSTEM, Ergebnis, sprachzeile, system_fuer, tempo
from .texte import T, sprache
from .mcp_dienst import McpDienst
from .protokoll import stelle
from .satzstrom import ohne_denken

ZEITGRENZE_S = 300  # bei gründlichem Denken doppelt so lang; Wartezeit auf die Karte des Nutzers und den Schwarm zählt nicht mit
QUITTUNG_S = 8.0  # so lange darf ein vorgewärmter Claude Code nach der Nachricht ganz stumm bleiben, dann läuft es kalt
DIENST_WARTE_S = 3.0  # hängt der Werkzeug-Dienst so lange noch am letzten Auftrag, gibt es einen neuen
# claude --help (Claude Code 2.1.353, unter Linux 21.12.): "--effort <level>  Effort level for the current session (low, medium,
# high, xhigh, max)". Das ist dieselbe Gründlichkeit wie output_config.effort auf dem API-Weg.
EFFORT = ("low", "medium", "high", "xhigh", "max")
# claude --help: "--input-format <format>  Input format (only works with --print): "text" (default), or "stream-json"
# (realtime streaming input)" und "--replay-user-messages  Re-emit user messages from stdin back on stdout for acknowledgment
# (only works with --input-format=stream-json and --output-format=stream-json)". Die Quittung zeigt, dass er die Nachricht hat.
STROM = ("--input-format", "stream-json", "--replay-user-messages")
# "--include-partial-messages  Include partial message chunks as they arrive": so spricht er den ersten Satz, während Claude noch schreibt
# (satzstrom.py). Form unter Linux mit Claude Code nachgesehen (22.12.): {"type": "stream_event", "event": {"type": "content_block_delta", ...}}
TEILE = "--include-partial-messages"
WEG_AUS_UMGEBUNG = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_BASE_URL")
ABO_ZUSATZ = """

Hier auf dem Abo-Weg
- Ihre Werkzeuge heissen mcp__dirigent__<name>, etwa mcp__dirigent__screenshot, mcp__dirigent__left_click, mcp__dirigent__oeffne. Andere gibt es nicht.
- Liegt Ihrer Nachricht ein Bild bei, ist es der aktuelle Bildschirm (die Nachricht nennt seine Grösse, Koordinaten beziehen sich darauf): zu Beginn kein mcp__dirigent__screenshot. Sonst, oder wenn Sie keines sehen, machen Sie zuerst ein Bild mit mcp__dirigent__screenshot, ausser der Auftrag braucht keinen Bildschirm.
- Warten Sie mit mcp__dirigent__warte_bis, nie blind mit wait. Nach mcp__dirigent__oeffne und mcp__dirigent__webseite kommt das Bild von selbst, sobald Fenster oder Seite bereit sind: kein screenshot dahinter."""


def befehl(claude: list[str], modell: str, systemdatei: Path, mcpdatei: Path, gruendlichkeit: str | None = None,
           strom: bool = False, teile: bool = False) -> list[str]:
    """gruendlichkeit aus [gehirn] geht als --effort mit; Unbekanntes lässt die Option weg (dann gilt die Vorgabe von Claude Code).
    strom: für den vorgewärmten Prozess, der seinen Auftrag als JSON-Zeile über stdin bekommt (sonst alles gleich)."""
    return [*claude, "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
            "--mcp-config", str(mcpdatei), "--strict-mcp-config", "--tools", "", "--allowedTools", "mcp__dirigent__*",
            "--permission-mode", "dontAsk", "--system-prompt-file", str(systemdatei), "--model", modell,
            *(["--effort", gruendlichkeit] if gruendlichkeit in EFFORT else []),
            *(STROM if strom else ()), *((TEILE,) if teile else ())]


def nachricht(text: str, bild: bytes | None = None) -> str:
    """Der Auftrag für einen vorgewärmten Claude Code: genau eine JSON-Zeile mit Zeilenende ("exactly one StdinMessage per
    line", Claude Code 2.1.353). Die Form {"type": "user", "message": {"role": "user", "content": [...]}} ist die des Agent SDK
    und der Doku zu Headless (aus der Erinnerung, hier nicht nachgelesen). Stimmt sie nicht, kommt keine Quittung, und der
    Auftrag läuft kalt wie früher.
    bild (seit 21.12.): das erste Bildschirmfoto als JPEG, vor dem Text, als image-Block in der Form der Anthropic Messages API
    ({"type": "image", "source": {"type": "base64", ...}}). UNGEPRÜFT mit echtem Claude Code: ob er den Block annimmt und das
    Bild unverkleinert weitergibt (sonst stimmen Klicks nicht). Nimmt er ihn nicht an, läuft es ab dann ohne Bild (ohne_bild)."""
    inhalt = [{"type": "text", "text": text}]
    if bild:
        inhalt.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                      "data": base64.b64encode(bild).decode()}})
    return json.dumps({"type": "user", "message": {"role": "user", "content": inhalt}}, ensure_ascii=False) + "\n"


def quittung(roh: str) -> bool:
    """Zeigt diese Zeile, dass Claude Code die Nachricht hat? Die zurückgegebene Nachricht (--replay-user-messages) oder
    alles, was erst danach kommt. Die Zeile init allein nicht: Sie kann schon im Leerlauf kommen."""
    try:
        e = json.loads(roh)
    except ValueError:
        return False
    if not isinstance(e, dict):
        return False
    return e.get("type") in ("user", "assistant", "result", "stream_event") or (e.get("type") == "system" and e.get("subtype") != "init")


def effort_unbekannt(fehler: str) -> bool:
    """Ältere Fassungen von Claude Code kennen --effort nicht und brechen mit 'unknown option' ab."""
    f = fehler.lower()
    return "effort" in f and any(w in f for w in ("unknown option", "unknown argument", "unrecognized"))


def teile_unbekannt(fehler: str) -> bool:
    f = fehler.lower()
    return TEILE.lstrip("-") in f and any(w in f for w in ("unknown option", "unknown argument", "unrecognized"))


def strom_unbekannt(fehler: str) -> bool:
    """Kennt diese Fassung von Claude Code das Vorwärmen nicht (Eingabe als stream-json, Quittung)?"""
    f = fehler.lower()
    return any(w in f for w in ("input-format", "replay-user-messages", "stream-json")) and \
        any(w in f for w in ("unknown option", "unknown argument", "unrecognized", "invalid", "only works"))


def umgebung(konto: str = "privat") -> dict[str, str]:
    """Ohne API-Schlüssel in der Umgebung, sonst würde Claude Code über die API statt über das Abo laufen.
    Das zweite Konto (konfig.ZWEITKONTO) hat einen eigenen Konfigurationsordner mit eigener Anmeldung (~/.claude-<Wert>)."""
    from .konfig import ZWEITKONTO
    env = {k: v for k, v in os.environ.items() if k not in WEG_AUS_UMGEBUNG and k != "CLAUDE_CONFIG_DIR"}
    if konto == ZWEITKONTO:
        env["CLAUDE_CONFIG_DIR"] = str(Path.home() / f".claude-{ZWEITKONTO}")
    return env


def finde_claude() -> list[str] | None:
    pfad = shutil.which("claude")
    if pfad is None and sys.platform == "win32":  # Standardort des Installers
        kandidat = Path.home() / ".local" / "bin" / "claude.exe"
        pfad = str(kandidat) if kandidat.exists() else None
    return [pfad] if pfad else None


def beende(proc: subprocess.Popen) -> None:
    """Claude Code samt Kindprozessen beenden. Nie ohne Zeitgrenze warten."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=0x08000000, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass


class Prozess:
    """Ein laufender Claude Code. Zwei Leser holen stdout (Zeile mit Zeitstempel in eine Schlange) und stderr schon im
    Leerlauf: Keine Pipe läuft voll, und der Auftrag kann mit Zeitgrenze lesen, statt an einer Zeile zu hängen."""

    def __init__(self, proc: subprocess.Popen, mcpdatei: Path, schluessel: tuple, strom: bool, uhr=time.monotonic):
        self.proc, self.mcpdatei, self.schluessel, self.strom, self.uhr = proc, mcpdatei, schluessel, strom, uhr
        self.seit = uhr()
        self.zeilen: queue.Queue = queue.Queue()
        self.fehler: list[str] = []
        self._fehler_faden = threading.Thread(target=self._lies_fehler, daemon=True)
        self._fehler_faden.start()
        threading.Thread(target=self._lies, daemon=True).start()

    def _lies(self) -> None:
        try:
            for z in self.proc.stdout:
                self.zeilen.put((self.uhr(), z))
        except (OSError, ValueError):
            pass
        self.zeilen.put((self.uhr(), None))  # Ende der Ausgabe

    def _lies_fehler(self) -> None:
        try:
            for z in self.proc.stderr:
                self.fehler.append(z)
                if len(self.fehler) > 400:
                    del self.fehler[:200]
        except (OSError, ValueError):
            pass

    def fehlertext(self, warte_s: float = 0.0) -> str:
        if warte_s:
            self._fehler_faden.join(timeout=warte_s)  # sonst fehlt die Fehlermeldung manchmal noch beim Auswerten
        return "".join(self.fehler)[-600:]

    def lebt(self) -> bool:
        return self.proc.poll() is None

    def schreibe(self, eingabe: str) -> bool:
        """Auftrag hinein, stdin zu. Ein vorgewärmter Claude Code beendet danach seine eine Runde und sich selbst."""
        try:
            self.proc.stdin.write(eingabe)
            self.proc.stdin.flush()
            self.proc.stdin.close()
            return True
        except (OSError, ValueError):
            return False

    def ende(self) -> None:
        try:
            beende(self.proc)
        finally:
            self.mcpdatei.unlink(missing_ok=True)


# -- "Wie viel Kontingent habe ich noch?" ------------------------------------------------------------------------------------------
FENSTER = {"five_hour": ("five_hour", "5h"), "seven_day": ("seven_day", "7d", "weekly")}  # so heissen sie bei Claude Code; das Zweite ist geraten


def _zahl(wert) -> float | None:
    return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) and math.isfinite(wert) else None


def _zeitpunkt(wert) -> float | None:
    """Unix-Zeit in Sekunden oder Millisekunden."""
    s = _zahl(wert)
    return None if s is None or s <= 0 else s / 1000 if s > 1e11 else s


def _neu_ab(wert, jetzt: float) -> str:
    """" (neu ab 18:30 Uhr)" in Ortszeit, ab einem halben Tag mit Wochentag; "" ohne brauchbare Angabe."""
    s = _zeitpunkt(wert)
    if s is None or not jetzt < s < jetzt + 30 * 86400:
        return ""
    ort = dt.datetime.fromtimestamp(s)
    wann = T("kontingent.uhr", uhr=f"{ort:%H:%M}") if s - jetzt < 43200 else T("kontingent.tag", tag=T("kontingent.tage").split("|")[ort.weekday()], uhr=f"{ort:%H:%M}")
    return T("kontingent.neu", wann=wann)


def kontingent_satz(stand, jetzt: float | None = None) -> str:
    """Ein Satz aus dem letzten rate_limit_event. Die Felder gehören Claude Code und dürfen fehlen oder anders aussehen: Dann sagt er weniger, nie Falsches."""
    jetzt = time.time() if jetzt is None else jetzt
    if not isinstance(stand, dict) or not stand:
        return T("kontingent.unbekannt")
    bis, teile = _zeitpunkt(stand.get("resetsAt")), []
    leer = stand.get("status") == "rejected"
    if leer and (bis is None or bis > jetzt):
        return T("kontingent.leer", neu=_neu_ab(bis, jetzt))
    alle = stand.get("unifiedWindows")
    if not isinstance(alle, dict):  # nur das Fenster, das gerade zählt
        alle = {str(stand.get("rateLimitType")): stand}
    for name, namen in FENSTER.items():
        fenster = next((alle[n] for n in namen if isinstance(alle.get(n), dict)), {})
        bis, anteil = _zeitpunkt(fenster.get("resetsAt")), _zahl(fenster.get("utilization"))
        if bis is not None and bis <= jetzt:
            teile.append(T(f"kontingent.{name}.erneuert"))
        elif anteil is not None and anteil >= 0:
            prozent = anteil if anteil > 2 else anteil * 100  # Claude Code meldet 0.01 für 1 Prozent
            teile.append(T(f"kontingent.{name}", n=max(round(prozent), 1) if prozent else 0, neu=_neu_ab(bis, jetzt)))
    return T("kontingent.satz", teile=", ".join(teile)) if teile else T("kontingent.ohne_zahl" if str(stand.get("status")).startswith("allowed") else "kontingent.unbekannt")


class Lauf:
    """Wertet die stream-json-Zeilen eines Laufs aus."""

    def __init__(self, melde, denken=None, start: float | None = None, server: str = "dirigent", strom=None, kontingent=None):
        self.melde, self.ende, self.werkzeuge, self.texte, self.denken = melde, None, 0, [], denken
        self.start, self.start_s, self.erstes_s = time.monotonic() if start is None else start, None, None
        self.server, self.mcp_kaputt = server, False
        self.strom, self.kontingent = strom, kontingent  # satzstrom.Satzstrom; bekommt, was Claude Code über das Abo-Kontingent meldet

    def zeile(self, roh: str, t: float | None = None) -> None:
        """t: wann die Zeile kam. Was schon im Leerlauf kam (vorgewärmt), zählt mit 0 Sekunden."""
        try:
            e = json.loads(roh)
        except ValueError:
            return
        if not isinstance(e, dict):
            return
        seit = round(max((time.monotonic() if t is None else t) - self.start, 0.0), 2)
        if self.start_s is None and e.get("type") == "system":
            self.start_s = seit
        if e.get("type") == "system" and e.get("subtype") == "init":
            for s in e.get("mcp_servers") or []:  # erreicht Claude Code den Werkzeug-Dienst nicht, hätte es keine Werkzeuge
                if isinstance(s, dict) and s.get("name") == self.server and s.get("status") == "failed":
                    self.mcp_kaputt = True
        if e.get("type") == "stream_event":
            self._teil(e.get("event"))
            return
        if e.get("type") == "rate_limit_event" and self.kontingent:
            self.kontingent(e.get("rate_limit_info"))
        if self.erstes_s is None and e.get("type") == "assistant":
            self.erstes_s = seit
        if e.get("type") == "assistant":
            inhalt = (e.get("message") or {}).get("content") or []
            texte = [b.get("text", "").strip() for b in inhalt if isinstance(b, dict) and b.get("type") == "text"]
            rufe = [b for b in inhalt if isinstance(b, dict) and b.get("type") == "tool_use"]
            if self.denken:
                for b in inhalt:
                    if isinstance(b, dict) and b.get("type") == "thinking" and b.get("thinking"):
                        self.denken(b["thinking"])
            self.werkzeuge += len(rufe)
            satz = ohne_denken(" ".join(t for t in texte if t))
            if satz:
                self.texte.append(satz)
                if rufe and not (self.strom is not None and self.strom.spricht_davon):  # Zwischenstand vor einer Aktion in die Blase; hört man ihn, steht er schon da
                    self.melde(satz)
        elif e.get("type") == "result":
            self.ende = e

    def _teil(self, t) -> None:
        """Ein Stück der Antwort, während sie entsteht. Unbekanntes übergehen: Der ganze Text kommt danach ohnehin."""
        if self.strom is None or not isinstance(t, dict):
            return
        if t.get("type") == "message_start":
            self.strom.nachricht()
        elif t.get("type") == "content_block_start" and (t.get("content_block") or {}).get("type") == "tool_use":
            self.strom.aktion()
        elif t.get("type") == "content_block_start":
            self.strom.stueck(" ")  # zwei Textblöcke sind zwei Sätze
        elif t.get("type") == "content_block_delta" and (t.get("delta") or {}).get("type") == "text_delta":
            self.strom.stueck(str(t["delta"].get("text") or ""))


class _Nochmals(Exception):
    """Der Versuch hat nichts getan und darf wiederholt werden: ohne --effort oder kalt statt vorgewärmt."""

    def __init__(self, wie: str):
        super().__init__(wie)
        self.wie = wie


class AboHirn:
    def __init__(self, werkzeuge, konfig, protokoll, daten: Path, melde=lambda text: None, claude: list[str] | None = None,
                 dienst: McpDienst | None = None):
        self.werkzeuge, self.k, self.protokoll, self.melde = werkzeuge, konfig, protokoll, melde
        self.daten = Path(daten).resolve() / "abo"
        self.daten.mkdir(parents=True, exist_ok=True)  # leerer Arbeitsordner: Claude Code liest dort keine CLAUDE.md
        self.claude = claude
        self.dienst = dienst or McpDienst(werkzeuge, protokoll, max_aufrufe=2 * konfig["gehirn"]["max_runden"]).start()
        self.verlauf: list[tuple[float, str, str]] = []
        self.strom = None  # satzstrom.Satzstrom: spricht, während Claude noch schreibt
        self.kontingent = None  # bekommt nach jedem Auftrag den Stand des Abos
        self.ohne_teile = False  # gesetzt, wenn diese Fassung von Claude Code --include-partial-messages nicht kennt
        self.ohne_effort = False  # gesetzt, wenn diese Fassung von Claude Code --effort nicht kennt
        self.ohne_strom = False  # gesetzt, wenn Vorwärmen mit dieser Fassung nicht geht: dann wie früher
        self.ohne_bild = False  # gesetzt, wenn Claude Code das erste Bild in der Nachricht nicht annimmt: Vorwärmen bleibt
        self.sitzung = None  # verbunden mit einem Claude-Chat (verbinden.Sitzung): Jeder Auftrag zweigt ihn frisch ab
        self.uhr = time.monotonic
        self._dienst_erneuern = False  # Claude Code erreichte den Dienst nicht: vor dem nächsten Auftrag ein neuer
        self._warm: Prozess | None = None
        self._warm_sperre = threading.Lock()
        self.systemdatei = self.daten / "system.txt"
        self.anweisung_schreiben()

    def anweisung_schreiben(self) -> None:
        """Die Anweisung für Claude Code (--system-prompt-file) in der Sprache, die gerade gilt; nach dem Umschalten der Sprache
        neu (ein vorgewärmter Claude Code hat die alte gelesen und wird verworfen)."""
        self.systemdatei.write_text(system_fuer(sprache(), SYSTEM + ABO_ZUSATZ), encoding="utf-8")

    def _prompt(self, text: str, markierung=None, abbild=None) -> str:
        """abbild: Das erste Bild liegt der Nachricht bei (nur vorgewärmt); dann nennt der Text seine Grösse."""
        teile = [f"Zeit: {dt.datetime.now():%A %d.%m.%Y %H:%M}", f"Offene Fenster: {self.werkzeuge.fenster_text_erst()}"]
        if abbild is not None:
            nummer = getattr(self.werkzeuge.augen, "nummer", 0) or 0
            teile.append(f"Bild: Das Bild in dieser Nachricht ist der aktuelle Bildschirm {nummer}, {abbild.bild_breite}x"
                         f"{abbild.bild_hoehe} Pixel. Koordinaten beziehen sich darauf. Zu Beginn kein screenshot.")
        frisch = [(a, b) for t, a, b in self.verlauf if time.monotonic() - t < 600]
        if frisch:
            teile.append("Vorher:\n" + "\n".join(f"- Nutzer: {a}\n  Sie: {b}" for a, b in frisch))
        if (zeichnungen := self.werkzeuge.zeichnungen_text()):
            teile.append(zeichnungen)
        if (wissen := getattr(self.werkzeuge, "wissen_text", lambda: "")()):
            teile.append(wissen)
        if (zuruf := getattr(self.werkzeuge, "zuruf_text", lambda: "")()):
            teile.append(zuruf)
        if (schirm := getattr(self.werkzeuge, "arbeitsschirm_text", lambda: "")()):
            teile.append(schirm)
        if markierung:
            from .markierung import zusatz_text
            teile.append(zusatz_text(markierung, self.werkzeuge.augen.schirm(), getattr(self.werkzeuge.augen, "bild_tokens", None)))
        teile += sprachzeile(sprache())
        if self.sitzung is not None:
            from .verbinden import hinweis
            teile.append(hinweis(self.sitzung))
        teile.append(f"Auftrag: {text}")
        return "\n".join(teile)

    def verbinde(self, sitzung) -> None:
        """Ab jetzt mit dem Verlauf dieses Chats antworten; None: wieder ohne."""
        self.sitzung = sitzung
        self.verwerfen()  # der vorgewärmte kennt ihn nicht (oder kennt ihn noch)

    # -- Prozesse: vorgewärmt oder kalt ---------------------------------------------------------------------------------
    def _gruendlichkeit(self) -> str | None:
        return None if self.ohne_effort else "low" if getattr(self.werkzeuge, "eilig", lambda: False)() else self.k["gehirn"].get("gruendlichkeit")

    def _schluessel(self, claude: list[str], gruendlichkeit: str | None) -> tuple:
        """Was ein vorgewärmter Prozess mit dem Auftrag gemeinsam haben muss. Ändert sich eines, wird er verworfen."""
        return (tuple(claude), self.k["gehirn"]["modell"], self.k["gehirn"].get("konto", "privat"),
                gruendlichkeit if gruendlichkeit in EFFORT else None, self.ohne_teile, self.dienst.url, self.dienst.token, getattr(self.sitzung, "id", None))

    def _starte(self, claude: list[str], gruendlichkeit: str | None, strom: bool) -> Prozess:
        mcpdatei = self.daten / f"mcp-{os.getpid()}-{secrets.token_hex(4)}.json"  # je Prozess eine: der vorgewärmte lebt länger
        mcpdatei.write_text(json.dumps(self.dienst.konfig()), encoding="utf-8")
        try:
            os.chmod(mcpdatei, 0o600)
        except OSError:
            pass
        try:
            ruf = befehl(claude, self.k["gehirn"]["modell"], self.systemdatei, mcpdatei, gruendlichkeit, strom, not self.ohne_teile and self.strom is not None)
            if self.sitzung is not None:
                from .verbinden import zweig
                ruf = zweig(ruf, self.sitzung)
            proc = subprocess.Popen(ruf, cwd=self.daten, env=umgebung(self.k["gehirn"].get("konto", "privat")),
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                    encoding="utf-8", errors="replace", creationflags=0x08000000 if sys.platform == "win32" else 0)
        except (OSError, ValueError):
            mcpdatei.unlink(missing_ok=True)
            raise
        return Prozess(proc, mcpdatei, self._schluessel(claude, gruendlichkeit), strom, self.uhr)

    def vorwaermen(self) -> bool:
        """Startet den nächsten Claude Code schon jetzt (nach dem Programmstart und nach jedem Auftrag). Er lädt und wartet
        dann auf seine Nachricht; eine Runde mit Claude beginnt laut Hilfe erst mit ihr (am PC ungeprüft, siehe oben).
        Gibt True, wenn einer bereitsteht. Aus mit [gehirn] vorwaermen = false."""
        if self.ohne_strom or not self.k["gehirn"].get("vorwaermen", True):
            return False
        if self.sitzung is not None:  # er läse den Verlauf schon jetzt, und das Neueste aus dem Chat fehlte
            return False
        claude = self.claude or finde_claude()
        if not claude or not self.dienst.lebt():
            return False
        gruendlichkeit = self._gruendlichkeit()
        with self._warm_sperre:
            schluessel = self._schluessel(claude, gruendlichkeit)
            if self._warm is not None and self._warm.lebt() and self._warm.schluessel == schluessel:
                return True
            alt, self._warm = self._warm, None
            if alt is not None:
                alt.ende()
            try:
                self._warm = self._starte(claude, gruendlichkeit, strom=True)
            except OSError as e:
                self.protokoll.schreibe("vorwaermen_fehler", grund=f"{type(e).__name__}: {e}"[:200])
                return False
        self.protokoll.schreibe("vorgewaermt", modell=self.k["gehirn"]["modell"], konto=self.k["gehirn"].get("konto", "privat"))
        return True

    def verwerfen(self) -> None:
        """Den vorgewärmten Claude Code beenden (Wechsel von Weg, Beenden des Dirigenten)."""
        with self._warm_sperre:
            alt, self._warm = self._warm, None
        if alt is not None:
            alt.ende()
            self.protokoll.schreibe("vorwaermen_weg", grund="verworfen")

    @property
    def vorgewaermt(self) -> bool:
        w = self._warm
        return w is not None and w.lebt()

    def ende(self) -> None:
        """Alles von diesem Weg beenden: vorgewärmter Claude Code und Werkzeug-Dienst."""
        self.verwerfen()
        self.dienst.ende()

    def _nimm_warm(self, schluessel: tuple) -> Prozess | None:
        with self._warm_sperre:
            w, self._warm = self._warm, None
        if w is None:
            return None
        if w.lebt() and w.schluessel == schluessel:
            return w
        tot = not w.lebt()
        fehler = w.fehlertext(1.0) if tot else ""
        w.ende()
        if tot and teile_unbekannt(fehler):
            self.ohne_teile = True
        elif tot and strom_unbekannt(fehler):
            self.ohne_strom = True  # diese Fassung kann es nicht: ab jetzt wie früher
        self.protokoll.schreibe("vorwaermen_weg", grund="beendet" if tot else "veraltet", fehler=fehler[-200:])
        return None

    def _dienst_bereit(self) -> None:
        """Der Werkzeug-Dienst muss laufen und darf nicht mehr an einem Aufruf des letzten Auftrags hängen (etwa einer
        Karte nach der Zeitgrenze). Sonst gibt es einen neuen, mit neuem Port und neuem Token."""
        if not self._dienst_erneuern and self.dienst.lebt() and self.dienst.neuer_auftrag(warte_s=DIENST_WARTE_S):
            return
        alt = self.dienst
        self.protokoll.schreibe("dienst_neu", grund="nicht erreicht" if self._dienst_erneuern else "tot" if not alt.lebt()
                                else "haengt am letzten Auftrag")
        self._dienst_erneuern = False
        self.dienst = McpDienst(self.werkzeuge, self.protokoll, max_aufrufe=alt.max_aufrufe).start()
        self.verwerfen()  # der vorgewärmte kennt den alten Dienst
        threading.Thread(target=alt.ende, daemon=True).start()

    def _nachlauf(self, grund: str) -> None:
        """Endet ein Auftrag mitten in einem Werkzeug (Zeitgrenze, Fehler): Was im Dienst noch läuft, etwa eine offene Karte,
        hört sofort auf und blockiert nichts mehr. Der Stopp gilt bis zum nächsten Auftrag."""
        self.dienst.abbrechen(grund)
        if not self.dienst.aktiv:
            return
        self.werkzeuge.stopp.set()
        bis = self.uhr() + 2.0
        while self.dienst.aktiv and self.uhr() < bis:
            time.sleep(0.05)
        self.protokoll.schreibe("abo_nachlauf", grund=grund, noch_aktiv=self.dienst.aktiv)

    # -- ein Auftrag --------------------------------------------------------------------------------------------------
    def auftrag(self, text: str, markierung=None) -> Ergebnis:
        start = self.uhr()
        kalt = False
        while True:
            try:
                return self._versuch(text, markierung, start, kalt)
            except _Nochmals as n:
                kalt = kalt or n.wie == "kalt"

    def _versuch(self, text: str, markierung, start: float, kalt: bool) -> Ergebnis:
        self.werkzeuge.neuer_auftrag()
        gruendlichkeit = self._gruendlichkeit()
        zeitgrenze = ZEITGRENZE_S * {"high": 2, "xhigh": 3, "max": 4}.get(gruendlichkeit, 1)
        lauf = Lauf(self.melde, getattr(self, "denken", None), start=start, server=self.dienst.name, strom=self.strom, kontingent=self.kontingent)
        info = {"vorgewaermt": False, "bereit_s": 0.0}

        def ende(art: str, satz: str) -> Ergebnis:
            kosten = (lauf.ende or {}).get("total_cost_usd")
            u = (lauf.ende or {}).get("usage") or {}
            ein = sum(int(u.get(n) or 0) for n in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            e = Ergebnis(art, satz, lauf.werkzeuge, 0.0, round(self.uhr() - start, 2), ein, int(u.get("output_tokens") or 0),
                         float(kosten) if isinstance(kosten, (int, float)) else None)
            # Auf dem Abo misst er die Zeit des Modells nicht direkt: alles ausser den Werkzeugen (darin auch der Start von Claude Code)
            wz = self.werkzeuge.zeiten_auftrag
            fremd = sum(wz.get(k, 0.0) for k in ("aktionen_s", "bild_s", "ruhe_s", "karte_s", "warten_s"))
            e.zeiten = tempo(e.sekunden, {"modell_s": max(e.sekunden - fremd, 0.0), "erstes_s": lauf.erstes_s or 0.0}, wz)
            e.zeiten["start_s"] = lauf.start_s or 0.0
            e.zeiten.update(self.werkzeuge.satz_zeiten(start + lauf.erstes_s if lauf.erstes_s is not None else None, self.uhr()))
            self.protokoll.schreibe("tempo", weg="abo", **e.zeiten, **info)
            self.protokoll.schreibe("ende", art=art, runden=e.runden, usd=0.0, sekunden=e.sekunden, weg="abo", abo_kosten_usd=kosten,
                                    **({"grund": satz} if art != "fertig" else {}))
            notiz = satz if art == "fertig" else f"(nicht fertig: {satz})"
            self.verlauf = (self.verlauf + [(time.monotonic(), text, notiz)])[-3:]
            return e

        try:
            return self._lauf(text, markierung, start, kalt, gruendlichkeit, zeitgrenze, lauf, info, ende)
        except _Nochmals:
            raise
        except Exception as e:  # nie still enden: jeder Ausgang wird gesagt
            self.protokoll.schreibe("programmfehler", grund=repr(e)[:300], wo="abo", stelle=stelle(e))
            self._nachlauf("Programmfehler")
            return ende("fehler", f"Auf dem Abo-Weg ist ein Programmfehler passiert ({type(e).__name__}), ich habe angehalten. "
                                  "Details im Protokoll.")

    def _lauf(self, text, markierung, start, kalt, gruendlichkeit, zeitgrenze, lauf, info, ende) -> Ergebnis:
        claude = self.claude or finde_claude()
        if not claude:
            return ende("fehler", "Claude Code ist auf diesem PC nicht installiert.")
        self._dienst_bereit()
        p = None if kalt else self._nimm_warm(self._schluessel(claude, gruendlichkeit))
        bild = None
        if p is not None:
            info["vorgewaermt"], info["bereit_s"] = True, round(start - p.seit, 1)
            if not self.ohne_bild and self.k["gehirn"].get("vorab_bild", True):
                bild = self._erstes_bild()  # spart die erste Runde, in der Claude sonst screenshot ruft
            info["mit_bild"] = bild is not None
            eingabe = nachricht(self._prompt(text, markierung, self.werkzeuge.abbild if bild else None), bild)
        else:
            try:
                p = self._starte(claude, gruendlichkeit, strom=False)
            except OSError as e:
                return ende("fehler", f"Claude Code liess sich nicht starten ({type(e).__name__}).")
            eingabe = self._prompt(text, markierung)
        grund = self._lies(p, eingabe, lauf, start, zeitgrenze)
        fehler = p.fehlertext(3.0 if lauf.ende is None else 0.2)
        nichts_getan = lauf.ende is None and lauf.werkzeuge == 0 and lauf.erstes_s is None and not (lauf.strom is not None and lauf.strom.schon)  # sonst sagte er es zweimal

        if nichts_getan and not self.ohne_teile and teile_unbekannt(fehler):
            self.ohne_teile = True  # ältere Fassung: Dann spricht er wie früher erst am Schluss
            self.protokoll.schreibe("zusatz_weg", name="teile", grund=fehler[-200:])
            raise _Nochmals("kalt")
        if p.strom and nichts_getan and grund in ("", "stumm"):
            # Der vorgewärmte Claude Code hat die Nachricht nicht angenommen: einmal kalt, wie früher. Nie nach einem Werkzeug.
            # War ein Bild dabei, liegt es zuerst am Bild: ab jetzt ohne Bild, das Vorwärmen bleibt.
            if bild is not None:
                self.ohne_bild = True
                self.protokoll.schreibe("vorab_bild_aus", grund=grund or "ohne Ergebnis", fehler=fehler[-200:])
            elif grund == "stumm" or strom_unbekannt(fehler):
                self.ohne_strom = True
            self.protokoll.schreibe("vorwaermen_kalt", grund=grund or "ohne Ergebnis", fehler=fehler[-200:])
            raise _Nochmals("kalt")
        if grund == "gestoppt":
            if self.dienst.grenze:
                return ende("grenze", f"Ich habe nach {self.dienst.max_aufrufe} Aktionen aufgehört, weil ein Auftrag höchstens so "
                                      "viele haben darf. Sagen Sie mir, wie es weitergehen soll.")
            return ende("gestoppt", self.dienst.gestoppt or "Notstopp")
        if grund == "zeit":
            self._nachlauf("Zeitgrenze")
            dauer = f"{zeitgrenze // 60} Minuten" if zeitgrenze >= 120 else f"{zeitgrenze:g} Sekunden"
            return ende("grenze", f"Ich habe nach {dauer} aufgehört, weil ein Auftrag auf dem Abo nicht länger dauern darf. "
                                  "Ihre Bedenkzeit bei Karten zählt nicht mit.")
        if grund == "mcp":
            self._dienst_erneuern = True
            self.protokoll.schreibe("abo_fehler", grund="Werkzeug-Dienst nicht erreicht")
            self.dienst.abbrechen("Werkzeug-Dienst nicht erreicht")
            return ende("fehler", "Claude Code hat meine Werkzeuge nicht erreicht, darum habe ich nichts getan. Bitte den "
                                  "Auftrag nochmals geben.")
        r = lauf.ende
        if r is not None and bild is not None and lauf.werkzeuge == 0 and (r.get("is_error") or r.get("subtype") != "success") \
                and "image" in str(r.get("result") or "").lower():
            self.ohne_bild = True  # Claude Code oder die Schnittstelle lehnt das Bild ab: ab jetzt ohne, diesmal kalt nochmals
            self.protokoll.schreibe("vorab_bild_aus", grund=str(r.get("result") or "")[:200])
            raise _Nochmals("kalt")
        if r is None:
            if gruendlichkeit in EFFORT and lauf.werkzeuge == 0 and effort_unbekannt(fehler):
                self.ohne_effort = True  # einmal ohne --effort nochmals; Gründlichkeit wirkt dann auf dem Abo-Weg nicht
                self.protokoll.schreibe("zusatz_weg", name="effort", grund=fehler[-200:])
                self.verwerfen()  # der vorgewärmte hätte --effort
                raise _Nochmals("ohne_effort")
            self._nachlauf("ohne Ergebnis")
            self.protokoll.schreibe("abo_fehler", rc=p.proc.returncode, grund=fehler)
            if self.sitzung is not None and (satz := self._zweig_fehler(fehler)):
                return ende("fehler", satz)
            if any(w in fehler.lower() for w in ("login", "log in", "not logged", "anmeld", "authenticat", "oauth", "api key")):
                from .konfig import ZWEITKONTO, ZWEITKONTO_NAME
                zweit = self.k["gehirn"].get("konto") == ZWEITKONTO
                return ende("fehler", f"Claude Code ist mit dem {ZWEITKONTO_NAME} nicht angemeldet." if zweit else
                            "Claude Code ist nicht angemeldet. Im Terminal claude starten und /login wählen.")
            return ende("fehler", f"Claude Code brach ab, ohne fertig zu werden: {fehler.strip()[-160:] or 'ohne Meldung'}")
        if r.get("subtype") == "success" and not r.get("is_error"):
            return ende("fertig", ohne_denken(r.get("result") or "") or (lauf.texte[-1] if lauf.texte else "") or "Erledigt.")
        self.protokoll.schreibe("abo_fehler", rc=p.proc.returncode, grund=str(r.get("subtype")) + " " + str(r.get("result") or "")[:300])
        if self.sitzung is not None and (satz := self._zweig_fehler(str(r.get("result") or "") + str(r.get("errors") or "") + fehler)):
            return ende("fehler", satz)
        if "max_turns" in str(r.get("subtype")):
            return ende("grenze", "Ich habe aufgehört, weil Claude Code zu viele Schritte gebraucht hat.")
        if any(w in str(r.get("result")).lower() for w in ("limit", "usage")):
            return ende("fehler", "Das Abo-Kontingent ist gerade aufgebraucht. Warten Sie, oder sagen Sie «Schalte auf API», das kostet Guthaben.")
        grund = str(r.get("result") or r.get("subtype") or "").strip()
        if any(w in grund.lower() for w in ("login", "log in", "api key", "authenticat")):
            return ende("fehler", "Claude Code ist mit diesem Konto nicht angemeldet: " + grund[:120])
        return ende("fehler", f"Claude Code meldet: {grund[:160] or 'Fehler ohne Text'}")

    @staticmethod
    def _zweig_fehler(meldung: str) -> str:
        from .verbinden import zweig_fehler
        return zweig_fehler(meldung)

    def _erstes_bild(self) -> bytes | None:
        """Das erste Bild für die Nachricht (vorab gemacht oder jetzt), Zeit zählt als Bildschirmfotos. Setzt werkzeuge.abbild,
        damit Klicks auf dieses Bild stimmen. None, wenn es nicht geht (dann holt es sich Claude mit screenshot)."""
        w = self.werkzeuge
        w.zeiten = dict.fromkeys(w.zeiten, 0.0)
        try:
            return w.erstes_bild()
        except Exception as e:
            self.protokoll.schreibe("fehler_vorab_bild", grund=repr(e)[:200])
            return None
        finally:
            for k, v in w.zeiten.items():
                w.zeiten_auftrag[k] = round(w.zeiten_auftrag.get(k, 0.0) + v, 3)

    def _lies(self, p: Prozess, eingabe: str, lauf: Lauf, start: float, zeitgrenze: float) -> str:
        """Gibt den Auftrag hinein und liest, bis das Ergebnis da ist (nicht bis zum Ende der Ausgabe: Ein Claude Code, der
        danach nicht endet, hält nichts mehr auf). Gibt '' oder den Grund des Abbruchs: gestoppt, zeit, stumm, mcp."""
        try:
            gesendet = self.uhr()
            p.schreibe(eingabe)
            pause0 = self.werkzeuge.fremdzeit()  # Die Karten des Nutzers und der Schwarm zählen nicht zur Zeitgrenze
            gehoert = False  # Quittung: die Nachricht kam zurück oder Claude Code arbeitet schon daran (init allein zählt nicht)
            while True:
                if self.werkzeuge.stopp.is_set() or self.dienst.gestoppt:
                    return "gestoppt"
                if self.uhr() - start - (self.werkzeuge.fremdzeit() - pause0) > zeitgrenze:
                    return "zeit"
                if p.strom and not gehoert and self.uhr() - gesendet > QUITTUNG_S:
                    return "stumm"
                try:
                    t, zeile = p.zeilen.get(timeout=0.1)
                except queue.Empty:
                    continue
                if zeile is None:
                    return ""
                gehoert = gehoert or (t >= gesendet and quittung(zeile))
                lauf.zeile(zeile, t)
                if lauf.mcp_kaputt:
                    return "mcp"
                if lauf.ende is not None:
                    return ""
        finally:
            p.ende()
