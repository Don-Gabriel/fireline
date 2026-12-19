"""The growth check: reading fire movement off two satellite passes, and measuring a simulated fire the same way."""
import numpy as np
import pandas as pd
import pytest

from fireline import growth
from fireline.config import GridSpec
from fireline.realdata import SITES, UTM, have, real_landscape


def _detections(rows):
    return growth.with_passes(pd.DataFrame(rows, columns=["t", "x", "y"]))


def test_a_fire_seen_again_one_kilometre_east_is_one_pair_at_one_kilometre():
    t0 = pd.Timestamp("2019-03-01 08:00")
    d = _detections([(t0, 700_000.0, 1_280_000.0), (t0, 700_300.0, 1_280_000.0),          # one fire, two pixels
                     (t0 + pd.Timedelta(hours=12), 701_300.0, 1_280_000.0),                # seen again 1 km on
                     (t0 + pd.Timedelta(hours=12), 720_000.0, 1_280_000.0)])               # another fire, far away
    pairs, looked = growth.growth_pairs(d)
    assert len(pairs) == 1 and looked >= 1
    assert pairs[0].dt_h == pytest.approx(12.0)
    assert len(pairs[0].a) == 2
    assert pairs[0].dist == pytest.approx([1000.0])


def test_a_pass_two_hours_later_is_not_counted_as_growth():
    t0 = pd.Timestamp("2019-03-01 08:00")
    d = _detections([(t0, 700_000.0, 1_280_000.0), (t0 + pd.Timedelta(hours=2), 700_400.0, 1_280_000.0)])
    assert growth.growth_pairs(d)[0] == []


def test_ring_quantile_spreads_a_count_evenly_across_its_ring():
    edges = np.array([0.0, 100.0, 300.0])
    assert growth.ring_quantile([1, 1], 0.5, edges) == pytest.approx(100.0)
    assert growth.ring_quantile([1, 1], 0.75, edges) == pytest.approx(200.0)
    assert growth.ring_quantile([0, 4], 0.25, edges) == pytest.approx(150.0)
    assert np.isnan(growth.ring_quantile([0, 0], 0.5, edges))


def test_chance_rate_is_zero_when_no_fire_is_near_a_week_later():
    t0 = pd.Timestamp("2019-03-01 08:00")
    d = _detections([(t0, 700_000.0, 1_280_000.0), (t0 + pd.Timedelta(days=7), 760_000.0, 1_280_000.0)])
    assert growth.background_per_km2(d).sum() == 0.0


@pytest.mark.skipif(not have("masinagudi"), reason="real data not cached")
def test_interpolated_terrain_agrees_with_the_cached_site_on_the_whole():
    from pyproj import Transformer
    v = SITES["masinagudi"]
    cx, cy = Transformer.from_crs(4326, UTM, always_xy=True).transform(v["lon"], v["lat"])
    coarse, real = growth.landscape_at(cx, cy, GridSpec()), real_landscape("masinagudi")
    assert coarse.elevation.shape == real.elevation.shape
    assert abs(coarse.elevation.mean() - real.elevation.mean()) < 60.0             # metres
    assert abs(coarse.density.mean() - real.density.mean()) < 0.08
    # the point of the stand-in's weakness: 1 km layers cannot hold 100 m slopes
    assert coarse.tan_slope.mean() < real.tan_slope.mean()


@pytest.mark.skipif(not have("masinagudi"), reason="real data not cached")
def test_a_fire_that_cannot_spread_is_measured_within_one_pixel_of_where_it_was_seen():
    from pyproj import Transformer
    v = SITES["masinagudi"]
    cx, cy = Transformer.from_crs(4326, UTM, always_xy=True).transform(v["lon"], v["lat"])
    pair = growth.Pair(pd.Timestamp("2019-03-10 08:00"), 12.0, np.array([[cx, cy]]), np.array([[cx, cy]]), np.array([0.0]))
    out = growth.simulate_pair(pair, r_ref=1e-9, seed=1)
    assert out is not None and out["pixels"] == 1
    assert out["rings"][:2].sum() == 1                    # under 500 m: the pixel grid's own offset, nothing more
    assert out["burned_ha"] == pytest.approx(1.0)


@pytest.mark.skipif(not have("masinagudi"), reason="real data not cached")
def test_a_faster_base_rate_carries_the_simulated_fire_farther():
    from pyproj import Transformer
    v = SITES["masinagudi"]
    cx, cy = Transformer.from_crs(4326, UTM, always_xy=True).transform(v["lon"], v["lat"])
    pair = growth.Pair(pd.Timestamp("2019-03-10 08:00"), 12.0, np.array([[cx, cy]]), np.array([[cx, cy]]), np.array([0.0]))
    slow = growth.simulate_pair(pair, r_ref=0.5, seed=1, spotting=False)
    fast = growth.simulate_pair(pair, r_ref=2.0, seed=1, spotting=False)
    assert fast["burned_ha"] > slow["burned_ha"]
