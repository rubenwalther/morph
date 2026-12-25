"""Wohin er geht, wenn man ihn wegschickt (weggehen.py, schirme.Tafelort.geh). Er schlüpft in die Kante und ist ganz weg, auf dem anderen Bildschirm, wenn der frei ist, sonst hier.
Will er es danach anders, gilt das sofort und ab dann für diese Lage."""
from types import SimpleNamespace as N

import pytest

from dirigent import weggehen
from dirigent.weggehen import Weggehen, aussen, ist_frei
from dirigent.weiche import verstehe
from test_alltag import bau as buero  # noqa: F401
from test_alltag import sagen
from test_bildschirme import UNTEN, maus, zwei  # noqa: F401
from test_bildschirme import d as d_zwei  # noqa: F401
from test_schirme import liegt


@pytest.fixture
def d(d_zwei, tmp_path):  # noqa: F811
    d_zwei.werkzeuge.merker = Weggehen(tmp_path / "weggehen.json")
    return d_zwei


def zuletzt(d):
    return [p for p in d.buehne.post if p["art"] == "abseits"][-1]


def her(d):
    sagen(d, "Komm zurück")
    assert not zuletzt(d)["an"] and d.werkzeuge._fort is None


def test_ist_der_andere_frei_schluepft_er_dort_in_die_kante(d):
    sagen(d, "Verpiss dich")
    arten = [p["art"] for p in d.buehne.post if p["art"] in ("schirm", "abseits")]
    assert liegt(d) == 960 and arten[-2:] == ["schirm", "abseits"] and zuletzt(d)["wie"] == "weg"  # zuerst hinüber, dann erst in die Kante
    sagen(d, "Öffne den Bericht")
    assert d.werkzeuge._klein and liegt(d) == 960  # dort bleibt er auch beim Arbeiten
    her(d)
    assert liegt(d) == 0


@pytest.mark.parametrize("warum", ["Maus", "Film", "Fenster"])
def test_stoert_er_drueben_bleibt_er_hier(d, warum):
    l, o, r, u = d.haende.monitore_liste[1]["bereich"]
    d.haende.monitore_liste[1]["arbeit"] = (l, o, r, u - 48)
    if warum == "Maus":  # die Figur steht unten, er arbeitet oben
        d.haende.maus = (l + 100, o + 100)
    else:
        d.haende.offen = [N(hwnd=9, prozess="vlc.exe", titel="Film", links=l, oben=o, rechts=r if warum == "Film" else r - 300, unten=u, klein=False)]
        d.haende.arbeitsfenster = lambda p: (9, l, o, r, u) if warum == "Fenster" else (3, 0, 0, 900, 700)
    sagen(d, "Geh weg")
    assert liegt(d) == 0 and zuletzt(d)["wie"] == "weg" and d.werkzeuge._fort == (0, 0)


def test_was_er_danach_anders_will_gilt_sofort_und_ab_dann_in_dieser_lage(d, tmp_path):
    schaut = [False]
    d.werkzeuge.schaut_zu = lambda: schaut[0]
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
    neu = Weggehen(tmp_path / "weggehen.json")  # auch nach einem Neustart
    assert neu.gemerkt == {"sonst": "klein", "video": "hier"}


def test_nein_auf_den_anderen_meint_gleich_danach_ihn_und_sonst_nicht(d):
    d.haende.maus = (d.haende.monitore_liste[1]["bereich"][0] + 100, d.haende.monitore_liste[1]["bereich"][1] + 100)
    sagen(d, "Geh weg")
    assert liegt(d) == 0
    davor = len(d.claude.auftraege)
    sagen(d, "Nein, auf den anderen")
    assert liegt(d) == 960 and zuletzt(d)["wie"] == "weg" and d.werkzeuge.merker.gemerkt == {"sonst": "anderer"} and len(d.claude.auftraege) == davor
    her(d)
    d.haende.maus = (5, 5)
    d.werkzeuge.merker._eben = None
    sagen(d, "Auf den anderen")  # davon war nicht die Rede: Das versteht Claude aus dem Zusammenhang
    assert len(d.claude.auftraege) == davor + 1 and d.werkzeuge._fort is None


def test_vergiss_das_setzt_es_zurueck(d):
    sagen(d, "Geh weg", "Mach dich klein")
    assert d.werkzeuge.merker.gemerkt
    sagen(d, "Vergiss das")
    assert d.werkzeuge.merker.gemerkt == {} and "Gut, vergessen." in [p.get("text") for p in d.buehne.post if p["art"] == "sage"]


def test_klein_und_noch_immer_im_weg_heisst_ganz_weg(d):
    sagen(d, "Mach dich klein")
    assert zuletzt(d)["wie"] == "klein" and d.werkzeuge.merker.gemerkt == {}  # ohne "Geh weg" davor lernt er daraus nichts
    sagen(d, "Geh weg")
    assert zuletzt(d)["wie"] == "weg" and liegt(d) == 0
    sagen(d, "Nicht so klein")
    assert not zuletzt(d)["an"] and d.werkzeuge.merker.gemerkt == {"sonst": "normal"}


def test_ein_klick_auf_die_kuppe_ruft_ihn(d):
    sagen(d, "Geh weg")
    d.bedienung._hervor({})
    assert d.werkzeuge._fort is None and not zuletzt(d)["an"] and liegt(d) == 0


def geklickt(d):
    d.bedienung._figur_weg({"art": "klick", "was": "figur_weg"})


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
    monkeypatch.setattr(d.werkzeuge, "wische_fluechtige", lambda: gewischt.append(1))
    d.mund.spricht.set()
    monkeypatch.setattr(d, "beschaeftigt", lambda: True)
    geklickt(d)
    assert not d.mund.spricht.is_set() and not d.stopp.is_set() and not gewischt and d.werkzeuge._klein


@pytest.mark.parametrize("warum", ["Karte", "Tafel"])
def test_was_noch_gebraucht_wird_bleibt_auf_diesem_bildschirm(d, monkeypatch, warum):
    if warum == "Karte":
        monkeypatch.setattr(d.freigabe, "offen", True, raising=False)
    else:
        monkeypatch.setattr(d.werkzeuge, "_stehen_da", lambda ort=None: [{"form": "tafel", "nr": "f1", "schirm": (0, 0)}])
    geklickt(d)
    assert liegt(d) == 0 and zuletzt(d)["wie"] == "weg" and d.werkzeuge._fort == (0, 0)


def test_gemerktes_haelt_und_unsinn_in_der_datei_schadet_nicht(tmp_path):
    (p := tmp_path / "w.json").write_text('{"video": "klein", "sonst": "rosa", "x": 1}', encoding="utf-8")
    assert Weggehen(p).gemerkt == {"video": "klein"}
    p.write_text("[1", encoding="utf-8")
    uhr = [0.0]
    m = Weggehen(p, lambda: uhr[0])
    assert m.gemerkt == {} and m.anders("klein") == "" and m.satz("nein auf den anderen") == ""
    m.ging("video", (0, 0))
    uhr[0] = weggehen.GLEICH_S + 1  # viel später gesagt, meint es das nicht mehr
    assert m.anders("klein") == "" and m.satz("nein auf den anderen") == "" and m.eben() is None


def test_nur_an_einer_kante_an_der_die_maus_anhaelt():
    m = [{"bereich": (-1680, 0, 0, 1050)}, {"bereich": (0, 0, 3440, 1440)}, {"bereich": (900, 1440, 2820, 2520)}]
    assert [aussen(m, i) for i in range(3)] == [["links"], ["rechts"], ["links", "rechts"]]
    reihe = [{"bereich": (0, 0, 800, 600)}, {"bereich": (800, 0, 1600, 600), "arbeit": (800, 0, 1600, 552)}, {"bereich": (1600, 0, 2400, 600)}]
    assert aussen(reihe, 1) == ["oben"]  # links und rechts steht einer, unten liegt die Taskleiste
    assert aussen([*reihe, {"bereich": (800, -600, 1600, 0)}], 1) == ["unten"] and aussen([*reihe, {"bereich": (800, -600, 1600, 0)}, {"bereich": (800, 600, 1600, 1200)}], 1) == []


def test_eine_taskleiste_an_der_seite_meidet_er_wenn_es_geht():
    links = {"bereich": (0, 0, 1920, 1080), "arbeit": (62, 0, 1920, 1080)}
    assert aussen([links], 0) == ["rechts"] and aussen([links, {"bereich": (1920, 0, 3840, 1080)}], 0) == ["oben", "unten"]


def test_die_buehne_weiss_es_fuer_jeden_bildschirm(d):
    """Eine Karte holt sie zwischendurch auf den anderen: Auch dort nie an die Kante zwischen zweien."""
    d.augen.schirme = [(0, 0, 3440, 1440), (-1920, 200, 1920, 1080)]
    d.haende.monitore_liste = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)}, {"bereich": (-1920, 200, 0, 1280), "arbeit": (-1920, 200, 0, 1240)}]
    sagen(d, "Geh weg")
    assert zuletzt(d)["kanten"] == {"0,0": ["rechts"], "-1920,200": ["links"]}


def test_ein_grosses_fenster_ist_kein_film():
    f = N(links=0, oben=0, rechts=1920, unten=1040, klein=False)
    m = {"bereich": (0, 0, 1920, 1080), "arbeit": (0, 0, 1920, 1040)}
    assert ist_frei(m, (5000, 5), None, [f]) and not ist_frei(m, (5000, 5), None, [N(links=0, oben=0, rechts=1920, unten=1080, klein=False)])
    assert ist_frei(m, (5000, 5), None, [N(links=0, oben=0, rechts=1920, unten=1080, klein=True)])


@pytest.mark.parametrize("satz, teile", [("Ganz weg", "ganz"), ("Versteck dich", "ganz"), ("Go away completely", "ganz"), ("Mach dich klein", "klein"), ("Sei mal unauffällig", "klein"), ("Make yourself small", "klein"), ("Nicht ganz weg", "klein"),
                                         ("Nicht so klein", "gross"), ("Not that small", "gross"), ("Verpiss dich", "weg")])
def test_so_sagt_man_es(satz, teile):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("abseits", (teile,))


@pytest.mark.parametrize("satz", ["Mach das klein", "Ganz weg damit", "Mach das Fenster klein", "Versteck die Datei", "Mach dich kleiner", "Du bist zu klein"])
def test_das_meint_nicht_ihn(satz):
    assert verstehe(satz).art != "abseits"


# -- Er weiss, wo er steht, und lernt, wo er stört (24.12.: Jedes Mal beim Film musste man ihn neu wegschicken) ------------------------------------------------
@pytest.fixture
def film(d, monkeypatch):
    from dirigent import schirme
    w, d.jetzt, d.laeuft = d.werkzeuge, [5000.0], [False]
    monkeypatch.setattr(schirme, "time", N(monotonic=lambda: d.jetzt[0]))
    w.schaut_zu = lambda: d.laeuft[0]

    def weiter(s=3.0):
        for _ in range(max(int(s / 3), 1)):
            d.jetzt[0] += 3.0
            w.meide_film()
        return w._klein
    d.weiter = weiter
    return d


def test_beim_film_zweimal_weggeschickt_geht_er_kuenftig_von_selbst(film, tmp_path):
    d, w = film, film.werkzeuge
    for _ in range(2):
        d.laeuft[0] = True
        assert not d.weiter()
        sagen(d, "Geh weg")
        her(d)
        d.laeuft[0] = False
        d.weiter(30)
    assert Weggehen(tmp_path / "weggehen.json").meidet("video")
    assert not d.weiter()  # bei der Arbeit bleibt er
    d.laeuft[0] = True
    assert d.weiter() and w.merker.oft == {"video": 2}  # von Anfang an, ohne ein Wort
    w.bleibt_nicht_fort()  # man fragt ihn kurz etwas, mit seinem Namen
    assert not d.weiter() and d.weiter(12)
    d.laeuft[0] = False
    assert d.weiter(6) and not d.weiter(12)  # eine Pause ist noch kein Ende, danach ist er wieder da
    d.laeuft[0] = True
    assert d.weiter()
    her(d)  # "Komm zurück": Er soll dort doch stehen
    assert not d.weiter(30) and not Weggehen(tmp_path / "weggehen.json").meidet("video")


def test_bei_der_arbeit_weggeschickt_lernt_er_das_nicht(film):
    d = film
    for _ in range(3):
        sagen(d, "Geh weg")
        her(d)
    assert not d.weiter(30)


def test_claude_weiss_was_seine_figur_verdeckt_und_wer_sie_sieht(d):
    w = d.werkzeuge
    assert w.figur_text() == ""  # die Bühne sagt es nicht
    d.buehne.figur_ort = (900.0, 600.0, 60.0)
    d.haende.arbeitsfenster = lambda p: (3, 0, 0, 500, 400)
    assert w.figur_text() == ""  # neben dem Fenster stört sie nicht
    w.besprechung = lambda: True
    assert "neben dem vorderen Fenster" in w.figur_text() and "sehen andere sie nicht" in w.figur_text()
    d.haende.arbeitsfenster, w.andere_sehen_ihn = lambda p: (3, 0, 0, 960, 700), lambda: True
    text = w.figur_text()
    assert text.startswith("Ihre Figur steht über dem vorderen Fenster") and "sehen andere sie." in text and "«Geh weg»" in text
    sagen(d, "Geh weg")
    assert w.figur_text() == ""
