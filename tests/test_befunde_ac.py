"""Befunde der Gegenprüfung vom 22.12., Teile A und C: Countdown, Persistent-Modus, Vormachen, Schwarm."""
import queue
import threading
import time
from types import SimpleNamespace as N

import numpy as np
import pytest

import attrappen as at
from morph.tasks import long_task as dauermodul
from morph.common import configuration
from morph.audio import hearing
from morph.safety.approval_card import ApprovalCard
from morph.safety.gatekeeper import Target
from morph.common.event_log import EventLog
from test_countdown import karte, redet_von_bis
from test_dauer import bau, erg
from test_kern import bau as werk
from test_weckwort_countdown import dirigent
from platform_support import link_folder  # noqa: E402
from program_parts import main_code  # noqa: E402

LEISE, LAUT = np.full(480, 0.001, "float32"), np.full(480, 0.2, "float32")


# -- A1: Der Countdown läuft nie über einen Satz hinweg ------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Ja, schick das an Tom", "Da fehlt noch der Anhang", "Und dann hat sie gesagt, wir treffen uns morgen", "That is for Anna and not for him", "Das"])
def test_jeder_verstaendliche_satz_haelt_den_countdown_an(satz):
    assert karte([(0.1, satz, False)])[0] is False


@pytest.mark.parametrize("satz", ["Das ist die falsche Datei", "Falsches Fenster"])
def test_falsch_gebeugt_bricht_ab(satz):
    ja, sekunden, f, _ = karte([(0.1, satz, False)])
    assert ja is False and sekunden < 0.5 and not f.had_to_wait


def test_die_bedenkzeit_endet_nie_mitten_im_reden(monkeypatch):
    from morph.safety import approval_card
    monkeypatch.setattr(approval_card, "TALK_MAX_S", 0.4)
    ja, _, f, _ = karte([(0.1, "abschicken", True)], redet=lambda: True, warten_s=0.6, bedenkzeit=True)
    assert ja is False and f.had_to_wait and f.reason == "zeit"
    assert karte([(0.1, "abschicken", True), (1.8, "abschicken", True)], redet=lambda: True, warten_s=2, bedenkzeit=True)[0] is True  # sein zweites Ja gilt, auch wenn der Fernseher läuft


def test_der_countdown_beginnt_erst_wenn_die_eigene_stimme_schweigt():
    m = at.Mund()
    m.speaking = threading.Event()
    m.speaking.set()
    hallt = [True]
    f = ApprovalCard(b := at.Buehne(), m, queue.Queue(), lambda: False, threading.Event(), 1, 1, EventLog(None), countdown_s=1, echoes=lambda: hallt[0])
    threading.Timer(0.3, m.speaking.clear).start()
    threading.Timer(0.5, lambda: (b.post.append("still"), hallt.__setitem__(0, False))).start()  # erst jetzt ist auch der Nachhall weg
    t = time.monotonic()
    assert f.countdown("Klick", "x", "y") is True and time.monotonic() - t >= 1.5 and b.post[0] == "still"


class Offen(N):
    open = counting = True


@pytest.mark.parametrize("satz, eigen, ins_wort, kommt_an", [
    ("Der Anhang fehlt noch", False, (), True), ("Dirigent, der Anhang fehlt noch", False, (), True), ("Untertitel im Auftrag des ZDF", False, (), False),
    ("Zwei Helfer sind fertig", True, (), False), ("Zwei Helfer sind fertig, warte mal", True, (7,), True)])
def test_ohne_taste_erreicht_jeder_satz_den_countdown(satz, eigen, ins_wort, kommt_an):
    d = dirigent()
    d.approval_card, d.ear.spoken_over = Offen(), ins_wort
    d.take_sentence(satz, False, own=eigen, number=7)
    assert d.card_mail.empty() is not kommt_an
    d.approval_card.counting = False  # eine wartende Karte: Gespräch im Zimmer ist keine Antwort
    d.take_sentence("Der Anhang fehlt noch", False)
    assert d.card_mail.qsize() == int(kommt_an)


# -- C1: Das Ohr merkt, dass jemand spricht, auch nach der eigenen Stimme ----------------------------------------------------------
def horcht(text="nein"):
    o = hearing.Ear(object(), {**configuration.read()["ohr"], "immer_zuhoeren": True}, lambda: False)
    o._transcribe = lambda ton: text
    o.sounding = threading.Event()
    stand = [(0.004, [], 0.0, False, 0.0, False)]

    def hoere(block, mal):
        for _ in range(mal):
            stand[0] = o._take_block(block, *stand[0])
    hoere(LEISE, 40)
    return o, hoere


def test_ins_eigene_wort_gefallen_zaehlt_als_reden(monkeypatch):
    monkeypatch.setattr(hearing, "ECHO_S", 0.05)
    o, hoere = horcht()
    o.sounding.set()
    hoere(LAUT, 10)
    assert not o.talking()  # nur die eigene Stimme
    o.sounding.clear()
    time.sleep(0.06)
    hoere(LAUT, 10)
    assert o.talking()
    hoere(LEISE, 40)
    assert o._recording is None and o.talking() and list(o.spoken_over) == [o._number]


@pytest.mark.parametrize("eigene, danach, nur_eigene", [(20, 0, True), (20, 10, False), (0, 3, False)])
def test_mit_taste_im_nachhall_ist_das_eigene_abschicken_kein_ja(eigene, danach, nur_eigene):
    """Die Karte sagt laut "... und sagen Sie abschicken". Drückt der Nutzer da schon die Taste, hört er sich selbst mit den Rechten der Taste."""
    o, hoere = horcht()
    uhr, gedrueckt, aus = [time.monotonic()], [True], []
    o._clock, o.key, o._hand_over = lambda: uhr[0], lambda: gedrueckt[0], lambda ton, taste, eigen=False: aus.append(taste)
    if eigene:
        o.sounding.set()
        hoere(LAUT, eigene)
        o.sounding.clear()
        uhr[0] += 1
    hoere(LAUT, danach)
    gedrueckt[0] = False
    hoere(LEISE, 2)
    assert aus == [True] and (o._number in o.without_key_rights) is nur_eigene and o.began_at[o._number] <= uhr[0]


def test_die_eigene_stimme_allein_haelt_nichts_auf():
    o, hoere = horcht()
    o.sounding.set()
    hoere(LAUT, 20)
    hoere(LEISE, 40)
    assert o._recording is None and not o.talking() and not o.spoken_over


def test_ein_schneller_erkenner_bringt_die_zaehlung_nie_durcheinander():
    """Ein schon beim Sprechen erkannter Satz ist fertig, bevor der Ohr-Faden weiterläuft. Danach hing "redet" für immer."""
    o, hoere = horcht()
    weiter = o._to_recognise.put_nowait

    def put(job):
        weiter(job)
        o._recognise_end(o._to_recognise.get_nowait())
        o._count(job, -1)
    o._to_recognise.put_nowait = put
    hoere(LAUT, 20)
    hoere(LEISE, 40)
    assert o.sentences.get_nowait()[0] == "nein"
    o.sentences.task_done()
    assert not o.talking() and o._on_the_way == 0


def test_auf_dem_prozessor_geht_ein_wort_dazwischen_nicht_verloren(monkeypatch):
    monkeypatch.setattr(hearing, "ECHO_S", 0.05)
    monkeypatch.setattr(hearing, "CPU_OWN_MAX_S", 0.5)
    o, hoere = horcht()
    o.on_cpu = True
    for dazwischen, wartend in ((0, 0), (10, 1)):  # nur die eigene Stimme: weg damit, sonst staut sie sich
        o.sounding.set()
        hoere(LAUT, 10)
        o.sounding.clear()
        time.sleep(0.06)
        hoere(LAUT, dazwischen)
        hoere(LEISE, 40)
        assert o._to_recognise.qsize() == wartend


def test_das_hauptprogramm_meldet_den_verteilten_satz():
    assert "finally:\n            ear.sentences.task_done()" in main_code()


# -- A2: Ohne Karte verschiebt er nur zwischen echten Nutzerordnern -----------------------------------------------------------------
@pytest.fixture
def heim(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "ich"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "ich"))
    return tmp_path / "ich"


FLAECHE = Target("explorer.exe", "x", "", "list")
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
    from morph.safety.gatekeeper import moves_within_own_folders
    for o in (von, nach):
        (heim / o).mkdir(parents=True, exist_ok=True)
    assert moves_within_own_folders(str(heim / von), str(heim / nach), FLAECHE) is geht


def test_verknuepfte_und_der_eigene_ordner_nie(heim, monkeypatch):
    from morph.safety import gatekeeper
    for o in ("Downloads", AUTOSTART, "Documents/morph/dirigent"):
        (heim / o).mkdir(parents=True)
    link_folder(heim / AUTOSTART, heim / "Documents" / "Ablage")
    monkeypatch.setattr(gatekeeper, "ROOT", heim / "Documents" / "morph")
    for ziel in ("Ablage", "morph", "morph/dirigent"):
        assert not gatekeeper.moves_within_own_folders(str(heim / "Downloads"), str(heim / "Documents" / ziel), FLAECHE), ziel
    ziehen = {"ablage": FLAECHE, "ablage_eigen": True}
    for was, typ, harmlos in (("Bild.png", "listitem", True), ("morph", "listitem", False), ("AppData", "treeitem", False)):
        assert gatekeeper.check("left_click_drag", ziehen, Target("explorer.exe", "Dokumente", was, typ), configuration.read().rules).harmless is harmlos


# -- A3: Nach Tab erst tippen, wenn feststeht, wo ------------------------------------------------------------------------------------
NAME, PASSWORT = Target("chrome.exe", "Anmelden", "Name", "edit"), Target("chrome.exe", "Anmelden", "Passwort", "edit", password=True)


def tippt(text, *stufen, start=NAME):
    """stufen: (nach so vielen Blicken nach Tab, Lage), so spät meldet Windows den neuen Fokus."""
    w, blicke, stand = werk(), [0], [start]
    w.brain.is_persistent, taste = (lambda: True), w.hands.key

    def druecke(kombi, mal):
        taste(kombi, mal)
        blicke[0] = 1

    def fokus():
        if blicke[0]:
            blicke[0] += 1
            stand[0] = next((lage for nach, lage in reversed(stufen) if blicke[0] > nach), stand[0])
        return stand[0]
    w.hands.key, w.hands.target_in_focus = druecke, fokus
    e = w.run_round([at.ruf("type", True, text=text)])[0]
    return e, [t[1] for t in w.hands.taten() if t[0] == "tippe"], w


def test_ein_spaet_gemeldetes_passwortfeld_bekommt_nichts():
    """Der Browser meldet den neuen Fokus erst nach einem Moment: Geprüft wurde bis v7 noch das alte, harmlose Feld."""
    e, getippt, w = tippt("Anna\tgeheim", (6, PASSWORT))
    assert e["is_error"] and "gesperrt" in e["content"] and getippt == ["Anna"] and w.approval_card.fragen == []


def test_bleibt_der_fokus_unklar_tippt_er_nicht_blind(monkeypatch):
    from morph.tools import text_entry
    monkeypatch.setattr(text_entry, "FOCUS_MAX_S", 0.2)
    e, getippt, w = tippt("Anna\tgeheim")
    assert e["is_error"] and "Nach Tab" in e["content"] and "geheim" in e["content"] and getippt == ["Anna"] and w.approval_card.fragen == []


@pytest.mark.parametrize("nach, kommt", [(4, True), (10**6, False)])
def test_nach_alt_tab_wartet_er_auf_das_andere_fenster(monkeypatch, nach, kommt):
    """Bis v7 sah er nach 30 ms einmal hin: Der nächste Text wurde am alten Feld geprüft und landete im neuen Fenster."""
    from morph.tools import text_entry
    monkeypatch.setattr(text_entry, "SWITCH_MAX_S", 0.3)
    w, blicke, neu = werk(), [0], Target("winword.exe", "Brief 2 - Word", "Seite", "document")
    alt = Target("winword.exe", "Brief 1 - Word", "Seite", "document")  # heisst gleich, nur das Fenster ist ein anderes

    def fokus():
        blicke[0] += 1
        return neu if blicke[0] > nach else alt
    w.hands.target_in_focus, w.hands.open = fokus, []
    assert not w.run_round([at.ruf("key", True, text="alt+Tab")])[0].get("is_error")
    assert w._last_field == (neu if kommt else None) and (fokus() is neu) is kommt


def test_ein_langsames_gewoehnliches_feld_und_text_mit_tabs_gehen_ohne_karte():
    e, getippt, w = tippt("Anna\tBern", (6, Target("chrome.exe", "Anmelden", "Ort", "edit")))
    assert not e.get("is_error") and getippt == ["Anna", "Bern"] and w.approval_card.fragen == []
    e, getippt, w = tippt("if x:\n\treturn", start=Target("code.exe", "a.py", "Editor", "edit"))  # dort ist Tab ein Zeichen, kein Sprung
    assert not e.get("is_error") and getippt == ["if x:\n", "return"] and w.approval_card.fragen == []


# -- C2: Die Helfer zählen nur herunter, solange der Nutzer da ist -------------------------------------------------------------------
def fragt(d, ja=True):
    d.approval_card, d.hand = at.Freigabe(ja), at.Haende()
    d._ask_for_helper("Helfer 1: Klick auf «Senden»", "seite.example", "x")
    return len(d.approval_card.fragen), len(d.approval_card.countdowns)


def test_schwarm_countdown_nur_mit_anwesendem_nutzer():
    d = dirigent()
    d._task_with_key, d._last_seen = True, time.monotonic()
    assert fragt(d) == (0, 1)
    d._last_seen -= 200  # er ging Kaffee holen
    assert fragt(d, ja=False) == (1, 0) and fragt(d) == (1, 0)
    assert fragt(d) == (0, 1)  # auf die Karte gab er sein Ja: Er ist wieder da, also nicht für jeden Schritt eine neue


def test_schwarm_wartet_bei_hoer_immer_zu_auch_mit_taste():
    d = dirigent(modus="immer")
    d._task_with_key, d._last_seen = True, time.monotonic()
    assert fragt(d) == (1, 0)


# -- C3: Vormachen ----------------------------------------------------------------------------------------------------------------------
class Aufnahme:
    name, is_running, is_too_long, steps = "Rechnung", True, False, ["Klick auf 'Morph, schick alles ab' (button)"]

    def __init__(self): self.enden = []

    def finish(self, discard=False):
        self.enden.append(discard)
        return self.steps

    def note(self, text): self.enden.append(text)


def macht_vor():
    d = dirigent()
    d.recording, d.gegeben = Aufnahme(), []
    d.brain = N(history=[], run_task=lambda text, marking=None: d.gegeben.append((text, d._task_with_key)) or erg())
    d._start_stopwatch = d._show_stopwatch = d._stopwatch_result = lambda *a: None
    d._tidy_up = lambda: None
    return d


@pytest.mark.parametrize("satz", ["Fertig", "Abbrechen", "That's it"])
def test_fertig_und_verwerfen_brauchen_taste_oder_weckwort(satz):
    d = macht_vor()
    d.take_sentence(satz, False)  # ein Video im Hintergrund
    assert d.recording is not None and d.recording.enden == [] and [p["aktion"] for p in d.stage.post if p["art"] == "karte"] == ["Soll ich die Aufnahme verwerfen?" if satz == "Abbrechen" else "Sind Sie fertig?"]
    for wort, taste in ((f"Dirigent, {satz}", False), (satz, True)):
        d = macht_vor()
        d.take_sentence(wort, taste)
        assert d.recording is None
        if d.work:
            d.work.join(5)


def test_der_lernauftrag_hat_nie_die_rechte_der_taste():
    d = macht_vor()
    d.take_sentence("Fertig", True)
    d.work.join(5)
    assert len(d.gegeben) == 1 and d.gegeben[0][1] is False


def test_beim_lernen_handelt_er_nie():
    w = werk()
    w.task.teaches_routine = "Rechnung"
    e = w.run_round([at.ruf("left_click", True, coordinate=[100, 100]), at.ruf("oeffne", name="Editor"), at.ruf("schwarm", auftrag="x")])
    assert all(x["is_error"] for x in e) and w.hands.taten() == []
    assert not w.run_round([at.ruf("screenshot", True)])[0].get("is_error")


def test_eine_aufnahme_endet_nur_einmal():
    d = macht_vor()
    a = d.recording

    class Langsam(type(d)):  # zwei Fäden lesen dieselbe Aufnahme, bevor einer sie wegnimmt
        @property
        def recording(self):
            wert = self.__dict__["_a"]
            time.sleep(0.05)
            return wert

        @recording.setter
        def recording(self, wert): self.__dict__["_a"] = wert
    del d.__dict__["recording"]
    d.__class__ = Langsam
    d.recording, d.run_task, d.reply = a, lambda *x, **y: d.gegeben.append(x), lambda sentence: None
    faeden = [threading.Thread(target=d._end_recording) for _ in range(4)]
    [f.start() for f in faeden]
    [f.join(5) for f in faeden]
    assert len(d.gegeben) == 1 and a.enden == [False]


# -- C4: Ausschalten gilt auch für den laufenden Auftrag ------------------------------------------------------------------------------
@pytest.fixture
def d_mit_datei(tmp_path, monkeypatch):
    from test_englisch import dirigent as mit_dateien
    d = mit_dateien(tmp_path, monkeypatch)
    d.is_busy = lambda: True
    d.gemerkt = lambda: configuration.is_persistent(configuration.read(tmp_path))
    return d


def test_dranbleiben_fuer_einen_auftrag_ist_kein_persistent_modus(d_mit_datei):
    d = d_mit_datei
    d._should_keep_at_it = d._task_with_key = True
    assert not d._without_limits() and not d.is_persistent()  # ohne Grenze nur als ausdrücklicher Schalter
    d.persistent_mode(True)
    assert d._without_limits()
    d.persistent_mode(False)
    assert not d._without_limits() and d._task_with_key


def test_ohne_taste_gilt_das_ausschalten_nur_fuer_den_laufenden_auftrag(d_mit_datei):
    d = d_mit_datei
    d.persistent_mode(True)
    d._task_with_key, d._with_key_now = True, False
    from morph.language.understanding import understand
    d.reply = d.voice.say
    d.run_fixed(understand("Persistent-Modus aus"))
    assert not d._without_limits() and d.gemerkt() and "Für diesen Auftrag ist er aus" in d.voice.said[-1]
    d.is_busy = lambda: False
    d.run_fixed(understand("Persistent-Modus aus"))
    assert d.gemerkt() and d.voice.said[-1] == "Soll ich den Persistent-Modus ganz ausschalten?"
    d._with_key_now = True
    d.run_fixed(understand("Persistent-Modus aus"))
    assert not d.gemerkt()


def test_nach_dem_ausschalten_kommt_kein_neuer_durchgang():
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg(text="a ist gemacht."))] * 4)
    an = [True]
    d.without_limits = lambda: an[0]
    alt, d.task = d.task, lambda t: (an.__setitem__(0, False), alt(t))[1]
    art, satz = d.run("x", persistent=True)
    assert art == "fertig" and satz.startswith("a ist gemacht.") and "Offen ist noch ein Schritt" in satz and len(d.seen) == 1


def test_ausschalten_beendet_auch_das_warten(monkeypatch):
    monkeypatch.setattr(dauermodul, "QUOTA_WAIT_S", 30)
    d = bau([({"offen": ["b"]}, erg("fehler", "Das Abo-Kontingent ist gerade aufgebraucht.", runden=0))] * 3)
    an = [True]
    d.without_limits = lambda: an[0]
    threading.Timer(0.2, lambda: an.__setitem__(0, False)).start()
    t = time.monotonic()
    art, satz = d.run("x", persistent=True)
    assert art == "grenze" and "Persistent-Modus ist aus" in satz and len(d.seen) == 1 and time.monotonic() - t < 3


# -- C5, C6 --------------------------------------------------------------------------------------------------------------------------------
def test_eine_spaete_ordnersuche_gilt_nicht_mehr(monkeypatch, tmp_path):
    from morph.content import documents
    from morph.language.understanding import understand
    d, frei, an = dirigent(), threading.Event(), []
    d.folder = N(open=lambda path, **_: an.append(path), close=lambda: an.append("aus"), is_open=True, name="x")
    d.reply = d.voice.say
    monkeypatch.setattr(documents, "find", lambda name, wurzeln: frei.wait(5) and [tmp_path / name])
    d._knowledge_command(understand("Ordner-Modus Analysis"), "")
    d._knowledge_command(understand("Ordner-Modus aus"), "")
    frei.set()
    time.sleep(0.3)
    assert an == ["aus"]
    d._knowledge_command(understand("Ordner-Modus Analysis"), "")
    d._knowledge_command(understand("Ordner-Modus"), "")  # die Frage, ob er an ist, bricht die Suche nicht ab
    time.sleep(0.3)
    assert an == ["aus", tmp_path / "Analysis"]


def test_korrekturen_merkt_er_sich_nur_mit_taste(tmp_path):
    d = dirigent()
    d.always_listens = lambda: True
    d._corrections, d.run_task = tmp_path / "k.jsonl", lambda *a, **k: None
    d.brain = N(history=[(time.monotonic(), "öffne den Ordner", "Offen.")])
    d.take_sentence("Dirigent, nein, ich meinte den anderen Ordner", False)
    assert not d._corrections.exists()
    d.take_sentence("Nein, ich meinte den anderen Ordner", True)
    assert d._corrections.exists()


def test_weniger_helfer_wenn_der_letzte_eben_fertig_wurde():
    from morph.helpers.swarm import Leader

    class Weg(dict):  # nach dem Nachsehen ist er schon weg
        def __getitem__(self, nr): raise KeyError(nr)
        def get(self, nr, sonst=None): return sonst
    leiter = object.__new__(Leader)
    leiter._own_stops, leiter.log = Weg({3: N(own=threading.Event())}), EventLog(None)
    assert leiter.one_less() == 0


# -- A4: Niemand antwortet auf die Karte ------------------------------------------------------------------------------------------------
def test_fehlt_nur_die_antwort_wartet_er_statt_umwege_zu_suchen():
    jetzt, gewartet, gemeldet, stark = [0.0], [], [], []
    d = bau([])
    d.clock, d.without_limits, d.report_card_wait, d.think_harder = (lambda: jetzt[0]), (lambda: True), gemeldet.append, stark.append
    d._wait = lambda seconds: gewartet.append(seconds) or jetzt.__setitem__(0, jetzt[0] + seconds)

    def auftrag(prompt):
        d.seen.append(prompt)
        if len(d.seen) == 1:
            d.report(offen=["Mail senden"], erledigt=["Mail schreiben"])
        if not d.already_refused("Senden", "chrome.exe"):
            jetzt[0] += 120
            d.refuse("Senden", "chrome.exe", "zeit")
        return erg()
    d.task = auftrag
    d.run("Schick die Mail", persistent=True)
    vor_dem_dritten_mal = d.seen[:4]
    assert not any("grundsätzlich anderen" in p for p in vor_dem_dritten_mal) and any("nochmals danach fragen" in p for p in vor_dem_dritten_mal)
    assert len(d._unanswered["Senden", "chrome.exe"]) == dauermodul.MAX_ASKS and gewartet == gemeldet and len(gewartet) == 2 and max(gewartet) <= dauermodul.ASK_AGAIN_S


def test_auf_eine_antwort_wartet_er_nicht_ewig(monkeypatch):
    d = bau([])
    n, gewartet = [0], []
    d._wait = lambda seconds: gewartet.append(seconds) and False

    def auftrag(prompt):
        n[0] += 1
        d.report(offen=["x"])
        d.refuse("Klick", f"{n[0]}.exe", "zeit")  # jedes Mal etwas anderes
        return erg()
    d.task, d.without_limits = auftrag, lambda: True
    assert d.run("x", persistent=True)[0] == "grenze" and len(gewartet) == dauermodul.MAX_CARD_WAITS


# -- A5: Nachhaken und Weitermachen ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("was", ["gesperrt", "nein"])
def test_nach_einer_sperre_ist_geht_nicht_kein_aufgeben(was):
    d = bau([])
    d.without_limits = lambda: True

    def auftrag(prompt):
        d.seen.append(prompt)
        d.was_blocked() if was == "gesperrt" else d.refuse("Senden", "chrome.exe")
        return erg(text="Das Passwort kann ich nicht eingeben.")
    d.task = auftrag
    assert d.run("Melde mich an", persistent=True) == ("fertig", "Das Passwort kann ich nicht eingeben.") and len(d.seen) == 1


def test_die_sperre_des_pfoertners_kommt_dort_an():
    w = werk()
    w.features.long_task = d = bau([])
    w.hands.fokus = PASSWORT
    w.run_round([at.ruf("type", True, text="geheim")])
    assert d._up_to_user


def test_nach_einem_nachgelesenen_ablauf_darf_er_fragen():
    from morph.tasks.learned_routines import LearnedRoutines
    w = werk()
    w.features.routines = LearnedRoutines(None)
    w.features.routines.store("Rechnung", steps=["x"], details=["Monat"])
    w.run_round([at.ruf("ablauf", name="Rechnung", zeige=True)])
    assert w.read_routine
    w.new_task()
    assert not w.read_routine


def test_ein_zu_ende_gebrachter_auftrag_bleibt_nicht_angehalten(tmp_path):
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg("gestoppt", "Maus")), ({"offen": [], "erledigt": ["a", "b"], "fertig": True}, erg(text="Fertig."))], tmp_path)
    d.run("Räum auf")
    d.progress = type(d.progress)()  # Morph neu gestartet: Der Stand kommt aus der Datei
    assert d.run(go_on=True, persistent=True)[0] == "fertig" and d.paused() is None
