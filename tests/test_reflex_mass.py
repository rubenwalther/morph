"""Üben mit dem richtigen Mass: was hier Erfolg heisst, wann eine Runde nichts mehr bringt, und dass ein Fehler in einem Bild nicht die Runde kostet (24.12.2026: Er belohnte sich dafür, wie lange er lebte)."""
import re
from types import SimpleNamespace

import numpy as np
import pytest

from morph.reflex import reflexes as R
from morph.reflex.reflex_language import ProgramError, Program
from test_reflex_ueben import FELD, GANZ, LANGSAM, Figur, Punkte, baue, ueb


# -- Ein Fehler kostet ein Bild ------------------------------------------------------------------------------------------------------------------------------
def test_eine_leere_liste_mitten_im_spiel_kostet_ein_bild_und_nicht_die_runde():
    w = Punkte()
    r, wz, _ = baue(w)
    text = ueb(wz, 'while True:\n    f = flecken("feld")\n    x = 1 / len(f)\n    klick(f[0])\n    warte_bis("feld", 0.05)', gut="mehr Punkte zu treffen", hoechstens_s=8)
    assert w.treffer > 15 and "Versuch 1: lief, bis die Zeit um war" in text and "Fehler im programm, jeder kostete nur sein Bild: Zeile 3: geteilt durch null (" in text


def test_hoert_der_fehler_nicht_auf_ist_es_einer_und_eine_feste_folge_verzeiht_nichts():
    w = Figur()
    r, wz, _ = baue(w)
    ab = w.clock()
    text = ueb(wz, 'x = []\nwhile True:\n    taste(x[3])\n    warte(0.05)', GANZ)
    assert "Zeile 3: diese Stelle gibt es nicht" in text and "brach ab" in text and w.clock() - ab < 4 and not w.done
    with pytest.raises(ProgramError, match="Zeile 2"):  # ohne while: Ein übersprungener Schritt machte aus der Folge eine andere
        Program('for i in range(3):\n    x = [1][i]').execute({}, forgive=lambda e: True)
    bilder = []
    p = Program('def spiel():\n    n = 0\n    while n < 6:\n        n = n + 1\n        while n == 3:\n            x = 1 / 0\n        merke(n)\nspiel()', {"merke": ("n",)})
    p.execute({"merke": bilder.append}, forgive=lambda e: bilder.append(str(e)) or True)
    assert bilder == [1, 2, "Zeile 6: geteilt durch null", 4, 5, 6]  # auch in einer Funktion, und nur die äusserste Schleife fängt es


# -- Was hier Erfolg heisst ----------------------------------------------------------------------------------------------------------------------------------
def test_er_sagt_worauf_er_uebt_und_widerspricht_der_nutzer_zaehlen_die_alten_werte_nicht_mehr():
    w = Punkte()
    r, wz, _ = baue(w)
    gesendet = []
    r.send = gesendet.append
    lebt = 'while True:\n    f = flecken("feld")\n    if f:\n        klick(f[0])\n    punkte(int(zeit() * 10))\n    warte({w})'
    text = ueb(wz, lebt.format(w=0.1), gut="länger durchzuhalten", hoechstens_s=12)
    assert r.gehoert[-1] == "Ich übe darauf, länger durchzuhalten." and [x["darauf"] for x in gesendet if x.get("was") == "uebt"] == ["länger durchzuhalten"]
    assert "Verdächtig: punkte wuchs genau so gleichmässig wie die Zeit" in text and re.search(r"\(rund (9\.\d|10) je Sekunde\)", text)
    n = len(r.gehoert)
    text = ueb(wz, LANGSAM.format(w=0.3), gut="mehr Punkte zu treffen", hoechstens_s=5)
    assert r.gehoert[n:] == ["Ich übe darauf, mehr Punkte zu treffen."] and "Versuch 1:" in text and "bester" in r.practising and len(r.practising["versuche"]) == 1
    text = ueb(wz, LANGSAM.format(w=0.1), gut="mehr Punkte zu treffen", hoechstens_s=5)
    assert len(r.practising["versuche"]) == 2 and "Es fehlt gut" not in text
    r.finish()
    assert r.all_reflexes["ziele"]["gut"] == "mehr Punkte zu treffen" == r._read_entry(r.all_reflexes["ziele"])["gut"]


def test_ein_neues_ziel_gilt_auch_fuer_einen_schon_gelernten():
    w = Punkte()
    r, wz, _ = baue(w)
    ueb(wz, LANGSAM.format(w=0.1), gut="schneller zu treffen", hoechstens_s=5)
    r.result("ziele", 900)
    r.after_task()
    assert r.all_reflexes["ziele"]["ergebnis"] == 900
    text = ueb(wz, LANGSAM.format(w=0.4), gut="nie danebenzuklicken", hoechstens_s=5)
    assert "Zuerst der gelernte" not in text and r.all_reflexes["ziele"]["ergebnis"] is None
    r.after_task()
    assert "warte(0.4)" in r.all_reflexes["ziele"]["programm"] and r.all_reflexes["ziele"]["gut"] == "nie danebenzuklicken"


def test_ohne_gut_steht_im_bericht_was_fehlt():
    r, wz, _ = baue(Punkte())
    assert "Es fehlt gut" in ueb(wz, LANGSAM.format(w=0.3), hoechstens_s=4)


# -- Kürzere Runden ------------------------------------------------------------------------------------------------------------------------------------------
ZAEHLT = 'n = 0\nwhile True:\n    f = flecken("feld")\n    if f:\n        klick(f[0])\n        n = n + 3\n        punkte(n)\n    warte({w})'


def test_liegt_eine_runde_klar_hinter_der_besten_hoert_sie_auf():
    w = Punkte()
    r, wz, runden = baue(w)
    ueb(wz, ZAEHLT.format(w=0.1), gut="mehr zu treffen", hoechstens_s=30)
    text = ueb(wz, ZAEHLT.format(w=0.9), gut="mehr zu treffen", hoechstens_s=30)
    assert "abgebrochen, weil er klar hinten lag" in text and r.practising["versuche"][1].seconds < 16 and not runden[1]["besser"]
    ueb(wz, ZAEHLT.format(w=0.12), gut="mehr zu treffen", hoechstens_s=30)
    assert r.practising["versuche"][2].seconds > 29  # knapp dahinter: Das kann noch werden


def test_eine_runde_ist_hoechstens_eine_minute_ausser_der_nutzer_nannte_ein_ziel():
    w = Punkte()
    r, wz, _ = baue(w)
    ueb(wz, ZAEHLT.format(w=0.9), gut="mehr zu treffen", hoechstens_s=120)
    assert 59 < r.practising["versuche"][0].seconds < 62


def test_wer_nach_fuenf_sekunden_tot_war_ist_nicht_der_schnellste():
    kurz, lang = R.Outcome("steht", points=60, seconds=4.7), R.Outcome("zeit", points=500, seconds=60.0)
    assert R.Reflexes._is_better(lang, kurz) and not R.Reflexes._is_better(kurz, lang)
    assert R.Reflexes._is_better(R.Outcome("steht", points=70, seconds=12.0), R.Outcome("steht", points=60, seconds=12.0))


def test_gleichmaessig_wie_die_uhr_ist_verdaechtig_und_was_in_schueben_kommt_nicht():
    zeit = R.Outcome("zeit", points=240, curve=[(t / 2, 4 * t / 2) for t in range(120)])
    schuebe = R.Outcome("zeit", points=240, curve=[(t, p) for t, p in zip(range(0, 60, 5), np.cumsum([3, 40, 2, 9, 0, 60, 1, 30, 5, 50, 20, 20]).tolist())])
    assert R.Reflexes.only_time(zeit) == 4 and not R.Reflexes.only_time(schuebe)


# -- Der Stand, den das Spiel selbst zeigt --------------------------------------------------------------------------------------------------------------------
def male(b, x, y, zahl, hoch=28, farbe=(255, 255, 255)):
    """Eine Zahl ins Bild, mit den gemalten Ziffern."""
    import base64
    import zlib

    from morph.reflex import reflex_digits as Z
    roh, n = zlib.decompress(base64.b85decode(Z.DIGITS)), 2 + Z.ROWS * Z.COLUMNS // 2
    formen = {}
    for i in range(0, len(roh), n):
        halb = np.frombuffer(roh[i + 2:i + n], np.uint8)
        formen.setdefault(chr(roh[i]), (roh[i + 1] / 100, np.stack([halb >> 4, halb & 15], axis=1).reshape(Z.ROWS, Z.COLUMNS) / 15))
    for z in str(zahl):
        breit, form = formen[z]
        w = max(int(hoch * breit), 3)
        g = form[np.arange(hoch) * Z.ROWS // hoch][:, np.arange(w) * Z.COLUMNS // w][..., None]
        b[y:y + hoch, x:x + w] = (b[y:y + hoch, x:x + w] * (1 - g) + np.array(farbe) * g).astype(np.uint8)
        x += w + max(hoch // 8, 2)


def test_zahlen_aus_einem_wirklichen_browser_liest_er_richtig_oder_gar_nicht():
    """70 Anzeigen aus Chromium: vier Schriften, 15 bis 48 Pixel, mit Schatten, Rand, farbig."""
    import base64
    import zlib
    from pathlib import Path

    from morph.reflex import reflex_digits as Z
    gelesen = []
    for z in (Path(__file__).parent / "ziffern_probe.txt").read_text(encoding="utf-8").splitlines()[1:]:
        wert, h, b, *roh = z.split(" ")
        gelesen.append((Z.read(np.frombuffer(zlib.decompress(base64.b85decode("".join(roh))), np.uint8).reshape(int(h), int(b), 3)), int(wert)))
    assert len(gelesen) == 70 and not [x for x in gelesen if x[0] is not None and x[0] != x[1]] and sum(a == b for a, b in gelesen) >= 0.6 * len(gelesen)


def test_was_keine_einzelne_klare_zahl_ist_liest_er_nicht():
    from morph.reflex import reflex_digits as Z
    leer = np.full((40, 200, 3), 30, np.uint8)
    assert Z.read(leer) is None and Z.read(np.random.default_rng(1).integers(0, 255, (40, 200, 3), np.uint8)) is None and Z.read(None) is None
    gut = leer.copy()
    male(gut, 10, 6, 745)
    assert Z.read(gut) == 745
    halb = gut.copy()
    halb[6:34, 30:44] = 255  # etwas liegt über einer Ziffer
    assert Z.read(halb) is None
    fremd = leer.copy()  # eine Schrift, die er nicht kennt: Aus dem, was Claude las, lernt er sie
    muster = {7: np.eye(9, dtype=bool)[::-1] | (np.arange(9)[:, None] == 0), 3: (np.indices((9, 9)).sum(0) % 4 < 2)}
    for i, z in enumerate((7, 3, 7)):
        fremd[6:33, 10 + 40 * i:37 + 40 * i] = np.where(np.kron(muster[z], np.ones((3, 3), bool))[..., None], 255, 30)
    assert Z.read(fremd) is None
    if (neu := Z.learn(fremd, 737)):
        assert Z.read(fremd, neu) == 737


class Waechst(Punkte):
    """Ein Spiel, das seinen Stand gross in eine Ecke schreibt: je Treffer 5. Sein Programm zählt, wenn es will, etwas ganz anderes."""
    stand, zeigt = 10, True

    def clicked(self, x, y):
        davor = self.treffer
        super().clicked(x, y)
        self.stand += 5 * (self.treffer - davor)

    def bild(self):
        b = super().bild()
        b[620:690, 20:220] = (24, 28, 34)
        if self.zeigt:
            male(b, 40, 640, self.stand)
        return b


STAND = [*FELD[:1], {"name": "stand", "art": "stelle", "x": 130, "y": 684, "x2": 300, "y2": 724}]
FELD_OBEN = [{**FELD[0], "y2": 660}, STAND[1]]
FALSCH = 'n = 0\nwhile True:\n    f = flecken("feld", (240, 150, 40))\n    if f:\n        klick(f[0])\n    n = n + {je}\n    punkte(n)\n    warte({w})'


def test_zeigt_das_spiel_einen_stand_gilt_der_und_nicht_was_das_programm_zaehlt():
    w = Waechst()
    w._new = lambda: setattr(w, "ziel", (w.w.randrange(80, 600), w.w.randrange(120, 560)))
    r, wz, runden = baue(w)
    text = ueb(wz, FALSCH.format(je=100, w=0.4), FELD_OBEN, gut="mehr Punkte zu holen", hoechstens_s=8)
    assert "Das ist der Stand, den er selbst im Bild las (am Anfang 1" in text and "das gilt nicht" in text and runden[0]["wert"] == r.practising["versuche"][0].result
    v = r.practising["versuche"][0]
    assert v.was_read and abs(v.points - w.stand) <= 5 and v.own_count > 1000
    w.stand = 10
    ueb(wz, FALSCH.format(je=1, w=0.1), FELD_OBEN, gut="mehr Punkte zu holen", hoechstens_s=8)  # zählt weniger und ist besser
    assert runden[1]["besser"] and "warte(0.1)" in r.practising["bester"][1]
    r.finish()
    assert r.all_reflexes["ziele"]["ergebnis"] == runden[1]["wert"] and "stand" in [x["name"] for x in r.all_reflexes["ziele"]["felder"]]


def test_liest_claude_etwas_anderes_gilt_seines_und_dem_eigenen_ablesen_traut_er_nicht_mehr():
    w = Waechst()
    r, wz, _ = baue(w)
    ueb(wz, LANGSAM.format(w=0.2), FELD_OBEN, gut="mehr Punkte zu holen", hoechstens_s=5)
    text = ueb(wz, LANGSAM.format(w=0.1), FELD_OBEN, ergebnis=9000, hoechstens_s=5)
    assert "Seinem Ablesen traut er in diesem Auftrag nicht mehr" in text and not r.practising["versuche"][-1].was_read


def test_faellt_die_anzeige_am_ende_zurueck_gilt_der_hoechste_stand_und_eine_falsche_ablesung_aendert_nichts():
    lauf = R.Run(w := Waechst(), w.window(7), {"feld": R.Field("feld", "stelle", 0, 0, 900, 600), "stand": R.Field("stand", "stelle", 30, 634, 170, 40)}, Program("ende()", R.ABILITIES), w.rules)
    assert "stand" not in lauf.fields and lauf.score is not None
    lauf.began = 0.0
    for i, x in enumerate((10, 15, 20, 7000, 25, 30, 400, 35, 35)):
        lauf._remember_score(float(i), x)
    assert lauf.outcome.was_read and lauf.outcome.at_start == 10 and lauf.outcome.points == 35 and max(p for _, p in lauf.outcome.curve) == 35
    w.stand = 0
    lauf._final_score()
    assert lauf.outcome.points == 35


@pytest.mark.parametrize("ab", ["links", "mitte"])
def test_waechst_die_zahl_ueber_ihre_box_hinaus_liest_er_sie_trotzdem_ganz(ab):
    """Claude zieht die Box eng um die Zahl vom Anfang. Am 25.12.2026 las er bei 112 Punkten 11, hielt sich für klar geschlagen und brach die Runde ab."""
    class Steigt(Punkte):
        stand = 0

        def bild(self):
            b = super().bild()
            breit = 20 * len(str(self.stand))
            male(b, 400 if ab == "links" else 410 - breit // 2, 640, self.stand)
            return b
    lauf = R.Run(w := Steigt(), w.window(7), {"feld": R.Field("feld", "stelle", 0, 0, 900, 600), "stand": R.Field("stand", "stelle", 398, 638, 24, 32)}, Program("ende()", R.ABILITIES), w.rules)
    lauf.began = 0.0
    gelesen = []
    for x in (0, 1, 3, 8, 9, 9, 10, 12, 30, 90, 99, 100, 104, 120, 123, 123):
        w.stand = x
        lauf._look_at_score()
        gelesen.append(lauf.outcome.points)
    assert lauf.outcome.points == 123 and all(b >= a for a, b in zip([g for g in gelesen if g is not None], [g for g in gelesen if g is not None][1:])), gelesen


def test_wie_gross_etwas_ist_und_welche_zahl_dasteht_kann_auch_das_programm_fragen():
    w = Waechst()
    felder = {"feld": R.Field("feld", "stelle", 0, 100, 690, 500), "zeit": R.Field("zeit", "stelle", 30, 634, 170, 40)}
    v = R.Run(w, w.window(7), felder, Program('f = flecken("feld")\nnotiz(groesse(f[0]))\nnotiz(zahl("zeit"))\nnotiz(groesse(3, 300))', R.ABILITIES, felder), w.rules).execute()
    assert v.notes == ["26", "10", "0"] or v.notes[1:] == ["10.0", "0"] and 24 <= float(v.notes[0]) <= 30, v


# -- Womit er vergleicht ---------------------------------------------------------------------------------------------------------------------------------------
def test_lief_die_partie_weiter_zaehlt_nur_was_diese_runde_dazubrachte():
    w = Punkte()
    r, wz, runden = baue(w)
    ueb(wz, LANGSAM.format(w=0.1), gut="mehr Punkte zu holen", hoechstens_s=5)
    ueb(wz, LANGSAM.format(w=0.5), ergebnis=40, hoechstens_s=5)
    text = ueb(wz, LANGSAM.format(w=0.3), ergebnis=52, hoechstens_s=5)  # 52 stehen da, aber 40 davon sind aus der Runde davor
    assert "darum zählt nur der Zuwachs: 12 (von 40 auf 52)" in text and [v.result for v in r.practising["versuche"]] == [40, 12, None] and "warte(0.1)" in r.practising["bester"][1]


def test_begann_sie_neu_zaehlt_alles():
    w = Punkte()
    r, wz, _ = baue(w)
    ueb(wz, LANGSAM.format(w=0.5), gut="mehr Punkte zu holen", hoechstens_s=5)
    ueb(wz, LANGSAM.format(w=0.1), ergebnis=40, hoechstens_s=5, start={"x": 900, "y": 400})
    ueb(wz, LANGSAM.format(w=0.3), ergebnis=52, hoechstens_s=5)
    assert [v.result for v in r.practising["versuche"]] == [40, 52, None] and "warte(0.1)" in r.practising["bester"][1]


def test_verschieden_lange_runden_vergleicht_er_je_sekunde():
    lang, kurz = R.Outcome("zeit", seconds=60.0, result=50, was_read=True), R.Outcome("zeit", seconds=40.0, result=45, was_read=True)
    assert R.Reflexes._is_better(kurz, lang) and R.Reflexes._best([lang, kurz]) is kurz and R.Reflexes._is_better(lang, kurz, goal=100)
    tot = R.Outcome("steht", seconds=8.0, result=30, was_read=True)  # wer früh aus ist, war nicht schneller
    assert R.Reflexes._is_better(lang, tot) and R.Reflexes._best([R.Outcome("zeit", seconds=9.0, result=-9), R.Outcome("zeit", seconds=12.0, result=-12)]).result == -9


# -- Er bleibt dran, wo es am nötigsten ist --------------------------------------------------------------------------------------------------------------------
def test_kam_noch_keine_runde_zustande_soll_claude_den_ansatz_wechseln_statt_aufzuhoeren():
    w = Figur()
    r, wz, _ = baue(w)
    ueb(wz, 'while True:\n    taste("left")\n    warte(0.05)', GANZ)
    assert not r.practising["versuche"] and "noch kam keine Runde zustande" in (text := r.go_on()) and "wechseln Sie den Ansatz" in text
    assert not r.go_on()  # tat Claude darauf nichts, ist es genug
    ueb(wz, 'while True:\n    taste("up")\n    warte(0.05)', GANZ)
    assert "wechseln Sie den Ansatz" in r.go_on()


def test_genuegte_der_erste_reflex_nicht_und_claude_hoert_auf_geht_es_mit_ueben_weiter():
    w = Figur()
    bild = w.bild
    w.bild = lambda: np.where((np.arange(700) >= 640)[:, None, None], np.uint8(230), bild())  # ohne das, was sich von selbst bewegt
    r, wz, _ = baue(w)
    wz.do("sofort", "Laufen", felder=GANZ, programm='while True:\n    taste("left")\n    warte_neu("feld", 0.05)', hoechstens_s=5)
    assert "genügte nicht" in (text := r.go_on()) and "tu ueben" in text and not r.go_on()
    w = Punkte()
    r, wz, _ = baue(w)
    wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.format(w=0.1), hoechstens_s=4)
    assert not r.go_on()


# -- Counting time or counting his own actions --------------------------------------------------


def run_with(points_per_s: float, actions_per_s: float, points_are_actions: bool) -> R.Outcome:
    """Twelve seconds of practice, as they are recorded: one entry whenever the points change."""
    run = R.Outcome("zeit", seconds=12.0)
    for tick in range(1, 1200):
        now = tick / 100
        actions = int(now * actions_per_s)
        points = actions if points_are_actions else int(now * points_per_s)
        if points != run.points:
            run.points = points
            run.curve.append((now, points))
            run.actions_along.append((actions, actions, actions))
    run.hands = run.clicks = run.effective = actions
    return run


@pytest.mark.parametrize("clicks_per_s", [5, 9.2, 9.6, 10.9])
def test_counting_seconds_is_noticed_however_fast_he_clicks(clicks_per_s):
    """With 119 points and 110 clicks it looked as if he had counted his clicks."""
    run = run_with(10, clicks_per_s, points_are_actions=False)
    assert 9.5 < R.Reflexes.only_time(run) < 10.5
    assert not R.Reflexes._only_counted(run, SimpleNamespace(uses=set()))


@pytest.mark.parametrize("clicks_per_s", [5, 9.2, 10])
def test_counting_his_own_clicks_is_not_mistaken_for_time(clicks_per_s):
    run = run_with(0, clicks_per_s, points_are_actions=True)
    assert R.Reflexes.only_time(run) == 0
    assert R.Reflexes._only_counted(run, SimpleNamespace(uses=set()))
