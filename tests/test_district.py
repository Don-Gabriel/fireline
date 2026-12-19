"""The district store: a working sheet, and a fire, anywhere in the region."""
import numpy as np
import pytest

from fireline import district
from fireline.env import FirelineEnv
from fireline.mincut import MinCutContainment
from fireline.realdata import SITES, load_terrain, real_landscape

pytestmark = pytest.mark.skipif(not district.have(), reason="district store not fetched (scripts/fetch_district_data.py)")


def test_the_store_covers_the_region_on_the_shared_grid():
    d = district.load()
    rows, cols = district.shape()
    assert (rows, cols) == (790, 720) and d["meta"]["cell_m"] == 100.0
    assert d["elevation"].shape == (rows, cols) and d["cover_pct"].shape == (8, rows, cols)
    assert np.isfinite(d["elevation"]).all() and 2500 < d["elevation"].max() < 2700     # Doddabetta is 2,637 m
    assert d["cover_pct"].astype(int).sum(axis=0).max() <= 100


def test_a_point_and_its_cell_agree():
    for r, c in ((0, 0), (400, 300), (789, 719)):
        lat, lon = district.latlon_of(r, c)
        assert district.cell_of(lat, lon) == (r, c)
    assert district.inside(11.41, 76.70) and not district.inside(12.5, 76.70)


@pytest.mark.parametrize("site", list(SITES))
def test_the_four_original_sheets_are_where_they_were(site):
    """Cut around a site's centre, the district gives that site's own sheet: same place, near-identical ground."""
    t, m = load_terrain(site), district.load()["meta"]
    sh = district.sheet(SITES[site]["lat"], SITES[site]["lon"])
    assert sh.r0 == round((m["origin_xy"][1] - t["meta"]["origin_xy"][1]) / 100)
    assert sh.c0 == round((t["meta"]["origin_xy"][0] - m["origin_xy"][0]) / 100)
    assert sh.weather_site == site
    old = real_landscape(site)
    assert np.abs(sh.land.elevation - old.elevation).mean() < 0.5          # metres; re-projection rounds differently
    assert np.abs(sh.land.density - old.density).max() < 0.05
    assert (sh.land.burnable != old.burnable).mean() < 0.005


def test_a_sheet_at_the_edge_is_moved_inward_and_outside_is_refused():
    lat, lon = district.latlon_of(2, 2)
    sh = district.sheet(lat, lon)
    assert (sh.r0, sh.c0) == (0, 0) and sh.land.elevation.shape == (64, 64)
    assert sh.cell(lat, lon) == (2, 2)
    with pytest.raises(ValueError, match="outside the district"):
        district.sheet(12.5, 76.7)


def test_roads_and_places_are_on_the_sheet():
    d = district.load()
    assert (d["road"] == 3).sum() > 5000 and (d["road"] == 2).sum() > 20000
    kinds = {p["kind"] for p in d["places"]}
    assert "town" in kinds and "village" in kinds and len(d["places"]) > 300
    sh = district.sheet(SITES["ooty"]["lat"], SITES["ooty"]["lon"])
    assert (sh.road > 0).sum() > 500, "Ooty town has roads"
    assert sh.places and all(0 <= p["row"] < 64 and 0 <= p["col"] < 64 for p in sh.places)
    near = district.nearest_place(SITES["coonoor"]["lat"], SITES["coonoor"]["lon"])
    assert near["km"] < 3.0


def test_a_fire_can_be_planned_at_twenty_random_points():
    for i, (lat, lon) in enumerate(district.random_points(20, seed=3)):
        sc = district.district_scenario(lat, lon, seed=i, condition="dry_day", steps=36)
        r, c = sc.ignitions[0]
        assert sc.land.burnable[r, c] and 0 <= r < 64 and 0 <= c < 64
        m = FirelineEnv(sc).run(MinCutContainment())
        assert m["burned_ha"] >= 1.0 and np.isfinite(m["travel_km"])


def test_the_same_point_gives_the_same_fire():
    lat, lon = district.random_points(1, seed=5)[0]
    a = FirelineEnv(district.district_scenario(lat, lon, seed=2, condition="worst_days", steps=48)).run(MinCutContainment())
    b = FirelineEnv(district.district_scenario(lat, lon, seed=2, condition="worst_days", steps=48)).run(MinCutContainment())
    assert a["final_ha"] == b["final_ha"] and a["actions"] == b["actions"]
