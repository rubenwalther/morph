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
from morph.app import installation, app_link  # noqa: E402
from morph.audio import voices  # noqa: E402
from test_alltag import bau  # noqa: E402,F401
from test_kennenlernen import STIMMEN, Mund  # noqa: E402


@pytest.fixture
def tmp_path():
    return Path(os.environ["STRECKE"])


@pytest.mark.skipif("STRECKE" not in os.environ, reason="nur als Kindprozess")
def test_kind(bau, monkeypatch, capsys):  # noqa: F811
    with capsys.disabled():
        app_link.write_whole_lines()  # wie haupt()
        os.environ["DIRIGENT_DATEN"] = os.environ["STRECKE"]
        vorher = {n: (Path(os.environ["STRECKE"]) / n).read_bytes() for n in ("einstellungen.toml",)}
        d = bau()
        (Path(os.environ["STRECKE"]) / "einstellungen.toml").write_bytes(vorher["einstellungen.toml"])  # was vor diesem Start schon eingestellt war
        from morph.common import configuration, texts
        eigene = configuration.read(configuration.ROOT).values
        d.config.values.update(eigene)
        texts.set_language(configuration.language(d.config))
        monkeypatch.setattr(voices, "available", lambda mund, sp: list(STIMMEN))
        monkeypatch.setattr(voices, "has_piper", lambda: True)
        monkeypatch.setattr(installation, "read_key", lambda name: None)
        monkeypatch.setattr(installation, "ollama_status", lambda modell, url="": "fehlt")
        d.voice = Mund()
        d.voice.identifier = lambda: str(d.config["mund"].get("stimme_de") or STIMMEN[0].identifier)
        d.approval_card.voice, d.warm_up, d.typed_only = d.voice, lambda: None, False
        d.windows.is_pressed = lambda n: False
        d.eyes = type("A", (at.Augen,), {"alle": lambda s: [(0, 120, 1920, 1080), (1920, 0, 2560, 1440)], "fixed_screen": lambda s: {"links": 0}.get(configuration.work_screen(d.config))})()
        sagt = d.claude.stream

        def stream(messages, **kw):
            text = messages[0]["content"][-1]["text"].split("Auftrag: ")[-1]
            d.tools.activity.thought("Ich vergleiche die Preise")
            bis = time.monotonic() + (30 if "lange" in text else 3.0)
            while time.monotonic() < bis and not d.stop.is_set():
                time.sleep(0.02)
            if "kaputt" in text:
                raise RuntimeError("Kein Netz")
            return sagt(messages, **kw)
        d.claude.stream = stream

        def schleife():
            while True:
                d.figure.check()
                d.for_app.check()
                time.sleep(0.02)
        threading.Thread(target=schleife, daemon=True).start()
        print("Bereit. Erkennung: Attrappe.", flush=True)
        if os.environ.get("PROBE"):  # was "Prüf dich" fragt
            threading.Thread(target=lambda: print("PROBE", d.for_app.probe(25), flush=True), daemon=True).start()
        d.read_console()
        time.sleep(5)
        os._exit(10)
