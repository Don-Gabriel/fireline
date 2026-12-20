"""The floor under every plan, and the search for the best plan on small cases."""
import numpy as np
import pytest

from fireline import bound, exact
from fireline.config import GridSpec
from fireline.env import CREW, HELI, FirelineEnv, Order, Scenario
from fireline.landscape import Weather, flat_landscape
from fireline.mincut import MinCutContainment
from fireline.policies import GreedyLine, HeadAttack, NearestFlame, NoIntervention
from fireline.scenarios import make_scenario


def flat(units, delay=3, side=21, wind=5.0):
    grid = GridSpec(rows=side, cols=side)
    return Scenario(name="flat", land=flat_landscape(grid=grid), weather=Weather.constant(60, wind, 270.0),
                    ignitions=[(side // 2, side // 2)], units=units, steps=60, dispatch_delay=delay, spotting=None)


def test_a_unit_acts_in_the_step_it_arrives():
    env = FirelineEnv(flat([(CREW, (10, 0))], delay=3))
    when = bound.first_action_step(env)
    assert when[10, 0] == when[10, 1] == 3                      # its own cell and the next: the first step it may act
    assert when[10, 4] == 3 and when[10, 5] == 4                # three cells of walking, then one more cell of reach
    assert when[10, 10] == 5                                    # nine cells to come within one: three steps of walking
    air = FirelineEnv(flat([(HELI, (10, 0))], delay=3))
    assert bound.first_action_step(air)[10, 16] == 3 and bound.first_action_step(air)[10, 20] == 4


def test_the_floor_is_what_has_burned_when_the_first_unit_can_do_anything():
    sc = flat([(CREW, (10, 0))], delay=3)
    f = bound.floor(sc)
    quiet = FirelineEnv(sc)
    quiet.run(NoIntervention())
    ign = quiet.sim.ign
    # The crew can be beside the fire's near edge in its second or third step; nothing can change before then.
    assert f["first_effect_min"] >= 30.0 and f["floor_cells"] == int((ign < f["first_effect_min"]).sum())
    assert f["floor_cells"] >= int((ign < 30.0).sum()) >= 1
    assert f["floor_ha"] <= f["nobody_acts_ha"]


def test_no_unit_means_everything_that_burns_is_the_floor():
    sc = flat([], delay=3)
    f = bound.floor(sc)
    assert f["floor_ha"] == f["nobody_acts_ha"] and f["first_effect_min"] == float("inf")


@pytest.mark.parametrize("seed", [0, 3, 7])
def test_no_response_ever_burns_less_than_the_floor(seed):
    for condition in ("steady", "severe"):
        sc = make_scenario(seed, condition)
        cells = bound.floor(sc)["floor_cells"]
        for policy in (NearestFlame(), HeadAttack(), GreedyLine(), MinCutContainment(), MinCutContainment(lam=0.1)):
            env = FirelineEnv(sc)
            env.run(policy)
            assert int(env.sim.burned.sum()) >= cells, (seed, condition, policy.name)


def test_a_copy_of_a_run_goes_its_own_way():
    env = FirelineEnv(exact.small_case(1))
    for _ in range(4):
        env.step({})
    twin = exact.clone(env)
    twin.step({0: Order(env.sc.ignitions[0], True)})
    assert twin.sim.step_index == env.sim.step_index + 1 and twin.units[0].pos != env.units[0].pos
    assert env.sim.burned.sum() <= twin.sim.burned.sum() and env.units[0].actions == 0
    again = exact.clone(env)
    again.step({})
    env.step({})
    assert np.array_equal(again.sim.ign, env.sim.ign)


def test_a_small_case_is_the_same_every_time():
    a, b = exact.small_case(5), exact.small_case(5)
    assert a.ignitions == b.ignitions and a.units == b.units and np.array_equal(a.land.density, b.land.density)
    assert a.land.burnable.sum() <= 48 and a.spotting is None


@pytest.mark.parametrize("k", [0, 1, 2])
def test_the_best_plan_is_between_the_floor_and_every_response(k):
    row = exact.solve_case(k)
    assert row["proven"]
    assert row["floor"] <= row["best"] <= min(row[name] for name, _ in exact.RESPONSES)


def test_the_search_finds_the_plan_itself_and_nothing_better_than_it():
    sc = exact.small_case(2)
    found = exact.best_plan(sc)
    assert found["proven"] and found["plan"] is not None and found["cells"] >= bound.floor(sc)["floor_cells"]
    # Carry the plan out again, choice by choice, and the same number of cells burns.
    env, todo = FirelineEnv(sc), list(found["plan"])
    targets = {u.uid: None for u in env.units}
    while True:
        exact.run_out(env, targets)
        if exact.over(env):
            break
        uid = next(u.uid for u in env.units if targets[u.uid] is None)
        mine = [p for p in todo if p[1] == uid and p[0] == env.sim.step_index]
        targets[uid] = mine[0][2] if mine else exact.STOP
        if mine:
            todo.remove(mine[0])
    assert int(env.sim.burned.sum()) == found["cells"] and not todo
    assert exact.best_plan(sc, start_best=found["cells"])["plan"] is None        # nothing burns fewer


def test_a_search_cut_short_says_so():
    out = exact.best_plan(exact.small_case(2), node_limit=0)                     # not allowed to weigh a single choice
    assert out["proven"] is False and out["nodes"] == 0
