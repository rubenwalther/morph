"""Rechnet Kurven aus einem Ausdruck in x ("x^2 - 2", "sin(x)/x"): Claude schreibt zwölf Zeichen statt vierzig Punkte, das ist
der grösste Teil der Wartezeit bei einem Graphen. Nie eval: nur Zahlen, x, Grundrechenarten und eine feste Liste von Funktionen."""
from __future__ import annotations

import ast
import math
import operator
import re

FUNKTIONEN = {n: getattr(math, n) for n in ("sin", "cos", "tan", "exp", "sqrt", "atan", "sinh", "cosh", "tanh")} | {"log": math.log, "ln": math.log, "abs": abs}
KONSTANTEN = {"pi": math.pi, "π": math.pi, "e": math.e}
RECHNEN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
PUNKTE = 81
GROSS = 1e9  # darüber gibt es am Bildschirm nichts mehr zu unterscheiden


class AusdruckFehler(ValueError):
    pass


def _baum(k):
    """Übersetzt den geprüften Baum in eine Funktion von x. Alles Unbekannte ist ein Fehler."""
    if isinstance(k, ast.Expression):
        return _baum(k.body)
    if isinstance(k, ast.Constant) and isinstance(k.value, (int, float)) and not isinstance(k.value, bool):
        wert = float(k.value)  # Kommazahlen: 9**9**9 läuft über statt den Rechner zu beschäftigen
        return lambda x: wert
    if isinstance(k, ast.Name):
        if k.id == "x":
            return lambda x: x
        if k.id in KONSTANTEN:
            return lambda x, c=KONSTANTEN[k.id]: c
    if isinstance(k, ast.UnaryOp) and isinstance(k.op, (ast.USub, ast.UAdd)):
        a, vz = _baum(k.operand), -1.0 if isinstance(k.op, ast.USub) else 1.0
        return lambda x: vz * a(x)
    if isinstance(k, ast.BinOp) and type(k.op) in RECHNEN:
        a, b, op = _baum(k.left), _baum(k.right), RECHNEN[type(k.op)]
        return lambda x: op(a(x), b(x))
    if isinstance(k, ast.Call) and isinstance(k.func, ast.Name) and k.func.id in FUNKTIONEN and len(k.args) == 1 and not k.keywords:
        f, a = FUNKTIONEN[k.func.id], _baum(k.args[0])
        return lambda x: f(a(x))
    raise AusdruckFehler("nur x, Zahlen, + - * / ^ und " + ", ".join(FUNKTIONEN))


def kurve(ausdruck: str, von: float, bis: float, n: int = PUNKTE) -> list[list[list[float]]]:
    """Die Kurve in Stücken. Wo sie nicht definiert ist oder ins Unendliche läuft, hört ein Stück auf und ein neues beginnt: Die
    beiden Äste von 1/x verbindet nie eine Linie."""
    text = ausdruck.strip()
    if not text or len(text) > 80 or not (abs(von) < GROSS and abs(bis) < GROSS) or bis - von < 1e-9:
        raise AusdruckFehler("ausdruck in x mit höchstens 80 Zeichen, von kleiner als bis")
    text = text.replace("^", "**").replace("·", "*").replace("−", "-").replace("²", "**2").replace("³", "**3")
    text = re.sub(r"(?<![\w.])((?>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?))\s*(?=[A-Za-zπ(])", r"\1*", text)  # 2x, 3sin(x), 2(x+1); 1e-3 bleibt eine Zahl
    text = re.sub(r"\)\s*(?=[A-Za-zπ\d(])", ")*", text)
    text = re.sub(r"\bx\s*(?=\()", "x*", text)
    try:
        f = _baum(ast.parse(text, mode="eval"))
    except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
        raise e if isinstance(e, AusdruckFehler) else AusdruckFehler(f"'{ausdruck[:30]}' ist kein Ausdruck in x") from None
    punkte: list = []  # None: hier ist nichts
    for i in range(n):
        x = von + (bis - von) * i / (n - 1)
        try:
            y = f(x)
        except (ArithmeticError, ValueError, TypeError):
            y = None
        if isinstance(y, float) and abs(y) < GROSS:  # auch nan fällt hier weg
            punkte.append((x, y))
        else:
            punkte.append(None)
    ys = sorted(p[1] for p in punkte if p)
    if len(ys) < 2:
        raise AusdruckFehler(f"'{ausdruck[:30]}' ist zwischen {von:g} und {bis:g} nicht definiert")
    unten, oben = ys[len(ys) // 10], ys[-1 - len(ys) // 10]
    luft = 1.5 * (oben - unten) or max(1.0, abs(oben))
    lo, hi = unten - luft, oben + luft
    stuecke, stueck, vor = [], [], None
    for p in [*punkte, None]:
        drin = p is not None and lo <= p[1] <= hi
        if vor is not None and p is not None and drin != (lo <= vor[1] <= hi):  # bis genau an den Rand des Sichtbaren
            grenze = hi if max(p[1], vor[1]) > hi else lo
            t = (grenze - vor[1]) / (p[1] - vor[1])
            stueck.append([vor[0] + t * (p[0] - vor[0]), grenze])
        if drin:
            stueck.append([p[0], p[1]])
        elif stueck:
            stuecke.append(stueck)
            stueck = []
        vor = p
    return [[[round(x, 6), round(y, 6)] for x, y in s] for s in stuecke if len(s) > 1]
