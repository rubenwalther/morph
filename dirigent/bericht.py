"""Was hat der letzte Auftrag getan und gekostet? Liest nur das eigene Protokoll und das Kostenbuch.
Die Sätze folgen [ohr] sprache (texte.T, Schlüssel "kon.b." und "kon.m."); die Zeilen des Protokolls selbst bleiben, wie sie sind."""
from __future__ import annotations

import json
from pathlib import Path

from .texte import TEXTE, T

ZEIGEN = ("satz", "runde", "aufruf", "pfoertner", "fehler", "zusatz_weg", "api_fehler", "programmfehler", "notstopp", "freigabe_antwort",
          "takt", "eingefuegt", "ignoriert", "folge", "voraus", "eingabe", "tempo", "ende")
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
        return T("kon.b.kostenbuch_leer")
    monat = sum(v for k, v in tage.items() if k.startswith(heute[:7]))
    return T("kon.b.kosten", heute=f"{tage.get(heute, 0):.3f}", monat=f"{monat:.3f}")


def rubrik(schluessel: str) -> str:
    """Name einer Rubrik in der eingestellten Sprache ("Warten auf Claude" / "Waiting for Claude")."""
    name = dict(RUBRIKEN).get(schluessel, schluessel)
    return T(f"kon.b.r.{schluessel}") if f"kon.b.r.{schluessel}" in TEXTE else name


def tempo_satz(z: dict) -> str:
    """Eine Zeile aus dem Protokolleintrag "tempo": wofür die Zeit eines Auftrags draufging."""
    def f(k):
        return float(z.get(k) or 0.0)

    def stueck(k):
        return f"{rubrik(k)} {f(k):.1f} s"
    teile = [stueck("modell_s") + (T("kon.b.erste_antwort", s=f"{f('erstes_s'):.1f}") if f("erstes_s") else "")]
    aktionen = stueck("aktionen_s")
    if f("tippen_s"):
        aktionen += T("kon.b.tippen", s=f"{f('tippen_s'):.1f}") + (T("kon.b.fokus", s=f"{f('fokus_s'):.1f}") if f("fokus_s") else "") + ")"
    teile += [aktionen, stueck("bild_s"), stueck("ruhe_s")]
    if f("warten_s"):
        teile.append(stueck("warten_s"))
    if f("karte_s"):
        teile.append(stueck("karte_s"))
    teile.append(stueck("rest_s"))
    meist = max(RUBRIKEN[:-1], key=lambda r: f(r[0]))
    zusatz = T("kon.b.abo_start", s=f"{f('start_s'):.1f}") if z.get("weg") == "abo" and f("start_s") else ""
    if z.get("weg") == "abo" and z.get("vorgewaermt"):
        zusatz += T("kon.b.vorgewaermt")
    if z.get("weg") == "abo" and z.get("mit_bild"):
        zusatz += T("kon.b.mit_bild")
    if z.get("voraus"):
        zusatz += T("kon.b.voraus")
    if z.get("erstes_werkzeug"):
        zusatz += T("kon.b.erstes_werkzeug", name=z["erstes_werkzeug"])
    if z.get("modell") and z.get("stufe"):
        from .tempo import rang
        zusatz += T("kon.b.stufe", modell=z["modell"], stufe=rang(z["stufe"]) + 1, grund=z.get("stufe_grund") or "?")
    return vorn_satz(z) + T("kon.b.zeit", s=f"{f('gesamt_s'):.1f}", teile=", ".join(teile), meist=rubrik(meist[0])) + zusatz


def vorn_satz(z: dict) -> str:
    """Die erste Zahl: vom Satzende bis zur ersten Aktion. Fehlt bei Getipptem."""
    if z.get("bis_aktion_s") is None:
        return ""
    s = T("kon.b.vorn", s=f"{float(z['bis_aktion_s']):.1f}")
    if z.get("bis_antwort_s") is not None:
        s += T("kon.b.vorn_antwort", s=f"{float(z['bis_antwort_s']):.1f}")
    return s + ". "


def tempo(teil: list[dict]) -> str:
    """Je Auftrag eine Zeile, aus den Einträgen "tempo"."""
    return "\n".join(tempo_satz(z) for z in teil if z.get("ereignis") == "tempo")


def messung(alle: list[dict]) -> str:
    """`uv run morph bericht messung`: die Aufträge seit dem letzten "Stoppuhr an" (bis "Stoppuhr aus", wenn danach): Anzahl,
    wie viele fertig, Median vom Satzende bis zur ersten Aktion (bis_aktion_s, dieselbe Zahl wie auf der Stoppuhr) und Kosten
    je Auftrag. API: was das Programm bucht (usd). Abo: kein Geld, nur der Gegenwert, den Claude Code nennt (abo_kosten_usd:
    was es über die API gekostet hätte)."""
    import statistics
    an = [i for i, z in enumerate(alle) if z.get("ereignis") == "stoppuhr" and z.get("an") is True]
    if not an:
        return T("kon.m.keine")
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
    kopf = T("kon.m.kopf_zeit", zeit=f"{seit[8:10]}.{seit[5:7]}. {seit[11:16]}") if len(seit) >= 16 else T("kon.m.kopf")
    if not auftraege:
        return T("kon.m.noch_keiner", kopf=kopf)
    fertig = sum(1 for _, e in auftraege if e.get("art") == "fertig")
    zeilen = [T("kon.m.anzahl", kopf=kopf, n=len(auftraege), fertig=fertig)]
    werte = [float(t["bis_aktion_s"]) for t, _ in auftraege if t.get("bis_aktion_s") is not None]
    if werte:
        zeilen.append(T("kon.m.median", median=f"{statistics.median(werte):.2f}", n=len(werte), min=f"{min(werte):.2f}",
                        max=f"{max(werte):.2f}"))
    else:
        zeilen.append(T("kon.m.kein_wert"))
    if versuche := [z for z in teil if z.get("ereignis") == "voraus"]:  # voraus.py: Lohnt es sich?
        def median(mit: bool) -> str:
            w = [float(t["bis_aktion_s"]) for t, _ in auftraege if t.get("bis_aktion_s") is not None and bool(t.get("voraus")) is mit]
            return f"{statistics.median(w):.2f}" if w else "?"
        zeilen.append(T("kon.m.voraus", genutzt=sum(z.get("ergebnis") == "genutzt" for z in versuche), n=len(versuche), mit=median(True), ohne=median(False)))
    api = [float(e.get("usd") or 0.0) for _, e in auftraege if e.get("weg") not in ("abo", "lokal")]
    abo = [float(e["abo_kosten_usd"]) for _, e in auftraege if e.get("weg") == "abo" and isinstance(e.get("abo_kosten_usd"), (int, float))]
    if api:
        zeilen.append(T("kon.m.api", schnitt=f"{statistics.mean(api):.3f}", median=f"{statistics.median(api):.3f}", summe=f"{sum(api):.3f}",
                        n=len(api)))
    if abo:
        zeilen.append(T("kon.m.abo", schnitt=f"{statistics.mean(abo):.3f}", median=f"{statistics.median(abo):.3f}", n=len(abo)))
    lokal = sum(1 for _, e in auftraege if e.get("weg") == "lokal")
    if lokal:
        zeilen.append(T("kon.m.lokal", n=lokal))
    for n, (t, e) in enumerate(auftraege, 1):
        weg = e.get("weg") or "api"
        geld = (T("kon.m.gegenwert", usd=f"{float(e['abo_kosten_usd']):.3f}") if weg == "abo" and isinstance(e.get("abo_kosten_usd"), (int, float))
                else T("kon.m.gratis") if weg == "lokal" else T("kon.m.ohne_angabe") if weg == "abo" else f"{float(e.get('usd') or 0.0):.3f} USD")
        bis = f"{float(t['bis_aktion_s']):.2f} s" if t.get("bis_aktion_s") is not None else T("kon.m.ohne_satzende")
        art = str(e.get("art", "?"))
        zeilen.append(T("kon.m.zeile", nr=n, art=T(f"kon.art.{art}") if f"kon.art.{art}" in TEXTE else art, bis=bis,
                        s=f"{float(e.get('sekunden') or 0.0):.1f}", weg=weg, geld=geld))
    return "\n".join(zeilen)
