"""Ein nachgebauter Browser für Reflexe im Alltag: Startseite, Suche und Video, als Elemente wie von Windows. Für tests/test_reflexalltag.py; mit echter Seite und echtem Bild in der Messung."""
from types import SimpleNamespace as N
from urllib.parse import parse_qs, unquote_plus, urlsplit

import attrappen as at
from morph.safety.gatekeeper import Target
from morph.desktop.uia import Element


class Uhr:
    def __init__(self): self.t = 100.0
    def __call__(self): return self.t
    def sleep(self, s): self.t += s


class Browser(at.Haende):
    """titel und elem wie von Windows. anders: Die Seite wurde umgebaut, Treffer sind jetzt Knöpfe ohne den Namen darin."""

    def __init__(self, uhr=None):
        super().__init__()
        self.clock, self.elem, self.gespielt, self.besucht, self.anders, self.beim_klick = uhr or Uhr(), [], [], [], False, lambda name: None
        self.vorn = self.fokus = Target("explorer.exe", "Program Manager", "Desktop", "list")

    def zeige(self, titel, *elemente):
        self.vorn = Target("chrome.exe", f"{titel} - Google Chrome")
        self.elem = [Element(typ, name, 400, 120 + 90 * i, (100, 90 + 90 * i, 700, 150 + 90 * i)) for i, (typ, name) in enumerate(elemente)]
        self.open = [N(process="chrome.exe", title=self.vorn.title, hwnd=5, minimized=False, left=0, top=0, right=2560, bottom=1440)]

    def open_page(self, url):
        super().open_page(url)
        self.besucht.append(url)
        t = urlsplit(url)
        q = parse_qs(t.query)
        if "youtube" in t.netloc and "search_query" in q:
            was = unquote_plus(q["search_query"][0])
            treffer = [("button", f"Video {i}") for i in range(3)] if self.anders else [("hyperlink", "Startseite"), ("hyperlink", f"{was} (Official Video)"), ("hyperlink", f"{was} Cover"), ("hyperlink", "Zehn Lieder zum Einschlafen")]
            self.zeige(f"{was} - YouTube", ("edit", "Suchen"), *treffer)
        else:
            self.zeige(t.netloc, ("edit", "Suchen"), ("button", "Senden"), ("button", "Weiter"))

    def search(self, name): return [e for e in self.elem if name.lower() in e.name.lower()]
    def elements(self): return list(self.elem)
    def working_window(self): return (5, 0, 0, 2560, 1440)

    def target_at(self, x, y):
        e = next((e for e in self.elem if (e.x, e.y) == (x, y)), None)
        return Target(self.vorn.process, self.vorn.title, e.name, e.role) if e else Target(self.vorn.process, self.vorn.title, "", "document")

    def click(self, x, y, art, tasten):
        super().click(x, y, art, tasten)
        e = next((e for e in self.elem if (e.x, e.y) == (x, y)), None)
        if e is None:
            return
        self.beim_klick(e.name)
        if e.role in ("edit", "combobox"):
            self.fokus = Target(self.vorn.process, self.vorn.title, e.name, e.role)
        elif e.role == "hyperlink" or e.name.startswith("Video "):
            self.gespielt.append(e.name)
            self.zeige(f"{e.name} - YouTube", ("button", "Pause"))
