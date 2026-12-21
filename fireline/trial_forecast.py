"""Experimental terrain forecast for the live exercise, separate from the ZIP entry.

Reconstruct a directional travel-time field using the declared ignition, terrain
and arrived observations. Never accept a simulator state, seed or true rate.
"""
import numpy as np
from scipy.sparse.csgraph import dijkstra
from scipy.special import ndtr, softmax

from . import blackout as b
from .config import FuelBed
from .forecast import spread_graph
from .physics import canopy_waf, directional_spread, edge_times


def _graph(land, vector):
    u, v = vector
    fuel = FuelBed()
    rates = directional_spread(
        density=land.density, moisture=np.maximum(0, land.moisture - .03),
        burnable=land.burnable, tan_slope=land.tan_slope,
        up_east=land.up_east, up_north=land.up_north,
        wind_speed_ms=np.hypot(u, v), wind_from_deg=np.degrees(np.arctan2(-u, -v)),
        fuel=fuel, waf=None if land.shelter is None else canopy_waf(fuel, land.shelter))
    return spread_graph(edge_times(rates, land.grid.cell_m))


def _regimes(vectors):
    """Estimate one change point from station reports, with three steps on each side."""
    full = np.mean(vectors, axis=0)
    cuts = np.arange(3, len(vectors)-2)
    if not len(cuts):
        return full, None, None
    total = np.cumsum(vectors, axis=0)
    left = total[cuts-1] / cuts[:, None]
    right = (total[-1] - total[cuts-1]) / (len(vectors) - cuts[:, None])
    contrast = np.linalg.norm(left - right, axis=1)
    best = int(np.argmax(cuts * (len(vectors)-cuts) * contrast**2))
    if contrast[best] < 4:
        return full, None, None
    return left[best], right[best], int(cuts[best])


def estimate(inputs, land, ignition, step):
    wind = b.available(inputs["weather_packets"], "TRIAL", step)
    history, count = b.wind_history(wind, step)
    if not count or wind.event_step.max() < step - 6:
        return None
    history = history[:, :2].copy()
    # First observations can arrive late. Fill only from this checkpoint's history.
    valid = np.flatnonzero(np.linalg.norm(history, axis=1))
    if valid.size:
        history[:valid[0]] = history[valid[0]]
    first, second, change = _regimes(history)
    travel = dijkstra(_graph(land, first), indices=ignition)
    # Evaluate a fixed log-spaced range without knowing the simulator multiplier.
    speeds = np.geomspace(.65, 5., 15)
    times = travel[None, :] / speeds[:, None]
    if change is not None:
        graph = _graph(land, second)
        for speed, arrival in zip(speeds, times):
            reached = arrival <= 10*change
            after = dijkstra(graph, indices=np.flatnonzero(reached), min_only=True)
            arrival[~reached] = 10*change + after[~reached] / speed

    packets = b.available(inputs["thermal_packets"], "TRIAL", step)
    heat, _ = b.thermal(packets, inputs["sensor_sources"].source_id)
    # Compare predicted flame bands with noisy measurements at their event times.
    # Distinct sources and successive samples can be correlated, so temper the evidence.
    y, x = divmod(heat.idx.to_numpy(int), 64)
    lag = 10 * heat.event_step.to_numpy() - times[:, (63-y)*64+x]
    hot = .05 + .8 * (ndtr(lag/16.) - ndtr((lag-30)/16.))
    likelihood = np.where(heat.heat.to_numpy() > .56, hot, 1-hot)
    log_evidence = (np.log(likelihood) * heat.weight.to_numpy()).sum(axis=1)
    weights = softmax(.45 * log_evidence)

    def cdf(horizon):
        width = max(12., step * .7)
        p = ndtr((10*(step + horizon) - times) / width)
        return np.clip((p * weights[:, None]).sum(axis=0), 0., 1.)

    now = cdf(0)
    prob = np.stack([now - cdf(-3), now, cdf(3) - now, cdf(6) - now])
    prob[:, ignition] = (0., 1., 0., 0.)
    return (prob.reshape(4, 64, 64) * land.burnable)[:, ::-1]
