"""Stern, Striche, Schild und Lernkarte eines Reflexes sind immer dort zu sehen, wo er hingreift. Hier das Hauptprogramm: Auf welchem Bildschirm
liegt die Bühne, wenn einer läuft oder übt? Was die Seite daraus macht: test_reflex_zeichen_seite.py."""
import json
import time
from types import SimpleNamespace as N

import pytest

import spielwelt as sw
import webgrid as wg
from morph.overlay import stage
from morph.reflex import reflex_signs
from morph.reflex import reflexes as R
from morph.tools import errors, tool_list
from test_alltag import bau as buero  # noqa: F401
from test_alltag import sagen
from test_bildschirme import UNTEN, maus, zwei  # noqa: F401
from test_bildschirme import d as d_zwei  # noqa: F401
from test_schirme import liegt
from test_webgrid import FELD, Gitter

OBEN = (960, -1080)


@pytest.fixture
def d(d_zwei):  # noqa: F811
    """Das Spiel ist unten offen, wo auch die Maus ist."""
    w = d_zwei.world = Gitter()
    w.sleep, w.clock = lambda s: time.sleep(s), time.perf_counter
    d_zwei.reflexes = d_zwei.tools.features.reflexes = r = R.Reflexes(None, lambda: w, d_zwei.show_reflex, d_zwei.log)
    d_zwei.zeilen = []
    schreibe = d_zwei.log.write
    d_zwei.log.write = lambda art, **f: (d_zwei.zeilen.append((art, f)), schreibe(art, **f))
    r.say = lambda satz: None
    yield d_zwei
    tool_list.switch_reflexes(False)


def laufe(d, tu="sofort", **mehr):
    d.stage.post.clear()
    R.ReflexTool(sw.werkzeuge(d.world), d.reflexes).do(tu, "WebGrid", felder=FELD, programm=wg.PROGRAMM, hoechstens_s=2, **mehr)
    return [p for p in d.stage.post]


def wo_bei(d, post, was):
    """Auf welchem Bildschirm lag die Bühne bei dieser Nachricht, und war die Figur dort zu sehen?"""
    ort, da = d.vorher, True
    for p in post:
        if p["art"] == "schirm":
            ort = (p["links"], p["oben"])
        if p["art"] == "leihe":
            da = not p["an"]
        if p["art"] == "reflex" and p["was"] == was:
            return ort, da
    raise AssertionError(was)


LAGEN = {
    "steht da": lambda d: None,
    "weggeschickt": lambda d: sagen(d, "Geh weg"),
    "auf den andern geschickt": lambda d: sagen(d, "Geh auf den anderen Bildschirm"),
    "klein": lambda d: sagen(d, "Mach dich klein"),
    "arbeitete eben drüben": lambda d: d.tools.stage_on(d.tools._mapping_of(OBEN)),
}


@pytest.mark.parametrize("tu, was", [("sofort", "laeuft"), ("ueben", "uebt")])
@pytest.mark.parametrize("lage", LAGEN)
def test_die_zeichen_kommen_dort_wo_er_hingreift_und_wer_weg_ist_bleibt_weg(d, lage, tu, was):
    LAGEN[lage](d)
    d.vorher = (liegt(d), 0 if liegt(d) == 0 else -1080)
    drueben = d.vorher == OBEN
    assert drueben == (lage in ("weggeschickt", "auf den andern geschickt", "arbeitete eben drüben"))
    post = laufe(d, tu)
    ort, da = wo_bei(d, post, was)
    assert ort == (0, 0) and da == (not drueben or lage == "arbeitete eben drüben")
    haende = [p for p in post if p["art"] == "reflex" and p["was"] == "hand"]
    assert len(haende) > 5 and all(0 <= p["x"] < 1920 and 0 <= p["y"] < 1080 for p in haende)  # auch beim Üben sieht man, wo er hingreift
    assert not [z for z in d.zeilen if z[0] in ("fehler", "reflex_zeichen")]
    d.tools.away_again()  # solange noch etwas dasteht, bleibt die Bühne
    assert d.tools._lies_at[0] == 0
    d.tools._signs_until = 0
    d.tools.away_again()
    assert d.tools._lies_at[0] == (960 if drueben and not da else 0)  # danach ist er wieder, wohin man ihn schickte
    leihen = [p["an"] for p in d.stage.post if p["art"] == "leihe"]
    assert leihen == ([True, False] if drueben and not da else [])


def test_ruft_man_ihn_mittendrin_ist_er_wieder_da(d):
    sagen(d, "Geh auf den anderen Bildschirm")
    d.tools.signs_at([100, 100, 400, 400])
    assert liegt(d) == 0 and d.tools._on_loan
    sagen(d, "Komm zurück")
    assert [p["an"] for p in d.stage.post if p["art"] == "leihe"] == [True, False] and d.tools._away is None


def test_ohne_feld_zaehlt_das_vordere_fenster(d):
    sagen(d, "Geh weg")
    d.hands.working_window = lambda p: (7, 100, 50, 1100, 750)
    d.show_reflex({"art": "reflex", "was": "laeuft", "titel": "x", "worte": {}, "meidet": None})
    assert liegt(d) == 0


@pytest.mark.parametrize("warum, stellt, fehlt", [("Videomodus", lambda d: setattr(d, "curtain", N(is_on=True)), ["Stern", "Striche"]), ("Vollbildspiel", lambda d: setattr(d, "_in_a_game", True), ["Pille", "Stern", "Striche"]),
                                                  ("keine Bühne", lambda d: setattr(d.stage, "is_missing", lambda: True), ["Pille", "Stern", "Striche"])])
def test_fehlt_etwas_steht_im_protokoll_was_und_warum(d, warum, stellt, fehlt):
    stellt(d)
    d.reflexes.star_allowed = lambda: not getattr(getattr(d, "curtain", None), "is_on", False)
    post = laufe(d)
    assert [z[1] for z in d.zeilen if z[0] == "reflex_zeichen"][0] == {"was": "laeuft", "fehlt": fehlt, "grund": warum}
    assert [p for p in post if p["art"] == "reflex" and p["was"] == "laeuft"]  # das Schild kommt trotzdem, sobald es geht
    assert bool([p for p in post if p.get("was") == "hand"]) == (warum != "Videomodus")


def test_was_die_seite_nicht_zeigen_konnte_kommt_ins_protokoll_aber_kein_fremdes_wort():
    zeile = {"was": "laeuft", "fehlt": ["Stern", "Striche"], "grund": "anderer Bildschirm"}
    assert reflex_signs.read(json.dumps(zeile)) == zeile
    for kaputt in ({**zeile, "grund": "Fenster Meine Bank"}, {**zeile, "fehlt": ["Kontostand"]}, {**zeile, "was": "x"}, [1], {"was": "laeuft"}):
        assert reflex_signs.read(json.dumps(kaputt)) is None
    zeilen = []
    b = stage.Stage(False, N(write=lambda art, **f: zeilen.append((art, f))))
    b.process = N(stdout=[json.dumps({"art": "antwort", "nr": -3, **zeile}) + "\n", json.dumps({"art": "antwort", "nr": -3, **zeile, "grund": "geheim"}) + "\n"], wait=lambda s: 0, poll=lambda: None)
    b._closing = True
    b._read_lines(b.process)
    assert zeilen == [("reflex_zeichen", zeile)]


def test_zaehlt_das_programm_beim_ueben_nichts_bekommt_die_karte_seine_handgriffe(d):
    """18:15 bis 18:20 auf dem PC des Nutzers: dreimal geübt, "punkte" null, "griffe" 0. Auf der Karte stand nichts."""
    post = laufe(d, "ueben")
    laufe_ = [p for p in post if p["art"] == "reflex"]
    uebt, stand, versuch = (next(p for p in reversed(laufe_) if p["was"] == n) for n in ("uebt", "stand", "versuch"))
    v = d.reflexes.practising["versuche"][0] if d.reflexes.practising else None
    assert uebt["form"] == "punkte" and {"je_sekunde", "haende", "treffer"} <= set(uebt["worte"]) and stand["punkte"] is None and stand["haende"] > 5
    assert versuch["haende"] >= stand["haende"] and (v is None or (versuch["haende"], versuch["treffer"]) == (v.hands, v.effective))
    zweite = [p for p in laufe(d, "ueben") if p["art"] == "reflex" and p["was"] == "uebt"][0]
    assert zweite["nr"] == 2 and zweite["davor"][0]["haende"] == versuch["haende"]  # und die Runde davor steht noch da


def test_auch_ein_reflex_aus_schritten_ist_dort_zu_sehen_wo_er_arbeitet(d):
    """Er klickt mit den gewöhnlichen Werkzeugen. War die Figur weggeschickt, blieb die Bühne bei ihr, und man sah weder das Sternchen noch, wo er klickt."""
    from morph.reflex import everyday_reflexes as ra
    sagen(d, "Geh weg")
    d.hands.working_window = lambda p: (7, 100, 50, 1100, 750)
    getan, r = [], {"titel": "Musik", "name": "musik", "art": "reflex", "schritte": []}
    ich = N(morph=d, collection=N(ran=lambda r, lauf: None), _sentence="", _carry_out=lambda r, inhalt: getan.append(liegt(d)) or N(is_good=True, seconds=1.0))
    ich.moment = lambda was, r: ra.EverydayReflexes.moment(ich, was, r)
    d.addons = N(reflex=lambda *a: d.stage.send({"art": "sternchen"}) or True)
    ra.EverydayReflexes._run_reflex(ich, r, {})
    arten = [p["art"] for p in d.stage.post if p["art"] in ("schirm", "leihe", "sternchen")]
    assert getan == [0] and arten[-3:] == ["leihe", "schirm", "sternchen"]
    assert d.tools._signs_until < time.monotonic() + 2
    ich._carry_out = lambda r, inhalt: 1 / 0
    with pytest.raises(ZeroDivisionError):
        ra.EverydayReflexes._run_reflex(ich, r, {})
    assert d.tools._signs_until < time.monotonic() + 2  # sonst käme die Bühne nie zu ihm zurück


def _mit_addons(d):
    """Der ganze Weg vom Lauf bis zum Add-on. Gibt, womit addons.reflex gerufen wurde."""
    from morph.reflex import everyday_reflexes as ra
    gerufen = []
    d.addons = N(reflex=lambda data, thing, fallback: data["was"] == "angewendet" or bool(gerufen.append(data)) or True, warm_up=lambda reason: None)
    ich = N(morph=d, collection=N(core={}, save=lambda: None), core=N(repaired=""))
    ich.moment = lambda *a: ra.EverydayReflexes.moment(ich, *a)
    d.reflexes.on_learned = lambda *a: ra.EverydayReflexes.core_learned(ich, *a)
    return gerufen


def test_beim_ersten_lauf_der_ging_kommt_gelernt_mit_den_versuchen_und_steht_im_protokoll(d):
    """17:47 bis 18:20 auf dem PC des Nutzers: vier Läufe ohne Üben, drei gespeicherte, drei Übungsrunden, und "gelernt" kam nie. In jener Fassung rief ihn ein Lauf ohne Üben gar nicht, und im Protokoll stand nichts davon."""
    gerufen = _mit_addons(d)
    laufe(d)
    assert [g["was"] for g in gerufen] == ["gelernt"] and gerufen[0]["versuche"] == [1.0]
    assert [z[1] for z in d.zeilen if z[0] == "reflex_moment"] == [{"was": "gelernt", "zeigt": "Add-on", "versuche": 1}]
    laufe(d)
    assert len(gerufen) == 1  # er kann es schon


@pytest.mark.parametrize("ende", ["stopp", "maus"])
def test_hielt_man_ihn_beim_ersten_mal_an_kommt_gelernt_trotzdem(d, monkeypatch, ende):
    gerufen, echt = _mit_addons(d), d.reflexes._let_run
    monkeypatch.setattr(d.reflexes, "_let_run", lambda *a, **k: setattr(v := echt(*a, **k), "ending", ende) or v)
    with pytest.raises((errors.Stopped, errors.MouseTaken)):
        laufe(d)
    assert [g["was"] for g in gerufen] == ["gelernt"] and not [p for p in d.stage.post if p.get("was") == "kann"]


def test_rechnet_das_ueben_die_punkte_selbst_aus_bleibt_es_auf_der_karte_je_sekunde():
    """Sonst stünde während einer Runde "0 Punkte" da und erst am Schluss eine Zahl."""
    runden = [N(hands=20, effective=10, points=2.0, is_derived=True), N(hands=50, effective=40, points=7.5, is_derived=True)]
    z = reflex_signs.ReflexSigns(N(reflexes=N(practising={"versuche": runden})))
    assert z._counted({"was": "versuch", "nr": 2, "punkte": 7.5}) == {"was": "versuch", "nr": 2, "punkte": None, "je_s": 7.5, "haende": 50, "treffer": 40}
    assert z._counted({"was": "versuch", "nr": 3, "punkte": None, "zaehlt": False}) == {"was": "versuch", "nr": 3, "punkte": None, "zaehlt": False}  # zählt die Runde nicht, gehören die Zahlen der letzten nicht zu ihr
    davor = z._counted({"was": "uebt", "form": "punkte", "davor": [{"punkte": 2.0}, {"punkte": 7.5}]})["davor"]
    assert [(x["punkte"], x["je_s"]) for x in davor] == [(None, 2.0), (None, 7.5)]


@pytest.mark.parametrize("bogen, ziel, verloren", [
    (dict(ending="steht", why="knopf", grips={"a": 0, "b": 1}), None, True), (dict(ending="steht", why="ersetzt", points=96.0), 1000, True),
    (dict(ending="steht", why="knopf", points=1000.0), 1000, False), (dict(ending="steht", why="knopf", grips={"a": 0}), None, False),  # am Ziel: gewonnen
    (dict(ending="steht", why="knopf", points=96.0), None, False), (dict(ending="zeit", points=96.0), 1000, False), (dict(ending="steht", why="bild_steht", points=96.0), 1000, False),  # ein Stand, die Zeit war um, oder es ist nicht sicher
])
@pytest.mark.parametrize("form", ["griffe", "punkte"])
def test_eine_verlorene_partie_kommt_als_verloren_auf_die_karte(bogen, ziel, verloren, form):
    v = R.Outcome(**bogen)
    z = reflex_signs.ReflexSigns(N(reflexes=N(practising={"versuche": [v], "entwurf": {"titel": "Minen", "ziel": ziel}})))
    assert (z._counted({"was": "versuch", "nr": 1}).get("verloren") is True) == verloren
    assert [x.get("verloren", False) for x in z._counted({"was": "uebt", "titel": "Minen", "form": form, "davor": [{"sekunden": 3.0}]})["davor"]] == [verloren]
    v.verloren = True  # sagt es die Messung selbst, gilt das
    assert z._counted({"was": "versuch", "nr": 1})["verloren"] is True


def test_was_er_schon_konnte_aber_nie_zeigte_wird_beim_naechsten_ganzen_lauf_nachgeholt(d, tmp_path):
    """Sein WebGrid lernte er in einer Fassung ohne diesen Augenblick, und er steht als gekonnt in der Sammlung. Ohne Nachholen käme die Karte dort nie."""
    laufe(d)
    r = d.reflexes.find("WebGrid")
    assert r["kann"] and r["gefeiert"]
    del r["gefeiert"]
    alt = R.Reflexes._read_entry(json.loads(json.dumps(r)))  # so liegt er auf seinem PC
    assert alt["gefeiert"] is False
    d.reflexes.all_reflexes = {alt["name"]: alt}
    gerufen = _mit_addons(d)
    werkzeug = R.ReflexTool(sw.werkzeuge(d.world), d.reflexes)
    werkzeug.do("laufen", "WebGrid", hoechstens_s=1)
    assert [g["was"] for g in gerufen] == ["gelernt"] and gerufen[0]["versuche"] == [1.0]
    werkzeug.do("laufen", "WebGrid", hoechstens_s=1)
    laufe(d)
    assert len(gerufen) == 1  # einmal genügt
    assert R.Reflexes._read_entry(json.loads(json.dumps(d.reflexes.find("WebGrid"))))["gefeiert"] is True


def test_ohne_add_on_holt_nach_einem_stopp_der_naechste_lauf_den_stern_nach(d, monkeypatch):
    echt = d.reflexes._let_run
    with monkeypatch.context() as m:
        m.setattr(d.reflexes, "_let_run", lambda *a, **k: setattr(v := echt(*a, **k), "ending", "stopp") or v)
        with pytest.raises(errors.Stopped):
            laufe(d)
    assert not [p for p in d.stage.post if p.get("was") == "kann"] and not d.reflexes.find("WebGrid").get("gefeiert")
    assert [p for p in laufe(d) if p.get("was") == "kann"]


def test_seine_bisherigen_versuche_als_reihe(d):
    reihe = lambda *v, ziel=None: d.reflexes._so_far({"versuche": list(v), "ziel": ziel})  # noqa: E731
    assert reihe({"punkte": 5}, {"punkte": 10}) == [.5, 1.0] and reihe({"punkte": None, "griffe": [0, 1]}, {"punkte": None, "griffe": [0, 0]}) == [.5, 1.0]
    assert reihe() == [1.0] and reihe({"punkte": "viel"}) == [1.0]
