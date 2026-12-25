"""Zeichnen, während Claude noch schreibt (nur mit Claude Code, abo.py).

Ein Aufruf von `zeichne` oder `erklaere` ist oft zehn und mehr Sekunden lang in Arbeit, und früher blieb die Tafel so lange leer. Jetzt liest
der Mitzeichner die Eingabe mit, Stück für Stück (input_json_delta), und zeigt, was darin schon fertig ist:
  zeichne    die erste Form, sobald die nächste begonnen hat, und dann eine nach der anderen; ein 3D-Modell wächst Teil um Teil
  erklaere   den ersten Schritt samt Satz, sobald er vollständig dasteht. Während er spricht, schreibt Claude die nächsten

Was hier geschieht, ist nur vorgezogen. Kommt der eigentliche Aufruf (der erst, wenn alles geschrieben ist), übernimmt er, was schon steht:
Geprüft wird die ganze Eingabe wie immer, und nichts wird doppelt gezeichnet oder gesagt. Passt etwas nicht zusammen, geht das Vorgezogene
weg, und alles läuft wie früher. Kommt er gar nicht (der Strom bricht ab, oder Claude Code kann die Eingabe nicht lesen), bleibt keine halbe
Zeichnung stehen. Marken auf dem Bildschirm (Kreis, Pfeil mit Koordinaten) warten immer auf den Aufruf, und an eine Tafel, die schon steht,
zeichnet erst er weiter: Dort ändert Claude meist etwas, und das weiss man erst am Schluss.

Aus dem Strom entstehen nur Zeichnungen auf der eigenen Bühne, nie eine Handlung am PC, auch nicht der Anfang einer Folge: Die wartet immer auf den
ganzen, geprüften Aufruf. Darum gibt es hier keine Liste, die man erweitern könnte, sondern für jedes der zwei Werkzeuge einen eigenen Leser, und
keiner davon ruft ein Werkzeug auf. Beim Aufruf `reflex` sagt er nur, dass er sich einen schreibt (ReflexEntsteht).
"""
from __future__ import annotations

import copy
import json
import re
import threading
import time

from . import texte
from .tafel import INHALT

MODELL_AB = 2  # so viele Teile, dann steht das Modell zum ersten Mal da
MODELL_TAKT_S = 1.6  # so oft kommen neue dazu: Die Bühne lässt es jedes Mal weich in die neue Grösse gleiten (rund 1 s)
LAENGE_MAX, TIEFE_MAX = 200_000, 30


class JsonStrom:
    """Liest JSON, während es entsteht. `wurzel` wächst mit; was noch offen ist, steht in `_stapel`. Ein Wert ist erst da, wenn er ganz ist: Eine
    halbe Zeichenkette oder Zahl gibt es nicht. Kaputtes JSON heisst ValueError, und danach nichts mehr."""

    def __init__(self):
        self.wurzel = None
        self._stapel: list = []  # offene Objekte und Listen
        self._namen: list = []  # zu jedem der Name, dessen Wert gerade kommt; None: Es kommt ein Name
        self._text: list[str] | None = None  # in einer Zeichenkette
        self._wort = ""  # Zahl, true, false, null
        self._flucht = self.kaputt = False
        self.laenge = 0

    def lies(self, stueck: str) -> None:
        if self.kaputt:
            return
        try:
            self.laenge += len(stueck)
            if self.laenge > LAENGE_MAX:
                raise ValueError("zu lang")
            for z in stueck:
                self._zeichen(z)
        except (ValueError, IndexError, TypeError, RecursionError):
            self.kaputt = True
            raise ValueError("kein gültiges JSON") from None

    def _zeichen(self, z: str) -> None:
        if self._text is not None:
            if self._flucht:
                self._flucht = False
            elif z == "\\":
                self._flucht = True
            elif z == '"':
                text, self._text = json.loads('"' + "".join(self._text) + '"', strict=False), None
                if isinstance(self._stapel[-1] if self._stapel else None, dict) and self._namen[-1] is None:
                    self._namen[-1] = text
                else:
                    self._wert(text)
                return
            self._text.append(z)
            return
        if self._wort and z not in ",]} \t\r\n":
            self._wort += z
            return
        if self._wort:
            wort, self._wort = self._wort, ""
            self._wert(json.loads(wort))
        if z == '"':
            self._text = []
        elif z in "{[":
            neu = {} if z == "{" else []
            self._wert(neu, offen=True)
            self._stapel.append(neu)
            self._namen.append(None)
            if len(self._stapel) > TIEFE_MAX:
                raise ValueError("zu tief")
        elif z in "}]":
            if not isinstance(self._stapel.pop(), dict if z == "}" else list):
                raise ValueError("falsche Klammer")
            self._namen.pop()
        elif z not in ",: \t\r\n":
            self._wort = z

    def _wert(self, wert, offen: bool = False) -> None:
        if not self._stapel:
            if self.wurzel is not None:
                raise ValueError("zwei Werte")
            self.wurzel = wert
        elif isinstance(self._stapel[-1], list):
            self._stapel[-1].append(wert)
        else:
            if self._namen[-1] is None:
                raise ValueError("Wert ohne Namen")
            self._stapel[-1][self._namen[-1]] = wert
            self._namen[-1] = None

    def offen(self, wert) -> bool:
        return any(w is wert for w in self._stapel)

    def fertige(self, liste) -> int:
        """Wie viele Einträge der Liste vollständig sind."""
        return len(liste) - (1 if liste and self.offen(liste[-1]) else 0) if isinstance(liste, list) else 0


class Eingabe:
    """Ein Aufruf, den Claude gerade schreibt, und was davon schon zu sehen ist."""

    def __init__(self, name: str, kennung: str, uhr):
        self.name, self.kennung, self.uhr = name, kennung, uhr
        self.strom = JsonStrom()
        self.stuecke, self.erstes_t, self.letztes_t = 0, None, None  # kam die Eingabe wirklich in Stücken? (Protokoll "eingabe")
        self.gezeigt_t: float | None = None
        self.davor: list | None = None  # was dastand, bevor er davon etwas zeigte: So lässt es sich zurücknehmen (austausch.py)
        self.ende = ""  # "uebergabe": Der eigentliche Aufruf ist da; "abbruch": Er kommt nicht mehr
        self.rohe: list = []  # Formen oder Schritte, wie Claude sie schrieb, die schon stehen
        self.gelegt: list[dict] = []  # die gezeichneten Formen dazu, mit ihrer Nummer
        self.gezeichnet: list[dict] = []  # dieselben, wie die Bühne sie bekam
        self.modell: dict | None = None  # das wachsende 3D-Modell: stelle in formen, teile gezeigt, ab wann
        self.angaben: dict = {}  # was beim Beginn über die ganze Zeichnung bekannt war (dauer_s, bleiben, wo ...)
        self.faden: threading.Thread | None = None

    def lies(self, feld: str):
        w = self.strom.wurzel
        return w.get(feld) if isinstance(w, dict) else None


class ReflexEntsteht:
    """Merkt schon am Anfang des Aufrufs `reflex`, dass Claude ein Programm schreibt: Bis es ganz dasteht, vergehen einige Sekunden, und so lange wüsste der Nutzer nicht, was geschieht
   . Bekommt jedes Ereignis des Stroms, von Claude Code (abo.py) und von der API (hirn.py). Er sagt es nur; ausgeführt wird daraus nie etwas."""
    TU = re.compile(r'"tu"\s*:\s*"(\w+)"')

    def __init__(self, sammlung=lambda: None, darf=lambda: True):
        self.sammlung, self.darf = sammlung, darf  # reflexe.Reflexe oder None; dieselben Schranken wie für den Aufruf selbst
        self._stelle, self._text = None, ""  # welcher Block der Antwort das ist; None: keiner, oder schon entschieden

    def ereignis(self, e) -> None:
        von = (lambda x, n: x.get(n)) if isinstance(e, dict) else (lambda x, n: getattr(x, n, None))
        try:
            art = von(e, "type")
            if art == "content_block_start" and (b := von(e, "content_block")) is not None and von(b, "type") == "tool_use":
                self._stelle, self._text = von(e, "index") if str(von(b, "name") or "").rpartition("__")[2] == "reflex" else None, ""
            elif art == "content_block_delta" and self._stelle is not None and von(e, "index") == self._stelle and (d := von(e, "delta")) is not None and von(d, "type") == "input_json_delta":
                self._text += str(von(d, "partial_json") or "")
                if (tu := self.TU.search(self._text)) is None and '"programm"' not in self._text and len(self._text) < 20_000:
                    return
                self._stelle = None
                if (tu is None or tu[1] in ("sofort", "ueben", "mitlesen")) and (r := self.sammlung()) is not None and r.uebt is None and self.darf():  # übt er schon, steht die Karte da
                    r.schreibt()
        except Exception:  # nur ein Satz: Der Aufruf selbst geht seinen Weg
            self._stelle = None


class Mitzeichner:
    """Zwischen dem Leser von Claude Code (teil, ergebnis, schluss) und dem Werkzeug-Dienst (uebernimm). Gezeichnet und gesprochen wird in einem eigenen
    Faden: Der Leser wartet nie, und der eigentliche Aufruf nur, bis ein angefangener Satz zu Ende ist."""

    def __init__(self, werkzeuge, protokoll, an=lambda: True, uhr=time.monotonic):
        self.w, self.protokoll, self.an, self.uhr = werkzeuge, protokoll, an, uhr
        self._neu = threading.Condition()
        self._e: Eingabe | None = None
        self._stelle = None  # welcher Block der Antwort das ist
        self._rufe = 0  # Aufrufe in dieser Antwort: Nur der erste darf vorgezogen werden, sonst käme die Zeichnung vor dem Klick
        self.gesprochen = False  # war in diesem Auftrag schon ein vorgezogener Schritt zu hören?

    # -- vom Leser ------------------------------------------------------------------------------------------------------------
    def beginne(self) -> None:
        """Ein neuer Auftrag."""
        self.gesprochen = False
        self._rufe = 0

    def teil(self, t: dict) -> None:
        """Ein Ereignis aus dem Strom. Ein Fehler hier heisst nur: Es wird nichts vorgezogen."""
        try:
            art = t.get("type")
            if art == "message_start":
                self._rufe = 0
                self.abbruch("nicht aufgerufen")  # der letzte Aufruf kam nie an, und Claude schreibt schon weiter
            elif art == "content_block_start" and (b := t.get("content_block") or {}).get("type") == "tool_use":
                self._rufe += 1
                self._beginnt(t.get("index"), str(b.get("name") or "").rsplit("__", 1)[-1], str(b.get("id") or ""))
            elif art == "content_block_delta" and (d := t.get("delta") or {}).get("type") == "input_json_delta" and t.get("index") == self._stelle:
                self._stueck(str(d.get("partial_json") or ""))
        except Exception as e:
            self.protokoll.schreibe("fehler_mitzeichnen", grund=repr(e)[:200])
            self.abbruch("Fehler")

    def _beginnt(self, stelle, name: str, kennung: str) -> None:
        with self._neu:
            self._stelle = None
            if name not in self._leser() or self._e is not None or self._rufe > 1:
                return
            self._stelle, self._e = stelle, Eingabe(name, kennung, self.uhr)

    def _stueck(self, text: str) -> None:
        with self._neu:
            e = self._e
            if e is None or e.ende or not text:
                return
            e.stuecke, e.letztes_t = e.stuecke + 1, self.uhr()
            e.erstes_t = e.erstes_t if e.erstes_t is not None else e.letztes_t
            if e.strom.kaputt:
                return
            try:
                e.strom.lies(text)
            except ValueError:  # Claude Code merkt es auch und lässt den Aufruf weg; bis dahin kommt nichts mehr dazu
                return
            if e.faden is None and isinstance(liste := e.lies("formen" if e.name == "zeichne" else "schritte"), list) and liste and self.an() and self.w.darf_mitzeichnen():
                mitnehmen = getattr(texte, "mitnehmen", lambda ruf: ruf)  # der Faden spricht in der Sprache dieses Satzes
                e.faden = threading.Thread(target=mitnehmen(self._lauf), args=(e,), daemon=True)
                e.faden.start()
            self._neu.notify_all()

    def ergebnis(self, kennungen) -> None:
        """Claude bekam ein Ergebnis zu diesen Aufrufen. War unserer dabei, ohne dass er hier ankam, hat Claude Code ihn abgelehnt."""
        if (e := self._e) is not None and e.kennung in kennungen:
            self.abbruch("abgelehnt")

    def abbruch(self, grund: str) -> None:
        """Der Aufruf kommt nicht mehr."""
        with self._neu:
            e, self._e, self._stelle = self._e, None, None
            if e is None:
                return
            e.ende = "abbruch"
            self._neu.notify_all()
        self._warte_auf(e)
        self._schreibe(e, grund)
        self._weg(e)

    # -- vom Werkzeug-Dienst ----------------------------------------------------------------------------------------------------
    def uebernimm(self, name: str) -> Eingabe | None:
        """Der eigentliche Aufruf ist da: was davon schon steht. Wartet, bis ein angefangener Schritt zu Ende gesprochen ist. None: nichts."""
        with self._neu:
            e, self._e, self._stelle = self._e, None, None
            if e is None:
                return None
            e.ende = "uebergabe" if e.name == name else "abbruch"
            self._neu.notify_all()
        self._warte_auf(e)
        self._schreibe(e, "" if e.name == name else "anderer Aufruf")
        if e.name != name:
            self._weg(e)
            return None
        return e if e.rohe or e.modell else None

    def steht_schon(self, name: str) -> bool:
        """Ist von dem Aufruf, der jetzt kommt, schon etwas zu sehen?"""
        e = self._e
        return e is not None and e.name == name and bool(e.rohe or e.modell)

    @staticmethod
    def _warte_auf(e: Eingabe) -> None:
        if e.faden is not None and e.faden is not threading.current_thread():
            e.faden.join()  # endet nach dem laufenden Schritt, und bei Stopp sofort (werkzeuge._sprich_einmal)

    def _weg(self, e: Eingabe) -> None:
        """Nichts Halbes bleibt stehen. Was in einer Erklärung schon gesagt ist, bleibt wie nach jeder Unterbrechung an der Tafel."""
        if e.name == "erklaere":
            self.w.lektion_ende()
        elif e.gelegt:
            self.w.nimm_vorgezogenes(e)

    def _schreibe(self, e: Eingabe, grund: str) -> None:
        """Am PC zu sehen: Kam die Eingabe in Stücken (stuecke, dauer_s), und wie viel früher stand das Erste da (vor_s)?"""
        if e.erstes_t is None:
            return
        aus = {"name": e.name, "stuecke": e.stuecke, "zeichen": e.strom.laenge, "dauer_s": round(e.letztes_t - e.erstes_t, 2), "gezeigt": len(e.rohe) + bool(e.modell)}
        if e.gezeigt_t is not None:
            aus |= {"erstes_nach_s": round(e.gezeigt_t - e.erstes_t, 2), "vor_s": round(max(self.uhr() - e.gezeigt_t, 0.0) if grund else max(e.letztes_t - e.gezeigt_t, 0.0), 2)}
        self.protokoll.schreibe("eingabe", **aus, **({"grund": grund} if grund else {}))

    # -- der Faden, der zeichnet und spricht --------------------------------------------------------------------------------------
    def _leser(self) -> dict:
        return {"zeichne": self._zeichne, "erklaere": self._erklaere}

    def _warte(self, e: Eingabe, was):
        """Bis `was` etwas gibt (nie None) oder Schluss ist. was: () -> (Ergebnis oder None, spätestens nochmals nachsehen in Sekunden)."""
        with self._neu:
            while True:
                if e.ende or self.w.stopp.is_set():
                    return None
                gibt, in_s = was()
                if gibt is not None:
                    return copy.deepcopy(gibt)  # Claude schreibt daran weiter
                self._neu.wait(0.2 if in_s is None else min(max(in_s, 0.01), 0.2))

    def _lauf(self, e: Eingabe) -> None:
        from .werkzeuge import FalscheEingabe, Gestoppt
        try:
            self._leser()[e.name](e)
        except (FalscheEingabe, Gestoppt):  # sagt der eigentliche Aufruf; bei Stopp endet der Auftrag ohnehin
            pass
        except Exception as f:
            self.protokoll.schreibe("fehler_mitzeichnen", grund=repr(f)[:200])

    def _merke(self, e: Eingabe) -> None:
        e.gezeigt_t = e.gezeigt_t if e.gezeigt_t is not None else self.uhr()
        self.w.mitgezeichnet(e.name)

    def _erklaere(self, e: Eingabe) -> None:
        while True:
            n = len(e.rohe)
            schritte = self._warte(e, lambda: (e.lies("schritte")[:n + 1] if e.strom.fertige(e.lies("schritte")) > n else None, None))
            if schritte is None:
                return
            if "titel" not in e.strom.wurzel and not e.rohe and any(f.get("form") in INHALT for f in schritte[0].get("formen") or ()):
                return  # der Titel der Tafel käme erst danach
            e.angaben = e.angaben or {k: copy.deepcopy(e.strom.wurzel.get(k)) for k in ("titel", "wo", "spur")}
            if not self.w.schon_erklaert(schritte):  # nach einem Fehler schickt Claude alles nochmals: Was er schon hörte, nicht wieder
                self._merke(e)
                self.gesprochen = True
                self.w.sinn_merken(e.strom.wurzel)
                self.w.erklaere_weiter(schritte, str(e.angaben["titel"] or ""), str(e.angaben["wo"] or ""), e.angaben["spur"] is True, n)
            e.rohe = schritte

    def _zeichne(self, e: Eingabe) -> None:
        while (was := self._warte(e, lambda: self._naechstes(e))) is not None:
            art, *daten = was
            if not e.angaben:
                e.angaben = {k: copy.deepcopy(e.strom.wurzel.get(k)) for k in ("dauer_s", "bleiben", "wo", "vorher_wischen", "spur")}
            with self.w._tafel_sperre:
                if e.davor is None and getattr(self.w, "austausch", None) is not None:
                    e.davor = self.w.austausch.schritte.bild()
                if e.ende or self.w.stopp.is_set() or not getattr(self.w, f"vorgezogen_{art}")(e, *daten):
                    return
            self._merke(e)

    def _naechstes(self, e: Eingabe) -> tuple:
        """Was jetzt zu zeichnen ist. Unter der Sperre gerufen."""
        formen = e.lies("formen") or []
        if any(isinstance(f, dict) and f.get("dazu") for f in formen):  # nur das Neue zu etwas, das dasteht: Daraus macht erst der Aufruf das Ganze (austausch.py)
            return None, None
        fertig, m = e.strom.fertige(formen), e.modell
        if m is not None and len(e.rohe) == m["stelle"]:  # es wächst noch
            form = formen[m["stelle"]]
            if fertig > m["stelle"]:
                return ("modell_fertig", form), None
            teile, warten = e.strom.fertige(form.get("teile")), m["ab"] + MODELL_TAKT_S - self.uhr()
            return (("modell", formen[:m["stelle"]], {**form, "teile": form["teile"][:teile]}), None) if teile > m["teile"] and warten <= 0 else (None, warten if teile > m["teile"] else None)
        if e.rohe and fertig > len(e.rohe):
            return ("dazu", formen[len(e.rohe):fertig]), None
        davor = len(e.rohe) or (1 if fertig and formen[0].get("form") == "tafel" else 0)
        if len(formen) <= davor or e.rohe and m is not None:  # ein zweites Modell kommt als Ganzes
            return None, None
        erste = formen[davor]
        if fertig > davor:  # ob noch etwas kommt, zeigt das nächste Zeichen; ist es die einzige, kommt der Aufruf ohnehin gleich
            return (("beginn", formen[:davor + 1]), None) if len(formen) > davor + 1 else (None, None)
        if isinstance(erste, dict) and erste.get("form") == "modell" and erste.get("text") and not {"vorlage", "ohne", "zoom", "x"} & set(erste) and (da := e.strom.fertige(erste.get("teile"))) and (da >= MODELL_AB or erste["teile"][0].get("art") == "flaeche"):  # eine Fläche sagt schon allein etwas
            return ("modell", formen[:davor], {**erste, "teile": erste["teile"][:e.strom.fertige(erste["teile"])]}), None
        return None, None
