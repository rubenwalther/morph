"""Wo Lernkarte und Schild eines Reflexes stehen, wenn das Spiel den ganzen Bildschirm füllt.

Die Seite legt beides neben das Feld (web/reflexe.js). Reicht der Platz dort nicht, meldet sie "eng", und hier wird entschieden:
- Gibt es einen anderen Bildschirm, auf dem niemand gestört wird, stehen Karte, Schild und Figur dort. Stern und Striche bleiben beim Feld, sie zeigen ja, was er tut. Die Bühne ist ein einziges Fenster und
  kann nicht an zwei Orten sein: Dafür läuft so lange eine zweite, dieselbe Seite in einem eigenen Prozess. Sie zeichnet nichts mit der Grafikkarte, damit der Reflex nicht langsamer wird, und geht wieder,
  sobald eine Weile keiner mehr übte.
- Sonst bleibt eine schmale Zeile in der Ecke, in der sich am wenigsten bewegt. Die ganze Karte kommt erst zwischen zwei Runden, oder wenn die Maus darauf geht.
Zog der Nutzer Karte oder Zeile irgendwohin, gilt das, auch beim nächsten Mal und nach einem Neustart.

Im Videomodus gibt es keine zweite Bühne: Er will in der Aufnahme sehen, was dort ist, wo er aufnimmt.
"""
from __future__ import annotations

import json
import threading
import time

import numpy as np

from .konfig import datenordner

PLATZ = "lernkarte_platz.json"  # im Ordner der Daten: wohin er sie zuletzt zog, auf dem Bildschirm mit dem Spiel und auf dem anderen
UEBERNIMMT = frozenset({"tafel", "bedienung", "skin", "aussehen", "platz"})  # was die zweite Bühne von der ersten wissen muss, um gleich auszusehen
LADEN_S, RUHE_S, STEHT_S = 12.0, 120.0, 2.5  # so lange darf sie laden; so lange nach dem letzten Reflex geht sie; so lange steht das Schild nach einem Lauf noch
BLICKE_S = (0.0, 0.35, 0.45)  # so oft sieht er nach, wo sich etwas bewegt: zusammen unter einer Sekunde, damit die Zeile gleich da ist
ECKEN = ("lu", "ru", "lo", "ro")  # links unten ...; bei gleicher Ruhe gilt die erste


def ruhigste_ecke(bilder: list[np.ndarray]) -> str:
    """In welcher Ecke des Felds bewegt sich am wenigsten? Bei gleicher Ruhe die, in der am wenigsten steht. bilder: [Zeile, Spalte, RGB], kurz nacheinander."""
    klein = [b[::3, ::3].astype(np.int16).mean(2) for b in bilder]
    hoch, breit = klein[-1].shape
    h, b = max(min(hoch // 5, 34), 2), max(min(breit // 3, 170), 2)
    stueck = {"lu": (slice(hoch - h, hoch), slice(0, b)), "ru": (slice(hoch - h, hoch), slice(breit - b, breit)), "lo": (slice(0, h), slice(0, b)), "ro": (slice(0, h), slice(breit - b, breit))}

    def unruhe(e: str) -> float:
        teile = [q[stueck[e]] for q in klein]
        bewegt = sum(float((np.abs(x - y) > 14).mean()) for x, y in zip(teile, teile[1:]))
        return round(bewegt, 3) + 0.05 * round(float((np.abs(np.diff(teile[-1], axis=1)) > 14).mean()), 2)
    return min(ECKEN, key=unruhe)


def lies_platz(d) -> dict | None:
    """{"wo": [Anteil quer, Anteil hoch], "schmal": ...} aus einer Meldung der Seite oder der Datei; None: Unsinn."""
    wo = d.get("wo") if isinstance(d, dict) else None
    if not isinstance(wo, list) or len(wo) != 2 or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in wo):
        return None
    return {"wo": [round(float(v), 4) for v in wo], "schmal": d.get("schmal") is True}


class Reflexkarte:
    """d: das Hauptprogramm. Alles, was die Bühne von einem Reflex bekommt, geht hier durch (reflexzeichen.py)."""

    def __init__(self, d, baue=None, schlafe=time.sleep):
        self.d, self._baue, self._schlafe = d, baue or self._neue, schlafe
        self.neben = None  # die zweite Bühne, solange es sie braucht
        self.drueben = False  # stehen Karte und Schild gerade dort?
        self._still = False  # dort, aber so lange nicht zu sehen (_karte_geht_vor)
        self._sperre = threading.RLock()
        self._lauf, self._letzte = 0, {}  # der wievielte; und was die zweite Bühne wissen muss, wenn sie mittendrin dazukommt
        self._kasten, self._ecke = None, ("", None)  # das Feld; die ruhigste Ecke dieses Felds
        self._zu_um, self._zuletzt = None, -1e9
        self._sucht = False
        self.platz = self._gemerkt()

    # -- vom Reflex --
    def sende(self, b: dict) -> None:
        was, neu = b.get("was"), b.get("was") in ("uebt", "laeuft")
        with self._sperre:
            if neu:
                self._lauf, self._letzte, self._zu_um = self._lauf + 1, {was: b}, None
                if b.get("meidet") != self._kasten:
                    self._kasten, self._ecke = b.get("meidet"), ("", None)
            elif was in ("stand", "versuch") and self._letzte:
                self._letzte[was] = b
            elif was == "ende":
                self._zu_um = time.monotonic() + STEHT_S
            elif was in ("weg", "kann"):
                self._letzte = {}
                self._wieder_hier()
            self._zuletzt = time.monotonic()
            self.d.buehne.sende(b)
            if self.drueben and was != "hand":
                self.neben.sende(self._fuer_drueben(b))

    @staticmethod
    def _fuer_drueben(b: dict) -> dict:
        return {**b, "meidet": None, "ohneFlug": True}

    # -- von der Seite --
    def gemeldet(self, wo: str, d: dict) -> None:
        """Aus dem Leser der Bühne ("hier") oder der zweiten ("drueben"): Es ist zu eng, oder er zog die Karte weg. Hält den Leser nie auf."""
        if (platz := lies_platz(d)) is not None:
            self.platz = {**self.platz, wo: platz}
            self.d.protokoll.schreibe("lernkarte_gezogen", wo=wo, schmal=platz["schmal"])
            self._sag_platz(wo)
            try:
                (datenordner() / PLATZ).write_text(json.dumps(self.platz), encoding="utf-8")
            except OSError:  # gilt trotzdem bis zum Beenden
                pass
        elif d.get("eng") is True and wo == "hier" and not self._sucht:
            self._sucht = True
            threading.Thread(target=self._suche, args=(self._lauf,), daemon=True, name="reflexkarte").start()

    def _suche(self, lauf: int) -> None:
        try:
            kasten = self._kasten
            schirm = self._anderer(kasten)  # nie unter der Sperre: Dort wartete der Reflex mit
            da = self.neben is not None and self.neben.lebt() and not self.neben.fehlt()
            if schirm is None or not da:  # die Zeile steht, bis die zweite Bühne geladen ist
                self._sag_ecke(kasten)
            if schirm is not None:
                self._hinueber(schirm, lauf)
        except Exception as e:  # noqa: BLE001  nur, wo etwas steht: Der Reflex läuft weiter
            self.d.protokoll.schreibe("fehler", name="reflexkarte", grund=repr(e)[:200])
        finally:
            self._sucht = False

    # -- die ruhigste Ecke --
    def _sag_ecke(self, kasten) -> None:
        if not self._ecke[0] and kasten:
            bilder = []
            for s in BLICKE_S:
                if s:
                    self._schlafe(s)
                try:
                    bilder.append(self.d.augen.schau(kasten))
                except (OSError, AttributeError):  # gerade nicht: dann mit weniger
                    pass
            self._ecke = (ruhigste_ecke(bilder) if bilder and all(b.shape == bilder[0].shape for b in bilder) else ECKEN[0], kasten)
        self.d.buehne.sende({"art": "reflex", "was": "ecke", "ecke": self._ecke[0] or ECKEN[0]})

    # -- der andere Bildschirm --
    def _anderer(self, k) -> tuple | None:
        """Der andere Bildschirm (links, oben, breite, hoehe), wenn er dort niemanden stört."""
        from . import ordnen
        w = self.d.werkzeuge
        if not k or getattr(getattr(self.d, "vorhang", None), "an", False) or len(alle := w._alle()) < 2:
            return None
        monitore = w._monitore(alle)
        i = w._anderer(monitore, ordnen.schirm_von(monitore, (k[0] + k[2]) // 2, (k[1] + k[3]) // 2))
        return tuple(alle[i]) if i is not None else None

    def _neue(self):
        from .buehne import Buehne
        return Buehne(True, self.d.protokoll, hueten=False, dreid="aus")

    def _hinueber(self, schirm: tuple, lauf: int) -> None:
        n = self.neben
        if n is None or not n.lebt():
            n = self._baue()
            n.bei_klick, n.bei_reflexkarte = self._geklickt, (lambda d: self.gemeldet("drueben", d))
            n.bei_pid = getattr(self.d.buehne, "bei_pid", n.bei_pid)
            self.neben = n
            for b in self.d.buehne._bekannt():
                if b["art"] in UEBERNIMMT:
                    n.sende(b)
            self._sag_platz("drueben")
        self._dort = tuple(schirm[:2])
        n.sende(dict(zip(("art", "links", "oben", "breite", "hoehe"), ("schirm", *schirm))))
        n.sende({"art": "zustand", "zustand": "acting"})
        n.sende({"art": "leihe", "an": bool(self.d.werkzeuge.weggeschickt())})  # wen man wegschickte, der bleibt weg: Dann steht dort nur die Karte
        bis = time.monotonic() + LADEN_S
        while n.fehlt():
            if time.monotonic() > bis or not n.lebt():
                self.d.protokoll.schreibe("reflex_zeichen", was="uebt", fehlt=["Karte"], grund="zweite Bühne kam nicht")
                return
            self._schlafe(0.05)
        with self._sperre:
            if not self._letzte or self._zu_um is not None:  # inzwischen ist er fertig
                return
            for b in self._letzte.values():
                n.sende(self._fuer_drueben(b))
            self._still = self._karte_geht_vor()
            n.sende({"art": "schlaf", "an": self._still})
            self.d.buehne.sende({"art": "reflex", "was": "drueben", "an": True})
            self.drueben = True
            self.d.buehne.bei_figur = self._figur  # was er tut und sagt, zeigt die Figur von jetzt an dort: Sonst dächte die eine, und die andere stünde nur da
            self.d.protokoll.schreibe("reflexkarte", wo="anderer Bildschirm")

    def _figur(self, b: dict) -> None:
        """Aus Buehne.sende, von jedem Faden: nur weiterreichen."""
        if self.drueben and self.neben is not None:
            self.neben.sende(b)

    def _karte_geht_vor(self) -> bool:
        """Wartet auf demselben Bildschirm eine Karte der ersten Bühne auf eine Antwort? Dann ist die zweite so lange nicht zu sehen: Sie weiss nichts von dieser Karte, und welches der beiden Fenster oben
        liegt, entscheidet nur, welches zuletzt umzog. Steht nicht fest, wo sie liegen, heisst es ja."""
        if not getattr(self.d.buehne, "karte_offen", False):
            return False
        hier, dort = (s and (s.get("links"), s.get("oben")) for s in (getattr(b, "schirm", None) for b in (self.d.buehne, self.neben)))
        return not hier or not dort or hier == dort

    _dort: tuple = (0, 0)  # die Ecke des anderen Bildschirms

    def _geklickt(self, k: dict) -> None:
        """Auf der zweiten Bühne. Zieht er die Figur dort, gilt ihr Platz für jenen Bildschirm. Über die Kante geht sie nicht: Dort liegt die erste Bühne mit den Strichen, und die bleibt beim Spiel."""
        if k.get("was") != "hinueber":
            self.d.bedienung.nimm({**k, "auf": self._dort} if k.get("was") == "platz" else k)

    def _wieder_hier(self) -> None:
        """Unter der Sperre: Karte und Schild sind weg, die Figur ist wieder dort, wo sie war."""
        self._zu_um = None
        if self.drueben:
            self.drueben, self.d.buehne.bei_figur = False, None
            self.neben.sende({"art": "sage", "text": ""})
            self.neben.sende({"art": "reflex", "was": "weg"})
            self.neben.sende({"art": "schlaf", "an": True})
            self.d.buehne.sende({"art": "reflex", "was": "drueben", "an": False})

    # -- merken, aufräumen --
    def _gemerkt(self) -> dict:
        try:
            d = json.loads((datenordner() / PLATZ).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {wo: p for wo in ("hier", "drueben") if isinstance(d, dict) and (p := lies_platz(d.get(wo))) is not None}

    def _sag_platz(self, wo: str) -> None:
        ziel = self.d.buehne if wo == "hier" else self.neben
        if ziel is not None and wo in self.platz:
            ziel.sende({"art": "reflexplatz", **self.platz[wo]})

    def anfang(self) -> None:
        """Beim Start: wohin er sie beim letzten Mal zog."""
        self._sag_platz("hier")

    @property
    def pids(self) -> set[int]:
        """Auch dieses Fenster gehört Morph: Es steht in keiner Liste und auf keinem Bild."""
        return self.neben.pid if self.neben is not None else set()

    def pruefe(self) -> None:
        """Aus der Tastenschleife. Braucht es sie nicht mehr, sind das zwei Vergleiche."""
        if self._zu_um is not None and time.monotonic() > self._zu_um:
            with self._sperre:
                if self._zu_um is not None:
                    self._wieder_hier()
        if self.drueben and self._karte_geht_vor() != self._still:
            with self._sperre:
                if self.drueben:
                    self._still = not self._still
                    self.neben.sende({"art": "schlaf", "an": self._still})
        if self.neben is not None and not self.drueben and not self._sucht and not self._letzte and time.monotonic() - self._zuletzt > RUHE_S:
            self.ende()

    def ende(self) -> None:
        n, self.neben, self.drueben = self.neben, None, False
        if n is not None:
            threading.Thread(target=n.ende, daemon=True).start()
