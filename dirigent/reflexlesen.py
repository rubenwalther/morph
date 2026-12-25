"""Lesen und tippen, ansehen und merken: was ein Reflex für Wörter und für Merkaufgaben braucht (reflexe.KANN: tippe, nummer, deck_auf).

tippe: ein Text, oder ein Feld, in dem ein Wort steht. Dann liest er es, tippt es und wartet beim nächsten Mal, bis dort ein anderes steht. Ob es ankam, sieht er daran, dass sich das Feld ändert.
nummer: wie es an einem Ort aussieht, als Zahl: Gleiches hat dieselbe. Damit merkt sich ein Programm Bilder, ohne sie zu kennen.
deck_auf: anklicken, warten, bis offen liegt, was darunter ist, und dessen nummer. Liegen noch zwei verschiedene offen, wartet er zuerst, bis sie wieder zu sind.
verdeckt: welche Zellen eines Rasters noch zu sind. Damit hört ein Merkspiel erst auf, wenn wirklich nichts mehr zu ist.

Jede Taste geht einzeln durch dieselben Prüfungen wie sonst (Lauf._taste_ok), jeder Klick auch (Lauf._klicke).
"""
from __future__ import annotations

import numpy as np

from .reflexe import Angehalten, Feld, _gruppen, haeufigste

LIEST_S, NOCHMALS_S, WIRKT_S = 5.0, 1.5, 1.5  # so lange wartet er auf ein neues Wort; steht dasselbe so lange da, ist es nochmals gemeint; so schnell muss sich nach dem Tippen etwas tun
UMSONST = 3  # so viele Wörter hintereinander, nach denen sich nichts tat
KEIN_WORT = frozenset({"document", "window", "pane", "image"})  # hier nennt Windows den Titel der Seite, nicht, was dort steht
FEIN, GLEICH, SICHER = 40, 9.0, 20.0  # so viele Punkte je Seite vergleicht er; so ähnlich ist dasselbe Bild im Mittel, wenn es die ganze Zelle füllt; und so, wenn es ein Zeichen auf einem Grund ist
FORM = 0.34  # dazu darf keine Stelle so weit abweichen, gemessen am Abstand zwischen Zeichen und Grund: Ein Kreis und ein Quadrat in derselben Farbe sind im Mittel fast gleich, an den Ecken nicht
ZU_S, AUF_S = 4.0, 1.5  # so lange wartet er, bis zwei verschiedene wieder zu sind; bis eine offen liegt
NOCHMALS = 3  # so oft hintereinander geht er alles, was noch zu ist, ohne ein neues Paar durch


def lies(lauf, f: Feld) -> str:
    """Was dort steht, wie es Windows sagt, ohne den Titel der Seite."""
    from .pfoertner import geschuetzt
    lage = lauf.boden.lage_bei(*lauf._am_schirm(*f.mitte()))
    lauf.halt()
    if geschuetzt(lage):
        raise Angehalten("gesperrt", "Dort steht ein Feld für Passwort oder Karte. Das liest kein Reflex")
    if lage.typ in KEIN_WORT and not lage.sichtbar:
        return ""
    return " ".join(next((t for t in (lage.sichtbar, lage.wert, lage.element) if t), "").split())


def taste_fuer(z: str) -> str:
    return "space" if z == " " else f"shift+{z.lower()}" if len(z.lower()) == 1 and z != z.lower() else z


def tippe(lauf, was, danach=None, wo=None, sekunden=None):
    from .reflexsprache import Fehler
    if type(was) is not str or type(danach) not in (str, type(None)) or type(wo) not in (str, type(None)) or type(sekunden) not in (int, float, type(None)):
        raise Fehler('tippe("wort"): der Name eines Felds, in dem ein Wort steht, oder der Text selbst; danach, wenn nötig, eine Taste')
    L, b, f = lauf, lauf.boden, lauf.felder.get(was)
    wort = was
    if f is not None:
        war, ab, seit, leer = L.getippt.get(was, ("", -1e9)), b.uhr(), None, 0
        ende = ab + min(max(float(LIEST_S if sekunden is None else sekunden), 0.1), 60.0)
        while True:
            wort = lies(L, f)
            if wort and wort != war[0] and (not war[0].endswith(wort) or seit is not None and b.uhr() - seit > 0.4) or wort and b.uhr() - war[1] > NOCHMALS_S:  # ein Rest des alten heisst: Es streicht noch, was getippt ist
                break
            if wort and wort != war[0]:
                seit = seit if seit is not None else b.uhr()
            leer += not wort
            if leer > 8 and not L.woerter:
                raise Fehler(f"was in {was} steht, kennt Windows hier nicht als Text. Lesen Sie die Wörter selbst im Bild und geben Sie sie mit: for w in [\"eins\", \"zwei\"]: tippe(w, wo=\"{was}\")")
            if b.uhr() > ende:
                return ""
            L._schlafe(0.02)
    elif wo is None:  # derselbe Text immer wieder: Gemeint war wohl ein Feld, das es nicht gibt
        L.getippt["", was] = mal = L.getippt.get(("", was), 0) + 1
        if mal > 2:
            raise Fehler(f"ein Feld «{was[:30]}» gibt es nicht, darum tippte er das Wort selbst, schon {mal - 1} Mal. Steht dort, was er tippen soll, geben Sie es als felder mit: name {was[:30]}, art stelle, Box eng um das Wort")
    if len(wort) > 2000:
        raise Fehler("tippe: höchstens 2000 Zeichen")
    f = f or (L._feld(wo) if wo is not None else None)
    davor = _stueck(L, f) if f is not None else None
    blind, L.blind = L.blind, True  # ein einzelner Buchstabe bewirkt oft nichts, was man sieht; ob das Wort ankam, sieht er am Feld
    try:
        for z in wort:
            L._taste(taste_fuer(z))
        if danach:
            L._taste(danach)
    finally:
        L.blind = blind
    if f is None:
        return wort
    if was not in L.felder:
        _bis_zum_naechsten(L, f, davor)
        return wort
    L.getippt[was] = wort, b.uhr()
    bis = b.uhr() + WIRKT_S
    while b.uhr() < bis:
        if L._viel(*L._anders(davor, _stueck(L, f))):
            L.woerter, L.umsonst = L.woerter + 1, 0
            return wort
        L._schlafe(0.01)
    L.umsonst += 1
    if L.umsonst >= UMSONST:
        raise Angehalten("wirkungslos", f"Er tippte {UMSONST} Mal, was in {was} steht, und dort änderte sich nichts: Zuerst ins Spiel oder ins Eingabefeld klicken, oder danach eine Taste: tippe(\"{was}\", \"space\")", "ohne_wirkung")
    return wort


def _bis_zum_naechsten(L, f: Feld, davor) -> None:
    """Die Wörter kennt er, lesen kann er dort nichts: Wann steht das nächste da? Manches Spiel streicht zuerst, was getippt ist, und wechselt dann, manches wechselt gleich. Das zeigt sich an den ersten Wörtern: so lange wartet er
    nach der letzten Änderung noch, ob eine weitere kommt."""
    b, ab = L.boden, L.boden.uhr()
    letztes, um = davor, None
    warten = 0.45 if len(L.wechselt_nach) < 3 else min(1.5 * max(L.wechselt_nach[-5:]) + 0.05, 0.6)
    erste = None
    while b.uhr() - (um or ab) < (warten if um is not None else WIRKT_S):
        jetzt = _stueck(L, f)
        if L._viel(*L._anders(letztes, jetzt)):
            um, letztes, erste = b.uhr(), jetzt, erste or b.uhr()
        L._schlafe(0.005)
    if um is None:
        L.umsonst += 1
        if L.umsonst >= UMSONST:
            raise Angehalten("wirkungslos", f"Er tippte {UMSONST} Wörter, und im Feld {f.name} änderte sich nichts: Zuerst ins Spiel oder ins Eingabefeld klicken", "ohne_wirkung")
        return
    L.wechselt_nach.append(um - erste)
    L.woerter, L.umsonst = L.woerter + 1, 0


def _stueck(L, f: Feld):
    L._bild = None
    return L._stueck(f).copy()


def _gegend(L, ort, y, zeile) -> Feld:
    """Das Stück um diesen Ort: das ganze Feld, die Zelle ohne ihren Rand, oder ein kleines Quadrat."""
    if type(ort) in (tuple, list) and y is None:
        ort, y, zeile = (*ort, None, None)[:3]
    if type(ort) is str:
        f = L._feld(ort)
        if y is None:
            return f
        x, y = L._ort(ort, y, zeile)
        b, h = 0.84 * f.b / f.spalten, 0.84 * f.h / f.zeilen
        return Feld("", "stelle", x - b / 2, y - h / 2, b, h)
    x, y = L._ort(ort, y, zeile)
    return Feld("", "stelle", x - 24, y - 24, 48, 48)


def _klein(bild, fein: int = FEIN):
    """fein mal fein Punkte, jeder der Durchschnitt seines Stücks."""
    h, b = bild.shape[:2]
    ys, xs = np.linspace(0, h, fein + 1).astype(int), np.linspace(0, b, fein + 1).astype(int)
    summe = np.zeros((h + 1, b + 1, 3))
    summe[1:, 1:] = bild.astype(float).cumsum(axis=0).cumsum(axis=1)
    y0, y1, x0, x1 = np.minimum(ys[:-1], h - 1), np.maximum(ys[1:], ys[:-1] + 1), np.minimum(xs[:-1], b - 1), np.maximum(xs[1:], xs[:-1] + 1)
    y1, x1 = np.minimum(y1, h), np.minimum(x1, b)
    stueck = summe[np.ix_(y1, x1)] - summe[np.ix_(y0, x1)] - summe[np.ix_(y1, x0)] + summe[np.ix_(y0, x0)]
    return stueck / ((y1 - y0)[:, None] * (x1 - x0)[None, :])[:, :, None]


def _grund(bild):
    """Worauf das Zeichen steht: die häufigste Farbe, ausser sie reicht nirgends an den Rand. Dann ist sie das Zeichen selbst, gross genug, um mehr zu füllen als sein Grund."""
    farbe = haeufigste(bild)[0]
    rand = np.concatenate([bild[:4].reshape(-1, 3), bild[-4:].reshape(-1, 3), bild[:, :4].reshape(-1, 3), bild[:, -4:].reshape(-1, 3)])[None]
    return farbe if (np.abs(rand.astype(np.int16) - np.array(farbe, np.int16)).max(axis=2) <= 40).mean() >= 0.1 else haeufigste(rand)[0]


def _merkmal(bild) -> tuple:
    """(Grund, Breite, Höhe, Bild) dessen, was mitten auf dem Grund steht, ohne den Rand: Claude schätzt ein Raster nur ungefähr, dann sitzt dasselbe Zeichen in jeder Zelle etwas anders. Steht nichts darauf, ist das Bild None.
    Füllt es alles aus (ein Foto), gilt das ganze Stück."""
    grund = np.array(_grund(bild), float)
    da = np.abs(bild.astype(float) - grund).max(axis=2) > 40
    ys, xs = np.nonzero(da)
    if len(ys) < 0.002 * da.size:
        return grund, 0, 0, None
    h, b = da.shape
    innen = [k for k in _gruppen(da, ys, xs) if k[0] > 2 and k[2] > 2 and k[1] < h - 2 and k[3] < b - 2 and max(k[1] - k[0], k[3] - k[2]) >= 6]
    if not innen:
        return (grund, 0, 0, None) if da[h // 4:h - h // 4, b // 4:b - b // 4].mean() < 0.01 else (grund, b, h, _klein(bild))
    o, u, l, r = min(k[0] for k in innen), max(k[1] for k in innen), min(k[2] for k in innen), max(k[3] for k in innen)
    ys, xs = np.nonzero(da[o:u, l:r])  # die Kästen sind nur auf drei Punkte genau
    o, u, l, r = o + ys.min(), o + ys.max() + 1, l + xs.min(), l + xs.max() + 1
    return grund, int(r - l), int(u - o), _klein(bild[o:u, l:r], 24)


def _verschieden(a: tuple, b: tuple) -> float:
    """Wie verschieden zwei Merkmale sind, 0 bis 255."""
    if np.abs(a[0] - b[0]).max() > 40 or (a[3] is None) != (b[3] is None):
        return 255.0
    if a[3] is None:
        return float(np.abs(a[0] - b[0]).max()) / 8
    if a[3].shape != b[3].shape or any(abs(p - q) > 4 + 0.08 * max(p, q) for p, q in zip(a[1:3], b[1:3])):
        return 100.0
    p, q = a[3], b[3]
    return min(float(np.abs(p[1:-1, 1:-1] - q[1 + dy:len(q) - 1 + dy, 1 + dx:len(q) - 1 + dx]).mean()) for dy in (-1, 0, 1) for dx in (-1, 0, 1))


def _weicht_ab(a: tuple, b: tuple) -> float:
    """Wie weit weichen zwei Zeichen dort ab, wo sie am verschiedensten sind? 1: so weit wie Zeichen und Grund. Der Saum, an dem dasselbe Zeichen einmal etwas anders liegt, ist schmal und fällt im Mittel über drei mal drei Punkte weg."""
    p, q = a[3], b[3]
    kontrast = max(float(np.percentile(np.abs(x[3] - x[0]).max(axis=2), 90)) for x in (a, b))
    aus = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            d = np.pad(p[1:-1, 1:-1] - q[1 + dy:len(q) - 1 + dy, 1 + dx:len(q) - 1 + dx], ((1, 1), (1, 1), (0, 0)), mode="edge")
            weich = sum(d[1 + i:d.shape[0] - 1 + i, 1 + k:d.shape[1] - 1 + k] for i in (-1, 0, 1) for k in (-1, 0, 1)) / 9
            aus.append(float(np.sort(np.abs(weich).max(axis=2).ravel())[-12:].mean()))
    return min(aus) / max(kontrast, 20.0)


def _dasselbe(L, a: tuple, b: tuple) -> bool:
    weit, streng = _verschieden(a, b), 0.5 if L.streng else 1.0  # streng: Zwei, die er für gleich hielt, blieben nicht liegen
    if a[3] is None or b[3] is None or a[3].shape != b[3].shape or len(a[3]) == FEIN:
        return weit < GLEICH * streng
    return weit < SICHER * streng and _weicht_ab(a, b) < FORM * streng


def nummer(lauf, ort, y=None, zeile=None) -> int:
    L = lauf
    klein = _merkmal(L._stueck(_gegend(L, ort, y, zeile)))
    if n := _kennt(L, klein):
        return n
    if len(L.gesehenes) >= 200:
        return 0
    L.gesehenes.append(klein)
    return len(L.gesehenes)


def _kennt(L, klein: tuple) -> int:
    """Seine Nummer, 0: noch nie gesehen."""
    wie = [(_verschieden(klein, k), i) for i, k in enumerate(L.gesehenes)]
    return next((i + 1 for _, i in sorted(wie) if _dasselbe(L, klein, L.gesehenes[i])), 0)


def _warte_bis_zu(L) -> None:
    """Liegen noch zwei offen, die nicht zusammengehören, warten, bis sie wieder zu sind."""
    if len(L.offen) < 2:
        return
    b, ((fa, na, za), (fb, nb, zb)) = L.boden, L.offen[-2:]
    ab, seit = b.uhr(), None
    while na != nb and b.uhr() < ab + ZU_S:
        L._bild = None
        jetzt = [_merkmal(L._stueck(f)) for f in (fa, fb)]
        if _kennt(L, jetzt[0]) != na and _kennt(L, jetzt[1]) != nb:
            seit = seit or b.uhr()
            if all(_dasselbe(L, m, z) for m, z in zip(jetzt, (za, zb))) or b.uhr() - seit > 0.3:  # sie drehen sich noch, oder sehen zu etwas anders aus als davor
                L.zu_nach = max(L.zu_nach, b.uhr() - L.offen_um)
                break
        L._schlafe(0.02)
    if na == nb:
        L.gleiche.append((fa, fb, L.offen[-2][2], L.offen[-1][2], b.uhr()))
    L.offen = []


def _stimmen_die_paare(L, alle: bool = False) -> None:
    """Was er für ein Paar hielt, muss offen bleiben. Liegt es wieder zu, sahen sich nur zwei verschiedene ähnlich: Von jetzt an vergleicht er strenger."""
    warten = 1.4 * L.zu_nach + 0.2 if L.zu_nach else 1.5
    for p in list(L.gleiche):
        if not alle and L.boden.uhr() - p[4] < warten:
            continue
        if (rest := p[4] + warten - L.boden.uhr()) > 0:
            L._schlafe(rest)
        L._bild = None
        L.gleiche.remove(p)
        if all(vorher is not None and _dasselbe(L, _merkmal(L._stueck(f)), vorher) for f, vorher in ((p[0], p[2]), (p[1], p[3]))):
            L.streng = True
        else:
            L.paare += 1


def deck_auf(lauf, ort, y=None, zeile=None) -> int:
    L, b, f = lauf, lauf.boden, _gegend(lauf, ort, y, zeile)
    if len(L.offen) == 1 and max(abs(L.offen[0][0].x - f.x), abs(L.offen[0][0].y - f.y)) < 2:  # die liegt schon offen
        return L.offen[0][1]
    _warte_bis_zu(L)
    _stimmen_die_paare(L)
    zu = _merkmal(_stueck(L, f))
    for _ in range(3):
        davor = _stueck(L, f)
        L._klicke(ort, y, zeile, "left_click", "klick")
        L.programm.neues_bild()
        if L._blicke(lambda: L._viel(*L._anders(davor, L._stueck(f))), _steht(L, f), b.uhr() + AUF_S, 2):
            break
    n = nummer(L, ort, y, zeile)
    L._schlafe(0.05)  # dreht sie sich erst um?
    L._bild = None
    if (m := nummer(L, ort, y, zeile)) != n:
        L._blicke(lambda: True, _steht(L, f), b.uhr() + AUF_S, 3)
        m = nummer(L, ort, y, zeile)
    if len(L.offen) == 1 and L.gesehenes[L.offen[0][1] - 1][3] is not None and _merkmal(L._stueck(L.offen[0][0]))[3] is None and _merkmal(L._stueck(f))[3] is None:  # beide sind gleich verschwunden: Dann gehörten sie zusammen
        m = L.offen[0][1]
    L.offen, L.offen_um = [*L.offen, (f, m, zu)][-4:], b.uhr()
    L.programm.neues_bild()
    return m


def verdeckt(lauf, feld) -> list:
    """Die Zellen eines Rasters, die noch zu sind, als Orte (feld, spalte, zeile). Beim ersten Mal merkt er sich, wie jede zu aussieht; offen liegende Paare und leere Plätze zählen schon dann nicht."""
    from .reflexsprache import Fehler
    L, f = lauf, lauf._feld(feld, ("raster",))
    if not f.spalten or not f.zeilen:
        raise Fehler("verdeckt braucht ein raster: das Feld um alle Karten, mit spalten und zeilen")
    _warte_bis_zu(L)
    _stimmen_die_paare(L, alle=True)
    if f.x > 12:  # neben die Karten: Unter der Maus sieht manche anders aus
        L.boden.bewege(*L._am_schirm(f.x - 8, f.y + f.h / 2))
        L._schlafe(0.1)
    L._bild = None
    jetzt = {(s, z): _merkmal(L._stueck(_gegend(L, feld, s, z))) for z in range(f.zeilen) for s in range(f.spalten)}
    if (war := L.zu.get(feld)) is None:
        war = L.zu[feld] = _was_zu_ist(L, f, jetzt)
        L.paare, L.ohne = 0, 0
        return [(feld, *o) for o in war]
    zu = [(feld, *o) for o, m in war.items() if _dasselbe(L, jetzt[o], m)]
    neu, L.paare = L.paare, 0
    if len(zu) == len(war) and 4 * neu >= len(war):  # alles liegt wieder da wie am Anfang: Das ist schon die nächste Runde
        return []
    L.ohne = 0 if neu else L.ohne + 1
    if zu and L.ohne >= NOCHMALS:
        raise Angehalten("steht", f"{len(zu)} Karten sind noch zu, und er fand darunter kein Paar mehr. Decken Sie zwei davon selbst auf und sehen Sie nach, was dort geschieht", "ohne_paar")
    einzeln = [o for o in jetzt if len(L.offen) == 1 and (g := _gegend(L, feld, *o)) and max(abs(L.offen[0][0].x - g.x), abs(L.offen[0][0].y - g.y)) < 2]  # die eine, die gerade offen liegt, kommt zuerst dran
    return zu + [(feld, *o) for o in einzeln if zu]


def _was_zu_ist(L, f: Feld, jetzt: dict) -> dict:
    """Was am Anfang zu ist: Rückseiten sehen alle gleich aus, offene Paare nur je zu zweit, und wo nichts mehr liegt, sieht es aus wie zwischen den Karten. Sieht jede anders aus (Nummern auf der Rückseite), sind alle gemeint."""
    bild, b, h = L._stueck(f), f.b / f.spalten, f.h / f.zeilen
    fugen = [bild[:, min(int(i * b), bild.shape[1] - 1)] for i in range(1, f.spalten)] + [bild[min(int(i * h), bild.shape[0] - 1)] for i in range(1, f.zeilen)]
    fuge = np.array(haeufigste(np.concatenate(fugen)[None])[0], float) if fugen else None
    leer = {o for o, m in jetzt.items() if m[3] is None and fuge is not None and np.abs(m[0] - fuge).max() < 12}
    da = {o: m for o, m in jetzt.items() if o not in leer} or jetzt
    gruppen: list[list] = []
    for o, m in da.items():
        g = next((g for g in gruppen if _dasselbe(L, m, da[g[0]])), None)
        g.append(o) if g is not None else gruppen.append([o])
    gruppen.sort(key=len, reverse=True)
    return {o: da[o] for o in gruppen[0]} if len(gruppen[0]) > 2 else da


def _steht(L, f: Feld):
    vorher = None

    def steht() -> bool:
        nonlocal vorher
        davor, vorher = vorher, L._stueck(f).copy()
        return davor is not None and not L._viel(*L._anders(davor, vorher))
    return steht
