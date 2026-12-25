"""Ein nachgebauter Browser für Reflexe im Alltag: Startseite, Suche und Video, als Elemente wie von Windows. Für tests/test_reflexalltag.py; mit echter Seite und echtem Bild in der Messung."""
from types import SimpleNamespace as N
from urllib.parse import parse_qs, unquote_plus, urlsplit

import attrappen as at
from dirigent.pfoertner import Lage
from dirigent.uia import Element


class Uhr:
    def __init__(self): self.t = 100.0
    def __call__(self): return self.t
    def schlafe(self, s): self.t += s


class Browser(at.Haende):
    """titel und elem wie von Windows. anders: Die Seite wurde umgebaut, Treffer sind jetzt Knöpfe ohne den Namen darin."""

    def __init__(self, uhr=None):
        super().__init__()
        self.uhr, self.elem, self.gespielt, self.besucht, self.anders, self.beim_klick = uhr or Uhr(), [], [], [], False, lambda name: None
        self.vorn = self.fokus = Lage("explorer.exe", "Program Manager", "Desktop", "list")

    def zeige(self, titel, *elemente):
        self.vorn = Lage("chrome.exe", f"{titel} - Google Chrome")
        self.elem = [Element(typ, name, 400, 120 + 90 * i, (100, 90 + 90 * i, 700, 150 + 90 * i)) for i, (typ, name) in enumerate(elemente)]
        self.offen = [N(prozess="chrome.exe", titel=self.vorn.titel, hwnd=5, klein=False, links=0, oben=0, rechts=2560, unten=1440)]

    def webseite(self, url):
        super().webseite(url)
        self.besucht.append(url)
        t = urlsplit(url)
        q = parse_qs(t.query)
        if "youtube" in t.netloc and "search_query" in q:
            was = unquote_plus(q["search_query"][0])
            treffer = [("button", f"Video {i}") for i in range(3)] if self.anders else [("hyperlink", "Startseite"), ("hyperlink", f"{was} (Official Video)"), ("hyperlink", f"{was} Cover"), ("hyperlink", "Zehn Lieder zum Einschlafen")]
            self.zeige(f"{was} - YouTube", ("edit", "Suchen"), *treffer)
        else:
            self.zeige(t.netloc, ("edit", "Suchen"), ("button", "Senden"), ("button", "Weiter"))

    def suche(self, name): return [e for e in self.elem if name.lower() in e.name.lower()]
    def elemente(self): return list(self.elem)
    def arbeitsfenster(self): return (5, 0, 0, 2560, 1440)

    def lage_bei(self, x, y):
        e = next((e for e in self.elem if (e.x, e.y) == (x, y)), None)
        return Lage(self.vorn.prozess, self.vorn.titel, e.name, e.typ) if e else Lage(self.vorn.prozess, self.vorn.titel, "", "document")

    def klick(self, x, y, art, tasten):
        super().klick(x, y, art, tasten)
        e = next((e for e in self.elem if (e.x, e.y) == (x, y)), None)
        if e is None:
            return
        self.beim_klick(e.name)
        if e.typ in ("edit", "combobox"):
            self.fokus = Lage(self.vorn.prozess, self.vorn.titel, e.name, e.typ)
        elif e.typ == "hyperlink" or e.name.startswith("Video "):
            self.gespielt.append(e.name)
            self.zeige(f"{e.name} - YouTube", ("button", "Pause"))
