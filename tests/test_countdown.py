"""Countdown statt Karte mit Opus: Freigabe.countdown und die Weiche in Werkzeuge._tor."""
import queue
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig  # noqa: E402
from dirigent.freigabe import Freigabe  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Gestoppt, Werkzeuge  # noqa: E402

K = konfig.lies()
OPUS, SONNET, HAIKU = "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"


class Mitschrift:
    def __init__(self): self.z = []
    def schreibe(self, art, **kw): self.z.append((art, kw))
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
    f = Freigabe(b, m, q, taste, stopp, 120, 5, p, esc=esc, countdown_s=sekunden)
    offen = []
    threading.Timer(0.3, lambda: offen.append(f.offen)).start()
    t = time.monotonic()
    ja = f.countdown("Klick", "chrome.exe · Gmail", "Knopf 'Senden' (senden)", uebernommen)
    return ja, time.monotonic() - t, b, m, p, f, offen


def test_ohne_abbruch_wird_nach_ablauf_ausgefuehrt():
    ja, dauer, b, m, p, f, offen = lauf()
    assert ja is True and 1.0 <= dauer < 1.6
    karte = b.post[0]
    assert karte["art"] == "karte" and karte["sekunden"] == 1.0 and karte["aktion"].startswith("wird ausgeführt in 1 s")
    assert b.post[-1] == {"art": "karte_weg"} and offen == [True] and not f.offen
    assert p.antworten() == [{"wort": "countdown", "taste": ""}]
    assert m.gesagt == []  # während des Countdowns spricht er nicht, sonst würde ein "nein" ohne Taste überhört


@pytest.mark.parametrize("wie", ["escape", "sprechtaste", "maus"])
def test_escape_taste_und_maus_brechen_ab(wie):
    quelle = {wie: ab(0.2)}
    ja, dauer, _, m, p, _, _ = lauf(taste=quelle.get("sprechtaste", lambda: False), esc=quelle.get("escape", lambda: False),
                                    uebernommen=quelle.get("maus", lambda: False), sekunden=3)
    assert ja is False and dauer < 0.6 and "Abgebrochen." in m.gesagt
    assert p.antworten() == [{"wort": "abgebrochen", "taste": wie}]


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


def test_anderes_gerede_bricht_nicht_ab():
    ja, _, _, _, p, _, _ = lauf([("abschicken", False, 0), ("wie spät ist es", True, 0)], sekunden=0.8)
    assert ja is True and p.antworten() == [{"wort": "countdown", "taste": ""}]


def test_sekunden_aus_der_einstellung_begrenzt():
    q, b = queue.Queue(), at.Buehne()
    mache = lambda s: Freigabe(b, at.Mund(), q, lambda: False, threading.Event(), 1, 1, Mitschrift(), countdown_s=s)  # noqa: E731
    assert mache(0).countdown_s == 1.0 and mache(99).countdown_s == 10.0 and mache("drei").countdown_s == 3.0
    assert mache(float("nan")).countdown_s == 3.0 and mache(3).countdown_s == 3.0


# -- Weiche in Werkzeuge._tor ----------------------------------------------------------------------------------------
def bau(modell, weg="api", ja=True):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    if modell is not None:
        w.gehirn = lambda: (modell, weg)
    return w


def senden(w, lage=None):
    p = w.abbild.zum_schirm(100, 100)
    w.haende.unter[p] = lage or Lage("chrome.exe", "Gmail", "Senden", "button")
    return w.runde([at.ruf("left_click", True, coordinate=[100, 100])])


@pytest.mark.parametrize("weg", ["api", "abo"])
def test_opus_zaehlt_herunter_statt_zu_warten(weg):
    w = bau(OPUS, weg)
    e = senden(w)
    assert not e[0].get("is_error") and w.freigabe.fragen == [] and len(w.freigabe.countdowns) == 1
    assert w.freigabe.countdowns[0][0] == "Klick" and "Senden" in w.freigabe.countdowns[0][2]
    assert [t[0] for t in w.haende.taten()] == ["left_click"]


@pytest.mark.parametrize("modell,weg", [(SONNET, "api"), (HAIKU, "api"), (SONNET, "abo"), (OPUS, "lokal"), (None, "api")])
def test_sonst_bleibt_die_karte(modell, weg):
    w = bau(modell, weg)
    senden(w)
    assert len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []


def test_modell_und_weg_werden_jedes_mal_frisch_gelesen():
    stand = {"modell": SONNET, "weg": "api"}
    w = bau(None)
    w.gehirn = lambda: (stand["modell"], stand["weg"])
    senden(w)
    stand["modell"] = OPUS
    senden(w)
    stand["weg"] = "lokal"
    senden(w)
    assert len(w.freigabe.fragen) == 2 and len(w.freigabe.countdowns) == 1


def test_kaputte_angabe_heisst_karte():
    w = bau(None)
    w.gehirn = lambda: 1 / 0
    senden(w)
    assert len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []


@pytest.mark.parametrize("lage,aktion", [
    (Lage("chrome.exe", "Shop", "Jetzt bezahlen", "button"), "klick"),
    (Lage("chrome.exe", "Login", "Passwort", "edit", True), "tippen"),
    (Lage("chrome.exe", "PostFinance - Google Chrome", "Senden", "button"), "klick")])
def test_verbotenes_bleibt_verboten_auch_mit_opus(lage, aktion):
    w = bau(OPUS)
    if aktion == "klick":
        e = senden(w, lage)
    else:
        w.haende.fokus = lage
        e = w.runde([at.ruf("type", True, text="geheim")])
    assert e[0]["is_error"] and "gesperrt" in e[0]["content"]
    assert w.freigabe.countdowns == [] and w.freigabe.fragen == [] and w.haende.taten() == []


def test_abgebrochen_tut_nichts():
    w = bau(OPUS, ja=False)
    e = senden(w)
    assert e[0]["is_error"] and "abgebrochen" in e[0]["content"] and w.haende.taten() == []


def test_nachpruefung_bleibt_nach_dem_countdown():
    w = bau(OPUS)
    p = w.abbild.zum_schirm(100, 100)
    w.haende.unter[p] = [Lage("chrome.exe", "Gmail", "Senden", "button"), Lage("chrome.exe", "Gmail", "Allen antworten", "button")]
    e = w.runde([at.ruf("left_click", True, coordinate=[100, 100])])
    assert e[0]["is_error"] and "anderes Ziel" in e[0]["content"] and w.haende.taten() == []


@pytest.mark.parametrize("ja", [False, True])
def test_maus_genommen_im_countdown_stoppt_den_auftrag(ja):
    """Die Karte verzeiht eine Mausbewegung (Der Nutzer klickt ins Dirigent-Fenster); der Countdown nicht."""
    w = bau(OPUS, ja=ja)
    w.freigabe.beim_countdown = lambda: setattr(w.haende, "weg", True)
    with pytest.raises(Gestoppt):
        senden(w)
    assert w.haende.taten() == []


def test_notstopp_im_countdown_stoppt():
    w = bau(OPUS, ja=False)
    w.freigabe.beim_countdown = w.stopp.set
    with pytest.raises(Gestoppt):
        senden(w)
    assert w.haende.taten() == []


def test_hauptprogramm_setzt_modell_und_weg():
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert 'self.werkzeuge.gehirn = lambda: (self.k["gehirn"]["modell"], self.weg)' in quelle
    assert 'countdown_s=k["freigabe"].get("countdown_s", 3)' in quelle


# -- Claude darf sich den Countdown nicht selbst freischalten ------------------------------------------------------------
def umstellbar(modell, weg="api"):
    stand = {"modell": modell, "weg": weg}
    w = bau(None)
    w.gehirn = lambda: (stand["modell"], stand["weg"])
    namen = {"opus": OPUS, "sonnet": SONNET, "haiku": HAIKU}

    def einstellen(was, wert):
        if was == "modell":
            stand["modell"] = namen[wert]
        elif was == "weg":
            stand["weg"] = wert
        return "ok"
    w.einstellen = einstellen
    return w, stand


def senden_nach(w, *vorher):
    p = w.abbild.zum_schirm(100, 100)
    w.haende.unter[p] = Lage("chrome.exe", "Gmail", "Senden", "button")
    return w.runde([*vorher, at.ruf("left_click", True, coordinate=[100, 100])])


def test_sonnet_stellt_sich_auf_opus_und_sendet_gleich():
    w, stand = umstellbar(SONNET)
    senden_nach(w, at.ruf("einstellung", was="modell", wert="opus"))
    assert stand["modell"] == OPUS and len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []
    senden_nach(w)  # derselbe Auftrag: weiter die Karte
    assert len(w.freigabe.fragen) == 2 and w.freigabe.countdowns == []
    w.neuer_auftrag()  # erst der nächste Auftrag läuft mit Opus und Countdown
    senden_nach(w)
    assert len(w.freigabe.countdowns) == 1


@pytest.mark.parametrize("was,wert", [("weg", "abo"), ("weg", "api"), ("modell", "opus")])
def test_umstellen_von_opus_aus_heisst_karte(was, wert):
    w, _ = umstellbar(OPUS, "lokal" if was == "weg" else "api")
    senden_nach(w, at.ruf("einstellung", was=was, wert=wert))
    assert len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []


def test_konto_wechsel_stoert_den_countdown_nicht():
    w, _ = umstellbar(OPUS)
    senden_nach(w, at.ruf("einstellung", was="konto", wert=konfig.ZWEITKONTO))
    assert w.freigabe.fragen == [] and len(w.freigabe.countdowns) == 1


def test_jedes_hirn_beginnt_mit_neuem_auftrag(tmp_path, monkeypatch):
    from dirigent import abo, hirn as hirnmodul, kosten
    from dirigent.lokal import LokalHirn
    w = bau(OPUS)
    w.umgestellt = True
    hirnmodul.Hirn(at.Klient(at.antwort(at.text("Fertig."))), w, K, kosten.Kostenbuch(tmp_path / "k.json", 1, 5, 40), w.protokoll).auftrag("x")
    assert w.umgestellt is False
    w.umgestellt = True
    monkeypatch.setattr(abo, "finde_claude", lambda: None)
    h = abo.AboHirn(w, K, Protokoll(None), tmp_path)
    h.auftrag("x")
    h.dienst.ende()
    assert w.umgestellt is False
    w.umgestellt = True
    LokalHirn(w, K, w.protokoll, url="http://127.0.0.1:9").auftrag("x")  # niemand hört dort: endet mit Fehler, egal
    assert w.umgestellt is False


# -- Modus "Hör immer zu": immer die Karte (21.12., Nachprüfung) ----------------------------------------------------
def test_immer_zuhoeren_heisst_karte_auch_mit_opus():
    stand = {"immer": True}
    w = bau(OPUS, "api")
    w.nur_karte = lambda: stand["immer"]
    senden(w)
    assert len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []
    stand["immer"] = False
    senden(w)
    assert len(w.freigabe.countdowns) == 1


def test_kaputte_sperre_heisst_karte():
    w = bau(OPUS, "api")
    w.nur_karte = lambda: 1 / 0
    senden(w)
    assert len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []


def test_hauptprogramm_setzt_die_sperre():
    from pathlib import Path
    quelle = (Path(__file__).parent.parent / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "self.werkzeuge.nur_karte = self.nur_karte" in quelle
