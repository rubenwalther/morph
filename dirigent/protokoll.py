"""Protokoll als JSON-Zeilen. Getippte Texte und gesprochene Wörter stehen nur als Länge darin, Bilder nie. Einzige Ausnahme: Im
Debug-Modus steht bei der Karte, was er gehört hat (gehoert), damit sich Hörfehler finden lassen."""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
from pathlib import Path


_TEXT_IM_FEHLER = re.compile(r"Unicode\w+Error\('[\w-]+', ")  # danach steht im repr der ganze Text, um den es ging


def kuerzen(daten: dict, debug: bool = False) -> dict:
    aus = {}
    for k, v in daten.items():
        if (k in ("text", "inhalt", "antwort") or (k == "gehoert" and not debug)) and isinstance(v, str):
            aus[k + "_laenge"] = len(v)
        elif isinstance(v, str) and (m := _TEXT_IM_FEHLER.search(v)):
            aus[k] = f"{v[:m.start()]}{m[0]}...)"[:200]
        elif isinstance(v, str) and len(v) > 200:
            aus[k] = v[:200] + "..."
        else:
            aus[k] = v
    return aus


def fuers_protokoll(e: BaseException) -> str:
    """Der Grund für das Protokoll. Steht in der Meldung etwas, das der Nutzer sagte oder das am Bildschirm stand, trägt der Fehler dafür einen eigenen Satz (e.protokoll)."""
    return getattr(e, "protokoll", "") or str(e)


def stelle(e: BaseException) -> str:
    """Datei und Zeile, an der ein Fehler entstand: ohne sie sagt "list index out of range" nichts."""
    tb, wo = e.__traceback__, ""
    while tb is not None:
        wo, tb = f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno} {tb.tb_frame.f_code.co_name}", tb.tb_next
    return wo


def art(e: BaseException) -> str:
    """Welcher Fehler es war, ohne seinen Satz: "OSError 5". Im Satz steht manchmal ein Titel, ein Pfad oder was jemand sagte."""
    return " ".join(str(x) for x in (type(e).__name__, getattr(e, "winerror", None) or getattr(e, "errno", None)) if type(x) in (str, int))


class Protokoll:
    def __init__(self, datei: Path | None, echo=None):
        self.datei, self._sperre, self.zeilen, self.echo = datei, threading.Lock(), [], echo

    def schreibe(self, ereignis: str, **daten) -> None:
        zeile = {"zeit": dt.datetime.now().astimezone().isoformat(timespec="milliseconds"), "ereignis": ereignis,
                 **kuerzen(daten, self.echo is not None)}
        if self.echo:  # Debug-Modus: jede Zeile kurz ins Fenster
            rest = ", ".join(f"{k}={v}" for k, v in zeile.items() if k not in ("zeit", "ereignis"))
            self.echo(f"  · {zeile['zeit'][11:23]} {ereignis}: {rest}"[:300])
        with self._sperre:
            self.zeilen = (self.zeilen + [zeile])[-500:]
            if self.datei:
                try:
                    with self.datei.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(zeile, ensure_ascii=False, default=str) + "\n")
                except OSError:  # Platte voll oder die Datei ist gesperrt: Ohne Protokoll läuft er weiter, auch der Faden mit dem Notstopp
                    pass
