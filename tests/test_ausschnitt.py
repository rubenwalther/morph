"""Er sieht seine Zeichnungen und kopiert sie selbst: das Bild, das die Bühne von sich gibt, Werkzeug ausschnitt, "Kopier die Tafel" ohne Claude, und wann er zuerst fragt."""
import base64
import itertools
import json
import struct
import sys
import threading
import time
import types
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.overlay import stage  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.graphics import saved_models  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.desktop.stage_picture import StagePhotographer  # noqa: E402
from morph.desktop.coordinates import ScreenView  # noqa: E402
from morph.safety.gatekeeper import ALLOWED, ASK, FORBIDDEN, Target, check  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.desktop.video_mode import Curtain  # noqa: E402
from morph.tools.errors import Stopped  # noqa: E402
from morph.tools.tool_list import OWN_TOOLS, ONLY_MORPH  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from test_alltag import bau, blasen, fertig, sagen  # noqa: E402,F401

R = configuration.read().rules
B, H = 240, 160  # der nachgebaute Bildschirm
SCHIRM, TAFEL, GRUND = (200, 10, 10), (80, 80, 200), (29, 30, 34)
KASTEN, TAFELORT = [40, 20, 200, 120], (52, 32, 188, 108)
TAFELN = [{"form": "tafel", "text": "Abwassersystem"}, {"form": "liste", "name": "teile", "text": "Teile", "art": "punkte", "eintraege": ["Schacht", "Rohr"]}]
KUGEL = {"form": "modell", "name": "schacht", "text": "Schacht", "teile": [{"art": "kugel", "punkte": [[0, 0, 0]], "r": 5}]}
WORD, CHROME, SLACK = Target("winword.exe", "Bericht - Word", "Seite 1", "document"), Target("chrome.exe", "Claude - Google Chrome", "Schreib Claude", "edit"), Target("slack.exe", "Slack", "Nachricht an Tim", "edit")


class Welt:
    """Bildschirm und Bühne in Pixeln. Wer die Bühne wann sieht, entscheidet die echte Logik (stage.Visibility); nachgebaut sind nur Qt, die Seite und Windows.
    Die Bühne liegt ab ecke, und TAFELORT ist gezeichnet, alles andere auf ihr durchsichtig."""

    def __init__(self):
        self.sicht, self.routine, self.post = stage.Visibility(), [], []
        self.antwort, self.ecke, self._lebt = lambda b: None, (0, 0), True  # antwort: etwas anderes als sonst
        self.fenster = [N(hwnd=2, process="winword.exe", title="Word", left=0, top=0, right=B, bottom=H, minimized=False)]

    # die Bühne
    def is_alive(self): return self._lebt
    def send(self, b):
        self.post.append(b)
        if b["art"] == "zeigen":
            self.sicht.hide(False)

    def ask(self, b, frist):
        self.routine.append((b["art"], b.get("an"), *([b["nrn"]] if b.get("nrn") else [])))
        if (anders := self.antwort(b)) is not None:
            return anders
        if b["art"] == "videomodus":
            self.sicht.video_mode(b["an"])
        elif b["art"] == "verbergen":
            self.sicht.hide(True)
        elif b["art"] == "foto":
            return self.eigenes_bild(b["kasten"] if "kasten" in b else KASTEN)
        return {"ok": True}

    def eigenes_bild(self, kasten):
        l, o, r, u = max(kasten[0], self.ecke[0]), max(kasten[1], self.ecke[1]), min(kasten[2], self.ecke[0] + B), min(kasten[3], self.ecke[1] + H)
        if r <= l or u <= o:
            return {"ok": False, "grund": "nichts da"}
        px = [(*TAFEL, 255) if self.gezeichnet(x, y) else (0, 0, 0, 0) for y in range(o, u) for x in range(l, r)]
        bild = base64.b64encode(json.dumps({"size": (r - l, u - o), "px": px}).encode()).decode()
        return {"ok": True, "kasten": [l, o, r, u], "farbe": "#1d1e22", "bild": bild}

    def gezeichnet(self, x, y): return TAFELORT[0] <= x - self.ecke[0] < TAFELORT[2] and TAFELORT[1] <= y - self.ecke[1] < TAFELORT[3]

    # Windows: was ein Foto zeigt
    monitors = [{}, {"left": 0, "top": 0, "width": B, "height": H}]
    def mss(self): return self
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def farbe(self, x, y): return TAFEL if self.sicht.value == 0 and self.gezeichnet(x, y) else SCHIRM

    def grab(self, f):
        self.routine.append("grab")
        roh = bytearray()
        for y in range(f["top"], f["top"] + f["height"]):
            for x in range(f["left"], f["left"] + f["width"]):
                r, g, b = self.farbe(x, y)
                roh += bytes((b, g, r, 0))
        return N(bgra=bytes(roh), size=(f["width"], f["height"]))


class Bild:
    """Von Pillow nur, was eyes.py und images.py brauchen, mit echten Pixeln."""
    LANCZOS = 1

    def __init__(self, size, px): self.size, self.px, (self.width, self.height) = size, px, size

    @classmethod
    def frombytes(cls, modus, size, roh, *a): return cls(size, [(roh[i + 2], roh[i + 1], roh[i]) for i in range(0, len(roh), 4)])

    @classmethod
    def new(cls, modus, size, farbe):
        farbe = tuple(bytes.fromhex(farbe[1:])) if isinstance(farbe, str) else farbe
        return cls(tuple(size), [farbe] * (size[0] * size[1]))

    @classmethod
    def open(cls, puffer):
        daten = json.loads(puffer.read())
        return cls(tuple(daten["size"]), [tuple(p) for p in daten["px"]])

    def convert(self, modus): return self

    def paste(self, stueck, ort, maske=None):
        for y in range(stueck.height):
            for x in range(stueck.width):
                if maske is None or maske.px[y * maske.width + x][3]:
                    self.px[(ort[1] + y) * self.width + ort[0] + x] = tuple(stueck.px[y * stueck.width + x][:3])

    def crop(self, k):
        l, o, r, u = k
        return Bild((r - l, u - o), [self.px[y * self.width + x] for y in range(o, u) for x in range(l, r)])

    def resize(self, size, *a, **kw):
        return Bild(size, [self.px[(y * self.height // size[1]) * self.width + x * self.width // size[0]] for y in range(size[1]) for x in range(size[0])])

    def save(self, puffer, art, quality=None):
        if art == "JPEG":
            return puffer.write(json.dumps({"size": self.size, "farben": sorted(set(self.px))}).encode())
        zeile = (self.width * 24 + 31) // 32 * 4
        daten = b"".join(b"".join(bytes((b, g, r)) for r, g, b in self.px[y * self.width:(y + 1) * self.width]).ljust(zeile, b"\0") for y in range(self.height - 1, -1, -1))
        puffer.write(b"BM" + struct.pack("<IHHI", 54 + len(daten), 0, 0, 54) + struct.pack("<IiiHHIIiiII", 40, self.width, self.height, 1, 24, 0, len(daten), 0, 0, 0, 0) + daten)


class Stift:
    def __init__(self, bild): self.bild = bild
    def rectangle(self, r, fill=None):
        for y in range(max(int(r[1]), 0), min(int(r[3]) + 1, self.bild.height)):
            for x in range(max(int(r[0]), 0), min(int(r[2]) + 1, self.bild.width)):
                self.bild.px[y * self.bild.width + x] = (0, 0, 0)


@pytest.fixture
def welt(monkeypatch):
    w = Welt()
    pil = types.ModuleType("PIL")
    pil.Image, pil.ImageDraw = Bild, N(Draw=Stift)
    for name, modul in {"PIL": pil, "mss": N(mss=lambda: w)}.items():
        monkeypatch.setitem(sys.modules, name, modul)
    from morph.desktop.eyes import Eyes
    w.log = EventLog(None)
    w.vorhang = Curtain(w, w.log)
    w.eyes = Eyes(lambda: list(w.fenster), R, lambda: (5, 5))
    w.eyes.curtain, w.eyes.photographer = w.vorhang.for_photo, StagePhotographer(w, w.log)
    return w


ALLES = ScreenView.of(0, 0, B, H)


def farben_im_dib(dib):
    b, h = struct.unpack_from("<ii", dib, 4)
    zeile = (b * 24 + 31) // 32 * 4
    return {tuple(reversed(dib[40 + y * zeile + x * 3:40 + y * zeile + x * 3 + 3])) for y in range(h) for x in range(b)}, (b, h)


def farben(jpeg): return {tuple(f) for f in json.loads(jpeg)["farben"]}


# -- das Bild mit den Zeichnungen -------------------------------------------------------------------------------------------
def test_gewoehnliche_bilder_bleiben_ohne_zeichnungen(welt):
    assert farben(welt.eyes.image(0)[0]) == {SCHIRM} and welt.routine == ["grab"]


def test_bild_der_tafel_zeigt_nur_die_tafel(welt):
    """Vom Bildschirm ist nichts darauf, er wird dafür nicht einmal fotografiert, und die Bühne bleibt für jede Aufnahme unsichtbar."""
    dib, masse, schwarz = welt.eyes.with_stage(ALLES, ["f1", "f2"])
    assert farben_im_dib(dib) == ({TAFEL, GRUND}, (160, 100)) == ({TAFEL, GRUND}, masse) and schwarz is False
    assert welt.routine == [("foto", None, ["f1", "f2"])] and welt.sicht.value == 0x11


def test_im_videomodus_bleibt_sie_dabei_in_der_aufnahme(welt):
    welt.vorhang.switch(True)
    welt.routine.clear()
    welt.eyes.with_stage(ALLES, ["f1"])
    assert welt.routine == [("foto", None, ["f1"])]
    assert welt.sicht.value == 0 and welt.vorhang.is_on and farben(welt.eyes.image(0)[0]) == {SCHIRM} and welt.sicht.value == 0


def test_die_lupe_zeigt_kleine_stellen_gross_und_gesperrtes_schwarz(welt, monkeypatch):
    """Knöpfe ohne Namen auf einem Blatt (buttons.py), jeder mit seiner Nummer. Ohne die Bühne, und was gesperrt ist, bleibt auch hier schwarz."""
    geschrieben = []

    monkeypatch.setattr(Stift, "text", lambda s, ort, text, **mehr: geschrieben.append((ort, text)), raising=False)
    monkeypatch.setattr(sys.modules["PIL"], "ImageFont", N(load_default=lambda size: None), raising=False)
    blatt = welt.eyes.magnify(ALLES, [("7", (10, 10, 26, 26)), ("12", (40, 10, 56, 26))])
    assert json.loads(blatt)["size"] == [224, 130] and SCHIRM in farben(blatt) and (0, 0, 0) not in farben(blatt) and geschrieben == [((56, 117), "7"), ((168, 117), "12")]
    welt.fenster = [N(hwnd=9, process="chrome.exe", title="PostFinance - Google Chrome", left=0, top=0, right=30, bottom=30, minimized=False)]
    assert (0, 0, 0) in farben(welt.eyes.magnify(ALLES, [("7", (10, 10, 26, 26))])) and welt.routine.count("grab") == 2


def test_ausschnitt_des_bildschirms_mit_zeichnung(welt):
    jpeg, masse, _ = welt.eyes.with_stage(ALLES, None, (0, 0, 60, 40), True)
    assert farben(jpeg) == {SCHIRM, TAFEL} and masse == (60, 40)
    jpeg, masse, _ = welt.eyes.with_stage(ALLES, for_claude=True)
    assert farben(jpeg) == {SCHIRM, TAFEL} and masse == (B, H)  # so gross wie jedes Bild: Die Koordinaten stimmen


def test_reicht_die_stelle_ueber_die_buehne_hinaus_liegt_die_zeichnung_doch_am_richtigen_ort(welt):
    """Die Bühne beginnt erst rechts der Mitte: Ihr Bild ist kleiner als das des Bildschirms."""
    welt.ecke = (100, 0)
    dib, masse, _ = welt.eyes.with_stage(ALLES)
    zeile, (b, h) = (B * 24 + 31) // 32 * 4, masse
    punkt = lambda x, y: tuple(reversed(dib[40 + (h - 1 - y) * zeile + x * 3:][:3]))  # noqa: E731
    assert (b, h) == (B, H) and punkt(151, 40) == SCHIRM and punkt(153, 40) == TAFEL and punkt(60, 40) == SCHIRM


def test_ist_die_buehne_gerade_auf_dem_anderen_bildschirm_steht_hier_nichts(welt):
    welt.ecke = (B, 0)
    assert farben(welt.eyes.with_stage(ALLES, for_claude=True)[0]) == {SCHIRM}
    with pytest.raises(OSError):  # aber eine bestimmte Zeichnung muss es geben
        welt.antwort = lambda b: {"ok": False, "grund": "nichts da"}
        welt.eyes.with_stage(ALLES, ["f1"])


def test_gesperrte_fenster_sind_auch_hier_schwarz(welt):
    welt.fenster.append(N(hwnd=9, process="keepass.exe", title="KeePass", left=0, top=0, right=90, bottom=H, minimized=False))
    for wie in ({"area": (0, 0, 120, 100)}, {}):
        bild, _, schwarz = welt.eyes.with_stage(ALLES, for_claude=True, **wie)
        assert schwarz is True and farben(bild) == {(0, 0, 0), SCHIRM, TAFEL}, wie
    assert welt.eyes.with_stage(ALLES, None, (120, 10, 200, 100), True)[2] is False  # daneben
    bild, _, schwarz = welt.eyes.with_stage(ALLES, ["f1"], for_claude=True)  # nur die Zeichnung: Vom Fenster darunter ist nichts darauf
    assert schwarz is False and farben(bild) == {TAFEL, GRUND}


@pytest.mark.parametrize("antwort", [{}, {"ok": False, "grund": "lädt noch"}, {"ok": True}, {"ok": True, "kasten": KASTEN, "farbe": "#1d1e22", "bild": "kein Bild!"}], ids=["stumm", "nein", "leer", "kaputt"])
def test_ohne_brauchbare_antwort_kein_bild_und_nichts_wird_sichtbar(welt, antwort):
    welt.antwort = lambda b: antwort if b["art"] == "foto" else None
    for wie in ({"numbers": ["f1"]}, {}):
        with pytest.raises(OSError, match="nicht fotografieren"):
            welt.eyes.with_stage(ALLES, **wie)
    assert "grab" not in welt.routine and welt.sicht.value == 0x11
    assert farben(welt.eyes.image(0)[0]) == {SCHIRM}


def test_ohne_buehne_ein_klarer_fehler(welt):
    welt._lebt = False
    with pytest.raises(OSError, match="Bühne läuft nicht"):
        welt.eyes.with_stage(ALLES, ["f1"])


def test_umschalten_mitten_in_fotos(welt):
    """Videomodus an und aus und gewöhnliche Fotos aus drei Fäden: Auf keinem ist die Bühne zu sehen, und nichts bleibt stehen."""
    ende, falsch, gezaehlt = time.monotonic() + 1.0, [], {"gewöhnlich": 0, "um": 0}

    def gewoehnlich():
        while time.monotonic() < ende:
            with welt.vorhang.for_photo():
                for _ in range(20):
                    if welt.sicht.value != 0x11:
                        falsch.append("Bühne auf Claudes Bild")
                    time.sleep(0)
            gezaehlt["gewöhnlich"] += 1

    def um():
        for an in itertools.cycle((True, False)):
            if time.monotonic() > ende:
                return
            welt.vorhang.switch(an)
            gezaehlt["um"] += 1
            time.sleep(0.0005)
    faeden = [threading.Thread(target=f, daemon=True) for f in (gewoehnlich, gewoehnlich, um)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join(5)
    assert not any(f.is_alive() for f in faeden) and not falsch and min(gezaehlt.values()) > 5, (falsch[:3], gezaehlt)
    welt.vorhang.switch(False)
    assert welt.sicht.value == 0x11 and not welt.vorhang.uncertain


# -- die Bühne selbst --------------------------------------------------------------------------------------------------------
def test_antwort_der_seite():
    lies = lambda **d: stage.read_page_answer(json.dumps(d), 1920, 0)  # noqa: E731
    assert lies(nr=3, art="foto", ok=True, kasten=[10, 20, 30, 40], farbe="#fff") == {"nr": 3, "von": "foto", "ok": True, "kasten": [1930, 20, 1950, 40], "farbe": "#fff"}
    assert lies(nr=3, art="foto", ok=False, grund="nichts da") == {"nr": 3, "von": "foto", "ok": False, "grund": "nichts da"}
    assert lies(nr="3", art="foto") is None and lies(art="foto") is None and stage.read_page_answer("kaputt", 0, 0) is None
    assert "kasten" not in lies(nr=3, art="foto", ok=True, kasten=[1, 2, None, 4])


class Signal:
    def __init__(self, *a): self.f = []
    def connect(self, f): self.f.append(f)
    def emit(self, *a): [f(*a) for f in self.f]


def buehnenfenster(monkeypatch, zeilen, seite):
    """Das echte Fenster der Bühne (stage.main) mit nachgebautem Qt und Windows. zeilen: Befehle vom Hauptprogramm; seite(befehl): was die Seite darauf in
    die Konsole schreibt. Gibt der Reihe nach, was geschah: jede neue Affinität, jedes DwmFlush, jeder Befehl an die Seite, jedes Bild von sich, jede Antwort."""
    import ctypes
    import io
    from unittest.mock import MagicMock
    ablauf, fenster = [], []

    class Seite:
        def __init__(self, *a): fenster.append(self)
        def setBackgroundColor(self, f): pass  # noqa: N802 (Qt-Namen)

        def runJavaScript(self, js):  # noqa: N802
            b = json.loads(js[len("window.befehl("):-1])
            ablauf.append(("seite", b["art"], b.get("fertig") if b["art"] == "foto" else b.get("an")))
            if text := seite(b):
                self.javaScriptConsoleMessage(0, text, 0, "")

    class Ansicht(MagicMock):
        def page(self): return fenster[0]
        def devicePixelRatioF(self): return 1.25  # noqa: N802

        def grab(self, teil):
            ablauf.append(("grab", teil))
            return N(save=lambda puffer, art: puffer.write(art.encode()) or True)
    ansicht = Ansicht()
    ansicht.loadFinished = Signal()
    ansicht.winId = lambda: 77

    class App:
        def __init__(self, *a): pass
        def quit(self): pass

        def exec(self):
            ansicht.loadFinished.emit(True)
            for z in zeilen:
                post[0](json.dumps(z))
            return 0
    post = []
    da = N(connect=post.append, emit=lambda *a: None)

    class Puffer:
        OpenModeFlag = N(WriteOnly=2)
        def __init__(self): self.inhalt = b""
        def open(self, wie): pass
        def write(self, b): self.inhalt += b
        def data(self): return N(data=lambda: self.inhalt)
    module = {"PySide6": MagicMock(), "PySide6.QtCore": N(QObject=object, Qt=MagicMock(), QBuffer=Puffer, QRect=lambda *a: a, QTimer=MagicMock(singleShot=lambda ms, f: f() if ms <= stage.PICTURE_SETTLES_MS else None), Signal=lambda *a: da if a else Signal()), "PySide6.QtGui": MagicMock(),
              "PySide6.QtWebEngineCore": N(QWebEnginePage=Seite), "PySide6.QtWebEngineWidgets": N(QWebEngineView=lambda: ansicht), "PySide6.QtWidgets": N(QApplication=App)}
    for name, modul in module.items():
        monkeypatch.setitem(sys.modules, name, modul)
    import morph.desktop
    user32 = MagicMock()
    user32.SetWindowDisplayAffinity = lambda hwnd, wert: ablauf.append(("affinität", wert)) or 1
    user32.GetWindowRect = lambda *a: 0  # Windows sagt nicht, wo es liegt (das prüft test_grafik.py)
    fenster_modul = N(user32=user32, H=lambda x: x, POINT=MagicMock, ctypes=MagicMock())
    monkeypatch.setitem(sys.modules, "morph.desktop.windows", fenster_modul)
    monkeypatch.setattr(morph.desktop, "windows", fenster_modul, raising=False)
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, **kw: N(DwmFlush=lambda: ablauf.append("bild") or 0), raising=False)

    class Aus:
        def write(self, z):
            if (d := json.loads(z))["nr"] > 0:  # 0: "Die Seite steht"
                ablauf.append(("antwort", {k: v for k, v in d.items() if k != "art"}))
        def flush(self): pass
        def reconfigure(self, **kw): pass
    ein = io.StringIO("")
    ein.reconfigure = lambda **kw: None
    monkeypatch.setattr(stage, "sys", N(platform="win32", stdin=ein, stdout=Aus(), stderr=sys.stderr, argv=["x"]))
    monkeypatch.setattr("signal.signal", lambda *a: None)
    stage.main()
    assert ablauf.pop(0) == ("affinität", 0x11)  # schon bevor es das erste Mal zu sehen ist
    return ablauf


SCHIRM_DA = {"art": "schirm", "links": 1920, "oben": 0, "breite": 1920, "hoehe": 1080}
BEREIT = lambda b: "ANTWORT:" + json.dumps({"art": "foto", "nr": b["nr"], "ok": True, "kasten": [10, 20, 310, 220], "farbe": "#1f1f1f"}) if b["art"] == "foto" and not b.get("fertig") else ""  # noqa: E731
FOTO = {"art": "foto", "nrn": ["f1"], "nr": 5}
MIT_BILD = {"nr": 5, "kasten": [1930, 20, 2230, 220], "farbe": "#1f1f1f", "bild": base64.b64encode(b"PNG").decode(), "ok": True}


def test_das_fenster_gibt_sein_bild_selbst_und_wird_dafuer_nie_sichtbar(monkeypatch):
    a = buehnenfenster(monkeypatch, [SCHIRM_DA, FOTO], BEREIT)
    assert a == [("affinität", 0x11), ("seite", "schirm", None), ("seite", "foto", None), ("grab", (8, 16, 240, 160)), ("seite", "foto", True), ("antwort", MIT_BILD)]  # in Qt-Punkten bei 125 Prozent


def test_im_videomodus_aendert_das_bild_nichts_an_der_aufnahme(monkeypatch):
    a = buehnenfenster(monkeypatch, [{"art": "videomodus", "an": True, "nr": 1}, FOTO, {"art": "verbergen", "nr": 4}, {"art": "zeigen"}], BEREIT)
    assert [x[1] for x in a if x[0] == "affinität"] == [0, 0x11, 0] and [x[1]["ok"] for x in a if x[0] == "antwort"] == [True] * 3


def test_eine_stelle_des_bildschirms_zaehlt_fuer_die_seite_ab_ihrer_ecke(monkeypatch):
    gefragt = []
    buehnenfenster(monkeypatch, [SCHIRM_DA, {"art": "foto", "kasten": [2000, 40, 2100, 90], "nr": 5}], lambda b: gefragt.append(b.get("kasten")) if b["art"] == "foto" else "")
    assert gefragt == [[80, 40, 180, 90]]


def test_seite_antwortet_nicht_oder_hat_nichts(monkeypatch):
    a = buehnenfenster(monkeypatch, [FOTO], lambda b: "")
    assert [x[0] for x in a] == ["seite"]
    a = buehnenfenster(monkeypatch, [{**FOTO, "nrn": ["f9"]}, {"art": "fertig", "nr": 3}],
                       lambda b: "ANTWORT:" + json.dumps({"art": b["art"], "nr": b["nr"], "ok": b["art"] == "fertig"} | ({"grund": "nichts da"} if b["art"] == "foto" else {})))
    assert [x[1] for x in a if x[0] == "antwort"] == [{"nr": 5, "grund": "nichts da", "ok": False}, {"nr": 3, "ok": True}] and not any(x[0] == "grab" for x in a)


# -- Werkzeug ausschnitt --------------------------------------------------------------------------------------------------------
class Eyes(at.Augen):
    def __init__(self):
        super().__init__()
        self.mit, self.schwarz = [], False

    def with_stage(self, a, numbers=None, area=None, for_claude=False):
        self.mit.append((numbers, area, for_claude))
        return (b"\xff\xd8mit" if for_claude else b"FOTO"), (640, 400), self.schwarz


class Haende(at.Haende):
    """Mit einer Zwischenablage, die jede Änderung zählt."""
    def __init__(self):
        super().__init__()
        self.nr, self.content = 1, ("text", "des Nutzers Text")

    def put_image_on_clipboard(self, dib):
        self.tat.append(("ablage", dib))
        self.nr, self.content = self.nr + 1, ("anderes", dib)
        return self.nr
    def read_clipboard(self): return self.content if self.content[0] == "text" else ("anderes", None)
    def clipboard_number(self): return self.nr
    def set_clipboard(self, text): self.nr, self.content = self.nr + 1, ("text", text); return self.nr


def werk(fokus=WORD, ja=False, taste=False, modell=False):
    w = Toolbox(Haende(), Eyes(), at.Buehne(), at.Mund(), at.Freigabe(ja), R, EventLog(None), at.stoppknopf())
    w.new_image()
    w.hands.fokus, w.card_policy.with_talk_key, w.image_restore_s = fokus, lambda: taste, 0.05
    w._w_zeichne(TAFELN + [KUGEL] * modell, dauer_s=300)
    return w


def schnitt(w, **ein): return w.run_round([at.ruf("ausschnitt", **ein)])[0]
def getan(w): return [t for t in w.hands.taten() if t[0] in ("ablage", "taste")]


def test_ansehen_gibt_claude_ein_bild_und_sonst_nichts():
    w = werk()
    e = schnitt(w, was="tafel", wohin="ansehen")
    assert [c["type"] for c in e["content"]] == ["text", "image"] and w.eyes.mit == [(["f1", "f2"], None, True)] and not getan(w)


def test_eine_einzelne_zeichnung_und_ein_bereich():
    w = werk(modell=True)
    schnitt(w, was="zeichnung", name="schacht", wohin="ansehen")
    schnitt(w, was="bereich", x=300, y=200, x2=100, y2=50, wohin="ansehen")
    schnitt(w, was="bildschirm", wohin="ansehen")
    assert w.eyes.mit == [(["f3"], None, True), (None, (100, 50, 300, 200), True), (None, None, True)]


@pytest.mark.parametrize("ein, wort", [({"was": "zeichnung"}, "name"), ({"was": "zeichnung", "name": "Turbine"}, "liste «teile»"), ({"was": "bereich", "x": 1, "y": 2}, "bereich braucht")])
def test_falsche_angaben_nennen_was_fehlt(ein, wort):
    w = werk()
    e = schnitt(w, wohin="ansehen", **ein)
    assert e["is_error"] and wort in e["content"] and not w.eyes.mit


def test_ohne_zeichnung_kein_bild_der_tafel():
    w = werk()
    w.wipe_everything()
    assert schnitt(w, was="tafel", wohin="ablage")["is_error"] and not getan(w) and not w.has_drawing("tafel")


def test_in_der_ablage_bleibt_es_liegen():
    """Auch wenn gleich davor etwas eingefügt wurde: Die Uhr, die den alten Text zurücklegt, darf das Bild nicht überschreiben."""
    w = werk()
    w._remember_clipboard()
    w._restore_clipboard_later(w.hands.set_clipboard("eingefügt"), 0.05)
    e = schnitt(w, was="tafel", wohin="ablage")
    time.sleep(0.15)
    assert "Strg+V" in e["content"] and w.hands.content == ("anderes", b"FOTO") and getan(w) == [("ablage", b"FOTO")]


def test_eigene_tafel_geht_ohne_karte_in_den_chat_und_der_alte_text_kommt_zurueck():
    w = werk(CHROME)
    e = schnitt(w, was="tafel", wohin="einfuegen")
    assert "640 x 400" in e["content"][0]["text"] and e["content"][1]["type"] == "image" and getan(w) == [("ablage", b"FOTO"), ("taste", "ctrl+v", 1)]
    assert w.approval_card.fragen == [] and "chrome.exe" in w.typed_into  # danach fragt ein Klick ins Ungewisse: Senden bleibt eine Karte
    time.sleep(0.15)
    assert w.hands.content == ("text", "des Nutzers Text")


@pytest.mark.parametrize("fokus, taste, karte", [(CHROME, False, True), (SLACK, False, True), (CHROME, True, False), (SLACK, True, False), (WORD, False, False)])
@pytest.mark.parametrize("ja", [True, False])
def test_bildschirm_in_browser_oder_chat_nur_mit_karte_oder_taste(fokus, taste, karte, ja):
    w = werk(fokus, ja, taste)
    e = schnitt(w, was="bildschirm", wohin="einfuegen")
    assert len(w.approval_card.fragen) == karte and not w.approval_card.countdowns
    assert bool(e.get("is_error")) == (karte and not ja) and bool(getan(w)) == (ja or not karte)
    if karte:
        assert "Ausschnitt vom Bildschirm" in w.approval_card.fragen[0][2]


def test_die_karte_wartet_auch_mit_opus_und_im_persistent_modus():
    w = werk(CHROME, True)
    w.card_policy.model_and_way, w.brain.is_persistent = lambda: ("claude-opus-5-5", "abo"), lambda: True
    schnitt(w, was="bereich", x=0, y=0, x2=500, y2=500, wohin="einfuegen")
    assert len(w.approval_card.fragen) == 1 and not w.approval_card.countdowns


def test_kein_umweg_ueber_die_zwischenablage():
    """Erst "ablage", dann selbst Strg+V oder der Menüpunkt "Einfügen": dieselbe Karte. Kopiert der Nutzer inzwischen etwas anderes, ist es wie immer."""
    w = werk(CHROME)
    schnitt(w, was="bildschirm", wohin="ablage")
    assert w.run_round([at.ruf("key", True, text="ctrl+v")])[0]["is_error"] and len(w.approval_card.fragen) == 1
    w.hands.unter[w.view.to_screen(50, 60)] = Target("chrome.exe", "Claude - Google Chrome", "Einfügen", "menuitem")
    assert w.run_round([at.ruf("left_click", True, coordinate=[50, 60])])[0]["is_error"] and len(w.approval_card.fragen) == 2
    w.hands.set_clipboard("etwas anderes")
    assert not w.run_round([at.ruf("key", True, text="ctrl+v")])[0].get("is_error") and len(w.approval_card.fragen) == 2


def test_eigene_tafel_in_der_ablage_ist_frei():
    w = werk(CHROME)
    schnitt(w, was="tafel", wohin="ablage")
    assert not w.run_round([at.ruf("key", True, text="ctrl+v")])[0].get("is_error") and w.approval_card.fragen == []


@pytest.mark.parametrize("fokus", [Target("chrome.exe", "Login", "Passwort", "edit", True), Target("keepass.exe", "KeePass", "", "pane")])
def test_gesperrtes_ziel_bleibt_gesperrt(fokus):
    w = werk(fokus, True, True)
    assert schnitt(w, was="tafel", wohin="einfuegen")["is_error"] and not getan(w)


def test_pfoertner_kennt_das_schirmbild():
    for kombi in ("ctrl+v", "shift+Insert", "ctrl+shift+v"):
        assert check("key", {"text": kombi, "schirmbild": True}, CHROME, R).waits and check("key", {"text": kombi, "schirmbild": True}, WORD, R).kind == ALLOWED
        assert check("key", {"text": kombi}, CHROME, R).kind == ALLOWED
    assert check("key", {"text": "ctrl+c", "schirmbild": True}, CHROME, R).kind == ALLOWED and check("key", {"text": "ctrl+v", "schirmbild": True}, Target("chrome.exe", "x", "Passwort", "edit", True), R).kind == FORBIDDEN
    assert check("key", {"text": "ctrl+v", "schirmbild": True}, Target("powershell.exe", "PowerShell"), R).kind == ASK


def test_schwarze_stellen_sagt_er():
    w = werk()
    w.eyes.schwarz = True
    assert "gesperrtes Fenster" in schnitt(w, was="tafel", wohin="ablage")["content"] and w.copy("tafel", False) is True


def test_scheitert_das_foto_bekommt_claude_den_grund():
    w = werk()
    w.eyes.with_stage = lambda *a: (_ for _ in ()).throw(OSError("Die Bühne läuft nicht."))
    e = schnitt(w, was="tafel", wohin="einfuegen")
    assert e["is_error"] and "Bühne" in e["content"] and not getan(w)


def test_nach_einem_klick_kommt_trotz_ausschnitt_das_neue_bild():
    w = werk()
    e = w.run_round([at.ruf("left_click", True, coordinate=[50, 60]), at.ruf("ausschnitt", was="tafel", wohin="ansehen")])
    assert [c["type"] for c in e[1]["content"]] == ["text", "image", "image"]


def test_er_wartet_bis_fertig_gezeichnet_ist():
    w, gefragt = werk(), []
    w.stage.is_alive = lambda: True
    w.stage.ask = lambda b, time_limit: gefragt.append(b["art"]) or ({"ok": True} if len(gefragt) == 3 else None)
    schnitt(w, was="tafel", wohin="ansehen")
    assert gefragt == ["fertig"] * 3 and len(w.eyes.mit) == 1
    w.stage.ask = lambda b, time_limit: w.stop.set()
    with pytest.raises(Stopped):  # "Stopp" gilt auch, während er wartet
        schnitt(w, was="tafel", wohin="ablage")
    assert not getan(w)


def test_im_gefuehrten_modus_und_beim_lernen_nicht():
    w = werk()
    w.guide.only_shows = True
    assert schnitt(w, was="tafel", wohin="einfuegen")["is_error"]
    from morph.helpers.swarm import HELPER_TOOLS
    assert "ausschnitt" not in {x["name"] for x in HELPER_TOOLS}


def test_claude_weiss_wie_er_nachsieht_und_dass_es_kostet():
    zeichne = next(x for x in OWN_TOOLS if x["name"] == "zeichne")["description"]
    assert "`ausschnitt`" in zeichne and "nie zur Kontrolle" in zeichne and "auf den Bildern nicht" not in zeichne
    from morph.brain.tool_service import tool_descriptions
    assert "ausschnitt" in {t["name"] for t in tool_descriptions()} - ONLY_MORPH


# -- feste Sätze, ohne Claude ------------------------------------------------------------------------------------------------------
@pytest.fixture
def tafel(bau):  # noqa: F811
    def neu(modell=False, **kw):
        d = bau(**kw)
        d.hands = d.tools.hands = Haende()
        d.tools.eyes = Eyes()
        d.tools.new_image()
        d.hands.fokus = d.hands.vorn = WORD
        d.tools._w_zeichne(TAFELN + [KUGEL] * modell, dauer_s=300)
        d.tools.card_policy.with_talk_key = lambda: d._task_with_key
        return d
    return neu


@pytest.mark.parametrize("satz, taste", [("Kopier die Tafel", True), ("Kopier bitte die Zeichnung", True), ("Mach ein Bild davon", True), ("Morph, kopier die Tafel", False), ("Copy the board", True)])
def test_kopieren_ohne_claude(tafel, satz, taste):
    d = sagen(tafel(), satz, taste=taste)
    assert not d.claude.auftraege and getan(d) == [("ablage", b"FOTO")] and d.voice.said == ["Kopiert. Strg+V fügt es ein."] and d.tools.eyes.mit == [(["f1", "f2"], None, False)]


def test_nur_das_modell(tafel):
    d = sagen(tafel(modell=True), "Kopier das Modell")
    assert d.tools.eyes.mit == [(["f3"], None, False)]


def test_gleich_hier_einfuegen(tafel):
    d = sagen(tafel(modell=True), "Füg das Modell hier ein")
    assert not d.claude.auftraege and getan(d) == [("ablage", b"FOTO"), ("taste", "ctrl+v", 1)] and d.voice.said == [] and "Eingefügt." in blasen(d)


@pytest.mark.parametrize("satz", ["Kopier das", "Schneid es aus", "Kopier die Tafel in Word"])
def test_anderes_geht_an_claude_und_die_tafel_bleibt_stehen(tafel, satz):
    d = sagen(tafel(), satz)
    assert d.claude.auftraege == [satz] and getan(d) == [] and d.tools.has_drawing("tafel")


def test_ohne_zeichnung_geht_der_satz_an_claude(tafel):
    d = tafel()
    d.tools.wipe_everything()
    sagen(d, "Mach ein Bild davon", "Kopier das Modell")
    assert d.claude.auftraege == ["Mach ein Bild davon", "Kopier das Modell"] and getan(d) == []


def test_geht_es_nicht_sagt_er_es_und_fragt_nicht_claude(tafel):
    d = tafel()
    d.tools.eyes.with_stage = lambda *a: (_ for _ in ()).throw(OSError("weg"))
    sagen(d, "Kopier die Tafel")
    assert not d.claude.auftraege and d.voice.said == ["Davon liess sich gerade kein Bild machen."] and getan(d) == []
    d = tafel()
    d.hands.fokus = d.hands.vorn = Target("chrome.exe", "Login", "Passwort", "edit", True)
    sagen(d, "Füg die Tafel hier ein")
    assert not d.claude.auftraege and d.voice.said == ["Hier konnte ich es nicht einfügen."] and getan(d) == []


def test_arbeitet_er_gerade_kommt_es_danach_dran(tafel):
    d = tafel()
    d.claude.warte = threading.Event()
    d.take_sentence("Was ist mit der Tafel?", True)
    d.take_sentence("Kopier die Tafel", True)
    assert getan(d) == [] and "danach: Kopier die Tafel" in blasen(d)
    d.claude.warte.set()
    fertig(d)
    assert getan(d) == [("ablage", b"FOTO")] and len(d.claude.auftraege) == 1


def test_erklaert_er_nur_kopiert_er_nebenbei(tafel):
    d = tafel()
    halt = threading.Event()
    d.work = threading.Thread(target=halt.wait, args=(5,), daemon=True)
    d.work.start()
    d.tools.explaining = True
    d.take_sentence("Kopier die Tafel", True)
    ende = time.monotonic() + 3
    while time.monotonic() < ende and "Kopiert" not in blasen(d):
        time.sleep(0.01)
    assert getan(d) == [("ablage", b"FOTO")] and d.is_busy() and not d.stop.is_set() and d.voice.said == [] and not d.everyday.noted
    halt.set()


@pytest.mark.parametrize("satz, was, wohin", [("Mach mal ein Bild von der Tafel", "tafel", "ablage"), ("Kannst du das 3D-Modell kopieren?", "modell", "ablage"), ("Copy the model to the clipboard", "modell", "ablage"),
                                              ("Take a picture of it", "tafel", "ablage"), ("Paste the drawing here", "tafel", "einfuegen"), ("Füge die Tafel da ein", "tafel", "einfuegen")])
def test_saetze(satz, was, wohin):
    b = understanding.understand(satz)
    assert (b.kind, b.parts) == ("kopie", (was, wohin))


def test_aufschneiden_bleibt_aufschneiden():
    assert [understanding.understand(s).parts for s in ("Schneid es auf", "Schneid das Modell auf")] == [("schneide", "")] * 2
    assert understanding.understand("Kopier das").kind == understanding.understand("Kopier die Tabelle").kind == understanding.understand("Copy the model number").kind == "frei"


@pytest.mark.parametrize("satz, bleibt", [("Öffne Word und füg das Modell ein", True), ("Lad deine Zeichnung im Chat hoch", True), ("Schneid es aus und lad es hoch", True), ("Paste the board into Word", True),
                                          ("Öffne Spotify", False), ("Schick die Mail an Tim", False), ("Kopier die Datei in den Ordner Mathe", False)])
def test_was_er_mitnehmen_will_wird_nicht_weggewischt(satz, bleibt):
    assert saved_models.means_board(satz, [{"form": "kasten", "text": "Schacht"}]) is bleibt
