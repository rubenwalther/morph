"""Wie gründlich er denkt, und warum etwas dauert (effort.py). Anlass: Am 22.12. galt ein gesprochenes "Effort auf max" für immer und für alles, ein Auftrag
brauchte 7 Minuten, und niemand sah, warum."""
import datetime as dt
import json
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.brain import subscription_brain, effort
from morph.tasks import report
from morph.common import configuration, texts
from morph.common.event_log import EventLog
from morph.brain.effort import ThinkingDepth, EffortChoice
from morph.language.understanding import only_with_key, understand
from test_alltag import antwort, bau, blasen, fertig, sagen  # noqa: F401
from test_vorwaermen import ersatz, laeufe, mit, prompts, warte_bis  # noqa: F401

K = configuration.read()


class Uhr:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


# -- 1. Gründlich nur, solange es gemeint ist ------------------------------------------------------------------------------------------
def tiefe(grund="low"):
    uhr = Uhr()
    return ThinkingDepth(lambda: grund, uhr), uhr


def test_faellt_von_selbst_zurueck():
    d, uhr = tiefe()
    d.set_level("max")
    assert d.choose("Und warum ist das so?") == EffortChoice("max", "gesagt", "schwer")
    d.task_done()
    uhr.t += effort.STILL_HOLDS_S - 1
    assert d.choose("Und beim zweiten?").level == "max"
    d.task_done()
    uhr.t += effort.STILL_HOLDS_S + 1  # nichts mehr dazu
    assert d.choose("Was steht heute an?") == EffortChoice("low", "grundstufe", "")


def test_auch_wer_dranbleibt_faellt_nach_einer_halben_stunde_zurueck():
    d, uhr = tiefe()
    d.set_level("high")
    stufen = []
    for _ in range(8):
        stufen.append(d.choose("Und weiter?").level)
        d.task_done()
        uhr.t += 300
    assert stufen == ["high"] * 6 + ["low"] * 2 and effort.AT_MOST_S == 1800


def test_ein_langer_auftrag_verliert_sie_nicht_mittendrin():
    d, uhr = tiefe()
    d.set_level("high")
    d.choose("Beweis mir den Satz")
    uhr.t += 1200
    assert d.current() == "high"
    d.task_done()
    assert d.current() == "high"


@pytest.mark.parametrize("satz", ["Mach das Fenster zu", "Öffne Spotify", "Klick auf Weiter", "Leg Chrome links", "Scroll nach unten", "Close the window", "Turn the volume down", "Wie spät ist es?"])
def test_leichtes_denkt_nie_gruendlich(satz):
    """Der gemeldete Fall: "Mach das Fenster zu" auf Stufe 4 von 5."""
    d, uhr = tiefe("xhigh")
    assert d.choose(satz) == EffortChoice("low", "leicht", "leicht")
    d.set_level("max")
    assert d.choose(satz).level == "low"
    d.task_done()
    uhr.t += effort.STILL_HOLDS_S + 1
    assert d.current() is None  # Leichtes hält sie nicht am Leben


@pytest.mark.parametrize("satz, art", [("Mach mir eine Zusammenfassung", "schwer"), ("Öffne Chrome und vergleich die Preise", "schwer"), ("Erklär mir Eigenwerte", "schwer"), ("Zeig mir in 3D ein Triebwerk", "schwer"),
                                       ("Such die drei billigsten Flüge", ""), ("Schreib Tom, dass ich komme", ""), ("Lösch die Datei", ""), ("Mach weiter", ""), ("Und weiter?", ""), ("Go on", "")])
def test_im_zweifel_nicht_leicht(satz, art):
    assert effort.kind_of(satz) == art


@pytest.mark.parametrize("satz, ja", [("Überleg gut und erklär mir die Kettenregel", True), ("Denk mehr nach und mal mir ein Haus", True), ("Erklär mir das, und nimm dir Zeit", True), ("Think hard about this and solve it", True),
                                      ("Denk daran, mehr Milch zu kaufen", False), ("Denk dran mehr Milch zu kaufen", False), ("Schreib ihm, er soll gut nachdenken", False), ("Was denkst du genau darüber?", False)])
def test_im_satz_verlangt_gilt_fuer_diesen_auftrag(satz, ja):
    d, _ = tiefe()
    w = d.choose(satz)
    assert (w.level, w.reason) == (("high", "im Satz") if ja else ("low", "grundstufe")) and d.current() == ("high" if ja else None)


@pytest.mark.parametrize("satz, teile", [("Denk ab jetzt immer gründlich", ("high", "immer")), ("Ab jetzt immer Effort auf max", ("max", "immer")), ("Morph, denk ab jetzt immer mehr nach", ("+1", "immer")), ("Always think harder", ("high", "immer")),
                                         ("Ab jetzt gründlich denken", ("high",)), ("Denk mehr nach", ("+1",))])
def test_nur_immer_aendert_die_grundstufe(satz, teile):
    b = understand(satz, wake_words=["morph"])
    assert (b.kind, b.parts) == ("denken", teile) and only_with_key(b) == ("einstellung" if "immer" in teile else "")


def test_ab_jetzt_immer_bleibt_eine_gewohnheit_wenn_es_nicht_ums_denken_geht():
    assert understand("Ab jetzt immer auf Deutsch antworten").kind == "gewohnheit" and understand("Denk immer an die Milch").kind == "frei"


def stufe_in_datei():
    return configuration.read(configuration.ROOT)["gehirn"]["gruendlichkeit"]


def anfragen_mit_stufe(d):
    """Welche Stufe jeder Auftrag wirklich an Claude mitgab."""
    d.tools.brain.thinking_choice, stufen, alt = d.thinking, [], d.claude.stream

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
    assert "Stufe 5 von 5. Danach wieder wie sonst" in " ".join(d.voice.said)
    assert [(z["stufe"], z["stufe_grund"]) for z in d.log.lines if z["ereignis"] == "tempo"] == [("low", "grundstufe"), ("max", "gesagt"), ("low", "leicht"), ("max", "gesagt"), ("low", "grundstufe")]


def test_immer_wird_gemerkt_und_normal_hebt_es_auf(bau):  # noqa: F811
    d = bau()
    stufen = anfragen_mit_stufe(d)
    sagen(d, "Denk ab jetzt immer gründlich", "Und was heisst das?", "Mach die Musik lauter")
    assert stufe_in_datei() == "high" and stufen == ["high", "low"]
    sagen(d, "Denk mehr nach", "Denk wieder normal")
    assert stufe_in_datei() == "high" and d.thinking_depth.current() is None  # zuerst nur das Gesagte
    sagen(d, "Denk wieder normal")
    assert stufe_in_datei() == "low"


def test_ohne_taste_gilt_es_gleich_aber_immer_nur_nach_einem_ja(bau):  # noqa: F811
    d = sagen(bau(), "Morph, denk mehr nach", taste=False)
    assert d.thinking_depth.current() == "medium" and d.everyday.offer is None
    sagen(d, "Morph, denk ab jetzt immer gründlich", taste=False)
    assert stufe_in_datei() == "low" and "Soll ich das tun?" in d.voice.said[-1]


def test_schneller_beendet_das_gruendliche_denken(bau):  # noqa: F811
    d = sagen(bau(), "Denk extra gründlich", "Was steht hier?", "Schneller!")
    assert d.thinking_depth.current() is None and d.thinking() == EffortChoice("low", "eilig")
    sagen(d, "Denk mehr nach")
    assert not d.in_a_hurry() and d.thinking_depth.current() == "medium"  # und umgekehrt


@pytest.mark.parametrize("stufe, gesagt", [("xhigh", 4), ("max", 5), ("medium", 2), ("low", 0)])
def test_nach_dem_update_bremst_die_alte_stufe_nicht_weiter(bau, tmp_path, stufe, gesagt):  # noqa: F811
    d, marke = bau(), tmp_path / "denkstufe.json"
    d._set_base_level(stufe)
    d._old_level = d.check_base_level(marke)
    assert stufe_in_datei() == "low" and d._old_level == gesagt
    d._say_old_level()
    d._say_old_level()
    assert len(d.voice.said) == bool(gesagt) and (not gesagt or f"Stufe {gesagt} von 5" in d.voice.said[0])
    d._set_base_level("high")  # danach ausdrücklich gewollt, auch von Hand in der Datei: bleibt für immer
    assert d.check_base_level(marke) == 0 and stufe_in_datei() == "high"


def test_kommt_er_nicht_voran_denkt_er_mehr_auch_wenn_es_leicht_klang(bau):  # noqa: F811
    d = bau()
    d._choice = d.thinking_depth.choose("Öffne das Fenster")
    d._think_harder(True)
    assert d.thinking() == EffortChoice("medium", "kommt nicht voran", "leicht")
    d._think_harder(False)
    assert d.thinking().level == "low"


# -- "Detailreicher, und nimm dir Zeit" ------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Zeichne es detailreicher", "Zeichne mir das Triebwerk mit mehr Details", "Mach es schöner", "Viel detailreicher bitte", "Etwas genauer", "Bitte schöner", "Zeig mir ein Abwassersystem, lass dir ruhig Zeit",
                                  "Erklär mir das genauer", "Zeichne ein Herz, das darf ruhig länger dauern", "Mal mir ein schöneres Haus, nimm dir Zeit", "Draw it in more detail", "Make it nicer", "More detailed please", "Take your time and draw a cell"])
def test_sorgfalt_verlangt(satz):
    assert effort.wants_care(satz)


@pytest.mark.parametrize("satz", ["Zeichne ein Dreieck", "Schreib Tom, es war ein schöner Abend", "Das war ein schöner Tag", "Schreib Tom, er soll es genauer zeichnen", "Was ist genauer, eine Atomuhr oder eine Quarzuhr?", "Zeig mir die Details zur Bestellung",
                                  "Öffne die Details", "Ich habe keine Zeit", "Wie viel Zeit habe ich noch?", "Send Tom more details"])
def test_das_ist_keine_bitte_um_sorgfalt(satz):
    assert not effort.wants_care(satz)


HAUS = {"form": "modell", "text": "Haus", "teile": [{"art": "quader", "punkte": [[0, 0, 0], [4, 3, 3]], "text": "Mauer"}]}


def test_detailreicher_gilt_fuer_diesen_auftrag_und_was_direkt_folgt(bau):  # noqa: F811
    d = bau()
    stufen, texte_an_claude, alt = anfragen_mit_stufe(d), [], d.claude.stream

    def stream(**kw):
        texte_an_claude.append(kw["messages"][0]["content"][-1]["text"])
        return alt(**kw)
    d.claude.stream = stream
    d.tools.new_image()
    sagen(d, "Zeichne ein Dreieck")
    d.tools._w_zeichne([HAUS], dauer_s=300)
    sagen(d, "Mach es schöner")
    assert any(z[2].get("text") == "Haus" for z in d.tools.drawings)  # bleibt stehen: Claude baut es aus
    sagen(d, "Und noch einen Kamin dazu", "Was steht heute im Kalender?", "Und morgen?")
    assert stufen == ["low", "high", "high", "low", "low"] and stufe_in_datei() == "low"
    sorgfalt = ["Sorgfalt vor Tempo" in t for t in texte_an_claude]
    assert sorgfalt == [False, True, True, False, False]  # der gewöhnliche Weg bekommt kein Wort mehr
    assert "vorlage" in texte_an_claude[1] and "Teile haben" in texte_an_claude[1] and texte_an_claude[1].splitlines()[-1] == "Auftrag: Mach es schöner"
    assert d.voice.said.count("Gern, dafür nehme ich mir einen Moment mehr Zeit.") == 1  # er sagt es vorher, einmal


def test_die_erlaubte_zahl_der_teile_kommt_aus_dem_werkzeug(monkeypatch):
    from morph.tools import tool_list
    monkeypatch.setitem(tool_list._SHAPE["properties"]["teile"], "maxItems", 77)
    assert "bis 77 Teile" in effort.care_text()


def test_auch_ueber_das_abo_geht_der_satz_mit(ersatz, tmp_path):  # noqa: F811
    h, w, _ = ersatz()
    gewaehlt(w, "high", "im Satz")
    h.warm_up()
    h.run_task("klick")
    gewaehlt(w, "high", "grundstufe")  # wer immer gründlich denkt, will trotzdem keine Riesenzeichnungen
    h.warm_up()
    h.run_task("klick")
    assert ["Sorgfalt vor Tempo" in p["prompt"] for p in prompts(tmp_path)] == [True, False]


def test_mitten_im_auftrag_erfaehrt_es_claude_mit_dem_naechsten_ergebnis(bau):  # noqa: F811
    d = bau()
    d.tools.brain.thinking_choice, d.tools.user.interjections, ende = d.thinking, d.everyday.interjections, threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.work.start()
    d.take_sentence("Viel detailreicher bitte", True)
    assert "Sorgfalt vor Tempo" in str(d.tools.run_round([at.ruf("wische")])[0]["content"]) and not d.everyday.noted
    ende.set()


# -- 2. Man sieht es -----------------------------------------------------------------------------------------------------------------------
def test_die_figur_zeigt_die_stufe_dieses_auftrags(bau):  # noqa: F811
    d = bau()
    d.figure.asleep = False
    d.thinking_depth.set_level("xhigh")
    from test_figuren import JS
    assert "figureState === 'thinking' && +look.stufe > 0 ? 'tief' : 'mint'" in JS  # in Ruhe nichts
    d._choice = d.thinking_depth.choose("Und warum?")
    assert d._current_look()["stufe"] == 3
    d._choice = d.thinking_depth.choose("Mach das Fenster zu")
    assert d._current_look()["stufe"] == 0


def ueberlegt(bau, satz="Was steht hier?", **k):  # noqa: F811
    d = bau(**k)
    d.tools.brain.thinking_choice, d.claude.warte = d.thinking, threading.Event()
    d.take_sentence(satz, True)
    assert warte_bis(lambda: d._task_since and not d._said_it_takes)
    return d


def test_nach_acht_sekunden_sagt_die_blase_einmal_warum(bau):  # noqa: F811
    d = ueberlegt(bau)
    d.check_duration()
    assert "knifflig" not in blasen(d)
    d._task_since -= 9
    d.check_duration()
    d.check_duration()
    assert blasen(d).count("Das ist knifflig") == 1 and d.voice.said == []
    d.claude.warte.set()
    fertig(d)
    d._task_since -= 9
    d.check_duration()
    assert blasen(d).count("Das ist knifflig") == 1


def test_handelt_redet_oder_wartet_er_sagt_die_blase_nichts(bau):  # noqa: F811
    d = ueberlegt(bau)
    d._task_since -= 9
    d.tools.acting_now = True
    d.check_duration()
    d.tools.acting_now, d.tools.round_ended_at = False, time.monotonic()  # eben noch etwas getan
    d.check_duration()
    d.tools.round_ended_at = -1e9
    d.voice.speaking.set()
    d.check_duration()
    assert "knifflig" not in blasen(d)
    d.claude.warte.set()


def test_nur_einer_redet(bau):  # noqa: F811
    """Hat schon jemand gesagt, dass es dauert, schweigt dieser Hinweis."""
    d = ueberlegt(bau)
    d._task_since -= 9
    d.duration_announced()
    d.check_duration()
    assert "knifflig" not in blasen(d)
    d.claude.warte.set()


@pytest.mark.parametrize("phase, stufe, wort", [("denkt", "xhigh", "Stufe 4 von 5"), ("schreibt:zeichne", "low", "Zeichnung"), ("schreibt:zeichne", "max", "Zeichnung"), ("ueberlast", "max", "überlastet"), ("startet", "low", "startet"),
                                                ("schreibt:left_click", "low", "knifflig"), ("", None, "knifflig")])
def test_die_blase_nennt_den_wahren_grund(phase, stufe, wort):
    schluessel, werte = effort.bubble_text(phase, stufe)
    assert wort in texts.T(schluessel, **werte)


def test_claude_code_verraet_was_er_gerade_tut():
    lauf = subscription_brain.Run(lambda s: None)
    gesehen = []
    for e in ({"type": "system", "subtype": "api_retry", "attempt": 1}, {"type": "stream_event", "event": {"type": "message_start"}},
              {"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "thinking"}}},
              {"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "tool_use", "name": "mcp__dirigent__zeichne"}}}):
        lauf.on_line(json.dumps(e))
        gesehen.append(lauf.phase)
    assert gesehen == ["ueberlast", "", "denkt", "schreibt:zeichne"] and lauf.overloads == 1


# -- 3. "Warum bist du so langsam?" -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Warum bist du so langsam?", "Warum dauert das so lange?", "Wieso dauert das denn so lange", "Warum brauchst du so lange?", "Warum bist du manchmal so ultra langsam?", "Why are you so slow?", "Why does this take so long?",
                                  "Why is it taking so long", "What's taking so long?"])
def test_die_frage_versteht_er_selbst(satz):
    assert understand(satz).kind == "langsam"


@pytest.mark.parametrize("satz", ["Warum ist Word so langsam?", "Warum ist mein PC so langsam?", "Warum dauert es so lange, bis der Bus kommt?", "Warum lädt die Seite so langsam?", "Why is my internet so slow?"])
def test_nach_anderem_fragt_man_claude(satz):
    assert understand(satz).kind == "frei"


def messwert(d, **z):
    d.log.write("tempo", weg="abo", **{"gesamt_s": 5.0, "modell_s": 4.0, "erstes_s": 2.0, "start_s": 0.2, "vorgewaermt": True, "bis_aktion_s": 2.9, "bis_antwort_s": 2.5, "runden": 1, "stufe": "low", "modell": "claude-opus-5-5", **z})


@pytest.mark.parametrize("werte, wort", [
    ({}, "wie üblich"), ({"erstes_s": 14.0, "bis_antwort_s": 14.5, "bis_aktion_s": 14.8}, "14 Sekunden, obwohl"), ({"erstes_werkzeug": "zeichne", "bis_aktion_s": 12.4}, "die Zeichnung"),
    ({"runden": 9, "modell_s": 25.0}, "9 Schritte"), ({"karte_s": 12.0}, "auf Ihr Ja"), ({"warten_s": 8.0}, "Fenster und Seiten"), ({"vorgewaermt": False, "start_s": 4.0, "erstes_s": 6.0}, "noch nicht bereit"),
    ({"ueberlast": 2, "erstes_s": 20.0}, "überlastet")])
def test_der_grund_kommt_aus_den_messungen(bau, werte, wort):  # noqa: F811
    d = bau()
    messwert(d, **werte)
    sagen(d, "Warum bist du so langsam?")
    assert wort in d.voice.said[-1] and not d.claude.auftraege and d.everyday.offer is None


def test_bei_hoher_stufe_bietet_er_an_sie_zu_senken_und_ja_genuegt(bau):  # noqa: F811
    d = bau()
    d._set_base_level("xhigh")
    messwert(d, erstes_s=9.0, stufe="xhigh")
    sagen(d, "Morph, warum bist du so langsam?", taste=False)
    assert "Stufe 4 von 5" in d.voice.said[-1] and "Soll ich wieder normal denken?" in d.voice.said[-1]
    d.everyday.voice_done()
    sagen(d, "Ja", taste=False)
    assert stufe_in_datei() == "low" and not d.claude.auftraege


def test_knapper_speicher_wird_genannt(bau):  # noqa: F811
    d = bau()
    d.memory = N(last=N(ram="knapp"))
    messwert(d, vorgewaermt=False, start_s=4.0, erstes_s=6.0)
    sagen(d, "Warum bist du so langsam?")
    assert "Arbeitsspeicher ist knapp" in d.voice.said[-1]


def test_mitten_im_auftrag_antwortet_er_sofort_und_ja_kuerzt_ab(bau):  # noqa: F811
    d = bau()
    d.tools.brain.thinking_choice, d.tools.user.wants_it_fast, d.claude.warte = d.thinking, d.in_a_hurry, threading.Event()
    sagen(d, "Effort auf max")
    d.take_sentence("Beweis mir den Satz von Pythagoras", True)
    assert warte_bis(lambda: d._task_since)
    d.take_sentence("Warum dauert das so lange?", True)
    assert "Stufe 5 von 5" in d.voice.said[-1] and "abkürzen" in d.voice.said[-1] and d.is_busy()
    d.take_sentence("Ja", True)
    assert d.in_a_hurry() and not d.everyday.noted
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
    assert effort.last_task(zeilen)[1]["seit_satzende_s"] == 3.4
    assert effort.slowest_part({"erstes_s": 2.0, "start_s": 0.1, "vorgewaermt": True}, zeilen[0])[0] == "erkennung"


def test_denk_mehr_nach_mitten_im_auftrag_erfaehrt_claude_sofort(bau):  # noqa: F811
    d = bau()
    d.tools.brain.thinking_choice, d.tools.user.interjections, ende = d.thinking, d.everyday.interjections, threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.work.start()
    d.take_sentence("Denk mehr nach", True)
    e = d.tools.run_round([at.ruf("wische")])[0]
    assert "gründlicher nachdenken" in str(e["content"]) and "Sorgfalt vor Tempo" in str(e["content"]) and d.thinking_depth.current() == "medium" and not d.everyday.noted
    ende.set()


# -- Für das Vorausdenken: Claude beginnt, bevor der Satz da ist -------------------------------------------------------------
def test_was_ohne_den_satz_gilt_und_ob_es_noch_passt(bau):  # noqa: F811
    def reicht(davor, jetzt): return subscription_brain.SubscriptionBrain._level_suffices(None, N(step=davor), jetzt)
    d = bau()
    assert d.thinking() == EffortChoice("low", "grundstufe") and not d.thinking().wants_care  # vor dem Satz
    faelle = {}
    for satz in ("Öffne Spotify", "Was steht hier?", "Zeichne es detailreicher"):
        davor = d.thinking().level
        d._choice = d._thinking_for(satz)
        faelle[satz] = (davor, d.thinking().level, reicht(davor, d.thinking().level))
        d._thinking_over()
    assert faelle == {"Öffne Spotify": ("low", "low", True), "Was steht hier?": ("low", "low", True), "Zeichne es detailreicher": ("low", "high", False)}
    assert d.thinking().level == "low"  # "detailreicher" gilt nur, was daran anschliesst: Das weiss man erst mit dem Satz
    sagen(d, "Effort auf max")
    assert d.thinking() == EffortChoice("max", "gesagt") and reicht("max", d._thinking_for("Und warum?").level)
    assert reicht("max", d._thinking_for("Mach das Fenster zu").level)  # wer schon alles gelesen hat, ist auch dann schneller; "Schneller!" bricht ihn ab


def test_eine_stufe_wird_nur_einmal_gestellt():
    p = N(level="low")
    assert subscription_brain.switch_level(p, "low") == "" == subscription_brain.switch_level(p, None) and '"effortLevel": "high"' in subscription_brain.switch_level(p, "high") and p.level == "high" and subscription_brain.switch_level(p, "high") == ""


# -- 4. Die Stufe je Auftrag, ohne neuen Claude Code --------------------------------------------------------------------------------------
def gewaehlt(w, stufe, grund="gesagt"):
    w.brain.thinking_choice = lambda: EffortChoice(stufe, grund, "schwer")


def stufen(tmp_path):
    datei = tmp_path / "claude_ersatz.py.stufe"
    return datei.read_text().split() if datei.exists() else []


def test_andere_stufe_und_trotzdem_vorgewaermt(ersatz, tmp_path):  # noqa: F811
    """War: verworfen und kalt gestartet, am PC rund 2 s."""
    h, w, p = ersatz()
    h.warm_up()
    gewaehlt(w, "xhigh")
    assert h.run_task("klick").text == "Geklickt warm" and stufen(tmp_path) == ["xhigh"] and len(laeufe(tmp_path)) == 1
    z = next(z for z in p.lines if z["ereignis"] == "tempo")
    assert (z["stufe"], z["stufe_grund"], z["art"], z["modell"]) == ("xhigh", "gesagt", "schwer", K["gehirn"]["modell"]) and "runden" in z
    gewaehlt(w, "low", "grundstufe")
    h.warm_up()
    h.run_task("klick")
    assert stufen(tmp_path) == ["xhigh"]  # passt sie schon, geht nichts Zusätzliches hinein


def test_ein_anderer_absturz_nimmt_ihm_das_umstellen_nicht(ersatz, tmp_path):  # noqa: F811
    """Er starb am Bild, zufällig bei einem Wechsel der Stufe: Danach hatte bis zum Neustart jede Stufe wieder ihren eigenen Prozess."""
    h, w, p = ersatz("bild_tot")
    h.warm_up()
    gewaehlt(w, "xhigh")
    assert h.run_task("klick").text == "Geklickt kalt" and h.without_image and not h.cannot_switch_level


@pytest.mark.parametrize("modus, text", [("stufe_nein", "Geklickt warm"), ("stufe_tot", "Geklickt kalt")])
def test_kann_es_diese_fassung_nicht_hat_jede_stufe_ihren_prozess(ersatz, tmp_path, modus, text):  # noqa: F811
    h, w, p = ersatz(modus)
    h.warm_up()
    gewaehlt(w, "high")
    assert h.run_task("klick").text == text and h.cannot_switch_level and not h.without_image and not h.cannot_warm_up
    h.warm_up()
    assert h.run_task("klick").text == "Geklickt warm" and stufen(tmp_path) == ["high"]
    a = laeufe(tmp_path)[-1]["args"]
    assert a[a.index("--effort") + 1] == "high"


def test_ein_aussetzer_kostet_nicht_jeden_weiteren_auftrag_das_bild(ersatz, tmp_path, monkeypatch):  # noqa: F811
    """22.12., 17:14: einmal acht Sekunden stumm, danach bis zum Neustart jeder Auftrag ohne erstes Bild."""
    monkeypatch.setattr(subscription_brain, "ACKNOWLEDGED_WITHIN_S", 0.8)
    h, w, _ = ersatz("einmal_stumm")
    for text in ("Geklickt kalt", "Geklickt warm"):
        h.warm_up()
        assert h.run_task("klick").text == text
    assert prompts(tmp_path)[-1]["bilder"] and h._silent_count == 0


def test_antwortet_nur_anthropic_langsam_beginnt_er_nicht_von_vorn(ersatz, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(subscription_brain, "ACKNOWLEDGED_WITHIN_S", 0.8)
    monkeypatch.setattr(subscription_brain, "SETTLED_S", 0.3)
    h, _, _ = ersatz("langsamer_dienst")
    h.warm_up()
    time.sleep(0.4)
    assert h.run_task("klick").text == "Geklickt warm" and len(laeufe(tmp_path)) == 1


def test_schneller_beginnt_auf_der_schnellsten_stufe_neu_solange_er_nur_denkt(ersatz, tmp_path):  # noqa: F811
    h, w, p = ersatz("langsamer_dienst")
    h.warm_up()
    eile = threading.Event()
    w.user.wants_it_fast, w.brain.thinking_choice = eile.is_set, lambda: EffortChoice("low", "eilig") if eile.is_set() else EffortChoice("max", "gesagt")
    threading.Timer(0.8, eile.set).start()
    e = h.run_task("klick")
    assert e.text == "Geklickt kalt" and [x[0] for x in w.hands.taten()] == ["left_click"]  # genau einmal gehandelt
    a = laeufe(tmp_path)[-1]["args"]
    assert a[a.index("--effort") + 1] == "low" and any(z["ereignis"] == "abgekuerzt" for z in p.lines)


# -- 6. Das Protokoll ----------------------------------------------------------------------------------------------------------------------
def test_der_bericht_nennt_modell_stufe_und_grund():
    p = EventLog(None)
    p.write("tempo", weg="api", gesamt_s=3.0, modell_s=2.0, modell="claude-opus-5-5", stufe="xhigh", stufe_grund="gesagt")
    assert "claude-opus-5-5, Stufe 4 von 5 (gesagt)" in report.timing_sentence(p.lines[-1])


# -- 5. Modelle vergleichen: Der Nutzer startet es am PC, hier nur mit einem nachgebauten Claude Code ---------------------------------------------
@pytest.mark.parametrize("satz", ["Vergleich deine Modelle", "Miss die Modelle", "Welches deiner Modelle ist am schnellsten?", "Compare your models", "Which of your models is the fastest?"])
def test_vergleichen_mit_einem_satz_und_nur_mit_taste(satz):
    b = understand(satz)
    assert b.kind == "vergleich" and only_with_key(b) == "einstellung"
    assert understand("Vergleich die Modelle").kind == "frei"  # die Laptops im Browser


def trocken(stopp=None):
    from morph.brain import model_comparison as v
    return v.DryRun(K.rules, stopp or threading.Event(), b"jpeg", at.Augen().image()[1])


def test_beim_vergleichen_geschieht_nichts_wirkliches_aber_falsches_faellt_auf():
    w = trocken()
    e = w.run_round([at.ruf("oeffne", name="Editor"), at.ruf("type", True, text="hallo"), at.ruf("zeichne", formen=[{"form": "tabelle", "zeilen": [["a"]]}])])
    assert [bool(x.get("is_error")) for x in e] == [False, False, True] and [r[0] for r in w.calls] == ["oeffne", "type"] and w.first_tool == "oeffne"


class Schnellhirn:
    """Statt AboHirn: antwortet sofort, richtig oder falsch."""
    gebaut = []

    def __init__(self, w, k, p, daten):
        self.tools, self.config, self.history, self.beendet = w, k, [], False
        Schnellhirn.gebaut.append(self)

    def warm_up(self): return True
    def discard(self): pass
    def close(self): self.beendet = True

    def run_task(self, text):
        g = self.config["gehirn"]
        self.tools.new_task()
        if text.startswith("Öffne"):
            self.tools.run_round([at.ruf("oeffne", name="Editor")])
        if "Wikipedia" in text:
            self.tools.run_round([at.ruf("webseite", url="https://de.wikipedia.org/wiki/Graz")])
        langsam = {"claude-haiku-5-5": 1.0, "claude-sonnet-5-5": 2.0}.get(g["modell"], 3.0) + (g["gruendlichkeit"] == "medium")
        from morph.brain.api_brain import TaskResult
        return TaskResult("fertig", "Canberra" if "haiku" not in g["modell"] else "Sydney", seconds=langsam, api_value=0.02, times={"bis_aktion_s": langsam})


def test_die_tabelle_und_der_schnellste_der_richtig_lag(tmp_path):
    from morph.brain import model_comparison as v
    Schnellhirn.gebaut, stopp = [], threading.Event()
    gesehen = []
    werte = v.measure(K, tmp_path, stopp, b"jpeg", at.Augen().image()[1], Schnellhirn, report=lambda nr, von: gesehen.append((nr, von)), ready_s=0)
    assert len(werte) == 2 * (3 * len(v.TASKS) + sum(a.kind in v.DEMANDING for a in v.TASKS)) == len(gesehen) and gesehen[-1] == (len(werte),) * 2
    assert all(h.beendet for h in Schnellhirn.gebaut) and {h.config["gehirn"]["gruendlichkeit"] for h in Schnellhirn.gebaut} == {"low", "medium"} and K["gehirn"]["modell"] != "claude-haiku-5-5"
    zeilen = v.table(werte, ["a"] * 7)
    assert [z[0] for z in zeilen[1:]] == ["Haiku 1", "Sonnet 1", "Opus 1", "Opus 2"] and all(len(z) == 7 for z in zeilen) and zeilen[4][1] == ""
    assert v.best(werte, "fragen") is None  # die Prozentrechnung hatte keiner richtig
    assert v.best(werte, "bedienen") == ("Haiku", 1.0)


def test_stopp_beendet_den_vergleich_und_behaelt_was_da_ist(tmp_path):
    from morph.brain import model_comparison as v
    stopp = threading.Event()
    werte = v.measure(K, tmp_path, stopp, b"jpeg", at.Augen().image()[1], Schnellhirn, report=lambda nr, von: nr == 3 and stopp.set(), ready_s=0)
    assert len(werte) == 2


def test_vergleich_vom_satz_bis_zur_tafel(bau, monkeypatch, tmp_path):  # noqa: F811
    d = bau()
    sagen(d, "Vergleich deine Modelle")
    assert "nur über Ihr Abo" in d.voice.said[-1]
    monkeypatch.setattr(subscription_brain, "SubscriptionBrain", lambda *a, claude=None: Schnellhirn(*a))
    monkeypatch.setattr("morph.brain.model_comparison.READY_S", 0)
    monkeypatch.setattr("morph.brain.model_comparison.measure", lambda *a, _alt=__import__("morph.brain.model_comparison", fromlist=["measure"]).measure, **k: _alt(*a, **k, ready_s=0))
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    d.way, d.ways["abo"] = "abo", N(discard=lambda: None, claude=["x"], warm_up=lambda: True)
    sagen(d, "Vergleich deine Modelle")
    assert "beim Bedienen Haiku mit 1.0 Sekunden" in d.voice.said[-1] and "nur 48 Aufträge" in d.voice.said[-1]
    assert any(p["art"] == "zeichne" and any(f["form"] == "tabelle" for f in p["formen"]) for p in d.stage.post) and sum(z["ereignis"] == "vergleich" for z in d.log.lines) == 48
    assert not d.claude.auftraege


@pytest.mark.parametrize("weg, davor, danach, gesagt", [("abo", "claude-opus-5-5", "claude-opus-5-6", True), ("abo", "claude-fable-5-2", "claude-fable-5-2", False),
                                                        ("api", "claude-opus-5-5", "claude-opus-5-5", False)])
def test_nach_dem_update_ist_opus_das_neueste(bau, tmp_path, monkeypatch, weg, davor, danach, gesagt):  # noqa: F811
    d, marke = bau(), tmp_path / "opus.json"
    monkeypatch.setitem(d.config["gehirn"], "weg", weg)  # die Einstellungen teilen sich alle Tests: danach wieder wie vorher
    monkeypatch.setitem(d.config["gehirn"], "modell", davor)
    d._new_opus = d.check_opus(marke)
    assert d._new_opus is gesagt and d.config["gehirn"]["modell"] == danach
    d.voice.said.clear()
    d._say_old_level()
    assert any("Opus 5.6" in x for x in d.voice.said) is gesagt
    d.config["gehirn"]["modell"] = "claude-opus-5-5"  # "Nimm Opus 5.5" danach bleibt, wie er es wollte
    assert d.check_opus(marke) is False and d.config["gehirn"]["modell"] == "claude-opus-5-5"


