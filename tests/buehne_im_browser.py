"""Die echte Seite der Bühne in einem Browser, dazu der echte Fang (controls.ClickCatcher) und die echte Bedienung. Gespielt sind nur Windows und das Eingabefeld:
Was der Fang nicht nimmt, zählt als Klick ins Fenster darunter. Für tests/test_bedienung_seite.py."""
import json
import threading
import time
from types import SimpleNamespace as N

import maus_attrappe as m
from morph.overlay import controls as b
from morph.overlay import stage
from morph.common.event_log import EventLog

# Was sich überlappt oder über den Rand ragt: alles, was gerade zu sehen ist, jedes mit jedem. Ein Tropfen und die Figur sind rund. Erlaubt ist nur, was zusammengehört:
# das Kreuz an seiner Ecke, die Marke am Körper. Ein Pixel zählt noch nicht
STOERT = """(() => {
  const da = e => { const s = getComputedStyle(e); return s.visibility === 'visible' && +s.opacity > .5 && !e.closest('.weg'); }, dinge = [];
  const k = (name, e) => { const r = e.getBoundingClientRect(); if (r.width && da(e)) dinge.push({ name, l: r.left, o: r.top, r: r.right, u: r.bottom }); };
  const f = document.getElementById('figur'), w = new DOMMatrix(f.style.transform), m = f.classList.contains('versteckt') ? document.getElementById('bedienung').getBoundingClientRect() : { left: w.e, top: w.f }, g = parseFloat(document.getElementById('figur').style.getPropertyValue('--g')) || 1, klein = document.getElementById('figur').classList.contains('klein') ? .62 : 1;
  dinge.push({ name: 'figur', x: m.left, y: m.top + 4 * g * klein, a: 35 * g * klein });
  if (document.querySelector('#figur.bedient')) for (const e of document.querySelectorAll('.tropfen')) if (da(e)) { const r = e.getBoundingClientRect(); dinge.push({ name: 'tropfen ' + JSON.parse(e.dataset.tue).was, x: (r.left + r.right) / 2, y: (r.top + r.bottom) / 2, a: r.width / 2 }); }
  for (const [n, q] of [['karte', '#karte.da'], ['satz', '#blase.da'], ['wort', '.wort.satz.da'], ['kreuzwort', '.wort.da:not(.satz)'], ['eingabe', '#platte.da'], ['zettel', '#zettel:not(.aus) .zettelkarte'], ['zeile', '#stand .da']]) for (const e of document.querySelectorAll(q)) k(n, e);
  const aus = [], raus = d => { const [l, o, r, u] = d.a ? [d.x - d.a, d.y - d.a, d.x + d.a, d.y + d.a] : [d.l, d.o, d.r, d.u]; return Math.max(-l, -o, r - innerWidth, u - innerHeight); };
  const tief = (a, b) => { if (a.a && b.a) return a.a + b.a - Math.hypot(a.x - b.x, a.y - b.y); if (b.a) return tief(b, a); if (a.a) return a.a - Math.hypot(Math.max(b.l - a.x, 0, a.x - b.r), Math.max(b.o - a.y, 0, a.y - b.u)); return Math.min(a.r - b.l, b.r - a.l, a.u - b.o, b.u - a.o); };
  dinge.forEach((a, i) => { if (raus(a) > 1) aus.push(`${a.name} ragt ${Math.round(raus(a))} px hinaus`); for (const b of dinge.slice(i + 1)) if (tief(a, b) > 1) aus.push(`${a.name} und ${b.name}: ${Math.round(tief(a, b))} px`); }); return aus;
})()"""
GRUND = {"dunkel": "linear-gradient(155deg,#3a4147,#23282d)", "hell": "linear-gradient(155deg,#edf1f3,#cfd8de)"}


class ImBrowser:
    """x und y sind überall Seitenpixel, wie man sie im Bild misst."""

    def __init__(self, browser, breite=1280, hoehe=760, dpr=1.0, ton="dunkel", werte=None, name="Juno", ohne_grafik=False, ruhig=False):
        """ruhig: Bewegungen sind in Windows ausgeschaltet. Dann steht alles gleich an seinem Platz; so misst man, wo etwas liegt, auch auf einem beschäftigten Rechner."""
        self.b, self.h, self.dpr = breite, hoehe, dpr
        self.pg = browser.new_page(viewport={"width": breite, "height": hoehe}, device_scale_factor=dpr, reduced_motion="reduce" if ruhig else "no-preference")
        self.fehler, self.roh, self.tat, self.eingabe, self.durch, self.place = [], [], [], None, 0, (0.0, 0.0)
        self.fang = b.ClickCatcher(self._gefangen)
        self.pg.on("pageerror", lambda e: self.fehler.append(str(e)))
        self.pg.on("console", self._konsole)
        html = stage.page().replace("<body>", f'<body style="background:{GRUND[ton]}">')
        if ohne_grafik:
            html = html.replace('<script type="module">', "<script>HTMLCanvasElement.prototype.getContext = (alt => function (art, ...a) { return art === 'webgl2' ? null : alt.call(this, art, ...a); })(HTMLCanvasElement.prototype.getContext);</script><script type=\"module\">", 1)
        self.pg.set_content(html)
        self.bis("window.bereit === true")
        self.d = N(stage=N(send=self._sende), log=EventLog(None), config=Konfig(werte or {}), ear=N(listening=threading.Event(), deaf=lambda: False), figure=N(asleep=False),
                   always_listens=lambda: self.d.config["ohr"]["modus"] == "immer", wake_name=lambda: name, approval_card=N(key_name="die rechte Umschalttaste"), bubble=lambda t, red=False: self.send(art="sage", text=t))
        self.d.figure.sleep = self._schlafen
        self.d.ear.listening.set()
        self.karten = stage.Stage(False, None)  # zählt die Karten und schreibt auf die Knöpfe, was sie tun
        self.send(art="tafel", ton=ton)
        self.send(art="schirm", links=0, oben=0, breite=round(breite * dpr), hoehe=round(hoehe * dpr))
        self.send(art="helligkeit", breite=16, hoehe=9, werte=[40 if ton == "dunkel" else 236] * 144)
        self.send(art="zustand", zustand="idle")
        self.bedienung = b.Controls(self.d)
        self.bedienung.check()

    # -- Hauptprogramm an Seite --
    def _sende(self, befehl): self.pg.evaluate("d => window.befehl(d)", befehl)
    def send(self, **befehl): self._sende(befehl)
    def js(self, text, arg=None): return self.pg.evaluate(text, arg) if arg is not None else self.pg.evaluate(text)

    def _schlafen(self, an):
        self.d.figure.asleep = an
        self.send(art="aussehen", schlaeft=an)
        self.send(art="zustand", zustand="stopped" if an else "idle")

    def karte(self, aktion="Soll ich das abschicken?", ziel="An: Hausverwaltung", inhalt="Guten Tag\n\nDie Heizung im dritten Stock ist seit gestern kalt. Können Sie diese Woche jemanden schicken?", **mehr):
        from morph.common.texts import T
        h = T("karte.hinweis", taste="rechte Umschalttaste")
        k = self.karten._give_number({"art": "karte", "rest": T("karte.rest"), "aktion": aktion, "ziel": ziel, "inhalt": inhalt, "hinweis": h, "fest": False, "tasten": ["rechte Umschalttaste", "Escape"], **mehr})
        self._sende(k)
        return k["karte"]

    # -- Seite an Bühne, wie in stage.main --
    def _konsole(self, n):
        t = n.text
        self.roh.append(t)
        if n.type == "error":
            self.fehler.append(t)
        elif t.startswith(b.AREAS):
            gelesen = b.read_areas(t[len(b.AREAS):], 0, 0, time.monotonic())
            if json.loads(t[len(b.AREAS):])["f"] and not gelesen[0]:  # zu gross, zu viele, Unsinn: Dann gälte kein einziger Knopf
                self.fehler.append("die Bühne nimmt diese Knöpfe nicht an: " + t[:600])
            self.fang.set_areas(*gelesen)
            if self.eingabe is not None:
                self.eingabe = next((f.action["kasten"] for f in self.fang.areas if f.action["was"] == "tippen_ab" and f.action.get("kasten")), self.eingabe)

    def _gefangen(self, wie, f): self.gemeldet.append((wie, f.action if f else {}))

    def _nachricht(self):
        for wie, tue in self.gemeldet:
            self.send(art="finger", wie=wie, tue=tue)
            if wie != "klick" or not tue.get("was"):
                continue
            self.tat.append(tue)
            if tue["was"] == "tippen":
                self.eingabe = tue["kasten"]
                self.send(art="eingabe", an=True)
            elif tue["was"] in ("tippen_ab", "tippen_zu"):
                self.eingabe = None
                self.send(art="eingabe", an=False)
            elif tue["was"] == "mikro":
                self.bedienung._microphone({})
                self.bedienung.check()
        self.gemeldet = []
    gemeldet: list = []

    # -- Die Hand des Nutzers --
    def geh(self, x, y, schritte=8, pause=16):
        x0, y0 = self.place
        for i in range(1, schritte + 1):
            self.stell(x0 + (x - x0) * i / schritte, y0 + (y - y0) * i / schritte)
            self.warte(pause)

    def stell(self, x, y):
        self.place = (x, y)
        self.fang._place = (round(x * self.dpr), round(y * self.dpr))
        self.fang.event(m.BEWEGT, *self.fang._place, True)
        self.send(art="maus", x=self.fang._place[0], y=self.fang._place[1])

    def druecke(self, echt=True): return self._taste(m.RUNTER, echt)
    def lass(self, echt=True): return self._taste(m.HOCH, echt)

    def _taste(self, was, echt):
        self.gemeldet = []
        nahm = self.fang.event(was, round(self.place[0] * self.dpr), round(self.place[1] * self.dpr), echt)
        self.durch += not nahm
        self._nachricht()
        return nahm

    def click(self, x=None, y=None, echt=True):
        if x is not None:
            self.geh(x, y)
        self.druecke(echt)
        self.warte(40)
        return self.lass(echt)

    def warte(self, ms): self.pg.wait_for_timeout(ms)

    def bis(self, js, ms=6000):  # wait_for_function geht nicht: Die Seite verbietet eval
        ende = time.monotonic() + ms / 1000
        while time.monotonic() < ende:
            if w := self.pg.evaluate(js):
                return w
            self.pg.wait_for_timeout(30)
        raise AssertionError(js)

    # -- Nachsehen --
    def knoepfe(self): return [f.action["was"] for f in self.fang.areas]

    def ort_von(self, was):
        """Mitte und Radius oder halbe Grösse des gemeldeten Knopfs."""
        l, o, r, u = next(f.box for f in self.fang.areas if f.action["was"] == was)
        return (l + r) / 2 / self.dpr, (o + u) / 2 / self.dpr, (r - l) / 2 / self.dpr

    def kasten(self, wahl): return self.js("q => { const e = document.querySelector(q); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }", wahl)
    def figure(self):  # wo ihr Körper ist. In der Kante zählt der Kasten der Knöpfe; sonst liegen die bei Aurora an ihrem Platz, auch wenn sie unterwegs ist
        return self.js("(() => { const f = document.getElementById('figur'), r = document.getElementById('bedienung').getBoundingClientRect(), m = new DOMMatrix(f.style.transform); return f.classList.contains('versteckt') || f.classList.contains('kuppe') ? [r.left, r.top] : [m.e, m.f]; })()")

    def knopfplatz(self): return self.js("(() => { const r = document.getElementById('bedienung').getBoundingClientRect(); return [r.left, r.top]; })()")

    def steht(self, ms=9000):
        """Wartet, bis sich nichts mehr bewegt (auf einem beschäftigten Rechner dauert das länger), und gibt die Mitte der Figur."""
        alt, gleich, ende = None, 0, time.monotonic() + ms / 1000
        while time.monotonic() < ende:
            self.warte(50)
            neu = self.js("[...document.querySelectorAll('#bedienung,.tropfen,#blase,#karte,#platte,.wort,.kreuz')].map(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return [r.left, r.top, r.width, s.opacity, s.visibility].join(); }).join(';')")
            gleich = gleich + 1 if neu == alt else 0
            if gleich >= 3:
                return self.figure()
            alt = neu
        raise AssertionError("die Bühne kommt nicht zur Ruhe")

    def hin(self):
        """Fährt zur Figur, bis die Tropfen offen sind."""
        for _ in range(4):  # auf einem beschäftigten Rechner flog er eben noch weiter
            x, y = self.steht()
            self.geh(x - 200 if x > 300 else x + 200, y)
            self.geh(x, y + 6)
            try:
                self.bis("document.getElementById('figur').classList.contains('bedient')", 2000)
                break
            except AssertionError:
                continue
        else:
            raise AssertionError("die Tropfen gehen nicht auf")
        x, y = self.steht()
        self.warte(200)  # und jeder Knopf stand lange genug
        return x, y

    def stoert(self): return self.js(STOERT)

    def bild(self, name, ausschnitt=None):
        self.pg.screenshot(path=str(name), **({"clip": dict(zip(("x", "y", "width", "height"), ausschnitt))} if ausschnitt else {}))

    def zu(self): self.pg.close()


class Konfig(dict):
    def __init__(self, werte):
        super().__init__({"ohr": {"immer_zuhoeren": True, "modus": "morph"} | werte.pop("ohr", {})} | werte)
        self.values = self
