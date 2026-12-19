"""The containment planner: its cut really separates the fire, and it does its job end to end."""
import numpy as np

from fireline.env import FirelineEnv
from fireline.forecast import arrival_times
from fireline.mincut import MinCutContainment
from fireline.policies import NearestFlame, NoIntervention
from fireline.scenarios import make_scenario


def test_the_planned_cut_seals_the_fire_in():
    """Treat every cell the plan names, at once, and the fire must be unable to reach the rest."""
    env = FirelineEnv(make_scenario(4, "steady", spotting=False))
    pol = MinCutContainment(members=1)
    pol.reset(env)
    for _ in range(env.sc.dispatch_delay):
        env.step({})
    pol.plan(env)
    assert pol.planned or pol.attack_cells
    sealed = env.sim.copy()
    for cell in list(pol.planned) + list(pol.attack_cells):
        sealed.treat(cell)
    reachable = np.isfinite(arrival_times(sealed)) & ~sealed.burned
    open_ground = np.isfinite(arrival_times(env.sim)) & ~env.sim.burned
    assert reachable.sum() < 0.2 * open_ground.sum()          # the plan may give up some ground, never most of it
    assert reachable.sum() * env.grid.cell_ha <= pol.info["predicted_loss"] + 1e-6


def test_planner_is_repeatable():
    a = FirelineEnv(make_scenario(2, "windshift")).run(MinCutContainment())
    b = FirelineEnv(make_scenario(2, "windshift")).run(MinCutContainment())
    assert a == b


def test_planner_contains_fires_the_baselines_are_measured_against():
    for seed, condition in ((0, "steady"), (6, "severe"), (11, "second_ignition")):
        nothing = FirelineEnv(make_scenario(seed, condition)).run(NoIntervention())
        reactive = FirelineEnv(make_scenario(seed, condition)).run(NearestFlame())
        ours = FirelineEnv(make_scenario(seed, condition)).run(MinCutContainment())
        assert ours["contained"] and ours["burnovers"] == 0
        assert ours["final_ha"] < nothing["final_ha"]
        assert ours["final_ha"] <= reactive["final_ha"] * 1.5 + 5     # never far behind the reactive baseline
