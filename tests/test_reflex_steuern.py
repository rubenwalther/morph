"""Etwas steuern (reflex_steering.py), an eigenen kleinen Spielen: Welche Taste tut was, hin zu und weg von zugleich, tippen, um zu steigen, seitlich ausweichen, nach dem Verlieren weiter, und Stopp gilt sofort."""
import math

import pytest

import spielwelt as sw
import steuerwelt as st
from morph.reflex import reflexes as R
from morph.reflex import reflex_steering as S
from morph.safety.gatekeeper import Target
from morph.reflex.reflex_language import ProgramError, Program


class NurWASD(st.Sammeln):
    def hat(self, *namen): return any(n in self.held_keys for n in namen if n in "wasd")


class Schwung(st.Sammeln):
    """Eine Taste beschleunigt nur; losgelassen, gleitet sie weiter."""
    def neu(self):
        super().neu()
        self.vx = self.vy = 0.0

    def schritt(self, dt):
        self.vx = (self.vx + (self.hat("right") - self.hat("left")) * 700 * dt) * math.exp(-dt / 0.9)
        self.vy = (self.vy + (self.hat("down") - self.hat("up")) * 700 * dt) * math.exp(-dt / 0.9)
        self.x, self.y = self.x + self.vx * dt, self.y + self.vy * dt
        unten, self.held_keys = self.held_keys, set()
        try:
            super().schritt(dt)
        finally:
            self.held_keys = unten


class Treibt(Schwung):
    """WASD, Schwung und dazu eine stete Strömung nach oben. An einem solchen Spiel hielt er das Ausgleiten nach der ersten Probe für die Antwort der zweiten Taste und lenkte zwei Minuten mit Tasten, die nichts tun (25.12.2026)."""
    N = 2

    def hat(self, *namen): return any(n in self.held_keys for n in {"right": "d", "left": "a", "up": "w", "down": "s"}.get(namen[0], ""))

    def schritt(self, dt):
        self.vy -= 60 * dt
        super().schritt(dt)


class Schritte(st.Sammeln):
    """Jeder Tastendruck ein Schritt von 40 Pixeln; halten bringt nichts."""
    N = 2

    def schritt(self, dt):
        for k in self.getippt:
            self.x += 40 * ((k == "right") - (k == "left"))
            self.y += 40 * ((k == "down") - (k == "up"))
        self.getippt, unten, self.held_keys = [], self.held_keys, set()
        try:
            super().schritt(dt)
        finally:
            self.held_keys = unten


class Maus(st.Ausweichen):
    mx = 450.0

    def move(self, x, y):
        super().move(x, y)
        self.mx = x - self.X

    def hat(self, *namen): return False

    def schritt(self, dt):
        self.x = min(max(self.mx, 20), self.B - 20)
        super().schritt(dt)


class ZurMaus(st.Sammeln):
    """Die Figur gleitet der Maus nach, in beide Richtungen. Wie wirklich bringt auch ein Klick die Maus an seinen Ort."""
    N, mx, my = 3, 450.0, 300.0

    def move(self, x, y):
        super().move(x, y)
        self.mx, self.my = x - self.X, y - self.Y

    def click(self, x, y, art, *mehr):
        self.mx, self.my = x - self.X, y - self.Y
        return super().click(x, y, art, *mehr)

    def hat(self, *namen): return False

    def schritt(self, dt):
        dx, dy = self.mx - self.x, self.my - self.y
        w = math.hypot(dx, dy)
        if w > .5:
            v = min(7 * w, 520)
            self.x, self.y = self.x + dx / w * v * dt, self.y + dy / w * v * dt
        super().schritt(dt)


class Spuren(st.Ausweichen):
    """Je Tippen eine Spur von 90 Pixeln, und dauert_s lang gleitet sie hinüber. Aussen ist nach vier Spuren Schluss, obwohl das Feld noch weitergeht."""
    dauert_s, SPUR, RAND = 0.12, 90, 90

    def neu(self):
        super().neu()
        self.zu = self.x

    def hat(self, *namen): return False

    def schritt(self, dt):
        for k in self.getippt:
            self.zu = min(max(self.zu + self.SPUR * ((k == "right") - (k == "left")), self.RAND), self.B - self.RAND)
        self.getippt, d = [], self.zu - self.x
        self.x += math.copysign(min(abs(d), self.SPUR / self.dauert_s * dt), d) if d else 0
        super().schritt(dt)


class Verkehr(st.Spiel):
    """Fünf Spuren, helle Striche dazwischen, entgegenkommende Wagen in zwei Farben mit dunklem Fenster. Alles mit weichem Rand, wie ein Browser malt: Dort mischen sich die Farben."""
    ROT, GELB, STRICH, DUNKEL, HELL, GRUND, WEICH = (208, 69, 47), (231, 180, 22), (138, 143, 148), (28, 34, 38), (242, 242, 242), (51, 56, 61), 0.6
    NEU = "n"

    def place(self, i): return 170 + 140 * i
    def neu(self): self.s, self.x, self.wagen, self.t, self.naechster = 2, 450.0, [], 0.0, 0.5

    def schritt(self, dt):
        for k in self.getippt:
            self.s = min(max(self.s + (k == "d") - (k == "a"), 0), 4)
        self.getippt, self.t, d = [], self.t + dt, self.place(self.s) - self.x
        self.x += math.copysign(min(abs(d), 950 * dt), d)
        if self.t > self.naechster:
            self.naechster += 0.62
            self.wagen.append([self.place(self.w.randrange(5)), -40, self.w.randrange(2)])
        for g in self.wagen:
            g[1] += 260 * dt
            if abs(g[0] - self.x) < 38 and abs(g[1] - 520) < 54:
                return self.verloren()
        self.wagen = [g for g in self.wagen if g[1] < self.H + 60]

    def dinge(self):
        return (*(("eck", 240 + 140 * i, (k * 100 + self.t * 260) % 700 - 50, 4, 40, self.STRICH) for i in range(4) for k in range(7)),
                *(t for x, y, art in self.wagen for t in (("eck", x, y, 40, 56, (self.ROT, self.GELB)[art]), ("eck", x, y + 12, 30, 12, self.DUNKEL))), ("eck", self.x, 520, 36, 54, self.HELL), ("eck", self.x, 508, 28, 11, self.DUNKEL))

    def male(self, b, z, t):
        super().male(b, (z[0], z[1], ()), t)
        b[(b == (24, 26, 34)).all(axis=2)] = self.GRUND
        for _, x, y, br, h, farbe in z[2]:
            for rand, teil in ((1, self.WEICH), (0, 1.0)):
                o, u, l, r = max(int(y - h / 2) - rand, 0), min(int(y + h / 2) + rand, b.shape[0]), max(int(x - br / 2) - rand, 0), min(int(x + br / 2) + rand, b.shape[1])
                if o < u and l < r:
                    b[o:u, l:r] = b[o:u, l:r] * (1 - teil) + [teil * f for f in farbe]


class Wurm(st.Spiel):
    """Sie kriecht von selbst weiter, eine Taste ändert nur die Richtung, und auf der Stelle umkehren geht nicht. Am Rand ist Schluss."""
    def neu(self): self.x, self.y, self.r, self.beeren = 450.0, 300.0, (1, 0), [self._frei(), self._frei()]
    def _frei(self): return [self.w.uniform(60, self.B - 60), self.w.uniform(60, self.H - 60)]

    def schritt(self, dt):
        for k in self.getippt:
            r = S.HEADINGS[k] if k in ("left", "right", "up", "down") else self.r
            self.r = r if r != (-self.r[0], -self.r[1]) else self.r
        self.getippt = []
        self.x, self.y = self.x + self.r[0] * 170 * dt, self.y + self.r[1] * 170 * dt
        if not (14 < self.x < self.B - 14 and 14 < self.y < self.H - 14):
            return self.verloren()
        for i, b in enumerate(self.beeren):
            if math.hypot(b[0] - self.x, b[1] - self.y) < 26:
                self.beeren[i], self.punkte = self._frei(), self.punkte + 1

    def dinge(self): return (*(("rund", *b, 22, 22, st.ZIEL) for b in self.beeren), ("eck", self.x, self.y, 26, 26, st.FIGUR))


class Springen(st.Spiel):
    """Die Figur steht auf einem Boden, von rechts kommen Klötze; die Leertaste springt."""
    def neu(self): self.y, self.v, self.da, self.naechster, self.t = 500.0, 0.0, [], 0.8, 0.0

    def schritt(self, dt):
        self.t += dt
        if "space" in self.getippt and self.y >= 500:
            self.v = -700
        self.getippt = []
        self.v += 2000 * dt
        self.y = min(self.y + self.v * dt, 500.0)
        self.v = min(self.v, 0) if self.y >= 500 else self.v
        if self.t > self.naechster:
            self.naechster += self.w.uniform(0.9, 1.8)
            self.da.append([self.B + 20, self.w.uniform(30, 55), False])
        for k in self.da:
            k[0] -= 330 * dt
            if not k[2] and k[0] < 100:
                k[2], self.punkte = True, self.punkte + 1
            if abs(k[0] - 150) < 29 and self.y + 18 > 518 - k[1]:
                return self.verloren()
        self.da = [k for k in self.da if k[0] > -30]

    def dinge(self): return (*(("eck", k[0], 520 - k[1] / 2, 30, k[1], st.FELS) for k in self.da), ("eck", 150, self.y, 30, 36, st.FIGUR))


class Knopf(st.Ausweichen):
    """Nach vier Sekunden ist jede Partie aus. Eine neue beginnt nur der Knopf, den Windows dort nennt; daneben liegt einer, der sendet."""
    NEU, name = "nie", "Nochmal spielen"

    def auf_dem_knopf(self, x, y): return self.aus and abs(x - self.B / 2) < 60 and 15 < y - self.H / 2 < 55
    def target_at(self, x, y): return Target(self.prozess_, self.titel_, self.name, "button") if self.auf_dem_knopf(x - self.X, y - self.Y) else super().target_at(x, y)

    def getroffen(self, x, y, jetzt):
        if self.auf_dem_knopf(x, y):
            self.beginne(jetzt)

    def schritt(self, dt):
        super().schritt(dt)
        if not self.aus and self.t > 4:
            self.verloren()


SPIELE = {k.__name__: k for k in (NurWASD, Schwung, Treibt, Schritte, Maus, ZurMaus, Spuren, Wurm, Springen, Knopf)}
SAMMELN, AUSWEICHEN = st.JETZT["sammeln"], st.JETZT["ausweichen"]


def spiele(name, programm, sekunden, spiele=SPIELE, **mehr):
    lauf = {}
    bogen, stand, welt = st.lauf(name, programm, sekunden, spiele=spiele, vorher=lambda einer: lauf.update(l=einer), **mehr)
    return bogen, stand, welt, lauf["l"].steering


def test_vier_richtungen_einsammeln_und_ausweichen_in_einer_zeile():
    """Vorher, mit dem Muster aus tasten([...]), waren es 2 bis 5 in 30 s."""
    v, stand, w, s = spiele("sammeln", SAMMELN, 15.0, st.SPIELE)
    assert stand["beste"] >= 8 and v.ending == "zeit" and not w.held_keys, (stand, v.text)
    rechts, hoch = s.keys["right"], s.keys["up"]
    assert rechts.kind == "zieht" and 200 < rechts.x < 320 and abs(rechts.y) < 15 and -320 < hoch.y < -200 and s.keys["left"].x < -200
    assert "right nach rechts" in v.learned_about and v.steered > 10 and v.effective == v.hands and not v.is_unknown
    assert "Gesteuert, gemessen im Spiel" in v.diagnosis() and "Je Handgriff" not in v.diagnosis()


def test_tippen_um_zu_steigen_durch_die_luecken():
    v, stand, w, s = spiele("steigen", st.JETZT["steigen"], 15.0, st.SPIELE)
    assert stand["beste"] >= 4 and s.keys["space"].kind == "stoss" and -520 < s.keys["space"].y < -340 and 1200 < s.fall < 1800, (stand, s.data())
    assert "danach fällt sie" in v.learned_about


def test_nur_seitlich_ausweichen():
    v, stand, w, s = spiele("ausweichen", AUSWEICHEN, 15.0, st.SPIELE)
    assert stand["beste"] >= 20 and {"left", "right"} <= set(s.keys) and "up" not in s.keys, (stand, s.data())
    assert v.unit == "Sekunden" and v.points == pytest.approx(sum(p["s"] for p in v.games) / len(v.games), abs=0.1)  # nichts einzusammeln, kein Stand: Es zählt, wie lange er durchhält


def test_er_probiert_keine_taste_aus_waehrend_etwas_auf_ihn_faellt(monkeypatch):
    """Oben und unten tun hier nichts. Bis er das glaubt, versucht er es mitten im Spiel noch ein paar Mal, und blieb dafür unter einem Stein stehen."""
    class Gezielt(st.Ausweichen):
        def schritt(self, dt):  # jeder Stein fällt dorthin, wo die Figur gerade ist
            self.w.random = lambda: 1.0
            super().schritt(dt)
    kommt, holt = [], S.Steering._catch_up

    def merkt(self):
        w = self.lauf.ground
        kommt.append([round((w.H - 70 - y) / v, 2) for x, y, v in w.von_oben if abs(x - w.x) < 36 and y < w.H - 10 and (w.H - 70 - y) / v < 0.6])
        return holt(self)
    monkeypatch.setattr(S.Steering, "_catch_up", merkt)
    for saat in (1, 2, 3):
        v, stand, w = st.lauf("Gezielt", AUSWEICHEN, 6.0, spiele={"Gezielt": Gezielt}, saat=saat)
        assert stand["partien"] == 1 and not any(kommt), (saat, stand, kommt)


@pytest.mark.parametrize("name, programm, taste, art, mindestens", [
    ("NurWASD", SAMMELN, "d", "zieht", 8), ("Schwung", SAMMELN, "right", "zieht", 3), ("Schritte", SAMMELN, "right", "schritt", 4), ("Springen", AUSWEICHEN, "space", "stoss", 4)])
def test_er_findet_selbst_heraus_womit_man_lenkt(name, programm, taste, art, mindestens):
    v, stand, w, s = spiele(name, programm, 15.0)
    assert s.keys[taste].kind == art and stand["beste"] >= mindestens, (stand, s.data())
    if name == "Schwung":
        assert s.keys["right"].tau >= 0.25  # sie gleitet aus, das weiss er
    if name == "Springen":
        assert s.floor_y == pytest.approx(500, abs=4)


@pytest.mark.parametrize("saat", [1, 2, 3])
def test_ausgleiten_ist_keine_antwort_auf_die_naechste_taste(saat):
    v, stand, w, s = spiele("Treibt", SAMMELN, 18.0, saat=saat)
    assert set(s.keys) <= set("wasd") and s.keys and stand["summe"] >= 3, (stand, s.data())
    assert s.keys["d"].x > 150 and s.keys["d"].tau >= 0.25


def test_hoert_sie_auf_diese_tasten_doch_nicht_probiert_er_nochmals():
    """Er glaubt, die Pfeile lenken (von früher, oder falsch gelernt), und ringsum geht alles weiter."""
    falsch = {"tasten": [["right", "zieht", 300, 0, 0.5], ["left", "zieht", -300, 0, 0.5], ["up", "zieht", 0, -300, 0.5], ["down", "zieht", 0, 300, 0.5]], "verzug": 0.05}
    einer = {}
    v, stand, w = st.lauf("Treibt", SAMMELN, 25.0, spiele=SPIELE, vorher=lambda x: (setattr(x, "steering_data", falsch), einer.update(l=x)))
    assert set(einer["l"].steering.keys) <= set("wasd") and stand["summe"] >= 1, (stand, einer["l"].steering.data())


def test_ein_bildchen_in_der_farbe_der_ziele_haelt_ihn_nicht_fest():
    class Bildchen(st.Sammeln):
        N = 2

        def dinge(self): return (*super().dinge(), ("rund", 450, 300, 20, 20, st.ZIEL))  # nur Zierde, gleich neben dem Anfang
    v, stand, w, s = spiele("Bildchen", SAMMELN, 20.0, {"Bildchen": Bildchen})
    assert stand["beste"] >= 5, stand


def test_um_eine_wand_geht_er_herum():
    class Wand(st.Sammeln):
        N = 0

        def neu(self):
            super().neu()
            self.x, self.y, self.muenzen = 300.0, 320.0, [[600, 320]]

        def _frei(self): return [600 if self.x < 450 else 300, 320]

        def schritt(self, dt):
            super().schritt(dt)
            if abs(self.x - 450) < 24 and self.y > 90 and self.y < 550:
                self.verloren()

        def dinge(self): return (("eck", 450, 320, 24, 440, st.WAND), *super().dinge())
    v, stand, w, s = spiele("Wand", 'steuere("feld", ich=(40, 110, 240), hin=(250, 200, 30), weg=(60, 170, 80))', 20.0, {"Wand": Wand})
    assert stand["beste"] >= 3, (stand, v.text)


def test_ein_auge_in_der_farbe_der_hindernisse_ist_keines():
    """Die Maske des Tauchers war fast so dunkel wie die Seeigel: Er wich sich selbst aus und sammelte ein Drittel (das fünfte Prüfspiel, 25.12.2026)."""
    class Auge(st.Sammeln):
        def dinge(self): return (*super().dinge(), ("eck", self.x + 4, self.y - 2, 12, 10, st.FELS))
    v, stand, w, s = spiele("Auge", SAMMELN, 15.0, {"Auge": Auge})
    assert stand["beste"] >= 8, stand


class Ball(st.Spiel):
    """Ein Schläger, ein Ball, der abprallt. Am Anfang ist er nach gut einer Sekunde durch: Die Partie ist aus, ehe er begann (das sechste Prüfspiel, 25.12.2026)."""
    NEU = "space"

    def neu(self): self.x, self.b = self.B / 2, [self.B / 2 + self.w.uniform(-80, 80), 330, self.w.choice((-1, 1)) * self.w.uniform(150, 230), 250]

    def schritt(self, dt):
        self.x = min(max(self.x + (self.hat("right") - self.hat("left")) * 520 * dt, 60), self.B - 60)
        b = self.b
        b[0], b[1] = b[0] + b[2] * dt, b[1] + b[3] * dt
        if not 11 < b[0] < self.B - 11:
            b[0], b[2] = min(max(b[0], 11), self.B - 11), -b[2]
        if b[1] < 11:
            b[3] = abs(b[3])
        if b[3] > 0 and abs(b[1] - (self.H - 44)) < 10 and abs(b[0] - self.x) < 66:
            b[3], b[2], self.punkte = -min(b[3] * 1.03, 420), min(max(b[2] + (b[0] - self.x) * 3, -330), 330), self.punkte + 1
        if b[1] > self.H + 12:
            self.verloren()

    def dinge(self): return (("eck", self.x, self.H - 34, 120, 16, st.FIGUR), ("rund", self.b[0], self.b[1], 22, 22, st.FELS))


@pytest.mark.parametrize("mit", ["", ', mit=["left", "right"]'])
def test_war_die_partie_schon_aus_beginnt_er_eine_neue_und_was_er_halb_lernte_gilt_weiter(mit):
    def vorher(einer): einer.ground.sleep(3.0)  # so lange schrieb Claude
    v, stand, w = st.lauf("Ball", f'steuere("feld", ich=(40, 110, 240), hin=(220, 50, 50){mit})', 30.0, spiele={"Ball": Ball}, vorher=vorher)
    assert stand["beste"] >= 3 and v.ending == "zeit", (stand, v.text, v.games)
    assert max(p["ziele"] for p in v.games) >= 3 and R.Reflexes.went_well(v)  # ein Ball lebt nach der Berührung weiter: Zurückgespielt zählt auch


def test_eine_weit_danebengeschaetzte_farbe_gilt_bis_eine_bessere_auftaucht():
    import numpy as np
    a = S.Eyes((40, 110, 240), [(230, 60, 60)], [(220, 140, 60)])
    b = np.full((300, 400, 3), 240, np.uint8)
    b[20:60, 20:380] = (217, 140, 58)  # Steine; der Ball ist noch nicht da, und sie sind nicht der Ball
    b[250:270, 100:200] = (40, 110, 240)
    assert {k for k, *_ in a.look(b)} == {"ich", "weg"}
    b[150:170, 200:220] = (156, 31, 46)  # 74 daneben
    assert [k[1][:2] for k in a.look(b) if k[0] == "hin"] == [(200.0, 150.0)]
    b[100:130, 300:330] = (232, 58, 62)  # und jetzt eine, die passt
    for _ in range(9):
        da = [k[1][:2] for k in a.look(b) if k[0] == "hin"]
    assert da == [(300.0, 100.0)]


def test_was_claude_nicht_nannte_und_sich_bewegt_steht_im_bericht():
    """Auf seinem Bild war der Ball schon durch: Er nannte ihn nicht, und jede Partie war nach einer Sekunde aus."""
    class Steine(Ball):
        def dinge(self): return (*(("eck", 45 + 90 * (i % 10), 50 + 30 * (i // 10), 84, 24, ((217, 140, 58), (90, 155, 216))[i // 10 % 2]) for i in range(40)), *super().dinge())
    v, stand, w = st.lauf("Steine", 'steuere("feld", ich=(40, 110, 240), mit=["left", "right"])', 8.0, spiele={"Steine": Steine})
    assert "(220, 50, 50)" in v.diagnosis() and "(217, 140, 58)" not in v.diagnosis(), v.diagnosis()
    v, stand, w = st.lauf("Ball", 'steuere("feld", ich=(40, 110, 240), mit=["left", "right"])', 12.0, spiele={"Ball": Ball})
    text = v.diagnosis()
    assert "bewegt sich auch" in text and "(220, 50, 50)" in text and "gehört es in hin" in text and not R.Reflexes.went_well(v), text
    v, stand, w = st.lauf("sammeln", SAMMELN, 8.0)
    assert "bewegt sich auch" not in v.diagnosis()


def test_folgt_die_figur_der_maus_lenkt_er_mit_der_maus():
    v, stand, w, s = spiele("Maus", 'steuere("feld", ich=(40, 110, 240), weg=(220, 50, 50), mit="maus")', 12.0)
    assert not s.keys and s.mouse[0] > 0.8 and s.mouse[1] == 0 and stand["beste"] >= 12 and "folgt der Maus nur waagrecht" in v.learned_about, (stand, s.mouse)


@pytest.mark.parametrize("saat", [1, 2, 3])
def test_folgt_sie_der_maus_traege_findet_er_es_auch_ungefragt(saat):
    """Sein Probeklick brachte die Maus an einen Ort, die Figur zog ihr nach, und er hielt «klick» für eine Taste, die man halten kann: Das Programm stürzte ab, in fünf von fünf Läufen."""
    v, stand, w, s = spiele("ZurMaus", SAMMELN, 15.0, saat=saat)
    assert v.ending == "zeit" and not s.keys and s.mouse[0] > 0.6 and s.mouse[1] > 0.6 and stand["summe"] >= 3, (v.text, stand, s.data())


def test_ein_klick_zieht_nie_auch_nicht_wenn_es_so_gemerkt_ist():
    v, stand, w = st.lauf("ZurMaus", SAMMELN, 12.0, spiele=SPIELE, vorher=lambda x: setattr(x, "steering_data", {"tasten": [["klick", "zieht", 0.0, 4325.4, 0.12]], "verzug": 0.05}))
    assert v.ending == "zeit" and stand["summe"] >= 1, (v.text, stand)


@pytest.mark.parametrize("dauert_s", [0.08, 0.12, 0.2])
def test_gleitet_sie_je_tippen_eine_spur_weit_ist_das_ein_schritt(dauert_s):
    """Er hielt es für «zieht, solange die Taste unten ist», rechnete die Endlage falsch und verlor alle paar Sekunden."""
    welt = {"Spuren": type("Spuren", (Spuren,), {"dauert_s": dauert_s})}
    for saat in (1, 2):
        v, stand, w, s = spiele("Spuren", AUSWEICHEN, 14.0, welt, saat=saat)
        assert {t.kind for t in s.keys.values()} == {"schritt"} and abs(s.keys["right"].x - 90) < 6 and abs(s.keys["right"].tau - dauert_s) < 0.1, (stand, s.data())
        assert stand["partien"] <= 2 and stand["beste"] >= 12, (stand, s.data())
    assert "in Schritten zu" in v.learned_about


def test_die_aeusserste_spur_merkt_er_sich():
    """28 s: In 14 s kam er in einem von zehn Läufen gar nicht oft genug an den Rand (Spur für Spur nachgesehen). Das Merken selbst prüft test_outermost_lane.py."""
    v, stand, w, s = spiele("Spuren", 'steuere("feld", ich=(40, 110, 240), hin=(250, 200, 30), weg=(220, 50, 50))', 28.0, {"Spuren": type("Spuren", (Spuren,), {"SPUR": 140, "RAND": 170, "dinge": lambda self: (*st.Ausweichen.dinge(self), ("rund", 880, 560, 20, 20, st.ZIEL))})})  # das Ziel lockt ihn über die letzte hinaus
    assert abs(s.barrier[2] - 730) < 6 or abs(s.barrier[0] - 170) < 6, (s.barrier, stand)
    assert S.Steering._restore and s.data()["schranke"] == s.barrier and R.json.loads(R.json.dumps(s.data()))["kam"] == s.reached


VERKEHR = 'steuere("feld", ich=(242, 242, 242), weg=[(208, 69, 47)], mit=["a", "d"], neu="n")'


@pytest.mark.parametrize("saat", [1, 2])
def test_als_grund_fuers_verlieren_nennt_er_nur_was_es_im_spiel_gibt(saat):
    """Er nannte (198, 199, 201), den weichen Rand der eigenen hellen Figur, und Claude sagte dem Nutzer, er meide jetzt die grauen Objekte. Solche gab es nicht. Auch die harmlosen Striche mied er. Hier fehlt in weg das Gelb, das gibt es wirklich."""
    v, stand, w, s = spiele("Verkehr", VERKEHR, 45.0, {"Verkehr": Verkehr}, saat=saat)
    nah = lambda a, b: max(abs(p - q) for p, q in zip(a, b)) < 16  # noqa: E731
    genannt = [eval(p["woran"]) for p in v.games if p.get("woran", "").startswith("(")] + v.extras
    assert all(any(nah(c, x) for x in (Verkehr.GELB, Verkehr.STRICH)) for c in genannt), (genannt, stand)
    assert not any(nah(c, Verkehr.STRICH) for c in v.extras) and stand["partien"] >= 3 and any(nah(c, Verkehr.GELB) for c in genannt), (genannt, v.extras, s.beside, stand)
    if v.extras:
        assert "Vermutung" in v.diagnosis() and "gelernt hat er damit noch nichts" in v.diagnosis()


def test_was_harmlos_neben_ihr_war_steht_im_bericht_so_da():
    """Unter Last sieht er so wenige Bilder, dass er die Striche in 25 s nicht immer zweimal neben ihr bemerkt. Dann spielt er nochmals: Geprüft wird, was er danach darüber sagt."""
    for saat in (3, 4, 5):
        v, stand, w, s = spiele("Verkehr", VERKEHR.replace("[(208, 69, 47)]", "[(208, 69, 47), (231, 180, 22)]"), 25.0, {"Verkehr": Verkehr}, saat=saat)
        assert not v.extras, (v.extras, v.diagnosis(), s.beside)
        if any(harmlos > 1 for _, _, _, harmlos in s.beside):
            break
    assert "ohne dass etwas geschah" in v.diagnosis(), (v.diagnosis(), s.beside)


@pytest.mark.parametrize("mit", ["", ', mit=["left", "right", "up", "down"]'])
def test_zieht_sie_von_selbst_und_eine_taste_aendert_nur_die_richtung(mit):
    """Er hörte nach neun Sekunden auf und behauptete, sie höre auf keine Taste."""
    for saat in (1, 2):
        v, stand, w, s = spiele("Wurm", f'steuere("feld", ich=(40, 110, 240), hin=(250, 200, 30){mit})', 16.0, saat=saat)
        assert {t.kind for t in s.keys.values()} == {"richtung"} and stand["beste"] >= 4 and v.ending == "zeit" and "zieht von selbst weiter" in v.learned_about, (stand, v.text, s.data())


def test_hoert_sie_nicht_und_zieht_von_selbst_sagt_er_das():
    class Taub(Wurm):
        def schritt(self, dt):
            self.getippt = []
            self.x = 30 + 50 * (self.clock() - self.since) % 850
    v, stand, w, s = spiele("Taub", 'steuere("feld", ich=(40, 110, 240), hin=(250, 200, 30), mit=["left", "right"])', 25.0, {"Taub": Taub})
    assert v.ending == "wirkungslos" and "zieht von selbst" in v.text and "hört auf keine Taste" not in v.text, (v.ending, v.text)


def test_nach_dem_verlieren_geht_es_mit_dem_knopf_weiter_und_gezaehlt_wird_je_partie():
    v, stand, w, s = spiele("Knopf", AUSWEICHEN, 25.0)
    assert stand["partien"] >= 3 and len(v.games) == stand["partien"], (stand, v.games, v.text)
    assert v.ending == "zeit" and v.points < 6 and "Partien:" in v.diagnosis()  # im Schnitt je Partie, nicht zusammengezählt
    assert "je Partie" in R.Reflexes.achievement({"einheit": ""}, v)


@pytest.mark.parametrize("neu", ['"Return"', '(490, 380)', '"nochmal"'])
def test_eine_neue_partie_beginnt_so_wie_claude_es_sagt(neu):
    """Eine Taste, ein Ort oder ein Feld. Enter drückt er nur, wenn Claude es nennt."""
    class Sagt(Knopf):
        NEU = "Return" if "Return" in neu else "nie"

        def auf_dem_knopf(self, x, y): return NEU_ORT and super().auf_dem_knopf(x, y)
        def target_at(self, x, y): return st.Spiel.target_at(self, x, y)  # Windows nennt hier keinen Knopf
    NEU_ORT = "Return" not in neu

    def vorher(einer): einer.fields["nochmal"] = R.Field("nochmal", "stelle", 460, 370, 60, 20)
    v, stand, w = st.lauf("Sagt", AUSWEICHEN[:-1] + f", neu={neu})", 16.0, spiele={"Sagt": Sagt}, vorher=vorher)
    assert stand["partien"] >= 3, (stand, v.text)
    assert ("runter", "Return") in [g[:2] for g in w.done] or NEU_ORT
    if NEU_ORT:
        assert not [g for g in w.done if g[:2] == ("runter", "Return")]


def test_einen_knopf_den_der_pfoertner_nicht_durchlaesst_drueckt_er_auch_fuer_eine_neue_partie_nie():
    class Kauft(Knopf):
        name = "Jetzt kaufen"
    v, stand, w, s = spiele("Kauft", AUSWEICHEN, 12.0, {"Kauft": Kauft})
    assert stand["partien"] == 1 and v.ending in ("steht", "gesperrt"), (stand, v.ending, v.text)


def test_stopp_waehrend_er_eine_neue_partie_sucht_gilt_auch():
    """Der Schluss einer Partie darf ein Stopp nie verdecken."""
    aus = {}

    def vorher(einer):
        w, war = einer.ground, einer.ground.beim

        def beim(jetzt):
            war(jetzt)
            if w.aus and "um" not in aus:
                aus["um"], aus["n"] = jetzt, len(w.done)
        w.beim, einer.stop = beim, lambda: "um" in aus
    bogen, stand, w = st.lauf("Knopf", AUSWEICHEN, 25.0, spiele=SPIELE, vorher=vorher)
    assert bogen.ending == "stopp" and stand["partien"] == 1 and not w.held_keys and not [g for g in w.done[aus["n"]:] if g[0] in ("runter", "left_click", "flink")], (bogen.ending, bogen.text)


def test_was_er_ueber_die_tasten_lernte_gilt_beim_naechsten_mal_und_ein_falsches_verlernt_er():
    _, _, _, s = spiele("sammeln", SAMMELN, 5.0, st.SPIELE)
    gelernt = s.data()
    assert [t[0] for t in gelernt["tasten"]] and R.Reflexes._read_entry({"name": "x", "titel": "x", "prozess": "p", "fenster": "f", "groesse": [1, 1], "mass": [0, 0, 1, 1], "felder": [], "programm": "ende()", "gelenk": gelernt})["gelenk"] == gelernt
    geprobt = []
    war, S.Steering._test_once = S.Steering._test_once, lambda self, names: geprobt.append(names) or war(self, names)
    try:
        einer = {}
        v, stand, _ = st.lauf("sammeln", SAMMELN, 6.0, vorher=lambda x: (setattr(x, "steering_data", gelernt), einer.update(l=x)))
        assert not geprobt and stand["beste"] >= 2
        verkehrt = gelernt | {"tasten": [[n, a, -x, -y, t] for n, a, x, y, t in gelernt["tasten"]]}
        v, stand, _ = st.lauf("sammeln", SAMMELN, 15.0, vorher=lambda x: (setattr(x, "steering_data", verkehrt), einer.update(l=x)))
        assert geprobt and einer["l"].steering.keys["right"].x > 200
    finally:
        S.Steering._test_once = war


@pytest.mark.parametrize("name, spielt", [("steigen", st.SPIELE), ("Springen", SPIELE), ("Schwung", SPIELE), ("Treibt", SPIELE), ("Maus", SPIELE)])
def test_mit_dem_gemerkten_spielt_er_beim_zweiten_mal_so_gut_wie_beim_ersten(name, spielt):
    """Beim Üben flog er in der ersten Runde 60 s durch alle Lücken und stürzte in jeder weiteren nach 1.6 s ab: Vom gemerkten Fallen fehlte die Messung, und er rechnete mit nichts (25.12.2026)."""
    programm = {"steigen": st.JETZT["steigen"], "Springen": AUSWEICHEN, "Maus": 'steuere("feld", ich=(40, 110, 240), weg=(220, 50, 50), mit="maus")'}.get(name, SAMMELN)
    _, erst, _, s = spiele(name, programm, 14.0, spielt)
    gelernt = s.data()
    einer = {}
    v, dann, w = st.lauf(name, programm, 14.0, spiele=spielt, saat=2, vorher=lambda x: (setattr(x, "steering_data", R.json.loads(R.json.dumps(gelernt))), einer.update(l=x)))
    assert dann["beste"] >= max(0.4 * erst["beste"], 2) and all(math.isfinite(z) for t in einer["l"].steering.data()["tasten"] for z in t[2:]), (erst, dann, einer["l"].steering.data())


@pytest.mark.parametrize("was", ["stopp", "esc", "maus", "fenster"])
def test_stopp_gilt_sofort_und_nichts_bleibt_unten(was):
    welt, aus = {}, {}

    def vorher(einer):
        w = welt["w"] = einer.ground
        war = w.beim

        def beim(jetzt):
            war(jetzt)
            if jetzt - einer.began > 3.0 and "um" not in aus and (w.held_keys or jetzt - einer.began > 6):  # mitten im Lenken, mit einer Taste unten
                aus["um"] = jetzt
                w.esc_, w.maus_weg, w.vorn_ = was == "esc", was == "maus", 8 if was == "fenster" else 7
        w.beim, einer.stop = beim, lambda: was == "stopp" and "um" in aus
    v, _, w = st.lauf("sammeln", SAMMELN, 20.0, vorher=vorher)
    assert v.ending == was and not w.held_keys and w.clock() - aus["um"] < 0.25, (v.ending, v.text, w.held_keys)
    assert not [g for g in w.done if g[0] == "runter" and g[2] > aus["um"] + 0.02]


def test_in_ein_textfeld_drueckt_er_keine_taste_und_eine_unbekannte_farbe_sagt_er():
    v, _, w = st.lauf("sammeln", SAMMELN, 8.0, vorher=lambda einer: setattr(einer.ground, "fokus_", Target("chrome.exe", "x", "Suche", "edit")))
    assert v.ending == "wirkungslos" and "Textfeld" in v.text and not [g for g in w.done if g[0] == "runter"]
    v, _, w = st.lauf("sammeln", 'steuere("feld", ich=(200, 0, 255), hin=(250, 200, 30))', 8.0)
    assert v.ending == "steht" and "nie eine Figur zu sehen" in v.text and "(40, 110, 240)" in v.seen, (v.text, v.seen)  # und was stattdessen dort steht


def test_ungenaue_farben_genuegen_und_ein_ort_statt_einer_farbe_auch():
    """Claude schätzt Farben aus einem Bild."""
    v, stand, _, s = spiele("sammeln", 'steuere("feld", ich=(70, 90, 215), hin=(230, 170, 60), weg=(190, 60, 80))', 8.0, st.SPIELE)
    assert stand["beste"] >= 3 and max(abs(a - b) for a, b in zip(s.eyes.found[0], st.FIGUR)) < 6
    v, stand, _, s = spiele("sammeln", 'steuere("feld", ich=(490, 360), hin=(250, 200, 30), weg=[(220, 50, 50)])', 6.0, st.SPIELE)  # dort steht die Figur am Anfang
    assert max(abs(a - b) for a, b in zip(s.eyes.wanted[0][1], st.FIGUR)) < 6 and stand["beste"] >= 2


def test_mit_null_sekunden_steuert_er_ein_bild_weit_und_sagt_wo_sie_ist():
    v, stand, w, s = spiele("sammeln", 'n = 0\nwhile zeit() < 6:\n    p = steuere("feld", (40, 110, 240), (250, 200, 30), (220, 50, 50), sekunden=0)\n    n += 1\nnotiz(p)\nnotiz(n)', 9.0, st.SPIELE)
    x, y = eval(v.notes[0])
    assert int(v.notes[1]) > 30 and abs(x - w.X - w.x) < 40 and abs(y - w.Y - w.y) < 40 and stand["beste"] >= 1


def test_ohne_schleife_heisst_null_sekunden_nicht_ein_einziges_bild():
    v, stand, _, _ = spiele("sammeln", SAMMELN[:-1] + ", sekunden=0)", 6.0, st.SPIELE)
    assert v.ending == "zeit" and v.images > 60 and stand["beste"] >= 2


@pytest.mark.parametrize("falsch", ['steuere("feld", ich=5)', 'steuere("feld", ich=(1, 2, 3), mit=[3])', 'steuere("nirgends", ich=(1, 2, 3))'])
def test_falsche_angaben_sagen_was_es_braucht(falsch):
    v, _, _ = st.lauf("sammeln", falsch, 3.0)
    assert v.ending == "fehler" and ("steuere" in v.text or "Feld" in v.text)
    with pytest.raises(ProgramError):
        Program("steuere()", R.ABILITIES)


def test_der_weg_einer_taste_aus_wenigen_bildern():
    """Ohne Spiel: Aus sechs, sieben Bildern mit ein, zwei Pixeln Rauschen kommt Art, Tempo und Verzug."""
    import numpy as np
    s = S.Steering.__new__(S.Steering)
    s.keys, s.fall, s.floor_y, s.delay, s.impulses, s.falls = {}, 0.0, None, 0.06, [], []
    t = np.arange(0.02, 0.5, 0.045)
    runde = lambda x, y=0 * t: np.stack([t, np.round(x), np.round(y)], axis=1)  # noqa: E731
    a = s._interpret("right", runde(300 * S.response(t - 0.05, 0.25, 0.004) / 0.004), 0.25, (0, 0))
    assert a.kind == "zieht" and 280 < a.x < 320 and a.y == 0 and a.tau < 0.05 and 0.02 < s.delay < 0.08
    b = s._interpret("right", runde(40.0 * (t > 0.06)), 0.25, (0, 0))
    assert b.kind == "schritt" and b.x == 40
    d = np.maximum(t - 0.05, 0)
    c = s._interpret("space", runde(0 * t, -430 * d + 750 * d * d), 0.2, (0, 0))
    assert c.kind == "stoss" and -470 < c.y < -390 and 1300 < s.fall < 1700
    assert s._interpret("up", runde(300 * d), 0.25, (0, 0)) is None  # quer zu dem, was die Taste heisst: Das war sie nicht


def test_eine_wand_um_die_ecke_ist_nicht_so_gross_wie_ihr_kasten():
    import numpy as np
    m = np.zeros((90, 90), bool)
    m[:, :12] = m[78:] = True
    teile = S.split_into_boxes(m, 100, 200)
    assert len(teile) > 1 and not any(l < 160 < r and o < 240 < u for l, o, r, u in teile) and min(k[0] for k in teile) == 100 and max(k[3] for k in teile) == 290
