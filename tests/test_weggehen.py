"""Wohin er geht, wenn man ihn wegschickt (going_away.py, screens.BoardPlace.go). Er schlüpft in die Kante und ist ganz weg, auf dem anderen Bildschirm, wenn der frei ist, sonst hier.
Will er es danach anders, gilt das sofort und ab dann für diese Lage."""
from types import SimpleNamespace as N

import pytest

from morph.overlay import going_away
from morph.overlay.going_away import GoingAway, outer_edges, is_free
from morph.language.understanding import understand
from test_alltag import bau as buero  # noqa: F401
from test_alltag import sagen
from test_bildschirme import UNTEN, maus, zwei  # noqa: F401
from test_bildschirme import d as d_zwei  # noqa: F401
from test_schirme import liegt


@pytest.fixture
def d(d_zwei, tmp_path):  # noqa: F811
    d_zwei.tools.figure.going_away = GoingAway(tmp_path / "weggehen.json")
    return d_zwei


def zuletzt(d):
    return [p for p in d.stage.post if p["art"] == "abseits"][-1]


def her(d):
    sagen(d, "Komm zurück")
    assert not zuletzt(d)["an"] and d.tools._away is None


def test_ist_der_andere_frei_schluepft_er_dort_in_die_kante(d):
    sagen(d, "Verpiss dich")
    arten = [p["art"] for p in d.stage.post if p["art"] in ("schirm", "abseits")]
    assert liegt(d) == 960 and arten[-2:] == ["schirm", "abseits"] and zuletzt(d)["wie"] == "weg"  # zuerst hinüber, dann erst in die Kante
    sagen(d, "Öffne den Bericht")
    assert d.tools._is_small and liegt(d) == 960  # dort bleibt er auch beim Arbeiten
    her(d)
    assert liegt(d) == 0


@pytest.mark.parametrize("warum", ["Maus", "Film", "Fenster"])
def test_stoert_er_drueben_bleibt_er_hier(d, warum):
    l, o, r, u = d.hands.monitore_liste[1]["bereich"]
    d.hands.monitore_liste[1]["arbeit"] = (l, o, r, u - 48)
    if warum == "Maus":  # die Figur steht unten, er arbeitet oben
        d.hands.mouse = (l + 100, o + 100)
    else:
        d.hands.open = [N(hwnd=9, process="vlc.exe", title="Film", left=l, top=o, right=r if warum == "Film" else r - 300, bottom=u, minimized=False)]
        d.hands.working_window = lambda p: (9, l, o, r, u) if warum == "Fenster" else (3, 0, 0, 900, 700)
    sagen(d, "Geh weg")
    assert liegt(d) == 0 and zuletzt(d)["wie"] == "weg" and d.tools._away == (0, 0)


def test_was_er_danach_anders_will_gilt_sofort_und_ab_dann_in_dieser_lage(d, tmp_path):
    schaut = [False]
    d.tools.figure.user_is_watching = lambda: schaut[0]
    sagen(d, "Geh weg", "Mach dich klein")
    assert liegt(d) == 0 and zuletzt(d) == {"art": "abseits", "an": True, "wie": "klein"}  # klein, und zwar dort, wo er ihn wegschickte
    her(d)
    sagen(d, "Geh weg")
    assert zuletzt(d)["wie"] == "klein" and liegt(d) == 0
    her(d)
    schaut[0] = True  # beim Video ist es eine andere Lage
    sagen(d, "Geh weg")
    assert zuletzt(d)["wie"] == "weg" and liegt(d) == 960
    sagen(d, "Geh ganz weg")
    assert zuletzt(d)["wie"] == "weg" and liegt(d) == 0
    neu = GoingAway(tmp_path / "weggehen.json")  # auch nach einem Neustart
    assert neu.remembered == {"sonst": "klein", "video": "hier"}


def test_nein_auf_den_anderen_meint_gleich_danach_ihn_und_sonst_nicht(d):
    d.hands.mouse = (d.hands.monitore_liste[1]["bereich"][0] + 100, d.hands.monitore_liste[1]["bereich"][1] + 100)
    sagen(d, "Geh weg")
    assert liegt(d) == 0
    davor = len(d.claude.auftraege)
    sagen(d, "Nein, auf den anderen")
    assert liegt(d) == 960 and zuletzt(d)["wie"] == "weg" and d.tools.figure.going_away.remembered == {"sonst": "anderer"} and len(d.claude.auftraege) == davor
    her(d)
    d.hands.mouse = (5, 5)
    d.tools.figure.going_away._just_went = None
    sagen(d, "Auf den anderen")  # davon war nicht die Rede: Das versteht Claude aus dem Zusammenhang
    assert len(d.claude.auftraege) == davor + 1 and d.tools._away is None


def test_vergiss_das_setzt_es_zurueck(d):
    sagen(d, "Geh weg", "Mach dich klein")
    assert d.tools.figure.going_away.remembered
    sagen(d, "Vergiss das")
    assert d.tools.figure.going_away.remembered == {} and "Gut, vergessen." in [p.get("text") for p in d.stage.post if p["art"] == "sage"]


def test_klein_und_noch_immer_im_weg_heisst_ganz_weg(d):
    sagen(d, "Mach dich klein")
    assert zuletzt(d)["wie"] == "klein" and d.tools.figure.going_away.remembered == {}  # ohne "Geh weg" davor lernt er daraus nichts
    sagen(d, "Geh weg")
    assert zuletzt(d)["wie"] == "weg" and liegt(d) == 0
    sagen(d, "Nicht so klein")
    assert not zuletzt(d)["an"] and d.tools.figure.going_away.remembered == {"sonst": "normal"}


def test_ein_klick_auf_die_kuppe_ruft_ihn(d):
    sagen(d, "Geh weg")
    d.controls._come_out({})
    assert d.tools._away is None and not zuletzt(d)["an"] and liegt(d) == 0


def geklickt(d):
    d.controls._figure_away({"art": "klick", "was": "figur_weg"})


def test_das_kreuz_an_ihm_ist_geh_weg_nur_geklickt(d):
    geklickt(d)
    assert liegt(d) == 960 and zuletzt(d)["wie"] == "weg" and d.claude.auftraege == []
    her(d)
    sagen(d, "Geh weg", "Mach dich klein")
    her(d)
    geklickt(d)  # und es kennt, was er sich gemerkt hat
    assert zuletzt(d)["wie"] == "klein" and liegt(d) == 0
    geklickt(d)  # auch klein ist er noch im Weg
    assert zuletzt(d)["wie"] == "weg" and liegt(d) == 0
    geklickt(d)  # er schaute nur kurz heraus: zurück in dieselbe Kante, nicht hinüber
    assert zuletzt(d)["wie"] == "weg" and liegt(d) == 0


def test_das_kreuz_ist_kein_stopp_und_nimmt_nichts_mit(d, monkeypatch):
    """Er arbeitet weiter, nur still (test_still.py)."""
    gewischt = []
    monkeypatch.setattr(d.tools, "wipe_passing", lambda: gewischt.append(1))
    d.voice.speaking.set()
    monkeypatch.setattr(d, "is_busy", lambda: True)
    geklickt(d)
    assert not d.voice.speaking.is_set() and not d.stop.is_set() and not gewischt and d.tools._is_small


@pytest.mark.parametrize("warum", ["Karte", "Tafel"])
def test_was_noch_gebraucht_wird_bleibt_auf_diesem_bildschirm(d, monkeypatch, warum):
    if warum == "Karte":
        monkeypatch.setattr(d.approval_card, "open", True, raising=False)
    else:
        monkeypatch.setattr(d.tools, "_standing_on_screen", lambda ort=None: [{"form": "tafel", "nr": "f1", "schirm": (0, 0)}])
    geklickt(d)
    assert liegt(d) == 0 and zuletzt(d)["wie"] == "weg" and d.tools._away == (0, 0)


def test_gemerktes_haelt_und_unsinn_in_der_datei_schadet_nicht(tmp_path):
    (p := tmp_path / "w.json").write_text('{"video": "klein", "sonst": "rosa", "x": 1}', encoding="utf-8")
    assert GoingAway(p).remembered == {"video": "klein"}
    p.write_text("[1", encoding="utf-8")
    uhr = [0.0]
    m = GoingAway(p, lambda: uhr[0])
    assert m.remembered == {} and m.correct("klein") == "" and m.sentence("nein auf den anderen") == ""
    m.went("video", (0, 0))
    uhr[0] = going_away.RIGHT_AFTER_S + 1  # viel später gesagt, meint es das nicht mehr
    assert m.correct("klein") == "" and m.sentence("nein auf den anderen") == "" and m.just_went() is None


def test_nur_an_einer_kante_an_der_die_maus_anhaelt():
    m = [{"bereich": (-1680, 0, 0, 1050)}, {"bereich": (0, 0, 3440, 1440)}, {"bereich": (900, 1440, 2820, 2520)}]
    assert [outer_edges(m, i) for i in range(3)] == [["links"], ["rechts"], ["links", "rechts"]]
    reihe = [{"bereich": (0, 0, 800, 600)}, {"bereich": (800, 0, 1600, 600), "arbeit": (800, 0, 1600, 552)}, {"bereich": (1600, 0, 2400, 600)}]
    assert outer_edges(reihe, 1) == ["oben"]  # links und rechts steht einer, unten liegt die Taskleiste
    assert outer_edges([*reihe, {"bereich": (800, -600, 1600, 0)}], 1) == ["unten"] and outer_edges([*reihe, {"bereich": (800, -600, 1600, 0)}, {"bereich": (800, 600, 1600, 1200)}], 1) == []


def test_eine_taskleiste_an_der_seite_meidet_er_wenn_es_geht():
    links = {"bereich": (0, 0, 1920, 1080), "arbeit": (62, 0, 1920, 1080)}
    assert outer_edges([links], 0) == ["rechts"] and outer_edges([links, {"bereich": (1920, 0, 3840, 1080)}], 0) == ["oben", "unten"]


def test_die_buehne_weiss_es_fuer_jeden_bildschirm(d):
    """Eine Karte holt sie zwischendurch auf den anderen: Auch dort nie an die Kante zwischen zweien."""
    d.eyes.schirme = [(0, 0, 3440, 1440), (-1920, 200, 1920, 1080)]
    d.hands.monitore_liste = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)}, {"bereich": (-1920, 200, 0, 1280), "arbeit": (-1920, 200, 0, 1240)}]
    sagen(d, "Geh weg")
    assert zuletzt(d)["kanten"] == {"0,0": ["rechts"], "-1920,200": ["links"]}


def test_ein_grosses_fenster_ist_kein_film():
    f = N(left=0, top=0, right=1920, bottom=1040, minimized=False)
    m = {"bereich": (0, 0, 1920, 1080), "arbeit": (0, 0, 1920, 1040)}
    assert is_free(m, (5000, 5), None, [f]) and not is_free(m, (5000, 5), None, [N(left=0, top=0, right=1920, bottom=1080, minimized=False)])
    assert is_free(m, (5000, 5), None, [N(left=0, top=0, right=1920, bottom=1080, minimized=True)])


@pytest.mark.parametrize("satz, teile", [("Ganz weg", "ganz"), ("Versteck dich", "ganz"), ("Go away completely", "ganz"), ("Mach dich klein", "klein"), ("Sei mal unauffällig", "klein"), ("Make yourself small", "klein"), ("Nicht ganz weg", "klein"),
                                         ("Nicht so klein", "gross"), ("Not that small", "gross"), ("Verpiss dich", "weg")])
def test_so_sagt_man_es(satz, teile):
    b = understand(satz)
    assert (b.kind, b.parts) == ("abseits", (teile,))


@pytest.mark.parametrize("satz", ["Mach das klein", "Ganz weg damit", "Mach das Fenster klein", "Versteck die Datei", "Mach dich kleiner", "Du bist zu klein"])
def test_das_meint_nicht_ihn(satz):
    assert understand(satz).kind != "abseits"


# -- Er weiss, wo er steht, und lernt, wo er stört (24.12.: Jedes Mal beim Film musste man ihn neu wegschicken) ------------------------------------------------
@pytest.fixture
def film(d, monkeypatch):
    from morph.desktop import screens
    w, d.jetzt, d.laeuft = d.tools, [5000.0], [False]
    monkeypatch.setattr(screens, "time", N(monotonic=lambda: d.jetzt[0]))
    w.figure.user_is_watching = lambda: d.laeuft[0]

    def weiter(s=3.0):
        for _ in range(max(int(s / 3), 1)):
            d.jetzt[0] += 3.0
            w.avoid_film()
        return w._is_small
    d.weiter = weiter
    return d


def test_beim_film_zweimal_weggeschickt_geht_er_kuenftig_von_selbst(film, tmp_path):
    d, w = film, film.tools
    for _ in range(2):
        d.laeuft[0] = True
        assert not d.weiter()
        sagen(d, "Geh weg")
        her(d)
        d.laeuft[0] = False
        d.weiter(30)
    assert GoingAway(tmp_path / "weggehen.json").avoids("video")
    assert not d.weiter()  # bei der Arbeit bleibt er
    d.laeuft[0] = True
    assert d.weiter() and w.figure.going_away.how_often == {"video": 2}  # von Anfang an, ohne ein Wort
    w.stays_away_no_longer()  # man fragt ihn kurz etwas, mit seinem Namen
    assert not d.weiter() and d.weiter(12)
    d.laeuft[0] = False
    assert d.weiter(6) and not d.weiter(12)  # eine Pause ist noch kein Ende, danach ist er wieder da
    d.laeuft[0] = True
    assert d.weiter()
    her(d)  # "Komm zurück": Er soll dort doch stehen
    assert not d.weiter(30) and not GoingAway(tmp_path / "weggehen.json").avoids("video")


def test_bei_der_arbeit_weggeschickt_lernt_er_das_nicht(film):
    d = film
    for _ in range(3):
        sagen(d, "Geh weg")
        her(d)
    assert not d.weiter(30)


def test_claude_weiss_was_seine_figur_verdeckt_und_wer_sie_sieht(d):
    w = d.tools
    assert w.figure_text() == ""  # die Bühne sagt es nicht
    d.stage.figure_place = (900.0, 600.0, 60.0)
    d.hands.working_window = lambda p: (3, 0, 0, 500, 400)
    assert w.figure_text() == ""  # neben dem Fenster stört sie nicht
    w.figure.in_a_meeting = lambda: True
    assert "neben dem vorderen Fenster" in w.figure_text() and "sehen andere sie nicht" in w.figure_text()
    d.hands.working_window, w.figure.others_see_it = lambda p: (3, 0, 0, 960, 700), lambda: True
    text = w.figure_text()
    assert text.startswith("Ihre Figur steht über dem vorderen Fenster") and "sehen andere sie." in text and "«Geh weg»" in text
    sagen(d, "Geh weg")
    assert w.figure_text() == ""
