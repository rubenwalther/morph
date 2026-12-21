"""Bildschirmfotos. Gesperrte Fenster werden schwarz, bevor das Bild den PC verlässt."""
from __future__ import annotations

import contextlib
import io
import time

from .koordinaten import BILD_TOKENS, Abbild
from .pfoertner import IMMER_GESPERRT, gesperrt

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


def stichprobe(bgra):
    """Jedes 397. Byte des Rohbilds, wie bei ruhe(): billig und trifft fast jede sichtbare Änderung."""
    import numpy as np
    return np.frombuffer(bgra, np.uint8)[::397].astype(np.int16)


def fensterlage(fenster) -> tuple:
    """Alle Fenster samt Titel, Lage und Reihenfolge: Ändert sich davon etwas, ist ein vorab gemachtes Bild veraltet (auch
    seine Schwärzung)."""
    return tuple((getattr(f, "hwnd", 0), f.prozess, f.titel, f.links, f.oben, f.rechts, f.unten, f.klein) for f in fenster)


class Augen:
    uhr = staticmethod(time.monotonic)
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
        # [augen] bildschirm: "maus" (wie bisher), "haupt", "links", "rechts" oder eine
        # Nummer; das Hauptprogramm setzt hier, was gerade gilt. Aufgelöst wird bei jedem Auftrag neu, über die Lage der Monitore.
        self.wahl = lambda: "maus"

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
        """Der Bildschirm für den nächsten Auftrag und das Bild beim Sprechen: der gewählte, sonst der unter der Maus."""
        nr = self.fester_schirm()
        return self.zeiger_schirm() if nr is None else nr

    def anzahl(self) -> int:
        with self._mss.mss() as s:
            return len(self._schirme(s))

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
        with self._mss.mss() as s, self.vorhang(wofuer):
            roh = s.grab({"left": abbild.links, "top": abbild.oben, "width": abbild.breite, "height": abbild.hoehe})
        nachher = self.hole_fenster()  # vorher und nachher: ein Fenster, das dazwischen auf- oder zugeht, ist sicher dabei
        schwarz = [r for liste in (vorher, nachher) for r in schwarze_flaechen(self._ohne_dauerhost(liste, abbild), abbild, self.regeln)]
        lage = fensterlage(nachher)
        merkmal = (stichprobe(roh.bgra), lage) if fensterlage(vorher) == lage else None
        return Image.frombytes("RGB", roh.size, roh.bgra, "raw", "BGRX"), schwarz, merkmal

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
        return self._jpeg(foto), a, merkmal

    def unveraendert(self, nummer: int, abbild: Abbild, merkmal) -> bool:
        """Sieht der Bildschirm noch so aus wie beim vorab gemachten Bild? Gleiche Grösse, gleiche Fensterlage (Fenster,
        Titel, Lage, Reihenfolge, auch titellose) und dieselbe Stichprobe der Pixel wie bei ruhe(). Sonst neu fotografieren."""
        import numpy as np
        if merkmal is None or Abbild.von(*self.schirm(nummer), max_tokens=self.bild_tokens) != abbild:
            return False
        probe, lage = merkmal
        with self._mss.mss() as s, self.vorhang("vergleich"):
            roh = s.grab({"left": abbild.links, "top": abbild.oben, "width": abbild.breite, "height": abbild.hoehe})
        if fensterlage(self.hole_fenster()) != lage:
            return False
        jetzt = stichprobe(roh.bgra)
        return len(jetzt) == len(probe) and bool((np.abs(jetzt - probe) > 12).mean() < 0.002)

    def ausschnitt(self, a: Abbild, bereich) -> bytes:
        from PIL import Image, ImageDraw
        foto, schwarz, _ = self._foto(a, "zoom")
        stift = ImageDraw.Draw(foto)
        for x0, y0, x1, y1 in schwarz:
            (l, o), (r, u) = a.zum_schirm(x0, y0), a.zum_schirm(x1, y1)
            stift.rectangle((l - a.links - 3, o - a.oben - 3, r - a.links + 3, u - a.oben + 3), fill="black")
        (l, o), (r, u) = a.zum_schirm(*bereich[:2]), a.zum_schirm(*bereich[2:])
        stueck = foto.crop((l - a.links, o - a.oben, max(r - a.links, l - a.links + 1), max(u - a.oben, o - a.oben + 1)))
        faktor = min(1400 / stueck.width, 1000 / stueck.height, 4)
        return self._jpeg(stueck.resize((max(int(stueck.width * faktor), 1), max(int(stueck.height * faktor), 1)), Image.LANCZOS))

    def ruhe(self, hoechstens: float = 0.6) -> bool:
        """Wartet, bis sich auf dem Bildschirm nichts mehr bewegt: zwei gleiche Blicke nacheinander, höchstens 0.6 Sekunden
        (früher drei Blicke und bis 1.5 s). Läuft ein Video, endet es an der Grenze. True, wenn es ruhig wurde (warte_bis)."""
        import numpy as np
        l, o, b, h = self.schirm()
        ende, vorher = time.monotonic() + hoechstens, None
        time.sleep(0.05)
        with self._mss.mss() as s, self.vorhang("ruhe"):  # im Videomodus einmal für die ganze Schleife, nicht je Blick
            while time.monotonic() < ende:
                jetzt = np.frombuffer(s.grab({"left": l, "top": o, "width": b, "height": h}).bgra, np.uint8)[::397].astype(np.int16)
                if vorher is not None and len(vorher) == len(jetzt) and (np.abs(jetzt - vorher) > 12).mean() < 0.002:
                    return True
                vorher = jetzt
                time.sleep(0.06)
        return False
