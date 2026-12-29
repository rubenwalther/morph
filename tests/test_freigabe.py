import queue
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.safety.approval_card import ApprovalCard  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402


def lauf(saetze, taste=lambda: False, warten=1, bedenk=0.3, stopp_nach=None):
    q, stopp, b, m = queue.Queue(), threading.Event(), at.Buehne(), at.Mund()
    q.put(("abschicken", True, 0))  # Altlast von vorher: darf nie zählen
    threading.Timer(0.1, lambda: [q.put(x) for x in saetze]).start()  # erst nach dem Öffnen der Karte
    if stopp_nach is not None:
        threading.Timer(stopp_nach, stopp.set).start()
    f = ApprovalCard(b, m, q, taste, stopp, warten, bedenk, EventLog(None))
    t = time.monotonic()
    ja = f.ask("Mail senden", "chrome.exe", "Hallo")
    return ja, time.monotonic() - t, b, m, f


def test_ohne_taste_zaehlt_nicht():
    ja, _, _, m, f = lauf([("abschicken", False, 0)], warten=0.6)
    assert ja is False and any("ein Klick auf der Karte" in x for x in m.said) and not f.open


def test_mit_taste_nach_bedenkzeit():
    ja, dauer, b, _, _ = lauf([("Abschicken.", True, 0)])
    assert ja is True and dauer >= 0.3 and b.post[-1] == {"art": "karte_weg"}


def taste_nach_plan(plan):
    """plan: Liste (ab_sekunde, gedrückt); liefert den Zustand zur jeweiligen Zeit seit dem ersten Aufruf."""
    start = []
    def taste():
        if not start:
            start.append(time.monotonic())
        jetzt = time.monotonic() - start[0]
        return [an for ab, an in plan if ab <= jetzt][-1]
    return taste


def test_taste_in_der_bedenkzeit_bricht_ab():
    # Stimme sagt "abschicken" nach 0.1 s; die Taste ist zuerst gehalten, dann los, dann ab 0.6 s wieder gedrückt
    ja, _, _, m, _ = lauf([("abschicken", True, 0)], taste=taste_nach_plan([(0, True), (0.3, False), (0.6, True)]), bedenk=1)
    assert ja is False and "Abgebrochen." in m.said


def test_doppeltipp_schickt_ab_und_escape_verwirft():
    plan = [(0, False), (0.10, True), (0.20, False), (0.35, True), (0.45, False)]
    ja, dauer, _, _, _ = lauf([], taste=taste_nach_plan(plan), warten=2, bedenk=0.3)
    assert ja is True and dauer < 1.5
    q, stopp, b, m = queue.Queue(), threading.Event(), at.Buehne(), at.Mund()
    esc = taste_nach_plan([(0, False), (0.2, True)])
    f = ApprovalCard(b, m, q, lambda: False, stopp, 2, 0.3, EventLog(None), esc=esc)
    assert f.ask("Mail", "x", "y") is False and "Verworfen." in m.said


def test_langer_druck_ist_kein_tipp():
    plan = [(0, False), (0.1, True), (0.8, False), (0.9, True), (1.0, False)]
    ja, _, _, _, _ = lauf([], taste=taste_nach_plan(plan), warten=1.5, bedenk=0.2)
    assert ja is False


def test_gehaltene_taste_allein_bricht_nicht_ab():
    ja, _, _, _, _ = lauf([("abschicken", True, 0)], taste=lambda: True)
    assert ja is True


@pytest.mark.parametrize("saetze,stopp_nach", [([("verwerfen", False, 0)], None), ([], 0.2), ([("ich wollte abschicken sagen", True, 0)], None)])
def test_nein_stopp_und_diktat(saetze, stopp_nach):
    ja, dauer, _, _, _ = lauf(saetze, warten=0.6, stopp_nach=stopp_nach)
    assert ja is False and dauer < 1.5


def test_altlast_gibt_nicht_frei():
    ja, _, _, _, _ = lauf([], warten=0.4)
    assert ja is False
