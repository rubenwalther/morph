"""What did the last task do and cost?

Reads only our own log and the cost records. The sentences follow [ohr] sprache (texts.T, keys
"kon.b." and "kon.m."); the lines of the log itself stay as they are.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..common.texts import TEXTS, T

SHOWN_EVENTS = (
    "satz",
    "runde",
    "aufruf",
    "pfoertner",
    "fehler",
    "zusatz_weg",
    "api_fehler",
    "programmfehler",
    "notstopp",
    "freigabe_antwort",
    "takt",
    "eingefuegt",
    "ignoriert",
    "folge",
    "voraus",
    "eingabe",
    "tempo",
    "ende",
)
TIME_SECTIONS = (
    ("modell_s", "Warten auf Claude"),
    ("aktionen_s", "Aktionen"),
    ("bild_s", "Bildschirmfotos"),
    ("ruhe_s", "Warten auf Ruhe"),
    ("warten_s", "Warten auf Fenster und Seiten"),
    ("karte_s", "Ihre Karte"),
    ("rest_s", "Rest"),
)


def read_entries(file: Path) -> list[dict]:
    entries = []
    for line in file.read_text(encoding="utf-8").splitlines():
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    return entries


def last_tasks(entries: list[dict], count: int = 1) -> list[dict]:
    """The last `count` tasks: from the sentence before the first of them to the last end."""
    ends = [i for i, entry in enumerate(entries) if entry.get("ereignis") == "ende"]
    if not ends:
        return []
    name = min(count, len(ends))
    first_end, previous_end = ends[-name], (ends[-name - 1] if len(ends) > name else -1)
    start = max(
        (
            i
            for i, entry in enumerate(entries[:first_end])
            if entry.get("ereignis") == "satz" and i > previous_end
        ),
        default=previous_end + 1,
    )
    return [
        entry for entry in entries[start : ends[-1] + 1] if entry.get("ereignis") in SHOWN_EVENTS
    ]


def format_entries(entries: list[dict]) -> str:
    lines = []
    for entry in entries:
        time = entry.get("zeit", "")[11:22]
        fields = {key: value for key, value in entry.items() if key not in ("zeit", "ereignis")}
        if entry["ereignis"] == "pfoertner" and fields.get("art") == "erlaubt":
            fields = {
                key: fields[key] for key in ("art", "prozess", "typ", "ziel") if fields.get(key)
            }
        lines.append(
            f"{time}  {entry['ereignis']:<10} "
            + ", ".join(f"{key}={value}" for key, value in fields.items())
        )
    return "\n".join(lines)


def cost_text(file: Path, today: str) -> str:
    try:
        days = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return T("kon.b.kostenbuch_leer")
    month = sum(amount for day, amount in days.items() if day.startswith(today[:7]))
    return T("kon.b.kosten", heute=f"{days.get(today, 0):.3f}", monat=f"{month:.3f}")


def section_name(key: str) -> str:
    """Name of a section in the current language ("Warten auf Claude" / "Waiting for Claude")."""
    name = dict(TIME_SECTIONS).get(key, key)
    return T(f"kon.b.r.{key}") if f"kon.b.r.{key}" in TEXTS else name


def timing_sentence(entry: dict) -> str:
    """A line from the log entry "tempo": what the time of a task was spent on."""

    def seconds(key: str) -> float:
        return float(entry.get(key) or 0.0)

    def with_seconds(key: str) -> str:
        return f"{section_name(key)} {seconds(key):.1f} s"

    parts = [
        with_seconds("modell_s")
        + (T("kon.b.erste_antwort", s=f"{seconds('erstes_s'):.1f}") if seconds("erstes_s") else "")
    ]
    actions = with_seconds("aktionen_s")
    if seconds("tippen_s"):
        actions += (
            T("kon.b.tippen", s=f"{seconds('tippen_s'):.1f}")
            + (T("kon.b.fokus", s=f"{seconds('fokus_s'):.1f}") if seconds("fokus_s") else "")
            + ")"
        )
    parts += [actions, with_seconds("bild_s"), with_seconds("ruhe_s")]
    if seconds("warten_s"):
        parts.append(with_seconds("warten_s"))
    if seconds("karte_s"):
        parts.append(with_seconds("karte_s"))
    parts.append(with_seconds("rest_s"))
    longest = max(TIME_SECTIONS[:-1], key=lambda section: seconds(section[0]))
    notes = (
        T("kon.b.abo_start", s=f"{seconds('start_s'):.1f}")
        if entry.get("weg") == "abo" and seconds("start_s")
        else ""
    )
    if entry.get("weg") == "abo" and entry.get("vorgewaermt"):
        notes += T("kon.b.vorgewaermt")
    if entry.get("weg") == "abo" and entry.get("mit_bild"):
        notes += T("kon.b.mit_bild")
    if entry.get("voraus"):
        notes += T("kon.b.voraus")
    if entry.get("erstes_werkzeug"):
        notes += T("kon.b.erstes_werkzeug", name=entry["erstes_werkzeug"])
    if entry.get("modell") and entry.get("stufe"):
        from ..brain.effort import rank

        notes += T(
            "kon.b.stufe",
            modell=entry["modell"],
            stufe=rank(entry["stufe"]) + 1,
            grund=entry.get("stufe_grund") or "?",
        )
    return (
        first_action_sentence(entry)
        + T(
            "kon.b.zeit",
            s=f"{seconds('gesamt_s'):.1f}",
            teile=", ".join(parts),
            meist=section_name(longest[0]),
        )
        + notes
    )


def first_action_sentence(entry: dict) -> str:
    """The first number: from the end of the sentence to the first action. None for typed text."""
    if entry.get("bis_aktion_s") is None:
        return ""
    sentence = T("kon.b.vorn", s=f"{float(entry['bis_aktion_s']):.1f}")
    if entry.get("bis_antwort_s") is not None:
        sentence += T("kon.b.vorn_antwort", s=f"{float(entry['bis_antwort_s']):.1f}")
    return sentence + ". "


def timing_text(entries: list[dict]) -> str:
    """One line per task, from the entries "tempo"."""
    return "\n".join(
        timing_sentence(entry) for entry in entries if entry.get("ereignis") == "tempo"
    )


def measurement_text(entries: list[dict]) -> str:
    """`uv run morph bericht messung`: the tasks since the last "Stoppuhr an" (until "Stoppuhr
    aus" if that came later): how many, how many finished, the median from the end of the
    sentence to the first action (bis_aktion_s, the number shown on the stopwatch) and the cost
    per task. API: what the program records (usd). Subscription: no money, only the equivalent
    Claude Code reports (abo_kosten_usd: what it would have cost through the API).
    """
    import statistics

    starts = [
        i
        for i, entry in enumerate(entries)
        if entry.get("ereignis") == "stoppuhr" and entry.get("an") is True
    ]
    if not starts:
        return T("kon.m.keine")
    start = starts[-1]
    end = next(
        (
            i
            for i in range(start + 1, len(entries))
            if entries[i].get("ereignis") == "stoppuhr" and entries[i].get("an") is False
        ),
        len(entries),
    )
    measured = entries[start + 1 : end]
    tasks, timing = [], None
    for entry in measured:  # every brain writes "tempo" right before "ende"
        if entry.get("ereignis") == "tempo":
            timing = entry
        elif entry.get("ereignis") == "ende":
            tasks.append((timing or {}, entry))
            timing = None
    since = entries[start].get("zeit", "")
    heading = (
        T("kon.m.kopf_zeit", zeit=f"{since[8:10]}.{since[5:7]}. {since[11:16]}")
        if len(since) >= 16
        else T("kon.m.kopf")
    )
    if not tasks:
        return T("kon.m.noch_keiner", kopf=heading)
    finished = sum(1 for _, end_entry in tasks if end_entry.get("art") == "fertig")
    lines = [T("kon.m.anzahl", kopf=heading, n=len(tasks), fertig=finished)]
    values = [
        float(timing_entry["bis_aktion_s"])
        for timing_entry, _ in tasks
        if timing_entry.get("bis_aktion_s") is not None
    ]
    if values:
        lines.append(
            T(
                "kon.m.median",
                median=f"{statistics.median(values):.2f}",
                n=len(values),
                min=f"{min(values):.2f}",
                max=f"{max(values):.2f}",
            )
        )
    else:
        lines.append(T("kon.m.kein_wert"))
    # read_ahead.py: is it worth it?
    if attempts := [entry for entry in measured if entry.get("ereignis") == "voraus"]:

        def median(with_early_start: bool) -> str:
            seconds = [
                float(timing_entry["bis_aktion_s"])
                for timing_entry, _ in tasks
                if timing_entry.get("bis_aktion_s") is not None
                and bool(timing_entry.get("voraus")) is with_early_start
            ]
            return f"{statistics.median(seconds):.2f}" if seconds else "?"

        lines.append(
            T(
                "kon.m.voraus",
                genutzt=sum(entry.get("ergebnis") == "genutzt" for entry in attempts),
                n=len(attempts),
                mit=median(True),
                ohne=median(False),
            )
        )
    api_costs = [
        float(end_entry.get("usd") or 0.0)
        for _, end_entry in tasks
        if end_entry.get("weg") not in ("abo", "lokal")
    ]
    subscription_costs = [
        float(end_entry["abo_kosten_usd"])
        for _, end_entry in tasks
        if end_entry.get("weg") == "abo"
        and isinstance(end_entry.get("abo_kosten_usd"), (int, float))
    ]
    if api_costs:
        lines.append(
            T(
                "kon.m.api",
                schnitt=f"{statistics.mean(api_costs):.3f}",
                median=f"{statistics.median(api_costs):.3f}",
                summe=f"{sum(api_costs):.3f}",
                n=len(api_costs),
            )
        )
    if subscription_costs:
        lines.append(
            T(
                "kon.m.abo",
                schnitt=f"{statistics.mean(subscription_costs):.3f}",
                median=f"{statistics.median(subscription_costs):.3f}",
                n=len(subscription_costs),
            )
        )
    local_count = sum(1 for _, end_entry in tasks if end_entry.get("weg") == "lokal")
    if local_count:
        lines.append(T("kon.m.lokal", n=local_count))
    for number, (timing_entry, end_entry) in enumerate(tasks, 1):
        way = end_entry.get("weg") or "api"
        cost = (
            T("kon.m.gegenwert", usd=f"{float(end_entry['abo_kosten_usd']):.3f}")
            if way == "abo" and isinstance(end_entry.get("abo_kosten_usd"), (int, float))
            else T("kon.m.gratis")
            if way == "lokal"
            else T("kon.m.ohne_angabe")
            if way == "abo"
            else f"{float(end_entry.get('usd') or 0.0):.3f} USD"
        )
        until_action = (
            f"{float(timing_entry['bis_aktion_s']):.2f} s"
            if timing_entry.get("bis_aktion_s") is not None
            else T("kon.m.ohne_satzende")
        )
        kind = str(end_entry.get("art", "?"))
        lines.append(
            T(
                "kon.m.zeile",
                nr=number,
                art=T(f"kon.art.{kind}") if f"kon.art.{kind}" in TEXTS else kind,
                bis=until_action,
                s=f"{float(end_entry.get('sekunden') or 0.0):.1f}",
                weg=way,
                geld=cost,
            )
        )
    return "\n".join(lines)
