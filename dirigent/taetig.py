"""Was Morph in diesem Augenblick wirklich tut, für die Figur Aurora: Er liest das Fenster vorn ganz, oder er tippt. Sie wird dann zur Lichtlinie darüber oder zur Textmarke (web/aurora_arbeit.js).

Damit sie da ist, wenn es losgeht, und nicht eine Sekunde danach, meldet er es schon, sobald feststeht, was er tun wird (gleich): Claude nennt das Werkzeug, bevor er dessen Text schreibt, und beim Zeigen und
Ziehen ist die Stelle gefunden, bevor etwas geschieht. Kommt es dann nicht dazu, sagt er auch das, und sie geht wieder.

Gemeldet wird nur, was geschieht, und wie es ausging: Ging das Lesen nicht, bricht die Linie ab. An die Bühne geht nur, wo es geschieht (echte Pixel), nie ein Wort davon. Ist Aurora nicht gewählt, geschieht
hier gar nichts. Und nichts davon hält den Auftrag auf oder wirft: Wo der Textcursor steht, sieht ein eigener Faden nach.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

TAKT_S = 0.07  # so oft sieht er nach, wo der Textcursor steht
# Was gleich kommt, wenn Claude so ein Werkzeug nennt. Nur beim ersten Aufruf einer Antwort steht der Ort schon fest: Vor dem zweiten geschieht noch der erste
GLEICH = {"dokument": "liest", "type": "schreibt", "text_aendern": "schreibt"}
DORT = frozenset({"zeige", "zeichne", "erklaere", "fuehre", "folge", "key", "scroll", "klick_element", "left_click", "right_click", "double_click", "triple_click", "left_click_drag", *GLEICH})  # danach ist sie wieder irgendwo auf dem Bildschirm: So lange lohnt sich der Heimweg nicht


class Taetig:
    def __init__(self, w):
        self.w = w  # werkzeuge.Werkzeuge
        self.an = lambda: False  # vom Hauptprogramm: Ist die Figur Aurora?
        self._liest = False  # er liest gerade, und zu sehen ist es
        self._offen = 0  # so viele Lesevorgänge stecken ineinander: Zu Ende ist es mit dem äussersten
        self._rufe = 0  # Aufrufe in der Antwort, die Claude gerade schreibt
        self._kommt = ""  # das hat er schon gemeldet, und noch geschah es nicht

    def _sende(self, was: str, an: bool, **mehr) -> None:
        self.w.buehne.sende({"art": "taetig", "was": was, "an": an, **mehr})

    def gilt(self) -> bool:
        try:
            return bool(self.an())
        except Exception:  # noqa: BLE001  nur zum Ansehen
            return False

    # -- Gleich -----------------------------------------------------------------------------------------------------------------------------------------
    def ereignis(self, e) -> None:
        """Jedes Stück der Antwort, während Claude sie schreibt (abo.py, hirn.py). Hält nie auf und wirft nie."""
        von = (lambda x, n: x.get(n)) if isinstance(e, dict) else (lambda x, n: getattr(x, n, None))
        try:
            art = von(e, "type")
            if art == "message_start":  # die Aufrufe der letzten Antwort sind erledigt, so oder so
                self._rufe = 0
                self.doch_nicht()
            elif art == "content_block_start" and (b := von(e, "content_block")) is not None and von(b, "type") == "tool_use":
                self._rufe += 1
                name = str(von(b, "name") or "").rpartition("__")[2]
                if name not in DORT or not self.gilt():
                    return
                if self._rufe > 1 or name not in GLEICH or name == "dokument" and getattr(self.w.dokument, "_da", None) is not None:  # was er sich gemerkt hat, liest er vielleicht nicht nochmals
                    self._sende("gleich", True)
                else:
                    threading.Thread(target=self._gleich, args=(GLEICH[name],), daemon=True, name="taetig gleich").start()  # wo der Textcursor steht, sagt Windows vielleicht erst nach einer Weile
        except Exception as f:  # noqa: BLE001
            self._still(f)

    def _gleich(self, wie: str) -> None:
        h, nr = self.w.haende, self._rufe
        try:
            if wie == "liest":
                r = h.arbeitsfenster()
                wo = {"feld": r[1:5]} if r else {}
            else:
                ort = h.textcursor() if hasattr(h, "textcursor") else None
                wo = {"ort": ort} if ort else {"feld": q} if (q := getattr(h, "schreibstelle", lambda: None)()) else {}
            if wo and self._rufe == nr:
                self.gleich(wie, **wo)
        except Exception as e:  # noqa: BLE001
            self._still(e)

    def gleich(self, wie: str, **wo) -> None:
        """Das tut er als Nächstes, und hier: ort (ein Punkt, oder der Textcursor) oder feld (ein Rechteck), in echten Pixeln."""
        if self.gilt():
            self._kommt = wie
            self._sende("gleich", True, wie=wie, **{k: [int(v) for v in q] for k, q in wo.items()})

    def doch_nicht(self) -> None:
        """Es kam nicht dazu."""
        if self._kommt:
            self._kommt = ""
            self._sende("gleich", False)

    # -- Lesen ------------------------------------------------------------------------------------------------------------------------------------------
    @contextmanager
    def liest(self):
        """Darin liest er das Fenster vorn ganz. Zu sehen ist es ab der ersten seite(). Wer liest, ruft das Zurückgegebene, sobald er alles hat; bleibt das aus, ging es nicht."""
        gut = []
        self._offen += 1
        try:
            yield lambda: gut.append(True)
        finally:
            self._offen -= 1
            if not self._offen and self._liest:
                self._liest = False
                self._sende("liest", False, gut=bool(gut))

    def seite(self) -> None:
        """Jetzt liest er, was im Fenster steht: am Anfang, und beim Blättern bei jeder Seite nochmals."""
        try:
            if self._offen and self.gilt() and (frage := getattr(self.w.haende, "arbeitsfenster", None)) is not None and (r := frage()):
                self._liest, self._kommt = True, ""
                self._sende("liest", True, feld=[int(v) for v in r[1:5]])
        except Exception as e:  # noqa: BLE001
            self._still(e)

    # -- Tippen -----------------------------------------------------------------------------------------------------------------------------------------
    @contextmanager
    def schreibt(self):
        """Solange er in das Feld im Fokus tippt oder einfügt."""
        if not self.gilt():
            yield
            return
        self._kommt, ende = "", threading.Event()
        faden = threading.Thread(target=self._folge, args=(ende,), daemon=True, name="taetig schreibt")
        faden.start()
        try:
            yield
        finally:
            ende.set()  # auf den Faden wartet niemand: Er sieht noch einmal nach und meldet dann das Ende

    def _folge(self, ende: threading.Event) -> None:
        h, zuletzt, gezeigt = self.w.haende, None, False
        try:
            cursor, feld = getattr(h, "textcursor", lambda: None), getattr(h, "schreibstelle", None)
            while True:
                fertig = ende.is_set()  # vor dem Blick: Nach dem letzten Zeichen sieht er noch einmal hin
                if (ort := cursor()) is not None and ort != zuletzt:
                    zuletzt, gezeigt = ort, True
                    self._sende("schreibt", True, ort=[int(v) for v in ort])
                elif ort is None and feld is not None:  # Browser und VS Code nennen Windows keinen Textcursor: dann das Feld, einmal gefragt
                    gefragt, feld = feld(), None
                    if gefragt:
                        gezeigt = True
                        self._sende("schreibt", True, feld=[int(v) for v in gefragt])
                if fertig:
                    break
                ende.wait(TAKT_S)
        except Exception as e:  # noqa: BLE001
            self._still(e)
        if gezeigt:
            self._sende("schreibt", False)

    # -- Ziehen -----------------------------------------------------------------------------------------------------------------------------------------
    def trug(self) -> None:
        self._kommt = ""

    def zog_nicht(self) -> None:
        """Das Ziehen ging nicht (der Nutzer griff zur Maus): Dann trägt sie auch nichts."""
        self._kommt = ""
        if self.gilt():
            self._sende("traegt", False)

    def _still(self, e: Exception) -> None:
        try:
            self.w.protokoll.schreibe("fehler", name="taetig", grund=repr(e)[:200])
        except Exception:  # noqa: BLE001
            pass
