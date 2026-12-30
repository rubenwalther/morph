"""What should go back and forth and hangs on something does it the way it would in reality: found
when a pendulum on a bar slid sideways instead of swinging.
"""

import math

import pytest
from test_laufen import auf_der_buehne, modell, plan
from test_modell import mit_node

BAR = {"art": "quader", "punkte": [[-20, 38, -3], [20, 41, 3]], "text": "Querbalken"}


def thread(top=(0, 38, 0), end=(0, 5, 0), **more):
    return {"art": "linie", "punkte": [list(top), list(end)], "dicke": 2, "text": "Faden", **more}


def ball(at=(0, 2, 0), **more):
    return {"art": "kugel", "punkte": [list(at)], "r": 4, "text": "Kugel", **more}


def box(low, high, text, **more):
    return {"art": "quader", "punkte": [low, high], "text": text, **more}


SWINGS = {"lauf": "pendelt"}


@pytest.mark.parametrize(
    "parts",
    [
        [BAR, thread(**SWINGS), ball(**SWINGS)],
        [BAR, thread(), ball(**SWINGS)],
        [BAR, thread(**SWINGS), ball()],
        [thread(**SWINGS), ball(**SWINGS)],
    ],
    ids=["both", "only the ball", "only the thread", "no bar"],
)
def test_thread_and_ball_swing_together_about_the_upper_end(parts):
    p = plan(*parts)
    assert p["Faden"] == p["Kugel"] and p.get("Querbalken") is None
    assert p["Faden"]["um"] == [[0, 38, 0], [0, 0, 1]] and 0.1 < p["Faden"]["schwingt"] < 0.6


@mit_node
@pytest.mark.parametrize("side", [1, -1])
def test_drawn_aside_it_begins_there_and_swings_just_as_far_to_the_other_side(side):
    start = [20.4 * side, 4, 0]  # on the line of the thread
    f = modell(BAR, thread(end=(18 * side, 8, 0), **SWINGS), ball(at=start, **SWINGS))
    places = auf_der_buehne(
        f,
        f"""Array.from({{ length: 40 }}, (_, n) => {{ const ball = o.allParts[2];
          o.setPhase({{ [ball.motion.zug]: n / 40 * Math.PI }});
          return applyPose(o.poseOf(ball), {start}); }})""",
    )
    assert places[0] == pytest.approx(start, abs=0.01)
    across = [place[0] for place in places]
    assert [min(across), max(across)] == pytest.approx([-20.4, 20.4], abs=0.05)
    length = math.dist((0, 38), start[:2])
    assert all(math.dist((0, 38), place[:2]) == pytest.approx(length, abs=0.01) for place in places)
    assert min(place[1] for place in places) == pytest.approx(38 - length, abs=0.3)  # the lowest


def test_on_two_threads_it_swings_about_the_line_between_them():
    p = plan(
        BAR,
        thread(top=(0, 38, -10)),
        {**thread(top=(0, 38, 10)), "text": "Faden 2"},
        ball(**SWINGS),
    )
    assert p["Faden"] == p["Faden 2"] == p["Kugel"] and p["Kugel"]["um"][1] == [0, 0, 1]
    assert "mitte" not in p["Kugel"]


def test_several_beside_each_other_each_swing_on_their_own():
    parts = [BAR]
    for n, x in enumerate((-8, 0, 8)):
        parts += [
            {**thread(top=(x, 38, 0), end=(x, 8, 0)), "text": f"Faden {n}"},
            {**ball(at=(x, 4, 0), **SWINGS), "text": f"Kugel {n}"},
        ]
    p = plan(*parts)
    assert [p[f"Kugel {n}"]["um"][0][0] for n in range(3)] == [-8, 0, 8]
    assert len({p[f"Kugel {n}"]["zug"] for n in range(3)}) == 3


def test_a_weight_on_a_spring_goes_the_way_of_the_spring_whatever_its_shape():
    spring = {"art": "feder", "punkte": [[0, 38, 0], [0, 15, 0]], "r": 3, "text": "Feder"}
    p = plan(BAR, spring, box([-9, 5, -4], [9, 15, 4], "Masse", **SWINGS))
    assert p["Masse"]["hin"][0] == p["Masse"]["hin"][2] == 0 and p["Masse"]["hin"][1] > 1
    lying = {**spring, "punkte": [[-36, 10, 0], [0, 10, 0]]}
    wall = box([-40, 0, -5], [-36, 20, 5], "Wand")
    p = plan(wall, lying, box([0, 5, -9], [8, 15, 9], "Masse", **SWINGS))
    assert abs(p["Masse"]["hin"][0]) > 1 and p["Masse"]["hin"][1:] == [0, 0]


def test_a_lift_goes_up_and_down_with_its_rope_and_does_not_swing():
    pulley = {"art": "zylinder", "punkte": [[0, 40, -2], [0, 40, 2]], "r": 5, "text": "Seilrolle"}
    p = plan(pulley, {**thread(), "text": "Seil"}, box([-6, -5, -5], [6, 5, 5], "Kabine", **SWINGS))
    assert p["Kabine"] == p["Seil"] and p["Kabine"]["hin"][1] and not p["Kabine"]["hin"][0]


def test_in_a_guide_it_slides_and_stem_and_plate_go_equally_far():
    head = box([-10, 10, -10], [10, 30, 10], "Zylinderkopf")
    stem = {"art": "zylinder", "punkte": [[0, 5, 0], [0, 38, 0]], "r": 1, "text": "Schaft"}
    plate = {"art": "zylinder", "punkte": [[0, 3, 0], [0, 5, 0]], "r": 5, "text": "Teller"}
    p = plan(head, {**stem, **SWINGS}, {**plate, **SWINGS})
    assert p["Schaft"] == p["Teller"] and p["Teller"]["hin"][1] > 0


def test_what_stands_on_the_ground_takes_the_ground_nowhere():
    ground = box([-20, -2, -20], [20, 0, 20], "Boden")
    needle = {"art": "zylinder", "punkte": [[0, 0, 0], [0, 40, 0]], "r": 1, "text": "Nadel"}
    p = plan(ground, {**needle, **SWINGS})
    assert p["Boden"] is None and "hin" in p["Nadel"]
