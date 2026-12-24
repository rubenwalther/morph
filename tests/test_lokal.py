"""Gehirn lokal (Ollama), geprüft mit einem nachgebauten Ollama-Server auf 127.0.0.1."""
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig  # noqa: E402
from dirigent.lokal import SCHEMA, LokalHirn, kleines_bild, lies_json  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.uia import Element  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

K = konfig.lies()


def aktion(a, wert="", nummer=-1, platz="", gedanke="ok"):
    return {"gedanke": gedanke, "aktion": a, "wert": wert, "nummer": nummer, "platz": platz}


class FalschesOllama:
    """Spielt vorbereitete Antworten ab: dict = Aktion, ("roh", text), ("http", code, text), ("warte", s, dict)."""

    def __init__(self, *antworten):
        self.antworten, self.anfragen = list(antworten), []
        fo = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                fo.anfragen.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                a = fo.antworten.pop(0) if fo.antworten else aktion("fertig", "leer")
                if isinstance(a, tuple) and a[0] == "warte":
                    time.sleep(a[1])
                    a = a[2]
                if isinstance(a, tuple) and a[0] == "http":
                    roh, code = json.dumps({"error": a[2]}).encode(), a[1]
                else:
                    inhalt = a[1] if isinstance(a, tuple) else json.dumps(a)
                    roh, code = json.dumps({"message": {"role": "assistant", "content": inhalt}, "done": True}).encode(), 200
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                try:
                    self.wfile.write(roh)
                except OSError:
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def ende(self):
        self.server.shutdown()
        self.server.server_close()


def bau(ja=False, max_runden=None):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), K.regeln, Protokoll(None), at.stoppknopf())
    k = K if max_runden is None else konfig.Konfig({**K.werte, "gehirn": {**K["gehirn"], "max_runden": max_runden}}, K.regeln)
    return w, k


def hirn(o, w, k):
    return LokalHirn(w, k, w.protokoll, url=o.url)


def schritte_text(o, i):
    return o.anfragen[i][1]["messages"][1]["content"]


def test_ganzer_ablauf():
    w, k = bau()
    w.haende.el = [Element("button", "Suchen", 200, 200), Element("edit", "Suchfeld", 300, 300)]
    w.haende.unter[(300, 300)] = Lage("spotify.exe", "Spotify", "Suchfeld", "edit")
    o = FalschesOllama(aktion("oeffne", "Spotify"), aktion("klick_element", nummer=1), aktion("tippen", "Jazz"),
                       aktion("fertig", "Jazz ist gesucht."))
    gemeldet = []
    h = hirn(o, w, k)
    h.melde = gemeldet.append
    e = h.auftrag("Such Jazz auf Spotify")
    o.ende()
    assert (e.art, e.text, e.runden, e.usd) == ("fertig", "Jazz ist gesucht.", 4, 0.0)
    assert [t[0] for t in w.haende.taten()] == ["oeffne", "left_click", "tippe"]
    assert ("left_click", 300, 300, "") in w.haende.taten() and ("tippe", "Jazz") in w.haende.taten()
    pfad, anfrage = o.anfragen[0]
    assert pfad == "/api/chat" and anfrage["format"] == SCHEMA and anfrage["stream"] is False
    assert anfrage["model"] == "qwen2.5vl:3b" and anfrage["messages"][1]["images"][0]  # ein Bild geht mit
    assert "1: edit 'Suchfeld'" in schritte_text(o, 0) and "Auftrag: Such Jazz auf Spotify" in schritte_text(o, 0)
    assert "1. oeffne 'Spotify' -> " in schritte_text(o, 1) and "klick_element Nummer 1" in schritte_text(o, 2)
    assert gemeldet == ["ok", "ok", "ok"] and w.bild_nach_aktion is True  # Einstellung danach zurück
    assert h.verlauf[-1][1:] == ("Such Jazz auf Spotify", "Jazz ist gesucht.")


def test_passwortfeld_gesperrt():
    w, k = bau()
    w.haende.fokus = Lage("chrome.exe", "Login", "Passwort", "edit", True)
    o = FalschesOllama(aktion("tippen", "geheim"), aktion("fertig", "Das tippen Sie selbst."))
    e = hirn(o, w, k).auftrag("Melde mich an")
    o.ende()
    assert e.art == "fertig" and not [t for t in w.haende.taten() if t[0] == "tippe"]
    assert "FEHLER" in schritte_text(o, 1) and "Passwort" in schritte_text(o, 1)


def test_senden_zeigt_karte_und_ohne_ja_passiert_nichts():
    w, k = bau(ja=False)
    w.haende.el = [Element("button", "Senden", 200, 200)]
    w.haende.unter[(200, 200)] = Lage("chrome.exe", "Gmail", "Senden", "button")
    o = FalschesOllama(aktion("klick_element", nummer=0), aktion("fertig", "Nicht gesendet."))
    e = hirn(o, w, k).auftrag("Schick die Mail")
    o.ende()
    assert e.art == "fertig" and len(w.freigabe.fragen) == 1 and not [t for t in w.haende.taten() if t[0] == "left_click"]


def test_notstopp_waehrend_der_anfrage():
    w, k = bau()
    o = FalschesOllama(("warte", 1.5, aktion("fertig", "zu spät")))
    threading.Timer(0.2, w.stopp.set).start()
    t = time.monotonic()
    e = hirn(o, w, k).auftrag("x")
    assert e.art == "gestoppt" and time.monotonic() - t < 1.2
    time.sleep(1.4)
    o.ende()


def test_ollama_nicht_erreichbar():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    w, k = bau()
    e = LokalHirn(w, k, w.protokoll, url=f"http://127.0.0.1:{port}").auftrag("x")
    assert e.art == "fehler" and "Ollama läuft nicht" in e.text and "ollama pull qwen2.5vl:3b" in e.text


def test_modell_fehlt():
    w, k = bau()
    o = FalschesOllama(("http", 404, 'model "qwen2.5vl:3b" not found, try pulling it first'))
    e = hirn(o, w, k).auftrag("x")
    o.ende()
    assert e.art == "fehler" and "ollama pull qwen2.5vl:3b" in e.text


@pytest.mark.parametrize("antworten,art", [
    ([("roh", "hallo"), ("roh", "immer noch nicht")], "fehler"),
    ([("roh", "hallo"), aktion("fertig", "Jetzt geht's.")], "fertig"),
    ([("roh", 'Klar: {"gedanke": "", "aktion": "fertig", "wert": "Mit Text drum herum.", "nummer": -1, "platz": ""}')], "fertig")])
def test_kaputtes_json(antworten, art):
    w, k = bau()
    o = FalschesOllama(*antworten)
    e = hirn(o, w, k).auftrag("x")
    o.ende()
    assert e.art == art


def test_rundengrenze():
    w, k = bau(max_runden=3)
    o = FalschesOllama(*[aktion("bild")] * 5)
    e = hirn(o, w, k).auftrag("x")
    o.ende()
    assert (e.art, e.runden) == ("grenze", 3) and len(o.anfragen) == 3


def test_nur_dieser_pc():
    w, k = bau()
    for url in ("http://192.168.1.5:11434", "https://127.0.0.1:11434", "http://ollama.example.com"):
        with pytest.raises(ValueError):
            LokalHirn(w, k, w.protokoll, url=url)


def test_hilfen():
    assert kleines_bild(b"kein bild") == b"kein bild"
    assert lies_json('{"aktion": "tanzen"}') is None and lies_json("") is None
    assert lies_json(json.dumps(aktion("taste", "Return")))["wert"] == "Return"


def test_zeitueberschreitung_heisst_zu_langsam_nicht_aus(monkeypatch):
    """20.12. 23:40: Ollama lief (ollama ps), das Modell rechnete nur zu lange; die Meldung sagte fälschlich "läuft nicht"."""
    from dirigent import lokal
    monkeypatch.setattr(lokal, "ZEITGRENZE_S", 0.4)
    o = FalschesOllama(("warte", 1.5, aktion("fertig", "zu spät")))
    w, k = bau()
    e = LokalHirn(w, k, w.protokoll, url=o.url).auftrag("x")
    assert e.art == "fehler" and "zu langsam" in e.text and "läuft nicht" not in e.text
