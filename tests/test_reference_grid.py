"""Exercise reference conversion with a synthetic 64×64 archive containing no labels."""
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from scripts import blackout_reference as reference


def archive(tmp_path, *, wrong_grid=False, rock_ignition=False):
    cells = np.arange(4096)
    terrain = pd.DataFrame(dict(
        cell_id=[f"C{i:04d}" for i in cells], x_m=cells % 64 * 100, y_m=cells // 64 * 100,
        elevation=100. + cells // 64, elevation_unit="m", fuel_density=.6,
        fuel_moisture=.1, land_cover="forest"))
    terrain.loc[63, ["elevation", "elevation_unit"]] = [1000., "ft"]
    terrain.loc[2015 if rock_ignition else 64, "land_cover"] = "rock"
    terrain.loc[100, ["fuel_density", "fuel_moisture"]] = [np.nan, np.nan]
    terrain.loc[[99, 101, 36, 164], ["fuel_density", "fuel_moisture"]] = [.9, .4]
    if wrong_grid:
        terrain.loc[0, "x_m"] = 1
    weather = pd.DataFrame(dict(station_id="a", hour=range(24), speed_unit="km/h",
                                wind_speed=18., wind_from_deg=180.))
    resources = pd.DataFrame(dict(unit_id=list("ABCDEF"),
                                  start_cell=["C0000", "C0063", "C4032", "C4095", "C0010", "C2047"],
                                  speed_m_per_min=80., capacity_cells=3, cooldown_min=25.))
    path = tmp_path / "sample.zip"
    with ZipFile(path, "w") as z:
        for name, frame in (("terrain", terrain.iloc[::-1]), ("weather", weather), ("resources", resources)):
            z.writestr(f"core_reference/{name}.csv", frame.to_csv(index=False))
    return path


def test_grid_alignment_preserves_resource_and_ignition_identity(tmp_path):
    original, audit = reference.prepare(archive(tmp_path), tmp_path / "converted")
    assert original.scenarios["S1"][0] == [(31, 31)]
    assert audit["burnable"] == 4096 and original.land.burnable[1, 0]
    assert original.land.elevation[0, 63] == pytest.approx(304.8)
    grids = reference.grid_variants(original)
    assert grids["control"] is original
    for key in ("north", "masked", "blackout"):
        data = grids[key]
        assert data.scenarios == {"S1": ([(32, 31)], [])}
        assert [pos for _, pos in data.units] == [(63, 0), (63, 63), (0, 0), (0, 63), (63, 10), (32, 63)]
        assert [spec for spec, _ in data.units] == [spec for spec, _ in original.units]
        np.testing.assert_allclose(data.weather.wind_from, 180.)
        np.testing.assert_allclose(data.weather.wind_speed, 5.)
        np.testing.assert_allclose(data.land.elevation, original.land.elevation[::-1])
        assert data.land.up_north[30, 30] == 1 and original.land.up_north[33, 30] == -1
        assert data.land.grid.cell_m == 100
    assert grids["north"].land.burnable.all()
    for key in ("masked", "blackout"):
        assert not grids[key].land.burnable[62, 0] and grids[key].land.burnable.sum() == 4095
    np.testing.assert_equal(grids["masked"].land.density, original.land.density[::-1])
    np.testing.assert_equal(grids["masked"].land.moisture, original.land.moisture[::-1])
    assert grids["blackout"].land.density[62, 36] == pytest.approx(.6)
    assert grids["blackout"].land.moisture[62, 36] == pytest.approx(.1)
    assert original.land.burnable.all()  # Creating alternate terrains leaves the control alone.


def test_rock_ignition_is_rejected_without_relocating_it(tmp_path):
    control, _ = reference.prepare(archive(tmp_path, rock_ignition=True), tmp_path / "converted")
    with pytest.raises(ValueError, match="ignition"):
        reference.grid_variants(control)


def test_wrong_grid_spacing_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="Unexpected grid"):
        reference.prepare(archive(tmp_path, wrong_grid=True), tmp_path / "converted")


def test_report_compares_original_and_consistent_controls(tmp_path):
    original, audit = reference.prepare(archive(tmp_path), tmp_path / "converted")
    grids = reference.grid_variants(original)
    policy = reference.protocol

    def fake(area):
        metrics = dict(contained=True, containment_min=100, actions=1, travel_km=3.,
                       idle_min=0, doubled_orders=0)
        return {"As given": {name: dict(metrics, final_ha=area if name == policy.NONE else 1)
                             for name in (policy.NONE, *policy.RIVALS, policy.MC)}}

    variants = {key: dict(burnable=int(v.land.burnable.sum()), runs=fake(8))
                for key, v in grids.items() if key != "control"}
    text = reference.markdown(dict(frozen_at="test", audit=audit, runs=fake(9), variants=variants))
    assert "Original control" in text and "Blackout grid" in text
    assert "4,095" in text and "4,096" in text
    assert "| Nobody acts | 9 |" in text and "| Nobody acts | 8 |" in text
    assert "| As given | 9 / 1 | 8 / 1 | 8 / 1 | 8 / 1 |" in text
    assert "minute 120" in text and "CSV row order" not in text
    assert "exclude the withdrawn unit" not in text
