"""Die fünf Aufgaben aus aufgabenwelt.py in einem wirklichen Chromium, auf einem Xvfb, der sich als Bildschirm mit 60, 120 oder 144 Hz meldet. Gelesen wird vom Schirm, geklickt und getippt über XTest.
Damit zeigt sich, ob der gerechnete Bildschirm stimmt. Ein Foto dauert hier eine Tausendstelsekunde; foto_ms hält es so lange auf, wie es unter Windows dauert.

    python3 tests/aufgaben_browser.py [Sekunden 10] [Hz 60,120,144] [foto_ms 0,28] [Aufgabe ...]
"""
import ctypes as C
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import aufgabenwelt as aw  # noqa: E402
import webgrid as wg  # noqa: E402
from morph.reflex import reflexes as R  # noqa: E402

BREITE, HOEHE = 1000, 860
SEITE = """<!doctype html><meta charset=utf-8><title>Aufgabe</title><style>html,body{margin:0;background:#fff;overflow:hidden}canvas{position:absolute;left:40px;top:40px;display:block}</style><canvas id=c width=900 height=640></canvas><script>
const c = document.getElementById('c'), x = c.getContext('2d'), W = 900, H = 640, z = v => Math.random() * v, BUNT = '#1f6fff', stand = window.stand = { richtig: 0, falsch: 0, verpasst: 0, zeiten: [] }; let trifft = () => {}, tippt = () => {}, laeuft = 0;
const leer = () => { x.fillStyle = '#fff'; x.fillRect(0, 0, W, H); }, rund = (a, b, r) => { if (r > 0) { x.fillStyle = BUNT; x.beginPath(); x.arc(a, b, r, 0, 7); x.fill(); } };
const immer = f => { const n = ++laeuft, g = () => { if (n === laeuft) { f(performance.now() / 1000); requestAnimationFrame(g); } }; g(); };
const ZEICHEN = { a: ['01110', '10001', '11111', '10001', '10001'], s: ['01111', '10000', '01110', '00001', '11110'], d: ['11110', '10001', '10001', '10001', '11110'], f: ['11111', '10000', '11110', '10000', '10000'] };
const AUFGABEN = {
  raster() { const N = 30, q = 21; let k = 0; const male = () => { leer(); x.fillStyle = '#d5d5d5'; for (let i = 0; i <= N; i++) { x.fillRect(i * q, 0, 1, N * q); x.fillRect(0, i * q, N * q, 1); } x.fillStyle = BUNT; x.fillRect(k % N * q + 1, Math.floor(k / N) * q + 1, q - 1, q - 1); };
    trifft = (a, b) => { if (Math.floor(b / q) * N + Math.floor(a / q) !== k) return stand.falsch++; stand.richtig++; let n; do n = Math.floor(z(N * N)); while (n === k); k = n; male(); }; male(); },
  bewegt() { let p; const neu = t => { const w = z(6.283); p = [60 + z(W - 120), 60 + z(H - 120), 500 * Math.cos(w), 500 * Math.sin(w), t]; }, eins = (o, v, bis, t) => { const w = bis - 40; let s = (o + v * (t - p[4]) - 20) % (2 * w); if (s < 0) s += 2 * w; return 20 + Math.min(s, 2 * w - s); }, ort = t => [eins(p[0], p[2], W, t), eins(p[1], p[3], H, t)];
    neu(performance.now() / 1000); trifft = (a, b) => { const t = performance.now() / 1000, [u, v] = ort(t); if (Math.hypot(a - u, b - v) > 20) return stand.falsch++; stand.richtig++; neu(t); }; immer(t => { leer(); rund(...ort(t), 20); }); },
  farbe() { let gruen = false, um = 0; const nr = laeuft, male = () => { leer(); x.fillStyle = gruen ? '#28b446' : '#787878'; x.fillRect(0, 0, 400, 300); }, bald = () => setTimeout(() => { if (nr !== laeuft) return; gruen = true; um = performance.now(); male(); }, 300 + z(600));
    trifft = () => { if (!gruen) return stand.falsch++; stand.richtig++; stand.zeiten.push(performance.now() - um); gruen = false; male(); bald(); }; male(); bald(); },
  tippen() { let k = 'a'; const eins = (n, l, o) => ZEICHEN[n].forEach((r, i) => [...r].forEach((d, j) => { if (d === '1') x.fillRect(l + j * 8, o + i * 8, 8, 8); })), male = () => { leer(); x.fillStyle = '#1e1e1e'; 'asdf'.split('').forEach((n, i) => eins(n, 20, 20 + 60 * i)); eins(k, 300, 120); };
    tippt = t => { if (t !== k) return stand.falsch++; stand.richtig++; let n; do n = 'asdf'[Math.floor(z(4))]; while (n === k); k = n; male(); }; male(); },
  kreise() { let da = [], naechster = performance.now() / 1000; const r = (k, t) => 30 * Math.max(1 - (t - k[2]) / 1.2, 0);
    trifft = (a, b) => { const t = performance.now() / 1000, i = da.findIndex(k => Math.hypot(a - k[0], b - k[1]) <= r(k, t)); if (i < 0) return stand.falsch++; stand.richtig++; da.splice(i, 1); };
    immer(t => { const n = da.length; da = da.filter(k => t - k[2] < 1.2); stand.verpasst += n - da.length; while (t >= naechster) { naechster += 0.05; for (let i = 0; i < 50; i++) { const k = [40 + z(W - 80), 40 + z(H - 80), t]; if (da.every(d => Math.hypot(d[0] - k[0], d[1] - k[1]) > 70)) { da.push(k); break; } } } leer(); da.forEach(k => rund(k[0], k[1], r(k, t))); }); } };
c.addEventListener('mousedown', e => trifft(e.offsetX, e.offsetY)); addEventListener('keydown', e => tippt(e.key));
window.beginne = n => { laeuft++; trifft = tippt = () => {}; Object.assign(stand, { richtig: 0, falsch: 0, verpasst: 0, zeiten: [] }); AUFGABEN[n](); };
</script>"""


class _Modus(C.Structure):
    _fields_ = [("id", C.c_ulong), ("width", C.c_uint), ("height", C.c_uint), ("dotClock", C.c_ulong), ("hSyncStart", C.c_uint), ("hSyncEnd", C.c_uint), ("hTotal", C.c_uint), ("hSkew", C.c_uint), ("vSyncStart", C.c_uint), ("vSyncEnd", C.c_uint), ("vTotal", C.c_uint),
                ("name", C.c_char_p), ("nameLength", C.c_uint), ("modeFlags", C.c_ulong)]


class _Bestand(C.Structure):
    _fields_ = [("a", C.c_ulong), ("b", C.c_ulong), ("ncrtc", C.c_int), ("crtcs", C.POINTER(C.c_ulong)), ("noutput", C.c_int), ("outputs", C.POINTER(C.c_ulong)), ("nmode", C.c_int), ("modes", C.POINTER(_Modus))]


def bildrate(hz: int) -> None:
    """Der Xvfb meldet sich als Bildschirm mit so vielen Bildern je Sekunde; danach richtet sich Chromium."""
    x, r = C.CDLL("libX11.so.6"), C.CDLL("libXrandr.so.2")
    for f, arg, res in ((x.XOpenDisplay, [C.c_char_p], C.c_void_p), (x.XDefaultRootWindow, [C.c_void_p], C.c_ulong), (x.XSync, [C.c_void_p, C.c_int], C.c_int), (r.XRRGetScreenResources, [C.c_void_p, C.c_ulong], C.POINTER(_Bestand)),
                        (r.XRRCreateMode, [C.c_void_p, C.c_ulong, C.POINTER(_Modus)], C.c_ulong), (r.XRRAddOutputMode, [C.c_void_p, C.c_ulong, C.c_ulong], None),
                        (r.XRRSetCrtcConfig, [C.c_void_p, C.POINTER(_Bestand), C.c_ulong, C.c_ulong, C.c_int, C.c_int, C.c_ulong, C.c_ushort, C.POINTER(C.c_ulong), C.c_int], C.c_int)):
        f.argtypes, f.restype = arg, res
    d = x.XOpenDisplay(None)
    w, name = x.XDefaultRootWindow(d), b"hz%d" % hz
    da = r.XRRGetScreenResources(d, w)
    modus = r.XRRCreateMode(d, w, C.byref(_Modus(0, BREITE, HOEHE, BREITE * HOEHE * hz, BREITE, BREITE, BREITE, 0, HOEHE, HOEHE, HOEHE, name, len(name), 0)))
    r.XRRAddOutputMode(d, da.contents.outputs[0], modus)
    assert r.XRRSetCrtcConfig(d, da, da.contents.crtcs[0], 0, 0, 0, modus, 1, (C.c_ulong * 1)(da.contents.outputs[0]), 1) == 0
    x.XSync(d, 0)


class Boden(wg.XBoden):
    def __init__(self, foto_s: float):
        super().__init__(BREITE, HOEHE)
        self.foto_s = foto_s
        for f, arg, res in ((self.x.XStringToKeysym, [C.c_char_p], C.c_ulong), (self.x.XKeysymToKeycode, [C.c_void_p, C.c_ulong], C.c_ubyte), (self.t.XTestFakeKeyEvent, [C.c_void_p, C.c_uint, C.c_int, C.c_ulong], C.c_int)):
            f.argtypes, f.restype = arg, res

    def photo(self, *wo):
        ab = time.perf_counter()
        if self.foto_s:
            time.sleep(self.foto_s / 2)
        bild = super().photo(*wo)
        if (rest := self.foto_s - (time.perf_counter() - ab)) > 0:
            time.sleep(rest)
        return bild

    def _taste(self, k, unten):
        self.t.XTestFakeKeyEvent(self.d, self.x.XKeysymToKeycode(self.d, self.x.XStringToKeysym(k.encode())), unten, 0)
        self.x.XFlush(self.d)

    def press(self, k): self._taste(k, 1)
    def release(self, k): self._taste(k, 0)


def lauf(seite, name: str, programm: str, sekunden: float, foto_s: float):
    from morph.desktop.coordinates import ScreenView
    from morph.reflex.reflex_language import Program
    seite.evaluate("n => window.beginne(n)", name)
    time.sleep(0.4)
    b = Boden(foto_s)
    dx, dy = seite.evaluate("() => [window.screenX, window.screenY + window.outerHeight - window.innerHeight]")
    roh = [d | {"x": d["x"] + dx, "y": d["y"] + dy, "x2": d["x2"] + dx, "y2": d["y2"] + dy} for d in aw.AUFGABEN[name]().felder()]
    felder = R.Reflexes(None, lambda: b).fields_from(roh, b.window(7), ScreenView(0, 0, BREITE, HOEHE, BREITE, HOEHE))
    R.Reflexes._remember_images({"felder": felder}, b, b.window(7))
    bogen = R.Run(b, b.window(7), felder, Program(programm, R.ABILITIES, felder), b.rules, lambda: False, sekunden, learns=False).execute()
    time.sleep(0.15)
    st = seite.evaluate("() => window.stand")
    return bogen, st | {"ms": round(float(np.median(st["zeiten"]))) if st["zeiten"] else None}


def haupt(sekunden: float, hzs, fotos, namen, arten=(("bisher", aw.BISHER), ("neu", aw.NEU)), laeufe=3, nr=96):
    from playwright.sync_api import sync_playwright
    for hz in hzs:
        xvfb = subprocess.Popen(["Xvfb", f":{nr}", "-screen", "0", f"{BREITE}x{HOEHE}x24", "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.environ["DISPLAY"] = f":{nr}"
        try:
            time.sleep(1)
            bildrate(hz)
            with sync_playwright() as pw:
                seite = pw.chromium.launch(headless=False, args=["--window-position=0,0", f"--window-size={BREITE},{HOEHE}", "--force-device-scale-factor=1"]).new_page(viewport=None, no_viewport=True)
                seite.set_content(SEITE)
                time.sleep(1)
                rate = seite.evaluate("() => new Promise(f => { let n = 0; const t = performance.now(), g = () => { n++; performance.now() - t < 1000 ? requestAnimationFrame(g) : f(n); }; g(); })")
                for foto in fotos:
                    print(f"-- {hz} Hz (gezeichnet {rate} je Sekunde), Foto {foto:.0f} ms, Last {os.getloadavg()[0]:.1f}", flush=True)
                    for name in namen:
                        for wie, programme in arten:
                            for i in range(laeufe):
                                bogen, st = lauf(seite, name, programme[name], sekunden, foto / 1000)
                                print(f"{wie:7}" + aw.zeile(name, bogen, st), flush=True)
        finally:
            xvfb.terminate()
            xvfb.wait()


if __name__ == "__main__":
    a = sys.argv[1:]
    haupt(float(a[0]) if a else 10.0, [int(h) for h in (a[1] if len(a) > 1 else "60,120,144").split(",")], [float(f) for f in (a[2] if len(a) > 2 else "0,28").split(",")], a[3:] or list(aw.AUFGABEN))
