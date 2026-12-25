"""Morph als Windows-App: Symbol in der Taskleiste, ein Menü und ein Fenster (appfenster.py) statt PowerShell.

Die App startet den eigentlichen Morph (`python -m dirigent start`) als Kindprozess ohne Konsolenfenster, reicht
Menübefehle als Textzeilen an seine Standardeingabe weiter (wie im Morph-Fenster getippt) und zeigt seine Ausgaben im
Fenster unter Protokoll. Das Fenster lädt erst, wenn man es braucht oder wenn er bereit ist: Der Start wartet nie darauf.
Geht es nicht auf (Qt WebEngine fehlt oder stürzt ab), steht alles Nötige im Menü.

  uv run python -m dirigent.app                 App starten
  uv run python -m dirigent.app verknuepfung    Verknüpfung auf dem Desktop und im Startmenü anlegen

Am PC unter Windows gelaufen (Stand 21.12.2026); geschrieben unter Linux. Die reine Logik oben ist ohne Qt testbar.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

from . import appfenster, einstellungen, leitung, namen
from . import konfig as konfigmodul
from .einrichten import EXIT_EINRICHTEN, EXIT_GRUND
from .texte import TEXTE, T, uebersetze
from .texte import setze as texte_setzen

CREATE_NO_WINDOW = 0x08000000
NAME = "Morph"
LEBT_MS = 8000  # lief das Fenster so lange, nimmt es die App nicht mit
NACHFOLGER = "nachfolger"  # so startet eine neue Fassung ihre App neben der alten (wechsle)
WECHSEL_S, GEHT_S = 45.0, 15.0  # so lange darf die neue App brauchen, bis sie sich meldet; so lange wartet sie danach, bis die alte zu ist
KENNT_MS = 4000  # hat sich das Hauptprogramm so lange nach "Bereit" nicht gemeldet, kennt es die Nachrichten des Fensters nicht
FRUEHER: tuple[str, ...] = ("Dirigent",)  # so hiessen die eigenen Verknüpfungen früher: Die neuen treten an ihre Stelle, nie daneben

# -- Menübefehle: genau die Sätze, die die Weiche als feste Befehle versteht, aus der Liste aller Einstellungen --------------------
UNTERMENUES = einstellungen.menue()
MODELLE, WEGE, KONTEN, ZUHOEREN, VIDEO, AUSSEHEN, SCHIRME, KARTEN, ZAHLWOERTER, PERSISTENT = (eintraege for _, eintraege in UNTERMENUES)
NOTSTOPP = "stopp"
BEENDEN = "Morph beenden"  # so beendet er sich sauber (Claude-Prozesse, Helfer, Bühne), statt hart abgeschossen zu werden
PRUEF_DICH = "Prüf dich"  # der Selbsttest (selbsttest.py)
EXIT_SELBST, EXIT_ALLES = 10, 11  # wie dirigent.__main__: "Morph beenden" und "Alles beenden"
EXIT_NEU = 14  # "Starte dich neu"
# EXIT_EINRICHTEN (12, einrichten.py): Schlüssel oder Claude Code fehlen; die App fragt mit einem Dialog statt neu zu starten

# -- Zustand aus den Ausgaben von Morph ----------------------------------------------------------------------------
FARBEN = {"ruht": "#3FE3CC", "hoert": "#4DA3FF", "denkt": "#4DA3FF", "karte": "#FFB23F", "fehler": "#FF4B5C",
          "gestoppt": "#FF4B5C", "aus": "#6B7480"}
# Die Konsole von Morph folgt [ohr] sprache: Zeilen und Kennwörter kommen deutsch oder englisch (texte, "kon.")
FEHLER = re.compile(r"Traceback|^\s*Fehler\b|^Fehler:|Error\b|Exception\b|^\s*!\s|^Einstellungen:|^Settings:|nicht bestanden"
                    r"|^Step \S+ failed", re.I)
BEREIT = ("Bereit.", "Ready.")


def klasse(zeile: str) -> str:
    """'fehler', 'hinweis' oder 'normal', für die Farbe im Protokoll."""
    z = zeile.rstrip()
    if re.match(r"\s*\[(fehler|grenze|abgelehnt|gestoppt|error|limit|refused|stopped)\b", z) or FEHLER.search(z):
        return "fehler"
    if z.lstrip().startswith(("·", ">", "---", "(getippt)")):
        return "hinweis"
    return "normal"


def zustand(zeile: str) -> str | None:
    """Welcher Zustand aus einer Ausgabezeile folgt, oder None, wenn sie nichts ändert."""
    z = zeile.strip()
    if z.startswith(BEREIT):
        return "ruht"
    if z.startswith(">"):
        return "denkt"
    if m := re.match(r"\[(\w+)", z):
        return {"fertig": "ruht", "fest": "ruht", "gestoppt": "gestoppt", "done": "ruht", "command": "ruht",
                "stopped": "gestoppt"}.get(m[1], "fehler")
    if z.startswith(("? Karte", "? Card")) or ("art=fragen" in z and "pfoertner" in z):  # eine Karte ist offen
        return "karte"
    if "freigabe_antwort" in z:
        return "denkt"
    if z.startswith(("Traceback", "Fehler:", "Error:")):
        return "fehler"
    return None


# -- Kindprozess und Befehle ----------------------------------------------------------------------------------------------
def beendet_wie(code) -> str | None:
    """Hat sich Morph auf Befehl des Nutzers beendet? 'dirigent' (App bleibt), 'alles' (App geht auch zu), 'einrichten'
    (Schlüssel oder Claude Code fehlen), 'grund' (kann hier nicht laufen: Mikrofon gesperrt, Administrator; kein Neustart, der
    Grund steht im Protokoll), 'neu' ("Starte dich neu"), 'fassung' (zuerst eine neue Fassung) oder None (Absturz oder anderes Ende: dann gilt wie bisher der Neustart)."""
    return {EXIT_SELBST: "dirigent", EXIT_ALLES: "alles", EXIT_EINRICHTEN: "einrichten", EXIT_GRUND: "grund", EXIT_NEU: "neu"}.get(code)


def nach_ende(code, gewollt_aus: bool, neustarts: int, einrichtungen: int = 0) -> str:
    """Was die App tut, wenn Morph endet: 'app_zu' ("Alles beenden"), 'aus' (gewollt, kein Neustart), 'einrichten'
    (Code 12: Dialog zeigen, nie neu starten; nach zwei Dialogen ohne "Bereit" nur noch 'aus'), 'neustart' (Absturz, einmal
    von selbst), 'fehler' (Absturz, schon einmal neu gestartet), 'neu' oder 'fassung' (der Nutzer hat es gesagt)."""
    wie = beendet_wie(code)
    if wie in ("neu", "fassung") and not gewollt_aus:
        return wie
    if wie == "alles":
        return "app_zu"
    if wie == "einrichten":
        return "einrichten" if einrichtungen < 2 else "aus"
    if gewollt_aus or wie is not None:
        return "aus"
    return "neustart" if neustarts < 1 else "fehler"


class DialogFragen:
    """Die Fragen von einrichten.ablauf als Dialoge der App (Qt). Jede Qt-Funktion kommt herein, damit sich der Ablauf ohne
    PySide6 prüfen lässt: waehlen(titel, frage, optionen) -> (text, ok), geheim(titel, frage) -> (text, ok) mit verdecktem Text,
    melden(titel, text). Meldungen gehen zusätzlich ins Protokoll (schreibe) und am Ende gesammelt in einen Hinweis."""

    def __init__(self, waehlen, geheim, melden, schreibe=None):
        self._waehlen, self._geheim, self._melden, self._schreibe = waehlen, geheim, melden, schreibe or (lambda t: None)
        self.meldungen: list[str] = []

    def sage(self, text: str) -> None:
        self.meldungen.append(text)
        self._schreibe(text)

    def waehle(self, frage: str, optionen: list[str]) -> str | None:
        kopf = "\n".join([*self.meldungen, frage]) if self.meldungen else frage
        self.meldungen = []
        text, ok = self._waehlen(T("kon.ein.titel"), kopf, list(optionen))
        if not ok or text not in optionen:
            return None
        return str(optionen.index(text) + 1)

    def geheim(self, frage: str) -> str | None:
        kopf = "\n\n".join([*self.meldungen, frage])  # "Das sieht nicht nach einem Schlüssel aus" gleich hier, nicht erst am Schluss
        self.meldungen = []
        text, ok = self._geheim(T("kon.ein.titel"), kopf)
        return text if ok else None

    def frage(self, text: str) -> str | None:  # wird im Dialog nicht gebraucht
        return None

    def zeige(self) -> None:
        """Was sich angesammelt hat (Anleitung, Bestätigung), in einem Hinweis."""
        if self.meldungen:
            self._melden(T("kon.ein.titel"), "\n\n".join(self.meldungen))
            self.meldungen = []


def vorauswahl(optionen: list[str]) -> int:
    """Welche Zeile schon gewählt ist: Claude Code, wenn es auf diesem PC liegt, sonst die erste."""
    return next((i for i, o in enumerate(optionen) if o.endswith(T("kon.ein.2_da"))), 0)


def einrichten_dialog(fragen: DialogFragen, werte: dict, holen=None, setzen=None, claude=None) -> str | None:
    """Der Dialog der App nach Code 12: dieselbe Wahl wie in der Konsole (einrichten.ablauf). Gibt den Weg, mit dem die App
    Morph jetzt startet, oder None (nichts eingerichtet: aus bleiben)."""
    from . import einrichten
    grund = einrichten.fehlt(werte, holen or einrichten.tresor_holen, claude)  # None (aus dem Menü, alles da): ohne Grund
    g = werte.get("gehirn")
    modell = str((g if isinstance(g, dict) else {}).get("lokal_modell") or "qwen2.5vl:3b")
    weg = einrichten.ablauf(fragen, grund, setzen=setzen or einrichten.tresor_setzen, claude=claude, modell=modell,
                            name=einrichten.schluessel_name(werte))
    fragen.zeige()
    return weg


def weg_einrichten(fragen: DialogFragen, weg: str, werte: dict, merken=None, setzen=None, claude=None) -> bool:
    """Ein einzelner Weg: der Schlüssel, Claude Code oder Ollama, mit denselben Fragen wie beim ersten Start. merken: was mit dem Weg geschieht, sonst steht er in der Datei."""
    from . import einrichten
    merken = merken or einrichten.weg_merken
    if weg == "api":
        return einrichten.api_einrichten(fragen, setzen or einrichten.tresor_setzen, merken, einrichten.schluessel_name(werte))
    if weg == "abo":
        return einrichten.abo_einrichten(fragen, claude, merken)
    return einrichten.lokal_einrichten(fragen, merken, str(_teil(werte, "gehirn").get("lokal_modell") or ""))


def kind_befehl(debug: bool, python: str = sys.executable) -> list[str]:
    return [python, "-m", "dirigent", "start"] + (["--debug"] if debug else [])


def kind_umgebung(basis: dict | None = None) -> dict:
    """UTF-8 und ungepufferte Ausgabe, damit jede Zeile sofort und mit Umlauten ankommt."""
    env = dict(os.environ if basis is None else basis)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    return env


def menue_bei_der_maus(menue, ort, nach_vorn=None) -> None:
    """Das Menü, ohne dass gerade ein Fenster der App vorn ist. Zuerst holt es sich den Vordergrund, wie Qt es beim Symbol in der Taskleiste selbst tut: Ein Menü im Hintergrund
    erfährt von Windows nichts über einen Klick daneben und bekommt auch kein Escape, es bliebe also offen. Lehnt Windows ab, geht es trotzdem auf."""
    if nach_vorn is None and sys.platform == "win32":
        from .windows import nach_vorn
    if nach_vorn is not None:
        try:
            nach_vorn(int(menue.winId()))
        except OSError:
            pass
    menue.popup(ort)


# Was die App beim Start lädt und dann behält. Die Sätze (texte.py) fehlen hier mit Absicht: Sie ändern sich mit jeder Fassung, und veraltet ist dann nur ein Wortlaut
IM_SPEICHER = ("app.py", "appfenster.py", "fensterfarbe.py", "leitung.py", "einstellungen.py", "konfig.py", "namen.py", "einrichten.py")


def fassung() -> str:
    """Woran man erkennt, ob die laufende App noch die ist, die jetzt im Ordner liegt: Eine neue Fassung startet nur Morph neu, nie die App selbst. Die Seite gehört dazu:
    Sie kommt bei jedem Laden frisch von der Platte und redete sonst mit einer App, die sie nicht kennt."""
    ordner, summe = Path(__file__).parent, hashlib.sha256()
    try:
        for datei in [*(ordner / n for n in IM_SPEICHER), *sorted(p for p in (ordner / "web" / "app").iterdir() if p.is_file())]:
            summe.update(datei.read_bytes())
        return summe.hexdigest()[:16]
    except OSError:
        return ""


# -- Eine neue Fassung tauscht auch die App aus -----------------------------------------------------------------------------
# Früher startete danach nur das Hauptprogramm neu, und der Nutzer musste die App von Hand ganz beenden und neu öffnen (24.12.2026). Jetzt merkt das neue Hauptprogramm gleich beim Start, dass die
# App noch die alte ist, und startet die neue daneben. Erst wenn die sich meldet (sie schreibt einen Zettel), nimmt es den Zettel weg und endet mit "Alles beenden": Das versteht auch
# jede alte App und geht zu. Ist sie zu, übernimmt die neue. Kommt die neue nicht hoch, bleibt alles, wie es war. NOCH NIE UNTER WINDOWS GELAUFEN.
def muss_wechseln(umgebung, hier: str) -> bool:
    """Läuft in der Taskleiste eine App, die nicht zu diesem Ordner passt? hier: fassung(). DIRIGENT_APP_FUER: Für genau diesen Stand ist schon gewechselt worden, dann nie nochmals."""
    return bool(hier) and umgebung.get("DIRIGENT_APP_PID", "").isdigit() and hier not in (umgebung.get("DIRIGENT_APP_FASSUNG"), umgebung.get("DIRIGENT_APP_FUER"))


def _starte_app(befehl: list[str]):
    """Losgelöst: Sie überlebt dieses Programm und die alte App. Lässt Windows das nicht zu (OSError), ginge sie mit der alten zu, dann lieber gar nicht."""
    umgebung = {n: w for n, w in os.environ.items() if not n.startswith("DIRIGENT_APP_")}
    return subprocess.Popen(befehl, cwd=str(konfigmodul.WURZEL), env=umgebung, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                            **({"creationflags": CREATE_NO_WINDOW | 0x01000000} if sys.platform == "win32" else {"start_new_session": True}))  # 0x01000000: CREATE_BREAKAWAY_FROM_JOB


def wechsle(daten: Path, alt: str, hier: str, starte=_starte_app, uhr=time.monotonic, schlafe=time.sleep) -> bool:
    """Vom Hauptprogramm, bevor es etwas lädt. True: Die neue App steht bereit und wartet nur noch, dass die alte zugeht. False: Sie kam nicht hoch, es geht mit der alten weiter."""
    zettel, nein = daten / f"app_neu_{os.getpid()}.txt", daten / "app_nein.txt"
    try:
        if nein.is_file() and nein.read_text(encoding="utf-8") == hier:  # bei diesem Stand ging es schon einmal nicht: nicht bei jedem Start wieder warten
            return False
        zettel.unlink(missing_ok=True)
        neue = starte([sys.executable, "-m", "dirigent.app", NACHFOLGER, str(zettel), alt, hier])
    except OSError:
        return False
    ende = uhr() + WECHSEL_S
    while uhr() < ende and neue.poll() is None:
        try:
            zettel.unlink()
            return True
        except OSError:  # noch nicht da, oder ein Virenscanner liest ihn gerade
            schlafe(0.1)
    try:
        if neue.poll() is None:
            neue.kill()
            neue.wait(5)
        zettel.unlink(missing_ok=True)  # erst, wenn sie sicher weg ist: Der weggenommene Zettel heisst für sie "du bist dran"
        nein.write_text(hier, encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired):
        pass
    return False


def nachfolge(zettel_da: bool, alte_lebt: bool, wartet_s: float, dran_s: float) -> str:
    """Was die neue App gerade tun soll: "warte", "los" oder "geh" (niemand rief sie). dran_s: seit wann der Zettel weg ist."""
    if zettel_da:
        return "geh" if wartet_s > WECHSEL_S + GEHT_S else "warte"
    return "warte" if alte_lebt and dran_s < GEHT_S else "los"


def lebt(pid: int) -> bool:
    if sys.platform == "win32":
        from .windows import lebt
        return lebt(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def finde_uv(name: str = "uv") -> str:
    """uv oder uvw: zuerst im PATH, sonst am Standardort des Installers."""
    pfad = shutil.which(name)
    if pfad:
        return pfad
    return str(Path.home() / ".local" / "bin" / (name + (".exe" if sys.platform == "win32" else "")))


def starter() -> str:
    """Womit die Verknüpfung startet: uvw (ohne Konsolenfenster); fehlt es (ältere uv-Fassung, anderer Installer), uv mit
    Konsolenfenster. Nie ein Pfad, den es nicht gibt: Das gäbe eine tote Verknüpfung."""
    for name in ("uvw", "uv"):
        pfad = finde_uv(name)
        neben = Path(shutil.which("uv") or "uv").with_name(Path(pfad).name)
        for kandidat in (pfad, str(neben)):
            if shutil.which(kandidat) or Path(kandidat).is_file():
                return kandidat
    raise OSError("uv nicht gefunden (https://docs.astral.sh/uv/)")


def mit_grafikkarte() -> bool:
    """Sind die NVIDIA-Pakete installiert? Dann muss auch uv sync sie behalten."""
    return importlib.util.find_spec("nvidia") is not None


def installierte_extras() -> list[str]:
    """Welche Extras sind da? uv sync ohne sie würde sie wieder entfernen."""
    extras = ["gpu"] if mit_grafikkarte() else []
    try:
        if importlib.util.find_spec("google.genai") is not None:
            extras.append("gemini")
    except (ImportError, ValueError):
        pass
    return extras


def sync_befehl(uv: str, extras) -> list[str]:
    return [uv, "sync"] + [t for e in extras for t in ("--extra", e)]




# -- Stand im Menü: frisch aus einstellungen.toml (Stimme, Claude und Menü schreiben jede Umstellung dorthin) --------------
WEG_NAMEN = {"api": "API", "abo": "Abo", "lokal": "lokal"}


def stand_lesen(wurzel: Path | None = None) -> dict:
    """einstellungen.toml samt eigener Ergänzung, wie Morph sie beim Start liest; nachsichtig: Was fehlt oder kaputt
    ist, bleibt leer (das Menü soll immer aufgehen)."""
    return konfigmodul.lies_nachsichtig(wurzel)


def _teil(werte: dict, name: str) -> dict:
    t = werte.get(name)
    return t if isinstance(t, dict) else {}


def _modellname(modell) -> str:
    """"claude-opus-5-5" -> "opus55", "claude-haiku-5-5" -> "haiku"; Unbekanntes so, wie es dasteht."""
    m = str(modell or "").lower()
    if opus := re.search(r"opus-5-([56])", m):
        return "opus5" + opus[1]
    return next((n for n in (e.split()[0].lower() for e in MODELLE) if n in m), m)


def stand_text(werte: dict, laeuft: bool) -> str:
    """Die oberste Zeile des Menüs, etwa "Läuft: Abo, Opus, privates Konto, hört auf Morph"."""
    g, o, b = _teil(werte, "gehirn"), _teil(werte, "ohr"), _teil(werte, "buehne")
    weg = str(g.get("weg") or "api")
    if weg == "lokal":
        modell = str(g.get("lokal_modell") or "Ollama")
    else:
        modell = {"opus55": "Opus 5.5", "opus56": "Opus 5.6"}.get(n := _modellname(g.get("modell")), n.capitalize()) or "?"
    konto = str(g.get("konto") or "privat")
    konto = "privates Konto" if konto == "privat" else konfigmodul.ZWEITKONTO_NAME if konto == konfigmodul.ZWEITKONTO else konto
    weck = namen.rufname(werte)
    if o.get("modus") == "immer":
        ohr = "hört immer zu"
    elif o.get("modus") == "frei":
        ohr = "hört frei zu"
    elif o.get("immer_zuhoeren") is False:
        ohr = "nur mit Sprechtaste"
    else:
        ohr = f"hört auf {weck}" if weck else "hört auf das Weckwort"
    schirm = konfigmodul.arbeitsschirm(werte)
    schirm = ([] if schirm == "maus" else [f"arbeitet auf Bildschirm {schirm}"] if schirm.isdigit() else
              ["arbeitet " + {"haupt": "auf dem Hauptbildschirm", "mitte": "in der Mitte"}.get(schirm, schirm)])
    teile = [WEG_NAMEN.get(weg, weg), modell, konto, ohr] + (["Videomodus an"] if b.get("videomodus") is True else []) \
        + (["Persistent-Modus an"] if konfigmodul.persistent(werte) else []) \
        + schirm + ([] if konfigmodul.zahlwoerter_sperre(werte) else ["Zahlwörter frei"])
    return ("Läuft: " if laeuft else "Aus, beim Start: ") + ", ".join(teile)


def aktive_eintraege(werte: dict) -> dict[str, str]:
    """Je Untermenü der Eintrag, der zum Stand passt (Häkchen). Die Einträge werden über die Weiche gelesen, genau wie der
    Morph den Satz versteht; so stimmt das Häkchen auch, wenn ein Menüsatz einmal geändert wird."""
    from . import weiche
    g, o, b = _teil(werte, "gehirn"), _teil(werte, "ohr"), _teil(werte, "buehne")
    jetzt = {"modell": _modellname(g.get("modell")), "weg": str(g.get("weg") or "api"), "konto": str(g.get("konto") or "privat"),
             "videomodus": "an" if b.get("videomodus") is True else "aus",
             "aussehen": konfigmodul.aussehen(werte),
             "persistent": "an" if konfigmodul.persistent(werte) else "aus",
             "karten": konfigmodul.karten(werte),
             "zahlwoerter": "an" if konfigmodul.zahlwoerter_sperre(werte) else "aus",
             "arbeitsschirm": konfigmodul.arbeitsschirm(werte)}
    aus: dict[str, str] = {}
    for titel, befehle in UNTERMENUES:
        for text, satz in befehle.items():
            bef = weiche.verstehe(satz, lambda n: False)
            if not bef.teile:
                continue
            if bef.art == "ohr":
                passt = bef.teile[0] == (o.get("modus") if o.get("modus") in ("immer", "frei") else "morph")
            else:
                passt = jetzt.get(bef.art) == bef.teile[0]
            if passt:
                aus[titel] = text
                break
    return aus


def stand_anzeige(werte: dict, laeuft: bool) -> str:
    """stand_text in der Sprache aus [ohr] sprache. Die App ist ein eigener Prozess und liest die Sprache bei jedem Öffnen des
    Menüs aus einstellungen.toml; stand_text selbst bleibt deutsch, übersetzt wird Teil für Teil (texte.uebersetze)."""
    text = stand_text(werte, laeuft)
    if konfigmodul.sprache(werte) != "en":
        return text
    for vorn in ("Läuft: ", "Aus, beim Start: "):
        if text.startswith(vorn):
            teile = [uebersetze(t, "en") for t in text[len(vorn):].split(", ")]
            return uebersetze(vorn, "en") + ", ".join(teile)
    return text


def menue_text(text: str, sprache: str) -> str:
    """Ein Menüeintrag in der Sprache der App (die Einträge sind deutsch geschrieben, englisch über texte.py)."""
    return uebersetze(text, sprache) if sprache == "en" else text


def bericht_befehl(python: str = sys.executable, anzahl: int = 3) -> list[str]:
    return [python, "-m", "dirigent", "bericht", str(anzahl)]


# -- Verknüpfung --------------------------------------------------------------------------------------------------------
def verknuepfung_ziel(uvw: str, projekt: Path) -> tuple[str, str]:
    """(Ziel, Argumente) für die .lnk: uvw startet ohne Konsolenfenster (siehe starter)."""
    return uvw, f'run --project "{projekt}" python -m dirigent.app'


def ps_text(wert: str) -> str:
    """Für PowerShell in einfachen Anführungszeichen: ' wird ''. Auch die typografischen beenden dort einen Text ("D:\\O\u2019Brien")."""
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", str(wert)) + "'"


def ps_verknuepfung(ordner: str, ziel: str, argumente: str, arbeitsordner: str, symbol: str, name: str = NAME) -> str:
    """PowerShell-Befehl, der im Windows-Ordner `ordner` (Desktop, Programs, Startup) eine Verknüpfung anlegt."""
    if ordner not in ("Desktop", "Programs", "Startup"):
        raise ValueError(ordner)
    return ("$p = Join-Path ([Environment]::GetFolderPath(" + ps_text(ordner) + ")) " + ps_text(name + ".lnk") + "; "
            "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p); "
            f"$s.TargetPath = {ps_text(ziel)}; $s.Arguments = {ps_text(argumente)}; "
            f"$s.WorkingDirectory = {ps_text(arbeitsordner)}; $s.IconLocation = {ps_text(symbol + ',0')}; "
            f"$s.Description = {ps_text('Morph: PC per Stimme')}; $s.Save(); "
            + ("if (Test-Path -LiteralPath $p) { " + ps_frueher_weg(ordner) + "}; " if FRUEHER else "") + "Write-Output $p")


def ps_frueher(ordner: str) -> list[str]:
    """Je früheren Namen eine Bedingung: Liegt in diesem Windows-Ordner eine Verknüpfung $a, die so heisst und wirklich diese App startet?"""
    return ["(($a = Join-Path ([Environment]::GetFolderPath(" + ps_text(ordner) + ")) " + ps_text(n + ".lnk") + ") -and (Test-Path -LiteralPath $a) -and "
            "((New-Object -ComObject WScript.Shell).CreateShortcut($a).Arguments -like '*dirigent.app*'))" for n in FRUEHER]


def ps_frueher_weg(ordner: str) -> str:
    return "".join(f"if ({da}) {{ Remove-Item -LiteralPath $a; $alt = $true }}; " for da in ps_frueher(ordner))


def ps_verknuepfung_weg(ordner: str, name: str = NAME) -> str:
    """Entfernt nur die eigene Verknüpfung (Morph.lnk) aus dem Windows-Ordner `ordner` (Desktop, Programs, Startup)."""
    if ordner not in ("Desktop", "Programs", "Startup"):
        raise ValueError(ordner)
    return (ps_frueher_weg(ordner) + "$p = Join-Path ([Environment]::GetFolderPath(" + ps_text(ordner) + ")) " + ps_text(name + ".lnk") + "; "
            "if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p; Write-Output 'entfernt' } "
            + ("elseif ($alt) { Write-Output 'entfernt' } " if FRUEHER else "") + "else { Write-Output 'war nicht da' }")


def ps_autostart_weg(name: str = NAME) -> str:
    """Entfernt nur die eigene Verknüpfung aus dem Autostart-Ordner."""
    return ps_verknuepfung_weg("Startup", name)


def ps_autostart_da(name: str = NAME) -> str:
    da = "Test-Path -LiteralPath (Join-Path ([Environment]::GetFolderPath('Startup')) " + ps_text(name + ".lnk") + ")"
    return " -or ".join([f"({da})", *ps_frueher("Startup")]) if FRUEHER else da


def powershell(skript: str, zeitgrenze: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", skript], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=zeitgrenze,
                          creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)


# -- Einstellungen der App ------------------------------------------------------------------------------------------------
def app_einstellungen(datei: Path) -> dict:
    try:
        d = json.loads(datei.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def app_merken(datei: Path, **werte) -> None:
    """None nimmt den Eintrag weg."""
    d = {n: w for n, w in (app_einstellungen(datei) | werte).items() if w is not None}
    neu = datei.with_suffix(".neu")
    neu.write_text(json.dumps(d, indent=1), encoding="utf-8")
    neu.replace(datei)


# ========================================================================================================================
# Ab hier Qt (nur unter Windows mit PySide6)
# ========================================================================================================================
def male_symbol(groesse: int, farbe: str | None = None):
    """Der Morph-Tropfen: Grafit mit Mintlicht, Glanzkante oben links, dazu ein farbiger Punkt für den Zustand."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient

    bild = QImage(groesse, groesse, QImage.Format.Format_ARGB32_Premultiplied)
    bild.fill(Qt.GlobalColor.transparent)
    p = QPainter(bild)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = groesse / 64.0  # gezeichnet auf 64 Einheiten
    tropfen = QPainterPath()
    tropfen.moveTo(32 * s, 6 * s)
    tropfen.cubicTo(44 * s, 6 * s, 57 * s, 22 * s, 57 * s, 37 * s)
    tropfen.cubicTo(57 * s, 51 * s, 46 * s, 59 * s, 32 * s, 59 * s)
    tropfen.cubicTo(18 * s, 59 * s, 7 * s, 51 * s, 7 * s, 37 * s)
    tropfen.cubicTo(7 * s, 22 * s, 20 * s, 6 * s, 32 * s, 6 * s)
    koerper = QRadialGradient(QPointF(24 * s, 22 * s), 40 * s)
    koerper.setColorAt(0, QColor("#232A34"))
    koerper.setColorAt(1, QColor("#0D1015"))
    p.fillPath(tropfen, QBrush(koerper))
    licht = QRadialGradient(QPointF(32 * s, 46 * s), 18 * s)  # das Mintlicht im Inneren
    licht.setColorAt(0, QColor(63, 227, 204, 230))
    licht.setColorAt(0.55, QColor(63, 227, 204, 90))
    licht.setColorAt(1, QColor(63, 227, 204, 0))
    p.save()
    p.setClipPath(tropfen)
    p.fillRect(QRectF(0, 0, groesse, groesse), QBrush(licht))
    p.restore()
    p.setPen(QPen(QColor(143, 216, 255, 150), max(1.0, 1.6 * s)))  # feiner Rand, damit er auf Weiss sichtbar bleibt
    p.drawPath(tropfen)
    glanz = QPainterPath()  # Glanzkante oben links
    glanz.moveTo(17 * s, 27 * s)
    glanz.cubicTo(19 * s, 17 * s, 26 * s, 11 * s, 33 * s, 10 * s)
    p.setPen(QPen(QColor(255, 255, 255, 210), max(1.2, 2.4 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(glanz)
    if farbe:
        r = max(3.5, 9 * s)
        mitte = QPointF(groesse - r - max(0.5, s), groesse - r - max(0.5, s))
        p.setPen(QPen(QColor("#0D1015"), max(1.0, 1.8 * s)))
        p.setBrush(QColor(farbe))
        p.drawEllipse(mitte, r, r)
    p.end()
    return bild


def symbol(farbe: str | None = None):
    from PySide6.QtGui import QIcon, QPixmap
    icon = QIcon()
    for g in (16, 20, 24, 32, 40, 48, 64, 256):
        icon.addPixmap(QPixmap.fromImage(male_symbol(g, farbe)))
    return icon


def ico_schreiben(ziel: Path) -> Path:
    """Symbol als .ico mit mehreren Grössen, für die Verknüpfung."""
    from PIL import Image
    png = ziel.with_suffix(".png")
    male_symbol(256).save(str(png))
    Image.open(png).save(ziel, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ziel


def verknuepfungen_anlegen(autostart: bool = False) -> list[str]:
    """Desktop und Startmenü, auf Wunsch Autostart. Gibt die angelegten Pfade zurück."""
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    ico = ico_schreiben(konfigmodul.datenordner() / "dirigent.ico")
    ziel, argumente = verknuepfung_ziel(starter(), konfigmodul.WURZEL)
    pfade = []
    if FRUEHER and not autostart:  # startet er schon mit Windows, nur noch unter dem früheren Namen, zieht auch das um
        autostart = powershell(" -or ".join(ps_frueher("Startup"))).stdout.strip().lower() == "true"
    for ordner in ("Desktop", "Programs") + (("Startup",) if autostart else ()):
        r = powershell(ps_verknuepfung(ordner, ziel, argumente, str(konfigmodul.WURZEL), str(ico)))
        if r.returncode != 0:
            raise OSError(f"Verknüpfung in {ordner} scheiterte: {r.stderr.strip()[:300]}")
        pfade.append(r.stdout.strip())
    return pfade


def haupt(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    stand = stand_lesen()
    texte_setzen(konfigmodul.sprache(stand))  # Protokoll und Meldungen der App in der Sprache aus [ohr] sprache
    namen.anwenden(stand)
    if argv[:1] == ["verknuepfung"]:
        for pfad in verknuepfungen_anlegen("--autostart" in argv):
            print(T("kon.app.angelegt", pfad=pfad))
        print(T("kon.app.symbol"))
        return 0

    from PySide6.QtCore import QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QAction, QCursor
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMenu, QMessageBox, QSystemTrayIcon

    eigene_fassung = fassung()  # jetzt schon: Später liegt hier vielleicht eine neue
    zettel, alte, fuer = (Path(argv[1]), int(argv[2]), argv[3]) if argv[:1] == [NACHFOLGER] and len(argv) == 4 and argv[2].isdigit() else (None, 0, "")  # wechsle()
    kennwort = secrets.token_hex(8)  # damit beginnt jede Nachricht des Hauptprogramms: Was Claude dort schreibt, ist nie eine (leitung.py)
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)  # sonst liesse sich das Fenster (Qt WebEngine) später nicht mehr öffnen
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(NAME)

    # Nur eine App zur Zeit: eine zweite bittet die erste, ihr Fenster zu zeigen, und endet
    probe = QLocalSocket()
    if zettel is None:  # die Nachfolgerin wartet, bis die alte zu ist
        probe.connectToServer("dirigent-app")
    if zettel is None and probe.waitForConnected(300):
        probe.write(b"zeigen")
        probe.waitForBytesWritten(300)
        return 0
    einzig = QLocalServer()

    def nur_eine():
        QLocalServer.removeServer("dirigent-app")
        einzig.listen("dirigent-app")
    if zettel is None:
        nur_eine()

    daten = konfigmodul.datenordner()
    app_datei = daten / "app.json"
    from .buehne import absturzspur
    if zettel is None:
        absturzspur("absturz_app.txt")  # seit das Fenster (Qt WebEngine) hier läuft, kann es die App mitreissen

    class Post(QObject):
        zeile = Signal(str)
        ende = Signal(object)  # (Prozess, Code): nur das Ende des aktuellen Prozesses zählt
        aufruf = Signal(object)  # aus Hintergrundfäden etwas im Qt-Faden ausführen

    class Steuerung(QObject):
        def __init__(self):
            super().__init__()
            self.post = Post()
            self.post.zeile.connect(self._zeile)
            self.post.ende.connect(self._ende)
            self.post.aufruf.connect(lambda f: f())
            self.vermittler = appfenster.Vermittler(self.schicke, self._hier, stand_lesen, QTimer.singleShot, lambda: namen.rufname(stand_lesen()))
            self.fenster = None  # appfenster.baue, beim ersten Gebrauch; False: Es geht hier nicht, dann steht alles Nötige im Menü
            self._war_bereit, self._stand = False, None
            self._riss_mit = bool(app_einstellungen(app_datei).get("fenster_laedt"))  # steht es beim Start noch da, ging die App das letzte Mal aus, als das Fenster aufging (_baue)
            self._kennt: bool | None = None  # kennt das Hauptprogramm die Nachrichten des Fensters? None: Es hat sich noch nicht gemeldet (schicke)
            self._wartet: list[str] = []
            self.kind: subprocess.Popen | None = None
            self.neustarts = 0
            self.einrichtungen = 0  # Dialoge nach Code 12 seit dem letzten "Bereit": höchstens zwei, dann nur noch aus
            self._sag_es = False
            self._einrichten_offen = False
            self.letzter_fehler = ""
            self.debug = bool(app_einstellungen(app_datei).get("debug"))
            self.tray = QSystemTrayIcon(symbol(FARBEN["aus"]))
            self.tray.setToolTip(self._name())
            self.tray.activated.connect(self._geklickt)
            self.tray.messageClicked.connect(lambda: menue_bei_der_maus(self.menue, QCursor.pos()) if self._nur_auf_wunsch() else self.oeffne())
            self.menue = self._menue()
            self.tray.setContextMenu(self.menue)
            self.tray.show()
            einzig.newConnection.connect(lambda: (einzig.nextPendingConnection(), self.oeffne()))

        def nachgelesen(self):
            """Die alte App ist zu und hat aufgeschrieben, was sie wusste: Erst jetzt stimmt es."""
            self._riss_mit = bool(app_einstellungen(app_datei).get("fenster_laedt"))
            self._menue_ersatz(self._riss_mit)

        # -- Menü ----------------------------------------------------------------------------------------------------
        def _menue(self) -> QMenu:
            m = QMenu()

            self._beschriftet: list = []  # (Eintrag oder Untermenü, deutscher Text): neu beschriftet, wenn die Sprache wechselt
            self._sprache = ""
            self._ersatz: list = []  # was das Fenster besser zeigt: im Menü nur, wenn es nicht aufgeht

            def eintrag(menue, text, wenn, ersatz: bool = False):
                a = QAction(text, menue)
                a.triggered.connect(lambda _=False: wenn())
                menue.addAction(a)
                self._beschriftet.append((a, text))
                if ersatz:
                    self._ersatz.append(a)
                return a
            self.a_stand = QAction(T("kon.app.stand_lesen"), m)  # nicht klickbar; frisch bei jedem Öffnen (_menue_auffrischen)
            self.a_stand.setEnabled(False)
            m.addAction(self.a_stand)
            m.addSeparator()
            self.a_oeffnen = [eintrag(m, "Fenster öffnen", self.oeffne), eintrag(m, "Einstellungen", lambda: self.oeffne("einstellungen"))]
            eintrag(m, "Eintippen …", self.eintippen, ersatz=True)
            m.addSeparator()
            self.a_start = eintrag(m, "Starten", self.starten_von_hand)
            eintrag(m, "Anhalten (Notstopp)", lambda: self.senden(NOTSTOPP))
            eintrag(m, "Neu starten", self.neu_starten)
            self.a_aus = eintrag(m, "Ausschalten", self.ausschalten)
            m.addSeparator()
            eintrag(m, "Protokoll zeigen", lambda: self.oeffne("protokoll"))
            eintrag(m, "Bericht (letzte 3 Aufträge)", self.bericht, ersatz=True)
            eintrag(m, "Prüf dich (rund eine Minute)", lambda: self.senden(PRUEF_DICH))
            eintrag(m, "Andere Stimmen anhören", lambda: self.senden("Lass mich andere Stimmen hören"), ersatz=True)
            self.a_debug = eintrag(m, "Debug-Modus", self.debug_umschalten)
            self.a_debug.setCheckable(True)
            self.a_debug.setChecked(self.debug)
            m.addSeparator()
            self.a_unter: dict[str, dict[str, QAction]] = {}
            for titel, befehle in UNTERMENUES:
                unter = m.addMenu(titel)
                self._ersatz.append(unter.menuAction())
                self._beschriftet.append((unter, titel))
                self.a_unter[titel] = {}
                for text, satz in befehle.items():
                    a = eintrag(unter, text, lambda s=satz: self.senden(s))
                    a.setCheckable(True)  # Häkchen beim aktiven Eintrag, gesetzt in _menue_auffrischen
                    self.a_unter[titel][text] = a
            m.addSeparator()
            eintrag(m, "Einrichten …", self.einrichten)
            self.a_autostart = eintrag(m, "Mit Windows starten", lambda: self.autostart(self.a_autostart.isChecked()), ersatz=True)
            self.a_autostart.setCheckable(True)
            m.aboutToShow.connect(self._menue_auffrischen)
            m.addSeparator()
            eintrag(m, "Beenden", self.beenden)
            self._menue_ersatz(self._riss_mit)
            self._beschriften(konfigmodul.sprache(stand_lesen()))
            return m

        def _menue_ersatz(self, an: bool):
            """Das Menü ist kurz, solange das Fenster dasselbe besser zeigt. Geht es nicht auf, steht wieder alles da."""
            for a in self._ersatz:
                a.setVisible(an)
            for a in self.a_oeffnen:
                a.setVisible(not an or self._riss_mit)  # nahm es die App mit, darf er es trotzdem nochmals versuchen

        def _beschriften(self, sprache: str):
            """Alle Einträge in der Sprache aus [ohr] sprache."""
            if sprache == self._sprache:
                return
            self._sprache = sprache
            texte_setzen(sprache)  # auch für T() im Protokoll und in den Dialogen
            for ding, text in self._beschriftet:
                (ding.setTitle if isinstance(ding, QMenu) else ding.setText)(menue_text(text, sprache))

        def _menue_auffrischen(self):
            laeuft = self.kind is not None and self.kind.poll() is None
            self.a_start.setEnabled(not laeuft)
            self.a_aus.setEnabled(laeuft)
            # Stand und Häkchen frisch aus einstellungen.toml: auch nach Umstellen per Stimme oder durch Claude richtig
            werte = stand_lesen()
            namen.anwenden(werte)  # heisst er inzwischen anders, heisst er auch hier so
            self._beschriften(konfigmodul.sprache(werte))
            self.a_stand.setText(stand_anzeige(werte, laeuft))
            aktiv = aktive_eintraege(werte)
            schirme, wo = leitung.schirme_hier(), {w.name[0]: w.wert for w in einstellungen.NACH_ID["augen.bildschirm"].werte}
            for titel, eintraege in self.a_unter.items():
                for text, a in eintraege.items():
                    a.setChecked(aktiv.get(titel) == text)
                    if titel == "Bildschirm":  # steht hier kein oberer, bietet er ihn nicht an
                        a.setVisible(einstellungen.hier_wahr(wo[text], schirme) or a.isChecked())

        def _neuer_stand(self):
            """Heisst er anders oder spricht er anders, gilt das auch für Menü, Titel und Meldungen der App."""
            jetzt = tuple(self.vermittler.werte.get(n) for n in ("name", "sprache", "anrede", "buehne.schrift"))
            if jetzt != self._stand:
                self._stand = jetzt
                werte = stand_lesen()
                namen.anwenden(werte)
                self._beschriften(konfigmodul.sprache(werte))
                self.tray.setToolTip(self._name())
                if self.fenster:
                    self.fenster.setWindowTitle(self._titel())
                    self.fenster.masse(self.vermittler.seite)  # die Schriftgrösse

        def _geklickt(self, grund):
            if grund in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger):
                self.oeffne()

        # -- Das Fenster ----------------------------------------------------------------------------------------------
        def schreibe(self, zeile: str, art: str | None = None):
            """Eine Zeile ins Protokoll. Es wächst auch, solange das Fenster noch nie offen war."""
            self.vermittler.zeile(zeile, art or klasse(zeile))

        def _titel(self) -> str:
            """Am Titel mit dem Protokoll darin erkennt ihn auch ein Hauptprogramm, das diese App nicht gestartet hat, und schwärzt es."""
            return T("kon.app.titel") if self.vermittler.seite == "protokoll" else self._name()

        def _baue(self) -> bool:
            """Das Fenster, noch unsichtbar. False: Es geht hier nicht."""
            if self.fenster is None:
                self._merke(fenster_laedt="laedt")  # reisst Qt WebEngine die App jetzt mit, steht das beim nächsten Start noch da
                QTimer.singleShot(LEBT_MS, self._lebt)
                try:
                    self.fenster = appfenster.baue(self.vermittler, self._titel, symbol(), self._seite_kaputt, lambda: self._merke_fenster(False))
                except Exception as e:  # Qt WebEngine fehlt oder startet nicht
                    self._seite_kaputt(repr(e)[:160])
                else:
                    self._frag_autostart()
            return bool(self.fenster)

        def _lebt(self):
            """Eine Weile nach dem Bauen: Läuft die Seite, darf das Fenster beim nächsten Start wieder von selbst aufgehen."""
            if self.fenster and not self.vermittler.bereit:  # sie lädt noch
                QTimer.singleShot(LEBT_MS, self._lebt)
            elif self.fenster:
                self._merke(fenster_laedt=None)
                self._riss_mit = False
                self._menue_ersatz(False)

        def _nur_auf_wunsch(self) -> bool:
            """Das Fenster nahm die App das letzte Mal mit, und seither war es nicht offen: Dann geht es nur auf, wenn der Nutzer es selbst öffnet."""
            return self._riss_mit and self.fenster is None

        def _seite_kaputt(self, grund: str):
            self.fenster, self._riss_mit = False, False  # es ging nicht auf, aber die App lebt
            self._merke(fenster_laedt=None)
            self._menue_ersatz(True)
            self.schreibe(T("kon.app.seite_fehlt", fehler=grund), "fehler")
            self.tray.showMessage(self._name(), T("kon.app.seite_fehlt_kurz"), QSystemTrayIcon.MessageIcon.Warning, 8000)
            self._frag_autostart()

        def oeffne(self, seite: str = "", still: bool = False):
            """Das Fenster zeigen, auf dieser Seite oder wo es war. still: ohne dem Programm davor die Tastatur wegzunehmen. Geht es nicht auf, kommt der Ersatz."""
            ohne = self._nur_auf_wunsch() and (still or seite == "protokoll")
            if seite and self.fenster is None and not ohne:
                self.vermittler.zeige(seite)  # vor dem Laden: Die Seite beginnt gleich dort und nicht zuerst auf der Startseite
            if ohne or not self._baue():
                if seite == "protokoll":
                    self._protokoll_ohne_fenster()
                elif not still:
                    menue_bei_der_maus(self.menue, QCursor.pos())
                return
            if seite and (seite != self.vermittler.seite or not self.vermittler.bereit):
                self.vermittler.zeige(seite)
            self.fenster.zeigen(still)
            if not still:
                self._merke_fenster(True)

        def _merke_fenster(self, offen: bool):
            """Wer das Fenster schliesst, will es beim nächsten Start nicht wiedersehen; wer es öffnet, schon."""
            if app_einstellungen(app_datei).get("fenster", True) != offen:
                self._merke(fenster=offen)

        def _merke(self, **werte):
            try:
                app_merken(app_datei, **werte)
            except OSError:
                pass

        def _protokoll_ohne_fenster(self):
            kasten = QMessageBox(QMessageBox.Icon.Information, T("kon.app.titel"), T("kon.app.protokoll_kurz"))
            kasten.setDetailedText(self.vermittler.protokoll_text(hoechstens=400))
            kasten.exec()

        def _protokoll_daneben(self) -> bool:
            """Das Protokoll zeigen, weil gleich etwas darin steht. False: Ohne Fenster wäre es ein Kasten, und bis man ihn wegklickt, geschähe nichts."""
            if self._nur_auf_wunsch() or not self._baue():
                return False
            self.oeffne("protokoll")
            return True

        def _hier(self, was: str, n: dict):
            """Was auf der Seite geschah und die App selbst tut."""
            f = self.fenster
            if was == "seite":
                f.setWindowTitle(self._titel())
                f.masse(n["seite"])
            elif was == "einschalten":
                self.starten_von_hand()
            elif was == "neustart":
                self.neu_starten()
            elif was == "autostart":
                self.autostart(n["an"])
            elif was == "verbinden":
                QTimer.singleShot(0, lambda: self.verbinden(n["weg"]))  # nicht aus der Nachricht heraus: Ein Dialog hielte die Seite an
            elif was == "bericht":
                self.vermittler.an_seite("meldung", text=T("kon.app.bericht"))
                self.bericht()
            elif was == "protokoll_ordner":
                self._ordner_zeigen()
            elif was == "datei":
                self._datei_oeffnen()
            elif was == "kopieren":
                QApplication.clipboard().setText(self.vermittler.protokoll_text(n["nur"] == "fehler"))
                self.vermittler.an_seite("meldung", text=T("kon.app.kopiert"))
            elif was == "vorfuehrung":
                self._macht_platz(n)
            elif was in ("klein", "gross", "zu", "ziehen"):  # nur mit eigener Titelleiste
                {"klein": f.showMinimized, "gross": lambda: (f.showNormal if f.isMaximized() else f.showMaximized)(), "zu": f.close, "ziehen": lambda: f.windowHandle().startSystemMove()}[was]()

        def _macht_platz(self, n: dict):
            """"Ansehen" bei einem Add-on: Liegt das Fenster auf demselben Bildschirm, geht es so lange in die Taskleiste und kommt danach von selbst wieder. Holt der Nutzer es vorher, heisst das "genug".
            UNTER WINDOWS NOCH NIE GELAUFEN."""
            f, uhr = self.fenster, getattr(self, "_platz_uhr", None)
            if n["id"]:
                if f and f.isVisible() and not f.isMinimized() and (n["schirm"] is None or [f.screen().geometry().x(), f.screen().geometry().y()] == n["schirm"]):
                    f.showMinimized()
                    if uhr is None:
                        uhr = self._platz_uhr = QTimer(self)
                        uhr.setInterval(300)
                        uhr.timeout.connect(self._platz_genug)
                    uhr.start()
                return
            if uhr is not None and uhr.isActive():
                uhr.stop()
                if f and f.isMinimized():
                    f.zeigen(still=True)

        def _platz_genug(self):
            f, id_ = self.fenster, self.vermittler.laeuft
            if not f or not id_ or not f.isMinimized():
                self._platz_uhr.stop()
                if f and id_:
                    self.schicke("tu", {"was": "addon", "id": id_, "tat": "stopp", "regler": "", "wert": 0})

        def _ordner_zeigen(self):
            try:
                os.startfile(str(daten))  # noqa: S606, der eigene Datenordner
            except (AttributeError, OSError) as e:
                self.schreibe(T("kon.fehler", fehler=e), "fehler")

        def _datei_oeffnen(self):
            """Die Einstellungsdatei, an der er beim Start scheitert. Welche, sagt nie die Seite; und immer im Editor, denn für .toml kennt Windows meist kein Programm."""
            if name := konfigmodul.kaputt():
                try:
                    subprocess.Popen(["notepad.exe", str(konfigmodul.WURZEL / name)])
                except OSError as e:
                    self.schreibe(T("kon.fehler", fehler=e), "fehler")

        def _probe(self):
            """"Prüf dich" fragt, ob das Fenster aufgeht: laden, kurz zeigen, wenn es zu ist, und einmal hin und zurück."""
            seit, da = time.monotonic(), bool(self.fenster) and self.vermittler.bereit
            if self._nur_auf_wunsch():  # sonst wäre mitten in der Prüfung alles weg
                self.schicke("probe", {"ok": False, "ms": 0, "grund": T("kon.app.riss_mit_kurz")})
                return
            self._baue()

            def schau():
                ms = round((time.monotonic() - seit) * 1000)
                if self.vermittler.bereit:
                    zu = not self.fenster.isVisible()
                    if zu:
                        self.fenster.zeigen()
                    QTimer.singleShot(600 if zu else 0, lambda: frage(ms, zu))  # so lange braucht Windows, bis es vorn ist
                elif self.fenster is False:
                    letzter = next((z["text"] for z in reversed(self.vermittler.zeilen) if z["klasse"] == "fehler"), "-")
                    self.schicke("probe", {"ok": False, "ms": ms, "grund": letzter[:200]})
                elif ms < appfenster.LADEN_S * 1000 + 2000:
                    self.fenster.wecke()
                    QTimer.singleShot(100, schau)

            def frage(ms: int, war_zu: bool):
                if not (f := self.fenster):  # eben abgestürzt
                    self.schicke("probe", {"ok": False, "ms": ms, "grund": "-"})
                    return
                wo = {"liegt": f.isMinimized() or f.isMaximized() or f.greifbar(), "vorn": not war_zu or f.isActiveWindow()}
                if war_zu:
                    f.hide()
                    f.ruhe.start()  # nur zum Nachsehen geladen: Der Speicher geht bald wieder weg
                f.blatt.runJavaScript("window.bereit === true", 0, lambda ok: self.schicke("probe", {"ok": ok is True, "ms": ms, "schon_da": da, "grund": "" if ok is True else "-", **wo}))
            schau()

        # -- Kindprozess ---------------------------------------------------------------------------------------------
        def starten_von_hand(self):
            """Menü "Starten": zählt neu. Sonst bliebe die App nach zwei Einrichtungs-Dialogen für immer beim Hinweis."""
            self.neustarts = self.einrichtungen = 0
            self.starten()

        def starten(self):
            if self.kind is not None and self.kind.poll() is None:
                return
            befehl = kind_befehl(self.debug)
            self.schreibe(f"--- Start: {' '.join(befehl[1:])}", "hinweis")
            try:
                umgebung = kind_umgebung() | {"DIRIGENT_APP_PID": str(os.getpid()),  # dort darf Claude nie klicken
                                              "DIRIGENT_APP_FASSUNG": eigene_fassung, "DIRIGENT_APP_FUER": fuer, leitung.KENNT: kennwort}
                self.kind = subprocess.Popen(befehl, cwd=str(konfigmodul.WURZEL), env=umgebung, stdin=subprocess.PIPE,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                             errors="replace", bufsize=1,
                                             creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            except OSError as e:
                self._zustand("fehler")
                self.schreibe(T("kon.app.start_fehler", fehler=e), "fehler")
                return
            self.kind.gewollt_aus = False
            self._kennt, self._wartet = None, []
            self._zustand("denkt")
            self.vermittler.kern_an()
            threading.Thread(target=self._lesen, args=(self.kind,), daemon=True).start()

        def _lesen(self, kind):
            for zeile in kind.stdout:
                self.post.zeile.emit(zeile)
            self.post.ende.emit((kind, kind.wait()))

        def _zeile(self, zeile: str):
            if (nachricht := leitung.lies(zeile, leitung.ruf(kennwort))) is not None:  # für das Fenster, nicht fürs Protokoll
                art, daten = nachricht
                if art in ("lage", "einrichten", "probe") and self._kennt is None:  # das schickt nur eine Fassung, die auch unsere Nachrichten kennt
                    self._kennt, wartet, self._wartet = True, self._wartet, []
                    for z in wartet:
                        self._sag_ihm(z)
                if art in ("protokoll", "einstellungen"):  # "Zeig mir dein Protokoll", der Knopf an der Figur
                    self.oeffne("einrichten" if art == "einstellungen" and self.vermittler.richtet_ein else art)
                elif art == "probe":
                    self._probe()
                elif art == "app":  # gesagt statt im Menü angeklickt
                    QTimer.singleShot(0, lambda: self._gesagt(str(daten.get("was"))))
                elif self.vermittler.vom_kern(art, daten):  # der erste Start beginnt
                    self.oeffne("einrichten", still=True)
                elif art in ("stand", "gesetzt"):
                    self._neuer_stand()
                return
            self.schreibe(zeile)
            if klasse(zeile) == "fehler" and zeile.strip():
                self.letzter_fehler = zeile.strip()[:250]
            if (z := zustand(zeile)) is not None:
                self._zustand(z)
            if zeile.startswith(BEREIT):
                self.neustarts = 0
                self.einrichtungen = 0
                QTimer.singleShot(KENNT_MS, lambda kind=self.kind: self._andere_fassung(kind))
                if not self._war_bereit:  # jetzt erst: Vorher bräuchte es dieselben Kerne, mit denen er die Spracherkennung lädt
                    self._war_bereit = True
                    if self._nur_auf_wunsch():
                        self._frag_autostart()  # im Menü steht jetzt auch der Haken dafür
                        if app_einstellungen(app_datei).get("fenster_laedt") == "laedt":  # einmal sagen genügt
                            self._merke(fenster_laedt="gesagt")
                            self.schreibe(T("kon.app.riss_mit"), "fehler")
                            self.tray.showMessage(self._name(), T("kon.app.riss_mit"), QSystemTrayIcon.MessageIcon.Warning, 12000)
                    elif self.fenster is None and app_einstellungen(app_datei).get("fenster", True):
                        QTimer.singleShot(1500, lambda: self.fenster is None and self.oeffne(still=True))

        def schicke(self, art: str, daten: dict) -> bool:
            """Eine Nachricht ans Hauptprogramm (leitung.py). False: Es läuft nicht, oder es kennt sie nicht. Bis es sich selbst gemeldet hat, wartet sie hier: Eine Fassung von früher
            hielte jede für einen Satz des Nutzers und schickte sie samt Bildschirmfoto an Claude."""
            if self.kind is None or self.kind.poll() is not None or self._kennt is False:
                return False
            if self._kennt is None:
                self._wartet.append(leitung.zeile(art, daten))
                return True
            return self._sag_ihm(leitung.zeile(art, daten))

        def _andere_fassung(self, kind):
            """Er ist bereit und hat sich noch nie gemeldet: Im Ordner liegt wieder eine Fassung von früher, und diese App ist die neuere."""
            if kind is self.kind and self._kennt is None:
                self._kennt, self._wartet = False, []
                self.vermittler.kern_weg(T("kon.app.andere_fassung"), "fehler")
                self.schreibe(T("kon.app.andere_fassung"), "fehler")
                self.tray.showMessage(self._name(), T("kon.app.andere_fassung"), QSystemTrayIcon.MessageIcon.Warning, 12000)

        def _sag_ihm(self, zeile: str) -> bool:
            try:
                self.kind.stdin.write(zeile + "\n")
                self.kind.stdin.flush()
                return True
            except (OSError, ValueError) as e:  # ValueError: Seine Eingabe ist schon zu
                self.schreibe(T("kon.app.senden_fehler", fehler=e), "fehler")
                return False

        def _ende(self, daten):
            kind, code = daten
            wie = beendet_wie(code)
            folge = nach_ende(code, getattr(kind, "gewollt_aus", False), self.neustarts, self.einrichtungen)
            zusatz = T("kon.app.auf_befehl") if wie in ("dirigent", "alles", "neu", "fassung") else T("kon.app.einrichtung") if wie == "einrichten" else \
                T("kon.app.grund") if wie == "grund" else ""
            self.schreibe(T("kon.app.beendet", code=code) + zusatz, "fehler" if folge in ("neustart", "fehler") else "hinweis")
            if kind is not self.kind:
                return  # ein älterer Prozess; inzwischen läuft schon der neue
            self.kind = None
            self.vermittler.kern_weg(self.letzter_fehler.lstrip("! ") if wie == "grund" or folge in ("fehler", "neustart") else "", datei=konfigmodul.kaputt() if wie == "grund" else "")
            if folge == "app_zu":  # "Alles beenden": auch die App geht zu
                self.beenden()
                return
            if folge == "neu":
                self.neustarts = 0
                self._zustand("denkt")
                QTimer.singleShot(500, self.starten)
                return
            if folge == "einrichten":  # Schlüssel oder Claude Code fehlen: fragen, nie einfach neu starten
                self._zustand("aus")
                self.einrichtungen += 1
                QTimer.singleShot(0, self.einrichten)
                return
            if folge == "aus":  # nie ein Neustart wie nach einem Absturz
                self._zustand("aus")
                if wie == "einrichten":
                    self.tray.showMessage(self._name(), T("kon.app.nicht_eingerichtet"), QSystemTrayIcon.MessageIcon.Warning, 6000)
                if wie == "grund":
                    self.tray.showMessage(self._name(), self.letzter_fehler.lstrip("! "), QSystemTrayIcon.MessageIcon.Warning, 12000)
                    self.oeffne("start", still=True)  # dort steht der Grund
                return
            self._zustand("fehler")
            self.tray.showMessage(T("app.abgestuerzt", getattr(self, "_sprache", None) or None), self.letzter_fehler or f"Code {code}",
                                  QSystemTrayIcon.MessageIcon.Critical, 8000)
            if folge == "neustart":  # einmal von selbst neu starten, dann den Nutzer entscheiden lassen
                self.neustarts += 1
                QTimer.singleShot(2000, self.starten)
            else:
                self.oeffne("start", still=True)

        def einrichten(self):
            """Womit er denkt: dieselbe Wahl wie beim ersten Start in der Konsole, als Dialog (nach Code 12 und im Menü).
            Startet Morph danach nur, wenn etwas eingerichtet wurde."""
            if self._einrichten_offen:
                return
            if self.kind is not None and self.kind.poll() is None:  # er läuft: der erste Start nochmals, im Fenster. Womit er denkt, steht dort unter den Einstellungen
                self.schicke("kennenlernen", {"tat": "neu"})
                self.oeffne("einrichten")
                return
            self._einrichten_offen = True
            try:
                weg = einrichten_dialog(self._fragen(), stand_lesen())
            except Exception as e:  # der Tresor oder Qt: die App bleibt, der Grund steht im Protokoll
                self.schreibe(T("kon.fehler", fehler=repr(e)[:200]), "fehler")
                weg = None
            finally:
                self._einrichten_offen = False
            if weg:
                self.starten()
            else:
                self.tray.showMessage(self._name(), T("kon.app.nicht_eingerichtet"), QSystemTrayIcon.MessageIcon.Warning, 6000)

        def _fragen(self) -> DialogFragen:
            ueber = self.fenster or None  # der Dialog liegt vor dem Fenster
            return DialogFragen(
                lambda titel, frage, optionen: QInputDialog.getItem(ueber, titel, frage, optionen, vorauswahl(optionen), False),
                lambda titel, frage: QInputDialog.getText(ueber, titel, frage, QLineEdit.EchoMode.Password),
                lambda titel, text: QMessageBox.information(ueber, titel, text),
                lambda text: self.schreibe(text, "hinweis"))

        def verbinden(self, weg: str):
            """"Einrichten" neben einem Weg in den Einstellungen. Ein Schlüssel wird nur in diesem Dialog eingegeben, nie auf der Seite."""
            if self._einrichten_offen:
                return
            self._einrichten_offen = True
            laeuft = self.kind is not None and self.kind.poll() is None
            try:
                fragen = self._fragen()
                ging = weg_einrichten(fragen, weg, stand_lesen(), merken=(lambda w: None) if laeuft else None)
                fragen.zeige()
            except Exception as e:
                self.schreibe(T("kon.fehler", fehler=repr(e)[:200]), "fehler")
                ging = False
            finally:
                self._einrichten_offen = False
            if ging and laeuft:
                self.schicke("setze", {"id": "gehirn.weg", "wert": weg})
                self.schicke("stand", {})
            elif ging:
                self.vermittler.aus_datei()

        def _name(self) -> str:
            """Wie er heisst, für Meldungen und die Taskleiste."""
            return namen.heisst(stand_lesen()) or NAME

        def _zustand(self, z: str):
            self.tray.setIcon(symbol(FARBEN.get(z)))
            schluessel = f"app.zustand.{z}"
            self.tray.setToolTip(T(schluessel, getattr(self, "_sprache", None) or None) if schluessel in TEXTE else self._name())

        def senden(self, zeile: str):
            if self.kind is None or self.kind.poll() is not None:
                self.tray.showMessage(self._name(), T("app.laeuft_nicht", getattr(self, "_sprache", None) or None),
                                      QSystemTrayIcon.MessageIcon.Warning, 4000)
                return
            try:
                self.kind.stdin.write(zeile.strip() + "\n")
                self.kind.stdin.flush()
                self.schreibe(f"(getippt) {zeile.strip()}", "hinweis")
            except OSError as e:
                self.schreibe(T("kon.app.senden_fehler", fehler=e), "fehler")

        def eintippen(self):
            text, ok = QInputDialog.getText(None, self._name(), T("app.eintippen_frage", getattr(self, "_sprache", None) or None))
            if ok and text.strip():
                self.senden(text)

        def ausschalten(self, warten: bool = True):
            if self.kind is None:
                return
            kind = self.kind
            kind.gewollt_aus = True
            try:  # zuerst bitten: so schliesst er Claude-Prozesse, Helfer und Bühne selbst (terminate räumt nichts auf)
                kind.stdin.write(BEENDEN + "\n")
                kind.stdin.flush()
                kind.wait(timeout=6 if warten else 0.5)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
            if kind.poll() is not None:
                return
            try:
                kind.stdin.close()  # die Bühne beendet sich selbst, wenn ihr Eingang zugeht
            except OSError:
                pass
            kind.terminate()
            if warten:
                try:
                    kind.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    kind.kill()

        def neu_starten(self):
            self.ausschalten()
            QTimer.singleShot(500, self.starten)

        def debug_umschalten(self):
            self.debug = self.a_debug.isChecked()
            app_merken(app_datei, debug=self.debug)
            if self.kind is not None:
                self.neu_starten()

        def _gesagt(self, was: str):
            """Was es im Menü und im Fenster gibt, hat der Nutzer gesagt (ohnemodi.APP). Ein Schlüssel wird auch dann nur in den Dialog getippt."""
            art, _, wert = was.partition(":")
            if art == "fenster":
                self.oeffne(wert if wert in appfenster.SEITEN else "")
            elif art == "bericht":
                self.bericht()
            elif art == "ordner":
                self._ordner_zeigen()
            elif art == "kopieren":
                self._hier("kopieren", {"nur": wert})
            elif art == "autostart":
                self._sag_es = True
                self.autostart(wert == "an")
            elif art == "verbinden":
                self.verbinden(wert)
            elif art == "debug" and self.debug != (wert == "an"):
                self.a_debug.setChecked(wert == "an")
                self.debug_umschalten()

        # -- Nebenaufgaben in Fäden, Ausgabe ins Protokoll -----------------------------------------------------------
        def _im_hintergrund(self, befehle: list[list[str]], danach=None, auch_bei_fehler: bool = False, fertig=lambda ging: None):
            """danach: wenn alles ging, mit auch_bei_fehler immer. fertig(ging): in jedem Fall, davor."""
            def alles() -> bool:
                for b in befehle:
                    self.post.zeile.emit(f"--- {' '.join(Path(b[0]).name if i == 0 else x for i, x in enumerate(b))}")
                    try:
                        r = subprocess.run(b, cwd=str(konfigmodul.WURZEL), env=kind_umgebung(), stdin=subprocess.DEVNULL,
                                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                                           creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
                    except (OSError, subprocess.TimeoutExpired) as e:
                        self.post.zeile.emit(T("kon.fehler", fehler=e))
                        return False
                    for z in (r.stdout + r.stderr).splitlines():
                        self.post.zeile.emit(z)
                    if r.returncode != 0:
                        self.post.zeile.emit(T("kon.app.fehler_code", code=r.returncode))
                        return False
                return True

            def lauf():
                ging = alles()
                self.post.aufruf.emit(lambda: fertig(ging))  # QTimer aus einem fremden Faden würde nie feuern
                if danach and (ging or auch_bei_fehler):
                    self.post.aufruf.emit(danach)
            threading.Thread(target=lauf, daemon=True).start()

        def bericht(self):
            daneben = self._protokoll_daneben()
            self._im_hintergrund([bericht_befehl()], None if daneben else self._protokoll_ohne_fenster, True)


        def _autostart_ist(self, an: bool | None, zeile: str = "", grund: str = ""):
            if zeile:
                self.schreibe(zeile, "fehler" if grund else "hinweis")
            self.vermittler.autostart_ist(an, grund)
            if zeile and self._sag_es:  # verlangt hat er es mit der Stimme: Er hört auch, ob es ging
                self._sag_es = False
                self.schicke("sag", {"satz": "eigene.autostart." + ("nein" if an is None else "an" if an else "aus")})
            if an is not None or self.vermittler.autostart is not None:
                self.a_autostart.setChecked(bool(self.vermittler.autostart if an is None else an))

        def _frag_autostart(self):
            """Startet er mit Windows? PowerShell braucht dafür bis zu einer Sekunde: in einem eigenen Faden, und erst, wenn es jemand sieht."""
            def lauf():
                try:
                    an = powershell(ps_autostart_da(), 10).stdout.strip().lower() == "true"
                except (OSError, subprocess.SubprocessError):
                    return
                self.post.aufruf.emit(lambda: self._autostart_ist(an))
            threading.Thread(target=lauf, daemon=True).start()

        def autostart(self, an: bool):
            """Mit Windows starten oder nicht: eine Verknüpfung im Autostart-Ordner."""
            ico = None
            try:
                ico = ico_schreiben(daten / "dirigent.ico") if an else None
            except (OSError, ImportError):  # dann eben ohne eigenes Bild
                pass

            def lauf():
                try:
                    if an:
                        ziel, argumente = verknuepfung_ziel(starter(), konfigmodul.WURZEL)
                        r = powershell(ps_verknuepfung("Startup", ziel, argumente, str(konfigmodul.WURZEL), str(ico or ziel)))
                    else:
                        r = powershell(ps_autostart_weg())
                    ging, zeile = r.returncode == 0, f"Autostart: {(r.stdout or r.stderr).strip()}"
                except (OSError, subprocess.SubprocessError) as e:
                    ging, zeile = False, T("kon.app.autostart_fehler", fehler=e)
                self.post.aufruf.emit(lambda: self._autostart_ist(an if ging else None, zeile, "" if ging else T("kon.app.nein.autostart")))
            threading.Thread(target=lauf, daemon=True).start()

        def geht_zu(self):
            """Die App endet, weil er es will oder weil Windows herunterfährt. Qt schliesst dabei jedes Fenster: Das war dann nicht er, und beim nächsten Start geht es wieder auf."""
            if self.fenster:
                self.fenster.endet = True
                self._merke(fenster_laedt=None)

        def beenden(self):
            self.geht_zu()
            if self.kind is not None:
                self.ausschalten()
            self.tray.hide()
            app.quit()

    steuerung = Steuerung()
    app.aboutToQuit.connect(steuerung.geht_zu)  # fährt Windows herunter, kommt das vor dem Schliessen
    if zettel is None:
        steuerung.starten()  # das Fenster kommt, sobald er bereit ist (_zeile): Bis dahin zeigt die Figur, dass er lädt
        return app.exec()

    seit, dran = time.monotonic(), []

    def schau():
        """Bis hierher kam sie, also läuft sie. Ab jetzt wartet sie, bis das Hauptprogramm den Zettel nimmt und die alte App zu ist."""
        jetzt = time.monotonic()
        if not (da := zettel.exists()) and not dran:
            dran.append(jetzt)
        was = nachfolge(da, lebt(alte), jetzt - seit, jetzt - dran[0] if dran else 0.0)
        if was == "warte":
            QTimer.singleShot(100, schau)
        elif was == "geh":
            zettel.unlink(missing_ok=True)
            steuerung.beenden()
        else:
            nur_eine()
            absturzspur("absturz_app.txt")
            steuerung.nachgelesen()
            steuerung.starten()
    try:
        zettel.with_suffix(".neu").write_text("da", encoding="utf-8")
        zettel.with_suffix(".neu").replace(zettel)
    except OSError:  # ohne Zettel ruft sie niemand
        return 1
    QTimer.singleShot(100, schau)
    return app.exec()


if __name__ == "__main__":
    sys.exit(haupt())
