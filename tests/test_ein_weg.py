"""Ein Satz, ein Weg: jeweils ein ganzer Satz vom Ohr bis zum Schluss, durch alle Teile von v9 zusammen (Vorausdenken, Denkstufe, Bestätigungen, Zeichnen im Strom, Folgen,
lange Aufträge). Nachgebaut sind nur Windows und Claude Code; Hauptprogramm, Abo-Weg, Werkzeug-Dienst, Pförtner und Karte sind die echten."""
import json
import threading
import time

import pytest

import attrappen as at
from dirigent import abo, dauer, texte, voraus
from dirigent.dauer import Dauerauftrag
from dirigent.pfoertner import Lage
from dirigent.satzstrom import Satzstrom
from dirigent.werkzeuge import Werkzeuge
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
    monkeypatch.setattr(dauer, "WARTE_S", (0.0, 0.0, 0.0))

    def neu(welt=None, ja=True, sprache="de", **gehirn):
        d = bau_alltag(opus=True)
        d.k["gehirn"].update({"gruendlichkeit": "low", **gehirn})
        welt = welt or Welt(("button", "a"))
        d.haende, d.freigabe = welt, at.Freigabe(ja)
        d.freigabe.offen, d.freigabe.seit = False, -1e9
        w = d.werkzeuge = Werkzeuge(welt, Augen(), d.buehne, d.mund, d.freigabe, d.k.regeln, d.protokoll, d.stopp)
        welt.uhr, welt.alle = w.uhr, [*welt.elem.values()]
        w.bild_nach_aktion = True
        h = abo.AboHirn(w, d.k, d.protokoll, tmp_path, melde=lambda s: d.buehne.sende({"art": "sage", "text": s}), claude=["claude"])
        h.prozesse, h.voraus_an_der_schranke = [], threading.Event()
        d.strom = h.strom = Satzstrom(d._claude_sagt)

        def starte(claude, gruendlichkeit, strom):
            q = Prozess(h._schluessel(claude, gruendlichkeit), h.uhr)
            q.stufe, q.strom, q.seit = gruendlichkeit, strom, q.seit - 10  # schon geladen
            h.prozesse.append(q)
            return q
        monkeypatch.setattr(h, "_starte", starte)
        echt = voraus.Schranke.warte
        monkeypatch.setattr(voraus.Schranke, "warte", lambda s, *a: (h.voraus_an_der_schranke.set(), echt(s, *a))[1])
        d.wege, d.weg, d.hirn, d.abo = {"abo": h}, "abo", h, h
        # verdrahtet wie in Dirigent.__init__
        d.dauer = w.dauer = Dauerauftrag(lambda t: d.hirn.auftrag(t), d.stopp, d.zettel, d.protokoll, tmp_path / "l.json")
        d.dauer.grenzenlos, d.dauer.frage_erlaubt = d._grenzenlos, lambda: False
        d.dauer.gerade, d.dauer.wird_lang, d.dauer.frage_nebenbei = w.gerade, d._wird_lang, d._frage_nebenbei
        w.hinweis, w.zurufe, w.zuruf_da, w.eilig = d.lang.erinnere, d.alltag.zurufe, d.alltag.zuruf_wartet, d.eilig
        w.antwort_nr, w.gerade.sende, w.gerade.gruendlich = (lambda: d.strom.nr), d.buehne.sende, d._denkt_gruendlich
        w.beharrlich = lambda: d._grenzenlos() and d._auftrag_mit_taste is True
        w.mit_taste, w.streng, w.fremde, w.nur_karte = (lambda: d._auftrag_mit_taste is True), d.streng, d.fremde, d.nur_karte
        w.gehirn, w.denkwahl = (lambda: (d.k["gehirn"]["modell"], d.weg)), d.denkwahl
        w.zettel = d.zettel
        texte.setze(sprache)
        h.vorwaermen()
        h.vorwaermen(reserve=True)
        gebaut.append(h)
        return d
    yield neu
    for h in gebaut:
        h.ende()


class Regie:
    """Claude Code für einen Auftrag. Fängt er schon beim Sprechen an, wartet er zuerst an der Schranke."""
    def __init__(self, d, beim_sprechen=True):
        self.d, self.h, self.c, self.gelesen = d, d.abo, None, []
        if beim_sprechen:
            assert d.voraus_moeglich() and d.voraus(1)
            bis(lambda: self.h.prozesse[0].geschickt.is_set() or self.h._voraus is None)
            self.c = Claude(self.h, self.h._voraus.p)
            self.c.wartet()

    def nimmt(self):
        """Der Claude Code, der den Auftrag wirklich bekam."""
        if self.c is not None:
            self.c.faden.join(10)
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
        nr = self.h.strom.nr
        self.c.antwortet((name, eingabe))
        bis(lambda: self.h.strom.nr > nr or not self.d.beschaeftigt())  # in Wirklichkeit schreibt Claude daran länger, als das Programm zum Lesen braucht
        e = self.h.dienst.rufe(name, eingabe, self.c.p.kennung)
        self.c.p.zeile(type="user", message={"content": [{"type": "tool_result"}]})
        return text_von(e)

    def schliesst(self, satz="OK"): self.c.fertig(satz)


def zu_ende(d, s=15.0): bis(lambda: not d.beschaeftigt() and not d.alltag.vorgemerkt and d.alltag._faden is None, s)


def karten(d): return len(d.freigabe.fragen), len(d.freigabe.countdowns)


# -- 1. Ein leichter Auftrag ------------------------------------------------------------------------------------------------------------
def test_leichter_auftrag_ein_versuch_eine_handlung_kein_wort(weg):
    d = weg(gruendlichkeit="high")  # auch bei hoher Grundstufe
    r = Regie(d)
    d.satz("Klick auf das Symbol von Spotify", True, nr=1)
    r.nimmt()
    assert "Auftrag: Klick auf das Symbol" in r.gelesen[0] and "stand" not in r.gelesen[0] and "Hinweis des Programms" not in r.gelesen[0]
    r.tut("oeffne", name="Spotify")
    r.schliesst("OK")
    zu_ende(d)
    assert [z["ergebnis"] for z in ereignisse(d.protokoll, "voraus")] == ["genutzt"] and d.mund.gesagt == [] and karten(d) == (0, 0)
    assert [t[0] for t in d.haende.taten()] == ["oeffne"] and len(ereignisse(d.protokoll, "aufruf")) == 1
    assert [p["text"] for p in d.buehne.post if p["art"] == "stand"] == ["öffnet Spotify", ""]  # und kein "denkt gründlich nach": Leichtes denkt nie lange
    assert not d.dauer.dran and ereignisse(d.protokoll, "lang") == []


# -- 2. "Überleg gut und ..." --------------------------------------------------------------------------------------------------------------
def test_gruendlicher_auftrag_verwirft_den_versuch_und_nimmt_die_richtige_stufe(weg):
    d = weg()
    r = Regie(d)
    vorher = r.c.p
    d.satz("Überleg gut und erklär mir, warum der Himmel blau ist", True, nr=1)
    r.nimmt()
    assert r.c.p is not vorher and r.c.p.stufe == "high" and "Auftrag: Überleg gut" in r.gelesen[-1] and vorher.beendet.wait(5)
    assert [p["text"] for p in d.buehne.post if p["art"] == "stand"] == ["denkt gründlich nach"]
    r.schliesst("Weil blaues Licht stärker gestreut wird.")
    zu_ende(d)
    assert [z["ergebnis"] for z in ereignisse(d.protokoll, "voraus")] == ["verworfen"] and d.haende.taten() == [] and d.mund.gesagt[-1].startswith("Weil blaues Licht")
    assert sum("Zeit" in s or "dauert" in s for s in d.mund.gesagt) <= 1  # nur einer sagt, dass es dauert


# -- 3. Eine Folge: Schritt 3 braucht eine Karte, Schritt 4 klappt nicht ----------------------------------------------------------------------
MAIL = Lage("outlook.exe", "Neue Nachricht - Outlook")
FOLGE = [k("Datei"), k("Kopie"), k("Löschen"), k("Fertig", bis_s=0.2), k("Schliessen")]


def outlook(): return Welt(*(("button", n) for n in ("Datei", "Kopie", "Löschen", "Schliessen")), vorn=MAIL)


@pytest.mark.parametrize("ja", [True, False])
def test_folge_mit_karte_mitten_drin_und_einem_schritt_der_klemmt(weg, ja):
    d = weg(outlook(), ja=ja)
    r = Regie(d)
    d.satz("Räum diese Mail auf", True, nr=1)
    r.nimmt()
    text = r.tut("folge", schritte=FOLGE)
    assert sum(karten(d)) == 1 and d.haende.geklickt() == (["Datei", "Kopie", "Löschen"] if ja else ["Datei", "Kopie"])
    assert ("HALT bei Schritt 4 von 5" in text and "3 klick «Löschen»" in text and "«Fertig» ist nicht da" in text) if ja else ("HALT bei Schritt 3 von 5" in text and "nicht freigegeben" in text)
    r.schliesst("Ein Knopf fehlte, der Rest ist erledigt.")
    zu_ende(d)
    assert d.mund.gesagt[-1] == "Ein Knopf fehlte, der Rest ist erledigt." and len([z for z in ereignisse(d.protokoll, "aufruf")]) == 1


# -- 4. Befehle im Terminal ---------------------------------------------------------------------------------------------------------------
def test_befehle_die_er_genannt_hat_laufen_ohne_ja(weg):
    d = weg(Terminal({"git add .": ("", 0), "git status": ("clean", 0)}))
    r = Regie(d)
    d.satz("Führ im Terminal git add . aus und dann git status", True, nr=1)
    r.nimmt()
    text = r.tut("folge", schritte=[b("git add ."), b("git status")])
    r.schliesst("Alles sauber.")
    zu_ende(d)
    assert text.startswith("OK, alle 2 Schritte") and "clean" in text and d.haende.gelaufen == ["git add .", "git status"] and d.freigabe.fragen == [] and len(d.freigabe.countdowns) == 1


def test_ein_befehl_den_er_nicht_nannte_braucht_ein_ja_fuer_die_ganze_reihe(weg):
    d = weg(Terminal({}), ja=False)
    r = Regie(d)
    d.satz("Führ im Terminal git add . aus und dann git status", True, nr=1)
    r.nimmt()
    text = r.tut("folge", schritte=[b("git add ."), b("npm install left-pad"), b("git status")])
    assert len(d.freigabe.fragen) == 1 and "npm install left-pad" in d.freigabe.fragen[0][2] and "git add ." in d.freigabe.fragen[0][2]
    assert d.haende.gelaufen == [] and "nicht freigegeben" in text
    r.schliesst("Dann lasse ich es.")
    zu_ende(d)


@pytest.mark.parametrize("bleib", [False, True])
def test_ein_fehler_in_der_reihe_haelt_an_und_mit_bleib_dran_geht_es_anders_weiter(weg, bleib):
    d = weg(Terminal({"git pull": ("fatal: not a git repository", 0), "git clone x": ("done.", 0)}))
    r = Regie(d)
    d.satz("Hol im Terminal das Neueste und installier es", True, nr=1)
    r.nimmt()
    if bleib:
        d.satz("Morph, bleib dran, bis alles fertig ist", False)
        assert d.beschaeftigt() and d.lang.bleibt
    text = r.tut("folge", schritte=[b("git pull"), b("npm install")])
    assert "meldet einen Fehler: fatal" in text and d.haende.gelaufen == ["git pull"] and len(d.freigabe.fragen) == 1
    assert ("dranbleiben" in text) is bleib
    r.schliesst("Das konnte ich nicht holen, der Ordner ist kein Repository.")
    if bleib:
        r.naechster()
        assert "Hol im Terminal das Neueste" in r.gelesen[-1] and "kein Repository" in r.gelesen[-1]
        assert "OK, alle 1 Schritte" in r.tut("folge", schritte=[b("git clone x")])
        assert len(d.freigabe.fragen) == 2  # ein Befehl, der nicht auf der Karte stand: wieder eine Karte. Dranbleiben gibt keine Rechte
        r.schliesst("Jetzt ist es da.")
    zu_ende(d)
    assert d.mund.gesagt[-1].startswith("Jetzt ist es da" if bleib else "Das konnte ich nicht") and d.haende.gelaufen == (["git pull", "git clone x"] if bleib else ["git pull"])


# -- 5. Zeichnen im Strom, und eine Folge steht an --------------------------------------------------------------------------------------------
def test_zeichnung_aus_dem_strom_und_die_folge_wartet_bis_sie_ganz_da_ist(weg):
    d = weg(Welt(("button", "Weiter"), ("button", "Fertig")))
    r = Regie(d)
    d.satz("Zeichne den Kreislauf und klick dann auf Weiter und Fertig", True, nr=1)
    c = r.nimmt()
    p, formen = c.p, [{"form": "kasten", "text": "Verdunstung", "name": "a"}, {"form": "kasten", "text": "Regen", "name": "b"}]
    roh = [json.dumps({"formen": formen}, ensure_ascii=False), json.dumps({"schritte": [k("Weiter"), k("Fertig")]}, ensure_ascii=False)]
    p.teil(type="message_start")
    for i, (name, text) in enumerate(zip(("zeichne", "folge"), roh), 1):
        p.teil(type="content_block_start", index=i, content_block={"type": "tool_use", "id": f"t{i}", "name": f"mcp__dirigent__{name}", "input": {}})
        p.teil(type="content_block_delta", index=i, delta={"type": "input_json_delta", "partial_json": text[:len(text) - 4]})
        time.sleep(0.05)
        assert d.haende.geklickt() == []  # eine halbe Folge ist keine
        p.teil(type="content_block_delta", index=i, delta={"type": "input_json_delta", "partial_json": text[len(text) - 4:]})
        p.teil(type="content_block_stop", index=i)
    p.zeile(type="assistant", message={"content": [{"type": "tool_use", "id": f"t{i}", "name": f"mcp__dirigent__{n}", "input": json.loads(t)} for i, (n, t) in enumerate(zip(("zeichne", "folge"), roh), 1)]})
    p.teil(type="message_stop")
    c.ruft("zeichne", formen=formen)
    e = c.ruft("folge", schritte=[k("Weiter"), k("Fertig")])
    r.schliesst("OK")
    zu_ende(d)
    assert text_von(e).startswith("OK, alle 2 Schritte") and d.haende.geklickt() == ["Weiter", "Fertig"]
    gezeichnet = [f.get("text") for x in d.buehne.post if x["art"] == "zeichne" for f in x["formen"]]
    assert gezeichnet.count("Verdunstung") == 1 and gezeichnet.count("Regen") == 1


# -- 6. Stopp, Maus und Zuruf an jeder Stelle ----------------------------------------------------------------------------------------------------
def test_stopp_an_der_schranke(weg):
    d = weg()
    r = Regie(d)
    d.satz("Stopp", True, nr=1)
    r.c.faden.join(5)
    assert r.c.ergebnisse[0]["isError"] and d.haende.taten() == [] and d.abo._voraus is None


@pytest.mark.parametrize("wie", ["stopp", "maus"])
@pytest.mark.parametrize("stelle", ["Datei", "Kopie", "karte", "danach"])
def test_stopp_und_maus_an_jeder_stelle_der_folge(weg, wie, stelle):
    welt = outlook()
    d = weg(welt)
    r = Regie(d)
    d.satz("Räum diese Mail auf", True, nr=1)
    r.nimmt()

    def halt():
        if wie == "stopp":
            d.satz("Stopp", True)
        else:
            welt.uebernommen = lambda: True
    if stelle == "karte":
        echt = d.freigabe.countdown, d.freigabe.frage
        d.freigabe.countdown = lambda *a, **kw: (halt(), False)[1]
        d.freigabe.frage = lambda *a, **kw: (halt(), False)[1]
        assert echt
    elif stelle != "danach":
        welt.bei[stelle] = halt
    schritte = FOLGE[:3] if stelle != "danach" else [k("Datei"), k("Gibt es nicht", bis_s=15)]
    if stelle == "danach":  # während er auf ein Ziel wartet
        threading.Timer(0.3, halt).start()
    text = r.tut("folge", schritte=schritte)
    assert "Angehalten" in text and welt.geklickt() == {"Datei": ["Datei"], "Kopie": ["Datei", "Kopie"], "karte": ["Datei", "Kopie"], "danach": ["Datei"]}[stelle]
    assert "Angehalten" in r.tut("type", text="noch etwas")  # auch danach nichts mehr
    zu_ende(d)
    assert not [t for t in welt.tat if t[0] == "tippe"] and d.werkzeuge.gerade.satz() == "" and not d.dauer.dran and len(ereignisse(d.protokoll, "lang")) == 0


def test_stopp_mitten_in_der_befehlsreihe(weg):
    welt = Terminal({"git fetch": ("", 1e9)})
    d = weg(welt)
    r = Regie(d)
    d.satz("Führ im Terminal git fetch aus und dann git status", True, nr=1)
    r.nimmt()
    threading.Timer(0.4, lambda: d.satz("Stopp", True)).start()
    assert "Angehalten" in r.tut("folge", schritte=[b("git fetch"), b("git status")]) and welt.gelaufen == ["git fetch"]
    zu_ende(d)


def test_nein_die_andere_mitten_in_der_folge(weg):
    welt = Welt(("button", "Weiter"), ("button", "Rot"), ("button", "Fertig"))
    d = weg(welt)
    r = Regie(d)
    d.satz("Klick dich durch und nimm die rote", True, nr=1)
    r.nimmt()
    welt.bei["Weiter"] = lambda: d.satz("Nein, die andere", True)
    text = r.tut("folge", schritte=[k("Weiter"), k("Rot"), k("Fertig")])
    assert "Angehalten" in text and welt.geklickt() == ["Weiter"]
    r.naechster()  # und der Satz kommt gleich als Nächstes dran, mit dem Verlauf davor
    assert "Auftrag: Nein, die andere" in r.gelesen[-1] and "Klick dich durch" in r.gelesen[-1]
    r.schliesst("OK")
    zu_ende(d)


def test_ein_satz_dazu_haelt_die_folge_vor_dem_naechsten_schritt_an(weg):
    welt = Welt(("button", "Weiter"), ("button", "Rot"), ("button", "Fertig"))
    d = weg(welt)
    r = Regie(d)
    d.satz("Klick dich durch und nimm die rote", True, nr=1)
    r.nimmt()
    welt.bei["Weiter"] = lambda: d.satz("Und setz oben noch den Haken", True)
    text = r.tut("folge", schritte=[k("Weiter"), k("Rot"), k("Fertig")])
    assert "HALT bei Schritt 2 von 3" in text and "«Und setz oben noch den Haken»" in text and d.werkzeuge.zuruf_code in text and welt.geklickt() == ["Weiter"]
    assert r.tut("folge", schritte=[k("Rot"), k("Fertig")]).startswith("OK")
    r.schliesst("OK")
    zu_ende(d)
    assert d.alltag.vorgemerkt == [] and len(d.abo.verlauf) == 1


# -- 7. Ein ganzer englischer Satz bei deutscher Einstellung -------------------------------------------------------------------------------------
def test_ein_englischer_satz_bekommt_ueberall_englisch(weg):
    d = weg(outlook(), ja=False)
    r = Regie(d)
    d.satz("Please go through all the messages one by one and delete the old ones", True, nr=1)
    r.nimmt()
    assert "Antwortsprache: Englisch" in r.gelesen[0]
    r.tut("stand", offen=["Read messages", "Delete old ones", "Check"], erledigt=[])
    assert d.mund.gesagt[-1] == "This will take a while, 3 steps. First: Read messages." and [p["text"] for p in d.buehne.post if p["art"] == "stand"][-1] == "1 of 3: Read messages"
    d.satz("What are you doing?", True)
    assert d.mund.gesagt[-1].startswith("Step 1 of 3: Read messages.")
    r.tut("folge", schritte=[k("Datei"), k("Löschen")])
    karte = (d.freigabe.fragen or d.freigabe.countdowns)[0]
    assert "Klick" not in karte[0] and "«Löschen»" in karte[0]
    r.tut("stand", offen=[], erledigt=["Read messages"], wartet=["Delete old ones"], fertig=True)
    r.schliesst("I read them all; deleting still needs your okay.")
    zu_ende(d)
    assert texte.sprache() == "de"


# -- Ein langer Auftrag über zwei Durchgänge, mit Folge -----------------------------------------------------------------------------------------------
def test_langer_auftrag_durch_alle_teile(weg):
    welt = Welt(("button", "Suchen"), ("button", "Speichern"))
    d = weg(welt)
    d._dauert_gesagt = False
    r = Regie(d)
    d.satz("Such die drei billigsten Flüge nach Seattle und schreib sie in eine Tabelle", True, nr=1)
    r.nimmt()
    assert "`stand`" in r.gelesen[0]  # der halbe Satz dazu, ohne eigene Runde
    r.tut("stand", offen=["Flüge suchen", "Tabelle schreiben", "Nachsehen"], erledigt=[])
    assert d._dauert_gesagt is True  # ab jetzt schweigt der Hinweis nach acht Sekunden
    assert r.tut("folge", schritte=[k("Suchen")]).startswith("OK")
    r.tut("stand", offen=["Tabelle schreiben", "Nachsehen"], erledigt=["Flüge suchen"])
    r.schliesst("Die Flüge habe ich.")
    r.naechster()
    assert "Offen:\n- Tabelle schreiben" in r.gelesen[-1] and d.werkzeuge.gerade.zeile() == "2 von 3: Tabelle schreiben"
    assert r.tut("folge", schritte=[k("Speichern")]).startswith("OK")
    assert "selbst nach" in r.tut("stand", offen=[], erledigt=["Flüge suchen", "Tabelle schreiben", "Nachsehen"], fertig=True)
    r.tut("stand", offen=[], erledigt=["Flüge suchen", "Tabelle schreiben", "Nachsehen"], fertig=True)
    r.schliesst("Drei Flüge stehen in der Tabelle.")
    zu_ende(d)
    assert welt.geklickt() == ["Suchen", "Speichern"] and d.mund.gesagt[-1] == "Drei Flüge stehen in der Tabelle." and len(d.abo.verlauf) == 1
    assert [z["durchgaenge"] for z in ereignisse(d.protokoll, "lang")] == [2] and d.werkzeuge.gerade.zeile() == "" and karten(d) == (0, 0)
