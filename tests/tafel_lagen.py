"""Acht Bildschirme, wie sie im Alltag aussehen, für die Wahl des Platzes einer Tafel (board_spot.py). Gemalt wird mit HTML unter die Bühne; was dort zählt, liest er aus dem Foto davon, wie am PC.
Für tests/test_tafelwahl_seite.py und die Bilder in den Belegen."""
import base64
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np

import attrappen as at
from morph.overlay.board_spot import LastLook, filled_cells
from tafel_im_browser import TafelImBrowser

SATZ = "Die Zelle gewinnt Energie, indem sie Zucker in kleinen Schritten abbaut und dabei Elektronen weiterreicht. "
LISTE = {"form": "liste", "text": "Merke", "eintraege": ["Zucker rein", "ATP raus", "Wasser und CO2 bleiben"]}
NETZ = {"form": "netz", "text": "Vom Zucker zur Energie", "knoten": [{"id": "z", "text": "Glucose"}, {"id": "p", "text": "Pyruvat"}, {"id": "c", "text": "Citratzyklus"}, {"id": "a", "text": "Atmungskette"}, {"id": "t", "text": "32 ATP"}],
        "kanten": [{"von": "z", "nach": "p"}, {"von": "p", "nach": "c"}, {"von": "c", "nach": "a"}, {"von": "a", "nach": "t"}]}
FORMEL = {"form": "formel", "text": r"P = \frac{\Delta E}{\Delta t}"}
MERKE = {"form": "liste", "text": "In Worten", "eintraege": ["mehr Energie, mehr Leistung", "weniger Zeit, mehr Leistung"]}
TITEL = {"form": "tafel", "text": "Zellatmung"}


def text(l, o, b, h, gr=17):
    """Fliesstext in echten Pixeln."""
    return f'<div style="position:absolute;left:{l}px;top:{o}px;width:{b}px;height:{h}px;overflow:hidden;font:{gr}px/1.65 Georgia,serif;color:#222">{SATZ * 60}</div>'


def fenster(l, o, r, u, titel, prozess="chrome.exe", innen="", grund="#fff"):
    return N(hwnd=abs(hash((l, o, titel))) % 9999, left=l, top=o, right=r, bottom=u, title=titel, process=prozess, minimized=False,
             html=f'<div style="position:absolute;left:{l}px;top:{o}px;width:{r - l}px;height:{u - o}px;background:{grund};overflow:hidden;box-shadow:0 0 0 1px #0004,0 12px 40px #0006"><div style="height:38px;background:#dfe3e7;'
                  f'font:14px/38px sans-serif;padding-left:16px;color:#333">{titel}</div><div style="position:absolute;inset:38px 0 0 0">{innen}</div></div>')


CODE = "".join(f'<div style="padding-left:{(i * 7 % 4) * 26}px">{z}</div>' for i, z in enumerate(["def zerlege(zucker, bis=None, sorgfaeltig=True, protokoll=print):", "schritte, energie = [], 0.0", "while zucker and (bis is None or len(schritte) &lt; bis):", "schritte.append(zucker.pop()); energie += schritte[-1].energie", "return schritte, energie", "&nbsp;"] * 9))
FOLIE = ('<div style="position:absolute;left:300px;top:40px;width:1000px;height:750px;background:#fff;color:#223;box-shadow:0 2px 12px #0005"><div style="font:44px sans-serif;padding:36px 60px 10px;color:#123">Leistung</div>'
         '<div style="font:italic 40px Georgia;padding:26px 90px">P = ΔE / Δt</div><div style="font:27px/1.9 sans-serif;padding:10px 60px">Wie viel Energie je Sekunde umgesetzt wird<br>Einheit: Watt<br>Ein Mensch in Ruhe: rund 80 W<br>Ein Herd: 2000 W</div></div>')
VIDEO = '<div style="position:absolute;left:60px;top:40px;width:1240px;height:700px;background:repeating-linear-gradient(100deg,#7a1f2b 0 22px,#c4573b 22px 41px,#24354f 41px 73px)"></div>' + text(1340, 40, 480, 900, 15)

# Name -> (Breite, Höhe, Fenster vorderstes zuerst, Aufruf, wohin sie soll). bei in echten Pixeln
LAGEN = {
    "volles Browserfenster": (1920, 1080, [fenster(0, 0, 1920, 1040, "Zellatmung, Wikipedia", innen=text(330, 40, 1080, 900))], dict(formen=[TITEL, NETZ], sinn="daneben", bei=(330, 290, 1410, 350)), "daneben"),
    "halbes Fenster": (1920, 1080, [fenster(0, 0, 960, 1040, "Zellatmung, Wikipedia", innen=text(50, 30, 850, 940))], dict(formen=[TITEL, NETZ], sinn="haupt"), "frei"),
    "Editor links, rechts leer": (1920, 1080, [fenster(0, 0, 1920, 1040, "zelle.py, Visual Studio Code", "code.exe", f'<div style="font:17px/1.55 monospace;color:#cdd6e0;padding:16px 70px">{CODE}</div>', "#1e2329")], dict(formen=[TITEL, NETZ]), "frei"),
    "Video auf dem anderen Bildschirm": (1920, 1080, [fenster(0, 0, 1920, 1040, "Zellatmung, Wikipedia", innen=text(330, 40, 1080, 900)), fenster(1920, 0, 3840, 1040, "Konzert, YouTube", innen=VIDEO, grund="#f4f4f4")], dict(formen=[TITEL, NETZ]), "rand"),
    "Folien": (1920, 1080, [fenster(0, 0, 1920, 1040, "Vorlesung 7.pdf", "acrobat.exe", FOLIE, "#8b9096")], dict(formen=[{"form": "tafel", "text": "Leistung"}, FORMEL, MERKE], sinn="daneben", bei=(370, 190, 720, 270)), "daneben"),
    "3440 mal 1440, schmale Seite": (3440, 1440, [fenster(0, 0, 3440, 1400, "Zellatmung, Wikipedia", innen=text(1220, 40, 1000, 1280))], dict(formen=[TITEL, NETZ]), "frei"),
    "zwei Fenster nebeneinander": (1920, 1080, [fenster(0, 0, 960, 1040, "Bericht.docx, Word", "winword.exe", text(70, 40, 800, 900)), fenster(960, 0, 1920, 1040, "Zellatmung, Wikipedia", innen=text(60, 40, 840, 900))], dict(formen=[TITEL, NETZ]), "hinten"),
    "leerer Desktop": (1920, 1080, [], dict(formen=[TITEL, NETZ], sinn="haupt"), "mitte"),
}
GRAU = """async d => { const b = new Image(); b.src = 'data:image/png;base64,' + d[0]; await b.decode(); const c = document.createElement('canvas'); c.width = d[1]; c.height = d[2]; const g = c.getContext('2d');
  g.drawImage(b, 0, 0, d[1], d[2]); const p = g.getImageData(0, 0, d[1], d[2]).data, a = []; for (let i = 0; i < p.length; i += 4) a.push(Math.round(.3 * p[i] + .59 * p[i + 1] + .11 * p[i + 2])); return a; }"""


class Augen(at.Augen):
    last_look = None

    def all_screens(self): return list(self.schirme)
    def screen(self): return self.schirme[self.nr]


class Lage:
    """Eine davon auf der echten Seite. frueher: wie bis 0.9.2, am festen Platz."""

    def __init__(self, browser, name, frueher=False, schirme=None, video=True, **mehr):
        self.width, self.height, self.fenster, self.ruf, self.soll = LAGEN[name]
        self.t = t = TafelImBrowser(browser, breite=self.width, hoehe=self.height, **mehr)
        self.w = w = t.w
        hier = [f for f in self.fenster if f.left < self.width]
        t.pg.evaluate("h => { const e = document.createElement('div'); e.id = 'pc'; e.style.cssText = 'position:fixed;inset:0;z-index:-1'; e.innerHTML = h; document.body.prepend(e); document.body.style.isolation = 'isolate'; }",
                      "".join(f.html for f in reversed(hier)) + '<div style="position:absolute;left:0;right:0;bottom:0;height:40px;background:#1b1f24"></div>')
        w.eyes = Augen(schirme or (((0, 0, self.width, self.height),) if all(f.left < self.width for f in self.fenster) else ((0, 0, self.width, self.height), (1920, 0, 1920, 1080))))
        w.hands.open, w.hands.mouse, w.hands.monitore_liste = self.fenster, (self.width // 4, self.height // 2), [{"bereich": (l, o, l + b, o + h), "arbeit": (l, o, l + b, o + h - 40)} for l, o, b, h in w.eyes.schirme]
        w.new_image()
        w.figure.board_is_fixed, w.figure.video_plays = (lambda: frueher), (lambda: video)
        self.zeilen = []
        w.log = N(write=lambda art, **f: self.zeilen.append((art, f)))
        a = w.view
        foto = base64.b64encode(self._nur_pc()).decode()
        halb = (a.image_width + 1) // 2, (a.image_height + 1) // 2
        self.grau = np.array(t.pg.evaluate(GRAU, [foto, *halb]), np.int16).reshape(halb[1], halb[0])
        w.eyes.last_look = LastLook(a, self.fenster, filled_cells(self.grau))

    def _nur_pc(self) -> bytes:
        """Der Bildschirm ohne die Bühne, wie ihn eine Aufnahme sieht."""
        self.t.pg.evaluate("[...document.body.children].forEach(e => { if (e.id !== 'pc') e.dataset.sicht = e.style.visibility, e.style.visibility = 'hidden'; })")
        with tempfile.TemporaryDirectory() as ort:
            self.t.pg.screenshot(path=f"{ort}/pc.png")
            foto = Path(ort, "pc.png").read_bytes()
        self.t.pg.evaluate("[...document.body.children].forEach(e => { if (e.id !== 'pc') e.style.visibility = e.dataset.sicht || ''; })")
        return foto

    def zeichne(self, **anders):
        r = {k: v for k, v in json.loads(json.dumps({**self.ruf, **anders})).items() if v is not None}
        if r.get("bei"):
            r["bei"] = [*self.w.view.to_image(*r["bei"][:2]), *self.w.view.to_image(*r["bei"][2:])]
        text_ = self.w._w_zeichne(r.pop("formen"), dauer_s=3000, **r)[0]
        self.t.fertig()
        return text_

    def figure(self):
        """(Feld, das ihr Körper bedeckt, in Seitenpixeln; ist sie klein?)"""
        x, y, klein = self.t.pg.evaluate("(() => { const m = document.getElementById('figur').getBoundingClientRect(); return [m.left + m.width / 2, m.top + m.height / 2, document.getElementById('figur').classList.contains('klein')]; })()")
        v = 0.62 if klein else 1.0
        return [x - 44 * v, y - 38 * v, x + 44 * v, y + 38 * v], klein

    def text_unter(self, r) -> float:
        """Wie viel davon über Text liegt, in irgendeinem Fenster (0 bis rund 1)."""
        a = self.w.view
        return self.w._screen_weight(a, with_mouse=False).disturbs([*a.to_image(*r[:2]), *a.to_image(*r[2:])])

    def tafel(self):
        """(Feld in echten Pixeln, Bildschirm)."""
        f = next(f for f in reversed(self.w._standing_on_screen()) if f["form"] == "tafel")
        a = self.w._mapping_of(f["schirm"])
        return [*a.to_screen(f["x"], f["y"]), *a.to_screen(f["x2"], f["y2"])], f["schirm"]
