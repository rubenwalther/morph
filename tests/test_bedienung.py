"""Bedienung mit der Maus (bedienung.py): Ein Ja kommt nur von der Hand des Nutzers, die Bühne bleibt immer durchklickbar, und kein Klick, der einem Fenster gilt, geht verloren.
Windows ist nachgebaut (maus_attrappe.py), der Fang, Hand.klick und die Freigabe sind die echten."""
import ctypes
import json
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

import attrappen as at
import maus_attrappe as m
from dirigent import bedienung as b
from dirigent import buehne, konfig, leitung, texte
from dirigent.bedienung import Bedienung, Fang, Flaeche
from dirigent.freigabe import Freigabe
from dirigent.protokoll import Protokoll

WEB = konfig.WURZEL / "dirigent" / "web"
JA, NEIN = Flaeche({"was": "ja", "karte": 1}, (500, 500, 600, 540)), Flaeche({"was": "nein", "karte": 1}, (610, 500, 700, 540))
MAIL, CHAT = 11, 22  # Fenster unter der Bühne


def warte(was, s=3.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        if w := was():
            return w
        time.sleep(0.005)
    return was()


class Pc:
    """Eine Bühne über zwei Fenstern, dazu der echte Fang."""

    def __init__(self, *flaechen, immer=False, **user):
        self.u = m.User32(m.Fenster(1, (0, 0, 3440, 1440), stil=m.DURCH), m.Fenster(MAIL, (0, 0, 1000, 1440), **user), m.Fenster(CHAT, (1000, 0, 3440, 1440)))
        self.u.vorn, self.w, self.gemeldet = CHAT, m.windows(self.u), []
        self.fang = Fang(lambda wie, f: self.gemeldet.append((wie, f and f.tue["was"])), self.w, verdeckt=lambda x, y: b.liegt_darueber(self.w, 1, x, y))
        self.flaechen, self.immer, self.hand = flaechen, immer, self.w.Hand("rctrl", "pause", sprechtaste=lambda: False)

    def seite(self): self.fang.setze(self.flaechen, self.immer)

    def geh(self, x, y):
        """Die Hand des Nutzers fährt hin, die Bühne sieht alle paar Hundertstel nach."""
        x0, y0 = self.u.ort
        for i in range(1, 7):
            self.u.maus(m.BEWEGT, x0 + (x - x0) * i // 6, y0 + (y - y0) * i // 6)
            self.seite()
            self.fang.blick(self.u.ort)
            time.sleep(0.004)
        if self.fang._lauf:
            warte(lambda: self.u.faenge)

    def klick(self, x, y, x2=None, y2=None):
        self.geh(x, y)
        self.u.maus(m.RUNTER, x, y)
        if x2 is not None:
            self.geh(x2, y2)
        self.u.maus(m.HOCH, *self.u.ort)

    def klicks(self, hwnd): return [k[0] for k in self.u._f(hwnd).klicks]


# -- Wer klickt? -----------------------------------------------------------------------------------------------------------------------------------
def test_die_hand_des_nutzers_trifft_den_knopf_und_das_fenster_darunter_merkt_nichts():
    pc = Pc(JA, NEIN)
    pc.klick(550, 520)
    assert pc.gemeldet == [("unten", "ja"), ("klick", "ja")]
    assert not pc.klicks(MAIL) and pc.u.vorn == CHAT  # das Programm davor behält den Fokus


@pytest.mark.parametrize("art", ["left_click", "double_click", "triple_click"])
def test_morphs_eigener_klick_auf_senden_ist_nie_ein_ja(art):
    """Der Code von Hand.klick, wie er am PC läuft: Windows kennzeichnet ihn, er geht durch die Karte hindurch, als stünde sie nicht da."""
    pc = Pc(JA, NEIN, immer=True)
    pc.geh(560, 700)  # die Karte wartet, der Fang hört schon mit
    assert pc.u.faenge
    pc.hand.klick(550, 520, art)
    pc.hand.klick(650, 520, art)  # auch ein Nein gibt er sich nicht selbst
    assert pc.gemeldet == [] and pc.klicks(MAIL).count(m.RUNTER) == 2 * {"left_click": 1, "double_click": 2, "triple_click": 3}[art]


def test_auch_ziehen_und_ein_anderes_programm_loesen_nichts_aus():
    pc = Pc(JA, NEIN, immer=True)
    pc.geh(560, 700)
    pc.hand.ziehe(550, 520, 560, 525)
    for flaggen in (1, 2, 3):  # eingespielt; von einem Programm mit weniger Rechten
        pc.u.maus(m.RUNTER, 550, 520, flaggen)
        pc.u.maus(m.HOCH, 550, 520, flaggen)
    assert pc.gemeldet == []


def test_stellte_ihm_jemand_die_maus_auf_senden_ist_sein_klick_kein_ja():
    """Morph bewegt die Maus auf den Knopf, und im selben Augenblick drückt der Nutzer, was er anderswo drücken wollte. Einen Moment später gilt sein Klick wieder."""
    pc = Pc(JA, NEIN, immer=True)
    pc.geh(300, 900)
    pc.hand.bewege(550, 520)
    pc.u.maus(m.RUNTER, 550, 520)
    pc.u.maus(m.HOCH, 550, 520)
    assert pc.gemeldet == [("unten", "ja"), ("los", "ja")] and not pc.klicks(MAIL)
    pc.fang.FREMD_S = pc.fang.DOPPEL_S = 0.05
    time.sleep(0.1)
    pc.klick(552, 521)
    assert pc.gemeldet[-1] == ("klick", "ja")


def test_ein_eingespieltes_loslassen_beendet_seinen_klick_nicht():
    pc = Pc(NEIN)
    pc.geh(650, 520)
    pc.u.maus(m.RUNTER, 650, 520)
    pc.u.maus(m.HOCH, 650, 520, 1)
    assert pc.gemeldet == [("unten", "nein")]
    pc.u.maus(m.HOCH, 650, 520)
    assert pc.gemeldet[-1] == ("klick", "nein")


# -- Was durchgeht -------------------------------------------------------------------------------------------------------------------------------------
def test_neben_dem_knopf_geht_alles_durch():
    pc = Pc(JA, NEIN)
    for x, y in ((604, 520), (550, 541), (499, 520), (1500, 700)):  # genau zwischen den Knöpfen, knapp darunter, knapp daneben, weit weg
        pc.klick(x, y)
    assert pc.gemeldet == [] and pc.klicks(MAIL) == [m.RUNTER, m.HOCH] * 3 and pc.klicks(CHAT) == [m.RUNTER, m.HOCH] and pc.u.vorn == CHAT


def test_weit_weg_hoert_er_gar_nicht_erst_mit():
    pc = Pc(JA)
    pc.geh(2000, 300)
    assert not pc.u.gesetzt  # ein Fang in Python bremst sonst die Maus im ganzen System
    pc.geh(590, 600)
    assert warte(lambda: pc.u.faenge)
    pc.geh(2000, 300)
    assert warte(lambda: not pc.u.faenge)  # und geht mit ihr wieder


def test_was_neben_dem_knopf_begann_endet_auch_dort():
    """Er zieht ein Fenster oder markiert Text und lässt über einem Knopf los: Das Fenster braucht dieses Loslassen."""
    pc = Pc(JA)
    pc.klick(450, 600, 550, 520)
    assert pc.gemeldet == [] and pc.klicks(MAIL) == [m.RUNTER, m.HOCH]


def test_weggezogen_heisst_doch_nicht():
    pc = Pc(JA)
    pc.klick(550, 520, 800, 900)
    assert pc.gemeldet == [("unten", "ja"), ("los", "ja")] and not pc.klicks(MAIL)  # auch kein halber Klick im Fenster darunter


def test_schnell_gezogen_haengt_die_figur_nie_an_der_maus_fest():
    """Die Seite kommt nicht nach und meldet einen Augenblick lang keinen Knopf: Das Loslassen gehört trotzdem noch Morph, sonst bekäme es das Fenster darunter."""
    pc = Pc(Flaeche({"was": "figur"}, (500, 500, 568, 568), rund=True))
    pc.geh(534, 534)
    pc.u.maus(m.RUNTER, 534, 534)
    pc.flaechen = ()
    pc.geh(1500, 900)
    pc.u.maus(m.HOCH, 1500, 900)
    assert pc.gemeldet == [("unten", "figur"), ("los", "figur")] and not pc.klicks(CHAT)
    pc.flaechen = (Flaeche({"was": "figur"}, (500, 500, 568, 568), rund=True),)
    time.sleep(pc.fang.DOPPEL_S)
    pc.geh(534, 534)
    pc.u.maus(m.RUNTER, 534, 534)
    pc.fang._um = -1e9  # und meldet sie sich gar nicht mehr, lässt er los
    pc.fang.blick((534, 534))
    assert pc.gemeldet[2:] == [("unten", "figur"), ("los", "figur")]


def test_ein_knopf_der_eben_erst_aufging_nimmt_noch_keinen_klick():
    """Er zielt auf sein Fenster, und genau dort geht die Karte auf."""
    pc = Pc(Flaeche(JA.tue, JA.kasten, ab=time.monotonic() + 0.4), immer=True)
    pc.klick(550, 520)
    assert pc.gemeldet == [] and pc.klicks(MAIL) == [m.RUNTER, m.HOCH]
    time.sleep(0.45)
    pc.klick(551, 520)
    assert pc.gemeldet[-1] == ("klick", "ja")


def test_der_zweite_klick_eines_doppelklicks_trifft_weder_den_naechsten_knopf_noch_das_fenster():
    pc = Pc(JA)
    pc.klick(550, 520)
    pc.flaechen = (Flaeche({"was": "nein", "karte": 2}, JA.kasten),)  # nach dem Ja steht dort "Abbrechen"
    pc.klick(552, 520)
    pc.flaechen = ()  # oder gar nichts mehr
    pc.seite()
    pc.u.maus(m.RUNTER, 552, 520)
    pc.u.maus(m.HOCH, 552, 520)
    assert [g for g in pc.gemeldet if g[1]] == [("unten", "ja"), ("klick", "ja")] and not pc.klicks(MAIL)


def test_ohne_mauszeiger_auf_dem_bildschirm_gilt_kein_knopf():
    """In einem Spiel steht die Maus unsichtbar in der Mitte, vielleicht genau auf der Figur."""
    pc = Pc(JA)
    pc.u.ort = (550, 520)
    pc.seite()
    pc.u.zeigt = 0
    assert not b.zeiger_zu_sehen(pc.u)
    pc.fang.blick((550, 520), b.zeiger_zu_sehen(pc.u))
    assert not pc.u.gesetzt
    pc.u.zeigt = 2  # unter Finger oder Stift
    assert not b.zeiger_zu_sehen(pc.u)
    pc.u.zeigt = 1
    assert b.zeiger_zu_sehen(pc.u) and not b.zeiger_zu_sehen(N())  # sagt Windows nichts: im Zweifel nicht


@pytest.mark.parametrize("ebene", [False, True])
def test_liegt_ein_menue_ueber_dem_knopf_meint_er_das_menue(ebene):
    """Rechtsklick, und das Menü geht genau dort auf, wo darunter das Kreuz des Zettels steht. Oder das Startmenü, das Windows nicht einmal in dieselbe Reihe stellt."""
    pc = Pc(JA)
    pc.u.fenster.insert(0, m.Fenster(33, (480, 400, 640, 700), ebene=ebene))
    pc.klick(550, 520)
    assert pc.gemeldet == [] and pc.klicks(33) == [m.RUNTER, m.HOCH]
    del pc.u.fenster[0]
    pc.klick(552, 521)
    assert pc.gemeldet[-1] == ("klick", "ja")


# -- Nie gefangen ----------------------------------------------------------------------------------------------------------------------------------------
def test_haengt_die_seite_geht_jeder_klick_wieder_durch(monkeypatch):
    monkeypatch.setattr(Fang, "GILT_S", 0.15)
    pc = Pc(JA, immer=True)
    pc.geh(550, 520)
    time.sleep(0.2)  # die Seite meldet sich nicht mehr, die Bühne sieht weiter nach der Maus
    pc.u.maus(m.RUNTER, 550, 520)
    pc.u.maus(m.HOCH, 550, 520)
    assert pc.gemeldet == [] and pc.klicks(MAIL) == [m.RUNTER, m.HOCH]


def test_eine_alte_meldung_gilt_nicht_auch_wenn_der_fang_noch_haengt():
    """Zwischen zwei Blicken seiner Uhr hört er noch mit: Auch dann nimmt er keinen Klick mehr."""
    uhr = [100.0]
    f = Fang(lambda *a: None, uhr=lambda: uhr[0])
    f.setze([Flaeche({"was": "nein"}, JA.kasten)], True)
    assert f.ereignis(m.RUNTER, 550, 520, True) and f.ereignis(m.HOCH, 550, 520, True)
    uhr[0] += Fang.GILT_S + 0.01
    assert not f.ereignis(m.RUNTER, 550, 520, True) and not f.ereignis(m.HOCH, 550, 520, True)


def test_haengt_die_ganze_buehne_geht_der_fang_von_selbst_weg(monkeypatch):
    monkeypatch.setattr(Fang, "GILT_S", 0.15)
    pc = Pc(JA, immer=True)
    pc.geh(550, 520)
    assert pc.u.faenge  # ab hier rührt sich nichts mehr: kein blick, kein setze
    assert warte(lambda: not pc.u.faenge, 1.5) is True
    assert not pc.u.hinausgeworfen  # er ging, bevor Windows ihn hinauswerfen musste


def test_antwortet_der_fang_nicht_steht_die_maus_hoechstens_kurz(monkeypatch):
    """Selbst wenn Python hängt: Windows wartet kurz, lässt den Klick durch und wirft den Fang hinaus."""
    monkeypatch.setattr(m.User32, "ZEIT_S", 0.05)
    pc = Pc(JA, immer=True)
    pc.geh(300, 700)
    monkeypatch.setattr(pc.fang, "ereignis", lambda *a: time.sleep(1) or True)
    t = time.monotonic()
    for _ in range(4):
        pc.u.maus(m.RUNTER, 550, 520)
    assert len(pc.klicks(MAIL)) == 4 and pc.u.hinausgeworfen == 1 and time.monotonic() - t < 0.6


@pytest.mark.parametrize("wie", ["abgelehnt", "mehr Rechte"])
def test_sieht_er_die_maus_nicht_sagt_er_es_und_laesst_alles_durch(wie):
    """Ein Schutzprogramm lässt keinen Fang zu, oder darunter liegt ein Fenster mit Administratorrechten: Dann verschwinden die Knöpfe, statt so zu tun, als ginge es."""
    pc = Pc(JA, hoeher=wie == "mehr Rechte")
    pc.u.erlaubt = wie != "abgelehnt"
    for i in range(12):
        pc.geh(520 + 5 * i, 520)
    assert warte(lambda: ("blind", None) in pc.gemeldet) and pc.gemeldet.count(("blind", None)) == 1
    pc.u.maus(m.RUNTER, 550, 520)
    assert pc.klicks(MAIL) == [m.RUNTER]
    pc.u.erlaubt, pc.u.fenster[1].hoeher, pc.fang._wieder_ab = True, False, 0
    pc.geh(540, 530)
    pc.geh(550, 520)
    assert ("sieht", None) in pc.gemeldet  # und kommen wieder


def test_ein_zitternder_fang_geht_nicht_zweimal():
    """Hin und her am Rand der Nähe: Es hört immer höchstens einer mit, und am Ende keiner."""
    pc = Pc(JA)
    for _ in range(6):
        pc.geh(550, 720)
        pc.geh(550, 660)
    pc.klick(550, 520)
    assert pc.gemeldet == [("unten", "ja"), ("klick", "ja")]
    pc.geh(3000, 1400)
    assert warte(lambda: not pc.u.faenge)


def meldung(*f, dpr=1.0, immer=False):
    return json.dumps({"f": [{"tue": {"was": "ja", "karte": 1}, "k": k, "in": 0} for k in f], "dpr": dpr, "immer": immer})


@pytest.mark.parametrize("text", [
    meldung([0, 0, 1720, 1440]), meldung([0, 0, 300, 40]), meldung([0, 0, 100, 101]),  # grösser als ein Knopf
    meldung(*[[300 * i, 0, 300 * i + 250, 90] for i in range(4)]), meldung(*[[30 * i, 0, 30 * i + 20, 20] for i in range(40)]),  # zusammen zu gross, zu viele
    meldung([0, 0, 100, 40], dpr=0), meldung([0, 0, 100, 40], dpr=1000), meldung([10, 0, 10, 40]), meldung([100, 0, 10, 40]), meldung([None, 0, 10, 40]), meldung([0, 0, float("nan"), 40]),
    '{"f": [{"tue": {"was": "alles"}, "k": [0, 0, 10, 10]}], "dpr": 1}', '{"f": [{"tue": 3, "k": [0, 0, 10, 10]}], "dpr": 1}', '{"f": 3, "dpr": 1}', '{"dpr": 1}', "[]", "kaputt", ""])
def test_was_kein_knopf_ist_faengt_nichts(text):
    """Auch eine Seite, die Unsinn meldet, kann den Bildschirm nie zudecken."""
    assert b.lies_flaechen(text, 0, 0, 0.0) == ([], False)


@pytest.mark.parametrize("dpr", [1, 1.25, 1.5, 1.75, 2, 2.5])
@pytest.mark.parametrize("links, oben", [(0, 0), (-1680, 0), (3440, -200)])
def test_auf_jedem_bildschirm_und_bei_jeder_skalierung_am_richtigen_ort(dpr, links, oben):
    (f,), immer = b.lies_flaechen(meldung([100, 40, 200, 76], dpr=dpr, immer=True), links, oben, 5.0)
    assert f.kasten == (links + round(100 * dpr), oben + round(40 * dpr), links + round(200 * dpr), oben + round(76 * dpr)) and immer and f.ab == 5.0
    assert f.trifft(links + round(150 * dpr), oben + round(58 * dpr)) and not f.trifft(links + round(200 * dpr), oben + round(58 * dpr)) and not f.trifft(links + round(150 * dpr), oben + round(39 * dpr))


def test_ein_runder_knopf_ist_rund():
    f = Flaeche({"was": "blase"}, (100, 100, 124, 124), rund=True)
    assert f.trifft(112, 112) and f.trifft(112, 101) and not f.trifft(101, 101) and not f.trifft(122, 122)


def test_die_buehne_bleibt_durchklickbar_auch_wenn_ihr_windows_die_eigenschaft_nimmt():
    u = m.User32(m.Fenster(1, (0, 0, 100, 100), stil=m.DURCH), m.Fenster(MAIL, (0, 0, 100, 100)))
    assert b.halte_durchklickbar(u, 1) == ""
    for stil in (0x80000, 0x20, 0x08):
        u.fenster[0].stil = stil
        u.maus(m.RUNTER, 5, 5)
        assert not u.fenster[1].klicks  # so wäre der PC nicht mehr zu bedienen
        assert b.halte_durchklickbar(u, 1) == "wieder"
        u.maus(m.RUNTER, 5, 5)
        assert u.fenster[1].klicks.pop() and u.fenster[0].stil & stil == stil
    u.fenster[0].stil, u.SetWindowLongPtrW = 0x08, lambda *a: 0
    assert b.halte_durchklickbar(u, 1) == "nein"
    u.fenster[0].stil = 0  # noch kein Fenster
    assert b.halte_durchklickbar(u, 1) == ""


def test_es_gibt_keinen_weg_mehr_die_ganze_buehne_die_maus_fangen_zu_lassen():
    quelle = Path(buehne.__file__).read_text(encoding="utf-8")
    assert "_maus_fangen" not in quelle and quelle.count("WA_TransparentForMouseEvents") == 1 and "WindowTransparentForInput" in quelle
    assert quelle.index("durchlaessig()\n        stand[\"ort\"] = ort") > 0  # bei jedem Blick auf die Maus nachgesehen


def test_die_seite_selbst_nimmt_keinen_klick_an():
    """Sonst könnte ein Programm über die Bedienungshilfen von Windows einen Knopf in der Seite drücken, ganz ohne Maus."""
    js = "".join((WEB / n).read_text(encoding="utf-8") for n in ("buehne.js", "tafel.js", "modell.js", "bedienung.js", "figuren.js", "marken.js", "zeiger.js"))
    assert not re.search(r"""addEventListener\(['"](?:click|mouse|pointer|key|touch)|\.onclick|\.onmouse|\.onpointer""", js)
    seite = buehne.seite()
    assert "<button" not in seite and "role=\"button\"" not in seite and "/*BEDIENUNG" not in seite and "FLAECHEN:" in seite


def test_die_probe_fuer_pruef_dich():
    """Morph klickt selbst auf einen Knopf auf Probe: Der Fang sieht es, das Fenster bekommt den Klick, und er gilt nicht."""
    pc = Pc()
    pc.u.ort = (550, 520)
    probe = b.Fangprobe(pc.w, 550, 520)
    assert warte(lambda: pc.u.faenge)
    pc.hand.klick(550, 520, "left_click")
    s = probe.stand()
    assert s["hoert"] and s["sah"] >= 3 and s["gemeldet"] == [] and pc.klicks(MAIL) == [m.RUNTER, m.HOCH]
    probe.fang.halt()
    assert warte(lambda: not pc.u.faenge)
    pc.u.erlaubt = False
    probe = b.Fangprobe(pc.w, 550, 520)
    assert warte(lambda: not probe.stand()["hoert"])


# -- Die Seite: wo gerade Knöpfe stehen (bedienung.js) ----------------------------------------------------------------------------------------------------------------
SEITE = """
let jetzt = 0, uhren = [], nr = 0; const post = [], performance = { now: () => jetzt }, console = { log: t => post.push(t) };
const setTimeout = (f, ms) => { uhren.push({ um: jetzt + ms, f, nr: ++nr }); return nr; }, clearTimeout = n => { uhren = uhren.filter(u => u.nr !== n); };
const laufe = ms => { const bis = jetzt + ms; for (;;) { const u = uhren.filter(u => u.um <= bis).sort((a, b) => a.um - b.um)[0]; if (!u) break; jetzt = u.um; uhren = uhren.filter(x => x !== u); u.f(); } jetzt = bis; };
const alle = []; let sammelFlaechen = () => [], sammelKlick = () => {}, sammelMelden = () => {};  // web/sammelkarte/bruecke.js: keine Sammelkarte da
let reflexGriff = () => null, reflexFinger = () => {}, reflexMaus = () => {}, reflexWeicht = () => {}, stelle = () => {};  // web/reflexe.js: kein Reflex (test_lernkarte_seite.py)
class El {
  constructor(id = '') { this.id = id; this.dataset = {}; this.kinder = []; this.textContent = ''; this.ort = [0, 0, 0, 0]; this.k = new Set(); this.parentNode = null; alle.push(this); this.style = { setProperty() {} };
    this.classList = { add: k => this.k.add(k), remove: k => this.k.delete(k), contains: k => this.k.has(k), toggle: (k, an) => { an = an ?? !this.k.has(k); if (an) this.k.add(k); else this.k.delete(k); return an; } }; }
  set className(v) { this.k = new Set(v.split(' ').filter(Boolean)); }
  append(...e) { for (const x of e) { x.parentNode = this; this.kinder.push(x); } } replaceChildren(...e) { for (const x of this.kinder) x.parentNode = null; this.kinder = []; this.append(...e); } before(e) { e.parentNode = this.parentNode; }
  setAttribute() {} contains(e) { for (; e; e = e.parentNode) if (e === this) return true; return false; } closest(q) { for (let e = this; e; e = e.parentNode) if (e.k.has(q.slice(1))) return e; return null; }
  getBoundingClientRect() { const [l, o, r, u] = this.ort; return { left: l, top: o, right: r, bottom: u, width: r - l, height: u - o }; } get offsetWidth() { return 170; } get offsetHeight() { return 66; } get children() { return this.kinder; }
  querySelector(q) { return alle.find(e => this.contains(e) && e !== this && e.k.has(q.slice(1))) || null; }
}
const body = new El('body'), figur = new El('figur'), blase = new El('blase'), karte = new El('karte'), chipsBox = new El('chips'), uhrBox = new El('uhr'), flaeche = new El('flaeche'), lauf = new El('lauf'), dinge = { kl: new El('kl'), stand: new El('stand'), anlauf: new El('anlauf'), aufnahme: new El('aufnahme'), arbeit: new El('arbeit'), kh: new El('kh') };
karte.append(lauf); lauf.append(dinge.kl); karte.append(dinge.kh); for (const e of [figur, blase, karte, chipsBox, uhrBox]) body.append(e);
const zettelkarte = new El('zettelkarte'); zettelkarte.dataset.name = 'einkauf'; let zettelDa = false;
const document = { body, createElement: () => new El(), querySelectorAll: q => q === '[data-tue]' ? alle.filter(e => e.dataset.tue && body.contains(e)) : q.startsWith('#zettel') ? (zettelDa ? [zettelkarte] : []) : q.startsWith('.unten') ? alle.filter(e => e.k.has('unten')) : alle.filter(e => e.dataset.tue && body.contains(e) && (e.k.has('knopf') || e.id === 'kreuz')) };
const sichtbar1 = e => { for (; e; e = e.parentNode) if (OHNEMAUS.includes('visibility') && body.k.has('ohnemaus') && (['knoepfe', 'tropfen'].some(k => e.k.has(k)) || e.id === 'kreuz')) return 'hidden'; else if (e.k.has('tropfen') && e.style.visibility !== 'visible' || ['platte', 'kreuz', 'karte'].includes(e.id) && !e.k.has('da')) return 'hidden'; return 'visible'; }, getComputedStyle = e => ({ visibility: sichtbar1(e) });
globalThis.APP = { symbol: () => new El() }; const NS = '', el = (art, werte, eltern) => { const e = new El(werte.id || ''); eltern.append(e); return e; }, betont = (box, text) => { box.textContent = text || ''; };
const lage = new Map([[karte, { x: 330, y: 250, zx: 330, zy: 250, b: 400, h: 330 }]]), $ = id => dinge[id], innerWidth = 1600, innerHeight = 900, devicePixelRatio = 1.5, marken = new Map(), gezeichnete = () => zeichnungen, woanders = () => false, legeAlle = () => {}, klemme = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b));
// eine Tafel mit einer Zeichnung darauf; bewegt wird sie wie in tafel.js
let brett = null, eilig = 0, lassLos = () => {}, tafelBewegt = () => {}, bewegtTafel = () => {}; const holeTeilung = () => {}, teilungVon = () => null, vollende = async () => {};  // ohne Einteilung: Sie wird als Ganzes grösser (mit: test_einteilung_seite.py)
const zeichnungen = [], ruhig = false, genommen = [], fertig = [], requestAnimationFrame = f => setTimeout(() => f(jetzt), 16), LAGE0 = [1, 0, 0], danach3 = (u, v) => [u[0] * v[0], u[0] * v[1] + u[1], u[0] * v[2] + u[2]];
const bretter = () => brett ? [{ k: brett, l: +brett.dataset.l, o: +brett.dataset.o, r: +brett.dataset.r, u: +brett.dataset.u }] : [], aufBrett = () => zeichnungen, setzeLage = (e, T) => { e.lage = T; }, setzeBrett = (k, l, o, r, u) => { k.ort = [l, o, r, u]; }, nachVorn = () => {}, schichte = () => {}, angelangt = k => { fertig.push(k); }, reihe = f => f(), nimm = n => { genommen.push(...n); brett = null; };
const stelleAuf = (l, o, r, u) => { brett = new El('brett'); Object.assign(brett.dataset, { l, o, r, u }); brett.ort = [l, o, r, u]; const kopf = new El(), e = new El(); kopf.dataset.nr = 'f1'; kopf.k.add('kopf'); e.dataset.nr = 'f2'; zeichnungen.push(kopf, e); for (const x of [kopf, e]) x.brett = brett; };
let maus = { x: -999, y: -999 }, sanft = { x: 800, y: 400 }, ziel = { x: 800, y: 400 }, zustand = 'idle', griff = null, zieht = null, schlaeft = false, abseits = false, ruht = '', immerKlein = false, regung = () => {}, haeltIhn = () => false, liestEr = () => false, weggezogen = () => {}, pilleWeg = () => {}, pilleDa = () => null, heimweg = 0, seinPlatz = null, platzAuf = null, stamm = false, roh = null, amKreuz = () => false, laeuft = false, mass = 1, umgeben = false, hindernisse = () => [], klein = () => {}, legeDaneben = () => {}; const KLEIN = .62, blob = new El('blob'), zettelPlatz = () => {}, heim = () => {};
const ueberdeckt = (l, o, b, h, hin) => hin.reduce((s, r) => s + Math.max(0, Math.min(l + b, r.right) - Math.max(l, r.left)) * Math.max(0, Math.min(o + h, r.bottom) - Math.max(o, r.top)), 0);
let fliege = (x, y) => { sanft = { x, y }; ziel = { x, y }; setze(); }, setze = () => {};
const schirm = { links: 0, oben: 0, breite: 2400, hoehe: 1350 }, schirmName = () => '0,0', seite = (x, y) => [x / devicePixelRatio, y / devicePixelRatio];  // die Bühne zieht hier nie um (test_ziehen_seite.py)
const kuppe = new El('kuppe'), inBewegung = () => false, kantenMaus = () => {}, laesstNach = () => {}, hervor = () => {}, fort = () => abseits, randMass = () => 56; let steckt = null, guckt = null, kuppeDa = false, vorrang = () => false, kanteNeu = () => {}, kanteLos = () => {};  // er steht frei da (in der Kante: test_kuppe_seite.py)
let flug = null, anDerMaus = () => false, passeGroesse = () => {}; const unten = () => innerHeight;  // Morph steht da (Aurora: test_aurora_seite.py)
const tu = { maus: d => { maus = { x: d.x, y: d.y }; }, zustand: d => { zustand = d.zustand; }, karte: () => karte.k.add('da'), karte_weg: () => karte.k.delete('da'), schlaf: d => { schlaeft = d.an; } };
for (const n of ['stand', 'persistent', 'umkreisen', 'foto', 'umzug', 'schirm', 'chips', 'aufnahme', 'arbeit', 'unterricht']) tu[n] = () => {};
%s
const knopf = was => alle.find(e => e.dataset.tue && JSON.parse(e.dataset.tue).was === was && body.contains(e)), offen = () => figur.k.has('bedient');
knopf('figur').ort = [766, 370, 834, 438]; alle.find(e => e.k.has('schreibfeld')).ort = [600, 300, 960, 328];
const letzte = () => { const t = post.filter(p => p.startsWith('FLAECHEN:')).at(-1); return t ? JSON.parse(t.slice(9)) : null; }, was = () => (letzte()?.f || []).map(f => f.tue.was), geh = (x, y) => tu.maus({ x, y }), auf = w => { const k = letzte().f.find(f => f.tue.was === w).k; geh((k[0] + k[2]) / 2, (k[1] + k[3]) / 2); };
const aus = {};
"""


def seite(programm: str) -> dict:
    ohnemaus = re.search(r"^\.ohnemaus [^{]*(\{[^}]*\})", (WEB / "bedienung.css").read_text(encoding="utf-8"), re.M)[1]  # wie bedienung.css die Knöpfe versteckt, solange der Fang blind ist
    js = (SEITE.replace("OHNEMAUS", json.dumps(ohnemaus)) % (WEB / "bedienung.js").read_text(encoding="utf-8").replace("%", "%%")) .replace("%%", "%") + programm + "\nprocess.stdout.write(JSON.stringify(aus));"
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


ohne_node = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


@ohne_node
def test_die_seite_meldet_knoepfe_nur_in_der_naehe_und_immer_wieder():
    a = seite("""
    geh(100, 100); laufe(3000); aus.fern = post.length;
    geh(800, 640); aus.nah = was(); const n = post.length; laufe(1500); aus.puls = post.length - n;
    geh(100, 100); aus.weg = was(); const v = post.length; laufe(3000); aus.danach = post.length - v;""")
    assert a["fern"] == 0  # solange die Maus woanders ist, kostet es nichts
    assert a["nah"] == ["figur"] and a["puls"] >= 4  # öfter als Fang.GILT_S
    assert a["weg"] == [] and a["danach"] == 0
    neu = int(re.search(r"NEU_MS = (\d+)", (WEB / "bedienung.js").read_text(encoding="utf-8"))[1])
    assert 3 * neu < 1000 * Fang.GILT_S  # zwei Meldungen dürfen verloren gehen


@ohne_node
def test_an_der_figur_geht_die_bedienung_auf_und_wieder_zu():
    a = seite("""
    const worte = { halt: 'Anhalten', einstellungen: 'Einstellungen', tippen: 'Eintippen' }, satz = () => { const e = alle.find(e => e.k.has('satz')); return e.k.has('da') ? e.textContent : ''; };
    tu.lauscht({ wie: 'name', satz: 'Hört auf «Morph»', worte: { ...worte, klick: 'Klick: Mikrofon aus' } });
    geh(800, 404); laufe(60); geh(1200, 404); laufe(500); aus.vorbei = offen();
    geh(800, 404); laufe(200); aus.da = [offen(), satz(), was()]; auf('einstellungen'); aus.einst = satz(); auf('mikro'); aus.mikro = satz(); tu.lauscht({ wie: 'aus', satz: 'Nur mit Taste', worte: { klick: 'Klick: wieder zuhören' } }); aus.mikro_aus = satz();
    tu.lauscht({ wie: 'name', satz: '', worte }); tu.zustand({ zustand: 'thinking' }); laufe(300); aus.arbeitet = was(); auf('halt'); aus.halt = satz(); tu.zustand({ zustand: 'idle' }); laufe(300); aus.ruht = was();
    fliege(300, 300); aus.bleibt = sanft; geh(1200, 700); laufe(200); aus.kurz = offen(); laufe(300); aus.zu = offen(); aus.danach = sanft;
    zustand = 'thinking'; griff = {}; geh(sanft.x, sanft.y); laufe(500); aus.zeichnet = offen();""")
    assert a["vorbei"] is False  # nur vorbeigefahren
    assert a["da"] == [True, "", ["einstellungen", "tippen", "mikro", "figur"]] and a["arbeitet"] == ["halt", "tippen", "mikro", "figur"] and a["ruht"] == a["da"][2]  # die Figur liegt unter allen Knöpfen
    assert (a["einst"], a["halt"], a["mikro"], a["mikro_aus"]) == ("Einstellungen", "Anhalten", "Hört auf «Morph». Klick: Mikrofon aus", "Nur mit Taste. Klick: wieder zuhören")
    assert a["bleibt"] == {"x": 800, "y": 400} and a["kurz"] and not a["zu"] and a["danach"] == {"x": 300, "y": 300}  # sie fliegt nicht unter der Maus weg, holt es aber nach
    assert a["zeichnet"] is False


@ohne_node
def test_ein_ja_zaehlt_erst_wenn_der_knopf_still_dasteht():
    a = seite("""
    const rest = () => letzte().f.find(f => f.tue.was === 'ja')?.in; geh(100, 100);
    tu.karte({ karte: 7, knoepfe: { ja: 'Senden', nein: 'Nein' } }); knopf('ja').ort = [500, 500, 600, 536]; knopf('nein').ort = [610, 500, 700, 536];
    laufe(300); aus.immer = letzte().immer; aus.tue = letzte().f.map(f => f.tue); aus.anfang = rest(); laufe(300); aus.spaeter = rest(); knopf('ja').ort = [520, 500, 620, 536]; laufe(300); aus.verschoben = rest(); laufe(900); aus.reif = rest();
    tu.karte({ karte: 8, knoepfe: { nein: 'Abbrechen' }, sekunden: 3 }); knopf('nein').ort = [500, 500, 600, 536]; laufe(300); aus.neu = letzte().f.map(f => f.tue); tu.karte_weg({}); aus.weg = was();""")
    assert a["immer"] and a["tue"] == [{"was": "ja", "karte": 7}, {"was": "nein", "karte": 7}]
    assert a["anfang"] == 600 and a["spaeter"] == 300 and a["verschoben"] == 600 and a["reif"] == 0  # auch wenn die Karte noch fliegt oder umzieht
    assert a["neu"] == [{"was": "nein", "karte": 8}] and a["weg"] == []


@ohne_node
@pytest.mark.parametrize("sperre, auf", [("schlaeft = true", "schlaeft = false"), ("zieht = [1, 1]", "zieht = null"), ("flaeche.k.add('an')", "flaeche.k.delete('an')"), ("body.k.add('foto')", "body.k.delete('foto')")])
def test_im_spiel_beim_umzug_beim_umkreisen_und_auf_einem_foto_gibt_es_keine_knoepfe(sperre, auf):
    a = seite(f"""
    tu.karte({{ karte: 1, knoepfe: {{ ja: 'Ja' }} }}); knopf('ja').ort = [500, 500, 600, 536]; geh(800, 404); laufe(400); aus.vorher = was(); {sperre}; laufe(300); aus.gesperrt = was(); {auf}; geh(801, 404); laufe(400); aus.wieder = was();""")
    assert "ja" in a["vorher"] and a["gesperrt"] == [] and "ja" in a["wieder"]


@ohne_node
def test_nach_blind_kommen_die_knoepfe_der_karte_wieder():
    """Der Fang sah kurz nichts (die Maus fuhr über den Taskmanager, oder Windows warf ihn hinaus). Meldete die Seite die versteckten Knöpfe nicht mehr, hörte er nie wieder hin, und
    sie blieben weg, auch auf der nächsten Karte. Versteckt nehmen sie nie einen Klick an: Auch der allererste, den er wieder sieht, gilt noch nicht."""
    a = seite("""
    const rest = () => letzte().f.map(f => f.in), dazu = () => { knopf('ja').ort = [300, 700, 400, 736]; knopf('nein').ort = [410, 700, 500, 736]; };
    tu.karte({ karte: 7, knoepfe: { ja: 'Senden', nein: 'Nein' } }); dazu(); geh(350, 600); laufe(900); aus.vorher = [was(), rest()];
    tu.finger({ wie: 'blind', tue: {} }); aus.gleich = rest(); laufe(5000); aus.blind = [was(), letzte().immer, rest()];
    tu.karte({ karte: 8, knoepfe: { ja: 'Senden', nein: 'Nein' } }); dazu(); laufe(3000); aus.naechste = [was(), rest()];
    tu.finger({ wie: 'sieht', tue: {} }); aus.sieht = rest(); laufe(900); aus.danach = rest();""")
    assert a["vorher"] == [["ja", "nein"], [0, 0]]
    assert a["blind"][:2] == [["ja", "nein"], True] and a["naechste"][0] == ["ja", "nein"]
    assert min(a["gleich"] + a["blind"][2] + a["naechste"][1]) > 1000 * Fang.GILT_S  # länger, als eine Meldung gilt: Ein unsichtbarer Knopf wird nie reif
    assert a["sieht"] == [600, 250] and a["danach"] == [0, 0]  # und sichtbar beginnt seine Zeit von vorn


@ohne_node
def test_das_eingabefeld_liegt_nie_auf_der_wartenden_karte():
    """Er will den Entwurf ändern und klickt «Eintippen»: Das Feld lag genau über dessen erster Zeile."""
    a = seite("""
    const platte = alle.find(e => e.id === 'platte'), ort = () => [parseInt(platte.style.left), parseInt(platte.style.top)], auf1 = () => tu.eingabe({ an: true }); body.append(platte); knopf('tippen_ab').ort = [970, 300, 1000, 330];
    lage.set(karte, { x: 860, y: 250, zx: 860, zy: 250, b: 400, h: 330 }); aus.karte = [860, 250, 1260, 580];
    tu.tippen(); aus.frei = ort(); const t = post.at(-1); auf1(); tu.karte({ karte: 1, knoepfe: { ja: 'Senden' } }); aus.karte_kommt = ort();
    tu.eingabe({ an: false }); tu.karte_weg({}); tu.tippen(); aus.wieder = ort(); tu.karte({ karte: 2, knoepfe: { ja: 'Senden' } }); tu.tippen(); aus.karte_da = ort(); aus.zeile = t;""")
    l, o, r_, u = a["karte"]
    frei = lambda p: p[0] >= r_ or p[0] + 170 <= l or p[1] >= u or p[1] + 66 <= o  # noqa: E731 (so gross ist die nachgebaute Zeile)
    assert a["frei"] == a["wieder"] == [800 + 70, 400 + 6 - 33] and not frei(a["frei"])  # neben der Figur, wie immer
    assert a["karte_kommt"] == a["karte_da"] and frei(a["karte_da"])  # auf die andere Seite
    assert a["zeile"].startswith(b.EINTIPPEN)  # gesagt statt geklickt: Die Bühne erfährt, wo das Feld hingehört
    (f,), _ = b.lies_flaechen(a["zeile"][len(b.EINTIPPEN):], 100, 50, 0.0)
    assert f.tue == {"was": "tippen", "kasten": [100 + 900, 50 + 450, 100 + 1440, 50 + 492]}


@ohne_node
def test_wegziehen_und_anklicken():
    a = seite("""
    const finger = wie => tu.finger({ wie, tue: { was: 'figur' } }), gemerkt = () => post.filter(p => p.startsWith('PLATZ:'));
    geh(810, 404); finger('unten'); geh(812, 405); finger('klick'); aus.geklickt = [offen(), sanft.x, seinPlatz]; geh(1300, 800); laufe(600);
    geh(800, 404); finger('unten'); geh(700, 504); geh(400, 604); aus.mit = [sanft, was()]; finger('los'); aus.platz = seinPlatz; aus.zeile = gemerkt(); geh(900, 200); aus.los = sanft;""")
    assert a["geklickt"] == [True, 800, None]  # ein Zittern ist kein Ziehen
    assert a["mit"][0] == {"x": 400, "y": 600} and a["mit"][1] == ["figur"] and a["platz"] == [0.25, pytest.approx(600 / 900)] and a["los"] == {"x": 400, "y": 600}
    assert len(a["zeile"]) == 1 and b.lies_platz(a["zeile"][0][len(b.PLATZ):]) == [0.25, 0.6667]  # das Hauptprogramm merkt es sich


@ohne_node
def test_das_kreuz_am_zettel_verdeckt_nie_das_x_des_fensters_darunter():
    a = seite("""
    zettelDa = true; body.append(zettelkarte); zettelkarte.ort = [1334, 16, 1584, 160]; geh(1500, 60); laufe(60); const k = alle.find(e => e.id === 'kreuz'); aus.gleich = k.k.has('da'); laufe(100); aus.da = k.k.has('da'); aus.links = parseInt(k.style.left); aus.tue = JSON.parse(k.dataset.tue);
    geh(900, 700); aus.weg = k.k.has('da');""")
    assert not a["gleich"] and a["da"] and a["tue"] == {"was": "zettel", "name": "einkauf"} and not a["weg"]
    assert a["links"] < 1600 - 170  # dort liegen Minimieren, Maximieren, Schliessen


# -- Auf der Karte: für genau diese, wie mit der Sprechtaste --------------------------------------------------------------------------------------------------------
class Mund(at.Mund):
    def __init__(self): super().__init__(); self.spricht, self.toent = threading.Event(), threading.Event()


def freigabe(leicht=True):
    """Die echte Freigabe an der echten Sendeseite der Bühne. auf(): eine Karte, gibt das Ergebnis und ihre Nummer."""
    q, buehne_ = queue.Queue(), buehne.Buehne(False, None)
    buehne_.post, echt = [], buehne_._nummeriere
    buehne_._nummeriere = lambda k: buehne_.post.append(echt(k)) or buehne_.post[-1]
    f = Freigabe(buehne_, Mund(), q, lambda: False, threading.Event(), 5, 0.3, Protokoll(None))
    d = N(buehne=buehne_, freigabe_post=q, protokoll=Protokoll(None), stopptaste=f.stopp.set)
    aus = []

    def auf(aktion="Mail abschicken", art="frage", **mehr):
        aus.clear()
        vorher = len(buehne_.post)
        t = threading.Thread(target=lambda: aus.append(getattr(f, art)(aktion, "Gmail", "Hallo", leicht=leicht, **mehr)), daemon=True)
        t.start()
        return warte(lambda: len(buehne_.post) > vorher and buehne_.post[-1]), lambda: (t.join(6), aus[0])[1]
    return N(f=f, d=d, buehne=buehne_, auf=auf, b=Bedienung(d), stopp=f.stopp)


def klick(was, karte): return {"art": "klick", "was": was, "karte": karte}


@pytest.mark.parametrize("leicht", [True, False])
def test_ein_klick_auf_senden_gilt_wie_die_sprechtaste(leicht):
    x = freigabe(leicht)
    karte, ende = x.auf()
    assert karte["knoepfe"] == {"ja": "Ja", "nein": "Nein"}
    x.b.nimm(klick("ja", karte["karte"]))
    assert ende() is True


def test_ein_klick_auf_nein_verwirft_und_ist_kein_wunsch():
    x = freigabe()
    karte, ende = x.auf()
    x.b.nimm(klick("nein", karte["karte"]))
    assert ende() is False and x.f.grund == "nein" and x.f.wunsch == ""


def test_im_countdown_gibt_es_nur_abbrechen():
    x = freigabe()
    karte, ende = x.auf(art="countdown", sekunden=2)
    assert karte["knoepfe"] == {"nein": "Abbrechen"} and karte["sekunden"] == 2
    x.b.nimm(klick("nein", karte["karte"]))
    assert ende() is False


def test_ein_klick_von_vorhin_gibt_nie_die_naechste_karte_frei():
    """Sie ging in dem Augenblick zu, in dem er klickte, und schon steht die nächste da."""
    x = freigabe()
    erste, ende = x.auf()
    x.b.nimm(klick("nein", erste["karte"]))
    assert ende() is False
    x.b.nimm(klick("ja", erste["karte"]))  # keine Karte da
    zweite, ende = x.auf("Datei löschen")
    assert zweite["karte"] != erste["karte"]
    for nr in (erste["karte"], None, 0, zweite["karte"] + 1):
        x.b.nimm(klick("ja", nr))
    assert x.f.saetze.empty()
    x.b.nimm(klick("nein", zweite["karte"]))
    assert ende() is False


def test_auch_im_ungluecklichsten_augenblick_nicht():
    """Der Klick ist geprüft und liegt schon in der Post, da endet die erste Karte: Die zweite räumt die Post, bevor sie ihre Nummer hat."""
    x = freigabe()
    erste, ende = x.auf()
    x.stopp.set()  # die Karte geht zu, ohne die Post zu lesen
    assert ende() is False
    x.buehne._karte_offen = erste["karte"]  # als wäre ihr Ende noch nicht angekommen
    x.b.nimm(klick("ja", erste["karte"]))
    assert not x.f.saetze.empty()
    x.stopp.clear()
    zweite, ende = x.auf("Datei löschen")
    time.sleep(0.2)
    assert x.f.offen  # sie wartet noch
    x.b.nimm(klick("nein", zweite["karte"]))
    assert ende() is False


def test_nach_dem_ja_bricht_der_naechste_klick_ab():
    x = freigabe(leicht=False)
    x.f.bedenkzeit_s = 3
    karte, ende = x.auf()
    x.b.nimm(klick("ja", karte["karte"]))
    neu = warte(lambda: x.buehne.post[-1]["karte"] != karte["karte"] and x.buehne.post[-1])
    assert neu["knoepfe"] == {"nein": "Abbrechen"}
    x.b.nimm(klick("nein", neu["karte"]))
    assert ende() is False


def test_auf_dem_knopf_steht_was_er_tut():
    fuer = lambda aktion, **mehr: b.knoepfe({"aktion": texte.kartensatz(aktion), **mehr}).get("ja")  # noqa: E731
    assert b.knoepfe({"aktion": "Soll ich das abschicken?"})["ja"] == "Senden" and b.knoepfe({"aktion": "Soll ich das löschen?"})["ja"] == "Löschen"
    assert b.knoepfe({"aktion": "Soll ich auf «Senden» klicken?"})["ja"] == "Ja" and fuer("Etwas ganz anderes") == "Ja"
    texte.setze("en")
    assert b.knoepfe({"aktion": "Shall I send this?"}) == {"ja": "Send", "nein": "No"} and b.knoepfe({"aktion": "x", "hinweis": texte.T("karte.hoert_zu")}) == {"nein": "Cancel"}


def test_was_die_buehne_ueber_die_leitung_schickt():
    assert b.lies_zeile('{"art": "klick", "was": "ja", "karte": 3, "text": "böse"}') == {"art": "klick", "was": "ja", "karte": 3}
    assert b.lies_zeile('{"art": "klick", "was": "tafel", "nrn": ["f1", 2, "f3"]}') == {"art": "klick", "was": "tafel", "nrn": ["f1", "f3"]}
    assert b.lies_zeile('{"art": "getippt", "text": " Öffne Paint "}') == {"art": "getippt", "text": "Öffne Paint", "eingespielt": False}
    assert all(b.lies_zeile(z) is None for z in ('{"art": "klick", "was": "x"}', '{"art": "klick"}', '{"art": "getippt", "text": " "}', '{"art": "eingabe"}', '{"art": "umkreis"}', "[]", "kaputt"))


def test_ein_klick_kommt_ueber_den_echten_leser_an_und_nur_von_der_jetzigen_buehne():
    x, da = buehne.Buehne(False, None), []
    x.bei_klick, x._schluss = da.append, True
    alte, x.prozess = N(stdout=['{"art": "klick", "was": "halt"}\n']), N(stdout=['{"art": "klick", "was": "blase"}\n', "Unsinn\n"])
    x._leser(alte)
    x._leser(x.prozess)
    assert da == [{"art": "klick", "was": "blase"}]


# -- Was ein Klick sonst bewirkt --------------------------------------------------------------------------------------------------------------------------------------
class Dirigent:
    """Das Hauptprogramm, soweit es die Bedienung anfasst."""

    def __init__(self):
        self.tat, self.buehne, self.mund, self.protokoll = [], at.Buehne(), Mund(), Protokoll(None)
        self.ohr = N(zuhoeren=threading.Event(), taub=lambda: False)
        self.figur, self.freigabe = N(schlaeft=False), N(tastenname="die rechte Umschalttaste")
        self.figur.schlafen = lambda an: (setattr(self.figur, "schlaeft", an), self.tat.append(("schläft", an)))
        self.blase, self.antwort = (lambda t, rot=False: self.tat.append(("blase", t))), (lambda t: self.tat.append(("antwort", t)))
        self.zettel = N(weg=lambda n: self.tat.append(("zettel", n)))
        self.werkzeuge = N(erklaert=False, zeichnungen=[(0, 9, {"nr": "f1", "lektion": True}), (0, 9, {"nr": "f2"})], _nimm=lambda l: self.tat.append(("nimm", [f["nr"] for f in l])),
                           marken=N(nimm=lambda ids: self.tat.append(("marken", list(ids)))), fuehrung=N(an=False, marke="m2", hoert=lambda *a: self.tat.append(("führung", *a))))
        self.arbeitet, self._satz_sperre = False, threading.Lock()
        self.immer, self.weckname, self.beschaeftigt = lambda: False, lambda: "Morph", lambda: self.arbeitet
        for name in ("stopptaste", "verstummen", "_aufnahme_ende"):
            setattr(self, name, lambda n=name: self.tat.append(n))
        self.satz, self.stoppuhr = lambda text, taste: self.tat.append(("satz", text, taste)), lambda an: self.tat.append(("stoppuhr", an))

    def nach(self, **k):
        self.tat.clear()
        x = Bedienung(self)
        x.nimm({"art": "klick", **k})
        warte(lambda: self.tat and x._post.empty(), 1.0)
        time.sleep(0.01)
        return self.tat


def test_jeder_knopf_tut_was_er_heisst():
    d = Dirigent()
    assert d.nach(was="halt") == ["stopptaste"] and d.nach(was="stoppuhr") == [("stoppuhr", False)] and d.nach(was="fertig") == ["_aufnahme_ende"]
    assert d.nach(was="zettel", name="einkauf")[0] == ("zettel", "einkauf") and "zurück" in d.tat[1][1]  # nichts geht verloren, und er sagt, wie man ihn wieder holt
    assert d.nach(was="blase") == [("blase", "")]
    d.mund.spricht.set()
    assert d.nach(was="blase") == ["verstummen", ("blase", "")]
    assert d.nach(was="marke", id="m1") == [("marken", ["m1"])]
    d.werkzeuge.fuehrung.an = True
    assert d.nach(was="marke", id="m2") == [("führung", "Schluss", True), ("marken", ["m2"])]
    assert d.nach(was="gibt es nicht") == []


def test_die_tafel_schliessen_beendet_auch_ihre_erklaerung():
    d = Dirigent()
    assert d.nach(was="tafel", nrn=["f2"]) == [("nimm", ["f2"])] and d.buehne.post[-1] == {"art": "wischen", "nrn": ["f2"]}
    d.werkzeuge.erklaert = True
    assert d.nach(was="tafel", nrn=["f2"]) == [("nimm", ["f2"])]
    assert d.nach(was="tafel", nrn=["f1", "f2"]) == ["verstummen", ("nimm", ["f1", "f2"])]


def test_mikrofon_an_und_aus_und_man_sieht_was_wirklich_ist():
    d = Dirigent()
    x = Bedienung(d)
    stand = lambda: (x.pruefe(), d.buehne.post[-1]["wie"], d.buehne.post[-1]["satz"])[1:]  # noqa: E731
    d.ohr.zuhoeren.set()
    assert stand() == ("name", "Hört auf «Morph»")
    n = len(d.buehne.post)
    x.pruefe()
    assert len(d.buehne.post) == n  # nur Änderungen
    d.nach(was="mikro")
    assert not d.ohr.zuhoeren.is_set() and d.tat[0] == ("schläft", True) and "rechte Umschalttaste" in d.tat[1][1]
    assert stand() == ("aus", "Hört nur mit der Sprechtaste")
    d.nach(was="mikro")
    assert d.ohr.zuhoeren.is_set() and d.tat[0] == ("schläft", False) and "Morph" in d.tat[1][1]
    d.immer = lambda: True
    assert stand()[0] == "immer"
    d.ohr.taub = lambda: True  # das Headset schläft: Er hört nichts, was immer eingestellt ist
    assert stand()[0] == "taub"
    d.ohr = None
    assert stand()[0] == "weg" and d.nach(was="mikro")[0][0] == "blase"


def test_nur_auf_die_taste_bleibt_nur_auf_die_taste(tmp_path, monkeypatch):
    """Ein Klick auf das Mikrofon schaltet aus, der nächste wieder ein, und nie hört er dabei mehr, als eingestellt ist. Figur und Fenster sagen dasselbe."""
    import test_zuhoeren as tz
    from dirigent import einstellungen
    from dirigent.fuerapp import FuerApp
    d = tz.dirigent(tmp_path, "morph", monkeypatch)
    gesagt, d.freigabe.tastenname = [], "die Taste"
    d.blase = lambda t, rot=False: gesagt.append(t)
    app = FuerApp(d, lambda *a: None)

    def stand():
        d.bedienung.pruefe()
        k = [p for p in d.buehne.post if p["art"] == "lauscht"][-1]
        assert k["wie"] == app.mikrofon()
        return k["wie"], k["stumm"], d.ohr.zuhoeren.is_set()
    for wahl, offen in (("taste", False), ("name", True), ("immer", True)):
        einstellungen.setze(d, einstellungen.HOERT, wahl)
        assert stand() == (wahl, False, offen)
        d.bedienung._mikro({})
        assert stand() == ("aus", True, False) and gesagt[-1] == "Ich höre nicht mehr mit, nur noch, wenn Sie die Taste halten."
        d.bedienung._mikro({})
        assert stand() == (wahl, False, offen)
        app.mikrofon_auf("aus")  # im Fenster aus, an der Figur wieder ein
        assert stand() == ("aus", True, False)
        d.bedienung._mikro({})
        assert stand() == (wahl, False, offen)
    einstellungen.setze(d, einstellungen.HOERT, "taste")
    d.bedienung._mikro({}), d.bedienung._mikro({})
    assert gesagt[-1] == "Ich höre wieder, sobald Sie die Taste halten."


def test_mit_der_maus_ausgeschaltet_bleibt_es_aus_auch_wenn_er_tippt(tmp_path):
    """Der Weg eines getippten Satzes durch das echte Hauptprogramm. Nach "Schlaf" weckt er ihn wie bisher, nach dem Klick auf das Mikrofon nicht."""
    import test_zuhoeren as tz
    d = tz.dirigent(tmp_path, "morph")
    d.freigabe.tastenname, d.blase = "die Taste", lambda t, rot=False: None
    d.ohr.zuhoeren.set()
    d.bedienung._mikro({})
    d._satz("Öffne mir den Kalender und zeig mir morgen", True)
    assert d.auftraege and not d.ohr.zuhoeren.is_set() and d.figur.schlaeft
    d.fest(tz.weiche.verstehe("Wach auf", tz.KENNT))
    assert not d.figur.schlaeft and d.ohr.zuhoeren.is_set()
    d.bedienung.pruefe()  # die Tastenschleife, alle 20 ms
    d.fest(tz.weiche.verstehe("Schlaf", tz.KENNT))
    d._satz("Öffne mir den Kalender und zeig mir morgen", True)
    assert d.ohr.zuhoeren.is_set() and not d.figur.schlaeft


class Feld:
    """QLineEdit, soweit es das Eingabefeld braucht."""

    def __init__(self):
        self.inhalt, self.sichtbar, self.enter = "", False, None
        self.returnPressed = N(connect=lambda f: setattr(self, "enter", f))

    def __getattr__(self, name):
        if name.startswith("set") or name == "activateWindow":
            return lambda *a: None
        raise AttributeError(name)

    def winId(self): return 44
    def text(self): return self.inhalt
    def clear(self): self.inhalt = ""
    def show(self): self.sichtbar = True
    def hide(self): self.sichtbar = False
    def keyPressEvent(self, e): self.inhalt += e.text
    def focusInEvent(self, e): pass
    def focusOutEvent(self, e): pass


@pytest.fixture
def feld(monkeypatch):
    spaeter, post = [], []
    qt = N(QtCore=N(Qt=N(FramelessWindowHint=0, WindowStaysOnTopHint=0, Tool=0, NoDropShadowWindowHint=0, Key_Escape=27, PopupFocusReason=4), QTimer=N(singleShot=lambda ms, f: spaeter.append(f))), QtWidgets=N(QLineEdit=Feld))
    for name, modul in (("PySide6", qt), ("PySide6.QtCore", qt.QtCore), ("PySide6.QtWidgets", qt.QtWidgets)):
        monkeypatch.setitem(sys.modules, name, modul)
    u = m.User32(m.Fenster(44, (0, 0, 0, 0)), m.Fenster(MAIL, (0, 0, 999, 999)), m.Fenster(CHAT, (0, 0, 999, 999)))
    w = m.windows(u)
    u.vorn, u.GetCurrentInputMessageSource, w.nach_vorn = MAIL, lambda ref: 0, lambda h: setattr(u, "vorn", h) or True
    f = b.baue_eingabe(w, lambda art, **k: post.append((art, *k.values())))
    return N(f=f, u=u, w=w, post=post, spaeter=lambda: [g() for g in [*spaeter] if not spaeter.remove(g)], auf=lambda: f.auf([10, 10, 300, 40], "dunkel", "Was soll ich tun?"), taste=lambda t, key=0: f.keyPressEvent(N(text=t, key=lambda: key)))


def test_eintippen_nimmt_den_fokus_und_gibt_ihn_zurueck_bevor_der_satz_gilt(feld):
    feld.auf()
    assert feld.f.sichtbar and feld.u.vorn == 44 and feld.post == [("eingabe", True)]
    feld.taste("Öffne Paint")
    feld.u.tasten = {13}  # Enter ist noch unten: Das Programm davor bekäme sonst die gehaltene Taste und schickte vielleicht seinen Entwurf ab
    feld.f.enter()
    feld.f.enter()  # und wiederholt sich
    feld.spaeter()
    assert feld.u.vorn == 44 and len(feld.post) == 1
    feld.u.tasten = set()
    feld.spaeter()
    assert feld.u.vorn == MAIL and not feld.f.sichtbar and feld.post[1:] == [("eingabe", False), ("getippt", "Öffne Paint", False)]
    feld.auf()
    assert feld.f.text() == "" and feld.u.vorn == 44


def test_escape_leeres_enter_und_alt_f4_schliessen_ohne_satz(feld):
    for wie in (lambda: (feld.taste("doch nicht"), feld.taste("", 27)), feld.f.enter, lambda: feld.f.closeEvent(N(ignore=lambda: None))):
        feld.post.clear()
        feld.auf()
        wie()
        assert feld.post == [("eingabe", True), ("eingabe", False)] and feld.u.vorn == MAIL and not feld.f.sichtbar


WEG, MENUE = N(reason=lambda: 3), N(reason=lambda: 4)  # Qt.ActiveWindowFocusReason, Qt.PopupFocusReason


def test_klickt_er_woanders_hin_bleibt_er_dort(feld):
    feld.auf()
    feld.u.vorn = CHAT
    feld.f.focusOutEvent(WEG)
    assert feld.u.vorn == CHAT and not feld.f.sichtbar  # leer: weg damit
    feld.auf()
    feld.taste("Halber Satz")
    feld.u.vorn = MAIL
    feld.f.focusOutEvent(WEG)
    assert feld.f.sichtbar and feld.f.text() == "Halber Satz" and feld.post[-1] == ("eingabe", False)  # mit Text bleibt es stehen, und Morph darf weiterarbeiten
    feld.f.focusInEvent(None)
    assert feld.post[-1] == ("eingabe", True)


@pytest.mark.parametrize("text", ["", "Halber Satz"])
def test_rechtsklick_ins_feld_laesst_es_offen(feld, text):
    """Rechtsklick, Einfügen: Geht das Menü auf, schickt Qt dem Feld focusOut mit PopupFocusReason (QApplicationPrivate::openPopup). Leer ging es damit zu."""
    feld.auf()
    feld.taste(text)
    feld.f.focusOutEvent(MENUE)
    assert feld.f.sichtbar and feld.f.offen and feld.post == [("eingabe", True)]  # auch Morph wartet weiter


def verwehre(feld, wie):
    """Vorn steht der Taskmanager: windows.nach_vorn gibt False, oder es tippt als letztes Mittel Alt, und SendInput weigert sich (_sende wirft OSError)."""
    def nach_vorn(h):
        if wie == "Fehler":
            raise OSError("Windows hat die Eingabe nicht angenommen (läuft das Fenster als Administrator?)")
        return False
    feld.w.nach_vorn = nach_vorn


@pytest.mark.parametrize("wie", ["False", "Fehler"])
def test_bekommt_das_feld_die_tastatur_nicht_geht_es_zu_und_er_sagt_es(feld, wie):
    """Sonst ginge jeder Buchstabe samt Enter ins Programm davor, oder das Feld bliebe über allem stehen, ohne auf Escape zu hören."""
    gibt = feld.w.nach_vorn
    verwehre(feld, wie)
    feld.auf()
    assert not feld.f.sichtbar and not feld.f.offen and feld.post == [("eingabe", False, True)] and feld.u.vorn == MAIL
    d = Dirigent()
    x = Bedienung(d)
    x.nimm(b.lies_zeile('{"art": "eingabe", "offen": false, "verwehrt": true}'))
    assert [z[0] for z in d.tat] == ["blase"] and "Administratorrechten" in d.tat[0][1] and not x.tippt()
    feld.w.nach_vorn = gibt  # ein anderes Fenster ist vorn: wie immer
    feld.auf()
    assert feld.f.sichtbar and feld.post[1:] == [("eingabe", True)]


def test_ein_halber_satz_geht_dabei_nicht_verloren(feld):
    """Er arbeitete woanders weiter und klickt nochmals auf Eintippen, während der Taskmanager vorn ist."""
    feld.auf()
    feld.taste("Halber Satz")
    feld.u.vorn = CHAT
    feld.f.focusOutEvent(WEG)
    verwehre(feld, "False")
    feld.auf()
    assert feld.f.sichtbar and feld.f.offen and feld.f.text() == "Halber Satz" and feld.post[-1] == ("eingabe", False, True)


@pytest.mark.parametrize("wie", ["False", "Fehler"])
def test_gibt_windows_den_fokus_nicht_zurueck_gilt_der_satz_trotzdem(feld, wie):
    feld.auf()
    feld.taste("Öffne Paint")
    verwehre(feld, wie)
    feld.f.enter()
    assert not feld.f.sichtbar and feld.post[1:] == [("eingabe", False), ("getippt", "Öffne Paint", False)]


def test_eingespielte_tasten_fallen_auf(feld):
    feld.auf()
    nachricht = feld.w.MSG(message=0x0100)
    assert feld.f.nativeEvent(b"", ctypes.addressof(nachricht)) == (False, 0) and not feld.f.fremd
    feld.u.GetCurrentInputMessageSource = lambda ref: setattr(ref._obj, "von", 2) or 1
    feld.f.nativeEvent(b"", ctypes.addressof(nachricht))
    feld.taste("Ja")
    feld.f.enter()
    assert feld.post[-1] == ("getippt", "Ja", True)
    feld.auf()
    assert not feld.f.fremd


def test_ein_getippter_satz_gilt_wie_mit_der_taste():
    d = Dirigent()
    x = Bedienung(d)
    x.nimm({"art": "getippt", "text": "Öffne Paint", "eingespielt": False})
    assert warte(lambda: d.tat) == [("satz", "Öffne Paint", True)]
    d.tat.clear()
    x.nimm({"art": "getippt", "text": "Öffne Word", "eingespielt": True})  # eine Tastatur-Hilfe, und Morph tut gerade nichts
    assert warte(lambda: d.tat) == [("satz", "Öffne Word", True)]
    d.tat.clear()
    d.arbeitet = True  # jetzt könnte er es selbst hineingetippt haben
    x.nimm({"art": "getippt", "text": "Ja, abschicken", "eingespielt": True})
    assert warte(lambda: d.tat)[0][0] == "blase"


def test_solange_er_schreibt_fasst_morph_nichts_an(monkeypatch):
    d = Dirigent()
    x = Bedienung(d)
    assert not x.tippt()
    x.nimm({"art": "eingabe", "offen": True})
    assert x.tippt()
    x.nimm({"art": "eingabe", "offen": False})
    assert not x.tippt()
    x.nimm({"art": "eingabe", "offen": True})
    x.buehne_neu()  # die Bühne starb mit dem offenen Feld
    assert not x.tippt()
    x.nimm({"art": "eingabe", "offen": True})
    monkeypatch.setattr(Bedienung, "TIPPT_HOECHSTENS_S", 0.0)
    assert not x.tippt()  # nie für immer
    haupt = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "lambda: self.unterbrach() or self.bedienung.tippt()" in haupt


def test_einstellungen_oeffnet_die_app(monkeypatch, capsys):
    d = Dirigent()
    monkeypatch.setenv("DIRIGENT_APP_PID", "77")
    monkeypatch.setenv(leitung.KENNT, "1")
    d.nach(was="einstellungen")
    assert leitung.alles_draussen() and "[app] einstellungen" in capsys.readouterr().out  # die App öffnet ihr Fenster dort (test_app_strecke.py)
    monkeypatch.delenv(leitung.KENNT)  # gleich nach "Neue Fassung holen": In der Taskleiste läuft noch die alte App, sie kennt den Ruf nicht und färbte ihr Symbol rot
    assert "noch die alte Fassung" in d.nach(was="einstellungen")[0][1] and "[app]" not in capsys.readouterr().out
    monkeypatch.delenv("DIRIGENT_APP_PID")
    assert "nur, wenn ich über die App" in d.nach(was="einstellungen")[0][1]


def test_ein_fehler_hinter_einem_knopf_haelt_den_naechsten_nicht_auf():
    d = Dirigent()
    x = Bedienung(d)
    d.zettel.weg = lambda n: 1 / 0
    x.nimm({"art": "klick", "was": "zettel", "name": "x"})
    x.nimm({"art": "klick", "was": "stoppuhr"})
    assert warte(lambda: d.tat) == [("stoppuhr", False)]


# -- Die Tafel an der Maus ---------------------------------------------------------------------------------------------------------------------------------------------
GELEGT = "const gelegt = () => post.filter(p => p.startsWith('TAFEL:')).map(p => JSON.parse(p.slice(6))), finger = wie => tu.finger({ wie, tue: { was: 'zieh' } });"


@ohne_node
def test_auf_der_tafel_gilt_nur_das_stueck_um_die_maus():
    a = seite(GELEGT + """
    stelleAuf(200, 100, 1200, 800); geh(700, 450); aus.gleich = letzte().f.at(-1); laufe(600); aus.mitte = letzte().f.at(-1); geh(1195, 795); laufe(300); aus.ecke = letzte().f.at(-1); geh(210, 300); laufe(300); aus.rand = letzte().f.at(-1);
    geh(1206, 450); laufe(300); aus.daneben = was(); karte.k.add('da'); karte.ort = [600, 400, 800, 500]; geh(700, 450); laufe(300); aus.unter_der_karte = was().includes('zieh');""")
    for name in ("mitte", "ecke", "rand"):
        k = a[name]["k"]
        assert a[name]["tue"] == {"was": "zieh"} and k[2] - k[0] <= b.HOECHSTENS[0] and k[3] - k[1] <= b.HOECHSTENS[1] and a[name]["in"] == 0, name
    assert a["gleich"]["in"] > 100  # wer nur darüberfährt und klickt, meint sie noch nicht
    assert a["mitte"]["k"] == [590, 408, 810, 492] and a["ecke"]["k"] == [1170, 770, 1210, 810] and a["rand"]["k"][0] == 200
    assert "zieh" not in a["daneben"] and a["unter_der_karte"] is False
    assert b.lies_flaechen(json.dumps({"f": [a["mitte"], a["ecke"]], "dpr": 1.0}), 0, 0, 0.0)[0]  # die Bühne nimmt es an


@ohne_node
def test_ziehen_verschiebt_sie_und_an_der_ecke_wird_sie_groesser():
    a = seite(GELEGT + """
    stelleAuf(200, 100, 1200, 800); geh(700, 450); laufe(600); finger('unten'); geh(702, 451); laufe(60); finger('klick'); aus.geklickt = [gelegt(), brett.ort];
    geh(700, 450); laufe(600); finger('unten'); aus.eilig = eilig; geh(760, 430); laufe(40); aus.unterwegs = brett.ort; geh(800, 400); laufe(900); aus.da = [brett.ort, zeichnungen[1].lage]; finger('los'); aus.gelegt = gelegt(); aus.danach = eilig; aus.dataset = { ...brett.dataset };
    geh(1298, 748); laufe(600); finger('unten'); geh(1398, 818); laufe(900); aus.gross = [brett.ort, zeichnungen[1].lage]; finger('klick'); aus.fertig = fertig.length;
    geh(700, 300); laufe(600); finger('unten'); geh(-3000, -3000); laufe(900); finger('los'); aus.rand = gelegt().at(-1).k;""")
    assert a["geklickt"] == [[], [200, 100, 1200, 800]]  # ein Klick ist kein Ziehen
    assert a["eilig"] == 1 and a["danach"] == 0  # was gerade entsteht, steht sofort fertig da
    assert 200 < a["unterwegs"][0] < 260  # sie gleitet hinterher, statt zu springen
    assert a["da"] == [[pytest.approx(v, abs=0.5) for v in (300, 50, 1300, 750)], [1, pytest.approx(100, abs=0.5), pytest.approx(-50, abs=0.5)]]
    assert a["gelegt"] == [{"nr": "f1", "k": [300, 50, 1300, 750], "dpr": 1.5}] and [float(a["dataset"][k]) for k in "loru"] == [300, 50, 1300, 750]
    (l, o, r_, u), lage = a["gross"]
    assert (l, o) == (300, 50) and (r_ - l) / (u - o) == pytest.approx(1000 / 700, abs=0.01) and r_ - l == pytest.approx(1100, abs=8)  # die Ecke gegenüber bleibt, die Form auch
    assert lage[0] == pytest.approx((r_ - l) / 1000, abs=0.01) and a["fertig"] == 2  # der Inhalt wächst mit, danach wird ein Modell scharf
    assert a["rand"][2] >= 100 and a["rand"][1] >= 4  # ein Stück und ihr oberer Rand bleiben erreichbar


@ohne_node
def test_am_kreuz_geht_sie_auch_ohne_das_hauptprogramm_und_verschwindet_sie_beim_ziehen_ist_er_sie_los():
    a = seite(GELEGT + """
    stelleAuf(200, 100, 1200, 800); geh(700, 450); laufe(600); tu.finger({ wie: 'klick', tue: { was: 'tafel', nrn: ['f1', 'f2'] } }); aus.weg = genommen; laufe(300); aus.frei = was();
    stelleAuf(200, 100, 1200, 800); geh(701, 450); laufe(600); finger('unten'); geh(800, 500); laufe(20); brett.k.add('weg'); laufe(100); brett = null; geh(820, 500); laufe(300); aus.nichts = [gelegt(), was(), eilig];""")
    assert a["weg"] == ["f1", "f2"] and "zieh" not in a["frei"] and a["nichts"][0] == [] and "zieh" not in a["nichts"][1] and a["nichts"][2] == 0


def test_die_gezogene_tafel_kommt_beim_hauptprogramm_an():
    k = b.lies_gelegt('{"nr": "f3", "k": [100.4, 50, 900, 650], "dpr": 1.5}', -1680, 0)
    assert k == {"was": "gelegt", "id": "f3", "kasten": [-1680 + 151, 75, -1680 + 1350, 975]}
    assert b.lies_zeile(json.dumps({"art": "klick", **k})) == {"art": "klick", **k}
    for falsch in ("", "[]", '{"nr": 3, "k": [0, 0, 100, 100], "dpr": 1}', '{"nr": "f", "k": [0, 0, 5, 5], "dpr": 1}', '{"nr": "f", "k": [0, 0, 1e99, 100], "dpr": 1}', '{"nr": "f", "k": [0, 0, 100, 100], "dpr": 0}'):
        assert b.lies_gelegt(falsch, 0, 0) is None
    k = b.lies_gelegt('{"nr": "f3", "k": [0, 0, 900, 650], "dpr": 1, "plan": [4, 1.25]}', 0, 0)  # so hat die Seite geordnet, was darauf steht
    assert k["plan"] == [4, 1.25] and b.lies_zeile(json.dumps({"art": "klick", **k})) == {"art": "klick", **k}
    for plan in ("[4]", "[-1, 1]", "[1, 99]", '["a", 1]', "7", "[1e99, 1]"):
        assert "plan" not in b.lies_gelegt(f'{{"nr": "f3", "k": [0, 0, 900, 650], "dpr": 1, "plan": {plan}}}', 0, 0)
    ruf = []
    bed = Bedienung(N(werkzeuge=N(tafel_gelegt=lambda *a: ruf.append(a), tafel_einteilung=lambda nr: ruf.append(nr)), protokoll=N(schreibe=lambda *a, **k: ruf.append(a))))
    bed._gelegt({"id": "f3", "kasten": [1, 2, 300, 400], "plan": [4, 1.25]})
    bed._einteilen(b.lies_einteilung('{"nr": "f3"}'))
    assert ruf == [("f3", [1, 2, 300, 400], [4, 1.25]), "f3"] and b.lies_einteilung('{"nr": 3}') is None and b.lies_einteilung("x") is None
    ruf.clear()
    bed._gelegt({"id": "f3", "kasten": [1, 2, 300, 400]})
    assert ruf == [("f3", [1, 2, 300, 400])] and {"zieh", "figur", "chips", "sammel", "pille", "reflexzug", "nichts"} == set(b.NUR_SEITE)
