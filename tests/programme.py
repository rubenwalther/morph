"""Discord, WhatsApp, Paint und Explorer, wie Windows UI Automation sie zeigt: nachgebaut bis hinunter zu den Aufrufen von IUIAutomation, damit dirigent/uia.py selbst läuft.

Was davon belegt ist (Protokoll vom PC des Nutzers, 20. bis 22.12.2026, und Chromium 155 hier unter Linux):
- Discord nennt beim ersten Fragen an einer Stelle eine "group" ohne Namen, drei Sekunden später dort das Feld "Nachricht an ...". Das ist nicht nur beim allerersten Fragen so (23.12., 11:51:12 und
  11:51:18, dazwischen `elemente` und ein Bild): Chromium antwortet an jeder neuen Stelle zuerst mit dem, was es ohne die Seite weiss, und fragt sie nebenher. Erst die nächste Frage bekommt das richtige Element.
- WhatsApp heisst WhatsApp.Root.exe, und an jeder Stelle nennt Windows nur "Desktop 1".
- Paint: Farben sind Einträge ("Rot", "Gelb", "Türkis"), Werkzeuge Knöpfe ("Bleistift", "Füllen", "Schließen"); sieben Klicks trafen einen Knopf ganz ohne Namen. Die Leinwand ist eine "pane" ohne Namen.
- Chromium macht aus aria-label den Namen, aus title den Namen, wenn es keinen anderen gibt, sonst eine Beschreibung. Ein Knopf, in dem nur ein Bild steckt, hat keinen Namen, nur seine id.
Was angenommen ist: die genauen Aufschriften in Discord (Stummschalten als Umschalter), die Kennungen in Paint und im Explorer, dass WhatsApps Knöpfe im Fenster darin stehen, und dass ein
Knopf ohne Umschalter trotzdem einen Wert dafür meldet (so steht es in der Doku von Microsoft für Eigenschaften, die ein Element nicht kennt).
"""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace as N

from dirigent import uia

NUMMER = {name: nr for nr, name in uia.ARTEN.items()}


class ComFehler(Exception):
    """Das Element gibt es nicht mehr, oder dieser Faden hat COM nie gestartet."""


class Ding:
    """Ein IUIAutomationElement und zugleich das Control, das uiautomation darum legt."""
    kein_wert = False  # ein Feld, dessen Inhalt Windows nicht nennt

    def __init__(self, typ, name="", kasten=(0, 0, 0, 0), *kinder, hilfe="", beschreibung="", kennung="", klasse="", schalter=None, ausloesbar=None, an=True, sichtbar=True, kuerzel="", weg=False, wert="", gewaehlt=None, klappt=None, cursor=False):
        self.typ, self.Name, self.kasten, self.kinder, self.eltern, self.weg, self.wert = typ, name, tuple(kasten), list(kinder), None, weg, wert
        for k in self.kinder:
            k.eltern = self
        self.gewaehlt, self.klappt, self.cursor = gewaehlt, klappt, cursor  # klappt: 0 zu, 1 auf, 3 da ist nichts zum Aufklappen; None: Das kennt dieses Element nicht. Trotzdem meldet Windows dann einen Wert
        self.programm, self.schalter, self.an, self.sichtbar = None, schalter, an, sichtbar
        self.hilfe, self.beschreibung, self.kennung, self.klasse, self.kuerzel = hilfe, beschreibung, kennung, klasse, kuerzel
        self.ausloesbar = typ in ("button", "splitbutton", "hyperlink", "menuitem") if ausloesbar is None else ausloesbar

    def alle(self):
        for k in self.kinder:
            yield k
            yield from k.alle()

    def eigenschaft(self, nr):
        if self.weg:
            raise ComFehler("Element ist weg")
        l, o, r, u = self.kasten
        return {30003: NUMMER.get(self.typ, 0), 30005: self.Name, 30001: N(left=l, top=o, right=r, bottom=u), 30010: self.an, 30022: not self.sichtbar, 30011: self.kennung, 30012: self.klasse, 30013: self.hilfe,
                30006: self.kuerzel, 30007: "", 30024: self.programm.framework if self.programm else "", 30031: self.ausloesbar, 30041: self.schalter is not None, 30086: int(bool(self.schalter)),
                30036: self.gewaehlt is not None, 30079: bool(self.gewaehlt), 30045: self.wert, 30043: self.typ in ("edit", "combobox") and not self.kein_wert, 30019: False, 30159: self.beschreibung, 30094: "",
                30028: self.klappt is not None, 30070: self.klappt or 0, 30008: self.cursor}[nr]

    # -- IUIAutomationElement
    def GetCurrentPropertyValue(self, nr): return self.eigenschaft(nr)
    def FindAll(self, umfang, bedingung): return Funde([d for d in self.alle() if bedingung(d)])
    def FindFirst(self, umfang, bedingung): return next((d for d in self.alle() if bedingung(d)), None)
    def FindAllBuildCache(self, umfang, bedingung, vorrat):
        self.programm.windows.gezaehlt["FindAllBuildCache"] = self.programm.windows.gezaehlt.get("FindAllBuildCache", 0) + 1
        if self.programm.haengt:
            self.programm.haengt.wait()
        return Funde([Vorrat(d, vorrat) for d in self.alle() if bedingung(d)])
    def GetRuntimeId(self): return (42, id(self) % 10**6)
    CurrentName = property(lambda s: s.eigenschaft(30005))
    CurrentControlType = property(lambda s: s.eigenschaft(30003))
    CurrentIsEnabled = property(lambda s: s.eigenschaft(30010))
    CurrentIsOffscreen = property(lambda s: s.eigenschaft(30022))
    CurrentBoundingRectangle = property(lambda s: s.eigenschaft(30001))
    CurrentIsPassword = False
    # -- uiautomation.Control
    Element = property(lambda s: s)
    ControlTypeName = property(lambda s: {"splitbutton": "SplitButton", "listitem": "ListItem", "treeitem": "TreeItem", "tabitem": "TabItem"}.get(s.typ, s.typ.capitalize()) + "Control")
    BoundingRectangle, IsOffscreen, IsEnabled = CurrentBoundingRectangle, CurrentIsOffscreen, CurrentIsEnabled
    AutomationId, FrameworkId, ProcessId = property(lambda s: s.kennung), property(lambda s: s.programm.framework), property(lambda s: s.programm.pid)
    ClassName = property(lambda s: s.klasse)
    def GetParentControl(self): return self.eltern
    def GetFirstChildControl(self): return self.kinder[0] if self.kinder else None
    def GetNextSiblingControl(self):
        g = self.eltern.kinder if self.eltern else [self]
        return next(iter(g[g.index(self) + 1:]), None)
    def GetValuePattern(self): return N(Value=self.wert)
    def GetPattern(self, nr): return None


class Funde(list):
    Length = property(len)
    def GetElement(self, i): return self[i]


class Vorrat:
    """Ein gefundenes Element mit Vorrat: Was nicht bestellt war, gibt einen Fehler, und was danach geschieht, sieht es nicht mehr."""
    def __init__(self, ding, bestellt):
        self.ding, self.da = ding, {} if ding.weg else {nr: ding.eigenschaft(nr) for nr in bestellt.nummern}

    def GetCachedPropertyValue(self, nr):
        if nr not in self.da:
            raise ComFehler(f"{nr} ist nicht im Vorrat")
        return self.da[nr]
    CachedName, CachedControlType = property(lambda s: s.GetCachedPropertyValue(30005)), property(lambda s: s.GetCachedPropertyValue(30003))
    CachedBoundingRectangle, CachedIsEnabled, CachedIsOffscreen = (property(lambda s, nr=nr: s.GetCachedPropertyValue(nr)) for nr in (30001, 30010, 30022))


class Dienst:
    """IUIAutomation. Jeder Faden muss COM zuerst selbst gestartet haben (uia._auto), sonst geht nichts."""
    def __init__(self, windows): self.windows = windows

    def _faden(self):
        if threading.get_ident() not in self.windows.faeden:
            raise ComFehler("CoInitialize wurde nicht aufgerufen")

    def CreatePropertyCondition(self, nr, wert):
        self._faden()
        return lambda d: not d.weg and d.eigenschaft(nr) == wert
    def CreatePropertyConditionEx(self, nr, wert, wie):
        self._faden()
        return lambda d: not d.weg and (wert.lower() in d.eigenschaft(nr).lower() if wie & 2 else wert.lower() == d.eigenschaft(nr).lower())
    def CreateOrCondition(self, a, b): return lambda d: a(d) or b(d)
    def CreateAndCondition(self, a, b): return lambda d: a(d) and b(d)
    def CreateNotCondition(self, a): return lambda d: not d.weg and not a(d)

    def CreateCacheRequest(self):
        aus = N(nummern=[])

        def dazu(nr):
            if nr == 30159 and self.windows.alt:
                raise ComFehler("Diese Eigenschaft gibt es hier nicht")
            aus.nummern.append(nr)
        aus.AddProperty = dazu
        return aus


class Programm:
    def __init__(self, hwnd, prozess, titel, *kinder, kasten=(0, 0, 2000, 1400), framework="", klasse="", schlaeft=0.0, innen=None, desktop=False, nebenher=0.0):
        self.hwnd, self.prozess, self.titel, self.framework, self.klasse, self.schlaeft, self.innen, self.desktop, self.pid = hwnd, prozess, titel, framework, klasse, schlaeft, innen, desktop, hwnd * 10
        self.nebenher, self.zuletzt = nebenher, None  # so lange braucht die Seite, bis sie sagt, was an einer Stelle liegt; das Element, das sie zuletzt nannte, und ab wann es gilt
        self.ganz = Ding("window", titel, kasten, *kinder)
        self.huelle = Ding("window", titel, kasten, Ding("group", "", kasten))
        self.gefragt_seit, self.haengt, self.windows, self.fenster = None, None, None, kasten
        for d in (self.ganz, *self.ganz.alle(), self.huelle, *self.huelle.alle()):
            d.programm = self

    def wurzel(self):
        """Ein Programm aus Webteilen baut seinen Baum erst, wenn jemand fragt, und braucht dafür einen Moment."""
        if self.gefragt_seit is None:
            self.gefragt_seit = time.perf_counter()
        return self.ganz if time.perf_counter() - self.gefragt_seit >= self.schlaeft else self.huelle

    def finde(self, name): return next(d for d in self.ganz.alle() if d.Name == name)


class Windows:
    """Alles, was uia.py von Windows braucht, mit einem Programm vorn."""
    def __init__(self, monkeypatch, vorn: Programm, alt=False):
        self.vorn, self.alt, self.faeden, self.gezaehlt, self.menues = vorn, alt, set(), {}, []
        self.programme = [p for p in (vorn, vorn.innen) if p]
        for p in self.programme:
            p.windows = self
        self.schreibtisch = Ding("pane", "Desktop 1", (0, 0, 3440, 1440), klasse="#32769")
        self.schreibtisch.programm = N(framework="", pid=1)
        self.auto = N(ControlFromHandle=lambda h: self._bei(h).wurzel(), ControlFromPoint=self._punkt, WalkControl=self._walk, GetFocusedControl=lambda: None, Control=N(CreateControlFromElement=lambda e: getattr(e, "ding", e)))
        dienst = Dienst(self)

        def auto():
            self.faeden.add(threading.get_ident())
            return self.auto
        monkeypatch.setattr(uia, "_auto", auto)
        monkeypatch.setattr(uia, "_dienst", lambda: dienst)
        monkeypatch.setattr(uia, "_pid", lambda h: self._bei(h).pid)
        monkeypatch.setattr(uia, "_klasse_von", lambda h: self._bei(h).klasse)
        monkeypatch.setattr(uia, "_webfenster", lambda h: [self._bei(h).innen.hwnd] if self._bei(h).innen else [])
        monkeypatch.setattr(uia, "_menues", lambda h: list(self.menues))
        monkeypatch.setattr(uia, "_wach", {})
        monkeypatch.setattr(uia, "_leer_hier", [])
        monkeypatch.setattr(uia, "_laeuft", {})
        monkeypatch.setattr(uia, "_duenn", set())
        for name, tut in {"user32": N(GetForegroundWindow=lambda: self.vorn.hwnd, WindowFromPoint=lambda p: self.vorn.hwnd), "POINT": lambda x, y: N(x=x, y=y), "wurzel": lambda h: h,
                          "titel_von": lambda h: self._bei(h).titel, "prozess_von": lambda h: self._bei(h).prozess, "prozess_von_pid": lambda pid: next(p.prozess for p in self.programme if p.pid == pid)}.items():
            monkeypatch.setattr(uia.w, name, tut, raising=False)

    def _bei(self, hwnd): return next(p for p in self.programme if p.hwnd == hwnd)

    def _punkt(self, x, y):
        self.gezaehlt["Punkt"] = self.gezaehlt.get("Punkt", 0) + 1
        if self.vorn.desktop:
            return self.schreibtisch
        genau, p = self.innerstes(self.vorn.wurzel(), x, y), self.vorn
        if not p.nebenher or genau.eltern is None:
            return genau
        if p.zuletzt is not None and p.zuletzt[0] is genau and time.perf_counter() >= p.zuletzt[1]:
            return genau
        if p.zuletzt is None or p.zuletzt[0] is not genau:
            p.zuletzt = (genau, time.perf_counter() + p.nebenher)
        ungefaehr = Ding("group", "", p.fenster)
        ungefaehr.programm, ungefaehr.eltern = p, p.ganz
        return ungefaehr

    def innerstes(self, d, x, y):
        for k in reversed(d.kinder):  # was später kommt, liegt oben
            l, o, r, u = k.kasten
            if k.sichtbar and l <= x < r and o <= y < u:
                return self.innerstes(k, x, y)
        return d

    def _walk(self, wurzel, includeTop=False, maxDepth=25):
        """Element für Element: Jede Eigenschaft ist ein Gang ins fremde Programm, darum dauert es."""
        def geh(d, tiefe):
            for k in d.kinder:
                uia.time.sleep(0.004)
                yield k, tiefe
                if tiefe < maxDepth:
                    yield from geh(k, tiefe + 1)
        yield from geh(wurzel, 1)


def tief(n, innen):
    """n Hüllen ineinander, wie React sie baut."""
    for _ in range(n):
        innen = Ding("group", "", innen.kasten, innen)
    return innen


def discord(stumm=True, namen=True, schlaeft=0.0, nebenher=0.0):
    """Links Server und Kanäle (viele Einträge), unten links der eigene Bereich mit Mikrofon, Kopfhörer, Zahnrad, in der Mitte der Chat."""
    server = Ding("tree", "Server", (0, 0, 72, 1300), *[Ding("treeitem", f"Server {i}", (0, i * 12, 72, i * 12 + 12)) for i in range(100)])
    kanaele = Ding("list", "Kanäle", (72, 0, 340, 1300), *[Ding("hyperlink", f"kanal-{i} (Textkanal)", (72, i * 10, 340, i * 10 + 10)) for i in range(120)])
    eigene = [Ding("button", "Stummschalten" if namen else "", (210, 1330, 242, 1362), schalter=stumm if namen else None), Ding("button", "Ein- und Ausgabe deaktivieren" if namen else "", (250, 1330, 282, 1362), schalter=False if namen else None),
              Ding("button", "Benutzereinstellungen" if namen else "", (290, 1330, 322, 1362))]
    bereich = Ding("group", "Benutzerbereich", (72, 1310, 340, 1380), *eigene)
    chat = Ding("group", "", (340, 0, 2000, 1400), Ding("list", "Nachrichten in allgemein", (340, 0, 2000, 1300), *[Ding("listitem", f"Nachricht {i}", (340, i * 30, 2000, i * 30 + 30)) for i in range(40)]),
                Ding("edit", "Nachricht an @nora_dragon", (400, 1320, 1900, 1370)), Ding("button", "", (1910, 1320, 1950, 1360)))
    seite = Ding("document", "Discord", (0, 0, 2000, 1400), server, tief(24, Ding("group", "", (0, 0, 340, 1400), kanaele, bereich)), chat)
    return Programm(7, "Discord.exe", "#allgemein | Lerngruppe - Discord", seite, framework="Chrome", klasse="Chrome_WidgetWin_1", schlaeft=schlaeft, nebenher=nebenher)


def claude(offen="Morph Bau", liste=("Morph Bau", "Morph Design", "Steuern 2026", "Uhr mit Zahnrädern"), kopf=True, gewaehlt=False):
    """Claude Desktop: Das Fenster heisst immer nur "Claude" (Protokoll 23.12., 12:41: Einträge links als hyperlink, Textfeld "Prompt an Claude schreiben"). Angenommen: Der Name der offenen Unterhaltung
    steht oben nochmals; ob Windows den offenen Eintrag als ausgewählt meldet, ist offen."""
    links = Ding("group", "Seitenleiste", (0, 0, 400, 1400), Ding("button", "Neuer Chat", (10, 60, 390, 90)),
                 *[Ding("hyperlink", n, (10, 120 + 34 * i, 390, 150 + 34 * i), gewaehlt=(n == offen) if gewaehlt else None) for i, n in enumerate(liste)])
    oben = [Ding("button", offen, (430, 14, 700, 44))] if kopf else [Ding("button", "Teilen", (1880, 14, 1980, 44))]
    verlauf = [Ding("text", f"{n} ist auch ein Thema hier", (700, 300 + 40 * i, 1500, 330 + 40 * i)) for i, n in enumerate(liste)]
    seite = Ding("document", "Claude", (0, 0, 2000, 1400), links, *oben, *verlauf, Ding("edit", "Prompt an Claude schreiben", (700, 1280, 1700, 1340)), Ding("button", "Nachricht senden", (1720, 1290, 1760, 1330)))
    return Programm(9, "claude.exe", "Claude", seite, framework="Chrome", klasse="Chrome_WidgetWin_1")


def whatsapp(mit=""):
    """Von aussen eine leere Hülle, an jeder Stelle nur der Desktop; die Knöpfe stehen im Fenster darin. mit: Dieser Chat ist offen, sein Name steht in der Liste (mit Zeit und letzter Nachricht) und oben."""
    seite = Ding("document", "WhatsApp", (0, 40, 2000, 1400), Ding("button", "Neuer Chat", (300, 60, 340, 100)), Ding("edit", "Sucheingabefeld", (20, 120, 560, 160)), Ding("list", "Chatliste", (0, 170, 600, 1400),
                 *[Ding("listitem", f"Kontakt {i}", (0, 170 + i * 72, 600, 242 + i * 72)) for i in range(10)]), Ding("button", "Sprachanruf", (1800, 60, 1840, 100)), Ding("button", "", (1900, 60, 1940, 100)),
                 *([Ding("listitem", f"{mit} 12:05 Bis später, Tom kommt auch", (0, 900, 600, 970)), Ding("text", mit, (700, 60, 900, 90))] if mit else []),
                 Ding("edit", "Nachricht eingeben", (700, 1340, 1880, 1380)), Ding("button", "Anhängen", (620, 1340, 660, 1380)), Ding("button", "", (1900, 1340, 1940, 1380), kennung="send-button"))
    innen = Programm(8, "msedgewebview2.exe", "WhatsApp", seite, framework="Chrome", klasse="Chrome_WidgetWin_1")
    return Programm(6, "WhatsApp.Root.exe", "WhatsApp", Ding("pane", "", (0, 0, 2000, 1400)), framework="XAML", klasse="WinUIDesktopWin32WindowClass", innen=innen, desktop=True)


def paint():
    """Werkzeuge teils mit Namen, teils nur mit einer Kennung oder einem Tooltip; ein Pfeil ganz ohne alles; die Leinwand ist namenlos."""
    leiste = Ding("group", "Tools", (300, 60, 520, 160), Ding("button", "Bleistift", (310, 70, 342, 102)), Ding("button", "Füllen", (350, 70, 382, 102)), Ding("button", "", (390, 70, 422, 102), hilfe="Farbauswahl"),
                  Ding("button", "\ue75c", (310, 110, 342, 142), kennung="EraserTool"), Ding("button", "", (430, 70, 462, 102)))
    farben = Ding("list", "Farben", (700, 60, 1000, 160), *[Ding("listitem", f, (710 + 40 * i, 70, 742 + 40 * i, 102)) for i, f in enumerate(("Schwarz", "Rot", "Gelb", "Türkis"))])
    dateien = Ding("menubar", "", (0, 30, 200, 60), Ding("menuitem", "Datei", (0, 30, 60, 60)), Ding("menuitem", "Bearbeiten", (60, 30, 140, 60)))
    return Programm(5, "mspaint.exe", "Unbenannt - Paint", dateien, leiste, farben, Ding("pane", "", (0, 200, 2000, 1400)), Ding("button", "Schließen", (1960, 0, 2000, 30)), framework="XAML", klasse="MSPaintApp")


def explorer():
    leiste = Ding("toolbar", "Befehlsleiste", (0, 80, 2000, 130), Ding("splitbutton", "Neu", (10, 85, 80, 125), kennung="NewButton"), Ding("button", "Ausschneiden", (90, 85, 130, 125), kennung="CutButton"),
                  Ding("button", "Umbenennen", (140, 85, 180, 125), an=False), Ding("splitbutton", "Sortieren", (190, 85, 280, 125)), Ding("button", "Mehr", (290, 85, 330, 125), beschreibung="Weitere Optionen"))
    liste = Ding("list", "Elementansicht", (200, 140, 2000, 1400), *[Ding("listitem", f"Datei {i}.txt", (200, 140 + 30 * i, 2000, 170 + 30 * i)) for i in range(5)])
    return Programm(4, "explorer.exe", "Downloads - Datei-Explorer", Ding("button", "Zurück", (10, 45, 40, 75)), Ding("button", "Nach oben", (90, 45, 120, 75)), Ding("button", "Aktualisieren", (130, 45, 160, 75)), leiste, liste,
                    klasse="CabinetWClass", framework="XAML")
