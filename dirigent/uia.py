"""Liest über Windows UI Automation, was unter dem Zeiger, im Fokus oder im Fenster liegt. NOCH NIE UNTER WINDOWS GELAUFEN."""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, replace

from . import windows as w
from .pfoertner import ADRESSFELD, Lage, glatt, geschuetzt

_faden = threading.local()
EIGENE_PIDS: set[int] = set()  # Morph und Bühne; setzt das Hauptprogramm beim Start
EIGENE_HWNDS: set[int] = set()  # das Fenster, in dem Morph läuft: dort darf Claude nie hin
KONSOLE = Lage("dirigent.exe", "Morph-Konsole")  # dirigent.exe steht in gesperrte_prozesse
APP_PIDS: set[int] = set()  # die Taskleisten-App, die Morph gestartet hat (Umgebung DIRIGENT_APP_PID)
APP = Lage("dirigent.exe", "Morph-App")  # wie die Konsole gesperrt: Claude kann Morph nie über ihr Menü ausschalten
INTERESSANT = {"ButtonControl", "EditControl", "HyperlinkControl", "MenuItemControl", "TabItemControl", "CheckBoxControl", "ComboBoxControl",
               "ListItemControl", "RadioButtonControl", "SplitButtonControl", "TreeItemControl", "SliderControl", "DocumentControl"}


@dataclass(frozen=True)
class Spur:
    """Ein Feld, in das er getippt hat, zum Wiedererkennen. Nur Zahlen und Text, nie das Element selbst: Das gehört dem Faden, der es holte."""
    feld: tuple  # Kennung von Windows, solange es das Feld gibt
    seite: tuple  # dasselbe für die Webseite darum herum; () heisst unbekannt
    titel: str
    mitte: tuple[int, int]
    lesbar: bool  # stand der getippte Text danach wirklich darin? Nur dann heisst "leer" später auch leer


@dataclass(frozen=True)
class Element:
    typ: str
    name: str
    x: int
    y: int
    rechteck: tuple = ()  # links, oben, rechts, unten
    an: bool = True  # nicht ausgegraut
    sichtbar: bool = True  # nicht weggerollt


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


def _wert(c) -> str:
    """Was in der Adresszeile steht (ValuePattern), sonst ''. Andere Felder liest er nicht."""
    try:
        return str(c.GetValuePattern().Value or "")[:4000]
    except Exception:
        return ""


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
        elif typ in ("edit", "combobox") and not passwort and ADRESSFELD.search(glatt(name)):
            wert = _wert(c)
        return Lage(prozess, titel, name, typ, passwort, sichtbar=sichtbar, wert=wert)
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
        alle = _innerste(fenster, x, y, time.perf_counter() + SUCHE_S)
        knoepfe = {_kennung(k): k for k in map(_bedienbares, alle) if k is not None}
    except Exception:
        return fenster
    return next(iter(knoepfe.values())) if len(knoepfe) == 1 else alle[-1] if not knoepfe else fenster


def lage_bei(x: int, y: int) -> Lage:
    hwnd = w.wurzel(w.user32.WindowFromPoint(w.POINT(x, y)))
    if hwnd in EIGENE_HWNDS:
        return KONSOLE
    if _pid(hwnd) in APP_PIDS:
        return APP
    if _pid(hwnd) in EIGENE_PIDS:
        return Lage("dirigent", "eigenes Fenster", lesbar=False)  # die Figur verdeckt das Ziel: im Zweifel fragen
    try:
        c = _bei(x, y, hwnd)
        if c is not None and _typ(c) in ("document", "pane"):
            time.sleep(0.15)  # Webansichten bauen ihren Baum für Windows erst beim ersten Fragen auf
            c = _bei(x, y, hwnd) or c
        if c is not None and c.ProcessId in APP_PIDS:
            return APP
        if c is not None and c.ProcessId in EIGENE_PIDS:
            return Lage("dirigent", "eigenes Fenster", lesbar=False)
        # Ein Bild oder Text im Knopf: den Knopf darum herum nehmen, sonst hiesse "Senden" nur "Symbol".
        for _ in range(6):
            if c is None or _typ(c) in ("button", "splitbutton", "menuitem", "hyperlink", "edit", "checkbox", "listitem", "tabitem", "window", "document"):
                break
            eltern = c.GetParentControl()
            if eltern is None or _typ(eltern) not in ("button", "splitbutton", "menuitem", "hyperlink", "listitem", "text", "group", "image", "custom", "pane", "edit"):
                break
            c = eltern  # auch bis zum Textfeld: Ein Absatz darin heisst sonst nur "group", und ein Klick zurück in den eigenen Text sähe aus wie einer auf einen unbekannten Knopf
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


def _titel(titel: str) -> str:
    """Ohne den Zähler davor: "(3) WhatsApp" und "(4) WhatsApp" sind dieselbe Seite."""
    return re.sub(r"^\(\d+\+?\)\s*", "", glatt(titel))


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
    seite, titel = _seite(_bei(x, y, hwnd), 0.12), _titel(w.titel_von(hwnd))  # beim Klick mehr Zeit als beim Tippen: Sonst kostet es eine Karte
    da, leer = [], []
    for spur in spuren:
        if spur.lesbar and _leer(spur):
            leer.append(spur)
        elif not (seite and spur.seite and seite != spur.seite and titel != _titel(spur.titel)):
            da.append(spur)
    return da, leer


def terminal() -> tuple[tuple, str] | None:
    """Das Terminal im Fokus: seine Kennung (jeder Tab hat eine eigene) und was darin zu sehen ist. None, wenn Windows es nicht sagt."""
    try:
        c = _auto().GetFocusedControl()
        return _kennung(c), "\n".join(b.GetText(-1) for b in c.GetPattern(10014).GetVisibleRanges())[-20000:]  # 10014: TextPattern
    except Exception:
        return None


def _leer(spur: Spur) -> bool:
    try:
        c = _bei(*spur.mitte, w.wurzel(w.user32.WindowFromPoint(w.POINT(*spur.mitte))))
        for _ in range(8):
            if c is None:
                return False
            if _kennung(c) == spur.feld:
                return not str(c.GetValuePattern().Value or "").strip()
            c = c.GetParentControl()
    except Exception:
        pass
    return False


def lage_vorn() -> Lage:
    hwnd = _vorn()
    if hwnd in EIGENE_HWNDS:
        return KONSOLE
    return APP if _pid(hwnd) in APP_PIDS | EIGENE_PIDS else Lage(w.prozess_von(hwnd), w.titel_von(hwnd))


def elemente(hoechstens: int = 150, sekunden: float = 1.2) -> list[Element]:
    auto, aus, ende = _auto(), [], time.monotonic() + sekunden
    wurzel = auto.ControlFromHandle(w.user32.GetForegroundWindow())
    if wurzel is None:
        return aus
    for c, _tiefe in auto.WalkControl(wurzel, includeTop=False, maxDepth=25):
        if time.monotonic() > ende or len(aus) >= hoechstens:
            break
        try:
            if c.ControlTypeName in INTERESSANT and not c.IsOffscreen and c.IsEnabled:
                r = c.BoundingRectangle
                if r.right > r.left and r.bottom > r.top:
                    aus.append(Element(_typ(c), c.Name or "", (r.left + r.right) // 2, (r.top + r.bottom) // 2))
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


# -- Gezielt nach einem Namen suchen (folge.py). NOCH NIE UNTER WINDOWS GELAUFEN: Geht etwas davon nicht, kommt None, und die Folge sucht mit `elemente` ------------
ARTEN = {50000: "button", 50002: "checkbox", 50003: "combobox", 50004: "edit", 50005: "hyperlink", 50006: "image", 50007: "listitem", 50011: "menuitem", 50013: "radiobutton", 50015: "slider",
         50019: "tabitem", 50020: "text", 50024: "treeitem", 50025: "custom", 50026: "group", 50029: "dataitem", 50030: "document", 50031: "splitbutton", 50033: "pane", 50035: "headeritem"}
NAME, NACHKOMMEN, GROSS_KLEIN, TEIL = 30005, 4, 1, 2  # UIA_NamePropertyId, TreeScope_Descendants, PropertyConditionFlags IgnoreCase und MatchSubstring


def _menues(hwnd) -> list:
    """Aufgeklappte Menüs und Listen sind für Windows eigene Fenster ohne Titel, desselben Programms."""
    pid = _pid(hwnd)
    return [f.hwnd for f in w.alle_fenster(ohne_titel=True) if f.hwnd != hwnd and not f.titel and not f.klein and _pid(f.hwnd) == pid]


def suche(name: str, hoechstens: int = 60) -> list[Element] | None:
    """Was im vorderen Fenster und in seinen offenen Menüs diesen Namen hat oder enthält. Windows sucht selbst (FindAll), das geht viel schneller, als jedes
    Element einzeln zu holen. None: Es ging nicht."""
    hwnd = w.user32.GetForegroundWindow()
    if not name or hwnd in EIGENE_HWNDS or _pid(hwnd) in APP_PIDS | EIGENE_PIDS:
        return []
    try:
        auto = _auto()
        from uiautomation.uiautomation import _AutomationClient
        dienst, aus = _AutomationClient.instance().IUIAutomation, []
        bedingung = dienst.CreatePropertyConditionEx(NAME, name, GROSS_KLEIN | TEIL)
        for h in [*_menues(hwnd), hwnd]:
            wurzel = auto.ControlFromHandle(h)
            funde = wurzel.Element.FindAll(NACHKOMMEN, bedingung) if wurzel is not None else None
            for i in range(min(funde.Length if funde else 0, hoechstens)):
                try:
                    e = funde.GetElement(i)
                    r = e.CurrentBoundingRectangle
                    aus.append(Element(ARTEN.get(e.CurrentControlType, ""), e.CurrentName or "", (r.left + r.right) // 2, (r.top + r.bottom) // 2, (r.left, r.top, r.right, r.bottom),
                                       bool(e.CurrentIsEnabled), not e.CurrentIsOffscreen and r.right > r.left and r.bottom > r.top))
                except Exception:
                    continue  # inzwischen weg
        return aus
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
