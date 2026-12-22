""""Wenn man langen Auftrag gibt, hört er irgendwann nicht mehr zu und macht nichts mehr." Jeder Weg, auf
dem ein Auftrag still endet oder hängt, muss gesagt und ins Protokoll geschrieben werden, und das Ohr hört danach wieder zu."""
import json
import queue
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import abo, hirn as hirnmodul, konfig, kosten, ohr  # noqa: E402
from dirigent.figur import Figur  # noqa: E402
from dirigent.hirn import Ergebnis  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

K = konfig.lies()


class Mund:
    def __init__(self):
        self.gesagt, self.spricht, self.toent = [], threading.Event(), threading.Event()
    def sage(self, t): self.gesagt.append(t)
    def still(self): self.spricht.clear()


def dirigent(tmp_path=None):
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.k = konfig.lies()
    d.protokoll, d.weg, d.wege, d.buehne, d.mund = Protokoll(None), "api", {}, at.Buehne(), Mund()
    d.freigabe, d.freigabe_post = N(offen=False), queue.Queue()
    d.ohr, d.arbeit, d.stopp = N(zuhoeren=threading.Event()), None, threading.Event()
    d.apps, d.haende, d.umkreise = N(finde=lambda n: None), N(finde_fenster=lambda n: None), N(hat=lambda: False)
    d.figur = Figur(d.buehne.sende, auftrag=d.beschaeftigt, toent=d.mund.toent.is_set, karte=lambda: d.freigabe.offen)
    d.werkzeuge = Werkzeuge(at.Haende(), at.Augen(), d.buehne, d.mund, at.Freigabe(), d.k.regeln, d.protokoll, d.stopp)
    d.hand, d._eigenes_fenster_weg, d.schirm_melden = at.Haende(), lambda: None, lambda: None
    d.sprechtaste = N(klemmt=False, seit=None)
    return d


def ereignisse(d, name):
    return [z for z in d.protokoll.zeilen if z["ereignis"] == name]


def lauf(d, ergebnis_oder_fehler, text="Mach etwas"):
    def auftrag(text, markierung=None):
        if isinstance(ergebnis_oder_fehler, Exception):
            raise ergebnis_oder_fehler
        return ergebnis_oder_fehler(d) if callable(ergebnis_oder_fehler) else ergebnis_oder_fehler
    d.hirn = N(auftrag=auftrag)
    d.auftrag(text)
    d.arbeit.join(5)
    assert not d.arbeit.is_alive()


# -- Hauptprogramm ---------------------------------------------------------------------------------------------------------
def test_programmfehler_im_auftrag_wird_gesagt_und_das_ohr_hoert_wieder():
    d = dirigent()
    d.ohr.zuhoeren.set()
    lauf(d, KeyError("kaputt"))
    assert d.mund.gesagt and "Programmfehler" in d.mund.gesagt[-1] and "höre wieder zu" in d.mund.gesagt[-1]
    assert ereignisse(d, "programmfehler") and ereignisse(d, "auftrag")[-1]["art"] == "fehler"
    assert d.ohr.zuhoeren.is_set() and d.figur.pruefe() in ("error", "idle")


def test_fehler_schon_vor_dem_hirn_wird_gesagt():
    d = dirigent()
    d.schirm_melden = lambda: (_ for _ in ()).throw(OSError("Bildschirm weg"))
    lauf(d, Ergebnis("fertig", "nie erreicht"))
    assert "Programmfehler" in d.mund.gesagt[-1] and not d.beschaeftigt()


def test_ohr_kommt_nach_dem_auftrag_zurueck():
    """Wird das Ohr während eines Auftrags aus (etwa weil ein Vollbild kurz als Spiel galt), hört es danach wieder zu."""
    d = dirigent()
    d.ohr.zuhoeren.set()
    lauf(d, lambda d: (d.ohr.zuhoeren.clear(), Ergebnis("fertig", "Erledigt."))[1])
    assert d.ohr.zuhoeren.is_set() and ereignisse(d, "ohr_zurueck")


@pytest.mark.parametrize("wie", ["schlaf", "spiel", "aus"])
def test_ohr_bleibt_aus_wenn_es_aus_sein_soll(wie):
    d = dirigent()
    if wie == "schlaf":
        d.figur.schlafen(True)
    elif wie == "spiel":
        d._spiel = True
    else:
        d.k["ohr"]["immer_zuhoeren"], d.k["ohr"]["modus"] = False, "morph"
    lauf(d, Ergebnis("fertig", "Erledigt."))
    assert not d.ohr.zuhoeren.is_set()


@pytest.mark.parametrize("grund,satz", [("Notstopp", "Angehalten."), ("Sie haben die Maus", "Sie haben die Maus, ich halte an."),
                                        ("mehr als 80 Aktionen in einem Auftrag", "Ich habe angehalten: mehr als 80 Aktionen in einem Auftrag.")])
def test_stopp_sagt_den_wirklichen_grund(grund, satz):
    d = dirigent()
    lauf(d, Ergebnis("gestoppt", grund))
    assert d.mund.gesagt[-1] == satz
    assert ereignisse(d, "auftrag")[-1]["grund"] == satz


@pytest.mark.parametrize("art", ["grenze", "fehler", "abgelehnt"])
def test_jeder_ausgang_wird_gesagt_und_protokolliert(art):
    d = dirigent()
    lauf(d, Ergebnis(art, "Ich habe nach 40 Runden aufgehört, weil ..."))
    assert d.mund.gesagt[-1].startswith("Ich habe nach 40 Runden")
    assert ereignisse(d, "auftrag")[-1]["grund"].startswith("Ich habe nach 40 Runden")


def test_karte_nach_dem_auftrag_geht_zu():
    d = dirigent()
    d.freigabe = N(offen=True)
    lauf(d, Ergebnis("grenze", "Zeit um."))
    assert d.stopp.is_set() and ereignisse(d, "karte_nach_auftrag")


def test_waehrend_eines_auftrags_wird_gesprochen_nicht_nur_geblendet():
    d = dirigent()
    los = threading.Event()
    d.hirn = N(auftrag=lambda text, markierung=None: (los.wait(3), Ergebnis("fertig", "Erledigt."))[1])
    d.auftrag("Schreib einen langen Text")
    d._satz("Öffne auch noch Spotify", True)
    d._satz("Und dann den Kalender", True)
    gesagt = [s for s in d.mund.gesagt if "noch am letzten Auftrag" in s]
    assert len(gesagt) == 1 and "stopp" not in gesagt[0].lower() and "halt" not in gesagt[0].lower()
    assert len(ereignisse(d, "vorgemerkt")) == 2  # und beide kommen danach dran (test_alltag.py)
    assert sum(1 for p in d.buehne.post if p.get("text", "").startswith("Ich bin noch dran")) == 2
    los.set()
    d.arbeit.join(3)


def test_im_modus_immer_ohne_weckwort_nur_die_blase():
    """Im Modus immer kann ein Satz während eines Auftrags auch aus einem Video kommen: dann nur Blase und Protokoll."""
    d = dirigent()
    d.k["ohr"]["modus"] = "immer"
    los = threading.Event()
    d.hirn = N(auftrag=lambda text, markierung=None: (los.wait(3), Ergebnis("fertig", "Erledigt."))[1])
    d.auftrag("Schreib einen langen Text")
    d._satz("Und dann das Wetter für morgen", False)
    assert not [s for s in d.mund.gesagt if "noch am letzten Auftrag" in s] and ereignisse(d, "ignoriert")
    d._satz("Morph, öffne noch Spotify", False)
    assert [s for s in d.mund.gesagt if "noch am letzten Auftrag" in s]
    los.set()
    d.arbeit.join(3)


def test_weg_wechsel_verwirft_den_vorgewaermten(tmp_path, monkeypatch):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    d = dirigent()
    gerufen = []
    abo_hirn = N(verlauf=[], verwerfen=lambda: gerufen.append("verwerfen"), vorwaermen=lambda: gerufen.append("vorwaermen"))
    d.wege, d.weg, d.hirn = {"api": N(verlauf=[]), "abo": abo_hirn}, "abo", abo_hirn
    d.umschalten("api")
    assert gerufen == ["verwerfen"] and d.weg == "api"
    d.umschalten("abo")
    time.sleep(0.2)
    assert gerufen == ["verwerfen", "vorwaermen"]


def test_zu_lange_taste_wird_gesagt():
    d = dirigent()
    d._verworfen(21.0)
    assert "45 Sekunden" in d.mund.gesagt[-1] and ereignisse(d, "ignoriert")[-1]["grund"] == "Sprechtaste zu lange gehalten"
    d.mund.gesagt.clear()
    d.sprechtaste.klemmt = True  # dann sagt es die Tastenschleife (klemmende Taste), nicht zweimal
    d._verworfen(20.1)
    assert d.mund.gesagt == []


def test_taste_40_sekunden_warnt_in_der_blase():
    d = dirigent()
    d.sprechtaste.seit = time.monotonic() - 41
    d._taste_lange_pruefen(True)
    d._taste_lange_pruefen(True)
    assert sum(1 for p in d.buehne.post if "Noch 5 Sekunden" in p.get("text", "")) == 1


def test_stilles_mikrofon_wird_gesagt_und_neu_gestartet():
    d = dirigent()
    neu = []
    d.ohr = N(zuhoeren=threading.Event(), letzter_block=time.monotonic() - 6, neu_starten=lambda: neu.append(1))
    d._mikrofon_pruefen()
    d._mikrofon_pruefen()  # höchstens einmal je Minute
    time.sleep(0.1)
    assert neu == [1] and "Mikrofon" in d.mund.gesagt[-1] and len(d.mund.gesagt) == 1 and ereignisse(d, "mikrofon_still")
    d._mikro_versucht = 0  # eine Minute später, immer noch still: neu versuchen, aber nicht nochmals sagen
    d._mikrofon_pruefen()
    time.sleep(0.1)
    assert neu == [1, 1] and len(d.mund.gesagt) == 1


def test_hauptprogramm_quelle_hat_finally():
    """Gegenprobe-Kern: los() hat ein finally mit _nach_auftrag."""
    import inspect
    from dirigent.__main__ import Dirigent
    quelle = inspect.getsource(Dirigent.auftrag)
    assert "finally:" in quelle and "self._nach_auftrag()" in quelle


# -- Ohr ----------------------------------------------------------------------------------------------------------------
def ohr_mit(bloecke, taste=None, **kw):
    import numpy as np
    zustand = {"an": False}
    o = ohr.Ohr(None, {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de"}, taste or (lambda: zustand["an"]), **kw)
    gesehen = []
    o._weiter = lambda ton, mit, *eigen: gesehen.append((round(len(ton) / ohr.RATE, 1), mit))

    def naechster():
        if not bloecke:
            raise SystemExit
        wert, an = bloecke.pop(0)
        zustand["an"] = an
        if isinstance(wert, Exception):
            raise wert
        return np.full(480, wert, np.float32)
    o._ton = N(get=naechster)
    return o, gesehen


def test_ohr_zu_lange_taste_ist_nie_still():
    verworfen = []
    o, gesehen = ohr_mit([(0.05, True)] * (46 * 16000 // 480) + [(0.05, False)] * 2, verworfen=verworfen.append)
    with pytest.raises(SystemExit):
        o._schleife()
    assert gesehen == [] and len(verworfen) == 1 and verworfen[0] >= 44


def test_ohr_ueberlebt_einen_fehler_im_block():
    import numpy as np
    fehler = []
    o, gesehen = ohr_mit([(0.05, True)] * 50 + [(0.05, False)] * 2, fehler=fehler.append)
    zaehler = {"n": 0}
    echt = ohr.auf_16k

    def wackelig(block, rate):
        zaehler["n"] += 1
        if zaehler["n"] == 3:
            raise ValueError("Treiber liefert Müll")
        return echt(block, rate)
    o.rate = ohr.RATE
    import dirigent.ohr as om
    alt, om.auf_16k = om.auf_16k, wackelig
    try:
        with pytest.raises(SystemExit):
            o._schleife()
    finally:
        om.auf_16k = alt
    assert len(fehler) == 1 and gesehen and gesehen[0][1] is True  # er hört danach weiter


def test_ohr_freies_sprechen_bis_30_sekunden():
    """Ein langer Satz ohne Taste bleibt ein Satz. Früher stieg das Grundrauschen beim Sprechen mit, nach 10.7 s galt dieser Satz
    als Stille und wurde geschnitten (spätestens nach 15 s); der Rest ohne "Morph" ging verloren."""
    sprechen = ([(0.05, False)] * 13 + [(0.001, False)] * 9) * 36  # 0.4 s Wort, 0.3 s Pause, rund 24 s
    o, gesehen = ohr_mit(sprechen + [(0.0, False)] * 40)
    o.zuhoeren.set()
    with pytest.raises(SystemExit):
        o._schleife()
    assert len(gesehen) == 1 and gesehen[0][0] >= 23.5


def test_ohr_gleichmaessiger_laerm_macht_keine_endlosen_saetze():
    """Gegenprobe zur Rauschschwelle: Musik oder ein Lüfter hebt sie wie früher in wenigen Sekunden; danach ist Sprache
    darüber ein eigener Satz. (Stiege sie nur zwischen Sätzen, gäbe Lärm endlose Sätze von 30 s, und "Morph" ginge unter.)"""
    laerm = [(0.03, False)] * (40 * 16000 // 480)
    sprechen = ([(0.15, False)] * 13 + [(0.03, False)] * 9) * 10
    o, gesehen = ohr_mit(laerm + sprechen + [(0.0, False)] * 60)
    o.zuhoeren.set()
    with pytest.raises(SystemExit):
        o._schleife()
    assert gesehen and all(d <= 10 for d, _ in gesehen)
    assert gesehen[-1][0] >= 6  # die Sprache nach dem Lärm ist ein eigener Satz


def test_ohr_meldet_den_letzten_block():
    o, _ = ohr_mit([(0.05, False)] * 3)
    with pytest.raises(SystemExit):
        o._schleife()
    assert o.letzter_block is not None and time.monotonic() - o.letzter_block < 1


# -- API-Weg ------------------------------------------------------------------------------------------------------------
def bau_werkzeuge(freigabe=None):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), freigabe or at.Freigabe(), K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def test_api_max_runden_sagt_warum(tmp_path):
    k = konfig.Konfig({**K.werte, "gehirn": {**K["gehirn"], "max_runden": 2}}, K.regeln)
    w = bau_werkzeuge()
    p = Protokoll(tmp_path / "p.jsonl")
    kl = at.Klient(*[at.antwort(at.ruf("cursor_position", True)) for _ in range(3)])
    h = hirnmodul.Hirn(kl, w, k, kosten.Kostenbuch(tmp_path / "k.json", 1, 5, 40), p)
    e = h.auftrag("Mach lange")
    assert e.art == "grenze" and e.text.startswith("Ich habe nach 2 Runden aufgehört, weil ein Auftrag höchstens 2 Runden")
    assert next(z for z in p.zeilen if z["ereignis"] == "ende")["grund"] == e.text


def test_api_kostengrenze_sagt_warum(tmp_path):
    w = bau_werkzeuge()
    kl = at.Klient(*[at.antwort(at.ruf("cursor_position", True)) for _ in range(5)])
    h = hirnmodul.Hirn(kl, w, K, kosten.Kostenbuch(tmp_path / "k.json", 0.01, 5, 40), Protokoll(None))
    e = h.auftrag("Mach lange")
    assert e.art == "grenze" and e.text.startswith("Ich habe nach 1 Runden aufgehört, weil die Kostengrenze je Auftrag erreicht ist")
    assert "Dollar" in e.text


def test_grenz_satz_ohne_runde():
    assert hirnmodul.grenz_satz(kosten.GrenzeErreicht("Kostengrenze je Tag erreicht (5.01 von 5.00 USD)"), 0) == \
        "Ich habe gar nicht erst angefangen, weil die Kostengrenze je Tag erreicht ist: 5.01 von 5.00 Dollar."


# -- Abo-Weg (nachgebauter Claude Code wie in test_vorwaermen.py) ----------------------------------------------------------
from test_vorwaermen import ERSATZ  # noqa: E402

LANGSAM = r'''
import json, os, sys, time, urllib.request
args = sys.argv[1:]
modus = open(sys.argv[0] + ".modus").read()
mcp = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]["dirigent"]
def tool(name, **a):
    r = urllib.request.Request(mcp["url"], data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": a}}).encode(), headers={**mcp["headers"], "Content-Type": "application/json"}, method="POST")
    return json.load(urllib.request.urlopen(r, timeout=60))["result"]
sys.stdin.read()
print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "mcp__dirigent__left_click"}]}}), flush=True)
if modus == "tot_waehrend_karte":
    import threading
    threading.Thread(target=lambda: tool("left_click", coordinate=[10, 10]), daemon=True).start()
    time.sleep(0.6)
    sys.exit(2)
if modus == "trödelt":
    time.sleep(3)
else:
    tool("left_click", coordinate=[10, 10])
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Fertig."}), flush=True)
'''


class LangsameFreigabe(at.Freigabe):
    """Eine Karte, die der Nutzer bedenkt; sie hört wie die echte auf den Stopp."""
    def __init__(self, antwort, dauer, stopp=None):
        super().__init__(antwort)
        self.dauer, self.stopp, self.offen = dauer, stopp, False
    def frage(self, *a):
        self.offen = True
        try:
            ende = time.monotonic() + self.dauer
            while time.monotonic() < ende:
                if self.stopp is not None and self.stopp.is_set():
                    return False
                time.sleep(0.03)
            return super().frage(*a)
        finally:
            self.offen = False


@pytest.fixture
def abo_ersatz(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    gebaut = []

    def bau(skript_text, modus="ok", k=K, werkzeuge=None):
        skript = tmp_path / "claude_ersatz.py"
        skript.write_text(skript_text)
        (tmp_path / "claude_ersatz.py.modus").write_text(modus)
        w = werkzeuge or bau_werkzeuge()
        p = Protokoll(tmp_path / "p.jsonl")
        h = abo.AboHirn(w, k, p, tmp_path, claude=[sys.executable, str(skript)])
        gebaut.append(h)
        return h, w, p
    yield bau
    for h in gebaut:
        h.ende()


def test_abo_zu_viele_aktionen_ist_grenze_mit_grund(abo_ersatz):
    k = konfig.Konfig({**K.werte, "gehirn": {**K["gehirn"], "max_runden": 2}}, K.regeln)  # Dienst: höchstens 4 Aktionen
    h, w, p = abo_ersatz(ERSATZ, "viele8", k=k)
    e = h.auftrag("viel")
    assert e.art == "grenze" and e.text.startswith("Ich habe nach 4 Aktionen aufgehört") and "Maus" not in e.text
    assert next(z for z in p.zeilen if z["ereignis"] == "ende")["grund"] == e.text


def test_abo_karte_zaehlt_nicht_zur_zeitgrenze(abo_ersatz, monkeypatch):
    monkeypatch.setattr(abo, "ZEITGRENZE_S", 1)
    w = bau_werkzeuge(LangsameFreigabe(True, 1.6))
    w.haende.unter[w.abbild.zum_schirm(10, 10)] = Lage("chrome.exe", "Gmail", "Senden", "button")
    h, _, _ = abo_ersatz(LANGSAM, "ok", werkzeuge=w)
    e = h.auftrag("schick")
    assert e.art == "fertig" and w.fremdzeit() >= 1.5


def test_abo_zeitgrenze_wird_gesagt(abo_ersatz, monkeypatch):
    monkeypatch.setattr(abo, "ZEITGRENZE_S", 1)
    h, _, p = abo_ersatz(LANGSAM, "trödelt")
    e = h.auftrag("x")
    assert e.art == "grenze" and e.text.startswith("Ich habe nach 1 Sekunden aufgehört, weil ein Auftrag auf dem Abo")


def test_abo_stirbt_waehrend_der_karte_dann_geht_die_karte_zu(abo_ersatz):
    w = bau_werkzeuge()
    w.freigabe = LangsameFreigabe(True, 20, stopp=w.stopp)
    w.haende.unter[w.abbild.zum_schirm(10, 10)] = Lage("chrome.exe", "Gmail", "Senden", "button")
    h, _, p = abo_ersatz(LANGSAM, "tot_waehrend_karte", werkzeuge=w)
    t = time.monotonic()
    e = h.auftrag("schick")
    assert e.art == "fehler" and time.monotonic() - t < 8
    assert w.stopp.is_set() and not w.freigabe.offen and h.dienst.aktiv == 0  # keine Karte hängt nach
    assert any(z["ereignis"] == "abo_nachlauf" for z in p.zeilen)
    assert w.haende.taten() == []  # die Karte gab nie frei


def test_abo_haengender_dienst_wird_ersetzt(abo_ersatz, monkeypatch):
    monkeypatch.setattr(abo, "DIENST_WARTE_S", 0.3)
    h, _, p = abo_ersatz(ERSATZ, "ok")
    alt = h.dienst
    alt._sperre.acquire()  # ein Aufruf des letzten Auftrags hängt noch
    try:
        e = h.auftrag("klick")
    finally:
        alt._sperre.release()
    assert e.art == "fertig" and h.dienst is not alt and any(z["ereignis"] == "dienst_neu" for z in p.zeilen)


def test_abo_programmfehler_wird_gesagt(abo_ersatz):
    h, w, p = abo_ersatz(ERSATZ, "ok")
    w._fenster_text = lambda: (_ for _ in ()).throw(RuntimeError("kaputt"))
    e = h.auftrag("x")
    assert e.art == "fehler" and "Programmfehler" in e.text and any(z["ereignis"] == "programmfehler" for z in p.zeilen)


def test_dienst_neuer_auftrag_wartet_nie_ewig():
    from dirigent.mcp_dienst import McpDienst
    d = McpDienst(bau_werkzeuge(), Protokoll(None))
    d._sperre.acquire()
    t = time.monotonic()
    assert d.neuer_auftrag(warte_s=0.2) is False and time.monotonic() - t < 1
    d._sperre.release()
    assert d.neuer_auftrag(warte_s=0.2) is True


@pytest.mark.parametrize("sekunden, lang", [(10, False), (18, False), (25, True), (44, True)])
def test_lange_diktieren_geht_aber_ohne_die_rechte_der_taste(sekunden, lang):
    o, gesehen = ohr_mit([(0.05, True)] * (sekunden * 16000 // 480) + [(0.05, False)] * 2)
    with pytest.raises(SystemExit):
        o._schleife()
    assert gesehen == [(pytest.approx(sekunden, abs=0.2), True)] and bool(o.lange) is lang


def test_ein_langer_satz_kann_nie_eine_karte_freigeben():
    import inspect
    from dirigent.__main__ import Dirigent
    assert "in self.ohr.lange" in inspect.getsource(Dirigent.los)
    d = dirigent()
    d.freigabe, gelegt = N(offen=True), []
    d.freigabe_post = N(put=gelegt.append)
    d._satz("Morph, abschicken", False)  # so kommt er aus los()
    assert gelegt and gelegt[0][1] is False
