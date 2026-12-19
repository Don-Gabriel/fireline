"""Real terrain and weather load from the cached files, with no network."""
import numpy as np
import pytest

from fireline.env import FirelineEnv
from fireline.policies import NoIntervention
from fireline.realdata import SITES, fuel_moisture_1h, have, load_terrain, real_landscape, weather_table
from fireline.scenarios import REAL_CONDITIONS, _site, make_real_scenario

pytestmark = pytest.mark.skipif(not all(have(s) for s in SITES), reason="run scripts/fetch_real_data.py first")


@pytest.mark.parametrize("site", list(SITES))
def test_site_layers_are_complete_and_plausible(site):
    t = load_terrain(site)
    land = real_landscape(site)
    assert t["elevation"].shape == (64, 64) and np.isfinite(t["elevation"]).all()
    assert 300 < t["elevation"].min() and t["elevation"].max() < 2700          # the Nilgiris top out at 2,637 m
    assert np.allclose(t["cover"].sum(axis=0), 1.0, atol=0.02)                 # land-cover shares add up
    assert 0.0 <= land.density.min() and land.density.max() <= 1.0
    assert 0.03 <= land.moisture.min() and land.moisture.max() <= 0.30
    assert land.burnable.mean() > 0.5


def test_weather_has_no_gaps_and_sane_ranges():
    for site in SITES:
        w = weather_table(site)
        assert len(w) > 20_000
        assert w["wind_speed_10m"].between(0, 40).all()
        assert w["wind_direction_10m"].between(0, 360).all()
        assert w["relative_humidity_2m"].between(0, 100).all()
        # the documented polynomial climbs past the extinction moisture in saturated night air,
        # which in the simulator simply means the fire stops spreading
        assert w["fuel_moisture"].between(0.02, 1.1).all()


def test_fuel_moisture_follows_humidity():
    n = 48
    dry = fuel_moisture_1h(np.full(n, 15.0), np.full(n, 30.0), np.zeros(n))
    humid = fuel_moisture_1h(np.full(n, 85.0), np.full(n, 15.0), np.zeros(n))
    rain = fuel_moisture_1h(np.full(n, 15.0), np.full(n, 30.0), np.r_[np.zeros(n - 1), 2.0])
    assert dry[-1] < humid[-1]
    assert abs(dry[-1] - dry[-2]) < 1e-6          # settles at equilibrium
    assert rain[-1] >= 0.25


def test_real_scenarios_are_repeatable_and_fair():
    for condition in REAL_CONDITIONS:
        a = make_real_scenario("masinagudi", 3, condition)
        b = make_real_scenario("masinagudi", 3, condition)
        assert a.name == b.name and a.ignitions == b.ignitions
        assert np.array_equal(a.weather.wind_speed, b.weather.wind_speed)
        base = _site("masinagudi")[5]
        for r, c in list(a.ignitions) + [e[2] for e in a.events if e[1] == "ignite"]:
            assert a.land.burnable[r, c]
            assert max(abs(r - base[0]), abs(c - base[1])) >= 8


def test_fire_runs_on_real_terrain():
    env = FirelineEnv(make_real_scenario("ooty", 1, "worst_days"))
    m = env.run(NoIntervention())
    assert m["burned_ha"] > 5


def test_canopy_shelters_the_wind():
    """Under trees the wind at flame height is weaker, so a wind-driven fire is slower there than in the open."""
    from fireline.config import FuelBed
    from fireline.physics import canopy_waf, head_rate
    fuel = FuelBed()
    assert canopy_waf(fuel, 0.0) == fuel.waf and abs(canopy_waf(fuel, 1.0) - fuel.waf * fuel.canopy_waf_ratio) < 1e-12
    open_, shaded = head_rate(0.6, 0.08, 6.0, fuel), head_rate(0.6, 0.08, 6.0, fuel, shelter=1.0)
    assert shaded < 0.6 * open_
    assert head_rate(0.6, 0.08, 0.0, fuel) == head_rate(0.6, 0.08, 0.0, fuel, shelter=1.0)      # no wind, no difference
    # grass in the open outruns denser forest fuel once the wind blows, with each cover's own density and moisture
    grass, forest = head_rate(0.60, 0.07, 6.0, fuel), head_rate(0.85, 0.12, 6.0, fuel, shelter=1.0)
    assert grass > 1.5 * forest


def test_surprise_conditions_reuse_the_worst_day_fire():
    from fireline.scenarios import SURPRISE_STEP, make_real_scenario
    base = make_real_scenario("ooty", 3, "worst_days")
    turn = make_real_scenario("ooty", 3, "wind_turn")
    lost = make_real_scenario("ooty", 3, "crew_lost")
    assert base.ignitions == turn.ignitions == lost.ignitions
    assert (turn.weather.wind_speed == base.weather.wind_speed).all()
    assert (turn.weather.wind_from[:SURPRISE_STEP] == base.weather.wind_from[:SURPRISE_STEP]).all()
    d = (turn.weather.wind_from[SURPRISE_STEP:] - base.weather.wind_from[SURPRISE_STEP:]) % 360
    assert abs(d - 90).max() < 1e-9
    assert lost.events == [(SURPRISE_STEP, "lose_unit", 0)] and (lost.weather.wind_from == base.weather.wind_from).all()
    assert base.land.shelter is not None and 0 <= base.land.shelter.min() <= base.land.shelter.max() <= 1
