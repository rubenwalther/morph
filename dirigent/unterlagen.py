"""Unterlagen, ohne dass man etwas einschalten muss: "Was steht in meinen Numerik-Unterlagen zur QR-Zerlegung?"

Welche Ordner der Nutzer schon einmal bestätigt hat, und wie er sie nennt (unterlagen.json im Datenordner, nur auf diesem PC). Beim ersten Mal fragt Morph
"Meinen Sie den Ordner Numerik?" und braucht für das Ja die Sprechtaste, denn danach liest er die Dateien und gibt Teile davon an Claude. Von da an genügt
der Satz. "Vergiss den Ordner Numerik" nimmt es zurück.

Er bleibt für die Folgefragen dabei und lässt von selbst los: Ob ein Satz noch zum Stoff gehört, entscheiden der Satz (absicht.fragt_weiter) und die Wörter,
die in den Unterlagen vorkommen. Ein Auftrag dazwischen ("Schreib Tim, ich komme später") bekommt nichts davon mit. Wer "Ordner-Modus" sagt, bekommt ihn
wie immer: Dann gilt der Ordner, bis man ihn ausschaltet. Lesen und suchen kann ordner.py.
"""
from __future__ import annotations

import difflib
import json
import threading
import time
from pathlib import Path

from .absicht import fragt_weiter, stoff
from .konfig import _schreibe_ganz
from .ordner import _marken, _worte
from .tempo import art_von

HOECHSTENS = 40
LOS_NACH_S = 1200.0  # so lange nach der letzten Frage dazu lässt er ihn los
WEISS_NOCH_S = 7200.0  # so lange weiss Claude danach noch, dass er ihn geladen hatte
ANDERES_MAX = 3  # und nach so vielen Aufträgen hintereinander, in denen es um etwas anderes ging
HAEUFIG = 0.4  # ein Wort, das auf so vielen Seiten steht, sagt nichts darüber, worum es geht
FRAGEWOERTER = frozenset(_marken("steht stehen unterlagen unterlage skript script folien sagen sagt erklär erkläre zeig frag such suche find lern lerne gibt heisst bedeutet genau beispiel nochmal nochmals macht machen tut geht funktioniert braucht brauche kommt eigentlich "
                                 "what say says documents notes slides find look tell show learn does do mean example again work works need"))


def passt(name: str, pfad: Path) -> bool:
    """Heisst dieser Ordner so, wie der Nutzer sagt? "Analysis zwei" ist "Analysis II". Nur Ähnliches zählt nicht: Sonst fragte er bei einem gewöhnlichen Auftrag
    nach irgendeinem Ordner."""
    soll, ist, eltern = _worte(name), _worte(pfad.name), _worte(pfad.parent.name)
    if not soll or not ist:
        return False
    return all(w in ist + eltern for w in soll) and any(w in ist for w in soll) or difflib.SequenceMatcher(None, "".join(soll), "".join(ist)).ratio() >= 0.82


class Unterlagen:
    def __init__(self, pfad: Path | None = None, uhr=time.monotonic, jetzt=time.time):
        self.pfad, self.uhr, self.jetzt = pfad, uhr, jetzt
        self._sperre = threading.RLock()  # für alles unten; nie, während er die Platte fragt: Ein getrenntes Netzlaufwerk antwortet unter Windows bis zu einer Minute nicht
        self._gefragt: set[str] = set()  # diese Pfade fragt gerade noch ein Faden (erreichbar)
        self.alle: list[dict] = []  # {"pfad", "namen": [...], "zuletzt"}
        self._lade()
        self.von_selbst = False  # gilt der offene Ordner nur, solange es um ihn geht? False: Der Nutzer hat ihn ausdrücklich eingeschaltet
        self.auf_zeit = False  # Claude lud ihn, in welchen Worten es der Nutzer auch wollte: Er steht bei jeder Frage dabei, aber nur, solange er noch gebraucht wird
        self._weggelegt = ("", -1e9)
        self._benutzt, self._anderes = 0.0, 0
        self.frage = ""  # die letzte Frage dazu: "Und warum?" sucht damit weiter

    # -- was er schon kennt -----------------------------------------------------------------------------------------------------
    def merke(self, name: str, pfad: Path) -> None:
        """Der Nutzer hat diesen Ordner bestätigt."""
        n, p = " ".join(_worte(name)), str(pfad)
        with self._sperre:
            da = next((o for o in self.alle if o["pfad"] == p), None)
            if da is None:
                da = {"pfad": p, "namen": [], "zuletzt": 0.0}
                self.alle = [*self.alle, da][-HOECHSTENS:]
            for o in self.alle:  # derselbe Name meint ab jetzt diesen
                o["namen"] = [x for x in o["namen"] if x != n or o is da]
            da["namen"], da["zuletzt"] = list(dict.fromkeys([*da["namen"], *([n] if n else [])]))[-8:], self.jetzt()
            self._sichere()

    def kennt(self, name: str) -> Path | None:
        """Der bestätigte Ordner, den er so nennt; None, wenn keiner oder mehrere passen. Nur, was er sich gemerkt hat: Ob es ihn noch gibt, sagt erreichbar()."""
        soll = _worte(name)
        if not soll:
            return None
        with self._sperre:
            genau = [o for o in self.alle if " ".join(soll) in o["namen"] or _worte(Path(o["pfad"]).name) == soll]
            treffer = genau or [o for o in self.alle if set(soll) <= set(_worte(Path(o["pfad"]).name)) or any(set(soll) <= set(n.split()) for n in o["namen"])]
            pfade = list(dict.fromkeys(o["pfad"] for o in treffer))
        return Path(pfade[0]) if len(pfade) == 1 else None

    def erreichbar(self, pfad: Path, frist_s: float = 1.0) -> bool | None:
        """Gibt es den Ordner jetzt? None: Das Laufwerk antwortet nicht. Gefragt wird in einem eigenen Faden, und für einen Pfad, der noch hängt, kein zweites Mal."""
        p, antwort, da = str(pfad), [], threading.Event()
        with self._sperre:
            if p in self._gefragt:
                return None
            self._gefragt.add(p)

        def frage() -> None:
            try:
                antwort.append(pfad.is_dir())
            except OSError:
                antwort.append(False)
            with self._sperre:
                self._gefragt.discard(p)
            da.set()
        threading.Thread(target=frage, daemon=True, name="unterlagen").start()
        return antwort[0] if da.wait(frist_s) else None

    def verschwunden(self, pfad: Path) -> None:
        """Den Ordner gibt es sicher nicht mehr: Sein Name meint dann nichts mehr, und beim nächsten Mal fragt er neu."""
        with self._sperre:
            self.alle = [o for o in self.alle if o["pfad"] != str(pfad)]
            self._sichere()

    def kennt_ordner(self, pfad: Path) -> bool:
        with self._sperre:
            return any(o["pfad"] == str(pfad) for o in self.alle)

    def namen(self, hoechstens: int = 3) -> list[str]:
        """Die zuletzt benutzten, wie der Nutzer sie nennt oder wie sie heissen."""
        with self._sperre:
            return [Path(o["pfad"]).name for o in sorted(self.alle, key=lambda o: -o["zuletzt"])[:hoechstens]]

    def aus_titel(self, titel: str) -> Path | None:
        """Ist vorn etwas offen, das nach einem dieser Ordner heisst ("Analysis II Skript.pdf")?"""
        t = set(_worte(titel))
        with self._sperre:
            treffer = {o["pfad"] for o in self.alle if (w := set(_worte(Path(o["pfad"]).name))) and w <= t}
        return Path(next(iter(treffer))) if len(treffer) == 1 else None

    def vergiss(self, name: str) -> str:
        """Gibt den Namen des vergessenen Ordners oder ""."""
        soll = set(_worte(name))
        with self._sperre:
            weg = [o for o in self.alle if soll and (soll <= set(_worte(Path(o["pfad"]).name)) or any(soll <= set(n.split()) for n in o["namen"]))]
            if len(weg) != 1:
                return ""
            self.alle, self._weggelegt = [o for o in self.alle if o is not weg[0]], ("", -1e9)
            self._sichere()
            return Path(weg[0]["pfad"]).name

    # -- dabeibleiben und loslassen --------------------------------------------------------------------------------------------------
    def benutzt(self, frage: str = "") -> None:
        with self._sperre:
            self._benutzt, self._anderes = self.uhr(), 0
            self.frage = frage or self.frage

    def gehoert_dazu(self, text: str, ordner) -> bool:
        """Geht dieser Satz noch um den Stoff des offenen Ordners? Nur Nachschlagen in den schon gelesenen Wörtern, also sofort."""
        if stoff(text) is not None:
            return True
        if art_von(text) == "leicht" or not (wie := fragt_weiter(text)):
            return False
        worte = [m for m in dict.fromkeys(_marken(text)) if m not in FRAGEWOERTER]
        if not worte:
            return wie == "anschluss"
        with ordner._sperre:
            seiten, vor = max(len(ordner.seiten), 1), ordner._vorkommen
            haeufig = {w: vor.get(w) or (sum(n for v, n in vor.items() if v.startswith(w)) if len(w) >= 5 else 0) for w in worte}
        da = [w for w, n in haeufig.items() if n]
        if len(da) == len(worte):  # auch "Was ist eine Matrix?", obwohl das Wort auf jeder Seite steht
            return True
        return len(da) > len(worte) / 2 and any(n <= max(HAEUFIG * seiten, 3) for w, n in haeufig.items() if n)

    def los(self, text: str, gehoert_dazu: bool) -> bool:
        """Nach jedem Satz: Soll er den Ordner jetzt ganz loslassen? Ein leichter Handgriff dazwischen zählt nicht."""
        with self._sperre:
            if gehoert_dazu:
                self.benutzt()
                return False
            if not self.von_selbst:
                return self.abgelaufen()
            self._anderes += art_von(text) != "leicht"
            return self._anderes >= ANDERES_MAX or self.abgelaufen()

    def abgelaufen(self) -> bool:
        with self._sperre:
            return (self.von_selbst or self.auf_zeit) and self.uhr() - self._benutzt > LOS_NACH_S

    def leg_weg(self, name: str) -> None:
        """Er lässt ihn los. Hatte Claude ihn geladen, weiss er noch eine Weile, dass es ihn gab: Dann genügt jede Frage daraus, in welchen Worten auch immer, und er holt ihn wieder."""
        with self._sperre:
            self._weggelegt = (name, self.uhr()) if self.auf_zeit else ("", -1e9)
            self.von_selbst = self.auf_zeit = False

    def weggelegt_text(self) -> str:
        with self._sperre:
            name, wann = self._weggelegt
        return f"Vorhin war sein Ordner '{name}' geladen, jetzt ist er weggelegt. Will er etwas daraus, laden Sie ihn wieder (`ordner`, tu: laden); sonst lassen Sie es weg." if name and self.uhr() - wann < WEISS_NOCH_S else ""

    # -- Datei -----------------------------------------------------------------------------------------------------------------------
    def _lade(self) -> None:
        try:
            roh = json.loads(self.pfad.read_text(encoding="utf-8")) if self.pfad else []
        except (OSError, ValueError):  # fehlt oder kaputt: Er fragt einfach wieder
            roh = []
        for o in roh if isinstance(roh, list) else []:
            if isinstance(o, dict) and isinstance(o.get("pfad"), str) and isinstance(o.get("namen"), list):
                self.alle.append({"pfad": o["pfad"], "namen": [str(n) for n in o["namen"]][:8], "zuletzt": float(o["zuletzt"]) if isinstance(o.get("zuletzt"), (int, float)) else 0.0})
        self.alle = self.alle[-HOECHSTENS:]

    def _sichere(self) -> None:
        if self.pfad is None:
            return
        try:
            _schreibe_ganz(self.pfad, json.dumps(self.alle, ensure_ascii=False, indent=1))
        except OSError:
            pass  # gilt trotzdem bis zum Beenden
