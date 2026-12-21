"""Stress-test an order fixed at dispatch, independent of the normal re-planning run."""
from dataclasses import replace

import numpy as np
import pytest

from fireline.config import GridSpec
from fireline.env import CREW, FirelineEnv, Scenario
from fireline.landscape import Weather, flat_landscape
from fireline.mincut import MinCutContainment


def dispatch(*, density=1.0, crews=4, steps=32):
    land = flat_landscape(density=density, moisture=0, grid=GridSpec(15, 15))
    sc = Scenario("flat", land, Weather.constant(steps, 0, 0), [(7, 7)], [(CREW, (6, 6))] * crews, steps)
    env = FirelineEnv(sc)
    plan = MinCutContainment()
    plan.reset(env)
    plan.act(env)
    return env, plan


def test_order_shows_a_verified_alternative_when_attack_will_be_too_hot():
    pytest.importorskip("fastapi")
    from fireline.server import first_order
    env, plan = dispatch()
    order = first_order(env, plan)
    assert order["line_cells"] == 0 and order["attack_cells"] == 1
    assert "spread_check" in order
    check = order["spread_check"]
    # At 1.6 m/min our crews cannot attack (1.5 limit). At 2x there is time for a full ring.
    assert check["held_through"] == 1.4
    alternative = check["alternative"]
    assert alternative["line_cells"] == 8 and alternative["attack_cells"] == 0
    cells = {(r, c) for u in alternative["units"] for r, c, kind in u["jobs"] if kind == "line"}
    assert cells == {(r, c) for r in range(6, 9) for c in range(6, 9)} - {(7, 7)}


def test_the_same_units_close_the_stronger_line_at_double_without_replanning():
    from fireline.robust import stronger_plan
    env, plan = dispatch()
    queues = {uid: jobs.copy() for uid, jobs in plan.queues.items()}
    held, stronger = stronger_plan(env, plan)
    assert not held and stronger is not None
    assert plan.queues == queues and not plan.planned
    assert env.sim.time_min == 0 and not env.sim.treated.any() and not env.track
    assert env.sc.fuel.r_ref == 1 and not any(u.actions for u in env.units)

    for response, contained in [(plan, False), (stronger, True)]:
        fast = FirelineEnv(replace(env.sc, fuel=replace(env.sc.fuel, r_ref=2)))
        response.replan = False
        while fast.sim.step_index < fast.sc.steps and fast.remaining:
            fast.step(response.act(fast))
        assert fast.metrics()["contained"] is contained


def test_rate_check_uses_present_conditions_and_leaves_a_holding_order_alone():
    from fireline.robust import check_order
    env, plan = dispatch(density=0.6)
    env.sc.events = [(0, "lose_unit", 0), (1, "ignite", (2, 2))]
    env.sim.weather = env.sc.weather.with_change(1, speed=30)
    check = check_order(env, plan)
    assert check["held_through"] == 2 and check["alternative"] is None
    assert len(env.units) == 4 and len(env.sc.events) == 2
    assert np.isinf(env.sim.ign[2, 2])


def test_insufficient_time_and_units_do_not_produce_an_unverified_line():
    from fireline.robust import check_order
    env, plan = dispatch(crews=1, steps=1)
    check = check_order(env, plan)
    assert check["held_through"] == 1.4 and check["alternative"] is None
    env.hold(0, 4)
    assert check_order(env, plan)["held_through"] is None


def test_scorecard_uses_a_doubled_fire_for_both_orders_and_respects_surprises():
    from scripts.robust_scorecard import compare
    env, _ = dispatch()
    plain, robust = compare(env.sc)
    assert plain["failed_attacks"] > 0 and robust["failed_attacks"] == 0
    assert robust["changed"] and robust["contained"]
    assert env.sc.fuel.r_ref == 1
    later = replace(env.sc, events=[(20, "ignite", (3, 3))])
    for row in compare(later):
        assert row["steps_run"] > 20 and row["burned_cells"] >= 2
