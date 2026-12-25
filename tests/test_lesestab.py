"""Der Lesestab (lesestab.py): Beim Vorlesen geht er mit der Stimme von Zeile zu Zeile, auf Wunsch liegt er unter der Maus. Er zeigt nur, was wirklich dort steht, hält nichts auf und ist weg, sobald ein
anderes Fenster vorn liegt. Das Fenster ist dieselbe nachgebaute Seite wie in test_zeigen.py."""
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent.lesestab import Vorlage, mal_fuer, zeilen_im_bild  # noqa: E402
from dirigent.mund import stuecke  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from test_zeigen import LINKS, OBEN, ZEILE, Seite, an, pc  # noqa: F401,E402

ABSCHNITT = ["Der Vertrag gilt ein Jahr und verlängert sich", "von selbst. Kündigen kann man bis Ende", "September. Danach gilt er weiter."]
TEXT = " ".join(ABSCHNITT)


class Stimme:
    """Spricht Satz für Satz wie mund.Mund, nur ohne Ton: zeige kommt, sobald ein Satz zu hören ist."""
    zeigt_mit, klingt_s = True, 0.0

    def __init__(self, dauer=0.25): self.spricht, self.toent, self.gesagt, self.dauer, self.halt = threading.Event(), threading.Event(), [], dauer, threading.Event()

    def sage(self, text, zeige=None):
        self.spricht.set()
        self.gesagt.append(text)

        def lauf():
            for _, satz in stuecke(text):
                if self.halt.is_set():
                    break
                self.klingt_s = self.dauer
                self.toent.set()
                if zeige:
                    zeige(satz)
                self.halt.wait(self.dauer)
                self.toent.clear()
            self.spricht.clear()
        threading.Thread(target=lauf, daemon=True).start()


def stab(w): return [p for p in w.buehne.post if p["art"] == "stab"]


def bis(was, s=4.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        if wert := was():
            return wert
        time.sleep(0.01)
    raise AssertionError("kam nie")


def bild(hoch=340, breit=1000, zeilen=((40, 60, 300), (70, 60, 260)), hell=250):
    """Ein Stück Bildschirm: je Zeile (oben, links, rechts) dunkle Striche wie Buchstaben, zwölf Pixel hoch."""
    f = np.full((hoch, breit, 3), hell, np.uint8)
    for o, l, r in zeilen:
        for x in range(l, r, 6):
            f[o:o + 12, x:x + 2] = 40
    return f


@pytest.fixture
def vor(pc):  # noqa: F811
    """vor(Zeilen): Diese Zeilen stehen im Fenster, sechs Zeilen unter dem oberen Rand."""
    alle = []

    def bau(zeilen):
        seite = Seite([*(f"Zeile {n} davor" for n in range(5)), *zeilen, *(f"Zeile {n} danach" for n in range(80))])
        x = pc(seite)
        x.seite, x.mund, x.blicke = seite, Stimme(), []
        x.taetig.an = lambda: True
        x.augen.schau = lambda k: x.blicke.append(list(k)) or bild(k[3] - k[1], k[2] - k[0])
        x.augen.als_url = lambda f: "data:image/jpeg;base64,x"
        alle.append(x)
        return x
    yield bau
    for x in alle:
        x.lesestab.ende()


@pytest.fixture
def w(vor): return vor(ABSCHNITT)


# -- mit der Stimme ----------------------------------------------------------------------------------------------------------------------
def test_er_geht_mit_der_stimme_satz_fuer_satz_ueber_die_zeilen(w):
    assert w.runde([at.ruf("vorlesen", text=TEXT)])[0]["content"]
    bis(lambda: stab(w) and stab(w)[-1] == {"art": "stab", "an": False})
    *saetze, _ = stab(w)
    assert w.mund.gesagt == [TEXT] and [len(p["satz"]) for p in saetze] == [2, 2, 1]
    erste, zweite, dritte = (OBEN + n * ZEILE for n in (5, 6, 7))
    assert saetze[0]["satz"] == [[LINKS, erste, LINKS + 8 * len(ABSCHNITT[0]), erste + ZEILE], [LINKS, zweite, LINKS + 8 * len("von selbst."), zweite + ZEILE]]  # genau dieser Satz, auch über den Umbruch
    assert saetze[1]["satz"][0][0] == LINKS + 8 * len("von selbst. ") and saetze[2]["satz"][0][1] == dritte and all(p["dauer"] == 0.25 for p in saetze)
    assert "bild" in saetze[0] and len(saetze[0]["zeilen"]) == 3 and "bild" not in saetze[1] and "bild" not in saetze[2] and w.seite.wege == []  # ein Bild genügt, und nichts rollt


def test_rollt_der_nutzer_stimmt_der_naechste_satz_wieder(w):
    w.mund.dauer = 0.5
    w.mund.sage(TEXT, w.lesestab.begleite(TEXT))
    bis(lambda: stab(w))
    w.seite.rolle_auf(40)
    neu = bis(lambda: next((p for p in stab(w)[1:] if p["an"]), None))
    assert neu["satz"][0][1] == OBEN + 6 * ZEILE - 40 and neu["bild"]  # mit frischem Bild


@pytest.mark.parametrize("wie", ["fenster", "stopp", "still"])
def test_ist_etwas_anderes_vorn_oder_schweigt_er_ist_er_weg(w, wie):
    w.mund.dauer = 1.5
    w.mund.sage(TEXT, w.lesestab.begleite(TEXT))
    bis(lambda: stab(w))
    if wie == "fenster":
        w.haende.vorn_merken = lambda: 8
    elif wie == "stopp":
        w.zeigen_weg()
    else:
        w.mund.halt.set()
    start = time.monotonic()
    bis(lambda: not stab(w)[-1]["an"])
    assert time.monotonic() - start < 1.0
    time.sleep(0.3)
    assert not stab(w)[-1]["an"] and len(stab(w)) == 2


def test_steht_der_text_nicht_da_wird_nur_vorgelesen(w):
    fremd = "Ganz etwas anderes, das nirgends steht."
    w.mund.sage(fremd, w.lesestab.begleite(fremd))
    bis(lambda: not w.mund.spricht.is_set())
    time.sleep(0.2)
    assert not [p for p in stab(w) if p["an"]] and w.mund.gesagt == [fremd]


@pytest.mark.parametrize("warum", ["morph", "stumm", "gesperrt"])
def test_ohne_aurora_ohne_stimme_und_im_gesperrten_fenster_gibt_es_keinen(w, warum):
    if warum == "morph":
        w.taetig.an = lambda: False
    elif warum == "stumm":
        w.mund.zeigt_mit = False
    else:
        w.haende.vorn = Lage("keepass.exe", "KeePass")
    w.mund.sage(TEXT, w.lesestab.begleite(TEXT))
    time.sleep(0.5)
    assert not [p for p in stab(w) if p["an"]] and not w.blicke


ARTIKEL = ["Der Bundesrat hat am Mittwoch neue Regeln beschlossen.", "Sie gelten ab dem ersten Januar für alle Kantone.", "Bild: Agentur, Archiv", "Wer sein Auto nur selten braucht, zahlt künftig weniger.",
           "Kritik kommt vom Gewerbeverband, der höhere Kosten fürchtet."]
OHNE_BILD = " ".join(z for z in ARTIKEL if not z.startswith("Bild"))


@pytest.mark.parametrize("zeilen, text, soll", [
    (ARTIKEL, OHNE_BILD, [[0], [1], [3], [4]]),
    (ARTIKEL, OHNE_BILD.replace("Mittwoch neue", "Mittwoch die neuen"), [[0], [1], [3], [4]]),
    (ARTIKEL, OHNE_BILD.replace(ARTIKEL[0], "Davon steht hier kein einziges Wort, ganz sicher."), [[1], [3], [4]]),
    (["Der Bundes-", "rat hat neue Regeln beschlossen. Sie gelten für alle Kan-", "tone ab Januar."], "Der Bundesrat hat neue Regeln beschlossen. Sie gelten für alle Kantone ab Januar.", [[0, 1], [1, 2]]),
    (["Mitbringen:", "• Pass oder Identitätskarte", "• Zwei Passfotos", "• Das ausgefüllte Formular"], "Mitbringen: Pass oder Identitätskarte, zwei Passfotos und das ausgefüllte Formular.", [[0, 1, 2, 3]]),
], ids=["bildlegende", "ein Wort anders", "ein Satz fehlt", "trennstriche", "aufzaehlung"])
def test_weicht_der_text_irgendwo_ab_geht_er_trotzdem_mit(vor, zeilen, text, soll):
    """Eine einzige Stelle, die auf dem Bildschirm anders steht, nahm früher jedem Satz den Stab."""
    w = vor(zeilen)
    w.runde([at.ruf("vorlesen", text=text)])
    bis(lambda: stab(w) and not stab(w)[-1]["an"])
    *saetze, _ = stab(w)
    assert [[(z[1] - OBEN) // ZEILE - 5 for z in p["satz"]] for p in saetze] == soll and len(w.blicke) == 1  # jeder Satz auf seinen Zeilen, und ein Bild genügt


def test_steht_derselbe_satz_zweimal_da_geht_es_weiter_statt_zurueck(vor):
    zeilen = ["Das gilt auch für Kinder unter zwölf Jahren.", "Erwachsene zahlen den vollen Preis an der Kasse.", "Das gilt auch für Kinder unter zwölf Jahren.", "Hunde fahren gratis mit, wenn sie klein sind."]
    v = Vorlage(0, "\n".join(zeilen), zeilen)
    gelesen = []
    for z in zeilen:
        a, v.ab = v.naechste(z)[0]
        gelesen.append(v.text[:a].count("\n"))
    assert gelesen == [0, 1, 2, 3]
    assert Vorlage(0, "Im Jahr darauf", ["Ja."]).da == 0 and Vorlage(0, "Sie sagte: «Ja.»", ["Ja."]).orte["Ja."] == [(11, 16)]


# -- unter der Maus ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [TEXT, "Liebe Frau Muster, vielen Dank für Ihre Nachricht. Ich melde mich morgen."], ids=["steht da", "steht nicht da"])
def test_das_vorlesen_nimmt_ihn_nur_solange_die_stimme_ihn_braucht(w, text):
    w.haende.cursor = lambda: (400, 300)
    w.runde([at.ruf("zeige", lesestab=True)])
    assert stab(w)[-1]["wie"] == "maus"
    w.runde([at.ruf("vorlesen", text=text)])
    if text == TEXT:
        bis(lambda: stab(w)[-1].get("wie") == "stimme")
        assert bis(lambda: stab(w)[-1].get("wie") == "maus" and stab(w)[-1])["bild"]  # danach ist er wieder unter der Maus, mit frischem Bild
        assert [p.get("wie", "weg") for p in stab(w)] == ["maus", "stimme", "stimme", "stimme", "weg", "maus"]
    else:
        bis(lambda: not w.mund.spricht.is_set())
        time.sleep(0.3)
        assert len(stab(w)) == 1 and stab(w)[0]["an"]  # er blieb die ganze Zeit
    assert w.lesestab.folgt and "weg" in str(w.runde([at.ruf("zeige", lesestab=False)])[0]["content"]) and not stab(w)[-1]["an"]


def test_er_sagt_nur_dass_er_da_ist_wenn_man_ihn_sieht(w):
    """Tippt der Nutzer den Wunsch bei Morph selbst, liegt dessen Fenster vorn: Dort gibt es keinen, aber im nächsten, das er nach vorn holt."""
    seins, w.haende.arbeitsfenster, w.haende.vorn_merken, w.haende.cursor = w.haende.arbeitsfenster, lambda punkt=None: None, lambda: 99, lambda: (400, 300)
    e = w.runde([at.ruf("zeige", lesestab=True)])[0]
    assert "noch nicht zu sehen" in str(e["content"]) and not stab(w) and w.lesestab.folgt
    w.haende.arbeitsfenster, w.haende.vorn_merken = seins, lambda: 7
    assert bis(lambda: stab(w) and stab(w)[-1])["wie"] == "maus"
    w.haende.vorn_merken = lambda: 8  # von jetzt an ist es sein Fenster
    bis(lambda: not stab(w)[-1]["an"])
    w.haende.vorn_merken, w.haende.cursor = lambda: 7, lambda: (5, 5)
    assert "Die Maus ist gerade nicht im Fenster" in str(w.runde([at.ruf("zeige", lesestab=True)])[0]["content"])


def test_ohne_bild_vom_bildschirm_sagt_er_dass_keiner_erscheint(w):
    def nein(k): raise OSError("Videomodus")
    w.haende.cursor, w.augen.schau = lambda: (400, 300), nein
    e = w.runde([at.ruf("zeige", lesestab=True)])[0]
    assert e.get("is_error") and "kein Bild" in str(e["content"]) and not stab(w) and not w.lesestab.folgt


def test_unter_der_maus_bleibt_er_bis_man_genug_hat_und_ist_im_anderen_fenster_weg(w):
    w.haende.cursor = lambda: (400, 300)
    assert "unter der Maus" in str(w.runde([at.ruf("zeige", lesestab=True)])[0]["content"])
    p = bis(lambda: stab(w) and stab(w)[-1])
    l, o, r, u = p["von"]
    assert p["wie"] == "maus" and p["bild"] and (l, r) == (90, 1110) and o < 300 < u and [z[1] < 300 for z in p["zeilen"]] and all(o < z[1] < z[3] < u for z in p["zeilen"])
    time.sleep(0.5)
    assert len(stab(w)) == 1  # es ändert sich nichts, also kommt auch nichts
    w.haende.vorn_merken = lambda: 8
    bis(lambda: not stab(w)[-1]["an"])
    w.haende.vorn_merken = lambda: 7
    assert bis(lambda: stab(w)[-1]["an"] and stab(w)[-1])["bild"]  # mit dem Fenster ist auch er wieder da
    assert w.lesestab.folgt and "weg" in str(w.runde([at.ruf("zeige", lesestab=False)])[0]["content"])
    assert not stab(w)[-1]["an"] and not w.lesestab.folgt


def test_ohne_aurora_sagt_er_es_ehrlich(w):
    w.taetig.an = lambda: False
    e = w.runde([at.ruf("zeige", lesestab=True)])[0]
    assert e.get("is_error") and "Aurora" in str(e["content"]) and not stab(w)


# -- Zeilen im Bild ------------------------------------------------------------------------------------------------------------------------
def test_zeilen_findet_er_im_bild_und_nur_in_der_spalte_unter_der_maus():
    f = bild(zeilen=((40, 60, 300), (70, 60, 260), (40, 600, 800), (100, 600, 760)))
    f[200:330, 60:300] = np.random.default_rng(3).integers(0, 255, (130, 240, 3), np.uint8)  # ein Bild ist keine Zeile
    links, rechts = zeilen_im_bild(f, 180), zeilen_im_bild(f, 700)
    assert [(z[0], z[1] <= 40 < 52 <= z[3] or z[1] <= 70 < 82 <= z[3]) for z in links] == [(59, True), (59, True)] and [z[2] < 310 for z in links] == [True, True]
    assert [z[0] for z in rechts] == [599, 599] and [z[1] for z in rechts][1] > 90
    assert zeilen_im_bild(np.full((340, 900, 3), 200, np.uint8), 400) == []


def test_enge_zeilen_deren_buchstaben_sich_beruehren_bleiben_zwei():
    f = bild(zeilen=((40, 60, 400), (55, 60, 400), (70, 60, 400)))
    f[52:55, 60:62] = f[52:55, 90:92] = f[67:70, 120:122] = f[67:70, 150:152] = 40  # Unterlängen
    assert len(zeilen_im_bild(f, 200)) == 3


def test_kleine_schrift_wird_gross_und_grosse_nicht_uebertrieben():
    assert mal_fuer(12, 1920) == pytest.approx(34 / 12, abs=.01) and mal_fuer(60, 1920) == 1.4 and mal_fuer(4, 1920) == 3.0
