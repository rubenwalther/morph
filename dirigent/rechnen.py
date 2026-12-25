"""Rechnet Kurven aus einem Ausdruck in x ("x^2 - 2", "sin(x)/x"): Claude schreibt zwölf Zeichen statt vierzig Punkte, das ist
der grösste Teil der Wartezeit bei einem Graphen. Ebenso Flächen aus einem in x und y (ueber_ebene). Nie eval: nur Zahlen, die Namen, Grundrechenarten und
eine feste Liste von Funktionen."""
from __future__ import annotations

import ast
import math
import operator
import re
from functools import lru_cache
from itertools import groupby

import numpy as np

FUNKTIONEN = {n: getattr(math, n) for n in ("sin", "cos", "tan", "exp", "sqrt", "atan", "sinh", "cosh", "tanh")} | {"log": math.log, "ln": math.log, "abs": abs}
KONSTANTEN = {"pi": math.pi, "π": math.pi, "e": math.e}
RECHNEN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
PUNKTE = 81
VIELE = {n: getattr(np, n) for n in ("sin", "cos", "tan", "exp", "sqrt", "sinh", "cosh", "tanh")} | {"atan": np.arctan, "log": np.log, "ln": np.log, "abs": np.abs}  # dieselben für viele Stellen auf einmal
GROSS = 1e9  # darüber gibt es am Bildschirm nichts mehr zu unterscheiden


class AusdruckFehler(ValueError):
    pass


def _baum(k, namen=("x",), funktionen=FUNKTIONEN):
    """Übersetzt den geprüften Baum in eine Funktion von x (oder x und y). Alles Unbekannte ist ein Fehler."""
    if isinstance(k, ast.Expression):
        return _baum(k.body, namen, funktionen)
    if isinstance(k, ast.Constant) and isinstance(k.value, (int, float)) and not isinstance(k.value, bool):
        wert = float(k.value)  # Kommazahlen: 9**9**9 läuft über statt den Rechner zu beschäftigen
        return lambda *w: wert
    if isinstance(k, ast.Name):
        if k.id in namen:
            return lambda *w, i=namen.index(k.id): w[i]
        if k.id in KONSTANTEN:
            return lambda *w, c=KONSTANTEN[k.id]: c
    if isinstance(k, ast.UnaryOp) and isinstance(k.op, (ast.USub, ast.UAdd)):
        a, vz = _baum(k.operand, namen, funktionen), -1.0 if isinstance(k.op, ast.USub) else 1.0
        return lambda *w: vz * a(*w)
    if isinstance(k, ast.BinOp) and type(k.op) in RECHNEN:
        a, b, op = _baum(k.left, namen, funktionen), _baum(k.right, namen, funktionen), RECHNEN[type(k.op)]
        return lambda *w: op(a(*w), b(*w))
    if isinstance(k, ast.Call) and isinstance(k.func, ast.Name) and k.func.id in funktionen and len(k.args) == 1 and not k.keywords:
        f, a = funktionen[k.func.id], _baum(k.args[0], namen, funktionen)
        return lambda *w: f(a(*w))
    raise AusdruckFehler(f"nur {', '.join(namen)}, Zahlen, + - * / ^ und " + ", ".join(FUNKTIONEN))


def _lies(ausdruck: str, namen=("x",), funktionen=FUNKTIONEN):
    """Ein Ausdruck, wie man ihn schreibt ("2x²"), als Funktion."""
    text = ausdruck.strip().replace("^", "**").replace("·", "*").replace("−", "-").replace("²", "**2").replace("³", "**3")
    text = re.sub(r"(?<![\w.])((?>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?))\s*(?=[A-Za-zπ(])", r"\1*", text)  # 2x, 3sin(x), 2(x+1); 1e-3 bleibt eine Zahl
    text = re.sub(r"\)\s*(?=[A-Za-zπ\d(])", ")*", text)
    text = re.sub(rf"\b({'|'.join(namen)})\s*(?=\()", r"\1*", text)
    if len(namen) > 1:
        text = re.sub(rf"\b[{''.join(namen)}]{{2,3}}\b", lambda m: "*".join(m[0]), text)  # xy
    try:
        return _baum(ast.parse(text, mode="eval"), namen, funktionen)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
        raise e if isinstance(e, AusdruckFehler) else AusdruckFehler(f"'{ausdruck[:30]}' ist kein Ausdruck in {' und '.join(namen)}") from None


def ueber_ebene(ausdruck: str):
    """Die Höhe über einer Ebene als Funktion von x und y, für viele Stellen auf einmal (numpy). Wo sie nicht definiert ist, gibt sie nan. r ist der Abstand von der Mitte."""
    if not ausdruck.strip() or len(ausdruck) > 400:
        raise AusdruckFehler("ausdruck in x und y mit höchstens 400 Zeichen")
    allein = r"(?<![A-Za-z_]){}(?![A-Za-z_])"
    if re.search(allein.format("z"), ausdruck) and not re.search(allein.format("y"), ausdruck):  # im Modell heisst die zweite Richtung der Ebene z
        ausdruck = re.sub(allein.format("z"), "y", ausdruck)
    f = _lies(ausdruck, ("x", "y", "r"), VIELE)

    def hoehe(x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)

        def rechne(x, y):
            return np.array(np.broadcast_to(f(x, y, np.hypot(x, y)), x.shape), float)
        with np.errstate(all="ignore"):
            try:
                h = rechne(x, y)
                if np.isnan(h).any():  # sin(r)/r in der Mitte: Dicht daneben gibt es den Wert
                    h = np.where(np.isnan(h), rechne(x + 1e-7, y + 1.3e-7), h)
            except (ArithmeticError, ValueError, TypeError):
                return np.full(x.shape, np.nan)
        return np.clip(h, -GROSS, GROSS)  # an einem Pol endlich, wo es keinen Wert gibt, bleibt es nan
    return hoehe


def _wert(f, x: float) -> float | None:
    """Der Wert an einer Stelle; None: Hier ist nichts."""
    try:
        y = f(x)
    except (ArithmeticError, ValueError, TypeError):
        return None
    return y if isinstance(y, float) and y == y else None


def _pole(f, xs: list, punkte: list) -> dict[int, float]:
    """{i: x}: Zwischen der Stelle i und der nächsten läuft die Kurve bei x ins Unendliche. Das zeigt nur der Blick aus der Nähe, nicht die Höhe der Punkte, die zufällig daneben liegen:
    Einer Spitze, die endet, fügt jedes Hineinzoomen weniger hinzu, bei einem Pol hört es nicht auf."""
    pole, ys = {}, sorted(p[1] for p in punkte if p)
    mitte = ys[len(ys) // 2]
    for i, p in enumerate(punkte):
        daneben = [*punkte[max(i - 1, 0):i], *punkte[i + 1:i + 2]]
        for vz in (1, -1):
            if p is None or any(q and vz * q[1] > vz * p[1] for q in daneben) or all(q and q[1] == p[1] for q in daneben):
                continue  # nur wo sie am höchsten oder am tiefsten ist, kann es daneben weitergehen
            l, r, x, hoehen = xs[max(i - 1, 0)], xs[min(i + 1, len(xs) - 1)], p[0], [vz * p[1]]
            while len(hoehen) < 12 and hoehen[-1] < GROSS:
                nah = [(vz * y, q) for q in (l + (r - l) * j / 20 for j in range(21)) if (y := _wert(f, q)) is not None]
                h, x = max([(hoehen[-1], x), *nah])
                hoehen.append(h)
                l, r = max(l, x - (r - l) / 20), min(r, x + (r - l) / 20)
            if hoehen[-1] >= GROSS or hoehen[-1] - hoehen[-4] > 1e-3 * abs(hoehen[-1] - vz * mitte) + 1e-9 * abs(hoehen[-1]):
                pole[i if x > p[0] else i - 1] = x
    return pole


@lru_cache(maxsize=64)  # die Grenzen und die Stücke eines Graphen kommen aus denselben Punkten
def _abgetastet(ausdruck: str, von: float, bis: float, n: int) -> tuple:
    """(Funktion, Punkte; None: hier ist nichts, Pole)."""
    text = ausdruck.strip()
    if not text or len(text) > 80 or not (abs(von) < GROSS and abs(bis) < GROSS) or bis - von < 1e-9:
        raise AusdruckFehler("ausdruck in x mit höchstens 80 Zeichen, von kleiner als bis")
    f, xs = _lies(text), [von + (bis - von) * i / (n - 1) for i in range(n)]
    punkte = [(x, y) if (y := _wert(f, x)) is not None and abs(y) < GROSS else None for x in xs]
    if sum(p is not None for p in punkte) < 2:
        raise AusdruckFehler(f"'{ausdruck[:30]}' ist zwischen {von:g} und {bis:g} nicht definiert")
    return f, punkte, _pole(f, xs, punkte)


def sichtbar(ausdruck: str, von: float, bis: float, n: int = PUNKTE) -> tuple[float, float]:
    """Von wo bis wo die Kurve in der Höhe geht. Ganz, wo sie endet; läuft sie ins Unendliche oder ist sie an ihrem Anfang oder Ende ungleich viel höher als sonst, nur ein Stück weit."""
    _, punkte, pole = _abgetastet(ausdruck, von, bis, n)
    ys = sorted(p[1] for p in punkte if p)
    unten, oben = ys[len(ys) // 10], ys[-1 - len(ys) // 10]
    spanne = oben - unten
    luft = 1.5 * spanne or max(1.0, abs(oben))
    lo, hi = unten - luft, oben + luft
    for vz, bei, grenze in ((-1, unten, lo), (1, oben, hi)):
        for drueber, lauf in groupby(range(n), lambda i: punkte[i] is not None and vz * punkte[i][1] > vz * grenze):  # noqa: B023
            i = list(lauf)
            if not drueber or any(j in pole for j in (i[0] - 1, *i)):
                continue  # was in einen Pol läuft, endet nirgends
            y, spitze = max((vz * punkte[j][1], j) for j in i)
            if spitze not in (0, n - 1) or y - vz * bei <= 25 * spanne:
                lo, hi = min(lo, vz * y), max(hi, vz * y)
    return max(lo, ys[0]), min(hi, ys[-1])


def _ast(f, p: tuple, pol: float, lo: float, hi: float, nah: float) -> list:
    """Von einem Punkt weiter zum Pol, bis genau an den Rand des Sichtbaren. nah: Was näher am Pol liegt, ist am Bildschirm derselbe Strich."""
    aus, (x, y) = [], p
    while abs(x - pol) > nah and (y2 := _wert(f, x2 := (x + pol) / 2)) is not None:
        if not lo <= y2 <= hi:
            grenze = hi if y2 > hi else lo
            return aus if y == grenze else [*aus, (x + (grenze - y) / (y2 - y) * (x2 - x), grenze)]
        x, y = x2, y2
        aus.append((x, y))
    y = _wert(f, pol + (p[0] - pol) * 1e-9)
    return aus if y is None or lo <= y <= hi else [*aus, (pol, hi if y > hi else lo)]


def kurve(ausdruck: str, von: float, bis: float, n: int = PUNKTE, feld: tuple[float, float] | None = None) -> list[list[list[float]]]:
    """Die Kurve in Stücken. Wo sie nicht definiert ist oder ins Unendliche läuft, hört ein Stück auf und ein neues beginnt: Die
    beiden Äste von 1/x verbindet nie eine Linie. feld: So weit reicht der Graph in der Höhe wegen der anderen Kurven und Marken, darin fehlt kein Stück."""
    (f, punkte, pole), (lo, hi) = _abgetastet(ausdruck, von, bis, n), sichtbar(ausdruck, von, bis, n)
    if feld:
        lo, hi = min(lo, feld[0]), max(hi, feld[1])
    drin = lambda p: p is not None and lo <= p[1] <= hi  # noqa: E731
    stuecke, stueck, vor = [], [], None
    for i, p in enumerate([*punkte, None]):
        if i - 1 in pole:
            zum_pol = lambda q: _ast(f, q, pole[i - 1], lo, hi, (bis - von) / 2000) if drin(q) else []  # noqa: B023,E731
            stuecke.append(stueck + zum_pol(vor))
            stueck = zum_pol(p)[::-1]
        elif vor is not None and p is not None and drin(p) != drin(vor):  # bis genau an den Rand des Sichtbaren
            grenze = hi if max(p[1], vor[1]) > hi else lo
            t = (grenze - vor[1]) / (p[1] - vor[1])
            stueck.append((vor[0] + t * (p[0] - vor[0]), grenze))
        if drin(p):
            stueck.append(p)
        else:
            stuecke.append(stueck)
            stueck = []
        vor = p
    return [[[round(x, 6), round(y, 6)] for x, y in s] for s in stuecke if len(s) > 1]
