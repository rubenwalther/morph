"""Bildschirmfotos. Gesperrte Fenster werden schwarz, bevor das Bild den PC verlässt."""
from __future__ import annotations

import contextlib
import io
import time
from types import SimpleNamespace

from .koordinaten import BILD_TOKENS, Abbild, resized_size
from .pfoertner import IMMER_GESPERRT, gesperrt
from .videomodus import KeinErsatz

FOTO_LINIE = (63, 227, 204)  # Farbe der Linie um den Grund bei einem Foto seiner Zeichnungen (web/buehne.css .fotolinie)
GRUND_S = 0.6  # so lange wartet er höchstens, bis dieser Grund auf dem Foto zu sehen ist
DAUERHOST_S = 30.0  # so lange gilt ein bildschirmgrosses Fenster von TextInputHost als offener Verlauf der Zwischenablage


def schwarze_flaechen(fenster, abbild: Abbild, regeln) -> list[tuple[int, int, int, int]]:
    """Rechtecke im Bild für alle gesperrten, nicht minimierten Fenster, auch wenn sie halb verdeckt sind."""
    aus = []
    for f in fenster:
        if f.klein or not gesperrt(f.prozess, f.titel, regeln):
            continue
        l, o = max(f.links, abbild.links), max(f.oben, abbild.oben)
        r, u = min(f.rechts, abbild.links + abbild.breite), min(f.unten, abbild.oben + abbild.hoehe)
        if r > l and u > o:
            (x0, y0), (x1, y1) = abbild.zum_bild(l, o), abbild.zum_bild(r, u)
            aus.append((max(x0 - 2, 0), max(y0 - 2, 0), x1 + 2, y1 + 2))
    return aus


def grund_da(bgra, breite: int, hoehe: int, rand: int = 0) -> bool:
    """Liegt die Linie um das ganze Foto? Nur dann ist auch der deckende Grund unter der Zeichnung schon gemalt, und vom Bildschirm schimmert nichts
    durch. Geprüft wird an sieben Stellen je Seite; eine darf fehlen (ein fremdes Fenster darüber). Bei 125 oder 150 Prozent Skalierung ist die Linie an
    ihren Rändern weich, darum zählt jedes der vier äussersten Pixel.
    Auf die genaue Farbe ist kein Verlass: Mit einem Farbprofil oder HDR kommt sie verschoben aufs Foto. Darum gilt, was eine Linie ausmacht: rundum dieselbe
    Farbe, mint wie FOTO_LINIE (Grün vor Blau, Rot deutlich dahinter), und gleich innerhalb davon (rand Pixel tief) eine andere. So ist auch ein türkiser
    Hintergrund, auf dem noch gar nichts gemalt ist, keine Linie."""
    if breite < 12 or hoehe < 12:
        return False

    def farbe(x: int, y: int) -> tuple[int, int, int]:
        i = (y * breite + x) * 4
        return bgra[i + 2], bgra[i + 1], bgra[i]

    def gleich(a, b, weit: int) -> bool:
        return all(abs(p - q) <= weit for p, q in zip(a, b))
    anteile = [n / 8 for n in range(1, 8)]
    seiten = (lambda a, i: (int(breite * a), i), lambda a, i: (int(breite * a), hoehe - 1 - i), lambda a, i: (i, int(hoehe * a)), lambda a, i: (breite - 1 - i, int(hoehe * a)))
    aussen = [[max((farbe(*wo(a, i)) for i in range(4)), key=lambda f: f[1] - f[0]) for a in anteile] for wo in seiten]  # je Stelle das mintigste Pixel
    linie = tuple(sorted(f[k] for seite in aussen for f in seite)[14] for k in range(3))
    if linie[1] - linie[0] < 60 or linie[2] - linie[0] < 40 or linie[2] > linie[1] + 15 or any(sum(gleich(f, linie, 30) for f in seite) < 6 for seite in aussen):
        return False
    tief = min(max(rand, 5), min(breite, hoehe) // 2 - 1)
    return all(sum(not gleich(farbe(*wo(a, tief)), linie, 40) for a in anteile) >= 5 for wo in seiten)


def stichprobe(bgra):
    """Jedes 397. Byte des Rohbilds, wie bei ruhe(): billig und trifft fast jede sichtbare Änderung."""
    import numpy as np
    return np.frombuffer(bgra, np.uint8)[::397].astype(np.int16)


VERDECKT = -999  # in einer Stichprobe: Hier stand im Videomodus die Bühne, das zählt nicht


def ohne_buehne(probe, decke, groesse, ecke):
    """Dieselbe Stichprobe (stichprobe, Schritt 397), wo die Bühne nicht steht; decke None: Sie ist gar nicht auf dem Bild."""
    if decke is not None:
        import numpy as np
        try:
            probe[decke.nur_maske((groesse[1], groesse[0]), ecke).reshape(-1)[np.arange(0, groesse[0] * groesse[1] * 4, 397) // 4]] = VERDECKT
        except KeinErsatz:  # sie antwortet mittendrin nicht mehr: Dann gilt dieser Blick nie als gleich
            probe[:] = VERDECKT
    return probe


def gleich(a, b) -> bool:
    """Sind zwei Stichproben dasselbe Bild? Verdecktes zählt nicht; ist fast alles verdeckt, weiss es niemand."""
    import numpy as np
    if len(a) != len(b):
        return False
    zaehlt = (a != VERDECKT) & (b != VERDECKT)
    return zaehlt.mean() > 0.5 and bool((np.abs(a - b)[zaehlt] > 12).mean() < 0.002)


def fensterlage(fenster) -> tuple:
    """Alle Fenster samt Titel, Lage und Reihenfolge: Ändert sich davon etwas, ist ein vorab gemachtes Bild veraltet (auch
    seine Schwärzung)."""
    return tuple((getattr(f, "hwnd", 0), f.prozess, f.titel, f.links, f.oben, f.rechts, f.unten, f.klein) for f in fenster)


def _schwarz_anteil(stueck) -> dict:
    """Wie viel davon ganz schwarz ist und auf welcher Seite, für das Protokoll. Ein Video oder ein Fenster, das sich nicht aufnehmen lässt, gibt Windows schwarz zurück: Dann ist die Lupe zur Hälfte schwarz, und niemand wüsste, warum."""
    import numpy as np
    leer = np.asarray(stueck.convert("RGB")).max(axis=2) == 0
    b = max(leer.shape[1] // 2, 1)
    return {"ganz": round(float(leer.mean()), 2), "links": round(float(leer[:, :b].mean()), 2), "rechts": round(float(leer[:, b:].mean()), 2) if leer.shape[1] > 1 else 0.0}


class Augen:
    uhr = staticmethod(time.monotonic)
    bleibt = staticmethod(lambda: None)  # von den Werkzeugen (schirme.bleibt_auf): der Bildschirm des letzten Auftrags, solange die Maus nichts Neues sagt
    _host_seit: dict = {}  # hwnd von TextInputHost -> seit wann bildschirmgross; nie verändert, nur ersetzt

    def __init__(self, hole_fenster, regeln, hole_cursor):
        import mss
        self._mss, self.hole_fenster, self.regeln, self.hole_cursor = mss, hole_fenster, regeln, hole_cursor
        try:
            self._host_am_anfang(hole_fenster())
        except Exception:  # nur ein Hinweis, was schon da war
            pass
        self.nummer: int | None = None
        self.bild_tokens = BILD_TOKENS  # [gehirn] bild_tokens: kleinere Bilder, weniger Tokens und Zeit
        # Um jedes Foto (auch Vergleich und Warten auf Ruhe): im Videomodus blendet das die Bühne dafür aus (videomodus.Vorhang)
        self.vorhang = lambda wofuer="bild": contextlib.nullcontext()
        self.vorzeigen = None  # das Gegenstück, für ein Foto MIT Bühne (videomodus.Vorhang.mit_buehne)
        # [augen] bildschirm: "maus" (wie bisher), "haupt", "links", "rechts" oder eine
        # Nummer; das Hauptprogramm setzt hier, was gerade gilt. Aufgelöst wird bei jedem Auftrag neu, über die Lage der Monitore.
        self.wahl = lambda: "maus"

    # -- Das Rohbild ---------------------------------------------------------------------------------------------------------
    def _roh(self, s, flaeche: dict, wofuer: str, fenster=None):
        """Dieses Stück Bildschirm, nie mit der Bühne darauf: Gewöhnlich ist sie von Aufnahmen ausgenommen. Im Videomodus steht sie da; dann ersetzt eine Decke (darunter.py) die Stellen aus dem
        Fenster darunter, und geht das nicht, blendet sie sich wie bisher kurz aus. Beim Zuschauen nicht: Dort entfällt dieser eine Blick. fenster: die Liste, wenn sie schon da ist."""
        try:
            with self.vorhang(wofuer) as decke:
                roh = s.grab(flaeche)
                if decke is None:
                    return roh
                liste = self._ohne_eigene(self.hole_fenster() if fenster is None else fenster())
                return SimpleNamespace(size=roh.size, bgra=decke.raeume(roh.bgra, roh.size, (flaeche["left"], flaeche["top"]), liste, lambda f: gesperrt(f.prozess, f.titel, self.regeln)))
        except KeinErsatz:
            if wofuer == "schaut":
                raise
        with self.vorhang(wofuer, blinzeln=True):
            return s.grab(flaeche)

    def _ohne_eigene(self, fenster) -> list:
        """Ein bildschirmgrosses, durchsichtiges Fenster von TextInputHost wird nicht geschwärzt (_ohne_dauerhost): Dann verdeckt es auch hier nichts."""
        gross = {f.hwnd for f in fenster if getattr(f, "hwnd", None) in self._host_seit}
        return [f for f in fenster if getattr(f, "hwnd", None) not in gross]

    # -- Verlauf der Zwischenablage (Win+V, TextInputHost.exe) ----------------------------------------------------------------
    def _host_am_anfang(self, fenster) -> None:
        self._host_seit = {getattr(f, "hwnd", 0): float("-inf") for f in fenster or () if f.prozess.lower() in IMMER_GESPERRT}

    def _ohne_dauerhost(self, fenster, abbild: Abbild) -> list:
        """Die Fensterliste fürs Schwärzen. Windows lässt TextInputHost oft als durchsichtiges Fenster über den ganzen Bildschirm
        stehen; das machte jedes Bild schwarz. Klein (nur der Verlauf) wird er immer geschwärzt, bildschirmgross nur, wenn er
        eben erst erschienen ist (dann ist der Verlauf offen), höchstens DAUERHOST_S lang."""
        jetzt, aus, seit = self.uhr(), [], {}  # beim Start (-inf) hat niemand den Verlauf offen
        for f in fenster:
            if f.prozess.lower() in IMMER_GESPERRT and not f.klein:
                if (f.rechts - f.links) * (f.unten - f.oben) >= 0.6 * abbild.breite * abbild.hoehe:
                    hwnd = getattr(f, "hwnd", 0)
                    seit[hwnd] = self._host_seit.get(hwnd, jetzt)
                    if jetzt - seit[hwnd] > DAUERHOST_S:
                        continue
            aus.append(f)
        self._host_seit = seit
        return aus

    def _schirme(self, s) -> list[dict]:
        return s.monitors[1:]  # 0 ist die ganze Fläche

    def fester_schirm(self) -> int | None:
        """Nummer des gewählten Arbeitsbildschirms; None bei "maus" oder wenn es ihn nicht (mehr) gibt."""
        from .ordnen import arbeitsschirm
        try:
            wahl = self.wahl()
        except Exception:
            return None
        if wahl in ("", "maus", None):
            return None
        with self._mss.mss() as s:
            liste = [{"bereich": (m["left"], m["top"], m["left"] + m["width"], m["top"] + m["height"])} for m in self._schirme(s)]
        return arbeitsschirm(liste, wahl)

    def fester_bereich(self) -> tuple[int, int, int, int] | None:
        """Der gewählte Arbeitsbildschirm als (links, oben, breite, hoehe) in echten Pixeln; None wie fester_schirm."""
        nr = self.fester_schirm()
        return None if nr is None else self.schirm(nr)

    def arbeits_schirm(self) -> int:
        """Der Bildschirm für den nächsten Auftrag und das Bild beim Sprechen: der gewählte, sonst der des letzten Auftrags, wenn es gleich weitergeht, sonst der unter der Maus."""
        if (nr := self.fester_schirm()) is not None:
            return nr
        ecke = self.bleibt()
        nr = next((i for i, s in enumerate(self.alle()) if s[:2] == ecke), None) if ecke is not None else None
        return self.zeiger_schirm() if nr is None else nr

    def anzahl(self) -> int:
        with self._mss.mss() as s:
            return len(self._schirme(s))

    def alle(self) -> list[tuple[int, int, int, int]]:
        """Alle Bildschirme als (links, oben, breite, hoehe) in echten Pixeln, in der Reihenfolge ihrer Nummern."""
        with self._mss.mss() as s:
            return [(m["left"], m["top"], m["width"], m["height"]) for m in self._schirme(s)]

    def zeiger_schirm(self) -> int:
        """Nummer des Bildschirms, auf dem die Maus gerade steht, ohne umzustellen (für das Bild beim Sprechen)."""
        x, y = self.hole_cursor()
        with self._mss.mss() as s:
            for i, m in enumerate(self._schirme(s)):
                if m["left"] <= x < m["left"] + m["width"] and m["top"] <= y < m["top"] + m["height"]:
                    return i
        return 0

    def folge_dem_zeiger(self) -> None:
        """Vor jedem Auftrag: der gewählte Arbeitsbildschirm ([augen] bildschirm), sonst der, auf dem die Maus gerade steht."""
        self.nummer = self.arbeits_schirm()

    def wechsel_zu(self, x: int, y: int) -> bool:
        """Wechselt zum Bildschirm, auf dem der Punkt liegt. True, wenn das ein anderer war."""
        with self._mss.mss() as s:
            for i, m in enumerate(self._schirme(s)):
                if m["left"] <= x < m["left"] + m["width"] and m["top"] <= y < m["top"] + m["height"]:
                    alt, self.nummer = self.nummer, i
                    return i != (alt or 0)
        return False

    def schirm(self, nummer: int | None = None) -> tuple[int, int, int, int]:
        with self._mss.mss() as s:
            schirme = self._schirme(s)
            nr = (self.nummer or 0) if nummer is None else nummer
            m = schirme[nr if 0 <= nr < len(schirme) else 0]  # ein Monitor abgesteckt: der erste statt eines Programmfehlers
            return m["left"], m["top"], m["width"], m["height"]

    def _foto(self, abbild: Abbild, wofuer: str = "bild"):
        """Rohbild, schwarze Flächen und ein Merkmal (Stichprobe der Pixel, Fensterlage) für den späteren Vergleich. Ändern sich
        die Fenster während des Fotos, ist das Merkmal None: Dann gilt das Bild nie als unverändert."""
        from PIL import Image
        vorher = self.hole_fenster()
        danach: list = []

        def jetzt():
            danach.append(self.hole_fenster())
            return danach[-1]
        with self._mss.mss() as s:
            roh = self._roh(s, {"left": abbild.links, "top": abbild.oben, "width": abbild.breite, "height": abbild.hoehe}, wofuer, jetzt)
        nachher = self.hole_fenster()
        schwarz = self._schwarz(abbild, vorher, *danach, nachher)
        lage, self._fenster_zuletzt = fensterlage(nachher), nachher
        merkmal = (stichprobe(roh.bgra), lage) if fensterlage(vorher) == lage else None
        return Image.frombytes("RGB", roh.size, roh.bgra, "raw", "BGRX"), schwarz, merkmal

    def _schwarz(self, abbild: Abbild, *listen) -> list[tuple[int, int, int, int]]:
        """Vorher und nachher: Ein Fenster, das dazwischen auf- oder zugeht, ist sicher dabei."""
        return [r for liste in listen for r in schwarze_flaechen(self._ohne_dauerhost(liste, abbild), abbild, self.regeln)]

    @staticmethod
    def _jpeg(bild) -> bytes:
        puffer = io.BytesIO()
        bild.save(puffer, "JPEG", quality=82)
        return puffer.getvalue()

    def bild(self, nummer: int | None = None) -> tuple[bytes, Abbild]:
        if nummer is not None:
            self.nummer = nummer
        jpeg, a, _ = self._bild(self.nummer or 0, "bild")
        return jpeg, a

    def vorab(self, nummer: int) -> tuple[bytes, Abbild, tuple | None]:
        """Das erste Bild, gemacht während der Nutzer noch spricht: genau derselbe Weg wie bild(), auch die Schwärzung gesperrter
        Fenster, nur ohne den Bildschirm des Dirigenten umzustellen. Dazu das Merkmal für unveraendert()."""
        return self._bild(nummer, "vorab")

    def _bild(self, nummer: int, wofuer: str) -> tuple[bytes, Abbild, tuple | None]:
        from PIL import Image, ImageDraw
        a = Abbild.von(*self.schirm(nummer), max_tokens=self.bild_tokens)
        foto, schwarz, merkmal = self._foto(a, wofuer)
        if foto.size != (a.bild_breite, a.bild_hoehe):  # reducing_gap: erst grob, dann fein, deutlich schneller, kaum schlechter
            foto = foto.resize((a.bild_breite, a.bild_hoehe), Image.LANCZOS, reducing_gap=3.0)
        stift = ImageDraw.Draw(foto)
        for r in schwarz:
            stift.rectangle(r, fill="black")
        self._sag_helligkeit(foto, a, Image)
        self._merke_blick(foto, a, schwarz)
        return self._jpeg(foto), a, merkmal

    blick = None  # tafelwahl.Blick: was vom letzten Foto bleibt, damit eine Tafel nichts Wichtiges zudeckt

    def _merke_blick(self, foto, a: Abbild, schwarz) -> None:
        """Welche Fenster lagen dort, und wo steht etwas? Aus dem schon geschwärzten Foto, nie das Bild selbst."""
        try:
            self.blick = self._blick_von(foto, a, schwarz)
        except Exception:  # nur für den Platz der Tafel
            self.blick = None

    def _blick_von(self, foto, a: Abbild, schwarz):
        from .tafelwahl import Blick, fuelle
        klein = foto if foto.size == (a.bild_breite, a.bild_hoehe) else foto.reduce(max(foto.width // a.bild_breite, 1)).resize((a.bild_breite, a.bild_hoehe))
        return Blick(a, self._ohne_eigene(self._fenster_zuletzt), fuelle(klein), schwarz)

    def sieh_nach(self, a: Abbild):
        """Was steht dort gerade wo (tafelwahl.Blick)? Nur für den Ruheplatz der Figur: Das Bild bekommt niemand, Gesperrtes ist schwarz, und im Videomodus blinzelt dafür nichts. None: Es geht gerade nicht."""
        from PIL import ImageDraw
        try:
            foto, schwarz, _ = self._foto(a, "schaut")
            stift = ImageDraw.Draw(foto)
            for x0, y0, x1, y1 in schwarz:
                (l, o), (r, u) = a.zum_schirm(x0, y0), a.zum_schirm(x1, y1)
                stift.rectangle((l - a.links - 3, o - a.oben - 3, r - a.links + 3, u - a.oben + 3), fill="black")
            return self._blick_von(foto, a, schwarz)
        except Exception:  # noqa: BLE001  der Bildschirm ist gesperrt, oder er ging eben weg
            return None

    _fenster_zuletzt: list = []  # vom letzten Foto

    hell = None  # vom Hauptprogramm: (Abbild, Werte), nach jedem Foto

    def _sag_helligkeit(self, foto, a: Abbild, Image) -> None:
        """Wie hell es wo ist, in 16 x 9 Feldern aus dem schon geschwärzten Foto, nie das Bild selbst: Danach richtet sich die Farbe der Schrift an der Figur (web/figuren.js)."""
        if self.hell is None:
            return
        try:
            self.hell(a, list(foto.convert("L").resize((16, 9), Image.BOX).getdata()))
        except Exception:  # nur fürs Aussehen
            pass

    def unveraendert(self, nummer: int, abbild: Abbild, merkmal) -> bool:
        """Sieht der Bildschirm noch so aus wie beim vorab gemachten Bild? Gleiche Grösse, gleiche Fensterlage (Fenster,
        Titel, Lage, Reihenfolge, auch titellose) und dieselbe Stichprobe der Pixel wie bei ruhe(). Sonst neu fotografieren."""
        if merkmal is None or Abbild.von(*self.schirm(nummer), max_tokens=self.bild_tokens) != abbild:
            return False
        probe, lage = merkmal
        with self._mss.mss() as s, self._zum_vergleichen("vergleich") as decke:
            roh = s.grab({"left": abbild.links, "top": abbild.oben, "width": abbild.breite, "height": abbild.hoehe})
            jetzt = ohne_buehne(stichprobe(roh.bgra), decke, roh.size, (abbild.links, abbild.oben))
        return fensterlage(self.hole_fenster()) == lage and gleich(jetzt, probe)

    def _nah(self, a: Abbild):
        """Der Bildschirm in voller Auflösung, Gesperrtes schwarz."""
        from PIL import ImageDraw
        foto, schwarz, _ = self._foto(a, "zoom")
        stift = ImageDraw.Draw(foto)
        for x0, y0, x1, y1 in schwarz:
            (l, o), (r, u) = a.zum_schirm(x0, y0), a.zum_schirm(x1, y1)
            stift.rectangle((l - a.links - 3, o - a.oben - 3, r - a.links + 3, u - a.oben + 3), fill="black")
        self._merke_blick(foto, a, schwarz)  # eben gerollt (zeigen.py): Der Text steht jetzt anderswo
        return foto

    def lupe(self, a: Abbild, kaesten: list[tuple[str, tuple[int, int, int, int]]]) -> bytes:
        """Kleine Stellen (Beschriftung, Rechteck in echten Pixeln) vergrössert auf einem Blatt, jede mit ihrer Beschriftung darunter: Symbole ohne Namen, die im verkleinerten Bild nicht zu erkennen sind."""
        from PIL import Image, ImageDraw, ImageFont
        foto, breit = self._nah(a), max(k[2] - k[0] for _, k in kaesten) > 200
        b, h, spalten, zeile = (690, 200, 2, 26) if breit else (112, 104, 8, 26)
        blatt = Image.new("RGB", (min(len(kaesten), spalten) * b, -(-len(kaesten) // spalten) * (h + zeile)), (226, 229, 233))
        stift, schrift = ImageDraw.Draw(blatt), ImageFont.load_default(20)
        for i, (name, (l, o, r, u)) in enumerate(kaesten):
            stueck = foto.crop((max(l - a.links - 3, 0), max(o - a.oben - 3, 0), min(r - a.links + 3, foto.width), min(u - a.oben + 3, foto.height)))
            faktor = min((b - 12) / stueck.width, (h - 8) / stueck.height, 5)
            stueck = stueck.resize((max(int(stueck.width * faktor), 1), max(int(stueck.height * faktor), 1)), Image.LANCZOS)
            x, y = i % spalten * b, i // spalten * (h + zeile)
            blatt.paste(stueck, (x + (b - stueck.width) // 2, y + (h - stueck.height) // 2 + 2))
            stift.text((x + b // 2, y + h + zeile // 2), name, fill=(20, 24, 30), font=schrift, anchor="mm")
        return self._jpeg(blatt)

    def ausschnitt(self, a: Abbild, bereich) -> bytes:
        foto = self._nah(a)
        (l, o), (r, u) = a.zum_schirm(*bereich[:2]), a.zum_schirm(*bereich[2:])
        return self._gross(foto.crop((l - a.links, o - a.oben, max(r - a.links, l - a.links + 1), max(u - a.oben, o - a.oben + 1))))

    def seite(self, a: Abbild, bereich) -> bytes:
        """Wie ausschnitt, aber ein grosses Stück bleibt so scharf, wie es am Bildschirm ist, soweit Claude es unverkleinert annimmt (dokument.py: viel Text auf einem Bild)."""
        from PIL import Image
        foto = self._nah(a)
        (l, o), (r, u) = a.zum_schirm(*bereich[:2]), a.zum_schirm(*bereich[2:])
        stueck = foto.crop((l - a.links, o - a.oben, max(r - a.links, l - a.links + 1), max(u - a.oben, o - a.oben + 1)))
        ziel = resized_size(*stueck.size)
        if ziel[0] <= stueck.width * min(1400 / stueck.width, 1000 / stueck.height, 4):
            return self._gross(stueck)
        return self._jpeg(stueck if ziel == stueck.size else stueck.resize(ziel, Image.LANCZOS))

    def vergroessert(self, a: Abbild, kasten: tuple[int, int, int, int], mal: float) -> str:
        """Dieses Stück Bildschirm (echte Pixel), so viel mal grösser, für die Lupe auf der Bühne (zeigen.py). Gesperrtes ist schwarz. Es geht nur dorthin, nie zu Claude und nie auf die Platte."""
        import base64
        from PIL import Image
        l, o, r, u = kasten
        stueck = self._nah(a).crop((l - a.links, o - a.oben, r - a.links, u - a.oben))
        self.lupe_schwarz = _schwarz_anteil(stueck)
        puffer = io.BytesIO()
        stueck.resize((max(round(stueck.width * mal), 1), max(round(stueck.height * mal), 1)), Image.LANCZOS).save(puffer, "JPEG", quality=92)
        return "data:image/jpeg;base64," + base64.b64encode(puffer.getvalue()).decode()

    def schau(self, kasten):
        """Für zuschauen.py: dieses Stück Bildschirm (echte Pixel) als [Zeile, Spalte, RGB]. Gesperrtes ist schwarz, bevor es jemand bekommt; nichts davon kommt auf die Platte.
        OSError, wenn es gerade nicht geht: Dann entfällt dieser eine Blick, und im Videomodus blinzelt deswegen nie jemand."""
        import numpy as np
        l, o, r, u = (int(v) for v in kasten)
        a, vorher, danach = Abbild(l, o, max(r - l, 1), max(u - o, 1), max(r - l, 1), max(u - o, 1)), self.hole_fenster(), []

        def jetzt():
            danach.append(self.hole_fenster())
            return danach[-1]
        with self._mss.mss() as s:
            roh = self._roh(s, {"left": l, "top": o, "width": a.breite, "height": a.hoehe}, "schaut", jetzt)
        feld = np.frombuffer(roh.bgra, np.uint8).reshape(roh.size[1], roh.size[0], 4)[:, :, 2::-1].copy()
        for x0, y0, x1, y1 in self._schwarz(a, vorher, *danach, self.hole_fenster()):
            feld[y0:y1, x0:x1] = 0
        return feld

    @staticmethod
    def als_url(feld) -> str:
        """Was schau gab, als Bild für die Bühne (lesestab.py). Es geht nur dorthin, nie zu Claude und nie auf die Platte."""
        import base64
        from PIL import Image
        puffer = io.BytesIO()
        Image.fromarray(feld).save(puffer, "JPEG", quality=92, subsampling=0)  # ohne Farbverdünnung: Kleine Schrift bliebe sonst nicht scharf
        return "data:image/jpeg;base64," + base64.b64encode(puffer.getvalue()).decode()

    def zeilen(self, a: Abbild, bereich) -> list[bytes]:
        """Je Pixelzeile ein paar Bytes aus der Mitte des Bereichs: Daran sieht dokument.verschiebung, wie weit gerollt wurde. Es verlässt den PC nie."""
        import numpy as np
        (l, o), (r, u) = a.zum_schirm(*bereich[:2]), a.zum_schirm(*bereich[2:])
        b = max(r - l, 8)
        with self._mss.mss() as s:
            roh = self._roh(s, {"left": l + b * 3 // 8, "top": o, "width": max(b * 3 // 8, 1), "height": max(u - o, 1)}, "vergleich")
        return [z.tobytes() for z in np.frombuffer(roh.bgra, np.uint8).reshape(roh.size[1], -1)[:, 1::12]]

    def _gross(self, stueck) -> bytes:
        """Ein Ausschnitt für Claude: so gross, dass er ihn gut lesen kann."""
        from PIL import Image
        faktor = min(1400 / stueck.width, 1000 / stueck.height, 4)
        return self._jpeg(stueck.resize((max(int(stueck.width * faktor), 1), max(int(stueck.height * faktor), 1)), Image.LANCZOS))

    def mit_buehne(self, a: Abbild, nrn: list[str] | None = None, bereich=None, ansehen: bool = False) -> tuple[bytes, tuple[int, int], bool]:
        """Ein Foto MIT Bühne (Werkzeug ausschnitt). nrn: genau diese Zeichnungen auf deckendem Grund, vom Bildschirm ist nichts darauf. bereich: dieser
        Teil des Bildschirms (Bildpixel), ohne beides der ganze, jeweils mit den Zeichnungen darüber. Gesperrte Fenster sind immer schwarz.
        Gibt (Bild, (Breite, Höhe), ob ein Teil schwarz ist): ansehen ein JPEG für Claude, sonst das Format der Zwischenablage. OSError, wenn es nicht geht."""
        from PIL import Image, ImageDraw
        if self.vorzeigen is None:
            raise OSError("Ein Bild mit Zeichnungen gibt es hier nicht.")
        vorher = self.hole_fenster()
        with self._mss.mss() as s, self.vorzeigen({"nrn": nrn} if nrn else {}) as da:
            if nrn:
                l, o, r, u = da["kasten"]
            elif bereich is not None:
                (l, o), (r, u) = a.zum_schirm(*bereich[:2]), a.zum_schirm(*bereich[2:])
            else:
                l, o, r, u = a.links, a.oben, a.links + a.breite, a.oben + a.hoehe
            flaeche, ende = {"left": l, "top": o, "width": max(r - l, 1), "height": max(u - o, 1)}, self.uhr() + GRUND_S
            while True:
                roh = s.grab(flaeche)
                if not nrn or grund_da(roh.bgra, *roh.size, int(da.get("rand") or 0)):
                    break
                if self.uhr() > ende:  # lieber keines als eines, durch das der Bildschirm schimmert
                    raise OSError("Der deckende Grund unter der Zeichnung kam nicht aufs Bild, darum ist keines entstanden.")
                time.sleep(0.02)
        foto = Image.frombytes("RGB", roh.size, roh.bgra, "raw", "BGRX")
        stift, schwarz = ImageDraw.Draw(foto), False
        for x0, y0, x1, y1 in self._schwarz(a, vorher, self.hole_fenster()):
            (sl, so), (sr, su) = a.zum_schirm(x0, y0), a.zum_schirm(x1, y1)
            sl, so, sr, su = sl - l - 3, so - o - 3, sr - l + 3, su - o + 3
            if sl < roh.size[0] and so < roh.size[1] and sr >= 0 and su >= 0:
                stift.rectangle((sl, so, sr, su), fill="black")
                schwarz = True
        if nrn and (rand := int(da.get("rand") or 0)):  # die Linie gehört nicht aufs Bild
            foto = foto.crop((rand, rand, foto.width - rand, foto.height - rand))
        if not ansehen:
            from .bild import dib_aus_foto
            return (*dib_aus_foto(foto), schwarz)
        if nrn or bereich is not None:
            return self._gross(foto), (foto.width, foto.height), schwarz
        if foto.size != (a.bild_breite, a.bild_hoehe):  # wie jedes gewöhnliche Bild: Die Koordinaten stimmen
            foto = foto.resize((a.bild_breite, a.bild_hoehe), Image.LANCZOS, reducing_gap=3.0)
        return self._jpeg(foto), foto.size, schwarz

    def stelle(self, x: int, y: int, rand: int = 20):
        """Was um diesen Punkt gerade zu sehen ist, roh, nur für dieselbe_stelle: Es verlässt den PC nie, und niemand schaut es an. None: Es ging nicht."""
        import numpy as np
        try:
            with self._mss.mss() as s:
                return np.frombuffer(self._roh(s, {"left": x - rand, "top": y - rand, "width": 2 * rand, "height": 2 * rand}, "stelle").bgra, np.uint8).astype(np.int16)
        except Exception:  # am Rand des Bildschirms, Bildschirm gesperrt
            return None

    @staticmethod
    def dieselbe_stelle(vorher, jetzt) -> bool:
        """Sieht es dort noch gleich aus? Ein wenig darf sich ändern (ein Schimmer, ein blinkender Punkt), ein anderer Knopf nicht."""
        import numpy as np
        return vorher is not None and jetzt is not None and len(vorher) == len(jetzt) > 0 and float((np.abs(jetzt - vorher) > 24).mean()) < 0.04

    @contextlib.contextmanager
    def _zum_vergleichen(self, wofuer: str = "ruhe"):
        """Der Vorhang für Blicke, die nur verglichen werden: Was die Bühne im Videomodus verdeckt, zählt nicht. Sagt sie nicht, wo sie malt, blendet sie sich so lange aus."""
        vorhang = self.vorhang(wofuer)
        try:
            decke = vorhang.__enter__()
        except KeinErsatz:
            vorhang = self.vorhang(wofuer, blinzeln=True)
            decke = vorhang.__enter__()
        try:
            yield decke
        finally:
            vorhang.__exit__(None, None, None)

    def ruhe(self, hoechstens: float = 0.6) -> bool:
        """Wartet, bis sich auf dem Bildschirm nichts mehr bewegt: zwei gleiche Blicke nacheinander, höchstens 0.6 Sekunden
        (früher drei Blicke und bis 1.5 s). Läuft ein Video, endet es an der Grenze. True, wenn es ruhig wurde (warte_bis)."""
        import numpy as np
        l, o, b, h = self.schirm()
        ende, vorher = time.monotonic() + hoechstens, None
        time.sleep(0.05)
        with self._mss.mss() as s, self._zum_vergleichen() as decke:  # im Videomodus einmal für die ganze Schleife, nicht je Blick
            while time.monotonic() < ende:
                roh = s.grab({"left": l, "top": o, "width": b, "height": h})
                jetzt = ohne_buehne(np.frombuffer(roh.bgra, np.uint8)[::397].astype(np.int16), decke, roh.size, (l, o))
                if vorher is not None and gleich(jetzt, vorher):
                    return True
                vorher = jetzt
                time.sleep(0.06)
        return False
