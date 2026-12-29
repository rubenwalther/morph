"""Videomodus ohne Blinzeln (underneath.py): Das Foto entsteht mit der Bühne, und was sie verdeckt, kommt aus dem Fenster darunter. Ein nachgebauter Schreibtisch, echt gerechnet: Fenster mit Inhalt, die Bühne
darüber, und Fenster, die sich so benehmen wie unter Windows (kein Bild, ganz schwarz, durchsichtig, gesperrt)."""
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.desktop import eyes, underneath as du  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.desktop.coordinates import ScreenView  # noqa: E402
from morph.desktop.video_mode import NoReplacementError, Curtain  # noqa: E402

B, H = 900, 600
MINT = (201, 217, 95)  # BGR: so malt die Bühne


def muster(b, h, saat):
    """Etwas wie Text: Flächen, Linien und Zeichen, in jedem Fenster anders."""
    z = np.random.default_rng(saat)
    f = np.full((h, b, 4), (*(int(v) for v in z.integers(190, 250, 3)), 255), np.uint8)
    for y in range(10, h - 8, 18):
        breit = int(z.integers(b // 3, b - 20))
        f[y:y + 9, 12:12 + breit, :3] = np.where(z.random((9, breit, 1)) > .5, 40, f[y, 12:12 + breit, :3][None])
    return f


class Tisch:
    """Fenster in ihrer Reihenfolge, vorderstes zuerst: (Name, l, o, r, u, was PrintWindow hergibt, durchsichtig, gesperrt)."""

    def __init__(self):
        self.fenster, self.gefragt, self.decke = [], [], []

    def dazu(self, name, l, o, r, u, gibt="bild", durchsichtig=False, titel="", leer=False):
        f = N(hwnd=len(self.fenster) + 1, title=titel or name, process=name, left=l, top=o, right=r, bottom=u, minimized=False, gibt=gibt, leer=leer, is_see_through=durchsichtig, field=muster(r - l, u - o, sum(map(ord, name))))
        self.fenster.append(f)
        return f

    def schirm(self, mit_buehne=True):
        s = np.zeros((H, B, 4), np.uint8)
        for f in reversed(self.fenster):
            if not f.leer:
                l, o, r, u = max(f.left, 0), max(f.top, 0), min(f.right, B), min(f.bottom, H)
                s[o:u, l:r] = f.field[o - f.top:u - f.top, l - f.left:r - f.left]
        if mit_buehne:
            for _, l, o, r, u in self.decke:
                s[o:u, l:r, :3] = MINT
        return s

    def __call__(self, f):  # PrintWindow
        self.gefragt.append(f.process)
        if f.gibt is None:
            return None
        feld = {"bild": f.field, "schwarz": np.zeros_like(f.field), "weiss": np.full_like(f.field, 255)}[f.gibt]
        return du.WindowImage(np.zeros_like(f.field) if f.leer else feld, f.left, f.top)

    def ersetze(self, **mehr):
        feld = self.schirm()
        z = du.replace_stage(feld, (0, 0), [tuple(k[1:]) for k in self.decke], self.fenster, self, lambda f: f.is_see_through, **mehr)
        return feld, z

    def ohne_mint(self, feld):
        return not (np.abs(feld[:, :, :3].astype(int) - MINT).max(axis=2) < 3).any()


def test_die_stelle_unter_der_figur_kommt_genau_aus_dem_fenster_darunter():
    t = Tisch()
    t.dazu("klein.exe", 100, 80, 420, 330)
    t.dazu("gross.exe", 0, 0, B, H)
    t.decke = [("figur", 380, 200, 500, 320), ("blase", 60, 60, 300, 110)]  # beide liegen über dem Rand zwischen zwei Fenstern
    feld, z = t.ersetze()
    assert np.array_equal(feld[:, :, :3], t.schirm(False)[:, :, :3]) and z.grey == 0 and z.spots == 2


@pytest.mark.parametrize("gibt, warum", [(None, "gibt kein Bild"), ("schwarz", "zeigt etwas anderes"), ("weiss", "zeigt etwas anderes")])
def test_gibt_das_fenster_kein_wahres_bild_wird_es_grau_und_nie_das_fenster_dahinter(gibt, warum):
    """Ein Video auf der Grafikkarte ist in PrintWindow schwarz. Dahinter liegt ein anderes Fenster, das gerade niemand sieht: Sein Inhalt darf Claude nie als Bildschirm gelten."""
    t = Tisch()
    t.dazu("film.exe", 50, 50, 700, 500, gibt)
    t.dazu("geheim.exe", 0, 0, B, H)
    t.decke = [("figur", 200, 200, 300, 300)]
    feld, z = t.ersetze()
    assert t.ohne_mint(feld) and z.why == [warum] and z.grey >= 100 * 100 and "geheim.exe" not in t.gefragt
    assert {tuple(int(v) for v in p) for p in feld[220:280, 220:280, :3].reshape(-1, 3)} == {du.GREY, du.HATCHING}
    assert np.array_equal(feld[:180, :, :3], t.schirm(False)[:180, :, :3])  # sonst ist nichts angerührt


def test_durch_eine_leere_ueberlagerung_sieht_er_hindurch():
    """Grafikkarten legen ein leeres, durchsichtiges Fenster über alles. PrintWindow gibt davon nur Schwarz."""
    t = Tisch()
    t.dazu("overlay.exe", 0, 0, B, H, durchsichtig=True, leer=True)
    t.dazu("editor.exe", 0, 0, B, H)
    t.decke = [("figur", 200, 200, 300, 300)]
    feld, z = t.ersetze()
    assert np.array_equal(feld[:, :, :3], t.schirm(False)[:, :, :3]) and z.grey == 0


def test_unter_einem_durchsichtigen_fenster_beweist_blosses_weiss_nichts():
    """Das obere Fenster ist weiss und gibt sein Bild nicht her, das darunter zufällig rundherum auch weiss, aber mit einem Text genau unter der Figur."""
    t = Tisch()
    oben, unten = t.dazu("chat.exe", 0, 0, B, H, None, durchsichtig=True), t.dazu("fremd.exe", 0, 0, B, H)
    oben.field[:, :, :3], unten.field[:, :, :3] = 255, 255
    unten.field[230:270, 220:280, :3] = 0
    t.decke = [("figur", 200, 200, 300, 300)]
    feld, z = t.ersetze()
    assert z.grey > 0 and t.ohne_mint(feld) and not (feld[200:300, 200:300, :3] == 0).all(axis=2).any()


def test_gesperrte_fenster_fragt_er_nie_nach_ihrem_bild():
    t = Tisch()
    t.dazu("bank.exe", 100, 100, 500, 400)
    t.dazu("gross.exe", 0, 0, B, H)
    t.decke = [("figur", 200, 200, 300, 300)]
    feld, _ = t.ersetze(is_blocked=lambda f: f.process == "bank.exe")
    assert "bank.exe" not in t.gefragt and not feld[200:300, 200:300, :3].any()


def test_deckt_die_karte_ein_kleines_fenster_ganz_gilt_nur_was_sich_anderswo_bewaehrt():
    """Rundherum ist nichts mehr von ihm zu sehen: Dann lässt sich sein Bild nicht prüfen."""
    t = Tisch()
    t.dazu("hinweis.exe", 210, 210, 290, 290)
    t.dazu("gross.exe", 0, 0, B, H)
    t.decke = [("karte", 200, 200, 300, 300)]
    feld, z = t.ersetze()
    assert z.why == ["ringsum nichts zu sehen"] and np.array_equal(feld[195:209, 195:305, :3], t.schirm(False)[195:209, 195:305, :3]) and set(map(tuple, feld[230:270, 230:270, :3].reshape(-1, 3).tolist())) == {du.GREY, du.HATCHING}


def test_laeuft_unter_ihr_ein_video_genuegt_ein_bild_von_eben():
    """PrintWindow kommt ein paar Hundertstel nach dem Foto. Ein ganz anderes Bild gilt trotzdem nie."""
    f = muster(300, 200, 1)[:, :, :3].reshape(-1, 3)
    gleich_danach = np.clip(f.astype(int) + np.random.default_rng(2).integers(-14, 15, f.shape), 0, 255).astype(np.uint8)
    assert du.matches(f, gleich_danach) and not du.matches(f, muster(300, 200, 9)[:, :, :3].reshape(-1, 3)) and not du.matches(np.full((500, 3), 30, np.uint8), np.zeros((500, 3), np.uint8))


# -- Vorhang und Augen ----------------------------------------------------------------------------------------------------------------------
class Buehne:
    """Antwortet wie die echte. Steht sie im Videomodus da, ist sie auf jedem Bild von mss."""

    def __init__(self, tisch):
        self.t, self.visible, self.sagt, self.routine = tisch, False, True, []

    def is_alive(self): return True

    def ask(self, b, time_limit):
        self.routine.append(b["art"])
        if b["art"] == "videomodus":
            self.visible = b["an"]
        if b["art"] == "verbergen":
            self.visible = False
        if b["art"] == "decke":
            return {"ok": True, "decke": [list(k) for k in self.t.decke]} if self.sagt else None
        return {"ok": True}

    def send(self, b):
        self.routine.append(b["art"])
        if b["art"] == "zeigen":
            self.visible = True


def bau(monkeypatch, tisch):
    b = Buehne(tisch)
    zeilen = []
    v = Curtain(b, N(write=lambda art, **f: zeilen.append((art, f))))

    class Mss:
        monitors = [{}, {"left": 0, "top": 0, "width": B, "height": H}]
        def mss(self): return self
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def grab(self, k):
            s = tisch.schirm(b.visible)[k["top"]:k["top"] + k["height"], k["left"]:k["left"] + k["width"]]
            return N(bgra=s.tobytes(), size=(s.shape[1], s.shape[0]))
    monkeypatch.setitem(sys.modules, "mss", Mss())
    a = eyes.Eyes(lambda: list(tisch.fenster), configuration.read().rules, lambda: (5, 5))
    a.curtain, a.show_stage = v.for_photo, v.with_stage
    tisch.desktop, tisch.is_see_through = lambda: [], lambda f: f.is_see_through
    v.underneath = du.Underneath(b, tisch)
    assert v.switch(True)
    b.routine.clear()
    return a, v, b, zeilen


def roh(a, wofuer="bild", ecke=(0, 0), gross=(B, H)):
    r = a._grab(a._mss, {"left": ecke[0], "top": ecke[1], "width": gross[0], "height": gross[1]}, wofuer)
    return np.frombuffer(r.bgra, np.uint8).reshape(gross[1], gross[0], 4)[:, :, :3]


def test_kein_foto_blendet_die_figur_aus_und_auf_keinem_ist_sie(monkeypatch):
    t = Tisch()
    t.dazu("gross.exe", 0, 0, B, H)
    t.decke = [("figur", 380, 200, 500, 320)]
    a, v, b, zeilen = bau(monkeypatch, t)
    assert np.array_equal(roh(a), t.schirm(False)[:, :, :3]) and np.array_equal(roh(a, "zoom", (350, 180), (100, 90)), t.schirm(False)[180:270, 350:450, :3])
    assert np.array_equal(np.frombuffer(a.watch((0, 0, B, H)).tobytes(), np.uint8).reshape(H, B, 3), t.schirm(False)[:, :, 2::-1])
    assert set(b.routine) == {"decke"} and b.visible and [z[0] for z in zeilen if z[0].startswith("video_foto")] == ["video_foto"] * 2 and zeilen[-1][1]["grau_prozent"] == 0


def test_ein_weiteres_eigenes_fenster_ist_auch_nicht_darauf(monkeypatch):
    """Ein Add-on malt in einem eigenen Fenster, von dem die Seite der Bühne nichts weiss."""
    t = Tisch()
    t.dazu("gross.exe", 0, 0, B, H)
    t.decke = [("figur", 380, 200, 500, 320), ("uhr", 600, 100, 700, 200)]
    a, v, b, _ = bau(monkeypatch, t)
    echt = b.ask
    b.ask = lambda x, frist: {"ok": True, "decke": [["figur", 380, 200, 500, 320]]} if x["art"] == "decke" else echt(x, frist)
    assert not np.array_equal(roh(a), t.schirm(False)[:, :, :3])
    v.underneath.others.append(lambda: [("uhr", 600, 100, 700, 200)])
    assert np.array_equal(roh(a), t.schirm(False)[:, :, :3])


@pytest.mark.parametrize("fehlt", ["die Seite schweigt", "zu viel grau", "PrintWindow wirft"])
def test_geht_es_nicht_blinzelt_er_wie_bisher_und_beim_zuschauen_nie(monkeypatch, fehlt):
    t = Tisch()
    t.dazu("film.exe", 0, 0, B, H, None if fehlt == "zu viel grau" else "bild")
    t.decke = [("tafel", 100, 100, 700, 500)]
    a, v, b, zeilen = bau(monkeypatch, t)
    b.sagt = fehlt != "die Seite schweigt"
    if fehlt == "PrintWindow wirft":
        v.underneath.images = type("Kaputt", (), {"__call__": lambda s, f: 1 / 0, "desktop": lambda s: [], "is_see_through": lambda s, f: False})()
    with pytest.raises(NoReplacementError):
        a.watch((0, 0, B, H))
    assert "verbergen" not in b.routine
    assert np.array_equal(roh(a), t.schirm(False)[:, :, :3]) and b.routine[-2:] == ["verbergen", "zeigen"] and b.visible and v.is_on


def test_beim_vergleichen_zaehlt_nicht_wo_die_figur_ist(monkeypatch):
    """Sie bewegt sich fast immer. Früher blendete sie sich für das Warten auf Ruhe bis 0.6 s lang aus."""
    t = Tisch()
    t.dazu("gross.exe", 0, 0, B, H)
    t.decke = [("figur", 380, 200, 500, 320)]
    a, v, b, _ = bau(monkeypatch, t)
    monkeypatch.setattr(eyes.time, "sleep", lambda s: t.decke.__setitem__(0, ("figur", t.decke[0][1] + 7, 200, t.decke[0][3] + 7, 320)))
    assert a.wait_until_still(0.6) and set(b.routine) == {"decke"} and b.visible
    a.image_tokens, ab = 1600, ScreenView.of(0, 0, B, H, max_tokens=1600)
    merkmal = (eyes.sample(t.schirm(False).tobytes()), eyes.window_state(t.fenster))
    assert a.is_unchanged(0, ab, merkmal)
    t.fenster[0].field[400:500, 100:300, :3] = 0
    assert not a.is_unchanged(0, ab, merkmal)


def test_ein_fenster_das_mittendrin_gesperrt_wird_bleibt_schwarz(monkeypatch):
    """Zwischen dem Foto und dem Bild von PrintWindow springt der Titel auf eine Bank um."""
    t = Tisch()
    f = t.dazu("chrome.exe", 0, 0, B, H)
    t.decke = [("figur", 380, 200, 500, 320)]
    a, v, b, _ = bau(monkeypatch, t)
    druck = t.__class__.__call__

    def um(self, x):
        f.title = configuration.read().rules.gesperrte_titel[0]
        return druck(self, x)
    monkeypatch.setattr(Tisch, "__call__", um)
    assert not a.watch((0, 0, B, H)).any()


def test_umschalten_wartet_auch_hier_auf_das_foto(monkeypatch):
    t = Tisch()
    t.dazu("gross.exe", 0, 0, B, H)
    a, v, b, _ = bau(monkeypatch, t)
    with v.for_photo("bild") as decke:
        f = threading.Thread(target=v.switch, args=(False,))
        f.start()
        f.join(0.05)
        assert decke is not None and v.is_on and f.is_alive() and "videomodus" not in b.routine
        with v.for_photo("innen") as gleiche:
            assert gleiche is decke
        with pytest.raises(OSError):
            with v.with_stage():
                pass
    f.join(2)
    assert not v.is_on and b.routine[-1] == "videomodus"


def test_die_antwort_der_seite_gilt_ganz_oder_gar_nicht():
    """Fehlte eine Stelle, stünde sie auf Claudes Bild: Eine kaputte Zeile macht die ganze Antwort ungültig, und er blendet sich aus wie bisher."""
    import json
    from morph.overlay import stage
    lies = lambda decke: stage.read_page_answer(json.dumps({"art": "decke", "nr": 3, "ok": True, "decke": decke, "ruhig": True}), -1680, 50)  # noqa: E731
    assert lies([["figur", 10, 20, 30, 40]])["decke"] == [["figur", -1670, 70, -1650, 90]] and lies([])["decke"] == [] and lies([])["ok"]
    for kaputt in ([["figur", 10, 20, 30]], [["figur", 10, "20", 30, 40]], [["figur", 10, 20, 30, 40], None], [[5, 1, 2, 3, 4]], [["figur", 1e9, 2, 3, 4]]):
        assert lies(kaputt)["ok"] is False and "decke" not in lies(kaputt)
