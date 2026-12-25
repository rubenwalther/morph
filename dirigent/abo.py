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
Passt der vorgewärmte nicht mehr (Modell, Konto, Dienst) oder ist er gestorben, läuft der Auftrag wie früher:
Claude Code wird erst jetzt gestartet und bekommt den Auftrag als Text.

Vorausdenken (22.12., voraus.py): Mit einem zweiten vorgewärmten Claude Code in Reserve bekommt der erste seine Nachricht schon, während der
Nutzer noch spricht, und wartet an einer Schranke im Werkzeug-Dienst auf den fertigen Satz.

Nachgeprüft am 22.12. unter Linux mit dem echten Claude Code 2.1.353 gegen eine nachgebaute API auf 127.0.0.1 (kein Konto): Vorgewärmt schickt
er vor der Nachricht keine Anfrage an die API, er nimmt die JSON-Zeile samt Bild an, und ein Aufruf darf 60 s an der Schranke stehen.

Denkstufe je Auftrag (22.12.): Sie braucht keinen neuen Prozess. Vor der Nachricht geht eine Zeile control_request hinein (stufe_zeile), Claude Code
2.1.353 stellt sich in rund 20 ms um. Unter Linux gegen eine falsche Schnittstelle auf 127.0.0.1 nachgesehen, ohne Abo: output_config.effort der Anfrage
war danach die neue Stufe, auch "max". Mitten in einem Auftrag wirkt dieselbe Zeile nicht mehr, dort galt die alte Stufe bis zum Schluss.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import math
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from . import voraus
from .mitzeichnen import Mitzeichner
from .hirn import SYSTEM, Ergebnis, antwortsprache, sprachzeile, system_fuer, tempo, zeitzeile
from .kosten import preis
from .tempo import sorgfalt_fuer, wahl_fuer
from .texte import T, grundsprache
from .mcp_dienst import WERKZEUG_FRIST_MS, McpDienst, nichts, volle_namen
from .protokoll import stelle
from .satzstrom import ohne_denken
from .werkzeuge import LISTE_STAND, SELBST_GEPRUEFT, schliesst_sicher
from .zeigen import gesagtes

ZEITGRENZE_S = 300  # bei gründlichem Denken doppelt so lang; Wartezeit auf die Karte des Nutzers und den Schwarm zählt nicht mit
MAL = {"high": 2, "xhigh": 3, "max": 4}
# So lange darf ein vorgewärmter Claude Code nach der Nachricht ganz stumm bleiben, dann läuft es kalt. In 378 Aufträgen am PC kam die erste Zeile nach
# höchstens 0.4 s (2.2 s, wenn er selbst gerade erst startete). Bis 22.12. waren es 8 s
QUITTUNG_S = 5.0
BILD_AUS_S = 600.0  # nahm er das erste Bild nicht an, geht es so lange ohne; beim zweiten Mal viermal so lange
BEGONNEN_S = 20.0  # hat er sich nach der Nachricht gemeldet (init), arbeitet er daran, und nur Anthropic antwortet langsam: nicht wegwerfen und von vorn beginnen
REIF_S = 3.0  # davor kann init bei alten Fassungen vom Starten selbst kommen und beweist nichts
BILD_WARTE_S = 0.5  # so lange wartet der Auftrag höchstens auf ein Bild, das gerade fürs Vorausdenken entsteht
BILD_GILT_S = 10.0  # älter als das bekommt Claude mit dem Satz ein neues: Eine einzelne getippte Zeile fällt beim Vergleichen nicht auf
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
- Sehen Sie in Ihrer Nachricht kein Bild, machen Sie zuerst eines mit mcp__dirigent__screenshot, ausser der Auftrag braucht keinen Bildschirm."""


def befehl(claude: list[str], modell: str, systemdatei: Path, mcpdatei: Path, gruendlichkeit: str | None = None,
           strom: bool = False, teile: bool = False) -> list[str]:
    """gruendlichkeit aus [gehirn] geht als --effort mit; Unbekanntes lässt die Option weg (dann gilt die Vorgabe von Claude Code).
    strom: für den vorgewärmten Prozess, der seinen Auftrag als JSON-Zeile über stdin bekommt (sonst alles gleich)."""
    return [*claude, "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
            "--mcp-config", str(mcpdatei), "--strict-mcp-config", "--tools", "", "--allowedTools", "mcp__dirigent__*",
            "--permission-mode", "dontAsk", "--system-prompt-file", str(systemdatei), "--model", modell,
            *(["--effort", gruendlichkeit] if gruendlichkeit in EFFORT else []),
            *(STROM if strom else ()), *((TEILE,) if teile else ())]


def nachricht(text: str, bild: bytes | None = None, vorne: str = "", ttl: str = "1h") -> str:
    """Der Auftrag für einen vorgewärmten Claude Code: genau eine JSON-Zeile mit Zeilenende ("exactly one StdinMessage per
    line", Claude Code 2.1.353). Die Form {"type": "user", "message": {"role": "user", "content": [...]}} ist die des Agent SDK
    und der Doku zu Headless (aus der Erinnerung, hier nicht nachgelesen). Stimmt sie nicht, kommt keine Quittung, und der
    Auftrag läuft kalt wie früher.
    bild (seit 21.12.): das erste Bildschirmfoto als JPEG, vor dem Text, als image-Block in der Form der Anthropic Messages API
    ({"type": "image", "source": {"type": "base64", ...}}). UNGEPRÜFT mit echtem Claude Code: ob er den Block annimmt und das
    Bild unverkleinert weitergibt (sonst stimmen Klicks nicht). Nimmt er ihn nicht an, läuft es ab dann ohne Bild (ohne_bild).
    vorne (23.12.): der ganze Ordner (ordner.py), noch vor dem Bild und mit eigener Marke für den Zwischenspeicher: Alles bis dorthin ist bei der nächsten Frage gleich und muss nicht nochmals
    gelesen werden. Unter Linux mit Claude Code 2.1.353 gegen eine nachgebaute API nachgesehen: Er reicht die Marke unverändert weiter, setzt selbst drei (vier sind erlaubt), und auf dem Abo gelten
    seine eine Stunde. Darum ttl "1h": Eine kürzere vor einer längeren lehnt die API ab. Geht es schief, siehe AboHirn._ohne_ordner."""
    inhalt = [{"type": "text", "text": text}]
    if bild:
        inhalt.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                      "data": base64.b64encode(bild).decode()}})
    if vorne:
        inhalt.insert(0, {"type": "text", "text": vorne, "cache_control": {"type": "ephemeral", **({"ttl": ttl} if ttl != "5m" else {})}})
    return json.dumps({"type": "user", "message": {"role": "user", "content": inhalt}}, ensure_ascii=False) + "\n"


def stufe_zeile(stufe: str) -> str:
    """Stellt die Denkstufe eines wartenden Claude Code um: eine Zeile vor der Nachricht (control_request, apply_flag_settings)."""
    return json.dumps({"type": "control_request", "request_id": f"stufe-{secrets.token_hex(3)}",
                       "request": {"subtype": "apply_flag_settings", "settings": {"effortLevel": stufe}}}) + "\n"


def stelle_um(p, stufe: str | None) -> str:
    """Was für diesen Prozess vor die Nachricht gehört, damit er auf dieser Denkstufe arbeitet; "", wenn sie schon gilt. Danach gilt sie als gestellt."""
    if stufe not in EFFORT or stufe == getattr(p, "stufe", stufe):
        return ""
    p.stufe = stufe
    return stufe_zeile(stufe)


def begonnen(roh: str) -> bool:
    """Die Zeile init. Seit 2.1.353 kommt sie erst nach der Nachricht."""
    return '"init"' in roh and '"system"' in roh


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


def stufe_unbekannt(fehler: str) -> bool:
    return any(w in fehler.lower() for w in ("control_request", "control request", "apply_flag_settings"))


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
    # Werkzeug-Eingaben laufend statt am Schluss in einem Schub (mitzeichnen.py). Nachgesehen mit Claude Code 2.1.353 gegen eine nachgebaute API: Er
    # setzt damit eager_input_streaming an jedem Werkzeug und reicht die Stücke sofort weiter. Anthropic prüft das JSON dann nicht mehr; kaputtes
    # lässt Claude Code selbst liegen (es kommt kein Aufruf an), und alles andere prüfen die Werkzeuge ohnehin.
    env.setdefault("CLAUDE_CODE_ENABLE_FINE_GRAINED_TOOL_STREAMING", "1")
    env["MCP_TOOL_TIMEOUT"] = str(WERKZEUG_FRIST_MS)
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


def _fertig_weg(p) -> None:
    """Er hat geantwortet. Das Ergebnis wartet nicht, bis Windows ihn und seine Kinder beendet hat (taskkill); nur der Schlüssel zum Dienst geht sofort weg."""
    _datei_weg(getattr(p, "mcpdatei", None))
    _beende_nebenher(p)


def _datei_weg(datei: Path | None) -> None:
    """Hält Claude Code oder ein Virenscanner sie noch offen, bleibt sie liegen: Der Schlüssel darin gilt nur, solange dieser Dienst läuft."""
    try:
        if datei is not None:
            datei.unlink(missing_ok=True)
    except OSError:
        pass


def _beende_nebenher(p: "Prozess") -> threading.Thread:
    faden = threading.Thread(target=p.ende, daemon=True)
    faden.start()
    return faden


class Prozess:
    """Ein laufender Claude Code. Zwei Leser holen stdout (Zeile mit Zeitstempel in eine Schlange) und stderr schon im
    Leerlauf: Keine Pipe läuft voll, und der Auftrag kann mit Zeitgrenze lesen, statt an einer Zeile zu hängen."""

    def __init__(self, proc: subprocess.Popen, mcpdatei: Path, schluessel: tuple, strom: bool, uhr=time.monotonic, stufe: str | None = None, kennung: str = ""):
        self.proc, self.mcpdatei, self.schluessel, self.strom, self.uhr, self.stufe = proc, mcpdatei, schluessel, strom, uhr, stufe
        self.kennung = kennung  # daran erkennt der Werkzeug-Dienst seine Aufrufe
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
            _datei_weg(self.mcpdatei)


# -- "Wie viel Kontingent habe ich noch?" ------------------------------------------------------------------------------------------
FENSTER = {"five_hour": ("five_hour", "5h"), "seven_day": ("seven_day", "7d", "weekly")}  # so heissen sie bei Claude Code; das Zweite ist geraten


def _zahl(wert) -> float | None:
    return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) and math.isfinite(wert) else None


def _zeitpunkt(wert) -> float | None:
    """Unix-Zeit in Sekunden oder Millisekunden."""
    s = _zahl(wert)
    return None if s is None or s <= 0 else s / 1000 if s > 1e11 else s


def _wann(wert, jetzt: float, tage: int = 30, sprache: str | None = None) -> str:
    """"18:30 Uhr" in Ortszeit, ab einem halben Tag mit Wochentag; "" ohne brauchbare Angabe oder später als in so vielen Tagen."""
    s = _zeitpunkt(wert)
    if s is None or not jetzt < s < jetzt + tage * 86400:
        return ""
    ort = dt.datetime.fromtimestamp(s)
    return T("kontingent.uhr", sprache, uhr=f"{ort:%H:%M}") if s - jetzt < 43200 else T("kontingent.tag", sprache, tag=T("kontingent.tage", sprache).split("|")[ort.weekday()], uhr=f"{ort:%H:%M}")


def _neu_ab(wert, jetzt: float) -> str:
    """" (neu ab 18:30 Uhr)"; "" ohne brauchbare Angabe."""
    return T("kontingent.neu", wann=wann) if (wann := _wann(wert, jetzt)) else ""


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


# -- Woran ein Auftrag scheiterte ----------------------------------------------------------------------------------------------------
# Claude Code sagt es in einem englischen Satz, dazu nennt er am Stand des Abos (rate_limit_event) und an seiner Antwort (error) eine Art. Der Satz allein führte irre: "temporarily limiting requests
# (not your usage limit)" ist eine kurze Drosselung und kein leeres Kontingent. Die Muster gelten den Sätzen des Programms (gelesen in Claude Code 2.1.357 und im Protokoll), nie denen des Nutzers
# Zuerst, was das Abo oder die Drosselung meint: Auch dort überschreitet eine Anfrage ("request would exceed") etwas, nur eben nicht die Länge
_GRUENDE = (("drossel", r"not your usage limit"),
            ("kontingent", r"\b(?:hit|reached|exceeded) your\b(?:(?!\brate\b|\bper\b).){0,40}\blimit|\b(?:usage|session|weekly|monthly|hour) limit (?:reached|hit)|\bout of (?:\w+ )?usage"
                           r"|(?<!\brate[ -])\blimit reached\W+resets\b|\bexceeds? your\b.{0,40}\bbudget"),
            ("drossel", r"temporarily limiting|too many requests|\brate.?limit|\b429\b"),
            ("zu_lang", r"\b(?:prompt|input|context|request|conversation)\b.{0,40}\b(?:too (?:long|large)|exceeds?\b)|\bcontext (?:limit|window)|too many total text bytes"),
            ("antwort_zu_lang", r"output token"),
            ("guthaben", r"credit balance"),
            ("abgemeldet", r"not logged in|not signed in|/login\b|\blog in\b|\bapi key\b|authenticat|\boauth\b|error:? 401\b"),
            ("ueberlastet", r"overloaded|high load|\b529\b"))
_LEER = re.compile(r"(?<!\brate[ -])\blimit (?:reached|hit)\b", re.I)  # so heisst es auch bei einem Modell ("Fable limit reached"). Ohne die Art sagt es zu wenig: "Subagent nesting limit reached"
_ARTEN = {"authentication_failed": "abgemeldet", "billing_error": "guthaben", "max_output_tokens": "antwort_zu_lang", "overloaded": "ueberlastet"}
_SAETZE = {"kontingent": "abo.kontingent", "drossel": "hirn.bremst", "ueberlastet": "hirn.ueberlastet", "zu_lang": "abo.zu_lang", "antwort_zu_lang": "hirn.zu_lang", "guthaben": "hirn.kein_guthaben", "abgemeldet": "abo.abgemeldet"}
_MONATE = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_RESETS = re.compile(r"\bresets?\b(?: at)?\s+(?:([a-z]{3})[a-z]*\.? (\d{1,2})(?:,| at)*\s+)?(\d{1,2})(?::(\d\d))?\s*([ap]m)?\b", re.I)
EBEN_S = 600.0  # nennt der Satz eine Uhrzeit, die eben vorbei ist, meint er nicht morgen


def _aus_dem_satz(meldung: str, jetzt: float) -> float | None:
    """"resets 6pm (Europe/Zurich)", "resets Dec 27, 9am": wann, in Ortszeit, denn Claude Code läuft auf demselben PC. None, wenn nichts Brauchbares dasteht."""
    if (m := _RESETS.search(meldung)) is None:
        return None
    monat, tag, stunde, minute, haelfte = m[1], m[2], int(m[3]), int(m[4] or 0), (m[5] or "").lower()
    if haelfte and not 1 <= stunde <= 12 or not haelfte and m[4] is None:
        return None
    ort = dt.datetime.fromtimestamp(jetzt)
    try:
        um = ort.replace(hour=stunde % 12 + 12 * (haelfte == "pm") if haelfte else stunde, minute=minute, second=0, microsecond=0)
        if monat:
            um = um.replace(day=1, month=_MONATE.index(monat.lower()) + 1).replace(day=int(tag))
            um = um.replace(year=um.year + (um < ort - dt.timedelta(days=180)))
        elif (ort - um).total_seconds() > EBEN_S:
            um += dt.timedelta(days=1)
    except ValueError:
        return None
    return um.timestamp()


def fehlergrund(meldung: str, stand=None, art: str = "", jetzt: float | None = None) -> tuple[str, str]:
    """(Kennwort fürs Protokoll, Satz für den Nutzer). stand: was Claude Code in diesem Lauf über das Abo meldete; art: "error" seiner Antwort. "unbekannt" hat keinen Satz: Dann zählt, was Claude Code
    selbst schrieb. Deutsch wie alle Sätze über das Ende eines Auftrags, auf Englisch bringt sie texte.uebersetze."""
    jetzt = time.time() if jetzt is None else jetzt
    leer = isinstance(stand, dict) and stand.get("status") == "rejected" and not stand.get("isUsingOverage")  # abgewiesen heisst: Das Kontingent ist weg, ausser es geht auf dazugekauftem Guthaben weiter
    wort = next((w for w, muster in _GRUENDE if re.search(muster, meldung, re.I)), "")
    if art == "rate_limit" and wort not in ("kontingent", "drossel"):  # die Art weiss es genauer als der Satz: abgewiesen, weil es zu viel war. Nennt er, wann es wieder geht, ist es das Kontingent
        wort = "kontingent" if _LEER.search(meldung) or _aus_dem_satz(meldung, jetzt) is not None else "drossel"
    wort = wort or ("kontingent" if leer else _ARTEN.get(art, "unbekannt"))
    if leer and wort == "drossel":
        wort = "kontingent"
    if wort == "unbekannt":
        return wort, ""
    satz = T(_SAETZE[wort], "de")
    if wort == "kontingent":
        ab = _zeitpunkt(stand.get("resetsAt")) if leer else _aus_dem_satz(meldung, jetzt)
        ab = _aus_dem_satz(meldung, jetzt) if ab is None else ab
        if wann := _wann(ab if ab is None else math.ceil(min(ab, 1e11) / 60) * 60, jetzt, tage=6, sprache="de"):  # nie eine Minute zu früh, und "Donnerstag" ist nur der nächste
            satz = f"{satz} {T('abo.wieder_ab', 'de', wann=wann)}"
    return wort, satz


SCHLIESST = ("zeichne", "zeige", "merkzettel", "tafel")  # damit darf eine Antwort enden, wenn sie auch etwas sagt und fertig: true dabei steht (wie hirn.Hirn.auftrag)
KENNT_S = 0.3  # so lange darf der Strom hinter dem Aufruf zurück sein, den er ankündigt (gelesen wird er in einem anderen Faden)
SCHLUSS_WARTE_S = 1.0  # so lange wartet ein Aufruf, der der letzte sein könnte, höchstens darauf, dass Claude die Antwort zu Ende schreibt


class Antwort:
    """Die Antwort, an der Claude gerade schreibt. Claude Code führt jeden Aufruf aus, sobald er dasteht, einen nach dem anderen, und schickt Claude die
    Ergebnisse erst, wenn alle da sind (am 22.12. mit Claude Code 2.1.353 nachgesehen). Aus dem Strom weiss Morph schon vorher, was noch kommt.
    Gelesen im Faden des Auftrags, gefragt aus dem Werkzeug-Dienst."""

    def __init__(self):
        self._neu = threading.Condition()
        self.nr, self.rufe, self.text, self.zu = 0, [], "", False  # rufe: (Kennung, Name) in der Reihenfolge; zu: Es kommt nichts mehr
        self._von: dict[str, int] = {}  # Kennung -> die wievielte Antwort
        self.getan: dict[str, tuple[str, dict, bool]] = {}  # Kennung -> (Name, Eingabe, ging gut), im ganzen Auftrag
        self.nutzung = dict.fromkeys(("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"), 0)  # über alle Antworten
        self._diese: dict = {}

    def teil(self, t: dict) -> None:
        art = t.get("type")
        with self._neu:
            if art == "message_start":
                self.nr, self.rufe, self.text, self.zu, self._diese = self.nr + 1, [], "", False, {}
                self._zaehle((t.get("message") or {}).get("usage"))
            elif art == "content_block_start" and isinstance(b := t.get("content_block"), dict):
                if b.get("type") == "tool_use":
                    self.rufe.append((str(b.get("id")), str(b.get("name") or "").rpartition("__")[2]))
                    self._von[str(b.get("id"))] = self.nr
                elif b.get("type") == "text" and self.text:
                    self.text += " "
            elif art == "content_block_delta" and (d := t.get("delta") or {}).get("type") == "text_delta":
                self.text += str(d.get("text") or "")
            elif art == "message_delta":
                self._zaehle(t.get("usage"))
            elif art == "message_stop":
                self.zu = True
            self._neu.notify_all()

    def _zaehle(self, u) -> None:
        for n in self.nutzung if isinstance(u, dict) else ():
            if isinstance(u.get(n), int):  # message_delta nennt den Stand der ganzen Antwort, nicht den Zuwachs
                self.nutzung[n] += u[n] - self._diese.get(n, 0)
                self._diese[n] = u[n]

    def folgt(self, ruf: str) -> str:
        """Welcher Aufruf in derselben Antwort nach diesem kommt; "", wenn Claude noch keinen begonnen hat. Fragt nur, wartet nie."""
        with self._neu:
            i = next((i for i, (k, _) in enumerate(self.rufe) if k == ruf), None)
            return self.rufe[i + 1][1] if i is not None and i + 1 < len(self.rufe) else ""

    def antwort_von(self, ruf: str | None) -> int | None:
        """In der wievielten Antwort dieser Aufruf steht; None: unbekannt."""
        with self._neu:
            return self._von.get(ruf) if ruf in self._von or self._kennt(ruf) else None

    def _kennt(self, ruf: str | None) -> bool:
        """Steht dieser Aufruf in der laufenden Antwort? Unter der Sperre gerufen."""
        return ruf is not None and self._neu.wait_for(lambda: any(k == ruf for k, _ in self.rufe), KENNT_S)

    def schluss(self, ruf: str | None, name: str, eingabe: dict, gut: bool, vom_programm: str = "") -> str | None:
        """Ein Aufruf ist ausgeführt. Der Schlusssatz, wenn damit alles getan und gesagt ist, sonst None. Dieselbe Regel wie auf dem API-Weg.
        vom_programm: Mit diesem Satz sagt das Programm selbst, was geschah (Werkzeug dateien), oder OK, wenn es nachsah und es geklappt hat (SELBST_GEPRUEFT)."""
        with self._neu:
            if ruf is None:
                return None
            gut = gut and (name not in SELBST_GEPRUEFT or name == "warte_bis" and eingabe.get("fertig") is not True or bool(vom_programm))  # das Programm sah selbst nach, ob es klappte
            self.getan[ruf] = (name, eingabe, gut)
            if not gut or not (name in ("erklaere", "vorschlag") or name in (*SCHLIESST, *SELBST_GEPRUEFT, "fuehre", "dateien") and any(e.get("fertig") is True for _, e, _ in self.getan.values())):
                return None
            if not self._kennt(ruf) or not self._neu.wait_for(lambda: self.zu or self.rufe[-1:] != [(ruf, name)], SCHLUSS_WARTE_S):
                return None
            if self.rufe[-1:] != [(ruf, name)] or any(k not in self.getan for k, _ in self.rufe):
                return None
            alle, satz = [self.getan[k] for k, _ in self.rufe], ohne_denken(self.text)
        if not all(g for _, _, g in alle):
            return None
        if not (alle := [x for x in alle if x[0] != "vorschlag"]):  # der kostet nie eine Runde mehr: Es gilt, was ohne ihn gälte
            return satz or None
        if len(alle) == 1 and name == "erklaere":
            return str(eingabe.get("frage") or "").strip() or None  # der Lehrer schliesst mit seiner Frage
        if len(alle) == 1 and name == "fuehre":
            return str(eingabe.get("satz") or "").strip() or satz or None
        if len(alle) == 1 and name == "zeige" and (selbst := gesagtes(eingabe)):
            return " ".join(filter(None, (satz, selbst)))  # gesprochen hat es das Programm schon, zu jeder Stelle
        if name == "dateien":
            return vom_programm or None if eingabe.get("fertig") is True and all(n == "dateien" for n, _, _ in alle) else None
        if name in SELBST_GEPRUEFT:
            return (satz or vom_programm) if eingabe.get("fertig") is True and schliesst_sicher([n for n, _, _ in alle]) else None
        fertig = [e.get("fertig") for _, e, _ in alle]
        return satz if satz and all(n in (*SCHLIESST, "austausch") for n, _, _ in alle) and True in fertig and False not in fertig else None


class Lauf:
    """Wertet die stream-json-Zeilen eines Laufs aus."""

    def __init__(self, melde, denken=None, start: float | None = None, server: str = "dirigent", strom=None, kontingent=None, mit=None):
        self.mit = mit  # mitzeichnen.Mitzeichner: zeichnet, während Claude noch schreibt
        self.melde, self.ende, self.werkzeuge, self.texte, self.denken = melde, None, 0, [], denken
        self.start, self.start_s, self.erstes_s = time.monotonic() if start is None else start, None, None
        self.server, self.mcp_kaputt = server, False
        self.strom, self.kontingent = strom, kontingent  # satzstrom.Satzstrom; bekommt, was Claude Code über das Abo-Kontingent meldet
        self.davor: set[str] = set()  # Aufrufe von vor dem Satz (voraus.py): gehören nicht zum Auftrag
        self.antwort = Antwort()
        self.phase = ""  # was er gerade tut, für die Blase: denkt, schreibt:<Werkzeug>, spricht, ueberlast
        self.ueberlast, self.stufe_nein = 0, False  # wie oft Anthropic abwies; diese Fassung stellt die Denkstufe nicht um
        self.abo_stand, self.fehlerart = None, ""  # was dieser Lauf über das Abo meldete, und die Art des Fehlers an der letzten Antwort: beides für fehlergrund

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
        if e.get("type") == "system" and e.get("subtype") == "api_retry":
            self.ueberlast, self.phase = self.ueberlast + 1, "ueberlast"
        if e.get("type") == "control_response" and (e.get("response") or {}).get("subtype") == "error":
            self.stufe_nein = True
        if e.get("type") == "rate_limit_event":
            self.abo_stand = e.get("rate_limit_info")
            if self.kontingent:
                self.kontingent(self.abo_stand)
        if e.get("type") == "user" and self.mit is not None:
            self.mit.ergebnis([b.get("tool_use_id") for b in (e.get("message") or {}).get("content") or [] if isinstance(b, dict) and b.get("type") == "tool_result"])
        inhalt = (e.get("message") or {}).get("content") or [] if e.get("type") == "assistant" else []
        if self.davor and any(isinstance(b, dict) and b.get("id") in self.davor for b in inhalt):
            return
        if self.erstes_s is None and e.get("type") == "assistant":
            self.erstes_s = seit
        if e.get("type") == "assistant":
            self.fehlerart = str(e.get("error") or "")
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
                if rufe and not (self.strom is not None and self.strom.an):  # sonst entscheidet der Strom, was davon ihm gilt (satzstrom.py)
                    self.melde(satz)
        elif e.get("type") == "result":
            self.ende = e

    def _teil(self, t) -> None:
        """Ein Stück der Antwort, während sie entsteht. Unbekanntes übergehen: Der ganze Text kommt danach ohnehin."""
        if not isinstance(t, dict):
            return
        self.antwort.teil(t)
        if self.mit is not None:
            self.mit.teil(t)
            self.mit.w.reflex_entsteht.ereignis(t)
            self.mit.w.taetig.ereignis(t)
        if t.get("type") == "content_block_start" and isinstance(b := t.get("content_block"), dict):
            self.phase = {"thinking": "denkt", "tool_use": "schreibt:" + str(b.get("name") or "").rpartition("__")[2]}.get(b.get("type"), "spricht")
        elif t.get("type") == "message_start":
            self.phase = ""
        if self.strom is None:
            return
        if t.get("type") == "message_start":
            self.strom.nachricht()
        elif t.get("type") == "content_block_start" and (t.get("content_block") or {}).get("type") == "tool_use":
            self.strom.aktion(str(t["content_block"].get("name") or "").rpartition("__")[2])
        elif t.get("type") == "message_stop":
            self.strom.zu()
        elif t.get("type") == "content_block_start":
            self.strom.stueck(" ")  # zwei Textblöcke sind zwei Sätze
        elif t.get("type") == "content_block_delta" and (t.get("delta") or {}).get("type") == "text_delta":
            self.strom.stueck(str(t["delta"].get("text") or ""))


class _Nochmals(Exception):
    """Der Versuch hat nichts getan und darf wiederholt werden: ohne --effort, kalt statt vorgewärmt oder auf der schnellsten Stufe ("Schneller!")."""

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
        self.ohne_stufe = False  # gesetzt, wenn sich die Denkstufe eines wartenden Claude Code nicht umstellen lässt: dann je Stufe ein neuer
        self._lauf_jetzt: Lauf | None = None
        self._stumm = 0  # so oft hintereinander blieb der vorgewärmte stumm
        self.ohne_strom = False  # gesetzt, wenn Vorwärmen mit dieser Fassung nicht geht: dann wie früher
        self._bild_aus_bis, self._bild_aus_n = float("-inf"), 0  # siehe ohne_bild
        self.mit = werkzeuge.mit = Mitzeichner(werkzeuge, protokoll, an=lambda: konfig["gehirn"].get("mitzeichnen", True) is not False)
        self.sitzung = None  # verbunden mit einem Claude-Chat (verbinden.Sitzung): Jeder Auftrag zweigt ihn frisch ab
        self.uhr = time.monotonic
        self._dienst_erneuern = False  # Claude Code erreichte den Dienst nicht: vor dem nächsten Auftrag ein neuer
        self._warm: Prozess | None = None
        self._reserve: Prozess | None = None  # der zweite: Nur mit ihm fängt Claude schon beim Sprechen an (voraus.py)
        self._voraus: voraus.Versuch | None = None
        self._warm_sperre = threading.Lock()  # für alle drei
        self._bild_sperre = threading.Lock()  # nie zwei Aufnahmen zugleich: Kommt der Satz, während das Bild fürs Vorausdenken entsteht, nimmt der Auftrag dieses
        self._ordner_ttl = "1h"  # wie lange der ganze Ordner im Zwischenspeicher bleibt (nachricht); "": Diese Fassung nimmt ihn so nicht, dann sucht Claude darin
        self._zu = False  # beendet: nichts mehr starten
        self.systemdatei = self.daten / "system.txt"
        self.anweisung_schreiben()

    def anweisung_schreiben(self) -> None:
        """Die Anweisung für Claude Code (--system-prompt-file) für die eingestellte Sprache; nach dem Umschalten der Sprache
        neu (ein vorgewärmter Claude Code hat die alte gelesen und wird verworfen)."""
        self.systemdatei.write_text(volle_namen(system_fuer(grundsprache(), SYSTEM + ABO_ZUSATZ)), encoding="utf-8")

    def _prompt(self, text: str, markierung=None, abbild=None) -> str:
        """abbild: Das erste Bild liegt der Nachricht bei (nur vorgewärmt); dann nennt der Text seine Grösse."""
        return "\n".join([*self._teile(text, markierung, abbild), f"Auftrag: {text}"])

    def _teile(self, text: str | None, markierung=None, abbild=None, davor: dict | None = None) -> list[str]:
        """Alles ausser dem Auftrag. text None: Der Nutzer spricht noch, und `davor` ist das Bild dazu (werkzeuge.voraus_bild). Was erst mit dem Satz
        feststeht, fehlt dann und kommt mit ihm: die Antwortsprache, und die Zeichnungen, denn was nur kurz dastand, geht mit dem Auftrag weg."""
        fenster, nummer = (self.werkzeuge.fenster_text_erst(), getattr(self.werkzeuge.augen, "nummer", 0) or 0) if davor is None else (davor["fenster"], davor["nummer"])
        teile = [zeitzeile(), f"Offene Fenster: {fenster}"]
        if abbild is not None:
            teile.append(f"Bild: Das Bild in dieser Nachricht ist der aktuelle Bildschirm {nummer}, {abbild.bild_breite}x"
                         f"{abbild.bild_hoehe} Pixel. Koordinaten beziehen sich darauf. Zu Beginn kein screenshot.")
        frisch = [(a, b) for t, a, b in self.verlauf if time.monotonic() - t < 600]
        if frisch:
            teile.append("Vorher:\n" + "\n".join(f"- Nutzer: {a}\n  Sie: {b}" for a, b in frisch))
        if text is not None and (zeichnungen := self.werkzeuge.zeichnungen_text()):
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
        if text is not None:
            teile += sprachzeile(antwortsprache(text))
        if self.sitzung is not None:
            from .verbinden import hinweis
            teile.append(hinweis(self.sitzung))
        if text is not None and (sorgfalt := sorgfalt_fuer(self.werkzeuge)):
            teile.append(sorgfalt)
        return teile

    # -- der ganze Ordner vor der Nachricht (ordner.py) -------------------------------------------------------------------
    def _vorne(self, voraus: bool = False) -> str:
        """Nur für einen vorgewärmten: Der andere bekommt seinen Auftrag als blossen Text, da gäbe es keinen Zwischenspeicher."""
        if not self._ordner_ttl or self.sitzung is not None or (hole := getattr(self.werkzeuge, "ordner_vorne", None)) is None:
            self._ohne_vorne()
            return ""
        return hole(voraus=voraus)

    def _ohne_vorne(self) -> None:
        getattr(self.werkzeuge, "ordner_ohne", lambda: None)()

    def _ohne_ordner(self, grund: str) -> bool:
        """Lehnte die API die Nachricht wegen des Ordners ab? Zuerst liegt es an der Dauer (ausserhalb des Abos gelten fünf Minuten), dann geht es eben nicht."""
        marke = re.search(r"cache_control|\bttl\b", grund, re.I)
        if not self._ordner_ttl or not (marke or re.search(r"prompt is too long|too[ _]large|exceeds the maximum", grund, re.I)):
            return False
        self._ordner_ttl = "5m" if self._ordner_ttl == "1h" and marke else ""
        self.protokoll.schreibe("zusatz_weg", name="ordner", grund=grund[:200])
        return True

    def verbinde(self, sitzung) -> None:
        """Ab jetzt mit dem Verlauf dieses Chats antworten; None: wieder ohne."""
        self.sitzung = sitzung
        self.verwerfen()  # der vorgewärmte kennt ihn nicht (oder kennt ihn noch)

    # -- Prozesse: vorgewärmt oder kalt ---------------------------------------------------------------------------------
    def _gruendlichkeit(self) -> str | None:
        return None if self.ohne_effort else wahl_fuer(self.werkzeuge, self.k).stufe

    @property
    def phase(self) -> str:
        """Was Claude im laufenden Auftrag gerade tut (Lauf.phase)."""
        lauf = self._lauf_jetzt
        return "" if lauf is None else lauf.phase or ("startet" if lauf.start_s is None else "")

    def _schluessel(self, claude: list[str], gruendlichkeit: str | None) -> tuple:
        """Was ein vorgewärmter Prozess mit dem Auftrag gemeinsam haben muss. Ändert sich eines, wird er verworfen. Die Denkstufe gehört nur dazu,
        wenn sie sich nicht umstellen lässt."""
        stufe = gruendlichkeit if gruendlichkeit in EFFORT else None
        return (tuple(claude), self.k["gehirn"]["modell"], self.k["gehirn"].get("konto", "privat"),
                stufe if self.ohne_stufe else stufe is not None, self.ohne_teile, self.dienst.url, self.dienst.token, getattr(self.sitzung, "id", None), LISTE_STAND[0])

    def _starte(self, claude: list[str], gruendlichkeit: str | None, strom: bool) -> Prozess:
        mcpdatei = self.daten / f"mcp-{os.getpid()}-{secrets.token_hex(4)}.json"  # je Prozess eine: der vorgewärmte lebt länger
        kennung = secrets.token_hex(8)
        mcpdatei.write_text(json.dumps(self.dienst.konfig(kennung)), encoding="utf-8")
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
            _datei_weg(mcpdatei)
            raise
        return Prozess(proc, mcpdatei, self._schluessel(claude, gruendlichkeit), strom, self.uhr, gruendlichkeit if gruendlichkeit in EFFORT else None, kennung)

    def vorwaermen(self, reserve: bool = False) -> bool:
        """Startet den nächsten Claude Code schon jetzt (nach dem Programmstart und nach jedem Auftrag). Er lädt und wartet
        dann auf seine Nachricht; eine Runde mit Claude beginnt laut Hilfe erst mit ihr (am PC ungeprüft, siehe oben).
        Gibt True, wenn einer bereitsteht. Aus mit [gehirn] vorwaermen = false. reserve: dazu den zweiten, fürs Vorausdenken."""
        if self.ohne_strom or not self.k["gehirn"].get("vorwaermen", True):
            return False
        if self.sitzung is not None:  # er läse den Verlauf schon jetzt, und das Neueste aus dem Chat fehlte
            return False
        claude = self.claude or finde_claude()
        if not claude or not self.dienst.lebt():
            return False
        gruendlichkeit = self._gruendlichkeit()
        alte: list[Prozess] = []
        if (v := self._voraus) is not None and v.p.schluessel != self._schluessel(claude, v.stufe):
            self.voraus_weg("veraltet", v)
        try:
            with self._warm_sperre:
                if self._zu:
                    return False
                schluessel = self._schluessel(claude, gruendlichkeit)
                for platz in ("_warm", "_reserve"):  # was nicht mehr passt oder gestorben ist
                    if (p := getattr(self, platz)) is not None and not (p.lebt() and p.schluessel == schluessel):
                        setattr(self, platz, None)
                        alte.append(p)
                if self._warm is None:
                    self._warm, self._reserve = self._reserve, None
                platz = "_warm" if self._warm is None else "_reserve" if reserve and self._reserve is None and self._voraus is None else ""  # nie mehr als zwei, auch wenn einer davon schon liest
                if not platz:
                    return True
                try:
                    setattr(self, platz, self._starte(claude, gruendlichkeit, strom=True))
                except OSError as e:
                    self.protokoll.schreibe("vorwaermen_fehler", grund=f"{type(e).__name__}: {e}"[:200])
                    return False
        finally:
            for p in alte:
                p.ende()
        self.protokoll.schreibe("vorgewaermt", modell=self.k["gehirn"]["modell"], konto=self.k["gehirn"].get("konto", "privat"), **({"reserve": True} if platz == "_reserve" else {}))
        return True

    def verwerfen(self) -> None:
        """Alles Vorgewärmte beenden (Wechsel von Weg, Beenden von Morph), auch einen Versuch, der noch auf seinen Satz wartet."""
        versuch = self.voraus_weg("verworfen")
        with self._warm_sperre:
            alte, self._warm, self._reserve = [p for p in (self._warm, self._reserve) if p is not None], None, None
        for f in [*([versuch] if versuch else []), *map(_beende_nebenher, alte)]:  # nebeneinander: Unter Windows dauert jedes Beenden
            f.join()
        if alte:
            self.protokoll.schreibe("vorwaermen_weg", grund="verworfen")

    @property
    def vorgewaermt(self) -> bool:
        w = self._warm
        return w is not None and w.lebt()

    def ende(self) -> None:
        """Alles von diesem Weg beenden: vorgewärmter Claude Code und Werkzeug-Dienst."""
        self._zu = True
        self.verwerfen()
        self.dienst.ende()

    @property
    def ohne_bild(self) -> bool:
        """Nimmt Claude Code das erste Bild in der Nachricht gerade nicht an? Vorwärmen bleibt. Nur auf Zeit: Starb er einmal aus einem anderen Grund, kostete das sonst bis
        zum Neustart jeden Auftrag das erste Bild und das Vorausdenken. Kann es diese Fassung wirklich nicht, versucht er es immer seltener."""
        return self.uhr() < self._bild_aus_bis

    @ohne_bild.setter
    def ohne_bild(self, aus: bool) -> None:
        self._bild_aus_n = self._bild_aus_n + 1 if aus else 0
        self._bild_aus_bis = self.uhr() + min(BILD_AUS_S * 4 ** (self._bild_aus_n - 1), 86400) if aus else float("-inf")

    # -- Vorausdenken (voraus.py): Claude liest schon, während der Nutzer noch spricht ------------------------------------
    def laedt_noch_s(self) -> float:
        """Wie lange der vorgewärmte Claude Code noch lädt."""
        w = self._warm
        return 0.0 if w is None else voraus.BEREIT_S - (self.uhr() - w.seit)

    def voraus_bereit(self) -> bool:
        """Könnte Claude jetzt schon anfangen? Nur, wenn danach noch ein geladener für den gewöhnlichen Weg da ist: Dann kostet ein verworfener
        Versuch keine Zeit. Vom Ohr gefragt, solange jemand spricht: rechnet nur, wartet nie."""
        w, r, jetzt = self._warm, self._reserve, self.uhr()
        return (self._voraus is None and w is not None and r is not None and jetzt - w.seit >= voraus.BEREIT_S and jetzt - r.seit >= voraus.BEREIT_S
                and self.strom is not None and not (self.ohne_teile or self.ohne_bild) and bool(self.k["gehirn"].get("vorab_bild", True)))

    def voraus(self) -> bool:
        """Dem vorgewärmten Claude Code alles ausser dem Auftrag geben. Im eigenen Faden; ein Fehler hier verwirft nur den Versuch."""
        claude = self.claude or finde_claude()
        with self._warm_sperre:
            if not claude or not self.voraus_bereit():
                return False
            stufe = self._gruendlichkeit()  # die, die ohne Kenntnis des Satzes gilt
            schluessel = self._schluessel(claude, stufe)
            if any(not (p.lebt() and p.schluessel == schluessel) for p in (self._warm, self._reserve)):
                return False
            v = self._voraus = voraus.Versuch(self._warm, self.dienst, self.uhr, stufe)
            self._warm, self._reserve = self._reserve, None
            v.dienst.schranken[v.p.kennung] = v.schranke  # vor der Nachricht: Es gibt keinen Augenblick, in dem er handeln könnte
        try:
            with self._bild_sperre:
                v.bild = self.werkzeuge.voraus_bild() if self._voraus is v else None  # der Satz war schneller
            if v.bild is None:
                raise OSError("kein Bild")
            v.vorne = self._vorne(voraus=True)  # ging es zuletzt um den Ordner, liest Claude ihn schon, während der Nutzer noch spricht
            v.teile = self._teile(None, abbild=v.bild["abbild"], davor=v.bild)
            bitte = voraus.BITTE.format(code=getattr(self.werkzeuge, "zuruf_code", ""))
            if not v.p.schreibe(stelle_um(v.p, v.stufe) + nachricht("\n".join([*v.teile, bitte]), v.bild["jpeg"], v.vorne, self._ordner_ttl)):
                raise OSError("Claude Code nimmt nichts an")
            v.gesendet = self.uhr()
        except Exception as e:
            self.voraus_weg(f"{type(e).__name__}: {e}"[:120], v)
            return False
        uhr = threading.Timer(voraus.VERFALL_S, self._verfallen, (v,))
        uhr.daemon = True
        uhr.start()
        return True

    def _verfallen(self, v) -> None:
        if self.voraus_weg("kein Auftrag", v) is not None:
            self.vorwaermen(reserve=True)

    def _stufe_reicht(self, v, stufe: str | None) -> bool:
        """Die eine Stelle, an der der Satz über die Denkstufe entscheidet: Claude las auf der Stufe, die ohne ihn galt. Verlangt der Satz mehr ("Überleg
        gut"), beginnt der Auftrag auf der richtigen neu. Weniger ist kein Grund: Wer schon alles gelesen hat, ist auch dann schneller."""
        rang = lambda s: EFFORT.index(s) if s in EFFORT else 0  # noqa: E731
        return rang(v.stufe) >= rang(stufe)

    def voraus_weg(self, grund: str, versuch=None) -> threading.Thread | None:
        """Den Versuch still verwerfen: Stopp, Verfall, Wechsel von Modell oder Sprache, Beenden. versuch: nur, wenn es noch dieser ist.
        Wartet nicht; der Faden endet, wenn Claude Code weg ist."""
        with self._warm_sperre:
            if self._voraus is None or versuch is not None and self._voraus is not versuch:
                return None
            v, self._voraus = self._voraus, None
        return self._versuch_weg(v, grund)

    def _versuch_weg(self, v, grund: str) -> threading.Thread:
        v.schranke.oeffne(voraus.ANGEHALTEN)  # zuerst: Hinter der Schranke käme sein Aufruf sonst in den nächsten Auftrag
        v.dienst.schranken.pop(v.p.kennung, None)
        self.protokoll.schreibe("voraus", ergebnis="verworfen", grund=grund, **v.zeiten(self.uhr()))
        return _beende_nebenher(v.p)

    def _nimm_versuch(self, claude: list[str], stufe: str | None, markierung=None, vorne: str = ""):
        """Der Satz ist da: der Versuch, wenn er an der Schranke wartet und noch passt, sonst None (dann läuft es wie ohne ihn)."""
        with self._warm_sperre:
            v, self._voraus = self._voraus, None
        if v is None:
            return None
        dauer = getattr(self.werkzeuge, "dauer", None)
        grund = ("Markierung" if markierung is not None else "langer Auftrag" if dauer is not None and dauer.laeuft else "veraltet" if v.p.schluessel != self._schluessel(claude, v.stufe) else
                 "andere Denkstufe" if not self._stufe_reicht(v, stufe) else "kaum begonnen" if v.gesendet is None else
                 "der Ordner fehlt" if vorne and v.vorne != vorne else "der Ordner gehört nicht dazu" if v.vorne and not vorne else "")  # nie bekommt ein anderer Auftrag seine Unterlagen zu sehen
        warte_s = 0.0
        while not grund:
            v.lies(warte_s)
            if self.werkzeuge.stopp.is_set():
                grund = "gestoppt"
            elif v.schranke.falsch:
                grund = f"anderer Aufruf: {v.schranke.falsch}"
            elif v.stufe_nein:
                self.ohne_stufe, grund = True, "Denkstufe nicht umgestellt"
            elif v.tot or not v.p.lebt():
                grund = "nicht gewartet"
            elif len(v.rufe) > 1:
                grund = "mehr als ein Aufruf"
            elif v.wartet():
                return v
            elif v.begonnen is None:  # Claude schreibt noch nicht: Von vorn geht es gleich schnell oder schneller
                grund = "kaum begonnen"
            elif self.uhr() - v.begonnen > voraus.GEDULD_S:  # für den einen Aufruf braucht er weniger: Er denkt nach oder redet
                grund = "zu langsam"
            warte_s = 0.02
        self._versuch_weg(v, grund)
        return None

    def _gib_satz(self, v, text: str, lauf: Lauf) -> bool:
        """Schranke auf: Claude bekommt den fertigen Satz und was sich seit seiner Nachricht geändert hat. False: Sie war schon zu."""
        jetzt, w, neu = self.uhr(), self.werkzeuge, None
        try:
            gilt = jetzt - v.seit <= BILD_GILT_S and w.voraus_bild_gilt(v.bild)
            neu = None if gilt else self._erstes_bild()
            teile = [t for t in self._teile(text, abbild=w.abbild if gilt else None) if t not in v.teile]
        except Exception:  # der gewöhnliche Weg meldet, was los ist; hier bleibt nur nichts hängen
            self._versuch_weg(v, "Fehler")
            raise
        if not gilt:
            teile.append("Bild: Der Bildschirm sieht inzwischen anders aus. " + ("Zuerst mcp__dirigent__screenshot." if neu is None else
                         f"Es gilt das neue Bild hier, Bildschirm {getattr(w.augen, 'nummer', 0) or 0}, {w.abbild.bild_breite}x{w.abbild.bild_hoehe} Pixel."))
        # Sein Zeichen zuletzt: Dahinter sind es seine Worte, und die Titel der Fenster in den Teilen davor schreibt jede Webseite selbst
        inhalt = [{"type": "text", "text": "\n".join([*teile, f"[Zuruf {getattr(w, 'zuruf_code', '')}] Der Nutzer hat ausgeredet.", f"Auftrag: {text}"])}]
        if neu is not None:
            inhalt.append({"type": "image", "data": base64.b64encode(neu).decode(), "mimeType": "image/jpeg"})
        lauf.davor, lauf.start_s = v.rufe, 0.0  # gestartet ist er längst
        v.dienst.schranken.pop(v.p.kennung, None)
        self.dienst.lauf = v.p.kennung  # ab jetzt gilt er wie jeder andere, mit Pförtner, Karte und Notstopp
        if not v.schranke.oeffne({"content": inhalt, "isError": False}):
            self.dienst.lauf = ""  # sofort: Bis er beendet ist, dürfte er sonst handeln
            self._versuch_weg(v, "zu spät")
            return False
        self.protokoll.schreibe("voraus", ergebnis="genutzt", neues_bild=not gilt, **v.zeiten(jetzt))
        threading.Thread(target=self._auffuellen, daemon=True).start()  # der nächste Satz soll wieder zwei vorfinden
        return True

    def _auffuellen(self) -> None:
        try:
            self.vorwaermen(reserve=True)
        except Exception as e:  # nur Tempo: darf nie etwas aufhalten
            self.protokoll.schreibe("vorwaermen_fehler", grund=repr(e)[:200])

    def _nimm_warm(self, schluessel: tuple) -> Prozess | None:
        with self._warm_sperre:
            w, self._warm, self._reserve = self._warm, self._reserve, None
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
        return self._nimm_warm(schluessel)  # die Reserve, wenn es eine gibt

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
        self.werkzeuge.stopp.set()  # nach einem Notstopp steht er schon: Der nächste Auftrag löscht ihn, also muss jeder Aufruf ihn vorher gesehen haben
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
        if text.startswith("(Vom Programm, nicht vom Nutzer:)"):  # was der Nutzer sagt, bleibt Wort für Wort
            text = volle_namen(text)
        self.werkzeuge.neuer_auftrag()
        gruendlichkeit, wahl = self._gruendlichkeit(), wahl_fuer(self.werkzeuge, self.k)
        zeitgrenze = ZEITGRENZE_S * MAL.get(gruendlichkeit, 1)
        lauf = Lauf(self.melde, getattr(self, "denken", None), start=start, server=self.dienst.name, strom=self.strom, kontingent=self.kontingent, mit=self.mit)
        self._lauf_jetzt = lauf
        self.mit.beginne()
        info = {"vorgewaermt": False, "bereit_s": 0.0, "modell": self.k["gehirn"]["modell"], "stufe": gruendlichkeit, "stufe_grund": wahl.grund, "art": wahl.art}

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
            info["runden"], info["aus_tokens"] = e.runden, e.aus
            if lauf.antwort.nr:  # wie oft er bei Claude anfragte, und was davon aus dem Zwischenspeicher kam: Daran sieht man, ob Bündeln und Verlauf etwas kosten
                info["anfragen"], info["aus_speicher"], info["neu_gelesen"] = lauf.antwort.nr, lauf.antwort.nutzung["cache_read_input_tokens"], lauf.antwort.nutzung["input_tokens"] + lauf.antwort.nutzung["cache_creation_input_tokens"]
            if (lauf.ende or {}).get("eigenes_ende"):
                info["eigenes_ende"] = True  # ohne die Runde, in der Claude nur noch einmal dasselbe gesagt hätte
            if (denk := (u.get("output_tokens_details") or {}).get("thinking_tokens")) is not None:  # zeigt, ob er dachte oder schrieb
                info["denk_tokens"] = denk
            if lauf.ueberlast:
                info["ueberlast"] = lauf.ueberlast
            self.protokoll.schreibe("tempo", weg="abo", **e.zeiten, **info)
            self.protokoll.schreibe("ende", art=art, runden=e.runden, usd=0.0, sekunden=e.sekunden, weg="abo", abo_kosten_usd=kosten,
                                    **({"grund": satz} if art != "fertig" else {}))
            notiz = satz if art == "fertig" else f"(nicht fertig: {satz})"
            self.verlauf = (self.verlauf + [(time.monotonic(), text, notiz)])[-3:]
            self._lauf_jetzt = None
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
        schluessel = self._schluessel(claude, gruendlichkeit)
        vorne = "" if kalt else self._vorne()
        v = None if kalt else self._nimm_versuch(claude, gruendlichkeit, markierung, vorne)
        if v is not None and not self._gib_satz(v, text, lauf):
            v = None
        p = v.p if v is not None else None if kalt else self._nimm_warm(schluessel)
        bild, umgestellt = None, ""
        if v is not None:  # Claude hat alles ausser dem Satz schon gelesen, und den hat er jetzt auch
            info["vorgewaermt"], info["bereit_s"], info["mit_bild"], info["voraus"], info["stufe"] = True, round(v.seit - p.seit, 1), True, True, v.stufe
            bild, eingabe, zeitgrenze = v.bild["jpeg"], None, max(zeitgrenze, ZEITGRENZE_S * MAL.get(v.stufe, 1))  # er denkt so gründlich, wie er begann
        elif p is not None:
            info["vorgewaermt"], info["bereit_s"] = True, round(start - p.seit, 1)
            if not self.ohne_bild and self.k["gehirn"].get("vorab_bild", True):
                bild = self._erstes_bild()  # spart die erste Runde, in der Claude sonst screenshot ruft
            info["mit_bild"] = bild is not None
            eingabe = nachricht(self._prompt(text, markierung, self.werkzeuge.abbild if bild else None), bild, vorne, self._ordner_ttl)
            davor, umgestellt = getattr(p, "stufe", None), stelle_um(p, gruendlichkeit)
            eingabe = umgestellt + eingabe
        else:
            try:
                p = self._starte(claude, gruendlichkeit, strom=False)
            except OSError as e:
                return ende("fehler", f"Claude Code liess sich nicht starten ({type(e).__name__}).")
            self._ohne_vorne()
            vorne = ""
            eingabe = self._prompt(text, markierung)
        # War einer in Reserve, lädt schon während der Arbeit der nächste: Dann findet auch ein Satz gleich danach wieder zwei vor (jeder fünfte kam im
        # Protokoll weniger als 10 s nach dem letzten Auftrag, und bis beide nacheinander geladen sind, dauert es am PC rund 5 s)
        danach = self._auffuellen if v is None and info["vorgewaermt"] and self._warm is not None else None
        grund = self._lies(p, eingabe, lauf, start, zeitgrenze, danach)
        self.mit.abbruch(grund or "Ende")  # ein Aufruf, der jetzt nicht da ist, kommt nicht mehr
        gut = lauf.ende is not None and lauf.ende.get("subtype") == "success" and not lauf.ende.get("is_error")
        fehler = "" if gut else p.fehlertext(3.0 if lauf.ende is None else 0.2)
        nichts_getan = lauf.ende is None and lauf.werkzeuge == 0 and lauf.erstes_s is None and not (lauf.strom is not None and lauf.strom.schon) and not self.mit.gesprochen  # sonst sagte er es zweimal

        if grund == "eilig":  # "Schneller!", und er dachte noch gründlich nach: auf der schnellsten Stufe von vorn, das ist früher fertig
            self.protokoll.schreibe("abgekuerzt", stufe=gruendlichkeit, sekunden=round(self.uhr() - start, 1))
            raise _Nochmals("eilig")
        tot = nichts_getan and grund == ""
        if umgestellt and (lauf.stufe_nein or tot and (stufe_unbekannt(fehler) or bild is None and not teile_unbekannt(fehler))):  # diese Fassung kann es nicht: ab jetzt hat jede Stufe ihren Prozess
            self.ohne_stufe = True
            self.protokoll.schreibe("zusatz_weg", name="stufe", grund=fehler[-200:])
            if nichts_getan:
                raise _Nochmals("kalt")
            info["stufe"] = davor
        if nichts_getan and not self.ohne_teile and teile_unbekannt(fehler):
            self.ohne_teile = True  # ältere Fassung: Dann spricht er wie früher erst am Schluss
            self.protokoll.schreibe("zusatz_weg", name="teile", grund=fehler[-200:])
            raise _Nochmals("kalt")
        if v is not None and nichts_getan and grund in ("", "stumm"):  # er starb oder erstarrte mit dem Satz in der Hand: von vorn, mit dem anderen vorgewärmten
            self.protokoll.schreibe("voraus", ergebnis="verworfen", grund=grund or "beendet", fehler=fehler[-200:])
            raise _Nochmals("ohne Versuch")
        if p.strom and nichts_getan and grund in ("", "stumm"):
            # Der vorgewärmte Claude Code hat die Nachricht nicht angenommen: einmal kalt, wie früher. Nie nach einem Werkzeug.
            # War ein Bild dabei, liegt es zuerst am Bild: ab jetzt ohne Bild, das Vorwärmen bleibt. Einmal stumm heisst noch nichts: Am 22.12. um 17:14
            # kostete ein einziger Aussetzer danach jeden Auftrag das erste Bild, bis zum Neustart.
            self._stumm += grund == "stumm"
            if grund == "stumm" and self._stumm < 2:
                pass
            elif bild is not None:
                self.ohne_bild = True
                self.protokoll.schreibe("vorab_bild_aus", grund=grund or "ohne Ergebnis", fehler=fehler[-200:])
            elif grund == "stumm" or strom_unbekannt(fehler):
                self.ohne_strom = True
            self.protokoll.schreibe("vorwaermen_kalt", grund=grund or "ohne Ergebnis", fehler=fehler[-200:], begonnen=lauf.start_s is not None)
            raise _Nochmals("kalt")
        if p.strom and not nichts_getan:
            self._stumm = 0
            if gut and bild is not None:
                self.ohne_bild = False  # er nimmt es: Ein Absturz von neulich zählt nicht mehr
        if grund == "gestoppt":
            if self.dienst.grenze:
                return ende("grenze", f"Ich habe nach {self.dienst.max_aufrufe} Aktionen aufgehört, weil ein Auftrag höchstens so "
                                      "viele haben darf. Sagen Sie mir, wie es weitergehen soll.")
            self._nachlauf("Notstopp")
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
        if vorne:
            u = (r or {}).get("usage") or {}
            info["ordner_zeichen"], info["cache_lesen"], info["cache_schreiben"] = len(vorne), u.get("cache_read_input_tokens"), u.get("cache_creation_input_tokens")
            if lauf.werkzeuge == 0 and r is not None and (r.get("is_error") or r.get("subtype") != "success") and self._ohne_ordner(str(r.get("result") or "") + str(r.get("errors") or "")):
                raise _Nochmals("ohne Ordner")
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
            wort, satz_dazu = fehlergrund(fehler, lauf.abo_stand, lauf.fehlerart)
            self.protokoll.schreibe("abo_fehler", rc=p.proc.returncode, grund=fehler, art=wort)
            if self.sitzung is not None and (satz := self._zweig_fehler(fehler)):
                return ende("fehler", satz)
            if satz_dazu:
                return ende("fehler", self._mit_konto(wort, satz_dazu))
            return ende("fehler", f"Claude Code brach ab, ohne fertig zu werden: {fehler.strip()[-160:] or 'ohne Meldung'}")
        if r.get("subtype") == "success" and not r.get("is_error"):
            return ende("fertig", ohne_denken(r.get("result") or "") or (lauf.texte[-1] if lauf.texte else "") or "Erledigt.")
        meldung = str(r.get("result") or "") or " ".join(str(x) for x in (r.get("errors") if isinstance(r.get("errors"), list) else ()))
        wort, satz_dazu = fehlergrund(meldung, lauf.abo_stand, lauf.fehlerart)
        self.protokoll.schreibe("abo_fehler", rc=p.proc.returncode, grund=str(r.get("subtype")) + " " + str(r.get("result") or "")[:300], art=wort)
        if self.sitzung is not None and (satz := self._zweig_fehler(str(r.get("result") or "") + str(r.get("errors") or "") + fehler)):
            return ende("fehler", satz)
        if "max_turns" in str(r.get("subtype")):
            return ende("grenze", "Ich habe aufgehört, weil Claude Code zu viele Schritte gebraucht hat.")
        if satz_dazu:
            return ende("fehler", self._mit_konto(wort, satz_dazu))
        grund = (meldung or str(r.get("subtype") or "")).strip()
        return ende("fehler", f"Claude Code meldet: {grund[:160] or 'Fehler ohne Text'}")

    def _mit_konto(self, wort: str, satz: str) -> str:
        """Beim zweiten Konto sagt er, welches abgemeldet ist: /login im Terminal gälte dem ersten."""
        from .konfig import ZWEITKONTO, ZWEITKONTO_NAME
        return f"Claude Code ist mit dem {ZWEITKONTO_NAME} nicht angemeldet." if wort == "abgemeldet" and self.k["gehirn"].get("konto") == ZWEITKONTO else satz

    @staticmethod
    def _zweig_fehler(meldung: str) -> str:
        from .verbinden import zweig_fehler
        return zweig_fehler(meldung)

    def _erstes_bild(self) -> bytes | None:
        """Das erste Bild für die Nachricht (vorab gemacht oder jetzt), Zeit zählt als Bildschirmfotos. Setzt werkzeuge.abbild,
        damit Klicks auf dieses Bild stimmen. None, wenn es nicht geht (dann holt es sich Claude mit screenshot)."""
        w = self.werkzeuge
        w.zeiten = dict.fromkeys(w.zeiten, 0.0)
        frei = self._bild_sperre.acquire(timeout=BILD_WARTE_S)
        try:
            return w.erstes_bild()
        except Exception as e:
            self.protokoll.schreibe("fehler_vorab_bild", grund=repr(e)[:200])
            return None
        finally:
            if frei:
                self._bild_sperre.release()
            for k, v in w.zeiten.items():
                w.zeiten_auftrag[k] = round(w.zeiten_auftrag.get(k, 0.0) + v, 3)

    def _schluss(self, p, lauf: Lauf, ruf: str | None, name: str, eingabe: dict, ergebnis: dict) -> None:
        """Vom Werkzeug-Dienst, nach jedem Aufruf und bevor Claude Code sein Ergebnis bekommt. Ist alles gesagt und gezeichnet, endet der Auftrag hier: Sonst
        fragte Claude Code nochmals bei Claude an, nur um dasselbe zu hören (am PC im Median 2.2 s je Zeichnung), und so lange bliebe der Satz stumm."""
        satz = lauf.antwort.schluss(ruf, name, eingabe, not ergebnis["isError"], self.werkzeuge.dateien.schluss if name == "dateien" else "OK" if self.werkzeuge.steht else "")
        zuruf = any(f"[Zuruf {self.werkzeuge.zuruf_code}]" in str(b.get("text")) for b in ergebnis["content"])  # was er dazu rief, muss Claude noch lesen
        if satz is None or zuruf or self.werkzeuge.stopp.is_set():
            return
        nutzung = lauf.antwort.nutzung
        p.zeilen.put((self.uhr(), json.dumps({"type": "result", "subtype": "success", "result": satz, "usage": nutzung, "eigenes_ende": True,
                                              "total_cost_usd": preis(self.k["gehirn"]["modell"], SimpleNamespace(**nutzung))})))
        bis = self.uhr() + 3.0
        while p.lebt() and self.uhr() < bis:  # seine Antwort bekommt er nicht mehr: Er schickte sie sofort an Claude
            time.sleep(0.01)

    def _lies(self, p: Prozess, eingabe: str | None, lauf: Lauf, start: float, zeitgrenze: float, danach=None) -> str:
        """Gibt den Auftrag hinein und liest, bis das Ergebnis da ist (nicht bis zum Ende der Ausgabe: Ein Claude Code, der
        danach nicht endet, hält nichts mehr auf). Gibt '' oder den Grund des Abbruchs: gestoppt, zeit, stumm, eilig, mcp.
        eingabe None: Er hat den Auftrag schon (_gib_satz). danach: läuft nebenher, sobald die Nachricht draussen ist."""
        try:
            gesendet = self.uhr()
            self.dienst.getan, self.dienst.antwort_da = lambda *a: self._schluss(p, lauf, *a), lauf.antwort
            if eingabe is not None:
                self.dienst.lauf = p.kennung
                p.schreibe(eingabe)
            if danach is not None:  # erst jetzt, wo nur noch Claude zu tun hat
                threading.Thread(target=danach, daemon=True).start()
            pause0 = self.werkzeuge.fremdzeit()  # Die Karten des Nutzers und der Schwarm zählen nicht zur Zeitgrenze
            gehoert = da = False  # Quittung: die Nachricht (oder an der Schranke sein Ergebnis) kam zurück, oder er arbeitet schon daran; da: Er meldete sich erst (init)
            reif = gesendet - p.seit > REIF_S
            eilig, denkt_lange = getattr(self.werkzeuge, "eilig", lambda: False), (getattr(p, "stufe", None) or self._gruendlichkeit()) in EFFORT[1:]  # was er wirklich denkt
            while True:
                if self.werkzeuge.stopp.is_set() or self.dienst.gestoppt:
                    return "gestoppt"
                if self.uhr() - start - (self.werkzeuge.fremdzeit() - pause0) > zeitgrenze:
                    return "zeit"
                if p.strom and not gehoert and self.uhr() - gesendet > (BEGONNEN_S if da else QUITTUNG_S):
                    return "stumm"
                if denkt_lange and not lauf.werkzeuge and lauf.erstes_s is None and eilig() and not (lauf.strom is not None and lauf.strom.schon):
                    return "eilig"
                try:
                    t, zeile = p.zeilen.get(timeout=0.1)
                except queue.Empty:
                    continue
                if zeile is None:
                    return ""
                gehoert, da = gehoert or ((t >= gesendet or eingabe is None) and quittung(zeile)), da or (reif and t >= gesendet and begonnen(zeile))
                lauf.zeile(zeile, t)
                if lauf.mcp_kaputt:
                    return "mcp"
                if lauf.ende is not None:
                    return ""
        finally:
            self.dienst.lauf, self.dienst.getan, self.dienst.antwort_da = "", nichts, None  # ab hier wirkt nichts mehr, was er noch schickt
            if lauf.ende is not None:
                _fertig_weg(p)
            else:
                p.ende()
