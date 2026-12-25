"""Liest über Windows UI Automation, was unter dem Zeiger, im Fokus oder im Fenster liegt. Lief am 23.12.2026 unter Windows ("Prüf dich"), ausser umschau() und was daran hängt."""
from __future__ import annotations

import functools
import re
import threading
import time
from dataclasses import dataclass, replace
from types import SimpleNamespace

from . import windows as w
from .knoepfe import benannt, paar, worte_der_kennung
from .pfoertner import ADRESSFELD, EDIT_TYPEN, STARTSUCHE, Lage, dateifeld, glatt, geschuetzt, hat_wort, sucht, titel_kern
from .seiten import Spur

_faden = threading.local()
EIGENE_PIDS: set[int] = set()  # Morph und Bühne; setzt das Hauptprogramm beim Start
EIGENE_HWNDS: set[int] = set()  # das Fenster, in dem Morph läuft: dort darf Claude nie hin
KONSOLE = Lage("dirigent.exe", "Morph-Konsole")  # dirigent.exe steht in gesperrte_prozesse
APP_PIDS: set[int] = set()  # die Taskleisten-App, die Morph gestartet hat (Umgebung DIRIGENT_APP_PID)
APP = Lage("dirigent.exe", "Morph-App")  # wie die Konsole gesperrt: Claude kann Morph nie über ihr Menü ausschalten
INTERESSANT = {"ButtonControl", "EditControl", "HyperlinkControl", "MenuItemControl", "TabItemControl", "CheckBoxControl", "ComboBoxControl",
               "ListItemControl", "RadioButtonControl", "SplitButtonControl", "TreeItemControl", "SliderControl", "DocumentControl"}


@dataclass(frozen=True)
class Element:
    typ: str
    name: str
    x: int
    y: int
    rechteck: tuple = ()  # links, oben, rechts, unten
    an: bool = True  # nicht ausgegraut
    sichtbar: bool = True  # nicht weggerollt
    # Was Windows sonst noch weiss (umschau); knoepfe.py macht daraus einen Knopf, den man beim Namen nennen kann
    hilfe: str = ""  # Hilfetext, Beschreibung oder Tooltip; bei einem Knopf ohne Namen auch, was darauf steht
    kennung: str = ""  # AutomationId: in Windows-Programmen der Name im Quelltext ("MuteButton"), auf Webseiten das Attribut id
    klasse: str = ""
    kuerzel: str = ""
    schalter: bool | None = None  # ein Umschalter: gedrückt oder nicht; None heisst, es ist keiner, oder Windows sagt es nicht
    gewaehlt: bool = False
    gruppe: str = ""  # Name des kleinsten benannten Bereichs darum herum ("Benutzerbereich")


def _auto():
    import uiautomation as auto
    if not getattr(_faden, "bereit", None):
        _faden.bereit = auto.UIAutomationInitializerInThread()  # COM gilt je Faden
        auto.SetGlobalSearchTimeout(0.5)
    return auto


def _typ(c) -> str:
    return (c.ControlTypeName or "").removesuffix("Control").lower()


def _passwort(c) -> bool:
    return bool(c.Element.CurrentIsPassword)


RAHMEN = {"applicationframehost.exe", "msedgewebview2.exe", ""}  # Hüllen: das eigentliche Programm steckt dahinter


# Nur echte Knöpfe: In einer Gruppe oder Liste stünde sonst der Text der halben Seite, und ein Klick daneben wäre gesperrt
KNOPFARTIG = {"button", "splitbutton", "menuitem", "hyperlink", "tabitem", "image"}


def _sichtbar(c, hoechstens: int = 24, sekunden: float = 0.12) -> str:
    """Der Text, der in einem Knopf wirklich zu sehen ist (Namen seiner Kinder). Eine Webseite kann einem Knopf mit aria-label
    einen anderen Namen geben ("Weiter" auf "Jetzt kaufen"); Chrome nennt die Kinder trotzdem. Kurz und mit Zeitgrenze."""
    teile, ende, offen, n = [], time.monotonic() + sekunden, [(c, 0)], 0
    while offen and n < hoechstens and time.monotonic() < ende:
        eltern, tiefe = offen.pop(0)
        kind = eltern.GetFirstChildControl()  # einzeln statt GetChildren: das läse zuerst alle, auch tausend
        while kind is not None and n < hoechstens and time.monotonic() < ende:
            n += 1
            if kind.Name:
                teile.append(kind.Name)
            if tiefe < 3:
                offen.append((kind, tiefe + 1))
            kind = kind.GetNextSiblingControl()
    return " ".join(" ".join(teile).split())[:400]


HEIKLE_KENNUNG = ("send", "senden", "submit", "publish", "delete", "löschen", "trash", "uninstall")  # nicht "post" oder "remove": So heisst auf Webseiten alles Mögliche


def _ohne_namen(c, name: str) -> tuple[str, str]:
    """(Name, sichtbar) für einen Knopf, der nur ein Symbol ist: Den Hilfetext gibt das Programm selbst her, wie einen Namen. Seine interne Kennung zählt nur, wenn sie nach Senden oder Löschen klingt:
    Sie macht den Pförtner strenger, nie lockerer, denn auf einer Webseite steht dort oft Zufälliges."""
    try:
        hilfe = _hilfe(c.Element.GetCurrentPropertyValue)
        kennung = worte_der_kennung(c.AutomationId or "")
        return (hilfe or name), hat_wort(kennung, HEIKLE_KENNUNG)
    except Exception:
        return name, ""


def _wert(c) -> str:
    """Was in der Adresszeile oder im Feld für einen Dateinamen steht (ValuePattern), sonst ''. Andere Felder liest er nicht."""
    try:
        return str(c.GetValuePattern().Value or "")[:4000]
    except Exception:
        return ""


KLAPPBAR, KLAPPSTAND, HAT_FOKUS = 30028, 30070, 30008  # klappt es etwas auf (0 zu, 1 auf, 2 halb, 3 da ist nichts zum Aufklappen); steht der Cursor darin?


def _nur_ansicht(c, typ: str) -> bool:
    """Gehört das zum Rahmen des Programms, und ein Klick zeigt nur etwas anderes? Ein Menüpunkt, der ein Menü aufklappt ("Ausführen" in der Menüleiste), und ein Tab, der in keiner Seite steckt: der des Browsers
    selbst heisst wie die Seite darin, einer in einer Seite könnte alles tun. Dass auch eine Webseite Menüs hat, weiss der Pförtner. NOCH NIE UNTER WINDOWS GELAUFEN; im Zweifel False, dann gilt der Name."""
    try:
        if typ == "menuitem":
            return bool(c.Element.GetCurrentPropertyValue(KLAPPBAR)) and c.Element.GetCurrentPropertyValue(KLAPPSTAND) in (0, 1, 2)
        if typ == "tabitem":
            for _ in range(20):
                if (c := c.GetParentControl()) is None or _typ(c) == "window":
                    return True
                if _typ(c) == "document":
                    return False
    except Exception:
        pass
    return False


def _lage(c, hwnd) -> Lage:
    prozess, titel = w.prozess_von(hwnd), w.titel_von(hwnd)
    if c is None:
        return Lage(prozess, titel, lesbar=False)
    try:
        if prozess.lower() in RAHMEN:  # Store-Apps wie WhatsApp laufen im Rahmen von ApplicationFrameHost
            innen = w.prozess_von_pid(c.ProcessId)
            prozess = innen or prozess
        name, typ, passwort = c.Name or "", _typ(c), _passwort(c)
        sichtbar = wert = ""
        if typ in KNOPFARTIG:
            try:
                sichtbar = _sichtbar(c)
            except Exception:  # Kinder nicht lesbar: der Name allein gilt wie bisher
                sichtbar = ""
            if not benannt(name) and not benannt(sichtbar):
                name, sichtbar = _ohne_namen(c, name)
        elif typ in ("edit", "combobox") and not passwort and (ADRESSFELD.search(glatt(name)) or dateifeld(Lage(prozess, titel, name, typ))):
            wert = _wert(c)
        try:
            nr = _kennung(c)
        except Exception:  # dann weiss er nach einer Karte nur nicht, ob es noch dasselbe Element ist
            nr = ()
        return Lage(prozess, titel, name, typ, passwort, sichtbar=sichtbar, wert=wert, nr=nr, nur_ansicht=_nur_ansicht(c, typ))
    except Exception:  # COM-Fehler: Programm antwortet nicht. Dann gilt es als nicht lesbar, und der Pförtner fragt
        return Lage(prozess, titel, lesbar=False)


def _vorn():
    """Das vordere Fenster. Beim Wechsel (ein Dialog geht zu) nennt Windows einen Augenblick lang gar keines; das ist kein anderes Programm, also sieht er gleich nochmals nach."""
    ende = time.perf_counter() + 0.3
    while not (hwnd := w.user32.GetForegroundWindow()) and time.perf_counter() < ende:
        time.sleep(0.01)
    return hwnd


def _pid(hwnd) -> int:
    pid = w.DWORD(0)
    w.user32.GetWindowThreadProcessId(hwnd, w.C.byref(pid))
    return pid.value


# -- Was liegt an dieser Stelle? ---------------------------------------------------------------------------------------------------
BEDIENBAR = KNOPFARTIG - {"image"} | {"edit", "combobox", "checkbox", "radiobutton", "listitem", "treeitem"}
SUCHE_S = 0.4  # so lange sucht er höchstens vom Fenster aus


def _ist_desktop(c) -> bool:
    return (getattr(c, "ClassName", "") or "") == "#32769" or _typ(c) == "pane" and re.fullmatch(r"desktop \d+", (c.Name or "").strip().lower()) is not None


def _innerste(c, x: int, y: int, ende: float, tiefe: int = 0) -> list:
    """Die innersten Elemente unter c an dieser Stelle; mehrere, wenn dort etwas übereinanderliegt."""
    aus, kind = [], c.GetFirstChildControl()
    while kind is not None:
        if time.perf_counter() > ende or tiefe > 60:
            raise TimeoutError
        r = kind.BoundingRectangle
        if r.left <= x < r.right and r.top <= y < r.bottom and not kind.IsOffscreen:
            aus += _innerste(kind, x, y, ende, tiefe + 1)
        kind = kind.GetNextSiblingControl()
    return aus or [c]


def _bedienbares(c):
    """Der Knopf oder das Feld, zu dem c gehört, sonst None."""
    for _ in range(6):
        if c is None or _typ(c) in ("window", "document"):
            return None
        if _typ(c) in BEDIENBAR:
            return c
        c = c.GetParentControl()
    return None


def _bei(x: int, y: int, hwnd):
    """Das Element an dieser Stelle. Über manchen Programmen (WhatsApp, Protokoll seit 21.12.) nennt Windows nur den ganzen Desktop: Dann sucht er vom Fenster aus. Liegt dort
    zweierlei übereinander, oder dauert es zu lange, kommt das Fenster selbst zurück, denn geraten hiesse vielleicht: der falsche Knopf."""
    c = _auto().ControlFromPoint(x, y)
    if c is None or not _ist_desktop(c):
        return c
    fenster = _auto().ControlFromHandle(hwnd)
    if fenster is None:
        return c
    try:
        ende = time.perf_counter() + SUCHE_S
        alle = _innerste(fenster, x, y, ende)
        for h in _webfenster(hwnd) if all(map(_hohl, alle)) else ():  # die Hülle nennt hier nichts: in dem Fenster darin nachsehen, in dem die Webseite steckt
            if (innen := _auto().ControlFromHandle(h)) is not None and not all(map(_hohl, dort := _innerste(innen, x, y, ende))):
                alle = dort
                break
        knoepfe = {_kennung(k): k for k in map(_bedienbares, alle) if k is not None}
    except Exception:
        return fenster
    return next(iter(knoepfe.values())) if len(knoepfe) == 1 else alle[-1] if not knoepfe else fenster


def _darum_herum(c):
    """Ein Bild oder Text im Knopf: den Knopf darum herum nehmen, sonst hiesse "Senden" nur "Symbol"."""
    for _ in range(6):
        if c is None or _typ(c) in ("button", "splitbutton", "menuitem", "hyperlink", "edit", "checkbox", "listitem", "tabitem", "window", "document"):
            break
        eltern = c.GetParentControl()
        if eltern is None or _typ(eltern) not in ("button", "splitbutton", "menuitem", "hyperlink", "listitem", "text", "group", "image", "custom", "pane", "edit"):
            break
        c = eltern  # auch bis zum Textfeld: Ein Absatz darin heisst sonst nur "group", und ein Klick zurück in den eigenen Text sähe aus wie einer auf einen unbekannten Knopf
    return c


def _ungefaehr(c) -> bool:
    """Eine Fläche statt eines Knopfs, in einem Programm aus Webteilen: Chromium fragt an jeder neuen Stelle erst nebenher die Seite und antwortet so lange nur ungefähr. Am 23.12. zählte in Discord
    darum zweimal ein Countdown auf einen Knopf ohne Namen herunter, und danach war es "ein anderes Ziel"."""
    try:
        return (_hohl(c) or _typ(c) in ("list", "tree", "toolbar")) and (c.FrameworkId or "") == "Chrome"
    except Exception:
        return False


def _genauer(x: int, y: int, hwnd):
    """Fragt an derselben Stelle nach, bis dort ein Knopf oder Feld steht; None, wenn es bei der Fläche bleibt."""
    ende = time.perf_counter() + NACHFRAGE_S
    while time.perf_counter() < ende:
        time.sleep(0.02)
        try:
            if (c := _darum_herum(_bei(x, y, hwnd))) is not None and not _ungefaehr(c):
                return c
        except Exception:  # eben umgebaut
            continue
    return None


def lage_bei(x: int, y: int) -> Lage:
    hwnd = w.wurzel(w.user32.WindowFromPoint(w.POINT(x, y)))
    if hwnd in EIGENE_HWNDS:
        return KONSOLE
    if _pid(hwnd) in APP_PIDS:
        return APP
    if _pid(hwnd) in EIGENE_PIDS:
        return Lage("dirigent", "eigenes Fenster", lesbar=False)  # die Figur verdeckt das Ziel: im Zweifel fragen
    try:
        c, genau = _bei(x, y, hwnd), False
        if c is not None and _typ(c) in ("document", "pane"):
            time.sleep(0.15)  # Webansichten bauen ihren Baum für Windows erst beim ersten Fragen auf
            c, genau = _bei(x, y, hwnd) or c, True
        elif c is not None and _schlief(c, hwnd):  # Discord nannte beim ersten Fragen eine namenlose "group", drei Sekunden später dort das Textfeld (Protokoll 21.12.)
            ende, genau = time.perf_counter() + AUFWACH_S, True
            while time.perf_counter() < ende:
                time.sleep(0.05)
                if (c := _bei(x, y, hwnd) or c) is not None and not _hohl(c):
                    break
        if c is not None and c.ProcessId in APP_PIDS:
            return APP
        if c is not None and c.ProcessId in EIGENE_PIDS:
            return Lage("dirigent", "eigenes Fenster", lesbar=False)
        c = _darum_herum(c)
        if c is not None and _ungefaehr(c) and not (_leer_hier and _leer_hier[0] == (hwnd, x, y) and time.perf_counter() - _leer_hier[1] < LEER_S):
            c = (None if genau else _genauer(x, y, hwnd)) or c
            _leer_hier[:] = [(hwnd, x, y), time.perf_counter()]
    except Exception:
        c = None
    return _lage(c, hwnd)


def lage_flink(x: int, y: int) -> Lage:
    """Wie lage_bei, für Reflexe: Dort wartet niemand 0.15 s auf eine Webansicht. Nennt Windows zuerst nur eine Fläche, fragt er kurz nach (Chromium antwortet an einer neuen Stelle zuerst ungefähr);
    bleibt es dabei, ist es wohl eine Zeichenfläche. UNGEPRÜFT UNTER WINDOWS, wie lange das dauert ("Prüf dich", Prüfung reflex)."""
    hwnd = w.wurzel(w.user32.WindowFromPoint(w.POINT(x, y)))
    if hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS:
        return lage_bei(x, y)
    c = None
    for pause in (0.0, 0.015, 0.02, 0.03):
        time.sleep(pause)
        try:
            c = _darum_herum(_bei(x, y, hwnd))
        except Exception:  # eben umgebaut
            continue
        if c is not None and not _ungefaehr(c):
            break
    try:
        if c is not None and c.ProcessId in APP_PIDS | EIGENE_PIDS:
            return lage_bei(x, y)
    except Exception:
        c = None
    return _lage(c, hwnd)


def _fokus(hwnd) -> tuple[Lage, object]:
    if hwnd in EIGENE_HWNDS:
        return KONSOLE, None
    if _pid(hwnd) in APP_PIDS | EIGENE_PIDS:  # über die Prozessnummer: das eigene Fenster heisst python.exe
        return APP, None
    try:
        c = _auto().GetFocusedControl()
    except Exception:
        c = None
    return _lage(c, hwnd), c


def lage_fokus() -> Lage:
    return _fokus(_vorn())[0]


def schreibstelle() -> tuple[int, int, int, int] | None:
    """Wo der Nutzer gerade schreibt, in echten Pixeln: der Textcursor, sonst das Eingabefeld, in dem er ist. None: Er ist in keinem, oder es ist so gross wie das Dokument, dann weiss man
    nicht, wo darin. Kann warten, darum nie aus der Tastenschleife. NOCH NIE UNTER WINDOWS GELAUFEN."""
    hwnd = _vorn()
    if hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS:
        return None
    if (r := w.textcursor()) is not None:
        return r

    def lies():
        c = _auto().GetFocusedControl()
        q = c.BoundingRectangle if c is not None and _typ(c) in EDIT_TYPEN else None
        return (q.left, q.top, q.right, q.bottom) if q is not None and 0 < q.bottom - q.top <= 260 and q.right > q.left else None
    return _mit_frist("schreibstelle", lies, 0.5)


def feld_fokus() -> tuple[Lage, str] | None:
    """Das gerade benutzte Eingabefeld und was darin steht. Nur während der Nutzer einen Ablauf vormacht (ablaeufe.Aufnahme). Passwort- und
    Kartenfelder kommen ohne Inhalt zurück: Die Aufnahme verwirft dann, was sie sich aus demselben Feld gemerkt hat, als es noch offen war."""
    hwnd = w.user32.GetForegroundWindow()
    lage, c = _fokus(hwnd)  # nur einmal fragen: Lage und Wert müssen vom selben Element sein
    if c is None or lage.typ not in ("edit", "combobox") or not lage.lesbar:
        return None
    if geschuetzt(lage):
        return lage, ""
    try:
        wert = _wert(c)[:400]
        if _passwort(c):  # beim Lesen verdeckt worden (das Auge-Symbol)
            return replace(lage, passwort=True), ""
        # inzwischen ein anderes Fenster vorn oder das Feld verdeckt geworden: dann passt der Titel nicht mehr
        return (lage, wert) if w.user32.GetForegroundWindow() == hwnd else None
    except Exception:
        return None


# -- Steht das Getippte noch da? ---------------------------------------------------------------------------------------------
def _kennung(c) -> tuple:
    return tuple(c.Element.GetRuntimeId())


def _seite(c, sekunden: float = 0.04) -> tuple:
    """Kennung der äussersten Webseite um dieses Element (ein Eingabefeld kann in einem Rahmen darin stecken); () heisst nicht sicher bekannt."""
    aussen, ende = (), time.perf_counter() + sekunden  # time.monotonic springt unter Windows um 15.6 ms: Für so kurze Fristen zu grob
    while c is not None:
        if time.perf_counter() > ende:
            return ()
        if _typ(c) == "document":
            aussen = _kennung(c)
        c = c.GetParentControl()
    return aussen


def seite_bei(x: int, y: int) -> tuple:
    """Welche Webseite liegt dort (seiten.py)? Gefragt wird nur, wenn sonst eine Karte käme: Darum darf es etwas dauern."""
    return _seite(_bei(x, y, w.wurzel(w.user32.WindowFromPoint(w.POINT(x, y)))), 0.25)


def seite_vorn(frist_s: float = 0.6) -> tuple:
    """Dasselbe dort, wo der Cursor steht."""
    try:
        return _mit_frist("seite", lambda: _seite(_auto().GetFocusedControl(), frist_s), frist_s) or ()
    except Exception:
        return ()


def feld_spur(text: str) -> Spur | None:
    """Gleich nach dem Tippen: in welchem Feld es steht. None, wenn Windows es nicht sagt."""
    try:
        c = _auto().GetFocusedControl()
        if c is None or _passwort(c):
            return None
        r = c.BoundingRectangle
        ende = "".join(glatt(text).split())[-20:]
        return Spur(_kennung(c), _seite(c), w.titel_von(w.user32.GetForegroundWindow()), ((r.left + r.right) // 2, (r.top + r.bottom) // 2),
                    bool(ende) and ende in "".join(glatt(_wert(c)).split()))
    except Exception:
        return None


def entwuerfe(spuren: list[Spur], x: int, y: int) -> tuple[list[Spur], list[Spur]]:
    """Zu einem Klick bei x, y: welche dieser Felder dort noch Text haben könnten, und welche sicher leer sind. "Auf einer anderen Seite" gilt nur, wenn die
    Kennung der Seite und ihr Titel beide andere sind: Manche Seiten legen den Entwurf nach dem Neuladen wieder ins Feld."""
    hwnd = w.wurzel(w.user32.WindowFromPoint(w.POINT(x, y)))
    seite, titel = _seite(_bei(x, y, hwnd), 0.12), titel_kern(w.titel_von(hwnd))  # beim Klick mehr Zeit als beim Tippen: Sonst kostet es eine Karte
    da, leer = [], []
    for spur in spuren:
        if spur.lesbar and _leer(spur):
            leer.append(spur)
        elif not (seite and spur.seite and seite != spur.seite and titel != titel_kern(spur.titel)):
            da.append(spur)
    return da, leer


def terminal() -> tuple[tuple, str] | None:
    """Das Terminal im Fokus: seine Kennung (jeder Tab hat eine eigene) und was darin zu sehen ist. None, wenn Windows es nicht sagt."""
    try:
        c = _auto().GetFocusedControl()
        return _kennung(c), "\n".join(b.GetText(-1) for b in c.GetPattern(10014).GetVisibleRanges())[-20000:]  # 10014: TextPattern
    except Exception:
        return None


HAT_WERT, GEHEIM = 30043, 30019  # sagt Windows, was im Feld steht? Ist es ein Passwortfeld?
# Daran sieht man, dass schon etwas angehängt ist, auch wenn kein Text dasteht
ANGEHAENGT = re.compile(r"\b(?:anhang|anlage|datei|bild|attachment|file|image|upload)\w* (?:entfernen|bearbeiten|remove)\b|\bremove (?:attachment|file|image|upload)|\bmodify attachment|"
                        r"\d+\s(?:\w+ )?(?:elemente?|dateien|datei|items?|files?|fotos?|photos?)\b.*\b(?:senden|send)\b|\b(?:sprachnachricht|voice message) (?:senden|löschen)\b|\b(?:send|delete) voice message\b")


def entwurf(frist_s: float = 0.6) -> bool | None:
    """Steht vorn in einem Textfeld etwas, das ein Klick abschicken könnte, oder ist etwas angehängt? False: Jedes Feld ist leer. Suchfelder zählen nicht. None: Das ist nicht
    sicher zu sehen, dann bleibt es bei der Karte, auch wo Windows gar kein Feld nennt: Dann steht der Text vielleicht in einer Fläche, die nur nicht so heisst. NOCH NIE UNTER WINDOWS GELAUFEN."""
    hwnd = _vorn()
    if hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS:
        return None

    def lies() -> bool | None:
        auto = _auto()
        dienst, (alle, wo) = _dienst(), _innerer_bestand(hwnd)
        wurzel = auto.ControlFromHandle(wo)
        if wurzel is None or len(alle) < WENIG:  # so wenig zeigt nur ein Programm, das Windows nichts sagt
            return None
        if any(e.sichtbar and ANGEHAENGT.search(glatt(e.name)) for e in alle):
            return True
        text = dienst.CreatePropertyCondition(30003, 50020)
        felder = wurzel.Element.FindAll(NACHKOMMEN, dienst.CreateOrCondition(dienst.CreatePropertyCondition(30003, 50004), dienst.CreatePropertyCondition(30003, 50003)))
        prozess, titel, unklar, gesehen = w.prozess_von(hwnd), w.titel_von(hwnd), False, False
        for i in range(felder.Length if felder else 0):
            f = felder.GetElement(i)
            feld = Lage(prozess, titel, f.CurrentName or "", ARTEN.get(f.CurrentControlType, ""))
            if f.CurrentIsOffscreen or sucht(feld) or f.GetCurrentPropertyValue(GEHEIM):
                continue
            gesehen = True
            if glatt(str(f.GetCurrentPropertyValue(WERT) or "")):
                return True
            innen = f.FindAll(NACHKOMMEN, text)  # nennt das Programm den Inhalt nicht als Wert, steht er vielleicht als Text darin; der Platzhalter heisst wie das Feld
            if any((t := glatt(innen.GetElement(k).CurrentName or "")) and t not in glatt(feld.element) for k in range(min(innen.Length if innen else 0, 20))):
                return True
            unklar = unklar or not f.GetCurrentPropertyValue(HAT_WERT)
        return False if gesehen and not unklar else None
    try:
        return _mit_frist("entwurf", lies, frist_s)
    except Exception:
        return None


def feld_nah(x: int, y: int, frist_s: float = 0.3) -> bool | None:
    """Liegt diese Stelle bei einem Textfeld, also dort, wo der Knopf zum Senden sitzt (rechts davon oder darunter)? Suchfelder zählen nicht. None: Windows nennt hier kein Feld. Gefragt wird nur, wenn sonst eine
    Karte käme. NOCH NIE UNTER WINDOWS GELAUFEN."""
    hwnd = _vorn()

    def lies() -> bool | None:
        alle, _ = _innerer_bestand(hwnd)
        prozess, titel = w.prozess_von(hwnd), w.titel_von(hwnd)
        felder = [e.rechteck for e in alle if e.typ in ("edit", "combobox") and e.sichtbar and not sucht(Lage(prozess, titel, e.name, e.typ))]
        return any(l - 60 <= x <= r + 300 and o - 120 <= y <= u + 160 for l, o, r, u in felder) if felder else None
    try:
        return _mit_frist("feld_nah", lies, frist_s)
    except Exception:
        return None


def adresse_vorn(frist_s: float = 0.6) -> str:
    """Der Rechner in der Adresszeile des Browsers vorn ("claude.ai", siehe verlangt.ki_rechner), "": Das sagt Windows nicht. NOCH NIE UNTER WINDOWS GELAUFEN; dieselbe Frage stellt ton.py schon länger."""
    from .ton import windows_seite
    from .verlangt import ki_rechner
    hwnd = _vorn()
    try:
        s = _mit_frist("adresse", lambda: windows_seite(SimpleNamespace(hwnd=hwnd)), frist_s)
        return ki_rechner(s.adresse, getattr(s, "weg", "")) if s else ""
    except Exception:
        return ""


def fokus_drin(frist_s: float = 0.25) -> Lage | None:
    """Nennt Windows als Fokus nur eine Fläche (WhatsApp, Protokoll seit 20.12.), steht das Feld im Fenster darin: Welches ist es? None: Das sagt Windows nicht. NOCH NIE UNTER WINDOWS GELAUFEN."""
    hwnd = _vorn()

    def lies() -> Lage | None:
        auto = _auto()
        hier = _dienst().CreatePropertyCondition(HAT_FOKUS, True)
        for h in _webfenster(hwnd):
            wurzel = auto.ControlFromHandle(h)
            e = wurzel.Element.FindFirst(NACHKOMMEN, hier) if wurzel is not None else None
            if e and (typ := ARTEN.get(e.CurrentControlType, "")) in EDIT_TYPEN:
                return Lage(w.prozess_von(hwnd), w.titel_von(hwnd), e.CurrentName or "", typ, bool(e.CurrentIsPassword))
        return None
    try:
        return _mit_frist("fokus_drin", lies, frist_s)
    except Exception:
        return None


ZUOBERST = re.compile(r"(?:höchste|beste) übereinstimmung|best match")


def startsuche(frist_s: float = 0.4) -> tuple[str | None, str | None] | None:
    """(was in der Suche von Windows steht, was Enter dort startet: "Discord, App"), je None, wenn Windows es nicht sagt; None: Vorn ist nicht die Suche. Der oberste Treffer ist der ausgewählte, sonst der unter
    "Höchste Übereinstimmung". So beschreibt Microsoft die Suche für Vorleseprogramme; NOCH NIE UNTER WINDOWS GELAUFEN."""
    hwnd = _vorn()
    if w.prozess_von(hwnd).lower() not in STARTSUCHE:
        return None

    def lies() -> tuple[str | None, str | None]:
        c = _auto().GetFocusedControl()
        text = str(c.GetValuePattern().Value or "") if c is not None and _typ(c) in EDIT_TYPEN and not _passwort(c) else None
        alle = [e for e in _innerer_bestand(hwnd)[0] if e.sichtbar and e.typ in ("listitem", "dataitem", "treeitem", "button") and benannt(e.name)]
        gewaehlt = [e for e in alle if e.gewaehlt]
        oben = [e for e in alle if ZUOBERST.search(glatt(e.gruppe))]
        treffer = gewaehlt[0] if len(gewaehlt) == 1 else min(oben, key=lambda e: e.y) if oben and not gewaehlt else None
        return text, " ".join(treffer.name.split())[:200] if treffer is not None else None
    try:
        return _mit_frist("startsuche", lies, frist_s) or (None, None)
    except Exception:
        return None, None


def _leer(spur: Spur) -> bool:
    try:
        c = _bei(*spur.mitte, w.wurzel(w.user32.WindowFromPoint(w.POINT(*spur.mitte))))
        for _ in range(8):
            if c is None:
                return False
            if _kennung(c) == spur.feld:
                return not glatt(str(c.GetValuePattern().Value or "")).strip()  # Discord lässt im leeren Feld ein unsichtbares Zeichen stehen
            c = c.GetParentControl()
    except Exception:
        pass
    return False


def lage_vorn() -> Lage:
    hwnd = _vorn()
    if hwnd in EIGENE_HWNDS:
        return KONSOLE
    return APP if _pid(hwnd) in APP_PIDS | EIGENE_PIDS else Lage(w.prozess_von(hwnd), w.titel_von(hwnd))


def elemente(hoechstens: int = 400, sekunden: float = 1.2) -> list[Element]:
    """Knöpfe, Felder, Links und Einträge des vorderen Fensters. Windows gibt sie in einem Aufruf (umschau); nur wenn das nicht geht, holt er sie einzeln: Das endet nach `sekunden`, nach 150 Stück und
    in Tiefe 25, und in Discord oder WhatsApp fehlte darum die Hälfte."""
    if (alle := umschau(sekunden)):
        return [e for e in alle if e.an and e.sichtbar and e.typ in BEDIENT | VIELLEICHT][:hoechstens]
    auto, aus, ende = _auto(), [], time.monotonic() + sekunden
    wurzel = auto.ControlFromHandle(w.user32.GetForegroundWindow())
    if wurzel is None:
        return aus
    for c, _tiefe in auto.WalkControl(wurzel, includeTop=False, maxDepth=25):
        if time.monotonic() > ende or len(aus) >= min(hoechstens, 150):
            break
        try:
            if c.ControlTypeName in INTERESSANT and not c.IsOffscreen and c.IsEnabled:
                r = c.BoundingRectangle
                if r.right > r.left and r.bottom > r.top:
                    aus.append(Element(_typ(c), c.Name or "", (r.left + r.right) // 2, (r.top + r.bottom) // 2, (r.left, r.top, r.right, r.bottom)))
        except Exception:
            continue  # Element ist inzwischen weg
    return aus


def markierung() -> str:
    """Markierter Text aus dem Element im Fokus oder einem seiner Eltern."""
    try:
        c = _auto().GetFocusedControl()
        for _ in range(6):
            if c is None:
                return ""
            muster = c.GetPattern(10014)  # TextPattern
            if muster:
                text = "\n".join(b.GetText(-1) for b in muster.GetSelection())
                if text.strip():
                    return text
            c = c.GetParentControl()
    except Exception:
        return ""
    return ""


# -- Gezielt nach einem Namen suchen (folge.py). Lief am 23.12. auf dem PC ("Prüf dich"). Geht etwas davon nicht, kommt None, und die Folge sucht mit `elemente` --------
ARTEN = {50000: "button", 50002: "checkbox", 50003: "combobox", 50004: "edit", 50005: "hyperlink", 50006: "image", 50007: "listitem", 50011: "menuitem", 50013: "radiobutton", 50015: "slider",
         50019: "tabitem", 50020: "text", 50024: "treeitem", 50025: "custom", 50026: "group", 50029: "dataitem", 50030: "document", 50031: "splitbutton", 50033: "pane", 50035: "headeritem",
         50008: "list", 50009: "menu", 50010: "menubar", 50018: "tab", 50021: "toolbar", 50023: "tree", 50032: "window", 50037: "titlebar"}
NAME, NACHKOMMEN, GROSS_KLEIN, TEIL = 30005, 4, 1, 2  # UIA_NamePropertyId, TreeScope_Descendants, PropertyConditionFlags IgnoreCase und MatchSubstring


def _menues(hwnd) -> list:
    """Aufgeklappte Menüs und Listen sind für Windows eigene Fenster ohne Titel, desselben Programms."""
    pid = _pid(hwnd)
    return [f.hwnd for f in w.alle_fenster(ohne_titel=True) if f.hwnd != hwnd and not f.titel and not f.klein and _pid(f.hwnd) == pid]


def suche(name: str, hoechstens: int = 60, daneben=()) -> list[Element] | None:
    """Was im vorderen Fenster und in seinen offenen Menüs diesen Namen hat oder enthält. Windows sucht selbst (FindAll), das geht viel schneller, als jedes
    Element einzeln zu holen. daneben: stattdessen in diesen Fenstern. None: Es ging nicht."""
    hwnd = w.user32.GetForegroundWindow()
    if not name or hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS:
        return []
    try:
        auto, dienst, aus, umschalter = _auto(), _dienst(), [], bool(paar(name))
        bedingung = dienst.CreatePropertyConditionEx(NAME, name, GROSS_KLEIN | TEIL)
        for anders in {name.replace("ss", "ß"), name.replace("ß", "ss")} - {name}:  # Claude schreibt "Schliessen", Windows "Schließen"
            bedingung = dienst.CreateOrCondition(bedingung, dienst.CreatePropertyConditionEx(NAME, anders, GROSS_KLEIN | TEIL))
        for h in daneben or [*_menues(hwnd), hwnd]:
            wurzel = auto.ControlFromHandle(h)
            funde = wurzel.Element.FindAll(NACHKOMMEN, bedingung) if wurzel is not None else None
            for i in range(min(funde.Length if funde else 0, hoechstens)):
                try:
                    e = funde.GetElement(i)
                    r = e.CurrentBoundingRectangle
                    aus.append(Element(ARTEN.get(e.CurrentControlType, ""), e.CurrentName or "", (r.left + r.right) // 2, (r.top + r.bottom) // 2, (r.left, r.top, r.right, r.bottom),
                                       bool(e.CurrentIsEnabled), not e.CurrentIsOffscreen and r.right > r.left and r.bottom > r.top,
                                       schalter=_schalter(e.GetCurrentPropertyValue) if umschalter and len(aus) < 8 else None))  # ist er schon stumm? Nur bei "Mute" und dergleichen, sonst kostete es jeden Klick Zeit
                except Exception:
                    continue  # inzwischen weg
        return aus
    except Exception:
        return None


# -- Alles auf einmal, mit dem, was Windows ausser dem Namen noch weiss (knoepfe.py). NOCH NIE UNTER WINDOWS GELAUFEN: Geht es nicht, kommt None ---------------------------
ANKLICKBAR = (50000, 50002, 50003, 50004, 50005, 50007, 50011, 50013, 50015, 50019, 50024, 50030, 50031)
BEDIENT = frozenset(ARTEN[n] for n in ANKLICKBAR)
VIELLEICHT = frozenset({"image", "custom", "group"})  # nur, wenn ein Klick dort etwas auslöst; ohne Namen nur bis KLEIN Pixel Fläche, sonst ist es die halbe Seite
KLEIN = 40_000
BEREICHE = (50008, 50009, 50018, 50021, 50023, 50026, 50033)
BENANNTE_BEREICHE = frozenset(ARTEN[n] for n in BEREICHE)
RECHTECK, AN, WEG, KENNUNG, KLASSE, HILFE, KUERZEL, ZUGRIFF, FRAMEWORK, AUSLOESBAR = 30001, 30010, 30022, 30011, 30012, 30013, 30006, 30007, 30024, 30031
UMSCHALTBAR, UMGESCHALTET, WAEHLBAR, GEWAEHLT, BESCHREIBUNG, ALTE_BESCHREIBUNG = 30041, 30086, 30036, 30079, 30159, 30094
WERT = 30045  # was in einem Feld steht
EINTRAEGE_MAX = 60  # so viele Unterhaltungen der Liste vergleicht er mit dem, was oben steht
UMSCHAU_S, UMSCHAU_MAX = 1.5, 1500  # so lange wartet er höchstens darauf; so viele Elemente liest er
NACHFRAGE_S = 0.12  # so lange fragt er an einer Stelle nach, an der Chromium zuerst nur eine Fläche nennt
LEER_S = 0.8  # und bleibt es dabei, so lange nicht nochmals: Ein Handgriff sieht dort mehrmals hin
_leer_hier: list = []  # [(Fenster, x, y), wann]
AUFWACH_S = 0.35  # so lange baut ein Programm aus Webteilen höchstens an der Stelle unter der Maus, nur beim ersten Klick in ein Fenster
WENIG, NACHWACHS_S = 6, 1.0  # nennt ein solches Programm weniger als das, ist sein Baum noch nicht da
_wach: dict[int, float] = {}  # Fenster, die schon einmal gefragt wurden, und seit wann
_duenn: set[int] = set()  # hier kam auch nach dem Warten kaum etwas (Spotify nennt nur sein Fenster): kein zweites Mal warten
_laeuft: dict[str, threading.Thread] = {}


def _dienst():
    from uiautomation.uiautomation import _AutomationClient
    return _AutomationClient.instance().IUIAutomation


def _hilfe(wert) -> str:
    """Hilfetext, sonst Beschreibung. wert: liest eine Eigenschaft nach ihrer Nummer; was dieses Windows nicht kennt, fehlt einfach."""
    for nr in (HILFE, BESCHREIBUNG, ALTE_BESCHREIBUNG):
        try:
            text = " ".join(str(wert(nr) or "").split())
        except Exception:
            continue
        if benannt(text):
            return text[:200]
    return ""


def _schalter(wert) -> bool | None:
    """Zuerst, ob es überhaupt ein Umschalter ist: Sonst meldet Windows trotzdem einen Wert."""
    try:
        return {0: False, 1: True}.get(wert(UMGESCHALTET)) if wert(UMSCHALTBAR) else None
    except Exception:
        return None


def _hohl(c) -> bool:
    """Eine Hülle ohne Namen: Mehr nennt ein Programm aus Webteilen beim ersten Fragen oft nicht."""
    return _typ(c) in ("group", "custom", "document", "pane", "") and not benannt(c.Name)


def _schlief(c, hwnd) -> bool:
    """Wurde dieses Fenster eben zum ersten Mal gefragt, und nennt es darum nur eine Hülle? Nur einmal je Fenster: Danach heisst eine Hülle, dass dort wirklich nichts ist, und jeder Klick bliebe sonst hängen."""
    if hwnd in _wach and time.perf_counter() - _wach[hwnd] > AUFWACH_S:
        return False
    _merke_wach(hwnd)
    try:
        return _hohl(c) and (c.FrameworkId or "") == "Chrome"
    except Exception:  # nur für den zweiten Blick: Der erste gilt trotzdem
        return False


def _merke_wach(hwnd) -> None:
    if len(_wach) > 300:
        _wach.clear()
    _wach.setdefault(hwnd, time.perf_counter())


def _klasse_von(hwnd) -> str:
    puffer = w.C.create_unicode_buffer(128)
    w.user32.GetClassNameW(w.C.c_void_p(hwnd), puffer, 128)
    return puffer.value


def _webfenster(hwnd) -> list:
    """Die Fenster im Fenster, in denen ein Chromium steckt (WhatsApp, neues Teams). Von aussen nennt Windows dort manchmal nur die Hülle."""
    aus = []

    def eines(h, _):
        if _klasse_von(h).startswith(("Chrome_WidgetWin", "Chrome_RenderWidget")):
            aus.append(h)
        return 1
    try:
        w.user32.EnumChildWindows(w.C.c_void_p(hwnd), w.ENUM(eines), 0)
    except Exception:
        return []
    return aus[:4]


def _aus_webteilen(hwnd) -> bool:
    try:
        return _klasse_von(hwnd).startswith("Chrome_WidgetWin") or bool(_webfenster(hwnd))
    except Exception:
        return False


def wecke() -> None:
    """Programme aus Webteilen (Discord, WhatsApp, Slack, jeder Browser) nennen ihre Knöpfe erst, nachdem jemand gefragt hat. Also fragt er früh, in einem eigenen Faden: während der Nutzer noch spricht, und
    gleich nachdem er ein Fenster geholt hat. Je Fenster einmal; kehrt sofort zurück und wirft nie."""
    try:
        hwnd = w.user32.GetForegroundWindow()
        if not hwnd or hwnd in _wach or hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS or not _aus_webteilen(hwnd):
            return
        _merke_wach(hwnd)

        def frage():
            try:
                bedingung = _dienst_im_faden().CreatePropertyCondition(NAME, "\ue000")  # diesen Namen gibt es nicht: Er geht einmal durch alles und bringt nichts mit
                for h in (hwnd, *_webfenster(hwnd)):
                    if (c := _auto().ControlFromHandle(h)) is not None:
                        c.Element.FindFirst(NACHKOMMEN, bedingung)
            except Exception:
                pass
        threading.Thread(target=frage, daemon=True, name="wecken").start()
    except Exception:
        pass


def _dienst_im_faden():
    _auto()  # COM gilt je Faden
    return _dienst()


def _mit_frist(was: str, tue, frist_s: float):
    """In einem eigenen Faden: Ein Aufruf in ein fremdes Programm lässt sich nicht abbrechen. None, wenn es nicht ging oder zu lange dauert; hängt noch einer, kommt kein zweiter dazu."""
    if (alt := _laeuft.get(was)) is not None and alt.is_alive():
        return None
    kasten: list = []

    def los():
        try:
            kasten.append(tue())
        except Exception:
            pass
    faden = _laeuft[was] = threading.Thread(target=los, daemon=True, name=was)
    faden.start()
    faden.join(frist_s)
    return kasten[0] if kasten else None


def dateiname(frist_s: float = 0.5) -> str:
    """Was im Fenster vorn unter "Dateiname" steht, bevor er dort auf "Speichern" klickt; "": Das sagt Windows nicht. NOCH NIE UNTER WINDOWS GELAUFEN."""
    def lies() -> str:
        auto, dienst = _auto(), _dienst()
        bedingung = dienst.CreateOrCondition(*(dienst.CreatePropertyConditionEx(NAME, n, GROSS_KLEIN | TEIL) for n in ("Dateiname", "File name")))
        funde = auto.ControlFromHandle(_vorn()).Element.FindAll(NACHKOMMEN, bedingung)
        return next((str(v) for i in range(funde.Length) if ARTEN.get((e := funde.GetElement(i)).CurrentControlType, "") in ("edit", "combobox") and (v := e.GetCurrentPropertyValue(WERT))), "")
    return _mit_frist("dateiname", lies, frist_s) or ""


def _bedingung(dienst):
    """Alles, was sich bedienen lässt, dazu benannte Bereiche: Aus ihnen kommt die Gruppe."""
    art = lambda nr: dienst.CreatePropertyCondition(30003, nr)  # noqa: E731
    oder = lambda alle: functools.reduce(dienst.CreateOrCondition, alle)  # noqa: E731
    bereiche = dienst.CreateAndCondition(oder([art(n) for n in BEREICHE]), dienst.CreateNotCondition(dienst.CreatePropertyCondition(NAME, "")))
    return dienst.CreateOrCondition(oder([art(n) for n in ANKLICKBAR] + [dienst.CreatePropertyCondition(AUSLOESBAR, True)]), bereiche)


def _vorrat(dienst):
    nur = dienst.CreateCacheRequest()
    for nr in (30003, NAME, RECHTECK, AN, WEG, KENNUNG, KLASSE, HILFE, KUERZEL, ZUGRIFF, FRAMEWORK, AUSLOESBAR, UMSCHALTBAR, UMGESCHALTET, WAEHLBAR, GEWAEHLT, BESCHREIBUNG, ALTE_BESCHREIBUNG):
        try:
            nur.AddProperty(nr)
        except Exception:  # ein älteres Windows kennt nicht alle
            pass
    return nur


def _element(e, wert) -> tuple[Element, bool, bool]:
    """(Element, aus Webteilen, löst ein Klick etwas aus). wert: liest eine Eigenschaft, aus dem Vorrat oder frisch."""
    def text(nr) -> str:
        try:
            return str(wert(nr) or "")
        except Exception:
            return ""
    r = e.CachedBoundingRectangle
    typ, name = ARTEN.get(e.CachedControlType, ""), e.CachedName or ""
    hilfe = _hilfe(wert)
    return Element(typ, name, (r.left + r.right) // 2, (r.top + r.bottom) // 2, (r.left, r.top, r.right, r.bottom), bool(e.CachedIsEnabled), not e.CachedIsOffscreen and r.right > r.left and r.bottom > r.top,
                   hilfe if hilfe != " ".join(name.split()) else "", text(KENNUNG)[:80], text(KLASSE)[:120], (text(KUERZEL) or text(ZUGRIFF))[:40], _schalter(wert),
                   bool(text(WAEHLBAR) == "True" and text(GEWAEHLT) == "True")), text(FRAMEWORK) == "Chrome", text(AUSLOESBAR) == "True"


def _bestand(hwnd) -> tuple[list[Element], bool]:
    """(alle Elemente dieses Fensters, besteht es aus Webteilen?) in einem einzigen Aufruf, samt ihren Eigenschaften: Einzeln geholt wäre jede ein Gang ins fremde Programm."""
    auto = _auto()
    dienst, wurzel = _dienst(), auto.ControlFromHandle(hwnd)
    if wurzel is None:
        return [], False
    funde = wurzel.Element.FindAllBuildCache(NACHKOMMEN, _bedingung(dienst), _vorrat(dienst))
    aus, bereiche, web, stumme = [], [], False, 0
    for i in range(min(funde.Length if funde else 0, UMSCHAU_MAX)):
        try:
            roh = funde.GetElement(i)
            e, chrome, ausloesbar = _element(roh, roh.GetCachedPropertyValue)
        except Exception:
            continue  # inzwischen weg
        web = web or chrome
        if e.typ not in BEDIENT:
            if benannt(e.name) and e.typ in BENANNTE_BEREICHE:
                bereiche.append(e)
            flaeche = (e.rechteck[2] - e.rechteck[0]) * (e.rechteck[3] - e.rechteck[1])
            if e.typ not in VIELLEICHT or not ausloesbar or not benannt(e.name) and flaeche > KLEIN:
                continue
        if e.sichtbar and not chrome and e.typ in ("button", "splitbutton") and not benannt(e.name) and not e.hilfe and stumme < 10:  # Chromium setzt den Namen selbst aus den Kindern zusammen, andere nicht
            stumme += 1
            try:
                e = replace(e, hilfe=_sichtbar(auto.Control.CreateControlFromElement(roh), 12, 0.03)[:80])
            except Exception:
                pass
        aus.append(e)
    titel = glatt(w.titel_von(hwnd))
    return [replace(e, gruppe=_gruppe(e, bereiche, titel)) for e in aus], web


def _gruppe(e: Element, bereiche: list[Element], titel: str) -> str:
    """Der kleinste benannte Bereich, in dem e liegt. Heisst er wie das Fenster, sagt er nichts."""
    l, o, r, u = e.rechteck
    um = [b for b in bereiche if b.rechteck[0] <= l and b.rechteck[1] <= o and b.rechteck[2] >= r and b.rechteck[3] >= u and b.name != e.name and glatt(b.name) not in titel]
    return min(um, key=lambda b: (b.rechteck[2] - b.rechteck[0]) * (b.rechteck[3] - b.rechteck[1])).name[:80] if um else ""


def _innerer_bestand(hwnd) -> tuple[list[Element], int]:
    """(alles Bedienbare, in welchem Fenster es steht): bei WhatsApp und ähnlichen das Fenster darin, wenn das äussere nichts nennt."""
    hier, wo = _bestand(hwnd)[0], hwnd
    for h in _webfenster(hwnd) if len(hier) < WENIG else ():
        try:
            if len(innen := _bestand(h)[0]) > len(hier):
                hier, wo = innen, h
        except Exception:
            continue
    return hier, wo


def _heisst_genau(dienst, namen):
    return functools.reduce(dienst.CreateOrCondition, [dienst.CreatePropertyConditionEx(NAME, n, GROSS_KLEIN) for n in namen])


def _spalte(eintraege: list[Element]) -> list[Element]:
    """Die Liste links: Was untereinander am selben linken Rand beginnt, die längste solche Reihe. Der Name der offenen Unterhaltung oben im Fenster steht daneben und gehört nicht dazu."""
    reihen: dict[int, list[Element]] = {}
    for e in eintraege:
        reihen.setdefault(next((x for x in reihen if abs(x - e.rechteck[0]) <= 6), e.rechteck[0]), []).append(e)
    if not reihen or len(reihe := max(reihen.values(), key=len)) < 2:
        return []
    links, rechts = min(e.rechteck[0] for e in reihe), max(e.rechteck[2] for e in reihe)
    return [e for e in eintraege if min(e.rechteck[2], rechts) - max(e.rechteck[0], links) > (e.rechteck[2] - e.rechteck[0]) // 2]


def unterhaltung(frist_s: float = UMSCHAU_S) -> dict | None:
    """Mit wem ist hier gerade ein Chat offen (empfaenger.py)? {"liste": [(Name, ausgewählt?)] links vom Textfeld, "oben": welche dieser Namen oben im Fenster nochmals stehen, "an": was in einer
    Mail im Feld "An" steht}. None: Es ging nicht. NOCH NIE UNTER WINDOWS GELAUFEN."""
    from .empfaenger import AN_FELD, EINTRAEGE, kurzname
    hwnd = _vorn()
    if hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS:
        return None

    def lies() -> dict:
        auto = _auto()
        dienst, (alle, wo) = _dienst(), _innerer_bestand(hwnd)
        wurzel, aus = auto.ControlFromHandle(wo), {"liste": [], "oben": [], "an": []}
        if wurzel is None:
            return aus
        funde = wurzel.Element.FindAll(NACHKOMMEN, _heisst_genau(dienst, AN_FELD))
        for i in range(min(funde.Length if funde else 0, 8)):
            if (wert := " ".join(str(funde.GetElement(i).GetCurrentPropertyValue(WERT) or "").split())):
                aus["an"].append(wert[:200])
        fenster = wurzel.BoundingRectangle
        felder = [e for e in alle if e.typ == "edit" and e.sichtbar and e.y > (fenster.top + fenster.bottom) // 2]
        if not felder:
            return aus
        feld = max(felder, key=lambda e: e.y)
        eintraege = _spalte([e for e in alle if e.sichtbar and e.typ in EINTRAEGE and benannt(e.name) and e.rechteck[2] <= feld.rechteck[0] + 8])[:EINTRAEGE_MAX]
        if not eintraege:
            return aus
        aus["liste"] = [(" ".join(e.name.split())[:200], e.gewaehlt) for e in eintraege]
        rechts, oben = max(e.rechteck[2] for e in eintraege), fenster.top + (fenster.bottom - fenster.top) // 4
        namen = list(dict.fromkeys(n for e in eintraege for n in (" ".join(e.name.split()), kurzname(e.name)) if n))
        funde = wurzel.Element.FindAll(NACHKOMMEN, _heisst_genau(dienst, namen))
        for i in range(min(funde.Length if funde else 0, 200)):
            try:
                e = funde.GetElement(i)
                r = e.CurrentBoundingRectangle
                if not e.CurrentIsOffscreen and r.right > r.left and r.left >= rechts - 8 and (r.top + r.bottom) // 2 < oben:
                    aus["oben"].append(" ".join((e.CurrentName or "").split()))
            except Exception:
                continue  # inzwischen weg
        return aus
    return _mit_frist("unterhaltung", lies, frist_s)


def umschau(frist_s: float = UMSCHAU_S) -> list[Element] | None:
    """Alles Bedienbare im vorderen Fenster und in seinen offenen Menüs (die zuerst), auch Ausgegrautes und Weggerolltes. None: Es ging nicht oder dauerte zu lange."""
    hwnd = _vorn()
    if hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS:
        return []

    def alles() -> list[Element]:
        schluss = time.perf_counter() + NACHWACHS_S
        menues = [e for h in _menues(hwnd) for e in _bestand(h)[0]]
        while True:
            hier, web = _bestand(hwnd)
            _merke_wach(hwnd)
            if len(hier) >= WENIG or not (web or _aus_webteilen(hwnd)):
                return menues + hier
            for h in _webfenster(hwnd):  # die Hülle nennt nichts: ihr Inneres selbst fragen
                try:
                    if len(innen := _bestand(h)[0]) > len(hier):
                        hier = innen
                except Exception:
                    continue
            if len(hier) >= WENIG or hwnd in _duenn or time.perf_counter() > schluss:
                if len(hier) < WENIG:
                    _duenn.add(hwnd)
                return menues + hier
            time.sleep(0.2)
    return _mit_frist("umschau", alles, max(frist_s, 0.1))


def texte(daneben=(), frist_s: float = 0.8) -> list[str] | None:
    """Was im vorderen Fenster und in denen daneben gerade zu lesen ist, jede Aufschrift einmal: Steht dort dasselbe mit anderen Worten, oder kommt nichts mehr (folge.py)? None: Es ging nicht.
    NOCH NIE UNTER WINDOWS GELAUFEN."""
    hwnd = _vorn()
    if hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS:
        return None

    def lies() -> list[str]:
        auto = _auto()
        dienst, aus = _dienst(), {}
        nur = dienst.CreateCacheRequest()
        for nr in (NAME, WEG):
            nur.AddProperty(nr)
        bedingung = dienst.CreateNotCondition(dienst.CreatePropertyCondition(NAME, ""))
        for h in [*_menues(hwnd), hwnd, *daneben]:
            wurzel = auto.ControlFromHandle(h)
            funde = wurzel.Element.FindAllBuildCache(NACHKOMMEN, bedingung, nur) if wurzel is not None else None
            for i in range(min(funde.Length if funde else 0, UMSCHAU_MAX)):
                try:
                    e = funde.GetElement(i)
                    if not e.CachedIsOffscreen and (name := " ".join((e.CachedName or "").split())):
                        aus.setdefault(name[:300])
                except Exception:
                    continue
        return list(aus)
    return _mit_frist("texte", lies, frist_s)


def knopf_bei(x: int, y: int) -> Element | None:
    """Der Knopf an dieser Stelle, frisch gelesen: Ist er nach dem Klick umgeschaltet? Kostet wenige Aufrufe."""
    try:
        c = _bedienbares(_bei(x, y, w.wurzel(w.user32.WindowFromPoint(w.POINT(x, y)))))
        if c is None:
            return None
        r, wert = c.BoundingRectangle, c.Element.GetCurrentPropertyValue
        return Element(_typ(c), c.Name or "", (r.left + r.right) // 2, (r.top + r.bottom) // 2, (r.left, r.top, r.right, r.bottom), hilfe=_hilfe(wert), schalter=_schalter(wert))
    except Exception:
        return None


def feld_text() -> str | None:
    """Was im Feld mit dem Cursor steht; None, wenn Windows es nicht sagt. Passwort- und Kartenfelder liest er nie."""
    lage, c = _fokus(w.user32.GetForegroundWindow())
    if c is None or not lage.lesbar or lage.typ not in ("edit", "combobox", "document") or geschuetzt(lage):
        return None
    try:
        return str(c.GetValuePattern().Value or "")[:20000]
    except Exception:
        return None
