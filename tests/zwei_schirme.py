"""Kein Test: die echte Seite der Bühne auf zwei Bildschirmen, mit gestellter Uhr. Echt sind auch der Fang, der Umzug (stage.Move), die Bedienung und die Werkzeuge; gespielt sind Windows und Qt. Das Fenster
liegt sofort neu, Grösse und Skalierung kommen in der Seite erst etwas später an, wie am PC. Alle Orte in echten Pixeln über alle Bildschirme. Für test_ziehen_seite.py."""
import json
import time
from types import SimpleNamespace as N

import numpy as np

import attrappen as at
import maus_attrappe as m
from morph.overlay import controls as b
from morph.overlay import stage, board_spot
from morph.common import configuration
from morph.common.event_log import EventLog
from morph.tools.toolbox import Toolbox
from test_schirme import Augen
from test_uebergaenge_seite import Gestellt

VERZUG_S = 0.06
SEHEN = """(() => { const f = document.getElementById('figur'), m = new DOMMatrix(f.style.transform), r = { left: m.e, top: m.f }, q = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  return { da: document.body.style.opacity !== '0' && !f.classList.contains('versteckt'), x: r.left, y: r.top, b: innerWidth, h: innerHeight, dpr: devicePixelRatio,
    bretter: [...document.querySelectorAll('.brett:not(.weg):not(.fremd)')].map(q), schweif: !!document.querySelector('#spur path').getAttribute('d') }; })()"""


class Leitung(at.Buehne):
    """Statt stage.Stage: Was das Hauptprogramm sendet, geht über den Umzug an die Seite."""
    def __init__(self, z): super().__init__(); self.z, self.figure_place = z, None
    def is_alive(self): return True
    def ask(self, d, time_limit): self.send(d); return {"ok": True}
    def send(self, d): super().send(d); self.z.vom_hauptprogramm(d)


class Zwei(Gestellt):
    def __init__(self, browser, monkeypatch, schirme, **mehr):
        """schirme: (links, oben, breite, hoehe, Skalierung), auf dem ersten beginnt er."""
        self.schirme, self.umzug, self.eingang, self.spaeter, self.jetzt, self.seen, self.umzuege = schirme, None, [], [], 0.0, [], []
        l, o, br, h, dpr = schirme[0]
        super().__init__(browser, monkeypatch, breite=round(br / dpr), hoehe=round(h / dpr), dpr=1.0, **mehr)
        self.left, self.top, self.haelt = l, o, False  # haelt: Er hat ein fremdes Fenster an der Maus
        self.umzug = stage.Move(self._place, lambda d: True, self._ankunft, lambda s, tue: self.spaeter.append((self.jetzt + s, tue)), lambda: self.haelt)
        self.leitung = Leitung(self)
        self.w = w = Toolbox(at.Haende(), Augen(tuple(s[:4] for s in schirme)), self.leitung, at.Mund(), at.Freigabe(True), configuration.read().rules, EventLog(None), at.stoppknopf())
        w.hands.monitore_liste = [{"bereich": (s[0], s[1], s[0] + s[2], s[1] + s[3]), "arbeit": (s[0], s[1], s[0] + s[2], s[1] + s[3] - round(48 * s[4]))} for s in schirme]
        self.d.tools, self.d.stage = w, self.leitung
        w.figure.remember_home, w.figure.chosen_by_user, w.figure.in_a_task = self.bedienung.lives_on, self.bedienung.chosen_by_user, lambda: False
        w.figure.usual_spot, w.figure.usual_screen = self.bedienung._remembered, lambda: self.bedienung._home_data().get("auf")
        self._skaliere(schirme[0])
        self.mouse(l + br // 2, o + 40)
        w.eyes.follow_pointer()
        w.stage_for_task()
        w.new_image()
        self.warte(4000)

    # -- Hauptprogramm, Bühne, Seite --
    def _sende(self, befehl): self.pg.evaluate("d => window.befehl(d)", befehl)
    def send(self, **befehl): self.vom_hauptprogramm(befehl) if self.umzug is not None else self._sende(befehl)
    def vom_hauptprogramm(self, d): self.umzug.screen(d) if d.get("art") == "schirm" else self.umzug.then(lambda: self._sende(d), str(d.get("art")))

    def _ankunft(self, d):  # wie in stage.main
        if d.get("art") == "schirm":
            self._sende({"art": "maus", "x": self.place[0], "y": self.place[1]})
        self._sende(d)

    def _place(self, d):
        if (d["links"], d["oben"]) != (self.left, self.top):
            self.umzuege.append(self.js(SEHEN)["da"])  # war beim Schieben noch etwas zu sehen?
        self.left, self.top = d["links"], d["oben"]
        self.spaeter.append((self.jetzt + VERZUG_S, lambda s=next(s for s in self.schirme if s[:2] == (d["links"], d["oben"])): self._skaliere(s)))

    def _skaliere(self, s):
        self.pg.set_viewport_size({"width": round(s[2] / s[4]), "height": round(s[3] / s[4])})
        self.pg.evaluate(f"Object.defineProperty(window, 'devicePixelRatio', {{ configurable: true, get: () => {s[4]} }})")

    def _konsole(self, n):  # nur sammeln: Mitten in einem Ruf an die Seite lässt sich keiner beantworten
        self.roh.append(n.text)
        self.fehler.append(n.text) if n.type == "error" else self.eingang.append(n.text)

    def _lies(self, t):
        if t.startswith(b.AREAS):
            self.fang.set_areas(*(((), False) if self.umzug.is_moving else b.read_areas(t[len(b.AREAS):], self.left, self.top, time.monotonic())))
        elif t.startswith(stage.ANSWER) and (a := stage.read_page_answer(t[len(stage.ANSWER):], self.left, self.top)) and a["von"] in ("umzug", "passt"):
            self.umzug.answer(a["nr"])
        elif not self.umzug.is_moving and t.startswith(b.OVER_THERE):
            self._klick(b.read_over_there(t[len(b.OVER_THERE):]))
        elif not self.umzug.is_moving and t.startswith(b.BOARD):
            self._klick(b.read_placed(t[len(b.BOARD):], self.left, self.top))
        elif t.startswith(b.PLACE):
            self._klick({"was": "platz", "wo": b.read_place(t[len(b.PLACE):])})
        elif t.startswith(stage.WHERE) and (wo := stage.read_where(t[len(stage.WHERE):], self.left, self.top)):
            self.leitung.figure_place = wo

    def _klick(self, k):  # im Hauptprogramm, sofort statt in dessen Faden
        k = b.read_line(json.dumps({"art": "klick", **k}))
        self.tat.append(k)
        self.bedienung.FOR_CLICK[k["was"]](self.bedienung, k)

    def pumpe(self):
        while self.umzug is not None and self.eingang:
            self._lies(self.eingang.pop(0))
        for e in [e for e in self.spaeter if e[0] <= self.jetzt]:
            self.spaeter.remove(e)
            e[1]()

    def warte(self, ms):
        while ms > 0:
            super().warte(min(ms, self.je))
            self.jetzt, ms = self.jetzt + min(ms, self.je) / 1000, ms - self.je
            self.pumpe()

    # -- die Tastenschleife --
    def text_steht(self, monkeypatch, text, fenster):
        """Ab jetzt sieht er wie am PC nach, ob unter der ruhenden Figur Text steht (board_spot.free_figure), an der gestellten Uhr und ohne eigenen Faden. text(x, y): Steht dort etwas? self.fotos: wann er
        sich den ganzen Bildschirm ansah."""
        class Faden:
            def __init__(self, target, args=(), **k): self.start = lambda: target(*args)
            def is_alive(self): return False
        monkeypatch.setattr(board_spot, "time", N(monotonic=lambda: 1000 + self.jetzt, perf_counter=time.perf_counter))
        monkeypatch.setattr(board_spot, "threading", N(Thread=Faden))
        self.fotos, self.w.hands.open, z = [], fenster, board_spot.CELL

        def foto(a):
            self.fotos.append(self.jetzt)
            return board_spot.LastLook(a, self.w.hands.all_windows(), np.array([[float(text(*a.to_screen((i + .5) * z, (j + .5) * z))) for i in range(-(-a.image_width // z))] for j in range(-(-a.image_height // z))]), [])

        def stueck(k):  # Zeilen, wo Text steht
            l, o, r, u = (int(v) for v in k)
            return np.array([[[20 if y % 12 in (4, 5, 6) and x % 3 == 0 and text(x, y) else 250] * 3 for x in range(l, r)] for y in range(o, u)], np.uint8)
        self.w.eyes.look_there, self.w.eyes.watch = foto, stueck

    def schleife(self, s):
        for _ in range(round(s * 2)):
            self.warte(500)
            self.w.away_again()
            self.w.free_figure()
        return self.sieh().figure

    def auftrag(self, x, y):
        """Einer, bei dem er nirgends hinfliegt, mit der Maus an dieser Stelle."""
        self.mouse(x, y)
        self.w.figure.in_a_task = lambda: True
        self.w.eyes.follow_pointer()
        self.w.stage_for_task()
        self.w.new_image()
        self.send(art="zustand", zustand="thinking")
        self.warte(1500)
        self.w.task_over()
        self.send(art="zustand", zustand="idle")

    # -- die Hand des Nutzers --
    def mouse(self, x, y):
        self.place = self.w.hands.mouse = self.w.eyes.mouse = (round(x), round(y))
        self.fang._place = self.place
        self.fang.event(m.BEWEGT, *self.place, True)
        if not self.umzug.is_moving:
            self._sende({"art": "maus", "x": self.place[0], "y": self.place[1]})
        self.pumpe()

    def key(self, was):
        self.gemeldet = []
        nahm = self.fang.event(was, *self.place, True)
        for wie, tue in self.gemeldet:
            self._sende({"art": "finger", "wie": wie, "tue": tue, **({"bei": list(self.place)} if self.umzug.is_moving else {})})
        self.pumpe()
        return nahm

    def geh_nach(self, x, y, schritte=12, sieh=False):
        """Alle 33 ms ein Stück, wie eine Hand. sieh: und nach jedem merkt er sich, was zu sehen war."""
        x0, y0 = self.place
        for i in range(1, schritte + 1):
            self.mouse(x0 + (x - x0) * i / schritte, y0 + (y - y0) * i / schritte)
            self.warte(33)
            if sieh:
                self.seen.append((self.place, self.sieh()))

    def sieh(self):
        """Was zu sehen ist, in echten Pixeln über alle Bildschirme."""
        s = self.js(SEHEN)
        u = lambda x, y: (self.left + x * s["dpr"], self.top + y * s["dpr"])  # noqa: E731
        return N(da=s["da"], figure=u(s["x"], s["y"]), dpr=s["dpr"], size=(s["b"] * s["dpr"], s["h"] * s["dpr"]), liegt=(self.left, self.top), bretter=[(*u(*r[:2]), *u(*r[2:])) for r in s["bretter"]], schweif=s["schweif"])

    def packe_figur(self):
        x, y = self.sieh().figure
        self.mouse(x + 150 * self.sieh().dpr, y + 60)
        self.warte(100)
        self.mouse(x, y + 5)
        self.warte(500)
        self.mouse(x, y + 5)
        assert self.key(m.RUNTER)
        self.seen.clear()

    def packe_tafel(self, brett):
        l, o, r, u = brett
        griff = l + .5 * (r - l), o + .8 * (u - o)
        self.mouse(griff[0] + 4, griff[1])
        self.warte(300)
        self.mouse(*griff)
        self.warte(700)
        self.mouse(*griff)
        assert self.key(m.RUNTER)
        return griff

    def los(self): return self.key(m.HOCH)
