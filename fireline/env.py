"""Firefighting units and the environment that moves them against the fire.

Every strategy (baseline or ours) acts through the same interface: once per 10-minute step it
gives each unit an Order, the environment moves the unit, applies the action, then advances
the fire. Unit numbers below are PLACEHOLDERS until the organisers publish the real rules.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from .config import FuelBed, Spotting
from .landscape import Landscape, Weather
from .forecast import arrival_times
from .physics import DIRS, DIST_FACTOR, edge_times, shift
from .sim import FireSim


@dataclass(frozen=True)
class UnitSpec:
    kind: str
    speed: float                    # cells per step
    capacity: int                   # actions before a cooldown is forced
    cooldown_steps: int
    actions_per_step: int = 1
    air: bool = False               # flies straight, ignores terrain and flames
    move_in_cooldown: bool = True   # a resting crew can still walk; a refilling aircraft is away
    # Direct attack only works on fire that is not too intense. Intensity is proportional to
    # spread rate (Byram), so the limit is the fastest spread rate (m/min) a unit can put out.
    attack_max_rate: float = 1.5


CREW = UnitSpec("crew", speed=3.0, capacity=12, cooldown_steps=2, attack_max_rate=1.5)
HELI = UnitSpec("heli", speed=15.0, capacity=2, cooldown_steps=4, actions_per_step=2, air=True,
                move_in_cooldown=False, attack_max_rate=4.0)
CONTAINED_TOL_CELLS = 20            # "contained" = fire can reach at most this many more cells, ever


@dataclass
class Unit:
    uid: int
    spec: UnitSpec
    pos: tuple[int, int]
    load: int
    cooldown: int = 0
    held: int = 0                   # steps for which the unit can neither move nor act (delayed, or still on its way in)
    credit: float = 0.0             # unused movement carried to the next step
    travelled: float = 0.0          # cells
    actions: int = 0
    burnovers: int = 0


@dataclass
class Order:
    target: tuple[int, int]
    treat: bool = True              # True: get within one cell and act on it. False: just go there.
    extra: tuple = ()               # more cells to act on in the same step if capacity allows


@dataclass
class Scenario:
    name: str
    land: Landscape
    weather: Weather
    ignitions: list
    units: list                     # [(UnitSpec, (row, col)), ...]
    steps: int = 72
    dispatch_delay: int = 0         # steps before units are allowed to act (detection + call-out)
    fuel: FuelBed = field(default_factory=FuelBed)
    events: list = field(default_factory=list)   # [(step, "ignite", (r, c)) | (step, "lose_unit", uid) | (step, "hold_unit", (uid, steps))]
    spotting: Spotting | None = None             # ember spotting on or off
    seed: int = 0                                # fixes the ember random numbers


# Ground crews walk where there is no road and drive where there is one. ASSUMPTIONS: speeds on hill roads.
ROAD_KMH = {1: 10.0, 2: 20.0, 3: 30.0}          # track or path, minor road, main road


def road_factor(land, spec: UnitSpec, grid) -> np.ndarray | None:
    """What it costs a ground unit to cross each cell, relative to walking it (1.0). None where no road is mapped."""
    road = getattr(land, "road", None)
    if road is None or not np.any(road):
        return None
    walk_kmh = spec.speed * grid.cell_m / grid.dt_min * 60.0 / 1000.0
    factor = np.ones(grid.shape)
    for kind, kmh in ROAD_KMH.items():
        factor[road == kind] = min(1.0, walk_kmh / kmh)
    return factor


def cheb(a, b) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class FirelineEnv:
    def __init__(self, sc: Scenario) -> None:
        self.sc = sc
        self.grid = sc.land.grid
        self.sim = FireSim(sc.land, sc.weather, sc.ignitions, sc.fuel, spotting=sc.spotting, seed=sc.seed)
        self.retreats = 0
        self.blocked_retreats = 0
        # Removing a unit ends its availability, not its contribution to the incident.
        self._retired_actions = self._retired_burnovers = 0
        self._retired_distance = 0.0
        self.driest = float("inf")
        self.remaining = self.grid.rows * self.grid.cols      # cells the fire could still reach; set each step
        self.units = [Unit(i, spec, tuple(pos), load=spec.capacity) for i, (spec, pos) in enumerate(sc.units)]
        h, w = self.grid.shape
        idx = np.arange(h * w).reshape(h, w)
        src, dst, length = [], [], []
        for d, (dr, dc) in enumerate(DIRS):
            ok = shift(np.ones((h, w), bool), d, False)        # cells that have a neighbour behind them
            dst.append(idx[ok])
            src.append(idx[ok] - (int(dr) * w + int(dc)))
            length.append(np.full(int(ok.sum()), DIST_FACTOR[d]))
        self._src, self._dst, self._len = map(np.concatenate, (src, dst, length))
        # A step along a road costs a ground unit less than its length. Without a road layer nothing changes.
        self._factor: dict[float, np.ndarray | None] = {}
        self._cost: dict[float, np.ndarray] = {}
        for spec in {u.spec for u in self.units if not u.spec.air}:
            f = road_factor(sc.land, spec, self.grid)
            self._factor[spec.speed] = f
            self._cost[spec.speed] = self._len if f is None else self._len * 0.5 * (f.ravel()[self._src] + f.ravel()[self._dst])
        self.last_spread_step = 0
        self.contained_step = None
        self.counts = {"line": 0, "extinguish": 0, "failed_attack": 0}
        self.track: list = []
        self.refresh()

    # ---- navigation --------------------------------------------------------------------------
    def refresh(self) -> None:
        """Recompute fire travel times and each unit's distance-to-everywhere for this step."""
        h, w = self.grid.shape
        rates = self.sim.rates()
        self.te = edge_times(rates, self.grid.cell_m)
        # How fast each burning edge cell is actually pushing into unburned ground (m/min).
        # The head of a fire scores high, its flanks and rear score low: that is what decides
        # whether a unit can attack it directly.
        edges = self.sim.spreading_edges(self.te)
        self.front_rate = np.zeros((h, w))
        for d in range(8):
            from_here = shift(edges[d], (d + 4) % 8, False)
            np.maximum(self.front_rate, np.where(from_here, rates[d], 0.0), out=self.front_rate)
        self.front = self.front_rate > 0
        self.spreading = bool(edges.any())
        self.dist: dict[int, np.ndarray] = {}
        self.pred: dict[int, np.ndarray] = {}
        ground = [u for u in self.units if not u.spec.air]
        if ground:
            ok = (~self.sim.flaming & self.sc.land.passable).ravel()
            starts = np.array([u.pos[0] * w + u.pos[1] for u in ground])
            # A stranded unit may leave. No unit may enter that unsafe start,
            # including as a shortcut through another crew's position.
            origins = ok.copy()
            origins[starts] = True
            keep = origins[self._src] & ok[self._dst]
            for speed in sorted({u.spec.speed for u in ground}):
                group = [u for u in ground if u.spec.speed == speed]
                graph = csr_matrix((self._cost[speed][keep], (self._src[keep], self._dst[keep])), shape=(h * w, h * w))
                dist, pred = dijkstra(graph, directed=True, indices=np.array([u.pos[0] * w + u.pos[1] for u in group]),
                                      return_predecessors=True)
                for k, u in enumerate(group):
                    self.dist[u.uid] = dist[k].reshape(h, w)
                    self.pred[u.uid] = pred[k]
        rr, cc = np.mgrid[0:h, 0:w]
        for u in self.units:
            if u.spec.air:
                self.dist[u.uid] = np.hypot(rr - u.pos[0], cc - u.pos[1])

    def approach(self, uid: int) -> np.ndarray:
        """Travel needed before the unit is within one cell of each target, in cells of walking.

        Divided by the unit's speed it is a time. Where roads are mapped it is shorter than the distance on the
        ground for a ground unit; route_cells gives that distance."""
        d = self.dist[uid]
        out = d.copy()
        for k in range(8):
            np.minimum(out, shift(d, k, np.inf), out=out)
        return out

    def route_cells(self, uid: int, target) -> float:
        """Length on the ground, in cells, of the way the unit would take to come within one cell of the target."""
        u = next(x for x in self.units if x.uid == uid)         # a unit's number is not its place in the list once one is withdrawn
        h, w = self.grid.shape
        d = self.dist[uid]
        r0, r1 = max(target[0] - 1, 0), min(target[0] + 2, h)
        c0, c1 = max(target[1] - 1, 0), min(target[1] + 2, w)
        window = d[r0:r1, c0:c1]
        if not np.isfinite(window).any():
            return float("inf")
        if u.spec.air:
            return float(window.min())
        way = self.route(uid, target)
        if not way:
            return float("inf")
        return float(sum(np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(way, way[1:])))

    def route(self, uid: int, target) -> list[tuple[int, int, float]]:
        """The way a ground unit would take to come within one cell of the target, from where it stands.

        Each cell comes with the travel still to go from there to the end, in cells of walking: divided by the
        unit's speed it is a time, and it is also the time to come back from the end to that cell. Empty when
        there is no way, and for a unit in the air."""
        u = next(x for x in self.units if x.uid == uid)
        if u.spec.air:
            return []
        h, w = self.grid.shape
        d = self.dist[uid]
        r0, r1 = max(target[0] - 1, 0), min(target[0] + 2, h)
        c0, c1 = max(target[1] - 1, 0), min(target[1] + 2, w)
        window = d[r0:r1, c0:c1]
        if not np.isfinite(window).any():
            return []
        k = np.unravel_index(np.argmin(window), window.shape)
        node, start, pred, nodes = (r0 + int(k[0])) * w + c0 + int(k[1]), u.pos[0] * w + u.pos[1], self.pred[uid], []
        total = float(d.ravel()[node])
        while True:
            nodes.append(node)
            if node == start:
                break
            node = int(pred[node])
            if node < 0:
                return []
        flat = d.ravel()
        return [(n // w, n % w, total - float(flat[n])) for n in reversed(nodes)]

    def _move(self, u: Unit, target, near: bool) -> None:
        if near and cheb(u.pos, target) <= 1:
            return
        budget = u.spec.speed + u.credit
        h, w = self.grid.shape
        if u.spec.air:
            vec = np.array(target, float) - np.array(u.pos, float)
            dist = float(np.hypot(*vec))
            go = min(max(dist - (1.0 if near else 0.0), 0.0), budget)
            new = tuple(int(round(v)) for v in np.array(u.pos) + vec / max(dist, 1e-9) * go)
            new = (min(max(new[0], 0), h - 1), min(max(new[1], 0), w - 1))
            u.travelled += float(np.hypot(new[0] - u.pos[0], new[1] - u.pos[1]))
            u.pos, u.credit = new, 0.0
            return
        d = self.dist[u.uid]
        goal = tuple(target)
        if near or not np.isfinite(d[goal]):
            r0, r1 = max(target[0] - 1, 0), min(target[0] + 2, h)
            c0, c1 = max(target[1] - 1, 0), min(target[1] + 2, w)
            window = d[r0:r1, c0:c1]
            if not np.isfinite(window).any():
                return
            k = np.unravel_index(np.argmin(window), window.shape)
            goal = (r0 + int(k[0]), c0 + int(k[1]))
        path, node, start = [], goal[0] * w + goal[1], u.pos[0] * w + u.pos[1]
        pred = self.pred[u.uid]
        while node != start:
            path.append(node)
            node = int(pred[node])
            if node < 0:
                return
        pos, used, covered, factor = u.pos, 0.0, 0.0, self._factor.get(u.spec.speed)
        for node in reversed(path):
            nxt = (node // w, node % w)
            step = float(np.hypot(nxt[0] - pos[0], nxt[1] - pos[1]))
            cost = step if factor is None else step * 0.5 * float(factor[pos] + factor[nxt])
            if used + cost > budget + 1e-9:
                break
            pos, used, covered = nxt, used + cost, covered + step
        u.travelled += covered                                  # the distance on the ground, not its cost
        u.credit = 0.0 if pos == goal else min(budget - used, 0.99)
        u.pos = pos

    def _escape(self, u: Unit, safe: np.ndarray, arrive: np.ndarray, budget: float) -> bool:
        """Search from the end of the ordinary move. Only the start may be unsafe."""
        if budget <= 0:
            return False
        n, w = safe.size, self.grid.cols
        start = u.pos[0] * w + u.pos[1]
        allowed = safe.ravel()
        keep = ((self._src == start) | allowed[self._src]) & allowed[self._dst]
        graph = csr_matrix((self._cost[u.spec.speed][keep], (self._src[keep], self._dst[keep])), shape=(n, n))
        cost, pred = dijkstra(graph, directed=True, indices=start, limit=budget + 1e-9, return_predecessors=True)
        choices = np.flatnonzero(allowed & np.isfinite(cost))
        if not choices.size:
            return False
        # Latest fire arrival, then least travel time, then row-major order.
        times = arrive.ravel()[choices]
        best = choices[times == times.max()]
        node = int(best[np.argmin(cost[best])])
        u.pos = divmod(node, w)
        while node != start:
            prev = int(pred[node])
            u.travelled += float(np.hypot(node // w - prev // w, node % w - prev % w))
            node = prev
        u.credit = 0.0
        return True

    def _retreat_from_fire(self) -> None:
        """Check spread after treatment, including sources whose visible flames have faded."""
        sim = self.sim
        ground = [u for u in self.units if not u.spec.air]
        if not ground or not sim.active.any():
            return
        ahead = sim.copy()
        ahead.spotting = None  # future ember draws are unavailable to crews
        ahead.step()
        threatened = sim.flaming | (ahead.burned & ~sim.burned)
        exposed = [u for u in ground if threatened[u.pos]]
        if not exposed:
            return
        arrive = arrival_times(sim, sim.edge_times())
        safe = self.sc.land.passable & ~threatened
        for u in exposed:
            if self._escape(u, safe, arrive, self._remaining_move[u.uid]):
                self.retreats += 1
            else:
                # Remain in place. Actual exposure is counted after the real fire step.
                self.blocked_retreats += 1

    def hold(self, uid: int, steps: int) -> None:
        """Keep a unit where it is for `steps` steps: it neither moves nor acts, and comes back with a full load.

        The hold is also written into the cooldown, which is what the planners read to know when a unit is free.
        """
        for u in self.units:
            if u.uid == uid and steps > 0:
                u.held = max(u.held, int(steps))
                u.cooldown = max(u.cooldown, int(steps))

    def apply(self, kind: str, payload) -> None:
        """Something reported from outside: a fire seen at a cell, a unit withdrawn, a unit delayed."""
        if kind == "ignite":
            if self.sim.ignite(payload):
                self.refresh()  # orders already issued must route around the new flame
        elif kind == "lose_unit":
            for u in self.units:
                if u.uid == payload:
                    self._retired_actions += u.actions
                    self._retired_distance += u.travelled
                    self._retired_burnovers += u.burnovers
                    self.units = [other for other in self.units if other.uid != payload]
                    break
        elif kind == "hold_unit":
            self.hold(*payload)

    # ---- one step ----------------------------------------------------------------------------
    def step(self, orders: dict) -> None:
        sim = self.sim
        for when, kind, payload in self.sc.events:
            if when == sim.step_index:
                self.apply(kind, payload)
        dispatched = sim.step_index >= self.sc.dispatch_delay
        if not dispatched:
            orders = {}
        # One walking-equivalent budget across both legs. Capture credit before
        # _move can clear it on reaching the requested destination.
        self._remaining_move = {
            u.uid: u.spec.speed + u.credit if dispatched and not u.held and
            (not u.cooldown or u.spec.move_in_cooldown) else 0.0
            for u in self.units if not u.spec.air
        }
        for u in self.units:
            o = orders.get(u.uid)
            if o is not None and u.held == 0 and (u.cooldown == 0 or u.spec.move_in_cooldown):
                self._move(u, o.target, o.treat)
                if not u.spec.air:
                    self._remaining_move[u.uid] -= float(self.dist[u.uid][u.pos])
        for u in self.units:
            o = orders.get(u.uid)
            if o is None or not o.treat or u.cooldown > 0:
                continue
            done = 0
            for cell in (o.target, *o.extra):
                if done >= u.spec.actions_per_step or u.load <= 0:
                    break
                if cheb(u.pos, cell) <= 1:
                    if sim.burned[cell] and sim.active[cell] and self.front_rate[cell] > u.spec.attack_max_rate:
                        self.counts["failed_attack"] += 1     # too intense for this unit: nothing happens
                        continue
                    what = sim.treat(cell)
                    if what:
                        self.counts[what] += 1
                        u.load -= 1
                        u.actions += 1
                        done += 1
        self._retreat_from_fire()
        sim.step()
        for u in self.units:
            if u.held > 0:
                u.held -= 1
            if u.cooldown > 0:
                u.cooldown -= 1
                if u.cooldown == 0:
                    u.load = u.spec.capacity
            elif u.load <= 0:
                u.cooldown = u.spec.cooldown_steps
            if not u.spec.air and sim.flaming[u.pos]:
                u.burnovers += 1
        self.refresh()
        if self.spreading:
            self.last_spread_step = sim.step_index
        # Containment is judged under the driest conditions seen so far, so a fire that merely
        # lies down in damp night air is not counted as contained.
        shift = sim.weather.at(sim.step_index)[2]
        self.driest = min(self.driest, shift)
        te_dry = self.te if shift <= self.driest + 1e-9 else sim.edge_times(moisture_shift=self.driest)
        self.remaining = int((np.isfinite(arrival_times(sim, te_dry)) & ~sim.burned).sum())
        if self.remaining <= CONTAINED_TOL_CELLS:
            if self.contained_step is None:
                self.contained_step = sim.step_index
        else:
            self.contained_step = None
        self.track.append([(u.uid, u.pos, u.load, u.cooldown) for u in self.units])

    def run(self, policy) -> dict:
        policy.reset(self)
        last_event = max([e[0] for e in self.sc.events], default=-1)
        while self.sim.step_index < self.sc.steps:
            # Stop once nothing more can burn even if the driest conditions seen so far return.
            # (A fire that only pauses in damp night air keeps the run going.)
            if self.sim.step_index > last_event and self.remaining == 0:
                break
            self.step(policy.act(self))
        return self.metrics()

    def metrics(self) -> dict:
        sim, g = self.sim, self.grid
        burned = sim.burned
        contained = self.contained_step is not None
        # Final footprint: what has burned, plus anything sealed inside the control line that
        # will still burn. For an uncontained fire this is only what burned before time ran out.
        te_dry = sim.edge_times(moisture_shift=self.driest) if np.isfinite(self.driest) else self.te
        doomed = np.isfinite(arrival_times(sim, te_dry)) & ~burned if contained else np.zeros_like(burned)
        final = burned | doomed
        travel_cells = self._retired_distance + sum(u.travelled for u in self.units)
        return {
            "burned_cells": int(burned.sum()),
            "burned_ha": float(burned.sum() * g.cell_ha),
            "final_ha": float(final.sum() * g.cell_ha),
            "value_lost": float(self.sc.land.value[final].sum()),
            "contained": bool(contained),
            "containment_min": float(self.contained_step * g.dt_min) if contained else float("nan"),
            "failed_attacks": int(self.counts["failed_attack"]),
            "travel_km": float(travel_cells * g.cell_m / 1000.0),
            "actions": int(self._retired_actions + sum(u.actions for u in self.units)),
            "line_cells": int(self.counts["line"]),
            "extinguished_cells": int(self.counts["extinguish"]),
            "burnovers": int(self._retired_burnovers + sum(u.burnovers for u in self.units)),
            "retreats": int(self.retreats),
            "blocked_retreats": int(self.blocked_retreats),
            "spot_fires": int(sim.spots),
            "steps_run": int(sim.step_index),
        }
