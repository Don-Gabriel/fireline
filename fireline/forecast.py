"""Fire forecasting: when will the fire reach each cell if conditions stay as they are?

The forecast is a shortest-travel-time problem on the grid graph (Dijkstra), solved with
scipy's compiled solver so that it is fast enough to run inside the planner many times.
An ensemble version perturbs the wind to express forecast uncertainty.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from .physics import DIRS, shift
from .sim import FireSim


def spread_graph(te: np.ndarray) -> csr_matrix:
    """Directed graph: edge source -> target weighted by travel minutes."""
    _, h, w = te.shape
    n = h * w
    rows, cols, vals = [], [], []
    idx = np.arange(n).reshape(h, w)
    for d, (dr, dc) in enumerate(DIRS):
        ok = np.isfinite(te[d])
        tgt = idx[ok]
        rows.append(tgt - (int(dr) * w + int(dc)))
        cols.append(tgt)
        vals.append(te[d][ok])
    return csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))


def arrival_times(sim: FireSim, te: np.ndarray | None = None) -> np.ndarray:
    """Minutes from now until fire reaches each cell. 0 where already burned, inf where it never arrives.

    Ignores partial progress already made along edges, so it is never earlier than the truth
    by more than one cell crossing.
    """
    te = sim.edge_times() if te is None else te
    shape = sim.ign.shape
    out = np.full(shape, np.inf)
    sources = np.flatnonzero(sim.active)
    dead = sim.burned & ~sim.active                 # extinguished cells pass no fire onward
    if dead.any():
        te = te.copy()
        for d in range(8):
            te[d][shift(dead, d, False)] = np.inf
    if sources.size:
        dist = dijkstra(spread_graph(te), directed=True, indices=sources, min_only=True)
        out = dist.reshape(shape)
    out[sim.burned] = 0.0
    return out


def ensemble_arrival(sim: FireSim, members: int, rng: np.random.Generator, *, dir_sd_deg: float = 15.0,
                     speed_cv: float = 0.2) -> np.ndarray:
    """Arrival-time fields under perturbed wind. Shape (members, H, W). Member 0 is unperturbed."""
    ws, wf, _ = sim.weather.at(sim.step_index)
    fields = [arrival_times(sim)]
    for _ in range(max(members - 1, 0)):
        speed = max(ws * (1.0 + speed_cv * rng.standard_normal()), 0.0)
        direction = wf + dir_sd_deg * rng.standard_normal()
        fields.append(arrival_times(sim, sim.edge_times(wind_speed=speed, wind_from=direction)))
    return np.stack(fields)


def early_arrival(fields: np.ndarray, q: float = 0.2) -> np.ndarray:
    """A cautious arrival time: the q-quantile across the ensemble (earlier than most members)."""
    capped = np.where(np.isfinite(fields), fields, 1e12)
    out = np.quantile(capped, q, axis=0, method="lower")
    return np.where(out >= 1e11, np.inf, out)


def burn_probability(fields: np.ndarray, within_min: float) -> np.ndarray:
    """Share of ensemble members in which each cell burns within the given time."""
    return (fields <= within_min).mean(axis=0)
