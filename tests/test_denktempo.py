"""Wie gründlich er denkt, und warum etwas dauert (tempo.py). Anlass: Am 22.12. galt ein gesprochenes "Effort auf max" für immer und für alles, ein Auftrag
brauchte 7 Minuten, und niemand sah, warum."""
import datetime as dt
import json
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent import abo, bericht, konfig, tempo, texte
from dirigent.protokoll import Protokoll
from dirigent.tempo import Denktiefe, Wahl
from dirigent.weiche import nur_mit_taste, verstehe
from test_alltag import antwort, bau, blasen, fertig, sagen  # noqa: F401
from test_vorwaermen import ersatz, laeufe, mit, prompts, warte_bis  # noqa: F401

K = konfig.lies()


class Uhr:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


# -- 1. Gründlich nur, solange es gemeint ist ------------------------------------------------------------------------------------------
def tiefe(grund="low"):
    uhr = Uhr()
    return Denktiefe(lambda: grund, uhr), uhr


def test_faellt_von_selbst_zurueck():
    d, uhr = tiefe()
    d.sag("max")
    assert d.waehle("Und warum ist das so?") == Wahl("max", "gesagt", "schwer")
    d.fertig()
    uhr.t += tempo.BEZUG_S - 1
    assert d.waehle("Und beim zweiten?").stufe == "max"
    d.fertig()
    uhr.t += tempo.BEZUG_S + 1  # nichts mehr dazu
    assert d.waehle("Was steht heute an?") == Wahl("low", "grundstufe", "")


def test_auch_wer_dranbleibt_faellt_nach_einer_halben_stunde_zurueck():
    d, uhr = tiefe()
    d.sag("high")
    stufen = []
    for _ in range(8):
        stufen.append(d.waehle("Und weiter?").stufe)
        d.fertig()
        uhr.t += 300
    assert stufen == ["high"] * 6 + ["low"] * 2 and tempo.HOECHSTENS_S == 1800


def test_ein_langer_auftrag_verliert_sie_nicht_mittendrin():
    d, uhr = tiefe()
    d.sag("high")
    d.waehle("Beweis mir den Satz")
    uhr.t += 1200
    assert d.gilt() == "high"
    d.fertig()
    assert d.gilt() == "high"


@pytest.mark.parametrize("satz", ["Mach das Fenster zu", "Öffne Spotify", "Klick auf Weiter", "Leg Chrome links", "Scroll nach unten", "Close the window", "Turn the volume down", "Wie spät ist es?"])
def test_leichtes_denkt_nie_gruendlich(satz):
    """Der gemeldete Fall: "Mach das Fenster zu" auf Stufe 4 von 5."""
    d, uhr = tiefe("xhigh")
    assert d.waehle(satz) == Wahl("low", "leicht", "leicht")
    d.sag("max")
    assert d.waehle(satz).stufe == "low"
    d.fertig()
    uhr.t += tempo.BEZUG_S + 1
    assert d.gilt() is None  # Leichtes hält sie nicht am Leben


@pytest.mark.parametrize("satz, art", [("Mach mir eine Zusammenfassung", "schwer"), ("Öffne Chrome und vergleich die Preise", "schwer"), ("Erklär mir Eigenwerte", "schwer"), ("Zeig mir in 3D ein Triebwerk", "schwer"),
                                       ("Such die drei billigsten Flüge", ""), ("Schreib Tom, dass ich komme", ""), ("Lösch die Datei", ""), ("Mach weiter", ""), ("Und weiter?", ""), ("Go on", "")])
def test_im_zweifel_nicht_leicht(satz, art):
    assert tempo.art_von(satz) == art


@pytest.mark.parametrize("satz, ja", [("Überleg gut und erklär mir die Kettenregel", True), ("Denk mehr nach und mal mir ein Haus", True), ("Erklär mir das, und nimm dir Zeit", True), ("Think hard about this and solve it", True),
                                      ("Denk daran, mehr Milch zu kaufen", False), ("Denk dran mehr Milch zu kaufen", False), ("Schreib ihm, er soll gut nachdenken", False), ("Was denkst du genau darüber?", False)])
def test_im_satz_verlangt_gilt_fuer_diesen_auftrag(satz, ja):
    d, _ = tiefe()
    w = d.waehle(satz)
    assert (w.stufe, w.grund) == (("high", "im Satz") if ja else ("low", "grundstufe")) and d.gilt() == ("high" if ja else None)


@pytest.mark.parametrize("satz, teile", [("Denk ab jetzt immer gründlich", ("high", "immer")), ("Ab jetzt immer Effort auf max", ("max", "immer")), ("Morph, denk ab jetzt immer mehr nach", ("+1", "immer")), ("Always think harder", ("high", "immer")),
                                         ("Ab jetzt gründlich denken", ("high",)), ("Denk mehr nach", ("+1",))])
def test_nur_immer_aendert_die_grundstufe(satz, teile):
    b = verstehe(satz, weckwoerter=["morph"])
    assert (b.art, b.teile) == ("denken", teile) and nur_mit_taste(b) == ("einstellung" if "immer" in teile else "")


def test_ab_jetzt_immer_bleibt_eine_gewohnheit_wenn_es_nicht_ums_denken_geht():
    assert verstehe("Ab jetzt immer auf Deutsch antworten").art == "gewohnheit" and verstehe("Denk immer an die Milch").art == "frei"


def stufe_in_datei():
    return konfig.lies(konfig.WURZEL)["gehirn"]["gruendlichkeit"]


def anfragen_mit_stufe(d):
    """Welche Stufe jeder Auftrag wirklich an Claude mitgab."""
    d.werkzeuge.denkwahl, stufen, alt = d.denkwahl, [], d.claude.stream

    def stream(**kw):
        stufen.append(kw["output_config"]["effort"])
        return alt(**kw)
    d.claude.stream = stream
    return stufen


def test_von_satz_zu_satz(bau):  # noqa: F811
    d = bau()
    stufen = anfragen_mit_stufe(d)
    sagen(d, "Was steht hier?", "Effort auf max", "Was steht hier?", "Klick auf Weiter", "Und warum?", "Denk wieder normal", "Und jetzt?")
    assert stufen == ["low", "max", "low", "max", "low"] and stufe_in_datei() == "low"
    assert "Stufe 5 von 5. Danach wieder wie sonst" in " ".join(d.mund.gesagt)
    assert [(z["stufe"], z["stufe_grund"]) for z in d.protokoll.zeilen if z["ereignis"] == "tempo"] == [("low", "grundstufe"), ("max", "gesagt"), ("low", "leicht"), ("max", "gesagt"), ("low", "grundstufe")]


def test_immer_wird_gemerkt_und_normal_hebt_es_auf(bau):  # noqa: F811
    d = bau()
    stufen = anfragen_mit_stufe(d)
    sagen(d, "Denk ab jetzt immer gründlich", "Und was heisst das?", "Mach die Musik lauter")
    assert stufe_in_datei() == "high" and stufen == ["high", "low"]
    sagen(d, "Denk mehr nach", "Denk wieder normal")
    assert stufe_in_datei() == "high" and d.denktiefe.gilt() is None  # zuerst nur das Gesagte
    sagen(d, "Denk wieder normal")
    assert stufe_in_datei() == "low"


def test_ohne_taste_gilt_es_gleich_aber_immer_nur_nach_einem_ja(bau):  # noqa: F811
    d = sagen(bau(), "Morph, denk mehr nach", taste=False)
    assert d.denktiefe.gilt() == "medium" and d.alltag.angebot is None
    sagen(d, "Morph, denk ab jetzt immer gründlich", taste=False)
    assert stufe_in_datei() == "low" and "Soll ich das tun?" in d.mund.gesagt[-1]


def test_schneller_beendet_das_gruendliche_denken(bau):  # noqa: F811
    d = sagen(bau(), "Denk extra gründlich", "Was steht hier?", "Schneller!")
    assert d.denktiefe.gilt() is None and d.denkwahl() == Wahl("low", "eilig")
    sagen(d, "Denk mehr nach")
    assert not d.eilig() and d.denktiefe.gilt() == "medium"  # und umgekehrt


@pytest.mark.parametrize("stufe, gesagt", [("xhigh", 4), ("max", 5), ("medium", 2), ("low", 0)])
def test_nach_dem_update_bremst_die_alte_stufe_nicht_weiter(bau, tmp_path, stufe, gesagt):  # noqa: F811
    d, marke = bau(), tmp_path / "denkstufe.json"
    d._grundstufe(stufe)
    d._alte_stufe = d.grundstufe_pruefen(marke)
    assert stufe_in_datei() == "low" and d._alte_stufe == gesagt
    d._alte_stufe_sagen()
    d._alte_stufe_sagen()
    assert len(d.mund.gesagt) == bool(gesagt) and (not gesagt or f"Stufe {gesagt} von 5" in d.mund.gesagt[0])
    d._grundstufe("high")  # danach ausdrücklich gewollt, auch von Hand in der Datei: bleibt für immer
    assert d.grundstufe_pruefen(marke) == 0 and stufe_in_datei() == "high"


def test_kommt_er_nicht_voran_denkt_er_mehr_auch_wenn_es_leicht_klang(bau):  # noqa: F811
    d = bau()
    d._wahl = d.denktiefe.waehle("Öffne das Fenster")
    d._staerker(True)
    assert d.denkwahl() == Wahl("medium", "kommt nicht voran", "leicht")
    d._staerker(False)
    assert d.denkwahl().stufe == "low"


# -- "Detailreicher, und nimm dir Zeit" ------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Zeichne es detailreicher", "Zeichne mir das Triebwerk mit mehr Details", "Mach es schöner", "Viel detailreicher bitte", "Etwas genauer", "Bitte schöner", "Zeig mir ein Abwassersystem, lass dir ruhig Zeit",
                                  "Erklär mir das genauer", "Zeichne ein Herz, das darf ruhig länger dauern", "Mal mir ein schöneres Haus, nimm dir Zeit", "Draw it in more detail", "Make it nicer", "More detailed please", "Take your time and draw a cell"])
def test_sorgfalt_verlangt(satz):
    assert tempo.will_sorgfalt(satz)


@pytest.mark.parametrize("satz", ["Zeichne ein Dreieck", "Schreib Tom, es war ein schöner Abend", "Das war ein schöner Tag", "Schreib Tom, er soll es genauer zeichnen", "Was ist genauer, eine Atomuhr oder eine Quarzuhr?", "Zeig mir die Details zur Bestellung",
                                  "Öffne die Details", "Ich habe keine Zeit", "Wie viel Zeit habe ich noch?", "Send Tom more details"])
def test_das_ist_keine_bitte_um_sorgfalt(satz):
    assert not tempo.will_sorgfalt(satz)


HAUS = {"form": "modell", "text": "Haus", "teile": [{"art": "quader", "punkte": [[0, 0, 0], [4, 3, 3]], "text": "Mauer"}]}


def test_detailreicher_gilt_fuer_diesen_auftrag_und_was_direkt_folgt(bau):  # noqa: F811
    d = bau()
    stufen, texte_an_claude, alt = anfragen_mit_stufe(d), [], d.claude.stream

    def stream(**kw):
        texte_an_claude.append(kw["messages"][0]["content"][-1]["text"])
        return alt(**kw)
    d.claude.stream = stream
    d.werkzeuge.neues_bild()
    sagen(d, "Zeichne ein Dreieck")
    d.werkzeuge._w_zeichne([HAUS], dauer_s=300)
    sagen(d, "Mach es schöner")
    assert any(z[2].get("text") == "Haus" for z in d.werkzeuge.zeichnungen)  # bleibt stehen: Claude baut es aus
    sagen(d, "Und noch einen Kamin dazu", "Was steht heute im Kalender?", "Und morgen?")
    assert stufen == ["low", "high", "high", "low", "low"] and stufe_in_datei() == "low"
    sorgfalt = ["Sorgfalt vor Tempo" in t for t in texte_an_claude]
    assert sorgfalt == [False, True, True, False, False]  # der gewöhnliche Weg bekommt kein Wort mehr
    assert "vorlage" in texte_an_claude[1] and "Teile haben" in texte_an_claude[1] and texte_an_claude[1].splitlines()[-1] == "Auftrag: Mach es schöner"
    assert d.mund.gesagt.count("Gern, dafür nehme ich mir einen Moment mehr Zeit.") == 1  # er sagt es vorher, einmal


def test_die_erlaubte_zahl_der_teile_kommt_aus_dem_werkzeug(monkeypatch):
    from dirigent import werkzeuge
    monkeypatch.setitem(werkzeuge._FORM["properties"]["teile"], "maxItems", 77)
    assert "bis 77 Teile" in tempo.sorgfalt_text()


def test_auch_ueber_das_abo_geht_der_satz_mit(ersatz, tmp_path):  # noqa: F811
    h, w, _ = ersatz()
    gewaehlt(w, "high", "im Satz")
    h.vorwaermen()
    h.auftrag("klick")
    gewaehlt(w, "high", "grundstufe")  # wer immer gründlich denkt, will trotzdem keine Riesenzeichnungen
    h.vorwaermen()
    h.auftrag("klick")
    assert ["Sorgfalt vor Tempo" in p["prompt"] for p in prompts(tmp_path)] == [True, False]


def test_mitten_im_auftrag_erfaehrt_es_claude_mit_dem_naechsten_ergebnis(bau):  # noqa: F811
    d = bau()
    d.werkzeuge.denkwahl, d.werkzeuge.zurufe, ende = d.denkwahl, d.alltag.zurufe, threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.arbeit.start()
    d.satz("Viel detailreicher bitte", True)
    assert "Sorgfalt vor Tempo" in str(d.werkzeuge.runde([at.ruf("wische")])[0]["content"]) and not d.alltag.vorgemerkt
    ende.set()


# -- 2. Man sieht es -----------------------------------------------------------------------------------------------------------------------
def test_die_figur_zeigt_die_stufe_dieses_auftrags(bau):  # noqa: F811
    d = bau()
    d.figur.schlaeft = False
    d.denktiefe.sag("xhigh")
    from test_figuren import JS
    assert "zustand === 'thinking' && +aussehen.stufe > 0 ? 'tief' : 'mint'" in JS  # in Ruhe nichts
    d._wahl = d.denktiefe.waehle("Und warum?")
    assert d._aussehen_jetzt()["stufe"] == 3
    d._wahl = d.denktiefe.waehle("Mach das Fenster zu")
    assert d._aussehen_jetzt()["stufe"] == 0


def ueberlegt(bau, satz="Was steht hier?", **k):  # noqa: F811
    d = bau(**k)
    d.werkzeuge.denkwahl, d.claude.warte = d.denkwahl, threading.Event()
    d.satz(satz, True)
    assert warte_bis(lambda: d._auftrag_seit and not d._dauert_gesagt)
    return d


def test_nach_acht_sekunden_sagt_die_blase_einmal_warum(bau):  # noqa: F811
    d = ueberlegt(bau)
    d.dauert_pruefen()
    assert "knifflig" not in blasen(d)
    d._auftrag_seit -= 9
    d.dauert_pruefen()
    d.dauert_pruefen()
    assert blasen(d).count("Das ist knifflig") == 1 and d.mund.gesagt == []
    d.claude.warte.set()
    fertig(d)
    d._auftrag_seit -= 9
    d.dauert_pruefen()
    assert blasen(d).count("Das ist knifflig") == 1


def test_handelt_redet_oder_wartet_er_sagt_die_blase_nichts(bau):  # noqa: F811
    d = ueberlegt(bau)
    d._auftrag_seit -= 9
    d.werkzeuge.mitten = True
    d.dauert_pruefen()
    d.werkzeuge.mitten, d.werkzeuge.runde_ende = False, time.monotonic()  # eben noch etwas getan
    d.dauert_pruefen()
    d.werkzeuge.runde_ende = -1e9
    d.mund.spricht.set()
    d.dauert_pruefen()
    assert "knifflig" not in blasen(d)
    d.claude.warte.set()


def test_nur_einer_redet(bau):  # noqa: F811
    """Hat schon jemand gesagt, dass es dauert, schweigt dieser Hinweis."""
    d = ueberlegt(bau)
    d._auftrag_seit -= 9
    d.dauert_angesagt()
    d.dauert_pruefen()
    assert "knifflig" not in blasen(d)
    d.claude.warte.set()


@pytest.mark.parametrize("phase, stufe, wort", [("denkt", "xhigh", "Stufe 4 von 5"), ("schreibt:zeichne", "low", "Zeichnung"), ("schreibt:zeichne", "max", "Zeichnung"), ("ueberlast", "max", "überlastet"), ("startet", "low", "startet"),
                                                ("schreibt:left_click", "low", "knifflig"), ("", None, "knifflig")])
def test_die_blase_nennt_den_wahren_grund(phase, stufe, wort):
    schluessel, werte = tempo.blase(phase, stufe)
    assert wort in texte.T(schluessel, **werte)


def test_claude_code_verraet_was_er_gerade_tut():
    lauf = abo.Lauf(lambda s: None)
    gesehen = []
    for e in ({"type": "system", "subtype": "api_retry", "attempt": 1}, {"type": "stream_event", "event": {"type": "message_start"}},
              {"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "thinking"}}},
              {"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "tool_use", "name": "mcp__dirigent__zeichne"}}}):
        lauf.zeile(json.dumps(e))
        gesehen.append(lauf.phase)
    assert gesehen == ["ueberlast", "", "denkt", "schreibt:zeichne"] and lauf.ueberlast == 1


# -- 3. "Warum bist du so langsam?" -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Warum bist du so langsam?", "Warum dauert das so lange?", "Wieso dauert das denn so lange", "Warum brauchst du so lange?", "Warum bist du manchmal so ultra langsam?", "Why are you so slow?", "Why does this take so long?",
                                  "Why is it taking so long", "What's taking so long?"])
def test_die_frage_versteht_er_selbst(satz):
    assert verstehe(satz).art == "langsam"


@pytest.mark.parametrize("satz", ["Warum ist Word so langsam?", "Warum ist mein PC so langsam?", "Warum dauert es so lange, bis der Bus kommt?", "Warum lädt die Seite so langsam?", "Why is my internet so slow?"])
def test_nach_anderem_fragt_man_claude(satz):
    assert verstehe(satz).art == "frei"


def messwert(d, **z):
    d.protokoll.schreibe("tempo", weg="abo", **{"gesamt_s": 5.0, "modell_s": 4.0, "erstes_s": 2.0, "start_s": 0.2, "vorgewaermt": True, "bis_aktion_s": 2.9, "bis_antwort_s": 2.5, "runden": 1, "stufe": "low", "modell": "claude-opus-5-5", **z})


@pytest.mark.parametrize("werte, wort", [
    ({}, "wie üblich"), ({"erstes_s": 14.0, "bis_antwort_s": 14.5, "bis_aktion_s": 14.8}, "14 Sekunden, obwohl"), ({"erstes_werkzeug": "zeichne", "bis_aktion_s": 12.4}, "die Zeichnung"),
    ({"runden": 9, "modell_s": 25.0}, "9 Schritte"), ({"karte_s": 12.0}, "auf Ihr Ja"), ({"warten_s": 8.0}, "Fenster und Seiten"), ({"vorgewaermt": False, "start_s": 4.0, "erstes_s": 6.0}, "noch nicht bereit"),
    ({"ueberlast": 2, "erstes_s": 20.0}, "überlastet")])
def test_der_grund_kommt_aus_den_messungen(bau, werte, wort):  # noqa: F811
    d = bau()
    messwert(d, **werte)
    sagen(d, "Warum bist du so langsam?")
    assert wort in d.mund.gesagt[-1] and not d.claude.auftraege and d.alltag.angebot is None


def test_bei_hoher_stufe_bietet_er_an_sie_zu_senken_und_ja_genuegt(bau):  # noqa: F811
    d = bau()
    d._grundstufe("xhigh")
    messwert(d, erstes_s=9.0, stufe="xhigh")
    sagen(d, "Morph, warum bist du so langsam?", taste=False)
    assert "Stufe 4 von 5" in d.mund.gesagt[-1] and "Soll ich wieder normal denken?" in d.mund.gesagt[-1]
    d.alltag.stimme_fertig()
    sagen(d, "Ja", taste=False)
    assert stufe_in_datei() == "low" and not d.claude.auftraege


def test_knapper_speicher_wird_genannt(bau):  # noqa: F811
    d = bau()
    d.speicher = N(letzte=N(ram="knapp"))
    messwert(d, vorgewaermt=False, start_s=4.0, erstes_s=6.0)
    sagen(d, "Warum bist du so langsam?")
    assert "Arbeitsspeicher ist knapp" in d.mund.gesagt[-1]


def test_mitten_im_auftrag_antwortet_er_sofort_und_ja_kuerzt_ab(bau):  # noqa: F811
    d = bau()
    d.werkzeuge.denkwahl, d.werkzeuge.eilig, d.claude.warte = d.denkwahl, d.eilig, threading.Event()
    sagen(d, "Effort auf max")
    d.satz("Beweis mir den Satz von Pythagoras", True)
    assert warte_bis(lambda: d._auftrag_seit)
    d.satz("Warum dauert das so lange?", True)
    assert "Stufe 5 von 5" in d.mund.gesagt[-1] and "abkürzen" in d.mund.gesagt[-1] and d.beschaeftigt()
    d.satz("Ja", True)
    assert d.eilig() and not d.alltag.vorgemerkt
    d.claude.warte.set()
    fertig(d)


def test_ohne_du_und_lange_her_meint_es_den_bildschirm(bau):  # noqa: F811
    d = bau()
    sagen(d, "Warum dauert das so lange?")
    assert d.claude.auftraege == ["Warum dauert das so lange?"]
    sagen(d, "Warum bist du so langsam?")
    assert len(d.claude.auftraege) == 1


def test_was_er_waehrenddessen_sagte_war_nicht_der_auftrag():
    jetzt = dt.datetime.now().astimezone()
    zeile = lambda ereignis, vor, **k: {"zeit": (jetzt - dt.timedelta(seconds=vor)).isoformat(), "ereignis": ereignis, **k}  # noqa: E731
    zeilen = [zeile("satz", 12, seit_satzende_s=3.4), zeile("satz", 5, seit_satzende_s=0.3), zeile("tempo", 1, gesamt_s=11.0, bis_aktion_s=6.0)]
    assert tempo.letzter(zeilen)[1]["seit_satzende_s"] == 3.4
    assert tempo.woran({"erstes_s": 2.0, "start_s": 0.1, "vorgewaermt": True}, zeilen[0])[0] == "erkennung"


def test_denk_mehr_nach_mitten_im_auftrag_erfaehrt_claude_sofort(bau):  # noqa: F811
    d = bau()
    d.werkzeuge.denkwahl, d.werkzeuge.zurufe, ende = d.denkwahl, d.alltag.zurufe, threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.arbeit.start()
    d.satz("Denk mehr nach", True)
    e = d.werkzeuge.runde([at.ruf("wische")])[0]
    assert "gründlicher nachdenken" in str(e["content"]) and "Sorgfalt vor Tempo" in str(e["content"]) and d.denktiefe.gilt() == "medium" and not d.alltag.vorgemerkt
    ende.set()


# -- Für das Vorausdenken: Claude beginnt, bevor der Satz da ist -------------------------------------------------------------
def test_was_ohne_den_satz_gilt_und_ob_es_noch_passt(bau):  # noqa: F811
    def reicht(davor, jetzt): return abo.AboHirn._stufe_reicht(None, N(stufe=davor), jetzt)
    d = bau()
    assert d.denkwahl() == Wahl("low", "grundstufe") and not d.denkwahl().sorgfalt  # vor dem Satz
    faelle = {}
    for satz in ("Öffne Spotify", "Was steht hier?", "Zeichne es detailreicher"):
        davor = d.denkwahl().stufe
        d._wahl = d._denkwahl_fuer(satz)
        faelle[satz] = (davor, d.denkwahl().stufe, reicht(davor, d.denkwahl().stufe))
        d._tempo_ende()
    assert faelle == {"Öffne Spotify": ("low", "low", True), "Was steht hier?": ("low", "low", True), "Zeichne es detailreicher": ("low", "high", False)}
    assert d.denkwahl().stufe == "low"  # "detailreicher" gilt nur, was daran anschliesst: Das weiss man erst mit dem Satz
    sagen(d, "Effort auf max")
    assert d.denkwahl() == Wahl("max", "gesagt") and reicht("max", d._denkwahl_fuer("Und warum?").stufe)
    assert reicht("max", d._denkwahl_fuer("Mach das Fenster zu").stufe)  # wer schon alles gelesen hat, ist auch dann schneller; "Schneller!" bricht ihn ab


def test_eine_stufe_wird_nur_einmal_gestellt():
    p = N(stufe="low")
    assert abo.stelle_um(p, "low") == "" == abo.stelle_um(p, None) and '"effortLevel": "high"' in abo.stelle_um(p, "high") and p.stufe == "high" and abo.stelle_um(p, "high") == ""


# -- 4. Die Stufe je Auftrag, ohne neuen Claude Code --------------------------------------------------------------------------------------
def gewaehlt(w, stufe, grund="gesagt"):
    w.denkwahl = lambda: Wahl(stufe, grund, "schwer")


def stufen(tmp_path):
    datei = tmp_path / "claude_ersatz.py.stufe"
    return datei.read_text().split() if datei.exists() else []


def test_andere_stufe_und_trotzdem_vorgewaermt(ersatz, tmp_path):  # noqa: F811
    """War: verworfen und kalt gestartet, am PC rund 2 s."""
    h, w, p = ersatz()
    h.vorwaermen()
    gewaehlt(w, "xhigh")
    assert h.auftrag("klick").text == "Geklickt warm" and stufen(tmp_path) == ["xhigh"] and len(laeufe(tmp_path)) == 1
    z = next(z for z in p.zeilen if z["ereignis"] == "tempo")
    assert (z["stufe"], z["stufe_grund"], z["art"], z["modell"]) == ("xhigh", "gesagt", "schwer", K["gehirn"]["modell"]) and "runden" in z
    gewaehlt(w, "low", "grundstufe")
    h.vorwaermen()
    h.auftrag("klick")
    assert stufen(tmp_path) == ["xhigh"]  # passt sie schon, geht nichts Zusätzliches hinein


def test_ein_anderer_absturz_nimmt_ihm_das_umstellen_nicht(ersatz, tmp_path):  # noqa: F811
    """Er starb am Bild, zufällig bei einem Wechsel der Stufe: Danach hatte bis zum Neustart jede Stufe wieder ihren eigenen Prozess."""
    h, w, p = ersatz("bild_tot")
    h.vorwaermen()
    gewaehlt(w, "xhigh")
    assert h.auftrag("klick").text == "Geklickt kalt" and h.ohne_bild and not h.ohne_stufe


@pytest.mark.parametrize("modus, text", [("stufe_nein", "Geklickt warm"), ("stufe_tot", "Geklickt kalt")])
def test_kann_es_diese_fassung_nicht_hat_jede_stufe_ihren_prozess(ersatz, tmp_path, modus, text):  # noqa: F811
    h, w, p = ersatz(modus)
    h.vorwaermen()
    gewaehlt(w, "high")
    assert h.auftrag("klick").text == text and h.ohne_stufe and not h.ohne_bild and not h.ohne_strom
    h.vorwaermen()
    assert h.auftrag("klick").text == "Geklickt warm" and stufen(tmp_path) == ["high"]
    a = laeufe(tmp_path)[-1]["args"]
    assert a[a.index("--effort") + 1] == "high"


def test_ein_aussetzer_kostet_nicht_jeden_weiteren_auftrag_das_bild(ersatz, tmp_path, monkeypatch):  # noqa: F811
    """22.12., 17:14: einmal acht Sekunden stumm, danach bis zum Neustart jeder Auftrag ohne erstes Bild."""
    monkeypatch.setattr(abo, "QUITTUNG_S", 0.8)
    h, w, _ = ersatz("einmal_stumm")
    for text in ("Geklickt kalt", "Geklickt warm"):
        h.vorwaermen()
        assert h.auftrag("klick").text == text
    assert prompts(tmp_path)[-1]["bilder"] and h._stumm == 0


def test_antwortet_nur_anthropic_langsam_beginnt_er_nicht_von_vorn(ersatz, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(abo, "QUITTUNG_S", 0.8)
    monkeypatch.setattr(abo, "REIF_S", 0.3)
    h, _, _ = ersatz("langsamer_dienst")
    h.vorwaermen()
    time.sleep(0.4)
    assert h.auftrag("klick").text == "Geklickt warm" and len(laeufe(tmp_path)) == 1


def test_schneller_beginnt_auf_der_schnellsten_stufe_neu_solange_er_nur_denkt(ersatz, tmp_path):  # noqa: F811
    h, w, p = ersatz("langsamer_dienst")
    h.vorwaermen()
    eile = threading.Event()
    w.eilig, w.denkwahl = eile.is_set, lambda: Wahl("low", "eilig") if eile.is_set() else Wahl("max", "gesagt")
    threading.Timer(0.8, eile.set).start()
    e = h.auftrag("klick")
    assert e.text == "Geklickt kalt" and [x[0] for x in w.haende.taten()] == ["left_click"]  # genau einmal gehandelt
    a = laeufe(tmp_path)[-1]["args"]
    assert a[a.index("--effort") + 1] == "low" and any(z["ereignis"] == "abgekuerzt" for z in p.zeilen)


# -- 6. Das Protokoll ----------------------------------------------------------------------------------------------------------------------
def test_der_bericht_nennt_modell_stufe_und_grund():
    p = Protokoll(None)
    p.schreibe("tempo", weg="api", gesamt_s=3.0, modell_s=2.0, modell="claude-opus-5-5", stufe="xhigh", stufe_grund="gesagt")
    assert "claude-opus-5-5, Stufe 4 von 5 (gesagt)" in bericht.tempo_satz(p.zeilen[-1])


# -- 5. Modelle vergleichen: Der Nutzer startet es am PC, hier nur mit einem nachgebauten Claude Code ---------------------------------------------
@pytest.mark.parametrize("satz", ["Vergleich deine Modelle", "Miss die Modelle", "Welches deiner Modelle ist am schnellsten?", "Compare your models", "Which of your models is the fastest?"])
def test_vergleichen_mit_einem_satz_und_nur_mit_taste(satz):
    b = verstehe(satz)
    assert b.art == "vergleich" and nur_mit_taste(b) == "einstellung"
    assert verstehe("Vergleich die Modelle").art == "frei"  # die Laptops im Browser


def trocken(stopp=None):
    from dirigent import vergleich as v
    return v.Trocken(K.regeln, stopp or threading.Event(), b"jpeg", at.Augen().bild()[1])


def test_beim_vergleichen_geschieht_nichts_wirkliches_aber_falsches_faellt_auf():
    w = trocken()
    e = w.runde([at.ruf("oeffne", name="Editor"), at.ruf("type", True, text="hallo"), at.ruf("zeichne", formen=[{"form": "tabelle", "zeilen": [["a"]]}])])
    assert [bool(x.get("is_error")) for x in e] == [False, False, True] and [r[0] for r in w.rufe] == ["oeffne", "type"] and w.erstes_werkzeug == "oeffne"


class Schnellhirn:
    """Statt AboHirn: antwortet sofort, richtig oder falsch."""
    gebaut = []

    def __init__(self, w, k, p, daten):
        self.werkzeuge, self.k, self.verlauf, self.beendet = w, k, [], False
        Schnellhirn.gebaut.append(self)

    def vorwaermen(self): return True
    def verwerfen(self): pass
    def ende(self): self.beendet = True

    def auftrag(self, text):
        g = self.k["gehirn"]
        self.werkzeuge.neuer_auftrag()
        if text.startswith("Öffne"):
            self.werkzeuge.runde([at.ruf("oeffne", name="Editor")])
        if "Wikipedia" in text:
            self.werkzeuge.runde([at.ruf("webseite", url="https://de.wikipedia.org/wiki/Graz")])
        langsam = {"claude-haiku-5-5": 1.0, "claude-sonnet-5-5": 2.0}.get(g["modell"], 3.0) + (g["gruendlichkeit"] == "medium")
        from dirigent.hirn import Ergebnis
        return Ergebnis("fertig", "Canberra" if "haiku" not in g["modell"] else "Sydney", sekunden=langsam, gegenwert=0.02, zeiten={"bis_aktion_s": langsam})


def test_die_tabelle_und_der_schnellste_der_richtig_lag(tmp_path):
    from dirigent import vergleich as v
    Schnellhirn.gebaut, stopp = [], threading.Event()
    gesehen = []
    werte = v.messen(K, tmp_path, stopp, b"jpeg", at.Augen().bild()[1], Schnellhirn, melde=lambda nr, von: gesehen.append((nr, von)), bereit_s=0)
    assert len(werte) == 2 * (3 * len(v.AUFGABEN) + sum(a.art in v.SCHWER for a in v.AUFGABEN)) == len(gesehen) and gesehen[-1] == (len(werte),) * 2
    assert all(h.beendet for h in Schnellhirn.gebaut) and {h.k["gehirn"]["gruendlichkeit"] for h in Schnellhirn.gebaut} == {"low", "medium"} and K["gehirn"]["modell"] != "claude-haiku-5-5"
    zeilen = v.tabelle(werte, ["a"] * 7)
    assert [z[0] for z in zeilen[1:]] == ["Haiku 1", "Sonnet 1", "Opus 1", "Opus 2"] and all(len(z) == 7 for z in zeilen) and zeilen[4][1] == ""
    assert v.bestes(werte, "fragen") is None  # die Prozentrechnung hatte keiner richtig
    assert v.bestes(werte, "bedienen") == ("Haiku", 1.0)


def test_stopp_beendet_den_vergleich_und_behaelt_was_da_ist(tmp_path):
    from dirigent import vergleich as v
    stopp = threading.Event()
    werte = v.messen(K, tmp_path, stopp, b"jpeg", at.Augen().bild()[1], Schnellhirn, melde=lambda nr, von: nr == 3 and stopp.set(), bereit_s=0)
    assert len(werte) == 2


def test_vergleich_vom_satz_bis_zur_tafel(bau, monkeypatch, tmp_path):  # noqa: F811
    d = bau()
    sagen(d, "Vergleich deine Modelle")
    assert "nur über Ihr Abo" in d.mund.gesagt[-1]
    monkeypatch.setattr(abo, "AboHirn", lambda *a, claude=None: Schnellhirn(*a))
    monkeypatch.setattr("dirigent.vergleich.BEREIT_S", 0)
    monkeypatch.setattr("dirigent.vergleich.messen", lambda *a, _alt=__import__("dirigent.vergleich", fromlist=["messen"]).messen, **k: _alt(*a, **k, bereit_s=0))
    monkeypatch.setattr(konfig, "datenordner", lambda: tmp_path)
    d.weg, d.wege["abo"] = "abo", N(verwerfen=lambda: None, claude=["x"], vorwaermen=lambda: True)
    sagen(d, "Vergleich deine Modelle")
    assert "beim Bedienen Haiku mit 1.0 Sekunden" in d.mund.gesagt[-1] and "nur 48 Aufträge" in d.mund.gesagt[-1]
    assert any(p["art"] == "zeichne" and any(f["form"] == "tabelle" for f in p["formen"]) for p in d.buehne.post) and sum(z["ereignis"] == "vergleich" for z in d.protokoll.zeilen) == 48
    assert not d.claude.auftraege


@pytest.mark.parametrize("weg, davor, danach, gesagt", [("abo", "claude-opus-5-5", "claude-opus-5-6", True), ("abo", "claude-fable-5-2", "claude-fable-5-2", False),
                                                        ("api", "claude-opus-5-5", "claude-opus-5-5", False)])
def test_nach_dem_update_ist_opus_das_neueste(bau, tmp_path, monkeypatch, weg, davor, danach, gesagt):  # noqa: F811
    d, marke = bau(), tmp_path / "opus.json"
    monkeypatch.setitem(d.k["gehirn"], "weg", weg)  # die Einstellungen teilen sich alle Tests: danach wieder wie vorher
    monkeypatch.setitem(d.k["gehirn"], "modell", davor)
    d._neues_opus = d.opus_pruefen(marke)
    assert d._neues_opus is gesagt and d.k["gehirn"]["modell"] == danach
    d.mund.gesagt.clear()
    d._alte_stufe_sagen()
    assert any("Opus 5.6" in x for x in d.mund.gesagt) is gesagt
    d.k["gehirn"]["modell"] = "claude-opus-5-5"  # "Nimm Opus 5.5" danach bleibt, wie er es wollte
    assert d.opus_pruefen(marke) is False and d.k["gehirn"]["modell"] == "claude-opus-5-5"


