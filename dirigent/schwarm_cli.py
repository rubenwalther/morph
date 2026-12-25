"""Schwarm über das Abo: jeder Helfer ist ein eigener `claude -p`-Prozess mit eigenem MCP-Endpunkt.

Der Endpunkt (mcp_dienst.McpDienst mit eigener Liste) lauscht nur auf 127.0.0.1, verlangt ein eigenes Zufalls-Token und
lehnt Anfragen mit Origin ab. Er bietet nur die Browser-Werkzeuge dieses einen Helfers an; jeder Aufruf geht durch dieselben
Methoden wie auf dem API-Weg (schwarm.Helfer._w_*), also durch den Pförtner, die Freigabe mit Countdown und den Notstopp.
Claude Code läuft ohne eingebaute Werkzeuge (--tools ""), ohne andere MCP-Server (--strict-mcp-config), nur mit den
Werkzeugen dieses Helfers (--allowedTools), ohne API-Schlüssel in der Umgebung (sonst liefe es über die API statt über das
Abo) und mit dem Konto aus [gehirn] konto (CLAUDE_CONFIG_DIR für das zweite Konto), wie abo.py.

Die Helfer denken mit [schwarm] modell (--model, Vorgabe Haiku). Einen Geld-Deckel gibt es auf dem Abo nicht: Ein Helfer
arbeitet, solange er vorankommt (schwarm.Fortschritt). SCHRITTE_MAX und ZEIT_MAX_S sind nur die Notbremse. Zerlegen und Zusammenfassen laufen auf dem Abo-Weg ebenfalls über `claude -p` (ohne
Werkzeuge, Antwort als Text oder JSON), mit dem Hauptmodell aus [gehirn] modell.
UNTER WINDOWS NOCH NIE GELAUFEN; unter Linux mit einem nachgebauten Claude Code getestet. Jeder Helfer braucht einige Sekunden,
bis Claude Code gestartet ist.
"""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import abo
from .mcp_dienst import McpDienst
from .werkzeuge import FalscheEingabe, Gestoppt

SERVER = "helfer"
# Warum einer endete, ohne selbst zu liefern (schwarm.grenz_satz sagt es dem Nutzer)
GRENZEN = {"runden": "Nach sehr vielen Schritten nicht fertig geworden.", "zeit": "In der vorgesehenen Zeit nicht fertig geworden.", "stelle": "Er kam nicht mehr weiter.", "still": "Claude Code antwortete nicht mehr."}
SCHRITTE_MAX, ZEIT_MAX_S = 150, 1800.0  # Notbremse (bis 24.12.2026 waren es 40 Aufrufe und fünf Minuten); was er sonst braucht, waren im Protokoll höchstens 23 Schritte und 102 s
STILL_S = 240.0  # so lange kein Wort und kein Schritt: Der Prozess hängt
NACHFRIST_S, NACH_SCHLUSS = 120.0, 3  # nach dem Ende hat er noch so lange oder so viele abgelehnte Schritte, um zu liefern
CLI_ZUSATZ = """

Hier über Claude Code
- Ihre Werkzeuge heissen mcp__helfer__<name>: mcp__helfer__oeffne_url, mcp__helfer__lies_seite, mcp__helfer__klick, mcp__helfer__tippe, mcp__helfer__zurueck und mcp__helfer__fertig. Andere gibt es nicht.
- Beenden Sie Ihren Teilauftrag immer mit mcp__helfer__fertig und dem Ergebnis."""


def werkzeugliste(helfer_werkzeuge: list[dict]) -> list[dict]:
    """Die Browser-Werkzeuge eines Helfers im MCP-Format (inputSchema statt input_schema)."""
    return [{"name": w["name"], "description": w["description"], "inputSchema": w["input_schema"]} for w in helfer_werkzeuge]


def befehl(claude: list[str], modell: str, systemdatei: Path, mcpdatei: Path, namen: list[str], gruendlichkeit: str | None) -> list[str]:
    """Aufruf von Claude Code für einen Helfer: keine eingebauten Werkzeuge, nur seine eigenen."""
    erlaubt = ",".join(f"mcp__{SERVER}__{n}" for n in namen)
    return [*claude, "-p", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
            "--mcp-config", str(mcpdatei), "--strict-mcp-config", "--tools", "", "--allowedTools", erlaubt,
            "--permission-mode", "dontAsk", "--system-prompt-file", str(systemdatei), "--model", modell,
            *(["--effort", gruendlichkeit] if gruendlichkeit in abo.EFFORT else [])]  # auch "low": Ohne die Option dächten die Helfer so lange, wie Claude Code es vorgibt


def _laufen_lassen(argv: list[str], eingabe: str, cwd: Path, env: dict, stopp, zeitgrenze: float, zeile=None,
                   abbruch=lambda: "") -> tuple[str, str, str]:
    """Startet einen Prozess, schreibt die Eingabe, liest Zeile für Zeile. Notstopp, Zeitgrenze oder `abbruch()` beenden
    ihn samt Kindern. Gibt (ganze Ausgabe, Fehlertext, Grund des Abbruchs: '', 'gestoppt', 'zeit' oder ein eigener)."""
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", creationflags=0x08000000 if sys.platform == "win32" else 0)
    fehler: list[str] = []
    grund = {"art": ""}
    start = time.monotonic()
    leser = threading.Thread(target=lambda: fehler.append(proc.stderr.read()), daemon=True)
    leser.start()

    def waechter():
        while proc.poll() is None:
            if stopp.is_set():
                grund["art"] = "gestoppt"
            elif time.monotonic() - start > zeitgrenze:
                grund["art"] = "zeit"
            elif (eigen := abbruch()):
                grund["art"] = eigen
            if grund["art"]:
                abo.beende(proc)
                return
            time.sleep(0.05)
    threading.Thread(target=waechter, daemon=True).start()
    aus = []
    try:
        try:
            proc.stdin.write(eingabe)
            proc.stdin.close()
        except OSError:
            pass
        for z in proc.stdout:
            aus.append(z)
            if zeile:
                zeile(z)
        proc.wait()
        leser.join(timeout=3)
    finally:
        abo.beende(proc)
    return "".join(aus), " ".join(fehler), grund["art"]


def cli_frage(claude: list[str], modell: str, system: str, text: str, daten: Path, konto: str, stopp, zeitgrenze: float = 120) -> str:
    """Ein einfacher Aufruf von Claude Code ohne Werkzeuge (Zerlegen, Zusammenfassen). Gibt den Antworttext; wirft
    Gestoppt oder OSError mit einem Satz."""
    daten.mkdir(parents=True, exist_ok=True)
    systemdatei = daten / f"frage-{os.getpid()}-{secrets.token_hex(4)}.txt"  # als Datei wie abo.py: lange Argumente sind unter Windows heikel
    systemdatei.write_text(system, encoding="utf-8")
    argv = [*claude, "-p", "--output-format", "json", "--no-session-persistence", "--strict-mcp-config", "--tools", "",
            "--permission-mode", "dontAsk", "--system-prompt-file", str(systemdatei), "--model", modell, "--effort", "low"]  # Aufteilen und zusammenfassen braucht kein langes Nachdenken: Es dauerte sonst 13 bis 26 s
    try:
        aus, fehler, grund = _laufen_lassen(argv, text, daten, abo.umgebung(konto), stopp, zeitgrenze)
    finally:
        systemdatei.unlink(missing_ok=True)
    if grund == "gestoppt":
        raise Gestoppt("Notstopp")
    if grund == "zeit":
        raise OSError(f"Claude Code antwortete nicht in {zeitgrenze:.0f} Sekunden")
    for e in _ergebnisse(aus):
        if e.get("is_error") or e.get("subtype") != "success":
            raise OSError(f"Claude Code meldet: {str(e.get('result') or e.get('subtype'))[:160]}")
        return str(e.get("result") or "")
    raise OSError(f"Claude Code brach ab: {fehler.strip()[-160:] or 'ohne Meldung'}")


def _ergebnisse(aus: str) -> list[dict]:
    """Einträge vom Typ result aus der Ausgabe von --output-format json: ein Objekt, eine Liste oder Zeile für Zeile
    (die genaue Form ist nur unter Linux mit einer Fassung gesehen, darum alle drei)."""
    kandidaten: list = []
    try:
        ganz = json.loads(aus)
        kandidaten = ganz if isinstance(ganz, list) else [ganz]
    except ValueError:
        for z in aus.strip().splitlines():
            try:
                kandidaten.append(json.loads(z))
            except ValueError:
                continue
    return [e for e in reversed(kandidaten) if isinstance(e, dict) and e.get("type") == "result"]


class CliHelfer:
    """Ein Helfer auf dem Abo: eigener MCP-Endpunkt, eigener claude -p-Prozess. `werkzeug` ist ein schwarm.Helfer, dessen
    _w_-Methoden (mit Pförtner) die Aufrufe ausführen; seine eigene Schleife mit der API läuft hier nicht."""

    def __init__(self, werkzeug, claude: list[str], modell: str, daten: Path, konto: str = "privat", gruendlichkeit: str | None = None,
                 max_schritte: int = SCHRITTE_MAX, zeitgrenze: float = ZEIT_MAX_S, still: float = STILL_S):
        self.w, self.claude, self.modell, self.konto, self.gruendlichkeit = werkzeug, claude, modell, konto, gruendlichkeit
        self.daten, self.max_schritte, self.zeitgrenze = Path(daten), max_schritte, zeitgrenze
        self.fertig: str | None = None
        self.quellen, self.fehlt, self.schritte, self.still = [], "", 0, still
        self.gewarnt, self.schluss, self.danach = "", False, 0  # was die Grenze setzt, sobald er davon weiss; darf er nur noch liefern; so oft versuchte er seither etwas anderes
        self.regung, self.arbeitet = time.monotonic(), False  # wann zuletzt etwas von ihm kam; läuft gerade ein Werkzeug (vielleicht steht eine Karte)?
        werkzeug.max_runden, werkzeug.zeit, werkzeug.stelle = max_schritte + 1, zeitgrenze, True

    def _ausfuehren(self, name: str, argumente: dict) -> tuple[str, bool]:
        self.arbeitet = True
        try:
            return self._ein_schritt(name, argumente)
        finally:
            self.regung, self.arbeitet = time.monotonic(), False

    def _ein_schritt(self, name: str, argumente: dict) -> tuple[str, bool]:
        from .schwarm import NUR_FERTIG, VORHER, geliefert, schluss_satz
        if name == "fertig":
            if not isinstance(argumente.get("ergebnis"), str):
                return "Feld 'ergebnis' (Text) fehlt.", True
            self.fertig, self.quellen, self.fehlt = geliefert(argumente, self.w.fort)
            return "OK. Damit ist Ihr Teilauftrag beendet.", False
        if self.schluss:
            self.danach += 1
            return NUR_FERTIG, True
        text, fehler = self._tu(name, argumente)
        self.schritte += 1
        bleiben, warum = self.w.bleiben(self.schritte)
        self.schluss, self.gewarnt = bleiben <= 0, warum if bleiben <= VORHER else ""
        return text + schluss_satz(bleiben, warum), fehler

    def _abbruch(self) -> str:
        """Muss der Prozess weg, ohne dass er liefert? Steht gerade eine Karte, nie."""
        if self.arbeitet:
            return ""
        if self.fertig is not None:  # geliefert: Was er danach noch sagt, liest niemand, und es kostete jedes Mal eine Runde
            return "fertig" if time.monotonic() - self.regung > 0.3 else ""
        if self.danach >= NACH_SCHLUSS:
            return self.gewarnt
        if time.monotonic() - self.regung > self.still:
            return "still"
        return "zeit" if self.w.gebraucht() > self.zeitgrenze + NACHFRIST_S else ""

    def _tu(self, name: str, argumente: dict) -> tuple[str, bool]:
        try:
            return self.w.fuehre_aus(name, argumente), False
        except Gestoppt:
            raise
        except FalscheEingabe as e:
            return str(e), True
        except Exception as e:  # Fehler des Browsers: Claude soll neu lesen
            from .schwarm import fremd
            return f"Browser: {fremd(e, 300)}. Mit lies_seite neu ansehen.", True

    def lauf(self):
        from .schwarm import HELFER_SYSTEM, HELFER_WERKZEUGE, HelferErgebnis, kurz
        start = time.monotonic()
        w = self.w

        w.start = self.regung = start

        def ende(art: str, text: str, runden: int = 0, grund: str = "", quellen: list | tuple = (), fehlt: str = ""):
            teilweise = False
            if art in ("grenze", "fehler") or not text:
                text, teilweise = w.mit_notizen(text or "Kein Ergebnis.")
            return HelferErgebnis(w.nr, w.teil.titel, art, text, runden, 0.0, round(time.monotonic() - start, 2), grund, fehlt=fehlt, quellen=list(quellen), teilweise=teilweise)  # auf dem Abo gibt es keinen Geld-Deckel (deckel 0)

        try:
            erste = f"Teilauftrag: {w.teil.auftrag}"
            if w.teil.start_url:
                try:
                    erste += "\n\nIch habe die Startseite schon geöffnet:\n" + w._w_oeffne_url(w.teil.start_url)
                except Gestoppt:
                    raise
                except Exception as e:
                    erste += f"\n\nDie Startadresse ging nicht: {kurz(e, 200)}"
        except Gestoppt:
            return ende("gestoppt", "Angehalten.")
        ordner = self.daten / "schwarm"
        ordner.mkdir(parents=True, exist_ok=True)
        dienst = McpDienst(None, w.protokoll, max_aufrufe=self.max_schritte * 2 + 20, liste=werkzeugliste(HELFER_WERKZEUGE),
                           ausfuehren=self._ausfuehren, name=SERVER).start()
        kennung = f"{os.getpid()}-{w.nr}-{secrets.token_hex(4)}"  # je Helfer eine eigene Datei: vier laufen gleichzeitig
        mcpdatei, systemdatei = ordner / f"mcp-{kennung}.json", ordner / f"system-{kennung}.txt"
        try:
            mcpdatei.write_text(json.dumps(dienst.konfig()), encoding="utf-8")
            try:
                os.chmod(mcpdatei, 0o600)
            except OSError:
                pass
            systemdatei.write_text(HELFER_SYSTEM + CLI_ZUSATZ, encoding="utf-8")
            def sagt(satz: str) -> None:
                w.zuletzt = satz
                w.melde("arbeitet", kurz(satz, 60))
            lauf = abo.Lauf(sagt)

            def zeile(z: str) -> None:
                self.regung = time.monotonic()
                lauf.zeile(z)
            w.melde("arbeitet", "startet Claude Code")
            argv = befehl(self.claude, self.modell, systemdatei, mcpdatei, [x["name"] for x in HELFER_WERKZEUGE], self.gruendlichkeit)
            try:
                _aus, fehler, grund = _laufen_lassen(argv, erste, ordner, abo.umgebung(self.konto), w.stopp, float("inf"),
                                                     zeile=zeile, abbruch=lambda: "gestoppt" if dienst.gestoppt else self._abbruch())
            except OSError as e:
                return ende("fehler", f"Claude Code liess sich nicht starten ({type(e).__name__}).")
        finally:
            dienst.ende()
            mcpdatei.unlink(missing_ok=True)
            systemdatei.unlink(missing_ok=True)
        if w.stopp.is_set():
            return ende("gestoppt", "Angehalten.", lauf.werkzeuge)
        if self.fertig is not None:
            return ende("fertig", self.fertig, lauf.werkzeuge, self.gewarnt if self.fehlt else "", self.quellen, self.fehlt)
        if grund in GRENZEN:
            return ende("grenze", GRENZEN[grund], lauf.werkzeuge, grund)
        if dienst.gestoppt:
            return ende("grenze", f"Angehalten: {dienst.gestoppt}.", lauf.werkzeuge, "aktionen" if "Schritte" in dienst.gestoppt else "")
        r = lauf.ende
        if r is None:
            if satz := abo.fehlergrund(fehler, lauf.abo_stand, lauf.fehlerart)[1]:
                return ende("fehler", satz, lauf.werkzeuge)
            return ende("fehler", f"Claude Code brach ab: {fehler.strip()[-160:] or 'ohne Meldung'}", lauf.werkzeuge)
        if r.get("subtype") == "success" and not r.get("is_error"):
            return ende("fertig", str(r.get("result") or "").strip(), lauf.werkzeuge)
        text = str(r.get("result") or r.get("subtype") or "")
        if satz := abo.fehlergrund(text, lauf.abo_stand, lauf.fehlerart)[1]:
            return ende("fehler", satz, lauf.werkzeuge)
        return ende("fehler", f"Claude Code meldet: {text[:160] or 'Fehler ohne Text'}", lauf.werkzeuge)
