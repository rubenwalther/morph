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
from morph.addon_host import addons as ad  # noqa: E402
from morph.addon_host import workspace  # noqa: E402
from morph.overlay import stage  # noqa: E402
from morph.common import settings_catalog, configuration  # noqa: E402
from morph.tools import errors, tool_list  # noqa: E402
from test_alltag import bau  # noqa: E402,F401
from platform_support import ON_WINDOWS, try_link_file  # noqa: E402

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
    horcher = N(clock=uhr, _stop_always=object(), ton="still", since=lambda when: (horcher.ton, ""))
    d = N(log=N(write=lambda art, **m: zeilen.append((art, m))), config=configuration.Config({"buehne": {}}, configuration.Rules()), approval_card=N(open=False, listener=horcher), figure=N(last="idle", state=lambda: d.figure.last), user_is_talking=lambda: False,
          is_busy=lambda: False, blasen=[], said=[], stage=N(send=gesendet.append, card_is_open=False, pid={11}, screen={"links": 0, "oben": 0, "breite": 1920, "hoehe": 1080}), _in_a_game=False, ear=N(listening=N(is_set=lambda: True)),
          hands=N(monitors=lambda: [{"bereich": (0, 0, 1920, 1080), "arbeit": (0, 0, 1920, 1040)}, {"bereich": (1920, 0, 3840, 1080), "arbeit": (1920, 0, 3840, 1040)}], working_window=lambda: d.vorn, world=N(inputs=lambda: N(keys=tasten[0]))), vorn=(5, 100, 80, 1100, 800))
    d.bubble, d.voice = lambda t, red=False: d.blasen.append(t), N(say=d.said.append)
    a = ad.Addons(d, tmp_path / "addons.json", wurzel, BEFEHL, uhr, lambda: 1_700_000_000.0 + uhr.t)
    h = N(a=a, d=d, clock=uhr, root=wurzel, gesendet=gesendet, keys=tasten, zeilen=zeilen, listener=horcher)

    def dazu(id_, **kw):
        ordner(wurzel, id_, **kw)
        a._listed_at = -1e9
        return a.find(id_)

    def takt(s=0.1, mal=1):
        for _ in range(mal):
            uhr.t += s
            a.check()
    h.dazu, h.takt, h.erhalten = dazu, takt, lambda id_: [json.loads(z) for z in (wurzel / id_ / "erhalten.jsonl").read_text(encoding="utf-8").splitlines()] if (wurzel / id_ / "erhalten.jsonl").exists() else []
    yield h
    a.halt()
    schluss = time.monotonic() + 3
    while time.monotonic() < schluss and any(t.name.startswith("addon-") for t in threading.enumerate()):
        time.sleep(0.02)


# -- Welche Ordner gelten -------------------------------------------------------------------------------------------------------------------------------
def test_die_mitgelieferten_gelten_und_haben_alle_ein_bild():
    gut, schlecht = ad.read_all()
    assert {a.id for a in gut} == {"fokus", "arbeitsplatz", "schwarzes-loch", "goldnaht", "loesung", "reflex", "reflex-aurora", "ordnerblick"} and not schlecht
    assert all(a.reason and (a.folder / "vorschau.png").is_file() and len(a.sliders) <= 3 for a in gut)
    for a in gut:
        for t in (*a.name.values(), *a.sentence.values()):
            assert "ß" not in t and "–" not in t and "—" not in t


def test_in_keiner_seite_steckt_etwas_vom_netz_und_nichts_wird_markup():
    for a in ad.read_all()[0]:
        html = (a.folder / "index.html").read_text(encoding="utf-8")
        for wort in ("http://", "https://", "innerHTML", "localStorage", "fetch(", "XMLHttpRequest", "WebSocket", "eval("):
            assert wort not in html, (a.id, wort)


def test_anlass_und_haeufigkeit_auch_in_den_worten_des_design_chats_und_zweisprachig(tmp_path):
    """Seine addon.json gelten, wie sie kommen."""
    for i, (satz, kurz) in enumerate(ad.ALIASES.items()):
        ordner(tmp_path, f"a{i}", anlass={"de": satz, "en": "whenever"}, hoechstens={"de": "jedes Mal, aber nie zwei übereinander", "en": "every time, never two at once"}, braucht=["was", "eintraege", "gesamt"])
        a = ad.read(tmp_path / f"a{i}")
        assert a.reason == ad.OCCASIONS[kurz][0]
    stand = ad.State(tmp_path / "s.json")
    stand.shown(a, "x", 100.0)
    assert not stand.often_enough(a, "x", 101.0)  # "jedes Mal" bleibt jedes Mal
    x = ad.for_page(stand, tmp_path)[0]
    assert x["anlass"]["en"] == "whenever" and x["hoechstens"]["en"].startswith("every time")
    loch = ad.read(ad.ROOT / "schwarzes-loch")
    stand.shown(loch, "Analysis", 100.0)
    assert stand.often_enough(loch, "Analysis", 1e6) and not stand.often_enough(loch, "Physik", 101.0)
    stand.set_step(loch, "oft", 1)
    assert not stand.often_enough(loch, "Analysis", 101.0)


@pytest.mark.parametrize("kaputt", [{"vertrag": 2}, {"id": "anders"}, {"name": None}, {"satz": {"en": "only"}}, {"art": "virus"}, {"dauer_s": -1}, {"dauer_s": True}, {"braucht": "alles"}, {"regler": [1]}, {"regler": GUT["regler"] * 4},
                                    {"regler": [{**GUT["regler"][0], "standard": 9}]}, {"regler": [{**GUT["regler"][0], "werte": []}]}, {"name": {"de": "x" * 500}}, {"name": {"de": "a\nb"}}])
def test_ein_kaputter_ordner_erscheint_nicht_und_stoert_nicht(tmp_path, kaputt):
    ordner(tmp_path, "gut-1")
    ordner(tmp_path, "schlecht", **kaputt)
    gut, schlecht = ad.read_all(tmp_path)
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
    o = ordner(tmp_path, "verweist") / "index.html"
    o.unlink()
    try_link_file(tmp_path / "datei.txt", o)
    assert [a.id for a in ad.read_all(tmp_path)[0]] == ["gut-1"] and ad.read_all(tmp_path / "gibtsnicht") == ([], {})


def test_ein_neuer_ordner_laeuft_ohne_eine_zeile_code(halter):
    """Mit einem bekannten Anlass: Er steht in den Einstellungen, im Werkzeug für Claude, und kommt, wenn es geschieht. Ohne: Er ist zu sehen, tut aber nichts."""
    h = halter
    h.dazu("haeutung", anlass="Neue Fassung", hoechstens="jedes Mal")
    h.dazu("ruhe", art="funktion", anlass="auf Zuruf", wofuer="wenn er Ruhe will", braucht=["fenster", "ende"])
    h.dazu("ratlos", anlass="Vollmond")
    h.dazu("zukunft", anlass="auf Zuruf", braucht=["gedankenlesen"])
    seite = {x["id"]: x for x in ad.for_page(h.a.state, h.root)}
    assert seite["haeutung"]["an"] and seite["haeutung"]["anlass"]["de"].startswith("Wenn er zum ersten Mal") and not seite["ratlos"]["geht"] and not seite["zukunft"]["an"]
    assert "ruhe (wenn er Ruhe will. Regler: staerke: leise, laut)" in ad.tool(h.a)["description"] and "zukunft (" not in ad.tool(h.a)["description"]
    assert h.a.occasion("fassung", {"von": "1", "nach": "2"}) and not h.a.occasion("gibtsnicht")
    h.takt(0.5, 3)
    assert "haeutung" in h.a.runs
    with pytest.raises(ValueError, match="noch keinen Anlass"):
        h.a.do("los", "ratlos")


# -- Was kaputt sein kann --------------------------------------------------------------------------------------------------------------------------------
def test_ein_gesundes_bekommt_zuerst_die_lage_dann_die_regler_dann_los(halter):
    h = halter
    a = h.dazu("ruhe", art="funktion", anlass="auf Zuruf", braucht=["fenster", "ende"], dauer_s=0)
    assert "20 Minuten" in h.a.start(a, 20)
    h.a.figure_at(1500.0, 500.0, 36.0)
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
    h.a.start(a)
    lauf = h.a.runs["krank"]
    bis(lambda: lauf._has_host or not lauf.is_running)
    if wie == "fehler":
        bis(lambda: not lauf.is_running)
    bis(lambda: h.takt(0.4) or "krank" not in h.a.runs)
    assert grund in h.a.state.broken(a) and len(h.a.state.broken(a)) <= 200 and not h.a.is_on(a) and all(z.isprintable() for z in h.a.state.broken(a))
    assert any("ausgeschaltet" in b for b in h.d.blasen)
    p = lauf.process
    bis(lambda: p.poll() is not None, 4)  # auch das hängende ist wirklich weg
    assert not h.a.is_visible and h.gesendet[-1] == {"art": "wo", "an": False, "platz": False}
    h.a.do("an", "krank")  # "Nochmals versuchen"
    assert h.a.is_on(a) and not h.a.state.broken(a)


def test_ein_langsamer_pc_macht_kein_addon_kaputt_und_ruhezustand_auch_nicht(halter):
    h = halter
    a = h.dazu("traege", seite="langsam", art="funktion", anlass="auf Zuruf", dauer_s=0)
    h.a.start(a)
    bis(lambda: h.erhalten("traege"))
    h.takt(3600)  # der PC schlief eine Stunde: Gezählt wird nur, was die Schleife selbst erlebt
    assert "traege" in h.a.runs
    h.takt(0.5, 100)
    assert "traege" not in h.a.runs and h.a.is_on(a)


def test_was_es_sagt_ist_nie_ein_befehl_und_nie_ein_anderer_prozess(halter):
    h = halter
    a = h.dazu("falsch", seite="luegt", art="funktion", anlass="auf Zuruf", dauer_s=0)
    h.a.start(a)
    lauf = h.a.runs["falsch"]
    bis(lambda: lauf.state == "laeuft")
    h.takt(0.4, 5)
    assert 1 not in lauf.pids and len(lauf.pids) == (2 if ON_WINDOWS else 1) and lauf.is_running  # sonst beendete er später einen fremden Prozess
    sieb = ad.Sieve(uhr := Uhr())
    assert sieb('ADDON:{"art":"pid","pid":1}') is None and sieb("ADDON:[") is None and sieb('{"art":"bereit"}') is None and sieb('ADDON:{"art":"bereit"}') == {"art": "bereit"} and sieb('ADDON:{"art":"bereit"}') is None
    assert sieb('ADDON:{"art":"lebt"}') and not sieb('ADDON:{"art":"lebt"}')
    uhr.t += 1
    assert sieb('ADDON:{"art":"lebt"}') and sieb('ADDON:{"art":"fehler","text":"' + "x" * 900 + '"}')["text"] == "x" * 200


def test_der_prozess_bekommt_keine_schluessel(halter, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "geheim")
    monkeypatch.setenv("GITHUB_TOKEN", "geheim")
    gesehen = {}
    monkeypatch.setattr(ad.subprocess, "Popen", lambda *a, **kw: gesehen.update(kw) or (_ for _ in ()).throw(OSError("nein")))
    halter.a.start(halter.dazu("ruhe", art="funktion", anlass="auf Zuruf"))
    bis(lambda: gesehen)
    assert "geheim" not in gesehen["env"].values()
    bis(lambda: halter.takt() or not halter.a.runs)
    assert halter.a.state.broken(halter.a.find("ruhe")) == ""


# -- Stopp -----------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wie", ["gut", "haengt", "langsam"])
def test_stopp_beendet_sofort_auch_ein_haengendes_und_wartet_selbst_nie(halter, wie):
    h = halter
    a = h.dazu("ruhe", seite=wie, art="funktion", anlass="auf Zuruf", braucht=["ende"], dauer_s=0)
    h.a.start(a, 30)
    lauf = h.a.runs["ruhe"]
    bis(lambda: lauf.process)
    h.clock.t += 600
    t = time.monotonic()
    assert h.a.halt() and time.monotonic() - t < 0.1 and not h.a.runs and not h.a.is_visible
    bis(lambda: lauf.process.poll() is not None, 3)
    assert "Zuletzt angehalten: ruhe, es blieben 20 Minuten" in h.a.do("liste")
    assert not h.a.halt()


def test_stopp_escape_und_ausschalten_im_hauptprogramm(bau, tmp_path, monkeypatch):  # noqa: F811
    d = bau()
    d.stage.pid, ruf = set(), []
    assert configuration.addons_on(d.config) and d.addons is None
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    d.set_up_addons()
    assert "addon" in tool_list.OWN_SCHEMAS and any(w.get("name") == "addon" for w in tool_list.ALL_TOOLS) and d.stage.on_where == d.addons.figure_at
    monkeypatch.setattr(d.addons, "halt", lambda grund="stopp": ruf.append(grund))
    d.emergency_stop()
    assert ruf == ["stopp"]
    d.config.values["addons"] = {"an": False}
    d.set_up_addons()
    assert d.addons is None and d.tools.features.addons is None and "addon" not in tool_list.OWN_SCHEMAS and not any(w.get("name") == "addon" for w in tool_list.ALL_TOOLS)
    with pytest.raises(errors.WrongInput):
        d.tools._w_addon("liste")


def test_ausgeschaltet_wird_nichts_davon_geladen():
    import subprocess
    aus = subprocess.run([sys.executable, "-c", "import sys; from morph import __main__; from morph.app import app_window, app_feed; print([m for m in sys.modules if m in ('morph.addon_host.addons', 'morph.addon_host.workspace')], app_window.addon_entries({'addons': {'an': False}}))"],
                         capture_output=True, text=True, cwd=configuration.ROOT)
    assert aus.stdout.strip().endswith("[] []"), aus.stdout + aus.stderr


# -- Wann ein Moment kommt ------------------------------------------------------------------------------------------------------------------------------
STOERT = {"redet": lambda h: setattr(h.d.figure, "last", "listening"), "redet ohne Taste": lambda h: setattr(h.d, "user_is_talking", lambda: True), "karte": lambda h: setattr(h.d.approval_card, "open", True), "arbeitet": lambda h: setattr(h.d, "is_busy", lambda: True),
          "spricht": lambda h: setattr(h.d.figure, "last", "speaking"), "video": lambda h: setattr(h.listener, "ton", "ton"), "ton unbekannt": lambda h: setattr(h.listener, "ton", "unbekannt"), "vollbild": lambda h: setattr(h.d, "vorn", (5, 0, 0, 1920, 1080)),
          "spiel": lambda h: setattr(h.d, "_in_a_game", True)}


@pytest.mark.parametrize("was", STOERT)
def test_ein_moment_kommt_nie_waehrend_er_redet_schaut_oder_eine_karte_wartet(halter, was):
    h = halter
    a = h.dazu("glanz")
    STOERT[was](h)
    assert h.a.occasion("loesung", {"versuche": [0, 1]}, "Tetris")
    h.takt(1, 10)
    assert not h.a.runs
    h.takt(1, 20)
    assert not h.a._waiting and ("addon_ausgefallen" in [z[0] for z in h.zeilen]) and not h.a.state.often_enough(a, "Tetris", h.a.wall_clock())  # es fiel aus und zählt nicht


def test_beim_tippen_wartet_er_und_kommt_danach(halter):
    h = halter
    h.dazu("glanz")
    h.takt()
    h.a.occasion("loesung", {}, "a")
    for _ in range(5):
        h.keys[0] += 1
        h.takt(0.5)
    assert not h.a.runs
    h.takt(0.5, 7)
    assert "glanz" in h.a.runs
    h.keys[0] += 1  # er tippt weiter: weg damit
    h.takt()
    assert not h.a.runs


def test_bei_ausgeschaltetem_mikrofon_hoert_er_dafuer_kurz_selbst_hin(halter):
    """Ohne Mikrofon ruht der Horcher, der beim Nutzer sonst immer läuft. Wüsste er dann nie, ob ein Video läuft, käme nie ein Moment."""
    h, an = halter, []

    class Kurz:
        clock, ton = staticmethod(h.clock), "still"
        def since(self, wann): return ("unbekannt" if h.clock() - an[0] < ad.SOUND_S else self.ton), ""
        def meanwhile(self):
            import contextlib
            an.append(h.clock())
            return contextlib.nullcontext()
    h.d.ear.listening.is_set, h.listener.ton, h.d.build_listener = lambda: False, "unbekannt", Kurz
    h.dazu("glanz")
    h.a.occasion("loesung", {}, "a")
    bis(lambda: an)
    h.takt(0.5, 6)
    assert not h.a.runs
    h.takt(0.5, 4)
    assert "glanz" in h.a.runs


def test_musik_stoert_nicht_und_eine_funktion_bleibt_beim_tippen_und_reden(halter):
    h = halter
    h.listener.ton = "musik"
    h.dazu("glanz")
    a = h.dazu("ruhe", art="funktion", anlass="auf Zuruf", dauer_s=0)
    h.a.occasion("loesung", {}, "a")
    h.takt(0.5, 3)
    assert "glanz" in h.a.runs
    h.a.halt()
    h.a.start(a)
    h.d.figure.last = "listening"
    h.keys[0] += 3
    h.takt()
    assert "ruhe" in h.a.runs
    h.d.figure.last = "idle"
    h.a.occasion("loesung", {}, "b")
    h.takt(1, 30)
    assert list(h.a.runs) == ["ruhe"]  # solange Fokus läuft, bleibt es ruhig


def test_hoechstens_so_oft_wie_es_dasteht(halter):
    h = halter
    je, tag, oft = h.dazu("je"), h.dazu("tag", hoechstens="einmal am Tag", anlass="neue Fassung"), h.dazu("oft", anlass="langer Auftrag fertig", regler=[{"id": "wie-oft", "name": {"de": "Wie oft"}, "werte": [{"de": "jedes Mal"}, {"de": "einmal in der Woche"}], "standard": 0}])

    def einmal(grund, ding=""):
        da = h.a.occasion(grund, {}, ding)
        h.takt(0.5, 3)
        da = da and bool(h.a.runs)
        h.a.halt()
        return da
    assert einmal("loesung", "Tetris") and not einmal("loesung", "Tetris") and einmal("loesung", "Fenster ordnen")
    assert einmal("fassung") and not einmal("fassung")
    h.clock.t += 86400
    assert einmal("fassung") and einmal("lang") and einmal("lang")
    h.a.set_step(oft, "wie-oft", 1)
    assert not einmal("lang")
    h.a.switch(je, False)
    assert not einmal("loesung", "neu") and h.a.is_on(tag)
    assert "Tetris" not in h.a.state.path.read_text(encoding="utf-8")  # wovon es handelte, steht nur als Kennung da


def test_ansehen_geht_auch_wenn_es_aus_ist_und_endet_von_selbst(halter):
    h = halter
    a = h.dazu("glanz", seite="kurz")
    h.a.switch(a, False)
    assert h.a.preview(a) == "" and h.a.runs["glanz"].is_demo
    bis(lambda: h.takt() or not h.a.runs)
    assert not h.a.state.broken(a) and [x["art"] for x in h.erhalten("glanz") if x["art"] in ("probe", "los")] == ["probe"]
    h.d.approval_card.open = True
    assert h.a.preview(a) and not h.a.runs


def test_fokus_endet_nach_der_zeit_und_sagt_es_einmal(halter):
    h = halter
    a = h.dazu("ruhe", art="funktion", anlass="auf Zuruf", braucht=["ende"], dauer_s=0, regler=[{"id": "dauer", "name": {"de": "Wie lange"}, "werte": [{"de": "15 min"}, {"de": "60 min"}], "standard": 0}])
    h.a.do("los", "ruhe")
    bis(lambda: h.a.runs["ruhe"].state == "laeuft")
    for _ in range(14):
        h.clock.t += 60
        h.a.runs["ruhe"]._silent = 0.0
        h.a.check()
    assert h.a.runs and not h.d.said
    h.clock.t += 61
    h.a.check()
    assert h.d.said == ["Die 15 Minuten sind um."]
    assert bis(lambda: [x for x in h.erhalten("ruhe") if x["art"] == "neu"])[-1]["daten"] == {"ende_s": 0}  # das Licht geht selbst wieder auf
    h.takt(0.5, 10)
    assert not h.a.runs and len(h.d.said) == 1


# -- Woran er die seltenen erkennt -------------------------------------------------------------------------------------------------------------------------
def ergebnis(art="fertig", text="Erledigt.", s=90.0, runden=12): return N(kind=art, text=text, seconds=s, rounds=runden)


def test_der_riss_kommt_nur_bei_wirklichem_scheitern_und_heilt_beim_selben_auftrag(halter):
    h, gab = halter, []
    h.a.occasion = lambda reason, data=None, thing="": gab.append((reason, data))
    satz = "Exportier die Präsentation als Video in den Ordner Kurs"
    h.a.task_ended(ergebnis("fertig", "Das konnte ich nicht finden.", 9.0, 2), satz)  # ein kurzer Fehler
    h.a.task_ended(ergebnis("gestoppt", "Notstopp"), satz)
    h.a.task_ended(ergebnis("fehler", "Dein Kontingent ist gerade aufgebraucht."), satz)
    h.a.task_ended(ergebnis("fertig", "Welchen Ordner meinen Sie?"), satz)
    assert not gab
    h.a.task_ended(ergebnis("grenze", "Ich trete auf der Stelle."), satz)
    assert gab[0][0] == "naht" and gab[0][1]["was"] == "riss"
    h.a.task_ended(ergebnis(s=5, runden=2), "Wie spät ist es")
    assert len(gab) == 1
    h.a.task_ended(ergebnis(s=20, runden=4), "Bitte nochmal die Präsentation als Video exportieren in den Ordner Kurs, exportier")
    assert gab[1][1] == {"was": "heilt", "kennung": gab[0][1]["kennung"]}
    h.a.task_ended(ergebnis(s=20, runden=4), satz)
    assert len(gab) == 2  # eine Naht heilt einmal
    assert "räsentation" not in h.a.state.path.read_text(encoding="utf-8")


def test_loesung_nennt_die_wege_die_er_wirklich_versuchte(halter):
    h, gab = halter, []
    h.a.occasion = lambda reason, data=None, thing="": gab.append((reason, data))
    h.a.note_way("klick_element", {"name": "Neu verbinden"}, False)
    h.a.note_way("klick", {"was": "Einstellungen"}, True)
    h.a.note_way("folge", {"schritte": [{"tu": "tippe", "was": "mein geheimer Text"}, {"tu": "klick", "was": "Treiber laden"}]}, False)
    h.a.note_way("type", {"text": "auch geheim"}, False)
    h.a.note_way("webseite", {"url": "https://www.hilfe.example/drucker?id=77"}, True)
    h.a.task_ended(ergebnis(), "Bring den Drucker zum Laufen")
    assert gab[0][0] == "loesung" and gab[0][1]["wege"] == [{"name": "Neu verbinden", "ging": False}, {"name": "Treiber laden", "ging": False}, {"name": "hilfe.example", "ging": True}]
    h.a.new_task()
    h.a.task_ended(ergebnis(), "Öffne den Rechner")
    assert len(gab) == 1


def test_beim_ordner_sieht_er_wie_weit_es_ist(halter):
    h = halter
    h.dazu("loch", anlass="Ordner gelesen", hoechstens="einmal je Ordner")
    h.d.is_busy = lambda: True  # Claude antwortet dabei noch: Dieser Moment wartet nicht, bis alles vorbei ist
    o = N(is_finished=False, is_open=True, name="Analysis", path=Path("/x/Analysis"), found=40, files={}, unreadable={}, pages=[])
    h.a.folder(o)
    h.takt()
    bis(lambda: h.a.runs["loch"].state == "laeuft")
    o.files = {str(i): 1 for i in range(12)}
    h.takt(0.3)
    o.is_finished = True
    h.a.folder(o)
    klein = N(is_finished=False, is_open=True, name="Klein", path=Path("/x/Klein"), found=3, files={}, unreadable={}, pages=[])
    n = bis(lambda: [x["daten"] for x in h.erhalten("loch") if x["art"] == "neu" and x["daten"].get("fertig")])
    assert n[-1]["gelesen"] == 12 and any(x["daten"].get("gelesen") == 12 and not x["daten"].get("fertig") for x in h.erhalten("loch") if x["art"] == "neu")
    h.a.halt()
    h.a.folder(klein)
    h.takt(1, 3)
    assert not h.a.runs  # drei Dateien sind kein schwarzes Loch


# -- Für Claude ------------------------------------------------------------------------------------------------------------------------------------------
def test_claude_kann_jedes_schalten_und_stellen(halter):
    h = halter
    a = h.dazu("glanz")
    assert h.a.do("aus", "Probe").startswith("OK") and not h.a.is_on(a) and h.a.do("an", "GLANZ").startswith("OK") and h.a.is_on(a)
    assert "jetzt «leise» (vorher «laut»)" in h.a.do("stellen", "glanz", regler="Stärke", wert="weniger") and h.a.state.values(a) == {"staerke": 0}
    assert "«laut»" in h.a.do("stellen", "glanz", wert="loud") and "*laut" in h.a.do("liste")
    for falsch in (dict(tu="los", id="glanz"), dict(tu="an", id="nix"), dict(tu="stellen", id="glanz", regler="farbe", wert="rot"), dict(tu="stellen", id="glanz", regler="staerke", wert="ganz viel")):
        with pytest.raises(ValueError):
            h.a.do(**falsch)
    assert h.a.do("halt") == "Es lief gerade keines."


def test_der_schalter_in_den_einstellungen_kommt_an_auch_ohne_hauptprogramm(tmp_path, monkeypatch):
    from morph.app import app_window as f
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    js, kern = [], [False]
    v = f.Mediator(lambda art, daten: kern[0], lambda *a: None, lambda: {}, lambda ms, tut: tut())
    v.js, v.is_ready = js.append, True
    v.from_page('APP:{"art":"tu","was":"addon","id":"fokus","tat":"aus","regler":"","wert":0}')
    v.from_page('APP:{"art":"tu","was":"addon","id":"fokus","tat":"regler","regler":"staerke","wert":2}')
    fokus = next(a for a in js[-1]["liste"] if a["id"] == "fokus")
    assert js[-1]["art"] == "addons" and not fokus["an"] and fokus["regler"][0]["wert"] == 2 and fokus["bild"].endswith("fokus/vorschau.png")
    v.from_page('APP:{"art":"tu","was":"addon","id":"fokus","tat":"ansehen","regler":"","wert":0}')
    assert any(n["art"] == "meldung" for n in js)
    vorher = len(js)
    v.from_page('APP:{"art":"tu","was":"addon","id":"fokus","tat":"loeschen","regler":"","wert":0}')
    assert [n["art"] for n in js[vorher:]] == [] or js[-1]["art"] != "addons"
    web = configuration.ROOT / "morph" / "web"
    assert f.may_load(ad.ROOT / "fokus" / "vorschau.png", web) and f.may_load(web / "app" / "app.css", web)
    assert not f.may_load(ad.ROOT / "fokus" / "index.html", web) and not f.may_load(ad.ROOT / ".." / "einstellungen.privat.toml", web) and not f.may_load(Path("/etc/vorschau.png"), web)


def test_wo_die_figur_ist_sagt_die_buehne_in_echten_pixeln():
    assert stage.read_where('{"x":100,"y":50,"r":36,"dpr":1.5}', 1920, 0) == (2070.0, 75.0, 54.0) and stage.read_where('{"art": "wo", "x": 1, "y": 2, "r": 3}') == (1.0, 2.0, 3.0)
    assert stage.read_where('{"art": "klick", "x": 1, "y": 2, "r": 3}') is None and stage.read_where('{"x": "a"}') is None and stage.read_where('{"x":1e99,"y":0,"r":1}') is None


# -- Arbeitsplatz merken -----------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("prozess, gemerkt, jetzt, ja", [
    ("winword.exe", "Bericht.docx - Word", "Bericht.docx - Word", True), ("winword.exe", "Bericht.docx - Word", "*Bericht.docx - Word", True), ("acrobat.exe", "Blatt 3.pdf - Adobe", "Blatt 4.pdf - Adobe", False),
    ("chrome.exe", "Posteingang - Chrome", "(3) Posteingang - Chrome", True), ("chrome.exe", "Kursportal - Chrome", "Lasagne - Chrome", False), ("spotify.exe", "Lied A - Band", "Lied B - Andere", True)])
def test_ob_ein_fenster_noch_dasselbe_zeigt(prozess, gemerkt, jetzt, ja):
    assert workspace.same_content(prozess, gemerkt, jetzt) is ja


def test_arbeitsplatz_merken_zurueck_und_wieder_davor(halter):
    h, gelegt, gross = halter, [], []
    F = lambda hwnd, prozess, titel, l, o, r, u: N(hwnd=hwnd, process=prozess, title=titel, left=l, top=o, right=r, bottom=u, minimized=False)  # noqa: E731
    offen = [F(1, "WINWORD.EXE", "Bericht.docx - Word", 0, 0, 900, 1000), F(2, "chrome.exe", "Kursportal - Chrome", 900, 0, 1900, 500), F(3, "chrome.exe", "YouTube - Chrome", 900, 500, 1900, 1000), F(4, "keepass.exe", "Passwörter - KeePass", 5, 5, 500, 500)]
    h.d.config = configuration.Config({}, configuration.read_rules(configuration.ROOT / "regeln.toml"))
    h.d.hands.all_windows, h.d.hands.wait_until_key_is_up, h.d.hands.is_maximised = lambda: list(offen), lambda: None, lambda f: f.hwnd == 1
    h.d.hands.set_rect, h.d.hands.place_window = lambda f, z: gelegt.append((f.hwnd, tuple(z))), lambda f, p: gross.append((f.hwnd, p))
    h.d.tools = N(_gate=lambda *a: None, raise_if_interrupted=lambda: None)
    h.dazu("arbeitsplatz", art="funktion", anlass="auf Zuruf", braucht=["arbeitsplatz"], dauer_s=2)
    assert "'lernen' ist gemerkt: Word, Chrome" in h.a.do("los", "arbeitsplatz", was="merken", name="Lernen")
    roh = (h.a.state.path.parent / "arbeitsplatz.json").read_text(encoding="utf-8")
    assert "KeePass" not in roh and "Kursportal" in roh
    offen[:] = [F(9, "chrome.exe", "YouTube - Chrome", 0, 0, 300, 300), F(8, "chrome.exe", "Kursportal, Woche 12 - Chrome", 10, 0, 310, 300)]
    satz = h.a.do("los", "arbeitsplatz", was="zurueck", name="lernen")
    assert dict(gelegt) == {8: (900, 0, 1000, 500), 9: (900, 500, 1000, 500)} and "2 Fenster" in satz and "Nicht offen: Word" in satz and not gross
    gelegt.clear()
    h.a.do("los", "arbeitsplatz", was="zurueck", name="davor")
    assert dict(gelegt) == {8: (10, 0, 300, 300), 9: (0, 0, 300, 300)}
    assert "nicht gemerkt" in h.a.do("los", "arbeitsplatz", was="zurueck", name="Ferien") and "vergessen" in h.a.do("los", "arbeitsplatz", was="vergessen", name="lernen")
    # 24.12.: Es lag nur dasselbe Programm da, nicht derselbe Inhalt, und er sagte, alles liege wieder da
    h.a.do("los", "arbeitsplatz", was="merken", name="Übung")
    assert (text := h.a.workspace.text()).startswith("Gemerkte Arbeitsplätze") and "'übung' (" in text and "«YouTube - Chrome»" in text and "davor" not in text
    offen[:] = [F(9, "chrome.exe", "Rezepte für Lasagne - Chrome", 0, 0, 300, 300), F(8, "chrome.exe", "(2) Kursportal, Woche 12 - Chrome", 10, 0, 310, 300)]
    satz = h.a.do("los", "arbeitsplatz", was="zurueck", name="übung")
    assert not satz.startswith("OK") and "Chrome zeigt «Rezepte für Lasagne - Chrome», gemerkt war «YouTube - Chrome»" in satz and "Woche 12" not in satz and "was nicht wiederkam" in satz
    assert "zuletzt 'übung'" in h.a.do("los", "arbeitsplatz", was="zurueck", name="Steuererklärung")
    weg = {"x": 5000, "y": 0, "w": 400, "h": 300}
    assert workspace.Workspace._onto_screen(weg, h.d.hands.monitors()) == (760, 370, 400, 300)  # diesen Bildschirm gibt es nicht mehr


# -- Reflexe: vier Augenblicke -----------------------------------------------------------------------------------------------------------------------------
REFLEX = dict(anlass="Reflex", hoechstens="jedes Mal", dauer_s=8, regler=[{"id": "angewendet", "name": {"de": "Wenn einer läuft"}, "werte": [{"de": "Sternchen"}, {"de": "mit Namen"}, {"de": "nichts"}], "standard": 0}])


def test_angewendet_ist_nur_ein_sternchen_und_sofort_da(halter):
    """Ohne eigenen Prozess: Bis der stünde, wäre der Reflex schon fertig."""
    h = halter
    assert not h.a.reflex({"was": "angewendet"}) and not h.gesendet  # ohne das Add-on zeigt es der Kern wie bisher
    a = h.dazu("reflex", **REFLEX)
    h.d.is_busy = lambda: True
    assert h.a.reflex({"was": "angewendet"}) and h.gesendet == [{"art": "sternchen"}] and not h.a.runs
    h.a.set_step(a, "angewendet", 2)
    assert h.a.reflex({"was": "angewendet"}) and len(h.gesendet) == 1  # "nichts" heisst auch nicht "Reflex" an der Figur
    h.a.set_step(a, "angewendet", 1)
    assert h.a.reflex({"was": "angewendet", "name": "Lied"}, "x")
    h.takt()
    assert "reflex" in h.a.runs
    h.a.switch(a, False)
    assert not h.a.reflex({"was": "angewendet"})


def test_gebrochen_kommt_mitten_im_auftrag_und_bleibt_solange_er_auf_die_antwort_wartet(halter):
    h = halter
    h.dazu("reflex", **REFLEX)
    h.d.is_busy, h.d.figure.last, h.listener.ton = lambda: True, "speaking", "ton"  # er fragt gerade, und das Lied des Reflexes läuft schon
    assert h.a.reflex({"was": "gebrochen", "name": "Lied"}, "gebrochen:lied")
    h.takt()
    assert "reflex" in h.a.runs
    h.d.figure.last = "listening"  # jetzt hört er auf die Antwort
    h.takt(0.1, 5)
    assert "reflex" in h.a.runs
    h.d.user_is_talking = lambda: True
    h.takt()
    assert not h.a.runs


def test_faellt_der_moment_aus_kommt_das_bisherige_und_nie_beides(halter):
    h, ersatz = halter, []
    h.dazu("reflex", **REFLEX)
    h.d.vorn = (5, 0, 0, 1920, 1080)  # Vollbild
    assert h.a.reflex({"was": "gelernt"}, "a", lambda: ersatz.append("stern"))
    h.takt(1, 20)
    assert not ersatz and not h.a.runs
    h.takt(10, 100)  # erst nach einer Viertelstunde ohne guten Augenblick
    assert ersatz == ["stern"] and [z for z in h.zeilen if z[0] == "reflex_zeichen"] == [("reflex_zeichen", {"was": "gelernt", "fehlt": ["gelernt"], "grund": "kommt später: vollbild"})]
    h.d.vorn = (5, 100, 80, 1100, 800)
    h.a.reflex({"was": "gelernt"}, "b", lambda: ersatz.append("stern"))
    h.takt()
    assert "reflex" in h.a.runs
    h.takt(1, 3)
    assert ersatz == ["stern"]


def test_gelernt_kommt_nach_dem_stopp_und_haelt_bis_dahin_niemanden_auf(halter):
    """Ein "Stopp" beendet, was läuft. Dass er es jetzt kann, erfährt man trotzdem, einen Moment später."""
    h = halter
    h.dazu("reflex", **REFLEX)
    h.dazu("ordner", anlass="Ordner gelesen")
    h.d.approval_card.open = True
    h.a.reflex({"was": "gelernt"}, "a")
    h.a.reflex({"was": "gebrochen"}, "b")
    h.takt(1, 3)
    h.a.halt("stopp")
    assert [w.thing for w in h.a._waiting] == ["a"]  # alles andere ist weg
    h.d.approval_card.open = False
    h.takt(1, 2)
    assert not h.a.runs
    h.takt(1, 4)
    assert "reflex" in h.a.runs and not h.a._waiting
    h.a.halt("ende")
    h.d.approval_card.open = True
    h.a.reflex({"was": "gelernt"}, "c")
    h.takt(1, 2)
    h.a.halt("ende")
    assert not h.a._waiting


def test_unterbricht_ihn_gleich_am_anfang_etwas_kommt_es_danach_nochmals(halter):
    h = halter
    h.dazu("reflex", **REFLEX)
    h.a.reflex({"was": "gelernt"}, "a")
    h.takt(1, 5)
    assert "reflex" in h.a.runs
    h.a.runs["reflex"].ready_at = h.clock.t  # eben erst zu sehen
    h.d.approval_card.open = True
    h.takt(0.1, 2)
    assert not h.a.runs and [w.thing for w in h.a._waiting] == ["a"]
    h.d.approval_card.open = False
    h.takt(1, 3)
    assert "reflex" in h.a.runs


def test_ein_liegengebliebener_abgeloester_ordner_ist_nirgends_zu_sehen_und_stoert_den_neuen_nicht(halter):
    """des Nutzers PC, 24.12.2026: In der App stand "Reflex gelernt", ausgeschaltet, "Noch ohne Anlass". So hiess es im ersten Stück, und "Neue Fassung holen" löscht nichts."""
    h = halter
    ordner(h.root, "reflex-gelernt", name={"de": "Reflex gelernt", "en": "Reflex learned"}, anlass="Reflex gelernt", hoechstens="einmal je Reflex")
    h.a.state.change("reflex-gelernt", an=False, werte={"staerke": 0}, zuletzt=h.a.wall_clock(), gesehen=["x"])  # was er dort je einstellte, gilt für niemanden
    h.dazu("reflex", **REFLEX)
    assert [a.id for a in h.a.available()] == ["reflex"] and ad.read_all(h.root)[1] == {} and h.a.find("Reflex gelernt") is None
    assert "reflex-gelernt" not in json.dumps([h.a.for_app(), ad.tool(h.a), h.a._overview()], ensure_ascii=False, default=str)
    h.a.warm_up("reflex")
    assert h.a.warm.addon.id == "reflex"
    assert h.a.reflex({"was": "gelernt"}, "a")
    h.takt(1, 5)
    assert list(h.a.runs) == ["reflex"] and ("addon", {"id": "reflex", "probe": False}) in h.zeilen
    assert (h.root / "reflex-gelernt" / "addon.json").is_file()  # gelöscht wird nichts


def test_waehrend_er_uebt_steht_er_schon_bereit_und_zeigt_nichts(halter):
    h = halter
    a = h.dazu("reflex", **REFLEX)
    h.a.warm_up("reflex")
    warm = h.a.warm
    bis(lambda: warm.ready_at is not None)
    assert not h.a.runs and not h.a.is_visible and warm.pids <= h.a.pids and bis(lambda: {n["art"] for n in h.erhalten("reflex")} == {"start", "schirme"})
    h.clock.t += 60
    h.a.warm_up("reflex")
    assert h.a.warm is warm
    h.a.reflex({"was": "gelernt", "name": "Lied"}, "x")
    h.takt()
    assert h.a.runs["reflex"] is warm and h.a.warm is None  # derselbe Prozess
    assert bis(lambda: [n for n in h.erhalten("reflex") if n["art"] == "los"])[0]["daten"]["name"] == "Lied"
    h.takt(1, 3)
    assert "reflex" in h.a.runs  # die Zeit zählt erst, seit man ihn sieht
    h.a.halt()
    h.a.warm_up("reflex")
    warm = h.a.warm
    h.clock.t += 200
    h.takt()
    assert h.a.warm is None and not warm.is_running
    h.a.warm_up("reflex")
    h.a.halt()
    assert h.a.warm is None and h.a.is_on(a)


def test_der_klang_schweigt_ohne_stimme_im_videomodus_und_waehrend_er_redet(halter):
    h = halter
    a = h.dazu("reflex", **REFLEX)
    def ton(): return h.a._situation()["ton"]
    h.d.voice.shows_along = True
    assert ton()
    h.d.user_is_talking = lambda: True
    assert not ton()
    h.d.user_is_talking, h.d.voice.shows_along = lambda: False, False
    assert not ton() and a


def test_ansehen_zeigt_bei_den_reflexen_jedes_mal_den_naechsten_moment_und_die_app_weiss_es(halter):
    h, app = halter, []
    h.d._for_app = N(send=lambda art, d: app.append(d))
    a = h.dazu("reflex", **REFLEX)
    for n in range(5):
        h.a.preview(a)
        lauf = h.a.runs["reflex"]
        bis(lambda: lauf.ready_at is not None)
        p = bis(lambda: [x for x in h.erhalten("reflex") if x["art"] == "probe"][n:])
        assert p[0].get("mal", 0) == n % 4
        h.takt()
        assert app[-1] == {"laeuft": "reflex", "schirm": [0, 0]}
        h.a.from_app({"id": "reflex", "tat": "stopp"})
        assert app[-1] == {"laeuft": ""} and not h.a.runs


# -- Eines nur für Aurora: der Lichtring statt der Reflexe ----------------------------------------------------------------------------------------------
RING = dict(anlass="ein Reflex wächst, sitzt, läuft, klappt nicht mehr oder ist repariert", hoechstens="jedes Mal", dauer_s=8, fuer="aurora", statt="reflex", braucht=["was", "stand", "von", "warum", "warte_s"],
            regler=[{"id": "angewendet", "name": {"de": "Wenn einer läuft"}, "werte": [{"de": "Lichtbogen"}, {"de": "mit Namen"}, {"de": "nichts"}], "standard": 0}, {"id": "lernt", "name": {"de": "Fortschritt"}, "werte": [{"de": "nichts"}, {"de": "kurz zeigen"}], "standard": 1}])


def beide(h, wer="aurora"):
    h.d.config.values["buehne"]["skin"] = wer
    alt = h.dazu("reflex", **REFLEX)
    ring = h.dazu("reflex-aurora", **RING)
    return alt, ring


def test_jede_figur_hat_genau_ein_add_on_fuer_die_reflexe(halter):
    h = halter
    alt, ring = beide(h)
    assert alt is not None and [a.id for a in h.a.available()] == ["reflex-aurora"] == [x["id"] for x in ad.for_page(h.a.state, h.root, "aurora")] and ring.reason == "reflex"
    h.d.config.values["buehne"]["skin"] = "morph"
    assert [a.id for a in h.a.available()] == ["reflex"] == [x["id"] for x in ad.for_page(h.a.state, h.root)] and h.a.find("reflex-aurora") is None
    echt = ad.read_all()[0]
    assert {a.id for a in echt} - {a.id for a in ad.suitable(echt, "aurora")} == {"reflex"} and {a.id for a in echt} - {a.id for a in ad.suitable(echt, "morph")} == {"reflex-aurora"}


@pytest.mark.parametrize("anders", [{"fuer": "drache"}, {"fuer": 3}, {"statt": "reflex"}, {"fuer": "aurora", "statt": "../x"}, {"fuer": "aurora", "statt": 4}])
def test_unsinn_bei_fuer_und_statt_ist_kein_add_on(tmp_path, anders):
    ordner(tmp_path, "x", **anders)
    assert ad.read_all(tmp_path)[0] == [] and ad.read_all(tmp_path)[1] == {"x": "fuer oder statt"}


def test_wer_die_reflexe_ausschaltete_bekommt_sie_auch_bei_aurora_nicht(halter):
    h = halter
    _, ring = beide(h)
    assert h.a.is_on(ring)
    h.a.state.change("reflex", an=False)
    assert not h.a.is_on(ring) and h.a.reflex({"was": "gelernt", "versuche": [1.0]}) is False
    h.a.switch(ring, True)  # sagt er es für Aurora anders, gilt das
    assert h.a.is_on(ring)
    h.a.state.change("reflex-aurora", an=None)
    h.a.state.change("reflex", an=False, kaputt="Fehler")  # das alte ging kaputt, das hat er nicht so gewollt
    assert h.a.is_on(ring)


@pytest.mark.parametrize("was", ["gelernt", "repariert"])
@pytest.mark.parametrize("versuche, soll", [([0.4, 0.92], True), ([], False), (None, False), ([0.0], False), ([True], False)])
def test_der_ring_schliesst_sich_nur_wenn_es_gemessen_ist(halter, was, versuche, soll):
    h, sonst = halter, []
    beide(h)
    assert h.a.reflex({"was": was, "name": "Lied", "stand": 3, "von": 3, "versuche": versuche}, "x", lambda: sonst.append(1)) is soll
    h.takt(0.1, 40)
    assert ("reflex-aurora" in h.a.runs) is soll and not sonst  # was stattdessen kommt, entscheidet, wer fragt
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
    lauf = h.a.runs["reflex-aurora"]
    assert bis(lambda: [n for n in h.erhalten("reflex-aurora") if n["art"] == "los"])[0]["daten"] == lernt
    wo = next(p for p in h.gesendet if p["art"] == "wo" and p["an"])
    assert "neben" not in wo and wo["platz"] is True and lauf.is_running  # der Ring liegt um sie, daneben braucht er keinen Platz. An platz erkennt die Bühne, dass ihr Körper jetzt daheim gebraucht wird (web/aurora_arbeit.js)
    h.a.halt()
    h.a.set_step(ring, "lernt", 0)
    assert h.a.reflex(lernt, "b") is True and not h.a._waiting  # abgeschaltet: Es ist nichts zu zeigen, und niemand zeigt etwas anderes
    h.d.config.values["buehne"]["skin"] = "morph"
    assert h.a.reflex(lernt, "c") is False and not h.a._waiting  # Morphs Add-on kennt das nicht


def test_laeuft_einer_zeichnet_die_buehne_den_bogen_sofort(halter):
    h = halter
    _, ring = beide(h)
    assert h.a.reflex({"was": "angewendet", "name": "Lied"}) is True and h.gesendet == [{"art": "sternchen"}] and not h.a._waiting
    h.a.set_step(ring, "angewendet", 2)
    assert h.a.reflex({"was": "angewendet", "name": "Lied"}) is True and len(h.gesendet) == 1


def test_der_ring_weiss_wie_sie_aussieht_und_ansehen_spielt_die_ganze_geschichte(halter):
    h = halter
    _, ring = beide(h)
    assert "look" not in h.a._situation()["figur"]
    h.d.config.values["aurora"] = {"look": "perle"}
    assert h.a._situation()["figur"]["look"] == "perle"
    for n in range(2):
        h.a.preview(ring)
        p = bis(lambda: [x for x in h.erhalten("reflex-aurora") if x["art"] == "probe"][n:])
        assert "mal" not in p[0]
        h.a.halt()


# -- Fokus und schwarzes Loch werden für eine Weile zur Figur -------------------------------------------------------------------------------------------
def test_bei_fokus_tritt_die_figur_zurueck_und_kommt_am_ende_wieder(halter):
    """"Das Konzentrieren ist crazy gut. Das Einzige, bleibt als Blob." Sein Fenster liegt unter der Bühne, also stand die Figur vor der Finsternis und ihrem Ring."""
    h = halter
    a = h.dazu("fokus", art="funktion", anlass="auf Zuruf", braucht=["fenster", "ende"], dauer_s=0)
    deckt = lambda: [n for n in h.gesendet if n["art"] == "deckt"]  # noqa: E731
    h.a.start(a, 1)
    h.takt(0.0)
    lauf = h.a.runs["fokus"]
    assert lauf.ready_at is not None or not deckt()  # erst, wenn dort wirklich etwas steht
    bis(lambda: h.takt(0.0) or deckt())
    h.takt(0.1, 3)
    assert deckt() == [{"art": "deckt", "wie": "unten", "s": 0.3, "ab": 0.0}] and h.a.is_focused()  # solange redet er von selbst wenig
    h.clock.t += 60
    h.takt(0.0)
    assert not h.a.is_focused()
    assert deckt()[-1]["wie"] == "" and deckt()[-1]["s"] > 0.3 and "fokus" in h.a.runs  # die Zeit ist um: Sie kommt hervor, während es hell wird
    h.a.start(a, 1)
    bis(lambda: h.takt(0.0) or deckt()[-1]["wie"] == "unten")
    h.a.halt()
    assert deckt()[-1]["wie"] == ""


def test_noch_eine_halbe_stunde_wird_es_dazwischen_nicht_hell_und_das_licht_folgt_einem_gezogenen_fenster(halter):
    h = halter
    a = h.dazu("fokus", art="funktion", anlass="auf Zuruf", braucht=["fenster", "ende"], dauer_s=0)
    h.a.start(a, 1)
    lauf = h.a.runs["fokus"]
    bis(lambda: lauf.ready_at is not None)
    h.a.start(a, 30)
    assert h.a.runs["fokus"] is lauf and lauf.is_running and lauf.ends_at == h.clock.t + 1800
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
    h.d.may_show_file_names = lambda: True
    namen = [(f"geheim_{i}.pdf", "datei") for i in range(200)]
    treffer = [f"geheim_{i}.pdf" for i in range(150, 160)]
    b = h.a.view
    assert b.show("/d", "Downloads", namen, treffer) and b.fits("/d") and not b.fits("/e")
    b.means(treffer)
    for n in treffer[:3]:
        b.moved(n, "Rechnungen")
    h.takt(0.3)
    los = bis(lambda: [x for x in h.erhalten("ordnerblick") if x["art"] == "los"])[0]["daten"]
    assert los["gesamt"] == 200 and len(los["eintraege"]) == 60 and {e["nr"] for e in los["eintraege"]} >= set(range(150, 160)) and los["eintraege"][0] == {"nr": 0, "name": "geheim_0.pdf", "art": "datei"}
    neu = bis(lambda: [x["daten"] for x in h.erhalten("ordnerblick") if x["art"] == "neu"])
    assert neu[0]["markiert"] == list(range(150, 160)) and neu[0]["bewegt"][0] == {"nr": 150, "ziel": "Rechnungen"} and len(neu) == 1  # gebündelt
    b.task_over()
    assert bis(lambda: [x for x in h.erhalten("ordnerblick") if x["art"] == "neu" and x["daten"].get("fertig")])
    h.a.halt()
    assert b.show("/d", "Downloads", namen)
    b.task_over()  # er sah nur hinein: Es heisst nicht "nichts Passendes", es geht still weg
    assert not h.a.runs
    h.a.set_step(a, "ab", 2)
    assert not b.show("/d", "Downloads", namen[:99])
    h.d.may_show_file_names = lambda: False
    assert not b.show("/d", "Downloads", namen) and "geheim" not in json.dumps(h.zeilen, default=str)


def test_ein_fehler_des_ordnerblicks_verraet_keinen_namen(halter):
    h = halter
    a = h.dazu("ordnerblick", seite="fehler", **BLICK)  # sagt in seinem Fehler "Boom"
    h.d.may_show_file_names = lambda: True
    h.a.view.show("/d", "Boom", [("Boom.pdf", "datei")])
    bis(lambda: h.takt(0.0) or "ordnerblick" not in h.a.runs)
    assert h.a.state.broken(a) and "Boom" not in json.dumps(h.zeilen, default=str) + h.a.state.path.read_text(encoding="utf-8")


def test_die_einstellung_gibt_es_und_sie_gilt_sofort():
    e = settings_catalog.SETTINGS_BY_ID["addons.an"]
    assert e.group == "versuche" and e.takes_effect == settings_catalog.AT_ONCE and e.default is True and not e.grants_rights
    assert settings_catalog.current_value(e, {}) is True and settings_catalog.current_value(e, {"addons": {"an": False}}) is False


def test_die_hilfen_dieses_tests_sind_da():
    assert shutil.which(sys.executable) and at.Buehne


# -- So, wie der Nutzer es benutzt: ohne Taste, mit Namen, "Karten: Nur bei Wichtigem", Opus, und mittendrin redet er weiter --------------------------------
@pytest.fixture
def wie_nutzer(bau, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    d = bau(opus=True)
    d.config["freigabe"].update(karten="wichtig", countdown_nur_mit_taste=False, einstellungen_nur_mit_taste=False, ja_ohne_taste=True)
    d.stage.pid, d.hands.world, d.hands.working_window = set(), N(inputs=lambda: N(keys=0)), lambda punkt=None: (3, 100, 80, 1100, 800)
    d.set_up_addons()
    d.addons._command = BEFEHL
    wurzel = tmp_path / "addons"
    for a in ad.read_all()[0]:  # die echten Beschreibungen, die Seite gespielt
        ziel = wurzel / a.id
        ziel.mkdir(parents=True)
        (ziel / "addon.json").write_bytes((a.folder / "addon.json").read_bytes())
        (ziel / "index.html").write_text("gut", encoding="utf-8")
    d.addons.root, d.addons._listed_at = wurzel, -1e9
    yield d
    d.addons.halt()
    d.config.values["addons"] = {"an": False}
    d.set_up_addons()


def ruf(**kw): return at.antwort(at.ruf("addon", **kw), grund="tool_use")


def test_fokus_mit_namen_andere_auftraege_dazwischen_und_stopp(wie_nutzer):
    from test_alltag import sagen
    d = wie_nutzer
    d.claude.antworten = [ruf(tu="los", id="fokus", minuten=30, fertig=True)]
    sagen(d, "Morph, ey ich muss mich jetzt mal eine halbe Stunde konzentrieren", taste=False)
    lauf = d.addons.runs["fokus"]
    assert lauf.minutes == 30 and not d.claude.antworten and not [p for p in d.stage.post if p["art"] == "karte"]
    assert not d.voice.said and len(d.claude.auftraege) == 1 and d.claude.zurueck == ""  # man sieht es ja: kein Wort dazu, und keine zweite Runde
    bis(lambda: d.addons.check() or lauf.state == "laeuft")
    sagen(d, "Morph, wie heisst die Hauptstadt von Peru", taste=False)
    for _ in range(5):
        d.addons.check()
    assert "fokus" in d.addons.runs  # ein anderer Auftrag und sein Reden stören Fokus nicht
    assert re.search(r"Eingestellt: .*Fokus läuft noch (?:30|29) Minuten \(Alles wird dunkel ausser Ihrem Fenster.*in Ihrem Bild sehen Sie das nie\)", d.no_modes.text())  # sonst handelte Claude an ihm vorbei
    sagen(d, "Stopp", taste=False)
    assert not d.addons.runs
    bis(lambda: lauf.process.poll() is not None, 3)
    d.claude.antworten = [ruf(tu="liste"), at.antwort(at.text("Es blieben 30 Minuten, ich mache weiter."))]
    sagen(d, "Morph, mach da weiter mit dem Dunkel", taste=False)
    assert "es blieben 30 Minuten" in d.claude.zurueck


def test_ein_falscher_aufruf_wird_claude_erklaert_und_nichts_laeuft(wie_nutzer):
    from test_alltag import sagen
    d = wie_nutzer
    d.claude.antworten = [ruf(tu="los", id="schwarzes-loch"), ruf(tu="ansehen", id="schwarzes-loch"), at.antwort(at.text("Bitte sehr."))]
    sagen(d, "Morph, zeig mir mal das schwarze Loch", taste=False)
    assert list(d.addons.runs) == ["schwarzes-loch"] and d.addons.runs["schwarzes-loch"].is_demo
    d.claude.antworten = [ruf(tu="aus", id="schwarzes-loch", fertig=True)]
    sagen(d, "Morph, das nervt, lass das in Zukunft", taste=False)
    assert not d.addons.runs and not d.addons.is_on(d.addons.find("schwarzes-loch"))


def test_scheitern_und_spaeter_schaffen_am_ganzen_auftrag(wie_nutzer, monkeypatch):
    from test_alltag import sagen
    d, gab = wie_nutzer, []
    monkeypatch.setattr(d.addons, "occasion", lambda grund, daten=None, ding="": gab.append((grund, (daten or {}).get("was"))))
    monkeypatch.setattr(ad, "LONG_S", 0.0)
    d.claude.antworten = [at.antwort(at.text("Das konnte ich nicht exportieren."))]
    sagen(d, "Morph, exportier die Präsentation Lineare Algebra als Video", taste=False)
    d.claude.antworten = [at.antwort(at.text("Exportiert, das Video liegt daneben."))]
    sagen(d, "Morph, exportier die Präsentation Lineare Algebra jetzt als Video", taste=False)
    assert gab == [("naht", "riss"), ("naht", "heilt")]
