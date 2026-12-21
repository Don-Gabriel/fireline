"""Coordination measures: idle unit time, doubled orders, and that watching a run does not change it."""
import pytest

from fireline import coordination
from fireline.config import GridSpec
from fireline.env import CREW, FirelineEnv, Order, Scenario
from fireline.landscape import Weather, flat_landscape
from fireline.mincut import MinCutContainment
from fireline.policies import GreedyLine, NearestFlame, NoIntervention
from fireline.scenarios import make_scenario


def flat(n_crews=2, delay=3, steps=30):
    grid = GridSpec(rows=21, cols=21)
    return Scenario(name="flat", land=flat_landscape(grid=grid), weather=Weather.constant(steps, 4.0, 270.0),
                    ignitions=[(10, 10)], units=[(CREW, (10, 2))] * n_crews, steps=steps, dispatch_delay=delay, spotting=None)


class SameCell:
    """Every unit is told to treat one and the same cell, every step."""
    name = "same cell"

    def reset(self, env):
        pass

    def act(self, env):
        return {u.uid: Order((10, 4), True) for u in env.units}


class OwnCell(SameCell):
    """Each unit is told to treat a cell of its own."""
    name = "own cell"

    def act(self, env):
        return {u.uid: Order((8 + 4 * u.uid, 4), True) for u in env.units}


@pytest.mark.parametrize("policy", [NearestFlame, GreedyLine, MinCutContainment])
def test_watching_a_run_does_not_change_it(policy):
    sc = make_scenario(4, "steady")
    plain = FirelineEnv(sc).run(policy())
    seen = coordination.measure(sc, policy())
    for key in ("final_ha", "burned_cells", "actions", "travel_km", "contained", "steps_run", "line_cells", "extinguished_cells"):
        assert seen[key] == plain[key], key


def test_every_unit_step_is_in_exactly_one_class():
    sc = make_scenario(4, "steady")
    for policy in (NearestFlame(), GreedyLine(), MinCutContainment()):
        m = coordination.measure(sc, policy)
        assert sum(m[f"{kind}_min"] for kind in coordination.CLASSES) == m["unit_min"] > 0
        assert m["acting_min"] / 10 <= m["actions"]                  # a step with an action has at least one
        assert m["unit_min"] <= len(sc.units) * (m["end_min"] - sc.dispatch_delay * 10)


def test_a_response_that_does_nothing_is_idle_all_the_time():
    sc = flat(n_crews=2, delay=3, steps=30)
    m = coordination.measure(sc, NoIntervention())
    assert m["idle_min"] == m["unit_min"] == 2 * (m["end_min"] - 30) and m["acting_min"] == m["travelling_min"] == 0
    assert m["doubled_orders"] == 0


def test_two_units_sent_to_one_cell_are_counted_and_two_sent_apart_are_not():
    sc = flat(n_crews=2, delay=3, steps=12)
    same = coordination.measure(sc, SameCell())
    apart = coordination.measure(sc, OwnCell())
    assert same["doubled_orders"] == same["doubled_steps"] == 12 - 3         # one unit too many, every step after the call-out
    assert apart["doubled_orders"] == 0
    assert same["actions"] == 1 and apart["actions"] == 2                    # the second unit's steps bought nothing
    assert same["travelling_min"] > 0 and same["idle_min"] > 0               # it walked there, then stood


def test_orders_before_the_call_out_are_not_counted():
    sc = flat(n_crews=2, delay=6, steps=8)
    m = coordination.measure(sc, SameCell())
    assert m["doubled_orders"] == 2 and m["unit_min"] == 2 * 2 * 10


def test_withdrawal_preserves_effort_and_burnovers_once():
    env = FirelineEnv(flat(delay=0))
    env.step(OwnCell().act(env))
    first, second = env.units
    assert first.actions > 0 and first.travelled > 0
    first.burnovers = 1
    before = env.metrics()
    for uid in (first.uid, first.uid, 12345):
        env.apply("lose_unit", uid)
        assert env.units == [second]
        for field in ("actions", "travel_km", "burnovers"):
            assert env.metrics()[field] == pytest.approx(before[field])
    second.travelled += 2
    second.actions += 1
    env.apply("lose_unit", second.uid)
    assert env.metrics()["actions"] == before["actions"] + 1
    assert env.metrics()["travel_km"] == pytest.approx(before["travel_km"] + .2)
    assert env.metrics()["burnovers"] == 1
    assert not env.units
