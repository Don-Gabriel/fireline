"""Roads make ground crews faster, for every strategy alike, and change nothing where no road is mapped."""
import copy

import numpy as np
import pytest

from fireline import district
from fireline.env import CREW, HELI, ROAD_KMH, FirelineEnv, road_factor
from fireline.mincut import MinCutContainment
from fireline.policies import NearestFlame
from fireline.scenarios import make_real_scenario, make_scenario


def with_road(sc, road):
    """The same fire on the same ground, with this road layer (None for no layer)."""
    land = copy.copy(sc.land)
    land.road = road
    out = copy.copy(sc)
    out.land = land
    return out


def open_ground(sc):
    """The same scenario with one crew and nothing in its way, so that distances can be worked out by hand."""
    land = copy.copy(sc.land)
    land.passable = np.ones(land.grid.shape, dtype=bool)
    out = copy.copy(sc)
    out.land, out.units = land, [(CREW, (40, 5))]
    return out


def test_factor_is_walking_speed_over_road_speed():
    sc = make_scenario(1)
    road = np.zeros(sc.land.grid.shape, dtype=np.uint8)
    assert road_factor(with_road(sc, None).land, CREW, sc.land.grid) is None
    assert road_factor(with_road(sc, road).land, CREW, sc.land.grid) is None           # a layer with no road in it
    road[10, :] = 3
    road[20, :] = 1
    f = road_factor(with_road(sc, road).land, CREW, sc.land.grid)
    walk_kmh = CREW.speed * sc.land.grid.cell_m / sc.land.grid.dt_min * 60 / 1000       # 1.8 km/h on the default grid
    assert f[10, 0] == pytest.approx(walk_kmh / ROAD_KMH[3])
    assert f[20, 0] == pytest.approx(walk_kmh / ROAD_KMH[1])
    assert f[0, 0] == 1.0
    assert f.max() <= 1.0                                                               # a road never slows a crew


def test_no_road_layer_changes_nothing():
    for seed in (1, 2):
        sc = make_scenario(seed)
        empty = np.zeros(sc.land.grid.shape, dtype=np.uint8)
        for policy in (NearestFlame, MinCutContainment):
            a = FirelineEnv(with_road(sc, None)).run(policy())
            b = FirelineEnv(with_road(sc, empty)).run(policy())
            assert a == b


def test_a_crew_is_faster_along_a_road_and_a_helicopter_is_not():
    sc = open_ground(make_scenario(3))
    road = np.zeros(sc.land.grid.shape, dtype=np.uint8)
    road[40, :] = 3                                                                    # a main road along row 40
    target = (40, 55)                                                                  # 50 cells along it
    plain_env, road_env = FirelineEnv(with_road(sc, None)), FirelineEnv(with_road(sc, road))
    assert plain_env.dist[0][target] == pytest.approx(50.0)
    assert road_env.dist[0][target] == pytest.approx(50.0 * 1.8 / ROAD_KMH[3])         # 3 cells of walking
    assert road_env.route_cells(0, target) == pytest.approx(49.0)                      # to within one cell of it
    assert plain_env.route_cells(0, target) == pytest.approx(49.0)

    sc_air = copy.copy(sc)
    sc_air.units = [(HELI, (40, 5))]
    a, b = FirelineEnv(with_road(sc_air, None)), FirelineEnv(with_road(sc_air, road))
    assert np.array_equal(a.dist[0], b.dist[0])


def test_distance_travelled_is_the_distance_on_the_ground():
    sc = open_ground(make_scenario(3))
    road = np.zeros(sc.land.grid.shape, dtype=np.uint8)
    road[40, :] = 3
    env = FirelineEnv(with_road(sc, road))
    env._move(env.units[0], (40, 55), near=False)
    assert env.units[0].pos == (40, 55)                                                # 5 km at 30 km/h takes one step
    assert env.units[0].travelled == pytest.approx(50.0)

    walk = FirelineEnv(with_road(sc, None))
    walk._move(walk.units[0], (40, 55), near=False)
    assert walk.units[0].pos == (40, 8)                                                # three cells on foot
    assert walk.units[0].travelled == pytest.approx(3.0)


def test_off_the_road_a_crew_walks():
    sc = open_ground(make_scenario(3))
    road = np.zeros(sc.land.grid.shape, dtype=np.uint8)
    road[40, :] = 3
    env = FirelineEnv(with_road(sc, road))
    assert env.dist[0][(30, 5)] == pytest.approx(10.0 - 0.5 * (1 - 1.8 / ROAD_KMH[3]))  # ten cells north; only the first half-step is on the road


def test_the_four_sites_carry_the_region_road_layer():
    if not district.have():
        pytest.skip("the region store is not present")
    sc = make_real_scenario("ooty", 5, "dry_day")
    assert sc.land.road is not None and sc.land.road.shape == sc.land.grid.shape
    assert set(np.unique(sc.land.road)) <= {0, 1, 2, 3}
    assert (sc.land.road > 0).sum() > 100


def test_route_is_found_by_unit_number_after_a_unit_is_withdrawn():
    sc = make_scenario(4)
    env = FirelineEnv(sc)
    last = env.units[-1].uid
    env.units.pop(0)                                                                   # what a withdrawal does to the list
    env.refresh()
    assert np.isfinite(env.route_cells(last, env.units[-1].pos))


def escape_case(start, flame, open_cells, road=None):
    from fireline.env import Scenario
    from fireline.landscape import Weather, flat_landscape

    land = flat_landscape()
    land.passable[:] = False
    for pos in [start, flame, *open_cells]:
        land.passable[pos] = True
    land.road = road
    env = FirelineEnv(Scenario("escape", land, Weather.constant(10, 0, 0), [flame], [(CREW, start)]))
    # An incident report may light a cell after navigation was planned.
    return env


def test_exhausted_step_cannot_buy_an_extra_escape():
    from fireline.env import Order

    env = escape_case((20, 10), (20, 14), [(20, 11), (20, 12), (20, 13)])
    # An almost-complete crossing ignites the endpoint during spread, after the ordinary move.
    env.sim.frac[:, 20, 13] = 0.99999
    env.step({0: Order((20, 13), treat=False)})
    assert env.units[0].travelled == pytest.approx(3)
    assert env.units[0].pos == (20, 13)
    assert env.retreats == 0 and env.metrics()["blocked_retreats"] == 1


@pytest.mark.parametrize("incident", ["held", "reported"])
def test_new_flame_or_another_crews_unsafe_start_cannot_be_crossed(incident):
    from fireline.env import Order

    env = escape_case((20, 10), (20, 11), [(20, 12), (20, 13)])
    if incident == "held":
        env.sc.units.append((CREW, (20, 11)))
    else:
        env.sc.ignitions = []
        env.sc.events = [(0, "ignite", (20, 11))]
    env = FirelineEnv(env.sc)
    if incident == "held":
        env.hold(1, 1)
    env.step({0: Order((20, 13), treat=False)})
    assert env.units[0].pos == (20, 10)
    assert env.units[0].travelled == 0


@pytest.mark.parametrize("held", [True, False])
def test_hold_or_barrier_records_conflict_without_teleporting(held):
    env = escape_case((20, 10), (20, 10), [(20, 11 if held else 12)])
    if held:
        env.hold(0, 1)
    env.step({})
    assert env.units[0].pos == (20, 10)
    assert env.units[0].burnovers == env.metrics()["blocked_retreats"] == 1


def test_road_retreat_cost_and_distance_are_distinct():
    from dataclasses import replace

    road = np.zeros((64, 64), dtype=np.uint8)
    road[20, 10:12] = 3
    env = escape_case((20, 10), (20, 10), [(20, 11)], road)
    env.sc.units = [(replace(CREW, speed=0.5), (20, 10))]
    env = FirelineEnv(env.sc)
    env.step({})
    assert env.units[0].pos == (20, 11)
    assert env.units[0].travelled == pytest.approx(1)
    assert env.units[0].credit == 0


@pytest.mark.parametrize("credit,escaped", [(0.0, False), (0.5, True)])
def test_diagonal_escape_charges_full_length_and_consumes_credit(credit, escaped):
    from dataclasses import replace

    env = escape_case((20, 10), (20, 10), [(21, 11)])
    env.sc.units = [(replace(CREW, speed=1.0), (20, 10))]
    env = FirelineEnv(env.sc)
    env.units[0].credit = credit
    env.step({})
    assert env.retreats == int(escaped)
    assert env.units[0].travelled == pytest.approx(np.sqrt(2) if escaped else 0)
    assert env.units[0].credit == 0
