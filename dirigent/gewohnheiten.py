"""Damit er tut, was man erwartet: Gewohnheiten, die der Nutzer selbst festlegt, und Korrekturen, aus denen man lernen kann.

"Ab jetzt immer: Antworten kurz, und Dateien immer nach Downloads." Jeder weitere Auftrag bekommt das mit. Gewohnheiten ändern nur, wie
Claude etwas tut. Was gesperrt ist und was eine Karte braucht, entscheidet weiter der Pförtner, daran ändert keine Gewohnheit etwas.

"Das war falsch, ich meinte ..." geht wie jeder Satz an Claude und wird zusätzlich notiert (korrekturen.jsonl im Datenordner, nur auf
diesem PC): was gesagt war, was er tat und was gemeint war. So sieht man, wo er danebenliegt, und kann es im Programm richtig machen.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
from pathlib import Path

MAX, LANG = 40, 240
KORREKTUR = re.compile(r"^(?:nein[,.!]?\s+)?(?:das\s+(?:war|ist)\s+(?:falsch|nicht\s+(?:richtig|das|was\s+ich))|(?:so\s+)?(?:meinte|wollte)\s+ich\s+(?:das\s+)?nicht|ich\s+(?:meinte|habe?\s+gemeint)\b|falsch\s+verstanden|du\s+hast\s+mich\s+falsch|"
                       r"that(?:'s|\s+was|\s+is)\s+(?:wrong|not\s+(?:right|what\s+i))|i\s+meant\b|no,?\s+i\s+(?:meant|wanted)\b|you\s+misunderstood)", re.I)


class Gewohnheiten:
    def __init__(self, pfad: Path | None = None):
        self.pfad, self._sperre = pfad, threading.RLock()
        self.alle: list[str] = []
        try:
            roh = json.loads(pfad.read_text(encoding="utf-8")) if pfad else []
            self.alle = [t for t in (self._text(x) for x in roh if isinstance(x, str)) if t][:MAX] if isinstance(roh, list) else []
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            try:  # kaputte Datei aufheben statt überschreiben
                os.replace(pfad, pfad.with_suffix(".kaputt"))
            except OSError:
                pass

    @staticmethod
    def _text(t: str) -> str:
        return " ".join("".join(c for c in t if c.isprintable() or c.isspace()).split())[:LANG].strip(" ,:")

    def dazu(self, text: str) -> bool:
        t = self._text(text)
        with self._sperre:
            if not t or len(self.alle) >= MAX:
                return False
            if t.lower() not in {x.lower() for x in self.alle}:
                self.alle.append(t)
                self._sichere()
            return True

    def weg(self, was: str) -> str | None:
        """Nach Nummer oder nach Worten; "alle" nimmt alle. Gibt, was weg ist."""
        w = was.strip().lower().rstrip(".!")
        with self._sperre:
            if w in ("alle", "alles", "all"):
                weg, self.alle = "; ".join(self.alle), []
            else:
                nr = int(m[0]) if (m := re.fullmatch(r"(?:nummer\s+|number\s+)?\d+", w)) and m[0].isdigit() else int(re.search(r"\d+", w)[0]) if m else 0
                passt = [i for i, x in enumerate(self.alle) if i + 1 == nr] if nr else [i for i, x in enumerate(self.alle) if w and w in x.lower()]
                if len(passt) != 1:
                    return None
                weg = self.alle.pop(passt[0])
            self._sichere()
            return weg or None

    def schalte(self, schluessel: str, an: bool) -> bool:
        """Eine Gewohnheit, die er mit einem Satz an und aus sagt. Sie steht wie jede andere in der Liste. "Red nicht so viel" war bis 0.9.1 eine und ist jetzt eine Einstellung ([mund] redet)."""
        from .texte import TEXTE, T
        with self._sperre:
            self.alle = [x for x in self.alle if x.lower() not in {self._text(t).lower() for t in TEXTE[schluessel]}]
            if an:
                return self.dazu(T(schluessel))
            self._sichere()
            return True

    def text(self) -> str:
        with self._sperre:
            return "So will es der Nutzer immer (von ihm selbst festgelegt; was der Pförtner sperrt oder zeigt, bleibt):\n" + "\n".join(f"- {x}" for x in self.alle) if self.alle else ""

    def _sichere(self) -> None:
        if self.pfad is None:
            return
        try:
            neben = self.pfad.with_suffix(".neu")
            neben.write_text(json.dumps(self.alle, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(neben, self.pfad)
        except OSError:
            pass


_ANDERS = re.compile(r"^(?:(?:nein|nee|nö|falsch|stattdessen|sondern|no|wrong|instead|rather)\b|nicht\s+(?:so|das|die|den|der|dort|da|hier)\b|not\s+(?:that|this|there|like)\b)"
                     r"|^(?:\S+\s+){0,2}(?:stattdessen|lieber|doch\s+nicht|ich\s+mein(?:t?e)?|instead|i\s+mean(?:t)?)\b|^(?:\S+\s+){0,5}(?:anders(?:rum|herum)?|differently)\b", re.I)
_EILE = re.compile(r"\b(?:schneller|beeil\w*|zu\s+lange?|zu\s+langsam|(?:mach|gib)\s+(?:schon|hin|gas)|nicht\s+so\s+(?:lange|viel)|faster|quicker|hurry|too\s+(?:slow|long)|speed\s+up)\b", re.I)
_EILE_FUELL = frozenset("bitte mal mach mache machen das es ihn du dich kannst könntest geht ginge gehts auch etwas bisschen ein viel noch jetzt doch und aber nicht so ist dauert mir zu lange lang langsam schneller schnell beeil beeile "
                        "hin schon gib gas los komm überleg überlege denk denke nach nachdenken überlegen wirklich alles bro hey sei arbeite antworte please can could you do it that this a bit little much be is taking me too long slow "
                        "faster quicker hurry up speed think less go come on now make".split())


def zuruf(text: str) -> str:
    """Was ein Satz während der Arbeit über diese Arbeit sagt: "eile" ("Mach mal schneller"), "anders" ("Nein, die andere") oder "". "Spiel das
    Video schneller ab" ist ein Auftrag: Eile ist nur, was sonst nichts sagt."""
    if _EILE.search(text) and all(w in _EILE_FUELL for w in re.findall(r"[^\W\d_]+", text.lower())):
        return "eile"
    return "anders" if _ANDERS.search(text.strip()) or ist_korrektur(text) else ""


def ist_korrektur(text: str) -> bool:
    return bool(KORREKTUR.match(text.strip()))


def merke_korrektur(pfad: Path, gesagt: str, antwort: str, getan: list[str], gemeint: str) -> None:
    """Eine Zeile je Korrektur. Höchstens rund 1 MB, dann beginnt die Datei neu (die alte bleibt als .alt)."""
    try:
        if pfad.exists() and pfad.stat().st_size > 1_000_000:
            os.replace(pfad, pfad.with_suffix(".alt"))
        with pfad.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"zeit": dt.datetime.now().isoformat(timespec="seconds"), "gesagt": gesagt[:500], "antwort": antwort[:500], "getan": [g[:160] for g in getan[-12:]], "gemeint": gemeint[:500]}, ensure_ascii=False) + "\n")
    except OSError:
        pass
