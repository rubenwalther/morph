import datetime as dt
import json
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import hirn as hirnmodul  # noqa: E402
from dirigent import konfig, kosten, weiche  # noqa: E402
from dirigent.koordinaten import Abbild, resized_size  # noqa: E402
from dirigent.pfoertner import ERLAUBT, FRAGEN, VERBOTEN, Lage, pruefe, zahlungsdaten  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.uia import Element  # noqa: E402
from dirigent.werkzeuge import EIGENE, VORIGER_FEHLER, FalscheEingabe, Gestoppt, Werkzeuge, pruefe_schema  # noqa: E402

K = konfig.lies()
R = K.regeln


def bau(ja=False, **kw):
    w = Werkzeuge(at.Haende(), at.Augen(**kw), at.Buehne(), at.Mund(), at.Freigabe(ja), R, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def hirn(tmp_path, klient, w, grenzen=(1.0, 5.0, 40.0), opus=False):
    k = konfig.Konfig({**K.werte, "gehirn": {**K["gehirn"], "modell": "claude-opus-5-5", "schnell": True}}, R) if opus else K
    return hirnmodul.Hirn(klient, w, k, kosten.Kostenbuch(tmp_path / "k.json", *grenzen), w.protokoll)


# -- Koordinaten ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("b,h", [(1920, 1080), (2560, 1440), (3840, 2160), (3440, 1440), (1080, 1920), (1366, 768)])
def test_bild_passt_und_geht_hin_und_zurueck(b, h):
    import math
    w, k = resized_size(b, h)
    assert math.ceil(w / 28) * 28 <= 1932 and math.ceil(w / 28) * math.ceil(k / 28) <= 2800
    a = Abbild.von(-b, 100, b, h)  # Monitor links vom Hauptschirm
    for x, y in [(0, 0), (w - 1, k - 1), (w // 2, k // 3)]:
        sx, sy = a.zum_schirm(x, y)
        assert a.drin(sx, sy)
        bx, by = a.zum_bild(sx, sy)
        assert abs(bx - x) <= 1 and abs(by - y) <= 1
    assert a.drin(*a.zum_schirm(99999, -5))


def test_full_hd_bleibt_unveraendert():
    assert resized_size(1920, 1080) == (1920, 1080)


# -- Pförtner ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("aktion,daten,lage,soll", [
    ("type", {"text": "hallo"}, Lage("notepad.exe", "Editor", "Text", "edit"), ERLAUBT),
    ("type", {"text": "geheim"}, Lage("chrome.exe", "Login", "Passwort", "edit", True), VERBOTEN),
    ("key", {"text": "ctrl+v"}, Lage("chrome.exe", "Login", "Passwort", "edit", True), VERBOTEN),
    ("key", {"text": "Tab"}, Lage("chrome.exe", "Login", "Passwort", "edit", True), ERLAUBT),
    ("type", {"text": "4242 4242 4242 4242"}, Lage("notepad.exe"), VERBOTEN),
    ("type", {"text": "CH93 0076 2011 6238 5295 7"}, Lage("notepad.exe"), VERBOTEN),
    ("type", {"text": "dir\n"}, Lage("WindowsTerminal.exe", "PowerShell"), FRAGEN),
    ("key", {"text": "Return"}, Lage("slack.exe", "Projektgruppe", "Nachricht", "edit"), FRAGEN),
    ("key", {"text": "Return"}, Lage("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit", wert="wetter bern"), ERLAUBT),
    ("key", {"text": "Return"}, Lage("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), FRAGEN),  # Inhalt unbekannt
    ("key", {"text": "Return"}, Lage("chrome.exe", "Gmail", "Nachrichtentext", "edit"), FRAGEN),
    ("key", {"text": "Return"}, Lage("chrome.exe", "x", lesbar=False), FRAGEN),
    ("key", {"text": "Return"}, Lage("Code.exe", "main.py", "Terminal 1", "edit"), FRAGEN),
    ("key", {"text": "ctrl+Return"}, Lage("Code.exe", "main.py", "Message", "edit"), FRAGEN),
    ("key", {"text": "super+r"}, Lage("explorer.exe"), FRAGEN),
    ("key", {"text": "Delete"}, Lage("explorer.exe", "Dokumente", "brief.docx", "listitem"), FRAGEN),
    ("key", {"text": "Delete"}, Lage("notepad.exe"), ERLAUBT),
    ("key", {"text": "space"}, Lage("chrome.exe", "Gmail", "Senden", "button"), FRAGEN),
    ("left_click", {}, Lage("chrome.exe", "Gmail", "Senden \u202a(Strg+Enter)\u202c", "button"), FRAGEN),
    ("left_click", {}, Lage("chrome.exe", "Gmail", "Posteingang", "hyperlink"), ERLAUBT),
    ("left_click", {}, Lage("chrome.exe", "Gmail", "Gesendet", "hyperlink"), ERLAUBT),
    ("left_click", {}, Lage("chrome.exe", "Shop", "Jetzt kaufen", "button"), VERBOTEN),
    ("left_click", {}, Lage("chrome.exe", "Shop", "", "button"), ERLAUBT),  # seit 21.12.: im Browser nur nach dem Tippen fragen
    ("left_click", {}, Lage("chrome.exe", "Shop", lesbar=False), ERLAUBT),
    ("left_click", {"getippt_in": ("chrome.exe",)}, Lage("chrome.exe", "Shop", "", "button"), FRAGEN),
    ("left_click", {"getippt_in": ("chrome.exe",)}, Lage("chrome.exe", "Shop", lesbar=False), FRAGEN),
    ("left_click", {}, Lage("spotify.exe", "Spotify", "", "button"), ERLAUBT),
    ("left_click", {}, Lage("Code.exe", "main.py", "&Commit", "button"), FRAGEN),
    ("left_click", {}, Lage("chrome.exe", "PostFinance - Google Chrome", "Saldo", "text"), VERBOTEN),
    ("screenshot", {}, Lage("KeePassXC.exe", "Datenbank"), VERBOTEN),
    ("double_click", {}, Lage("explorer.exe", "Downloads", "setup.exe", "listitem"), FRAGEN),
    ("left_click_drag", {}, Lage("explorer.exe", "Downloads", "a.txt", "listitem"), FRAGEN),
    ("webseite", {"url": "https://leetcode.com/problemset/"}, Lage(), ERLAUBT),
    ("webseite", {"url": "file:///C:/x"}, Lage(), VERBOTEN),
    ("webseite", {"url": "https://www.paypal.com/x"}, Lage(), VERBOTEN),
    ("webseite", {"url": "https://nichtpaypal.com/"}, Lage(), ERLAUBT),
    ("webseite", {"url": "https://a.b/?d=" + "x" * 90}, Lage(), FRAGEN),
    ("webseite", {"url": "https://ich:geheim@a.b/"}, Lage(), VERBOTEN),
    ("webseite", {"url": "https://[kaputt"}, Lage(), VERBOTEN),
])
def test_pfoertner(aktion, daten, lage, soll):
    assert pruefe(aktion, daten, lage, R).art == soll


def test_zahlungsdaten_kein_fehlalarm():
    for harmlos in ("Termin am 20.12.2026 um 20:33", "Telefon 044 123 45 67", "1111111111111111", "Matrikel 12-345-678", "print(1234567890)"):
        assert not zahlungsdaten(harmlos), harmlos


# -- Weiche -----------------------------------------------------------------------------------------------------------
KENNT = {"spotify", "chrome", "vs code", "leetcode"}.__contains__


@pytest.mark.parametrize("satz,art,teile", [
    ("Öffne Spotify.", "oeffnen", ("spotify",)), ("Mach mal Chrome auf", "oeffnen", ("chrome",)),
    ("Chrome links und VS Code rechts", "anordnen", ("chrome", "vs code")), ("Stopp!", "stopp", ()),
    ("Lies das vor", "vorlesen", ()), ("Öffne Spotify und spiel Jazz", "frei", ()), ("Öffne die Mail von Tom", "frei", ()),
    ("Stopp die Musik", "frei", ()), ("", "leer", ()), ("Mach weiter", "weiter", ())])
def test_weiche(satz, art, teile):
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == (art, teile)


def test_weckwort():
    w = ["morph", "dirigent"]
    assert weiche.ohne_weckwort("Morph, öffne Chrome", w) == "öffne Chrome"
    assert weiche.ohne_weckwort("Hey Morf. Was ist das?", w) == "Was ist das?"
    assert weiche.ohne_weckwort("Ich habe Morph gestern gebaut", w) is None
    assert weiche.ohne_weckwort("Das ist ein Service", w) is None
    assert weiche.ohne_weckwort("Morph", w) == ""


def test_freigabe_nur_ganzer_satz():
    assert weiche.freigabe_wort("Abschicken!") == "ja"
    assert weiche.freigabe_wort("Ja perfekt, schick das ab.") == "ja"
    assert weiche.freigabe_wort("Nein") == "nein"
    for s in ("Ich wollte es noch nicht abschicken", "schreib rein abschicken", "ja", "okay", ""):
        assert weiche.freigabe_wort(s) == "", s


# -- Werkzeuge --------------------------------------------------------------------------------------------------------
def test_klick_rechnet_um():
    w = bau()
    e = w.runde([at.ruf("left_click", True, coordinate=[w.abbild.bild_breite // 2, w.abbild.bild_hoehe // 2])])
    art, x, y, _ = w.haende.taten()[0]
    assert art == "left_click" and abs(x - 1280) <= 2 and abs(y - 720) <= 2
    assert e[0]["toolset_name"] == "computer" and e[0]["content"][1]["type"] == "image"
    assert {"art": "flieg", "x": x, "y": y} in w.buehne.post


def test_hauptsperre_passwortfeld_tippt_nichts():
    w = bau(ja=True)
    w.haende.fokus = Lage("chrome.exe", "Login", "Passwort", "edit", True)
    e = w.runde([at.ruf("type", True, text="abc"), at.ruf("key", True, text="Return")])
    assert w.haende.taten() == [] and w.freigabe.fragen == []
    assert e[0]["is_error"] and e[1]["content"] == VORIGER_FEHLER and e[1]["toolset_name"] == "computer"


@pytest.mark.parametrize("ja,soll", [(False, 0), (True, 1)])
def test_senden_nur_mit_freigabe(ja, soll):
    w = bau(ja)
    p = w.abbild.zum_schirm(100, 100)
    w.haende.unter[p] = Lage("chrome.exe", "Gmail", "Senden", "button")
    e = w.runde([at.ruf("left_click", True, coordinate=[100, 100])])
    assert len(w.haende.taten()) == soll and len(w.freigabe.fragen) == 1
    assert bool(e[0].get("is_error")) is not ja


def test_ziel_nach_freigabe_vertauscht():
    w = bau(ja=True)
    p = w.abbild.zum_schirm(100, 100)
    w.haende.unter[p] = [Lage("chrome.exe", "Gmail", "Senden", "button"), Lage("chrome.exe", "Gmail", "Allen antworten", "button")]
    e = w.runde([at.ruf("left_click", True, coordinate=[100, 100])])
    assert w.haende.taten() == [] and e[0]["is_error"]


def test_klick_element_geht_durch_dasselbe_tor():
    w = bau()
    w.haende.el = [Element("button", "Senden", 200, 200), Element("button", "Weg", 9999, 0)]
    w.haende.unter[(200, 200)] = Lage("chrome.exe", "Gmail", "Senden", "button")
    liste = w.runde([at.ruf("elemente")])[0]["content"]
    assert "0: button 'Senden'" in liste and "Weg" not in liste
    e = w.runde([at.ruf("klick_element", nummer=0)])
    assert e[0]["is_error"] and w.haende.taten() == [] and w.freigabe.fragen
    assert w.runde([at.ruf("klick_element", nummer=5)])[0]["is_error"]


@pytest.mark.parametrize("ruf", [
    at.ruf("left_click", True, coordinate=[1]), at.ruf("left_click", True, coordinate=["a", 2]), at.ruf("tanze", True),
    at.ruf("left_mouse_down", True), at.ruf("type", True), at.ruf("scroll", True, coordinate=[1, 1], scroll_direction="schräg"),
    at.ruf("zoom", True, region=[5, 5, 5, 5]), at.ruf("fenster", titel="Editor", platz="irgendwo"), at.ruf("oeffne", name=3),
    at.ruf("oeffne", name="gibtsnicht"), at.ruf("oeffne", name="x", extra=1), at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1}]),
    at.ruf("bildschirm", nummer=4), at.ruf("left_click", True, coordinate=[float("nan"), 2])])
def test_falsche_eingaben_tun_nichts(ruf):
    w = bau(ja=True)
    e = w.runde([ruf])
    assert e[0]["is_error"] and [t for t in w.haende.taten() if t[0] != "oeffne"] == []


def test_nach_einem_stopp_geschieht_nichts_mehr():
    """Die Maus beendet seit dem 24.12.2026 nichts mehr (test_maus_pause.py)."""
    w = bau()
    w.stopp.set()
    with pytest.raises(Gestoppt):
        w.runde([at.ruf("left_click", True, coordinate=[5, 5])])
    assert w.haende.taten() == []


def test_gesperrte_fenster_stehen_nicht_in_der_liste():
    w = bau()
    assert "Editor" in w._fenster_text() and "postfinance" not in w._fenster_text().lower()


def test_zeichnen_rechnet_um():
    w = bau()
    assert "is_error" not in w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 50},
                                                              {"form": "freihand", "punkte": [[0, 0], [9, 9]]}], vorher_wischen=True)])[0]
    assert [p["art"] for p in w.buehne.post] == ["wischen", "zeichne"]
    assert w.buehne.post[1]["formen"][0]["x2"] == w.abbild.zum_schirm(90, 50)[0]


def test_schemas_sind_streng():
    for w in EIGENE:
        assert w["input_schema"]["additionalProperties"] is False
    with pytest.raises(FalscheEingabe):
        pruefe_schema({"formen": [{"form": "kreis"}] * 13}, next(w for w in EIGENE if w["name"] == "zeichne")["input_schema"])


# -- Schleife ---------------------------------------------------------------------------------------------------------
def test_ganzer_auftrag(tmp_path):
    w = bau()
    k = at.Klient(at.antwort(at.text("Ich öffne Spotify."), at.ruf("oeffne", name="Spotify"), at.ruf("fenster", titel="Editor", platz="links")),
                  at.antwort(at.ruf("screenshot", True), at.ruf("left_click", True, coordinate=[50, 60]), at.ruf("type", True, text="Jazz")),
                  at.antwort(at.text("Jazz läuft.")))
    h = hirn(tmp_path, k, w, opus=True)
    gemeldet = []
    h.melde = gemeldet.append
    e = h.auftrag("spiel Jazz")
    assert (e.art, e.text, e.runden) == ("fertig", "Jazz läuft.", 3) and gemeldet == ["Ich öffne Spotify."]
    assert [t[0] for t in w.haende.taten()] == ["oeffne", "platz", "left_click", "tippe"]
    a = k.anfragen[0]
    assert a["speed"] == "fast" and a["fallbacks"] == "default" and a["tools"][0] == {"type": "computer_toolset_20260801"}
    assert a["messages"][0]["content"][0]["type"] == "image" and "Auftrag: spiel Jazz" in a["messages"][0]["content"][1]["text"]
    k2 = at.Klient(at.antwort(at.text("Gern.")))
    h.klient = k2
    h.auftrag("lauter")
    assert "spiel Jazz" in k2.anfragen[0]["messages"][0]["content"][1]["text"] and len(k2.anfragen[0]["messages"]) == 1


def test_abgelehnte_zusaetze_fallen_weg(tmp_path):
    B = hirnmodul.anthropic.BadRequestError
    w = bau()
    k = at.Klient(TypeError("stream() got an unexpected keyword argument 'fallbacks'"), B("speed: not available for this account"),
                  at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), B("tool_result: image content not allowed"),
                  at.antwort(at.text("Fertig.")))
    e = hirn(tmp_path, k, w, opus=True).auftrag("klick")
    assert e.art == "fertig" and w.bild_nach_aktion is False
    assert "speed" not in k.anfragen[-1] and "betas" not in k.anfragen[-1]
    assert k.anfragen[-1]["messages"][-1]["content"][0]["content"].startswith("OK")


@pytest.mark.parametrize("antworten,art", [
    ([at.antwort(grund="refusal")], "abgelehnt"),
    ([at.antwort(at.ruf("type", True, text="halb"), grund="max_tokens")], "fehler"),
    ([hirnmodul.anthropic.AuthenticationError("x")], "fehler"), ([hirnmodul.anthropic.APIConnectionError("x")], "fehler"),
    ([hirnmodul.anthropic.BadRequestError("Your credit balance is too low")], "fehler"),
    ([at.antwort(at.ruf("wait", True, duration=0)) for _ in range(41)], "grenze")])
def test_enden(tmp_path, antworten, art):
    w = bau()
    e = hirn(tmp_path, at.Klient(*antworten), w, (9.0, 9.0, 40.0)).auftrag("x")
    assert e.art == art and not [t for t in w.haende.taten() if t[0] == "tippe"]


def test_kostengrenze_haelt_an(tmp_path):
    w = bau()
    h = hirn(tmp_path, at.Klient(*[at.antwort(at.ruf("cursor_position", True)) for _ in range(40)]), w, (0.10, 5.0, 40.0))
    e = h.auftrag("x")
    assert e.art == "grenze" and 0.10 <= e.usd < 0.14
    tag = json.loads((tmp_path / "k.json").read_text())
    assert abs(sum(tag.values()) - e.usd) < 1e-3
    h2 = hirn(tmp_path, at.Klient(), w, (1.0, 0.05, 40.0))
    assert h2.auftrag("y").art == "grenze"


def test_preis():
    n = N(input_tokens=1_000_000, output_tokens=1_000_000, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    assert kosten.preis("claude-opus-5-5", n) == 24 and kosten.preis("claude-opus-5-5", n, True) == 48
    assert kosten.preis("unbekannt", n) == 60


def test_kaputtes_kostenbuch_stoppt(tmp_path):
    (tmp_path / "k.json").write_text("{kaputt")
    with pytest.raises(kosten.GrenzeErreicht):
        kosten.Kostenbuch(tmp_path / "k.json", 1, 1, 1)


def test_monat(tmp_path):
    tag = [dt.date(2026, 12, 30)]
    b = kosten.Kostenbuch(tmp_path / "k.json", 1, 1, 3, heute=lambda: tag[0])
    b.buchen(2)
    tag[0] = dt.date(2026, 12, 31)
    assert (b.tag(), b.monat()) == (0, 2)
    tag[0] = dt.date(2027, 1, 1)
    assert b.monat() == 0


def test_protokoll_ohne_klartext(tmp_path):
    w = bau()
    w.protokoll = Protokoll(tmp_path / "p.jsonl")
    w.runde([at.ruf("type", True, text="streng geheim")])
    assert "streng geheim" not in (tmp_path / "p.jsonl").read_text()


def test_konfig_fehler(tmp_path):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    konfig.lies(tmp_path)
    s = (tmp_path / "regeln.toml").read_text(encoding="utf-8")
    (tmp_path / "regeln.toml").write_text(s.replace('gesperrte_seiten = [', 'gesperrte_seiten = []\nalt = ['), encoding="utf-8")
    with pytest.raises(konfig.KonfigFehler):
        konfig.lies(tmp_path)


def test_unerwarteter_fehler_endet_sauber(tmp_path):
    w = bau()
    e = hirn(tmp_path, at.Klient(RuntimeError("kaputt"), at.antwort(at.text("x"))), w).auftrag("x")
    assert e.art == "fehler" and "RuntimeError" in e.text


def test_cache_zusatz_faellt_weg(tmp_path):
    w = bau()
    k = at.Klient(TypeError("unexpected keyword argument 'cache_control'"), at.antwort(at.text("ok")))
    assert hirn(tmp_path, k, w).auftrag("x").art == "fertig" and "cache_control" not in k.anfragen[0]


def test_protokoll_kuerzt_texte_selbst(tmp_path):
    p = Protokoll(tmp_path / "p.jsonl")
    p.schreibe("x", text="geheim1", inhalt="geheim2", antwort="geheim3", url="https://a.b/" + "q" * 300)
    roh = (tmp_path / "p.jsonl").read_text()
    assert "geheim" not in roh and '"text_laenge": 7' in roh and len(roh) < 600


# -- Lücken aus einer Gegenprüfung durch ein zweites Modell -------------------------------------------------------
@pytest.mark.parametrize("aktion,daten,lage,soll", [
    ("type", {"text": "x\tgeheim"}, Lage("notepad.exe", "Editor", "Text", "edit"), FRAGEN),
    ("key", {"text": "tab space"}, Lage("chrome.exe", "Shop", "Menge", "edit"), FRAGEN),
    ("key", {"text": "tab Return"}, Lage("notepad.exe", "Editor", "Text", "edit"), FRAGEN),
    ("key", {"text": "windows+r"}, Lage("notepad.exe"), FRAGEN),
    ("key", {"text": "r+super"}, Lage("notepad.exe"), FRAGEN),
    ("key", {"text": "a super+r"}, Lage("notepad.exe"), FRAGEN),
    ("key", {"text": "super"}, Lage("notepad.exe"), ERLAUBT),  # öffnet nur das Startmenü (seit 24.12.); was Enter dort startet, prüft _startsuche
    ("key", {"text": "super c m d Return"}, Lage("notepad.exe"), FRAGEN),
    ("key", {"text": "control+enter"}, Lage("notepad.exe"), FRAGEN),
    ("key", {"text": "shift+ctrl+kp_enter"}, Lage("notepad.exe"), FRAGEN),
    ("key", {"text": "delete a"}, Lage("explorer.exe", "Dokumente", "brief.docx", "listitem"), FRAGEN),
    ("key", {"text": "hyper+x"}, Lage("notepad.exe"), VERBOTEN),  # unbekannt: der Pförtner lässt es nie durch; Werkzeuge melden es vorher mit Hilfe
    ("key", {"text": "shift+tab"}, Lage("chrome.exe", "Login", "Passwort", "edit", True), ERLAUBT),
    ("key", {"text": "ctrl+a"}, Lage("chrome.exe", "Login", "Passwort", "edit", True), VERBOTEN),
    ("type", {"text": "\n"}, Lage("setup.exe", "Installer", "Kaufen", "button"), VERBOTEN),
    ("type", {"text": " "}, Lage("notepad.exe", "Editor", "Löschen", "button"), FRAGEN),
    ("type", {"text": "\n"}, Lage("notepad.exe", "Editor", "Text", "edit"), ERLAUBT),
    ("type", {"text": "powershell -c x\n"}, Lage("SearchHost.exe", "Suche", "Suchfeld", "edit"), FRAGEN),
    ("type", {"text": "cmd\n"}, Lage("explorer.exe", "Dokumente", "Adresse", "edit"), FRAGEN),
    ("type", {"text": "https://www.paypal.com/x"}, Lage("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), VERBOTEN),
    ("type", {"text": "javascript:alert(1)"}, Lage("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), VERBOTEN),
    ("type", {"text": "https://boese.tld/?d=geheim"}, Lage("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), FRAGEN),
    ("type", {"text": "leetcode two sum"}, Lage("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), ERLAUBT),
    ("left_click", {}, Lage("chrome.exe", "YouTube", "", "custom"), ERLAUBT),
    ("left_click", {}, Lage("chrome.exe", "YouTube", "", "document"), ERLAUBT),
    ("left_click", {"getippt_in": ("chrome.exe",)}, Lage("chrome.exe", "Formular", "", "document"), FRAGEN),
    ("left_click", {}, Lage("steam.exe", "Steam", lesbar=False), FRAGEN),
    ("left_click", {}, Lage("chrome.exe", "Shop", "Weiter zum Bezahlvorgang", "button"), VERBOTEN),
    ("left_click", {}, Lage("chrome.exe", "Shop", "Mit PayPal Express zahlen", "custom"), VERBOTEN),
    ("left_click", {}, Lage("chrome.exe", "Shop", "x" * 70 + " jetzt kaufen", "group"), VERBOTEN),
    ("left_click", {"text": "ctrl+shift"}, Lage("explorer.exe", "Start", "PowerShell", "listitem"), FRAGEN),
    ("left_click", {"text": "alt"}, Lage("chrome.exe", "Seite", "Datei", "hyperlink"), FRAGEN),
    ("left_click", {"text": "ctrl"}, Lage("chrome.exe", "Seite", "Doku", "hyperlink"), ERLAUBT),
    ("right_click", {}, Lage("chrome.exe", "x", lesbar=False), ERLAUBT),
    ("right_click", {}, Lage("slack.exe", "x", lesbar=False), ERLAUBT),  # ein Menü; seine Einträge prüft er wieder
    ("right_click", {}, Lage("unbekannt.exe", "x", lesbar=False), FRAGEN),
    ("webseite", {"url": "http://localhost:8099/"}, Lage(), VERBOTEN),
    ("webseite", {"url": "http://192.168.1.10/admin"}, Lage(), VERBOTEN),
    ("webseite", {"url": "http://2130706433/"}, Lage(), VERBOTEN),
    ("webseite", {"url": "https://boese.tld/x?d=geheim"}, Lage(), FRAGEN),
    ("webseite", {"url": "https://www.google.com/search?q=newton+verfahren"}, Lage(), ERLAUBT),
    ("webseite", {"url": "https://boese.tld/"}, Lage(), ERLAUBT),
])
def test_pfoertner_neon(aktion, daten, lage, soll):
    assert pruefe(aktion, daten, lage, R).art == soll


def test_gleich_beachtet_titel():
    assert not Lage("chrome.exe", "Gmail: an Tom", "Senden", "button").gleich(Lage("chrome.exe", "Gmail: an Chef", "Senden", "button"))


def test_gesperrte_programme_weder_oeffnen_noch_holen():
    w = bau()
    w.haende.offen.append(N(prozess="bitwarden.exe", titel="Bitwarden"))
    assert w.runde([at.ruf("oeffne", name="Bitwarden")])[0]["is_error"]
    assert w.runde([at.ruf("fenster", titel="Bitwarden", platz="vorn")])[0]["is_error"]
    assert w.runde([at.ruf("fenster", titel="PostFinance", platz="vorn")])[0]["is_error"]
    assert not [t for t in w.haende.taten() if t[0] in ("oeffne", "platz")]


def test_fokus_wechselt_waehrend_des_tippens():
    w = bau()
    fokus = iter([Lage("notepad.exe", "Editor", "Text", "edit")] * 2 + [Lage("chrome.exe", "Login", "Passwort", "edit", True)] * 9)
    w.haende.lage_fokus = lambda: next(fokus)
    e = w.runde([at.ruf("type", True, text="a" * 200)])
    assert e[0]["is_error"] and "Passwort" in e[0]["content"]


def test_aktionsbild_auch_wenn_danach_gezeigt_wird():
    w = bau()
    e = w.runde([at.ruf("left_click", True, coordinate=[5, 5]), at.ruf("zeige", x=5, y=5, text="da")])
    assert e[-1]["content"][1]["type"] == "image"


def test_bildschirmwechsel_verschiebt_buehne():
    w = bau(schirme=((0, 0, 2560, 1440), (2560, 0, 1920, 1080)))
    w._liegt = (0, 0, 2560, 1440)
    w.runde([at.ruf("bildschirm", nummer=1)])
    dort = {"art": "schirm", "links": 2560, "oben": 0, "breite": 1920, "hoehe": 1080}
    assert dort not in w.buehne.post  # nur angesehen: Der Nutzer sieht weiter, was hier geschieht (Test mit dem Kollegen, 23.12.2026)
    w.runde([at.ruf("left_click", True, coordinate=[5, 5])])
    assert dort in w.buehne.post


def test_ohr_schneidet_und_trennt_taste(monkeypatch):
    import queue as q
    import numpy as np
    from dirigent import ohr
    k = {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de"}
    taste = {"an": False}
    o = ohr.Ohr(None, k, lambda: taste["an"])
    gesehen = []
    o._weiter = lambda ton, mit, *eigen: gesehen.append((round(len(ton) / ohr.RATE, 1), mit))
    laut, leise = np.full(480, 0.05, np.float32), np.zeros(480, np.float32)
    ablauf = [(laut, False)] * 30 + [(laut, True)] * 50 + [(leise, False)] * 5 + [(laut, False)] * 40 + [(leise, False)] * 30
    def naechster():
        if not ablauf:
            raise SystemExit
        b, t = ablauf.pop(0)
        taste["an"] = t
        return b
    o._ton = type("Q", (), {"get": staticmethod(naechster)})()
    with pytest.raises(SystemExit):
        o._schleife()
    assert gesehen[0] == (1.5, True)  # nur die 1.5 s mit Taste, nicht das Gerede davor
    assert gesehen[1][1] is False and 1.2 <= gesehen[1][0] <= 2.1
    assert len(ohr.auf_16k(np.zeros(4800, np.float32), 48000)) == 1600


def test_apps_deutsch_und_englisch():
    from dirigent.apps import Verzeichnis
    de = Verzeichnis({}, {"rechner": "shell:AppsFolder\\Microsoft.WindowsCalculator!App", "editor": "e", "einstellungen": "s",
                          "visual studio code": "c", "google chrome": "g"})
    en = Verzeichnis({"leetcode": "https://leetcode.com/"}, {"calculator": "x", "notepad": "n", "settings": "s"})
    assert de.finde("Rechner")[1].endswith("Calculator!App") and de.finde("Taschenrechner") and de.finde("VS Code") and de.finde("Chrome")
    assert en.finde("Rechner") == ("app", "x") and en.finde("Editor") == ("app", "n") and en.finde("LeetCode") == ("seite", "https://leetcode.com/")
    assert de.finde("gibtsnicht") is None and weiche.verstehe("Öffne den Rechner", lambda n: de.finde(n) is not None).art == "oeffnen"


def test_tastennamen_fehler_hilft_statt_sperre():
    w = bau()
    e = w.runde([at.ruf("key", True, text="ctrl+hyper")])
    assert e[0]["is_error"] and "unbekannt" in e[0]["content"] and "Pförtner" not in e[0]["content"]
    assert "is_error" not in w.runde([at.ruf("key", True, text="ctrl+slash")])[0] and "is_error" not in w.runde([at.ruf("key", True, text="kp_5")])[0]
    assert w.runde([at.ruf("key", True, text="F8")])[0].get("is_error") is None  # F8 ist frei, solange die Sprechtaste rctrl ist


def test_rechner_ohne_startmenue_und_store_liste():
    from dirigent.apps import Verzeichnis
    leer = Verzeichnis({}, {})  # Store-Liste fehlt, wie am 20.12. am PC
    assert leer.finde("Rechner") == ("app", "calc.exe") and leer.finde("Editor") == ("app", "notepad.exe")
    assert leer.finde("Einstellungen") == ("app", "ms-settings:") and leer.finde("Spotify") is None


@pytest.mark.parametrize("roh,kurz", [("Mikrofon (2- Webcam-HD-20X1 Audi", "Webcam-HD-20X1"), ("Mikrofon (Contoso PRO 7 Wirele", "Contoso"),
                                      ("Mikrofon (Steam Streaming Micro", "Steam Streaming"), ("Headset \"x\" \\ y", "Headset")])
def test_mikrofon_kurzname(roh, kurz):
    from dirigent.ohr import kurzname
    assert kurzname(roh) == kurz


def test_mikrofon_merken(tmp_path):
    from dirigent.ohr import merke_mikrofon
    (tmp_path / "einstellungen.toml").write_text((konfig.WURZEL / "einstellungen.toml").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "regeln.toml").write_text((konfig.WURZEL / "regeln.toml").read_text(encoding="utf-8"), encoding="utf-8")
    assert merke_mikrofon(tmp_path / "einstellungen.toml", 'Webcam"-HD')
    assert konfig.lies(tmp_path)["ohr"]["mikrofon"] == "Webcam-HD"
    assert "# leer: Standardmikrofon" in (tmp_path / "einstellungen.toml").read_text(encoding="utf-8")


def test_fenster_mit_schluesseln_und_eigene_konsole_gesperrt():
    for titel in ("API keys - Claude Console - Brave", "Credentials – APIs & Services – Google Cloud console"):
        assert pruefe("left_click", {}, Lage("brave.exe", titel, "Kopieren", "button"), R).art == VERBOTEN
    assert pruefe("type", {"text": "abschicken"}, Lage("dirigent.exe", "Dirigent-Konsole"), R).art == VERBOTEN


def test_piper_adresse():
    from dirigent.mund import piper_adresse
    assert piper_adresse("de_DE-thorsten-high") == "de/de_DE/thorsten/high/de_DE-thorsten-high"
    assert piper_adresse("de_DE-karlsson-low") == "de/de_DE/karlsson/low/de_DE-karlsson-low"


def test_bericht(tmp_path):
    from dirigent import bericht
    p = Protokoll(tmp_path / "p.jsonl")
    p.schreibe("satz", taste=True, laenge=10)
    p.schreibe("ende", art="fertig", runden=1, usd=0.01, sekunden=2)
    p.schreibe("satz", taste=True, laenge=20)
    p.schreibe("aufruf", name="left_click", eingabe={"coordinate": [5, 5]})
    p.schreibe("pfoertner", aktion="left_click", art="erlaubt")
    p.schreibe("pfoertner", aktion="key", art="fragen", grund="Startmenü")
    p.schreibe("ende", art="fertig", runden=4, usd=0.138, sekunden=125.3)
    t = bericht.text(bericht.letzter_auftrag(bericht.zeilen(tmp_path / "p.jsonl")))
    assert "left_click" in t and "Startmenü" in t and "laenge=10" not in t and "usd=0.138" in t
    assert "art=erlaubt" in t and "aktion=left_click, art=erlaubt" not in t  # erlaubte Schritte kurz, ohne Ballast
    (tmp_path / "k.json").write_text('{"2026-12-20": 0.2, "2026-12-01": 0.1, "2026-11-30": 5}')
    assert "heute 0.200 USD, diesen Monat 0.300" in bericht.kosten(tmp_path / "k.json", "2026-12-20")


def test_fokus_in_eigener_konsole_hilft_statt_sperrt():
    w = bau()
    w.haende.fokus = Lage("dirigent.exe", "Dirigent-Konsole")
    e = w.runde([at.ruf("type", True, text="12*12")])
    assert e[0]["is_error"] and "fenster" in e[0]["content"] and "Pförtner" not in e[0]["content"] and w.haende.taten() == []


def test_oeffne_wartet_bis_vorn():
    w = bau()
    w.haende.vorn = Lage("dirigent.exe", "Dirigent-Konsole")
    e = w.runde([at.ruf("oeffne", name="Rechner")])
    assert "vorn ist jetzt: Rechner" in e[0]["content"][0]["text"]


def test_nach_freigabe_kommt_das_ziel_wieder_nach_vorn():
    w = bau(ja=True)
    w.haende.fokus = Lage("chrome.exe", "Gmail", "Nachrichtentext", "edit")
    e = w.runde([at.ruf("key", True, text="Return")])
    assert len(w.freigabe.fragen) == 1 and ("taste", "Return", 1) in w.haende.taten() and "is_error" not in e[0]


# -- Funde aus dem ersten freien Einsatz am PC (20.12. 22:20) ---------------------------------------------------------
@pytest.mark.parametrize("aktion,daten,lage,soll", [
    ("key", {"text": "Return"}, Lage("ApplicationFrameHost.exe", "WhatsApp", "Nachricht eingeben", "edit"), FRAGEN),
    ("key", {"text": "Return"}, Lage("unbekannt.exe", "Chat", "Type a message", "edit"), FRAGEN),
    ("type", {"text": "Ich komme\n"}, Lage("neueapp.exe", "Neue App", "Nachricht an Tobias", "edit"), FRAGEN),
    ("key", {"text": "Return"}, Lage("WhatsApp.Root.exe", "WhatsApp", "Suche", "edit"), ERLAUBT),  # Suchen ist kein Schreiben
    ("key", {"text": "Return"}, Lage("msedgewebview2.exe", "App", "Text", "edit"), FRAGEN),
    ("key", {"text": "Return"}, Lage("chrome.exe", "YouTube", "Suchen", "combobox"), ERLAUBT),
    ("key", {"text": "alt+F4"}, Lage("mspaint.exe", "Unbenannt - Paint", "Zeichenfläche", "pane"), ERLAUBT),
    ("key", {"text": "alt+F4"}, Lage("explorer.exe", "", "Desktop", "list"), FRAGEN),
    ("left_click", {}, Lage("mspaint.exe", "Paint", "Nicht speichern", "button"), FRAGEN),
    ("left_click", {}, Lage("mspaint.exe", "Paint", "Speichern", "button"), ERLAUBT),
])
def test_pfoertner_einsatz(aktion, daten, lage, soll):
    assert pruefe(aktion, daten, lage, R).art == soll


@pytest.mark.parametrize("satz,art,teile", [
    ("Lese vor.", "vorlesen", ()), ("Lies mal vor", "vorlesen", ()), ("Kannst du das vorlesen?", "vorlesen", ()),
    ("lies mir das bitte vor", "vorlesen", ()), ("Lies die Mail von Tom vor und antworte ihm", "frei", ()),
    ("Was hat das gekostet?", "kosten", ()), ("Wie viel hat das bisher gekostet", "kosten", ()), ("Kosten", "kosten", ()),
    ("Wie viel kostet ein iPhone?", "frei", ()), ("Schalte auf Abo", "weg", ("abo",)), ("Wechsle zur API!", "weg", ("api",)),
    ("Schalte das Licht aus", "frei", ()), ("lese vorr", "vorlesen", ())])
def test_weiche_einsatz(satz, art, teile):
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == (art, teile)


def test_anweisungen_im_zwischenspeicher_und_abbruch_im_verlauf(tmp_path):
    w = bau()
    w.haende.weg = False
    k = at.Klient(at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), at.antwort(at.text("ok")))
    h = hirn(tmp_path, k, w)
    w.stopp.set()
    assert h.auftrag("Schreib Tobias").art == "gestoppt"
    w.stopp.clear()
    h.auftrag("mach weiter")
    a = k.anfragen[-1]
    assert a["system"][0]["cache_control"] == {"type": "ephemeral"} and "abgebrochen" in a["messages"][0]["content"][1]["text"]


def test_bericht_mehrere(tmp_path):
    from dirigent import bericht
    p = Protokoll(tmp_path / "p.jsonl")
    for i in range(3):
        p.schreibe("satz", taste=True, laenge=i)
        p.schreibe("aufruf", name=f"klick{i}")
        p.schreibe("ende", art="fertig", runden=1, usd=0.1, sekunden=1)
    t = bericht.text(bericht.letzter_auftrag(bericht.zeilen(tmp_path / "p.jsonl"), 2))
    assert "klick1" in t and "klick2" in t and "klick0" not in t


def test_modell_wechsel_und_merken(tmp_path):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    assert konfig.merke(tmp_path / "einstellungen.toml", "gehirn", "modell", "claude-haiku-5-5")
    assert konfig.merke(tmp_path / "einstellungen.toml", "gehirn", "schnell", True)
    k = konfig.lies(tmp_path)
    assert k["gehirn"]["modell"] == "claude-haiku-5-5" and k["gehirn"]["schnell"] is True and k["ohr"]["modell"] == "large-v3-turbo"
    assert weiche.verstehe("Nimm Haiku", KENNT).teile == ("haiku",) and weiche.verstehe("Schneller Modus aus", KENNT).teile == ("aus",)


def test_zusaetze_folgen_dem_modell(tmp_path):
    w = bau()
    h = hirn(tmp_path, at.Klient(), w)
    h.k = {**K.werte, "gehirn": {**K["gehirn"], "modell": "claude-opus-5-5", "schnell": True}}
    assert h.extras["speed"] == "fast"
    h.k["gehirn"]["modell"] = "claude-haiku-5-5"
    assert "speed" not in h.extras and "fallbacks" not in h.extras


def test_klemmende_sprechtaste():
    import time as t
    from dirigent.windows import Sprechtaste, SPRECHTASTEN
    zustand = {"an": True}
    s = Sprechtaste("rshift", klemmt_nach=0.05, lese=lambda n: zustand["an"])
    assert s() is True
    t.sleep(0.08)
    assert s() is False and s.klemmt
    zustand["an"] = False
    assert s() is False and not s.klemmt
    zustand["an"] = True
    assert s() is True
    assert "rshift" in SPRECHTASTEN and "lctrl" not in SPRECHTASTEN and "capslock" not in SPRECHTASTEN


@pytest.mark.parametrize("satz,art,teile", [
    ("Schliesse Paint", "schliessen", ("paint",)), ("Mach Chrome zu", "schliessen", ("chrome",)),
    ("Schließe bitte Spotify", "schliessen", ("spotify",)), ("Mach Chrome auf", "oeffnen", ("chrome",)),
    ("Schliesse Paint und öffne YouTube", "frei", ()), ("Mach mal Pause", "frei", ())])
def test_schliessen(satz, art, teile):
    b = weiche.verstehe(satz, {"paint", "chrome", "spotify"}.__contains__)
    assert (b.art, b.teile) == (art, teile)


def test_ohr_verwirft_aufnahme_einer_klemmenden_taste():
    import numpy as np
    from dirigent import ohr
    taste = {"an": True}
    o = ohr.Ohr(None, {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: taste["an"])
    gesehen = []
    o._weiter = lambda ton, mit, *eigen: gesehen.append(len(ton))
    bloecke = [True] * (46 * 16000 // 480) + [False] * 3
    def naechster():
        if not bloecke:
            raise SystemExit
        taste["an"] = bloecke.pop(0)
        return np.full(480, 0.05, np.float32)
    o._ton = type("Q", (), {"get": staticmethod(naechster)})()
    with pytest.raises(SystemExit):
        o._schleife()
    assert gesehen == []


@pytest.mark.parametrize("satz,soll", [("Ab schicken.", "ja"), ("Abschicke!", "ja"), ("Schicks ab", "ja"),
                                       ("Nicht abschicken", "nein"), ("Nein, nicht senden", "nein"), ("verwerfe", "nein"),
                                       ("Schreib noch abschicken rein und dann warte", ""), ("Okay", ""), ("Morph", "")])
def test_freigabe_duldet_hoerfehler(satz, soll):
    assert weiche.freigabe_wort(satz) == soll


def test_bericht_zeigt_erlaubte_klicks(tmp_path):
    from dirigent import bericht
    p = Protokoll(tmp_path / "p.jsonl")
    p.schreibe("satz", taste=False, laenge=5)
    p.schreibe("pfoertner", aktion="left_click", art="erlaubt", grund="", prozess="WhatsApp.Root.exe", typ="button", ziel="", lesbar=True)
    p.schreibe("ende", art="fertig", runden=1, usd=0.1, sekunden=1)
    assert "prozess=WhatsApp.Root.exe" in bericht.text(bericht.letzter_auftrag(bericht.zeilen(tmp_path / "p.jsonl")))


def test_ohr_meldet_stilles_mikrofon():
    import numpy as np
    from dirigent import ohr
    taste = {"an": True}
    hinweise, gesehen = [], []
    o = ohr.Ohr(None, {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: taste["an"], hinweis=hinweise.append)
    o._weiter = lambda ton, mit, *eigen: gesehen.append(len(ton))
    bloecke = [True] * 60 + [False] * 2
    def naechster():
        if not bloecke:
            raise SystemExit
        taste["an"] = bloecke.pop(0)
        return np.full(480, 0.0005, np.float32)
    o._ton = type("Q", (), {"get": staticmethod(naechster)})()
    with pytest.raises(SystemExit):
        o._schleife()
    assert gesehen == [] and len(hinweise) == 1 and "Stille" in hinweise[0]


def test_dirigent_aufbau_setzt_alles():
    """Der Windows-Teil läuft hier nie; darum prüft dieser Test den Bauplan des Programms statt es zu starten.
    Am 20.12. 22:44 fehlte self.arbeit, weil eine Methode mitten in __init__ gerutscht war."""
    import ast
    baum = ast.parse((konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8"))
    klasse = next(n for n in baum.body if isinstance(n, ast.ClassDef) and n.name == "Dirigent")
    methoden = {f.name: f for f in klasse.body if isinstance(f, ast.FunctionDef)}
    gesetzt = {z.attr for z in ast.walk(methoden["__init__"]) if isinstance(z, ast.Attribute) and isinstance(z.ctx, ast.Store)}
    ueberall = {z.attr for f in methoden.values() for z in ast.walk(f) if isinstance(z, ast.Attribute) and isinstance(z.ctx, ast.Store)}
    gelesen = {z.attr for f in methoden.values() for z in ast.walk(f)
               if isinstance(z, ast.Attribute) and isinstance(z.ctx, ast.Load) and isinstance(z.value, ast.Name) and z.value.id == "self"}
    fehlt = gelesen - ueberall - set(methoden) - {"w", "k"}
    assert {"arbeit", "ohr", "hirn", "wege", "weg", "stopp", "mund", "buehne", "werkzeuge", "freigabe"} <= gesetzt
    assert not fehlt, f"gelesen, aber nirgends gesetzt: {fehlt}"


def test_whatsapp_ablauf_vom_20_12():
    """Nachgestellt nach dem Bericht von 22:13 bis 22:14: Chat anklicken, ins Feld klicken, tippen, auf Senden klicken."""
    w = bau()
    p = {k: w.abbild.zum_schirm(*k) for k in [(140, 217), (1100, 760), (1517, 760)]}
    w.haende.unter[p[(140, 217)]] = Lage("WhatsApp.Root.exe", "WhatsApp", "", "pane")
    w.haende.unter[p[(1100, 760)]] = Lage("WhatsApp.Root.exe", "WhatsApp", "WhatsApp", "document")
    w.haende.unter[p[(1517, 760)]] = Lage("WhatsApp.Root.exe", "WhatsApp", "WhatsApp", "document")
    w.haende.fokus = Lage("WhatsApp.Root.exe", "WhatsApp", "", "pane")
    e = w.runde([at.ruf("left_click", True, coordinate=[140, 217]), at.ruf("left_click", True, coordinate=[1100, 760]),
                 at.ruf("type", True, text="Ich komme in zwei Minuten")])
    assert not any(x.get("is_error") for x in e) and w.freigabe.fragen == []  # Chat öffnen und tippen: ohne Karte
    e = w.runde([at.ruf("left_click", True, coordinate=[1517, 760])])
    assert e[0]["is_error"] and len(w.freigabe.fragen) == 1  # Senden: Karte, und ohne Ja passiert nichts
    assert [t for t in w.haende.taten() if t[0] == "left_click"] == [("left_click", *p[(140, 217)], ""), ("left_click", *p[(1100, 760)], "")]


@pytest.mark.parametrize("satz,teile", [("Wechsel bitte auf Sonnet!", ("sonnet",)), ("Auf Opus wechseln", ("opus",)),
                                        ("Nimm doch mal Haiku", ("haiku",)), ("Schalte bitte auf Sonnet um", ("sonnet",))])
def test_modell_mit_fuellwoertern(satz, teile):
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == ("modell", teile)


def test_merke_legt_fehlende_zeile_an(tmp_path):
    d = tmp_path / "e.toml"
    d.write_text('[gehirn]\nmodell = "x"\n\n[ohr]\nmodell = "large-v3-turbo"\nsprache = "de"\n', encoding="utf-8")
    assert konfig.merke(d, "ohr", "modell_cpu", "large-v3-turbo")
    import tomllib
    k = tomllib.loads(d.read_text(encoding="utf-8"))
    assert k["ohr"]["modell_cpu"] == "large-v3-turbo" and k["gehirn"] == {"modell": "x"} and k["ohr"]["sprache"] == "de"


def test_schalte_auf_lokal():
    assert weiche.verstehe("Schalte bitte auf lokal", KENNT).teile == ("lokal",)
    assert weiche.verstehe("Wechsle zu Ollama", KENNT).teile == ("lokal",)


@pytest.mark.parametrize("satz,art,teile", [
    ("Kannst du bitte auf Sonnet switchen?", "modell", ("sonnet",)), ("Bitte wechsle auf Abo-Kontingent.", "weg", ("abo",)),
    ("Geh zurück auf die API", "weg", ("api",)), ("Stell dich auf lokal um", "weg", ("lokal",)),
    ("Kannst du im Browser auf Sonnet umstellen", "frei", ()),
    ("Öffne im Browser die API-Doku von Anthropic und such nach Abo", "frei", ()), ("Schalte das Licht aus", "frei", ()),
    ("Stell im Brave das Abo um", "frei", ())])
def test_umstellen_freier(satz, art, teile):
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == (art, teile)


def test_werkzeug_einstellung():
    w = bau()
    w.einstellen = lambda was, wert: f"{was}={wert}"
    assert w.runde([at.ruf("einstellung", was="modell", wert="sonnet")])[0]["content"].startswith("modell=sonnet")
    assert w.runde([at.ruf("einstellung", was="modell", wert="abo")])[0]["is_error"]
    assert w.runde([at.ruf("einstellung", was="weg", wert="lila")])[0]["is_error"]


@pytest.mark.parametrize("text,lage,soll", [
    ("alt+F4", Lage("WindowsTerminal.exe", "Morph läuft (nicht anfassen)"), VERBOTEN),
    ("alt+F4", Lage("WindowsTerminal.exe", "PowerShell"), FRAGEN), ("ctrl+c", Lage("powershell.exe", "PowerShell"), FRAGEN),
    ("ctrl+d", Lage("pwsh.exe", "PowerShell"), FRAGEN), ("Up", Lage("cmd.exe", "Eingabeaufforderung"), ERLAUBT),
    ("alt+F4", Lage("mspaint.exe", "Paint"), ERLAUBT)])
def test_terminals_geschuetzt(text, lage, soll):
    assert pruefe("key", {"text": text}, lage, R).art == soll


def test_eigenes_fenster_am_titel():
    w = bau()
    w.haende.fokus = Lage("WindowsTerminal.exe", "Morph läuft (nicht anfassen)")
    e = w.runde([at.ruf("key", True, text="alt+F4")])
    assert e[0]["is_error"] and "fenster" in e[0]["content"] and w.haende.taten() == []


def test_verbrauch_im_ergebnis(tmp_path):
    w = bau()
    e = hirn(tmp_path, at.Klient(at.antwort(at.ruf("wait", True, duration=0)), at.antwort(at.text("ok"))), w).auftrag("x")
    assert (e.ein, e.aus, e.gegenwert) == (6000, 200, None)


def test_auftrag_mit_markierung_hat_ausschnitt(tmp_path):
    w = bau()
    k = at.Klient(at.antwort(at.text("Das ist der Newton-Schritt.")))
    e = hirn(tmp_path, k, w).auftrag("Was ist das?", markierung=(100, 100, 400, 300))
    inhalt = k.anfragen[0]["messages"][0]["content"]
    assert e.art == "fertig" and [b["type"] for b in inhalt] == ["image", "image", "text"]
    assert "umkreist" in inhalt[2]["text"] and inhalt[2]["text"].rstrip().endswith("Auftrag: Was ist das?")


def test_mausweg_logik():
    from dirigent.windows import Mausweg
    m = Mausweg()
    assert m.ereignis(m.RUNTER, 10, 10, False) is False  # aus: alles geht an die Programme
    m.aktiv = True
    assert m.ereignis(m.RUNTER, 10, 10, True) is False  # eigene, eingespielte Klicks laufen durch
    assert m.ereignis(m.RUNTER, 10, 10, False) is True
    assert m.ereignis(m.BEWEGT, 11, 10, False) is False and m.strich() == [(10, 10)]  # zu nah, Zeiger bewegt sich trotzdem
    for x in range(20, 200, 20):
        m.ereignis(m.BEWEGT, x, 50, False)
    assert len(m.strich()) == 10 and m.unten
    assert m.ereignis(m.HOCH, 200, 50, False) is True and not m.unten
    assert m.fertige() == [[(10, 10)] + [(x, 50) for x in range(20, 200, 20)]] and m.fertige() == []
    m.ereignis(m.RUNTER, 5, 5, False)
    m.ereignis(m.BEWEGT, 50, 50, False)
    m.aus()  # Taste los, Maus noch unten: der Strich zählt trotzdem
    assert m.fertige() == [[(5, 5), (50, 50)]] and m.ereignis(m.RUNTER, 1, 1, False) is False


def test_eigenes_fenster_vorn_heisst_nicht_gesperrt():
    w = bau()
    w.haende.vorn = Lage("WindowsTerminal.exe", "Morph läuft (nicht anfassen)")
    e = w.runde([at.ruf("elemente")])
    assert e[0]["is_error"] and "Fenster von Morph" in e[0]["content"] and "gesperrt" not in e[0]["content"]


@pytest.mark.parametrize("satz,art,teile", [
    ("Nimm das zweite Konto", "konto", (konfig.ZWEITKONTO,)), ("Wechsle aufs Zweitkonto", "konto", (konfig.ZWEITKONTO,)),
    ("Zurück auf mein privates Konto", "konto", ("privat",)), ("Öffne mein Bankkonto", "frei", ())])
def test_konto_befehle(satz, art, teile):
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == (art, teile)


def test_werkzeug_einstellung_konto():
    w = bau()
    w.einstellen = lambda was, wert: f"{was}={wert}"
    z = konfig.ZWEITKONTO
    assert w.runde([at.ruf("einstellung", was="konto", wert=z)])[0]["content"].startswith(f"konto={z}")
    assert w.runde([at.ruf("einstellung", was="weg", wert="api")])[0]["content"].startswith("weg=api")
    for was, wert in (("konto", "opus"), ("modell", "abo"), ("weg", "privat")):
        assert w.runde([at.ruf("einstellung", was=was, wert=wert)])[0]["is_error"]


def test_abo_zweitkonto_eigener_ordner(monkeypatch):
    from dirigent.abo import umgebung
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x" * 30)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/irgendwo")
    assert "ANTHROPIC_API_KEY" not in umgebung() and "CLAUDE_CONFIG_DIR" not in umgebung()
    assert umgebung(konfig.ZWEITKONTO)["CLAUDE_CONFIG_DIR"].endswith(f".claude-{konfig.ZWEITKONTO}")


def test_zeichnungen_mit_dauer_und_liste(tmp_path):
    w = bau()
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 50, "text": "Newton-Schritt"}], dauer_s=300)])
    post = [p for p in w.buehne.post if p["art"] == "marken"][-1]  # zeigt auf eine Stelle: haftet dort (haften.py)
    assert post["dauer_ms"] == 300000 and "kreis bei 10,10 bis 90,50 mit Schild 'Newton-Schritt'" in w.zeichnungen_text()
    k = at.Klient(at.antwort(at.text("Das ist der Startwert.")))
    hirn(tmp_path, k, w).auftrag("Und was ist das?", markierung=(0, 0, 200, 200))
    assert "Newton-Schritt" in k.anfragen[0]["messages"][0]["content"][-1]["text"]
    w.zeichnungen = [(0.0, 1.0, {"form": "linie", "x": 1, "y": 1, "x2": 2, "y2": 2})]  # längst verblasst
    assert w.zeichnungen_text() == ""


def test_debug_zeigt_jede_zeile():
    gesehen = []
    p = Protokoll(None, echo=gesehen.append)
    p.schreibe("pfoertner", aktion="left_click", art="fragen", text="geheim")
    assert len(gesehen) == 1 and "pfoertner" in gesehen[0] and "fragen" in gesehen[0] and "geheim" not in gesehen[0]



def test_browser_fragt_nur_nach_tippen_ins_formular():
    w = bau(ja=False)
    p = w.abbild.zum_schirm(300, 300)
    w.haende.unter[p] = Lage("brave.exe", "YouTube", "", "document")
    assert "is_error" not in w.runde([at.ruf("left_click", True, coordinate=[300, 300])])[0] and w.freigabe.fragen == []
    w.haende.fokus = Lage("brave.exe", "YouTube", "Suchen", "edit")
    w.runde([at.ruf("type", True, text="lofi")])  # Suchfeld: zählt nicht als Formular
    assert "is_error" not in w.runde([at.ruf("left_click", True, coordinate=[300, 300])])[0] and w.freigabe.fragen == []
    w.haende.fokus = Lage("brave.exe", "Kontakt", "Ihre Anfrage", "edit")
    w.runde([at.ruf("type", True, text="Hallo")])
    assert w.runde([at.ruf("left_click", True, coordinate=[300, 300])])[0]["is_error"] and len(w.freigabe.fragen) == 1


def test_bildschirm_folgt_dem_vorderen_fenster():
    w = bau(schirme=((-1680, 0, 1680, 1050), (0, 0, 3440, 1440)))
    w.augen.wechsel_zu = lambda x, y: (setattr(w.augen, "nr", 0), True)[1] if x < 0 else False
    w.haende.vorn_mitte = lambda: (-800, 500)
    e = w.runde([at.ruf("webseite", url="https://www.youtube.com/")])
    assert "anderen Bildschirm" in e[0]["content"][0]["text"] and w.buehne.post[-1]["links"] == -1680


# -- "Denk gründlich" / "Denk schnell" (21.12.) -------------------------------------------------------------------------
@pytest.mark.parametrize("satz,art,teile", [
    ("Denk gründlich", "denken", ("high",)), ("Denk gründlicher nach!", "denken", ("high",)), ("Denk schnell.", "denken", ("low",)),
    ("Denk wieder schnell", "denken", ("low",)), ("Ab jetzt gründlich denken", "denken", ("high",)),
    ("Denk mal länger nach", "denken", ("high",)), ("Überleg genauer", "denken", ("high",)),
    ("Denk gründlich darüber nach und mal mir ein Bild", "frei", ()), ("Denk schnell an Mama", "frei", ()),
    ("Schneller Modus an", "schnell", ("an",))])
def test_denken_befehl(satz, art, teile):
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == (art, teile)


@pytest.mark.parametrize("satz,wert,weg", [("Denk ab jetzt immer gründlich", "high", "abo"), ("Denk schnell", "low", "api"), ("Denk immer gründlich", "high", "lokal")])
def test_denken_stellt_um_und_merkt(tmp_path, monkeypatch, satz, wert, weg):
    from dirigent.__main__ import Dirigent
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    d = object.__new__(Dirigent)  # ohne Windows: nur was fest() und einstellen() brauchen
    d.k, d.protokoll, d.weg, d.buehne, d.mund = konfig.lies(tmp_path), Protokoll(None), weg, at.Buehne(), at.Mund()
    d.figur = at.figur(d.buehne)
    assert d.fest(weiche.verstehe(satz, KENNT)) is True
    assert d.k["gehirn"]["gruendlichkeit"] == wert and konfig.lies(tmp_path)["gehirn"]["gruendlichkeit"] == wert
    assert d.mund.gesagt and ("gründlich" if wert == "high" else "schnell") in d.mund.gesagt[-1]
    assert ("lokale Modell" in d.mund.gesagt[-1]) is (weg == "lokal")



def test_merke_legt_fehlende_tabelle_an(tmp_path):
    from dirigent import konfig as km
    import tomllib
    d = tmp_path / "einstellungen.toml"
    d.write_text('[ohr]\nmodell = "x"   # Kommentar\n', encoding="utf-8")
    assert km.merke(d, "schwarm", "weg", "abo") is True
    assert km.merke(d, "schwarm", "weg", "api") is True
    roh = tomllib.loads(d.read_text(encoding="utf-8"))
    assert roh["schwarm"]["weg"] == "api" and roh["ohr"]["modell"] == "x" and "# Kommentar" in d.read_text(encoding="utf-8")


@pytest.mark.parametrize("satz,soll", [
    ("Schaltet bitte auf das Privatkonto und auf Opus.", [("konto", "privat"), ("modell", "opus")]),
    ("Nimm Sonnet und das zweite Konto", [("modell", "sonnet"), ("konto", konfig.ZWEITKONTO)]),
    ("Schalte auf Abo und nimm Opus", [("weg", "abo"), ("modell", "opus")]),
])
def test_mehrere_einstellungen_in_einem_satz(satz, soll):
    from dirigent import weiche as w
    b = w.verstehe(satz, lambda n: False)
    assert b.art == "mehrere" and [(t.art, t.teile[0]) for t in b.teile] == soll


@pytest.mark.parametrize("satz", ["Bitte auf das Privatkonto schalten.", "Schalte aufs Privatkonto", "zurück aufs private Konto"])
def test_privatkonto_als_ein_wort(satz):
    from dirigent import weiche as w
    b = w.verstehe(satz, lambda n: False)
    assert b.art == "konto" and b.teile == ("privat",)


@pytest.mark.parametrize("satz", ["Öffne Paint und mal ein Haus", "Such Opus und Sonnet auf YouTube und spiel das erste Video",
                                  "Schreib im Editor Opus und Sonnet"])
def test_und_ohne_reine_einstellungen_bleibt_auftrag(satz):
    from dirigent import weiche as w
    assert w.verstehe(satz, lambda n: False).art != "mehrere"

