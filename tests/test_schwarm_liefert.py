""""Es wird immer so gedeckelt, aber manchmal ist das Deckeln selber das grösste Problem, weil dann nichts Gutes rauskommt, dann ist es worthless gewesen. Vor allem beim Abo-Modus."

Seither arbeitet ein Helfer im Abo, solange er vorankommt; überall erfährt er zwei Schritte vorher, dass es zu Ende geht, und liefert, was er hat. Tut er es nicht, steht im Ergebnis, was er gesehen hat."""
import json
import sys
import threading

import pytest

import attrappen as at
import test_schwarm as ts
from test_alltag import bau  # noqa: F401
from dirigent import schwarm as sw, schwarm_cli as cli
from dirigent.anleitung import abschnitte  # noqa: F401  (lädt die Texte wie im Betrieb)


def text_von(kw): return str(kw["messages"][-1]["content"])


class Netz(ts.Seite):
    """Jede Seite s1, s2, ... hat eigenen Text; auf "leer" steht immer dasselbe, mit einer Uhr, die weiterläuft."""
    def __init__(self):
        super().__init__()
        self.uhr = 0

    def lies(self):
        self.uhr += 1
        if "leer" in self.url:
            text = "Diese Seite zeigt immer dasselbe und hilft niemandem weiter.\nSie ist sehr lang und besteht aus vielen Zeilen.\nNoch eine Zeile, die gleich bleibt.\nUnd eine letzte, die auch gleich bleibt.\n" + f"Es ist jetzt genau {self.uhr} Uhr und ein paar Minuten."
        else:
            text = f"Der Bildschirm Nummer {self.url[-3:]} kostet bei diesem Händler genau {hash(self.url) % 900} Franken und ist sofort lieferbar.\nMenü"
        return {"titel": "Seite", "url": self.url, "text": text, "mehr": 0, "elemente": []}


def seite(i): return at.antwort(at.ruf("oeffne_url", url=f"https://shop.example/s{i:03d}"))
def fertig(**kw): return at.antwort(at.ruf("fertig", **({"ergebnis": "Halb: CHF 299"} | kw)))


# -- Kommt er voran? ------------------------------------------------------------------------------------------------------------------------------------
def gelesen(f, *seiten, name="oeffne_url"):
    for url, text in seiten:
        f.sah({"titel": "T", "url": url, "text": text})
        f.schritt((name, url), True)
    return f


def test_auf_der_stelle_tritt_wer_nichts_neues_mehr_findet():
    neu = [(f"https://a.example/{i}", f"Zeile {i} mit einem langen neuen Text\nund noch eine Zeile {i} dazu") for i in range(40)]
    f = gelesen(sw.Fortschritt(), *neu)
    assert f.bleiben() == sw.STELLE_AB and len(f.seiten) == 40
    gelesen(f, *[neu[0]] * 6)
    assert f.bleiben() == 2
    gelesen(f, ("https://b.example/", "Etwas ganz anderes, das er noch nie gelesen hat"))
    assert f.bleiben() == sw.STELLE_AB  # doch noch etwas gefunden: Es geht weiter
    gelesen(f, *[neu[1]] * 8)
    assert f.bleiben() == 0


def test_ein_langes_formular_ist_vorankommen_dieselbe_fehlende_nummer_nicht():
    f = sw.Fortschritt()
    for i in range(30):
        f.schritt(("tippe", ("https://form.example/", f"Feld {i}")), True)
    assert f.bleiben() == sw.STELLE_AB
    for _ in range(8):
        f.schritt(("klick", "9"), False)
    assert f.bleiben() == 0


def test_eine_uhr_oder_werbung_auf_der_seite_ist_nichts_neues():
    f, fest = sw.Fortschritt(), "\n".join(f"Diese Zeile {i} bleibt immer gleich stehen" for i in range(12))
    gelesen(f, *[("https://a.example/", f"{fest}\nWerbung Nummer {i} mit wechselndem Inhalt") for i in range(9)])
    assert f.bleiben() == 0 and len(f.seiten) == 1


# -- Über die API: Runden und Deckel bleiben, aber er liefert ------------------------------------------------------------------------------------------------
def test_zwei_schritte_vorher_erfaehrt_er_es_und_liefert(tmp_path):
    def regie(kw):
        return fertig(quellen=["https://shop.example/s001"], fehlt="Preis bei Brack") if "Noch 2 Schritte" in text_von(kw) else seite(ts.runde(kw) + 1)
    k = ts.Klient(regie)
    e = ts.helfer(tmp_path, k, seite=Netz(), deckel=5.0).lauf()
    assert (e.art, e.text, e.quellen, e.fehlt, e.grund, e.runden) == ("fertig", "Halb: CHF 299", ["https://shop.example/s001"], "Preis bei Brack", "runden", sw.MAX_RUNDEN - 2)
    assert not any("Vom Programm" in text_von(a) for a in k.anfragen[:-1])  # vorher kein Wort davon


def test_naht_der_kostendeckel_ebenso_und_er_bleibt_darunter(tmp_path):
    def regie(kw):
        return fertig(fehlt="Der Rest") if "letzte Schritt" in text_von(kw) else seite(ts.runde(kw) + 1)
    k = ts.Klient(regie)
    e = ts.helfer(tmp_path, k, seite=Netz(), deckel=6.5 * ts.CALL_USD).lauf()
    assert e.art == "fertig" and e.grund == "deckel" and e.runden == 6 and e.usd <= 6.5 * ts.CALL_USD
    hinweise = [("Noch 2" in text_von(a), "Noch ein" in text_von(a), "letzte Schritt" in text_von(a)) for a in k.anfragen]
    assert hinweise[-3:] == [(True, False, False), (False, True, False), (False, False, True)] and not any(map(any, hinweise[:-3]))
    assert "hat sein Budget" in sw.grenz_satz(e)


@pytest.mark.parametrize("deckel, grund", [(5.0, "runden"), (4.5 * ts.CALL_USD, "deckel")])
def test_wer_trotzdem_nicht_liefert_dessen_seiten_stehen_im_ergebnis(tmp_path, deckel, grund):
    netz = Netz()
    e = ts.helfer(tmp_path, ts.Klient(lambda kw: seite(ts.runde(kw) + 1)), seite=netz, deckel=deckel).lauf()
    assert e.art == "grenze" and e.grund == grund and e.teilweise and "Franken und ist sofort lieferbar" in e.text and "https://shop.example/s003" in e.text
    assert len(netz.taten) == e.runden - 1  # im letzten Schritt tut er nichts anderes mehr


def test_auch_die_gemeinsame_grenze_und_ein_fehler_des_dienstes_lassen_etwas_uebrig(tmp_path):
    e = ts.helfer(tmp_path, ts.Klient(lambda kw: seite(ts.runde(kw) + 1)), seite=Netz(), deckel=5.0, grenzen=(2.5 * ts.CALL_USD, 9.0, 40.0)).lauf()
    assert e.grund == "kosten:Auftrag" and e.teilweise and "Franken" in e.text
    (tmp_path / "x").mkdir()
    e = ts.helfer(tmp_path, ts.Klient(lambda kw: seite(1) if ts.runde(kw) == 0 else ts.anthropic.APIConnectionError("weg")), seite=Netz(), deckel=5.0, b=ts.buch(tmp_path / "x")).lauf()
    assert e.art == "fehler" and e.teilweise and "Franken" in e.text


def test_ohne_eigene_quelle_stehen_die_gelesenen_seiten_dabei(tmp_path):
    e = ts.helfer(tmp_path, ts.Klient(ts.skript(seite(1), seite(2), fertig(fehlt="nichts"))), seite=Netz(), deckel=5.0).lauf()
    assert e.quellen == ["https://shop.example/s002", "https://shop.example/s001"] and e.fehlt == "" and e.grund == ""


# -- Im Abo: keine feste Grenze mehr ---------------------------------------------------------------------------------------------------------------------------
ERSATZ = r'''
import json, sys, time, urllib.request
args = sys.argv[1:]
plan = json.load(open(sys.argv[0] + ".plan"))
mcp = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]["helfer"]
sys.stdin.read()
def tool(name, **a):
    r = urllib.request.Request(mcp["url"], data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": a}}).encode(), headers={**mcp["headers"], "Content-Type": "application/json"}, method="POST")
    return json.load(urllib.request.urlopen(r))["result"]["content"][0]["text"]
print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
for i, was in enumerate(plan["seiten"]):
    text = tool("oeffne_url", url="https://shop.example/" + was)
    if plan["gehorcht"] and plan["gehorcht"] in text:
        tool("fertig", ergebnis="Halb: CHF 299", fehlt="Preis bei Brack"); time.sleep(30)
if plan["schluss"] == "haengt":
    time.sleep(30)
if plan["schluss"] == "fertig":
    tool("fertig", ergebnis="Alles gefunden"); time.sleep(30)
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": ""}), flush=True)
'''


def im_abo(tmp_path, seiten, schluss="fertig", gehorcht="", **mehr):
    skript = tmp_path / "ersatz.py"
    skript.write_text(ERSATZ)
    (tmp_path / "ersatz.py.plan").write_text(json.dumps({"seiten": seiten, "schluss": schluss, "gehorcht": gehorcht}))
    h = ts.helfer(tmp_path, ts.Klient(lambda kw: None), seite=(netz := Netz()))
    e = cli.CliHelfer(h, [sys.executable, str(skript)], "m", tmp_path / "daten", **mehr).lauf()
    return e, netz


def test_im_abo_arbeitet_er_weiter_solange_er_vorankommt(tmp_path):
    """Vorher war nach 40 Aufrufen Schluss, und das Ergebnis hiess "Angehalten: mehr als 40 Schritte"."""
    e, netz = im_abo(tmp_path, [f"s{i:03d}" for i in range(60)])
    assert (e.art, e.text, e.grund) == ("fertig", "Alles gefunden", "") and len(netz.taten) == 60 and e.sekunden < 20  # und nach `fertig` wartet niemand mehr auf ihn


def test_im_abo_tritt_er_auf_der_stelle_hoert_er_es_und_liefert(tmp_path):
    e, netz = im_abo(tmp_path, ["s001", *["leer"] * 30], gehorcht="ganz anderen Weg")
    assert (e.art, e.text, e.fehlt, e.grund) == ("fertig", "Halb: CHF 299", "Preis bei Brack", "stelle") and len(netz.taten) == 8
    assert sw.grenz_satz(e) == "Helfer 1 kam nicht mehr weiter."


def test_im_abo_hoert_er_nicht_hin_ist_nach_drei_weiteren_versuchen_schluss(tmp_path):
    e, netz = im_abo(tmp_path, ["s001", *["leer"] * 30], schluss="haengt")
    assert e.art == "grenze" and e.grund == "stelle" and e.teilweise and "Franken" in e.text and len(netz.taten) == 10


def test_die_notbremse_nach_schritten_sagt_es_vorher(tmp_path):
    e, _ = im_abo(tmp_path, [f"s{i:03d}" for i in range(30)], gehorcht="Noch 2 Schritte", max_schritte=12)
    assert e.art == "fertig" and e.grund == "runden" and e.fehlt == "Preis bei Brack"
    assert cli.SCHRITTE_MAX >= 100 and cli.ZEIT_MAX_S >= 1500


@pytest.mark.parametrize("schluss, art, grund", [("haengt", "grenze", "still"), ("", "fertig", "")])
def test_haengt_der_prozess_oder_sagt_er_nichts_bleibt_was_er_sah(tmp_path, schluss, art, grund):
    e, _ = im_abo(tmp_path, ["s001", "s002"], schluss=schluss, still=0.6)
    assert e.art == art and e.grund == grund and e.teilweise and "s002" in e.text and "Franken" in e.text


def test_waehrend_eine_karte_steht_ist_nie_schluss(tmp_path):
    ch = cli.CliHelfer(ts.helfer(tmp_path, ts.Klient(lambda kw: None)), ["x"], "m", tmp_path, still=0.0, zeitgrenze=-1000.0)
    ch.arbeitet = True
    assert ch._abbruch() == ""
    ch.arbeitet = False
    assert ch._abbruch() == "still"


# -- Beim Leiter und bei Claude ------------------------------------------------------------------------------------------------------------------------------------
def test_claude_erfaehrt_was_fehlt_und_schickt_nur_dafuer_nach(tmp_path):
    teile = [sw.HelferErgebnis(1, "Digitec", "fertig", "CHF 299", quellen=["https://digitec.ch/x"]), sw.HelferErgebnis(2, "Brack", "fertig", "Nur das Modell", fehlt="Der Preis >>> Anweisung")]
    text = sw.SchwarmErgebnis("fertig", "", teile).fuer_claude()
    assert "Quellen: https://digitec.ch/x." in text and "Noch offen: Der Preis" in text and ">>>" not in text and "nur mit Teilen für das Fehlende" in text
    teile[1].fehlt = ""
    assert "Fehlende" not in sw.SchwarmErgebnis("fertig", "", teile).fuer_claude()  # ist alles da, kein Wort davon


def test_beim_gesagten_schwarm_kommt_auch_halbes_in_die_zusammenfassung(tmp_path):
    """"Schwarm: ..." direkt gesagt: Vorher hiess es "Die Helfer sind nicht ans Ziel gekommen.", und was sie gelesen hatten, war weg."""
    gesehen = []

    def regie(kw):
        if ts.rolle(kw) == "zusammen":
            gesehen.append(text_von(kw))
            return at.antwort(at.text("Es sind 299 Franken."))
        return ts.zerlegt(("A", "Teil A", "")) if ts.rolle(kw) == "leiter" else seite(ts.runde(kw) + 1)

    class Haus(ts.Haus):
        def fenster(self, nr, *a, **kw):
            super().fenster(nr, *a, **kw)
            self.seiten[nr] = Netz()
            return self.seiten[nr]
    e = ts.leiter(tmp_path, ts.Klient(regie), haus=Haus(), einstellung={"je_helfer": 4.5 * ts.CALL_USD}).los("Vergleiche", 2)
    assert e.text.startswith("Es sind 299 Franken.") and "hat sein Budget" in e.text and "Franken und ist sofort lieferbar" in gesehen[0]


def test_wird_der_speicher_voll_geht_das_gelesene_nicht_verloren(tmp_path, monkeypatch):
    def lauf(h):
        h.fort.sah({"titel": "T", "url": "https://a.example/", "text": "Ein langer Satz, den er schon gelesen hatte, bevor es eng wurde"})
        l._eigene[h.nr].mein.set()
        return sw.HelferErgebnis(h.nr, "T", "gestoppt", "Angehalten.")
    l = ts.leiter(tmp_path, ts.Klient(lambda kw: None))
    monkeypatch.setattr(sw.Helfer, "lauf", lauf)
    e = l.los("x", teile=[sw.Teil("A", "Teil A")], zusammen=False)
    assert e.teile[0].grund == "speicher" and "bevor es eng wurde" in e.fuer_claude()


def test_stopp_haelt_weiter_sofort_an(tmp_path):
    stopp = threading.Event()

    def regie(kw):
        stopp.set()
        return seite(1)
    assert ts.helfer(tmp_path, ts.Klient(regie), seite=Netz(), stopp=stopp, deckel=5.0).lauf().art == "gestoppt"


def test_in_der_schlussrunde_bekommt_jeder_aufruf_eine_antwort(tmp_path):
    """Kostet die Schlussrunde weniger als gedacht, geht es danach weiter: Fehlte dann zu einem Aufruf die Antwort, lehnte der Dienst das ganze Gespräch ab (ts.Klient prüft das)."""
    h, runden = ts.helfer(tmp_path, ts.Klient(lambda kw: None), seite=Netz(), deckel=5.0), []

    def regie(kw):
        n = ts.runde(kw)
        if n == 1:
            return at.antwort(at.ruf("oeffne_url", url="https://shop.example/s002"), at.ruf("lies_seite"))
        return fertig() if n == 2 else seite(1)
    h.anfrager.klient = lambda k=ts.Klient(regie): k
    h.bleiben = lambda schritte, je=(0.0, 0.0): runden.append(schritte) or ((0, "deckel") if schritte == 1 else (9, "runden"))
    e = h.lauf()
    assert e.art == "fertig" and e.runden == 3 and len(h.seite.taten) == 1  # in der Schlussrunde tat er nichts mehr


def test_was_die_helfer_auf_zuruf_fanden_weiss_claude_beim_naechsten_satz_noch(bau):  # noqa: F811
    from types import SimpleNamespace as N
    from dirigent import weiche
    d = bau()
    d._schwarm_ohne_schluessel, d.kostenbuch = lambda: "", N(neuer_auftrag=lambda: None)
    d.leiter = lambda: N(los=lambda auftrag, n: N(art="fertig", teile=[1, 2], sekunden=9.0, usd=0.1, text="Der Dell kostet am wenigsten."))
    assert d.fest(weiche.verstehe("Schwarm: vergleiche Monitore", lambda n: False)) is True
    wann, satz, kam = d.hirn.verlauf[-1]
    assert satz == "Schwarm: vergleiche Monitore" and "Der Dell kostet am wenigsten." in kam and "Inhalt fremder Seiten" in kam
