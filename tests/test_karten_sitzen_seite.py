"""Auf jeder Karte der Bühne steht der Text ganz da, an einer Kante und in den vorgesehenen Grössen, egal wie lang er ist und was sich ändert, während sie steht. Die echte Seite in Chromium, mit gestellter Uhr.

Woran es lag: Auf der Übungskarte teilten sich Titel, Ziel und Zahl eine Zeile, und die Zahl gab nie nach. Mit einer langen Einheit blieb für den Rest eine Spalte von einem Wort. Und wo die Karte steht, war mit
der Grösse vom Anfang gerechnet: Wuchs der Text, ragte sie aus dem Bildschirm. Wie es unter Windows aussieht, prüft hier niemand. Braucht einen Browser, sonst überspringen sich die Tests."""
import re

import pytest

import buehne_im_browser as bb
from morph.common import texts
from morph.reflex.reflexes import Reflexes
from morph.reflex.reflex_signs import ReflexSigns
from morph.safety.collection_card import Item, Collection
from test_bedienung_seite import browser  # noqa: F401
from test_uebergaenge_seite import Gestellt

GROESSEN = [12, 12.5, 13, 13.5, 14, 15, 16, 17, 19, 22, 27, 28]  # alle, die in den Dateien der Bühne für Karten stehen, bei normaler Schrift
# Was an derselben linken Kante beginnt, je Karte. Leer: Dort steht es mit Absicht anders (Spalten, Mitte)
KARTEN = {
    "#rx-uebt": "header b,small,p", "#rx-pille": "b,small", "#karte.da": ".a,.z,pre,.hk", "#blase.da:not(.unterschrift)": "span", "#zettel:not(.aus) .zettelkarte:not(.weg)": "li>span", "#chips.da .chip": "b,span",
    "#schau .pille.da": "b,small", "#aufnahme.da": "", "#stoppuhr.da": ".z,.m,li>span", "#prompt.da": "", "#arbeit.an #arbeitsschild": "",
    ".sk-karte.sk-da": "",  # sie wird als Ganzes grösser gestellt (zoom), und ihre Zahl oben steht allein: Ihre Grössen prüft test_sammelkarte_seite.py
}
SITZT = """([KARTEN, GROESSEN]) => {
  const aus = new Set(), um = 1.6, s = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--s')) || 1; let gesehen = 0;
  for (const [wahl, links] of Object.entries(KARTEN)) for (const k of document.querySelectorAll(wahl)) {
    const K = (k.querySelector(':scope>.grund') || k).getBoundingClientRect(), st = getComputedStyle(k), name = wahl.split(/[.: ]/)[0] + (k.id ? '' : ' ' + k.className), teile = [], mitte = links && [...k.querySelectorAll(links)]; if (!K.width || st.visibility !== 'visible' || +st.opacity < .5) continue;
    if (K.left < -um || K.top < -um || K.right > innerWidth + um || K.bottom > innerHeight + um) aus.add(`${name} ragt aus dem Bildschirm: ${[K.left, K.top, K.right, K.bottom].map(Math.round)}`);
    const w = document.createTreeWalker(k, NodeFilter.SHOW_TEXT);
    for (let n; n = w.nextNode();) {
      const e = n.parentElement, c = getComputedStyle(e), t = n.data.trim().slice(0, 26); if (!t || c.visibility !== 'visible' || c.display === 'none' || +c.opacity < .5) continue; const r = document.createRange(); r.selectNodeContents(n); const rollt = []; for (let a = e; a !== k; a = a.parentElement) if (/auto|scroll/.test(getComputedStyle(a).overflowY)) rollt.push(a.getBoundingClientRect());  // was gerade weggerollt ist, sieht man nicht
      const q = [...r.getClientRects()].filter(q => q.width > .5 && rollt.every(A => q.top >= A.top - 1 && q.bottom <= A.bottom + 1)); if (!q.length) continue; gesehen++;
      const px = parseFloat(c.fontSize) / s; if (!wahl.startsWith('.sk-') && ![px, wahl.startsWith('#zettel') ? px * s : px].some(p => GROESSEN.some(g => Math.abs(g - p) < .06))) aus.add(`${name} «${t}» hat eine fremde Grösse: ${px.toFixed(1)}`);
      for (const z of q) {
        if (z.left < K.left + 3 || z.right > K.right - 3 || z.top < K.top - um || z.bottom > K.bottom + um) aus.add(`${name} «${t}» ragt hinaus`);
        for (let a = e; ; a = a.parentElement) { const o = getComputedStyle(a), A = a.getBoundingClientRect(); if (/hidden|clip/.test(o.overflowX) && (z.left < A.left - um || z.right > A.right + um) || /hidden|clip/.test(o.overflowY) && (z.top < A.top - 3 || z.bottom > A.bottom + 3)) aus.add(`${name} «${t}» ist abgeschnitten`); if (a === k) break; }
      }
      const zeilen = []; for (const z of [...q].sort((a, b) => a.top - b.top)) { const l = zeilen.at(-1); if (l && z.top - l.top < 5) { l.left = Math.min(l.left, z.left); l.right = Math.max(l.right, z.right); } else zeilen.push({ top: z.top, left: z.left, right: z.right }); }
      if (zeilen.length > 3 && Math.max(...zeilen.map(z => z.right - z.left)) < .4 * K.width) aus.add(`${name} «${t}» steht in einer Spalte von ${Math.round(Math.max(...zeilen.map(z => z.right - z.left)))} px`);
      teile.push({ t, q, zeilen, bei: mitte && mitte.find(m => m.contains(e)) });
    }
    const reihen = new Map(); for (const x of teile) if (x.bei) for (const z of x.zeilen) { const o = [...reihen.keys()].find(o => Math.abs(o - z.top) < 7) ?? z.top; reihen.set(o, Math.min(reihen.get(o) ?? 1e9, z.left)); }  // mehrere Wörter in einer Zeile: Es zählt das erste
    const kanten = [...reihen.values()]; if (kanten.length && Math.max(...kanten) - Math.min(...kanten) > um) aus.add(`${name} steht schief: linke Kanten bei ${[...new Set(kanten.map(Math.round))]}`);
    teile.forEach((a, i) => { for (const b of teile.slice(i + 1)) for (const x of a.q) for (const y of b.q) if (Math.min(x.right, y.right) - Math.max(x.left, y.left) > 1.5 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 5) aus.add(`${name} «${a.t}» liegt auf «${b.t}»`); });
  }
  return { aus: [...aus], gesehen };
}"""
BILD = "() => new Promise(r => { const o = new ResizeObserver(() => { o.disconnect(); r(); }); o.observe(document.body); })"  # die Uhr ist gestellt, die Bilder nicht: So eins kommt erst, wenn alles andere darin geordnet ist
FELD = [1234, 180, 2322, 1008]  # das Brett, gemessen in echten Pixeln auf 3440 mal 1440
VOLL = [0, 0, 3440, 1392]
# So schreibt Claude es wirklich: ein Wort oder ein halber Satz (reflexes._title 60 Zeichen, einheit 30, gut 60)
KURZ = {"de": ("Agar", "", "grösser werden"), "en": ("Agar", "", "grow bigger")}
LANG = {"de": ("Minesweeper Expert schnell und ohne Fehler lösen", "aufgedeckte Felder ohne Mine", "schneller lösen, möglichst ohne je eine Mine zu treffen"),
        "en": ("Solve Minesweeper Expert quickly and without mistakes", "cells opened without a mine", "solve it faster, ideally without ever hitting a mine")}


def worte(titel, einheit):
    return Reflexes.words({"einheit": einheit, "titel": titel}, "laeuft", "stopp", "punkte", "zaehlt", "angehalten", "angehalten_s", "kann", "kann_s", "uebt", "versuch", "einheit", "alle", "sitzen", "durch", "schluss", "seit") | {
        "je_sekunde": texts.T("reflex.je_sekunde"), "haende": texts.T("reflex.haende_in"), "treffer": texts.T("reflex.treffer_in")}


class Karten(Gestellt):
    """Masse sind echte Pixel, wie sie Windows nennt; dpr ist die Skalierung."""

    def __init__(self, browser, monkeypatch, bild=(3440, 1440), dpr=1.0, schrift=1, sprache="de", aurora=False, **mehr):
        texts.set_language(sprache)
        self.sprache = sprache
        super().__init__(browser, monkeypatch, breite=round(bild[0] / dpr), hoehe=round(bild[1] / dpr), dpr=dpr, **({"ohne_grafik": False} if aurora else {}), **mehr)
        if aurora:
            self.send(art="skin", wer="aurora")
        self.send(art="bedienung", figur=1, schrift=schrift)
        self.warte(1200)

    def sitzt(self, wann=""):
        """Alles, was gerade steht, steht richtig, sobald ein echtes Bild davon gemalt ist."""
        self.js(BILD)
        m = self.js(SITZT, [KARTEN, GROESSEN])
        assert m["gesehen"] and not m["aus"], (wann, m["aus"])
        return m["gesehen"]

    def reflex(self, was, **mehr): self.send(art="reflex", was=was, **mehr)

    def uebt(self, t, nr=1, davor=(), meidet=FELD, **mehr):
        titel, einheit, gut = t[self.sprache]
        self._sende(ReflexSigns._labelled({"art": "reflex", "was": "uebt", "titel": titel, "nr": nr, "form": "punkte", "griffe": [], "ziel": None, "hoechstens": 45, "meidet": meidet, "darauf": gut, "worte": worte(titel, einheit), "davor": list(davor), **mehr}))

    def stand(self, sekunden, punkte, haende=0, **mehr): self.reflex("stand", **{"sekunden": sekunden, "punkte": punkte, "haende": haende, "griffe": []} | mehr)
    def versuch(self, nr, sekunden, punkte, schluss="fertig", **mehr): self.reflex("versuch", **{"nr": nr, "sekunden": sekunden, "punkte": punkte, "griffe": [], "kurve": [[0, 0], [sekunden, punkte or 0]], "haende": 40, "treffer": 30, "schluss": schluss} | mehr)


@pytest.fixture
def auf(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    da = []

    def bau(**mehr):
        da.append(Karten(browser, monkeypatch, **mehr))
        return da[-1]
    yield bau
    for s in da:
        fehler = s.fehler
        s.zu()
        assert not fehler


LAGEN = [  # Bildschirm, Skalierung, Schrift, Sprache, Ton
    {"bild": (3440, 1440), "dpr": 1.0, "schrift": 1, "sprache": "de", "ton": "dunkel", "aurora": True},  # wie am PC, an dem es auffiel
    {"bild": (3440, 1440), "dpr": 1.25, "schrift": 1.3, "sprache": "en", "ton": "hell"},
    {"bild": (1920, 1080), "dpr": 1.5, "schrift": 1.15, "sprache": "de", "ton": "hell"},
    {"bild": (1920, 1080), "dpr": 1.5, "schrift": 1.3, "sprache": "de", "ton": "dunkel"},
]
FELD_KLEIN = [700, 60, 1500, 620]


def davor(*punkte): return [{"sekunden": 20.0 + i, "punkte": p, "griffe": [], "kurve": [[0, 0], [20.0 + i, p]]} for i, p in enumerate(punkte)]


@pytest.mark.parametrize("lage", LAGEN, ids=lambda k: f"{k['bild'][0]}-{k['dpr']}-{k['schrift']}-{k['sprache']}")
@pytest.mark.parametrize("text", [KURZ, LANG], ids=["kurz", "lang"])
def test_die_uebungskarte_steht_in_jeder_runde_ganz_da(auf, text, lage):
    s = auf(**lage)
    feld = FELD if lage["bild"][0] > 2000 else FELD_KLEIN
    s.uebt(text, meidet=feld)
    s.warte(300)
    s.sitzt("am Anfang")
    for i, p in enumerate((1, 16, 378, 1000, 123456)):  # die Zahl wächst, während die Karte schon steht
        s.stand(3.0 + 9 * i, p, 10 * i)
        s.warte(33)
        s.sitzt(f"unterwegs, {p}")
    s.versuch(1, 39.0, 123456)
    s.warte(300)
    s.sitzt("nach der Runde")
    assert not [z for z in s.roh if z.startswith("ZEICHEN:")]  # «kein Platz»: Sie ragte unten hinaus
    s.uebt(text, nr=2, davor=davor(123456), meidet=feld)  # jetzt wieder klein: Die Zahl bleibt, wo sie war, neben dem Titel am rechten Rand, darunter am linken
    s.stand(3.0, 7, 2)
    s.warte(300)
    s.sitzt("kleine Zahl nach einer grossen")
    links, rechts, l, r = s.js("(() => { const k = document.querySelector('#rx-uebt header').getBoundingClientRect(), a = document.createRange(); a.selectNodeContents(document.getElementById('rx-mass')); const q = a.getBoundingClientRect(); return [k.left, k.right, q.left, q.right]; })()")
    assert min(abs(l - links), abs(r - rechts)) < 2.5 and (text is LANG) == (abs(l - links) < 2.5), (links, rechts, l, r)
    s.reflex("weg")
    s.warte(300)
    s.uebt(text, meidet=None, ohneFlug=True)  # auf der zweiten Bühne steht sie neben der Figur, dort gibt es kein Feld
    for p in (1, 1000, 123456):
        s.stand(9.0, p, 10)
        s.warte(66)
        s.sitzt(f"auf dem Bildschirm daneben, {p}")
    for zahlen in ([378, 1000], [12.5, 1000, 335, 1000, 369, 378, 366], [1234567] * 3, list(range(900, 960))):
        s.uebt(text, nr=len(zahlen) + 1, davor=davor(*zahlen), meidet=feld)
        s.stand(12.0, 369, 40)
        s.warte(400)
        s.sitzt(f"Runde {len(zahlen) + 1}")


@pytest.mark.parametrize("lage", LAGEN, ids=lambda k: f"{k['bild'][0]}-{k['dpr']}-{k['schrift']}-{k['sprache']}")
def test_auch_zeile_und_schild_eines_reflexes_stehen_ganz_da(auf, lage):
    s = auf(**lage)
    voll = [0, 0, lage["bild"][0], lage["bild"][1] - 48]
    for ecke in ("lu", "ro"):  # füllt das Spiel alles, bleibt eine Zeile in der Ecke
        s.uebt(LANG, nr=12, davor=davor(378, 1000), meidet=voll)
        s.reflex("ecke", ecke=ecke)
        s.warte(1700)
        for p in (3, 369, 123456):
            s.stand(12.0, p, 40)
            s.warte(100)
            s.sitzt(f"Zeile {ecke}, {p}")
        s.versuch(12, 28.3, 369, "zeit")
        s.warte(1500)
        s.sitzt("die Karte klappte neben der Zeile auf")
        s.reflex("weg")
        s.warte(400)
    titel, einheit, _ = LANG[s.sprache]
    w = worte(titel, einheit)
    s.reflex("laeuft", titel=titel, meidet=FELD if lage["bild"][0] > 2000 else FELD_KLEIN, worte=w)
    s.warte(300)
    s.sitzt("Schild")
    for p in (1, 1000, 123456):
        s.stand(30.0, p)
        s.warte(60)
        s.sitzt(f"Schild, {p}")
    s.reflex("ende", wie="stopp", gut=False, worte=w)
    s.warte(300)
    s.sitzt("angehalten")
    s.warte(3000)
    s.reflex("kann", titel=titel, worte=w)
    s.warte(300)
    s.sitzt("er kann es")


STEHT = """() => { const q = [...document.querySelectorAll('#rx-zeiten span')], h = e => +e.firstChild.style.getPropertyValue('--h'); return { zahl: document.getElementById('rx-mass').textContent, satz: document.querySelector('#rx-uebt p').textContent, zeile: document.querySelector('#rx-pille>span').textContent,
  zahlen: q.map(e => e.lastChild.textContent.trim()).filter(Boolean), hoch: q.map(h).filter(Boolean).length, aus: q.filter(e => e.classList.contains('aus')).length }; }"""


@pytest.mark.parametrize("form", ["griffe", "punkte"])
def test_eine_vorzeitig_verlorene_runde_steht_als_verloren_da_und_nie_als_zeit(auf, form):
    """Nach drei Sekunden in die Bombe gelaufen: Das ist keine gute Zeit und keine schlechte."""
    s = auf(ohne_grafik=True)
    if form == "griffe":
        fertig, aus, mehr = {"sekunden": 41.0, "punkte": None, "griffe": [0, 0], "kurve": []}, {"sekunden": 3.0, "punkte": None, "griffe": [0, 1], "kurve": [], "verloren": True}, {"griffe": ["Öffnen", "Markieren"], "form": "griffe"}
    else:
        fertig, aus, mehr = davor(1000)[0], davor(96)[0] | {"verloren": True}, {}
    s.uebt(LANG, nr=3, davor=[fertig, aus], **mehr)
    s.stand(2.0, None if form == "griffe" else 12, 5, griffe=[0, None] if form == "griffe" else [])
    s.warte(200)
    assert s.js(STEHT)["zahl"] != "Verloren"  # sie läuft noch
    s.versuch(3, 3.4, None if form == "griffe" else 12, "steht", griffe=[0, 1] if form == "griffe" else [], kurve=[], verloren=True)
    s.warte(300)
    m = s.js(STEHT)
    assert m["zahl"] == "Verloren" and m["satz"].startswith("Nach 3 s verloren: ") and m["zahlen"] == ["41.0" if form == "griffe" else "1000", "\u00d7", "\u00d7"] and (m["hoch"], m["aus"]) == (1, 2), m
    s.sitzt("verloren")
    s.reflex("weg")
    s.warte(300)
    s.uebt(LANG, nr=3, davor=[fertig, aus], meidet=VOLL, **mehr)
    s.reflex("ecke", ecke="lu")
    s.versuch(3, 3.4, None if form == "griffe" else 12, "steht", griffe=[0, 1] if form == "griffe" else [], kurve=[], verloren=True)
    s.warte(300)
    zeile = s.js(STEHT)["zeile"]
    assert zeile.startswith("Versuch 3: Verloren") and ("bisher 41 s" if form == "griffe" else "bisher 1000") in zeile
    s.sitzt("Zeile")


GRENZE = {"de": "Ich habe nach 80 Aktionen aufgehört, weil ein Auftrag höchstens so viele haben darf. Sagen Sie mir, wie es weitergehen soll.",
          "en": "I stopped after 80 actions, because a task may have at most that many. Tell me how to go on."}
SCHRITTE = {"de": ["Das Spiel neu starten und die Grösse prüfen", "Einen Reflex schreiben, der sichere Felder erkennt und sie der Reihe nach öffnet", "Üben, bis eine Partie unter 40 Sekunden bleibt", "Zeigen"],
            "en": ["Restart the game and check its size", "Write a reflex that spots safe cells and opens them one after the other", "Practice until a game takes less than 40 seconds", "Show it"]}


def alle(s):
    """Alles andere, was einer Karte gleicht und zugleich dastehen kann."""
    T = texts.T
    s.send(art="zettel", an=True, zettel=[{"name": "auftrag", "titel": LANG[s.sprache][0], "art": "haken", "eintraege": [{"text": t, "ok": i < 2, "dran": i == 2} for i, t in enumerate(SCHRITTE[s.sprache])]}])
    s.send(art="stand", text=SCHRITTE[s.sprache][1])
    s.send(art="arbeit", an=True, links=100, oben=120, rechts=900, unten=700, text=T("buehne.arbeitet_hier"))
    s.send(art="sage", text=GRENZE[s.sprache])


@pytest.mark.parametrize("namen, bild, schrift", [("abc", (1366, 768), 1.3), ("abc", (1366, 768), 1), ("abc", (3440, 1440), 1.15), ("b", (1366, 768), 1)])
def test_eine_lange_liste_endet_mit_einem_ganzen_eintrag_und_sagt_wie_viele_noch_kommen(auf, namen, bild, schrift):
    s = auf(bild=bild, schrift=schrift)
    s.send(art="zettel", an=True, zettel=[{"name": n, "titel": LANG["de"][0], "art": "haken", "eintraege": [{"text": f"{i} {SCHRITTE['de'][i % 4]}", "ok": i < 2, "dran": n == "b" and i == 5} for i in range(20)]} for n in namen])
    s.warte(2500)
    s.sitzt(f"Listen: {len(namen)}")
    assert s.js("(() => { const z = document.getElementById('zettel'); return z.lastElementChild.getBoundingClientRect().bottom - z.getBoundingClientRect().bottom; })()") < 2.5  # gemessen wurde, während die Karte noch hereinglitt: Da fehlten sechs Pixel, und der letzte Eintrag klebte am Rand
    zu, da, offen, mehr = s.js("(() => { const z = document.getElementById('zettel'), l = [...z.querySelectorAll('li:not(.ok)')]; return [z.classList.contains('zu'), l.filter(e => e.offsetHeight).length, l.length, z.dataset.mehr]; })()")
    assert s.js("!!document.querySelector('#zettel .dran').offsetHeight") and (not zu or mehr == f"… +{offen - da}") and (bild[0] == 3440 or zu and da > 5)


def test_geht_eine_liste_ist_die_andere_wieder_ganz_da(auf):
    s = auf(bild=(1366, 768), schrift=1.3)
    a, b = ({"name": n, "titel": LANG["de"][0], "art": "haken", "eintraege": [{"text": f"{i} {SCHRITTE['de'][i % 4]}", "ok": False, "dran": False} for i in range(18)]} for n in "ab")
    for listen in ([a, b], [a]):
        s.send(art="zettel", an=True, zettel=listen)
        s.warte(2500)
        s.sitzt(f"Listen: {len(listen)}")
        assert bool(s.js("document.querySelectorAll('#zettel .spaeter').length")) == (len(listen) == 2)  # sie zählte noch mit, während sie hinausglitt


def frage(s, inhalt=""):
    from morph.common import texts as t
    taste = t.key_name("rshift")
    k = s.karten._give_number({"art": "karte", "rest": t.T("karte.rest"), "aktion": t.T("karte.frage.abschicken_an", name="Hausverwaltung Sonnenhalde, Frau Oberholzer"), "ziel": t.T("karte.unklar"), "inhalt": inhalt or GRENZE[s.sprache], "hinweis": t.T("karte.hinweis_stimme", taste=taste), "fest": False, "tasten": [taste, "Escape"]})
    s._sende(k)


@pytest.mark.parametrize("lage", LAGEN, ids=lambda k: f"{k['bild'][0]}-{k['dpr']}-{k['schrift']}-{k['sprache']}")
def test_satz_zettel_frage_und_schilder_stehen_ganz_da(auf, lage):
    s = auf(**lage)
    alle(s)
    s.warte(1800)
    s.sitzt("Satz und Merkzettel")
    frage(s)
    s.warte(900)
    s.sitzt("Karte")
    s.send(art="karte_weg")
    s.send(art="chips", chips=[{"name": f"Helfer {i}", "zustand": "arbeitet", "text": SCHRITTE[s.sprache][1][:70]} for i in range(3)])
    s.send(art="stoppuhr", an=True, zustand="halt", wert=12.34, liste=[{"text": SCHRITTE[s.sprache][1], "s": 1234.5}])
    s.send(art="prompt", text=GRENZE[s.sprache])
    s.schaut(satz=LANG[s.sprache][0], was=GRENZE[s.sprache], kasten=[200, 300, 1200, 900])
    s.warte(900)
    s.sitzt("Helfer, Stoppuhr, Untertitel, Zuschauen")


@pytest.mark.parametrize("lage", LAGEN[1:3], ids=lambda k: f"{k['bild'][0]}-{k['dpr']}-{k['schrift']}-{k['sprache']}")
def test_auch_die_sammelkarte_steht_ganz_da(auf, lage):
    s = auf(**lage)
    n = Collection("nachrichten", (Item("Hausverwaltung Sonnenhalde, Frau Oberholzer", text=GRENZE[s.sprache] * 2), Item("Mia", text="Ok")))
    d = Collection("papierkorb", tuple(Item(f"{LANG[s.sprache][0]} {i}, Fassung vom Montag.pdf", LANG[s.sprache][1], 2_000_000) for i in range(3)))
    for x in (n, d):
        s.karte(texts.card_sentence(x.action()), "Downloads", x.content(), sammlung={**x.data(), "sagen": {"muster": texts.T("sammel.sagen", a="{a}", b="{b}", c="{c}"), "bsp": x.example()}}, hinweis=texts.T("karte.hinweis_stimme", taste=texts.key_name("rshift")))
        s.warte(1200)
        assert s.kasten(".sk-karte.sk-da")
        s.sitzt(x.action())
        s.send(art="karte_weg")
        s.warte(600)


def ohne_schrift(monkeypatch):
    """Die eingebettete Schrift kommt erst, wenn der Test sie holt: So lange steht alles in der Ersatzschrift da, die anders breit ist, wie auf einem fremden Windows."""
    echt = bb.stage.page
    monkeypatch.setattr(bb.stage, "page", lambda *a: re.sub(r'(@font-face\{font-family:)"Morph Sans"', r'\1"Morph Spaet"', echt(*a), count=1))


SCHRIFT_DA = """async () => { const r = [...document.styleSheets].flatMap(s => [...s.cssRules]).find(r => r instanceof CSSFontFaceRule && /Morph Spaet/.test(r.style.getPropertyValue('font-family'))), f = new FontFace('Morph Sans', r.style.getPropertyValue('src'), { weight: '400 600' }); document.fonts.add(f); await f.load(); await document.fonts.ready; }"""


@pytest.mark.parametrize("was", ["Schrift kommt später", "grössere Schrift", "anderer Bildschirm"])
def test_aendert_sich_die_schrift_waehrend_alles_steht_sitzt_es_wieder(auf, monkeypatch, was):
    if was == "Schrift kommt später":
        ohne_schrift(monkeypatch)
    s = auf(ohne_grafik=True)
    alle(s)
    s.uebt(LANG, nr=3, davor=davor(378, 1000))
    s.stand(12.0, 369, 40)
    s.warte(200)  # der Satz wächst noch mit seinen Wörtern
    vorher = s.js("document.getElementById('rx-uebt').offsetWidth")
    if was == "Schrift kommt später":
        s.js(SCHRIFT_DA)
    elif was == "grössere Schrift":
        s.send(art="bedienung", figur=1, schrift=1.3)
        assert s.js("document.getElementById('rx-uebt').offsetWidth") > vorher
    else:  # dieselbe Bühne liegt jetzt auf dem Bildschirm daneben, und der ist kleiner
        s.pg.set_viewport_size({"width": 1680, "height": 1050})
        s.send(art="schirm", links=3440, oben=0, breite=1680, hoehe=1050)
    for ms in (0, 300, 2500):
        s.warte(ms)
        s.sitzt(f"{was}, nach {ms} ms")
    frage(s)
    s.warte(900)
    s.sitzt("Karte")
    s.send(art="bedienung", figur=1, schrift=1.2)
    s.warte(400)
    s.sitzt("Karte mit anderer Schrift")
