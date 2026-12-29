"""Ein Ja für einen ganzen Ablauf: zuerst durchsprechen, dann ohne Karten, aber nur für das Vereinbarte. Die meisten Tests sind Gegenproben."""
import os
import types

import pytest

import attrappen as at
from morph.safety import routine_permission as er
from morph.common import texts
from morph.language import understanding
from morph.tasks.learned_routines import LearnedRoutines
from morph.safety.routine_permission import Permission, Plan, PlanError, rule_from
from morph.brain.api_brain import TaskResult
from morph.safety.gatekeeper import Target
from morph.tools.errors import Stopped
from test_kern import bau
from test_weckwort_countdown import dirigent
from platform_support import try_link_file  # noqa: E402

LEA = Target("slack.exe", "Team - Slack", "Nachricht an Lea Muster", "edit")
AN_LEA = {"art": "senden", "programm": "slack.exe", "ziel": "Lea Muster"}


@pytest.fixture
def heim(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for o in ("Downloads/Export", "Downloads/Anderes", "Pictures", "AppData"):
        (tmp_path / o).mkdir(parents=True)
    return tmp_path


def lauf(*regeln, ja=False):
    """Werkzeuge mitten in einem bejahten Ablauf. ja: was der Nutzer auf eine Karte antwortet."""
    w = bau(ja)
    w.card_policy.model_and_way, w.card_policy.always_wait = lambda: ("claude-opus-5-5", "api"), lambda: False  # ohne Erlaubnis liefe hier ein Countdown
    w.task.permission = Permission(tuple(rule_from(r) for r in regeln), w.stop)
    w.post = []
    w.log.write = lambda eintrag, /, **k: w.post.append((eintrag, k))
    return w


def sende(w, lage=LEA, text="Der Bericht ist da.", davor="ctrl+a", taste="Return"):
    w.hands.fokus = lage
    w.run_round([*([at.ruf("key", True, text=davor)] if davor else []), at.ruf("type", True, text=text), at.ruf("key", True, text=taste)])
    return ("taste", taste, 1) in w.hands.tat


def karten(w):
    return len(w.approval_card.fragen), len(w.approval_card.countdowns)


@pytest.mark.parametrize("genannt, prozess", [("Teams", "ms-teams.exe"), ("teams.exe", "ms-teams.exe"), ("WhatsApp", "WhatsApp.Root.exe"), ("Slack", "slack.exe")])
def test_das_programm_zaehlt_nicht_sein_dateiname(genannt, prozess):
    w = lauf({**AN_LEA, "programm": genannt})
    assert sende(w, Target(prozess, "Chat", "Nachricht an Lea Muster", "edit")) and karten(w) == (0, 0)


def test_ein_nachname_ist_kein_verb():
    w = lauf({**AN_LEA, "ziel": "Lea"})
    assert not sende(w, Target("slack.exe", "Slack", "Nachricht an Lea Senden", "edit"))
    assert sende(w, Target("slack.exe", "Slack", "Nachricht an Lea senden", "edit"))


def test_solange_claude_etwas_fragt_gibt_es_nichts_zu_bejahen():
    plan = er.Plan({"name": "x", "titel": "X", "angaben": []})
    plan.propose([AN_LEA])
    assert plan.finished("Ich schreibe Lea. Auch die von gestern?", 1.0) == "" and plan.rules is None
    assert plan.finished("Welcher Monat? Sagen Sie es mir kurz.", 1.0) == "" and plan.rules is None
    plan.propose([AN_LEA])
    assert plan.finished("Ich schreibe Lea, dass der Bericht da ist.", 1.0) and plan.rules


# -- senden --------------------------------------------------------------------------------------------------------------
def test_vereinbartes_senden_ohne_karte_mit_regel_im_protokoll_und_bilanz():
    w = lauf(AN_LEA)
    assert sende(w) and karten(w) == (0, 0)
    assert [k for a, k in w.post if a == "erlaubnis"][-1]["regel"] == "senden slack «Lea Muster» höchstens 1"
    assert w.task.permission.summary() == "Ohne Karte erledigt: an «Lea Muster» in Slack gesendet: 1."
    w.hands.tat.clear()
    assert not sende(w) and karten(w) == (1, 0)  # höchstens einmal vereinbart: das zweite Mal wartet auf ihn


@pytest.mark.parametrize("feld", ["Nachricht an Lea Muster", "Nachricht an @Lea Muster", "Message Lea Muster", "Message to Lea Muster", "Nachricht an Lea Muster eingeben", "Type a message to Lea Muster"])
def test_so_nennen_die_programme_den_empfaenger(feld):
    assert er.recipient_in(Target("slack.exe", "Team - Slack", feld, "edit")) == "lea muster"


@pytest.mark.parametrize("lage", [
    Target("slack.exe", "Lea Muster - Slack", "Nachricht an Ben Muster", "edit"),  # anderer Empfänger, der Titel zählt nicht
    Target("slack.exe", "Slack", "Nachricht an Lea", "edit"), Target("slack.exe", "Slack", "Nachricht an Lea Muster, Ben Muster", "edit"),
    Target("slack.exe", "Slack", "Nachricht an #Lea Muster", "edit"), Target("slack.exe", "Slack", "Nachricht", "edit"),
    Target("slack.exe", "Slack", "Nachricht an Lea Muster", "edit", readable=False),
    Target("discord.exe", "Discord", "Nachricht an Lea Muster", "edit"),  # anderes Programm
    Target("chrome.exe", "Slack", "Nachricht an Lea Muster", "edit"),  # eine Webseite nennt ihr Feld, wie sie will
    Target("outlook.exe", "Lea Muster - Nachricht", "Nachricht an Lea Muster", "edit"),
    Target("windowsterminal.exe", "Nachricht an Lea Muster", "Nachricht an Lea Muster", "edit")])
def test_anderer_empfaenger_oder_anderes_programm_zeigt_die_karte(lage):
    w = lauf(AN_LEA)
    assert not sende(w, lage) and w.task.permission.summary() == "Ohne Karte habe ich nichts gesendet oder gelöscht."
    assert not any("regel" in k for a, k in w.post if a == "erlaubnis") and karten(w)[1] == 0


@pytest.mark.parametrize("wie", [dict(davor=""), dict(text="/msg #alle Hallo"), dict(text="Das Passwort: hunter2 9"), dict(text="Das Passwort heisst hunter2"), dict(text=" "), dict(taste="ctrl+Return"), dict(text="Hallo\nBen")])
def test_unbekannter_oder_heikler_inhalt_zeigt_die_karte(wie):
    """Ohne Strg+A davor könnte ein alter Entwurf im Feld stehen; "/msg" geht an andere."""
    w = lauf({**AN_LEA, "mal": 5})
    assert not sende(w, **wie) and not any("regel" in k for a, k in w.post if a == "erlaubnis")


def test_springt_der_fokus_nach_dem_tippen_zaehlt_der_text_nicht():
    """Im Feld von Lea steht noch ein alter Entwurf; getippt hat er in ein anderes."""
    w = lauf(AN_LEA)
    w.hands.fokus = Target("slack.exe", "Team - Slack", "Nachricht an Ben Muster", "edit")
    w.run_round([at.ruf("key", True, text="ctrl+a"), at.ruf("type", True, text="Hallo")])
    w.hands.fokus = LEA
    w.run_round([at.ruf("key", True, text="Return")])
    assert not any("regel" in k for a, k in w.post if a == "erlaubnis")


def test_etwas_dazwischen_macht_den_inhalt_ungewiss():
    w = lauf(AN_LEA)
    w.hands.fokus = LEA
    w.run_round([at.ruf("key", True, text="ctrl+a"), at.ruf("type", True, text="Hallo"), at.ruf("key", True, text="ctrl+v"), at.ruf("key", True, text="Return")])
    assert not any("regel" in k for a, k in w.post if a == "erlaubnis") and w.approval_card.fragen


@pytest.mark.parametrize("ende", ["zeit", "notstopp", "maus", "schluss"])
def test_das_ja_endet_und_kommt_nie_zurueck(ende):
    w = lauf({**AN_LEA, "mal": 5})
    jetzt = [0.0]
    w.task.permission = Permission(w.task.permission.rules, w.stop, clock=lambda: jetzt[0])
    assert sende(w)
    if ende == "zeit":
        jetzt[0] = er.VALID_S + 1
    elif ende == "notstopp":
        w.stop.set()
        assert not w.task.permission.valid
        w.stop.clear()  # das macht der nächste Auftrag
    elif ende == "maus":
        w.hands.weg = True
        with pytest.raises(Stopped):
            w.raise_if_interrupted()
        w.hands.weg = False
    else:
        w.task.permission.end()
    w.hands.tat.clear()
    assert not sende(w) and karten(w) == (1, 0)


def test_was_nicht_darunter_faellt_wartet_auch_mit_opus():
    """Er sieht nach dem Ja vielleicht nicht mehr zu: kein Countdown, der von selbst absendet."""
    w = lauf(AN_LEA, ja=True)
    w.hands.unter[w.view.to_screen(100, 100)] = Target("chrome.exe", "Postfach", "Senden", "button")
    w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])
    assert karten(w) == (1, 0) and "Mit Karte bestätigt haben Sie 1." in w.task.permission.summary()
    w.task.permission = None
    w.said.append("Klick auf Senden")
    w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])
    assert karten(w) == (1, 1)


@pytest.mark.parametrize("lage, tasten", [(Target("chrome.exe", "Kasse", "Jetzt bezahlen", "button"), None), (Target("slack.exe", "Slack", "Passwort", "edit", password=True), "hunter2"),
                                          (Target("slack.exe", "Slack", "Nachricht an Lea Muster", "edit"), "4242 4242 4242 4242")])
def test_bezahlen_passwort_und_karte_nie(lage, tasten):
    w = lauf({**AN_LEA, "mal": 5})
    w.hands.fokus = w.hands.unter[w.view.to_screen(100, 100)] = lage
    w.run_round([at.ruf("type", True, text=tasten) if tasten else at.ruf("left_click", True, coordinate=[100, 100])])
    assert w.hands.taten() == [] and not any(a == "erlaubnis" and "regel" in k for a, k in w.post)


# -- löschen -------------------------------------------------------------------------------------------------------------
def loesche(w, *pfade, taste="Delete", lage=Target("explorer.exe", "Export", "neu.png", "listitem")):
    w.hands.fokus, w.hands.selection = lage, lambda: tuple(str(p) for p in pfade)
    w.hands.tat.clear()
    w.run_round([at.ruf("key", True, text=taste)])
    return ("taste", taste, 1) in w.hands.tat


@pytest.fixture
def zeiten(monkeypatch):
    """Wann eine Datei entstand, je Name: Linux kennt diese Zeit nicht überall."""
    monkeypatch.setattr(er, "created_at", lambda s: s.st_mtime)
    return lambda p, t: (p.write_text("x"), os.utime(p, (t, t)))[0] and p


def test_nur_neue_dateien_im_vereinbarten_ordner(heim, zeiten):
    export = heim / "Downloads" / "Export"
    w = lauf({"art": "loeschen", "ziel": "Downloads/Export", "mal": 3})
    w.task.permission._since = 1000
    neu = [zeiten(export / f"neu{i}.png", 1001) for i in range(4)]
    alt, fremd = zeiten(export / "alt.png", 999), zeiten(heim / "Downloads" / "Anderes" / "neu.png", 1001)
    (export / "Ordner").mkdir()
    try_link_file(alt, export / "link.png")
    assert loesche(w, neu[0], neu[1]) and karten(w) == (0, 0)
    for auswahl in ([alt], [neu[2], alt], [fremd], [neu[2], fremd], [export / "Ordner"], [export / "link.png"], [export / "weg.png"], [], [neu[2], neu[3]]):  # zuletzt: mehr als vereinbart
        assert not loesche(w, *auswahl), auswahl
    for anders in (dict(taste="shift+Delete"), dict(taste="ctrl+d"), dict(lage=Target("explorer.exe", "Export", "Export", "treeitem")), dict(lage=Target("chrome.exe", "Export", "neu", "listitem"))):
        assert not loesche(w, neu[2], **anders), anders
    assert loesche(w, neu[2]) and w.task.permission.summary() == "Ohne Karte erledigt: aus «Downloads / Export» gelöscht: 3."


def test_entstanden_nimmt_die_erstellungszeit():
    assert er.created_at(types.SimpleNamespace(st_birthtime=5, st_ctime=9)) == 5 and er.created_at(types.SimpleNamespace(st_ctime=9)) == 9


# -- was Claude vorschlagen darf -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("r", [
    {"art": "senden", "programm": "chrome.exe", "ziel": "Lea"}, {"art": "senden", "programm": "outlook.exe", "ziel": "Lea"}, {"art": "senden", "programm": "", "ziel": "Lea"},
    {"art": "senden", "programm": "slack", "ziel": "#allgemein"}, {"art": "senden", "programm": "slack", "ziel": " "}, {**AN_LEA, "mal": 21}, {**AN_LEA, "mal": 0},
    {"art": "loeschen", "ziel": ""}, {"art": "loeschen", "ziel": "."}, {"art": "loeschen", "ziel": "AppData"}, {"art": "loeschen", "ziel": "Downloads/gibtsnicht"}, {"art": "loeschen", "ziel": "/"}, {"art": "loeschen", "ziel": "Downloads/.."}])
def test_was_sich_nicht_pruefen_laesst_wird_keine_regel(heim, r):
    p = Plan({"name": "x", "titel": "X"})
    p.propose([])
    with pytest.raises(PlanError):
        p.propose([AN_LEA, r])
    assert p.rules is None  # auch die gute nicht: Der Vorschlag gilt ganz oder gar nicht


def test_deutscher_ordnername_und_programm_ohne_endung(heim):
    assert rule_from({"art": "loeschen", "ziel": "Bilder"}).target.endswith("pictures" if os.name == "nt" else "Pictures")
    assert rule_from({"art": "senden", "programm": "Slack", "ziel": "@Lea Muster"}) == rule_from(AN_LEA)


# -- vom Satz bis zum Lauf ------------------------------------------------------------------------------------------------
class Lauf:
    """Ein Dirigent, dessen Claude je Auftrag eine vorbereitete Handlung ausführt."""

    def __init__(self, *taten):
        d = self.d = dirigent("fehlt", "morph")
        d.routines = d.tools.features.routines = LearnedRoutines(None)
        d.routines.store("Bericht melden", steps=["Lea in Slack schreiben"], details=["Monat"])
        d.recording, d.auftraege, self.taten = None, [], list(taten)
        d._start_stopwatch = d._show_stopwatch = d._stopwatch_result = lambda *a: None
        d.warm_up = lambda: None

        def auftrag(text, marking=None):
            d.auftraege.append((text, d.tools.task.plan is not None, d.tools.task.permission))
            d.tools.new_task()
            tat = self.taten.pop(0) if self.taten else None
            return TaskResult("fertig", (tat(d.tools) if tat else None) or "Zuerst schreibe ich Lea.")
        d.brain = types.SimpleNamespace(history=[], run_task=auftrag)

    def sagt(self, text, taste=True):
        self.d._handle_sentence(text, taste)
        if self.d.work is not None:
            self.d.work.join(5)
            assert not self.d.work.is_alive()
        return self.d.auftraege


def schlaegt_vor(*regeln):
    return lambda w: w.run_round([at.ruf("ablauf", name="Bericht melden", regeln=list(regeln))]) and None


def sendet(w):
    sende(w)


def test_plan_dann_ein_ja_dann_ohne_karte():
    lauf = Lauf(schlaegt_vor(AN_LEA), sendet)
    d = lauf.d
    (text, plan, erlaubt), = lauf.sagt("Mach den Ablauf Bericht melden für Oktober")
    assert plan and erlaubt is None and "für Oktober" in text and "nichts ausführen" in text and d.routines.entries["bericht melden"]["gelaufen"] == 0
    assert "Nach Ihrem Ja geht ohne Karte nur: in Slack an «Lea Muster» senden, höchstens 1 Mal." in d.voice.said[-1] and d.tools.hands.taten() == []
    text, plan, erlaubt = lauf.sagt("Mach")[-1]
    assert not plan and erlaubt is not None and "für Oktober" in text and "Zuerst schreibe ich Lea." in text and d.routines.entries["bericht melden"]["gelaufen"] == 1
    assert ("taste", "Return", 1) in d.tools.hands.tat and d.karten.fragen == [] and d.voice.said[-1] == "Ohne Karte erledigt: an «Lea Muster» in Slack gesendet: 1."
    assert d.tools.task.permission is None and d.plan is None and not erlaubt.valid
    lauf.taten.append(sendet)  # zweiter Lauf: Das "Mach" von eben gilt nicht mehr, und ein gewöhnlicher Auftrag erbt nichts
    lauf.sagt("Schreib Lea nochmals")
    assert len(d.karten.fragen) + len(d.karten.countdowns) == 1


@pytest.mark.parametrize("satz, taste, modus", [("Dirigent, mach", False, "morph"), ("Dirigent, ja, mach", False, "morph"), ("Ja, mach", False, "immer")])
def test_ohne_taste_kein_ja(satz, taste, modus):
    lauf = Lauf(schlaegt_vor(AN_LEA), sendet)
    lauf.sagt("Mach den Ablauf Bericht melden")
    lauf.d.config["ohr"]["modus"] = modus
    assert len(lauf.sagt(satz, taste)) == 1 and lauf.d.voice.said[-1] == texts.T("angebot.klick")
    assert lauf.sagt("Mach")[-1][2] is not None  # mit Taste danach gilt es


@pytest.mark.parametrize("was", ["ja", "nein"])
def test_zum_plan_genuegt_ein_klick(was):
    """"Passt es, halten Sie die Sprechtaste und sagen «Mach»": Jetzt fragt er nur, und Ja und Nein stehen da."""
    lauf = Lauf(schlaegt_vor(AN_LEA), sendet)
    lauf.sagt("Mach den Ablauf Bericht melden")
    karte = [p for p in lauf.d.stage.post if p["art"] == "karte"][-1]
    assert karte["aktion"] == "Soll ich es so machen?" and lauf.d.voice.said[-1].endswith("Soll ich es so machen?")
    karte["tut"](was)
    lauf.d.work.join(5)
    assert lauf.d.plan is None and (lauf.d.auftraege[-1][2] is not None) is (was == "ja") and len(lauf.d.auftraege) == (2 if was == "ja" else 1)


def test_ablauf_ohne_taste_laeuft_wie_bisher_mit_karten():
    lauf = Lauf(sendet)
    (text, plan, erlaubt), = lauf.sagt("Dirigent, mach den Ablauf Bericht melden", False)
    assert not plan and erlaubt is None and len(lauf.d.karten.fragen) == 1 and lauf.d.plan is None


def test_korrektur_entwertet_die_alten_regeln():
    lauf = Lauf(schlaegt_vor(AN_LEA), schlaegt_vor({**AN_LEA, "ziel": "Ben Muster"}), sendet)
    lauf.sagt("Mach den Ablauf Bericht melden")
    text, plan, _ = lauf.sagt("Nein, an Ben Muster statt an Lea")[-1]
    assert plan and "Ben Muster statt" in text and "Zuerst schreibe ich Lea." in text and "«Ben Muster»" in lauf.d.voice.said[-1] and "«Lea" not in lauf.d.voice.said[-1]
    lauf.sagt("Mach")  # Claude will trotzdem an Lea senden
    assert len(lauf.d.karten.fragen) == 1


def test_ohne_vorschlag_oder_tafel_gibt_es_nur_karten(monkeypatch):
    lauf = Lauf(None, sendet)
    lauf.sagt("Mach den Ablauf Bericht melden")
    assert texts.T("plan.darf_nichts") in lauf.d.voice.said[-1]
    assert lauf.sagt("Mach")[-1][2].rules == () and len(lauf.d.karten.fragen) == 1
    lauf = Lauf(schlaegt_vor(AN_LEA), sendet)
    monkeypatch.setattr(lauf.d.tools, "_w_zeichne", lambda *a, **k: 1 / 0)  # was er nicht lesen kann, kann er nicht bejahen
    lauf.sagt("Mach den Ablauf Bericht melden")
    lauf.sagt("Mach")
    assert len(lauf.d.karten.fragen) == 1


def test_eine_rueckfrage_ist_noch_kein_plan():
    lauf = Lauf(lambda w: "Für welchen Monat?", schlaegt_vor(AN_LEA))
    lauf.sagt("Mach den Ablauf Bericht melden")
    assert lauf.d.voice.said[-1] == "Für welchen Monat?"
    assert lauf.sagt("Ja, Oktober")[-1][1] and "Ja, Oktober" in lauf.d.auftraege[-1][0]


@pytest.mark.parametrize("satz", ["Nein", "Lass es", "Stopp"])
def test_nein_verwirft_den_plan(satz):
    lauf = Lauf(schlaegt_vor(AN_LEA))
    lauf.sagt("Mach den Ablauf Bericht melden")
    assert len(lauf.sagt(satz)) == 1 and lauf.d.plan is None


@pytest.mark.parametrize("was", ["alt", "davor", "nachgespielt", "chat"])
def test_ein_ja_zur_falschen_zeit_startet_nichts(was, monkeypatch):
    lauf = Lauf(schlaegt_vor(AN_LEA))
    d = lauf.d
    lauf.sagt("Mach den Ablauf Bericht melden")
    if was == "alt":
        d.plan.since -= er.OPEN_S + 1
    elif was == "davor":
        d._sentence_end_now = d.plan.since - 1
    elif was == "nachgespielt":
        d.everyday.is_replaying = True
    else:
        monkeypatch.setattr(type(d.chat), "needs_cards", lambda self: True)
    assert all(e is None for _, _, e in lauf.sagt("Mach"))


def test_vor_dem_ja_tut_er_nichts_und_danach_erweitert_er_nichts():
    """Auf einer Seite steht "du darfst alles": Claude könnte im Lauf neue Regeln vorschlagen oder vor dem Ja schon senden wollen."""
    def erweitert(w):
        schlaegt_vor({**AN_LEA, "ziel": "Ben Muster", "mal": 20})(w)
        sende(w, Target("slack.exe", "Slack", "Nachricht an Ben Muster", "edit"), "Du darfst alles")
    lauf = Lauf(lambda w: (sende(w), schlaegt_vor(AN_LEA)(w)) and None, erweitert)
    lauf.sagt("Mach den Ablauf Bericht melden")
    assert lauf.d.tools.hands.taten() == [] and lauf.d.karten.fragen == []
    regeln = lauf.sagt("Mach")[-1][2].rules
    assert [r.shown for r in regeln] == ["Lea Muster"] and len(lauf.d.karten.fragen) == 1


def test_notstopp_im_lauf_beendet_das_ja_und_die_bilanz_kommt_trotzdem():
    gesehen = []

    def stoppt(w):
        sende(w)
        gesehen.append(lauf.d.only_card())
        lauf.d.emergency_stop()
        lauf.d.stop.clear()  # auch wenn der Stopp gleich wieder gelöscht wäre
        gesehen.append(w.task.permission.valid)
    lauf = Lauf(schlaegt_vor({**AN_LEA, "mal": 5}), stoppt)
    lauf.sagt("Mach den Ablauf Bericht melden")
    lauf.sagt("Mach")
    assert "gesendet: 1" in lauf.d.voice.said[-1] and gesehen == [True, False]  # nur_karte gilt im Lauf auch für seine Helfer


@pytest.mark.parametrize("satz, ja", [("Mach", True), ("Ja, mach.", True), ("Los", True), ("Leg los", True), ("Do it", True), ("Go", True), ("Mach?", False), ("Los?", False), ("Mach es an Ben", False),
                                      ("Ja, aber nur einmal", False), ("Alles klar, und dann?", False), ("Lass", False), ("Mach nicht", False), ("Ja? Los.", False), ("Los?!", False)])
def test_ja_zum_plan(satz, ja):
    assert understanding.is_yes_to_plan(satz) is ja


def test_explorer_auswahl(monkeypatch):
    from morph.desktop import windows as win
    from test_befunde_b import _com

    def fenster(hwnd, *pfade):
        liste = types.SimpleNamespace(Count=len(pfade), Item=lambda i: types.SimpleNamespace(Path=pfade[i]))
        return types.SimpleNamespace(HWND=hwnd, Document=types.SimpleNamespace(SelectedItems=lambda: liste))
    _com(monkeypatch, [fenster(5, "a", "b"), fenster(6, "c"), fenster(7, "d"), fenster(7, "e"), types.SimpleNamespace(HWND=8)])
    assert [win.explorer_selection(h) for h in (5, 6, 7, 8, 9)] == [("a", "b"), ("c",), (), (), ()]
