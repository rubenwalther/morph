"""Kein Test: die echte Seite der Bühne auf zwei Bildschirmen, mit gestellter Uhr. Echt sind auch der Fang, der Umzug (buehne.Umzug), die Bedienung und die Werkzeuge; gespielt sind Windows und Qt. Das Fenster
liegt sofort neu, Grösse und Skalierung kommen in der Seite erst etwas später an, wie am PC. Alle Orte in echten Pixeln über alle Bildschirme. Für test_ziehen_seite.py."""
import json
import time
from types import SimpleNamespace as N

import numpy as np

import attrappen as at
import maus_attrappe as m
from dirigent import bedienung as b
from dirigent import buehne, konfig, tafelwahl
from dirigent.protokoll import Protokoll
from dirigent.werkzeuge import Werkzeuge
from test_schirme import Augen
from test_uebergaenge_seite import Gestellt

VERZUG_S = 0.06
SEHEN = """(() => { const f = document.getElementById('figur'), m = new DOMMatrix(f.style.transform), r = { left: m.e, top: m.f }, q = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  return { da: document.body.style.opacity !== '0' && !f.classList.contains('versteckt'), x: r.left, y: r.top, b: innerWidth, h: innerHeight, dpr: devicePixelRatio,
    bretter: [...document.querySelectorAll('.brett:not(.weg):not(.fremd)')].map(q), schweif: !!document.querySelector('#spur path').getAttribute('d') }; })()"""


class Leitung(at.Buehne):
    """Statt buehne.Buehne: Was das Hauptprogramm sendet, geht über den Umzug an die Seite."""
    def __init__(self, z): super().__init__(); self.z, self.figur_ort = z, None
    def lebt(self): return True
    def frage(self, d, frist): self.sende(d); return {"ok": True}
    def sende(self, d): super().sende(d); self.z.vom_hauptprogramm(d)


class Zwei(Gestellt):
    def __init__(self, browser, monkeypatch, schirme, **mehr):
        """schirme: (links, oben, breite, hoehe, Skalierung), auf dem ersten beginnt er."""
        self.schirme, self.umzug, self.eingang, self.spaeter, self.jetzt, self.gesehen, self.umzuege = schirme, None, [], [], 0.0, [], []
        l, o, br, h, dpr = schirme[0]
        super().__init__(browser, monkeypatch, breite=round(br / dpr), hoehe=round(h / dpr), dpr=1.0, **mehr)
        self.links, self.oben, self.haelt = l, o, False  # haelt: Er hat ein fremdes Fenster an der Maus
        self.umzug = buehne.Umzug(self._lege, lambda d: True, self._ankunft, lambda s, tue: self.spaeter.append((self.jetzt + s, tue)), lambda: self.haelt)
        self.leitung = Leitung(self)
        self.w = w = Werkzeuge(at.Haende(), Augen(tuple(s[:4] for s in schirme)), self.leitung, at.Mund(), at.Freigabe(True), konfig.lies().regeln, Protokoll(None), at.stoppknopf())
        w.haende.monitore_liste = [{"bereich": (s[0], s[1], s[0] + s[2], s[1] + s[3]), "arbeit": (s[0], s[1], s[0] + s[2], s[1] + s[3] - round(48 * s[4]))} for s in schirme]
        self.d.werkzeuge, self.d.buehne = w, self.leitung
        w.merke_heim, w.selbst_gewaehlt, w.im_auftrag = self.bedienung.wohnt, self.bedienung.selbst_gewaehlt, lambda: False
        w.sein_platz, w.platz_auf = self.bedienung._gemerkt, lambda: self.bedienung._heimat().get("auf")
        self._skaliere(schirme[0])
        self.maus(l + br // 2, o + 40)
        w.augen.folge_dem_zeiger()
        w.buehne_zum_auftrag()
        w.neues_bild()
        self.warte(4000)

    # -- Hauptprogramm, Bühne, Seite --
    def _sende(self, befehl): self.pg.evaluate("d => window.befehl(d)", befehl)
    def sende(self, **befehl): self.vom_hauptprogramm(befehl) if self.umzug is not None else self._sende(befehl)
    def vom_hauptprogramm(self, d): self.umzug.schirm(d) if d.get("art") == "schirm" else self.umzug.dann(lambda: self._sende(d), str(d.get("art")))

    def _ankunft(self, d):  # wie in buehne.haupt
        if d.get("art") == "schirm":
            self._sende({"art": "maus", "x": self.ort[0], "y": self.ort[1]})
        self._sende(d)

    def _lege(self, d):
        if (d["links"], d["oben"]) != (self.links, self.oben):
            self.umzuege.append(self.js(SEHEN)["da"])  # war beim Schieben noch etwas zu sehen?
        self.links, self.oben = d["links"], d["oben"]
        self.spaeter.append((self.jetzt + VERZUG_S, lambda s=next(s for s in self.schirme if s[:2] == (d["links"], d["oben"])): self._skaliere(s)))

    def _skaliere(self, s):
        self.pg.set_viewport_size({"width": round(s[2] / s[4]), "height": round(s[3] / s[4])})
        self.pg.evaluate(f"Object.defineProperty(window, 'devicePixelRatio', {{ configurable: true, get: () => {s[4]} }})")

    def _konsole(self, n):  # nur sammeln: Mitten in einem Ruf an die Seite lässt sich keiner beantworten
        self.roh.append(n.text)
        self.fehler.append(n.text) if n.type == "error" else self.eingang.append(n.text)

    def _lies(self, t):
        if t.startswith(b.FLAECHEN):
            self.fang.setze(*(((), False) if self.umzug.zieht else b.lies_flaechen(t[len(b.FLAECHEN):], self.links, self.oben, time.monotonic())))
        elif t.startswith(buehne.ANTWORT) and (a := buehne.lies_seitenantwort(t[len(buehne.ANTWORT):], self.links, self.oben)) and a["von"] in ("umzug", "passt"):
            self.umzug.antwort(a["nr"])
        elif not self.umzug.zieht and t.startswith(b.HINUEBER):
            self._klick(b.lies_hinueber(t[len(b.HINUEBER):]))
        elif not self.umzug.zieht and t.startswith(b.TAFEL):
            self._klick(b.lies_gelegt(t[len(b.TAFEL):], self.links, self.oben))
        elif t.startswith(b.PLATZ):
            self._klick({"was": "platz", "wo": b.lies_platz(t[len(b.PLATZ):])})
        elif t.startswith(buehne.WO) and (wo := buehne.lies_wo(t[len(buehne.WO):], self.links, self.oben)):
            self.leitung.figur_ort = wo

    def _klick(self, k):  # im Hauptprogramm, sofort statt in dessen Faden
        k = b.lies_zeile(json.dumps({"art": "klick", **k}))
        self.tat.append(k)
        getattr(self.bedienung, "_" + k["was"])(k)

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
        """Ab jetzt sieht er wie am PC nach, ob unter der ruhenden Figur Text steht (tafelwahl.figur_frei), an der gestellten Uhr und ohne eigenen Faden. text(x, y): Steht dort etwas? self.fotos: wann er
        sich den ganzen Bildschirm ansah."""
        class Faden:
            def __init__(self, target, args=(), **k): self.start = lambda: target(*args)
            def is_alive(self): return False
        monkeypatch.setattr(tafelwahl, "time", N(monotonic=lambda: 1000 + self.jetzt, perf_counter=time.perf_counter))
        monkeypatch.setattr(tafelwahl, "threading", N(Thread=Faden))
        self.fotos, self.w.haende.offen, z = [], fenster, tafelwahl.ZELLE

        def foto(a):
            self.fotos.append(self.jetzt)
            return tafelwahl.Blick(a, self.w.haende.fenster(), np.array([[float(text(*a.zum_schirm((i + .5) * z, (j + .5) * z))) for i in range(-(-a.bild_breite // z))] for j in range(-(-a.bild_hoehe // z))]), [])

        def stueck(k):  # Zeilen, wo Text steht
            l, o, r, u = (int(v) for v in k)
            return np.array([[[20 if y % 12 in (4, 5, 6) and x % 3 == 0 and text(x, y) else 250] * 3 for x in range(l, r)] for y in range(o, u)], np.uint8)
        self.w.augen.sieh_nach, self.w.augen.schau = foto, stueck

    def schleife(self, s):
        for _ in range(round(s * 2)):
            self.warte(500)
            self.w.wieder_weg()
            self.w.figur_frei()
        return self.sieh().figur

    def auftrag(self, x, y):
        """Einer, bei dem er nirgends hinfliegt, mit der Maus an dieser Stelle."""
        self.maus(x, y)
        self.w.im_auftrag = lambda: True
        self.w.augen.folge_dem_zeiger()
        self.w.buehne_zum_auftrag()
        self.w.neues_bild()
        self.sende(art="zustand", zustand="thinking")
        self.warte(1500)
        self.w.auftrag_zu_ende()
        self.sende(art="zustand", zustand="idle")

    # -- die Hand des Nutzers --
    def maus(self, x, y):
        self.ort = self.w.haende.maus = self.w.augen.maus = (round(x), round(y))
        self.fang._ort = self.ort
        self.fang.ereignis(m.BEWEGT, *self.ort, True)
        if not self.umzug.zieht:
            self._sende({"art": "maus", "x": self.ort[0], "y": self.ort[1]})
        self.pumpe()

    def taste(self, was):
        self.gemeldet = []
        nahm = self.fang.ereignis(was, *self.ort, True)
        for wie, tue in self.gemeldet:
            self._sende({"art": "finger", "wie": wie, "tue": tue, **({"bei": list(self.ort)} if self.umzug.zieht else {})})
        self.pumpe()
        return nahm

    def geh_nach(self, x, y, schritte=12, sieh=False):
        """Alle 33 ms ein Stück, wie eine Hand. sieh: und nach jedem merkt er sich, was zu sehen war."""
        x0, y0 = self.ort
        for i in range(1, schritte + 1):
            self.maus(x0 + (x - x0) * i / schritte, y0 + (y - y0) * i / schritte)
            self.warte(33)
            if sieh:
                self.gesehen.append((self.ort, self.sieh()))

    def sieh(self):
        """Was zu sehen ist, in echten Pixeln über alle Bildschirme."""
        s = self.js(SEHEN)
        u = lambda x, y: (self.links + x * s["dpr"], self.oben + y * s["dpr"])  # noqa: E731
        return N(da=s["da"], figur=u(s["x"], s["y"]), dpr=s["dpr"], groesse=(s["b"] * s["dpr"], s["h"] * s["dpr"]), liegt=(self.links, self.oben), bretter=[(*u(*r[:2]), *u(*r[2:])) for r in s["bretter"]], schweif=s["schweif"])

    def packe_figur(self):
        x, y = self.sieh().figur
        self.maus(x + 150 * self.sieh().dpr, y + 60)
        self.warte(100)
        self.maus(x, y + 5)
        self.warte(500)
        self.maus(x, y + 5)
        assert self.taste(m.RUNTER)
        self.gesehen.clear()

    def packe_tafel(self, brett):
        l, o, r, u = brett
        griff = l + .5 * (r - l), o + .8 * (u - o)
        self.maus(griff[0] + 4, griff[1])
        self.warte(300)
        self.maus(*griff)
        self.warte(700)
        self.maus(*griff)
        assert self.taste(m.RUNTER)
        return griff

    def los(self): return self.taste(m.HOCH)
