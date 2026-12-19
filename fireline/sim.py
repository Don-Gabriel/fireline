"""The fire simulator: an arrival-time model stepped in 10-minute intervals.

Fire travels between neighbouring cells at the physics spread rate. Each cell records the
exact minute it ignited, so a fast fire can cross several 100 m cells inside one 10-minute
step and a slow one can take many steps to cross a single cell. When the weather changes
mid-crossing, the part already travelled is kept (`frac`).

Under constant weather this reproduces a shortest-travel-time (Dijkstra) solution exactly,
which is what tests/test_core.py checks against fireline.forecast.
"""
from __future__ import annotations

import copy

import numpy as np

from .config import FuelBed, Spotting
from .landscape import Landscape, Weather
from .physics import canopy_waf, directional_spread, edge_times, moisture_damping, shift


class FireSim:
    def __init__(self, land: Landscape, weather: Weather, ignitions, fuel: FuelBed | None = None,
                 residence_min: float = 30.0, spotting: Spotting | None = None, seed: int = 0) -> None:
        self.land = land
        self.weather = weather
        self.fuel = fuel or FuelBed()
        self.spotting = spotting                     # None = no ember spotting (the deterministic core)
        self.spots = 0
        # One fixed set of random numbers per cell, so an ember from a given cell behaves the
        # same way whichever strategy is being run (paired comparison).
        rng = np.random.default_rng(seed)
        self._u_launch, self._u_light = rng.random(land.grid.shape), rng.random(land.grid.shape)
        self._z_dist, self._z_angle = rng.standard_normal(land.grid.shape), rng.standard_normal(land.grid.shape)
        self.residence_min = residence_min           # how long a cell flames after igniting (assumption)
        shape = land.grid.shape
        self.ign = np.full(shape, np.inf)            # minute each cell ignited
        self.active = np.zeros(shape, dtype=bool)    # ignited and still able to spread fire onward
        self.treated = np.zeros(shape, dtype=bool)   # fireline / retardant: cannot ignite
        self.treated_at = np.full(shape, np.inf)
        self.extinguished_at = np.full(shape, np.inf)
        self.frac = np.zeros((8,) + shape)           # share of each incoming edge already travelled
        self.step_index = 0
        self.time_min = 0.0
        for cell in ignitions:
            self.ignite(cell)

    # ---- state views -------------------------------------------------------------------------
    @property
    def burned(self) -> np.ndarray:
        return np.isfinite(self.ign)

    @property
    def flaming(self) -> np.ndarray:
        return self.active & (self.time_min - self.ign < self.residence_min)

    @property
    def can_burn(self) -> np.ndarray:
        return self.land.burnable & ~self.treated

    def copy(self) -> "FireSim":
        other = copy.copy(self)
        for name in ("ign", "active", "treated", "treated_at", "extinguished_at", "frac"):
            setattr(other, name, getattr(self, name).copy())
        return other

    # ---- physics -----------------------------------------------------------------------------
    def rates(self, wind_speed: float | None = None, wind_from: float | None = None,
              moisture_shift: float | None = None) -> np.ndarray:
        ws, wf, ms = self.weather.at(self.step_index)
        ws = ws if wind_speed is None else wind_speed
        wf = wf if wind_from is None else wind_from
        ms = ms if moisture_shift is None else moisture_shift
        land = self.land
        return directional_spread(
            density=land.density, moisture=np.clip(land.moisture + ms, 0.0, None), burnable=self.can_burn,
            tan_slope=land.tan_slope, up_east=land.up_east, up_north=land.up_north,
            wind_speed_ms=ws, wind_from_deg=wf, fuel=self.fuel,
            waf=None if land.shelter is None else canopy_waf(self.fuel, land.shelter))

    def edge_times(self, **weather_override) -> np.ndarray:
        return edge_times(self.rates(**weather_override), self.land.grid.cell_m)

    def spreading_edges(self, te: np.ndarray | None = None) -> np.ndarray:
        """(8, H, W) True where fire is currently travelling along that edge into an unburned cell."""
        te = self.edge_times() if te is None else te
        out = np.zeros(te.shape, dtype=bool)
        unburned = ~self.burned
        for d in range(8):
            out[d] = shift(self.active, d, False) & np.isfinite(te[d]) & unburned
        return out

    def threatened(self, te: np.ndarray | None = None) -> np.ndarray:
        """Unburned cells that fire is currently travelling into."""
        return self.spreading_edges(te).any(axis=0)

    def front(self, te: np.ndarray | None = None) -> np.ndarray:
        """Burning cells that are still spreading into at least one unburned neighbour."""
        edges = self.spreading_edges(te)
        out = np.zeros(self.ign.shape, dtype=bool)
        for d in range(8):
            out |= shift(edges[d], (d + 4) % 8, False)
        return out

    def is_spreading(self, te: np.ndarray | None = None) -> bool:
        return bool(self.spreading_edges(te).any())

    # ---- actions -----------------------------------------------------------------------------
    def ignite(self, cell) -> bool:
        r, c = cell
        if self.can_burn[r, c] and not self.burned[r, c]:
            self.ign[r, c] = self.time_min
            self.active[r, c] = True
            return True
        return False

    def treat(self, cell) -> str | None:
        """A firefighting action on one cell. Returns what it did, or None if it did nothing."""
        r, c = cell
        if self.burned[r, c]:
            if self.active[r, c]:
                self.active[r, c] = False
                self.extinguished_at[r, c] = self.time_min
                return "extinguish"
            return None
        if self.land.burnable[r, c] and not self.treated[r, c]:
            self.treated[r, c] = True
            self.treated_at[r, c] = self.time_min
            return "line"
        return None

    # ---- ember spotting ----------------------------------------------------------------------
    def spot_distance_cells(self, head_rate: np.ndarray, scatter: float = 0.0) -> np.ndarray:
        """How many cells downwind an ember from each cell would land (0 where the fire is too weak)."""
        sp, land = self.spotting, self.land
        ws, _, _ = self.weather.at(self.step_index)
        intensity = sp.heat * sp.fuel_load * land.density * head_rate / 60.0          # kW/m
        metres = ws * 12.2 * np.cbrt(intensity) / sp.v_term * np.exp(sp.dist_sigma * scatter)
        return np.where(intensity >= sp.i_min, metres / land.grid.cell_m, 0.0)

    def _throw_embers(self, head_rate: np.ndarray, newly: np.ndarray, when: float) -> None:
        sp, land = self.spotting, self.land
        h, w = land.grid.shape
        ws, wf, ms = self.weather.at(self.step_index)
        dist = self.spot_distance_cells(head_rate, self._z_dist)
        launch = newly & (dist >= 1.5) & (self._u_launch < sp.p_launch)
        toward = np.deg2rad(wf + 180.0)
        for r, c in np.argwhere(launch):
            ang = toward + np.deg2rad(sp.angle_sd_deg) * self._z_angle[r, c]
            rr = int(round(r - dist[r, c] * np.cos(ang)))
            cc = int(round(c + dist[r, c] * np.sin(ang)))
            if not (0 <= rr < h and 0 <= cc < w) or self.burned[rr, cc] or not self.can_burn[rr, cc]:
                continue
            # a drier landing spot is more likely to catch (assumption: uses the same moisture damping)
            # the draw belongs to the ember (its source cell), so a landing cell that one ember
            # failed to light can still be lit by another
            if self._u_light[r, c] < float(moisture_damping(land.moisture[rr, cc] + ms, self.fuel.m_ext)):
                self.ign[rr, cc] = when
                self.active[rr, cc] = True
                self.spots += 1

    # ---- time stepping -----------------------------------------------------------------------
    def step(self) -> int:
        """Advance one interval. Returns the number of cells that ignited."""
        dt = self.land.grid.dt_min
        t0, t1 = self.time_min, self.time_min + dt
        rates = self.rates()
        te = edge_times(rates, self.land.grid.cell_m)
        finite = np.isfinite(te)
        te0 = np.where(finite, te, 0.0)
        can_burn = self.can_burn
        before = int(self.burned.sum())

        start = np.empty_like(te)
        for _ in range(4 * max(self.ign.shape)):
            src_time = np.where(self.active, self.ign, np.inf)
            for d in range(8):
                start[d] = np.maximum(shift(src_time, d, np.inf), t0)
            cand = np.where(finite, start + (1.0 - self.frac) * te0, np.inf)
            best = cand.min(axis=0)
            newly = can_burn & (best <= t1) & (best < self.ign - 1e-9)
            if not newly.any():
                break
            self.ign[newly] = best[newly]
            self.active[newly] = True

        # Carry partial progress along edges whose target has not ignited yet.
        travelling = finite & (start < t1) & ~self.burned[None]
        gain = np.where(travelling, (t1 - np.where(travelling, start, 0.0)) / np.where(travelling, te, 1.0), 0.0)
        self.frac = np.minimum(self.frac + gain, 1.0 - 1e-9)

        if self.spotting is not None:
            self._throw_embers(rates.max(axis=0), (self.ign > t0) & (self.ign <= t1), t1)

        self.time_min = t1
        self.step_index += 1
        return int(self.burned.sum()) - before
