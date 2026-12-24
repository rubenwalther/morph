"""Befunde der Gegenprüfung vom 22.12., Teile A und C: Countdown, Persistent-Modus, Vormachen, Schwarm."""
import queue
import threading
import time
from types import SimpleNamespace as N

import numpy as np
import pytest

import attrappen as at
from dirigent import dauer as dauermodul
from dirigent import konfig, ohr
from dirigent.freigabe import Freigabe
from dirigent.pfoertner import Lage
from dirigent.protokoll import Protokoll
from test_countdown import karte, redet_von_bis
from test_dauer import bau, erg
from test_kern import bau as werk
from test_weckwort_countdown import dirigent

LEISE, LAUT = np.full(480, 0.001, "float32"), np.full(480, 0.2, "float32")


# -- A1: Der Countdown läuft nie über einen Satz hinweg ------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Ja, schick das an Tom", "Da fehlt noch der Anhang", "Und dann hat sie gesagt, wir treffen uns morgen", "That is for Anna and not for him", "Das"])
def test_jeder_verstaendliche_satz_haelt_den_countdown_an(satz):
    assert karte([(0.1, satz, False)])[0] is False


@pytest.mark.parametrize("satz", ["Das ist die falsche Datei", "Falsches Fenster"])
def test_falsch_gebeugt_bricht_ab(satz):
    ja, sekunden, f, _ = karte([(0.1, satz, False)])
    assert ja is False and sekunden < 0.5 and not f.gewartet


def test_die_bedenkzeit_endet_nie_mitten_im_reden(monkeypatch):
    from dirigent import freigabe
    monkeypatch.setattr(freigabe, "REDEN_MAX_S", 0.4)
    ja, _, f, _ = karte([(0.1, "abschicken", True)], redet=lambda: True, warten_s=0.6, bedenkzeit=True)
    assert ja is False and f.gewartet and f.grund == "zeit"
    assert karte([(0.1, "abschicken", True), (1.8, "abschicken", True)], redet=lambda: True, warten_s=2, bedenkzeit=True)[0] is True  # sein zweites Ja gilt, auch wenn der Fernseher läuft


def test_der_countdown_beginnt_erst_wenn_die_eigene_stimme_schweigt():
    m = at.Mund()
    m.spricht = threading.Event()
    m.spricht.set()
    hallt = [True]
    f = Freigabe(b := at.Buehne(), m, queue.Queue(), lambda: False, threading.Event(), 1, 1, Protokoll(None), countdown_s=1, hallt=lambda: hallt[0])
    threading.Timer(0.3, m.spricht.clear).start()
    threading.Timer(0.5, lambda: (b.post.append("still"), hallt.__setitem__(0, False))).start()  # erst jetzt ist auch der Nachhall weg
    t = time.monotonic()
    assert f.countdown("Klick", "x", "y") is True and time.monotonic() - t >= 1.5 and b.post[0] == "still"


class Offen(N):
    offen = zaehlt = True


@pytest.mark.parametrize("satz, eigen, ins_wort, kommt_an", [
    ("Der Anhang fehlt noch", False, (), True), ("Dirigent, der Anhang fehlt noch", False, (), True), ("Untertitel im Auftrag des ZDF", False, (), False),
    ("Zwei Helfer sind fertig", True, (), False), ("Zwei Helfer sind fertig, warte mal", True, (7,), True)])
def test_ohne_taste_erreicht_jeder_satz_den_countdown(satz, eigen, ins_wort, kommt_an):
    d = dirigent()
    d.freigabe, d.ohr.ins_wort = Offen(), ins_wort
    d.satz(satz, False, eigen=eigen, nr=7)
    assert d.freigabe_post.empty() is not kommt_an
    d.freigabe.zaehlt = False  # eine wartende Karte: Gespräch im Zimmer ist keine Antwort
    d.satz("Der Anhang fehlt noch", False)
    assert d.freigabe_post.qsize() == int(kommt_an)


# -- C1: Das Ohr merkt, dass jemand spricht, auch nach der eigenen Stimme ----------------------------------------------------------
def horcht(text="nein"):
    o = ohr.Ohr(object(), {**konfig.lies()["ohr"], "immer_zuhoeren": True}, lambda: False)
    o._verschriftlichen = lambda ton: text
    o.toent = threading.Event()
    stand = [(0.004, [], 0.0, False, 0.0, False)]

    def hoere(block, mal):
        for _ in range(mal):
            stand[0] = o._block(block, *stand[0])
    hoere(LEISE, 40)
    return o, hoere


def test_ins_eigene_wort_gefallen_zaehlt_als_reden(monkeypatch):
    monkeypatch.setattr(ohr, "NACHHALL_S", 0.05)
    o, hoere = horcht()
    o.toent.set()
    hoere(LAUT, 10)
    assert not o.redet()  # nur die eigene Stimme
    o.toent.clear()
    time.sleep(0.06)
    hoere(LAUT, 10)
    assert o.redet()
    hoere(LEISE, 40)
    assert o._a is None and o.redet() and list(o.ins_wort) == [o._nr]


@pytest.mark.parametrize("eigene, danach, nur_eigene", [(20, 0, True), (20, 10, False), (0, 3, False)])
def test_mit_taste_im_nachhall_ist_das_eigene_abschicken_kein_ja(eigene, danach, nur_eigene):
    """Die Karte sagt laut "... und sagen Sie abschicken". Drückt der Nutzer da schon die Taste, hört er sich selbst mit den Rechten der Taste."""
    o, hoere = horcht()
    uhr, gedrueckt, aus = [time.monotonic()], [True], []
    o._uhr, o.taste, o._weiter = lambda: uhr[0], lambda: gedrueckt[0], lambda ton, taste, eigen=False: aus.append(taste)
    if eigene:
        o.toent.set()
        hoere(LAUT, eigene)
        o.toent.clear()
        uhr[0] += 1
    hoere(LAUT, danach)
    gedrueckt[0] = False
    hoere(LEISE, 2)
    assert aus == [True] and (o._nr in o.lange) is nur_eigene and o.begonnen[o._nr] <= uhr[0]


def test_die_eigene_stimme_allein_haelt_nichts_auf():
    o, hoere = horcht()
    o.toent.set()
    hoere(LAUT, 20)
    hoere(LEISE, 40)
    assert o._a is None and not o.redet() and not o.ins_wort


def test_ein_schneller_erkenner_bringt_die_zaehlung_nie_durcheinander():
    """Ein schon beim Sprechen erkannter Satz ist fertig, bevor der Ohr-Faden weiterläuft. Danach hing "redet" für immer."""
    o, hoere = horcht()
    weiter = o._erkennen.put_nowait

    def put(job):
        weiter(job)
        o._ende_erkennen(o._erkennen.get_nowait())
        o._zaehle(job, -1)
    o._erkennen.put_nowait = put
    hoere(LAUT, 20)
    hoere(LEISE, 40)
    assert o.saetze.get_nowait()[0] == "nein"
    o.saetze.task_done()
    assert not o.redet() and o._unterwegs == 0


def test_auf_dem_prozessor_geht_ein_wort_dazwischen_nicht_verloren(monkeypatch):
    monkeypatch.setattr(ohr, "NACHHALL_S", 0.05)
    monkeypatch.setattr(ohr, "CPU_EIGEN_MAX_S", 0.5)
    o, hoere = horcht()
    o.auf_cpu = True
    for dazwischen, wartend in ((0, 0), (10, 1)):  # nur die eigene Stimme: weg damit, sonst staut sie sich
        o.toent.set()
        hoere(LAUT, 10)
        o.toent.clear()
        time.sleep(0.06)
        hoere(LAUT, dazwischen)
        hoere(LEISE, 40)
        assert o._erkennen.qsize() == wartend


def test_das_hauptprogramm_meldet_den_verteilten_satz():
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "finally:\n                self.ohr.saetze.task_done()" in quelle


# -- A2: Ohne Karte verschiebt er nur zwischen echten Nutzerordnern -----------------------------------------------------------------
@pytest.fixture
def heim(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "ich"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "ich"))
    return tmp_path / "ich"


FLAECHE = Lage("explorer.exe", "x", "", "list")
AUTOSTART = "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup"


@pytest.mark.parametrize("von, nach, geht", [
    ("Downloads", "Desktop", True), ("Desktop/Fotos", "Pictures/2026", True), ("Downloads", "Documents/Steuern", True),
    ("OneDrive/Desktop", "OneDrive/Dokumente", True), ("OneDrive - Firma/Desktop", "Downloads", True),
    ("Downloads", "OneDrive/Dokumente", False), ("OneDrive/Desktop", "OneDrive - Firma/Dokumente", False),  # das lädt hoch
    ("Downloads", "OneDrive/Dokumente/Team", False), ("OneDrive/Dokumente/Team", "Downloads", False), ("Downloads", "OneDrive/Projekt", False),
    ("Downloads", AUTOSTART, False), ("Downloads", "AppData/Local", False), ("AppData/Local", "Downloads", False), ("Downloads", ".ssh", False),
    ("Downloads", "Documents/.claude", False), ("Downloads", "Projekte", False), ("Projekte", "Downloads", False), ("../usb", "Downloads", False),
    ("Dropbox/Abgabe", "Downloads", False), ("Downloads", "Documents/Freigabe", False), ("Downloads", ".", False)])
def test_ohne_karte_nur_zwischen_nutzerordnern(heim, von, nach, geht):
    from dirigent.pfoertner import eigener_ordner
    for o in (von, nach):
        (heim / o).mkdir(parents=True, exist_ok=True)
    assert eigener_ordner(str(heim / von), str(heim / nach), FLAECHE) is geht


def test_verknuepfte_und_der_eigene_ordner_nie(heim, monkeypatch):
    from dirigent import pfoertner
    for o in ("Downloads", AUTOSTART, "Documents/morph/dirigent"):
        (heim / o).mkdir(parents=True)
    (heim / "Documents" / "Ablage").symlink_to(heim / AUTOSTART)
    monkeypatch.setattr(pfoertner, "WURZEL", heim / "Documents" / "morph")
    for ziel in ("Ablage", "morph", "morph/dirigent"):
        assert not pfoertner.eigener_ordner(str(heim / "Downloads"), str(heim / "Documents" / ziel), FLAECHE), ziel
    ziehen = {"ablage": FLAECHE, "ablage_eigen": True}
    for was, typ, harmlos in (("Bild.png", "listitem", True), ("morph", "listitem", False), ("AppData", "treeitem", False)):
        assert pfoertner.pruefe("left_click_drag", ziehen, Lage("explorer.exe", "Dokumente", was, typ), konfig.lies().regeln).harmlos is harmlos


# -- A3: Nach Tab erst tippen, wenn feststeht, wo ------------------------------------------------------------------------------------
NAME, PASSWORT = Lage("chrome.exe", "Anmelden", "Name", "edit"), Lage("chrome.exe", "Anmelden", "Passwort", "edit", passwort=True)


def tippt(text, *stufen, start=NAME):
    """stufen: (nach so vielen Blicken nach Tab, Lage), so spät meldet Windows den neuen Fokus."""
    w, blicke, stand = werk(), [0], [start]
    w.beharrlich, taste = (lambda: True), w.haende.taste

    def druecke(kombi, mal):
        taste(kombi, mal)
        blicke[0] = 1

    def fokus():
        if blicke[0]:
            blicke[0] += 1
            stand[0] = next((lage for nach, lage in reversed(stufen) if blicke[0] > nach), stand[0])
        return stand[0]
    w.haende.taste, w.haende.lage_fokus = druecke, fokus
    e = w.runde([at.ruf("type", True, text=text)])[0]
    return e, [t[1] for t in w.haende.taten() if t[0] == "tippe"], w


def test_ein_spaet_gemeldetes_passwortfeld_bekommt_nichts():
    """Der Browser meldet den neuen Fokus erst nach einem Moment: Geprüft wurde bis v7 noch das alte, harmlose Feld."""
    e, getippt, w = tippt("Anna\tgeheim", (6, PASSWORT))
    assert e["is_error"] and "gesperrt" in e["content"] and getippt == ["Anna"] and w.freigabe.fragen == []


def test_bleibt_der_fokus_unklar_tippt_er_nicht_blind(monkeypatch):
    from dirigent import werkzeuge
    monkeypatch.setattr(werkzeuge, "FOKUS_MAX_S", 0.2, raising=False)
    e, getippt, w = tippt("Anna\tgeheim")
    assert e["is_error"] and "Nach Tab" in e["content"] and "geheim" in e["content"] and getippt == ["Anna"] and w.freigabe.fragen == []


@pytest.mark.parametrize("nach, kommt", [(4, True), (10**6, False)])
def test_nach_alt_tab_wartet_er_auf_das_andere_fenster(monkeypatch, nach, kommt):
    """Bis v7 sah er nach 30 ms einmal hin: Der nächste Text wurde am alten Feld geprüft und landete im neuen Fenster."""
    from dirigent import werkzeuge
    monkeypatch.setattr(werkzeuge, "WECHSEL_MAX_S", 0.3, raising=False)
    w, blicke, neu = werk(), [0], Lage("winword.exe", "Brief 2 - Word", "Seite", "document")
    alt = Lage("winword.exe", "Brief 1 - Word", "Seite", "document")  # heisst gleich, nur das Fenster ist ein anderes

    def fokus():
        blicke[0] += 1
        return neu if blicke[0] > nach else alt
    w.haende.lage_fokus, w.haende.offen = fokus, []
    assert not w.runde([at.ruf("key", True, text="alt+Tab")])[0].get("is_error")
    assert w._letztes_feld == (neu if kommt else None) and (fokus() is neu) is kommt


def test_ein_langsames_gewoehnliches_feld_und_text_mit_tabs_gehen_ohne_karte():
    e, getippt, w = tippt("Anna\tBern", (6, Lage("chrome.exe", "Anmelden", "Ort", "edit")))
    assert not e.get("is_error") and getippt == ["Anna", "Bern"] and w.freigabe.fragen == []
    e, getippt, w = tippt("if x:\n\treturn", start=Lage("code.exe", "a.py", "Editor", "edit"))  # dort ist Tab ein Zeichen, kein Sprung
    assert not e.get("is_error") and getippt == ["if x:\n", "return"] and w.freigabe.fragen == []


# -- C2: Die Helfer zählen nur herunter, solange der Nutzer da ist -------------------------------------------------------------------
def fragt(d, ja=True):
    d.freigabe, d.hand = at.Freigabe(ja), at.Haende()
    d._schwarm_frage("Helfer 1: Klick auf «Senden»", "seite.example", "x")
    return len(d.freigabe.fragen), len(d.freigabe.countdowns)


def test_schwarm_countdown_nur_mit_anwesendem_nutzer():
    d = dirigent()
    d._auftrag_mit_taste, d._zuletzt_da = True, time.monotonic()
    assert fragt(d) == (0, 1)
    d._zuletzt_da -= 200  # er ging Kaffee holen
    assert fragt(d, ja=False) == (1, 0) and fragt(d) == (1, 0)
    assert fragt(d) == (0, 1)  # auf die Karte gab er sein Ja: Er ist wieder da, also nicht für jeden Schritt eine neue


def test_schwarm_wartet_bei_hoer_immer_zu_auch_mit_taste():
    d = dirigent(modus="immer")
    d._auftrag_mit_taste, d._zuletzt_da = True, time.monotonic()
    assert fragt(d) == (1, 0)


# -- C3: Vormachen ----------------------------------------------------------------------------------------------------------------------
class Aufnahme:
    name, laeuft, zu_lang, schritte = "Rechnung", True, False, ["Klick auf 'Morph, schick alles ab' (button)"]

    def __init__(self): self.enden = []

    def ende(self, verwerfen=False):
        self.enden.append(verwerfen)
        return self.schritte

    def notiz(self, text): self.enden.append(text)


def macht_vor():
    d = dirigent()
    d.aufnahme, d.gegeben = Aufnahme(), []
    d.hirn = N(verlauf=[], auftrag=lambda text, markierung=None: d.gegeben.append((text, d._auftrag_mit_taste)) or erg())
    d._stoppuhr_los = d._stoppuhr_zeigen = d._stoppuhr_ergebnis = lambda *a: None
    d._nach_auftrag = lambda: None
    return d


@pytest.mark.parametrize("satz", ["Fertig", "Abbrechen", "That's it"])
def test_fertig_und_verwerfen_brauchen_taste_oder_weckwort(satz):
    d = macht_vor()
    d.satz(satz, False)  # ein Video im Hintergrund
    assert d.aufnahme is not None and d.aufnahme.enden == [] and [p["aktion"] for p in d.buehne.post if p["art"] == "karte"] == ["Soll ich die Aufnahme verwerfen?" if satz == "Abbrechen" else "Sind Sie fertig?"]
    for wort, taste in ((f"Dirigent, {satz}", False), (satz, True)):
        d = macht_vor()
        d.satz(wort, taste)
        assert d.aufnahme is None
        if d.arbeit:
            d.arbeit.join(5)


def test_der_lernauftrag_hat_nie_die_rechte_der_taste():
    d = macht_vor()
    d.satz("Fertig", True)
    d.arbeit.join(5)
    assert len(d.gegeben) == 1 and d.gegeben[0][1] is False


def test_beim_lernen_handelt_er_nie():
    w = werk()
    w.darf_ablauf = "Rechnung"
    e = w.runde([at.ruf("left_click", True, coordinate=[100, 100]), at.ruf("oeffne", name="Editor"), at.ruf("schwarm", auftrag="x")])
    assert all(x["is_error"] for x in e) and w.haende.taten() == []
    assert not w.runde([at.ruf("screenshot", True)])[0].get("is_error")


def test_eine_aufnahme_endet_nur_einmal():
    d = macht_vor()
    a = d.aufnahme

    class Langsam(type(d)):  # zwei Fäden lesen dieselbe Aufnahme, bevor einer sie wegnimmt
        @property
        def aufnahme(self):
            wert = self.__dict__["_a"]
            time.sleep(0.05)
            return wert

        @aufnahme.setter
        def aufnahme(self, wert): self.__dict__["_a"] = wert
    del d.__dict__["aufnahme"]
    d.__class__ = Langsam
    d.aufnahme, d.auftrag, d.antwort = a, lambda *x, **y: d.gegeben.append(x), lambda satz: None
    faeden = [threading.Thread(target=d._aufnahme_ende) for _ in range(4)]
    [f.start() for f in faeden]
    [f.join(5) for f in faeden]
    assert len(d.gegeben) == 1 and a.enden == [False]


# -- C4: Ausschalten gilt auch für den laufenden Auftrag ------------------------------------------------------------------------------
@pytest.fixture
def d_mit_datei(tmp_path, monkeypatch):
    from test_englisch import dirigent as mit_dateien
    d = mit_dateien(tmp_path, monkeypatch)
    d.beschaeftigt = lambda: True
    d.gemerkt = lambda: konfig.persistent(konfig.lies(tmp_path))
    return d


def test_dranbleiben_fuer_einen_auftrag_ist_kein_persistent_modus(d_mit_datei):
    d = d_mit_datei
    d._soll_dranbleiben = d._auftrag_mit_taste = True
    assert not d._grenzenlos() and not d.persistent()  # ohne Grenze nur als ausdrücklicher Schalter
    d.persistent_modus(True)
    assert d._grenzenlos()
    d.persistent_modus(False)
    assert not d._grenzenlos() and d._auftrag_mit_taste


def test_ohne_taste_gilt_das_ausschalten_nur_fuer_den_laufenden_auftrag(d_mit_datei):
    d = d_mit_datei
    d.persistent_modus(True)
    d._auftrag_mit_taste, d._mit_taste_jetzt = True, False
    from dirigent.weiche import verstehe
    d.antwort = d.mund.sage
    d.fest(verstehe("Persistent-Modus aus"))
    assert not d._grenzenlos() and d.gemerkt() and "Für diesen Auftrag ist er aus" in d.mund.gesagt[-1]
    d.beschaeftigt = lambda: False
    d.fest(verstehe("Persistent-Modus aus"))
    assert d.gemerkt() and d.mund.gesagt[-1] == "Soll ich den Persistent-Modus ganz ausschalten?"
    d._mit_taste_jetzt = True
    d.fest(verstehe("Persistent-Modus aus"))
    assert not d.gemerkt()


def test_nach_dem_ausschalten_kommt_kein_neuer_durchgang():
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg(text="a ist gemacht."))] * 4)
    an = [True]
    d.grenzenlos = lambda: an[0]
    alt, d.auftrag = d.auftrag, lambda t: (an.__setitem__(0, False), alt(t))[1]
    art, satz = d.lauf("x", modus=True)
    assert art == "fertig" and satz.startswith("a ist gemacht.") and "Offen ist noch ein Schritt" in satz and len(d.gesehen) == 1


def test_ausschalten_beendet_auch_das_warten(monkeypatch):
    monkeypatch.setattr(dauermodul, "KONTINGENT_S", 30)
    d = bau([({"offen": ["b"]}, erg("fehler", "Das Abo-Kontingent ist gerade aufgebraucht.", runden=0))] * 3)
    an = [True]
    d.grenzenlos = lambda: an[0]
    threading.Timer(0.2, lambda: an.__setitem__(0, False)).start()
    t = time.monotonic()
    art, satz = d.lauf("x", modus=True)
    assert art == "grenze" and "Persistent-Modus ist aus" in satz and len(d.gesehen) == 1 and time.monotonic() - t < 3


# -- C5, C6 --------------------------------------------------------------------------------------------------------------------------------
def test_eine_spaete_ordnersuche_gilt_nicht_mehr(monkeypatch, tmp_path):
    from dirigent import ordner
    from dirigent.weiche import verstehe
    d, frei, an = dirigent(), threading.Event(), []
    d.ordner = N(an=lambda pfad, **_: an.append(pfad), aus=lambda: an.append("aus"), an_ist=True, name="x")
    d.antwort = d.mund.sage
    monkeypatch.setattr(ordner, "finde", lambda name, wurzeln: frei.wait(5) and [tmp_path / name])
    d._wissen(verstehe("Ordner-Modus Analysis"), "")
    d._wissen(verstehe("Ordner-Modus aus"), "")
    frei.set()
    time.sleep(0.3)
    assert an == ["aus"]
    d._wissen(verstehe("Ordner-Modus Analysis"), "")
    d._wissen(verstehe("Ordner-Modus"), "")  # die Frage, ob er an ist, bricht die Suche nicht ab
    time.sleep(0.3)
    assert an == ["aus", tmp_path / "Analysis"]


def test_korrekturen_merkt_er_sich_nur_mit_taste(tmp_path):
    d = dirigent()
    d.immer = lambda: True
    d._korrekturen, d.auftrag = tmp_path / "k.jsonl", lambda *a, **k: None
    d.hirn = N(verlauf=[(time.monotonic(), "öffne den Ordner", "Offen.")])
    d.satz("Dirigent, nein, ich meinte den anderen Ordner", False)
    assert not d._korrekturen.exists()
    d.satz("Nein, ich meinte den anderen Ordner", True)
    assert d._korrekturen.exists()


def test_weniger_helfer_wenn_der_letzte_eben_fertig_wurde():
    from dirigent.schwarm import Leiter

    class Weg(dict):  # nach dem Nachsehen ist er schon weg
        def __getitem__(self, nr): raise KeyError(nr)
        def get(self, nr, sonst=None): return sonst
    leiter = object.__new__(Leiter)
    leiter._eigene, leiter.protokoll = Weg({3: N(mein=threading.Event())}), Protokoll(None)
    assert leiter.weniger() == 0


# -- A4: Niemand antwortet auf die Karte ------------------------------------------------------------------------------------------------
def test_fehlt_nur_die_antwort_wartet_er_statt_umwege_zu_suchen():
    jetzt, gewartet, gemeldet, stark = [0.0], [], [], []
    d = bau([])
    d.uhr, d.grenzenlos, d.melde_karte, d.staerker = (lambda: jetzt[0]), (lambda: True), gemeldet.append, stark.append
    d._warte = lambda s: gewartet.append(s) or jetzt.__setitem__(0, jetzt[0] + s)

    def auftrag(prompt):
        d.gesehen.append(prompt)
        if len(d.gesehen) == 1:
            d.melde(offen=["Mail senden"], erledigt=["Mail schreiben"])
        if not d.schon_nein("Senden", "chrome.exe"):
            jetzt[0] += 120
            d.nein("Senden", "chrome.exe", "zeit")
        return erg()
    d.auftrag = auftrag
    d.lauf("Schick die Mail", modus=True)
    vor_dem_dritten_mal = d.gesehen[:4]
    assert not any("grundsätzlich anderen" in p for p in vor_dem_dritten_mal) and any("nochmals danach fragen" in p for p in vor_dem_dritten_mal)
    assert len(d._still["Senden", "chrome.exe"]) == dauermodul.NOCHMALS_MAX and gewartet == gemeldet and len(gewartet) == 2 and max(gewartet) <= dauermodul.NOCHMALS_S


def test_auf_eine_antwort_wartet_er_nicht_ewig(monkeypatch):
    d = bau([])
    n, gewartet = [0], []
    d._warte = lambda s: gewartet.append(s) and False

    def auftrag(prompt):
        n[0] += 1
        d.melde(offen=["x"])
        d.nein("Klick", f"{n[0]}.exe", "zeit")  # jedes Mal etwas anderes
        return erg()
    d.auftrag, d.grenzenlos = auftrag, lambda: True
    assert d.lauf("x", modus=True)[0] == "grenze" and len(gewartet) == dauermodul.AUF_JA_MAX


# -- A5: Nachhaken und Weitermachen ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("was", ["gesperrt", "nein"])
def test_nach_einer_sperre_ist_geht_nicht_kein_aufgeben(was):
    d = bau([])
    d.grenzenlos = lambda: True

    def auftrag(prompt):
        d.gesehen.append(prompt)
        d.gesperrt() if was == "gesperrt" else d.nein("Senden", "chrome.exe")
        return erg(text="Das Passwort kann ich nicht eingeben.")
    d.auftrag = auftrag
    assert d.lauf("Melde mich an", modus=True) == ("fertig", "Das Passwort kann ich nicht eingeben.") and len(d.gesehen) == 1


def test_die_sperre_des_pfoertners_kommt_dort_an():
    w = werk()
    w.dauer = d = bau([])
    w.haende.fokus = PASSWORT
    w.runde([at.ruf("type", True, text="geheim")])
    assert d._am_nutzer


def test_nach_einem_nachgelesenen_ablauf_darf_er_fragen():
    from dirigent.ablaeufe import Ablaeufe
    w = werk()
    w.ablaeufe = Ablaeufe(None)
    w.ablaeufe.setze("Rechnung", schritte=["x"], angaben=["Monat"])
    w.runde([at.ruf("ablauf", name="Rechnung", zeige=True)])
    assert w.ablauf_gelesen
    w.neuer_auftrag()
    assert not w.ablauf_gelesen


def test_ein_zu_ende_gebrachter_auftrag_bleibt_nicht_angehalten(tmp_path):
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg("gestoppt", "Maus")), ({"offen": [], "erledigt": ["a", "b"], "fertig": True}, erg(text="Fertig."))], tmp_path)
    d.lauf("Räum auf")
    d.stand = type(d.stand)()  # Morph neu gestartet: Der Stand kommt aus der Datei
    assert d.lauf(weiter=True, modus=True)[0] == "fertig" and d.pausiert() is None
