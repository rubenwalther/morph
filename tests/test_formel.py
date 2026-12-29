"""Formeln lesen: Was Claude schreibt, darf an der Tafel nie etwas anderes bedeuten."""
import json
import time

import pytest

from morph.graphics.formula import parse, flat_text, size_of


@pytest.mark.parametrize("tex,soll", [
    ("n!=n(n-1)!", "n! = n(n − 1)!"), ("0!=1", "0! = 1"), ("x != 0", "x ≠ 0"), (r"a \not= b", "a ≠ b"), (r"x\not\in A", "x ∉ A"),
    ("X ~ N(0,1)", "X ∼ N(0,1)"), ("x & (x-1)", "x & (x − 1)"), ("x^(n+1)", "xⁿ⁺¹"), ("f^(n)(x)", "f^{(n)}(x)"), ("e^-x", "e^{−x}"),
    (r"\frac{a}{b}c", "(a/b)c"), (r"\frac{dy}{dx}y", "(dy/(dx))y"), (r"\frac1{2x}", "1/(2x)"), (r"\sqrt{x}y", "√(x)y"), (r"{a+b \over c}", "(a + b)/c"),
    (r"\overline{AB}", "A\u0305B\u0305"), (r"\hat f", "f\u0302"), (r"\vec{AB}", "vec(AB)"), (r"\log_2 n + n\log n", "log₂ n + n log n"), (r"\det(A-\lambda I)=0", "det(A − λI) = 0"),
    (r"\neg(p \land q) \iff \neg p \lor \neg q", "¬(p ∧ q) ⇔ ¬p ∨ ¬q"), (r"\{x \in \mathbb{R} \mid x>0\}", "{x ∈ ℝ | x > 0}"), (r"\left\| A - A_k \right\|_2 = \sigma_{k+1}", "‖A − A_k‖₂ = σ_{k+1}"),
    ("5$ + 10$", "5$ + 10$"), ("$x^2$", "x²"), ("*p = 42", "*p = 42"), ("3 * 4", "3 · 4"), ("AHV-Beitrag = 5.3 %", "AHV-Beitrag = 5.3 %"), (r"A^\top A", "A^TA"), (r"\pi r^2", "πr²"),
    (r"\lfloor x \rfloor", "⌊x⌋"), (r"\frac{-b \pm \sqrt{b^2-4ac}}{2a}", "(−b ± √(b² − 4ac))/(2a)"), (r"100\,\%", "100 %"), (r"\unbekannt x", "unbekannt x")])
def test_bedeutung_bleibt(tex, soll):
    assert flat_text(parse(tex)) == soll


def test_matrizen_faelle_und_mehrzeilige_rechnungen():
    p = parse(r"\begin{pmatrix} a & b \\ c & d \end{pmatrix}^{-1}")
    assert p == [["gitter", "(", ")", "c", [[["a"], ["b"]], [["c"], ["d"]]]], ["hoch", ["−1"]]]
    f = parse(r"f(x) = \begin{cases} x^2 & \text{falls } x \ge 0 \\ -x & \text{sonst} \end{cases}")[1]
    assert f[:4] == ["gitter", "{", "", "l"] and f[4][1] == [["−x"], ["sonst"]] and f[4][0][1] == ["falls x ≥ 0"]
    z = parse(r"T(n) &= 2T(n/2) + n \\ &= 4T(n/4) + 2n")
    assert z[0][3] == "rl" and len(z[0][4]) == 2 and z[0][4][1][0] == []


def test_grenzen_stehen_am_richtigen_zeichen():
    assert parse(r"\sum_{i=1}^{n} i")[0] == ["grenzen", ["∑"], ["n"], ["i=1"], 1.5]
    assert parse(r"\lim_{h \to 0} h")[0] == ["grenzen", ["lim"], [], ["h→0"], 1]
    k = parse(r"\prod_{\substack{m=0 \\ m\neq j}}^{k} x")[0]
    assert k[2] == ["k"] and [z[0] for z in k[3][0][4]] == [["m=0"], ["m≠j"]]


def test_akzente_verschwinden_nie():
    for befehl, art in (("hat", "hut"), ("bar", "strich"), ("overline", "strich"), ("vec", "pfeil"), ("tilde", "tilde"), ("dot", "punkt"), ("ddot", "punkte")):
        assert parse(rf"\{befehl}{{x}} + 1")[0] == ["akzent", art, ["x"]]


@pytest.mark.parametrize("unfug", ["", "\\", "{" * 5000, "}" * 50, r"\frac" * 300, r"\frac{}{}", r"\sqrt{}", "^^__", r"\left(" * 100, r"\begin{pmatrix}" * 100, r"\begin{pmatrix} a", r"\end{x}", "&\\\\" * 300,
                                   r"\substack{}", "a_" * 400, "\x00\u202e", r"\right)", r"\sqrt[", "((((" * 300, r"\not", r"{\over}"])
def test_unfug_wirft_nichts_um(unfug):
    t = time.monotonic()
    b = parse(unfug)
    m = size_of(b)
    json.dumps(b)
    flat_text(b)
    assert time.monotonic() - t < 0.5 and all(0 <= v < 1e5 for v in m)


def test_zu_lange_formeln_werden_sichtbar_gekuerzt():
    assert flat_text(parse("a+" * 2000)).endswith("…")
