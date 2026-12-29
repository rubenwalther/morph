"""Vor dem Üben probiert er aus, was die Tasten hier tun (reflexerkunden)."""
import numpy as np
import pytest

import spielwelt as sw
from morph.reflex import reflexes as R
from morph.safety.gatekeeper import Target
from test_reflex_ueben import GANZ, Figur, baue as _baue, ueb


def baue(welt):
    r, *rest = _baue(welt)
    r.explores = True
    return r, *rest


class Teilt(Figur):
    """Eine Figur, die auf w, a, s, d geht und sich auf der Leertaste in zwei halb so grosse teilt; bald sind sie wieder eins. Drei Punkte ziehen von selbst umher, und der Punktestand zählt von selbst."""
    bis = -1.0

    def key(self, kombi):
        if kombi == "space":
            self.bis = self.clock() + 0.8

    def bild(self):
        self.weiter()
        b = np.full((700, 1000, 3), 230, np.uint8)
        t, (x, y) = self.clock(), (int(v) for v in self.place)
        for i in range(3):
            px, py = int(500 + 200 * np.sin(t + 2 * i)), int(150 + 120 * i + 30 * np.cos(t + i))
            b[py - 9:py + 9, px - 9:px + 9] = (40, 160, 60)
        g, orte = (18, [(x - 60, y), (x + 60, y), (x, y - 60)]) if t < self.bis else (36, [(x, y)])
        for px, py in orte:
            b[max(py - g, 0):py + g, max(px - g, 0):px + g] = (30, 90, 200)
        b[660:690, 20:20 + 5 * (int(t * 20) % 40)] = 90
        return b


STEUERT = 'while True:\n    f = flecken("feld", (30, 90, 200))\n    if f:\n        tasten(["{0}"] if f[0][0] < 500 else ["{1}"])\n    punkte(int(zeit()))\n    warte_neu("feld", 0.1)'


def test_er_findet_die_faehigkeit_auf_der_leertaste_und_welche_tasten_lenken():
    w = Teilt()
    r, wz, _ = baue(w)
    text = ueb(wz, STEUERT.format("right", "left"), GANZ, gut="weiter zu kommen", hoechstens_s=4)
    assert "Ich probiere kurz aus, was die Tasten hier tun." in r.gehoert and "Zuerst probierte er kurz aus" in text
    wirkt = {x.split(":")[0]: x for x in r.practising["entwurf"]["erkundet"]}
    assert "space" in wirkt and len({"w", "a", "s", "d"} & set(wirkt)) >= 2 and not {"q", "f", "x", "maus links im Feld", "klick in die Mitte"} & {n for n, x in wirkt.items() if "nur einmal gesehen" not in x}, wirkt
    assert "2 mehr von der Farbe (30, 90, 200), das Grösste in der Farbe (30, 90, 200) wird kleiner (" in wirkt["space"] and all(wohin in wirkt[t] for t, wohin in (("a", "nach links"), ("d", "nach rechts"), ("w", "nach oben"), ("s", "nach unten")) if t in wirkt)  # auf einem überlasteten Rechner reicht die Zeit nicht für alle
    assert not [t for t in ("left", "right") if " zieht " in wirkt.get(t, "")] and not w.held_keys  # damit wollte Claude lenken: Es stimmt nicht, und er sagt es
    n = len(w.done)
    text = ueb(wz, STEUERT.format("d", "a"), GANZ, hoechstens_s=4)
    assert "Zuerst probierte" not in text and "Ausprobiert hat er: " in text and {k for a, k, _ in w.done[n:]} <= {"d", "a"}
    r.finish()
    assert r._read_entry(r.all_reflexes["ziele"])["erkundet"] == r.all_reflexes["ziele"]["erkundet"] == list(wirkt.values())


def test_nur_vor_dem_ersten_mal_nur_wo_man_steuert_und_hoechstens_ein_paar_sekunden():
    w = Teilt()
    r, wz, _ = baue(w)
    ab = w.clock()
    ueb(wz, STEUERT.format("d", "a"), GANZ, gut="weiter zu kommen", hoechstens_s=2)
    assert w.clock() - ab < 20
    w = Teilt()
    r, wz, _ = baue(w)
    assert "probierte" not in ueb(wz, 'while True:\n    f = flecken("feld")\n    if f:\n        klick(f[0])\n    warte(0.2)', GANZ, hoechstens_s=2) and not [g for g in w.done if g[0] == "runter"]


def test_in_ein_textfeld_tippt_er_dabei_nichts():
    w = Teilt()
    w.fokus_ = Target(w.prozess_, w.titel_, "Name", "edit")
    r, wz, _ = baue(w)
    u = r.begin("ziele", GANZ, STEUERT.format("d", "a"), wz.tools.view)
    text, v = r.explore(u, STEUERT.format("d", "a"))
    assert "steht in einem Textfeld" in text and v.ending == "fertig" and not [g for g in w.done if g[0] == "runter"]


def test_stopp_und_ein_gesperrter_ort_halten_auch_das_ausprobieren_an():
    from morph.tools.errors import Stopped
    w = Teilt()
    r, wz, _ = baue(w)
    wz.tools.stop.is_set = lambda: len([g for g in w.done if g[0] == "runter"]) >= 3
    with pytest.raises(Stopped):
        ueb(wz, STEUERT.format("d", "a"), GANZ, hoechstens_s=4)
    assert len([g for g in w.done if g[0] == "runter"]) == 3 and not w.held_keys


class Rollt(Teilt):
    """Kein Spiel hört auf die Leertaste: Der Browser rollt die Seite."""
    weg = 0

    def key(self, kombi): self.weg += 200 if kombi == "space" else 0

    def bild(self):
        b = super().bild()
        rand = np.random.default_rng(3).integers(0, 255, (1400, 1000, 1), np.uint8).repeat(3, axis=2)[self.weg:self.weg + 700]
        b[:200], b[600:] = rand[:200], rand[600:]
        return b


def test_rollt_eine_taste_die_ganze_seite_hoert_er_auf_und_sagt_es():
    w = Rollt()
    r, wz, _ = baue(w)
    text = ueb(wz, STEUERT.format("d", "a"), [{**GANZ[0], "y": 260, "y2": 640}], hoechstens_s=3)
    assert "space: rollt oder ändert die ganze Seite" in text and [k for a, k, _ in w.done if a == "runter"].count("space") == 1


def test_die_tasten_sind_harmlos():
    from morph.reflex import reflex_exploring as E
    assert not {"enter", "tab", "esc", "delete", "backspace"} & set(E.INPUTS) and not [t for t in E.INPUTS if "+" in t or t.startswith("f") and t != "f"]
