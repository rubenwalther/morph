"""Stresstest ("uv run dirigent pruefen speicher"): Wie viel Speicher braucht Morph, und wächst er mit der Zeit?

Vier Belastungen nacheinander, jede mit Messung davor, mittendrin und danach: viele Sätze erkennen, viele Tafeln zeichnen, ein bis vier
Helferfenster, und das lokale Modell, falls es gewählt ist. Es wird nie absichtlich voll: Wird der Speicher knapp, hört er sofort auf
und räumt ab. Kostet nichts, Claude wird nicht gerufen. Das Ergebnis steht auch in stresstest.json im Datenordner.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field

from .speicher import GUT, eigener_verbrauch, messe
from .texte import T

SAETZE, TAFELN, HELFER = 80, 120, 4
WACHSTUM_MB = 60  # so viel darf er zwischen Mitte und Ende noch wachsen; mehr heisst wohl ein Leck


@dataclass
class Ergebnis:
    name: str
    vorher: float | None = None  # was Morph belegt, GB
    mitte: float | None = None
    nachher: float | None = None
    vram_vorher: float | None = None  # frei auf der Karte, GB
    vram_nachher: float | None = None
    ram_frei: float | None = None  # der tiefste Stand
    gemacht: int = 0
    abbruch: str = ""
    sekunden: float = 0.0

    @property
    def waechst(self) -> bool:
        return self.mitte is not None and self.nachher is not None and (self.nachher - self.mitte) * 1024 > WACHSTUM_MB


@dataclass
class Belastung:
    name: str
    tue: object  # (i) -> None, ab 0
    mal: int
    stufenweise: bool = False  # jede Wiederholung ist mehr Last (Helferfenster): da ist Wachsen normal
    danach: object = field(default=lambda: None)


def belaste(b: Belastung, messen=messe, verbrauch=eigener_verbrauch, uhr=time.monotonic) -> Ergebnis:
    start, m = uhr(), messen()
    e = Ergebnis(b.name, vorher=verbrauch(), vram_vorher=m.vram_frei, ram_frei=m.ram_frei)
    try:
        for i in range(b.mal):
            m = messen()
            e.ram_frei = min((x for x in (e.ram_frei, m.ram_frei) if x is not None), default=None)
            if m.ram != GUT:
                e.abbruch = "speicher"
                break
            b.tue(i)
            e.gemacht = i + 1
            if e.gemacht == max(b.mal // 2, 1) and not b.stufenweise:
                e.mitte = verbrauch()
        m = messen()
        e.nachher, e.vram_nachher = verbrauch(), m.vram_frei
        e.ram_frei = min((x for x in (e.ram_frei, m.ram_frei) if x is not None), default=None)
    except Exception as x:  # eine Belastung, die nicht geht (kein Chromium, kein Modell), hält die anderen nicht auf
        e.abbruch = f"{type(x).__name__}: {str(x)[:120]}"
    finally:
        try:
            b.danach()
        except Exception:
            pass
    e.sekunden = round(uhr() - start, 1)
    return e


def zeile(e: Ergebnis) -> str:
    gb = lambda v: "?" if v is None else f"{v:.2f}"  # noqa: E731
    text = T("stress.zeile", name=T(f"stress.{e.name}"), n=e.gemacht, vorher=gb(e.vorher), nachher=gb(e.nachher), frei=gb(e.ram_frei))
    if e.vram_vorher is not None and e.vram_nachher is not None:
        text += " " + T("stress.vram", vorher=gb(e.vram_vorher), nachher=gb(e.vram_nachher))
    if e.abbruch:
        text += " " + (T("stress.knapp") if e.abbruch == "speicher" else T("stress.ging_nicht", grund=e.abbruch))
    elif e.waechst:
        text += " " + T("stress.waechst", mb=f"{(e.nachher - e.mitte) * 1024:.0f}")
    return text


def beispieltafeln() -> list[list[dict]]:
    """Fertig geprüfte Formen für die Bühne, je Tafel eine andere Sorte."""
    from .platz import ordne
    from .tafel import bereite
    roh = [[{"form": "matrixprodukt", "a": [[1, 2], [3, 4]], "b": [[5, 6], [7, 8]]}], [{"form": "graph", "kurven": [{"ausdruck": "sin(x)", "von": -6, "bis": 6}]}],
           [{"form": "formel", "text": r"\int_0^1 x^2\,dx = \frac{1}{3}"}], [{"form": "liste", "eintraege": ["Eins", "Zwei", "Drei"]}],
           [{"form": "netz", "knoten": [{"id": "a", "text": "Start"}, {"id": "b", "text": "Ziel"}], "kanten": [{"von": "a", "nach": "b"}]}]]
    aus = []
    for formen in roh:
        fertig = []
        for f in ordne([{"form": "tafel", "text": "Stresstest"}, *(bereite(f) for f in formen)], 1456, 819):
            g = {k: v for k, v in f.items() if k != "mass"}
            if "mass" in f:
                g["m"] = [round(v, 3) for v in f["mass"][:2]]
            if f["form"] == "tafel":
                g["kopf"] = 72
            fertig.append(g)
        aus.append(fertig)
    return aus


def belastungen(k, w, sag, daten) -> list[Belastung]:
    liste, teile = [], {}

    def hoere(i):
        import numpy as np
        from .konfig import sprache
        from .ohr import lade_erkenner
        if "m" not in teile:
            teile["m"], wie = lade_erkenner(k["ohr"]["modell"], lambda s: None, k["ohr"].get("modell_cpu", "small"), sprache(k))
            sag("  " + wie)
        rng = np.random.default_rng(i)
        ton = (0.05 * rng.standard_normal(16000 * 6) + 0.2 * np.sin(np.arange(16000 * 6) * (0.05 + i % 7 / 100))).astype(np.float32)
        list(teile["m"].transcribe(ton, language=sprache(k), beam_size=1, vad_filter=False)[0])  # ohne Filter: Rauschen soll wirklich gerechnet werden

    def buehne(i):
        from .buehne import Buehne
        if "b" not in teile:
            teile["b"], teile["tafeln"] = Buehne(), beispieltafeln()
            time.sleep(4)  # das Fenster lädt
        teile["b"].sende({"art": "wischen"})
        teile["b"].sende({"art": "zeichne", "formen": teile["tafeln"][i % len(teile["tafeln"])], "dauer_ms": 60000, "bleibt": True, "sofort": True})
        time.sleep(0.25)

    def helfer(i):
        import threading
        from .schwarm import Browserhaus
        teile.setdefault("h", Browserhaus()).fenster(i + 1, None, threading.Event(), f"Stresstest {i + 1}")
        time.sleep(2)

    def modell(i):
        from .lokal import LokalHirn
        from .protokoll import Protokoll
        import types
        teile.setdefault("l", LokalHirn(types.SimpleNamespace(halt=lambda: None), k, Protokoll(None)))._anfrage([{"role": "user", "content": "Antworte mit bild."}])
    liste.append(Belastung("hoeren", hoere, SAETZE, danach=lambda: teile.pop("m", None)))
    liste.append(Belastung("buehne", buehne, TAFELN, danach=lambda: teile["b"].ende()))
    liste.append(Belastung("helfer", helfer, HELFER, stufenweise=True, danach=lambda: teile["h"].schliesse_alle()))
    if k["gehirn"].get("weg") == "lokal":
        liste.append(Belastung("lokal", modell, 3, stufenweise=True, danach=lambda: teile["l"].entlade()))
    return liste


def lauf(k, w, sag, daten, nur=None) -> int:
    m = messe()
    sag(T("stress.start", frei="?" if m.ram_frei is None else f"{m.ram_frei:.1f}", ganz="?" if m.ram_ganz is None else f"{m.ram_ganz:.0f}"))
    alle = []
    for b in nur if nur is not None else belastungen(k, w, sag, daten):
        sag(f"  {T(f'stress.{b.name}')} ...")
        e = belaste(b)
        alle.append(e)
        sag("  " + zeile(e))
        import gc
        gc.collect()
    try:
        (daten / "stresstest.json").write_text(json.dumps([asdict(e) for e in alle], ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    schlecht = [e for e in alle if e.waechst or e.abbruch == "speicher"]
    sag(T("stress.schlecht") if schlecht else T("stress.gut"))
    return 1 if schlecht else 0
