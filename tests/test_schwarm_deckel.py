"""Schwarm: warum die Helfer sofort am Deckel endeten, und
die Behebung: Helfer mit eigenem Modell (Vorgabe Haiku), Deckel je Modell, die Grenzen unter [kosten] verteilt statt geteilt
gerissen, ein deutlicher Satz je Helfer an einer Grenze. Mit Attrappen, deren Nutzung je Runde wächst wie bei einem echten
Helfer (Annahmen in schwarm.TYPISCH und schwarm.REICHLICH, nicht gemessen)."""
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import test_schwarm as ts  # noqa: E402
from test_schwarm_wege import ersatz  # noqa: E402,F401  (Fixture: nachgebautes Claude Code)
from dirigent import konfig, kosten, weiche  # noqa: E402
from dirigent import schwarm as sw  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402

K = konfig.lies()
R = K.regeln
HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"
# Eine ältere einstellungen.toml am PC (ein Update ersetzt sie nie): dort steht noch die alte Vorgabe und kein Modell
ALT_AM_PC = {"weg": "api", "max_helfer": 4, "je_helfer": 0.25, "fenster_offen_min": 30, "text_max": 5000}


def nutzung(kw, annahme):
    """Wie ein echter Helfer: Runde k liest den Verlauf aus dem Cache und schreibt die neue Seite hinein."""
    grund, je, aus = annahme
    k = ts.runde(kw) + 1
    gelesen, geschrieben = (0, grund + je) if k == 1 else (grund + (k - 1) * je, je)
    return N(input_tokens=0, output_tokens=aus, cache_read_input_tokens=gelesen, cache_creation_input_tokens=geschrieben)


def echt(kw, *bloecke, annahme=sw.TYPISCH):
    a = at.antwort(*bloecke)
    a.model, a.usage = kw["model"], nutzung(kw, annahme)  # der Dienst nennt das Modell, mit dem er gerechnet hat
    return a


def liest_endlos(annahme, fertig_nach=None):
    """Helfer-Regie: liest Seite um Seite; mit fertig_nach in dieser Runde fertig. Leiter und Zusammenfassung antworten kurz."""
    def regie(kw):
        r = ts.rolle(kw)
        if r == "leiter":
            a = ts.zerlegt(*[(f"T{i}", f"Teil {i}", "") for i in range(1, 5)])
            a.model = kw["model"]
            return a
        if r == "zusammen":
            a = at.antwort(at.text("Zusammengefasst."))
            a.model = kw["model"]
            return a
        if fertig_nach is not None and ts.runde(kw) + 1 >= fertig_nach:
            return echt(kw, at.ruf("fertig", ergebnis=f"Fund {ts.teilauftrag(kw)}"), annahme=annahme)
        return echt(kw, at.ruf("lies_seite"), annahme=annahme)
    return regie


def helfer(tmp_path, modell, deckel, annahme, b=None):
    b = b or ts.buch(tmp_path)
    k = ts.Klient(liest_endlos(annahme))
    anfrager = sw.Anfrager(lambda: k, K, b, threading.Event(), Protokoll(None))
    h = sw.Helfer(1, sw.Teil("T", "Finde etwas"), anfrager, R, threading.Event(), ts.Seite(), protokoll=Protokoll(None),
                  deckel_usd=deckel, modell=modell, gruendlichkeit="low")
    h.klient = k
    return h


def leiter(tmp_path, schwarm, grenzen=(1.0, 5.0, 40.0), schon=0.0, haupt=SONNET):
    werte = {**K.werte, "schwarm": dict(schwarm), "gehirn": {**K.werte["gehirn"], "modell": haupt}}
    b = kosten.Kostenbuch(tmp_path / "k.json", *grenzen)
    if schon:
        b.buchen(schon)  # der laufende Auftrag des Hauptprogramms (Schwarm als Werkzeug über die API)
    gesagt = []
    l = sw.Leiter(None, konfig.Konfig(werte, R), b, R, threading.Event(), Protokoll(None), buehne=at.Buehne(), haus=ts.Haus(),
                  ansage=gesagt.append)
    l.gesagt = gesagt
    return l


def mit_klient(l, regie):
    k = ts.Klient(regie)
    l.anfrager.klient = lambda: k
    return k


# -- Ursache ----------------------------------------------------------------------------------------------------------
def test_ursache_opus_reisst_den_alten_deckel_nach_wenigen_runden():
    """schwarm.py Helfer.lauf (Deckel vor jeder Runde) mit 0.25 USD und dem Hauptmodell: Mit Opus kostet eine Runde mit Seite
    und Denken 5 bis 13 Cent, nach 2 bis 5 Runden ist der Deckel weg; ein Vergleich auf zwei Seiten braucht mehr."""
    assert sw.runden_fuer(OPUS, 0.25, sw.REICHLICH) <= 3 and sw.runden_fuer(OPUS, 0.25, sw.TYPISCH) <= 5
    assert sw.runden_fuer(OPUS, 0.25, (3000, 6000, 4000)) <= 2  # mit "Denk gründlich" (high) denkt Opus länger
    assert sw.runden_fuer(SONNET, 0.25, sw.REICHLICH) <= 6


def test_ursache_opus_mit_altem_deckel_im_helfer(tmp_path):
    e = helfer(tmp_path, OPUS, 0.25, sw.REICHLICH).lauf()
    assert e.art == "grenze" and e.grund == "deckel" and e.runden <= 3 and "Kostendeckel" in e.text


def test_ursache_grenze_je_auftrag_trifft_alle_zugleich(tmp_path):
    """Vier Helfer mit je 0.25 USD und Zerlegen sind mehr als die Grenze je Auftrag (1 USD), und beim Schwarm als Werkzeug
    zählt der laufende Auftrag des Hauptprogramms mit: Die Helfer enden dann alle an der gemeinsamen Grenze (kosten.pruefen in
    Anfrager.frage), nicht an ihrem eigenen Deckel. So lief der Schwarm vor der Behebung."""
    b = kosten.Kostenbuch(tmp_path / "k.json", 1.0, 5.0, 40.0)
    b.buchen(0.35)
    helfer_ = [helfer(tmp_path, OPUS, 0.25, sw.TYPISCH, b=b) for _ in range(4)]
    for i, h in enumerate(helfer_, 1):
        h.nr = i
    ergebnisse = []
    faeden = [threading.Thread(target=lambda h=h: ergebnisse.append(h.lauf())) for h in helfer_]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join(10)
    assert len(ergebnisse) == 4 and all(e.art == "grenze" for e in ergebnisse)
    assert any(e.grund == "kosten:Auftrag" for e in ergebnisse)  # die gemeinsame Grenze, nicht der eigene Deckel


# -- Deckel je Modell -------------------------------------------------------------------------------------------------
def test_deckel_tabelle_haiku_20_runden_opus_mindestens_8():
    assert sw.runden_kosten(HAIKU, 20, sw.REICHLICH) < sw.DECKEL[HAIKU]
    assert sw.runden_kosten(HAIKU, 20, (3000, 6000, 4000)) < sw.DECKEL[HAIKU]  # auch mit mehr Denken und über 100 000 Tokens
    assert sw.runden_fuer(HAIKU, sw.DECKEL[HAIKU], sw.REICHLICH) == sw.MAX_RUNDEN == 20
    assert sw.runden_fuer(OPUS, sw.DECKEL[OPUS], sw.REICHLICH) >= 8 and sw.runden_fuer(OPUS, sw.DECKEL[OPUS], sw.TYPISCH) >= 10
    assert sw.runden_fuer(OPUS, sw.DECKEL[OPUS], (3000, 6000, 4000)) >= 6
    assert sw.runden_fuer(SONNET, sw.DECKEL[SONNET], sw.REICHLICH) >= 8


def test_haiku_reicht_fuer_alle_20_runden(tmp_path):
    h = helfer(tmp_path, HAIKU, sw.DECKEL[HAIKU], sw.REICHLICH)
    e = h.lauf()
    assert e.art == "grenze" and e.grund == "runden" and e.runden == 20 and e.usd < sw.DECKEL[HAIKU]
    assert {a["model"] for a in h.klient.anfragen} == {HAIKU}


@pytest.mark.parametrize("modell", [OPUS, SONNET])
def test_opus_und_sonnet_mindestens_8_runden(tmp_path, modell):
    e = helfer(tmp_path, modell, sw.DECKEL[modell], sw.REICHLICH).lauf()
    assert e.art == "grenze" and e.grund == "deckel" and e.runden >= 8 and e.usd <= sw.DECKEL[modell]


def test_deckel_haelt_vor_der_runde_an_die_ihn_ueberschritte(tmp_path):
    e = helfer(tmp_path, OPUS, 0.30, sw.TYPISCH).lauf()
    assert e.grund == "deckel" and e.usd <= 0.30 and "nach" in e.text


# -- Einstellungen ----------------------------------------------------------------------------------------------------
def test_alte_einstellungen_am_pc_bekommen_haiku_und_den_neuen_deckel(tmp_path):
    e = leiter(tmp_path, ALT_AM_PC).einstellung
    assert e["modell"] == HAIKU and e["je_helfer"] == "auto" and e["deckel"] == sw.DECKEL[HAIKU] and e["gruendlichkeit"] == "low"


@pytest.mark.parametrize("roh,modell,deckel", [
    ({"modell": OPUS}, OPUS, 0.75), ({"modell": "sonnet"}, SONNET, 0.40), ({"modell": "gpt-9"}, HAIKU, 0.15),
    ({"modell": 5}, HAIKU, 0.15), ({"modell": OPUS, "je_helfer": 0.5}, OPUS, 0.5), ({"je_helfer": -1}, HAIKU, 0.15),
    ({"je_helfer": "viel"}, HAIKU, 0.15), ({"weg": "gemini", "gemini_modell": "g"}, HAIKU, sw.DECKEL_GEMINI)])
def test_einstellung_modell_und_deckel(tmp_path, roh, modell, deckel):
    e = leiter(tmp_path, {**sw.VORGABEN, **roh}).einstellung
    assert (e["modell"], e["deckel"]) == (modell, deckel)


def test_einstellungen_toml_im_programmordner():
    s = K.werte["schwarm"]
    assert s["modell"] == HAIKU and s["je_helfer"] == "auto" and s["gruendlichkeit"] == "low"


# -- der ganze Schwarm ------------------------------------------------------------------------------------------------
def test_schwarm_mit_haiku_und_alten_einstellungen(tmp_path):
    """Ältere einstellungen.toml am PC, Grenze je Auftrag 1 USD. Alle vier Helfer kommen ans Ziel; die Helfer denken mit
    Haiku, Zerlegen und Zusammenfassen mit dem Hauptmodell; die Ansage nennt Modell und Kosten."""
    l = leiter(tmp_path, ALT_AM_PC, haupt=OPUS)
    k = mit_klient(l, liest_endlos(sw.REICHLICH, fertig_nach=12))
    e = l.los("Vergleiche vier Shops", 4)
    assert e.art == "fertig" and [x.art for x in e.teile] == ["fertig"] * 4 and [x.runden for x in e.teile] == [12] * 4
    assert {a["model"] for a in k.von("helfer")} == {HAIKU} and {a["model"] for a in k.von("leiter") + k.von("zusammen")} == {OPUS}
    for a in k.von("helfer"):  # Haiku 5.5: kein fallbacks (gibt es dort nicht), kein thinking, kein tool_choice, effort aus [schwarm]
        assert "fallbacks" not in a and "betas" not in a and "thinking" not in a and "tool_choice" not in a
        assert a["output_config"] == {"effort": "low"}
    assert all("fallbacks" in a for a in k.von("leiter"))  # Opus behält den Ausweich-Dienst
    assert "mit Haiku" in l.gesagt[0] and "je Helfer 15 Cent für alle 20 Runden" in l.gesagt[0]
    assert l.kosten.auftrag < 1.0


def test_opus_mit_grenze_je_auftrag_verteilt_statt_alle_zugleich(tmp_path):
    """Vier Helfer mit Opus (je 75 Cent) passen nicht unter 1 USD je Auftrag, von dem der Hauptauftrag schon 30 Cent hat: Jeder
    bekommt seinen Teil, die Ansage sagt es, und jeder endet an seinem eigenen Deckel mit einem deutlichen Satz."""
    l = leiter(tmp_path, {**ALT_AM_PC, "modell": OPUS}, schon=0.30)
    mit_klient(l, liest_endlos(sw.TYPISCH))
    e = l.los("Vergleiche vier Shops", 4)
    assert "Ihre Kostengrenze je Auftrag lässt jedem Helfer nur" in l.gesagt[0] and "mit Opus" in l.gesagt[0]
    assert [x.grund for x in e.teile] == ["deckel"] * 4  # nie "kosten:Auftrag": keiner stirbt an der gemeinsamen Grenze
    assert all(x.runden >= 2 for x in e.teile) and l.kosten.auftrag <= 1.0
    assert e.art == "grenze" and "Helfer 1 hat sein Budget von" in e.text and "Helfer 4 hat sein Budget von" in e.text
    assert "Helfer 2 hat sein Budget von" in e.fuer_claude()


def test_grenze_reicht_nicht_fuer_eine_runde(tmp_path):
    l = leiter(tmp_path, {**ALT_AM_PC, "modell": OPUS}, schon=0.95)
    mit_klient(l, liest_endlos(sw.TYPISCH))
    e = l.los("Vergleiche", 4)
    assert e.art == "fehler" and "nicht einmal eine Runde" in e.text and "Haiku" in e.text
    assert l._haus.seiten == {} and l.kosten.auftrag == pytest.approx(0.95)  # kein Fenster, nichts gekostet


def test_ein_helfer_am_deckel_wird_gesagt_nicht_still(tmp_path):
    l = leiter(tmp_path, {**ALT_AM_PC, "je_helfer": 0.01})

    def regie(kw):
        if ts.rolle(kw) == "helfer" and ts.teilauftrag(kw) == "Teil 1":
            return echt(kw, at.ruf("fertig", ergebnis="Fund 1"))
        return liest_endlos(sw.TYPISCH)(kw)
    mit_klient(l, regie)
    e = l.los("Vergleiche", 2)
    assert e.art == "fertig" and e.text.startswith("Zusammengefasst.")
    assert "Helfer 2 hat sein Budget von 1 Cent nach" in e.text and "Helfer 1 hat" not in e.text


def test_kostengrenze_des_tages_wird_genannt(tmp_path):
    l = leiter(tmp_path, {**ALT_AM_PC, "max_helfer": 1, "modell": SONNET}, grenzen=(5.0, 0.20, 40.0))
    mit_klient(l, liest_endlos(sw.TYPISCH))
    e = l.los("Suche", 1)
    assert "Ihre Kostengrenze je Tag lässt jedem Helfer nur" in l.gesagt[0]
    assert e.teile[0].grund == "deckel" and "Helfer 1 hat sein Budget von" in e.text and l.kosten.tag() <= 0.20


def test_grenz_saetze():
    s = sw.HelferErgebnis(2, "T", "grenze", "x", 7, 0.14, 3.0, "deckel", 0.15)
    assert sw.grenz_satz(s) == "Helfer 2 hat sein Budget von 15 Cent nach 7 Runden aufgebraucht."
    assert "Kostengrenze je Tag" in sw.grenz_satz(sw.HelferErgebnis(1, "T", "grenze", "x", 3, grund="kosten:Tag"))
    assert "20 Runden nicht ans Ziel" in sw.grenz_satz(sw.HelferErgebnis(1, "T", "grenze", "x", 20, grund="runden"))
    assert sw.betrag(1.05) == "1,05 Dollar" and sw.betrag(0.004) == "unter 1 Cent" and sw.betrag(0.15) == "15 Cent"


# -- Abo: kein Geld-Deckel, das Helfermodell kommt an ------------------------------------------------------------------
def test_abo_ohne_geld_deckel_mit_helfermodell(tmp_path, ersatz):
    k = konfig.Konfig({**K.werte, "schwarm": {**ALT_AM_PC, "weg": "abo", "modell": OPUS},
                       "gehirn": {**K.werte["gehirn"], "modell": SONNET}}, R)
    gesagt = []
    l = sw.Leiter(None, k, ts.buch(tmp_path), R, threading.Event(), Protokoll(None), fragen=lambda *a: True, buehne=at.Buehne(),
                  haus=ts.Haus(), ansage=gesagt.append, cli=lambda: (ersatz.claude, ersatz.daten, "privat"))
    l.kosten.buchen(100.0)  # alle API-Grenzen weit überschritten: auf dem Abo zählt das nicht
    e = l.los("Vergleiche den Monitor", 2)
    assert e.art == "fertig" and all(x.art == "fertig" for x in e.teile) and e.usd == 0.0
    helfer_args = [a["args"] for a in ersatz.aufrufe() if "stream-json" in a["args"]]
    frage_args = [a["args"] for a in ersatz.aufrufe() if "stream-json" not in a["args"]]
    assert len(helfer_args) == 2 and all(a[a.index("--model") + 1] == OPUS for a in helfer_args)
    assert frage_args and all(a[a.index("--model") + 1] == SONNET for a in frage_args)  # Zerlegen, Zusammenfassen: Hauptmodell
    assert "mit Opus über Ihr Abo" in gesagt[0] and "Dollar" not in gesagt[0] and "Cent" not in gesagt[0]


# -- Sprachbefehl "Schwarm mit Haiku" ---------------------------------------------------------------------------------
@pytest.mark.parametrize("satz,name", [
    ("Schwarm mit Haiku", "haiku"), ("Schwarm mit Opus", "opus"), ("Schwarm mit Sonnet", "sonnet"), ("Helfer auf Opus", "opus"),
    ("Morph, Schwarm mit Opus", "opus"), ("Nimm Haiku für den Schwarm", "haiku"), ("Stell die Helfer auf Sonnet um", "sonnet"),
    ("Der Schwarm ab jetzt mit Haiku", "haiku")])
def test_sprachbefehl_schwarm_modell(satz, name):
    b = weiche.verstehe(satz, lambda n: False)
    assert (b.art, b.teile) == ("schwarm_modell", (name,))


@pytest.mark.parametrize("satz,art", [("Nimm Haiku", "modell"), ("Schwarm, geh auf opus.com und nimm Sonnet", "schwarm"),
                                      ("Schwarm: auf Opus.com nachsehen", "schwarm"), ("Schwarm übers Abo", "schwarm_weg")])
def test_sprachbefehl_schwarm_modell_nur_als_ganzer_satz(satz, art):
    assert weiche.verstehe(satz, lambda n: False).art == art


def test_fester_befehl_merkt_das_helfermodell(tmp_path, monkeypatch):
    from dirigent import __main__ as haupt
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    d = object.__new__(haupt.Dirigent)
    d.k, d.protokoll, d.buehne, d.mund, d._leiter = konfig.lies(tmp_path), Protokoll(None), at.Buehne(), at.Mund(), None
    d.figur = at.figur(d.buehne)
    gehirn = d.k["gehirn"]["modell"]
    assert d.fest(weiche.verstehe("Schwarm mit Opus", lambda n: False)) is True
    assert konfig.lies(tmp_path).werte["schwarm"]["modell"] == OPUS and d.k["gehirn"]["modell"] == gehirn  # Hauptmodell bleibt
    assert d.mund.gesagt[-1].startswith("Ab jetzt denken die Helfer mit Opus.") and "75 Cent" in d.mund.gesagt[-1]
    d.fest(weiche.verstehe("Schwarm mit Haiku", lambda n: False))
    assert konfig.lies(tmp_path).werte["schwarm"]["modell"] == HAIKU and "alle 20 Runden" in d.mund.gesagt[-1]
    d.k.werte["schwarm"]["je_helfer"] = 0.25  # ältere einstellungen.toml am PC, noch ohne Leiter (frisch gestartet)
    d.fest(weiche.verstehe("Schwarm mit Opus", lambda n: False))
    assert "höchstens 75 Cent" in d.mund.gesagt[-1] and sw.deckel_fuer(HAIKU, 0.25) == sw.DECKEL[HAIKU]
    assert sw.deckel_fuer(OPUS, 0.5) == 0.5
