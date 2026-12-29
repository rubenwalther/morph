"""Acht ganze Bildschirme im Browser: Was dort zählt, liest er aus dem Foto, und die Tafel steht danach, wo sie nicht stört (tafel_lagen.py). Die Rechnung im Einzelnen: test_tafelwahl.py.
Braucht einen Browser, sonst überspringen sich die Tests."""
from types import SimpleNamespace as N

import pytest

from morph.overlay import board_spot as tw
from tafel_lagen import LAGEN, Lage
from test_einteilung_seite import browser  # noqa: F401
from test_zeigen_seite import marke


def trifft(a, b): return min(a[2], b[2]) - max(a[0], b[0]) > 2 and min(a[3], b[3]) - max(a[1], b[1]) > 2


@pytest.mark.parametrize("name", LAGEN)
def test_die_tafel_steht_wo_sie_nicht_stoert(browser, name):  # noqa: F811
    l = Lage(browser, name, ruhig=True)
    try:
        assert l.zeichne().startswith("OK")
        l.t.warte(300)
        (r, schirm), a = l.tafel(), l.w.view
        assert schirm == (0, 0) and not [z for z in l.zeilen if z[0] == "fehler"] and not l.t.fehler
        wie, ms = next((z[1]["wie"], z[1]["ms"]) for z in l.zeilen if z[0] == "tafel_ort")
        stoert = l.w._screen_weight(a).disturbs([*a.to_image(*r[:2]), *a.to_image(*r[2:])])
        brett = l.t.sieh()["brett"]
        assert all(abs(v - w) < 6 for v, w in zip(brett, r)), (brett, r)  # und dort sieht man sie auch
        if l.soll == "frei":
            assert stoert <= tw.FREE and wie in ("frei", "kleiner"), (r, stoert)
        elif l.soll == "daneben":
            assert not trifft(r, l.ruf["bei"]) and stoert < 0.1 and l.w._screen_weight(a).disturbs([*a.to_image(*r[:2]), *a.to_image(*r[2:])], True) < 0.01, (r, stoert)  # kein Wort der Seite oder Folie verdeckt
        elif l.soll == "rand":
            assert (r[0] > 1300 or r[2] < 620) and stoert < 0.45, (r, stoert)
        elif l.soll == "hinten":
            assert r[0] >= 950
        else:
            assert abs((r[0] + r[2]) / 2 - l.width / 2) < 4 and wie == "frei"
        assert ms < 400
        fig, klein = l.figure()  # auch sie sitzt auf keinem Text, und nicht auf der Tafel
        assert not trifft(fig, brett) and l.text_unter(fig) < 0.12, (fig, klein, l.text_unter(fig))
        assert fig[0] >= 0 and fig[1] >= 0 and fig[2] <= l.width and fig[3] <= l.height
    finally:
        l.t.zu()


def test_schreibt_er_darunter_gleitet_sie_sichtbar_zur_seite(browser):  # noqa: F811
    l = Lage(browser, "volles Browserfenster")
    try:
        l.zeichne(sinn="haupt", bei=None)
        l.t.warte(300)
        (r, _), w, tasten = l.tafel(), l.w, [0]
        x, y = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        w.hands.world, w.hands.writing_spot = N(inputs=lambda: N(keys=tasten[0])), lambda: (x, y, x + 2, y + 20)
        gewichen = []
        for n in range(6):
            w._looked_at = -1e9
            gewichen.append(w.board_in_the_way())
            if (f := w.__dict__.get("_writing_thread")) is not None:
                f.join(2)
            tasten[0] = 4
        assert gewichen.count(True) == 1
        orte = []
        for _ in range(12):
            orte.append(l.t.sieh()["brett"][0])
            l.t.warte(40)
        l.t.warte(900)
        neu, ziel = l.t.sieh()["brett"], l.tafel()[0]
        assert not trifft(neu, (x - 60, y, x + 60, y + 20)) and all(abs(v - q) < 6 for v, q in zip(neu, ziel))
        assert len({round(o) for o in orte}) > 2  # sie gleitet, statt zu springen
        assert not l.t.fehler
    finally:
        l.t.zu()


def test_die_figur_bleibt_wo_sie_ist_wenn_sich_darunter_etwas_aendert_und_wird_danach_wieder_gross(browser):  # noqa: F811
    l = Lage(browser, "zwei Fenster nebeneinander", ruhig=True)
    try:
        l.t.send({"art": "zustand", "zustand": "thinking"})
        l.zeichne()
        l.t.warte(300)
        fig, _ = l.figure()
        karte = next(p for p in reversed(l.t.post) if p["art"] == "inhalt")
        assert len(karte["voll"]) % karte["spalten"] == 0 and set(karte["voll"]) <= set("0123456789")
        l.t.send({**karte, "voll": "9" * len(karte["voll"])})  # überall Text: Deswegen fliegt sie nicht
        l.t.warte(300)
        assert l.figure()[0] == fig
        l.w._w_zeichne([{"form": "kasten", "text": "Und noch etwas", "name": "k"}], dauer_s=3000)  # auf dieselbe Tafel: Sie steht ja schon daneben
        l.t.fertig()
        l.t.warte(300)
        assert max(abs(a - b) for a, b in zip(l.figure()[0], fig)) < 60 or l.tafel()[0] != fig
        l.t.send({"art": "zustand", "zustand": "idle"})
        l.t.warte(4200)
        assert not l.figure()[1]  # daheim ist sie wieder so gross wie immer
    finally:
        l.t.zu()


def test_ist_nirgends_platz_macht_sie_sich_klein_und_sitzt_wo_am_wenigsten_steht(browser):  # noqa: F811
    l = Lage(browser, "leerer Desktop", ruhig=True)
    try:
        l.t.send({"art": "zustand", "zustand": "thinking"})
        l.zeichne()
        karte = next(p for p in reversed(l.t.post) if p["art"] == "inhalt")
        n = karte["spalten"]
        zeilen = len(karte["voll"]) // n
        l.t.send({**karte, "voll": "".join("0" if i > n - 5 and j < 6 else "9" for j in range(zeilen) for i in range(n))})
        l.t.send({"art": "wischen", "nur": "alle"})
        l.t.send({"art": "marken", "setze": [{**marke(x=900, y=500), "lupe": None}], "weg": [], "leise": [], "dauer_ms": 60000})
        l.t.warte(600)
        fig, klein = l.figure()
        assert klein and not trifft(fig, (900, 480, 1020, 516))
    finally:
        l.t.zu()


@pytest.mark.parametrize("name", ["volles Browserfenster", "zwei Fenster nebeneinander", "Folien"])
def test_neben_lupe_und_pfeil_sitzt_sie_auf_keinem_text(browser, name):  # noqa: F811
    l = Lage(browser, name, ruhig=True)
    try:
        l.t.send({"art": "zustand", "zustand": "thinking"})
        m = marke(x=400, y=300)
        with l.w._corner_screen(l.w._mapping):
            l.w.tell_content()
        l.t.send({"art": "marken", "setze": [m], "weg": [], "leise": [], "dauer_ms": 60000})
        l.t.bis("document.querySelector('.lupe.da') !== null")
        l.t.warte(300)
        fig, klein = l.figure()
        assert not trifft(fig, m["lupe"]["ort"]) and not trifft(fig, (400, 296, 520, 312))
        assert l.text_unter(fig) < 0.12 and klein == (name == "zwei Fenster nebeneinander"), (fig, klein, l.text_unter(fig))  # dort passt sie nur klein in die Lücke
        assert not l.t.fehler
    finally:
        l.t.zu()
