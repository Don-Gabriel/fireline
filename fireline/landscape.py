"""The terrain the fire runs on, and the weather that drives it.

`synthetic_landscape` is a STAND-IN generator used until the organisers' core datasets are
loaded (hour 12). It exists so the simulator, the units and the optimiser can be built and
tested now. Nothing produced from it is a result about the real mission data.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
from scipy.ndimage import gaussian_filter

from .config import GridSpec


@dataclass
class Landscape:
    elevation: np.ndarray            # metres
    density: np.ndarray              # vegetation density, 0..1
    moisture: np.ndarray             # fuel moisture, fraction of dry weight
    burnable: np.ndarray             # False for water, rock, roads
    value: np.ndarray                # loss if the cell burns; 1.0 = one ordinary cell
    passable: np.ndarray             # ground units can cross
    grid: GridSpec = field(default_factory=GridSpec)
    source: str = "synthetic"
    shelter: np.ndarray | None = None   # share of the cell under tree canopy, 0..1; None = open everywhere
    road: np.ndarray | None = None      # 0 none, 1 track or path, 2 minor road, 3 main road; None = no road layer

    def __post_init__(self) -> None:
        for name in ("elevation", "density", "moisture", "burnable", "value", "passable"):
            arr = getattr(self, name)
            if arr.shape != self.grid.shape:
                raise ValueError(f"{name} has shape {arr.shape}, expected {self.grid.shape}")
        # Row 0 is the north edge, so "north" is the negative row direction.
        dz_east = np.gradient(self.elevation, self.grid.cell_m, axis=1)
        dz_north = -np.gradient(self.elevation, self.grid.cell_m, axis=0)
        self.tan_slope = np.hypot(dz_east, dz_north)
        safe = np.where(self.tan_slope > 0, self.tan_slope, 1.0)
        self.up_east = np.where(self.tan_slope > 0, dz_east / safe, 0.0)
        self.up_north = np.where(self.tan_slope > 0, dz_north / safe, 0.0)


@dataclass(frozen=True)
class Weather:
    """Wind and moisture change, one value per 10-minute step. Past the end, the last value holds."""
    wind_speed: np.ndarray           # m/s at 10 m
    wind_from: np.ndarray            # degrees the wind blows FROM (0 = north, 90 = east)
    moisture_shift: np.ndarray       # added to every cell's fuel moisture (e.g. night humidity)

    def at(self, step: int) -> tuple[float, float, float]:
        i = min(max(step, 0), len(self.wind_speed) - 1)
        return float(self.wind_speed[i]), float(self.wind_from[i]), float(self.moisture_shift[i])

    @staticmethod
    def constant(steps: int, speed: float, from_deg: float, moisture_shift: float = 0.0) -> "Weather":
        return Weather(np.full(steps, float(speed)), np.full(steps, float(from_deg)),
                       np.full(steps, float(moisture_shift)))

    def with_change(self, step: int, *, speed: float | None = None, from_deg: float | None = None,
                    moisture_shift: float | None = None) -> "Weather":
        """A copy in which conditions change from `step` onward (a wind shift, a humidity drop...)."""
        ws, wf, ms = self.wind_speed.copy(), self.wind_from.copy(), self.moisture_shift.copy()
        if speed is not None:
            ws[step:] = speed
        if from_deg is not None:
            wf[step:] = from_deg
        if moisture_shift is not None:
            ms[step:] = moisture_shift
        return replace(self, wind_speed=ws, wind_from=wf, moisture_shift=ms)


def flat_landscape(density: float = 0.6, moisture: float = 0.08, grid: GridSpec | None = None) -> Landscape:
    """Uniform flat terrain, used by the physics tests."""
    grid = grid or GridSpec()
    s = grid.shape
    return Landscape(np.zeros(s), np.full(s, density), np.full(s, moisture), np.ones(s, bool),
                     np.ones(s), np.ones(s, bool), grid=grid, source="flat")


def _smooth_noise(rng: np.random.Generator, shape, sigma: float) -> np.ndarray:
    z = gaussian_filter(rng.standard_normal(shape), sigma=sigma, mode="reflect")
    return (z - z.min()) / (z.max() - z.min())          # 0..1


def synthetic_landscape(seed: int = 0, grid: GridSpec | None = None) -> Landscape:
    """Stand-in terrain: hills, patchy vegetation, drier ridges, a river with a gap, one settlement."""
    grid = grid or GridSpec()
    rng = np.random.default_rng(seed)
    h, w = grid.shape

    elevation = 900.0 + 500.0 * _smooth_noise(rng, grid.shape, 9.0) + 80.0 * _smooth_noise(rng, grid.shape, 3.0)
    density = np.clip(0.30 + 0.60 * _smooth_noise(rng, grid.shape, 5.0), 0.15, 1.0)
    rel_elev = (elevation - elevation.min()) / np.ptp(elevation)
    moisture = np.clip(0.07 + 0.07 * _smooth_noise(rng, grid.shape, 6.0) + 0.04 * (1.0 - rel_elev), 0.03, 0.24)

    burnable = np.ones(grid.shape, dtype=bool)
    passable = np.ones(grid.shape, dtype=bool)
    # A river running roughly north-south through the eastern part, with one crossing gap.
    col = int(w * (0.62 + 0.10 * rng.random()))
    gap = int(h * (0.25 + 0.5 * rng.random()))
    for r in range(h):
        col = int(np.clip(col + rng.integers(-1, 2), w // 2, w - 4))
        if abs(r - gap) > 3:
            burnable[r, col : col + 2] = False
            passable[r, col : col + 2] = False

    value = np.ones(grid.shape, dtype=float)
    sr, sc = int(rng.integers(8, h - 11)), int(rng.integers(8, w // 2))
    value[sr : sr + 3, sc : sc + 3] = 25.0               # a settlement worth protecting

    return Landscape(elevation=elevation, density=density, moisture=moisture, burnable=burnable,
                     value=value, passable=passable, grid=grid, source=f"synthetic(seed={seed})")
