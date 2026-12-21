"""Offline Blackout dispatch. Use one Dispatcher per scenario, in checkpoint order.

Only the supplied resource constraints, current probabilities and terrain enter this
policy. Assumptions and the assignment objective are in docs/BLACKOUT_DISPATCH.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re

import numpy as np
import pandas as pd
from scipy.ndimage import maximum_filter, uniform_filter
from scipy.optimize import linear_sum_assignment
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

SIDE, CELL_M, DT = 64, 100, 10
N = SIDE * SIDE


def _cell(i):
    return f"C{i:04d}"


@dataclass
class _Unit:
    name: str
    pos: int
    speed: float
    capacity: int
    rest: int
    load: int
    ready: int = 0
    # Absolute simulation step, reached cell, whether a treatment has finished.
    schedule: list[tuple[int, int, bool]] = field(default_factory=list)

    def advance(self, now, treated):
        for when, cell, work in self.schedule:
            if when > now:
                break
            self.pos = cell
            if work:
                treated[cell] = True
                self.load -= 1
                if not self.load:
                    self.ready = when + self.rest
        self.schedule.clear()  # future work is reconsidered from the new observations
        if not self.load and now >= self.ready:
            self.load = self.capacity


def _graph(safe):
    """Eight-way movement in metres. No diagonal shortcut through a blocked corner."""
    grid = np.arange(N).reshape(SIDE, SIDE)
    edges = []
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = grid[:SIDE-dr, max(0, -dc):SIDE-max(0, dc)].ravel()
        b = a + dr * SIDE + dc
        valid = safe[a] & safe[b]
        if dr and dc:
            valid &= safe[a + dc] & safe[a + dr * SIDE]
        edges.append((a[valid], b[valid], np.full(valid.sum(), CELL_M * math.hypot(dr, dc))))
    src, dst, weight = (np.concatenate(items) for items in zip(*edges))
    graph = csr_matrix((weight, (src, dst)), shape=(N, N))
    return graph + graph.T


def after_finish(soon, later, finish):
    """Probability of first spread *after* work and by step six.

    Interpolate cumulative probability linearly within each 30-minute bin.
    The simulator advances the fire before recording work at the same tick.
    """
    early = soon * np.clip((3 - finish) / 3, 0, 1)
    late = np.maximum(0, later - soon) * np.clip((6 - finish) / 3, 0, 1)
    return early + late


class Dispatcher:
    """Maximise spread priority jointly, then extend each assigned line one cell per round."""

    def __init__(self, resources: pd.DataFrame, *, policy="legacy"):
        if policy not in ("legacy", "arrival", "front"):
            raise ValueError("Unknown dispatch policy")
        self.policy = policy
        self.units = []
        if resources.empty or resources["unit_id"].duplicated().any() or resources["unit_id"].isna().any():
            raise ValueError("Expected a nonempty fleet with distinct unit IDs")
        for u in resources.sort_values("unit_id").itertuples():
            if not re.fullmatch(r"C[0-9]{4}", str(u.start_cell)) or int(u.start_cell[1:]) >= N:
                raise ValueError("Invalid start_cell")
            speed, cap, rest = map(float, (u.speed_m_per_min, u.capacity_cells, u.cooldown_min))
            if not np.isfinite([speed, cap, rest]).all() or speed <= 0 or not cap.is_integer() or cap < 1 or rest < 0:
                raise ValueError("Invalid speed, capacity or cooldown")
            self.units.append(_Unit(str(u.unit_id), int(u.start_cell[1:]), speed, int(cap), math.ceil(rest / DT), int(cap)))
        self.treated = np.zeros(N, bool)
        self.last = -1

    def plan(self, cutoff_step: int, probabilities: np.ndarray, burnable: np.ndarray) -> list[dict]:
        """Assign up to 60 minutes of work and return the current order for each unit."""
        if not isinstance(cutoff_step, (int, np.integer)) or cutoff_step <= self.last:
            raise ValueError("Checkpoints must be nonnegative steps in strictly increasing order")
        p = np.asarray(probabilities, float)
        land = np.asarray(burnable, bool)
        if p.shape != (4, SIDE, SIDE) or land.shape != (SIDE, SIDE):
            raise ValueError("Expected four probability maps and one burnable mask on a 64 by 64 grid")
        if not (np.isfinite(p).all() and p.min() >= 0 and p.max() <= 1):
            raise ValueError("Probabilities must be finite and in [0, 1]")
        now = int(cutoff_step)
        self.last = now
        for u in self.units:
            u.advance(now, self.treated)
        burning, affected, soon, later = p.reshape(4, N)
        safe = land.ravel() & (burning < .2) & (affected < .5)
        graph = _graph(safe)
        available = safe & ~self.treated & (later > 0)
        uncertainty = 4 * later * (1 - later)
        weight = (1 - affected) * (1 - burning) * (1 + .25 * uncertainty)
        if self.policy == "front":
            # Prefer a band of threatened cells to an isolated high value. No
            # location, observed fire or packet outside the current maps enters.
            support = uniform_filter(later.reshape(land.shape), size=3, mode="constant")
            weight *= 1 + support.ravel()
            # A loaded crew may stop along its checked path back if the whole
            # two-cell neighbourhood has low cumulative exposure by minute 60.
            exposure = (affected + later).reshape(land.shape)
            staging = maximum_filter(exposure, size=5, mode="nearest").ravel() < .2
        rows, routes = [], [[] for _ in self.units]
        for u in self.units:
            rows.append(dict(unit_id=u.name, start_cell=_cell(u.pos), target_cell=None, eta_min=None,
                             action="hold", load_cells=u.load, cooldown_left_min=max(0, u.ready - now) * DT,
                             line_cells=0, finish_min=None, priority=0., spread_30=None, spread_60=None,
                             uncertainty=None, route="", reason="cooldown" if not u.load else
                             "review_position" if not safe[u.pos] else "no_reachable_priority"))
        active = [i for i, u in enumerate(self.units) if u.load and safe[u.pos]]
        home_paths = {}
        while active and available.any():
            # Each additional job must touch the previous one. The first may be anywhere reachable.
            first = not routes[active[0]]
            starts = [self.units[i].pos if first else routes[i][-1] for i in active]
            elapsed = np.array([rows[i]["finish_min"] or 0 for i in active])[:, None] // DT
            speed = np.array([self.units[i].speed for i in active])[:, None]
            dist, pred = dijkstra(graph, indices=starts, return_predecessors=True,
                                  limit=np.inf if first else CELL_M * math.sqrt(2) + 1e-8)
            if first:
                home_paths = {i: (dist[k], pred[k]) for k, i in enumerate(active)}
            arrival = elapsed + np.ceil(dist / (speed * DT))
            finish = arrival + 1
            if self.policy in ("arrival", "front"):
                risk = after_finish(soon, later, finish)
                if self.policy == "front":
                    # Compare expected exposure per remaining ten-minute interval.
                    # At or beyond minute 60, after_finish is already zero.
                    risk /= np.maximum(1, 6 - finish)
            else:  # Preserve the published forecast-only comparison.
                risk = np.where(finish <= 3, later + .5 * soon, np.maximum(0, later - soon))
            scores = np.where(available & (finish <= 6), weight * risk / (1 + .05 * arrival), 0.)
            extend = []
            for k, cell in zip(*linear_sum_assignment(scores, maximize=True)):
                cell = int(cell)
                if scores[k, cell] <= 0:
                    continue
                i = active[k]
                u, row = self.units[i], rows[i]
                eta, end = int(arrival[k, cell]), int(finish[k, cell])
                if first:
                    row.update(action="build_line", target_cell=_cell(cell), eta_min=eta * DT,
                               spread_30=float(soon[cell]), spread_60=float(later[cell]),
                               uncertainty=float(uncertainty[cell]), reason="forecast_spread")
                # Reconstruct the path so an early checkpoint cannot teleport a moving unit.
                path, node = [], cell
                while node != starts[k]:
                    path.append((now + int(arrival[k, node]), node, False))
                    node = int(pred[k, node])
                u.schedule.extend(reversed(path))
                u.schedule.append((now + end, cell, True))
                available[cell] = False
                routes[i].append(cell)
                row.update(line_cells=len(routes[i]), finish_min=end * DT,
                           route=" ".join(map(_cell, routes[i])), priority=row["priority"] + float(scores[k, cell]))
                if end < 6 and len(routes[i]) < u.load:
                    extend.append(i)
            active = extend
        # Return to staging after the last treatment. The first shortest-path tree is
        # rooted at the unit's start, so following predecessors gives a checked way back.
        for i, route in enumerate(routes):
            if not route:
                continue
            u = self.units[i]
            distances, previous = home_paths[i]
            end, node, _ = u.schedule[-1]
            depart = end + (u.rest if len(route) == u.load else 0)
            length = distances[node]
            while node != u.pos:
                node = int(previous[node])
                steps = math.ceil((length - distances[node]) / (u.speed * DT) - 1e-10)
                u.schedule.append((depart + steps, node, False))
                if self.policy == "front" and len(route) < u.load and staging[node]:
                    break
        return rows


def timing_review(scenario, step, probabilities, dispatch):
    """Audit scheduled work only. Never consume future packets or labels."""
    _, affected, soon, later = probabilities.reshape(4, N)
    jobs = [(u.name, cell, when-step) for u in dispatch.units
            for when, cell, work in u.schedule if work]
    rows = []
    for unit, cell, finish in jobs:
        post = float(after_finish(soon[cell], later[cell], finish))
        rows.append(dict(scenario_id=scenario, cutoff_step=step, unit_id=unit,
                         cell_id=_cell(cell), finish_min=finish*DT, at_horizon=finish == 6,
                         affected_by_finish=float(affected[cell]+later[cell]-post),
                         spread_after_finish=post))
    return rows
