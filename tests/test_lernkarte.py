"""Wo Lernkarte und Schild eines Reflexes stehen, wenn neben dem Spiel kein Platz ist (reflex_card.py): auf dem anderen Bildschirm oder in der ruhigsten Ecke, und dort, wohin er sie zog. Was die Seite
daraus macht: test_lernkarte_seite.py."""
import json
import threading
import time
from types import SimpleNamespace as N

import numpy as np
import pytest

from morph.overlay import stage
from morph.common import configuration
from morph.reflex import reflex_card, reflex_signs

HIER, DORT = (0, 0, 1920, 1080), (1920, 0, 1920, 1080)
VOLL = [0, 0, 1920, 1040]


class Buehne:
    card_is_open, screen = False, None

    @property
    def card_screen(self): return self.screen  # like the real one, as long as cards have no window of their own

    def __init__(self, laedt=0, weiss=()):
        self.weiss = list(weiss)
        self.post, self.tot, self.laedt, self.pid, self.process = [], False, laedt, {4711}, object()
        self.on_pid = lambda pid: None

    def send(self, b): self.post.append(b)
    def already_known(self): return self.weiss
    def is_alive(self): return not self.tot

    def is_missing(self):
        self.laedt -= 1
        return self.laedt >= 0

    def end(self): self.tot = True


def bild(b=1920, h=1040): return np.full((h, b, 3), 90, np.uint8)


@pytest.fixture
def h(tmp_path, monkeypatch):
    monkeypatch.setattr(reflex_card, "data_folder", lambda: tmp_path)
    zeilen, neue = [], []
    d = N(stage=Buehne(weiss=[{"art": "tafel", "ton": "hell"}, {"art": "schirm", "links": 0}, {"art": "platz", "wo": [.9, .8]}, {"art": "zettel"}]), log=N(write=lambda art, **f: zeilen.append((art, f))), curtain=N(is_on=False), controls=N(take=lambda k: d.clicks.append(k)), clicks=[], eyes=N(watch=lambda k: bild()),
          tools=N(_all_screens=lambda: [HIER, DORT], _monitors=lambda alle: [{"bereich": (l, o, l + b, o + t)} for l, o, b, t in alle], _other_screen=lambda m, jetzt: d.listens_freely, was_sent_away=lambda: False), listens_freely=1)

    def baue():
        neue.append(Buehne(laedt=3))
        return neue[-1]
    k = reflex_card.ReflexCard(d, baue, sleep=lambda s: None)
    h = N(k=k, d=d, zeilen=zeilen, neue=neue, path=tmp_path)

    def eng():
        k.reported("hier", {"eng": True})
        ende = time.monotonic() + 5
        while time.monotonic() < ende and (k._is_searching or any(t.name == "reflexkarte" for t in threading.enumerate())):
            time.sleep(0.005)
    h.eng = eng
    return h


def uebt(nr=1, **mehr): return {"art": "reflex", "was": "uebt", "nr": nr, "meidet": VOLL, "titel": "Agar", **mehr}
def reflexe(b): return [p["was"] for p in b.post if p["art"] == "reflex"]


def test_ist_es_zu_eng_kommt_die_karte_auf_den_anderen_bildschirm_und_danach_ist_alles_wie_vorher(h):
    h.k.send(uebt())
    h.k.send({"art": "reflex", "was": "stand", "haende": 3})
    assert not h.neue  # solange daneben Platz ist, läuft keine zweite Bühne
    h.eng()
    [n] = h.neue
    assert h.k.is_over_there and reflexe(h.d.stage) == ["uebt", "stand", "ecke", "drueben"]  # bis sie geladen ist, steht die Zeile
    arten = [p["art"] for p in n.post]
    assert arten[:2] == ["tafel", "platz"] and "zettel" not in arten and [p for p in n.post if p["art"] == "schirm"] == [{"art": "schirm", "links": 1920, "oben": 0, "breite": 1920, "hoehe": 1080}]
    dort = [p for p in n.post if p["art"] == "reflex"]
    assert [p["was"] for p in dort] == ["uebt", "stand"] and dort[0]["meidet"] is None and dort[0]["ohneFlug"] is True  # mittendrin dazu: Sie weiss, wie es steht
    h.k.send({"art": "reflex", "was": "hand", "x": 1, "y": 2})
    h.k.send({"art": "reflex", "was": "versuch", "nr": 1})
    h.k.send(uebt(2))
    assert reflexe(n)[2:] == ["versuch", "uebt"] and reflexe(h.d.stage)[-3:] == ["hand", "versuch", "uebt"]  # Stern und Striche nur beim Spiel
    n.on_click({"was": "halt"})
    assert h.d.clicks == [{"was": "halt"}] and h.k.pids == {4711}
    h.k.send({"art": "reflex", "was": "weg"})
    assert not h.k.is_over_there and reflexe(h.d.stage)[-2:] == ["drueben", "weg"] and h.d.stage.post[-2]["an"] is False and n.post[-1] == {"art": "schlaf", "an": True}
    h.k.send(uebt())
    h.eng()
    assert len(h.neue) == 1 and h.k.is_over_there and reflexe(h.d.stage)[-2:] == ["uebt", "drueben"]  # beim nächsten Mal ist sie noch da und kommt sofort
    assert not [z for z in h.zeilen if z[0] == "fehler"]


@pytest.mark.parametrize("warum, stellt", [("dort stört er", lambda d: setattr(d, "listens_freely", None)), ("nur ein Bildschirm", lambda d: setattr(d.tools, "_all_screens", lambda: [HIER])), ("Videomodus", lambda d: setattr(d.curtain, "is_on", True))])
def test_sonst_die_ruhigste_ecke(h, warum, stellt):
    stellt(h.d)
    zaehler = iter(range(99))

    def schau(k):
        b, i = bild(), next(zaehler)
        b[:200] = 40 + 60 * (i % 2)  # oben bewegt es sich überall
        b[840:, 1300:] = 40 + 60 * (i % 2)
        return b
    h.d.eyes.watch = schau
    h.k.send(uebt())
    h.eng()
    assert not h.neue and [p for p in h.d.stage.post if p.get("was") == "ecke"] == [{"art": "reflex", "was": "ecke", "ecke": "lu"}]
    n = next(zaehler)
    h.eng()  # nächste Runde, dasselbe Feld: Er schaut nicht nochmals
    assert next(zaehler) == n + 1


def test_die_ruhigste_ecke():
    def bilder(*bewegt):
        aus = []
        for i in range(3):
            b = bild(1200, 800)
            for o, u, l, r in bewegt:
                b[o:u, l:r] = 30 + 70 * i
            aus.append(b)
        return aus
    unten, oben, links, rechts = (640, 800), (0, 160), (0, 500), (700, 1200)
    assert reflex_card.calmest_corner(bilder()) == "lu"
    assert reflex_card.calmest_corner(bilder((*unten, *links))) == "ru"
    assert reflex_card.calmest_corner(bilder((*unten, *links), (*unten, *rechts))) == "lo"
    assert reflex_card.calmest_corner(bilder((*unten, 0, 1200), (*oben, *links))) == "ro"
    ruhig = bilder()
    for b in ruhig:
        b[640:, 0:500:7] = 250  # dort steht etwas, es bewegt sich aber nichts: lieber eine leere Ecke
    assert reflex_card.calmest_corner(ruhig) == "ru" and reflex_card.calmest_corner([bild(20, 12)]) == "lu"


def test_kommt_die_zweite_buehne_nicht_bleibt_die_zeile_und_es_steht_im_protokoll(h, monkeypatch):
    monkeypatch.setattr(reflex_card, "LOADING_S", 0.05)
    h.k._build = lambda: Buehne(laedt=10**9)
    h.k.send(uebt())
    h.eng()
    assert not h.k.is_over_there and reflexe(h.d.stage) == ["uebt", "ecke"] and ("reflex_zeichen", {"was": "uebt", "fehlt": ["Karte"], "grund": "zweite Bühne kam nicht"}) in h.zeilen


def test_ist_der_reflex_fertig_bevor_sie_geladen_ist_bleibt_sie_dunkel(h):
    class Spaet(Buehne):
        def is_missing(self):
            h.k.send({"art": "reflex", "was": "weg"})
            return False
    h.k._build = Spaet
    h.k.send(uebt())
    h.eng()
    assert not h.k.is_over_there and "drueben" not in reflexe(h.d.stage) and {"art": "schlaf", "an": False} not in h.k.second.post


def test_nach_einem_lauf_bleibt_das_schild_kurz_und_spaeter_geht_die_zweite_buehne(h, monkeypatch):
    h.k.send({"art": "reflex", "was": "laeuft", "meidet": VOLL})
    h.eng()
    n = h.k.second
    h.k.send({"art": "reflex", "was": "ende"})
    h.k.check()
    assert h.k.is_over_there and reflexe(n)[-1] == "ende"
    monkeypatch.setattr(reflex_card.time, "monotonic", lambda t=time.monotonic() + 3: t)
    h.k.check()
    assert not h.k.is_over_there and h.k.second is n
    h.k.send({"art": "reflex", "was": "weg"})
    monkeypatch.setattr(reflex_card.time, "monotonic", lambda t=time.monotonic() + 500: t)
    h.k.check()
    assert h.k.second is None and h.k.pids == set()


def test_wohin_er_sie_zog_gilt_je_bildschirm_und_nach_einem_neustart(h):
    h.k.reported("hier", {"wo": [.2, .9], "schmal": True})
    h.k.reported("drueben", {"wo": [.5, .5], "schmal": False})
    assert {"art": "reflexplatz", "wo": [.2, .9], "schmal": True} in h.d.stage.post
    for unsinn in ({"wo": [2, 1]}, {"wo": "x"}, {"wo": [True, .1]}, {}, {"eng": "ja"}):
        h.k.reported("hier", unsinn)
    assert json.loads((h.path / reflex_card.PLACE_FILE).read_text()) == {"hier": {"wo": [.2, .9], "schmal": True}, "drueben": {"wo": [.5, .5], "schmal": False}}
    neu = reflex_card.ReflexCard(h.d, h.k._build, sleep=lambda s: None)
    h.d.stage.post.clear()
    neu.start()
    assert h.d.stage.post == [{"art": "reflexplatz", "wo": [.2, .9], "schmal": True}]
    neu.send(uebt())
    neu.reported("hier", {"eng": True})
    ende = time.monotonic() + 5
    while neu._is_searching and time.monotonic() < ende:
        time.sleep(0.005)
    assert {"art": "reflexplatz", "wo": [.5, .5], "schmal": False} in neu.second.post
    (h.path / reflex_card.PLACE_FILE).write_text("{kaputt")
    assert reflex_card.ReflexCard(h.d).places == {}


def test_worauf_er_hinuebt_steht_da_nur_wenn_es_jemand_sagt():
    post = []
    z = reflex_signs.ReflexSigns(N(tools=N(signs_at=lambda k: None, signs_over=lambda s: None), log=N(write=lambda *a, **k: post.append(("fehler", k)) if a[0] == "fehler" else None), stage=N(send=post.append), reflexes=None))
    z.send(uebt(darauf="  grösser\nwerden ", form="punkte", worte={}))
    z.send(uebt(form="punkte", worte={}))
    assert post[0]["ziel_zeile"] == "Ziel: grösser werden" and "ziel_zeile" not in post[1] and post[1]["worte"]["stopp"] == "Stopp" and "{wert}" in post[1]["worte"]["bisher"]


def test_die_buehne_reicht_weiter_was_die_seite_meldet():
    aus = []
    b = stage.Stage(False)
    b.on_reflex_card = aus.append
    b.process = N(stdout=['{"art": "reflexkarte", "eng": true}\n', '{"art": "reflexkarte", kaputt\n', '{"art": "reflexkarte", "wo": [0.1, 0.2], "schmal": false}\n'], wait=lambda s: 0, poll=lambda: None)
    b._closing = True
    b._read_lines(b.process)
    assert [d.get("eng") or d.get("wo") for d in aus] == [True, [.1, .2]]
    b.send({"art": "reflexplatz", "wo": [.1, .2], "schmal": False})
    assert {"art": "reflexplatz", "wo": [.1, .2], "schmal": False} in b.already_known() and configuration  # auch eine neu gestartete weiss es


def test_was_die_figur_zeigt_geht_dorthin_wo_sie_steht():
    """Stand die Figur bei der Karte auf dem anderen Bildschirm, dachte und redete trotzdem die erste: zwei Figuren zugleich."""
    from morph.overlay.stage import Stage
    b, dort = Stage(False), []
    b.send({"art": "zustand", "zustand": "listening"})
    b.on_figure = dort.append
    for q in ({"art": "zustand", "zustand": "thinking"}, {"art": "sage", "text": "Ich schaue."}, {"art": "marken", "setze": []}, {"art": "reflex", "was": "hand"}):
        b.send(q)
    assert [q["art"] for q in dort] == ["zustand", "sage"]
