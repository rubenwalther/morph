"""Die Leitung zwischen der App (Fenster, Menü) und dem Hauptprogramm. Zwei Prozesse, je eine Zeile je Nachricht: "[app] <art> <JSON>",
zur App hin mit einem Kennwort: "[app 3f...] <art> <JSON>".

Zur App, über die Standardausgabe (geschickt von fuerapp.py, gelesen in app.py und appfenster.py):
- protokoll, einstellungen (ohne JSON): Das Fenster soll dort aufgehen. app {was}: Der Nutzer sagte, was er sonst im Menü anklickt (ohnemodi.APP).
- lage {zustand, mikrofon, arbeitet, tut, schritt, grund}, zuletzt {eintraege}, kosten {heute, monat}: was gerade ist, nach jeder Änderung.
- stand {werte, wahl, schirme, gesperrt, neustart}: die Einstellungen mit den Kennungen aus einstellungen.py, immer nur, was neu ist.
- gesetzt {id, gilt, wert} oder {id, fehler, nochmals}: genau eine Antwort auf jedes setze. fehler ist ein Satz zum Zeigen. nochmals: derselbe Wert mit "trotzdem": true gilt.
- pegel, taste, gerufen, stimme_spielt, meldung: wie sie die Seite bekommt (web/app/app.js).
- reflexe {an, liste}: was er ohne Nachdenken kann (reflexe.Reflexe.fuer_app).
- einrichten {laeuft, nachrichten}: der erste Start. nachrichten sind fertig für die Seite (kennenlernen.fuer_app).
- addons {laeuft, schirm}: An den Add-ons hat sich etwas geändert; das Fenster liest sie neu von der Platte. laeuft: das wird gerade vorgeführt, schirm: auf dem Bildschirm mit dieser Ecke.
- probe: Geht das Fenster auf ("Prüf dich")?
Vom Fenster, über die Standardeingabe:
- stand: alles schicken. setze {id, wert, trotzdem}: eine Einstellung ändern.
- tu {was, ...}, schritt {von, nach}: was auf der Seite geschah, nachdem appfenster.lies es geprüft hat.
- umschlag {was, Zahlen}: was dem Fenster geschah, während man es zog (fensterfarbe.Umschlaege). Steht im Protokoll als "app_fenster".
- kennenlernen {"tat": "neu"}: der Menüpunkt "Einrichten". probe {ok, ms, grund}: die Antwort. sag {satz}: was aus app {was} wurde.

Was vom Fenster kommt, kommt nur vom Nutzer: Dort darf Claude nie klicken (uia.APP_PIDS), und gesprochen wird nie eine eckige Klammer. Zur App hin steht auf derselben Ausgabe auch,
was Claude schreibt, und der gibt wieder, was in einer Mail oder auf einer Webseite steht. Darum das Kennwort: Die App denkt es sich bei jedem Start aus, und nur, was damit beginnt, ist
eine Nachricht. Eine Art, die das andere Ende nicht kennt, überliest es: Nach "Neue Fassung holen" läuft in der Taskleiste noch die alte App. Sie kennt auch das Kennwort nicht ("1").
"""
from __future__ import annotations

import collections
import json
import os
import sys
import threading

RUF = "[app] "
NUR_DAS_NEUSTE = frozenset({"lage", "pegel", "zuletzt", "kosten", "wuensche", "reflexe"})  # davon zählt nur die letzte: Eine ältere, die noch wartet, fällt weg
SCHLANGE_MAX = 1000  # so viele Nachrichten warten höchstens


KENNT = "DIRIGENT_APP_LEITUNG"  # setzt die App beim Start des Hauptprogramms: ihr Kennwort, eine alte App "1"
_gemerkt = ""  # das Kennwort, sobald es nicht mehr in der Umgebung steht (ganze_zeilen)


def _kennwort() -> str:
    return os.environ.get(KENNT) or _gemerkt


def ruf(wort: str | None = None) -> str:
    """Womit eine Nachricht an die App beginnt. wort: ihr Kennwort, sonst das, mit dem dieses Hauptprogramm gestartet wurde."""
    wort = _kennwort() if wort is None else wort
    return RUF if wort in ("", "1") else f"[app {wort}] "


def app_da() -> bool:
    """Liest am anderen Ende eine App, die diese Nachrichten kennt? In einer Konsole stünden sie als Zeichensalat da, ebenso in einer App, die nach "Neue Fassung
    holen" noch die alte ist: Dann geht alles mit der Stimme."""
    return bool(_kennwort())


def ganze_zeilen() -> None:
    """Jedes print als ein Stück, Text samt Zeilenende. Die App startet ihn ungepuffert (PYTHONUNBUFFERED), dann schreibt Python beides einzeln, und kommt dazwischen ein
    anderer Faden dran, stehen zwei Zeilen in einer: Die App versteht die Nachricht nicht, und ihr Fenster bleibt beim alten Schritt stehen.
    Dazu nimmt er das Kennwort der App aus der Umgebung: Was er startet, erbt sie, und in einem Terminal könnte Claude es lesen."""
    global _gemerkt
    _gemerkt = os.environ.pop(KENNT, "")
    try:
        sys.stdout.reconfigure(line_buffering=True, write_through=False)
    except (AttributeError, ValueError):  # keine Ausgabe (pythonw) oder eine nachgebaute
        pass


def zeile(art: str, daten=None, vorn: str = RUF) -> str:
    return vorn + art + ("" if daten is None else " " + json.dumps(daten, ensure_ascii=False, separators=(",", ":"), default=str))


def lies(text: str, vorn: str = RUF) -> tuple[str, dict] | None:
    """(Art, Daten) aus einer Zeile, None: Es ist keine Nachricht. vorn: womit sie beginnen muss, in der App ruf(ihr Kennwort)."""
    if not text.startswith(vorn):
        return None
    art, _, rest = text[len(vorn):].strip().partition(" ")
    try:
        daten = json.loads(rest) if rest.strip() else {}
    except ValueError:
        return None
    return (art, daten) if isinstance(daten, dict) else None


_stift = threading.Lock()
_schlange: collections.deque = collections.deque(maxlen=SCHLANGE_MAX)
_neues = threading.Condition()
_faden, _unterwegs = None, False


def schreibe(text: str) -> None:
    """Eine Zeile samt Zeilenende in einem Stück: Ab rund 8 KB schriebe print beides getrennt, und ein anderer Faden käme dazwischen."""
    if sys.stdout is not None:  # pythonw
        with _stift:
            sys.stdout.write(f"{text}\n")
            sys.stdout.flush()


def sende(art: str, daten=None) -> None:
    """Wartet nie. Die Leitung fasst unter Windows nur rund 4 KB: Liest die App gerade nicht (Windows friert sie für einen Absturzbericht ein), stünde sonst der, der etwas meldet,
    und das ist auch die Schleife mit dem Notstopp. Geschrieben wird darum in einem eigenen Faden."""
    global _faden
    if not app_da():
        return
    text = zeile(art, daten, ruf())
    with _neues:
        if art in NUR_DAS_NEUSTE:
            for alt in [n for n in _schlange if n[0] == art]:
                _schlange.remove(alt)
        _schlange.append((art, text))
        if _faden is None:
            _faden = threading.Thread(target=_schreiber, daemon=True, name="leitung")
            _faden.start()
        _neues.notify_all()


def _schreiber() -> None:
    global _unterwegs
    while True:
        with _neues:
            _unterwegs = False
            _neues.notify_all()
            while not _schlange:
                _neues.wait()
            _unterwegs, (_, text) = True, _schlange.popleft()
        try:
            schreibe(text)
        except (OSError, ValueError):  # niemand liest mehr mit (die App ist weg)
            pass


def alles_draussen(hoechstens_s: float = 5.0) -> bool:
    """Wartet, bis jede Nachricht geschrieben ist. Für die Tests."""
    with _neues:
        return _neues.wait_for(lambda: not _schlange and not _unterwegs, hoechstens_s)


def _monitore() -> list[dict]:
    from . import windows
    return windows.monitore()


def schirme_hier(monitore=_monitore) -> list[str] | None:
    """Wie die Bildschirme an diesem PC stehen ("links", "oben"), für die Wahl in den Einstellungen und im Menü. None: Windows sagt es nicht."""
    from .ordnen import schirm_namen
    try:
        return schirm_namen(monitore()) or None
    except Exception:
        return None


def nimm(d, text: str) -> bool:
    """Eine Zeile von der Standardeingabe. True: Es war eine Nachricht der App, kein Satz des Nutzers."""
    if (nachricht := lies(text)) is None:
        return False
    art, daten = nachricht
    if art == "kennenlernen":
        d.kennenlernen.klick(daten)
    else:
        d.fuer_app.nimm(art, daten)
    return True
