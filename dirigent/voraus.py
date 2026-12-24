"""Vorausdenken: Claude liest schon alles, während der Nutzer noch spricht, und wartet dann nur noch auf den Satz.

Sobald sicher ist, dass ein Satz Morph gilt (Sprechtaste und eine Stimme, oder das Weckwort am Anfang), bekommt der vorgewärmte Claude Code
seine Nachricht: Bild, offene Fenster, Verlauf, Abläufe. Nur der Auftrag fehlt. Er ruft darum als Einziges warte_bis mit bedingung satz auf, und
dieser Aufruf bleibt an der Schranke im Werkzeug-Dienst stehen, bis der Nutzer ausgeredet hat. Der fertige Satz ist dann das Ergebnis.

Warum nicht der halbe Satz (nachgerechnet an 362 gesprochenen Aufträgen aus dem Protokoll, 22.12.): Ein Teilstück ist frühestens 0.45 s nach dem
letzten Wort erkannt, der fertige Satz ist mit Taste nach 0.39 s und mit Weckwort nach 0.66 s da (Median). Auf ein übereinstimmendes Teilstück
hin anzufangen brächte also im Mittel 0.03 s mit und 0.24 s ohne Taste. Alles Frühere ist ein anderer Satz als am Schluss, der Plan dazu wäre
wegzuwerfen. Hier zählt dagegen nur, ob überhaupt ein Auftrag kommt, und Claude sieht nie einen Satz, der nicht gilt: "links, nein, rechts"
kommt am Stück bei ihm an, Gerede aus dem Zimmer nie.

Was vor dem Satz geschieht, wirkt nirgends: Kein Werkzeug läuft, kein Wort wird gesagt oder gezeigt (die Zeilen von Claude Code liegen ungelesen
in ihrer Schlange), und der eine Aufruf an der Schranke wird nie ausgeführt, sondern beantwortet. Passt etwas nicht, wird der Versuch still
verworfen, und der Auftrag läuft wie sonst mit dem zweiten vorgewärmten Claude Code. Ohne diesen zweiten gibt es keinen Versuch, und mehr als zwei
sind es nie.

Was erst mit dem Satz feststeht, kommt mit dem Satz: die Antwortsprache, die Rechte der Taste, und ob die Denkstufe reicht (abo._stufe_reicht).
"""
from __future__ import annotations

import json
import queue
import threading
import time

BEREIT_S = 2.5  # so alt muss ein vorgewärmter Claude Code sein, dann ist er sicher geladen (Messung am PC: 1.8 bis 2.1 s)
GEDULD_S = 0.6  # ist der Satz da und Claude schreibt den einen Aufruf gerade noch: so lange ab dessen Beginn wartet der Auftrag höchstens
VERFALL_S = 60.0  # so lange wartet ein Versuch auf einen Auftrag. Wird aus dem Satz keiner (fester Befehl), gehört er dem nächsten Satz
OFFEN_S = 90.0  # so lange bleibt ein Aufruf höchstens an der Schranke
WERKZEUG, BEDINGUNG = "warte_bis", "satz"

BITTE = ("Der Nutzer spricht gerade noch, sein Auftrag kommt gleich. Rufen Sie jetzt sofort und ohne ein Wort als Einziges mcp__dirigent__warte_bis mit bedingung: satz auf. "
         "Das Ergebnis kommt, sobald er ausgeredet hat, und enthält nach [Zuruf {code}] seinen Auftrag. Dann arbeiten Sie wie sonst.")


def fehler(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": True}


ANGEHALTEN = fehler("Angehalten: Es kommt kein Auftrag. Nicht weitermachen.")


class Schranke:
    """Hier warten die Aufrufe eines Claude Code, der vor dem Satz angefangen hat. Ausgeführt wird davon nie einer."""

    def __init__(self):
        self.da = threading.Event()  # sein Aufruf wartet hier
        self.falsch = ""  # er rief etwas anderes auf als warte_bis: Den Satz bekäme er sonst als dessen Ergebnis und hielte es für getan
        self.seit: float | None = None
        self._offen, self._sperre, self._antwort = threading.Event(), threading.Lock(), None

    def warte(self, name: str = WERKZEUG, eingabe: dict | None = None) -> dict:
        if name != WERKZEUG or (eingabe or {}).get("bedingung", BEDINGUNG) != BEDINGUNG:
            self.falsch = str(name)[:40]
            self.oeffne(ANGEHALTEN)
        self.seit = self.seit or time.monotonic()
        self.da.set()
        self._offen.wait(OFFEN_S)
        self.oeffne(ANGEHALTEN)  # nur nach OFFEN_S: Danach nimmt sie kein Auftrag mehr
        return self._antwort

    def oeffne(self, antwort: dict) -> bool:
        """Nur das erste Mal zählt: Notstopp, Verfall und der fertige Satz können zugleich kommen."""
        with self._sperre:
            if self._antwort is not None:
                return False
            self._antwort = antwort
        self._offen.set()
        return True


class Versuch:
    """Ein Claude Code, der alles ausser dem Auftrag schon hat."""

    def __init__(self, prozess, dienst, uhr=time.monotonic, stufe: str | None = None):
        self.p, self.dienst, self.uhr = prozess, dienst, uhr
        self.stufe = stufe  # auf dieser Denkstufe hat er gelesen
        self.schranke = Schranke()
        self.seit = uhr()
        self.gesendet: float | None = None  # wann die Nachricht draussen war
        self.teile: list[str] = []  # was er schon weiss; mit dem Satz kommt nur, was seither anders ist
        self.bild: dict | None = None  # werkzeuge.voraus_bild
        self.vorne = ""  # der ganze Ordner, wenn er ihn schon vor dem Satz bekam (abo._vorne)
        self.begonnen: float | None = None  # seit wann Claude schreibt
        self.stufe_nein = False  # diese Fassung stellt die Denkstufe nicht um: Er liest auf einer anderen, als wir meinen
        self.fertig = self.tot = False  # seine erste Antwort ist zu Ende geschrieben; er endete, ohne zu warten
        self.rufe: set[str] = set()  # Kennungen seiner Aufrufe vor dem Satz: Der Auftrag zählt sie nicht mit

    def lies(self, warte_s: float = 0.0) -> None:
        """Holt, was Claude Code bisher geschrieben hat. Nichts davon wird gezeigt, gesagt oder gezählt."""
        while True:
            try:
                t, zeile = self.p.zeilen.get(timeout=warte_s) if warte_s > 0 else self.p.zeilen.get_nowait()
            except queue.Empty:
                return
            warte_s = 0.0
            if zeile is None:
                self.tot = True
                return
            self._zeile(zeile, t)

    def _zeile(self, roh: str, wann: float) -> None:
        try:
            e = json.loads(roh)
        except ValueError:
            return
        if not isinstance(e, dict):
            return
        if e.get("type") == "result":
            self.tot = True  # er antwortete, ohne zu warten: Seine Runde ist vorbei
        elif e.get("type") == "control_response":
            self.stufe_nein = self.stufe_nein or (e.get("response") or {}).get("subtype") == "error"
        elif e.get("type") == "system" and e.get("subtype") == "init":
            self.tot = self.tot or any(isinstance(s, dict) and s.get("name") == self.dienst.name and s.get("status") == "failed" for s in e.get("mcp_servers") or [])
        elif e.get("type") == "assistant":
            self.begonnen = self.begonnen or wann
            for b in (e.get("message") or {}).get("content") or []:
                self._ruf(b)
        elif e.get("type") == "stream_event" and isinstance(t := e.get("event"), dict):
            if t.get("type") == "message_start":
                self.begonnen = self.begonnen or wann
            self.fertig = self.fertig or t.get("type") == "message_stop"
            if t.get("type") == "content_block_start":
                self._ruf(t.get("content_block"))

    def _ruf(self, block) -> None:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            self.rufe.add(str(block.get("id")))

    def wartet(self) -> bool:
        """Steht genau ein Aufruf an der Schranke, und kommt sicher keiner mehr nach? Ein zweiter aus derselben Antwort wäre vor dem Satz
        geplant und liefe danach ungeprüft los: Dann gilt der ganze Versuch nicht."""
        return self.schranke.da.is_set() and self.fertig and len(self.rufe) == 1

    def zeiten(self, jetzt: float) -> dict:
        """Fürs Protokoll: vor_s, wie lange die Nachricht vor dem Auftrag bei Claude war; gelesen_s, wie lange er bis zur Schranke brauchte."""
        if self.gesendet is None:
            return {"vor_s": 0.0}
        aus = {"vor_s": round(max(jetzt - self.gesendet, 0.0), 2)}
        if self.schranke.seit is not None:
            aus["gelesen_s"] = round(max(self.schranke.seit - self.gesendet, 0.0), 2)
        return aus
