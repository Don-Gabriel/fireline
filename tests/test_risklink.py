"""The risk model and the simulator are linked without changing what was there before."""
import numpy as np
import pytest

from fireline import risklink
from fireline.realdata import SITES, have
from fireline.scenarios import STATIONS, _site, make_real_scenario, site_stations

pytestmark = pytest.mark.skipif(not (all(have(s) for s in SITES) and risklink.have_risk_map()),
                                reason="run scripts/fetch_real_data.py and scripts/build_risk_model.py first")


@pytest.mark.parametrize("site", list(SITES))
def test_site_risk_is_the_regional_map_read_onto_the_site(site):
    risk, _ = risklink.load_risk_map("all_years")
    r = risklink.site_risk(site, "all_years")
    assert r.shape == (64, 64) and (r > 0).all()
    assert set(np.unique(r)) <= set(np.unique(risk))            # every value is a value of the regional map
    assert len(np.unique(r)) >= 30                              # a 6.4 km site spans about 40 one-km cells


def test_default_scenario_is_untouched_by_the_link():
    a, b = make_real_scenario("masinagudi", 3), make_real_scenario("masinagudi", 3)
    assert a.name == b.name and a.ignitions == b.ignitions and a.name.count("-") == 3
    assert a.units[0][1] == _site("masinagudi")[5]             # still the built-up block


@pytest.mark.parametrize("site", list(SITES))
def test_same_fire_whichever_station_and_never_next_to_one(site):
    stations = site_stations(site, "held_out")
    runs = {s: make_real_scenario(site, 7, "two_fires", ignition="risk", station=s, risk_map="held_out") for s in STATIONS}
    fires = {s: (sc.ignitions, sc.events) for s, sc in runs.items()}
    assert fires["built"] == fires["risk"] == fires["even"]
    for s, sc in runs.items():
        assert sc.units[0][1] == stations[s]
        for r, c in sc.ignitions + [e[2] for e in sc.events]:
            for br, bc in stations.values():
                assert max(abs(r - br), abs(c - bc)) >= risklink.MIN_FROM_STATION
            assert sc.land.burnable[r, c]


def test_risk_drawn_fires_start_in_riskier_cells():
    land = _site("mukurthi")[0]
    risk = risklink.site_risk("mukurthi", "all_years")
    allowed = risklink.can_start_here(land)
    rng = np.random.default_rng(0)
    drawn = np.mean([risk[risklink.draw_ignition(rng, allowed, risk)] for _ in range(400)])
    flat = np.mean([risk[risklink.draw_ignition(rng, allowed)] for _ in range(400)])
    assert drawn > 1.15 * flat
    only = np.zeros_like(risk)
    cell = tuple(int(v) for v in np.argwhere(allowed)[100])
    only[cell] = 1.0
    assert risklink.draw_ignition(rng, allowed, only) == cell


def test_station_moves_toward_the_risk():
    land = _site("mukurthi")[0]                                 # no buildings: any passable cell may be chosen
    rr, cc = np.indices(land.density.shape)
    north_west = risklink.risk_station(land, np.where((rr < 20) & (cc < 20), 100.0, 1.0))
    south_east = risklink.risk_station(land, np.where((rr > 44) & (cc > 44), 100.0, 1.0))
    assert north_west[0] < 26 and north_west[1] < 26 and south_east[0] > 38 and south_east[1] > 38
    assert land.passable[north_west] and land.passable[south_east]


def test_recorded_fires_fall_inside_the_site_and_respect_the_years():
    fires = risklink.recorded_fires("mukurthi", 2017, 2019)
    assert len(fires) > 10
    assert all(0 <= r < 64 and 0 <= c < 64 and "2017" <= d[:4] <= "2019" for r, c, d in fires)
    land = _site("mukurthi")[0]
    allowed = risklink.can_start_here(land)
    snapped = risklink.nearest_allowed(fires[0][:2], allowed)
    assert snapped is None or (allowed[snapped] and np.hypot(snapped[0] - fires[0][0], snapped[1] - fires[0][1]) <= 5)
