"""Die echte Seite der Bühne im Browser und dahinter die echten Werkzeuge: Was sie senden, zeichnet die Seite; was die Seite fragt und meldet, bekommen sie. Gespielt sind nur Windows
und die Maus. Für tests/test_einteilung_seite.py."""
import json
import time

import attrappen as at
from morph.overlay import controls, stage
from morph.common import configuration
from morph.common.event_log import EventLog
from morph.tools.toolbox import Toolbox

GRUND = {"dunkel": "linear-gradient(155deg,#8fa3ad,#5d6f79)", "hell": "linear-gradient(155deg,#edf1f3,#cfd8de)"}
# Alles, was auf der Tafel geschrieben steht, mit seinem Rechteck; dazu, was über den Rand der Tafel ragt oder sich überdeckt
SIEHT = """(() => {
  const k = [...document.querySelectorAll('.brett:not(.weg)')].at(-1), aus = { klein: 99, wort: '', raus: [], ueber: [], felder: [], n: 0 }; if (!k) return aus; const b = k.getBoundingClientRect(); aus.brett = [b.left, b.top, b.right, b.bottom];
  const gs = [...document.querySelectorAll('#tafel > g:not(.weg)')], texte = [];
  for (const g of gs) {
    const T = g.getAttribute('transform'), s = T ? parseFloat(T.slice(7)) : 1; aus.felder.push([g.dataset.nr, ...(r => [r.left, r.top, r.right, r.bottom])(g.getBoundingClientRect())]);
    for (const t of g.querySelectorAll('text')) { if (!t.textContent.trim() || t.closest('.flug') || getComputedStyle(t).opacity === '0' || getComputedStyle(t).visibility === 'hidden') continue; const r = t.getBoundingClientRect(), gr = +t.getAttribute('font-size') * s, cp = t.style.clipPath; if (r.width < 1) continue; if (/100%|110%/.test(cp)) continue;
      const q = { t: t.textContent, g: g.dataset.nr, l: r.left, o: r.top + gr * .22, r: r.right, u: r.bottom - gr * .22, gr, modell: !!g.modell, formel: !!(g.form && g.form.form === 'formel') };  // in einer Formel rücken die Zeichen absichtlich zusammen
      texte.push(q); if (gr < aus.klein) { aus.klein = gr; aus.wort = t.textContent; } }
  }
  aus.n = texte.length; for (const q of texte) if (q.l < b.left - 1 || q.r > b.right + 1 || q.o < b.top - 1 || q.u > b.bottom + 1) aus.raus.push(q.t);
  texte.forEach((a, i) => { for (const c of texte.slice(i + 1)) { const x = Math.min(a.r, c.r) - Math.max(a.l, c.l), y = Math.min(a.u, c.u) - Math.max(a.o, c.o); if (x > 1.5 && y > 1.5) aus.ueber.push([a.t, c.t, Math.round(x), Math.round(y), a.g === c.g && a.formel]); } });
  return aus; })()"""


class TafelImBrowser:
    def __init__(self, browser, breite=1920, hoehe=1080, dpr=1.0, ton="dunkel", ruhig=False, teilt=True, ohne_grafik=True):
        """ohne_grafik: Die Figur nimmt keine Grafikkarte. Ein 3D-Modell zeichnet dann als Standbild; es braucht False."""
        self.b, self.h, self.dpr = breite, hoehe, dpr
        self.pg = browser.new_page(viewport={"width": round(breite / dpr), "height": round(hoehe / dpr)}, device_scale_factor=dpr, reduced_motion="reduce" if ruhig else "no-preference")
        self.fehler, self.post, self.open, self.antworten = [], [], [], []
        self.pg.on("pageerror", lambda e: self.fehler.append(str(e)))
        self.pg.on("console", self._konsole)
        html = stage.page().replace("<body>", f'<body style="background:{GRUND[ton]}">')
        if ohne_grafik:
            html = html.replace('<script type="module">', "<script>HTMLCanvasElement.prototype.getContext = (alt => function (art, ...a) { return art === 'webgl2' ? null : alt.call(this, art, ...a); })(HTMLCanvasElement.prototype.getContext);</script><script type=\"module\">", 1)
        self.pg.set_content(html)
        self.bis("window.bereit === true")
        for d in ({"art": "tafel", "ton": ton}, {"art": "schirm", "links": 0, "oben": 0, "breite": breite, "hoehe": hoehe}, {"art": "zustand", "zustand": "idle"}):
            self.send(d)
        self.w = Toolbox(at.Haende(), at.Augen(schirme=((0, 0, breite, hoehe),)), self, at.Mund(), at.Freigabe(), configuration.read().rules, EventLog(None), at.stoppknopf())
        self.w.options.arranges_board = teilt
        self.w.new_image()

    def send(self, d):
        self.post.append(d)
        self.pg.evaluate("d => window.befehl(d)", json.loads(json.dumps(d)))

    def _konsole(self, n):
        if n.type == "error" or n.type == "warning" and "GPU stall" not in n.text and "Zeichnung" in n.text:
            self.fehler.append(n.text)
        elif n.text.startswith('ANTWORT:{"art":"fertig"'):
            self.da = max(self.da, json.loads(n.text[8:])["nr"])
        elif n.text.startswith("ANTWORT:"):
            self.antworten.append(json.loads(n.text[8:]))
        elif n.text.startswith(controls.ARRANGEMENT):
            self.open.append(("einteilung", controls.read_arrangement(n.text[len(controls.ARRANGEMENT):])))
        elif n.text.startswith(controls.BOARD):
            self.open.append(("gelegt", controls.read_placed(n.text[len(controls.BOARD):], 0, 0)))

    def erledige(self):
        """Was die Seite wollte (im Betrieb ein eigener Faden)."""
        while self.open:
            was, k = self.open.pop(0)
            if was == "einteilung":
                self.w.send_arrangement(k["id"])
            else:
                self.w.board_was_dragged(k["id"], k["kasten"], *([k["plan"]] if "plan" in k else []))

    def warte(self, ms):
        self.pg.wait_for_timeout(ms)
        self.erledige()

    def bis(self, js, ms=15000):
        ende = time.monotonic() + ms / 1000
        while time.monotonic() < ende:
            if w := self.pg.evaluate(js):
                return w
            self.pg.wait_for_timeout(20)
        raise AssertionError(js)

    def fertig(self, ms=60000):
        """Bis gezeichnet ist, was geschickt wurde."""
        self.nr += 1
        self.pg.evaluate(f"window.befehl({{ art: 'fertig', nr: {self.nr} }})")
        ende = time.monotonic() + ms / 1000
        while self.da < self.nr:
            assert time.monotonic() < ende, "die Bühne zeichnet noch immer"
            self.pg.wait_for_timeout(20)
        self.erledige()
    nr = da = 0

    def zeichne(self, formen, **mehr):
        text = self.w._w_zeichne(formen, dauer_s=3000, **mehr)[0]
        return text

    def tafel(self):
        return next(f for f in reversed(self.w._standing_on_screen()) if f["form"] == "tafel")

    # -- Die Hand an der Ecke --
    def mouse(self, x, y): self.send({"art": "maus", "x": x * self.dpr, "y": y * self.dpr})
    def finger(self, wie): self.send({"art": "finger", "wie": wie, "tue": {"was": "zieh"}})

    def fass(self, ecke="so"):
        l, o, r, u = self.sieh()["brett"]
        x, y = (r if "o" in ecke else l) - 4 * (1 if "o" in ecke else -1), (u if "s" in ecke else o) - 4 * (1 if "s" in ecke else -1)
        self.mouse(x, y)
        self.warte(60)  # die Seite fragt, wie sich die Tafel ordnet
        self.warte(20)
        self.finger("unten")
        self.place = (x, y)
        return x, y

    def zieh(self, dx, dy, schritte=10, pause=16):
        x, y = self.place
        for i in range(1, schritte + 1):
            self.mouse(x + dx * i / schritte, y + dy * i / schritte)
            self.warte(pause)
        self.place = (x + dx, y + dy)

    def lass(self):
        self.finger("los")
        self.warte(700)
        self.fertig()

    def auf(self, b, h):
        """An der Ecke auf diese Grösse gezogen."""
        self.fass()
        l, o, r, u = self.sieh()["brett"]
        self.zieh(b - (r - l), h - (u - o), 6, 10)
        self.warte(400)
        self.lass()

    def sieh(self):
        s = self.pg.evaluate(SIEHT)
        s["ueber"] = [u[:4] for u in s["ueber"] if not u[4]]
        return s

    def bild(self, name, rand=18):
        l, o, r, u = self.sieh()["brett"]
        x, y = max(l - rand, 0), max(o - rand, 0)
        self.pg.screenshot(path=str(name), clip={"x": x, "y": y, "width": min(r + rand, self.b / self.dpr) - x, "height": min(u + rand, self.h / self.dpr) - y})

    def zu(self): self.pg.close()
