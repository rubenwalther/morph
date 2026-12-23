"""Hört die Erkennung gerade Deutsch oder Englisch? Ohne die teure Kodierung ein zweites Mal zu rechnen.

Whisper bekommt immer gesagt, was es hört. Sagt man ihm Deutsch, und jemand spricht Englisch, schreibt es den Satz still auf Deutsch hin. Ganz allein
bestimmen lassen (language=None) geht auch nicht: Ein Schweizer Akzent wird dann leicht Niederländisch, und faster-whisper rechnet die Kodierung dafür
zweimal, vermutlich den grössten Teil der Zeit eines kurzen Satzes. Darum so: Mit multilingual=True fragt faster-whisper das Modell mitten im Erkennen nach der
Sprache, an der Kodierung, die es ohnehin schon hat. Diese eine Frage geht durch eine Hülle, und sie kennt nur zwei Antworten: die eingestellte Sprache oder,
wenn das Modell sehr sicher ist, die andere. Fachwörter, Namen und Akzent reichen dafür nicht.

Nur auf der Grafikkarte und erst ab zwei Sekunden Ton ("Open Spotify" bleibt, wie es ist). Kennt faster-whisper den Schalter nicht, geht etwas schief oder
kostet die Frage zu viel, schaltet sie sich selbst ab, und es ist wie vorher. NOCH NIE MIT ECHTEM WHISPER GELAUFEN: unter Linux fehlt faster-whisper, hier
nachgebaut nach Fassung 1.2.1. Messen am PC: uv run morph pruefen erkennung, und die Zeilen "hoersprache" im Protokoll.
"""
from __future__ import annotations

import copy
import time

AB_S = 2.0  # so viel Ton braucht es: Kürzeres ist zu unsicher, und kurze Sätze sollen ohnehin nicht wechseln
SICHER, REST = 0.85, 0.10  # die andere Sprache mindestens so wahrscheinlich, die eingestellte höchstens so
TEUER_S, TEUER_MAL = 0.06, 3  # dauert die Frage dreimal hintereinander länger, lohnt sie sich nicht
ERSTE = 10  # so viele Messungen nach dem Start stehen im Protokoll, danach nur noch Auffälliges


class _Modell:
    """Das Modell von faster-whisper, unverändert bis auf die Antwort auf "Welche Sprache ist das?"."""

    def __init__(self, echt, waehle):
        self._echt, self._waehle = echt, waehle

    def __getattr__(self, name):
        return getattr(self._echt, name)

    def detect_language(self, kodiert):
        return [[(f"<|{self._waehle(self._echt, kodiert)}|>", 1.0)]]


class Hoersprache:
    def __init__(self, melde=lambda art, **werte: None, uhr=time.perf_counter):
        self.melde, self.uhr = melde, uhr
        self.an, self.zuletzt = True, None  # zuletzt: die letzte Messung (wahl, de, en, s)
        self._teuer = self._zahl = 0
        self._grund, self._wahl = "de", None

    def verschriftlichen(self, modell, ton, sprache: str, woerter: str) -> str:
        """Wie ohr.verschriftlichen, nur dass ein deutlich anderssprachiger Satz in seiner Sprache dasteht."""
        from .ohr import RATE, speicher_voll, verschriftlichen
        if not self.an or len(ton) < AB_S * RATE or getattr(modell, "model", None) is None:
            return verschriftlichen(modell, ton, sprache, woerter)
        self._grund, self._wahl, self.zuletzt = sprache, None, None
        try:
            huelle = copy.copy(modell)  # nur in der Kopie getauscht (dieselben Gewichte): Das Modell selbst bleibt, wie es ist, was auch schiefgeht
            huelle.model = _Modell(modell.model, self._waehle)
            return verschriftlichen(huelle, ton, sprache, woerter, multilingual=True)
        except Exception as e:
            if speicher_voll(e):  # das behandelt das Ohr selbst
                raise
            self._aus(f"{type(e).__name__}: {e}"[:200])
        return verschriftlichen(modell, ton, sprache, woerter)

    def _waehle(self, echt, kodiert) -> str:
        if self._wahl is not None:  # ein langer Satz hat mehrere Fenster zu 30 s: Er wechselt darin nicht
            return self._wahl
        start = self.uhr()
        wie = {marke[2:-2]: float(p) for marke, p in echt.detect_language(kodiert)[0]}
        s, andere = self.uhr() - start, "en" if self._grund == "de" else "de"
        hier, dort = wie.get(self._grund, 0.0), wie.get(andere, 0.0)
        self._wahl = andere if dort >= SICHER and hier <= REST else self._grund
        self.zuletzt = {"wahl": self._wahl, "de": round(wie.get("de", 0.0), 2), "en": round(wie.get("en", 0.0), 2), "s": round(s, 3)}
        self._zahl += 1
        if self._zahl <= ERSTE or self._wahl != self._grund or hier < 0.5:
            self.melde("hoersprache", **self.zuletzt)
        self._teuer = self._teuer + 1 if s > TEUER_S else 0
        if self._teuer >= TEUER_MAL:
            self._aus(f"dauert {s:.3f} s")
        return self._wahl

    def _aus(self, grund: str) -> None:
        self.an = False
        self.melde("hoersprache_aus", grund=grund)
