"""Kein Test, sondern der Kindprozess von test_app_strecke.py: ein Hauptprogramm mit Attrappen für Windows und Claude, das über Standardein- und -ausgabe mit der App redet wie das
echte. Es läuft unter pytest, damit es dieselben Attrappen bekommt (bau). Aufruf: STRECKE=<Ordner> python -m pytest -q -s tests/app_kind.py"""
import os
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import einrichten, leitung, stimmen  # noqa: E402
from test_alltag import bau  # noqa: E402,F401
from test_kennenlernen import STIMMEN, Mund  # noqa: E402


@pytest.fixture
def tmp_path():
    return Path(os.environ["STRECKE"])


@pytest.mark.skipif("STRECKE" not in os.environ, reason="nur als Kindprozess")
def test_kind(bau, monkeypatch, capsys):  # noqa: F811
    with capsys.disabled():
        leitung.ganze_zeilen()  # wie haupt()
        os.environ["DIRIGENT_DATEN"] = os.environ["STRECKE"]
        vorher = {n: (Path(os.environ["STRECKE"]) / n).read_bytes() for n in ("einstellungen.toml",)}
        d = bau()
        (Path(os.environ["STRECKE"]) / "einstellungen.toml").write_bytes(vorher["einstellungen.toml"])  # was vor diesem Start schon eingestellt war
        from dirigent import konfig, texte
        eigene = konfig.lies(konfig.WURZEL).werte
        d.k.werte.update(eigene)
        texte.setze(konfig.sprache(d.k))
        monkeypatch.setattr(stimmen, "vorhanden", lambda mund, sp: list(STIMMEN))
        monkeypatch.setattr(stimmen, "piper_geht", lambda: True)
        monkeypatch.setattr(einrichten, "tresor_holen", lambda name: None)
        monkeypatch.setattr(einrichten, "ollama_stand", lambda modell, url="": "fehlt")
        d.mund = Mund()
        d.mund.kennung = lambda: str(d.k["mund"].get("stimme_de") or STIMMEN[0].kennung)
        d.freigabe.mund, d.vorwaermen, d.tippen = d.mund, lambda: None, False
        d.w.gedrueckt = lambda n: False
        d.augen = type("A", (at.Augen,), {"alle": lambda s: [(0, 120, 1920, 1080), (1920, 0, 2560, 1440)], "fester_schirm": lambda s: {"links": 0}.get(konfig.arbeitsschirm(d.k))})()
        sagt = d.claude.stream

        def stream(messages, **kw):
            text = messages[0]["content"][-1]["text"].split("Auftrag: ")[-1]
            d.werkzeuge.gerade.gedanke("Ich vergleiche die Preise")
            bis = time.monotonic() + (30 if "lange" in text else 3.0)
            while time.monotonic() < bis and not d.stopp.is_set():
                time.sleep(0.02)
            if "kaputt" in text:
                raise RuntimeError("Kein Netz")
            return sagt(messages, **kw)
        d.claude.stream = stream

        def schleife():
            while True:
                d.figur.pruefe()
                d.fuer_app.pruefe()
                time.sleep(0.02)
        threading.Thread(target=schleife, daemon=True).start()
        print("Bereit. Erkennung: Attrappe.", flush=True)
        if os.environ.get("PROBE"):  # was "Prüf dich" fragt
            threading.Thread(target=lambda: print("PROBE", d.fuer_app.probe(25), flush=True), daemon=True).start()
        d.konsole()
        time.sleep(5)
        os._exit(10)
