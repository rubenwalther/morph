"""Liest über Windows UI Automation, was unter dem Zeiger, im Fokus oder im Fenster liegt. NOCH NIE UNTER WINDOWS GELAUFEN."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, replace

from . import windows as w
from .pfoertner import ADRESSFELD, Lage, glatt, geschuetzt

_faden = threading.local()
EIGENE_PIDS: set[int] = set()  # Dirigent und Bühne; setzt das Hauptprogramm beim Start
EIGENE_HWNDS: set[int] = set()  # das Fenster, in dem der Dirigent läuft: dort darf Claude nie hin
KONSOLE = Lage("dirigent.exe", "Dirigent-Konsole")  # dirigent.exe steht in gesperrte_prozesse
APP_PIDS: set[int] = set()  # die Taskleisten-App, die den Dirigenten gestartet hat (Umgebung DIRIGENT_APP_PID)
APP = Lage("dirigent.exe", "Dirigent-App")  # wie die Konsole gesperrt: Claude kann den Dirigenten nie über ihr Menü ausschalten
INTERESSANT = {"ButtonControl", "EditControl", "HyperlinkControl", "MenuItemControl", "TabItemControl", "CheckBoxControl", "ComboBoxControl",
               "ListItemControl", "RadioButtonControl", "SplitButtonControl", "TreeItemControl", "SliderControl", "DocumentControl"}


@dataclass(frozen=True)
class Element:
    typ: str
    name: str
    x: int
    y: int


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


def _pid(hwnd) -> int:
    pid = w.DWORD(0)
    w.user32.GetWindowThreadProcessId(hwnd, w.C.byref(pid))
    return pid.value


def lage_bei(x: int, y: int) -> Lage:
    hwnd = w.wurzel(w.user32.WindowFromPoint(w.POINT(x, y)))
    if hwnd in EIGENE_HWNDS:
        return KONSOLE
    if _pid(hwnd) in APP_PIDS:
        return APP
    if _pid(hwnd) in EIGENE_PIDS:
        return Lage("dirigent", "eigenes Fenster", lesbar=False)  # die Figur verdeckt das Ziel: im Zweifel fragen
    try:
        c = _auto().ControlFromPoint(x, y)
        if c is not None and _typ(c) in ("document", "pane"):
            time.sleep(0.15)  # Webansichten bauen ihren Baum für Windows erst beim ersten Fragen auf
            c = _auto().ControlFromPoint(x, y) or c
        if c is not None and c.ProcessId in APP_PIDS:
            return APP
        if c is not None and c.ProcessId in EIGENE_PIDS:
            return Lage("dirigent", "eigenes Fenster", lesbar=False)
        # Ein Bild oder Text im Knopf: den Knopf darum herum nehmen, sonst hiesse "Senden" nur "Symbol".
        for _ in range(6):
            if c is None or _typ(c) in ("button", "splitbutton", "menuitem", "hyperlink", "edit", "checkbox", "listitem", "tabitem", "window", "document"):
                break
            eltern = c.GetParentControl()
            if eltern is None or _typ(eltern) not in ("button", "splitbutton", "menuitem", "hyperlink", "listitem", "text", "group", "image", "custom", "pane"):
                break
            c = eltern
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
    return _fokus(w.user32.GetForegroundWindow())[0]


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


def lage_vorn() -> Lage:
    hwnd = w.user32.GetForegroundWindow()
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
