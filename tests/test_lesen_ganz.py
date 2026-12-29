"""Lesen, ohne dass jemand rollen muss: Gibt Windows den Text nicht her, macht das Programm das Fenster gross, blättert in beide Richtungen und stellt alles zurück."""
import re
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.content import open_document  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.desktop import uia_text  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.desktop.uia_text import WindowText  # noqa: E402
from morph.tools.errors import Stopped  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

R = configuration.read().rules
LEISTE = 40  # was oben im Fenster stehen bleibt


class Schirm:
    """Ein Fenster mit `lang` Zeilen Pixel Inhalt, das wirklich rollt: Eine Raste sind 100 Pixel, und wie weit es geht, hängt von seiner Höhe ab."""

    def __init__(self, lang, ab=0, kasten=(800, 150, 1150, 820), prozess="WhatsApp.Root.exe", titel="WhatsApp"):
        self.lang, self.y, self.kasten, self.anfang = lang, ab, kasten, kasten
        self.f = N(hwnd=7, process=prozess, title=titel, minimized=False)
        self.rasten, self.bilder, self.groessen = [], [], []
        h = at.Haende()
        h.monitore_liste = [{"bereich": (0, 0, 2560, 1440), "arbeit": (0, 0, 2560, 1392)}]
        h.vorn, h.open, h.unter = Target(prozess, titel), [self.f], {}
        h.target_at = lambda x, y: Target(prozess, titel, "", "group")
        h.window_text = lambda: WindowText(reason="geschuetzt")
        h.working_window = lambda punkt=None: (7, self.kasten[0], self.kasten[1], self.kasten[0] + self.kasten[2], self.kasten[1] + self.kasten[3])
        h.front_handle = lambda: 7
        h.scroll, h.set_rect = self._rolle, self._setze
        augen = at.Augen()
        augen.page_image = augen.cutout = self._bild
        augen.pixel_rows = lambda a, k: [b"kopf%d" % i for i in range(LEISTE)] + [b"z%d" % i for i in range(self.y, self.y + self.sicht)]
        self.w = Toolbox(h, augen, at.Buehne(), at.Mund(), at.Freigabe(), R, EventLog(None), at.stoppknopf())
        self.w.new_image()

    @property
    def sicht(self): return self.kasten[3] - LEISTE

    def _rolle(self, x, y, richtung, n):
        self.rasten.append(n)
        self.y = max(0, min(self.lang - self.sicht, self.y + n * 100 * (1 if richtung == "down" else -1)))

    def _setze(self, f, ziel):
        assert f is self.f
        self.kasten = tuple(ziel)
        self.groessen.append(self.kasten)
        self.y = max(0, min(self.lang - self.sicht, self.y))
        return self.kasten

    def _bild(self, a, kasten):
        self.bilder.append((self.y, self.y + self.sicht))
        return b"\xff\xd8" + str(self.y).encode()

    def lies(self, **eingabe):
        e = self.w.run_round([at.ruf("dokument", **eingabe)])[0]
        assert not e.get("is_error") and self.lang >= self.sicht, e["content"]
        return e["content"][0]["text"], [b for b in e["content"] if b["type"] == "image"]


def luecken(bilder, lang):
    """Welche Pixel auf keinem Bild waren."""
    da = 0
    for a, e in sorted(bilder):
        if a > da:
            return (da, a)
        da = max(da, e)
    return None if da >= lang else (da, lang)


def test_ein_chat_steht_unten_und_wird_trotzdem_ganz_gelesen():
    s = Schirm(3600, ab=3600 - 780)
    satz, bilder = s.lies()
    assert luecken(s.bilder, 3600) is None, s.bilder  # vorher ein einziges Bild: Er rollte nur nach unten
    assert "oben" in satz and "ganz unten" in satz
    assert s.y == 3600 - 780 and s.kasten == s.anfang  # alles wie vorher


def test_die_bilder_kommen_von_oben_nach_unten():
    s = Schirm(3600, ab=1500)
    _, bilder = s.lies()
    import base64
    lagen = [int(re.sub(rb"\D", b"", base64.b64decode(b["source"]["data"])[2:])) for b in bilder[:-1]]
    assert lagen == sorted(lagen) and len(lagen) >= 3 and s.y == 1500


def test_er_macht_das_fenster_gross_und_braucht_weniger_bilder():
    s = Schirm(4000)
    s.lies()
    assert s.groessen[0][3] == 1392 and s.groessen[0][2] >= 1150 and s.groessen[-1] == s.anfang and len(s.groessen) == 2
    assert luecken(s.bilder, 4000) is None and len(s.bilder) <= 5 and s.y == 0


def test_was_schon_gross_ist_bleibt_wie_es_ist():
    s = Schirm(4000, kasten=(0, 0, 2560, 1392))
    s.lies()
    assert not s.groessen


def test_auch_nach_stopp_hat_das_fenster_seine_groesse_wieder():
    s = Schirm(9000)
    s.w.eyes.wait_until_still = lambda t=0.6: s.rasten and s.w.stop.set()
    with pytest.raises(Stopped):
        s.w.run_round([at.ruf("dokument")])
    assert s.kasten == s.anfang and len(s.groessen) == 2


def test_teil_2_geht_weiter_wo_noch_etwas_fehlt():
    s = Schirm(16000, ab=16000 - 780)
    satz, _ = s.lies()
    n = 1
    while "teil" in satz:
        n += 1
        satz, _ = s.lies(teil=n)
        assert n < 8
    assert luecken(s.bilder, 16000) is None and s.y == 16000 - 780 and s.kasten == s.anfang


def test_ein_foto_wird_gross_aber_nie_gerollt():  # dort zoomt das Rad
    s = Schirm(780, kasten=(900, 250, 900, 820), prozess="Photos.exe", titel="Prompt.png – Fotos")
    satz, bilder = s.lies()
    assert not s.rasten and s.groessen[0][3] == 1392 and s.kasten == s.anfang and len(bilder) == 2


def test_ein_blinkender_cursor_ist_kein_neuer_text():
    s, n = Schirm(900), iter(range(10**6))
    s.w.eyes.page_image = lambda a, k: (s._bild(a, k), b"\xff\xd8" + str(next(n)).encode())[1]
    satz, bilder = s.lies()
    assert "ganz unten" in satz and len(bilder) <= 3


def test_im_gefuehrten_modus_bleibt_das_fenster_wie_es_ist():
    s = Schirm(4000)
    s.w.guide.only_shows = True
    s.lies()
    assert not s.groessen and not s.rasten


def test_verschiebung():
    seite = [b"kopf"] * 5 + [b"%d" % i for i in range(500)]
    v = lambda a: seite[:5] + seite[5 + a:5 + a + 200]  # noqa: E731
    assert open_document.shift_between(v(0), v(130)) == 130 and open_document.shift_between(v(130), v(0)) == -130 and open_document.shift_between(v(3), v(3)) == 0
    assert open_document.shift_between(v(0), [b"anders%d" % i for i in range(205)]) is None


# -- Windows: Wächst eine Seite noch und läuft dabei die Zeit ab, gilt, was schon geprüft da ist --------------------------------------------
def test_laeuft_die_zeit_ab_bleibt_was_schon_gelesen_ist(monkeypatch):
    folge = [WindowText("Kopf und Mitte", "muster", "", True), WindowText(reason="zeit", web=True)]
    monkeypatch.setattr(uia_text.w, "user32", N(GetForegroundWindow=lambda: 1), raising=False)
    monkeypatch.setattr(uia_text.uia, "pid_of", lambda h: 7)
    monkeypatch.setattr(uia_text, "LOOK_AGAIN_S", 0.0)
    monkeypatch.setattr(uia_text, "_once", lambda h, ende: folge.pop(0))
    assert uia_text.read_window().text == "Kopf und Mitte"


def test_ein_passwortfeld_das_dazukommt_verwirft_alles(monkeypatch):
    folge = [WindowText("Kopf und Mitte", "muster", "", True), WindowText(reason="geschuetzt")]
    monkeypatch.setattr(uia_text.w, "user32", N(GetForegroundWindow=lambda: 1), raising=False)
    monkeypatch.setattr(uia_text.uia, "pid_of", lambda h: 7)
    monkeypatch.setattr(uia_text, "LOOK_AGAIN_S", 0.0)
    monkeypatch.setattr(uia_text, "_once", lambda h, ende: folge.pop(0))
    assert uia_text.read_window() == WindowText(reason="geschuetzt")


def test_die_zeit_ist_kein_passwortfeld():
    class Lahm:
        def FindAll(self, wo, was): return N(Length=1, GetElement=lambda i: N(CurrentName="Suche", CurrentIsPassword=False))
    alt, uia_text._service = uia_text._service, lambda: N(CreatePropertyCondition=lambda a, b: (a, b))
    try:
        with pytest.raises(uia_text.TooSlowError):
            uia_text._secret_fields(Lahm(), -1e9)
    finally:
        uia_text._service = alt


def test_wo_windows_eben_lange_nichts_hergab_wartet_er_nicht_nochmals(monkeypatch):
    """23.12., 13:09, WhatsApp: 5.5 s umsonst. Beim zweiten "Lies das" im selben Fenster geht er gleich ans Rollen."""
    s, uhr, gelesen = Schirm(2000), [100.0], []

    def lahm():
        gelesen.append(1)
        uhr[0] += 5.5
        return WindowText(reason="geschuetzt")
    s.w.hands.window_text = lahm
    monkeypatch.setattr(open_document.time, "monotonic", lambda: uhr[0])
    s.w.document.run_beside = lambda what, action, frist: action()
    s.w.clock = lambda: uhr[0]
    s.lies()
    s.lies()
    assert len(gelesen) == 1
    uhr[0] += open_document.HOLDS_S + 1
    s.lies()
    assert len(gelesen) == 2


def test_ging_es_schnell_fragt_er_wieder():  # vielleicht war die Seite nur noch nicht da
    s, gelesen = Schirm(2000), []
    s.w.hands.window_text = lambda: (gelesen.append(1), WindowText())[1]
    s.lies()
    s.lies()
    assert len(gelesen) == 2
