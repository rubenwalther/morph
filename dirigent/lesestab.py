"""Der Lesestab der Figur Aurora: ein breites Glas über einer Zeile, darin ist sie gross (web/aurora_stab.js).

Beim Vorlesen (begleite) gleitet er mit der Stimme von Zeile zu Zeile, wenn der Text auf dem Bildschirm steht. Vorgelesen klingt er selten Zeichen für Zeichen wie dort: Eine Bildlegende fehlt, eine Aufzählung wird
zum Satz, ein getrenntes Wort wieder ganz. Darum sucht er Satz für Satz (Vorlage), und was sich nicht findet, bleibt aus, ohne dass der nächste Satz daran hängt. Wo ein Satz gerade steht, sagt Windows
(uia_zeigen.Ansicht) erst, wenn er zu hören ist: So stimmt es auch, wenn der Nutzer inzwischen gerollt hat. Steht der Text nicht da, gibt es keinen Stab, und vorgelesen wird wie sonst.

Auf Wunsch (folge) liegt er unter der Maus, auf der Zeile, die ihr am nächsten ist, bis der Nutzer genug hat: Er sagt es, sagt "Stopp" oder wischt alles weg. Wo die Zeilen sind, steht dafür im Bild (zeilen_im_bild),
also auch in einem eingescannten PDF. Er gehört dem Fenster, in dem er zuerst erscheint: Liegt ein anderes vorn, ist er weg, und mit dem Fenster kommt er wieder. Liest Morph daraus vor, geht er so lange mit der
Stimme und ist danach wieder unter der Maus.

Er hält nichts auf: Alles läuft in einem eigenen Faden, und ein Fehler darin heisst nur, dass man ihn nicht sieht. Er wird nie zur Fläche, die einen Klick nimmt. Das Bild geht nur an die Bühne, nie zu Claude
und nie auf die Platte; Gesperrtes ist darauf schwarz, und in einem gesperrten Fenster oder auf einer gesperrten Seite gibt es ihn nicht.
"""
from __future__ import annotations

import queue
import re
import threading
import time
import unicodedata
from difflib import SequenceMatcher

from .pfoertner import ERLAUBT, gesperrte_seite_im_text, pruefe

TAKT_S, BLICK_S = 0.06, 0.25  # so oft sieht er nach, wo die Maus ist; und so oft, ob sich darunter etwas geändert hat
STUNDEN = 3  # so lange folgt er höchstens
KOMMT_S, STIMME_S = 12.0, 6.0  # so lange wartet er auf den ersten Satz; und auf den Ton dazu
JE_ZEICHEN_S = 0.07  # nennt die Stimme nicht, wie lang ein Satz dauert (Windows): ungefähr so
STUECK, STUECK_KLEIN = 16, 5  # so viele Buchstaben am Stück müssen stimmen, damit er einen Satz erkennt, der etwas anders dasteht; und von dort aus so viele, damit es noch dazugehört
ZU_S = 0.4  # so lange geht der Stab der Stimme zu, bevor der unter der Maus wieder aufgeht
ERST_S = 2.0  # so lange wartet er, ob er unter der Maus wirklich erscheint, bevor er es Claude sagt
ZIEL, ZIEL_BREIT, MAL_MIN, MAL_MAX = 34.0, 0.0125, 1.4, 3.0  # so hoch wird die Zeile im Glas, wie bei der Lupe (zeigen.py)
BAND = 170  # so weit über und unter die Maus reicht das Bild, bei 100 Prozent
ZEILE = (6, 64)  # so hoch ist eine Zeile, bei 100 Prozent: Höheres ist ein Bild


def mal_fuer(zeile: float, schirm_breit: float, skala: float = 1.0) -> float:
    return round(min(max(max(ZIEL * skala, ZIEL_BREIT * schirm_breit) / max(zeile, 1.0), MAL_MIN), MAL_MAX), 2)


def zeilen_im_bild(feld, x: int, skala: float = 1.0) -> list[list[int]]:
    """Wo in diesem Bild ([Zeile, Spalte, RGB]) um die Spalte x herum Text steht: je Zeile [links, oben, rechts, unten], von oben nach unten. Eine Textzeile ist ein Streifen mit vielen senkrechten Kanten."""
    import numpy as np
    hell = feld[:, :, :3].astype(np.float32) @ np.array([0.3, 0.59, 0.11], np.float32)
    kante = np.abs(np.diff(hell, axis=1)) > 26
    b = round(260 * skala)
    je = kante[:, max(x - b, 0):x + b].sum(axis=1)
    grenzen = np.flatnonzero(np.diff(np.concatenate(([0], (je >= 3).view(np.int8), [0]))))
    streifen: list[list[int]] = []
    for o, u in zip(grenzen[::2].tolist(), grenzen[1::2].tolist()):
        if streifen and o - streifen[-1][1] <= 2 * skala and u - streifen[-1][0] <= ZEILE[1] * skala:  # die Punkte über ä und i
            streifen[-1][1] = u
        else:
            streifen.append([o, u])
    aus = []
    while streifen:
        o, u = streifen.pop(0)
        stueck = je[o:u]
        if u - o > 26 * skala and (tal := np.flatnonzero(stueck < 0.3 * np.percentile(stueck, 85))).size:  # enge Zeilen, die sich mit Unterlängen berühren: am dünnsten Ort trennen
            innen = tal[(tal > 6 * skala) & (tal < u - o - 6 * skala)]
            if innen.size:
                t = o + int(innen[0])
                while t + 1 < u and je[t + 1] < je[t]:
                    t += 1
                streifen[:0] = [[o, t], [t + 1, u]]
                continue
        if not ZEILE[0] * skala <= u - o <= ZEILE[1] * skala:
            continue
        spalten = np.flatnonzero(kante[o:u].any(axis=0))
        gruppen = np.split(spalten, np.flatnonzero(np.diff(spalten) > 2.6 * (u - o)) + 1)
        g = min(gruppen, key=lambda q: max(q[0] - x, x - q[-1], 0))  # die Spalte, in der die Maus ist
        if max(g[0] - x, x - g[-1], 0) <= 80 * skala and g[-1] - g[0] >= u - o:
            luft = max(round(0.14 * (u - o)), 1)
            aus.append([int(g[0]), o - luft, int(g[-1]) + 2, u + luft])
    return sorted(aus, key=lambda q: q[1])


def buchstaben(text: str) -> tuple[str, list[int]]:
    """Was man davon hört: nur Buchstaben und Ziffern, klein und ohne Akzente; dazu, wo jedes im Original steht. Satzzeichen, Aufzählungspunkte, Umbrüche und Trennstriche liest niemand vor, darum zählen sie nicht."""
    aus, wo = [], []
    for i, z in enumerate(text):
        for q in z.lower() if z.isascii() else unicodedata.normalize("NFKD", z).casefold():
            if q.isalnum():
                aus.append(q)
                wo.append(i)
    return "".join(aus), wo


class Vorlage:
    """Ein Text auf dem Bildschirm, aus dem diese Sätze vielleicht vorgelesen werden, und wie weit er darin ist. nr: der wievielte bei Windows (Ansicht.texte)."""

    def __init__(self, nr: int, text: str, saetze: list[str]):
        self.nr, self.text, self.ab, self.lang = nr, text, 0, sum(map(len, saetze))
        self.kern, self.wo = buchstaben(text)
        self.orte = {satz: self.stellen(satz) for satz in saetze}
        self.da = sum(bool(self.orte[satz]) for satz in saetze)

    def stellen(self, satz: str) -> list[tuple[int, int]]:
        """Überall, wo dieser Satz steht (von, bis). Steht er etwas anders da, sucht er das längste Stück aus ganzen Wörtern, das stimmt, und von dort aus, was noch dazugehört."""
        worte = [k for k in (buchstaben(q)[0] for q in satz.split()) if k]
        ganz, i, lang, davor = "".join(worte), 0, 0, 0
        for j in range(1, len(worte) + 1):
            while i < j and "".join(worte[i:j]) not in self.kern:
                i += 1
            if (n := sum(map(len, worte[i:j]))) > lang:
                lang, davor = n, sum(map(len, worte[:i]))
        if not lang or lang < min(STUECK, len(ganz)):
            return []
        stueck, aus, p = ganz[davor:davor + lang], [], -1
        while len(aus) < (40 if lang == len(ganz) else 8) and (p := self.kern.find(stueck, p + 1)) >= 0:
            a, e = p, p + lang
            if lang < len(ganz):
                vorn = max(p - 2 * davor - 40, 0)
                gleich = [b for b in SequenceMatcher(None, ganz, self.kern[vorn:e + 2 * (len(ganz) - davor - lang) + 40], False).get_matching_blocks() if b.size >= STUECK_KLEIN]
                if 2 * sum(b.size for b in gleich) < len(ganz):
                    continue
                a, e = vorn + gleich[0].b, vorn + gleich[-1].b + gleich[-1].size
            a, e, t = self.wo[a], self.wo[e - 1] + 1, self.text
            if len(ganz) < STUECK and (t[a - 1:a].isalnum() or t[e:e + 1].isalnum()):  # "Ja" steht nicht in "Jahr"
                continue
            while e < len(t) and not t[e].isspace() and not t[e].isalnum():  # der Punkt und das Anführungszeichen gehören dazu
                e += 1
            while a and not t[a - 1].isspace() and not t[a - 1].isalnum():
                a -= 1
            aus.append((a, e))
        return aus

    def naechste(self, satz: str) -> list[tuple[int, int]]:
        """Wo dieser Satz stehen kann: Dort, wo es weitergeht, sonst irgendwo."""
        alle = self.orte.get(satz, [])
        return [s for s in alle if s[1] > self.ab] or alle

    def rundum(self, a: int, e: int) -> tuple[int, int]:
        """Der ganze Abschnitt, aus dem er liest, um diesen Satz herum: So genügt ein einziges Bild."""
        weit, alle = self.lang + 400, [s for orte in self.orte.values() for s in orte]
        return min([a, *(s[0] for s in alle if a - weit <= s[0])]), max([e, *(s[1] for s in alle if s[1] <= e + weit)])


class _Lauf:
    """Ein Stab, solange es ihn gibt. wie: "stimme" oder "maus"."""

    def __init__(self, wie: str):
        self.wie, self.fertig, self.post = wie, threading.Event(), queue.Queue()
        self.stand, self.gemeldet = "", threading.Event()  # unter der Maus: "da", oder woran es liegt, dass man ihn nicht sieht (folge)


class Lesestab:
    """w: werkzeuge.Werkzeuge. Zu sehen ist höchstens einer. Der unter der Maus ist ein Wunsch und bleibt: Die Stimme nimmt ihn nur, solange sie wirklich einen Satz zeigt, und gibt ihn danach zurück."""

    def __init__(self, w, uhr=time.monotonic):
        self.w, self.uhr = w, uhr
        self._sperre, self._laeufe, self._liegt = threading.Lock(), {}, ""  # _laeufe: je Art einer. _liegt: welche Art man gerade sieht

    # -- an und aus --------------------------------------------------------------------------------------------------------------
    def _beginne(self, lauf: _Lauf, tue, *was) -> None:
        with self._sperre:
            alt, self._laeufe[lauf.wie] = self._laeufe.get(lauf.wie), lauf
            if alt is not None:
                alt.fertig.set()
        threading.Thread(target=self._faden, args=(lauf, tue, *was), daemon=True, name="lesestab").start()

    def _nimm_weg(self, wie: str) -> None:
        """Nur mit der Sperre."""
        if self._liegt == wie:
            self._liegt = ""
            self.w.buehne.sende({"art": "stab", "an": False})

    def _faden(self, lauf: _Lauf, tue, *was) -> None:
        try:
            tue(lauf, *was)
        except Exception as e:  # noqa: BLE001  nur zum Ansehen
            self.w.protokoll.schreibe("fehler", name="lesestab", grund=repr(e)[:200])
        with self._sperre:
            if self._laeufe.get(lauf.wie) is lauf:
                del self._laeufe[lauf.wie]
                self._nimm_weg(lauf.wie)
        lauf.fertig.set()
        lauf.gemeldet.set()

    @property
    def folgt(self) -> bool:
        lauf = self._laeufe.get("maus")
        return lauf is not None and not lauf.fertig.is_set()

    def ende(self, *arten: str) -> bool:
        """Genug davon. True: Es gab einen."""
        gab = False
        with self._sperre:
            for wie in arten or ("stimme", "maus"):
                if (lauf := self._laeufe.pop(wie, None)) is not None:
                    lauf.fertig.set()
                    gab = True
                self._nimm_weg(wie)
        return gab

    def _sende(self, lauf: _Lauf, **mehr) -> bool:
        with self._sperre:  # nach dem Ende kommt nichts mehr, und die Stimme geht vor
            if self._laeufe.get(lauf.wie) is not lauf or lauf.fertig.is_set() or lauf.wie == "maus" and self._liegt == "stimme":
                return False
            self._liegt = lauf.wie
            self.w.buehne.sende({"art": "stab", "an": True, "wie": lauf.wie, **mehr})
            return True

    def _darf(self) -> bool:
        w = self.w
        return pruefe("markierung", {}, w.haende.lage_vorn(), w.regeln).art == ERLAUBT

    def _schirm_breit(self) -> int:
        return getattr(self.w.abbild, "breite", 0) or 1920

    # -- mit der Stimme ------------------------------------------------------------------------------------------------------------
    def begleite(self, text: str):
        """Was mund.sage als zeige bekommt, oder None: Dann geht es hier nicht, und vorgelesen wird wie sonst."""
        w = self.w
        try:
            if not w.taetig.gilt() or not getattr(w.mund, "zeigt_mit", False) or getattr(w.haende, "ansicht", None) is None or not text.strip():
                return None
        except Exception:  # noqa: BLE001
            return None
        lauf = _Lauf("stimme")
        self._beginne(lauf, self._lies_mit, text)
        return lambda satz: lauf.post.put((satz, self.uhr()))

    def _lies_mit(self, lauf: _Lauf, text: str) -> None:
        from .mund import stuecke
        w, h = self.w, self.w.haende
        if not self._darf():
            return
        vorn, sicht = h.vorn_merken(), h.ansicht()
        if h.lage_vorn().prozess.lower() in w.regeln.browser and gesperrte_seite_im_text(re.sub(r"^\w+://", "", sicht.adresse() or "").split("/")[0], w.regeln):
            return
        saetze = [zeig for _, zeig in stuecke(text)]
        texte = sicht.texte()
        alle = sorted((Vorlage(nr, t, saetze) for nr, t in enumerate(texte)), key=lambda v: -v.da)
        vorlagen = [v for v in alle if 2 * v.da >= len(saetze)]  # sonst steht dort etwas anderes, das nur in einem Satz gleich klingt (ein Gruss)
        w.protokoll.schreibe("lesestab", wie="stimme", saetze=len(saetze), gefunden=alle[0].da if alle else 0, **({} if vorlagen else {"grund": "nicht im Text" if any(t.strip() for t in texte) else "Windows nennt keinen Text"}))
        if not vorlagen:
            return
        noch, liegt, seit, bis = len(saetze), None, self.uhr(), None
        while not lauf.fertig.is_set():
            try:
                satz, um = lauf.post.get(timeout=0.08)
            except queue.Empty:
                if h.vorn_merken() != vorn or self.uhr() > (seit + KOMMT_S if bis is None else bis) or bis is not None and not w.mund.spricht.is_set():  # ein anderes Fenster; kein Satz kam; alles ist gesagt, oder jemand fiel ihm ins Wort
                    return
                continue
            kam = self.uhr()
            while not w.mund.toent.is_set() and self.uhr() - kam < STIMME_S and not lauf.fertig.wait(0.02):  # der Text darf schon dastehen, bevor der Ton kommt
                um = self.uhr()
            dauer = w.mund.klingt_s or JE_ZEICHEN_S * len(satz)
            noch, bis = noch - 1, um + dauer + (0.4 if noch <= 1 else KOMMT_S)
            if h.vorn_merken() != vorn:
                continue
            for v in vorlagen:
                if (stellen := v.naechste(satz)) and (fund := sicht.zu_sehen(v.nr, *(ort := sicht.naechste(v.nr, stellen)))) is not None:
                    break
            else:  # diesen Satz sieht man gerade nicht
                continue
            v.ab = ort[1]
            if v is not vorlagen[0]:
                vorlagen, liegt = [v, *(q for q in vorlagen if q is not v)], None
            neu = {}
            if liegt is None or not all(any(abs(z[1] - q[1]) <= 3 and z[0] >= q[0] - 4 and z[2] <= q[2] + 4 for q in liegt) for z in fund.zeilen):  # zum ersten Mal, oder die Seite steht jetzt anders
                ganz = sicht.zu_sehen(v.nr, *v.rundum(*ort)) or fund
                liegt = ganz.zeilen + fund.zeilen
                neu = self._bild(ganz, liegt)
            self._sende(lauf, **neu, satz=[list(z) for z in fund.zeilen], dauer=round(dauer, 2), schon=round(self.uhr() - um, 2))

    def _bild(self, fund, zeilen) -> dict:
        w, z = self.w, max(fund.zeile, 6.0)
        l, o, r, u = (min(q[0] for q in zeilen), min(q[1] for q in zeilen), max(q[2] for q in zeilen), max(q[3] for q in zeilen))
        von = [round(max(l - 3 * z, fund.sicht[0])), round(max(o - 3 * z, fund.sicht[1])), round(min(r + 3 * z, fund.sicht[2])), round(min(u + 3 * z, fund.sicht[3]))]
        return {"bild": w.augen.als_url(w.augen.schau(von)), "von": von, "zeilen": [list(q) for q in fund.zeilen], "mal": mal_fuer(z, self._schirm_breit(), fund.skala)}

    # -- unter der Maus ---------------------------------------------------------------------------------------------------------------
    def folge(self) -> str:
        """Für Claude: was jetzt gilt."""
        from .werkzeuge import FalscheEingabe
        w = self.w
        if not w.taetig.gilt():
            raise FalscheEingabe("Den Lesestab gibt es nur mit der Figur Aurora. Sagen Sie ihm das und bieten Sie an, sie einzuschalten")
        if not hasattr(w.haende, "vorn_merken") or not hasattr(w.augen, "schau"):
            raise FalscheEingabe("Das geht hier nicht")
        if not self._darf():
            raise FalscheEingabe("Dieses Fenster ist gesperrt, darin gibt es keinen Lesestab")
        self.ende("stimme")  # er will ihn jetzt selbst
        lauf = _Lauf("maus")
        self._beginne(lauf, self._folge)
        lauf.gemeldet.wait(ERST_S)  # was er Claude sagt, hat er gesehen und nicht nur vor
        w.protokoll.schreibe("lesestab", wie="maus", stand=lauf.stand)
        if lauf.stand not in ("da", "fenster", "maus"):
            self.ende("maus")
            raise FalscheEingabe("Der Lesestab erscheint gerade nicht" + (": Vom Bildschirm geht kein Bild" if lauf.stand == "blind" else "") + ". Sagen Sie ihm das")
        bleibt = "bis der Nutzer genug hat (lesestab: false, oder er sagt Stopp)."
        if lauf.stand == "da":
            return f"OK, er liegt jetzt unter der Maus, in diesem Fenster, {bleibt}"
        grund, wann = ("Vorn liegt gerade nichts, worin er lesen könnte (Ihr eigenes Fenster oder der Desktop)", "ein anderes Fenster vorn ist, und bleibt in diesem") if lauf.stand == "fenster" else ("Die Maus ist gerade nicht im Fenster vorn", "sie darin ist")
        return f"OK, bereit, aber noch nicht zu sehen: {grund}. Er kommt unter die Maus, sobald {wann}, {bleibt} Sagen Sie ihm das."

    def _folge(self, lauf: _Lauf) -> None:
        import numpy as np
        w, h = self.w, self.w.haende
        vorn, ende, frei = None, self.uhr() + STUNDEN * 3600, 0.0  # vorn: sein Fenster. Es ist das erste, in dem er erscheint: Tippte der Nutzer den Wunsch bei Morph, liegt zuerst dessen Fenster vorn
        band = feld = zuletzt = None
        blick, fort, blind = -1e9, 0, 0
        while not lauf.fertig.wait(TAKT_S) and self.uhr() < ende and w.taetig.gilt():
            if band is not None and self._liegt != "maus":  # die Stimme nahm ihn: Danach kommt er mit einem frischen Bild
                band, frei = None, self.uhr() + ZU_S
            if self._liegt == "stimme" or self.uhr() < frei:
                continue
            soll, r = None, getattr(h, "arbeitsfenster", lambda: None)()
            hier, stand = h.vorn_merken(), "fenster"
            if r and vorn in (None, hier):
                if vorn is None:
                    self._skala = getattr(h, "skala_vorn", lambda: 1.0)()
                soll, stand = self._band(r, *h.cursor()), "maus"
            if soll is None:  # ein anderes Fenster, oder die Maus ist nicht darin: weg damit, bis sie zurück ist. Nicht beim ersten Mal, beim raschen Ziehen ist sie manchmal einen Augenblick daneben
                fort += 1
                if fort == 3:
                    lauf.stand = stand
                    lauf.gemeldet.set()
                    if band is not None:
                        band = None
                        with self._sperre:
                            self._nimm_weg("maus")
                continue
            fort, rand = 0, BAND * self._skala / 2
            x, y = h.cursor()
            weit = band is None or band[0] != soll[0] or band[2] != soll[2] or not (y >= band[1] + rand or band[1] == soll[1]) or not (y < band[3] - rand or band[3] == soll[3])
            if not weit and self.uhr() - blick < BLICK_S:
                continue
            blick = self.uhr()
            try:
                if not self._darf():
                    return
                neu = w.augen.schau(soll if weit else band)
            except OSError:  # gerade nicht: beim nächsten Mal
                blind += 1
                if blind == 5 and not lauf.stand:  # von Anfang an, etwa im Videomodus
                    lauf.stand = "blind"
                    lauf.gemeldet.set()
                continue
            anders = weit or not np.array_equal(neu, feld)
            band, feld = soll if weit else band, neu
            zeilen = [[l + band[0], o + band[1], r + band[0], u + band[1]] for l, o, r, u in zeilen_im_bild(feld, x - band[0], self._skala)]
            if not anders and zeilen == zuletzt:
                continue
            zuletzt, hoehen = zeilen, sorted(z[3] - z[1] for z in zeilen)
            zeile = hoehen[len(hoehen) // 2] / 1.28 if hoehen else 18 * self._skala  # ohne die Luft darum (zeilen_im_bild)
            if self._sende(lauf, zeilen=zeilen, mal=mal_fuer(zeile, self._schirm_breit(), self._skala), **({"bild": w.augen.als_url(feld), "von": list(band)} if anders else {})):
                vorn, lauf.stand = hier, "da"
                lauf.gemeldet.set()

    _skala = 1.0

    def _band(self, r, x: int, y: int) -> list[int] | None:
        """Der Streifen um die Maus, in diesem Fenster (Haende.arbeitsfenster)."""
        if not (r[1] <= x < r[3] and r[2] <= y < r[4]):
            return None
        hoch = round(BAND * self._skala)
        return [int(r[1]), max(int(y) - hoch, int(r[2])), int(r[3]), min(int(y) + hoch, int(r[4]))]
