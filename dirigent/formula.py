"""Reads formulas as Claude writes them (LaTeX, Unicode or both mixed) and makes a tree for the
stage out of them.

Nodes are text or lists: ["bruch", top, bottom], ["wurzel", inner, degree], ["hoch", inner],
["tief", inner], ["akzent", kind, inner], ["grenzen", base, top, bottom, size], ["klammer", left,
right, inner], ["gitter", left, right, alignment, rows] (matrices, case distinctions, calculations
over several lines). Nothing of it can fail: what it does not know is there as text in the end. Only
leaving out something that changes the meaning (a hat, a root) is out of the question.
"""

from __future__ import annotations

import re
from collections.abc import Callable

EM = 0.5  # average width of a character in font sizes
MAX_DEPTH = 14  # nobody writes this deep; protects the stack

SYMBOLS = {
    k: v
    for k, v in (
        p.split("=")
        for p in (
            "alpha=α beta=β gamma=γ delta=δ epsilon=ε varepsilon=ε zeta=ζ eta=η theta=θ "
            "vartheta=ϑ iota=ι kappa=κ lambda=λ mu=μ nu=ν xi=ξ pi=π rho=ρ varrho=ρ "
            "sigma=σ varsigma=ς tau=τ upsilon=υ phi=φ varphi=φ chi=χ psi=ψ omega=ω Gamma=Γ "
            "Delta=Δ Theta=Θ Lambda=Λ Xi=Ξ Pi=Π Sigma=Σ Upsilon=Υ Phi=Φ "
            "Psi=Ψ Omega=Ω cdot=· times=× div=÷ pm=± mp=∓ le=≤ leq=≤ leqslant=≤ ge=≥ geq=≥ "
            "geqslant=≥ ne=≠ neq=≠ approx=≈ equiv=≡ sim=∼ simeq=≃ cong=≅ "
            "propto=∝ ll=≪ gg=≫ infty=∞ to=→ rightarrow=→ longrightarrow=→ leftarrow=← gets=← "
            "leftrightarrow=↔ uparrow=↑ downarrow=↓ Rightarrow=⇒ "
            "Longrightarrow=⇒ Leftarrow=⇐ Leftrightarrow=⇔ Longleftrightarrow=⇔ implies=⇒ iff=⇔ "
            "mapsto=↦ in=∈ ni=∋ notin=∉ subset=⊂ subseteq=⊆ supset=⊃ "
            "supseteq=⊇ cup=∪ cap=∩ setminus=∖ emptyset=∅ varnothing=∅ forall=∀ exists=∃ "
            "nexists=∄ neg=¬ lnot=¬ land=∧ wedge=∧ lor=∨ vee=∨ partial=∂ "
            "nabla=∇ ldots=… dots=… cdots=⋯ vdots=⋮ ddots=⋱ circ=∘ degree=° angle=∠ perp=⊥ "
            "parallel=∥ ell=ℓ hbar=ħ Re=ℜ Im=ℑ aleph=ℵ langle=⟨ rangle=⟩ "
            "lceil=⌈ rceil=⌉ lfloor=⌊ rfloor=⌋ prime=′ star=⋆ ast=∗ bullet=• oplus=⊕ otimes=⊗ "
            "odot=⊙ top=T intercal=T lvert=| rvert=| vert=| lVert=‖ "
            "rVert=‖ Vert=‖ lbrack=[ rbrack=] succ=≻ prec=≺ succeq=⪰ preceq=⪯ gtrsim=≳ lesssim=≲ "
            "asymp=≍ doteq=≐ coloneqq=≔ triangleq=≜ hookrightarrow=↪ "
            "rightharpoonup=⇀ rightleftharpoons=⇌ leadsto=⇝ complement=∁ bot=⊥ sqcup=⊔ sqcap=⊓ "
            "diamond=⋄ Box=□ blacksquare=■ qed=∎ imath=ı jmath=ȷ aleph=ℵ S=§ checkmark=✓ square=□ "
            "triangle=△ models=⊨ vdash=⊢ therefore=∴ because=∵ colon=: lbrace={ rbrace=} "
            "backslash=\\ euro=€ dagger=†"
        ).split(" ")
        if "=" in p
    )
}
BIG_OPERATORS = {
    "sum": "∑",
    "prod": "∏",
    "int": "∫",
    "iint": "∬",
    "iiint": "∭",
    "oint": "∮",
    "bigcup": "⋃",
    "bigcap": "⋂",
    "coprod": "∐",
    "bigoplus": "⨁",
    "bigotimes": "⨂",
    "bigvee": "⋁",
    "bigwedge": "⋀",
}
NEGATED = dict(zip("=∈<>≡⊂⊆⊃⊇∼≤≥∃|∥≈≅", "≠∉≮≯≢⊄⊈⊅⊉≁≰≱∄∤∦≉≇", strict=False))
FUNCTION_NAMES = {
    "sin",
    "cos",
    "tan",
    "cot",
    "sec",
    "csc",
    "arcsin",
    "arccos",
    "arctan",
    "sinh",
    "cosh",
    "tanh",
    "log",
    "ln",
    "lg",
    "exp",
    "det",
    "dim",
    "ker",
    "deg",
    "gcd",
    "arg",
    "Pr",
    "hom",
    "rank",
    "diag",
    "sgn",
    "Var",
    "Cov",
    "softmax",
    "tr",
}
WITH_LIMITS = {
    "lim": "lim",
    "max": "max",
    "min": "min",
    "sup": "sup",
    "inf": "inf",
    "argmax": "argmax",
    "argmin": "argmin",
    "limsup": "lim sup",
    "liminf": "lim inf",
}
ACCENTS = {
    "overline": "strich",
    "bar": "strich",
    "hat": "hut",
    "widehat": "hut",
    "vec": "pfeil",
    "overrightarrow": "pfeil",
    "dot": "punkt",
    "ddot": "punkte",
    "tilde": "tilde",
    "widetilde": "tilde",
    "underline": "unten",
    "underbrace": "klammer",
    "overbrace": "klammer_oben",
    "cancel": "durch",
}
FONTS = {
    "mathrm",
    "mathbf",
    "mathit",
    "mathsf",
    "mathtt",
    "mathcal",
    "mathfrak",
    "mathscr",
    "boldsymbol",
    "bm",
    "operatorname",
    "displaystyle",
    "textstyle",
    "scriptstyle",
    "limits",
    "nolimits",
    "rm",
    "bf",
    "it",
    "color",
    "phantom",
    "hspace",
    "vspace",
    "nonumber",
    "notag",
    "label",
    "tag",
    "big",
    "Big",
    "bigg",
    "Bigg",
    "bigl",
    "bigr",
    "Bigl",
    "Bigr",
    "biggl",
    "biggr",
    "Biggl",
    "Biggr",
    "middle",
    "strut",
    "hline",
    "mathop",
    "mathrel",
    "mathbin",
    "ensuremath",
    "boxed",
    "mathstrut",
}
DROPPED_ARGUMENT = {"color", "hspace", "vspace", "label", "tag", "phantom"}
LITERAL_TEXT = {"text", "textbf", "textit", "textrm", "mbox", "textsf", "texttt", "emph"}
BLACKBOARD = {
    "R": "ℝ",
    "N": "ℕ",
    "Z": "ℤ",
    "Q": "ℚ",
    "C": "ℂ",
    "E": "𝔼",
    "P": "ℙ",
    "F": "𝔽",
    "1": "𝟙",
}
MATRIX_BRACKETS = {
    "pmatrix": "()",
    "bmatrix": "[]",
    "Bmatrix": "{}",
    "vmatrix": "||",
    "Vmatrix": "‖‖",
}
RELATIONS = "=<>≤≥≠≈≡∼≃≅∝≪≫→←↔⇒⇐⇔↦∈∋∉⊂⊆⊃⊇∪∩∖∧∨±∓×÷·⊕⊗⊙≻≺⪰⪯≳≲≍≐≔≜↪⇌⇝⊔⊓≢⊄⊈≁≰≱∤"
TOKEN = re.compile(r"\\\\(?:\[[^\]]*\])?|\\[A-Za-z]+\*?|\\.|[{}^_&]|[^\\{}^_&]+", re.S)


def without_dollars(text: str) -> str:
    """$x^2$ becomes x^2; money and variables like $HOME keep their sign."""
    return re.sub(
        r"\$\$(.+?)\$\$|\$(?!\s)([^$]*[^$\s])\$(?!\d)",
        lambda match: (
            match[1]
            or (match[2] if len(match[2]) < 4 or re.search(r"[\\^_=+<>]", match[2]) else match[0])
        ),
        text,
        flags=re.S,
    )


def _tokens(text: str) -> list[str]:
    cleaned = re.sub(r"\\[()\[\]](?!\S*pt)", " ", without_dollars(text))
    cleaned = re.sub(
        r"(?<=\s)~(?=\s)|(?<=\w)~(?=[^\W\d]+\()", "∼", re.sub(r"(?<!\S)~(?=\d)", "≈ ", cleaned)
    )

    def in_braces(match: re.Match) -> str:
        # x^(n+1) and e^-x as people type it; f^(n) keeps the brackets, otherwise the derivative
        # would be a power
        is_power = match[1] not in "fghuy" and re.search(r"[-+*/−]", match[3])
        content = match[3] if is_power or match[2] == "_" else f"({match[3]})"
        return f"{match[1]}{match[2]}{{{content}}}"

    cleaned = re.sub(
        r"(\w?)([\^_])\(([^()]*)\)",
        in_braces,
        cleaned,
    )
    cleaned = re.sub(r"([\^_])([-+−])(\w+)", r"\1{\2\3}", cleaned)
    cleaned = re.sub(r"(?<=[\w)}\]]) ?\* ?(?=[\w({\\])", " · ", cleaned)
    cleaned = re.sub(r"(?<![\\\w])sqrt\s*\(([^()]*)\)", r"\\sqrt{\1}", cleaned)
    for typed, shown in (
        ("<=>", "⇔"),
        ("=>", "⇒"),
        ("->", "→"),
        ("<=", "≤"),
        (">=", "≥"),
        ("+-", "±"),
        ("~", " "),
    ):
        cleaned = cleaned.replace(typed, shown)
    # n!=n·(n-1)! is a factorial
    cleaned = re.sub(r"(?<=[\w)\]}])!=", "! =", re.sub(r"(?<=\s)!=", "≠", cleaned))
    return TOKEN.findall(
        "".join(character if character.isprintable() else " " for character in cleaned)
    )


class _Parser:
    def __init__(self, text: str) -> None:
        self.tokens, self.position = _tokens(text), 0

    def peek(self) -> str:
        return self.tokens[self.position] if self.position < len(self.tokens) else ""

    def sequence(self, depth: int, is_end: Callable[[str], bool] = lambda m: False) -> list:
        """Everything up to a token for which `is_end` holds; the token stays."""
        found: list = []

        def add(text: str) -> None:
            if text and found and isinstance(found[-1], str):
                found[-1] += text
            elif text:
                found.append(text)

        while (token := self.peek()) and not is_end(token):
            self.position += 1
            if depth > MAX_DEPTH:
                add(re.sub(r"[{}\\^_&]", "", token))
            elif token == "{":
                for node in self.rest_of_group(depth):
                    add(node) if isinstance(node, str) else found.append(node)
            elif token == "}":
                continue
            elif token in "^_":
                inner = self.one(depth)
                if inner:
                    kind = "hoch" if token == "^" else "tief"
                    if (
                        found
                        and isinstance(found[-1], list)
                        and found[-1][0] == "grenzen"
                        and not found[-1][2 if kind == "hoch" else 3]
                    ):
                        found[-1][2 if kind == "hoch" else 3] = inner
                    elif (
                        found
                        and isinstance(found[-1], list)
                        and found[-1][:2] == ["akzent", "klammer"]
                        and kind == "tief"
                    ):
                        found[-1] = ["grenzen", [found[-1]], [], inner, 1]
                    elif (
                        found
                        and isinstance(found[-1], list)
                        and found[-1][:2] == ["akzent", "klammer_oben"]
                        and kind == "hoch"
                    ):
                        found[-1] = ["grenzen", [found[-1]], inner, [], 1]
                    else:
                        found.append([kind, inner])
            elif token == "&":  # outside a matrix it is an and, before an = only an alignment
                add("" if re.match(r"\s*(?:[=<>≤≥≈≡→⇒]|\\[a-z]+q\b)", self.peek()) else " & ")
            elif token.startswith("\\\\"):
                add(" ")
            # {a \over b}: everything before it over everything after it
            elif token in ("\\over", "\\choose", "\\atop"):
                rest = self.sequence(depth + 1, is_end)
                return (
                    [["bruch", found or [" "], rest or [" "]]]
                    if token == "\\over"
                    else [
                        [
                            "gitter",
                            *("()" if token == "\\choose" else ("", "")),
                            "c",
                            [[found], [rest]],
                        ]
                    ]
                )
            elif token[0] == "\\":
                for node in self.command(token[1:], depth):
                    add(node) if isinstance(node, str) else found.append(node)
            else:
                add(token)
        return found

    def rest_of_group(self, depth: int) -> list:
        inner = self.sequence(depth + 1, lambda token: token == "}")
        self.position += 1
        return inner

    def one(self, depth: int) -> list:
        """One argument: a group, a command or a single character."""
        while self.peek() and not self.peek().strip():
            self.position += 1
        token = self.peek()
        if not token or token in "}&^_" or token.startswith("\\\\"):
            return []
        self.position += 1
        if token == "{":
            return self.rest_of_group(depth)
        if token[0] == "\\":
            return self.command(token[1:], depth + 1)
        token = token.lstrip()
        if len(token) > 1:
            self.position -= 1
            self.tokens[self.position] = token[1:]
        return [token[0]]

    def raw_group(self) -> str:
        """The content of the next group word for word."""
        while self.peek() and not self.peek().strip():
            self.position += 1
        if self.peek() != "{":
            return ""
        self.position += 1
        content, depth = "", 1
        while self.peek():
            token = self.peek()
            self.position += 1
            depth += (token == "{") - (token == "}")
            if not depth:
                break
            content += token
        return content

    def option(self) -> str:
        """[...] right after a command."""
        token = self.peek()
        if not token.lstrip().startswith("[") or "]" not in token:
            return ""
        value, rest = token.lstrip()[1:].split("]", 1)
        if rest:
            self.tokens[self.position] = rest
        else:
            self.position += 1
        return value

    def bracket(self) -> str:
        r"""The bracket after \\left or \\right."""
        token = self.peek()
        if not token or token in "{}":
            self.position += bool(token)
            return token
        if token[0] == "\\":
            self.position += 1
            return {"\\{": "{", "\\}": "}", "\\|": "‖"}.get(token, SYMBOLS.get(token[1:], ""))
        token = token.lstrip()
        if not token:
            self.position += 1
            return ""
        self.tokens[self.position] = token[1:]
        if not token[1:]:
            self.position += 1
        return "" if token[0] == "." else token[0]

    def rows(self, depth: int, is_end: Callable[[str], bool]) -> list:
        r"""Cells separated by &, rows by \\\\, up to `is_end`."""
        rows: list[list] = [[]]
        while True:
            rows[-1].append(
                self.sequence(
                    depth + 1,
                    lambda token: is_end(token) or token == "&" or token.startswith("\\\\"),
                )
            )
            token = self.peek()
            if not token or is_end(token):
                self.position += bool(token)
                break
            self.position += 1
            if token != "&":
                rows.append([])
        rows = [
            row
            for row in rows
            if any(
                any(node.strip() if isinstance(node, str) else True for node in cell)
                for cell in row
            )
        ]
        return rows if len(rows) <= 20 else [*rows[:19], [["⋮"]]]  # never shorten in silence

    def command(self, name: str, depth: int) -> list:
        name = name.rstrip("*") or name
        if name in ("frac", "dfrac", "tfrac", "cfrac"):
            top, bottom = self.one(depth), self.one(depth)
            return [["bruch", top or [" "], bottom or [" "]]] if top or bottom else []
        if name in ("binom", "dbinom", "tbinom"):
            return [["gitter", "(", ")", "c", [[self.one(depth)], [self.one(depth)]]]]
        if name == "sqrt":
            degree = self.option()
            inner = self.one(depth)
            return [["wurzel", inner, [degree[:4]] if degree else []]] if inner else []
        if name in ACCENTS:
            inner = self.one(depth)
            return [["akzent", ACCENTS[name], inner]] if inner else []
        if name in BIG_OPERATORS:
            return [["grenzen", [BIG_OPERATORS[name]], [], [], 1.5]]
        if name in WITH_LIMITS:
            return [" ", ["grenzen", [WITH_LIMITS[name]], [], [], 1]]
        if name in ("overset", "stackrel", "underset"):
            first, second = self.one(depth), self.one(depth)
            return [
                [
                    "grenzen",
                    second,
                    [] if name == "underset" else first,
                    first if name == "underset" else [],
                    1,
                ]
            ]
        if name == "substack":
            while self.peek() and not self.peek().strip():
                self.position += 1
            self.position += self.peek() == "{"
            rows = self.rows(depth, lambda token: token == "}")
            return [["gitter", "", "", "c", rows]] if rows else []
        if name == "left":
            left = self.bracket()
            inner = self.sequence(
                depth + 1,
                lambda token: token == "\\right" or token == "}" or token.startswith("\\end"),
            )
            right = ""
            if self.peek() == "\\right":
                self.position += 1
                right = self.bracket()
            return [["klammer", left, right, inner]]
        if name == "right":
            return [self.bracket()]
        if name == "begin":
            environment = self.raw_group().rstrip("*")
            if environment == "array":
                self.raw_group()
            rows = self.rows(depth, lambda token: token.startswith("\\end"))
            self.raw_group()
            if not rows:
                return []
            if (
                environment in ("equation", "math", "displaymath")
                and len(rows) == 1
                and len(rows[0]) == 1
            ):
                only: list = rows[0][0]
                return only
            left, right = (
                tuple(MATRIX_BRACKETS[environment])
                if environment in MATRIX_BRACKETS
                else ("{", "")
                if environment == "cases"
                else ("", "")
            )
            kind = (
                "l"
                if environment == "cases"
                else "c"
                if "matrix" in environment or environment in ("array", "gather", "gathered")
                else "rl"
            )
            return [["gitter", left, right, kind, rows]]
        if name in ("xrightarrow", "xleftarrow"):
            below = self.option()
            return [
                " ",
                [
                    "grenzen",
                    ["→" if name[1] == "r" else "←"],
                    self.one(depth),
                    [below] if below else [],
                    1.4,
                ],
                " ",
            ]
        if name == "not":
            inner = self.one(depth)
            if inner and isinstance(inner[0], str) and inner[0].strip():
                text = inner[0].strip()
                return [f" {NEGATED.get(text[0], text[0] + chr(0x338))} " + text[1:], *inner[1:]]
            return inner
        if name == "mathbb":
            content = self.one(depth)
            return [
                BLACKBOARD.get(node, node) if isinstance(node, str) else node for node in content
            ]
        if name in LITERAL_TEXT:
            return [re.sub(r"\\([%&_#$ ])", r"\1", self.raw_group())]
        if name in FONTS:
            if name in DROPPED_ARGUMENT:
                self.raw_group()
            return []
        if name in FUNCTION_NAMES:
            after = self.peek()
            return [
                " "
                + name
                + (" " if after[:1].isalnum() or after[:1] == " " or after[:1] == "\\" else "")
            ]
        if name == "mid":
            return [" | "]
        if name in ("quad", "qquad"):
            return ["   "]
        if len(name) == 1 and not name.isalpha():
            return [
                {"|": "‖", ",": " ", ";": " ", ":": " ", "!": "", " ": " ", "/": ""}.get(name, name)
            ]
        if name in ("pmod", "bmod", "mod"):
            return [" mod "] if name != "pmod" else [" (mod ", *self.one(depth), ")"]
        # \lambda I is λI
        if (
            name in SYMBOLS
            and self.position < len(self.tokens)
            and self.tokens[self.position][0] == " "
        ):
            self.tokens[self.position] = self.tokens[self.position][1:] or " "
        return [SYMBOLS.get(name, name)]


def _with_spacing(nodes: list, is_small: bool = False) -> list:
    """Spacing as in typesetting: air around = and between summands, none in superscripts and
    subscripts; signs stay with their number.
    """
    found: list = []
    for number, node in enumerate(nodes):
        if isinstance(node, list):
            kind = node[0]
            if kind in ("hoch", "tief"):
                node = [kind, _with_spacing(node[1], True)]
            elif kind == "gitter":
                node = [
                    *node[:4],
                    [[_with_spacing(cell, is_small) for cell in row] for row in node[4]],
                ]
            elif kind == "grenzen":
                node = [
                    kind,
                    _with_spacing(node[1], is_small),
                    _with_spacing(node[2], True),
                    _with_spacing(node[3], True),
                    node[4],
                ]
            else:
                node = [
                    _with_spacing(child, is_small) if isinstance(child, list) else child
                    for child in node
                ]
            found.append(node)
            continue
        node = re.sub(r"(?<=[(\[{⟨⌊⌈]) | (?=[)\]}⟩⌋⌉])", "", re.sub(r"\s+", " ", node))
        before = (
            "x"
            if number
            and isinstance(nodes[number - 1], list)
            and not (nodes[number - 1][0] == "grenzen" and nodes[number - 1][4] > 1)
            else ""
        )
        after = "x" if number + 1 < len(nodes) else ""
        text = before + node + after
        if is_small:
            text = re.sub(rf" ?([{re.escape(RELATIONS)}+\-−]) ?", r"\1", text)
        else:
            text = re.sub(rf" ?([{re.escape(RELATIONS)}]) ?", r" \1 ", text)
            text = re.sub(
                r"(?<=[\w)\]}|'’′‖⟩!%²³ᵀ]) ?([+\-−–]) ?(?=[\w(\[{|√…‖⟨])",
                lambda match: (
                    match[0]
                    if match[1] in "-–"
                    and (
                        re.search(r"[^\W\d]{3}$", text[: match.start()])
                        or re.match(r"[^\W\d]{3}", text[match.end() :])
                    )
                    else f" {match[1]} "
                ),
                text,
            )
        text = (
            re.sub(r"(?<![^\W\d])-(?=[\s\w(√])", "−", text)
            if not is_small
            else text.replace("-", "−")
        )
        text = text[len(before) : len(text) - len(after) or None]
        found.append(re.sub(r"  +", lambda match: "  " if len(match[0]) > 2 else " ", text))
    if found and isinstance(found[0], str):
        found[0] = found[0].lstrip()
    if found and isinstance(found[-1], str):
        found[-1] = found[-1].rstrip()
    return [node for node in found if node]


def parse(text: str) -> list:
    text = str(text) if len(str(text)) <= 2000 else str(text)[:2000] + " …"
    parser = _Parser(text)
    rows = (
        parser.rows(0, lambda token: False)
        if "\\\\" in text and "\\begin" not in text and "\\substack" not in text
        else None
    )
    if rows and len(rows) > 1:
        return _with_spacing([["gitter", "", "", "rl", rows]])
    if rows is not None:
        parser = _Parser(text)
    return _with_spacing(parser.sequence(0))


def size_of(nodes: list) -> tuple[float, float, float]:
    """(width, above the middle, below the middle) in font sizes, estimated; the stage measures it
    exactly.
    """
    width, above, below = 0.0, 0.6, 0.6
    for node in nodes:
        if isinstance(node, str):
            width += len(node) * EM
            continue
        kind = node[0]
        if kind == "bruch":
            (width1, above1, below1), (width2, above2, below2) = size_of(node[1]), size_of(node[2])
            width += max(width1, width2) * 0.86 + 0.5
            above, below = (
                max(above, 0.86 * (above1 + below1) + 0.12),
                max(below, 0.86 * (above2 + below2) + 0.12),
            )
        elif kind == "wurzel":
            width1, above1, below1 = size_of(node[1])
            width += width1 + 0.75 + (0.3 if node[2] else 0)
            above, below = max(above, above1 + 0.25), max(below, below1)
        elif kind in ("hoch", "tief"):
            width1, above1, below1 = size_of(node[1])
            width += width1 * 0.64
            above, below = (
                (max(above, 0.42 + 0.64 * (above1 + below1) * 0.7), below)
                if kind == "hoch"
                else (above, max(below, 0.25 + 0.64 * below1))
            )
        elif kind == "akzent":
            width1, above1, below1 = size_of(node[2])
            width += width1 + 0.1
            above, below = (
                max(above, above1 + (0.45 if node[1] == "klammer_oben" else 0.2)),
                max(below, below1 + (0.45 if node[1] == "klammer" else 0.1)),
            )
        elif kind == "grenzen":
            (width1, above1, below1), (width2, above2, below2), (width3, above3, below3) = (
                size_of(node[1]),
                size_of(node[2]),
                size_of(node[3]),
            )
            width += max(width1 * node[4], width2 * 0.6, width3 * 0.6) + 0.35
            above, below = (
                max(above, above1 * node[4] + (0.6 * (above2 + below2) if node[2] else 0)),
                max(below, below1 * node[4] + (0.6 * (above3 + below3) if node[3] else 0)),
            )
        elif kind == "klammer":
            width1, above1, below1 = size_of(node[3])
            width += width1 + 0.9
            above, below = max(above, above1), max(below, below1)
        elif kind == "gitter":
            cell_sizes = [[size_of(cell) for cell in row] for row in node[4]]
            columns = max(map(len, cell_sizes))
            width += (
                sum(
                    max([cell[j][0] for cell in cell_sizes if j < len(cell)])
                    for j in range(columns)
                )
                + (columns - 1) * (0.9 if node[3] != "rl" else 0.25)
                + 0.9
            )
            height = sum(
                max(cell[1] for cell in row) + max(cell[2] for cell in row) + 0.25
                for row in cell_sizes
            )
            above, below = max(above, height / 2), max(below, height / 2)
    return width, above, below


SUPERSCRIPT, SUBSCRIPT = (
    dict(zip("0123456789+-−n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻ⁿ", strict=False)),
    dict(zip("0123456789", "₀₁₂₃₄₅₆₇₈₉", strict=False)),
)
COMBINING = {
    "hut": "\u0302",
    "pfeil": "\u20d7",
    "punkt": "\u0307",
    "punkte": "\u0308",
    "tilde": "\u0303",
}


def flat_text(nodes: list) -> str:
    """The tree as one line of text, for boxes, tables and labels: (a+b)/c, √(x), x̂."""
    found = ""
    for number, node in enumerate(nodes):
        if isinstance(node, str):
            found += node
            continue
        # a/b next to another factor needs brackets: (a/b)c is not a/(bc)
        has_factor_after = number + 1 < len(nodes) and (
            isinstance(nodes[number + 1], list) or re.match(r"[\w(]", nodes[number + 1]) is not None
        )
        has_factor_before = re.search(r"[\w)]$", found) is not None
        kind = node[0]
        parts = (
            [flat_text(child) for child in node[1:] if isinstance(child, list)]
            if kind != "gitter"
            else []
        )

        def as_numerator(fraction: str) -> str:
            return (
                fraction if re.fullmatch(r"[\w.,′'²³]+|\([^()]*\)", fraction) else f"({fraction})"
            )

        def as_denominator(fraction: str) -> str:
            return (
                fraction
                if re.fullmatch(r"(?:[^\W\d_]|[\d.,]+)[²³⁰¹⁴-⁹ⁿ₀-₉′']*|\([^()]*\)", fraction)
                else f"({fraction})"
            )

        if kind == "bruch":
            fraction = f"{as_numerator(parts[0])}/{as_denominator(parts[1])}"
            found += f"({fraction})" if has_factor_after or has_factor_before else fraction
        elif kind == "wurzel":
            found += (
                (parts[1].translate(str.maketrans(SUPERSCRIPT)) if parts[1] else "")
                + "√"
                + (
                    parts[0]
                    if re.fullmatch(r"\w", parts[0]) and not has_factor_after
                    else f"({parts[0]})"
                )
            )
        elif kind == "hoch":
            found += (
                parts[0].translate(str.maketrans(SUPERSCRIPT))
                if all(character in SUPERSCRIPT for character in parts[0])
                else "^" + (parts[0] if len(parts[0]) == 1 else "{" + parts[0] + "}")
            )
        elif kind == "tief":
            found += (
                parts[0].translate(str.maketrans(SUBSCRIPT))
                if all(character in SUBSCRIPT for character in parts[0])
                else "_" + (parts[0] if len(parts[0]) == 1 else "{" + parts[0] + "}")
            )
        elif kind == "akzent":
            if node[1] in ("strich", "durch"):  # over every character: a continuous line
                found += "".join(
                    character + ("\u0305" if node[1] == "strich" else "\u0336")
                    for character in parts[0]
                )
            elif node[1] in COMBINING:
                found += (
                    parts[0] + COMBINING[node[1]]
                    if len(parts[0]) == 1
                    else {"hut": "hat", "pfeil": "vec", "tilde": "tilde"}.get(node[1], node[1])
                    + f"({parts[0]})"
                )
            else:
                found += parts[0]
        elif kind == "grenzen":
            found += (
                parts[0]
                + (f"_{{{parts[2]}}}" if parts[2] else "")
                + (f"^{{{parts[1]}}}" if parts[1] else "")
            )
        elif kind == "klammer":
            found += node[1] + parts[0] + node[2]
        elif kind == "gitter":
            found += (
                node[1]
                + "; ".join(" ".join(flat_text(cell) for cell in row) for row in node[4])
                + node[2]
            )
    return found
