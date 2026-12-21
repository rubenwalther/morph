"""Liest Formeln, wie Claude sie schreibt (LaTeX, Unicode oder beides gemischt), und macht daraus einen Baum für die Bühne.

Knoten sind Text oder Listen: ["bruch", oben, unten], ["wurzel", innen, grad], ["hoch", innen], ["tief", innen],
["akzent", art, innen], ["grenzen", basis, oben, unten, grösse], ["klammer", links, rechts, innen],
["gitter", links, rechts, ausrichtung, zeilen] (Matrizen, Fallunterscheidungen, mehrzeilige Rechnungen).
Nichts davon kann scheitern: Was er nicht kennt, steht am Ende als Text da. Nur wegzulassen, was die Bedeutung ändert (ein Hut,
eine Wurzel), kommt nicht in Frage.
"""
from __future__ import annotations

import re

EM = 0.5  # mittlere Zeichenbreite in Schriftgrössen
TIEFE = 14  # so tief schreibt niemand; schützt den Stapel

ZEICHEN = {k: v for k, v in (p.split("=") for p in (
    "alpha=α beta=β gamma=γ delta=δ epsilon=ε varepsilon=ε zeta=ζ eta=η theta=θ vartheta=ϑ iota=ι kappa=κ lambda=λ mu=μ nu=ν xi=ξ pi=π rho=ρ varrho=ρ "
    "sigma=σ varsigma=ς tau=τ upsilon=υ phi=φ varphi=φ chi=χ psi=ψ omega=ω Gamma=Γ Delta=Δ Theta=Θ Lambda=Λ Xi=Ξ Pi=Π Sigma=Σ Upsilon=Υ Phi=Φ "
    "Psi=Ψ Omega=Ω cdot=· times=× div=÷ pm=± mp=∓ le=≤ leq=≤ leqslant=≤ ge=≥ geq=≥ geqslant=≥ ne=≠ neq=≠ approx=≈ equiv=≡ sim=∼ simeq=≃ cong=≅ "
    "propto=∝ ll=≪ gg=≫ infty=∞ to=→ rightarrow=→ longrightarrow=→ leftarrow=← gets=← leftrightarrow=↔ uparrow=↑ downarrow=↓ Rightarrow=⇒ "
    "Longrightarrow=⇒ Leftarrow=⇐ Leftrightarrow=⇔ Longleftrightarrow=⇔ implies=⇒ iff=⇔ mapsto=↦ in=∈ ni=∋ notin=∉ subset=⊂ subseteq=⊆ supset=⊃ "
    "supseteq=⊇ cup=∪ cap=∩ setminus=∖ emptyset=∅ varnothing=∅ forall=∀ exists=∃ nexists=∄ neg=¬ lnot=¬ land=∧ wedge=∧ lor=∨ vee=∨ partial=∂ "
    "nabla=∇ ldots=… dots=… cdots=⋯ vdots=⋮ ddots=⋱ circ=∘ degree=° angle=∠ perp=⊥ parallel=∥ ell=ℓ hbar=ħ Re=ℜ Im=ℑ aleph=ℵ langle=⟨ rangle=⟩ "
    "lceil=⌈ rceil=⌉ lfloor=⌊ rfloor=⌋ prime=′ star=⋆ ast=∗ bullet=• oplus=⊕ otimes=⊗ odot=⊙ top=T intercal=T lvert=| rvert=| vert=| lVert=‖ "
    "rVert=‖ Vert=‖ lbrack=[ rbrack=] succ=≻ prec=≺ succeq=⪰ preceq=⪯ gtrsim=≳ lesssim=≲ asymp=≍ doteq=≐ coloneqq=≔ triangleq=≜ hookrightarrow=↪ "
    "rightharpoonup=⇀ rightleftharpoons=⇌ leadsto=⇝ complement=∁ bot=⊥ sqcup=⊔ sqcap=⊓ diamond=⋄ Box=□ blacksquare=■ qed=∎ imath=ı jmath=ȷ aleph=ℵ S=§ checkmark=✓ square=□ triangle=△ models=⊨ vdash=⊢ therefore=∴ because=∵ colon=: lbrace={ rbrace=} backslash=\\ euro=€ dagger=†"
).split(" ") if "=" in p)}
GROSS = {"sum": "∑", "prod": "∏", "int": "∫", "iint": "∬", "iiint": "∭", "oint": "∮", "bigcup": "⋃", "bigcap": "⋂", "coprod": "∐", "bigoplus": "⨁", "bigotimes": "⨂", "bigvee": "⋁", "bigwedge": "⋀"}
NICHT = dict(zip("=∈<>≡⊂⊆⊃⊇∼≤≥∃|∥≈≅", "≠∉≮≯≢⊄⊈⊅⊉≁≰≱∄∤∦≉≇"))
NAMEN = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "log", "ln", "lg", "exp", "det", "dim", "ker", "deg", "gcd", "arg", "Pr", "hom",
         "rank", "diag", "sgn", "Var", "Cov", "softmax", "tr"}
MIT_GRENZE = {"lim": "lim", "max": "max", "min": "min", "sup": "sup", "inf": "inf", "argmax": "argmax", "argmin": "argmin", "limsup": "lim sup", "liminf": "lim inf"}
AKZENTE = {"overline": "strich", "bar": "strich", "hat": "hut", "widehat": "hut", "vec": "pfeil", "overrightarrow": "pfeil", "dot": "punkt", "ddot": "punkte", "tilde": "tilde",
           "widetilde": "tilde", "underline": "unten", "underbrace": "klammer", "overbrace": "klammer_oben", "cancel": "durch"}
SCHRIFTEN = {"mathrm", "mathbf", "mathit", "mathsf", "mathtt", "mathcal", "mathfrak", "mathscr", "boldsymbol", "bm", "operatorname", "displaystyle", "textstyle", "scriptstyle",
             "limits", "nolimits", "rm", "bf", "it", "color", "phantom", "hspace", "vspace", "nonumber", "notag", "label", "tag", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl",
             "Bigr", "biggl", "biggr", "Biggl", "Biggr", "middle", "strut", "hline", "mathop", "mathrel", "mathbin", "ensuremath", "boxed", "mathstrut"}
OHNE_INHALT = {"color", "hspace", "vspace", "label", "tag", "phantom"}
WOERTLICH = {"text", "textbf", "textit", "textrm", "mbox", "textsf", "texttt", "emph"}
DOPPELT = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "E": "𝔼", "P": "ℙ", "F": "𝔽", "1": "𝟙"}
UMGEBUNG = {"pmatrix": "()", "bmatrix": "[]", "Bmatrix": "{}", "vmatrix": "||", "Vmatrix": "‖‖"}
RECHENZEICHEN = "=<>≤≥≠≈≡∼≃≅∝≪≫→←↔⇒⇐⇔↦∈∋∉⊂⊆⊃⊇∪∩∖∧∨±∓×÷·⊕⊗⊙≻≺⪰⪯≳≲≍≐≔≜↪⇌⇝⊔⊓≢⊄⊈≁≰≱∤"
MARKE = re.compile(r"\\\\(?:\[[^\]]*\])?|\\[A-Za-z]+\*?|\\.|[{}^_&]|[^\\{}^_&]+", re.S)


def ohne_dollar(text: str) -> str:
    """$x^2$ zu x^2; Geld und Variablen wie $HOME behalten ihr Zeichen."""
    return re.sub(r"\$\$(.+?)\$\$|\$(?!\s)([^$]*[^$\s])\$(?!\d)", lambda m: m[1] or (m[2] if len(m[2]) < 4 or re.search(r"[\\^_=+<>]", m[2]) else m[0]), text, flags=re.S)


def _stuecke(text: str) -> list[str]:
    t = re.sub(r"\\[()\[\]](?!\S*pt)", " ", ohne_dollar(text))
    t = re.sub(r"(?<=\s)~(?=\s)|(?<=\w)~(?=[^\W\d]+\()", "∼", re.sub(r"(?<!\S)~(?=\d)", "≈ ", t))
    # x^(n+1) und e^-x, wie man es tippt; f^(n) behält die Klammern, sonst wäre die Ableitung eine Potenz
    t = re.sub(r"(\w?)([\^_])\(([^()]*)\)", lambda m: f"{m[1]}{m[2]}{{{m[3] if m[1] not in 'fghuy' and re.search(r'[-+*/−]', m[3]) or m[2] == '_' else '(' + m[3] + ')'}}}", t)
    t = re.sub(r"([\^_])([-+−])(\w+)", r"\1{\2\3}", t)
    t = re.sub(r"(?<=[\w)}\]]) ?\* ?(?=[\w({\\])", " · ", t)
    t = re.sub(r"(?<![\\\w])sqrt\s*\(([^()]*)\)", r"\\sqrt{\1}", t)
    for a, b in (("<=>", "⇔"), ("=>", "⇒"), ("->", "→"), ("<=", "≤"), (">=", "≥"), ("+-", "±"), ("~", " ")):
        t = t.replace(a, b)
    t = re.sub(r"(?<=[\w)\]}])!=", "! =", re.sub(r"(?<=\s)!=", "≠", t))  # n!=n·(n-1)! ist eine Fakultät
    return MARKE.findall("".join(c if c.isprintable() else " " for c in t))


class _Leser:
    def __init__(self, text: str):
        self.s, self.i = _stuecke(text), 0

    def vorn(self) -> str:
        return self.s[self.i] if self.i < len(self.s) else ""

    def folge(self, tiefe: int, ende=lambda m: False) -> list:
        """Alles bis zu einer Marke, für die `ende` gilt; die Marke bleibt stehen."""
        aus: list = []

        def dazu(w: str) -> None:
            if w and aus and isinstance(aus[-1], str):
                aus[-1] += w
            elif w:
                aus.append(w)
        while (m := self.vorn()) and not ende(m):
            self.i += 1
            if tiefe > TIEFE:
                dazu(re.sub(r"[{}\\^_&]", "", m))
            elif m == "{":
                for k in self.gruppe_rest(tiefe):
                    dazu(k) if isinstance(k, str) else aus.append(k)
            elif m == "}":
                continue
            elif m in "^_":
                innen = self.eins(tiefe)
                if innen:
                    art = "hoch" if m == "^" else "tief"
                    if aus and isinstance(aus[-1], list) and aus[-1][0] == "grenzen" and not aus[-1][2 if art == "hoch" else 3]:
                        aus[-1][2 if art == "hoch" else 3] = innen
                    elif aus and isinstance(aus[-1], list) and aus[-1][:2] == ["akzent", "klammer"] and art == "tief":
                        aus[-1] = ["grenzen", [aus[-1]], [], innen, 1]
                    elif aus and isinstance(aus[-1], list) and aus[-1][:2] == ["akzent", "klammer_oben"] and art == "hoch":
                        aus[-1] = ["grenzen", [aus[-1]], innen, [], 1]
                    else:
                        aus.append([art, innen])
            elif m == "&":  # ausserhalb einer Matrix ist es ein Und, vor einem = nur eine Ausrichtung
                dazu("" if re.match(r"\s*(?:[=<>≤≥≈≡→⇒]|\\[a-z]+q\b)", self.vorn()) else " & ")
            elif m.startswith("\\\\"):
                dazu(" ")
            elif m in ("\\over", "\\choose", "\\atop"):  # {a \over b}: alles davor durch alles danach
                rest = self.folge(tiefe + 1, ende)
                return [["bruch", aus or [" "], rest or [" "]]] if m == "\\over" else [["gitter", *("()" if m == "\\choose" else ("", "")), "c", [[aus], [rest]]]]
            elif m[0] == "\\":
                for k in self.befehl(m[1:], tiefe):
                    dazu(k) if isinstance(k, str) else aus.append(k)
            else:
                dazu(m)
        return aus

    def gruppe_rest(self, tiefe: int) -> list:
        innen = self.folge(tiefe + 1, lambda m: m == "}")
        self.i += 1
        return innen

    def eins(self, tiefe: int) -> list:
        """Ein Argument: eine Gruppe, ein Befehl oder ein einzelnes Zeichen."""
        while self.vorn() and not self.vorn().strip():
            self.i += 1
        m = self.vorn()
        if not m or m in "}&^_" or m.startswith("\\\\"):
            return []
        self.i += 1
        if m == "{":
            return self.gruppe_rest(tiefe)
        if m[0] == "\\":
            return self.befehl(m[1:], tiefe + 1)
        m = m.lstrip()
        if len(m) > 1:
            self.i -= 1
            self.s[self.i] = m[1:]
        return [m[0]]

    def roh(self) -> str:
        """Der Inhalt der nächsten Gruppe als Wortlaut."""
        while self.vorn() and not self.vorn().strip():
            self.i += 1
        if self.vorn() != "{":
            return ""
        self.i += 1
        aus, offen = "", 1
        while self.vorn():
            m = self.vorn()
            self.i += 1
            offen += (m == "{") - (m == "}")
            if not offen:
                break
            aus += m
        return aus

    def wahl(self) -> str:
        """[...] direkt hinter einem Befehl."""
        m = self.vorn()
        if not m.lstrip().startswith("[") or "]" not in m:
            return ""
        wert, rest = m.lstrip()[1:].split("]", 1)
        if rest:
            self.s[self.i] = rest
        else:
            self.i += 1
        return wert

    def zeichen(self) -> str:
        """Die Klammer hinter \\left oder \\right."""
        m = self.vorn()
        if not m or m in "{}":
            self.i += bool(m)
            return m
        if m[0] == "\\":
            self.i += 1
            return {"\\{": "{", "\\}": "}", "\\|": "‖"}.get(m, ZEICHEN.get(m[1:], ""))
        m = m.lstrip()
        if not m:
            self.i += 1
            return ""
        self.s[self.i] = m[1:]
        if not m[1:]:
            self.i += 1
        return "" if m[0] == "." else m[0]

    def zeilen(self, tiefe: int, ende) -> list:
        """Zellen mit & getrennt, Zeilen mit \\\\, bis `ende`."""
        reihen = [[]]
        while True:
            reihen[-1].append(self.folge(tiefe + 1, lambda m: ende(m) or m == "&" or m.startswith("\\\\")))
            m = self.vorn()
            if not m or ende(m):
                self.i += bool(m)
                break
            self.i += 1
            if m != "&":
                reihen.append([])
        reihen = [z for z in reihen if any(any(k.strip() if isinstance(k, str) else True for k in zelle) for zelle in z)]
        return reihen if len(reihen) <= 20 else [*reihen[:19], [["⋮"]]]  # nie still kürzen

    def befehl(self, name: str, tiefe: int) -> list:
        name = name.rstrip("*") or name
        if name in ("frac", "dfrac", "tfrac", "cfrac"):
            oben, unten = self.eins(tiefe), self.eins(tiefe)
            return [["bruch", oben or [" "], unten or [" "]]] if oben or unten else []
        if name in ("binom", "dbinom", "tbinom"):
            return [["gitter", "(", ")", "c", [[self.eins(tiefe)], [self.eins(tiefe)]]]]
        if name == "sqrt":
            grad = self.wahl()
            innen = self.eins(tiefe)
            return [["wurzel", innen, [grad[:4]] if grad else []]] if innen else []
        if name in AKZENTE:
            innen = self.eins(tiefe)
            return [["akzent", AKZENTE[name], innen]] if innen else []
        if name in GROSS:
            return [["grenzen", [GROSS[name]], [], [], 1.5]]
        if name in MIT_GRENZE:
            return [" ", ["grenzen", [MIT_GRENZE[name]], [], [], 1]]
        if name in ("overset", "stackrel", "underset"):
            a, b = self.eins(tiefe), self.eins(tiefe)
            return [["grenzen", b, [] if name == "underset" else a, a if name == "underset" else [], 1]]
        if name == "substack":
            while self.vorn() and not self.vorn().strip():
                self.i += 1
            self.i += self.vorn() == "{"
            zeilen = self.zeilen(tiefe, lambda m: m == "}")
            return [["gitter", "", "", "c", zeilen]] if zeilen else []
        if name == "left":
            links = self.zeichen()
            innen = self.folge(tiefe + 1, lambda m: m == "\\right" or m == "}" or m.startswith("\\end"))
            rechts = ""
            if self.vorn() == "\\right":
                self.i += 1
                rechts = self.zeichen()
            return [["klammer", links, rechts, innen]]
        if name == "right":
            return [self.zeichen()]
        if name == "begin":
            umgebung = self.roh().rstrip("*")
            if umgebung == "array":
                self.roh()
            zeilen = self.zeilen(tiefe, lambda m: m.startswith("\\end"))
            self.roh()
            if not zeilen:
                return []
            if umgebung in ("equation", "math", "displaymath") and len(zeilen) == 1 and len(zeilen[0]) == 1:
                return zeilen[0][0]
            links, rechts = UMGEBUNG.get(umgebung, "  ") if umgebung in UMGEBUNG else ("{", "") if umgebung == "cases" else ("", "")
            art = "l" if umgebung == "cases" else "c" if "matrix" in umgebung or umgebung in ("array", "gather", "gathered") else "rl"
            return [["gitter", links, rechts, art, zeilen]]
        if name in ("xrightarrow", "xleftarrow"):
            unten = self.wahl()
            return [" ", ["grenzen", ["→" if name[1] == "r" else "←"], self.eins(tiefe), [unten] if unten else [], 1.4], " "]
        if name == "not":
            innen = self.eins(tiefe)
            if innen and isinstance(innen[0], str) and innen[0].strip():
                z = innen[0].strip()
                return [f" {NICHT.get(z[0], z[0] + chr(0x338))} " + z[1:], *innen[1:]]
            return innen
        if name == "mathbb":
            w = self.eins(tiefe)
            return [DOPPELT.get(k, k) if isinstance(k, str) else k for k in w]
        if name in WOERTLICH:
            return [re.sub(r"\\([%&_#$ ])", r"\1", self.roh())]
        if name in SCHRIFTEN:
            if name in OHNE_INHALT:
                self.roh()
            return []
        if name in NAMEN:
            danach = self.vorn()
            return [" " + name + (" " if danach[:1].isalnum() or danach[:1] == " " or danach[:1] == "\\" else "")]
        if name == "mid":
            return [" | "]
        if name in ("quad", "qquad"):
            return ["   "]
        if len(name) == 1 and not name.isalpha():
            return [{"|": "‖", ",": " ", ";": " ", ":": " ", "!": "", " ": " ", "/": ""}.get(name, name)]
        if name in ("pmod", "bmod", "mod"):
            return [" mod "] if name != "pmod" else [" (mod ", *self.eins(tiefe), ")"]
        if name in ZEICHEN and self.i < len(self.s) and self.s[self.i][0] == " ":  # \lambda I ist λI
            self.s[self.i] = self.s[self.i][1:] or " "
        return [ZEICHEN.get(name, name)]


def _luft(folge: list, klein: bool = False) -> list:
    """Abstände wie im Satz: um = und zwischen Summanden Luft, in Hoch- und Tiefgestelltem keine; Vorzeichen bleiben an der Zahl."""
    aus: list = []
    for n, k in enumerate(folge):
        if isinstance(k, list):
            art = k[0]
            if art in ("hoch", "tief"):
                k = [art, _luft(k[1], True)]
            elif art == "gitter":
                k = [*k[:4], [[_luft(z, klein) for z in zeile] for zeile in k[4]]]
            elif art == "grenzen":
                k = [art, _luft(k[1], klein), _luft(k[2], True), _luft(k[3], True), k[4]]
            else:
                k = [_luft(x, klein) if isinstance(x, list) else x for x in k]
            aus.append(k)
            continue
        k = re.sub(r"(?<=[(\[{⟨⌊⌈]) | (?=[)\]}⟩⌋⌉])", "", re.sub(r"\s+", " ", k))
        vor = "x" if n and isinstance(folge[n - 1], list) and not (folge[n - 1][0] == "grenzen" and folge[n - 1][4] > 1) else ""
        nach = "x" if n + 1 < len(folge) else ""
        w = vor + k + nach
        if klein:
            w = re.sub(rf" ?([{re.escape(RECHENZEICHEN)}+\-−]) ?", r"\1", w)
        else:
            w = re.sub(rf" ?([{re.escape(RECHENZEICHEN)}]) ?", r" \1 ", w)
            w = re.sub(r"(?<=[\w)\]}|'’′‖⟩!%²³ᵀ]) ?([+\-−–]) ?(?=[\w(\[{|√…‖⟨])", lambda m, w=w: m[0] if m[1] in "-–" and (re.search(r"[^\W\d]{3}$", w[:m.start()]) or re.match(r"[^\W\d]{3}", w[m.end():])) else f" {m[1]} ", w)
        w = re.sub(r"(?<![^\W\d])-(?=[\s\w(√])", "−", w) if not klein else w.replace("-", "−")
        w = w[len(vor):len(w) - len(nach) or None]
        aus.append(re.sub(r"  +", lambda m: "  " if len(m[0]) > 2 else " ", w))
    if aus and isinstance(aus[0], str):
        aus[0] = aus[0].lstrip()
    if aus and isinstance(aus[-1], str):
        aus[-1] = aus[-1].rstrip()
    return [k for k in aus if k]


def baum(text: str) -> list:
    text = str(text) if len(str(text)) <= 2000 else str(text)[:2000] + " …"
    leser = _Leser(text)
    aus = leser.zeilen(0, lambda m: False) if "\\\\" in text and "\\begin" not in text and "\\substack" not in text else None
    if aus and len(aus) > 1:
        return _luft([["gitter", "", "", "rl", aus]])
    if aus is not None:
        leser = _Leser(text)
    return _luft(leser.folge(0))


def mass(b: list) -> tuple[float, float, float]:
    """(Breite, über der Mitte, unter der Mitte) in Schriftgrössen, geschätzt; genau misst es die Bühne."""
    breite, auf, ab = 0.0, 0.6, 0.6
    for k in b:
        if isinstance(k, str):
            breite += len(k) * EM
            continue
        art = k[0]
        if art == "bruch":
            (b1, o1, u1), (b2, o2, u2) = mass(k[1]), mass(k[2])
            breite += max(b1, b2) * 0.86 + 0.5
            auf, ab = max(auf, 0.86 * (o1 + u1) + 0.12), max(ab, 0.86 * (o2 + u2) + 0.12)
        elif art == "wurzel":
            b1, o1, u1 = mass(k[1])
            breite += b1 + 0.75 + (0.3 if k[2] else 0)
            auf, ab = max(auf, o1 + 0.25), max(ab, u1)
        elif art in ("hoch", "tief"):
            b1, o1, u1 = mass(k[1])
            breite += b1 * 0.64
            auf, ab = (max(auf, 0.42 + 0.64 * (o1 + u1) * 0.7), ab) if art == "hoch" else (auf, max(ab, 0.25 + 0.64 * u1))
        elif art == "akzent":
            b1, o1, u1 = mass(k[2])
            breite += b1 + 0.1
            auf, ab = max(auf, o1 + (0.45 if k[1] == "klammer_oben" else 0.2)), max(ab, u1 + (0.45 if k[1] == "klammer" else 0.1))
        elif art == "grenzen":
            (b1, o1, u1), (b2, o2, u2), (b3, o3, u3) = mass(k[1]), mass(k[2]), mass(k[3])
            breite += max(b1 * k[4], b2 * 0.6, b3 * 0.6) + 0.35
            auf, ab = max(auf, o1 * k[4] + (0.6 * (o2 + u2) if k[2] else 0)), max(ab, u1 * k[4] + (0.6 * (o3 + u3) if k[3] else 0))
        elif art == "klammer":
            b1, o1, u1 = mass(k[3])
            breite += b1 + 0.9
            auf, ab = max(auf, o1), max(ab, u1)
        elif art == "gitter":
            m = [[mass(z) for z in zeile] for zeile in k[4]]
            spalten = max(map(len, m))
            breite += sum(max([z[j][0] for z in m if j < len(z)]) for j in range(spalten)) + (spalten - 1) * (0.9 if k[3] != "rl" else 0.25) + 0.9
            h = sum(max(z[1] for z in zeile) + max(z[2] for z in zeile) + 0.25 for zeile in m)
            auf, ab = max(auf, h / 2), max(ab, h / 2)
    return breite, auf, ab


HOCH, TIEF = dict(zip("0123456789+-−n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻ⁿ")), dict(zip("0123456789", "₀₁₂₃₄₅₆₇₈₉"))
KOMBI = {"hut": "\u0302", "pfeil": "\u20d7", "punkt": "\u0307", "punkte": "\u0308", "tilde": "\u0303"}


def flach(b: list) -> str:
    """Der Baum als eine Zeile Text, für Kästen, Tabellen und Beschriftungen: (a+b)/c, √(x), x̂."""
    aus = ""
    for n, k in enumerate(b):
        if isinstance(k, str):
            aus += k
            continue
        # a/b neben einem weiteren Faktor braucht Klammern: (a/b)c ist nicht a/(bc)
        nachher = n + 1 < len(b) and (isinstance(b[n + 1], list) or re.match(r"[\w(]", b[n + 1]) is not None)
        vorher = re.search(r"[\w)]$", aus) is not None
        art = k[0]
        teile = [flach(x) for x in k[1:] if isinstance(x, list)] if art != "gitter" else []

        def fest(t: str) -> str:
            return t if re.fullmatch(r"[\w.,′'²³]+|\([^()]*\)", t) else f"({t})"

        def eins(t: str) -> str:
            return t if re.fullmatch(r"(?:[^\W\d_]|[\d.,]+)[²³⁰¹⁴-⁹ⁿ₀-₉′']*|\([^()]*\)", t) else f"({t})"
        if art == "bruch":
            t = f"{fest(teile[0])}/{eins(teile[1])}"
            aus += f"({t})" if nachher or vorher else t
        elif art == "wurzel":
            aus += (teile[1].translate(str.maketrans(HOCH)) if teile[1] else "") + "√" + (teile[0] if re.fullmatch(r"\w", teile[0]) and not nachher else f"({teile[0]})")
        elif art == "hoch":
            aus += teile[0].translate(str.maketrans(HOCH)) if all(c in HOCH for c in teile[0]) else "^" + (teile[0] if len(teile[0]) == 1 else "{" + teile[0] + "}")
        elif art == "tief":
            aus += teile[0].translate(str.maketrans(TIEF)) if all(c in TIEF for c in teile[0]) else "_" + (teile[0] if len(teile[0]) == 1 else "{" + teile[0] + "}")
        elif art == "akzent":
            if k[1] in ("strich", "durch"):  # über jedes Zeichen: ein durchgehender Strich
                aus += "".join(c + ("\u0305" if k[1] == "strich" else "\u0336") for c in teile[0])
            elif k[1] in KOMBI:
                aus += teile[0] + KOMBI[k[1]] if len(teile[0]) == 1 else {"hut": "hat", "pfeil": "vec", "tilde": "tilde"}.get(k[1], k[1]) + f"({teile[0]})"
            else:
                aus += teile[0]
        elif art == "grenzen":
            aus += teile[0] + (f"_{{{teile[2]}}}" if teile[2] else "") + (f"^{{{teile[1]}}}" if teile[1] else "")
        elif art == "klammer":
            aus += k[1] + teile[0] + k[2]
        elif art == "gitter":
            aus += k[1] + "; ".join(" ".join(flach(z) for z in zeile) for zeile in k[4]) + k[2]
    return aus
