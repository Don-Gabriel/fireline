"""Fire-spread physics: how fast fire moves out of a cell in each of the 8 directions.

Sources for the functional forms (constants checked against published restatements on
19 Dec 2026 - see docs/REFERENCES.md):

* Rothermel (1972) surface-fire spread:
    R        = R0 * (1 + phi_w + phi_s)
    phi_w    = C * (beta/beta_op)^-E * U^B          U = midflame wind, ft/min
    C        = 7.47 * exp(-0.133 * sigma^0.55)
    B        = 0.02526 * sigma^0.54
    E        = 0.715 * exp(-3.59e-4 * sigma)
    phi_s    = 5.275 * beta^-0.3 * tan(slope)^2
    beta_op  = 3.348 * sigma^-0.8189
    eta_M    = 1 - 2.59 r + 5.11 r^2 - 3.52 r^3     r = moisture / moisture of extinction
* Anderson (1983) fire-shape ellipse, as used in FARSITE:
    LB       = 0.936 exp(0.2566 U) + 0.461 exp(-0.1548 U) - 0.397     U = midflame wind, mph
  with the ignition point at the rear focus, so the spread rate at angle theta from the
  heading direction is  R(theta) = R_head * (1 - e) / (1 - e cos theta),  e = sqrt(LB^2-1)/LB.

What is NOT from those papers: the no-wind spread rate R0. Rothermel derives it from a full
fuel-bed description (loading, depth, heat content...). The mission data gives vegetation
density and moisture, not a fuel bed, so R0 here is  r_ref * density^k * eta_M  with r_ref and
k calibrated from data. That is a deliberate simplification and is documented as such.
"""
from __future__ import annotations

import numpy as np

from .config import FuelBed

FT_PER_M = 3.28084
FTMIN_PER_MPH = 88.0

# 8 neighbours as (d_row, d_col); row 0 is the north edge, so d_row = -1 means "north".
DIRS = np.array([(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)], dtype=int)
DIR_NAMES = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
DIST_FACTOR = np.hypot(DIRS[:, 0], DIRS[:, 1])        # 1 for straight moves, sqrt(2) for diagonals
DIR_EAST = DIRS[:, 1] / DIST_FACTOR                    # unit vector, east component
DIR_NORTH = -DIRS[:, 0] / DIST_FACTOR                  # unit vector, north component


def wind_coefficients(fuel: FuelBed) -> tuple[float, float]:
    """(k_w, B) such that phi_w = k_w * U^B with U the midflame wind in ft/min."""
    c = 7.47 * np.exp(-0.133 * fuel.sigma ** 0.55)
    b = 0.02526 * fuel.sigma ** 0.54
    e = 0.715 * np.exp(-3.59e-4 * fuel.sigma)
    return float(c * fuel.beta_ratio ** (-e)), float(b)


def slope_coefficient(fuel: FuelBed) -> float:
    """k_s such that phi_s = k_s * tan(slope)^2."""
    beta_op = 3.348 * fuel.sigma ** (-0.8189)
    beta = fuel.beta_ratio * beta_op
    return float(5.275 * beta ** (-0.3))


def moisture_damping(moisture: np.ndarray, m_ext: float) -> np.ndarray:
    """Rothermel moisture damping coefficient; 1 for bone-dry fuel, 0 at the moisture of extinction."""
    r = np.clip(np.asarray(moisture, dtype=float) / m_ext, 0.0, 1.0)
    return np.maximum(1.0 - 2.59 * r + 5.11 * r ** 2 - 3.52 * r ** 3, 0.0)


def length_to_breadth(u_mph: np.ndarray, max_lb: float) -> np.ndarray:
    """Anderson (1983) ellipse length-to-breadth ratio; exactly 1 (a circle) with no wind."""
    u = np.asarray(u_mph, dtype=float)
    lb = 0.936 * np.exp(0.2566 * u) + 0.461 * np.exp(-0.1548 * u) - 0.397
    return np.clip(lb, 1.0, max_lb)


def directional_spread(
    *,
    density: np.ndarray,
    moisture: np.ndarray,
    burnable: np.ndarray,
    tan_slope: np.ndarray,
    up_east: np.ndarray,
    up_north: np.ndarray,
    wind_speed_ms,
    wind_from_deg,
    fuel: FuelBed,
    waf=None,
) -> np.ndarray:
    """Rate of spread (m/min) out of every cell in each of the 8 directions. Shape (8, H, W).

    waf is the wind adjustment factor (10 m wind to midflame wind), a scalar or a field; None uses
    fuel.waf everywhere. A field lets tree canopy shelter the fuel under it.

    wind_speed_ms is the 10 m wind; wind_from_deg is the meteorological direction the wind
    blows FROM (0 = from the north, so the fire is pushed south). Both may be scalars or fields.
    """
    k_w, b = wind_coefficients(fuel)
    k_s = slope_coefficient(fuel)

    u_mid = (fuel.waf if waf is None else waf) * np.asarray(wind_speed_ms, dtype=float) * FT_PER_M * 60.0     # ft/min
    phi_w = k_w * np.power(np.maximum(u_mid, 0.0), b)
    toward = np.deg2rad(np.asarray(wind_from_deg, dtype=float) + 180.0)
    w_east, w_north = np.sin(toward), np.cos(toward)

    phi_s = k_s * tan_slope ** 2

    # Wind pushes downwind, slope pushes uphill: add them as vectors.
    v_east = phi_w * w_east + phi_s * up_east
    v_north = phi_w * w_north + phi_s * up_north
    phi_e = np.hypot(v_east, v_north)
    safe = np.where(phi_e > 0, phi_e, 1.0)
    h_east = np.where(phi_e > 0, v_east / safe, 0.0)
    h_north = np.where(phi_e > 0, v_north / safe, 0.0)

    r0 = fuel.r_ref * np.power(np.clip(density, 0.0, None), fuel.density_exp) * moisture_damping(moisture, fuel.m_ext)
    r0 = np.where(burnable, r0, 0.0)
    r_head = r0 * (1.0 + phi_e)

    # The wind speed that alone would give the same push, used only for the fire shape.
    u_eff_mph = np.power(phi_e / k_w, 1.0 / b) / FTMIN_PER_MPH
    lb = length_to_breadth(u_eff_mph, fuel.max_lb)
    ecc = np.sqrt(np.maximum(lb ** 2 - 1.0, 0.0)) / lb

    out = np.empty((8,) + r_head.shape, dtype=float)
    for d in range(8):
        cos_t = DIR_EAST[d] * h_east + DIR_NORTH[d] * h_north
        out[d] = r_head * (1.0 - ecc) / (1.0 - ecc * cos_t)
    return out


def canopy_waf(fuel: FuelBed, shelter):
    """Wind adjustment factor under a given share of tree canopy: open value with none, sheltered value with full."""
    return fuel.waf * (1.0 - (1.0 - fuel.canopy_waf_ratio) * np.clip(shelter, 0.0, 1.0))


def head_rate(density, moisture, wind_speed_ms, fuel: FuelBed, tan_slope: float = 0.0, shelter: float = 0.0) -> float:
    """Head-fire spread rate (m/min) when wind and upslope point the same way. Used by tests and docs."""
    k_w, b = wind_coefficients(fuel)
    u_mid = float(canopy_waf(fuel, shelter)) * wind_speed_ms * FT_PER_M * 60.0
    phi = k_w * u_mid ** b + slope_coefficient(fuel) * tan_slope ** 2
    r0 = fuel.r_ref * density ** fuel.density_exp * float(moisture_damping(moisture, fuel.m_ext))
    return float(r0 * (1.0 + phi))


def shift(arr: np.ndarray, d: int, fill) -> np.ndarray:
    """Value of `arr` one cell BACK along direction d (the cell fire would come from).

    out[r, c] = arr[r - d_row, c - d_col], or `fill` where that cell is off the grid.
    The directions are ordered clockwise, so the opposite of d is (d + 4) % 8.
    """
    h, w = arr.shape
    dr, dc = int(DIRS[d][0]), int(DIRS[d][1])
    out = np.full_like(arr, fill)
    out[max(dr, 0) : h + min(dr, 0), max(dc, 0) : w + min(dc, 0)] = \
        arr[max(-dr, 0) : h + min(-dr, 0), max(-dc, 0) : w + min(-dc, 0)]
    return out


def edge_times(r_dir: np.ndarray, cell_m: float) -> np.ndarray:
    """Minutes for fire to travel from a neighbouring cell into each cell. Shape (8, H, W).

    te[d][r, c] is the travel time along direction d from the source cell (r - d_row, c - d_col)
    into (r, c): half the distance at the source cell's rate, half at the target cell's rate.
    Infinite where either cell cannot burn or the source is off the grid.
    """
    te = np.full_like(r_dir, np.inf)
    for d in range(8):
        r_tgt = r_dir[d]
        r_src = shift(r_tgt, d, 0.0)
        ok = (r_tgt > 0) & (r_src > 0)
        dist = cell_m * DIST_FACTOR[d]
        t = 0.5 * dist * (1.0 / np.where(ok, r_src, 1.0) + 1.0 / np.where(ok, r_tgt, 1.0))
        te[d] = np.where(ok, t, np.inf)
    return te
