"""Wo auf dem Abo-Weg früher gewartet wurde, obwohl es nichts mehr zu warten gab (Prüfung 0.9.0 gegen v8, 22.12.)."""
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import subscription_brain  # noqa: E402

from test_voraus import Claude, auftrag, bau, bis, ereignisse, fertig, gib  # noqa: E402,F401


# -- 1. Das Ergebnis wartet nicht, bis Claude Code beendet ist -----------------------------------------------------------------
def test_die_antwort_wartet_nicht_auf_das_beenden_von_claude_code(bau, tmp_path):  # noqa: F811
    """Unter Windows beendet ihn taskkill, und der letzte Satz ist erst danach zu hören."""
    h, w, p = bau()
    q, weg = h.prozesse[0], threading.Event()
    q.config_file = tmp_path / "mcp-x.json"
    q.config_file.write_text("{}")
    q.end = lambda: weg.wait(5)  # so lange braucht taskkill
    try:
        e, _ = gib(h, "Wie spät ist es?", satz="Es ist acht Uhr.")
        assert e.text == "Es ist acht Uhr." and not weg.is_set()
        assert h.service.run_id == "" and not q.config_file.exists()  # er kann nichts mehr tun, und der Schlüssel ist weg
        assert h.service.call("left_click", {"coordinate": [10, 10]}, q.run_id)["isError"] and w.hands.taten() == []
    finally:
        weg.set()


def test_ein_abgebrochener_wird_wie_bisher_zuerst_beendet(bau):  # noqa: F811
    h, w, p = bau()
    f, aus = auftrag(h, "Klick")
    assert h.prozesse[0].geschickt.wait(5)
    w.stop.set()
    assert fertig(f, aus).kind == "gestoppt" and h.prozesse[0].beendet.is_set()


# -- 2. Ist alles gesagt und gezeichnet, fragt niemand Claude nochmals ----------------------------------------------------------
FORM = [{"form": "text", "text": "Vier", "x": 100, "y": 100}]


def antwortet(c, *rufe, text="", zu=True):
    """Eine Antwort von Claude, wie Claude Code sie weitergibt: im Strom, und jeder Aufruf mit seiner Kennung. Gibt die Kennungen."""
    p, ids = c.p, []
    p.teil(type="message_start", message={"usage": {"input_tokens": 5, "cache_read_input_tokens": 100, "output_tokens": 1}})
    if text:
        p.teil(type="content_block_start", index=0, content_block={"type": "text", "text": ""})
        p.teil(type="content_block_delta", index=0, delta={"type": "text_delta", "text": text})
        p.zeile(type="assistant", message={"content": [{"type": "text", "text": text}]})
    for name in rufe:
        c.nr += 1
        ids.append(f"{p.run_id}-{c.nr}")
        b = {"type": "tool_use", "id": ids[-1], "name": f"mcp__dirigent__{name}", "input": {}}
        p.teil(type="content_block_start", index=c.nr, content_block=b)
        p.zeile(type="assistant", message={"content": [b]})
    if zu:
        p.teil(type="message_delta", delta={"stop_reason": "tool_use"}, usage={"output_tokens": 40})
        p.teil(type="message_stop")
    return ids


def ruft(c, ruf, name, **eingabe):
    e = c.h.service.call(name, eingabe, c.p.run_id, ruf)
    c.ergebnisse.append(e)
    c.p.zeile(type="user", message={"content": [{"type": "tool_result", "tool_use_id": ruf}]})
    return e


def beginne(h, text):
    f, aus = auftrag(h, text)
    q = next(x for x in h.prozesse if x.geschickt.wait(5))
    bis(lambda: h.service.run_id == q.run_id)
    return Claude(h, q), f, aus


def test_satz_und_fertige_zeichnung_beenden_den_auftrag_ohne_weitere_runde(bau):  # noqa: F811
    h, w, p = bau()
    c, f, aus = beginne(h, "Zeichne eine Vier")
    [r] = antwortet(c, "zeichne", text="Das ist eine Vier.")
    ruft(c, r, "zeichne", formen=FORM, fertig=True)
    e = fertig(f, aus)  # niemand schreibt ein Ergebnis: Der Auftrag endet trotzdem
    assert (e.kind, e.text, e.rounds, e.tokens_out) == ("fertig", "Das ist eine Vier.", 1, 40) and e.api_value > 0
    assert h.history[-1][1:] == ("Zeichne eine Vier", "Das ist eine Vier.") and c.p.beendet.wait(5)
    assert ereignisse(p, "tempo")[0]["eigenes_ende"] is True


@pytest.mark.parametrize("name, eingabe, text, soll", [
    ("merkzettel", {"name": "einkauf", "eintraege": ["Milch"], "fertig": True}, "Steht drauf.", "Steht drauf."),
    ("erklaere", {"schritte": [{"satz": "Zwei und zwei sind vier."}], "frage": "Und drei und drei?"}, "", "Und drei und drei?"),
    ("fuehre", {"satz": "Das war es.", "fertig": True}, "", "Das war es.")])
def test_dieselbe_regel_wie_auf_dem_api_weg(name, eingabe, text, soll):
    a = subscription_brain.Reply()
    a.on_event({"type": "message_start"})
    if text:
        a.on_event({"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}})
    a.on_event({"type": "content_block_start", "content_block": {"type": "tool_use", "id": "r1", "name": "mcp__dirigent__" + name}})
    a.on_event({"type": "message_stop"})
    assert a.closing_sentence("r1", name, eingabe, True) == soll
    assert a.closing_sentence("r1", name, eingabe, False) is None  # ging nicht: Claude muss es erfahren


@pytest.mark.parametrize("fall", ["ohne_satz", "ohne_fertig", "noch_ein_aufruf", "fehler", "zuruf", "ohne_strom"])
def test_sonst_hat_claude_das_letzte_wort(bau, fall, monkeypatch):  # noqa: F811
    h, w, p = bau()
    c, f, aus = beginne(h, "Zeichne eine Vier")
    if fall == "zuruf":
        w.user.interjections = lambda: ["Mach sie rot"]
    namen = ("zeichne", "left_click") if fall == "noch_ein_aufruf" else ("zeichne",)
    ids = antwortet(c, *namen, text="" if fall == "ohne_satz" else "Das ist eine Vier.")
    formen = [{"form": "gibtsnicht"}] if fall == "fehler" else FORM
    ruft(c, None if fall == "ohne_strom" else ids[0], "zeichne", formen=formen, **({} if fall == "ohne_fertig" else {"fertig": True}))
    if fall == "noch_ein_aufruf":
        ruft(c, ids[1], "left_click", coordinate=[10, 10])
    f.join(0.2)
    assert f.is_alive() and not aus
    c.fertig("Jetzt aber.")
    assert fertig(f, aus).text == "Jetzt aber." and "eigenes_ende" not in ereignisse(p, "tempo")[0]


def test_schreibt_claude_noch_wartet_der_letzte_aufruf_auf_das_ende_seiner_antwort(bau):  # noqa: F811
    h, w, p = bau()
    c, f, aus = beginne(h, "Zeichne eine Vier")
    [r] = antwortet(c, "zeichne", text="Das ist eine Vier.", zu=False)
    t = threading.Thread(target=ruft, args=(c, r, "zeichne"), kwargs={"formen": FORM, "fertig": True}, daemon=True)
    t.start()
    t.join(0.1)
    assert t.is_alive() and not aus
    c.p.teil(type="message_stop")
    assert fertig(f, aus).text == "Das ist eine Vier."


def test_der_strom_darf_einen_augenblick_hinter_dem_aufruf_zurueck_sein():
    """Der Aufruf kommt über HTTP, der Strom über die Ausgabe von Claude Code: Welcher zuerst gelesen wird, ist Zufall."""
    a, aus = subscription_brain.Reply(), []
    t = threading.Thread(target=lambda: aus.append(a.closing_sentence("r1", "zeichne", {"fertig": True}, True)), daemon=True)
    t.start()
    time.sleep(0.05)
    a.on_event({"type": "message_start"})
    a.on_event({"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Da ist sie."}})
    a.on_event({"type": "content_block_start", "content_block": {"type": "tool_use", "id": "r1", "name": "mcp__dirigent__zeichne"}})
    a.on_event({"type": "message_stop"})
    t.join(5)
    assert aus == ["Da ist sie."]


# -- 3. Mehrere Aufrufe in einer Antwort: ein Bild am Schluss --------------------------------------------------------------------
BUENDEL = [("left_click", {"coordinate": [10, 10]}), ("type", {"text": "hallo"}), ("key", {"text": "ctrl+s"})]


def bilder(e): return sum(b["type"] == "image" for b in e["content"])


def buendel(bau, *rufe, text="", mitten=lambda i, w: None, kommt_an=None):  # noqa: F811
    """Alle Aufrufe stehen in einer Antwort. mitten(i, w): bevor der i-te läuft. kommt_an: Nur so viele schickt Claude Code wirklich."""
    h, w, p = bau()
    c, f, aus = beginne(h, "Tippe hallo")
    ids = antwortet(c, *[n for n, _ in rufe], text=text)
    for i, ((name, eingabe), ruf) in enumerate(zip(rufe, ids)):
        if kommt_an is not None and i >= kommt_an:
            break
        mitten(i, w)
        ruft(c, ruf, name, **eingabe)
    return h, w, p, c, f, aus


def zu_ende(c, f, aus):
    c.fertig("OK")
    return fertig(f, aus)


def test_ein_buendel_bekommt_ein_bild_und_zwar_am_schluss(bau):  # noqa: F811
    h, w, p, c, f, aus = buendel(bau, *BUENDEL)
    assert [bilder(e) for e in c.ergebnisse] == [0, 0, 1] and [t[0] for t in w.hands.taten()] == ["left_click", "tippe", "taste"]
    assert w.eyes.ruhen == 3  # auf Ruhe wartet er nach jedem Schritt wie bisher: Davon lebt der Pförtner
    zu_ende(c, f, aus)


def test_was_claude_noch_nicht_geschrieben_hat_zaehlt_nicht(bau):  # noqa: F811
    h, w, p = bau()
    c, f, aus = beginne(h, "Klick zweimal")
    for _ in range(2):
        [r] = antwortet(c, "left_click")
        assert bilder(ruft(c, r, "left_click", coordinate=[10, 10])) == 1
    assert bilder(ruft(c, None, "left_click", coordinate=[10, 10])) == 1  # eine Fassung ohne Kennung: wie bisher
    zu_ende(c, f, aus)


@pytest.mark.parametrize("naechster", ["zeichne", "zeige", "elemente", "zoom", "fenster_liste"])
def test_vor_dem_zeichnen_und_vor_allem_anderen_kommt_das_bild_gleich(bau, naechster):  # noqa: F811
    """Die Tafel sucht ihren Platz im letzten Bild."""
    h, w, p, c, f, aus = buendel(bau, BUENDEL[0], (naechster, {}), kommt_an=1)
    assert bilder(c.ergebnisse[0]) == 1
    zu_ende(c, f, aus)


def test_kommt_der_angekuendigte_aufruf_nie_an_gibt_es_das_bild_vor_dem_naechsten_schritt(bau):  # noqa: F811
    """Claude Code lehnt einen kaputten Aufruf selbst ab. Claude soll danach nicht blind weiterklicken."""
    h, w, p, c, f, aus = buendel(bau, *BUENDEL[:2], kommt_an=1)
    assert bilder(c.ergebnisse[0]) == 0
    [r] = antwortet(c, "left_click")
    e = ruft(c, r, "left_click", coordinate=[20, 20])
    assert bilder(e) == 1 and not e["isError"] and "Noch nicht ausgeführt" in e["content"][0]["text"] and len(w.hands.taten()) == 1
    [r] = antwortet(c, "left_click")
    e = ruft(c, r, "left_click", coordinate=[20, 20])
    assert bilder(e) == 1 and len(w.hands.taten()) == 2
    zu_ende(c, f, aus)


def test_macht_claude_danach_selbst_ein_bild_steht_nichts_mehr_aus(bau):  # noqa: F811
    h, w, p, c, f, aus = buendel(bau, *BUENDEL[:2], kommt_an=1)
    for name, eingabe in (("screenshot", {}), ("left_click", {"coordinate": [20, 20]})):
        [r] = antwortet(c, name)
        assert bilder(ruft(c, r, name, **eingabe)) == 1
    assert len(w.hands.taten()) == 2
    zu_ende(c, f, aus)


def test_scheitert_ein_schritt_kommt_das_bild_mit_ihm_und_der_rest_laeuft_nicht(bau):  # noqa: F811
    """Vorher tippte er nach einem gesperrten Klick trotzdem weiter, wohin auch immer der Fokus gerade zeigte."""
    def sperre(i, w):
        if i == 1:
            w.hands.fokus = at.Target("chrome.exe", "Login", "Passwort", "edit", True)
    h, w, p, c, f, aus = buendel(bau, *BUENDEL, mitten=sperre)
    erstes, zweites, drittes = c.ergebnisse
    assert bilder(erstes) == 0 and bilder(zweites) == 1 and not zweites["isError"]  # zu einem Fehler nimmt Anthropic kein Bild an
    assert "Nicht ausgeführt: Vom Pförtner gesperrt" in zweites["content"][0]["text"]
    assert drittes["isError"] and "earlier action" in drittes["content"][0]["text"] and [t[0] for t in w.hands.taten()] == ["left_click"]
    [r] = antwortet(c, "left_click")  # in der nächsten Antwort weiss er es
    ruft(c, r, "left_click", coordinate=[20, 20])
    assert len(w.hands.taten()) == 2
    zu_ende(c, f, aus)


def test_scheitert_schon_der_erste_schritt_bleibt_es_ein_fehler(bau):  # noqa: F811
    h, w, p, c, f, aus = buendel(bau, ("left_click", {"coordinate": "daneben"}), *BUENDEL[1:])
    assert all(e["isError"] for e in c.ergebnisse) and w.hands.taten() == []
    zu_ende(c, f, aus)


def test_nach_einer_karte_kommt_das_bild_sofort(bau):  # noqa: F811
    def senden(i, w):
        if i == 0:
            w.hands.unter[tuple(w.view.to_screen(10, 10))] = at.Target("chrome.exe", "Gmail", "Senden", "button")
            w.sleep = lambda s: None
            echt = w.approval_card.ask
            w.approval_card.ask = lambda *a, **k: (time.sleep(0.02), echt(*a, **k))[1]
            w.approval_card.countdown = lambda *a, **k: (time.sleep(0.02), True)[1]
    h, w, p, c, f, aus = buendel(bau, *BUENDEL[:2], mitten=senden)
    assert ereignisse(p, "karte") and [bilder(e) for e in c.ergebnisse] == [1, 1]
    zu_ende(c, f, aus)


@pytest.mark.parametrize("erster, soll", [(("left_click", {"coordinate": [10, 10]}), 1), (("fenster", {"titel": "Editor", "platz": "vorn"}), 0)])
def test_kommt_unerwartet_ein_anderes_fenster_nach_vorn_gibt_es_sofort_ein_bild(bau, erster, soll):  # noqa: F811
    """Ein Klick öffnet einen Dialog: Claude soll sehen, bei welchem Schritt. Holt er selbst ein Fenster, ist der Wechsel gewollt."""
    def wechsel(i, w):
        if i == 0:
            nummern = iter(range(100))
            w.hands.front_handle = lambda: next(nummern)
    h, w, p, c, f, aus = buendel(bau, erster, BUENDEL[1], mitten=wechsel)
    assert bilder(c.ergebnisse[0]) == soll and bilder(c.ergebnisse[1]) == 1
    zu_ende(c, f, aus)


def test_der_pfoertner_sieht_vor_jedem_schritt_die_frische_lage(bau):  # noqa: F811
    """Der Klick springt in ein Passwortfeld: Getippt wird nichts, obwohl davor kein Bild kam."""
    h, w, p = bau()
    c, f, aus = beginne(h, "Tippe hallo")
    klick = w.hands.click

    def klicke(*a):
        klick(*a)
        w.hands.fokus = at.Target("chrome.exe", "Login", "Passwort", "edit", True)
    w.hands.click = klicke
    ids = antwortet(c, "left_click", "type")
    ruft(c, ids[0], "left_click", coordinate=[10, 10])
    e = ruft(c, ids[1], "type", text="geheim")
    assert "gesperrt" in e["content"][0]["text"] and bilder(e) == 1 and [t[0] for t in w.hands.taten()] == ["left_click"]
    zu_ende(c, f, aus)


def test_die_koordinaten_gelten_fuer_das_bild_das_claude_sah(bau):  # noqa: F811
    h, w, p, c, f, aus = buendel(bau, BUENDEL[0], ("left_click", {"coordinate": [30, 30]}))
    assert [t[1:3] for t in w.hands.taten()] == [tuple(w.view.to_screen(10, 10)), tuple(w.view.to_screen(30, 30))]
    zu_ende(c, f, aus)


def test_geht_das_nachgeholte_bild_nicht_steht_dabei_was_zu_tun_ist(bau, monkeypatch):  # noqa: F811
    h, w, p, c, f, aus = buendel(bau, *BUENDEL[:2], kommt_an=1)
    monkeypatch.setattr(w, "new_image", lambda nummer=None: (_ for _ in ()).throw(OSError("kein Bild")))
    [r] = antwortet(c, "left_click")
    e = ruft(c, r, "left_click", coordinate=[20, 20])
    assert e["isError"] and "Zuerst mcp__dirigent__screenshot" in e["content"][0]["text"] and len(w.hands.taten()) == 1
    zu_ende(c, f, aus)


def test_stopp_mitten_im_buendel_und_der_naechste_auftrag_beginnt_sauber(bau):  # noqa: F811
    h, w, p, c, f, aus = buendel(bau, *BUENDEL[:2], kommt_an=1)
    w.stop.set()
    assert fertig(f, aus).kind == "gestoppt"
    h.warm_up()
    e, _ = gib(h, "Klick", ("left_click", {"coordinate": [10, 10]}))
    assert e.kind == "fertig" and len(w.hands.taten()) == 2 and h.service._image_missing_since is None  # nichts von vorhin hängt nach


def test_eine_offene_datei_stoert_kein_ergebnis(tmp_path, monkeypatch):
    """Ein Virenscanner hält die Datei mit dem Schlüssel noch fest (Befund des Windows-Prüfers)."""
    datei = tmp_path / "mcp-x.json"
    monkeypatch.setattr(Path, "unlink", lambda *a, **k: (_ for _ in ()).throw(PermissionError(32, "benutzt")))
    p = object.__new__(subscription_brain.ClaudeProcess)
    p.proc, p.config_file = type("P", (), {"poll": lambda s: 0})(), datei
    p.end()
    subscription_brain._dismiss(p)
