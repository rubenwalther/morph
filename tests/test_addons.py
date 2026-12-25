"""Add-ons (addons.py): welche Ordner gelten, was ein kaputtes, stummes oder hängendes anrichtet (nichts), wann ein Moment kommt, und dass "Stopp" alles beendet. Der Kindprozess ist hier eine Attrappe
ohne Fenster (addon_attrappe.py); mit dem echten Wirt und den echten Seiten: test_addons_seite.py. Die Uhr stellt der Test."""
import json
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import addons as ad  # noqa: E402
from dirigent import arbeitsplatz, buehne, einstellungen, konfig, werkzeuge  # noqa: E402
from test_alltag import bau  # noqa: E402,F401

BEFEHL = [sys.executable, str(Path(__file__).parent / "addon_attrappe.py")]
GUT = {"id": "x", "vertrag": 1, "name": {"de": "Probe", "en": "Trial"}, "satz": {"de": "Ein Satz.", "en": "A sentence."}, "art": "moment", "anlass": "Lösung gefunden", "hoechstens": "einmal je Auftrag", "dauer_s": 5,
       "braucht": ["figur"], "regler": [{"id": "staerke", "name": {"de": "Stärke", "en": "Strength"}, "werte": [{"de": "leise", "en": "subtle"}, {"de": "laut", "en": "loud"}], "standard": 1}]}


def ordner(wurzel, id_, seite="gut", **anders):
    o = wurzel / id_
    o.mkdir(parents=True)
    (o / "addon.json").write_text(json.dumps({**GUT, "id": id_, **anders}), encoding="utf-8")
    (o / "index.html").write_text(seite, encoding="utf-8")
    return o


class Uhr:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


def bis(was, s=8.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        if w := was():
            return w
        time.sleep(0.01)
    raise AssertionError("kam nicht")


@pytest.fixture
def halter(tmp_path):
    """Ein Hauptprogramm, so weit die Add-ons es kennen: ruhig, niemand redet, tippt oder schaut."""
    uhr, wurzel, gesendet, tasten = Uhr(), tmp_path / "addons", [], [0]
    wurzel.mkdir()
    zeilen = []
    horcher = N(uhr=uhr, _dauernd=object(), ton="still", seit=lambda wann: (horcher.ton, ""))
    d = N(protokoll=N(schreibe=lambda art, **m: zeilen.append((art, m))), k=konfig.Konfig({"buehne": {}}, konfig.Regeln()), freigabe=N(offen=False, horcher=horcher), figur=N(zuletzt="idle", zustand=lambda: d.figur.zuletzt), redet_er=lambda: False,
          beschaeftigt=lambda: False, blasen=[], gesagt=[], buehne=N(sende=gesendet.append, pid={11}, schirm={"links": 0, "oben": 0, "breite": 1920, "hoehe": 1080}), _spiel=False, ohr=N(zuhoeren=N(is_set=lambda: True)),
          haende=N(monitore=lambda: [{"bereich": (0, 0, 1920, 1080), "arbeit": (0, 0, 1920, 1040)}, {"bereich": (1920, 0, 3840, 1080), "arbeit": (1920, 0, 3840, 1040)}], arbeitsfenster=lambda: d.vorn, welt=N(eingaben=lambda: N(tasten=tasten[0]))), vorn=(5, 100, 80, 1100, 800))
    d.blase, d.mund = lambda t, rot=False: d.blasen.append(t), N(sage=d.gesagt.append)
    a = ad.Addons(d, tmp_path / "addons.json", wurzel, BEFEHL, uhr, lambda: 1_700_000_000.0 + uhr.t)
    h = N(a=a, d=d, uhr=uhr, wurzel=wurzel, gesendet=gesendet, tasten=tasten, zeilen=zeilen, horcher=horcher)

    def dazu(id_, **kw):
        ordner(wurzel, id_, **kw)
        a._liste_um = -1e9
        return a.finde(id_)

    def takt(s=0.1, mal=1):
        for _ in range(mal):
            uhr.t += s
            a.pruefe()
    h.dazu, h.takt, h.erhalten = dazu, takt, lambda id_: [json.loads(z) for z in (wurzel / id_ / "erhalten.jsonl").read_text(encoding="utf-8").splitlines()] if (wurzel / id_ / "erhalten.jsonl").exists() else []
    yield h
    a.halt()
    schluss = time.monotonic() + 3
    while time.monotonic() < schluss and any(t.name.startswith("addon-") for t in threading.enumerate()):
        time.sleep(0.02)


# -- Welche Ordner gelten -------------------------------------------------------------------------------------------------------------------------------
def test_die_mitgelieferten_gelten_und_haben_alle_ein_bild():
    gut, schlecht = ad.alle()
    assert {a.id for a in gut} == {"fokus", "arbeitsplatz", "schwarzes-loch", "goldnaht", "loesung", "reflex", "reflex-aurora", "ordnerblick"} and not schlecht
    assert all(a.grund and (a.ordner / "vorschau.png").is_file() and len(a.regler) <= 3 for a in gut)
    for a in gut:
        for t in (*a.name.values(), *a.satz.values()):
            assert "ß" not in t and "–" not in t and "—" not in t


def test_in_keiner_seite_steckt_etwas_vom_netz_und_nichts_wird_markup():
    for a in ad.alle()[0]:
        html = (a.ordner / "index.html").read_text(encoding="utf-8")
        for wort in ("http://", "https://", "innerHTML", "localStorage", "fetch(", "XMLHttpRequest", "WebSocket", "eval("):
            assert wort not in html, (a.id, wort)


def test_anlass_und_haeufigkeit_auch_in_den_worten_des_design_chats_und_zweisprachig(tmp_path):
    """Seine addon.json gelten, wie sie kommen."""
    for i, (satz, kurz) in enumerate(ad.AUCH.items()):
        ordner(tmp_path, f"a{i}", anlass={"de": satz, "en": "whenever"}, hoechstens={"de": "jedes Mal, aber nie zwei übereinander", "en": "every time, never two at once"}, braucht=["was", "eintraege", "gesamt"])
        a = ad.lies(tmp_path / f"a{i}")
        assert a.grund == ad.ANLAESSE[kurz][0]
    stand = ad.Stand(tmp_path / "s.json")
    stand.gezeigt(a, "x", 100.0)
    assert not stand.schon_genug(a, "x", 101.0)  # "jedes Mal" bleibt jedes Mal
    x = ad.fuer_seite(stand, tmp_path)[0]
    assert x["anlass"]["en"] == "whenever" and x["hoechstens"]["en"].startswith("every time")
    loch = ad.lies(ad.WURZEL / "schwarzes-loch")
    stand.gezeigt(loch, "Analysis", 100.0)
    assert stand.schon_genug(loch, "Analysis", 1e6) and not stand.schon_genug(loch, "Physik", 101.0)
    stand.stelle(loch, "oft", 1)
    assert not stand.schon_genug(loch, "Analysis", 101.0)


@pytest.mark.parametrize("kaputt", [{"vertrag": 2}, {"id": "anders"}, {"name": None}, {"satz": {"en": "only"}}, {"art": "virus"}, {"dauer_s": -1}, {"dauer_s": True}, {"braucht": "alles"}, {"regler": [1]}, {"regler": GUT["regler"] * 4},
                                    {"regler": [{**GUT["regler"][0], "standard": 9}]}, {"regler": [{**GUT["regler"][0], "werte": []}]}, {"name": {"de": "x" * 500}}, {"name": {"de": "a\nb"}}])
def test_ein_kaputter_ordner_erscheint_nicht_und_stoert_nicht(tmp_path, kaputt):
    ordner(tmp_path, "gut-1")
    ordner(tmp_path, "schlecht", **kaputt)
    gut, schlecht = ad.alle(tmp_path)
    assert [a.id for a in gut] == ["gut-1"] and list(schlecht) == ["schlecht"]


def test_auch_kein_json_keine_seite_und_fremde_dateien_stoeren_nicht(tmp_path):
    ordner(tmp_path, "gut-1")
    (tmp_path / "leer").mkdir()
    (tmp_path / "Gross Geschrieben").mkdir()
    (tmp_path / "datei.txt").write_text("x")
    for id_, text in (("krumm", "{"), ("liste", "[]"), ("tief", "[" * 100_000), ("riesig", " " * 70_000)):
        (tmp_path / id_).mkdir()
        (tmp_path / id_ / "addon.json").write_text(text)
        (tmp_path / id_ / "index.html").write_text("x")
    (ordner(tmp_path, "ohne-seite") / "index.html").unlink()
    if hasattr(os, "symlink"):
        o = ordner(tmp_path, "verweist") / "index.html"
        o.unlink()
        o.symlink_to(tmp_path / "datei.txt")
    assert [a.id for a in ad.alle(tmp_path)[0]] == ["gut-1"] and ad.alle(tmp_path / "gibtsnicht") == ([], {})


def test_ein_neuer_ordner_laeuft_ohne_eine_zeile_code(halter):
    """Mit einem bekannten Anlass: Er steht in den Einstellungen, im Werkzeug für Claude, und kommt, wenn es geschieht. Ohne: Er ist zu sehen, tut aber nichts."""
    h = halter
    h.dazu("haeutung", anlass="Neue Fassung", hoechstens="jedes Mal")
    h.dazu("ruhe", art="funktion", anlass="auf Zuruf", wofuer="wenn er Ruhe will", braucht=["fenster", "ende"])
    h.dazu("ratlos", anlass="Vollmond")
    h.dazu("zukunft", anlass="auf Zuruf", braucht=["gedankenlesen"])
    seite = {x["id"]: x for x in ad.fuer_seite(h.a.stand, h.wurzel)}
    assert seite["haeutung"]["an"] and seite["haeutung"]["anlass"]["de"].startswith("Wenn er zum ersten Mal") and not seite["ratlos"]["geht"] and not seite["zukunft"]["an"]
    assert "ruhe (wenn er Ruhe will. Regler: staerke: leise, laut)" in ad.werkzeug(h.a)["description"] and "zukunft (" not in ad.werkzeug(h.a)["description"]
    assert h.a.anlass("fassung", {"von": "1", "nach": "2"}) and not h.a.anlass("gibtsnicht")
    h.takt(0.5, 3)
    assert "haeutung" in h.a.laeufe
    with pytest.raises(ValueError, match="noch keinen Anlass"):
        h.a.tu("los", "ratlos")


# -- Was kaputt sein kann --------------------------------------------------------------------------------------------------------------------------------
def test_ein_gesundes_bekommt_zuerst_die_lage_dann_die_regler_dann_los(halter):
    h = halter
    a = h.dazu("ruhe", art="funktion", anlass="auf Zuruf", braucht=["fenster", "ende"], dauer_s=0)
    assert "20 Minuten" in h.a.los(a, 20)
    h.a.wo(1500.0, 500.0, 36.0)
    n = bis(lambda: (e := h.erhalten("ruhe")) and any(x["art"] == "los" for x in e) and e)
    assert [x["art"] for x in n if x["art"] != "schirme"][:4] == ["start", "lage", "regler", "los"]
    assert next(x for x in n if x["art"] == "los")["daten"] == {"fenster": {"x": 100, "y": 80, "w": 1000, "h": 720}, "ende_s": 1200, "ganz_s": 1200} and next(x for x in n if x["art"] == "regler")["werte"] == {"staerke": 1}
    assert n[0]["ueber"] is False and next(x for x in n if x["art"] == "schirme") == {"art": "schirme", "liste": [[0, 0, 1920, 1080]], "buehne": [11]}
    h.d.vorn = (6, 200, 90, 900, 700)
    h.takt(0.3)
    assert bis(lambda: [x for x in h.erhalten("ruhe") if x["art"] == "neu"])[-1]["daten"] == {"fenster": {"x": 200, "y": 90, "w": 700, "h": 610}}


@pytest.mark.parametrize("wie, grund", [("fehler", "Boom"), ("stirbt", "Prozess endete"), ("stumm", "keine Antwort"), ("nie", "keine Antwort"), ("haengt", "keine Antwort")])
def test_kaputt_stumm_oder_haengend_wird_es_beendet_und_ausgeschaltet(halter, wie, grund):
    h = halter
    a = h.dazu("krank", seite=wie, art="funktion", anlass="auf Zuruf", dauer_s=0)
    h.a.los(a)
    lauf = h.a.laeufe["krank"]
    bis(lambda: lauf._da or not lauf.laeuft)
    if wie == "fehler":
        bis(lambda: not lauf.laeuft)
    bis(lambda: h.takt(0.4) or "krank" not in h.a.laeufe)
    assert grund in h.a.stand.kaputt(a) and len(h.a.stand.kaputt(a)) <= 200 and not h.a.an(a) and all(z.isprintable() for z in h.a.stand.kaputt(a))
    assert any("ausgeschaltet" in b for b in h.d.blasen)
    p = lauf.prozess
    bis(lambda: p.poll() is not None, 4)  # auch das hängende ist wirklich weg
    assert not h.a.zu_sehen and h.gesendet[-1] == {"art": "wo", "an": False, "platz": False}
    h.a.tu("an", "krank")  # "Nochmals versuchen"
    assert h.a.an(a) and not h.a.stand.kaputt(a)


def test_ein_langsamer_pc_macht_kein_addon_kaputt_und_ruhezustand_auch_nicht(halter):
    h = halter
    a = h.dazu("traege", seite="langsam", art="funktion", anlass="auf Zuruf", dauer_s=0)
    h.a.los(a)
    bis(lambda: h.erhalten("traege"))
    h.takt(3600)  # der PC schlief eine Stunde: Gezählt wird nur, was die Schleife selbst erlebt
    assert "traege" in h.a.laeufe
    h.takt(0.5, 100)
    assert "traege" not in h.a.laeufe and h.a.an(a)


def test_was_es_sagt_ist_nie_ein_befehl_und_nie_ein_anderer_prozess(halter):
    h = halter
    a = h.dazu("falsch", seite="luegt", art="funktion", anlass="auf Zuruf", dauer_s=0)
    h.a.los(a)
    lauf = h.a.laeufe["falsch"]
    bis(lambda: lauf.zustand == "laeuft")
    h.takt(0.4, 5)
    assert 1 not in lauf.nummern and len(lauf.nummern) == 1 and lauf.laeuft  # sonst beendete er später einen fremden Prozess
    sieb = ad.Sieb(uhr := Uhr())
    assert sieb('ADDON:{"art":"pid","pid":1}') is None and sieb("ADDON:[") is None and sieb('{"art":"bereit"}') is None and sieb('ADDON:{"art":"bereit"}') == {"art": "bereit"} and sieb('ADDON:{"art":"bereit"}') is None
    assert sieb('ADDON:{"art":"lebt"}') and not sieb('ADDON:{"art":"lebt"}')
    uhr.t += 1
    assert sieb('ADDON:{"art":"lebt"}') and sieb('ADDON:{"art":"fehler","text":"' + "x" * 900 + '"}')["text"] == "x" * 200


def test_der_prozess_bekommt_keine_schluessel(halter, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "geheim")
    monkeypatch.setenv("GITHUB_TOKEN", "geheim")
    gesehen = {}
    monkeypatch.setattr(ad.subprocess, "Popen", lambda *a, **kw: gesehen.update(kw) or (_ for _ in ()).throw(OSError("nein")))
    halter.a.los(halter.dazu("ruhe", art="funktion", anlass="auf Zuruf"))
    bis(lambda: gesehen)
    assert "geheim" not in gesehen["env"].values()
    bis(lambda: halter.takt() or not halter.a.laeufe)
    assert halter.a.stand.kaputt(halter.a.finde("ruhe")) == ""


# -- Stopp -----------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wie", ["gut", "haengt", "langsam"])
def test_stopp_beendet_sofort_auch_ein_haengendes_und_wartet_selbst_nie(halter, wie):
    h = halter
    a = h.dazu("ruhe", seite=wie, art="funktion", anlass="auf Zuruf", braucht=["ende"], dauer_s=0)
    h.a.los(a, 30)
    lauf = h.a.laeufe["ruhe"]
    bis(lambda: lauf.prozess)
    h.uhr.t += 600
    t = time.monotonic()
    assert h.a.halt() and time.monotonic() - t < 0.1 and not h.a.laeufe and not h.a.zu_sehen
    bis(lambda: lauf.prozess.poll() is not None, 3)
    assert "Zuletzt angehalten: ruhe, es blieben 20 Minuten" in h.a.tu("liste")
    assert not h.a.halt()


def test_stopp_escape_und_ausschalten_im_hauptprogramm(bau, tmp_path, monkeypatch):  # noqa: F811
    d = bau()
    d.buehne.pid, ruf = set(), []
    assert konfig.addons_an(d.k) and d.addons is None
    monkeypatch.setattr(konfig, "datenordner", lambda: tmp_path)
    d.addons_stellen()
    assert "addon" in werkzeuge.EIGENE_NAMEN and any(w.get("name") == "addon" for w in werkzeuge.WERKZEUGE) and d.buehne.bei_wo == d.addons.wo
    monkeypatch.setattr(d.addons, "halt", lambda grund="stopp": ruf.append(grund))
    d.notstopp()
    assert ruf == ["stopp"]
    d.k.werte["addons"] = {"an": False}
    d.addons_stellen()
    assert d.addons is None and d.werkzeuge.addons is None and "addon" not in werkzeuge.EIGENE_NAMEN and not any(w.get("name") == "addon" for w in werkzeuge.WERKZEUGE)
    with pytest.raises(werkzeuge.FalscheEingabe):
        d.werkzeuge._w_addon("liste")


def test_ausgeschaltet_wird_nichts_davon_geladen():
    import subprocess
    aus = subprocess.run([sys.executable, "-c", "import sys; from dirigent import __main__, appfenster, fuerapp; print([m for m in sys.modules if m in ('dirigent.addons', 'dirigent.arbeitsplatz')], appfenster.addons_liste({'addons': {'an': False}}))"],
                         capture_output=True, text=True, cwd=konfig.WURZEL)
    assert aus.stdout.strip().endswith("[] []"), aus.stdout + aus.stderr


# -- Wann ein Moment kommt ------------------------------------------------------------------------------------------------------------------------------
STOERT = {"redet": lambda h: setattr(h.d.figur, "zuletzt", "listening"), "redet ohne Taste": lambda h: setattr(h.d, "redet_er", lambda: True), "karte": lambda h: setattr(h.d.freigabe, "offen", True), "arbeitet": lambda h: setattr(h.d, "beschaeftigt", lambda: True),
          "spricht": lambda h: setattr(h.d.figur, "zuletzt", "speaking"), "video": lambda h: setattr(h.horcher, "ton", "ton"), "ton unbekannt": lambda h: setattr(h.horcher, "ton", "unbekannt"), "vollbild": lambda h: setattr(h.d, "vorn", (5, 0, 0, 1920, 1080)),
          "spiel": lambda h: setattr(h.d, "_spiel", True)}


@pytest.mark.parametrize("was", STOERT)
def test_ein_moment_kommt_nie_waehrend_er_redet_schaut_oder_eine_karte_wartet(halter, was):
    h = halter
    a = h.dazu("glanz")
    STOERT[was](h)
    assert h.a.anlass("loesung", {"versuche": [0, 1]}, "Tetris")
    h.takt(1, 10)
    assert not h.a.laeufe
    h.takt(1, 20)
    assert not h.a._wartet and ("addon_ausgefallen" in [z[0] for z in h.zeilen]) and not h.a.stand.schon_genug(a, "Tetris", h.a.wanduhr())  # es fiel aus und zählt nicht


def test_beim_tippen_wartet_er_und_kommt_danach(halter):
    h = halter
    h.dazu("glanz")
    h.takt()
    h.a.anlass("loesung", {}, "a")
    for _ in range(5):
        h.tasten[0] += 1
        h.takt(0.5)
    assert not h.a.laeufe
    h.takt(0.5, 7)
    assert "glanz" in h.a.laeufe
    h.tasten[0] += 1  # er tippt weiter: weg damit
    h.takt()
    assert not h.a.laeufe


def test_bei_ausgeschaltetem_mikrofon_hoert_er_dafuer_kurz_selbst_hin(halter):
    """Ohne Mikrofon ruht der Horcher, der beim Nutzer sonst immer läuft. Wüsste er dann nie, ob ein Video läuft, käme nie ein Moment."""
    h, an = halter, []

    class Kurz:
        uhr, ton = staticmethod(h.uhr), "still"
        def seit(self, wann): return ("unbekannt" if h.uhr() - an[0] < ad.TON_S else self.ton), ""
        def waehrend(self):
            import contextlib
            an.append(h.uhr())
            return contextlib.nullcontext()
    h.d.ohr.zuhoeren.is_set, h.horcher.ton, h.d.horcher_bauen = lambda: False, "unbekannt", Kurz
    h.dazu("glanz")
    h.a.anlass("loesung", {}, "a")
    bis(lambda: an)
    h.takt(0.5, 6)
    assert not h.a.laeufe
    h.takt(0.5, 4)
    assert "glanz" in h.a.laeufe


def test_musik_stoert_nicht_und_eine_funktion_bleibt_beim_tippen_und_reden(halter):
    h = halter
    h.horcher.ton = "musik"
    h.dazu("glanz")
    a = h.dazu("ruhe", art="funktion", anlass="auf Zuruf", dauer_s=0)
    h.a.anlass("loesung", {}, "a")
    h.takt(0.5, 3)
    assert "glanz" in h.a.laeufe
    h.a.halt()
    h.a.los(a)
    h.d.figur.zuletzt = "listening"
    h.tasten[0] += 3
    h.takt()
    assert "ruhe" in h.a.laeufe
    h.d.figur.zuletzt = "idle"
    h.a.anlass("loesung", {}, "b")
    h.takt(1, 30)
    assert list(h.a.laeufe) == ["ruhe"]  # solange Fokus läuft, bleibt es ruhig


def test_hoechstens_so_oft_wie_es_dasteht(halter):
    h = halter
    je, tag, oft = h.dazu("je"), h.dazu("tag", hoechstens="einmal am Tag", anlass="neue Fassung"), h.dazu("oft", anlass="langer Auftrag fertig", regler=[{"id": "wie-oft", "name": {"de": "Wie oft"}, "werte": [{"de": "jedes Mal"}, {"de": "einmal in der Woche"}], "standard": 0}])

    def einmal(grund, ding=""):
        da = h.a.anlass(grund, {}, ding)
        h.takt(0.5, 3)
        da = da and bool(h.a.laeufe)
        h.a.halt()
        return da
    assert einmal("loesung", "Tetris") and not einmal("loesung", "Tetris") and einmal("loesung", "Fenster ordnen")
    assert einmal("fassung") and not einmal("fassung")
    h.uhr.t += 86400
    assert einmal("fassung") and einmal("lang") and einmal("lang")
    h.a.stelle(oft, "wie-oft", 1)
    assert not einmal("lang")
    h.a.schalte(je, False)
    assert not einmal("loesung", "neu") and h.a.an(tag)
    assert "Tetris" not in h.a.stand.pfad.read_text(encoding="utf-8")  # wovon es handelte, steht nur als Kennung da


def test_ansehen_geht_auch_wenn_es_aus_ist_und_endet_von_selbst(halter):
    h = halter
    a = h.dazu("glanz", seite="kurz")
    h.a.schalte(a, False)
    assert h.a.ansehen(a) == "" and h.a.laeufe["glanz"].probe
    bis(lambda: h.takt() or not h.a.laeufe)
    assert not h.a.stand.kaputt(a) and [x["art"] for x in h.erhalten("glanz") if x["art"] in ("probe", "los")] == ["probe"]
    h.d.freigabe.offen = True
    assert h.a.ansehen(a) and not h.a.laeufe


def test_fokus_endet_nach_der_zeit_und_sagt_es_einmal(halter):
    h = halter
    a = h.dazu("ruhe", art="funktion", anlass="auf Zuruf", braucht=["ende"], dauer_s=0, regler=[{"id": "dauer", "name": {"de": "Wie lange"}, "werte": [{"de": "15 min"}, {"de": "60 min"}], "standard": 0}])
    h.a.tu("los", "ruhe")
    bis(lambda: h.a.laeufe["ruhe"].zustand == "laeuft")
    for _ in range(14):
        h.uhr.t += 60
        h.a.laeufe["ruhe"]._still = 0.0
        h.a.pruefe()
    assert h.a.laeufe and not h.d.gesagt
    h.uhr.t += 61
    h.a.pruefe()
    assert h.d.gesagt == ["Die 15 Minuten sind um."]
    assert bis(lambda: [x for x in h.erhalten("ruhe") if x["art"] == "neu"])[-1]["daten"] == {"ende_s": 0}  # das Licht geht selbst wieder auf
    h.takt(0.5, 10)
    assert not h.a.laeufe and len(h.d.gesagt) == 1


# -- Woran er die seltenen erkennt -------------------------------------------------------------------------------------------------------------------------
def ergebnis(art="fertig", text="Erledigt.", s=90.0, runden=12): return N(art=art, text=text, sekunden=s, runden=runden)


def test_der_riss_kommt_nur_bei_wirklichem_scheitern_und_heilt_beim_selben_auftrag(halter):
    h, gab = halter, []
    h.a.anlass = lambda grund, daten=None, ding="": gab.append((grund, daten))
    satz = "Exportier die Präsentation als Video in den Ordner Kurs"
    h.a.auftrag_ende(ergebnis("fertig", "Das konnte ich nicht finden.", 9.0, 2), satz)  # ein kurzer Fehler
    h.a.auftrag_ende(ergebnis("gestoppt", "Notstopp"), satz)
    h.a.auftrag_ende(ergebnis("fehler", "Dein Kontingent ist gerade aufgebraucht."), satz)
    h.a.auftrag_ende(ergebnis("fertig", "Welchen Ordner meinen Sie?"), satz)
    assert not gab
    h.a.auftrag_ende(ergebnis("grenze", "Ich trete auf der Stelle."), satz)
    assert gab[0][0] == "naht" and gab[0][1]["was"] == "riss"
    h.a.auftrag_ende(ergebnis(s=5, runden=2), "Wie spät ist es")
    assert len(gab) == 1
    h.a.auftrag_ende(ergebnis(s=20, runden=4), "Bitte nochmal die Präsentation als Video exportieren in den Ordner Kurs, exportier")
    assert gab[1][1] == {"was": "heilt", "kennung": gab[0][1]["kennung"]}
    h.a.auftrag_ende(ergebnis(s=20, runden=4), satz)
    assert len(gab) == 2  # eine Naht heilt einmal
    assert "räsentation" not in h.a.stand.pfad.read_text(encoding="utf-8")


def test_loesung_nennt_die_wege_die_er_wirklich_versuchte(halter):
    h, gab = halter, []
    h.a.anlass = lambda grund, daten=None, ding="": gab.append((grund, daten))
    h.a.weg("klick_element", {"name": "Neu verbinden"}, False)
    h.a.weg("klick", {"was": "Einstellungen"}, True)
    h.a.weg("folge", {"schritte": [{"tu": "tippe", "was": "mein geheimer Text"}, {"tu": "klick", "was": "Treiber laden"}]}, False)
    h.a.weg("type", {"text": "auch geheim"}, False)
    h.a.weg("webseite", {"url": "https://www.hilfe.example/drucker?id=77"}, True)
    h.a.auftrag_ende(ergebnis(), "Bring den Drucker zum Laufen")
    assert gab[0][0] == "loesung" and gab[0][1]["wege"] == [{"name": "Neu verbinden", "ging": False}, {"name": "Treiber laden", "ging": False}, {"name": "hilfe.example", "ging": True}]
    h.a.neuer_auftrag()
    h.a.auftrag_ende(ergebnis(), "Öffne den Rechner")
    assert len(gab) == 1


def test_beim_ordner_sieht_er_wie_weit_es_ist(halter):
    h = halter
    h.dazu("loch", anlass="Ordner gelesen", hoechstens="einmal je Ordner")
    h.d.beschaeftigt = lambda: True  # Claude antwortet dabei noch: Dieser Moment wartet nicht, bis alles vorbei ist
    o = N(fertig=False, an_ist=True, name="Analysis", pfad=Path("/x/Analysis"), gefunden=40, dateien={}, nicht={}, seiten=[])
    h.a.ordner(o)
    h.takt()
    bis(lambda: h.a.laeufe["loch"].zustand == "laeuft")
    o.dateien = {str(i): 1 for i in range(12)}
    h.takt(0.3)
    o.fertig = True
    h.a.ordner(o)
    klein = N(fertig=False, an_ist=True, name="Klein", pfad=Path("/x/Klein"), gefunden=3, dateien={}, nicht={}, seiten=[])
    n = bis(lambda: [x["daten"] for x in h.erhalten("loch") if x["art"] == "neu" and x["daten"].get("fertig")])
    assert n[-1]["gelesen"] == 12 and any(x["daten"].get("gelesen") == 12 and not x["daten"].get("fertig") for x in h.erhalten("loch") if x["art"] == "neu")
    h.a.halt()
    h.a.ordner(klein)
    h.takt(1, 3)
    assert not h.a.laeufe  # drei Dateien sind kein schwarzes Loch


# -- Für Claude ------------------------------------------------------------------------------------------------------------------------------------------
def test_claude_kann_jedes_schalten_und_stellen(halter):
    h = halter
    a = h.dazu("glanz")
    assert h.a.tu("aus", "Probe").startswith("OK") and not h.a.an(a) and h.a.tu("an", "GLANZ").startswith("OK") and h.a.an(a)
    assert "jetzt «leise» (vorher «laut»)" in h.a.tu("stellen", "glanz", regler="Stärke", wert="weniger") and h.a.stand.werte(a) == {"staerke": 0}
    assert "«laut»" in h.a.tu("stellen", "glanz", wert="loud") and "*laut" in h.a.tu("liste")
    for falsch in (dict(tu="los", id="glanz"), dict(tu="an", id="nix"), dict(tu="stellen", id="glanz", regler="farbe", wert="rot"), dict(tu="stellen", id="glanz", regler="staerke", wert="ganz viel")):
        with pytest.raises(ValueError):
            h.a.tu(**falsch)
    assert h.a.tu("halt") == "Es lief gerade keines."


def test_der_schalter_in_den_einstellungen_kommt_an_auch_ohne_hauptprogramm(tmp_path, monkeypatch):
    from dirigent import appfenster as f
    monkeypatch.setattr(konfig, "datenordner", lambda: tmp_path)
    js, kern = [], [False]
    v = f.Vermittler(lambda art, daten: kern[0], lambda *a: None, lambda: {}, lambda ms, tut: tut())
    v.js, v.bereit = js.append, True
    v.von_seite('APP:{"art":"tu","was":"addon","id":"fokus","tat":"aus","regler":"","wert":0}')
    v.von_seite('APP:{"art":"tu","was":"addon","id":"fokus","tat":"regler","regler":"staerke","wert":2}')
    fokus = next(a for a in js[-1]["liste"] if a["id"] == "fokus")
    assert js[-1]["art"] == "addons" and not fokus["an"] and fokus["regler"][0]["wert"] == 2 and fokus["bild"].endswith("fokus/vorschau.png")
    v.von_seite('APP:{"art":"tu","was":"addon","id":"fokus","tat":"ansehen","regler":"","wert":0}')
    assert any(n["art"] == "meldung" for n in js)
    vorher = len(js)
    v.von_seite('APP:{"art":"tu","was":"addon","id":"fokus","tat":"loeschen","regler":"","wert":0}')
    assert [n["art"] for n in js[vorher:]] == [] or js[-1]["art"] != "addons"
    web = konfig.WURZEL / "dirigent" / "web"
    assert f.darf_laden(ad.WURZEL / "fokus" / "vorschau.png", web) and f.darf_laden(web / "app" / "app.css", web)
    assert not f.darf_laden(ad.WURZEL / "fokus" / "index.html", web) and not f.darf_laden(ad.WURZEL / ".." / "einstellungen.privat.toml", web) and not f.darf_laden(Path("/etc/vorschau.png"), web)


def test_wo_die_figur_ist_sagt_die_buehne_in_echten_pixeln():
    assert buehne.lies_wo('{"x":100,"y":50,"r":36,"dpr":1.5}', 1920, 0) == (2070.0, 75.0, 54.0) and buehne.lies_wo('{"art": "wo", "x": 1, "y": 2, "r": 3}') == (1.0, 2.0, 3.0)
    assert buehne.lies_wo('{"art": "klick", "x": 1, "y": 2, "r": 3}') is None and buehne.lies_wo('{"x": "a"}') is None and buehne.lies_wo('{"x":1e99,"y":0,"r":1}') is None


# -- Arbeitsplatz merken -----------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("prozess, gemerkt, jetzt, ja", [
    ("winword.exe", "Bericht.docx - Word", "Bericht.docx - Word", True), ("winword.exe", "Bericht.docx - Word", "*Bericht.docx - Word", True), ("acrobat.exe", "Blatt 3.pdf - Adobe", "Blatt 4.pdf - Adobe", False),
    ("chrome.exe", "Posteingang - Chrome", "(3) Posteingang - Chrome", True), ("chrome.exe", "Kursportal - Chrome", "Lasagne - Chrome", False), ("spotify.exe", "Lied A - Band", "Lied B - Andere", True)])
def test_ob_ein_fenster_noch_dasselbe_zeigt(prozess, gemerkt, jetzt, ja):
    assert arbeitsplatz.derselbe_inhalt(prozess, gemerkt, jetzt) is ja


def test_arbeitsplatz_merken_zurueck_und_wieder_davor(halter):
    h, gelegt, gross = halter, [], []
    F = lambda hwnd, prozess, titel, l, o, r, u: N(hwnd=hwnd, prozess=prozess, titel=titel, links=l, oben=o, rechts=r, unten=u, klein=False)  # noqa: E731
    offen = [F(1, "WINWORD.EXE", "Bericht.docx - Word", 0, 0, 900, 1000), F(2, "chrome.exe", "Kursportal - Chrome", 900, 0, 1900, 500), F(3, "chrome.exe", "YouTube - Chrome", 900, 500, 1900, 1000), F(4, "keepass.exe", "Passwörter - KeePass", 5, 5, 500, 500)]
    h.d.k = konfig.Konfig({}, konfig.lies_regeln(konfig.WURZEL / "regeln.toml"))
    h.d.haende.fenster, h.d.haende.bereit, h.d.haende.ist_gross = lambda: list(offen), lambda: None, lambda f: f.hwnd == 1
    h.d.haende.setze_rechteck, h.d.haende.platziere = lambda f, z: gelegt.append((f.hwnd, tuple(z))), lambda f, p: gross.append((f.hwnd, p))
    h.d.werkzeuge = N(_tor=lambda *a: None, halt=lambda: None)
    h.dazu("arbeitsplatz", art="funktion", anlass="auf Zuruf", braucht=["arbeitsplatz"], dauer_s=2)
    assert "'lernen' ist gemerkt: Word, Chrome" in h.a.tu("los", "arbeitsplatz", was="merken", name="Lernen")
    roh = (h.a.stand.pfad.parent / "arbeitsplatz.json").read_text(encoding="utf-8")
    assert "KeePass" not in roh and "Kursportal" in roh
    offen[:] = [F(9, "chrome.exe", "YouTube - Chrome", 0, 0, 300, 300), F(8, "chrome.exe", "Kursportal, Woche 12 - Chrome", 10, 0, 310, 300)]
    satz = h.a.tu("los", "arbeitsplatz", was="zurueck", name="lernen")
    assert dict(gelegt) == {8: (900, 0, 1000, 500), 9: (900, 500, 1000, 500)} and "2 Fenster" in satz and "Nicht offen: Word" in satz and not gross
    gelegt.clear()
    h.a.tu("los", "arbeitsplatz", was="zurueck", name="davor")
    assert dict(gelegt) == {8: (10, 0, 300, 300), 9: (0, 0, 300, 300)}
    assert "nicht gemerkt" in h.a.tu("los", "arbeitsplatz", was="zurueck", name="Ferien") and "vergessen" in h.a.tu("los", "arbeitsplatz", was="vergessen", name="lernen")
    # 24.12.: Es lag nur dasselbe Programm da, nicht derselbe Inhalt, und er sagte, alles liege wieder da
    h.a.tu("los", "arbeitsplatz", was="merken", name="Übung")
    assert (text := h.a.platz.text()).startswith("Gemerkte Arbeitsplätze") and "'übung' (" in text and "«YouTube - Chrome»" in text and "davor" not in text
    offen[:] = [F(9, "chrome.exe", "Rezepte für Lasagne - Chrome", 0, 0, 300, 300), F(8, "chrome.exe", "(2) Kursportal, Woche 12 - Chrome", 10, 0, 310, 300)]
    satz = h.a.tu("los", "arbeitsplatz", was="zurueck", name="übung")
    assert not satz.startswith("OK") and "Chrome zeigt «Rezepte für Lasagne - Chrome», gemerkt war «YouTube - Chrome»" in satz and "Woche 12" not in satz and "was nicht wiederkam" in satz
    assert "zuletzt 'übung'" in h.a.tu("los", "arbeitsplatz", was="zurueck", name="Steuererklärung")
    weg = {"x": 5000, "y": 0, "w": 400, "h": 300}
    assert arbeitsplatz.Arbeitsplatz._auf_schirm(weg, h.d.haende.monitore()) == (760, 370, 400, 300)  # diesen Bildschirm gibt es nicht mehr


# -- Reflexe: vier Augenblicke -----------------------------------------------------------------------------------------------------------------------------
REFLEX = dict(anlass="Reflex", hoechstens="jedes Mal", dauer_s=8, regler=[{"id": "angewendet", "name": {"de": "Wenn einer läuft"}, "werte": [{"de": "Sternchen"}, {"de": "mit Namen"}, {"de": "nichts"}], "standard": 0}])


def test_angewendet_ist_nur_ein_sternchen_und_sofort_da(halter):
    """Ohne eigenen Prozess: Bis der stünde, wäre der Reflex schon fertig."""
    h = halter
    assert not h.a.reflex({"was": "angewendet"}) and not h.gesendet  # ohne das Add-on zeigt es der Kern wie bisher
    a = h.dazu("reflex", **REFLEX)
    h.d.beschaeftigt = lambda: True
    assert h.a.reflex({"was": "angewendet"}) and h.gesendet == [{"art": "sternchen"}] and not h.a.laeufe
    h.a.stelle(a, "angewendet", 2)
    assert h.a.reflex({"was": "angewendet"}) and len(h.gesendet) == 1  # "nichts" heisst auch nicht "Reflex" an der Figur
    h.a.stelle(a, "angewendet", 1)
    assert h.a.reflex({"was": "angewendet", "name": "Lied"}, "x")
    h.takt()
    assert "reflex" in h.a.laeufe
    h.a.schalte(a, False)
    assert not h.a.reflex({"was": "angewendet"})


def test_gebrochen_kommt_mitten_im_auftrag_und_bleibt_solange_er_auf_die_antwort_wartet(halter):
    h = halter
    h.dazu("reflex", **REFLEX)
    h.d.beschaeftigt, h.d.figur.zuletzt, h.horcher.ton = lambda: True, "speaking", "ton"  # er fragt gerade, und das Lied des Reflexes läuft schon
    assert h.a.reflex({"was": "gebrochen", "name": "Lied"}, "gebrochen:lied")
    h.takt()
    assert "reflex" in h.a.laeufe
    h.d.figur.zuletzt = "listening"  # jetzt hört er auf die Antwort
    h.takt(0.1, 5)
    assert "reflex" in h.a.laeufe
    h.d.redet_er = lambda: True
    h.takt()
    assert not h.a.laeufe


def test_faellt_der_moment_aus_kommt_das_bisherige_und_nie_beides(halter):
    h, ersatz = halter, []
    h.dazu("reflex", **REFLEX)
    h.d.vorn = (5, 0, 0, 1920, 1080)  # Vollbild
    assert h.a.reflex({"was": "gelernt"}, "a", lambda: ersatz.append("stern"))
    h.takt(1, 20)
    assert not ersatz and not h.a.laeufe
    h.takt(10, 100)  # erst nach einer Viertelstunde ohne guten Augenblick
    assert ersatz == ["stern"] and [z for z in h.zeilen if z[0] == "reflex_zeichen"] == [("reflex_zeichen", {"was": "gelernt", "fehlt": ["gelernt"], "grund": "kommt später: vollbild"})]
    h.d.vorn = (5, 100, 80, 1100, 800)
    h.a.reflex({"was": "gelernt"}, "b", lambda: ersatz.append("stern"))
    h.takt()
    assert "reflex" in h.a.laeufe
    h.takt(1, 3)
    assert ersatz == ["stern"]


def test_gelernt_kommt_nach_dem_stopp_und_haelt_bis_dahin_niemanden_auf(halter):
    """Ein "Stopp" beendet, was läuft. Dass er es jetzt kann, erfährt man trotzdem, einen Moment später."""
    h = halter
    h.dazu("reflex", **REFLEX)
    h.dazu("ordner", anlass="Ordner gelesen")
    h.d.freigabe.offen = True
    h.a.reflex({"was": "gelernt"}, "a")
    h.a.reflex({"was": "gebrochen"}, "b")
    h.takt(1, 3)
    h.a.halt("stopp")
    assert [w.ding for w in h.a._wartet] == ["a"]  # alles andere ist weg
    h.d.freigabe.offen = False
    h.takt(1, 2)
    assert not h.a.laeufe
    h.takt(1, 4)
    assert "reflex" in h.a.laeufe and not h.a._wartet
    h.a.halt("ende")
    h.d.freigabe.offen = True
    h.a.reflex({"was": "gelernt"}, "c")
    h.takt(1, 2)
    h.a.halt("ende")
    assert not h.a._wartet


def test_unterbricht_ihn_gleich_am_anfang_etwas_kommt_es_danach_nochmals(halter):
    h = halter
    h.dazu("reflex", **REFLEX)
    h.a.reflex({"was": "gelernt"}, "a")
    h.takt(1, 5)
    assert "reflex" in h.a.laeufe
    h.a.laeufe["reflex"].bereit_um = h.uhr.t  # eben erst zu sehen
    h.d.freigabe.offen = True
    h.takt(0.1, 2)
    assert not h.a.laeufe and [w.ding for w in h.a._wartet] == ["a"]
    h.d.freigabe.offen = False
    h.takt(1, 3)
    assert "reflex" in h.a.laeufe


def test_ein_liegengebliebener_abgeloester_ordner_ist_nirgends_zu_sehen_und_stoert_den_neuen_nicht(halter):
    """des Nutzers PC, 24.12.2026: In der App stand "Reflex gelernt", ausgeschaltet, "Noch ohne Anlass". So hiess es im ersten Stück, und "Neue Fassung holen" löscht nichts."""
    h = halter
    ordner(h.wurzel, "reflex-gelernt", name={"de": "Reflex gelernt", "en": "Reflex learned"}, anlass="Reflex gelernt", hoechstens="einmal je Reflex")
    h.a.stand.aendere("reflex-gelernt", an=False, werte={"staerke": 0}, zuletzt=h.a.wanduhr(), gesehen=["x"])  # was er dort je einstellte, gilt für niemanden
    h.dazu("reflex", **REFLEX)
    assert [a.id for a in h.a.liste()] == ["reflex"] and ad.alle(h.wurzel)[1] == {} and h.a.finde("Reflex gelernt") is None
    assert "reflex-gelernt" not in json.dumps([h.a.fuer_app(), ad.werkzeug(h.a), h.a._uebersicht()], ensure_ascii=False, default=str)
    h.a.waerme("reflex")
    assert h.a.warm.a.id == "reflex"
    assert h.a.reflex({"was": "gelernt"}, "a")
    h.takt(1, 5)
    assert list(h.a.laeufe) == ["reflex"] and ("addon", {"id": "reflex", "probe": False}) in h.zeilen
    assert (h.wurzel / "reflex-gelernt" / "addon.json").is_file()  # gelöscht wird nichts


def test_waehrend_er_uebt_steht_er_schon_bereit_und_zeigt_nichts(halter):
    h = halter
    a = h.dazu("reflex", **REFLEX)
    h.a.waerme("reflex")
    warm = h.a.warm
    bis(lambda: warm.bereit_um is not None)
    assert not h.a.laeufe and not h.a.zu_sehen and warm.nummern <= h.a.pids and bis(lambda: {n["art"] for n in h.erhalten("reflex")} == {"start", "schirme"})
    h.uhr.t += 60
    h.a.waerme("reflex")
    assert h.a.warm is warm
    h.a.reflex({"was": "gelernt", "name": "Lied"}, "x")
    h.takt()
    assert h.a.laeufe["reflex"] is warm and h.a.warm is None  # derselbe Prozess
    assert bis(lambda: [n for n in h.erhalten("reflex") if n["art"] == "los"])[0]["daten"]["name"] == "Lied"
    h.takt(1, 3)
    assert "reflex" in h.a.laeufe  # die Zeit zählt erst, seit man ihn sieht
    h.a.halt()
    h.a.waerme("reflex")
    warm = h.a.warm
    h.uhr.t += 200
    h.takt()
    assert h.a.warm is None and not warm.laeuft
    h.a.waerme("reflex")
    h.a.halt()
    assert h.a.warm is None and h.a.an(a)


def test_der_klang_schweigt_ohne_stimme_im_videomodus_und_waehrend_er_redet(halter):
    h = halter
    a = h.dazu("reflex", **REFLEX)
    def ton(): return h.a._lage()["ton"]
    h.d.mund.zeigt_mit = True
    assert ton()
    h.d.redet_er = lambda: True
    assert not ton()
    h.d.redet_er, h.d.mund.zeigt_mit = lambda: False, False
    assert not ton() and a


def test_ansehen_zeigt_bei_den_reflexen_jedes_mal_den_naechsten_moment_und_die_app_weiss_es(halter):
    h, app = halter, []
    h.d._fuer_app = N(sende=lambda art, d: app.append(d))
    a = h.dazu("reflex", **REFLEX)
    for n in range(5):
        h.a.ansehen(a)
        lauf = h.a.laeufe["reflex"]
        bis(lambda: lauf.bereit_um is not None)
        p = bis(lambda: [x for x in h.erhalten("reflex") if x["art"] == "probe"][n:])
        assert p[0].get("mal", 0) == n % 4
        h.takt()
        assert app[-1] == {"laeuft": "reflex", "schirm": [0, 0]}
        h.a.aus_app({"id": "reflex", "tat": "stopp"})
        assert app[-1] == {"laeuft": ""} and not h.a.laeufe


# -- Eines nur für Aurora: der Lichtring statt der Reflexe ----------------------------------------------------------------------------------------------
RING = dict(anlass="ein Reflex wächst, sitzt, läuft, klappt nicht mehr oder ist repariert", hoechstens="jedes Mal", dauer_s=8, fuer="aurora", statt="reflex", braucht=["was", "stand", "von", "warum", "warte_s"],
            regler=[{"id": "angewendet", "name": {"de": "Wenn einer läuft"}, "werte": [{"de": "Lichtbogen"}, {"de": "mit Namen"}, {"de": "nichts"}], "standard": 0}, {"id": "lernt", "name": {"de": "Fortschritt"}, "werte": [{"de": "nichts"}, {"de": "kurz zeigen"}], "standard": 1}])


def beide(h, wer="aurora"):
    h.d.k.werte["buehne"]["skin"] = wer
    alt = h.dazu("reflex", **REFLEX)
    ring = h.dazu("reflex-aurora", **RING)
    return alt, ring


def test_jede_figur_hat_genau_ein_add_on_fuer_die_reflexe(halter):
    h = halter
    alt, ring = beide(h)
    assert alt is not None and [a.id for a in h.a.liste()] == ["reflex-aurora"] == [x["id"] for x in ad.fuer_seite(h.a.stand, h.wurzel, "aurora")] and ring.grund == "reflex"
    h.d.k.werte["buehne"]["skin"] = "morph"
    assert [a.id for a in h.a.liste()] == ["reflex"] == [x["id"] for x in ad.fuer_seite(h.a.stand, h.wurzel)] and h.a.finde("reflex-aurora") is None
    echt = ad.alle()[0]
    assert {a.id for a in echt} - {a.id for a in ad.passend(echt, "aurora")} == {"reflex"} and {a.id for a in echt} - {a.id for a in ad.passend(echt, "morph")} == {"reflex-aurora"}


@pytest.mark.parametrize("anders", [{"fuer": "drache"}, {"fuer": 3}, {"statt": "reflex"}, {"fuer": "aurora", "statt": "../x"}, {"fuer": "aurora", "statt": 4}])
def test_unsinn_bei_fuer_und_statt_ist_kein_add_on(tmp_path, anders):
    ordner(tmp_path, "x", **anders)
    assert ad.alle(tmp_path)[0] == [] and ad.alle(tmp_path)[1] == {"x": "fuer oder statt"}


def test_wer_die_reflexe_ausschaltete_bekommt_sie_auch_bei_aurora_nicht(halter):
    h = halter
    _, ring = beide(h)
    assert h.a.an(ring)
    h.a.stand.aendere("reflex", an=False)
    assert not h.a.an(ring) and h.a.reflex({"was": "gelernt", "versuche": [1.0]}) is False
    h.a.schalte(ring, True)  # sagt er es für Aurora anders, gilt das
    assert h.a.an(ring)
    h.a.stand.aendere("reflex-aurora", an=None)
    h.a.stand.aendere("reflex", an=False, kaputt="Fehler")  # das alte ging kaputt, das hat er nicht so gewollt
    assert h.a.an(ring)


@pytest.mark.parametrize("was", ["gelernt", "repariert"])
@pytest.mark.parametrize("versuche, soll", [([0.4, 0.92], True), ([], False), (None, False), ([0.0], False), ([True], False)])
def test_der_ring_schliesst_sich_nur_wenn_es_gemessen_ist(halter, was, versuche, soll):
    h, sonst = halter, []
    beide(h)
    assert h.a.reflex({"was": was, "name": "Lied", "stand": 3, "von": 3, "versuche": versuche}, "x", lambda: sonst.append(1)) is soll
    h.takt(0.1, 40)
    assert ("reflex-aurora" in h.a.laeufe) is soll and not sonst  # was stattdessen kommt, entscheidet, wer fragt
    if soll:
        assert bis(lambda: [n for n in h.erhalten("reflex-aurora") if n["art"] == "los"])[0]["daten"]["von"] == 3


@pytest.mark.parametrize("was", ["gelernt", "repariert"])
@pytest.mark.parametrize("wer, id_", [("aurora", "reflex-aurora"), ("morph", "reflex")])
def test_was_nur_ein_stueck_weit_gemessen_ist_zeigt_auch_nur_dieses_stueck(halter, was, wer, id_):
    """Die übrigen Handgriffe liefen nie, etwa weil einer jedes Mal ein Ja braucht: Der Ring wächst bis dorthin und schliesst sich nicht. Morphs eigenes Add-on zeigt es wie immer."""
    h, sonst, daten = halter, [], {"was": was, "name": "Hallo sagen", "stand": 1, "von": 3, "versuche": [1.0]}
    beide(h, wer)
    assert h.a.reflex(daten, "x", lambda: sonst.append(1)) is True
    h.takt(0.1, 40)
    assert bis(lambda: [n for n in h.erhalten(id_) if n["art"] == "los"])[0]["daten"] == {**daten, "was": "lernt" if wer == "aurora" else was} and not sonst


def test_beim_lernen_waechst_der_ring_und_nur_bei_ihr(halter):
    h = halter
    _, ring = beide(h)
    lernt = {"was": "lernt", "name": "Lied", "stand": 2, "von": 3, "versuche": [0.4]}
    assert h.a.reflex(lernt, "a") is True
    h.takt(0.1, 40)
    lauf = h.a.laeufe["reflex-aurora"]
    assert bis(lambda: [n for n in h.erhalten("reflex-aurora") if n["art"] == "los"])[0]["daten"] == lernt
    wo = next(p for p in h.gesendet if p["art"] == "wo" and p["an"])
    assert "neben" not in wo and wo["platz"] is True and lauf.laeuft  # der Ring liegt um sie, daneben braucht er keinen Platz. An platz erkennt die Bühne, dass ihr Körper jetzt daheim gebraucht wird (web/aurora_arbeit.js)
    h.a.halt()
    h.a.stelle(ring, "lernt", 0)
    assert h.a.reflex(lernt, "b") is True and not h.a._wartet  # abgeschaltet: Es ist nichts zu zeigen, und niemand zeigt etwas anderes
    h.d.k.werte["buehne"]["skin"] = "morph"
    assert h.a.reflex(lernt, "c") is False and not h.a._wartet  # Morphs Add-on kennt das nicht


def test_laeuft_einer_zeichnet_die_buehne_den_bogen_sofort(halter):
    h = halter
    _, ring = beide(h)
    assert h.a.reflex({"was": "angewendet", "name": "Lied"}) is True and h.gesendet == [{"art": "sternchen"}] and not h.a._wartet
    h.a.stelle(ring, "angewendet", 2)
    assert h.a.reflex({"was": "angewendet", "name": "Lied"}) is True and len(h.gesendet) == 1


def test_der_ring_weiss_wie_sie_aussieht_und_ansehen_spielt_die_ganze_geschichte(halter):
    h = halter
    _, ring = beide(h)
    assert "look" not in h.a._lage()["figur"]
    h.d.k.werte["aurora"] = {"look": "perle"}
    assert h.a._lage()["figur"]["look"] == "perle"
    for n in range(2):
        h.a.ansehen(ring)
        p = bis(lambda: [x for x in h.erhalten("reflex-aurora") if x["art"] == "probe"][n:])
        assert "mal" not in p[0]
        h.a.halt()


# -- Fokus und schwarzes Loch werden für eine Weile zur Figur -------------------------------------------------------------------------------------------
def test_bei_fokus_tritt_die_figur_zurueck_und_kommt_am_ende_wieder(halter):
    """"Das Konzentrieren ist crazy gut. Das Einzige, bleibt als Blob." Sein Fenster liegt unter der Bühne, also stand die Figur vor der Finsternis und ihrem Ring."""
    h = halter
    a = h.dazu("fokus", art="funktion", anlass="auf Zuruf", braucht=["fenster", "ende"], dauer_s=0)
    deckt = lambda: [n for n in h.gesendet if n["art"] == "deckt"]  # noqa: E731
    h.a.los(a, 1)
    h.takt(0.0)
    lauf = h.a.laeufe["fokus"]
    assert lauf.bereit_um is not None or not deckt()  # erst, wenn dort wirklich etwas steht
    bis(lambda: h.takt(0.0) or deckt())
    h.takt(0.1, 3)
    assert deckt() == [{"art": "deckt", "wie": "unten", "s": 0.3, "ab": 0.0}] and h.a.fokus()  # solange redet er von selbst wenig
    h.uhr.t += 60
    h.takt(0.0)
    assert not h.a.fokus()
    assert deckt()[-1]["wie"] == "" and deckt()[-1]["s"] > 0.3 and "fokus" in h.a.laeufe  # die Zeit ist um: Sie kommt hervor, während es hell wird
    h.a.los(a, 1)
    bis(lambda: h.takt(0.0) or deckt()[-1]["wie"] == "unten")
    h.a.halt()
    assert deckt()[-1]["wie"] == ""


def test_noch_eine_halbe_stunde_wird_es_dazwischen_nicht_hell_und_das_licht_folgt_einem_gezogenen_fenster(halter):
    h = halter
    a = h.dazu("fokus", art="funktion", anlass="auf Zuruf", braucht=["fenster", "ende"], dauer_s=0)
    h.a.los(a, 1)
    lauf = h.a.laeufe["fokus"]
    bis(lambda: lauf.bereit_um is not None)
    h.a.los(a, 30)
    assert h.a.laeufe["fokus"] is lauf and lauf.laeuft and lauf.ende_um == h.uhr.t + 1800
    assert bis(lambda: [n for n in h.erhalten("fokus") if n["art"] == "neu"])[-1]["daten"]["ende_s"] == 1800
    h.takt(0.2)
    n = len([x for x in h.erhalten("fokus") if x["art"] == "neu"])
    for i in range(1, 11):  # er zieht das Fenster: Alle paar Hundertstel weiss das Licht, wo es ist
        h.d.vorn = (5, 100 + 10 * i, 80, 1100 + 10 * i, 800)
        h.takt(0.04 if i > 1 else 0.2)
    assert bis(lambda: len([x for x in h.erhalten("fokus") if x["art"] == "neu"]) >= n + 9)


# -- Ordnerblick -----------------------------------------------------------------------------------------------------------------------------------------
BLICK = dict(art="funktion", anlass="Dateien ohne Fenster", hoechstens="jedes Mal", dauer_s=6, regler=[{"id": "ab", "name": {"de": "Ab wie vielen"}, "werte": [{"de": "immer"}, {"de": "ab 10"}, {"de": "ab 100"}], "standard": 0}])


def test_der_ordnerblick_bekommt_die_treffer_mit_nummer_und_nie_steht_ein_name_im_protokoll(halter):
    h = halter
    a = h.dazu("ordnerblick", **BLICK)
    h.d.darf_blicken = lambda: True
    namen = [(f"geheim_{i}.pdf", "datei") for i in range(200)]
    treffer = [f"geheim_{i}.pdf" for i in range(150, 160)]
    b = h.a.blick
    assert b.zeige("/d", "Downloads", namen, treffer) and b.passt("/d") and not b.passt("/e")
    b.meint(treffer)
    for n in treffer[:3]:
        b.bewegt(n, "Rechnungen")
    h.takt(0.3)
    los = bis(lambda: [x for x in h.erhalten("ordnerblick") if x["art"] == "los"])[0]["daten"]
    assert los["gesamt"] == 200 and len(los["eintraege"]) == 60 and {e["nr"] for e in los["eintraege"]} >= set(range(150, 160)) and los["eintraege"][0] == {"nr": 0, "name": "geheim_0.pdf", "art": "datei"}
    neu = bis(lambda: [x["daten"] for x in h.erhalten("ordnerblick") if x["art"] == "neu"])
    assert neu[0]["markiert"] == list(range(150, 160)) and neu[0]["bewegt"][0] == {"nr": 150, "ziel": "Rechnungen"} and len(neu) == 1  # gebündelt
    b.zu_ende()
    assert bis(lambda: [x for x in h.erhalten("ordnerblick") if x["art"] == "neu" and x["daten"].get("fertig")])
    h.a.halt()
    assert b.zeige("/d", "Downloads", namen)
    b.zu_ende()  # er sah nur hinein: Es heisst nicht "nichts Passendes", es geht still weg
    assert not h.a.laeufe
    h.a.stelle(a, "ab", 2)
    assert not b.zeige("/d", "Downloads", namen[:99])
    h.d.darf_blicken = lambda: False
    assert not b.zeige("/d", "Downloads", namen) and "geheim" not in json.dumps(h.zeilen, default=str)


def test_ein_fehler_des_ordnerblicks_verraet_keinen_namen(halter):
    h = halter
    a = h.dazu("ordnerblick", seite="fehler", **BLICK)  # sagt in seinem Fehler "Boom"
    h.d.darf_blicken = lambda: True
    h.a.blick.zeige("/d", "Boom", [("Boom.pdf", "datei")])
    bis(lambda: h.takt(0.0) or "ordnerblick" not in h.a.laeufe)
    assert h.a.stand.kaputt(a) and "Boom" not in json.dumps(h.zeilen, default=str) + h.a.stand.pfad.read_text(encoding="utf-8")


def test_die_einstellung_gibt_es_und_sie_gilt_sofort():
    e = einstellungen.NACH_ID["addons.an"]
    assert e.gruppe == "versuche" and e.gilt == einstellungen.SOFORT and e.vorgabe is True and not e.rechte
    assert einstellungen.gilt_jetzt(e, {}) is True and einstellungen.gilt_jetzt(e, {"addons": {"an": False}}) is False


def test_die_hilfen_dieses_tests_sind_da():
    assert shutil.which(sys.executable) and at.Buehne


# -- So, wie der Nutzer es benutzt: ohne Taste, mit Namen, "Karten: Nur bei Wichtigem", Opus, und mittendrin redet er weiter --------------------------------
@pytest.fixture
def wie_nutzer(bau, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(konfig, "datenordner", lambda: tmp_path)
    d = bau(opus=True)
    d.k["freigabe"].update(karten="wichtig", countdown_nur_mit_taste=False, einstellungen_nur_mit_taste=False, ja_ohne_taste=True)
    d.buehne.pid, d.haende.welt, d.haende.arbeitsfenster = set(), N(eingaben=lambda: N(tasten=0)), lambda punkt=None: (3, 100, 80, 1100, 800)
    d.addons_stellen()
    d.addons._befehl = BEFEHL
    wurzel = tmp_path / "addons"
    for a in ad.alle()[0]:  # die echten Beschreibungen, die Seite gespielt
        ziel = wurzel / a.id
        ziel.mkdir(parents=True)
        (ziel / "addon.json").write_bytes((a.ordner / "addon.json").read_bytes())
        (ziel / "index.html").write_text("gut", encoding="utf-8")
    d.addons.wurzel, d.addons._liste_um = wurzel, -1e9
    yield d
    d.addons.halt()
    d.k.werte["addons"] = {"an": False}
    d.addons_stellen()


def ruf(**kw): return at.antwort(at.ruf("addon", **kw), grund="tool_use")


def test_fokus_mit_namen_andere_auftraege_dazwischen_und_stopp(wie_nutzer):
    from test_alltag import sagen
    d = wie_nutzer
    d.claude.antworten = [ruf(tu="los", id="fokus", minuten=30, fertig=True)]
    sagen(d, "Morph, ey ich muss mich jetzt mal eine halbe Stunde konzentrieren", taste=False)
    lauf = d.addons.laeufe["fokus"]
    assert lauf.minuten == 30 and not d.claude.antworten and not [p for p in d.buehne.post if p["art"] == "karte"]
    assert not d.mund.gesagt and len(d.claude.auftraege) == 1 and d.claude.zurueck == ""  # man sieht es ja: kein Wort dazu, und keine zweite Runde
    bis(lambda: d.addons.pruefe() or lauf.zustand == "laeuft")
    sagen(d, "Morph, wie heisst die Hauptstadt von Peru", taste=False)
    for _ in range(5):
        d.addons.pruefe()
    assert "fokus" in d.addons.laeufe  # ein anderer Auftrag und sein Reden stören Fokus nicht
    assert re.search(r"Eingestellt: .*Fokus läuft noch (?:30|29) Minuten \(Alles wird dunkel ausser Ihrem Fenster.*in Ihrem Bild sehen Sie das nie\)", d.ohnemodi.text())  # sonst handelte Claude an ihm vorbei
    sagen(d, "Stopp", taste=False)
    assert not d.addons.laeufe
    bis(lambda: lauf.prozess.poll() is not None, 3)
    d.claude.antworten = [ruf(tu="liste"), at.antwort(at.text("Es blieben 30 Minuten, ich mache weiter."))]
    sagen(d, "Morph, mach da weiter mit dem Dunkel", taste=False)
    assert "es blieben 30 Minuten" in d.claude.zurueck


def test_ein_falscher_aufruf_wird_claude_erklaert_und_nichts_laeuft(wie_nutzer):
    from test_alltag import sagen
    d = wie_nutzer
    d.claude.antworten = [ruf(tu="los", id="schwarzes-loch"), ruf(tu="ansehen", id="schwarzes-loch"), at.antwort(at.text("Bitte sehr."))]
    sagen(d, "Morph, zeig mir mal das schwarze Loch", taste=False)
    assert list(d.addons.laeufe) == ["schwarzes-loch"] and d.addons.laeufe["schwarzes-loch"].probe
    d.claude.antworten = [ruf(tu="aus", id="schwarzes-loch", fertig=True)]
    sagen(d, "Morph, das nervt, lass das in Zukunft", taste=False)
    assert not d.addons.laeufe and not d.addons.an(d.addons.finde("schwarzes-loch"))


def test_scheitern_und_spaeter_schaffen_am_ganzen_auftrag(wie_nutzer, monkeypatch):
    from test_alltag import sagen
    d, gab = wie_nutzer, []
    monkeypatch.setattr(d.addons, "anlass", lambda grund, daten=None, ding="": gab.append((grund, (daten or {}).get("was"))))
    monkeypatch.setattr(ad, "LANG_S", 0.0)
    d.claude.antworten = [at.antwort(at.text("Das konnte ich nicht exportieren."))]
    sagen(d, "Morph, exportier die Präsentation Lineare Algebra als Video", taste=False)
    d.claude.antworten = [at.antwort(at.text("Exportiert, das Video liegt daneben."))]
    sagen(d, "Morph, exportier die Präsentation Lineare Algebra jetzt als Video", taste=False)
    assert gab == [("naht", "riss"), ("naht", "heilt")]
