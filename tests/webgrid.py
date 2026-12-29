"""WebGrid nachgebaut: ein Raster, eine Kachel leuchtet, und nach jedem richtigen Klick leuchtet eine andere. So misst Neuralink, wie schnell und genau jemand klickt.

Gemessen wird wie dort in Bits je Sekunde: log2(N - 1) * max(richtige - falsche, 0) / Sekunden, N ist die Zahl der Kacheln ("achieved bitrate", Nuyujukian u. a. 2015). Bei 30 mal 30 sind es 9.81 Bits je Klick.

Hier läuft der wirkliche Reflex (reflexes.Lauf) gegen ein wirkliches Chromium: Er liest die Pixel vom Bildschirm eines Xvfb und klickt über XTest. Nur Windows fehlt: Wie lange es für die Frage braucht, was an
einer Stelle liegt, ist nachgestellt (UIA_S, aus uia.quick_target_at: Für eine Fläche fragt es viermal, mit 65 ms Pausen dazwischen).

    python3 tests/webgrid.py [Seite 30] [Sekunden 10] [canvas|div]
"""
import ctypes as C
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from morph.reflex import reflexes as R  # noqa: E402
from morph.common.configuration import ROOT, read_rules  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402

UIA_S = 0.07
SEITE = """<!doctype html><meta charset=utf-8><title>WebGrid</title><style>html,body{margin:0;height:100%;background:#fff;font:16px Arial;overflow:hidden}#z{height:36px;padding:8px 16px;box-sizing:border-box}
#g{position:absolute;left:190px;top:44px;width:840px;height:840px}canvas{display:block}#g.div{display:grid;border:1px solid #d5d5d5;box-sizing:border-box}#g.div>i{border:1px solid #d5d5d5;box-sizing:border-box}#g.div>i.an{background:#1f6fff}</style>
<div id=z>Click the blue square</div><div id=g></div><script>
const N = @N@, art = '@ART@', g = document.getElementById('g'), W = 840, stand = window.stand = { richtig: 0, falsch: 0, erster: 0, letzter: 0, zeiten: [] }; let ziel = -1, c, x;
if (art === 'canvas') { c = document.createElement('canvas'); c.width = c.height = W; g.append(c); x = c.getContext('2d'); } else { g.className = 'div'; g.style.gridTemplateColumns = `repeat(${N}, 1fr)`; for (let i = 0; i < N * N; i++) g.append(document.createElement('i')); }
const male = () => { if (art !== 'canvas') { g.querySelector('.an')?.classList.remove('an'); g.children[ziel].className = 'an'; return; } const q = W / N; x.fillStyle = '#fff'; x.fillRect(0, 0, W, W); x.strokeStyle = '#d5d5d5'; x.lineWidth = 1;
  for (let i = 0; i <= N; i++) { x.beginPath(); x.moveTo(i * q, 0); x.lineTo(i * q, W); x.moveTo(0, i * q); x.lineTo(W, i * q); x.stroke(); } x.fillStyle = '#1f6fff'; x.fillRect(ziel % N * q + 1, Math.floor(ziel / N) * q + 1, q - 2, q - 2); };
const neu = () => { let n; do n = Math.floor(Math.random() * N * N); while (n === ziel); ziel = n; male(); }; neu();
g.addEventListener('mousedown', e => { const r = g.getBoundingClientRect(), s = Math.floor((e.clientX - r.left) / r.width * N), z = Math.floor((e.clientY - r.top) / r.height * N), t = performance.now(); stand.erster ||= t; stand.letzter = t; stand.zeiten.push(t);
  if (z * N + s === ziel) { stand.richtig++; neu(); } else stand.falsch++; });
</script>"""
# So kurz, wie Claude es schreiben soll
PROGRAMM = """
while True:
    f = flecken("feld")
    if f:
        klick(f[0])
        warte_bis("feld", 0.3)
    else:
        warte(0.01)
"""


def bits(n: int, richtig: int, falsch: int, sekunden: float) -> float:
    """Bits je Sekunde für ein Raster mit n mal n Kacheln."""
    return round(math.log2(n * n - 1) * max(richtig - falsch, 0) / max(sekunden, 1e-9), 1)


class _Bild(C.Structure):
    _fields_ = [("width", C.c_int), ("height", C.c_int), ("xoffset", C.c_int), ("format", C.c_int), ("data", C.c_void_p), ("byte_order", C.c_int), ("bitmap_unit", C.c_int), ("bitmap_bit_order", C.c_int), ("bitmap_pad", C.c_int),
                ("depth", C.c_int), ("bytes_per_line", C.c_int), ("bits_per_pixel", C.c_int)]


class XBoden:
    """Wie reflexes.Ground, auf einem X-Bildschirm. Fenster 7 ist der Browser."""
    clock, sleep, threads = staticmethod(time.perf_counter), staticmethod(time.sleep), True

    def __init__(self, breite: int, hoehe: int, uia_s: float = UIA_S):
        self.x, self.t = C.CDLL("libX11.so.6"), C.CDLL("libXtst.so.6")
        self.x.XInitThreads()
        for f, arg, res in ((self.x.XOpenDisplay, [C.c_char_p], C.c_void_p), (self.x.XDefaultRootWindow, [C.c_void_p], C.c_ulong), (self.x.XGetImage, [C.c_void_p, C.c_ulong, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_ulong, C.c_int], C.POINTER(_Bild)),
                            (self.x.XFlush, [C.c_void_p], C.c_int), (self.x.XFree, [C.c_void_p], C.c_int), (self.t.XTestFakeMotionEvent, [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_ulong], C.c_int),
                            (self.t.XTestFakeButtonEvent, [C.c_void_p, C.c_uint, C.c_int, C.c_ulong], C.c_int)):
            f.argtypes, f.restype = arg, res
        self.d = self.x.XOpenDisplay(os.environ["DISPLAY"].encode())
        self.root, self.b, self.h, self.uia_s, self.rules, self.fragen, self.stopp_ = self.x.XDefaultRootWindow(self.d), breite, hoehe, uia_s, read_rules(ROOT / "regeln.toml"), 0, False
        self.lage = Target("chrome.exe", "WebGrid - Google Chrome", "", "document")

    def front(self): return 7
    def belongs_to(self, hwnd, main): return hwnd == main
    def title(self, hwnd): return self.lage.title
    def process(self, hwnd): return self.lage.process
    def window(self, hwnd): return R.Window(7, self.lage.process, self.lage.title, 0, 0, self.b, self.h)
    def all_windows(self): return [self.window(7)]
    def is_own(self, hwnd): return False
    def bring_to_front(self, hwnd): return True
    def place_window(self, window, b, h): return window
    def blocked_areas(self): return []
    def target_in_focus(self): return self.lage
    def window_at(self, x, y): return 7
    def remember_mouse(self): pass
    def mouse_was_taken(self): return False
    def mouse_is_free(self): pass
    def esc(self): return False
    def is_talking(self): return False
    def finish(self): pass
    def press(self, k): pass
    def release(self, k): pass

    def target_at(self, x, y):
        self.fragen += 1
        time.sleep(self.uia_s)
        return self.lage

    def photo(self, left, top, width, height):
        p = self.x.XGetImage(self.d, self.root, left, top, width, height, 0xFFFFFFFF, 2)
        z = p.contents
        roh = np.ctypeslib.as_array(C.cast(z.data, C.POINTER(C.c_uint8)), (height, z.bytes_per_line)).copy()
        self.x.XFree(z.data)
        self.x.XFree(p)
        return roh[:, :width * 4].reshape(height, width, 4)[:, :, 2::-1]

    def click(self, x, y, kind="left_click", ruhe=0.01):
        self.t.XTestFakeMotionEvent(self.d, -1, x, y, 0)
        if ruhe:
            self.x.XFlush(self.d)
            time.sleep(ruhe)  # wie windows.Hand._bewege
        self.t.XTestFakeButtonEvent(self.d, 1, 1, 0)
        self.t.XTestFakeButtonEvent(self.d, 1, 0, 0)
        self.x.XFlush(self.d)

    def quick_click(self, x, y): self.click(x, y, ruhe=0)


class Schirm:
    """Xvfb und darin Chromium mit WebGrid."""

    def __init__(self, n=30, art="canvas", nr=97, breite=1220, hoehe=980):
        self.width, self.height = breite, hoehe
        self.xvfb = subprocess.Popen(["Xvfb", f":{nr}", "-screen", "0", f"{breite}x{hoehe}x24", "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.environ["DISPLAY"] = f":{nr}"
        time.sleep(1)
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright()
        self.seite = self.pw.__enter__().chromium.launch(headless=False, args=["--window-position=0,0", f"--window-size={breite},{hoehe}", "--force-device-scale-factor=1"]).new_page(viewport=None, no_viewport=True)
        self.seite.set_content(SEITE.replace("@N@", str(n)).replace("@ART@", art))
        time.sleep(1.2)
        l, o, b, h = self.seite.evaluate("() => { const r = document.getElementById('g').getBoundingClientRect(); return [window.screenX + r.left, window.screenY + window.outerHeight - window.innerHeight + r.top, r.width, r.height]; }")
        self.field = R.Field("feld", "stelle", l, o, b, h)

    def stand(self) -> dict: return self.seite.evaluate("() => window.stand")

    def zu(self):
        try:
            self.pw.__exit__(None, None, None)
        finally:
            self.xvfb.terminate()


def lauf(schirm: Schirm, programm: str, sekunden: float, uia_s: float = UIA_S) -> tuple[R.Outcome, dict, XBoden]:
    from morph.reflex.reflex_language import Program
    b = XBoden(schirm.width, schirm.height, uia_s)
    vor = schirm.stand()
    bogen = R.Run(b, b.window(7), {"feld": schirm.field}, Program(programm, R.ABILITIES), b.rules, lambda: False, sekunden, learns=False).execute()
    time.sleep(0.2)
    nach = schirm.stand()
    return bogen, {"richtig": nach["richtig"] - vor["richtig"], "falsch": nach["falsch"] - vor["falsch"]}, b


def haupt(n=30, sekunden=10.0, art="canvas"):
    s = Schirm(n, art)
    try:
        for name, flaeche, uia in (("jeder Klick fragt Windows", 0.0, UIA_S), ("dieselbe Fläche gilt weiter", 1.0, UIA_S)):
            R.SURFACE_S = flaeche
            bogen, st, b = lauf(s, PROGRAMM, sekunden, uia)
            k = max(st["richtig"] + st["falsch"], 1)
            print(f"{n}x{n} {art}, {name}: {st['richtig']} richtig, {st['falsch']} falsch in {bogen.seconds} s ({bogen.ending} {bogen.text}), {k / bogen.seconds:.1f} Klicks/s, {bits(n, st['richtig'], st['falsch'], bogen.seconds)} Bits/s, Fragen {b.fragen}, "
                  f"je Klick ms: " + ", ".join(f"{w} {1000 * v / k:.1f}" for w, v in bogen.times.items()) + f", Bilder je Klick {bogen.images / k:.1f}")
    finally:
        R.SURFACE_S = 1.0
        s.zu()


if __name__ == "__main__":
    a = sys.argv[1:]
    haupt(int(a[0]) if a else 30, float(a[1]) if len(a) > 1 else 10.0, a[2] if len(a) > 2 else "canvas")
