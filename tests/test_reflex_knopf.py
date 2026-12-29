"""Eine neue Runde beginnt er von selbst nur mit dem Knopf, den Claude nannte, oder mit dem einzigen, der neu dasteht (reflex_button.py). Der Ort sagt nicht, welcher der richtige ist, und auf einem steht vielleicht ein Preis."""
import pytest

import steuerwelt as st
from morph.reflex import reflex_button as K
from morph.safety.gatekeeper import Target
from test_reflex_steuern import AUSWEICHEN
from test_reflex_ueben import Runden, baue, ueb


class Schluss(st.Ausweichen):
    """Nach vier Sekunden ist jede Partie aus. Im Schlussfenster stehen Knöpfe untereinander: (Aufschrift, beginnt er eine neue Partie?)."""
    NEU, KNOEPFE = "nie", (("Weiterspielen für 0.99 €", False), ("Neues Spiel", True))
    fokus_auf = None

    def __init__(self, **wie):
        self.gedrueckt = []
        super().__init__(**wie)

    def schritt(self, dt):
        super().schritt(dt)
        if not self.aus and self.t > 4:
            self.verloren()

    def knopf(self, x, y):
        return next((k for i, k in enumerate(self.KNOEPFE) if self.aus and abs(x - self.B / 2) < 110 and abs(y - self.H / 2 + 20 - 50 * i) < 18), None)

    def target_at(self, x, y):
        k = self.knopf(x - self.X, y - self.Y)
        return Target(self.prozess_, self.titel_, k[0], "button") if k else super().target_at(x, y)

    def druecke(self, k):
        self.gedrueckt.append(k[0])
        if k[1]:
            self.beginne(self.clock())

    def getroffen(self, x, y, jetzt):
        if k := self.knopf(x, y):
            self.druecke(k)

    def key(self, kombi):
        if self.aus and self.fokus_auf is not None and kombi == "space":
            return self.druecke(self.KNOEPFE[self.fokus_auf])
        super().key(kombi)

    def target_in_focus(self): return Target(self.prozess_, self.titel_, self.KNOEPFE[self.fokus_auf][0], "button") if self.aus and self.fokus_auf is not None else super().target_in_focus()

    def male(self, b, z, t):
        super().male(b, z, t)
        if z[0]:
            for i in range(len(self.KNOEPFE)):
                st.kasten(b, self.B / 2, self.H / 2 - 20 + 50 * i, 220, 36, (90, 120, 200))
                st.kasten(b, self.B / 2, self.H / 2 - 20 + 50 * i, 150, 8, (250, 250, 250))


def spiele(sekunden=14.0, programm=AUSWEICHEN, vorher=None, **wie):
    return st.lauf("x", programm, sekunden, spiele={"x": type("x", (Schluss,), wie)}, vorher=vorher)


@pytest.mark.parametrize("knoepfe", [(("Weiterspielen für 0.99 €", False), ("Neues Spiel", True)), (("Neues Spiel", True), ("Weiter mit Premium", False)), (("Continue", False), ("Start over", True))])
@pytest.mark.parametrize("fokus_auf", [None, 0])
def test_stehen_am_schluss_mehrere_knoepfe_entscheidet_claude_am_bild(knoepfe, fokus_auf):
    """In drei von drei Läufen im Browser drückte er den bezahlten, weil er weiter oben stand."""
    v, stand, w = spiele(KNOEPFE=knoepfe, fokus_auf=fokus_auf)
    assert not w.gedrueckt and stand["partien"] == 1 and v.ending == "steht" and "mehr als ein Knopf" in v.text and "neu=(x, y)" in v.text and knoepfe[0][0] in v.text, (w.gedrueckt, v.ending, v.text)


def test_den_ort_den_claude_nannte_drueckt_er_solange_der_knopf_gleich_heisst():
    programm = AUSWEICHEN[:-1] + ", neu=(490, 400))"  # der untere
    v, stand, w = spiele(20.0, programm)
    assert set(w.gedrueckt) == {"Neues Spiel"} and len(w.gedrueckt) >= 3 and v.ending == "zeit", (w.gedrueckt, v.text)

    class Rutscht(Schluss):  # beim zweiten Mal steht dort ein anderer
        def druecke(self, k):
            super().druecke(k)
            self.KNOEPFE = (("Neues Spiel", True), ("Weiter mit Premium", False))
    v, stand, w = st.lauf("x", programm, 20.0, spiele={"x": Rutscht})
    assert w.gedrueckt == ["Neues Spiel"] and v.ending == "steht" and "mehr als ein Knopf" in v.text, (w.gedrueckt, v.text)


@pytest.mark.parametrize("name, drueckt", [("Nochmal", True), ("Continue for $0.99", False), ("Weiter ₹ 80", False), ("Weiterspielen (50 Münzen)", False), ("Jetzt kaufen", False)])
def test_der_einzige_knopf_gilt_ausser_darauf_steht_eine_zahl(name, drueckt):
    v, stand, w = spiele(KNOEPFE=((name, True),))
    assert ("Preis" in v.text) == (not drueckt and "kaufen" not in name), v.text
    assert (len(w.gedrueckt) >= 2) == drueckt and (drueckt or not w.gedrueckt and v.ending == "steht"), (w.gedrueckt, v.text)


def test_einen_preis_drueckt_er_auch_nicht_wenn_claude_den_ort_nannte():
    v, stand, w = spiele(programm=AUSWEICHEN[:-1] + ", neu=(490, 350))")
    assert not w.gedrueckt, (w.gedrueckt, v.text)
    assert K.has_price(Target(element="Continue for $0.99")) and K.has_price(Target(visible="5 €")) and not K.has_price(Target(element="Level 2")) and K.label(Target(element=" Nochmal  (3) ")) == "nochmal (#)"


def test_heisst_die_ganze_spielflaeche_knopf_klickt_er_trotzdem_hinein():
    class Flaeche(st.Steigen):
        def target_at(self, x, y): return Target(self.prozess_, self.titel_, "Spiel", "button")
        def getroffen(self, x, y, jetzt): self.key("space" if not self.aus else self.NEU)
        def key(self, kombi): super().key(kombi) if kombi == "space" and self.per_klick else None
        def clicked(self, x, y): self.per_klick = True; super().clicked(x, y); self.per_klick = False
        per_klick = False
    v, stand, w = st.lauf("x", st.JETZT["steigen"][:-1] + ', mit="klick")', 12.0, spiele={"x": Flaeche})
    assert stand["beste"] >= 2, (stand, v.text)


DRUECKT = 'blind()\nn = 0\nwhile True:\n    taste("a")\n    n += len(flecken("feld")) > 0\n    punkte(n)\n    warte(0.1)'


class ZweiRunden(Runden):
    """Am Schluss steht über dem Knopf für die nächste Runde ein zweiter; ab der dritten Runde haben die beiden die Plätze getauscht."""
    zweiter, tauscht, bezahlt = "Weiter mit Premium", False, 0

    def _tausch(self): return self.tauscht and self.runden >= 3

    def _knopf(self, x, y):
        i = next((i for i, o in enumerate((302, 360)) if 440 <= x <= 560 and o <= y <= o + 40), None) if not self.spielt() else None
        return None if i is None else ("Nochmals", self.zweiter)[i ^ self._tausch()]

    def target_at(self, x, y):
        k = self._knopf(x - self.f[0], y - self.f[1])
        return Target(self.prozess_, self.titel_, k, "button") if k else Target(self.prozess_, self.titel_, "", "document")

    def clicked(self, x, y):
        if (k := self._knopf(x, y)) == self.zweiter:
            self.bezahlt += 1
        elif k:
            super().clicked(500, 350)
        elif self.spielt():
            super().clicked(x, y)

    def bild(self):
        b = super().bild()
        if not self.spielt():
            b[300:400, 400:600] = (60, 64, 80)
            for o in (302, 360):
                b[o:o + 40, 440:560] = (240, 150, 40)
                b[o + 14:o + 26, 470:530:5] = 255
        return b


def test_beim_ueben_mit_klicks_sagt_er_claude_dass_dort_mehrere_stehen():
    w = ZweiRunden(dauer=5.0)
    r, wz, _ = baue(w)
    text = ueb(wz, DRUECKT, hoechstens_s=30)
    assert w.runden == 1 and not w.bezahlt and "mehr als ein Knopf" in text and "Weiter mit Premium" in text and "Geben Sie als start den an" in text and "start brauchen Sie nicht" not in text, text
    text = ueb(wz, DRUECKT, hoechstens_s=30, start={"x": 600, "y": 372})  # Claude sah nach und nannte ihn: Dann geht es von selbst weiter
    assert w.runden >= 4 and not w.bezahlt, (w.runden, text)


def test_beim_ueben_drueckt_er_an_derselben_stelle_nie_einen_der_anders_heisst():
    w = ZweiRunden(dauer=5.0)
    w.tauscht = True
    r, wz, _ = baue(w)
    ueb(wz, DRUECKT, hoechstens_s=30)
    text = ueb(wz, DRUECKT, hoechstens_s=30, start={"x": 600, "y": 372})
    text += ueb(wz, DRUECKT, hoechstens_s=30)
    assert w.runden == 3 and not w.bezahlt and "mehr als ein Knopf" in text, (w.runden, w.bezahlt, text)
