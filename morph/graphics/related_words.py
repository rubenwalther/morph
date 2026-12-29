"""Related words for saved models: the user says "Triebwerk", saved is «Turbofan, ganz». Then Morph
finds it itself instead of asking Claude.

One line per thing: in front of the colon the general name with all other words for it, after it its
kinds, each with their names. The general name fits every kind, two kinds never fit each other. If
there are several different kinds, or the user says something more that is nowhere to be found
("Triebwerk einer Rakete"), it finds nothing: then Claude decides as before. What can mean two
things (Zelle, Schloss, Birne) is not in here.
"""

from __future__ import annotations

import re

_LIST = """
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
"""  # noqa: E501


def _read_groups() -> list[tuple[frozenset, ...]]:
    found = []
    for line in _LIST.strip().splitlines():
        general, _, kinds = line.partition(":")
        found.append(
            tuple(
                frozenset(word.strip() for word in part.split(",") if word.strip())
                for part in (general, *kinds.split(";"))
                if part.strip()
            )
        )
    return found


GROUPS = _read_groups()  # for each thing: (general words, kind 1, kind 2, ...)
_WHERE = {
    w: (g, a) for g, group in enumerate(GROUPS) for a, words in enumerate(group) for w in words
}
_LONGEST = max(len(w.split()) for w in _WHERE)
_ENDING = re.compile(r"(?:es|en|er|e|s|n)$")


def _look_up(word: str) -> tuple[int, int] | None:
    """Which thing and which of its kinds (0: the general name); also in the plural."""
    return _WHERE.get(word) or (
        _WHERE.get(short) if len(short := _ENDING.sub("", word)) > 3 else None
    )


def things_in(text: str, only_first: bool = False) -> list[tuple[int, int, str]]:
    """[(thing, kind, what else is there)] for every thing the text speaks of.

    only_first: only the one it begins with. text: lower case, without punctuation
    (saved_models.core_of).
    """
    words, found, i = text.replace("ß", "ss").split(), [], 0
    while i < len(words):
        length = 1
        for more in range(min(_LONGEST, len(words) - i), 0, -1):
            if (known := _look_up(" ".join(words[i : i + more]))) is not None:
                found.append((*known, " ".join(words[:i] + words[i + more :])))
                length = more
                break
        if only_first:
            break
        i += length
    return found


def fits(one: tuple, other: tuple) -> bool:
    """The same thing, and not two different kinds of it?"""
    return one[0] == other[0] and (one[1] == other[1] or 0 in (one[1], other[1]))


def find(wanted: str, names: dict[str, str]) -> str | None:
    """The model the user means with a related word.

    names: title -> core_of(title), the one used last comes first.
    """
    meant = things_in(wanted)
    if len(meant) != 1:  # nothing known, or two things ("Triebwerk im Flugzeug")
        return None
    thing, matches = meant[0], []

    # whatever else the user says has to be there too ("das zerlegte Triebwerk")
    def says_no_more(rest: str) -> bool:
        return all(
            any(
                word == other
                or min(len(word), len(other)) > 4
                and (word.startswith(other) or other.startswith(word))
                for other in rest.split()
            )
            for word in thing[2].split()
        )

    for title, core in names.items():
        if (here := things_in(core, True)) and fits(thing, here[0]) and says_no_more(here[0][2]):
            matches.append((title, here[0]))
    # "Triebwerk" is first the «Triebwerk», then the «Turbofan»
    if exact := [match for match in matches if match[1][1] == thing[1]]:
        matches = exact
    if len({match[1][1] for match in matches}) != 1:
        return None
    return min(matches, key=lambda match: len(match[1][2]))[0]
