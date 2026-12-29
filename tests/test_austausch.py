"""Zusammen bauen (building_together.py): Was er zuletzt tat, lässt sich zurücknehmen, egal was es war; wer hineinredet, ändert den letzten Schritt; und ohne Namen gibt es nie ein Recht dazu."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.tasks import building_together  # noqa: E402
from morph.brain import api_brain  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from morph.tasks.building_together import BuildingTogether  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.errors import WrongInput  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from test_alltag import bau, sagen  # noqa: E402,F401
from test_textaendern import Notizblock, Word  # noqa: E402

R = configuration.read().rules


@pytest.fixture(autouse=True)
def werkzeug():
    tool_list.switch_building_together(True)
    yield
    tool_list.switch_building_together(False)


def bank(h=None):
    w = Toolbox(h or at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), R, EventLog(None), at.stoppknopf())
    w.new_image()
    w.sleep, w.paste_pause_s, w.text_restore_s = lambda s: None, 0, 0.05
    w.features.building_together = BuildingTogether(w)
    w.deeds.new_task()
    return w


def tu(w, name, kasten=False, /, **eingabe):
    e = w.run_round([at.ruf(name, kasten, **eingabe)])[0]
    return e.get("is_error", False), e["content"] if isinstance(e["content"], str) else " ".join(b.get("text", "") for b in e["content"])


def steht(w):
    return [f.get("text") for _, _, f in w.drawings if f["form"] != "tafel"]


KASTEN = lambda t, **m: {"form": "skizze", "text": t, "name": t, "knoten": [t], "kanten": [], **m}  # noqa: E731


# -- zurück, egal was es war ------------------------------------------------------------------------------------------------------------
def test_die_letzte_zeichnung_geht_und_der_rest_bleibt_stehen():
    w = bank()
    for t in ("Laptop", "Router", "Server"):
        assert not tu(w, "zeichne", formen=[{"form": "liste", "text": t, "eintraege": [t]}])[0]
    assert steht(w) == ["Laptop", "Router", "Server"]
    fehler, text = tu(w, "austausch", zurueck=1)
    assert not fehler and "Server" in text and "Router" in text and steht(w) == ["Laptop", "Router"]
    assert not tu(w, "austausch", zurueck=2)[0] and steht(w) == []
    assert tu(w, "austausch", zurueck=1)[0]  # mehr gibt es nicht


def test_geaendert_und_weggewischt_kommt_wieder_wie_es_war():
    w = bank()
    tu(w, "zeichne", formen=[{"form": "liste", "text": "Plan", "name": "plan", "eintraege": ["a", "b"]}, {"form": "liste", "text": "Rest", "eintraege": ["x"]}])
    tu(w, "zeichne", formen=[{"form": "liste", "text": "Plan", "name": "plan", "eintraege": ["a", "b", "c"]}])
    neu = lambda: next(f for _, _, f in w.drawings if f.get("name") == "plan")["eintraege"]  # noqa: E731
    assert len(neu()) == 3
    assert not tu(w, "austausch", zurueck=1)[0] and len(neu()) == 2 and set(steht(w)) == {"Plan", "Rest"}
    tu(w, "wische", namen=["Rest"])
    assert steht(w) == ["Plan"]
    assert not tu(w, "austausch", zurueck=1)[0] and set(steht(w)) == {"Plan", "Rest"}
    weg = {n for p in w.stage.post if p["art"] == "wischen" for n in p.get("nrn", ())}
    wieder = [p["formen"][0] for p in w.stage.post if p.get("sofort")]  # sofort fertig, ohne nochmals gezeichnet zu werden, und an der Stelle des anderen
    assert len(wieder) == 2 and wieder[0]["ersetzt"] and not any(f["nr"] in weg for f in wieder) and not any(p.get("nur") == "alle" for p in w.stage.post)
    assert not tu(w, "austausch", zurueck=1)[0] and steht(w) == []  # auch was unter neuer Nummer wiederkam, geht noch weiter zurück


def test_weiterbauen_nennt_nur_das_neue_und_ein_schritt_zurueck_kennt_den_alten_stand():
    """Gemessen: Schrieb Claude das ganze Netz bei jedem Schritt nochmals, wurden die Abstände immer länger (1.3 bis 2.5 s)."""
    w = bank()
    netz = lambda *k, von=None, **m: {"form": "netz", "name": "weg", "knoten": [{"id": x, "text": x} for x in k], "kanten": [{"von": von, "nach": k[0]}] if von else [], **m}  # noqa: E731
    knoten = lambda: [k["id"] for k in next(f for _, _, f in w.drawings if f.get("name") == "weg")["kaesten"]]  # noqa: E731
    tu(w, "zeichne", formen=[netz("Laptop", text="Der Weg")])
    for neu, alt in (("Router", "Laptop"), ("DNS", "Router"), ("Server", "DNS")):
        assert not tu(w, "zeichne", formen=[netz(neu, von=alt, dazu=True)])[0]
    f = next(f for _, _, f in w.drawings if f.get("name") == "weg")
    assert knoten() == ["Laptop", "Router", "DNS", "Server"] and len(f["wege"]) == 3 and f["text"] == "Der Weg"
    assert not tu(w, "austausch", zurueck=1)[0] and knoten() == ["Laptop", "Router", "DNS"]
    assert not tu(w, "zeichne", formen=[netz("Browser", von="DNS", dazu=True)])[0] and knoten() == ["Laptop", "Router", "DNS", "Browser"]  # der Server kommt nicht wieder
    w.wipe_everything()
    assert not tu(w, "zeichne", formen=[netz("Neu", dazu=True)])[0] and knoten() == ["Neu"]  # es steht nichts mehr da: eine neue
    assert "dazu" not in str(tool_list.OWN_SCHEMAS["erklaere"]["properties"]["schritte"]["items"]["properties"]["formen"])


def test_getippter_text_geht_mit_strg_z_und_nur_im_selben_fenster():
    h = Notizblock("Zeile eins\n")
    h.von = h.bis = len(h.text)
    w = bank(h)
    assert not tu(w, "type", True, text="Zeile zwei kommt dazu")[0] and h.text.endswith("dazu")
    h.fokus, davor = h.fokus, h.vorn
    h.vorn = Target("chrome.exe", "Wetter - Google Chrome")
    fehler, text = tu(w, "austausch", zurueck=1)
    assert fehler and "anderen Fenster" in text and h.text.endswith("dazu")
    h.vorn = davor
    assert not tu(w, "austausch", zurueck=1)[0] and h.text == "Zeile eins\n"


def test_eine_folge_mit_zwei_texten_geht_ganz_zurueck_und_nicht_weiter():
    h = Notizblock("Alt")
    h.von = h.bis = 3
    w = bank(h)
    for t in (" eins dazu, das ist lang genug", " zwei dazu, das ist lang genug"):
        tu(w, "type", True, text=t)
    assert not tu(w, "austausch", zurueck=2)[0] and h.text == "Alt"


def test_schrieb_der_nutzer_weiter_bleibt_seines_stehen():
    h = Schreibt("Alt")
    h.von = h.bis = 3
    w = bank(h)
    tu(w, "type", True, text=" von Morph, lang genug zum Einfügen")
    h.von = h.bis = len(h.text)
    h._setze(" und das hier schrieb der Nutzer selbst")
    ganz = h.text
    fehler, text = tu(w, "austausch", zurueck=1)
    assert fehler and "weitergeschrieben" in text and h.text == ganz


class Schreibt(Notizblock):
    """Dazu Strg+Y, wie jeder Editor."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.vor = []

    def key(self, kombi, mal):
        for _ in range(mal if kombi in ("ctrl+z", "ctrl+y") else 0):
            if kombi == "ctrl+z" and self.old:
                self.vor.append(self.text)
            if kombi == "ctrl+y" and self.vor:
                self.old.append(self.text)
                self.text = self.vor.pop()
            if kombi == "ctrl+z":
                super().key(kombi, 1)
        if kombi not in ("ctrl+z", "ctrl+y"):
            super().key(kombi, mal)


def test_was_abgeschickt_ist_gilt_nie_als_zurueckgenommen():
    w = bank()
    w.hands.vorn = w.hands.fokus = Target("discord.exe", "@Nora - Discord", "Nachricht an @Nora", "edit")
    s = w.features.building_together.steps
    s.after("type", {"text": "Hallo"}, None)
    s.after("key", {"text": "Return"}, None)
    fehler, text = tu(w, "austausch", zurueck=1)
    assert fehler and "nicht zurückholen" in text and not [t for t in w.hands.taten() if t[0] == "taste"]


def test_gezielte_aenderung_nimmt_denselben_weg_wie_bisher():
    h = Word()
    w = bank(h)
    davor = h.text
    assert not tu(w, "text_aendern", ersetzen=[{"alt": "Addresse", "neu": "Adresse"}])[0] and "Adresse:" in h.text
    assert not tu(w, "austausch", zurueck=1)[0] and h.text == davor


class Fenster(at.Haende):
    """Fenster mit Platz; hwnd wie bei Windows."""

    def __init__(self):
        super().__init__()
        self.open = [N(hwnd=1, process="brave.exe", title="Skript - Brave", left=0, top=0, right=2560, bottom=1392, minimized=False),
                      N(hwnd=2, process="notepad.exe", title="Notiz - Editor", left=100, top=100, right=900, bottom=700, minimized=False)]
        self.top = 2

    def front_handle(self): return self.top
    def bring_back(self, h): self.top = h
    def front_target(self):
        f = next((f for f in self.open if f.hwnd == self.top), None)
        return Target(f.process, f.title) if f else Target("explorer.exe", "Program Manager")

    def place_window(self, f, platz):
        super().place_window(f, platz)
        f = next(x for x in self.open if x.hwnd == f.hwnd)
        if platz == "minimiert":
            f.minimized = True
            return
        f.minimized, self.top = False, f.hwnd
        if platz == "links":
            f.left, f.top, f.right, f.bottom = 0, 0, 1280, 1392
        elif platz == "maximiert":
            f.left, f.top, f.right, f.bottom = 0, 0, 2560, 1392

    def set_rect(self, f, ziel):
        f = next(x for x in self.open if x.hwnd == f.hwnd)
        f.left, f.top, f.right, f.bottom = ziel[0], ziel[1], ziel[0] + ziel[2], ziel[1] + ziel[3]
        return ziel

    def launch(self, name):
        self.open = [*self.open, N(hwnd=9, process=name.lower() + ".exe", title=name, left=300, top=300, right=900, bottom=800, minimized=False)]
        self.top = 9
        return True, f"{name} offen"

    def all_windows(self): return [N(**vars(f)) for f in self.open]


def test_fenster_liegen_wieder_wie_vorher():
    h = Fenster()
    w = bank(h)
    lage = lambda: [(f.left, f.top, f.right, f.bottom, f.minimized) for f in h.open]  # noqa: E731
    davor = lage()
    assert not tu(w, "fenster", titel="Skript", platz="links")[0] and h.top == 1 and lage() != davor
    h.open[1].left = 500  # inzwischen zog der Nutzer ein anderes selbst zur Seite: Dort bleibt es
    davor[1] = (500, *davor[1][1:])
    assert not tu(w, "austausch", zurueck=1)[0] and lage() == davor and h.top == 2


def test_ein_eben_geoeffnetes_programm_geht_weg_aber_nicht_zu():
    h = Fenster()
    w = bank(h)
    assert not tu(w, "oeffne", name="Spotify")[0] and h.top == 9
    assert not tu(w, "austausch", zurueck=1)[0] and h.top == 2 and [f.minimized for f in h.open] == [False, False, True]


def test_was_nicht_zurueckgeht_sagt_es_und_nimmt_nichts_aelteres_weg():
    w = bank()
    tu(w, "zeichne", formen=[{"form": "liste", "text": "Plan", "eintraege": ["a"]}])
    w.features.building_together.steps.remember("fest", "Klick auf «Abonnieren»", "Ein Klick lässt sich hier nicht zurücknehmen.")
    fehler, text = tu(w, "austausch", zurueck=1)
    assert fehler and "Abonnieren" in text and "nichts" in text and steht(w) == ["Plan"]
    assert not tu(w, "austausch", zurueck=1)[0] and steht(w) == []  # erst beim nächsten Mal, was davor war


# -- ausgeschaltet kostet es nichts -----------------------------------------------------------------------------------------------------------
def test_aus_gibt_es_kein_werkzeug_und_kein_wort():
    assert "dazu" in str(tool_list.OWN_SCHEMAS["zeichne"]) and building_together.INSTRUCTION in api_brain.system_prompt("de") and len(building_together.INSTRUCTION) <= 160
    tool_list.switch_building_together(False)
    assert "austausch" not in api_brain.system_prompt("de") and api_brain.system_prompt("de") == api_brain.SYSTEM and "austausch" not in tool_list.OWN_SCHEMAS and "'dazu'" not in str(tool_list.OWN_SCHEMAS["zeichne"])
    assert configuration.experiment_on({}, "austausch") and not configuration.experiment_on({"versuche": {"austausch": False}}, "austausch") and configuration.experiment_on({"versuche": {"austausch": "nein"}}, "austausch")


# -- Er redet hinein, so wie man es tut: ohne Taste, "Karten: Nur bei Wichtigem", Opus ---------------------------------------------------------------
from test_alltag import antwort, fertig, karten  # noqa: E402
from test_karten_wichtig import STILL, sprich, wie_am_pc, zeilen  # noqa: E402

L = lambda t, **m: at.ruf("zeichne", formen=[{"form": "liste", "text": t, "eintraege": [t]}], **m)  # noqa: E731
TON = ("ton", "brave.exe")


def zusammen(bau, modus="morph", an=True, **kw):  # noqa: F811
    d = wie_am_pc(bau(modus, opus=True), **kw)
    d.tools.features.building_together = BuildingTogether(d.tools)
    d.tools.features.building_together.connect(d)
    d.tools.user.interjection_waits = d.everyday.interjection_waits
    d.ear.talking, d.ear.recognising_key, d.ear._number, d.ear.is_recording = lambda: False, threading.Event(), 0, lambda nr: False
    d.tools.features.building_together.said, d.gestellt = False, []
    d.set_up_voice_approval = lambda: d.gestellt.append(d.tools.features.building_together.is_on())
    d.erste = [at.ruf("austausch", zusammen=True)] if an else []
    return d


def bei(d, was, tun):
    """Sobald dieser Schritt dasteht, geschieht im Zimmer etwas."""
    schritte = d.tools.features.building_together.steps if d.tools.features.building_together is not None else N(after=lambda *a: None)
    alt, w = schritte.after, d.tools

    def ruf():
        if not getattr(d, "_war", False) and was in steht(w):
            d._war = True
            t = threading.Thread(target=tun)
            t.start()
            t.join(5)
    if w.features.building_together is None:
        zeichne = w._w_zeichne
        w._w_zeichne = lambda *a, **k: (zeichne(*a, **k), ruf())[0]
    schritte.after = lambda *a, **k: (alt(*a, **k), ruf())[0]


def los(d, satz="Morph, lass uns zusammen aufzeichnen, wie eine Webseite zu mir kommt"):
    sprich(d, satz)
    fertig(d)
    return d


def test_ein_zwischenruf_ohne_namen_haelt_vor_dem_naechsten_schritt_und_claude_baut_weiter(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("Server")), at.antwort(L("Router gross"), L("Server")), antwort("Fertig.")]


    def ruft():
        d.tools.features.building_together.steps.taken[0].when -= 3  # der Laptop steht schon eine Weile da, der Router kam erst beim Reden
        sprich(d, "nein, viel grösser")
    bei(d, "Router", ruft)
    gesehen = []
    alt = d.tools.run_round
    d.tools.run_round = lambda b: (lambda e: (gesehen.append(e), e)[1])(alt(b))
    los(d)
    text = str(gesehen[0])
    assert "Noch nicht ausgeführt" in text and f"[Zuruf {d.tools.interjection_code}]" in text and "«nein, viel grösser»" in text and "Ihr letzter Schritt: «Laptop»" in text and "Seither kam dazu: «Router»" in text
    assert steht(d.tools) == ["Laptop", "Router", "Router gross", "Server"] and len(d.claude.auftraege) == 1 and not d.stop.is_set()
    assert d._task_with_key is False and not any("grösser" in s for s in d.tools.said)  # keine Rechte, und nie als verlangt gemerkt


def test_was_nicht_dazu_passt_haelt_nichts_auf(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("Server")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "hast du die Milch schon gekauft"))
    los(d)
    assert steht(d.tools) == ["Laptop", "Router", "Server"] and "war es nicht für Sie" in d.claude.zurueck and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("satz, klar", [("grösser", True), ("ne das andere", True), ("der Router ist zu klein", True), ("kannst du das etwas kürzer machen", True), ("mach das weg", True), ("das davor war besser", True), ("make it bigger", True),
                                        ("not like that", True), ("rot", False), ("hast du die Milch schon gekauft", False), ("das ist super", False), ("ja genau so", False)])
def test_die_abkuerzung_kennt_nur_klares(satz, klar):
    assert bool(building_together.STOP.search(building_together._blank(satz))) is klar


@pytest.mark.parametrize("satz, weg", [("nein, das davor war besser", True), ("nee, mach das wieder weg", True), ("vorher war's schöner", True), ("zurück", True), ("take that back", True), ("it was better before", True),
                                       ("nein, grösser", False), ("mach die Linie davor dicker", False), ("nimm lieber blau", False), ("geh nochmal zurück zum Anfang", False)])
def test_was_sicher_weg_soll(satz, weg):
    assert bool(building_together.AWAY.search(building_together._blank(satz))) is weg


def test_kaum_stand_der_erste_schritt_da_bleibt_er_stehen(bau):  # noqa: F811
    """So war es beim Kühlschrank mit dem echten Claude: Schritt 1 nach 3.4 s, er redet ab 3.8 s, Schritt 2 nach 4.5 s. Gemeint war der zweite."""
    d = zusammen(bau)
    s = d.tools.features.building_together.steps
    for t, vor in (("Kompressor", 1.6), ("Drossel", 0.5)):
        tu_d = d.tools.run_round([L(t)])
        assert not tu_d[0].get("is_error")
        s.taken[-1].when = time.monotonic() - vor
    assert s.undo_seen(time.monotonic() - 1.2) == "«Drossel»" and steht(d.tools) == ["Kompressor"]
    assert s.undo_seen(time.monotonic()) == "«Kompressor»" and steht(d.tools) == []  # "Mach das weg", und es steht nur eines da
    assert s.undo_seen(time.monotonic()) == ""


def test_das_davor_war_besser_sieht_man_sofort_und_claude_weiss_es(bau):  # noqa: F811
    """Mit dem echten Claude dauerte es 6.2 s, bis die Zeichnung zurückging. Weg geht, was er sah, als er zu reden begann, samt dem, was seither dazukam."""
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("DNS"), L("Server")), at.antwort(L("Handy")), antwort("Fertig.")]
    gleich = []

    def ruft():
        for s in list(d.tools.features.building_together.steps.taken)[:-1]:
            s.when -= 3  # der Router steht schon da, das DNS kam erst beim Reden
        sprich(d, "nein, das davor war besser")
        gleich.append(steht(d.tools))
    bei(d, "DNS", ruft)
    los(d)
    assert gleich == [["Laptop"]] and steht(d.tools) == ["Laptop", "Handy"] and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("fall", ["video", "musik", "nicht zusammen", "eigene stimme", "zu lang", "erfunden", "ausgeschaltet"])
def test_im_zweifel_macht_er_weiter(bau, fall):  # noqa: F811
    d = zusammen(bau, an=fall != "nicht zusammen", zimmer={"video": TON, "musik": ("musik", "spotify.exe")}.get(fall, STILL))
    if fall == "ausgeschaltet":
        d.tools.features.building_together, d.erste = None, []
    if fall == "eigene stimme":
        d._could_be_its_own_voice = lambda *a: True
    satz = {"zu lang": "nein nicht so ich habe ihm gestern gesagt dass wir das am Freitag bei mir zuhause machen und er kommt", "erfunden": "Untertitel im Auftrag des ZDF"}.get(fall, "nein, nicht so")
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("Server")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, satz))
    los(d)
    assert steht(d.tools) == ["Laptop", "Router", "Server"] and "Zuruf" not in d.claude.zurueck and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("satz", ["nein, das davor war besser", "mach das weg", "mach das grösser", "nicht so"])
def test_mit_namen_wird_nur_das_letzte_anders_und_nicht_alles_von_vorn(bau, satz):  # noqa: F811
    """Bisher hielt "Nein, ..." den ganzen Auftrag an, und Claude begann neu."""
    d = zusammen(bau, an=False)
    d.claude.antworten = [at.antwort(L("Laptop"), L("Router")), at.antwort(at.ruf("austausch", zurueck=1), L("Handy")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "Morph, " + satz))
    los(d)
    assert not d.stop.is_set() and steht(d.tools) == ["Handy"] and len(d.claude.auftraege) == 1 and d._task_with_key


def test_hoer_immer_zu_braucht_kein_zusammen(bau):  # noqa: F811
    d = zusammen(bau, "immer", an=False)
    d.claude.antworten = [at.antwort(L("Laptop"), L("Router")), at.antwort(L("Handy")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "nicht so, lieber ein Handy"))
    los(d, "zeichne mir ein Netz")
    assert steht(d.tools) == ["Laptop", "Handy"] and len(d.claude.auftraege) == 1


def test_danach_hoert_er_noch_kurz_zu_aber_ohne_rechte(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop")), antwort("Fertig."), at.antwort(L("Router")), antwort("Fertig.")]
    los(d)
    d.everyday.voice_done()
    assert d._awake_until > time.monotonic() and any(p.get("text") == "Ich höre mit. Reden Sie einfach hinein." for p in d.stage.post)
    sprich(d, "und jetzt noch der Router", vor=0.0)
    fertig(d)
    assert len(d.claude.auftraege) == 2 and d._task_with_key is False and steht(d.tools) == ["Laptop", "Router"]  # was dasteht, bleibt
    assert d.tools.features.building_together.without_name and "vielleicht galt er jemand anderem" in d.tools.features.building_together.text()


def test_nach_einem_satz_der_nicht_ihm_galt_hoert_er_nicht_weiter_mit(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop")), antwort("Fertig."), antwort("OK")]
    los(d)
    d.everyday.voice_done()
    d.approval_card.listener.in_the_room = lambda when: TON
    sprich(d, "und jetzt noch der Router", vor=0.0)  # aus einem Video
    fertig(d)
    assert len(d.claude.auftraege) == 1
    d.approval_card.listener.in_the_room = lambda when: STILL
    sprich(d, "bringst du mir einen Kaffee mit", vor=0.0)  # im Zimmer: Claude sagt nur OK, und danach ist Schluss
    fertig(d)
    d.everyday.voice_done()
    assert len(d.claude.auftraege) == 2 and not d.tools.features.building_together.is_on() and not d.tools.features.building_together.afterwards
    sprich(d, "danke dir", vor=0.0)
    fertig(d)
    assert len(d.claude.auftraege) == 2


@pytest.mark.parametrize("satz", ["Mach das rückgängig", "Nimm das wieder zurück", "undo that"])
def test_rueckgaengig_geht_sofort_und_ohne_claude(bau, satz):  # noqa: F811
    d = zusammen(bau, an=False)
    d.claude.antworten = [at.antwort(L("Laptop")), at.antwort(L("Router")), antwort("Fertig.")]
    los(d)
    sprich(d, f"Morph, {satz}", vor=0.0)
    fertig(d)
    assert steht(d.tools) == ["Laptop"] and len(d.claude.auftraege) == 1 and any("Zurück: «Router»" == p.get("text") for p in d.stage.post)
    d.tools.features.building_together.steps.remember("fest", "Klick auf «Abonnieren»", "Das geht nicht zurück.")
    sprich(d, f"Morph, {satz}", vor=0.0)
    fertig(d)
    assert len(d.claude.auftraege) == 2  # das weiss er nicht sicher: Claude


def test_auch_bei_karten_immer_weiss_er_ob_am_pc_etwas_redet(bau):  # noqa: F811
    """Die öffentliche Vorgabe: Dort achtet er sonst nur während einer Karte darauf, und kein Satz ohne Namen gälte je."""
    d = zusammen(bau, karten="immer")
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop")), antwort("Fertig.")]
    los(d)
    assert d.gestellt and d.gestellt[-1] is True
    a = d.tools.features.building_together
    d.approval_card.listener._stop_always, d.gestellt[:] = object(), []
    a.stopped()
    a.new_task()
    assert d.gestellt == [False]  # und danach wieder wie vorher


def test_stopp_beendet_auch_das_mithoeren(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("Server")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "Stopp"))
    los(d)
    a = d.tools.features.building_together
    assert steht(d.tools) == ["Laptop"] and not a.is_on() and not a.afterwards and getattr(d, "_awake_until", 0) == 0 and len(d.claude.auftraege) == 1
    sprich(d, "nein, grösser")
    fertig(d)
    assert len(d.claude.auftraege) == 1


def test_ein_zwischenruf_gibt_nie_frei_was_eine_karte_braucht(bau):  # noqa: F811
    d = zusammen(bau)
    p = d.tools.view.to_screen(40, 40)
    d.hands.unter = {p: Target("chrome.exe", "Gmail", "Senden", "button")}
    d.approval_card.wait_s = 0.2
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router")), at.antwort(at.ruf("left_click", True, coordinate=[40, 40])), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "nein, schick es ab"))
    sprich(d, "Morph, lass uns zusammen aufzeichnen, wie das geht")
    ende = time.monotonic() + 4
    while not karten(d) and time.monotonic() < ende:
        time.sleep(0.01)
    assert karten(d) and not [t for t in d.hands.taten() if t[0] == "left_click"] and not zeilen(d, "ohne_karte")
    d.emergency_stop()
    fertig(d)
    assert not [t for t in d.hands.taten() if t[0] == "left_click"]


def test_er_laesst_ausreden_und_wartet_nicht_ewig(bau):  # noqa: F811
    d = zusammen(bau)
    w, a = d.tools, d.tools.features.building_together
    uhr = [100.0]
    w.clock, w.sleep = lambda: uhr[0], lambda s: uhr.__setitem__(0, uhr[0] + s)
    a.clock = a.steps.clock = w.clock
    a.said, ende = True, threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(5,), daemon=True)
    d.work.start()
    d.ear.talking = lambda: uhr[0] < 101.2
    a.let_finish()
    assert 101.2 <= uhr[0] < 101.5  # bis der Satz da ist
    uhr[0], d.ear.talking = 200.0, lambda: True  # im Zimmer wird einfach weitergeredet
    a.let_finish()
    assert uhr[0] < 204
    jetzt = uhr[0]
    a.let_finish()
    assert uhr[0] == jetzt  # nicht bei jedem Schritt nochmals
    a.said, uhr[0] = False, 300.0
    a.let_finish()
    assert uhr[0] == 300.0  # nicht zusammen: Gerede im Zimmer hält nichts auf
    d.user_is_talking = lambda: uhr[0] < 301
    a.let_finish()
    assert uhr[0] == 300.0  # auch sein Name nicht, solange er nichts aufbaut
    a.steps.remember("zeichnung", "Laptop", lambda: "")
    a.let_finish()
    assert 301 <= uhr[0] < 301.5
    ende.set()


# -- Zu jedem Schritt ein Satz --------------------------------------------------------
class Spricht:
    """Ein Mund mit fester Uhr: Ein Satz klingt so lange, wie er lang ist."""
    def __init__(self, uhr): self.clock, self.said, self.bis, self.is_on, self.muted = uhr, [], -1.0, True, False
    def say(self, t): self.said.append((round(self.clock[0], 2), t)); self.bis = self.clock[0] + len(t) * 0.07
    speaking = property(lambda self: N(is_set=lambda: not self.muted and self.clock[0] < self.bis))


def erklaerer(stumm=False):
    w, uhr = bank(), [100.0]
    w.voice, w.clock, w.sleep, w.features.building_together.clock = Spricht(uhr), lambda: uhr[0], lambda s: uhr.__setitem__(0, uhr[0] + s), lambda: uhr[0]
    w.voice.muted = stumm
    return w, uhr


@pytest.mark.parametrize("stumm", [False, True], ids=["gesprochen", "nur zu lesen"])
def test_jeder_schritt_erscheint_zu_seinem_satz_und_der_naechste_wartet(stumm):
    w, uhr = erklaerer(stumm)
    zeit = []
    assert not tu(w, "austausch", zusammen=True, erklaeren=True)[0]
    for satz, was in (("Der Laptop kennt nur seinen Router.", "Laptop"), ("Der Router fragt darum nach der Adresse.", "Router"), ("Erst jetzt weiss er, wohin.", "Server")):
        assert not tu(w, "austausch", satz=satz)[0]
        assert not tu(w, "zeichne", formen=[{"form": "liste", "text": was, "eintraege": [was]}])[0]
        zeit.append(uhr[0])
    satz = [(z, t) for z, t in w.voice.said]
    assert [t for _, t in satz] == [p["text"] for p in w.stage.post if p["art"] == "sage"] and len(satz) == 3 and steht(w) == ["Laptop", "Router", "Server"]
    for (z, t), da, (z2, _) in zip(satz, zeit, satz[1:]):
        assert da - z < 0.1 and z2 - z >= len(t) * (0.055 if stumm else 0.07) and z2 - z < 4.5  # der Schritt steht, während man es hört; der nächste Satz erst danach


def test_wer_hineinredet_hoert_keinen_satz_mehr_dazu_und_stopp_vergisst_es():
    w, uhr = erklaerer()
    a = w.features.building_together
    a.explaining = True
    a.say("Der Router steht in der Mitte.")
    a.open = [building_together.Interjection("nein, nicht so", uhr[0], True)]
    a.say("Jetzt kommt der Server dazu.")
    assert len(w.voice.said) == 1 and a.wants_sentences()
    a.stopped()
    assert not a.wants_sentences() and a.text() == ""


def test_erklaeren_ist_aus_bis_er_es_will(bau):  # noqa: F811
    from morph.common import settings_catalog
    d = zusammen(bau, an=False)
    assert "satz" not in d.tools.features.building_together.text() and settings_catalog.SETTINGS_BY_ID["versuche.erklaeren"].default is False
    settings_catalog.change(d, "versuche.erklaeren", True)
    assert "`austausch` mit satz" in d.tools.knowledge_text()
    d.tools._w_austausch(erklaeren=False)  # "Ist gut, mach wieder schneller": für das, woran sie gerade sind
    assert "mit satz" not in d.tools.knowledge_text()
    d.tools.features.building_together._ended_at = -1e9
    d.tools.features.building_together.new_task()  # beim nächsten Mal wieder, wie eingestellt
    assert "mit satz" in d.tools.knowledge_text()


# -- Harmloses schon beim Reden (head_start.py) -------------------------------------------------------------------------------------------------------------
def hoert_mit(bau, *offen, modus="morph"):  # noqa: F811
    d = wie_am_pc(bau(modus, opus=True))
    d.hands.__class__ = Fenster
    Fenster.__init__(d.hands)
    d.ear.mehr, d.ear.once_more = [], lambda nr: d.ear.mehr.append(nr)
    d.think_ahead = d.early_image = lambda *a: None

    def oeffne(name):
        d.apps.auf.append(name)
        return d.hands.launch(name)
    d.apps.launch = oeffne
    return d


def redet(d, *teile, satz=None, taste=False, nr=77):
    """Die Teilstücke, während er spricht, dann der ganze Satz."""
    d.ear.began_at[nr] = time.monotonic() - 1.5
    for t in teile:
        d.partial_sentence(t, taste, False, nr)
    if (f := getattr(d, "_early_start", None)) is not None and f._thread is not None:
        f._thread.join(3)
    davor = list(d.apps.auf)
    if satz is not None:
        d.take_sentence(satz, taste, number=nr)
        fertig(d)
    return davor


def test_das_programm_geht_auf_waehrend_er_noch_redet(bau):  # noqa: F811
    d = hoert_mit(bau)
    assert redet(d, "Morph, öffne", "Morph, öffne Spotify und", "Morph, öffne Spotify und dann such mir", satz="Morph, öffne Spotify und dann such mir etwas Ruhiges") == ["spotify"]
    assert len(d.ear.mehr) == 2 and d.claude.auftraege == ["öffne Spotify und dann such mir etwas Ruhiges"] and d.apps.auf == ["spotify"]
    assert "Schon getan" in d.tools.features.early_start.text() and "Spotify" in d.tools.features.early_start.text() and any(p.get("text") == "Öffne Spotify" for p in d.stage.post)
    redet(d, satz="Morph, was ist das hier", nr=78)
    assert d.tools.features.early_start.text() == ""  # gilt nur für diesen Auftrag


def test_ein_fester_satz_oeffnet_es_nicht_nochmals(bau):  # noqa: F811
    d = hoert_mit(bau)
    redet(d, "Morph, öffne Spotify und", "Morph, öffne Spotify und dann", satz="Morph, öffne Spotify")
    assert d.apps.auf == ["spotify"] and not d.claude.auftraege
    redet(d, satz="Morph, öffne Spotify", nr=78)
    assert d.apps.auf == ["spotify", "spotify"]  # später wieder ganz gewöhnlich


@pytest.mark.parametrize("teile", [
    ["Morph, öffne Spotify"] * 3,  # vielleicht kommt noch "nicht" oder ein "wenn"
    ["Morph, öffne Spotify und"],  # erst einmal gehört
    ["Morph, öffne Word und", "Morph, öffne Excel und dann"],  # zweimal verschieden
    ["Morph, öffne Spotify, wenn ich", "Morph, öffne Spotify, wenn ich weg bin, und dann"],
    ["öffne Spotify und dann", "öffne Spotify und dann noch"],  # ohne seinen Namen
    ["Morph, schreib Lea hallo und", "Morph, schreib Lea hallo und dann schick es ab"], ["Morph, schliess Word und", "Morph, schliess Word und dann"],
    ["Morph, klick auf Senden und", "Morph, klick auf Senden und dann"], ["Morph, lösche den Ordner und", "Morph, lösche den Ordner und dann"]])
def test_vor_dem_satz_beginnt_nur_was_sicher_und_harmlos_ist(bau, teile):  # noqa: F811
    d = hoert_mit(bau)
    assert redet(d, *teile) == [] and not d.hands.taten() and not d.claude.auftraege


def test_ein_terminal_oder_gesperrtes_beginnt_nie_von_hier(bau):  # noqa: F811
    d = hoert_mit(bau)
    d.apps.entries |= {"powershell": "powershell.exe", "postfinance": "postfinance.exe"}
    d.hands.open.append(N(hwnd=5, process="chrome.exe", title="PostFinance - Google Chrome", left=0, top=0, right=9, bottom=9, minimized=True))
    for nr, name in enumerate(("PowerShell", "PostFinance"), 80):
        assert redet(d, f"Morph, öffne {name} und", f"Morph, öffne {name} und dann", nr=nr) == [] and not d.hands.taten()


@pytest.mark.parametrize("satz", ["Morph, öffne Spotify und dann, nein, doch nicht", "Morph, öffne Word und dann schreib los", "öffne Spotify und dann such mir was", "Morph, öffne Spotify und dann stopp"])
def test_doch_nicht_legt_es_wieder_weg(bau, satz):  # noqa: F811
    """Auch, wenn der ganze Satz anders heisst oder doch nicht ihm galt."""
    d = hoert_mit(bau)
    assert redet(d, "Morph, öffne Spotify und", "Morph, öffne Spotify und dann") == ["spotify"] and d.hands.top == 9
    d.beschaeftigt_echt, d.run_task = d.is_busy, lambda *a, **k: None
    d.take_sentence(satz, False, number=77)
    ende = time.monotonic() + 3
    while not next(f for f in d.hands.open if f.hwnd == 9).minimized and time.monotonic() < ende:
        time.sleep(0.01)
    time.sleep(0.05)
    assert next(f for f in d.hands.open if f.hwnd == 9).minimized and d.hands.top == 2 and d.tools.features.early_start.text() == ""


def test_bei_hoer_immer_zu_und_ausgeschaltet_geschieht_nichts(bau):  # noqa: F811
    teile = ("Morph, öffne Spotify und", "Morph, öffne Spotify und dann")
    assert redet(hoert_mit(bau, modus="immer"), *teile) == []
    d = hoert_mit(bau)
    d.config.values["versuche"] = {"frueh": False}
    assert redet(d, *teile) == [] and getattr(d, "_early_start", None) is None


def test_das_ohr_schreibt_gleich_nochmals_mit_wenn_es_sich_lohnt():
    """Sonst gäbe es ohne Pause nur ein Teilstück je Satz, und nichts wäre je zweimal gehört."""
    import test_schnellstart as ts
    satz = "Morph, öffne Spotify und dann such mir etwas Ruhiges zum Lernen"
    bis = lambda n: satz[:int(n / 16000 * 15)].rsplit(" ", 1)[0]  # rund 15 Zeichen in der Sekunde  # noqa: E731
    gesehen = []

    def lauf(will):
        def teil(self, text, mit, eigen, nr):
            gesehen.append((round(self._recording["n"] / 16000, 2), text))
            if will and len(gesehen) < 4:
                self.once_more(nr)
        alt = ts.hearing.Ear._recognise_part
        ts.hearing.Ear._recognise_part = lambda self, job: teil(self, bis(job["n"]), job["mit_taste"], job["eigen"], job["nr"])
        try:
            gesehen.clear()
            ts.ohr_mit([(0.05, False)] * 140 + ts.STILL, text=bis)
        finally:
            ts.hearing.Ear._recognise_part = alt
        return list(gesehen)
    from morph.brain.head_start import first_part
    ohne, mit = lauf(False), lauf(True)
    teile = [first_part(t.removeprefix("Morph, ")) for _, t in mit]
    fertig_nach = next(z for (z, _), (a, b) in zip(mit[1:], zip(teile, teile[1:])) if a and b and a[0] == b[0] == "öffne Spotify")
    assert len(ohne) == 2 and fertig_nach < 2.8  # nach gut zwei Sekunden, der Satz ist erst nach 4.2 s zu Ende


def test_der_schalter_gilt_gleich(bau):  # noqa: F811
    from morph.common import settings_catalog
    d = zusammen(bau)
    settings_catalog.change(d, "versuche.austausch", False)
    assert d.tools.features.building_together is None and "austausch" not in tool_list.OWN_SCHEMAS
    settings_catalog.change(d, "versuche.austausch", True)
    assert d.tools.features.building_together is not None and "austausch" in tool_list.OWN_SCHEMAS and d.tools.features.building_together.morph is d


# -- Auf dem Abo-Weg: Claude Code schickt die Aufrufe einer Antwort einzeln -------------------------------------------------------------------------------
from test_abo_tempo import antwortet, beginne, ruft  # noqa: E402
from test_voraus import bau as abo_bau, fertig as abo_fertig  # noqa: E402,F401


def test_auf_dem_abo_weg_beginnt_nach_dem_zwischenruf_keiner_der_schon_geschriebenen_schritte(abo_bau):  # noqa: F811
    h, w, p = abo_bau()
    a = w.features.building_together = BuildingTogether(w)
    a.connect(N(always_listens=lambda: False, is_busy=lambda: True, stop=w.stop, way="abo", chat=N(task_from_chat=False, needs_cards=lambda: False), stage=w.stage, log=p, tools=w, ear=None, voice=w.voice,
                     began=time.monotonic, user_is_talking=lambda: False))
    w.user.interjections, w.user.interjection_waits = lambda: a.lines(a.take()), a.is_waiting
    c, f, aus = beginne(h, "Lass uns zusammen ein Netz zeichnen")
    r = antwortet(c, "austausch", "zeichne", "zeichne", "zeichne")
    ruft(c, r[0], "austausch", zusammen=True)
    assert not ruft(c, r[1], "zeichne", formen=[{"form": "liste", "text": "Laptop", "eintraege": ["a"]}])["isError"]
    assert a.hears_name("nein, grösser", True, True)
    dritter, vierter = (ruft(c, x, "zeichne", formen=[{"form": "liste", "text": t, "eintraege": ["a"]}]) for x, t in ((r[2], "Router"), (r[3], "Server")))
    text = " ".join(b.get("text", "") for b in dritter["content"])
    assert dritter["isError"] and f"[Zuruf {w.interjection_code}]" in text and "«nein, grösser»" in text and vierter["isError"] and "Zuruf" not in str(vierter)
    [r5] = antwortet(c, "zeichne", text="So?")
    assert not ruft(c, r5, "zeichne", formen=[{"form": "liste", "text": "Laptop gross", "eintraege": ["a"]}], fertig=True)["isError"]
    assert abo_fertig(f, aus).text == "So?" and steht(w) == ["Laptop", "Laptop gross"]
