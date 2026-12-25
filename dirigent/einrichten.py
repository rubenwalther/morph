"""Einrichten: womit der Dirigent denkt, beim ersten Start und mit `dirigent einrichten` (englisch `setup`); dazu
`dirigent deinstallieren` (englisch `uninstall`).

Frisch-Test 21.12. (zweites Windows-Konto): Ohne Schlüssel endete der Dirigent sofort mit Code 1, und es gab keine Wahl,
ob man mit Claude Code und dem eigenen Konto starten will. Jetzt:
- Konsole (interaktiv): kurze Wahl [1] API-Schlüssel, [2] Claude Code, [3] lokal über Ollama, [q] beenden.
- Ohne Konsole (die App startet den Dirigenten mit einer Pipe): eine Zeile, Rückgabe EXIT_EINRICHTEN (12). Die App kennt
  den Code, startet nicht neu, sondern zeigt dieselbe Wahl als kleinen Dialog (app.py).

Nie werden Anmeldedaten von Claude Code gelesen oder geprüft, nur ob das Programm `claude` da ist (abo.finde_claude).
Die Logik hier ist ohne Windows, Qt und keyring testbar: Eingabe, Tresor und Programmsuche kommen als Funktionen herein.
"""
from __future__ import annotations

import getpass
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import konfig as konfigmodul
from .texte import T

EXIT_EINRICHTEN = 12  # Rückgabewert, wenn die Einrichtung fehlt: die App startet dann nicht neu, sondern fragt
EXIT_GRUND = 13  # er kann hier nicht laufen (Mikrofon gesperrt, als Administrator gestartet): kein Absturz, der Grund steht da
# einrichten api|claude-code|local; die deutschen Werte gehen auch
WEGE = {"api": "api", "claude-code": "abo", "abo": "abo", "local": "lokal", "lokal": "lokal"}
WAHL = {"1": "api", "2": "abo", "3": "lokal"}
DIENST = "dirigent"  # Dienstname im Windows-Tresor (keyring)


# -- Tresor (keyring) und Einstellungen -----------------------------------------------------------------------------------
def tresor_holen(name: str) -> str | None:
    import keyring
    return keyring.get_password(DIENST, name)


def tresor_setzen(name: str, wert: str) -> None:
    import keyring
    keyring.set_password(DIENST, name, wert)


def tresor_loeschen(name: str) -> bool:
    """True, wenn ein Eintrag da war und jetzt weg ist; False, wenn es keinen gab (oder der Tresor nicht lesbar ist)."""
    import keyring
    try:
        keyring.delete_password(DIENST, name)
        return True
    except Exception:  # keyring.errors.PasswordDeleteError: kein Eintrag
        return False


def weg_merken(weg: str, wurzel: Path | None = None) -> None:
    """[gehirn] weg in einstellungen.toml (Kommentare bleiben). OSError, wenn es nicht geht: Dann ist nichts eingerichtet, und niemand soll "fertig" sagen."""
    if not konfigmodul.merke((wurzel or konfigmodul.WURZEL) / "einstellungen.toml", "gehirn", "weg", weg):
        raise OSError("einstellungen.toml liess sich nicht ändern")


def interaktiv() -> bool:
    """Kann man hier etwas fragen? Nur in einer echten Konsole; aus der App (Pipe) oder einem Skript ohne Eingabe nicht."""
    try:
        return bool(sys.stdin) and sys.stdin.isatty()
    except (AttributeError, ValueError, OSError):
        return False


def schluessel_form(wert: str | None) -> str | None:
    """Der Schlüssel ohne Leerzeichen am Rand, oder None, wenn er nicht nach einem Schlüssel aussieht (unter 20 Zeichen, mit
    Leerzeichen darin oder zweimal eingefügt; man sieht ihn beim Einfügen ja nicht). Dieselbe Regel für `schluessel`, den ersten Start und den Dialog der App."""
    wert = (wert or "").strip()
    return wert if len(wert) >= 20 and not any(z.isspace() for z in wert) and wert.count("sk-ant-") <= 1 else None


# -- Antwortet es wirklich? ------------------------------------------------------------------------------------------------
def pruefe_schluessel(wert: str) -> str:
    """Den neuen Schlüssel einmal ausprobieren: die Liste der Modelle, das kostet nichts. "" (gilt), "falsch" (Anthropic lehnt ihn
    ab) oder "ungeprueft" (kein Internet oder Ähnliches: dann wird er trotzdem gespeichert)."""
    try:
        import anthropic
        anthropic.Anthropic(api_key=wert, max_retries=0, timeout=10).models.list(limit=1)
        return ""
    except Exception as e:  # nie der Text des Fehlers: Er könnte den Schlüssel enthalten
        return "falsch" if type(e).__name__ == "AuthenticationError" else "ungeprueft"


def claude_antwortet(befehl: list[str]) -> bool:
    """Startet das gefundene Programm claude? Nur "claude --version": keine Anmeldedaten, keine Anfrage an Claude."""
    try:
        r = subprocess.run([*befehl, "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                           creationflags=0x08000000 if sys.platform == "win32" else 0)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def abgemeldet(werte, satz: str) -> bool:
    """Scheiterte ein Auftrag daran, dass Claude Code nicht angemeldet ist? satz: womit er endete (abo.py, deutsch). Nur so erfährt es das Programm: Anmeldedaten liest es nie, und "claude --version"
    geht auch abgemeldet. Das zweite Konto zählt nicht: Sich im Terminal anzumelden gälte dem ersten."""
    return satz.startswith("Claude Code ist ") and "nicht angemeldet" in satz and _gehirn(werte).get("konto", "privat") != konfigmodul.ZWEITKONTO


def ollama_stand(modell: str, url: str = "http://127.0.0.1:11434") -> str:
    """"" (Ollama läuft und hat das Modell), "modell" (läuft, das Modell fehlt) oder "aus" (antwortet nicht). Nur auf diesem PC."""
    import urllib.request
    try:
        oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with oeffner.open(f"{url}/api/tags", timeout=3) as r:
            namen = [str(m.get("name") or "") for m in json.load(r).get("models") or []]
    except Exception:
        return "aus"
    return "" if any(n == modell or n.removesuffix(":latest") == modell for n in namen) else "modell"


def _gehirn(werte) -> dict:
    roh = werte.werte if isinstance(werte, konfigmodul.Konfig) else (werte or {})
    g = roh.get("gehirn")
    return g if isinstance(g, dict) else {}


def schluessel_name(werte) -> str:
    """Unter welchem Namen der Schlüssel des gewählten Kontos im Tresor liegt."""
    return f"anthropic_{konfigmodul.ZWEITKONTO}" if _gehirn(werte).get("konto", "privat") == konfigmodul.ZWEITKONTO else "anthropic"


def schluessel_da(werte, holen=tresor_holen) -> bool:
    """Liegt der Schlüssel des gewählten Kontos im Tresor? Wie __main__.baue_klient: Fehlt der des zweiten Kontos, zählt der
    private nicht, sonst liefe es still auf dessen Kosten."""
    try:
        return bool(holen(schluessel_name(werte)))
    except Exception:  # Tresor nicht lesbar: wie kein Schlüssel
        return False


def fehlt(werte, holen=tresor_holen, claude=None) -> str | None:
    """Was für den Start fehlt: "api" ([gehirn] weg "api" ohne Schlüssel), "zweit" (dasselbe für das zweite Konto), "abo" (weg
    "abo", das Programm claude ist nicht zu finden) oder None (alles da; weg "lokal" hält den Start nie auf)."""
    weg = _gehirn(werte).get("weg", "api")
    if weg == "lokal":
        return None
    if weg == "abo":
        if claude is None:
            from .abo import finde_claude as claude
        return None if claude() else "abo"
    return None if schluessel_da(werte, holen) else "api" if schluessel_name(werte) == "anthropic" else "zweit"


def grund_text(grund: str) -> str:
    """Der Satz zu `fehlt`, in der eingestellten Sprache."""
    from .texte import sprache
    return T(f"kon.ein.grund_{grund}", name=konfigmodul.zweitkonto_name(sprache()), zweit=f"anthropic_{konfigmodul.ZWEITKONTO}")


# -- Fragen: Konsole oder Dialog der App ------------------------------------------------------------------------------------
class Konsole:
    """Fragen in der Konsole. eingabe/geheim/ausgabe lassen sich für Tests ersetzen."""

    def __init__(self, eingabe=input, geheim=getpass.getpass, ausgabe=print):
        self._eingabe, self._geheim, self._ausgabe = eingabe, geheim, ausgabe

    def sage(self, text: str) -> None:
        self._ausgabe(text)

    def frage(self, text: str) -> str | None:
        try:
            return self._eingabe(text)
        except (EOFError, KeyboardInterrupt):
            return None

    def waehle(self, frage: str, optionen: list[str]) -> str | None:
        """'1', '2', '3' oder None (q, Ende der Eingabe, Strg+C, fünfmal Unsinn)."""
        self.sage(frage)
        for o in [*optionen, T("kon.ein.q")]:
            self.sage("  " + o)
        for _ in range(5):
            wahl = self.frage(T("kon.ein.eingabe"))
            if wahl is None:
                return None
            wahl = wahl.strip().lower()
            if wahl in WAHL:
                return wahl
            if wahl in ("q", "quit", "exit", "beenden", "ende"):
                return None
            self.sage(T("kon.ein.nochmals"))
        return None

    def geheim(self, text: str) -> str | None:
        try:
            return self._geheim(text)
        except (EOFError, KeyboardInterrupt):
            return None


# -- Die drei Wege ------------------------------------------------------------------------------------------------------
def api_einrichten(ui, setzen=tresor_setzen, merken=weg_merken, name: str = "anthropic", erster: str | None = None) -> bool:
    """Schlüssel verdeckt abfragen (bis zu dreimal), ausprobieren, in den Tresor legen, weg = "api". Lehnt Anthropic ihn ab, wird
    nichts gespeichert und nochmals gefragt. Der Schlüssel erscheint nie in einer Meldung, auch nicht in einer Fehlermeldung (nur
    der Name des Fehlers). name: für das zweite Konto anthropic_<Wert>; erster: schon eingegeben."""
    wert, stand = None, ""
    for _ in range(3):
        roh, erster = (erster, None) if erster else (ui.geheim(T("kon.schluessel_eingeben", name=name)), None)
        if roh is None or not roh.strip():
            return False
        wert = schluessel_form(roh)
        if not wert:
            ui.sage(T("kon.kein_schluessel_form"))
            continue
        stand = pruefe_schluessel(wert)
        if stand != "falsch":
            break
        wert = None
        ui.sage(T("kon.ein.schluessel_falsch"))
    if not wert:
        return False
    try:
        setzen(name, wert)
    except Exception as e:
        ui.sage(T("kon.ein.tresor_fehler", fehler=type(e).__name__))
        return False
    merken("api")
    ui.sage(T("kon.ein.api_fertig", name=name) + (T("kon.ein.api_ungeprueft") if stand == "ungeprueft" else ""))
    return True


def abo_einrichten(ui, claude=None, merken=weg_merken) -> bool:
    """Nur nachsehen, ob das Programm claude da ist und startet; sonst Anleitung, nichts geändert (sonst gälte es für immer als
    eingerichtet). Mit: weg = "abo". Anmeldedaten von Claude Code werden nie gelesen; ob man angemeldet ist, sagt erst der erste
    Auftrag."""
    if claude is None:
        from .abo import finde_claude as claude
    gefunden = claude()
    if not gefunden:
        ui.sage(T("kon.ein.claude_fehlt"))
        return False
    if not claude_antwortet(gefunden):
        ui.sage(T("kon.ein.claude_stumm"))
        return False
    merken("abo")
    ui.sage(T("kon.ein.abo_fertig"))
    return True


def lokal_einrichten(ui, merken=weg_merken, modell: str = "qwen2.5vl:3b") -> bool:
    """Erst umstellen, wenn Ollama antwortet und das Modell hat; sonst Anleitung, nichts geändert."""
    modell = modell or "qwen2.5vl:3b"
    if (stand := ollama_stand(modell)):
        ui.sage(T(f"kon.ein.ollama_{stand}", modell=modell))
        return False
    merken("lokal")
    ui.sage(T("kon.ein.lokal_fertig", modell=modell))
    return True


def ablauf(ui, grund: str | None, setzen=tresor_setzen, claude=None, merken=weg_merken, modell: str = "qwen2.5vl:3b",
           name: str = "anthropic") -> str | None:
    """Die Wahl beim ersten Start, in der Konsole und im Dialog der App gleich. Klappt eine Wahl nicht (Claude Code fehlt, Ollama
    antwortet nicht, Schlüssel falsch), steht der Grund da und die Wahl kommt nochmals. Gibt den Weg, mit dem es jetzt
    weitergeht ("api", "abo", "lokal"), oder None: nichts eingerichtet, nicht starten."""
    if grund in ("api", "abo", "zweit"):
        ui.sage(grund_text(grund))
    if claude is None:
        from .abo import finde_claude as claude
    for _ in range(5):
        wahl = ui.waehle(f"{T('kon.ein.frage')}\n{T('kon.ein.bilder')}", [T("kon.ein.1"), T("kon.ein.2") + (T("kon.ein.2_da") if claude() else ""), T("kon.ein.3")])
        weg = WAHL.get(wahl or "")
        if weg is None:
            break
        if (api_einrichten(ui, setzen, merken, name) if weg == "api" else abo_einrichten(ui, claude, merken) if weg == "abo" else
                lokal_einrichten(ui, merken, modell)):
            return weg
    ui.sage(T("kon.ein.abgebrochen"))
    return None


def befehl(name: str, ui, werte, frage_erlaubt: bool, holen=tresor_holen, setzen=tresor_setzen, claude=None,
           merken=weg_merken) -> int:
    """`dirigent einrichten api|claude-code|local` (englisch `setup`), auch aus install.ps1. 0: eingerichtet, 1: nicht."""
    weg = WEGE.get(name)
    modell = str(_gehirn(werte).get("lokal_modell") or "qwen2.5vl:3b")
    if weg == "api":
        name_t = schluessel_name(werte)
        if schluessel_da(werte, holen):
            if frage_erlaubt:  # einen falschen oder alten Schlüssel kann man hier ersetzen
                if pruefe_schluessel(holen(name_t)) == "falsch":
                    ui.sage(T("kon.ein.schluessel_falsch"))
                    return 0 if api_einrichten(ui, setzen, merken, name_t) else 1
                neu = ui.geheim(T("kon.ein.api_neu", name=name_t))
                if neu and neu.strip():
                    return 0 if api_einrichten(ui, setzen, merken, name_t, erster=neu) else 1
            merken("api")
            ui.sage(T("kon.ein.api_da"))
            return 0
        if not frage_erlaubt:
            ui.sage(T("kon.ein.api_ohne_konsole"))
            return 1
        return 0 if api_einrichten(ui, setzen, merken, name_t) else 1
    if weg == "abo":
        return 0 if abo_einrichten(ui, claude, merken) else 1
    if weg == "lokal":
        return 0 if lokal_einrichten(ui, merken, modell) else 1
    return 2


# -- Deinstallieren -------------------------------------------------------------------------------------------------------
VERKNUEPFUNGEN = ("Desktop", "Programs", "Startup")  # wie app.verknuepfungen_anlegen und "Mit Windows starten"


def entfernen(ui, ja: bool, frage_erlaubt: bool, namen, loeschen=tresor_loeschen, verknuepfung_weg=None, daten: Path | None = None,
              ordner: Path | None = None) -> int:
    """Verknüpfungen, Schlüssel im Tresor und den Datenordner entfernen, nach einer Rückfrage (oder mit --ja). Den Programmordner
    kann der laufende Prozess nicht löschen: dafür zeigt es am Ende den Befehl. Entfernt wird der Datenordner nur, wenn er
    "Dirigent" heisst (konfig.datenordner), nie etwas anderes.
    verknuepfung_weg: (Windows-Ordner) -> True (entfernt), False (war nicht da); None: keine Verknüpfungen (nicht Windows)."""
    from .app import ps_text
    daten = daten or konfigmodul.datenordner()
    ordner = ordner or konfigmodul.WURZEL
    namen = list(namen)
    ui.sage(T("kon.u.plan", namen=", ".join(namen), daten=daten, ordner=ordner))
    ui.sage(T("kon.u.app_zu"))
    if not ja:
        antwort = ui.frage(T("kon.u.frage")) if frage_erlaubt else None
        if (antwort or "").strip().lower() not in ("j", "ja", "y", "yes"):
            ui.sage(T("kon.u.nichts"))
            return 1
    code = 0
    if verknuepfung_weg is not None:
        for wo in VERKNUEPFUNGEN:
            try:
                ergebnis = T("kon.u.entfernt") if verknuepfung_weg(wo) else T("kon.u.war_nicht_da")
            except Exception as e:
                ergebnis, code = f"{type(e).__name__}: {str(e)[:120]}", 1
            ui.sage(T("kon.u.verknuepfung", ordner=wo, ergebnis=ergebnis))
    weg = [n for n in namen if loeschen(n)]
    ui.sage(T("kon.u.schluessel", namen=", ".join(weg)) if weg else T("kon.u.keine_schluessel"))
    if daten.name == "Dirigent" and daten.is_dir() and not daten.is_symlink():
        fehler = []
        shutil.rmtree(daten, onexc=lambda f, p, e: fehler.append(type(e).__name__))  # was offen ist (App läuft), bleibt
        if fehler or daten.exists():
            ui.sage(T("kon.u.daten_fehler", fehler=", ".join(sorted(set(fehler)))[:120] or "?", pfad=daten))
            code = 1
        else:
            ui.sage(T("kon.u.daten", pfad=daten))
    ui.sage(T("kon.u.zum_schluss"))
    ui.sage(f"  cd $HOME; Remove-Item -LiteralPath {ps_text(str(ordner))} -Recurse -Force")
    ui.sage(T("kon.u.geteilt"))
    ui.sage('  Remove-Item -Recurse -Force "$env:LOCALAPPDATA\\ms-playwright"')
    ui.sage('  Remove-Item -Recurse -Force "$HOME\\.cache\\huggingface"')
    return code
