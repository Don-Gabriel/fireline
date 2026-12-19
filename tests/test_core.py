"""Consistency tests for the physics, the simulator and the forecast."""
import numpy as np
import pytest

from fireline.config import FuelBed
from fireline.forecast import arrival_times
from fireline.landscape import Weather, flat_landscape, synthetic_landscape
from fireline.physics import head_rate, length_to_breadth, moisture_damping
from fireline.sim import FireSim

C = (32, 32)


def run(sim, steps):
    for _ in range(steps):
        sim.step()
    return sim


def test_moisture_damping_limits():
    assert moisture_damping(0.0, 0.3) == pytest.approx(1.0)
    assert moisture_damping(0.3, 0.3) == pytest.approx(0.0, abs=1e-12)
    assert moisture_damping(0.5, 0.3) == pytest.approx(0.0, abs=1e-12)
    m = moisture_damping(np.linspace(0, 0.3, 50), 0.3)
    assert np.all(np.diff(m) < 0)


def test_ellipse_is_circle_without_wind():
    assert length_to_breadth(0.0, 6.0) == pytest.approx(1.0)
    assert length_to_breadth(5.0, 6.0) > length_to_breadth(2.0, 6.0) > 1.0


def test_no_wind_flat_is_symmetric():
    sim = run(FireSim(flat_landscape(), Weather.constant(200, 0.0, 0.0), [C]), 100)
    t = sim.ign
    assert np.isfinite(t[32, 35]) and np.isfinite(t[34, 34])
    for other in (t[32, 29], t[35, 32], t[29, 32]):
        assert t[32, 35] == pytest.approx(other)
    for other in (t[30, 30], t[30, 34], t[34, 30]):
        assert t[34, 34] == pytest.approx(other)


def test_head_rate_matches_formula_and_beats_backing():
    land = flat_landscape(density=0.6, moisture=0.08)
    fuel = FuelBed()
    sim = run(FireSim(land, Weather.constant(300, 5.0, 270.0), [C], fuel), 40)   # wind FROM west pushes east
    r_head = head_rate(0.6, 0.08, 5.0, fuel)
    k = 10
    assert sim.ign[32, 32 + k] == pytest.approx(k * 100.0 / r_head, rel=1e-9)
    # head (east) before flank (south) before backing (west); backing may not have arrived at all
    assert sim.ign[32, 33] < sim.ign[33, 32] < sim.ign[32, 31]


def test_uphill_faster_than_downhill():
    land = flat_landscape()
    land.elevation[:] = np.arange(64)[None, :] * 30.0          # rises to the east, 30 m per 100 m
    land.__post_init__()
    sim = run(FireSim(land, Weather.constant(300, 0.0, 0.0), [C]), 100)
    assert sim.ign[32, 36] < sim.ign[32, 28]


def test_wetter_fuel_is_slower_and_extinction_stops_fire():
    dry = run(FireSim(flat_landscape(moisture=0.05), Weather.constant(300, 3.0, 270.0), [C]), 30)
    wet = run(FireSim(flat_landscape(moisture=0.20), Weather.constant(300, 3.0, 270.0), [C]), 30)
    assert dry.burned.sum() > wet.burned.sum()
    dead = run(FireSim(flat_landscape(moisture=0.30), Weather.constant(300, 3.0, 270.0), [C]), 30)
    assert dead.burned.sum() == 1


def test_unburnable_and_treated_cells_never_ignite():
    land = synthetic_landscape(3)
    sim = FireSim(land, Weather.constant(300, 6.0, 270.0), [C])
    for r in range(64):
        sim.treat((r, 40))
        sim.treat((r, 41))
    run(sim, 144)
    assert not sim.burned[~land.burnable].any()
    assert not sim.burned[sim.treated].any()
    assert not sim.burned[:, 42:].any()          # a two-cell wall is not jumped


def test_stepped_simulator_equals_shortest_path_forecast():
    land = synthetic_landscape(7)
    weather = Weather.constant(400, 5.0, 250.0)
    forecast = arrival_times(FireSim(land, weather, [C]))
    sim = run(FireSim(land, weather, [C]), 72)
    reached = np.isfinite(sim.ign)
    assert reached.sum() > 50
    assert np.allclose(sim.ign[reached], forecast[reached], rtol=1e-9, atol=1e-6)
    # everything the forecast says arrives within the simulated time did arrive
    assert reached[forecast <= sim.time_min - 1e-6].all()


def test_extinguished_cells_pass_no_fire_in_sim_or_forecast():
    land = flat_landscape()
    sim = FireSim(land, Weather.constant(300, 5.0, 270.0), [C])
    sim.treat(C)                                    # put the only burning cell out
    assert not np.isfinite(arrival_times(sim)[~sim.burned]).any()
    run(sim, 50)
    assert sim.burned.sum() == 1


def test_deterministic():
    a = run(FireSim(synthetic_landscape(5), Weather.constant(100, 4.0, 200.0), [C]), 50)
    b = run(FireSim(synthetic_landscape(5), Weather.constant(100, 4.0, 200.0), [C]), 50)
    assert np.array_equal(a.ign, b.ign)


def test_wind_shift_keeps_progress_and_changes_direction():
    land = flat_landscape()
    steady = run(FireSim(land, Weather.constant(200, 5.0, 270.0), [C]), 60)
    shifted = run(FireSim(land, Weather.constant(200, 5.0, 270.0).with_change(30, from_deg=180.0), [C]), 60)
    first_half = run(FireSim(land, Weather.constant(200, 5.0, 270.0), [C]), 30)
    assert np.array_equal(shifted.ign[first_half.burned], first_half.ign[first_half.burned])
    north_of_start_shift = shifted.burned[:28, :].sum()
    north_of_start_steady = steady.burned[:28, :].sum()
    assert north_of_start_shift > north_of_start_steady      # wind from the south drives fire north
