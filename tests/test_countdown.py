"""Countdown statt Karte mit Opus: ApprovalCard.countdown und die Weiche in Toolbox._gate."""
import queue
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.safety.approval_card import ApprovalCard  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.errors import Stopped  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from program_parts import main_source  # noqa: E402

K = configuration.read()
OPUS, SONNET, HAIKU = "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"


class Mitschrift:
    def __init__(self): self.z = []
    def write(self, art, **kw): self.z.append((art, kw))
    def antworten(self): return [kw for art, kw in self.z if art == "freigabe_antwort"]


def ab(sekunde, an=True):
    """Liefert False bis `sekunde` nach dem ersten Aufruf, danach `an`."""
    start = []
    def lies():
        if not start:
            start.append(time.monotonic())
        return an if time.monotonic() - start[0] >= sekunde else False
    return lies


def lauf(saetze=(), taste=lambda: False, esc=lambda: False, uebernommen=lambda: False, stopp_nach=None, sekunden=1.0):
    q, stopp, b, m, p = queue.Queue(), threading.Event(), at.Buehne(), at.Mund(), Mitschrift()
    q.put(("nein", True, 0))  # Altlast von vorher: darf nie zählen
    threading.Timer(0.1, lambda: [q.put(x) for x in saetze]).start()  # erst nach dem Öffnen der Karte
    if stopp_nach is not None:
        threading.Timer(stopp_nach, stopp.set).start()
    f = ApprovalCard(b, m, q, taste, stopp, 120, 5, p, esc=esc, countdown_s=sekunden)
    offen = []
    threading.Timer(0.3, lambda: offen.append(f.open)).start()
    t = time.monotonic()
    ja = f.countdown("Klick", "chrome.exe · Gmail", "Knopf 'Senden' (senden)", uebernommen)
    return ja, time.monotonic() - t, b, m, p, f, offen


def test_ohne_abbruch_wird_nach_ablauf_ausgefuehrt():
    ja, dauer, b, m, p, f, offen = lauf()
    assert ja is True and 1.0 <= dauer < 1.6
    karte = b.post[0]
    assert karte["art"] == "karte" and karte["sekunden"] == 1.0 and karte["aktion"] == "Ich klicke gleich hier"
    assert b.post[-1] == {"art": "karte_weg"} and offen == [True] and not f.open
    assert p.antworten() == [{"wort": "countdown", "taste": ""}]
    assert m.said == []  # während des Countdowns spricht er nicht, sonst würde ein "nein" ohne Taste überhört


@pytest.mark.parametrize("wie", ["escape", "sprechtaste"])
def test_escape_und_taste_brechen_ab(wie):
    quelle = {wie: ab(0.2)}
    ja, dauer, _, m, p, _, _ = lauf(taste=quelle.get("sprechtaste", lambda: False), esc=quelle.get("escape", lambda: False), sekunden=3)
    assert ja is False and dauer < 0.6 and "Abgebrochen." in m.said
    assert p.antworten() == [{"wort": "abgebrochen", "taste": wie}]


@pytest.mark.parametrize("antwort, geht", [("abschicken", True), ("Nein", False)])
def test_die_maus_macht_daraus_eine_wartende_karte(antwort, geht):
    """Seit dem 24.12.2026: Sie ist kein Nein und kein Stopp. Von selbst geht dann aber nichts mehr hinaus."""
    ja, _, _, _, p, _, _ = lauf([(antwort, True, 0)], uebernommen=lambda: True, sekunden=3)
    assert ja is geht and p.antworten()[0] == {"wort": "warte", "taste": "maus"}


def test_schon_gehaltene_sprechtaste_bricht_ab():
    """Anders als in der Bedenkzeit: Hier zählt der Zustand, nicht erst ein neuer Druck."""
    ja, dauer, _, _, p, _, _ = lauf(taste=lambda: True, sekunden=3)
    assert ja is False and dauer < 0.3 and p.antworten()[0]["taste"] == "sprechtaste"


def test_notstopp_bricht_ab():
    ja, dauer, _, m, p, _, _ = lauf(stopp_nach=0.2, sekunden=3)
    assert ja is False and dauer < 0.6 and p.antworten() == [{"wort": "abgebrochen", "taste": "stopp"}]


@pytest.mark.parametrize("satz,mit_taste", [("nein", False), ("Verwerfen.", True), ("stopp", False), ("nicht abschicken", True)])
def test_nein_gesprochen_oder_getippt_bricht_ab(satz, mit_taste):
    ja, dauer, _, _, p, _, _ = lauf([(satz, mit_taste, 0)], sekunden=3)
    assert ja is False and dauer < 0.6 and p.antworten()[0]["wort"] == "abgebrochen"


def test_ein_ja_und_rauschen_halten_nicht_auf():
    ja, _, _, _, p, _, _ = lauf([("abschicken", False, 0), ("Untertitel im Auftrag des ZDF", False, 0)], sekunden=0.8)
    assert ja is True and p.antworten() == [{"wort": "countdown", "taste": ""}]


def test_sekunden_aus_der_einstellung_begrenzt():
    q, b = queue.Queue(), at.Buehne()
    mache = lambda s: ApprovalCard(b, at.Mund(), q, lambda: False, threading.Event(), 1, 1, Mitschrift(), countdown_s=s)  # noqa: E731
    assert mache(0).countdown_s == 1.0 and mache(99).countdown_s == 10.0 and mache("drei").countdown_s == 3.0
    assert mache(float("nan")).countdown_s == 3.0 and mache(3).countdown_s == 3.0


# -- Weiche in Toolbox._gate ----------------------------------------------------------------------------------------
def bau(modell, weg="api", ja=True):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), K.rules, EventLog(None), at.stoppknopf())
    w.new_image()
    w.card_policy.always_wait = lambda: False  # what the main program answers when the user is there
    if modell is not None:
        w.card_policy.model_and_way = lambda: (modell, weg)
    w.said.append("Klick auf Senden")  # verlangt: Was er nicht verlangt hat, wartet beim Senden mit jedem Modell (tests/test_ja.py)
    return w


def senden(w, lage=None):
    w._self_count.clear()  # jedes Mal wie ein neuer Auftrag: Einmal verlangt heisst sonst einmal gesendet
    p = w.view.to_screen(100, 100)
    w.hands.unter[p] = lage or Target("chrome.exe", "Gmail", "Senden", "button")
    return w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])


@pytest.mark.parametrize("weg", ["api", "abo"])
def test_opus_zaehlt_herunter_statt_zu_warten(weg):
    w = bau(OPUS, weg)
    e = senden(w)
    assert not e[0].get("is_error") and w.approval_card.fragen == [] and len(w.approval_card.countdowns) == 1
    assert w.approval_card.countdowns[0][0] == "Klick auf «Senden»" and "Gmail" in w.approval_card.countdowns[0][1]
    assert [t[0] for t in w.hands.taten()] == ["left_click"]


@pytest.mark.parametrize("modell,weg", [(SONNET, "api"), (HAIKU, "api"), (SONNET, "abo"), (OPUS, "lokal"), (None, "api")])
def test_sonst_bleibt_die_karte(modell, weg):
    w = bau(modell, weg)
    senden(w)
    assert len(w.approval_card.fragen) == 1 and w.approval_card.countdowns == []


def test_modell_und_weg_werden_jedes_mal_frisch_gelesen():
    stand = {"modell": SONNET, "weg": "api"}
    w = bau(None)
    w.card_policy.model_and_way = lambda: (stand["modell"], stand["weg"])
    senden(w)
    stand["modell"] = OPUS
    senden(w)
    stand["weg"] = "lokal"
    senden(w)
    assert len(w.approval_card.fragen) == 2 and len(w.approval_card.countdowns) == 1


def test_kaputte_angabe_heisst_karte():
    w = bau(None)
    w.card_policy.model_and_way = lambda: 1 / 0
    senden(w)
    assert len(w.approval_card.fragen) == 1 and w.approval_card.countdowns == []


@pytest.mark.parametrize("lage,aktion", [
    (Target("chrome.exe", "Shop", "Jetzt bezahlen", "button"), "klick"),
    (Target("chrome.exe", "Login", "Passwort", "edit", True), "tippen"),
    (Target("chrome.exe", "PostFinance - Google Chrome", "Senden", "button"), "klick")])
def test_verbotenes_bleibt_verboten_auch_mit_opus(lage, aktion):
    w = bau(OPUS)
    if aktion == "klick":
        e = senden(w, lage)
    else:
        w.hands.fokus = lage
        e = w.run_round([at.ruf("type", True, text="geheim")])
    assert e[0]["is_error"] and "gesperrt" in e[0]["content"]
    assert w.approval_card.countdowns == [] and w.approval_card.fragen == [] and w.hands.taten() == []


def test_abgebrochen_tut_nichts():
    w = bau(OPUS, ja=False)
    e = senden(w)
    assert e[0]["is_error"] and "abgebrochen" in e[0]["content"] and w.hands.taten() == []


def test_nachpruefung_bleibt_nach_dem_countdown():
    w = bau(OPUS)
    p = w.view.to_screen(100, 100)
    w.hands.unter[p] = [Target("chrome.exe", "Gmail", "Senden", "button"), Target("chrome.exe", "Gmail", "Allen antworten", "button")]
    e = w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])
    assert e[0]["is_error"] and "anderes Ziel" in e[0]["content"] and w.hands.taten() == []


@pytest.mark.parametrize("ja", [False, True])
def test_maus_genommen_im_countdown_sendet_nichts_und_beendet_nichts(ja):
    """Auch im allerletzten Augenblick nicht: Dann kommt die Karte nach dem neuen Bild nochmals."""
    w = bau(OPUS, ja=ja)
    w.approval_card.beim_countdown = lambda: setattr(w.hands, "weg", True)
    senden(w)
    assert w.hands.taten() == [] and not w.stop.is_set()


def test_notstopp_im_countdown_stoppt():
    w = bau(OPUS, ja=False)
    w.approval_card.beim_countdown = w.stop.set
    with pytest.raises(Stopped):
        senden(w)
    assert w.hands.taten() == []


def test_hauptprogramm_setzt_modell_und_weg():
    quelle = main_source()
    assert 'self.tools.card_policy.model_and_way = lambda: (self.config["gehirn"]["modell"], self.way)' in quelle
    assert 'countdown_s=config["freigabe"].get("countdown_s", 3)' in quelle


# -- Claude darf sich den Countdown nicht selbst freischalten ------------------------------------------------------------
def umstellbar(modell, weg="api"):
    stand = {"modell": modell, "weg": weg}
    w = bau(None)
    w.card_policy.model_and_way = lambda: (stand["modell"], stand["weg"])
    namen = {"opus": OPUS, "sonnet": SONNET, "haiku": HAIKU}

    def einstellen(was, wert):
        if was == "modell":
            stand["modell"] = namen[wert]
        elif was == "weg":
            stand["weg"] = wert
        return "ok"
    w.brain.change_setting = einstellen
    return w, stand


def senden_nach(w, *vorher):
    p = w.view.to_screen(100, 100)
    w.hands.unter[p] = Target("chrome.exe", "Gmail", "Senden", "button")
    return w.run_round([*vorher, at.ruf("left_click", True, coordinate=[100, 100])])


def test_sonnet_stellt_sich_auf_opus_und_sendet_gleich():
    w, stand = umstellbar(SONNET)
    senden_nach(w, at.ruf("einstellung", was="modell", wert="opus"))
    assert stand["modell"] == OPUS and len(w.approval_card.fragen) == 1 and w.approval_card.countdowns == []
    senden_nach(w)  # derselbe Auftrag: weiter die Karte
    assert len(w.approval_card.fragen) == 2 and w.approval_card.countdowns == []
    w.new_task()  # erst der nächste Auftrag läuft mit Opus und Countdown
    senden_nach(w)
    assert len(w.approval_card.countdowns) == 1


@pytest.mark.parametrize("was,wert", [("weg", "abo"), ("weg", "api"), ("modell", "opus")])
def test_umstellen_von_opus_aus_heisst_karte(was, wert):
    w, _ = umstellbar(OPUS, "lokal" if was == "weg" else "api")
    senden_nach(w, at.ruf("einstellung", was=was, wert=wert))
    assert len(w.approval_card.fragen) == 1 and w.approval_card.countdowns == []


def test_konto_wechsel_stoert_den_countdown_nicht():
    w, _ = umstellbar(OPUS)
    senden_nach(w, at.ruf("einstellung", was="konto", wert=configuration.SECOND_ACCOUNT))
    assert w.approval_card.fragen == [] and len(w.approval_card.countdowns) == 1


def test_jedes_hirn_beginnt_mit_neuem_auftrag(tmp_path, monkeypatch):
    from morph.brain import subscription_brain, api_brain as hirnmodul
    from morph.common import costs
    from morph.brain.local_brain import LocalBrain
    w = bau(OPUS)
    w.switched_model = True
    hirnmodul.ApiBrain(at.Klient(at.antwort(at.text("Fertig."))), w, K, costs.CostBook(tmp_path / "k.json", 1, 5, 40), w.log).run_task("x")
    assert w.switched_model is False
    w.switched_model = True
    monkeypatch.setattr(subscription_brain, "find_claude", lambda: None)
    h = subscription_brain.SubscriptionBrain(w, K, EventLog(None), tmp_path)
    h.run_task("x")
    h.service.close()
    assert w.switched_model is False
    w.switched_model = True
    LocalBrain(w, K, w.log, url="http://127.0.0.1:9").run_task("x")  # niemand hört dort: endet mit Fehler, egal
    assert w.switched_model is False


# -- Modus "Hör immer zu": immer die Karte (21.12., Nachprüfung) ----------------------------------------------------
def test_immer_zuhoeren_heisst_karte_auch_mit_opus():
    stand = {"immer": True}
    w = bau(OPUS, "api")
    w.card_policy.always_wait = lambda: stand["immer"]
    senden(w)
    assert len(w.approval_card.fragen) == 1 and w.approval_card.countdowns == []
    stand["immer"] = False
    senden(w)
    assert len(w.approval_card.countdowns) == 1


def test_kaputte_sperre_heisst_karte():
    w = bau(OPUS, "api")
    w.card_policy.always_wait = lambda: 1 / 0
    senden(w)
    assert len(w.approval_card.fragen) == 1 and w.approval_card.countdowns == []


def test_hauptprogramm_setzt_die_sperre():
    quelle = main_source()
    assert "policy.always_wait = self.only_card" in quelle


@pytest.mark.parametrize("satz", ["Nein, schreib Dienstag statt Montag", "nee", "Lass das", "Ich will das doch nicht senden, da fehlt noch etwas", "Please do not send this one out to everybody yet", "No, that is the wrong file"])
@pytest.mark.parametrize("mit_taste", [True, False])
def test_ein_nein_im_langen_satz_haelt_den_countdown_an(satz, mit_taste):
    """Bis v5 ging die Mail trotzdem hinaus: Gezählt haben nur kurze Sätze aus einer Liste."""
    assert lauf([(satz, mit_taste, 0)])[0] is False


def test_nein_in_der_bedenkzeit_nach_dem_abschicken():
    q, m = queue.Queue(), at.Mund()
    f = ApprovalCard(at.Buehne(), m, q, lambda: False, threading.Event(), 5, 2, Mitschrift())
    threading.Timer(0.1, lambda: q.put(("abschicken", True, 0))).start()
    threading.Timer(0.5, lambda: q.put(("Nein, doch nicht", False, 0))).start()
    assert f.ask("Klick", "x", "y") is False


def test_schliess_den_tab_meint_nie_ein_fenster_dieses_namens():
    from morph.language import understanding
    assert {"tab", "seite", "datei"} <= understanding.WINDOW_PARTS and "excel" not in understanding.WINDOW_PARTS
    assert understanding.understand("Schliess den Tab", lambda n: n not in understanding.WINDOW_PARTS).kind == "frei"


@pytest.mark.parametrize("satz", ["Ja, schick das an Tom", "schick das an Tom", "Abschicken an Tom", "Send it to Tom"])
def test_ein_anderer_empfaenger_ist_nie_ein_ja(satz):
    """Bis v5 galt das als Hörfehler von "schick das ab", und die Mail ging an den alten Empfänger."""
    from morph.language.understanding import approval_word
    assert approval_word(satz) != "ja" and approval_word("schick das ap") == "ja"


# -- Der Countdown läuft nie in ein "Warte" hinein (22.12.) ------------------------------------------------------------
def karte(saetze=(), redet=lambda: False, sekunden=0.6, warten_s=1, bedenkzeit=False):
    """Wie lauf(), aber mit einem Ohr, das meldet, ob gerade jemand spricht, und Sätzen zu genauen Zeiten: (Sekunde, Text, Taste)."""
    q, b, m = queue.Queue(), at.Buehne(), at.Mund()
    f = ApprovalCard(b, m, q, lambda: False, threading.Event(), warten_s, 1, Mitschrift(), countdown_s=sekunden, talking=redet)
    f.countdown_s = sekunden
    for wann, text, taste in saetze:
        threading.Timer(wann, lambda text=text, taste=taste: q.put((text, taste, 0))).start()
    t = time.monotonic()
    ja = f.ask("Klick", "x", "y") if bedenkzeit else f.countdown("Klick", "chrome.exe", "Senden")
    return ja, time.monotonic() - t, f, b


def redet_von_bis(a, b):
    start = time.monotonic()
    return lambda: a <= time.monotonic() - start < b


def test_ein_warte_in_der_letzten_sekunde_kommt_noch_an():
    """Das Wort fällt vor dem Ablauf, der Satz ist aber erst danach erkannt. Bis v5 war der Klick dann schon geschehen."""
    ja, dauer, f, b = karte([(1.2, "Nein", False)], redet_von_bis(0.4, 1.15))
    assert ja is False and 1.15 < dauer < 1.6
    assert any("Sie sprechen" in str(p.get("hinweis")) for p in b.post)


def test_kam_nur_rauschen_an_geht_es_danach_weiter():
    ja, dauer, _, _ = karte([(1.0, "Untertitel im Auftrag des ZDF", False)], redet_von_bis(0.3, 1.0))
    assert ja is True and 1.2 < dauer < 1.8


def test_hoert_das_reden_nie_auf_wartet_er_auf_ein_ja(monkeypatch):
    from morph.safety import approval_card
    monkeypatch.setattr(approval_card, "TALK_MAX_S", 0.5)
    ja, _, f, _ = karte(redet=lambda: True)
    assert ja is False and f.had_to_wait and f.reason == "zeit"


@pytest.mark.parametrize("satz", ["Warte", "Warte mal", "Moment", "Eine Sekunde", "Pause", "Lass", "Oh Mann", "Der Anhang", "Hold on"])
def test_im_zweifel_wartet_er(satz):
    ja, _, f, _ = karte([(0.1, satz, False)])
    assert ja is False and f.had_to_wait


@pytest.mark.parametrize("satz", ["Nee", "Ne", "Nein, bitte nicht", "Stopp", "Halt stopp", "Hör auf", "Brich ab", "Abbruch", "Scheisse", "Oh Gott", "Lass mal", "Niemals", "Zurück", "Falsch", "Weg damit", "Nope"])
def test_das_haelt_sofort_an(satz):
    ja, dauer, f, _ = karte([(0.1, satz, False)])
    assert ja is False and dauer < 0.5 and not f.had_to_wait


@pytest.mark.parametrize("satz", ["Ja", "Okay gut", "Passt", "Danke", "Ja mach das", "Lass es laufen", "Mach weiter", "Ja, schick das ab", "Go on", "Vielen Dank."])
def test_zustimmung_haelt_nicht_auf(satz):
    assert karte([(0.1, satz, False)])[0] is True


def test_auch_die_bedenkzeit_wartet_auf_den_satz():
    ja, dauer, _, _ = karte([(0.1, "abschicken", True), (1.9, "ach nein, falsch", False)], redet_von_bis(0.9, 1.85), warten_s=5, bedenkzeit=True)
    assert ja is False and dauer > 1.8


def test_das_ohr_meldet_reden_bis_der_satz_da_ist(monkeypatch):
    import numpy as np
    from morph.audio import hearing
    k = {**K["ohr"], "immer_zuhoeren": True}
    frei = threading.Event()
    monkeypatch.setattr(hearing, "transcribe", lambda *a: frei.wait(3) and "warte")
    o = hearing.Ear(object(), k, lambda: False)
    stand = (0.004, [], 0.0, False, 0.0, False)
    leise, laut = np.full(480, 0.001, "float32"), np.full(480, 0.2, "float32")
    for _ in range(40):
        stand = o._take_block(leise, *stand)
    assert not o.talking()
    stand = o._take_block(laut, *stand)
    assert not o.talking()  # ein einzelnes Knacken
    for _ in range(12):
        stand = o._take_block(laut, *stand)
    assert o.talking()
    for _ in range(40):
        stand = o._take_block(leise, *stand)
    assert o._recording is None and o.talking()  # Aufnahme zu Ende, aber noch nicht erkannt
    threading.Thread(target=o._recognise_loop, daemon=True).start()
    time.sleep(0.1)
    assert o.talking()
    frei.set()
    text = o.sentences.get(timeout=3)[0]
    time.sleep(0.1)
    assert text == "warte" and o.talking()  # erkannt, aber das Hauptprogramm hat ihn noch nicht verteilt
    o.sentences.task_done()
    assert not o.talking()


@pytest.mark.parametrize("satz", ["Abschicken?", "Send it?", "Passt das?", "Gut so?", "Okay?", "Ja?", "Löschen?", "Und das geht an Tom?", "Schick das ab? Oder"])
def test_eine_frage_ist_nie_ein_ja_und_haelt_alles_an(satz):
    """War ein Fehler: "Abschicken?" galt als Ja, und "Passt das?" liess den Countdown weiterlaufen."""
    from morph.language.understanding import approval_word, is_yes_to_offer
    assert approval_word(satz, "Datei löschen") != "ja" and not is_yes_to_offer(satz)
    ja, _, f, _ = karte([(0.1, satz, False)])
    assert ja is False and f.had_to_wait  # die Karte steht jetzt und wartet auf ein Ja
    assert karte([(0.1, "abschicken", True), (0.4, satz, False)], warten_s=3, bedenkzeit=True)[0] is False


def test_abschicken_mit_fragezeichen_verwirft_die_karte_nicht():
    """Die Erkennung hört manchmal eine Frage, wo keine war: Er sagt, was fehlt, und das nächste "abschicken" gilt."""
    assert karte([(0.1, "Abschicken?", True), (0.5, "Abschicken.", True)], warten_s=3, bedenkzeit=True)[0] is True
