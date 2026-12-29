"""Ein Satz, ein Weg: jeweils ein ganzer Satz vom Ohr bis zum Schluss, durch alle Teile von 0.9.0 zusammen (Vorausdenken, Denkstufe, Bestätigungen, Zeichnen im Strom, Folgen,
lange Aufträge). Nachgebaut sind nur Windows und Claude Code; Hauptprogramm, Abo-Weg, Werkzeug-Dienst, Pförtner und Karte sind die echten."""
import json
import threading
import time

import pytest

import attrappen as at
from morph.brain import subscription_brain, read_ahead
from morph.tasks import long_task
from morph.common import texts
from morph.tasks.long_task import LongTask
from morph.safety.gatekeeper import Target
from morph.brain.sentence_stream import SentenceStream
from morph.tools.toolbox import Toolbox
from test_alltag import bau as bau_alltag  # noqa: F401
from test_folge import Terminal, Welt, b, k
from test_voraus import Augen, Claude, Prozess, ereignisse, texte as text_von


def bis(bedingung, s=10.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.003)
    assert bedingung()


@pytest.fixture
def weg(bau_alltag, tmp_path, monkeypatch):  # noqa: F811
    gebaut = []
    monkeypatch.setattr(long_task, "RETRY_WAITS_S", (0.0, 0.0, 0.0))
    monkeypatch.setattr(long_task, "NOTICEABLE_S", 0.0)

    def neu(welt=None, ja=True, sprache="de", **gehirn):
        d = bau_alltag(opus=True)
        d.config["gehirn"].update({"gruendlichkeit": "low", **gehirn})
        welt = welt or Welt(("button", "a"))
        d.hands, d.approval_card = welt, at.Freigabe(ja)
        d.approval_card.open, d.approval_card.since = False, -1e9
        w = d.tools = Toolbox(welt, Augen(), d.stage, d.voice, d.approval_card, d.config.rules, d.log, d.stop)
        welt.clock, welt.alle = w.clock, [*welt.elem.values()]
        w.image_after_action = True
        h = subscription_brain.SubscriptionBrain(w, d.config, d.log, tmp_path, report=lambda s: d.stage.send({"art": "sage", "text": s}), claude=["claude"])
        h.prozesse, h.voraus_an_der_schranke = [], threading.Event()
        d.stream = h.stream = SentenceStream(d._claude_says)

        def starte(claude, level, takes_stream):
            q = Prozess(h._key(claude, level), h.clock)
            q.level, q.takes_stream, q.since = level, takes_stream, q.since - 10  # schon geladen
            h.prozesse.append(q)
            return q
        monkeypatch.setattr(h, "_start", starte)
        echt = read_ahead.Gate.wait
        monkeypatch.setattr(read_ahead.Gate, "wait", lambda s, *a: (h.voraus_an_der_schranke.set(), echt(s, *a))[1])
        d.ways, d.way, d.brain, d.abo = {"abo": h}, "abo", h, h
        # verdrahtet wie in Morph.__init__
        d.long_task = w.features.long_task = LongTask(lambda t: d.brain.run_task(t), d.stop, d.notes, d.log, tmp_path / "l.json")
        d.long_task.without_limits, d.long_task.may_ask_back = d._without_limits, lambda: False
        d.long_task.activity, d.long_task.becomes_long, d.long_task.ask_aside = w.activity, d._gets_long, d._ask_in_passing
        w.brain.hint, w.user.interjections, w.user.interjection_waits, w.user.wants_it_fast = d.long_work.remind, d.everyday.interjections, d.everyday.interjection_waits, d.in_a_hurry
        w.brain.reply_number, w.activity.send, w.activity.is_thorough = (lambda: d.stream.reply_number), d.stage.send, d._thinks_deeply
        w.brain.is_persistent = lambda: d._without_limits() and d._task_with_key is True
        w.card_policy.with_talk_key, w.card_policy.may_look_away, w.card_policy.others_may_speak, w.card_policy.always_wait = (lambda: d._task_with_key is True), d.strict, d.others_may_speak, d.only_card
        w.card_policy.model_and_way, w.brain.thinking_choice = (lambda: (d.config["gehirn"]["modell"], d.way)), d.thinking
        w.features.notes = d.notes
        texts.set_language(sprache)
        h.warm_up()
        h.warm_up(reserve=True)
        gebaut.append(h)
        return d
    yield neu
    for h in gebaut:
        h.close()


class Regie:
    """Claude Code für einen Auftrag. Fängt er schon beim Sprechen an, wartet er zuerst an der Schranke."""
    def __init__(self, d, beim_sprechen=True):
        self.d, self.h, self.c, self.gelesen = d, d.abo, None, []
        if beim_sprechen:
            assert d.can_think_ahead() and d.think_ahead(1)
            bis(lambda: self.h.prozesse[0].geschickt.is_set() or self.h._attempt is None)
            self.c = Claude(self.h, self.h._attempt.process)
            self.c.wartet()

    def nimmt(self):
        """Der Claude Code, der den Auftrag wirklich bekam."""
        if self.c is not None:
            self.c.thread.join(10)
            if not self.c.ergebnisse[0]["isError"]:
                self.gelesen.append(text_von(self.c.ergebnisse[0]))
                return self.c
        davor = self.c.p if self.c else None
        bis(lambda: any(q.geschickt.is_set() and q is not davor for q in self.h.prozesse))
        self.c = Claude(self.h, next(q for q in self.h.prozesse if q.geschickt.is_set() and q is not davor and not q.beendet.is_set()))
        self.gelesen.append(self.c.p.text())
        return self.c

    def naechster(self):
        """Der Claude Code des nächsten Durchgangs."""
        alt = self.c.p
        bis(lambda: any(q.geschickt.is_set() and q is not alt and not q.beendet.is_set() for q in self.h.prozesse))
        self.c = Claude(self.h, next(q for q in self.h.prozesse if q.geschickt.is_set() and q is not alt and not q.beendet.is_set()))
        self.gelesen.append(self.c.p.text())
        return self.c

    def tut(self, name, /, **eingabe):
        nr = self.h.stream.reply_number
        self.c.antwortet((name, eingabe))
        bis(lambda: self.h.stream.reply_number > nr or not self.d.is_busy())  # in Wirklichkeit schreibt Claude daran länger, als das Programm zum Lesen braucht
        e = self.h.service.call(name, eingabe, self.c.p.run_id)
        self.c.p.zeile(type="user", message={"content": [{"type": "tool_result"}]})
        return text_von(e)

    def schliesst(self, satz="OK"): self.c.fertig(satz)


def zu_ende(d, s=15.0): bis(lambda: not d.is_busy() and not d.everyday.noted and d.everyday._thread is None, s)


def karten(d): return len(d.approval_card.fragen), len(d.approval_card.countdowns)


# -- 1. Ein leichter Auftrag ------------------------------------------------------------------------------------------------------------
def test_leichter_auftrag_ein_versuch_eine_handlung_kein_wort(weg):
    d = weg(gruendlichkeit="high")  # auch bei hoher Grundstufe
    r = Regie(d)
    d.take_sentence("Klick auf das Symbol von Spotify", True, number=1)
    r.nimmt()
    assert "Auftrag: Klick auf das Symbol" in r.gelesen[0] and "stand" not in r.gelesen[0] and "Hinweis des Programms" not in r.gelesen[0]
    r.tut("oeffne", name="Spotify")
    r.schliesst("OK")
    zu_ende(d)
    assert [z["ergebnis"] for z in ereignisse(d.log, "voraus")] == ["genutzt"] and d.voice.said == [] and karten(d) == (0, 0)
    assert [t[0] for t in d.hands.taten()] == ["oeffne"] and len(ereignisse(d.log, "aufruf")) == 1
    assert [p["text"] for p in d.stage.post if p["art"] == "stand"] == ["öffnet Spotify", ""]  # und kein "denkt gründlich nach": Leichtes denkt nie lange
    assert not d.long_task.is_at_it and ereignisse(d.log, "lang") == []


# -- 2. "Überleg gut und ..." --------------------------------------------------------------------------------------------------------------
def test_gruendlicher_auftrag_verwirft_den_versuch_und_nimmt_die_richtige_stufe(weg):
    d = weg()
    r = Regie(d)
    vorher = r.c.p
    d.take_sentence("Überleg gut und erklär mir, warum der Himmel blau ist", True, number=1)
    r.nimmt()
    assert r.c.p is not vorher and r.c.p.level == "high" and "Auftrag: Überleg gut" in r.gelesen[-1] and vorher.beendet.wait(5)
    assert [p["text"] for p in d.stage.post if p["art"] == "stand"] == ["denkt gründlich nach"]
    r.schliesst("Weil blaues Licht stärker gestreut wird.")
    zu_ende(d)
    assert [z["ergebnis"] for z in ereignisse(d.log, "voraus")] == ["verworfen"] and d.hands.taten() == [] and d.voice.said[-1].startswith("Weil blaues Licht")
    assert sum("Zeit" in s or "dauert" in s for s in d.voice.said) <= 1  # nur einer sagt, dass es dauert


# -- 3. Eine Folge: Schritt 3 braucht eine Karte, Schritt 4 klappt nicht ----------------------------------------------------------------------
MAIL = Target("outlook.exe", "Neue Nachricht - Outlook")
FOLGE = [k("Datei"), k("Kopie"), k("Löschen"), k("Fertig", bis_s=0.2), k("Schliessen")]


def outlook(): return Welt(*(("button", n) for n in ("Datei", "Kopie", "Löschen", "Schliessen")), vorn=MAIL)


@pytest.mark.parametrize("ja", [True, False])
def test_folge_mit_karte_mitten_drin_und_einem_schritt_der_klemmt(weg, ja):
    d = weg(outlook(), ja=ja)
    r = Regie(d)
    d.take_sentence("Räum diese Mail auf", True, number=1)
    r.nimmt()
    text = r.tut("folge", schritte=FOLGE)
    assert sum(karten(d)) == 1 and d.hands.clicked() == (["Datei", "Kopie", "Löschen"] if ja else ["Datei", "Kopie"])
    assert ("HALT bei Schritt 4 von 5" in text and "3 klick «Löschen»" in text and "«Fertig» ist nicht da" in text) if ja else ("HALT bei Schritt 3 von 5" in text and "nicht freigegeben" in text)
    r.schliesst("Ein Knopf fehlte, der Rest ist erledigt.")
    zu_ende(d)
    assert d.voice.said[-1] == "Ein Knopf fehlte, der Rest ist erledigt." and len([z for z in ereignisse(d.log, "aufruf")]) == 1


# -- 4. Befehle im Terminal ---------------------------------------------------------------------------------------------------------------
def test_befehle_die_er_genannt_hat_laufen_ohne_ja(weg):
    d = weg(Terminal({"git add .": ("", 0), "git status": ("clean", 0)}))
    r = Regie(d)
    d.take_sentence("Führ im Terminal git add . aus und dann git status", True, number=1)
    r.nimmt()
    text = r.tut("folge", schritte=[b("git add ."), b("git status")])
    r.schliesst("Alles sauber.")
    zu_ende(d)
    assert text.startswith("OK, alle 2 Schritte") and "clean" in text and d.hands.gelaufen == ["git add .", "git status"] and d.approval_card.fragen == [] and len(d.approval_card.countdowns) == 1


def test_ein_befehl_den_er_nicht_nannte_braucht_ein_ja_fuer_die_ganze_reihe(weg):
    d = weg(Terminal({}), ja=False)
    r = Regie(d)
    d.take_sentence("Führ im Terminal git add . aus und dann git status", True, number=1)
    r.nimmt()
    text = r.tut("folge", schritte=[b("git add ."), b("npm install left-pad"), b("git status")])
    assert len(d.approval_card.fragen) == 1 and "npm install left-pad" in d.approval_card.fragen[0][2] and "git add ." in d.approval_card.fragen[0][2]
    assert d.hands.gelaufen == [] and "nicht freigegeben" in text
    r.schliesst("Dann lasse ich es.")
    zu_ende(d)


@pytest.mark.parametrize("bleib", [False, True])
def test_ein_fehler_in_der_reihe_haelt_an_und_mit_bleib_dran_geht_es_anders_weiter(weg, bleib):
    d = weg(Terminal({"git pull": ("fatal: not a git repository", 0), "git clone x": ("done.", 0)}))
    r = Regie(d)
    d.take_sentence("Hol im Terminal das Neueste und installier es", True, number=1)
    r.nimmt()
    if bleib:
        d.take_sentence("Morph, bleib dran, bis alles fertig ist", False)
        assert d.is_busy() and d.long_work.stays
    text = r.tut("folge", schritte=[b("git pull"), b("npm install")])
    assert "meldet einen Fehler: fatal" in text and d.hands.gelaufen == ["git pull"] and len(d.approval_card.fragen) == 1
    assert ("dranbleiben" in text) is bleib
    r.schliesst("Das konnte ich nicht holen, der Ordner ist kein Repository.")
    if bleib:
        r.naechster()
        assert "Hol im Terminal das Neueste" in r.gelesen[-1] and "kein Repository" in r.gelesen[-1]
        assert "OK, alle 1 Schritte" in r.tut("folge", schritte=[b("git clone x")])
        assert len(d.approval_card.fragen) == 2  # ein Befehl, der nicht auf der Karte stand: wieder eine Karte. Dranbleiben gibt keine Rechte
        r.schliesst("Jetzt ist es da.")
    zu_ende(d)
    assert d.voice.said[-1].startswith("Jetzt ist es da" if bleib else "Das konnte ich nicht") and d.hands.gelaufen == (["git pull", "git clone x"] if bleib else ["git pull"])


# -- 5. Zeichnen im Strom, und eine Folge steht an --------------------------------------------------------------------------------------------
def test_zeichnung_aus_dem_strom_und_die_folge_wartet_bis_sie_ganz_da_ist(weg):
    d = weg(Welt(("button", "Weiter"), ("button", "Fertig")))
    r = Regie(d)
    d.take_sentence("Zeichne den Kreislauf und klick dann auf Weiter und Fertig", True, number=1)
    c = r.nimmt()
    p, formen = c.p, [{"form": "kasten", "text": "Verdunstung", "name": "a"}, {"form": "kasten", "text": "Regen", "name": "b"}]
    roh = [json.dumps({"formen": formen}, ensure_ascii=False), json.dumps({"schritte": [k("Weiter"), k("Fertig")]}, ensure_ascii=False)]
    p.teil(type="message_start")
    for i, (name, text) in enumerate(zip(("zeichne", "folge"), roh), 1):
        p.teil(type="content_block_start", index=i, content_block={"type": "tool_use", "id": f"t{i}", "name": f"mcp__dirigent__{name}", "input": {}})
        p.teil(type="content_block_delta", index=i, delta={"type": "input_json_delta", "partial_json": text[:len(text) - 4]})
        time.sleep(0.05)
        assert d.hands.clicked() == []  # eine halbe Folge ist keine
        p.teil(type="content_block_delta", index=i, delta={"type": "input_json_delta", "partial_json": text[len(text) - 4:]})
        p.teil(type="content_block_stop", index=i)
    p.zeile(type="assistant", message={"content": [{"type": "tool_use", "id": f"t{i}", "name": f"mcp__dirigent__{n}", "input": json.loads(t)} for i, (n, t) in enumerate(zip(("zeichne", "folge"), roh), 1)]})
    p.teil(type="message_stop")
    c.ruft("zeichne", formen=formen)
    e = c.ruft("folge", schritte=[k("Weiter"), k("Fertig")])
    r.schliesst("OK")
    zu_ende(d)
    assert text_von(e).startswith("OK, alle 2 Schritte") and d.hands.clicked() == ["Weiter", "Fertig"]
    gezeichnet = [f.get("text") for x in d.stage.post if x["art"] == "zeichne" for f in x["formen"]]
    assert gezeichnet.count("Verdunstung") == 1 and gezeichnet.count("Regen") == 1


# -- 6. Stopp, Maus und Zuruf an jeder Stelle ----------------------------------------------------------------------------------------------------
def test_stopp_an_der_schranke(weg):
    d = weg()
    r = Regie(d)
    d.take_sentence("Stopp", True, number=1)
    r.c.thread.join(5)
    assert r.c.ergebnisse[0]["isError"] and d.hands.taten() == [] and d.abo._attempt is None


@pytest.mark.parametrize("stelle", ["Datei", "Kopie", "karte", "danach"])
def test_stopp_an_jeder_stelle_der_folge(weg, stelle):  # die Maus beendet nichts mehr: test_maus_pause.py, test_folge.py
    welt = outlook()
    d = weg(welt)
    r = Regie(d)
    d.take_sentence("Räum diese Mail auf", True, number=1)
    r.nimmt()

    def halt():
        d.take_sentence("Stopp", True)
    if stelle == "karte":
        echt = d.approval_card.countdown, d.approval_card.ask
        d.approval_card.countdown = lambda *a, **kw: (halt(), False)[1]
        d.approval_card.ask = lambda *a, **kw: (halt(), False)[1]
        assert echt
    elif stelle != "danach":
        welt.bei[stelle] = halt
    schritte = FOLGE[:3] if stelle != "danach" else [k("Datei"), k("Gibt es nicht", bis_s=15)]
    if stelle == "danach":  # während er auf ein Ziel wartet
        threading.Timer(0.3, halt).start()
    text = r.tut("folge", schritte=schritte)
    assert "Angehalten" in text and welt.clicked() == {"Datei": ["Datei"], "Kopie": ["Datei", "Kopie"], "karte": ["Datei", "Kopie"], "danach": ["Datei"]}[stelle]
    assert "Angehalten" in r.tut("type", text="noch etwas")  # auch danach nichts mehr
    zu_ende(d)
    assert not [t for t in welt.tat if t[0] == "tippe"] and d.tools.activity.sentence() == "" and not d.long_task.is_at_it and len(ereignisse(d.log, "lang")) == 0


def test_stopp_mitten_in_der_befehlsreihe(weg):
    welt = Terminal({"git fetch": ("", 1e9)})
    d = weg(welt)
    r = Regie(d)
    d.take_sentence("Führ im Terminal git fetch aus und dann git status", True, number=1)
    r.nimmt()
    threading.Timer(0.4, lambda: d.take_sentence("Stopp", True)).start()
    assert "Angehalten" in r.tut("folge", schritte=[b("git fetch"), b("git status")]) and welt.gelaufen == ["git fetch"]
    zu_ende(d)


def test_nein_die_andere_mitten_in_der_folge(weg):
    welt = Welt(("button", "Weiter"), ("button", "Rot"), ("button", "Fertig"))
    d = weg(welt)
    r = Regie(d)
    d.take_sentence("Klick dich durch und nimm die rote", True, number=1)
    r.nimmt()
    welt.bei["Weiter"] = lambda: d.take_sentence("Nein, die andere", True)
    text = r.tut("folge", schritte=[k("Weiter"), k("Rot"), k("Fertig")])
    assert "HALT bei Schritt 2 von 3" in text and "«Nein, die andere»" in text and welt.clicked() == ["Weiter"] and not d.stop.is_set()  # im selben Auftrag, statt von vorn
    r.schliesst("OK")
    zu_ende(d)


def test_ein_satz_dazu_haelt_die_folge_vor_dem_naechsten_schritt_an(weg):
    welt = Welt(("button", "Weiter"), ("button", "Rot"), ("button", "Fertig"))
    d = weg(welt)
    r = Regie(d)
    d.take_sentence("Klick dich durch und nimm die rote", True, number=1)
    r.nimmt()
    welt.bei["Weiter"] = lambda: d.take_sentence("Und setz oben noch den Haken", True)
    text = r.tut("folge", schritte=[k("Weiter"), k("Rot"), k("Fertig")])
    assert "HALT bei Schritt 2 von 3" in text and "«Und setz oben noch den Haken»" in text and d.tools.interjection_code in text and welt.clicked() == ["Weiter"]
    assert r.tut("folge", schritte=[k("Rot"), k("Fertig")]).startswith("OK")
    r.schliesst("OK")
    zu_ende(d)
    assert d.everyday.noted == [] and len(d.abo.history) == 1


# -- 7. Ein ganzer englischer Satz bei deutscher Einstellung -------------------------------------------------------------------------------------
def test_ein_englischer_satz_bekommt_ueberall_englisch(weg):
    d = weg(outlook(), ja=False)
    r = Regie(d)
    d.take_sentence("Please go through all the messages one by one and delete the old ones", True, number=1)
    r.nimmt()
    assert "Antwortsprache: Englisch" in r.gelesen[0]
    r.tut("stand", offen=["Read messages", "Delete old ones", "Check"], erledigt=[])
    assert d.voice.said[-1] == "This will take a while, 3 steps. First: Read messages." and [p["text"] for p in d.stage.post if p["art"] == "stand"][-1] == "1 of 3: Read messages"
    d.take_sentence("What are you doing?", True)
    assert d.voice.said[-1].startswith("Step 1 of 3: Read messages.")
    r.tut("folge", schritte=[k("Datei"), k("Löschen")])
    karte = (d.approval_card.fragen or d.approval_card.countdowns)[0]
    assert "Klick" not in karte[0] and "«Löschen»" in karte[0]
    r.tut("stand", offen=[], erledigt=["Read messages"], wartet=["Delete old ones"], fertig=True)
    r.schliesst("I read them all; deleting still needs your okay.")
    zu_ende(d)
    assert texts.current_language() == "de"


# -- Ein langer Auftrag über zwei Durchgänge, mit Folge -----------------------------------------------------------------------------------------------
def test_langer_auftrag_durch_alle_teile(weg):
    welt = Welt(("button", "Suchen"), ("button", "Speichern"))
    d = weg(welt)
    d._said_it_takes = False
    r = Regie(d)
    d.take_sentence("Such die drei billigsten Flüge nach Seattle und schreib sie in eine Tabelle", True, number=1)
    r.nimmt()
    assert "`stand`" in r.gelesen[0]  # der halbe Satz dazu, ohne eigene Runde
    r.tut("stand", offen=["Flüge suchen", "Tabelle schreiben", "Nachsehen"], erledigt=[])
    assert d._said_it_takes is True  # ab jetzt schweigt der Hinweis nach acht Sekunden
    assert r.tut("folge", schritte=[k("Suchen")]).startswith("OK")
    r.tut("stand", offen=["Tabelle schreiben", "Nachsehen"], erledigt=["Flüge suchen"])
    r.schliesst("Die Flüge habe ich.")
    r.naechster()
    assert "Offen:\n- Tabelle schreiben" in r.gelesen[-1] and d.tools.activity.line() == "2 von 3: Tabelle schreiben"
    assert r.tut("folge", schritte=[k("Speichern")]).startswith("OK")
    assert "selbst nach" in r.tut("stand", offen=[], erledigt=["Flüge suchen", "Tabelle schreiben", "Nachsehen"], fertig=True)
    r.tut("stand", offen=[], erledigt=["Flüge suchen", "Tabelle schreiben", "Nachsehen"], fertig=True)
    r.schliesst("Drei Flüge stehen in der Tabelle.")
    zu_ende(d)
    assert welt.clicked() == ["Suchen", "Speichern"] and d.voice.said[-1] == "Drei Flüge stehen in der Tabelle." and len(d.abo.history) == 1
    assert [z["durchgaenge"] for z in ereignisse(d.log, "lang")] == [2] and d.tools.activity.line() == "" and karten(d) == (0, 0)
