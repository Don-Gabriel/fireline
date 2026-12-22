"""Ember spotting and the ground-unit safety retreat."""
import numpy as np
import pytest

from fireline.config import Spotting
from fireline.env import CREW, FirelineEnv, Scenario
from fireline.landscape import Weather, flat_landscape
from fireline.policies import NoIntervention
from fireline.sim import FireSim


def walled_fire(spotting):
    land = flat_landscape(density=0.8, moisture=0.05)
    sim = FireSim(land, Weather.constant(200, 12.0, 270.0), [(32, 10)], spotting=spotting, seed=1)
    for r in range(64):
        sim.treat((r, 30))                       # a control line one cell (100 m) thick
    for _ in range(60):
        sim.step()
    return sim


def test_thin_line_holds_without_spotting_and_is_jumped_with_it():
    calm = walled_fire(None)
    assert calm.burned[:, :30].sum() > 10
    assert not calm.burned[:, 31:].any()
    embers = walled_fire(Spotting())
    assert embers.spots > 0
    assert embers.burned[:, 31:].any()


def test_weak_fire_throws_no_embers():
    land = flat_landscape(density=0.4, moisture=0.15)
    sim = FireSim(land, Weather.constant(200, 2.0, 270.0), [(32, 10)], spotting=Spotting(), seed=1)
    for _ in range(80):
        sim.step()
    assert sim.spots == 0


def test_spotting_is_repeatable():
    a, b = walled_fire(Spotting()), walled_fire(Spotting())
    assert np.array_equal(a.ign, b.ign)


def test_no_fire_starts_on_the_station():
    from fireline.scenarios import CONDITIONS, make_scenario
    for condition in CONDITIONS:
        for seed in range(25):
            sc = make_scenario(seed, condition)
            base = sc.units[0][1]
            starts = list(sc.ignitions) + [e[2] for e in sc.events if e[1] == "ignite"]
            assert all(max(abs(r - base[0]), abs(c - base[1])) >= 6 for r, c in starts)


def test_ground_unit_steps_out_of_the_fire_path():
    land = flat_landscape()
    sc = Scenario("retreat", land, Weather.constant(60, 6.0, 270.0), [(32, 20)], [(CREW, (32, 24))], steps=40)
    env = FirelineEnv(sc)
    m = env.run(NoIntervention())
    assert env.sim.burned[32, 24]                # the fire did pass through where the crew stood
    assert m["retreats"] > 0
    assert m["burnovers"] == 0


@pytest.mark.parametrize("site,seed,condition,step,uid,via", [
    ("ooty", 12, "worst_days", 8, 1, (8, 52)),
    ("mukurthi", 6, "crew_lost", 20, 2, (16, 26)),
])
def test_real_crew_can_escape_within_one_budget(site, seed, condition, step, uid, via):
    from fireline import district
    from fireline.mincut import MinCutContainment
    from fireline.scenarios import make_real_scenario

    if not district.have():
        pytest.skip("the region store is not present")

    class CheckLegs(FirelineEnv):
        def _retreat_from_fire(self):
            if self.sim.step_index != step:
                return super()._retreat_from_fire()
            crew = next(u for u in self.units if u.uid == uid)
            assert crew.pos == via
            if site == "mukurthi":
                assert self.sim.active.any() and not self.sim.flaming.any()
            outward = self.dist[uid][via]
            before = crew.travelled
            # Independently measure the minimum cost of the second leg from its actual origin.
            self.refresh()
            super()._retreat_from_fire()
            assert crew.pos != via
            assert outward + self.dist[uid][crew.pos] <= budget + 1e-9
            assert crew.travelled - before >= np.hypot(*(np.subtract(crew.pos, via))) - 1e-9

    env = CheckLegs(make_real_scenario(site, seed, condition))
    policy = MinCutContainment()
    policy.reset(env)
    for _ in range(step + 1):
        unit = next(u for u in env.units if u.uid == uid)
        budget = unit.spec.speed + unit.credit
        env.step(policy.act(env))
    assert unit.burnovers == 0
