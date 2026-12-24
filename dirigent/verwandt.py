"""Verwandte Wörter für gemerkte Modelle: Er sagt "Triebwerk", gemerkt ist «Turbofan, ganz» (Protokoll 23.12., 11:32). Dann findet Morph es selbst, statt Claude zu fragen.

Eine Zeile je Sache: vor dem Doppelpunkt der allgemeine Name mit allen anderen Wörtern dafür, dahinter ihre Arten, jede mit ihren Namen. Der allgemeine Name passt zu jeder Art, zwei Arten passen nie
zueinander. Gibt es mehrere verschiedene Arten, oder sagt er noch etwas dazu, das nirgends steht ("Triebwerk einer Rakete"), findet er nichts: Dann entscheidet Claude wie bisher.
Was zweierlei heissen kann (Zelle, Schloss, Birne), steht nicht hier.
"""
from __future__ import annotations

import re

_LISTE = """
triebwerk, strahltriebwerk, düsentriebwerk, jettriebwerk, flugzeugtriebwerk, flugtriebwerk, flugzeugmotor, jet engine, aircraft engine, aero engine: turbofan, turbofantriebwerk, mantelstromtriebwerk, zweistromtriebwerk, turbofan engine; turbojet, turbostrahltriebwerk, turbojet engine; turboprop, propellerturbine, turboprop engine
raketentriebwerk, raketenmotor, rocket engine
verbrennungsmotor, automotor, combustion engine, car engine: ottomotor, benzinmotor, benziner, viertaktmotor, viertakter, four stroke engine, petrol engine, gasoline engine; dieselmotor, diesel, diesel engine; zweitaktmotor, zweitakter, two stroke engine; wankelmotor, kreiskolbenmotor, rotary engine
elektromotor, e motor, electric motor: gleichstrommotor, dc motor; drehstrommotor, asynchronmotor, induction motor; synchronmotor, synchronous motor; schrittmotor, stepper motor
dampfmaschine, steam engine
stirlingmotor, heissluftmotor, stirling engine
getriebe, gearbox, transmission: planetengetriebe, umlaufgetriebe, planetary gear; differential, differentialgetriebe, ausgleichsgetriebe; schneckengetriebe, worm gear; schaltgetriebe, manual gearbox
wärmepumpe, heat pump
windrad, windkraftanlage, windturbine, windenergieanlage, wind turbine
wasserkraftwerk, wasserkraftanlage, staudamm, stausee, hydroelectric plant, dam
kernkraftwerk, atomkraftwerk, akw, kernreaktor, atomreaktor, nuclear reactor, nuclear power plant
solarzelle, solarmodul, solarpanel, photovoltaik, photovoltaikzelle, solar cell, solar panel
akku, akkumulator, batterie, lithium ionen akku, lithium ionen batterie, battery, lithium ion battery
kläranlage, abwasserreinigung, abwasserreinigungsanlage, ara, sewage plant, wastewater treatment plant
kühlschrank, fridge, refrigerator
klimaanlage, klimagerät, air conditioner
kaffeemaschine, espressomaschine, siebträger, coffee machine, espresso machine
waschmaschine, washing machine
staubsauger, vacuum cleaner
lautsprecher, box, loudspeaker, speaker
kopfhörer, headphones
mikrofon, mikrophon, microphone
fernrohr, teleskop, telescope
mikroskop, microscope
fotoapparat, kamera, spiegelreflexkamera, camera
computer, pc, rechner, desktop pc
grafikkarte, gpu, graphics card
prozessor, cpu, processor
festplatte, hdd, hard drive, hard disk
handy, smartphone, mobiltelefon, natel, phone, mobile phone
drucker, printer
fahrrad, velo, rad, bike, bicycle
auto, personenwagen, pkw, car
lastwagen, lkw, camion, laster, truck
motorrad, töff, motorcycle, motorbike
flugzeug, flieger, airplane, aeroplane, plane, aircraft
helikopter, hubschrauber, helicopter
schiff, ship: segelschiff, segelboot, sailing ship, sailboat; containerschiff, frachter, container ship; uboot, u boot, unterseeboot, submarine
zug, eisenbahn, bahn, train
rakete, rocket: saturn v, saturn 5; starship; ariane
satellit, satellite
raumstation, iss, space station
bagger, excavator, digger
kran, baukran, crane
aufzug, lift, fahrstuhl, elevator
rolltreppe, escalator
brücke, bridge: hängebrücke, suspension bridge; bogenbrücke, arch bridge; fachwerkbrücke, truss bridge; schrägseilbrücke, cable stayed bridge
haus, einfamilienhaus, wohnhaus, house
uhr, uhrwerk, armbanduhr, clock, watch, clockwork: pendeluhr, standuhr, pendulum clock; sanduhr, hourglass; sonnenuhr, sundial
herz, menschliches herz, heart, human heart
gehirn, hirn, menschliches gehirn, brain, human brain
auge, augapfel, eye, eyeball
ohr, innenohr, ear
lunge, lungenflügel, lungs, lung
niere, kidney
leber, liver
magen, stomach
skelett, knochengerüst, skeleton
wirbelsäule, rückgrat, spine
zahn, backenzahn, tooth
haut, skin
kniegelenk, knie, knee, knee joint
nervenzelle, neuron, nerve cell
tierzelle, tierische zelle, animal cell
pflanzenzelle, pflanzliche zelle, plant cell
bakterium, bakterie, bacterium
virus, coronavirus
dna, dns, doppelhelix, erbgut, double helix
wassermolekül, wasser, h2o, water molecule
methan, methanmolekül, ch4, methane
kochsalz, natriumchlorid, nacl, salzkristall, sodium chloride
atom, atommodell, bohrsches atommodell, bohr model
sonnensystem, planetensystem, solar system
erde, erdkugel, globus, earth, globe
mond, moon
saturn, planet saturn
vulkan, volcano
hurrikan, taifun, wirbelsturm, hurricane, typhoon
tornado, windhose, twister
blume, blüte, flower
baum, tree
pyramide, pyramid
turm von hanoi, tower of hanoi, türme von hanoi
"""


def _gruppen() -> list[tuple[frozenset, ...]]:
    aus = []
    for zeile in _LISTE.strip().splitlines():
        ober, _, arten = zeile.partition(":")
        aus.append(tuple(frozenset(w.strip() for w in teil.split(",") if w.strip()) for teil in (ober, *arten.split(";")) if teil.strip()))
    return aus


GRUPPEN = _gruppen()  # je Sache: (allgemeine Wörter, Art 1, Art 2, ...)
_WO = {w: (g, a) for g, gruppe in enumerate(GRUPPEN) for a, worte in enumerate(gruppe) for w in worte}
_LAENGSTES = max(len(w.split()) for w in _WO)
_ENDUNG = re.compile(r"(?:es|en|er|e|s|n)$")


def _wo(wort: str) -> tuple[int, int] | None:
    """Welche Sache und welche ihrer Arten (0: der allgemeine Name); auch in der Mehrzahl ("Triebwerke")."""
    return _WO.get(wort) or (_WO.get(kurz) if len(kurz := _ENDUNG.sub("", wort)) > 3 else None)


def sachen(text: str, nur_vorn: bool = False) -> list[tuple[int, int, str]]:
    """[(Sache, Art, was sonst noch dasteht)] für jede Sache, von der der Text spricht. nur_vorn: nur, womit er beginnt. text: klein, ohne Satzzeichen (modelle.kern)."""
    worte, aus, i = text.replace("ß", "ss").split(), [], 0
    while i < len(worte):
        n = next((n for n in range(min(_LAENGSTES, len(worte) - i), 0, -1) if _wo(" ".join(worte[i:i + n])) is not None), 0)
        if n:
            aus.append((*_wo(" ".join(worte[i:i + n])), " ".join(worte[:i] + worte[i + n:])))
        if nur_vorn:
            break
        i += max(n, 1)
    return aus


def passt(a: tuple, b: tuple) -> bool:
    """Dieselbe Sache, und nicht zwei verschiedene Arten davon?"""
    return a[0] == b[0] and (a[1] == b[1] or 0 in (a[1], b[1]))


def finde(gesucht: str, namen: dict[str, str]) -> str | None:
    """Das Modell, das er mit einem verwandten Wort meint. namen: Titel -> kern(Titel), das zuletzt gebrauchte zuerst."""
    gemeint = sachen(gesucht)
    if len(gemeint) != 1:  # nichts Bekanntes, oder zweierlei ("Triebwerk im Flugzeug")
        return None
    sache, treffer = gemeint[0], []

    def alles_drin(rest: str) -> bool:  # was er sonst noch sagt, muss auch dastehen ("das zerlegte Triebwerk")
        return all(any(w == x or min(len(w), len(x)) > 4 and (w.startswith(x) or x.startswith(w)) for x in rest.split()) for w in sache[2].split())
    for titel, kern in namen.items():
        if (da := sachen(kern, True)) and passt(sache, da[0]) and alles_drin(da[0][2]):
            treffer.append((titel, da[0]))
    if genau := [t for t in treffer if t[1][1] == sache[1]]:  # "Triebwerk" ist zuerst das «Triebwerk», dann der «Turbofan»
        treffer = genau
    if len({t[1][1] for t in treffer}) != 1:
        return None
    return min(treffer, key=lambda t: len(t[1][2]))[0]
