"""Sich selbst umstellen (umstellen.py): des Nutzers Bitten in seinen Worten, "Zurück", Wünsche, und was dabei nie geschieht."""
import json
import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import einstellungen as e, konfig, umstellen, werkzeuge  # noqa: E402
from dirigent.gewohnheiten import Gewohnheiten  # noqa: E402
from dirigent.weiche import verstehe  # noqa: E402
from dirigent.wichtig import WIE  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401


@pytest.fixture
def morph(bau, tmp_path):  # noqa: F811
    werkzeuge.einstellung_erweitern(True)

    def neu(nutzer=False):
        d = bau()
        d.vorwaermen = lambda: None
        d.gewohnheiten = d.werkzeuge.gewohnheiten = Gewohnheiten(None)
        d.umstellen = d.werkzeuge.umstellen = umstellen.Umstellen(d, tmp_path)
        d.werkzeuge.einstellen = d.claude_stellt_um
        if nutzer:  # so ist es bei ihm: "Karten: Nur bei Wichtigem", umstellen auch über den Namen
            d.k["freigabe"].update(karten="wichtig", einstellungen_nur_mit_taste=False, countdown_nur_mit_taste=False)
        d.umstellen.pruefe(gleich=True)
        return d
    yield neu
    werkzeuge.einstellung_erweitern(False)  # die Liste der Werkzeuge gehört dem ganzen Prozess: Der nächste Test findet sie wie vorher
    werkzeuge.papier_schalten(False)
    werkzeuge.werkzeug_schalten({"name": "nachlesen"}, False)


def bitte(d, satz, *rufe, taste=True, schluss="OK"):
    """Er sagt es, Claude ruft diese Werkzeuge."""
    d.claude.antworten = [*(at.antwort(at.ruf(n, **a)) for n, a in rufe), at.antwort(at.text(schluss))]
    d.satz(satz, taste)
    fertig(d)
    return d


def stelle(name, neu): return ("einstellung", {"was": "wert", "name": name, "neu": neu})
def datei(): return konfig.lies(konfig.WURZEL).werte


# -- umstellen ------------------------------------------------------------------------------------------------------------------------
def test_langsamer_beim_klicken_und_zurueck(morph):
    d = bitte(morph(), "Sei etwas langsamer beim Klicken", stelle("hand.klickpause_s", "mehr"))
    assert d.werkzeuge.klickpause_s == 0.25 == datei()["hand"]["klickpause_s"] and "Ruhe vor dem Klick: jetzt 0.25, vorher 0." in d.mund.gesagt[-1]
    bitte(d, "Noch etwas mehr", stelle("hand.klickpause_s", "0,8 Sekunden"))
    assert d.werkzeuge.klickpause_s == 0.8
    n = len(d.claude.auftraege)
    d.satz("Nein, lieber wie vorher", True)
    fertig(d)
    assert len(d.claude.auftraege) == n and d.werkzeuge.klickpause_s == 0.25 == datei()["hand"]["klickpause_s"]  # ohne Claude
    d.satz("Zurück", True)
    fertig(d)
    assert d.werkzeuge.klickpause_s == 0 and "Zurückgestellt" in d.mund.gesagt[-1]


def test_die_ruhe_vor_dem_klick_wirkt_und_stopp_beendet_sie(morph):
    d = morph()
    w = d.werkzeuge
    w.neues_bild()
    uhr = [0.0]
    w.uhr, w.schlafe, w.klickpause_s = lambda: uhr[0], lambda s: uhr.__setitem__(0, uhr[0] + s), 1.0
    w.fuehre_aus("left_click", {"coordinate": [100, 100]}, True)
    assert uhr[0] >= 1.0 and [t[0] for t in d.haende.taten()] == ["left_click"]
    w.schlafe = lambda s: d.stopp.set()
    with pytest.raises(werkzeuge.Gestoppt):
        w.fuehre_aus("left_click", {"coordinate": [100, 100]}, True)
    assert len(d.haende.taten()) == 1


def test_der_rahmen_geht_sofort_weg(morph):
    d = bitte(morph(), "Lass das mit dem Rand um die Fenster", stelle("buehne.rahmen", "aus"))
    assert d.werkzeuge.rahmen_an is False and datei()["buehne"]["rahmen"] is False and {"art": "arbeit", "an": False} in d.buehne.post


def test_zurueck_gilt_auch_fuer_feste_saetze_und_fuers_fenster(morph):
    d = morph()
    d.satz("Mach die Tafel hell", True)
    fertig(d)
    e.setze(d, "buehne.figur", 1.5)  # ein Klick im Fenster
    d.satz("mach das rückgängig", True)
    fertig(d)
    assert d.k["buehne"]["figur"] == 1.0
    assert not d.claude.auftraege


def test_zurueck_nach_etwas_anderem_gehoert_claude(morph):
    """Danach hat er ein Fenster verschoben: "Zurück" meint jetzt wohl das."""
    d = bitte(morph(), "Lass den Rand weg", stelle("buehne.rahmen", "aus"))
    bitte(d, "Leg den Editor nach links", ("fenster", {"titel": "Editor", "platz": "links"}))
    bitte(d, "Zurück")
    assert d.claude.auftraege[-1].endswith("Zurück") and d.werkzeuge.rahmen_an is False
    bitte(d, "Nein, ich meine das mit dem Rand, mach das wieder", ("einstellung", {"was": "zurueck"}))
    assert d.werkzeuge.rahmen_an is True


def test_eine_gewohnheit_laesst_sich_zuruecknehmen(morph):
    d = morph()
    d.satz("Ab jetzt immer: Spotify auf den linken Bildschirm", True)
    fertig(d)
    assert len(d.gewohnheiten.alle) == 1
    d.satz("Zurück", True)
    fertig(d)
    assert d.gewohnheiten.alle == [] and "Gewohnheit" in d.mund.gesagt[-1]


def test_mit_seinem_namen_genuegt_es_bei_nutzer(morph):
    d = morph(nutzer=True)
    d.wie_taste = lambda text, eigen: WIE
    bitte(d, "Morph, lass die Karten doch etwas länger stehen", stelle("freigabe.countdown_s", "mehr"), taste=False)
    assert d.k["freigabe"]["countdown_s"] == 4 and d.freigabe.countdown_s == 4


# -- was nie einfach so geschieht -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, neu", [("kosten.je_tag", "50"), ("freigabe.countdown_s", "1"), ("pfoertner.zahlwoerter", "aus"), ("freigabe.karten", "wichtig"), ("freigabe.ja_ohne_taste", "an")])
def test_was_mehr_erlaubt_oder_kostet_fragt_er_zuerst(morph, name, neu):
    d = morph()
    d.k.werte.setdefault("pfoertner", {})["zahlwoerter"], d.k["freigabe"]["ja_ohne_taste"] = True, False  # die öffentliche Vorgabe
    davor = e.jetzt(d.k.werte)
    bitte(d, "Stell das bitte so ein, wie es dort steht", stelle(name, neu))
    assert e.jetzt(d.k.werte) == davor and "Soll ich" in d.mund.gesagt[-1] and d.alltag.angebot is not None
    d.satz("Ja", True)
    fertig(d)
    assert e.jetzt(d.k.werte) != davor


def test_auch_ein_zurueck_zu_mehr_rechten_fragt(morph):
    d = morph()
    e.setze(d, "freigabe.karten", "wichtig")
    d.umstellen.pruefe(gleich=True)
    d.satz("Karten immer", True)
    fertig(d)
    d.satz("Zurück", False)
    d.satz("Zurück", True)
    fertig(d)
    assert konfig.karten(d.k) == "immer" and "Damit darf ich wieder mehr" in d.mund.gesagt[-1]
    d.satz("Ja", True)
    fertig(d)
    assert konfig.karten(d.k) == "wichtig"


@pytest.mark.parametrize("name", ["tasten.stopp", "gehirn.weg", "verbinden.an", "ohr.modell", "seiten", "dirigent/pfoertner.py", ""])
def test_was_es_hier_nicht_gibt(morph, name):
    d = morph()
    r = d.werkzeuge.runde([at.ruf("einstellung", was="wert", name=name, neu="an")])[0]
    assert r["is_error"] and "gibt es hier nicht" in r["content"] and not d._danach


def test_ein_chat_stellt_nichts_um_und_wuenscht_nichts(morph):
    d = morph()
    d.chat.vom_chat = True
    for was in ("wert", "zurueck", "wunsch"):
        assert "Abgelehnt" in d.umstellen.von_claude(was, "buehne.rahmen", "aus")
    assert not d._danach and not d.umstellen.wuensche.alle


def test_ohne_taste_fragt_die_oeffentliche_fassung(morph):
    d = bitte(morph(), "Morph, lass den Rand weg", stelle("buehne.rahmen", "aus"), taste=False)
    assert d.werkzeuge.rahmen_an and "Soll ich «Rahmen um das Fenster» von An auf Aus stellen?" in d.mund.gesagt[-1]


# -- Wünsche ----------------------------------------------------------------------------------------------------------------------------
def test_ein_wunsch_steht_auf_der_liste_und_zaehlt_mit(morph, tmp_path):
    d = morph()
    for satz in ("Mach beim Klicken ein leises Geräusch", "Beim Klicken ein leises Geräusch machen"):
        bitte(d, "Morph, " + satz, ("einstellung", {"was": "wunsch", "name": satz}), schluss="Das kann ich noch nicht, es steht jetzt auf Ihrer Wunschliste.")
    alle = json.loads((tmp_path / "wuensche.json").read_text(encoding="utf-8"))
    assert len(alle) == 1 and alle[0]["mal"] == 2 and "Wunschliste" in d.claude.zurueck and d.umstellen.fuer_app()[0]["text"].startswith("Mach beim Klicken")
    assert "Wunschliste" in d.umstellen.liste() and d.umstellen.wuensche.weg(alle[0]["text"]) and not umstellen.Wuensche(tmp_path / "wuensche.json").alle


# -- das Experiment selbst ----------------------------------------------------------------------------------------------------------------
def test_ausgeschaltet_weiss_claude_nichts_davon():
    w = next(x for x in werkzeuge.EIGENE if x["name"] == "einstellung")
    davor = json.dumps(w, ensure_ascii=False)
    werkzeuge.einstellung_erweitern(True)
    assert "hand.klickpause_s" in w["description"] and "wunsch" in w["input_schema"]["properties"]["was"]["enum"]
    werkzeuge.einstellung_erweitern(True)
    werkzeuge.einstellung_erweitern(False)
    assert json.dumps(w, ensure_ascii=False) == davor and "wunsch" not in davor


def test_jede_einstellung_ohne_satz_nennt_die_beschreibung():
    """Neu ohne festen Satz? Dann findet Claude sie hier von selbst."""
    text = umstellen.beschreibung()
    ohne_weg = [x.id for x in e.EINSTELLUNGEN if not any(w.satz[0] for w in x.werte) and not x.wie[0] and not x.werkzeug and x.id not in umstellen.NIE and x.art != "liste"]
    assert len(ohne_weg) > 20 and [i for i in ohne_weg if i not in text] == []
    assert len(text) < 3700


@pytest.mark.parametrize("satz, meint", [("Zurück", True), ("Mach das wieder rückgängig", True), ("Nein, lieber wie vorher", True), ("Stell das bitte zurück", True), ("Undo that", True), ("Put it back", True),
                                         ("Geh zurück zur Suche", False), ("Leg die Datei zurück", False), ("Schreib Tim zurück", False), ("Zurück zum ersten Tab", False), ("Ruf ihn zurück", False)])
def test_ein_blosses_zurueck(satz, meint):
    from dirigent.weiche import norm
    assert bool(umstellen.ZURUECK.match(norm(satz))) is meint and verstehe(satz).art != "umstellen"


@pytest.mark.parametrize("ident, neu, jetzt, soll", [("mund.tempo", "mehr", "1.0", "1.15"), ("buehne.schrift", "mehr", 1.0, 1.15), ("buehne.figur", "Klein", 1.0, 0.8), ("kosten.je_tag", "weniger", 5.0, 4), ("schwarm.max_helfer", "zwei wären gut, also 2", 4, 2),
                                                     ("buehne.video_untertitel", "aus", True, False), ("ohr.woerter", "Velmira", "Quorlan", "Quorlan, Velmira"), ("tasten.sprechen", "F9", "rshift", "f9"), ("gehirn.gruendlichkeit", "mehr", "low", "medium")])
def test_werte_in_worten(ident, neu, jetzt, soll):
    assert umstellen.deute(e.NACH_ID[ident], neu, jetzt) == soll


def test_was_am_anschlag_ist_sagt_er():
    with pytest.raises(e.FalscherWert, match="Anschlag"):
        umstellen.deute(e.NACH_ID["hand.klickpause_s"], "mehr", 3.0)
    with pytest.raises(e.FalscherWert):
        umstellen.deute(e.NACH_ID["buehne.rahmen"], "vielleicht", True)


# -- des Nutzers Bitten, durchgespielt -----------------------------------------------------------------------------------------------------------
# Was er sagt, wie Claude es umstellen soll und was danach gilt. Fest: ein Satz, den die Weiche schon kennt. Bis 0.9.1 gab es für die meisten hier keinen Weg.
BITTEN = [
    ("Sei etwas langsamer beim Klicken", "hand.klickpause_s", "mehr", 0.25), ("Zeig mir erst zwei Sekunden, wo du klickst", "hand.klickpause_s", "2", 2.0), ("Mach den Rand da weg, der nervt", "buehne.rahmen", "aus", False),
    ("Lass das mit dem Licht um den Mauszeiger", "buehne.zeiger", "aus", False), ("Du bist mir viel zu laut", "mund.lautstaerke", "60", 60), ("Red ein bisschen leiser als sonst", "mund.lautstaerke", "weniger", 80),
    ("Gib mir mehr Zeit bei den Karten", "freigabe.countdown_s", "mehr", 4), ("Lass die Karte länger stehen, bis ich geantwortet habe", "freigabe.warten_s", "300", 300), ("Mach keine Untertitel mehr im Video", "buehne.video_untertitel", "aus", False),
    ("Red im Video ruhig auch", "buehne.video_stumm", "aus", False), ("Gib nicht mehr als zwei Dollar am Tag aus", "kosten.je_tag", "2", 2.0), ("Nimm nur zwei Helfer", "schwarm.max_helfer", "2", 2),
    ("Schreib den Namen Velmira immer richtig", "ohr.woerter", "Velmira", "Velmira"), ("Tipp den Text, statt ihn einzufügen", "gehirn.einfuegen_ab", "0", 0), ("Such nichts mehr im Internet nach", "lernen.nachlesen", "aus", False),
    ("Schau genauer hin, du liest das Kleine nicht", "gehirn.bild_tokens", "2400", 2400), ("Wart nicht so lange, bis du nach dem Ja anfängst", "freigabe.bedenkzeit_s", "8", 8), ("Hör auf, mitzudenken, während ich rede", "gehirn.vorausdenken", "aus", False),
    ("Zeichne erst, wenn du fertig bist", "gehirn.mitzeichnen", "aus", False), ("Nimm F9 als Sprechtaste", "tasten.sprechen", "f9", "f9"), ("Mach die Helferfenster schneller zu", "schwarm.fenster_offen_min", "weniger", 20),
    ("Mach die Schrift noch grösser", "buehne.schrift", "mehr", 1.15), ("Werd ein bisschen kleiner", "buehne.figur", "weniger", 0.8), ("Denk gründlicher, auch bei Kleinem", "gehirn.gruendlichkeit", "mehr", "medium"), ("Sprich etwas schneller als jetzt", "mund.tempo", "mehr", "1.15"),
]
FEST = [("Red nicht so viel", "knapp"), ("Die Tafel lieber hell", "aussehen"), ("Bleib auf dem linken Bildschirm", "arbeitsschirm"), ("Mach dich kleiner", "groesse"), ("Ab jetzt immer: Spotify auf den linken Bildschirm", "gewohnheit"), ("Red bitte langsamer", "stimme")]


@pytest.mark.parametrize("satz, ident, neu, soll", BITTEN, ids=[b[0][:24] for b in BITTEN])
def test_nutzers_bitten_haben_alle_einen_weg(morph, satz, ident, neu, soll):
    d = morph()
    d.freigabe.warten_s, d.mund.stimme_neu = 120, lambda: None
    bitte(d, satz, stelle(ident, neu))
    assert e.gilt_jetzt(e.NACH_ID[ident], d.k.werte) == soll == e.gilt_jetzt(e.NACH_ID[ident], datei()), d.claude.zurueck
    assert d.alltag.angebot is None and (": jetzt" in d.mund.gesagt[-1] or ident == "buehne.figur")  # das kennt schon die Weiche
    d.satz("Nein, wie vorher", True)
    fertig(d)
    assert e.gilt_jetzt(e.NACH_ID[ident], d.k.werte) != soll or d.alltag.angebot is not None


@pytest.mark.parametrize("satz, art", FEST)
def test_und_diese_gehen_ohne_claude(satz, art):
    assert verstehe(satz).art == art


def test_leiser_heisst_leiser(monkeypatch):
    """Nur seine Stimme, und nie stumm, auch wenn in der Datei Unsinn steht."""
    assert konfig.lautstaerke({"mund": {"lautstaerke": 60}}) == 0.6 and konfig.lautstaerke({"mund": {"lautstaerke": 0}}) == 0.1 and konfig.lautstaerke({"mund": {"lautstaerke": "viel"}}) == 1.0 == konfig.lautstaerke({})
    np = pytest.importorskip("numpy")
    from types import SimpleNamespace as N
    from dirigent.mund import Mund
    gespielt = []
    sd = N(play=lambda ton, rate: gespielt.append(ton), sleep=lambda ms: None, get_stream=lambda: N(active=False), stop=lambda: None)
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    m = object.__new__(Mund)
    m._runde, m.pegel, m.beim_sprechen, m.laut = 1, lambda v: None, lambda an: None, lambda: 0.5
    import threading
    m.toent = threading.Event()
    m._spiele(np.full(2000, 1000, np.int16), 24000, 1)
    assert gespielt[0].dtype == np.int16 and gespielt[0].max() == 500


# -- die drei Schalter ------------------------------------------------------------------------------------------------------------------------
def test_die_experimente_gehen_einzeln_an_und_aus(bau, tmp_path, monkeypatch):  # noqa: F811
    """Ausgeschaltet: kein Werkzeug, kein Wort im Prompt, nicht einmal geladen. Und der vorgewärmte Claude Code mit der alten Liste gilt nicht mehr."""
    monkeypatch.setattr(konfig, "datenordner", lambda: tmp_path)
    for m in ("nachlesen", "papier", "umstellen"):
        monkeypatch.delitem(sys.modules, f"dirigent.{m}", raising=False)
    d = bau()
    d.gewohnheiten, gewaermt = Gewohnheiten(None), []
    d.vorwaermen = lambda: gewaermt.append(werkzeuge.LISTE_STAND[0])
    d.k.werte["lernen"] = dict.fromkeys(("nachlesen", "papier", "umstellen"), False)
    davor = json.dumps(werkzeuge.EIGENE, ensure_ascii=False)
    try:
        d.lernen_stellen()
        assert json.dumps(werkzeuge.EIGENE, ensure_ascii=False) == davor and not {"dirigent.nachlesen", "dirigent.papier"} & set(sys.modules) and d.umstellen is None and not gewaermt
        for was, werkzeug in (("nachlesen", "nachlesen"), ("papier", "papier"), ("umstellen", None)):
            assert e.setze(d, f"lernen.{was}", True) == "sofort"
            assert getattr(d.werkzeuge, was) is not None and (werkzeug is None or werkzeug in werkzeuge.EIGENE_NAMEN)
        assert len(gewaermt) == 3 == len(set(gewaermt))
        d.lernen_stellen()
        assert len(gewaermt) == 3  # nichts geändert, nichts verworfen
    finally:
        for was in ("nachlesen", "papier", "umstellen"):
            e.setze(d, f"lernen.{was}", False)
    assert json.dumps(werkzeuge.EIGENE, ensure_ascii=False) == davor and d.werkzeuge.papier is None and datei()["lernen"] == dict.fromkeys(("nachlesen", "papier", "umstellen"), False)


def test_die_wunschliste_kommt_ins_fenster(morph):
    from dirigent.fuerapp import FuerApp
    d = morph()
    gesendet = []
    f = FuerApp(d, sende=lambda art, daten=None: gesendet.append((art, daten)))
    d.umstellen.wuensche.dazu("Beim Klicken ein Geräusch machen")
    f.wuensche()
    f.wuensche()
    assert [a for a, _ in gesendet] == ["wuensche"] and gesendet[0][1]["eintraege"][0]["text"] == "Beim Klicken ein Geräusch machen"
    f.nimm("tu", {"was": "wunsch_weg", "text": "Beim Klicken ein Geräusch machen"})
    assert gesendet[-1] == ("wuensche", {"eintraege": []}) and not d.umstellen.wuensche.alle
