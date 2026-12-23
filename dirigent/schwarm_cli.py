"""Schwarm über das Abo: jeder Helfer ist ein eigener `claude -p`-Prozess mit eigenem MCP-Endpunkt.

Der Endpunkt (mcp_dienst.McpDienst mit eigener Liste) lauscht nur auf 127.0.0.1, verlangt ein eigenes Zufalls-Token und
lehnt Anfragen mit Origin ab. Er bietet nur die Browser-Werkzeuge dieses einen Helfers an; jeder Aufruf geht durch dieselben
Methoden wie auf dem API-Weg (schwarm.Helfer._w_*), also durch den Pförtner, die Freigabe mit Countdown und den Notstopp.
Claude Code läuft ohne eingebaute Werkzeuge (--tools ""), ohne andere MCP-Server (--strict-mcp-config), nur mit den
Werkzeugen dieses Helfers (--allowedTools), ohne API-Schlüssel in der Umgebung (sonst liefe es über die API statt über das
Abo) und mit dem Konto aus [gehirn] konto (CLAUDE_CONFIG_DIR für das zweite Konto), wie abo.py.

Die Helfer denken mit [schwarm] modell (--model, Vorgabe Haiku). Einen Geld-Deckel gibt es auf dem Abo nicht, nur Zeit
(ZEITGRENZE_S) und Werkzeugaufrufe. Zerlegen und Zusammenfassen laufen auf dem Abo-Weg ebenfalls über `claude -p` (ohne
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
ZEITGRENZE_S = 300  # ein Helfer auf dem Abo höchstens fünf Minuten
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
            "--permission-mode", "dontAsk", "--system-prompt-file", str(systemdatei), "--model", modell]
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
                 max_schritte: int = 20, zeitgrenze: float = ZEITGRENZE_S):
        self.w, self.claude, self.modell, self.konto, self.gruendlichkeit = werkzeug, claude, modell, konto, gruendlichkeit
        self.daten, self.max_schritte, self.zeitgrenze = Path(daten), max_schritte, zeitgrenze
        self.fertig: str | None = None

    def _ausfuehren(self, name: str, argumente: dict) -> tuple[str, bool]:
        if name == "fertig":
            text = argumente.get("ergebnis")
            if not isinstance(text, str):
                return "Feld 'ergebnis' (Text) fehlt.", True
            self.fertig = text.strip()[:4000]
            return "OK. Damit ist Ihr Teilauftrag beendet; antworten Sie nur noch kurz.", False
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

        def ende(art: str, text: str, runden: int = 0, grund: str = ""):
            # Auf dem Abo gibt es keinen Geld-Deckel (deckel 0), nur Zeit und Werkzeugaufrufe
            return HelferErgebnis(w.nr, w.teil.titel, art, text, runden, 0.0, round(time.monotonic() - start, 2), grund)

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
        dienst = McpDienst(None, w.protokoll, max_aufrufe=self.max_schritte * 2, liste=werkzeugliste(HELFER_WERKZEUGE),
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
            lauf = abo.Lauf(lambda satz: w.melde("arbeitet", kurz(satz, 60)))
            w.melde("arbeitet", "startet Claude Code")
            argv = befehl(self.claude, self.modell, systemdatei, mcpdatei, [x["name"] for x in HELFER_WERKZEUGE], self.gruendlichkeit)
            try:
                _aus, fehler, grund = _laufen_lassen(argv, erste, ordner, abo.umgebung(self.konto), w.stopp, self.zeitgrenze,
                                                     zeile=lauf.zeile, abbruch=lambda: "gestoppt" if dienst.gestoppt else "")
            except OSError as e:
                return ende("fehler", f"Claude Code liess sich nicht starten ({type(e).__name__}).")
        finally:
            dienst.ende()
            mcpdatei.unlink(missing_ok=True)
            systemdatei.unlink(missing_ok=True)
        if w.stopp.is_set():
            return ende("gestoppt", "Angehalten.", lauf.werkzeuge)
        if self.fertig is not None:
            return ende("fertig", self.fertig or "Erledigt.", lauf.werkzeuge)
        if grund == "zeit":
            return ende("grenze", f"Nach {self.zeitgrenze:.0f} Sekunden nicht fertig geworden.", lauf.werkzeuge, "zeit")
        if dienst.gestoppt:
            return ende("grenze", f"Angehalten: {dienst.gestoppt}.", lauf.werkzeuge, "aktionen" if "Schritte" in dienst.gestoppt else "")
        r = lauf.ende
        if r is None:
            if any(x in fehler.lower() for x in ("login", "log in", "not logged", "authenticat", "api key")):
                return ende("fehler", "Claude Code ist nicht angemeldet. Im Terminal claude starten und /login wählen.")
            return ende("fehler", f"Claude Code brach ab: {fehler.strip()[-160:] or 'ohne Meldung'}", lauf.werkzeuge)
        if r.get("subtype") == "success" and not r.get("is_error"):
            return ende("fertig", str(r.get("result") or "").strip() or "Kein Ergebnis.", lauf.werkzeuge)
        text = str(r.get("result") or r.get("subtype") or "")
        if any(x in text.lower() for x in ("limit", "usage")):
            return ende("fehler", "Das Abo-Kontingent ist gerade aufgebraucht.", lauf.werkzeuge)
        return ende("fehler", f"Claude Code meldet: {text[:160] or 'Fehler ohne Text'}", lauf.werkzeuge)
