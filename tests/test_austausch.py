"""Zusammen bauen (austausch.py): Was er zuletzt tat, lässt sich zurücknehmen, egal was es war; wer hineinredet, ändert den letzten Schritt; und ohne Namen gibt es nie ein Recht dazu."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import austausch, hirn, konfig, werkzeuge  # noqa: E402
from dirigent.austausch import Austausch  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import FalscheEingabe, Werkzeuge  # noqa: E402
from test_alltag import bau, sagen  # noqa: E402,F401
from test_textaendern import Notizblock, Word  # noqa: E402

R = konfig.lies().regeln


@pytest.fixture(autouse=True)
def werkzeug():
    werkzeuge.austausch_schalten(True)
    yield
    werkzeuge.austausch_schalten(False)


def bank(h=None):
    w = Werkzeuge(h or at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), R, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    w.schlafe, w.einfuegen_pause_s, w.ablage_zurueck_s = lambda s: None, 0, 0.05
    w.austausch = Austausch(w)
    w.taten.neuer_auftrag()
    return w


def tu(w, name, kasten=False, /, **eingabe):
    e = w.runde([at.ruf(name, kasten, **eingabe)])[0]
    return e.get("is_error", False), e["content"] if isinstance(e["content"], str) else " ".join(b.get("text", "") for b in e["content"])


def steht(w):
    return [f.get("text") for _, _, f in w.zeichnungen if f["form"] != "tafel"]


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
    neu = lambda: next(f for _, _, f in w.zeichnungen if f.get("name") == "plan")["eintraege"]  # noqa: E731
    assert len(neu()) == 3
    assert not tu(w, "austausch", zurueck=1)[0] and len(neu()) == 2 and set(steht(w)) == {"Plan", "Rest"}
    tu(w, "wische", namen=["Rest"])
    assert steht(w) == ["Plan"]
    assert not tu(w, "austausch", zurueck=1)[0] and set(steht(w)) == {"Plan", "Rest"}
    weg = {n for p in w.buehne.post if p["art"] == "wischen" for n in p.get("nrn", ())}
    wieder = [p["formen"][0] for p in w.buehne.post if p.get("sofort")]  # sofort fertig, ohne nochmals gezeichnet zu werden, und an der Stelle des anderen
    assert len(wieder) == 2 and wieder[0]["ersetzt"] and not any(f["nr"] in weg for f in wieder) and not any(p.get("nur") == "alle" for p in w.buehne.post)
    assert not tu(w, "austausch", zurueck=1)[0] and steht(w) == []  # auch was unter neuer Nummer wiederkam, geht noch weiter zurück


def test_weiterbauen_nennt_nur_das_neue_und_ein_schritt_zurueck_kennt_den_alten_stand():
    """Gemessen: Schrieb Claude das ganze Netz bei jedem Schritt nochmals, wurden die Abstände immer länger (1.3 bis 2.5 s)."""
    w = bank()
    netz = lambda *k, von=None, **m: {"form": "netz", "name": "weg", "knoten": [{"id": x, "text": x} for x in k], "kanten": [{"von": von, "nach": k[0]}] if von else [], **m}  # noqa: E731
    knoten = lambda: [k["id"] for k in next(f for _, _, f in w.zeichnungen if f.get("name") == "weg")["kaesten"]]  # noqa: E731
    tu(w, "zeichne", formen=[netz("Laptop", text="Der Weg")])
    for neu, alt in (("Router", "Laptop"), ("DNS", "Router"), ("Server", "DNS")):
        assert not tu(w, "zeichne", formen=[netz(neu, von=alt, dazu=True)])[0]
    f = next(f for _, _, f in w.zeichnungen if f.get("name") == "weg")
    assert knoten() == ["Laptop", "Router", "DNS", "Server"] and len(f["wege"]) == 3 and f["text"] == "Der Weg"
    assert not tu(w, "austausch", zurueck=1)[0] and knoten() == ["Laptop", "Router", "DNS"]
    assert not tu(w, "zeichne", formen=[netz("Browser", von="DNS", dazu=True)])[0] and knoten() == ["Laptop", "Router", "DNS", "Browser"]  # der Server kommt nicht wieder
    w.wische_alles()
    assert not tu(w, "zeichne", formen=[netz("Neu", dazu=True)])[0] and knoten() == ["Neu"]  # es steht nichts mehr da: eine neue
    assert "dazu" not in str(werkzeuge.EIGENE_NAMEN["erklaere"]["properties"]["schritte"]["items"]["properties"]["formen"])


def test_getippter_text_geht_mit_strg_z_und_nur_im_selben_fenster():
    h = Notizblock("Zeile eins\n")
    h.von = h.bis = len(h.text)
    w = bank(h)
    assert not tu(w, "type", True, text="Zeile zwei kommt dazu")[0] and h.text.endswith("dazu")
    h.fokus, davor = h.fokus, h.vorn
    h.vorn = Lage("chrome.exe", "Wetter - Google Chrome")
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

    def taste(self, kombi, mal):
        for _ in range(mal if kombi in ("ctrl+z", "ctrl+y") else 0):
            if kombi == "ctrl+z" and self.alt:
                self.vor.append(self.text)
            if kombi == "ctrl+y" and self.vor:
                self.alt.append(self.text)
                self.text = self.vor.pop()
            if kombi == "ctrl+z":
                super().taste(kombi, 1)
        if kombi not in ("ctrl+z", "ctrl+y"):
            super().taste(kombi, mal)


def test_was_abgeschickt_ist_gilt_nie_als_zurueckgenommen():
    w = bank()
    w.haende.vorn = w.haende.fokus = Lage("discord.exe", "@Nora - Discord", "Nachricht an @Nora", "edit")
    s = w.austausch.schritte
    s.nach("type", {"text": "Hallo"}, None)
    s.nach("key", {"text": "Return"}, None)
    fehler, text = tu(w, "austausch", zurueck=1)
    assert fehler and "nicht zurückholen" in text and not [t for t in w.haende.taten() if t[0] == "taste"]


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
        self.offen = [N(hwnd=1, prozess="brave.exe", titel="Skript - Brave", links=0, oben=0, rechts=2560, unten=1392, klein=False),
                      N(hwnd=2, prozess="notepad.exe", titel="Notiz - Editor", links=100, oben=100, rechts=900, unten=700, klein=False)]
        self.oben = 2

    def vorn_merken(self): return self.oben
    def vorn_zurueck(self, h): self.oben = h
    def lage_vorn(self):
        f = next((f for f in self.offen if f.hwnd == self.oben), None)
        return Lage(f.prozess, f.titel) if f else Lage("explorer.exe", "Program Manager")

    def platziere(self, f, platz):
        super().platziere(f, platz)
        f = next(x for x in self.offen if x.hwnd == f.hwnd)
        if platz == "minimiert":
            f.klein = True
            return
        f.klein, self.oben = False, f.hwnd
        if platz == "links":
            f.links, f.oben, f.rechts, f.unten = 0, 0, 1280, 1392
        elif platz == "maximiert":
            f.links, f.oben, f.rechts, f.unten = 0, 0, 2560, 1392

    def setze_rechteck(self, f, ziel):
        f = next(x for x in self.offen if x.hwnd == f.hwnd)
        f.links, f.oben, f.rechts, f.unten = ziel[0], ziel[1], ziel[0] + ziel[2], ziel[1] + ziel[3]
        return ziel

    def oeffne(self, name):
        self.offen = [*self.offen, N(hwnd=9, prozess=name.lower() + ".exe", titel=name, links=300, oben=300, rechts=900, unten=800, klein=False)]
        self.oben = 9
        return True, f"{name} offen"

    def fenster(self): return [N(**vars(f)) for f in self.offen]


def test_fenster_liegen_wieder_wie_vorher():
    h = Fenster()
    w = bank(h)
    lage = lambda: [(f.links, f.oben, f.rechts, f.unten, f.klein) for f in h.offen]  # noqa: E731
    davor = lage()
    assert not tu(w, "fenster", titel="Skript", platz="links")[0] and h.oben == 1 and lage() != davor
    h.offen[1].links = 500  # inzwischen zog der Nutzer ein anderes selbst zur Seite: Dort bleibt es
    davor[1] = (500, *davor[1][1:])
    assert not tu(w, "austausch", zurueck=1)[0] and lage() == davor and h.oben == 2


def test_ein_eben_geoeffnetes_programm_geht_weg_aber_nicht_zu():
    h = Fenster()
    w = bank(h)
    assert not tu(w, "oeffne", name="Spotify")[0] and h.oben == 9
    assert not tu(w, "austausch", zurueck=1)[0] and h.oben == 2 and [f.klein for f in h.offen] == [False, False, True]


def test_was_nicht_zurueckgeht_sagt_es_und_nimmt_nichts_aelteres_weg():
    w = bank()
    tu(w, "zeichne", formen=[{"form": "liste", "text": "Plan", "eintraege": ["a"]}])
    w.austausch.schritte.merke("fest", "Klick auf «Abonnieren»", "Ein Klick lässt sich hier nicht zurücknehmen.")
    fehler, text = tu(w, "austausch", zurueck=1)
    assert fehler and "Abonnieren" in text and "nichts" in text and steht(w) == ["Plan"]
    assert not tu(w, "austausch", zurueck=1)[0] and steht(w) == []  # erst beim nächsten Mal, was davor war


# -- ausgeschaltet kostet es nichts -----------------------------------------------------------------------------------------------------------
def test_aus_gibt_es_kein_werkzeug_und_kein_wort():
    assert "dazu" in str(werkzeuge.EIGENE_NAMEN["zeichne"]) and austausch.SATZ in hirn.system_fuer("de") and len(austausch.SATZ) <= 160
    werkzeuge.austausch_schalten(False)
    assert "austausch" not in hirn.system_fuer("de") and hirn.system_fuer("de") == hirn.SYSTEM and "austausch" not in werkzeuge.EIGENE_NAMEN and "'dazu'" not in str(werkzeuge.EIGENE_NAMEN["zeichne"])
    assert konfig.versuch({}, "austausch") and not konfig.versuch({"versuche": {"austausch": False}}, "austausch") and konfig.versuch({"versuche": {"austausch": "nein"}}, "austausch")


# -- Er redet hinein, so wie man es tut: ohne Taste, "Karten: Nur bei Wichtigem", Opus ---------------------------------------------------------------
from test_alltag import antwort, fertig, karten  # noqa: E402
from test_karten_wichtig import STILL, sprich, wie_am_pc, zeilen  # noqa: E402

L = lambda t, **m: at.ruf("zeichne", formen=[{"form": "liste", "text": t, "eintraege": [t]}], **m)  # noqa: E731
TON = ("ton", "brave.exe")


def zusammen(bau, modus="morph", an=True, **kw):  # noqa: F811
    d = wie_am_pc(bau(modus, opus=True), **kw)
    d.werkzeuge.austausch = Austausch(d.werkzeuge)
    d.werkzeuge.austausch.anschliessen(d)
    d.werkzeuge.zuruf_da = d.alltag.zuruf_wartet
    d.ohr.redet, d.ohr.erkennt_taste, d.ohr._nr, d.ohr.nimmt_auf = lambda: False, threading.Event(), 0, lambda nr: False
    d.werkzeuge.austausch.gesagt, d.gestellt = False, []
    d.ja_ohne_taste_stellen = lambda: d.gestellt.append(d.werkzeuge.austausch.an())
    d.erste = [at.ruf("austausch", zusammen=True)] if an else []
    return d


def bei(d, was, tun):
    """Sobald dieser Schritt dasteht, geschieht im Zimmer etwas."""
    schritte = d.werkzeuge.austausch.schritte if d.werkzeuge.austausch is not None else N(nach=lambda *a: None)
    alt, w = schritte.nach, d.werkzeuge

    def ruf():
        if not getattr(d, "_war", False) and was in steht(w):
            d._war = True
            t = threading.Thread(target=tun)
            t.start()
            t.join(5)
    if w.austausch is None:
        zeichne = w._w_zeichne
        w._w_zeichne = lambda *a, **k: (zeichne(*a, **k), ruf())[0]
    schritte.nach = lambda *a, **k: (alt(*a, **k), ruf())[0]


def los(d, satz="Morph, lass uns zusammen aufzeichnen, wie eine Webseite zu mir kommt"):
    sprich(d, satz)
    fertig(d)
    return d


def test_ein_zwischenruf_ohne_namen_haelt_vor_dem_naechsten_schritt_und_claude_baut_weiter(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("Server")), at.antwort(L("Router gross"), L("Server")), antwort("Fertig.")]


    def ruft():
        d.werkzeuge.austausch.schritte.liste[0].wann -= 3  # der Laptop steht schon eine Weile da, der Router kam erst beim Reden
        sprich(d, "nein, viel grösser")
    bei(d, "Router", ruft)
    gesehen = []
    alt = d.werkzeuge.runde
    d.werkzeuge.runde = lambda b: (lambda e: (gesehen.append(e), e)[1])(alt(b))
    los(d)
    text = str(gesehen[0])
    assert "Noch nicht ausgeführt" in text and f"[Zuruf {d.werkzeuge.zuruf_code}]" in text and "«nein, viel grösser»" in text and "Ihr letzter Schritt: «Laptop»" in text and "Seither kam dazu: «Router»" in text
    assert steht(d.werkzeuge) == ["Laptop", "Router", "Router gross", "Server"] and len(d.claude.auftraege) == 1 and not d.stopp.is_set()
    assert d._auftrag_mit_taste is False and not any("grösser" in s for s in d.werkzeuge.gesagt)  # keine Rechte, und nie als verlangt gemerkt


def test_was_nicht_dazu_passt_haelt_nichts_auf(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("Server")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "hast du die Milch schon gekauft"))
    los(d)
    assert steht(d.werkzeuge) == ["Laptop", "Router", "Server"] and "war es nicht für Sie" in d.claude.zurueck and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("satz, klar", [("grösser", True), ("ne das andere", True), ("der Router ist zu klein", True), ("kannst du das etwas kürzer machen", True), ("mach das weg", True), ("das davor war besser", True), ("make it bigger", True),
                                        ("not like that", True), ("rot", False), ("hast du die Milch schon gekauft", False), ("das ist super", False), ("ja genau so", False)])
def test_die_abkuerzung_kennt_nur_klares(satz, klar):
    assert bool(austausch.HALT.search(austausch._blank(satz))) is klar


@pytest.mark.parametrize("satz, weg", [("nein, das davor war besser", True), ("nee, mach das wieder weg", True), ("vorher war's schöner", True), ("zurück", True), ("take that back", True), ("it was better before", True),
                                       ("nein, grösser", False), ("mach die Linie davor dicker", False), ("nimm lieber blau", False), ("geh nochmal zurück zum Anfang", False)])
def test_was_sicher_weg_soll(satz, weg):
    assert bool(austausch.WEG.search(austausch._blank(satz))) is weg


def test_kaum_stand_der_erste_schritt_da_bleibt_er_stehen(bau):  # noqa: F811
    """So war es beim Kühlschrank mit dem echten Claude: Schritt 1 nach 3.4 s, er redet ab 3.8 s, Schritt 2 nach 4.5 s. Gemeint war der zweite."""
    d = zusammen(bau)
    s = d.werkzeuge.austausch.schritte
    for t, vor in (("Kompressor", 1.6), ("Drossel", 0.5)):
        tu_d = d.werkzeuge.runde([L(t)])
        assert not tu_d[0].get("is_error")
        s.liste[-1].wann = time.monotonic() - vor
    assert s.gesehene_weg(time.monotonic() - 1.2) == "«Drossel»" and steht(d.werkzeuge) == ["Kompressor"]
    assert s.gesehene_weg(time.monotonic()) == "«Kompressor»" and steht(d.werkzeuge) == []  # "Mach das weg", und es steht nur eines da
    assert s.gesehene_weg(time.monotonic()) == ""


def test_das_davor_war_besser_sieht_man_sofort_und_claude_weiss_es(bau):  # noqa: F811
    """Mit dem echten Claude dauerte es 6.2 s, bis die Zeichnung zurückging. Weg geht, was er sah, als er zu reden begann, samt dem, was seither dazukam."""
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("DNS"), L("Server")), at.antwort(L("Handy")), antwort("Fertig.")]
    gleich = []

    def ruft():
        for s in list(d.werkzeuge.austausch.schritte.liste)[:-1]:
            s.wann -= 3  # der Router steht schon da, das DNS kam erst beim Reden
        sprich(d, "nein, das davor war besser")
        gleich.append(steht(d.werkzeuge))
    bei(d, "DNS", ruft)
    los(d)
    assert gleich == [["Laptop"]] and steht(d.werkzeuge) == ["Laptop", "Handy"] and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("fall", ["video", "musik", "nicht zusammen", "eigene stimme", "zu lang", "erfunden", "ausgeschaltet"])
def test_im_zweifel_macht_er_weiter(bau, fall):  # noqa: F811
    d = zusammen(bau, an=fall != "nicht zusammen", zimmer={"video": TON, "musik": ("musik", "spotify.exe")}.get(fall, STILL))
    if fall == "ausgeschaltet":
        d.werkzeuge.austausch, d.erste = None, []
    if fall == "eigene stimme":
        d._koennte_ich_sein = lambda *a: True
    satz = {"zu lang": "nein nicht so ich habe ihm gestern gesagt dass wir das am Freitag bei mir zuhause machen und er kommt", "erfunden": "Untertitel im Auftrag des ZDF"}.get(fall, "nein, nicht so")
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("Server")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, satz))
    los(d)
    assert steht(d.werkzeuge) == ["Laptop", "Router", "Server"] and "Zuruf" not in d.claude.zurueck and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("satz", ["nein, das davor war besser", "mach das weg", "mach das grösser", "nicht so"])
def test_mit_namen_wird_nur_das_letzte_anders_und_nicht_alles_von_vorn(bau, satz):  # noqa: F811
    """Bisher hielt "Nein, ..." den ganzen Auftrag an, und Claude begann neu."""
    d = zusammen(bau, an=False)
    d.claude.antworten = [at.antwort(L("Laptop"), L("Router")), at.antwort(at.ruf("austausch", zurueck=1), L("Handy")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "Morph, " + satz))
    los(d)
    assert not d.stopp.is_set() and steht(d.werkzeuge) == ["Handy"] and len(d.claude.auftraege) == 1 and d._auftrag_mit_taste


def test_hoer_immer_zu_braucht_kein_zusammen(bau):  # noqa: F811
    d = zusammen(bau, "immer", an=False)
    d.claude.antworten = [at.antwort(L("Laptop"), L("Router")), at.antwort(L("Handy")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "nicht so, lieber ein Handy"))
    los(d, "zeichne mir ein Netz")
    assert steht(d.werkzeuge) == ["Laptop", "Handy"] and len(d.claude.auftraege) == 1


def test_danach_hoert_er_noch_kurz_zu_aber_ohne_rechte(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop")), antwort("Fertig."), at.antwort(L("Router")), antwort("Fertig.")]
    los(d)
    d.alltag.stimme_fertig()
    assert d._wach_bis > time.monotonic() and any(p.get("text") == "Ich höre mit. Reden Sie einfach hinein." for p in d.buehne.post)
    sprich(d, "und jetzt noch der Router", vor=0.0)
    fertig(d)
    assert len(d.claude.auftraege) == 2 and d._auftrag_mit_taste is False and steht(d.werkzeuge) == ["Laptop", "Router"]  # was dasteht, bleibt
    assert d.werkzeuge.austausch.ohne_namen and "vielleicht galt er jemand anderem" in d.werkzeuge.austausch.text()


def test_nach_einem_satz_der_nicht_ihm_galt_hoert_er_nicht_weiter_mit(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop")), antwort("Fertig."), antwort("OK")]
    los(d)
    d.alltag.stimme_fertig()
    d.freigabe.horcher.im_zimmer = lambda wann: TON
    sprich(d, "und jetzt noch der Router", vor=0.0)  # aus einem Video
    fertig(d)
    assert len(d.claude.auftraege) == 1
    d.freigabe.horcher.im_zimmer = lambda wann: STILL
    sprich(d, "bringst du mir einen Kaffee mit", vor=0.0)  # im Zimmer: Claude sagt nur OK, und danach ist Schluss
    fertig(d)
    d.alltag.stimme_fertig()
    assert len(d.claude.auftraege) == 2 and not d.werkzeuge.austausch.an() and not d.werkzeuge.austausch.nachher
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
    assert steht(d.werkzeuge) == ["Laptop"] and len(d.claude.auftraege) == 1 and any("Zurück: «Router»" == p.get("text") for p in d.buehne.post)
    d.werkzeuge.austausch.schritte.merke("fest", "Klick auf «Abonnieren»", "Das geht nicht zurück.")
    sprich(d, f"Morph, {satz}", vor=0.0)
    fertig(d)
    assert len(d.claude.auftraege) == 2  # das weiss er nicht sicher: Claude


def test_auch_bei_karten_immer_weiss_er_ob_am_pc_etwas_redet(bau):  # noqa: F811
    """Die öffentliche Vorgabe: Dort achtet er sonst nur während einer Karte darauf, und kein Satz ohne Namen gälte je."""
    d = zusammen(bau, karten="immer")
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop")), antwort("Fertig.")]
    los(d)
    assert d.gestellt and d.gestellt[-1] is True
    a = d.werkzeuge.austausch
    d.freigabe.horcher._dauernd, d.gestellt[:] = object(), []
    a.gestoppt()
    a.neuer_auftrag()
    assert d.gestellt == [False]  # und danach wieder wie vorher


def test_stopp_beendet_auch_das_mithoeren(bau):  # noqa: F811
    d = zusammen(bau)
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router"), L("Server")), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "Stopp"))
    los(d)
    a = d.werkzeuge.austausch
    assert steht(d.werkzeuge) == ["Laptop"] and not a.an() and not a.nachher and getattr(d, "_wach_bis", 0) == 0 and len(d.claude.auftraege) == 1
    sprich(d, "nein, grösser")
    fertig(d)
    assert len(d.claude.auftraege) == 1


def test_ein_zwischenruf_gibt_nie_frei_was_eine_karte_braucht(bau):  # noqa: F811
    d = zusammen(bau)
    p = d.werkzeuge.abbild.zum_schirm(40, 40)
    d.haende.unter = {p: Lage("chrome.exe", "Gmail", "Senden", "button")}
    d.freigabe.warten_s = 0.2
    d.claude.antworten = [at.antwort(*d.erste, L("Laptop"), L("Router")), at.antwort(at.ruf("left_click", True, coordinate=[40, 40])), antwort("Fertig.")]
    bei(d, "Laptop", lambda: sprich(d, "nein, schick es ab"))
    sprich(d, "Morph, lass uns zusammen aufzeichnen, wie das geht")
    ende = time.monotonic() + 4
    while not karten(d) and time.monotonic() < ende:
        time.sleep(0.01)
    assert karten(d) and not [t for t in d.haende.taten() if t[0] == "left_click"] and not zeilen(d, "ohne_karte")
    d.notstopp()
    fertig(d)
    assert not [t for t in d.haende.taten() if t[0] == "left_click"]


def test_er_laesst_ausreden_und_wartet_nicht_ewig(bau):  # noqa: F811
    d = zusammen(bau)
    w, a = d.werkzeuge, d.werkzeuge.austausch
    uhr = [100.0]
    w.uhr, w.schlafe = lambda: uhr[0], lambda s: uhr.__setitem__(0, uhr[0] + s)
    a.uhr = a.schritte.uhr = w.uhr
    a.gesagt, ende = True, threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(5,), daemon=True)
    d.arbeit.start()
    d.ohr.redet = lambda: uhr[0] < 101.2
    a.lass_ausreden()
    assert 101.2 <= uhr[0] < 101.5  # bis der Satz da ist
    uhr[0], d.ohr.redet = 200.0, lambda: True  # im Zimmer wird einfach weitergeredet
    a.lass_ausreden()
    assert uhr[0] < 204
    jetzt = uhr[0]
    a.lass_ausreden()
    assert uhr[0] == jetzt  # nicht bei jedem Schritt nochmals
    a.gesagt, uhr[0] = False, 300.0
    a.lass_ausreden()
    assert uhr[0] == 300.0  # nicht zusammen: Gerede im Zimmer hält nichts auf
    d.redet_er = lambda: uhr[0] < 301
    a.lass_ausreden()
    assert uhr[0] == 300.0  # auch sein Name nicht, solange er nichts aufbaut
    a.schritte.merke("zeichnung", "Laptop", lambda: "")
    a.lass_ausreden()
    assert 301 <= uhr[0] < 301.5
    ende.set()


# -- Zu jedem Schritt ein Satz --------------------------------------------------------
class Spricht:
    """Ein Mund mit fester Uhr: Ein Satz klingt so lange, wie er lang ist."""
    def __init__(self, uhr): self.uhr, self.gesagt, self.bis, self.an, self.stumm = uhr, [], -1.0, True, False
    def sage(self, t): self.gesagt.append((round(self.uhr[0], 2), t)); self.bis = self.uhr[0] + len(t) * 0.07
    spricht = property(lambda self: N(is_set=lambda: not self.stumm and self.uhr[0] < self.bis))


def erklaerer(stumm=False):
    w, uhr = bank(), [100.0]
    w.mund, w.uhr, w.schlafe, w.austausch.uhr = Spricht(uhr), lambda: uhr[0], lambda s: uhr.__setitem__(0, uhr[0] + s), lambda: uhr[0]
    w.mund.stumm = stumm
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
    satz = [(z, t) for z, t in w.mund.gesagt]
    assert [t for _, t in satz] == [p["text"] for p in w.buehne.post if p["art"] == "sage"] and len(satz) == 3 and steht(w) == ["Laptop", "Router", "Server"]
    for (z, t), da, (z2, _) in zip(satz, zeit, satz[1:]):
        assert da - z < 0.1 and z2 - z >= len(t) * (0.055 if stumm else 0.07) and z2 - z < 4.5  # der Schritt steht, während man es hört; der nächste Satz erst danach


def test_wer_hineinredet_hoert_keinen_satz_mehr_dazu_und_stopp_vergisst_es():
    w, uhr = erklaerer()
    a = w.austausch
    a.erklaert = True
    a.sage("Der Router steht in der Mitte.")
    a.offen = [austausch.Ruf("nein, nicht so", uhr[0], True)]
    a.sage("Jetzt kommt der Server dazu.")
    assert len(w.mund.gesagt) == 1 and a.will_saetze()
    a.gestoppt()
    assert not a.will_saetze() and a.text() == ""


def test_erklaeren_ist_aus_bis_er_es_will(bau):  # noqa: F811
    from dirigent import einstellungen
    d = zusammen(bau, an=False)
    assert "satz" not in d.werkzeuge.austausch.text() and einstellungen.NACH_ID["versuche.erklaeren"].vorgabe is False
    einstellungen.setze(d, "versuche.erklaeren", True)
    assert "`austausch` mit satz" in d.werkzeuge.wissen_text()
    d.werkzeuge._w_austausch(erklaeren=False)  # "Ist gut, mach wieder schneller": für das, woran sie gerade sind
    assert "mit satz" not in d.werkzeuge.wissen_text()
    d.werkzeuge.austausch._ende = -1e9
    d.werkzeuge.austausch.neuer_auftrag()  # beim nächsten Mal wieder, wie eingestellt
    assert "mit satz" in d.werkzeuge.wissen_text()


# -- Harmloses schon beim Reden (frueh.py) -------------------------------------------------------------------------------------------------------------
def hoert_mit(bau, *offen, modus="morph"):  # noqa: F811
    d = wie_am_pc(bau(modus, opus=True))
    d.haende.__class__ = Fenster
    Fenster.__init__(d.haende)
    d.ohr.mehr, d.ohr.nochmals = [], lambda nr: d.ohr.mehr.append(nr)
    d.voraus = d.vorab_bild = lambda *a: None

    def oeffne(name):
        d.apps.auf.append(name)
        return d.haende.oeffne(name)
    d.apps.oeffne = oeffne
    return d


def redet(d, *teile, satz=None, taste=False, nr=77):
    """Die Teilstücke, während er spricht, dann der ganze Satz."""
    d.ohr.begonnen[nr] = time.monotonic() - 1.5
    for t in teile:
        d.teilstueck(t, taste, False, nr)
    if (f := getattr(d, "_frueh", None)) is not None and f._faden is not None:
        f._faden.join(3)
    davor = list(d.apps.auf)
    if satz is not None:
        d.satz(satz, taste, nr=nr)
        fertig(d)
    return davor


def test_das_programm_geht_auf_waehrend_er_noch_redet(bau):  # noqa: F811
    d = hoert_mit(bau)
    assert redet(d, "Morph, öffne", "Morph, öffne Spotify und", "Morph, öffne Spotify und dann such mir", satz="Morph, öffne Spotify und dann such mir etwas Ruhiges") == ["spotify"]
    assert len(d.ohr.mehr) == 2 and d.claude.auftraege == ["öffne Spotify und dann such mir etwas Ruhiges"] and d.apps.auf == ["spotify"]
    assert "Schon getan" in d.werkzeuge.frueh.text() and "Spotify" in d.werkzeuge.frueh.text() and any(p.get("text") == "Öffne Spotify" for p in d.buehne.post)
    redet(d, satz="Morph, was ist das hier", nr=78)
    assert d.werkzeuge.frueh.text() == ""  # gilt nur für diesen Auftrag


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
    assert redet(d, *teile) == [] and not d.haende.taten() and not d.claude.auftraege


def test_ein_terminal_oder_gesperrtes_beginnt_nie_von_hier(bau):  # noqa: F811
    d = hoert_mit(bau)
    d.apps.eintraege |= {"powershell": "powershell.exe", "postfinance": "postfinance.exe"}
    d.haende.offen.append(N(hwnd=5, prozess="chrome.exe", titel="PostFinance - Google Chrome", links=0, oben=0, rechts=9, unten=9, klein=True))
    for nr, name in enumerate(("PowerShell", "PostFinance"), 80):
        assert redet(d, f"Morph, öffne {name} und", f"Morph, öffne {name} und dann", nr=nr) == [] and not d.haende.taten()


@pytest.mark.parametrize("satz", ["Morph, öffne Spotify und dann, nein, doch nicht", "Morph, öffne Word und dann schreib los", "öffne Spotify und dann such mir was", "Morph, öffne Spotify und dann stopp"])
def test_doch_nicht_legt_es_wieder_weg(bau, satz):  # noqa: F811
    """Auch, wenn der ganze Satz anders heisst oder doch nicht ihm galt."""
    d = hoert_mit(bau)
    assert redet(d, "Morph, öffne Spotify und", "Morph, öffne Spotify und dann") == ["spotify"] and d.haende.oben == 9
    d.beschaeftigt_echt, d.auftrag = d.beschaeftigt, lambda *a, **k: None
    d.satz(satz, False, nr=77)
    ende = time.monotonic() + 3
    while not next(f for f in d.haende.offen if f.hwnd == 9).klein and time.monotonic() < ende:
        time.sleep(0.01)
    time.sleep(0.05)
    assert next(f for f in d.haende.offen if f.hwnd == 9).klein and d.haende.oben == 2 and d.werkzeuge.frueh.text() == ""


def test_bei_hoer_immer_zu_und_ausgeschaltet_geschieht_nichts(bau):  # noqa: F811
    teile = ("Morph, öffne Spotify und", "Morph, öffne Spotify und dann")
    assert redet(hoert_mit(bau, modus="immer"), *teile) == []
    d = hoert_mit(bau)
    d.k.werte["versuche"] = {"frueh": False}
    assert redet(d, *teile) == [] and getattr(d, "_frueh", None) is None


def test_das_ohr_schreibt_gleich_nochmals_mit_wenn_es_sich_lohnt():
    """Sonst gäbe es ohne Pause nur ein Teilstück je Satz, und nichts wäre je zweimal gehört."""
    import test_schnellstart as ts
    satz = "Morph, öffne Spotify und dann such mir etwas Ruhiges zum Lernen"
    bis = lambda n: satz[:int(n / 16000 * 15)].rsplit(" ", 1)[0]  # rund 15 Zeichen in der Sekunde  # noqa: E731
    gesehen = []

    def lauf(will):
        def teil(self, text, mit, eigen, nr):
            gesehen.append((round(self._a["n"] / 16000, 2), text))
            if will and len(gesehen) < 4:
                self.nochmals(nr)
        alt = ts.ohr.Ohr._teil_erkennen
        ts.ohr.Ohr._teil_erkennen = lambda self, job: teil(self, bis(job["n"]), job["mit_taste"], job["eigen"], job["nr"])
        try:
            gesehen.clear()
            ts.ohr_mit([(0.05, False)] * 140 + ts.STILL, text=bis)
        finally:
            ts.ohr.Ohr._teil_erkennen = alt
        return list(gesehen)
    from dirigent.frueh import erster_teil
    ohne, mit = lauf(False), lauf(True)
    teile = [erster_teil(t.removeprefix("Morph, ")) for _, t in mit]
    fertig_nach = next(z for (z, _), (a, b) in zip(mit[1:], zip(teile, teile[1:])) if a and b and a[0] == b[0] == "öffne Spotify")
    assert len(ohne) == 2 and fertig_nach < 2.8  # nach gut zwei Sekunden, der Satz ist erst nach 4.2 s zu Ende


def test_der_schalter_gilt_gleich(bau):  # noqa: F811
    from dirigent import einstellungen
    d = zusammen(bau)
    einstellungen.setze(d, "versuche.austausch", False)
    assert d.werkzeuge.austausch is None and "austausch" not in werkzeuge.EIGENE_NAMEN
    einstellungen.setze(d, "versuche.austausch", True)
    assert d.werkzeuge.austausch is not None and "austausch" in werkzeuge.EIGENE_NAMEN and d.werkzeuge.austausch.d is d


# -- Auf dem Abo-Weg: Claude Code schickt die Aufrufe einer Antwort einzeln -------------------------------------------------------------------------------
from test_abo_tempo import antwortet, beginne, ruft  # noqa: E402
from test_voraus import bau as abo_bau, fertig as abo_fertig  # noqa: E402,F401


def test_auf_dem_abo_weg_beginnt_nach_dem_zwischenruf_keiner_der_schon_geschriebenen_schritte(abo_bau):  # noqa: F811
    h, w, p = abo_bau()
    a = w.austausch = Austausch(w)
    a.anschliessen(N(immer=lambda: False, beschaeftigt=lambda: True, stopp=w.stopp, weg="abo", chat=N(vom_chat=False, karten=lambda: False), buehne=w.buehne, protokoll=p, werkzeuge=w, ohr=None, mund=w.mund,
                     begann=time.monotonic, redet_er=lambda: False))
    w.zurufe, w.zuruf_da = lambda: a.zeilen(a.nimm()), a.wartet
    c, f, aus = beginne(h, "Lass uns zusammen ein Netz zeichnen")
    r = antwortet(c, "austausch", "zeichne", "zeichne", "zeichne")
    ruft(c, r[0], "austausch", zusammen=True)
    assert not ruft(c, r[1], "zeichne", formen=[{"form": "liste", "text": "Laptop", "eintraege": ["a"]}])["isError"]
    assert a.hoert_namen("nein, grösser", True, True)
    dritter, vierter = (ruft(c, x, "zeichne", formen=[{"form": "liste", "text": t, "eintraege": ["a"]}]) for x, t in ((r[2], "Router"), (r[3], "Server")))
    text = " ".join(b.get("text", "") for b in dritter["content"])
    assert dritter["isError"] and f"[Zuruf {w.zuruf_code}]" in text and "«nein, grösser»" in text and vierter["isError"] and "Zuruf" not in str(vierter)
    [r5] = antwortet(c, "zeichne", text="So?")
    assert not ruft(c, r5, "zeichne", formen=[{"form": "liste", "text": "Laptop gross", "eintraege": ["a"]}], fertig=True)["isError"]
    assert abo_fertig(f, aus).text == "So?" and steht(w) == ["Laptop", "Laptop gross"]
