"""Ein Feld und eine Methode desselben Namens: Beim Zusammenführen am 24.12. hiess ein Zähler wie eine Methode aus board_lifetime.py, und "Mach da noch einen Generator dran" wäre abgestürzt."""
import ast
from pathlib import Path

import pytest

from dirigent import toolbox
from dirigent.core.orchestrator import Dirigent
from dirigent.approval_card import ApprovalCard


@pytest.mark.parametrize("klasse", [toolbox.Toolbox, Dirigent, ApprovalCard], ids=lambda k: k.__name__)
def test_kein_feld_verdeckt_eine_methode(klasse):
    methoden = {n for k in klasse.__mro__[:-1] for n, x in vars(k).items() if callable(x) and not isinstance(x, (staticmethod, type)) and not n.startswith("__")}
    doppelt = set()
    for k in klasse.__mro__[:-1]:
        baum = ast.parse(Path(__import__(k.__module__, fromlist=["x"]).__file__).read_text(encoding="utf-8"))
        for c in (c for c in baum.body if isinstance(c, ast.ClassDef) and c.name == k.__name__):
            for n in ast.walk(c):
                if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id == "self" and n.attr in methoden:
                    doppelt.add(n.attr)
    assert doppelt == set()
