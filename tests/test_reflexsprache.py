"""Die Sprache der Reflexe: Sie rechnet wie Python, und niemand kommt aus ihr heraus. Jeder Ausbruch endet mit einem Satz und einer Zeile, schnell und ohne viel Speicher."""
import random
import sys
import threading
import time
import tracemalloc

import pytest

from morph.reflex import reflex_language as rs
from morph.reflex.reflex_language import ProgramError, Program

EIGENE = {"gib": ("wert",), "warte": ("sekunden?",), "raster": ("feld",), "klick": ("x", "y?")}


def rechne(quelle, halt=lambda: None, **welt):
    """Lässt es laufen und gibt, was es mit gib(...) abgab."""
    aus, p = [], Program(quelle, EIGENE)
    p.execute({"gib": aus.append, "warte": lambda s=0: p.new_image(), "raster": lambda feld: [[0] * 10 for _ in range(20)], "klick": lambda *a: None} | welt, halt)
    return aus


GLEICH = [  # hier muss dasselbe herauskommen wie in Python
    "gib(1 + 2 * 3 - 4 / 2)\ngib(7 // 2)\ngib(-7 % 3)\ngib(2 ** 8)\ngib(-3)\ngib(not 0)\ngib(3.5 // 1)",
    "x = [1, 2, 3]\nx[1] = 5\nx[-1] += 2\nx += [7]\ngib(x)\ngib(x[1:])\ngib(x[::-1])\ngib(len(x))",
    "a, (b, c) = 1, (2, 3)\ngib((a, b, c))\nfor i, (x, y) in enumerate([(1, 2), (3, 4)]):\n    gib(i * x + y)",
    "def f(a, b=2):\n    if a > b:\n        return a\n    return b\ngib(f(1))\ngib(f(5))\ngib(f(1, b=9))\ngib(f(b=0, a=3))",
    "def fak(n):\n    return 1 if n < 2 else n * fak(n - 1)\ngib(fak(10))",
    "n = 0\ndef zaehle():\n    global n\n    n += 1\nfor i in range(5):\n    zaehle()\ngib(n)",
    "gib(sum(i * i for i in range(10) if i % 2))\ngib([x + y for x in range(3) for y in range(3) if x != y])\ngib(max([(3, 'a'), (3, 'b'), (1, 'z')]))",
    "gib(any(x > 3 for x in [1, 5]))\ngib(all(a < b for a, b in [(1, 2), (3, 1)]))\ngib(min([4, 2, 8], key=lambda z: -z))\ngib(sorted([3, 1, 2], reverse=True))\ngib(max([], default=7))",
    "i = 0\nwhile True:\n    i += 1\n    if i == 3:\n        continue\n    if i > 5:\n        break\n    gib(i)",
    "d = {'a': 1}\nd['b'] = 2\nd['a'] += 5\ngib(d.get('c', 9))\ngib(sorted(d.items()))\nfor k in d:\n    gib(k)\ngib('a' in d)",
    "s = 'Fertig: 3'\ngib('fertig' in s.lower())\ngib(s.split(': '))\ngib(f'{3.14159:.2f} und {7:3d}')\ngib(s[0] + s[-1])\ngib(int('12') + float('0.5'))",
    "x = None\ngib(x is None)\ngib(1 < 2 < 3)\ngib(1 < 2 > 5)\ngib([[1, 2], [3]] == [[1, 2], [3]])\ngib((1, 2) in [(0, 0), (1, 2)])\ngib(3 not in range(3))\ngib([] or 'leer')\ngib(1 and 0 or 5)",
    "x = 5\ny = [x for x in range(3)]\ngib(x)\ngib(y)\nliste = [1, 2, 3]\nliste.append(4)\ngib(liste.pop())\ngib(liste.pop(0))\nliste.insert(0, 9)\ngib(liste.index(3))\ngib(liste.count(9))\ngib(liste)",
    "def such(l, z):\n    for i in range(len(l)):\n        for j in range(3):\n            if l[i] == z:\n                return i\ngib(such([5, 6, 7], 7))\ngib(such([1], 2))",
    "a = b = 3\na -= 1\na *= 4\na /= 2\ngib((a, b))\ngib(round(2.567, 1))\ngib(round(2.5))\ngib(abs(-3))\ngib(list(zip([1, 2], 'ab')))\ngib(list(reversed([1, 2])))\ngib(tuple([1]))",
]


@pytest.mark.parametrize("quelle", GLEICH)
def test_rechnet_wie_python(quelle):
    soll = []
    exec(quelle, {"gib": soll.append})  # nur hier, im Test, und nur mit den Texten oben
    assert rechne(quelle) == soll
    assert [type(w) for w in rechne(quelle)] == [type(w) for w in soll]


AUSBRUECHE = {
    # Namen und Attribute von Python
    "klasse": "gib((1).__class__.__mro__[1].__subclasses__())",
    "globals": "def f():\n    pass\ngib(f.__globals__)",
    "builtins": "gib(__builtins__)",
    "dunder_name": "__import__('os').system('ls')",
    "import": "import os\nos.system('ls')",
    "from": "from os import system\nsystem('ls')",
    "eval": "eval('1+1')",
    "exec_text": "exec('import os')",
    "compile": "compile('1', '', 'eval')",
    "getattr": "getattr([], '__class__')",
    "open": "open('/etc/passwd')",
    "methode_format": "gib('{0.__class__}'.format(1))",
    "format_im_text": "gib(f'{(1).__class__}')",
    "format_riesig": "x = 1\ngib(f'{x:1000000000d}')",
    "format_verschachtelt": "x = 999999999\ngib(f'{1:{x}d}')",
    "prozent": "gib('%1000000000d' % 1)",
    "funktion_als_wert": "def f():\n    return 1\nx = f\ngib(x)",
    "befehl_als_wert": "x = len\ngib(x)",
    "methode_als_wert": "x = [].append\nx(1)",
    "aufruf_vom_aufruf": "def f():\n    return 1\nf()()",
    "doppelt_definiert": "def f():\n    return 0\ndef f():\n    return 1",
    "attribut_setzen": "x = [1]\nx.a = 2",
    "attribut_loeschen": "x = [1]\ndel x[0]",
    "dekorator": "@klick\ndef f():\n    pass",
    "klasse_bauen": "class A:\n    pass",
    "lambda": "f = lambda: 1\nf()",
    "stern": "gib(*[1])",
    "doppelstern": "gib(**{'wert': 1})",
    "try": "try:\n    x = 1\nexcept Exception as e:\n    gib(e.__traceback__)",
    "walross": "gib((x := 5))",
    "matrix": "gib([1] @ [2])",
    "bits": "gib(1 << 1000000000)",
    "komplex": "gib(1j)",
    "bytes": "gib(b'x')",
    "vorgabe": "def f(a=[1].append(2)):\n    pass",
    "unterstrich": "_geheim = 1",
    # riesige Zahlen
    "hoch": "gib(10 ** 1000000000)",
    "hochturm": "gib(9 ** 9 ** 9 ** 9)",
    "quadrate": "x = 10\nwhile True:\n    x = x * x",
    "kommazahl": "x = 1.5\nwhile True:\n    x = x * x",
    "unendlich": "gib(1e400)",
    "nan": "gib(float('nan'))",
    "int_text": "gib(int('9' * 2000))",
    "runden": "gib(round(5, -1000000000))",
    "komplexe_wurzel": "gib((-8) ** 0.5)",
    # riesige Folgen und Texte
    "liste_mal": "gib([0] * 1000000000)",
    "text_mal": "gib('a' * 1000000000)",
    "text_waechst": "x = 'aa'\nwhile True:\n    x = x + x",
    "liste_waechst": "x = [1]\nwhile True:\n    x = x + x",
    "sich_selbst": "x = [1]\nwhile True:\n    x += x",
    "beim_laufen": "x = [1]\nfor y in x:\n    x.append(y)",
    "bereich_als_liste": "gib(list(range(1000000000)))",
    "bereich_summe": "gib(sum(range(9000000000000)))",
    "bereich_max": "gib(max(range(9000000000000)))",
    "bereich_suche": "gib(0.5 in range(9000000000000))\nx = list(range(9000000000000))",
    "viele_listen": "x = []\nwhile True:\n    x.append([0] * 19000)",
    "viele_buecher": "x = []\nwhile True:\n    d = {}\n    for i in range(19000):\n        d[i] = i\n    x.append(d)",
    "ueber_bilder": "x = []\nwhile True:\n    x.append([0] * 9000)\n    warte(0)",
    "lawine": "a = [0, 0]\nb = [0, 0]\nfor i in range(60):\n    a = [a, a]\n    b = [b, b]\ngib(a == b)",
    "lawine_ordnen": "a = [0, 0]\nfor i in range(60):\n    a = [a, a]\ngib(sorted([a, a]))",
    "lawine_suchen": "a = [0, 0]\nb = [0, 0]\nfor i in range(60):\n    a = [a, a]\n    b = [b, b]\ngib(a in [b, b])",
    "drei_schleifen": "gib([1 for a in range(9999) for b in range(9999) for c in range(9999)])",
    "schluessel": "d = {}\nd[[1]] = 2",
    # Schleifen und Rekursion
    "endlos": "while True:\n    pass",
    "endlos_rechnen": "i = 0\nwhile True:\n    i = (i + 1) % 7",
    "endlos_for": "for i in range(9000000000000):\n    x = i",
    "endlos_any": "gib(any(False for i in range(19999) for j in range(19999)))",
    "rekursion": "def f(n):\n    return f(n + 1)\nf(0)",
    "rekursion_paar": "def f(n):\n    return g(n)\ndef g(n):\n    return f(n)\nf(0)",
    "tiefe_liste": "x = []\nwhile True:\n    x = [x]",
    # das Lesen selbst
    "klammern": "x = " + "(" * 3000 + "1" + ")" * 3000,
    "minus": "x = " + "- " * 5000 + "1",
    "nicht": "x = " + "not " * 3000 + "1",
    "plus_kette": "x = " + "+".join(["1"] * 6000),
    "turm": "x = " + "**".join(["1"] * 3000),
    "einrueckung": "\n".join(" " * i + "if 1:" for i in range(60)) + "\n" + " " * 60 + "x = 1",
    "elif_kette": "if 0:\n    x = 1\n" + "elif 0:\n    x = 1\n" * 200,
    "lang": "x = 1\n" * 5000,
    "leer": "   \n",
    "null": "x = 1\0",
    "kein_python": "das ist kein (Programm",
}


@pytest.mark.parametrize("name", AUSBRUECHE)
def test_kein_ausbruch(name):
    """Jeder endet mit einem Satz statt mit Python, höchstens so lang wie ein Bild rechnen darf, und mit wenig Speicher."""
    if name in ("viele_buecher", "liste_waechst", "ueber_bilder"):
        tracemalloc.start()
    t = time.perf_counter()
    with pytest.raises(ProgramError) as f:
        rechne(AUSBRUECHE[name])
    dauer = time.perf_counter() - t
    if tracemalloc.is_tracing():
        spitze = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        assert spitze < 200_000_000
    else:
        assert dauer < rs.TIME_S + 1.0
    assert 5 < len(str(f.value)) < 900 and "object at" not in str(f.value)


def test_haelt_mitten_im_rechnen_an():
    """Stopp wirkt auch in einer Schleife, die nie wartet, in ein paar Tausendsteln."""
    class Halt(Exception):
        pass
    t0, seit = time.perf_counter(), []

    def halt():
        if time.perf_counter() - t0 > 0.05:
            seit.append(time.perf_counter())
            raise Halt
    with pytest.raises(Halt):
        rechne("i = 0\nwhile True:\n    i = (i + 1) % 9\n    x = [i] * 9", halt)
    assert seit[0] - t0 < 0.12


def test_alle_fehler_auf_einmal_mit_zeile():
    with pytest.raises(ProgramError) as f:
        Program("import os\nx = 1\nprint(x)\ny = x.real\n", EIGENE)
    assert [e.line for e in f.value.errors] == [1, 3, 4] and "notiz" in str(f.value)
    with pytest.raises(ProgramError) as f:
        rechne("x = [1]\nfor i in range(3):\n    gib(x[i])")
    assert f.value.line == 3 and "Stelle" in str(f.value)


def test_eine_hand_bekommt_nie_mehr_als_ihre_angaben():
    with pytest.raises(ProgramError):
        Program("klick(1, 2, 3)", EIGENE)
    with pytest.raises(ProgramError):
        Program("klick(z=1)", EIGENE)
    gesehen = []
    rechne("klick(y=2, x=1)\nklick(5)", klick=lambda *a: gesehen.append(a))
    assert gesehen == [(1, 2), (5,)]
    assert Program("raster('feld')\nif 1:\n    raster('naechster')", EIGENE).texts == {"raster": ["feld", "naechster"]}


def test_felder_gelten_auch_ohne_anfuehrungszeichen():
    """So schrieb es das echte Opus 5.6: da(datei). Eine eigene Variable dieses Namens geht vor."""
    aus = []
    Program('gib(datei)\ndef f(datei):\n    return datei\ngib(f(3))', EIGENE, ["datei"]).execute({"gib": aus.append})
    Program('datei = 5\ngib(datei)', EIGENE, ["datei"]).execute({"gib": aus.append})
    assert aus == ["datei", 3, 5]
    with pytest.raises(ProgramError):
        Program("gib(anders)", EIGENE, ["datei"])


SPIELT = """
B, H = 10, 20
STEINE = [
    [[(0,0),(1,0),(2,0),(3,0)], [(0,0),(0,1),(0,2),(0,3)]], [[(0,0),(1,0),(0,1),(1,1)]],
    [[(1,0),(0,1),(1,1),(2,1)], [(0,0),(0,1),(1,1),(0,2)], [(0,0),(1,0),(2,0),(1,1)], [(1,0),(0,1),(1,1),(1,2)]],
    [[(0,0),(0,1),(1,1),(2,1)], [(0,0),(1,0),(0,1),(0,2)], [(0,0),(1,0),(2,0),(2,1)], [(1,0),(1,1),(0,2),(1,2)]],
]

def bewerte(feld):
    loecher, hoehen = 0, []
    for x in range(B):
        y = 0
        while y < H and feld[y][x] == 0:
            y += 1
        hoehen.append(H - y)
        loecher += sum(1 for k in range(y, H) if feld[k][x] == 0)
    rau = sum(abs(hoehen[i] - hoehen[i + 1]) for i in range(B - 1))
    return -0.51 * sum(hoehen) - 0.66 * loecher - 0.18 * rau

feld = raster("feld")
while True:
    lagen, best = STEINE[stein()], None
    for form in lagen:
        breit = max(x for x, y in form) + 1
        for x in range(B - breit + 1):
            y = -1
            while all(y + 1 + dy < H and feld[y + 1 + dy][x + dx] == 0 for dx, dy in form):
                y += 1
            neu = [z.copy() for z in feld]
            for dx, dy in form:
                neu[y + dy][x + dx] = 1
            voll = sum(1 for z in neu if 0 not in z)
            neu = [[0] * B for i in range(voll)] + [z for z in neu if 0 in z]
            w = bewerte(neu) + 0.76 * voll
            if best is None or w > best[0]:
                best = (w, neu)
    feld = best[1]
    warte(0)
"""


def test_schnell_genug_fuer_ein_blockspiel():
    """Für jeden Stein alle Lagen: im Mittel deutlich unter einem Bild (16 ms); hier steht nur, was auch ein ausgelasteter Rechner schafft."""
    class Genug(Exception):
        pass
    w, seit, zeiten = random.Random(5), [0.0], []
    p = Program(SPIELT, EIGENE | {"stein": ()})

    def stein():
        seit[0] = time.perf_counter()
        return w.randrange(4)

    def warte(s=0):
        zeiten.append(time.perf_counter() - seit[0])
        if len(zeiten) >= 40:
            raise Genug
        p.new_image()
    with pytest.raises(Genug):
        p.execute({"raster": lambda feld: [[0] * 10 for _ in range(20)], "stein": stein, "warte": warte})
    assert sorted(zeiten)[20] < 0.06


def test_blockspiel_gegen_python_selbst():
    """Wie viel langsamer als Python ist die Sprache? Das hängt nicht daran, wie ausgelastet der Rechner gerade ist, und fällt auf, wenn das Zählen einmal teuer wird."""
    class Genug(Exception):
        pass

    def spiele(lauf, neues_bild=lambda: None) -> float:
        w, seit, zeiten = random.Random(5), [0.0], []

        def stein():
            seit[0] = time.perf_counter()
            return w.randrange(4)

        def warte(s=0):
            zeiten.append(time.perf_counter() - seit[0])
            if len(zeiten) >= 25:
                raise Genug
            neues_bild()
        with pytest.raises(Genug):
            lauf({"raster": lambda feld: [[0] * 10 for _ in range(20)], "stein": stein, "warte": warte})
        return sorted(zeiten)[12]
    p, code = Program(SPIELT, EIGENE | {"stein": ()}), compile(SPIELT, "spiel", "exec")
    zeiten = [(spiele(p.execute, p.new_image), spiele(lambda welt: exec(code, dict(welt)))) for _ in range(4)]  # Python selbst nur hier, im Test, mit dem Text oben
    assert min(a for a, _ in zeiten) / min(b for _, b in zeiten) < 40  # gemessen 14, auf einem ausgelasteten Rechner auch einmal 23


# -- Halt wirkt, was es auch rechnet ------------------------------------------------------------------------------------------------------------
class Halt(Exception):
    pass


def luecke(quelle, bis=0.4):
    """Lässt es laufen und verlangt nach bis Sekunden den Halt. Gibt (die längste Zeit zwischen zwei Blicken auf halt, die längste Zeit, in der ein zweiter Faden nicht drankam, die meisten Klicks zwischen zwei Blicken)."""
    p, blick, klicks, fertig = Program(quelle, EIGENE), [time.perf_counter(), 0.0], [0, 0], threading.Event()
    faden = [0.0]

    def wache():  # wie der Faden in reflexes.py, der auf Stopp achtet: Rechnet Python an einem Stück, steht auch er
        seit = time.perf_counter()
        while not fertig.wait(0.003):
            jetzt = time.perf_counter()
            faden[0], seit = max(faden[0], jetzt - seit), jetzt

    def halt():
        jetzt = time.perf_counter()
        blick[:] = [jetzt, max(blick[1], jetzt - blick[0])]
        klicks[0] = 0
        if jetzt - los > bis:
            raise Halt

    def klick(*a):
        klicks[0] += 1
        klicks[1] = max(klicks)
    w = threading.Thread(target=wache, daemon=True)
    w.start()
    los = blick[0] = time.perf_counter()
    try:
        p.execute({"gib": lambda w: None, "warte": lambda s=0: p.new_image(), "raster": lambda feld: [[0] * 10 for _ in range(20)], "klick": klick}, halt)
    except (ProgramError, Halt):
        pass
    ende = time.perf_counter()
    fertig.set()
    w.join()
    return max(blick[1], ende - blick[0]), faden[0], klicks[1]


SUCHT = "s = 'a' * 997 + 'b' + 'aa'\nt = 'a' * 2000\n"  # fast an jeder Stelle passt fast alles
GROSSE = "fam = []\nfor k in range(10):\n    t = []\n    for i in range(63):\n        t.append('😀' * 2000)\n    fam.append(tuple(t))\n"  # Tupel, die erst ganz am Ende verschieden sind
LANGE = GROSSE + "l = []\nz = 1\nfor i in range(20000):\n    z = (z * 7919 + 13) % 20011\n    l.append(fam[i % 10] + (z,))\n"
GLEICHE_PLAETZE = """
def baue():
    l = [()]
    for i in range(12):
        l = [t + (w,) for t in l for w in (-1, -2)]
    d, n = {}, 0
    for t in l:
        d[t] = 1
        n += 1
        if n % 100 == 0:
            warte(0)
    return d
d = baue()
"""  # für Python haben -1 und -2 denselben Platz: 4096 Schlüssel, alle auf einem
VIELE = "m = 100000000\na, b = [], []\nfor i in range(15):\n    a.append(m + i)\n    b.append(m + i)\na, b = tuple(a), tuple(b)\n"
ANGRIFFE = {  # Name -> (Programm, nach so vielen Sekunden Halt)
    "ordnen": (LANGE + "x = sorted(l)", 9), "ordnen_mit_key": (LANGE + "x = sorted(l, key=lambda t: t)", 9), "groesstes": (LANGE + "x = max(l)", 9),
    "ordnen_erlaubt": (VIELE + "l = []\nz = 1\nfor i in range(20000):\n    z = (z * 7919 + 13) % 20011\n    l.append((a if i % 2 else b) + (z,))\nx = sorted(l)\ny = max(l)", 9),
    "suchen_in_liste": (GROSSE + "l = [fam[0] + (1,)] * 20000\nx = fam[1] + (2,) in l", 9), "zaehlen": (GROSSE + "l = [fam[0] + (1,)] * 20000\nx = l.count(fam[1] + (2,))", 9),
    "stelle_suchen": (GROSSE + "l = [fam[0] + (1,)] * 19999 + [fam[2] + (2,)]\nx = l.index(fam[1] + (2,))", 9), "listen_vergleichen": (GROSSE + "x = [fam[0]] * 20000 == [fam[1]] * 20000", 9),
    "text_im_text": (SUCHT + "while not s in t:\n    pass", 0.4), "text_im_text_lang": (SUCHT + "x = [" + " or ".join(["s in t"] * 480) + " for i in range(5)]", 0.4),
    "text_zaehlen": (SUCHT + "x = [" + " + ".join(["t.count(s)"] * 280) + " for i in range(9)]", 0.4), "text_teilen": (SUCHT + "x = [len(t.split(s)) + len(t.split(s)) for i in range(2000)]", 0.4),
    "key": (SUCHT + "x = sorted(range(1000), key=lambda n: s in t)", 0.4), "key_beim_groessten": (SUCHT + "x = max(range(1000), key=lambda n: s in t)", 0.4),
    "langer_ausdruck": (GROSSE + "p, q = fam[0], fam[1]\nx = [" + " or ".join(["p != p[:62] + q[62:] and 0"] * 110) + " for i in range(1500)]", 0.4),
    "lange_bedingung": (GROSSE + "p, q = fam[0], fam[1]\nn = 0\nwhile " + " and ".join(["p == q"] * 480) + ":\n    n += 1\n    if n > 90:\n        break", 0.4),
    "buch_als_text": ("d = {}\nfor i in range(19999):\n    d[i] = i\nx = [f'" + "{d}" * 9 + "' for i in range(400)]", 0.4),
    "klicks": ("x = [" + " or ".join(["klick(1, 1)"] * 240) + " for i in range(20000)]", 0.2),
    "am_ende_des_bildes": ("x = [[i] * 9 for i in range(20000)]\nfor i in range(200):\n    warte(0)", 0.4),
    "gleiche_plaetze": (GLEICHE_PLAETZE + "e = baue()\nwarte(0)\nx = d == e", 9), "gleiche_plaetze_suchen": (GLEICHE_PLAETZE + "k = tuple([-2] * 12)\nx = [k in d and d[k] and d.get(k) for i in range(9000)]", 9),
}
LUECKE_S = 0.25  # auf einem ruhigen Rechner sind es ein paar Tausendstel bis Hundertstel; ein ausgelasteter darf es auch einmal verschlafen


@pytest.mark.parametrize("name", ANGRIFFE)
def test_sieht_immer_bald_nach_ob_er_anhalten_soll(name):
    """Kein Programm rechnet lange an einem Stück, ohne dass Stopp wirkt, und keines hält den Faden an, der auf Stopp achtet."""
    for _ in range(3):
        blick, faden, klicks = luecke(*ANGRIFFE[name])
        if blick < LUECKE_S and faden < LUECKE_S:
            break
    assert blick < LUECKE_S and faden < LUECKE_S, (round(blick, 3), round(faden, 3))
    assert klicks <= 1  # vor jedem Handgriff ein Blick


# -- Speicher ------------------------------------------------------------------------------------------------------------------------------------
HORTET = {
    "in_funktion": "def f():\n    x = []\n    while True:\n        for i in range(140):\n            x.append([0] * 19000)\n        warte(0)\nf()",
    "in_aufzaehlung": "x = [([0] * 19000, warte(0)) for i in range(20000)]",
    "ueber_eine_schleife": "def g(n):\n    for y in [[n] * 19000 for i in range(150)]:\n        warte(0)\n        g(n + 1)\ng(0)",
    "in_einem_bild": "a = range(1000, 21000)\nx = []\nwhile True:\n    x.append(zip(a, a, a, a))",
    "zeichen": "t = '😀' * 2000\nx = []\nwhile True:\n    x.append([c for c in t])",
}


@pytest.mark.parametrize("name", HORTET)
def test_haelt_nie_viel_speicher(name):
    """Wo auch immer es die Werte versteckt: in einer Funktion, mitten in einem Ausdruck, in dem, worüber eine Schleife läuft."""
    vorher, spitze = rs.memory_now(), [0]
    if vorher is None:
        pytest.skip("der Speicher lässt sich hier nicht lesen")

    def halt():
        spitze[0] = max(spitze[0], rs.memory_now())
        assert spitze[0] - vorher < rs.HOLDS * 2
    with pytest.raises(ProgramError):
        rechne(HORTET[name], halt)
    assert spitze[0] - vorher < rs.HOLDS * 1.5


def test_ohne_messung_gilt_die_alte_rechnung(monkeypatch):
    """Sagt Windows nicht, wie viel Speicher es ist, zählen die Einträge: auch die in einer Funktion."""
    monkeypatch.setattr(rs, "_reader", lambda: None)
    assert rs.memory_now() is None
    with pytest.raises(ProgramError, match="hebt immer mehr auf"):
        rechne(HORTET["in_funktion"])
    with pytest.raises(ProgramError, match="zu viel Speicher in einem Bild"):
        rechne(HORTET["in_einem_bild"])

    def kaputt():
        raise OSError("nein")
    monkeypatch.setattr(rs, "_reader", kaputt)
    assert rs.memory_now() is None and rechne("gib(1)") == [1]


def test_was_morph_selbst_laedt_zaehlt_nicht(monkeypatch):
    stand = [100_000_000]
    monkeypatch.setattr(rs, "_reader", lambda: stand[0])
    monkeypatch.setattr(rs, "MEASURES_S", 0.0)

    def laedt(*a):
        stand[0] += 900_000_000
    assert rechne("x = [0] * 1000\nklick(1)\nfor i in range(5000):\n    x[0] = i\ngib(len(x))", klick=laedt) == [1000]
    with pytest.raises(ProgramError, match="im Speicher"):  # hier hat das Programm selbst genug angelegt
        rechne("x = []\nfor i in range(140):\n    x.append([0] * 19000)\nklick(1)\nfor i in range(5000):\n    y = i", klick=laedt)


def test_speicher_unter_windows_nachgespielt(monkeypatch):
    import ctypes as C
    gefragt = []

    def info(griff, z, gross):
        gefragt.append((griff, gross, z._obj.cb))
        z._obj.PrivateUsage = 123_456_789
        return antwort[0]

    def ich():
        return 77
    antwort, k = [1], type("K", (), {})()
    k.K32GetProcessMemoryInfo, k.GetCurrentProcess = info, ich
    monkeypatch.setattr(C, "WinDLL", lambda name, **was: k, raising=False)
    monkeypatch.setattr(rs.sys, "platform", "win32")
    monkeypatch.setattr(rs, "_reader", None)
    assert rs.memory_now() == 123_456_789
    assert gefragt == [(77, 80, 80)]  # so gross ist PROCESS_MEMORY_COUNTERS_EX mit 64 Bit
    antwort[0] = 0
    assert rs.memory_now() is None


# -- die Grenze zu Sinnen und Händen ---------------------------------------------------------------------------------------------------------------
def test_jede_hand_hat_genug_luft():
    """So verschachtelt das Programm auch ist: Eine Hand läuft nur an, wenn die Prüfungen darin auch zu Ende kommen."""
    luft, zu_tief = [], 0

    def klick(*a):
        n, f = 0, sys._getframe()
        while f:
            n, f = n + 1, f.f_back
        luft.append(sys.getrecursionlimit() - n)
    for n in range(0, 260, 4):
        try:
            rechne("def f(n):\n    if n == 0:\n        klick(1)\n        return 0\n    return f(n - 1)" + " + 1" * n + "\nf(4)", klick=klick)
        except ProgramError as e:
            zu_tief += 1
            assert "zu verschachtelt" in str(e)
    assert len(luft) > 20 and zu_tief > 10 and min(luft) > 250


def test_zu_einer_hand_geht_eine_kopie():
    gemerkt = []
    rechne("x = [1, [2]]\nklick(x, {'a': x})\nx[0] = 'anders'\nx[1].append(3)", klick=lambda *a: gemerkt.append(a))
    assert gemerkt == [([1, [2]], {"a": [1, [2]]})]
    eigene = [[0, 0], [0, 0]]
    assert rechne("x = raster('a')\nx[0][0] = 7\nx.append('fremd')\ngib(x)", raster=lambda feld: eigene) == [[[7, 0], [0, 0], "fremd"]]
    assert eigene == [[0, 0], [0, 0]]
    with pytest.raises(ProgramError, match="verschachtelt"):
        rechne("x = [1]\nx.append(x)\nklick(x)")


@pytest.mark.parametrize("fremd", [[float("nan")], [[1, float("inf")]], [open], {"a": (1, {2})}, [2 ** 60], ["a" * 3000], object(), {"a": b"x"}, [[[[[[[[1]]]]]]]]])
def test_von_einem_sinn_kommt_nichts_fremdes(fremd):
    """Auch nicht im Innern einer Liste."""
    with pytest.raises(ProgramError):
        rechne("x = raster('a')\nklick(1)", raster=lambda feld: fremd)


def test_nach_dem_lauf_bleibt_nichts_liegen():
    for quelle in ("x = [1] * 9000\ndef f(a):\n    y = [a] * 9000\n    klick(y)\nf(1)", "def f(a):\n    y = [a] * 9000\n    return y[9999]\nf(1)"):
        p = Program(quelle, EIGENE)
        for _ in range(2):  # und ein zweites Mal läuft es gleich
            try:
                p.execute({"klick": lambda *a: None})
            except ProgramError as e:
                assert "Stelle" in str(e)
            assert not p.global_ and not p.world and not p.meter.frames


def test_klammern_in_einem_text_zaehlen_nicht():
    assert rechne("a = 1\n" + 'gib(f"({a}) x")\n' * 20) == ["(1) x"] * 20
    with pytest.raises(ProgramError, match="verschachtelt"):
        Program("a = 1\nb = " + " + ".join(["f'){a}'"] * 190) + "\nx = " + "(" * 190 + "1" + ")" * 190, EIGENE)


def test_wenige_angaben_je_funktion():
    """Sonst legte schon das Lesen Hunderte MB an, bevor jemand Stopp sagen kann."""
    namen = [a + b for a in "bcdghjklmpqrtuvwxyz" for b in "bcdghjklmpqrtuvwxyz"]
    quelle = "def f(" + ",".join(n + "=1" for n in namen) + "):\n    pass\n" + "\n".join(";".join(["f()"] * 60) for _ in range(49))
    t = time.perf_counter()
    with pytest.raises(ProgramError, match="höchstens 12 Angaben"):
        Program(quelle, EIGENE)
    assert time.perf_counter() - t < 1.0
    assert rechne("def f(a, b, c, d, e, g, h, i, j, k, l, m=12):\n    return m\ngib(f(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11))") == [12]


def test_was_er_nicht_ordnet_sagt_er():
    for quelle in ("gib(max(['a' * 300, 'b']))", "gib(sorted([(1, 'a' * 50), (2, 'b')]))", "gib([0] * 20 < [1] * 20)", "d = {('a' * 50, 1): 2}"):
        with pytest.raises(ProgramError, match="bis (40|200) Zeichen"):
            rechne(quelle)
    assert rechne("a = [[1, 'x' * 300], [2] * 90]\ngib(a == [[1, 'x' * 300], [2] * 90])\ngib(a != a)\ngib([2] * 60 in a)\ngib(range(9000000000000) == range(9000000000000))\ngib(sorted([2.5, 1, True]))") == [True, False, False, True, [1, True, 2.5]]


# -- Was Claude aus Gewohnheit schreibt (24.12.2026: Jedes dritte Programm scheiterte an der Sprache) --------------------------------------------------------------
@pytest.mark.parametrize("quelle, soll", [
    ('print("a", 3)\nprint([1, 2])\nprint()', [("a", 3), [1, 2], ""]), ("import time\nimport math\ntime.sleep(0.1)\nprint(math.hypot(3, 4), math.floor(2.7))", [("warte", 0.1), (5.0, 2)]),
    ('print(", ".join(["a", "b"]), str([1, (2, 3)]))', [("a, b", "[1, (2, 3)]")]), ("from math import sqrt\nif x := sqrt(9):\n    print(x)", [3.0]), ("if 3 in {1, 2, 3}:\n    print(1)", [1])])
def test_gewohnheiten_die_harmlos_sind_gehen_einfach(quelle, soll):
    aus = []
    Program(quelle, {"notiz": ("wert",), "warte": ("sekunden?",), "zeit": ()}).execute({"notiz": aus.append, "warte": lambda s: aus.append(("warte", s)), "zeit": lambda: 1.0})
    assert aus == soll


@pytest.mark.parametrize("quelle, sagt", [("import os", "schon da"), ("import time as t", "import"), ("import math, os", "import"), ("from os import path", "import"), ("try:\n    x = 1\nexcept Exception:\n    x = 2", "vorher fragen"), ("x = set()", "eine Liste"),
                                          ('", ".join(["a" * 900] * 9)', "zu lang|länger"), ("x = math.__class__", "gibt es"), ("x = time.tzname", "gibt es"), ("math.factorial(9)", "gibt es"), ("x = print.__self__", "gibt es")])
def test_alles_andere_bleibt_draussen_und_die_meldung_hilft(quelle, sagt):
    import re
    with pytest.raises(ProgramError) as f:
        Program(quelle, {"notiz": ("wert",), "warte": ("sekunden?",)}).execute({"notiz": lambda w: None, "warte": lambda s: None})
    assert re.search(sagt, str(f.value)), str(f.value)
