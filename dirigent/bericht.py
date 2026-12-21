"""Was hat der letzte Auftrag getan und gekostet? Liest nur das eigene Protokoll und das Kostenbuch."""
from __future__ import annotations

import json
from pathlib import Path

ZEIGEN = ("satz", "runde", "aufruf", "pfoertner", "fehler", "zusatz_weg", "api_fehler", "programmfehler", "notstopp", "freigabe_antwort",
          "takt", "eingefuegt", "ignoriert", "tempo", "ende")
RUBRIKEN = (("modell_s", "Warten auf Claude"), ("aktionen_s", "Aktionen"), ("bild_s", "Bildschirmfotos"), ("ruhe_s", "Warten auf Ruhe"),
            ("warten_s", "Warten auf Fenster und Seiten"), ("karte_s", "Ihre Karte"), ("rest_s", "Rest"))


def zeilen(datei: Path) -> list[dict]:
    aus = []
    for z in datei.read_text(encoding="utf-8").splitlines():
        try:
            aus.append(json.loads(z))
        except ValueError:
            continue
    return aus


def letzter_auftrag(alle: list[dict], anzahl: int = 1) -> list[dict]:
    """Die letzten `anzahl` Aufträge: vom Satz vor dem ersten davon bis zum letzten Ende."""
    enden = [i for i, z in enumerate(alle) if z.get("ereignis") == "ende"]
    if not enden:
        return []
    n = min(anzahl, len(enden))
    erstes, vorher = enden[-n], (enden[-n - 1] if len(enden) > n else -1)
    start = max((i for i, z in enumerate(alle[:erstes]) if z.get("ereignis") == "satz" and i > vorher), default=vorher + 1)
    return [z for z in alle[start:enden[-1] + 1] if z.get("ereignis") in ZEIGEN]


def text(teil: list[dict]) -> str:
    aus = []
    for z in teil:
        zeit = z.get("zeit", "")[11:22]
        rest = {k: v for k, v in z.items() if k not in ("zeit", "ereignis")}
        if z["ereignis"] == "pfoertner" and rest.get("art") == "erlaubt":
            rest = {k: rest[k] for k in ("art", "prozess", "typ", "ziel") if rest.get(k)}
        aus.append(f"{zeit}  {z['ereignis']:<10} " + ", ".join(f"{k}={v}" for k, v in rest.items()))
    return "\n".join(aus)


def kosten(datei: Path, heute: str) -> str:
    try:
        tage = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "Kostenbuch leer."
    monat = sum(v for k, v in tage.items() if k.startswith(heute[:7]))
    return f"Kosten heute {tage.get(heute, 0):.3f} USD, diesen Monat {monat:.3f} USD (Schätzung des Programms, massgebend ist die Console)."


def tempo_satz(z: dict) -> str:
    """Eine Zeile aus dem Protokolleintrag "tempo": wofür die Zeit eines Auftrags draufging."""
    def f(k):
        return float(z.get(k) or 0.0)
    teile = [f"Warten auf Claude {f('modell_s'):.1f} s" + (f" (bis zur ersten Antwort {f('erstes_s'):.1f} s)" if f("erstes_s") else "")]
    aktionen = f"Aktionen {f('aktionen_s'):.1f} s"
    if f("tippen_s"):
        aktionen += f" (davon Tippen {f('tippen_s'):.1f} s" + (f", Feld prüfen {f('fokus_s'):.1f} s" if f("fokus_s") else "") + ")"
    teile += [aktionen, f"Bildschirmfotos {f('bild_s'):.1f} s", f"Warten auf Ruhe {f('ruhe_s'):.1f} s"]
    if f("warten_s"):
        teile.append(f"Warten auf Fenster und Seiten {f('warten_s'):.1f} s")
    if f("karte_s"):
        teile.append(f"Ihre Karte {f('karte_s'):.1f} s")
    teile.append(f"Rest {f('rest_s'):.1f} s")
    meist = max(RUBRIKEN[:-1], key=lambda r: f(r[0]))
    zusatz = f" Auf dem Abo darin {f('start_s'):.1f} s Start von Claude Code." if z.get("weg") == "abo" and f("start_s") else ""
    if z.get("weg") == "abo" and z.get("vorgewaermt"):
        zusatz += " Claude Code war vorgewärmt."
    if z.get("weg") == "abo" and z.get("mit_bild"):
        zusatz += " Das erste Bild ging mit dem Auftrag."
    if z.get("erstes_werkzeug"):
        zusatz += f" Erstes Werkzeug: {z['erstes_werkzeug']}."
    return vorn_satz(z) + f"Zeit {f('gesamt_s'):.1f} s: " + ", ".join(teile) + f". Am meisten: {meist[1]}." + zusatz


def vorn_satz(z: dict) -> str:
    """Die erste Zahl: vom Satzende bis zur ersten Aktion. Fehlt bei Getipptem."""
    if z.get("bis_aktion_s") is None:
        return ""
    s = f"Vom Satzende bis zur ersten Aktion {float(z['bis_aktion_s']):.1f} s"
    if z.get("bis_antwort_s") is not None:
        s += f" (bis zur ersten Antwort von Claude {float(z['bis_antwort_s']):.1f} s)"
    return s + ". "


def tempo(teil: list[dict]) -> str:
    """Je Auftrag eine Zeile, aus den Einträgen "tempo"."""
    return "\n".join(tempo_satz(z) for z in teil if z.get("ereignis") == "tempo")


def messung(alle: list[dict]) -> str:
    """`uv run dirigent bericht messung`: die Aufträge seit dem letzten "Stoppuhr an" (bis "Stoppuhr aus", wenn danach): Anzahl,
    wie viele fertig, Median vom Satzende bis zur ersten Aktion (bis_aktion_s, dieselbe Zahl wie auf der Stoppuhr) und Kosten
    je Auftrag. API: was das Programm bucht (usd). Abo: kein Geld, nur der Gegenwert, den Claude Code nennt (abo_kosten_usd:
    was es über die API gekostet hätte)."""
    import statistics
    an = [i for i, z in enumerate(alle) if z.get("ereignis") == "stoppuhr" and z.get("an") is True]
    if not an:
        return "Keine Messung: Im Protokoll fehlt \"Stoppuhr an\". Zuerst sagen: Stoppuhr an."
    start = an[-1]
    ende = next((i for i in range(start + 1, len(alle)) if alle[i].get("ereignis") == "stoppuhr" and alle[i].get("an") is False),
                len(alle))
    teil = alle[start + 1:ende]
    auftraege, tempo = [], None
    for z in teil:  # jedes Hirn schreibt "tempo" direkt vor "ende"
        if z.get("ereignis") == "tempo":
            tempo = z
        elif z.get("ereignis") == "ende":
            auftraege.append((tempo or {}, z))
            tempo = None
    seit = alle[start].get("zeit", "")
    kopf = f"Messung seit Stoppuhr an ({seit[8:10]}.{seit[5:7]}. {seit[11:16]})" if len(seit) >= 16 else "Messung seit Stoppuhr an"
    if not auftraege:
        return kopf + ": noch kein Auftrag."
    fertig = sum(1 for _, e in auftraege if e.get("art") == "fertig")
    zeilen = [f"{kopf}: {len(auftraege)} Aufträge, {fertig} fertig."]
    werte = [float(t["bis_aktion_s"]) for t, _ in auftraege if t.get("bis_aktion_s") is not None]
    if werte:
        zeilen.append(f"Vom Satzende bis zur ersten Aktion: Median {statistics.median(werte):.2f} s ({len(werte)} Werte, "
                      f"kürzester {min(werte):.2f} s, längster {max(werte):.2f} s).")
    else:
        zeilen.append("Vom Satzende bis zur ersten Aktion: kein Wert (getippte Aufträge haben kein Satzende).")
    api = [float(e.get("usd") or 0.0) for _, e in auftraege if e.get("weg") not in ("abo", "lokal")]
    abo = [float(e["abo_kosten_usd"]) for _, e in auftraege if e.get("weg") == "abo" and isinstance(e.get("abo_kosten_usd"), (int, float))]
    if api:
        zeilen.append(f"Kosten je Auftrag über die API (gebucht): im Schnitt {statistics.mean(api):.3f} USD, Median "
                      f"{statistics.median(api):.3f} USD, zusammen {sum(api):.3f} USD ({len(api)} Aufträge).")
    if abo:
        zeilen.append(f"Abo: kein Geld, Gegenwert laut Claude Code (was es über die API gekostet hätte): im Schnitt "
                      f"{statistics.mean(abo):.3f} USD, Median {statistics.median(abo):.3f} USD ({len(abo)} Aufträge).")
    lokal = sum(1 for _, e in auftraege if e.get("weg") == "lokal")
    if lokal:
        zeilen.append(f"Lokal: {lokal} Aufträge, gratis.")
    for n, (t, e) in enumerate(auftraege, 1):
        weg = e.get("weg") or "api"
        geld = (f"Gegenwert {float(e['abo_kosten_usd']):.3f} USD" if weg == "abo" and isinstance(e.get("abo_kosten_usd"), (int, float))
                else "gratis" if weg == "lokal" else "ohne Angabe" if weg == "abo" else f"{float(e.get('usd') or 0.0):.3f} USD")
        bis = f"{float(t['bis_aktion_s']):.2f} s" if t.get("bis_aktion_s") is not None else "ohne Satzende"
        zeilen.append(f"  {n}. {e.get('art', '?')}, bis zur ersten Aktion {bis}, gesamt {float(e.get('sekunden') or 0.0):.1f} s, "
                      f"{weg}, {geld}")
    return "\n".join(zeilen)
