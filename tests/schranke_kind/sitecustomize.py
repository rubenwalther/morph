"""Python lädt das beim Start jedes Kindprozesses der Tests, noch vor dessen erster Zeile: Auch dort gilt die Schranke (../schranke.py).
Geht das schief, endet er sofort. Python selbst liefe nach einem Fehler hier einfach weiter, dann ohne Schranke."""
import os
import sys

try:
    _hier = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, _hier)
    try:
        import schranke
    finally:
        sys.path.remove(_hier)
    schranke.gilt()
except BaseException as e:  # noqa: B036
    sys.stderr.write(f"Schranke nicht angelegt: {type(e).__name__}: {e}\n")
    sys.stderr.flush()
    os._exit(97)
