"""WebGrid unter Bedingungen, die so gemein sind wie Windows beim Nutzer (24.12.2026: Auf dem Xvfb traf jeder Klick, unter Windows stand am Schluss 0 von 0).

Zwei Bildschirme (-1680,0 und 0,0, 3440x1440), ein Browser über den ganzen breiten, WebGrid als canvas in der Mitte, daneben Anzeigen, die mitzählen. Dazu, einzeln schaltbar:
  hand   SetCursorPos und jedes Ereignis von SendInput brauchen 1 bis 15 ms, weil sie zuerst durch die eigenen Mausmelder gehen (controls.ClickCatcher, wirklich gerufen); GetLastInputInfo zählt schon davor;
         ein Faden sieht wie die Tastenschleife alle paar Tausendstel nach der Maus, und einer hält Python auf Trab. Bewegt und klickt der wirkliche windows.Hand
  foto   ein Bild dauert 30 bis 80 ms und zeigt, was in seiner Mitte dastand
  titel  der Titel der Seite ändert sich drei-, viermal in der Sekunde ("8.2 BPS - WebGrid")
  flackern  das Fenster ist alle anderthalb Sekunden für ein paar Bilder leer
  start  es geht erst nach einem Klick auf Start los
  traege die nächste Kachel erscheint 60 bis 140 ms nach dem Klick, die alte bleibt so lange stehen
  grob   das Feld ist nur ungefähr angegeben, mit den Anzeigen darin
  daneben jeder zehnte SetCursorPos landet zuerst daneben (Bildschirme mit verschiedener Skalierung)
  zittern eine Hand liegt auf der Maus: alle paar Hundertstel ein, zwei Pixel, echte Eingaben
  fragen Windows braucht 0.3 bis 0.9 s für die Antwort, was an einer Stelle liegt

    python3 tests/webgrid_gemein.py [Seite 30] [Sekunden 10] [alles oder ein paar davon, sonst jedes einzeln und dann alles]
"""
import json
import os
import random
import sys
import threading
import time

import webgrid as wg
from morph.overlay import controls
from morph.desktop import windows as w
from morph.reflex import reflexes as R

ALLES = ("hand", "foto", "titel", "flackern", "start", "traege", "grob", "daneben", "fragen", "zittern")
LINKS, BREITE, HOEHE = -1680, 5120, 1440  # der ganze Schreibtisch
SEITE = """<!doctype html><meta charset=utf-8><title>WebGrid</title><style>html,body{margin:0;height:100%;background:#fff;font:16px Arial;overflow:hidden}header{padding:16px 40px;font-size:22px}
#g{position:absolute;left:50%;top:120px;width:900px;height:900px;margin-left:-450px}canvas{display:block}.n{position:absolute;top:300px;font-size:64px;font-weight:700}#b{position:absolute;left:350px;top:420px;width:200px;height:60px;font-size:24px;background:#111;color:#fff;border:0}
#leer{position:fixed;inset:0;background:#fff;display:none}</style><header>Neural control: click the blue tile as fast as you can</header><div class=n style="right:calc(50% + 490px)" id=l>0.0</div><div class=n style="left:calc(50% + 490px)" id=r>0</div><div id=g></div><div id=leer></div><script>
const N = @N@, M = @M@, W = 900, q = W / N, g = document.getElementById('g'), c = document.createElement('canvas'), x = c.getContext('2d'), stand = window.stand = { richtig: 0, falsch: 0, leer: 0, start: !M.start }; let ziel = -1, von = 0, wartet = false; c.width = c.height = W; g.append(c);
const male = () => { x.fillStyle = '#fff'; x.fillRect(0, 0, W, W); x.strokeStyle = '#d5d5d5'; for (let i = 0; i <= N; i++) { x.beginPath(); x.moveTo(i * q, 0); x.lineTo(i * q, W); x.moveTo(0, i * q); x.lineTo(W, i * q); x.stroke(); } if (ziel >= 0) { x.fillStyle = '#1f6fff'; x.fillRect(ziel % N * q + 1, Math.floor(ziel / N) * q + 1, q - 2, q - 2); } };
const neu = () => { let n; do n = Math.floor(Math.random() * N * N); while (n === ziel); ziel = n; wartet = false; male(); };
const los = () => { stand.start = true; von = performance.now(); neu(); }; male();
if (M.start) { const b = document.createElement('button'); b.id = 'b'; b.textContent = 'Start'; g.append(b); b.addEventListener('mousedown', e => { e.stopPropagation(); }); b.addEventListener('click', () => { b.remove(); los(); }); } else los();
g.addEventListener('mousedown', e => { if (!stand.start) return; const r = g.getBoundingClientRect(), s = Math.floor((e.clientX - r.left) / q), z = Math.floor((e.clientY - r.top) / q);
  if (wartet) { stand.falsch++; return; } if (z * N + s === ziel) { stand.richtig++; if (M.traege) { wartet = true; setTimeout(neu, 60 + Math.random() * 80); } else neu(); } else stand.falsch++;
  document.getElementById('r').textContent = stand.richtig - stand.falsch; document.getElementById('l').textContent = (9.81 * (stand.richtig - stand.falsch) / Math.max((performance.now() - von) / 1000, 1)).toFixed(1); });
document.addEventListener('mousedown', e => { if (!g.contains(e.target)) stand.leer++; });
if (M.flackern) setInterval(() => { const l = document.getElementById('leer'); l.style.display = 'block'; setTimeout(() => l.style.display = 'none', 20 + Math.random() * 60); }, 1500);
</script>"""


class User32:
    """Was windows.Hand von user32 braucht, auf dem X-Bildschirm. Der Zeiger steht sofort drüben, der Aufruf kommt erst zurück, wenn alle Mausmelder ihn gesehen haben."""

    def __init__(self, boden, gemein, wuerfel):
        self.b, self.gemein, self.w, self.place, self.tick, self.gerufen = boden, gemein, wuerfel, (-900, 700), 1000, 0
        self.fang = controls.ClickCatcher(lambda *a: None)
        self.fang.set_areas([controls.Area({"was": "halt"}, (1500, 900, 1580, 940))], always=True)  # das Schild mit "Stopp" liegt mitten über dem Raster

    def _melder(self, nachricht, x, y):
        if "hand" in self.gemein:
            self.fang.event(nachricht, x, y, False)
            time.sleep(self.w.uniform(0.001, 0.015))

    def _bewegt(self, x, y):
        self.place = (x, y)
        self.b.x.XLockDisplay(self.b.d)
        self.b.t.XTestFakeMotionEvent(self.b.d, -1, x - LINKS, y, 0)
        self.b.x.XFlush(self.b.d)
        self.b.x.XUnlockDisplay(self.b.d)
        self._melder(0x0200, x, y)

    def GetCursorPos(self, p):
        p._obj.x, p._obj.y = self.place
        return 1

    def GetLastInputInfo(self, p):
        p._obj.dwTime = self.tick
        return 1

    def GetSystemMetrics(self, i): return {76: LINKS, 77: 0, 78: BREITE, 79: HOEHE}[i]
    def GetAsyncKeyState(self, vk): return 0

    def SetCursorPos(self, x, y):
        self.gerufen += 1
        self.tick = int(time.monotonic() * 1000)
        self._bewegt(*((x // 2, y // 2) if "daneben" in self.gemein and self.gerufen % 10 == 0 else (x, y)))
        return 1

    def SendInput(self, n, feld, groesse):
        for i in range(n):
            m = feld[i].u.mi
            self.tick = int(time.monotonic() * 1000)
            if m.dwFlags & 1:
                self._bewegt(m.dx * BREITE // 65536 + LINKS, m.dy * HOEHE // 65536)
            for flagge, unten, nachricht in ((2, 1, 0x0201), (4, 0, 0x0202)):
                if m.dwFlags & flagge:
                    self._melder(nachricht, *self.place)
                    self.b.x.XLockDisplay(self.b.d)
                    self.b.t.XTestFakeButtonEvent(self.b.d, 1, unten, 0)
                    self.b.x.XFlush(self.b.d)
                    self.b.x.XUnlockDisplay(self.b.d)
        return n


class Boden(wg.XBoden):
    """Wie reflexes.Ground unter Windows, mit der wirklichen Hand."""

    def __init__(self, gemein, uia_s=wg.UIA_S, saat=1):
        super().__init__(3440, 1440, uia_s)
        self.gemein, self.w, self.gemeldet, self.beginn = gemein, random.Random(saat), [], self.clock()
        w.user32 = User32(self, gemein, self.w)
        w._own_input = None
        self.hand = w.Hand("rctrl", "pause", talk_key=lambda: False)
        self.hand.report = lambda **was: self.gemeldet.append(was)
        self.zu = threading.Event()
        if "hand" in gemein:
            for ziel in (self._tasten, self._traege):
                threading.Thread(target=ziel, daemon=True).start()
        if "zittern" in gemein:
            threading.Thread(target=self._zittern, daemon=True).start()

    def _zittern(self):
        while not self.zu.wait(0.02):
            (x, y), w.user32.tick = w.user32.place, int(time.monotonic() * 1000)
            w.user32.place = x + self.w.randint(-2, 2), y + self.w.randint(-2, 2)

    def _tasten(self):
        while not self.zu.wait(0.005):
            self.hand.look()

    def _traege(self):
        """Python tut nebenher auch anderes: Figur, Ohr, Protokoll."""
        while not self.zu.wait(0.012):
            bis = time.perf_counter() + 0.002
            while time.perf_counter() < bis:
                pass

    def window(self, hwnd): return R.Window(7, self.lage.process, self.title(7), 0, 0, 3440, 1440)
    def title(self, hwnd): return f"{(self.clock() - self.beginn) * 3.7:.0f}.{self.w.randrange(10)} BPS - WebGrid - Google Chrome" if "titel" in self.gemein else self.lage.title

    def target_at(self, x, y):
        lage = super().target_at(x, y)
        if "fragen" in self.gemein:
            time.sleep(self.w.uniform(0.3, 0.9))
        return R.Target(lage.process, self.title(7), "", "image")  # so nennt Chrome eine canvas

    def photo(self, left, top, width, height):
        dauert = self.w.uniform(0.03, 0.08) if "foto" in self.gemein else 0.0
        time.sleep(dauert / 2)
        bild = super().photo(left - LINKS, top, width, height)
        time.sleep(dauert / 2)
        return bild

    def click(self, x, y, kind="left_click"): self.hand.click(x, y, kind)
    def quick_click(self, x, y): self.hand.quick_click(x, y)
    def remember_mouse(self): self.hand.remember_mouse()
    def mouse_was_taken(self): return self.hand.taken_over()
    def mouse_is_free(self): self.hand.release()


class Schirm(wg.Schirm):
    def __init__(self, n=30, gemein=ALLES, nr=96):
        import subprocess
        self.xvfb = subprocess.Popen(["Xvfb", f":{nr}", "-screen", "0", f"{BREITE}x{HOEHE}x24", "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.environ["DISPLAY"] = f":{nr}"
        time.sleep(1)
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright()
        self.browser = self.pw.__enter__().chromium.launch(headless=False, args=[f"--window-position={-LINKS},0", "--window-size=3440,1440", "--force-device-scale-factor=1"])
        self.lade(n, gemein)

    def lade(self, n, gemein):
        if getattr(self, "seite", None) is not None:
            self.seite.close()
        self.n, self.gemein = n, gemein
        self.seite = self.browser.new_page(viewport=None, no_viewport=True)
        self.seite.set_content(SEITE.replace("@N@", str(n)).replace("@M@", json.dumps({k: 1 for k in gemein})))
        time.sleep(1.2)
        l, o, b, h = self.seite.evaluate("() => { const r = document.getElementById('g').getBoundingClientRect(); return [window.screenX + r.left, window.screenY + window.outerHeight - window.innerHeight + r.top, r.width, r.height]; }")
        l += LINKS
        self.field = R.Field("feld", "stelle", l - 330, o - 25, b + 560, h + 60) if "grob" in gemein else R.Field("feld", "stelle", l, o, b, h)


def lauf(schirm: Schirm, programm: str, sekunden: float, uia_s: float = wg.UIA_S, saat: int = 1):
    from morph.reflex.reflex_language import Program
    b = Boden(schirm.gemein, uia_s, saat)
    try:
        bogen = R.Run(b, b.window(7), {"feld": schirm.field}, Program(programm, R.ABILITIES), b.rules, lambda: False, sekunden, learns=False).execute()
    finally:
        b.zu.set()
    time.sleep(0.3)
    return bogen, schirm.stand(), b


def haupt(n=30, sekunden=10.0, was=()):
    faelle = [tuple(was)] if was and was != ["alles"] else [ALLES] if was else [(), *((x,) for x in ALLES), ALLES]
    s = Schirm(n, faelle[0])
    try:
        for fall in faelle:
            s.lade(n, fall)
            bogen, st, b = lauf(s, wg.PROGRAMM, sekunden)
            k = max(bogen.clicks, 1)
            print(f"{'alles zusammen' if fall == ALLES else ' '.join(fall) or 'nichts davon'}: {st['richtig']} richtig, {st['falsch']} falsch, {st['leer']} daneben in {bogen.seconds} s ({bogen.ending} {bogen.text}), {bogen.clicks / bogen.seconds:.1f} Klicks/s, "
                  f"{wg.bits(n, st['richtig'], st['falsch'], bogen.seconds)} bits/s; je Klick ms: " + ", ".join(f"{x} {1000 * v / k:.0f}" for x, v in bogen.times.items()) + f"; Bilder je Klick {bogen.images / k:.1f}; {b.fragen} Fragen"
                  + (f"; Hand gemeldet: {b.gemeldet[:3]}" if b.gemeldet else "") + f"; danach benutzte ihn der Nutzer vor {b.hand.used_ago():.0f} s", flush=True)
    finally:
        s.zu()


if __name__ == "__main__":
    a = sys.argv[1:]
    haupt(int(a[0]) if a else 30, float(a[1]) if len(a) > 1 else 10.0, a[2:])
