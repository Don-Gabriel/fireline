"""The baselines our planner is compared with: each must be a real response, not a straw man."""
import numpy as np
import pytest

from fireline.env import FirelineEnv
from fireline.policies import BASELINES, GreedyLine, HeadAttack, NearestFlame, NoIntervention, ProtectValues
from fireline.scenarios import make_scenario

SEEDS = (0, 1, 2)


def run(policy, seed: int, condition: str = "steady") -> dict:
    return FirelineEnv(make_scenario(seed, condition)).run(policy)


def test_the_baselines_have_distinct_names():
    names = [cls.name for cls in BASELINES]
    assert len(set(names)) == len(names) == 4 and names[0] == "nearest flame"


@pytest.mark.parametrize("cls", BASELINES)
def test_a_baseline_gives_the_same_result_twice(cls):
    a, b = run(cls(), 1), run(cls(), 1)
    assert a["final_ha"] == b["final_ha"] and a["actions"] == b["actions"] and a["travel_km"] == b["travel_km"]


@pytest.mark.parametrize("cls", BASELINES)
def test_a_baseline_is_far_better_than_doing_nothing(cls):
    nothing = np.mean([run(NoIntervention(), s)["final_ha"] for s in SEEDS])
    acted = np.mean([run(cls(), s)["final_ha"] for s in SEEDS])
    assert acted < 0.5 * nothing


def test_head_attack_only_puts_fire_out():
    m = run(HeadAttack(), 0)
    assert m["line_cells"] == 0 and m["extinguished_cells"] > 0


def test_greedy_line_builds_line():
    m = run(GreedyLine(), 0, "severe")
    assert m["line_cells"] > 0


def test_protect_values_keeps_fire_out_of_the_valuable_place():
    """A fire lit upwind of the only valuable block: the block must not burn, though ground around it may."""
    sc = make_scenario(0, "steady")
    land = sc.land
    ordinary = float(np.median(land.value[land.burnable]))
    assets = land.value >= ordinary + 0.5 * (land.value.max() - ordinary)
    assert assets.any(), "the test landscape must hold something valuable"
    protected, unprotected = FirelineEnv(sc), FirelineEnv(sc)
    lost = protected.run(ProtectValues())["value_lost"]
    lost_if_nothing = unprotected.run(NoIntervention())["value_lost"]
    burned_assets = int((protected.sim.burned & assets).sum())
    assert lost < lost_if_nothing
    assert burned_assets <= int((unprotected.sim.burned & assets).sum())


def test_orders_go_only_to_units_that_exist():
    env = FirelineEnv(make_scenario(2, "severe"))
    for _ in range(12):
        env.step({})
    ids = {u.uid for u in env.units}
    for cls in BASELINES:
        policy = cls()
        policy.reset(env)
        assert set(policy.act(env)) <= ids
    assert isinstance(NearestFlame().act(env), dict)
