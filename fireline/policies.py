"""Baseline strategies. Ours lives in fireline/mincut.py.

NearestFlame is the simple reactive response. The three below it are what a planner should also have
to beat: going for the head of the fire, ringing what is worth most, and building line ahead of the
fire one cell at a time with no joint plan.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from .env import FirelineEnv, Order
from .forecast import arrival_times


class NoIntervention:
    name = "no intervention"

    def reset(self, env: FirelineEnv) -> None:
        pass

    def act(self, env: FirelineEnv) -> dict:
        return {}


class NearestFlame:
    """Reactive direct attack: every unit goes to the closest burning edge cell it is able to
    put out (fire that is too intense for it is skipped) and extinguishes it."""
    name = "nearest flame"

    def reset(self, env: FirelineEnv) -> None:
        pass

    def act(self, env: FirelineEnv) -> dict:
        front = env.front
        orders: dict = {}
        taken_cells: set = set()
        for u in env.units:
            if u.cooldown > 0:
                continue
            cells = np.argwhere(front & (env.front_rate <= u.spec.attack_max_rate))
            if len(cells) == 0:
                continue
            taken = np.array([(int(a), int(b)) in taken_cells for a, b in cells])
            cost = env.approach(u.uid)[cells[:, 0], cells[:, 1]]
            free = np.where(taken, np.inf, cost)
            pick = int(np.argmin(free if np.isfinite(free).any() else cost))
            if not np.isfinite(cost[pick]):
                continue
            target = (int(cells[pick, 0]), int(cells[pick, 1]))
            taken_cells.add(target)
            # an aircraft with two drops also hits the next closest burning edge cell beside it
            near = [tuple(int(v) for v in c) for c in cells
                    if 0 < max(abs(c[0] - target[0]), abs(c[1] - target[1])) <= 1]
            orders[u.uid] = Order(target, True, tuple(near[: max(u.spec.actions_per_step - 1, 0)]))
        return orders


def _beside(cells: np.ndarray, target: tuple, n: int) -> tuple:
    """Up to n of the given cells that touch the target: the second drop of an aircraft."""
    near = [tuple(int(v) for v in c) for c in cells if 0 < max(abs(c[0] - target[0]), abs(c[1] - target[1])) <= 1]
    return tuple(near[: max(n, 0)])


def _idle_units_attack(env: FirelineEnv, orders: dict) -> dict:
    """Units a strategy found nothing for attack the nearest flame, so that nobody stands idle."""
    for uid, order in NearestFlame().act(env).items():
        orders.setdefault(uid, order)
    return orders


def _minutes_to_reach(env: FirelineEnv, u) -> np.ndarray:
    """Whole steps of travel, in minutes, before the unit can act on each cell."""
    return np.ceil(env.approach(u.uid) / u.spec.speed) * env.grid.dt_min


class HeadAttack:
    """Go for the head. Every unit attacks, among the burning edge cells it is able to put out, those
    pushing fastest into unburned ground (within a quarter of the fastest), nearest first."""
    name = "head attack"

    def reset(self, env: FirelineEnv) -> None:
        pass

    def act(self, env: FirelineEnv) -> dict:
        orders: dict = {}
        taken: set = set()
        for u in env.units:
            if u.cooldown > 0:
                continue
            cells = np.argwhere(env.front & (env.front_rate <= u.spec.attack_max_rate))
            if len(cells) == 0:
                continue
            rate = env.front_rate[cells[:, 0], cells[:, 1]]
            cost = env.approach(u.uid)[cells[:, 0], cells[:, 1]]
            head = (rate >= 0.75 * rate.max()) & np.isfinite(cost)
            free = head & ~np.array([(int(a), int(b)) in taken for a, b in cells])
            pool = free if free.any() else head
            if not pool.any():
                continue
            pick = int(np.argmin(np.where(pool, cost, np.inf)))
            target = (int(cells[pick, 0]), int(cells[pick, 1]))
            taken.add(target)
            orders[u.uid] = Order(target, True, _beside(cells, target, u.spec.actions_per_step - 1))
        return orders


class ProtectValues:
    """Point protection. When the fire is within two hours of a valuable place, ring that place with
    control line, two cells out; when the ring is closed, go on to the next threatened place. Otherwise,
    and for any unit that cannot reach an open ring cell before the fire does, attack the nearest flame.

    "Valuable" is a cell worth at least halfway between the ordinary cell and the most valuable one.
    Without the two-hour limit this response spends the whole day ringing far-off places while the fire
    grows, and loses more of what it is protecting than plain attack does. We tried that first.
    """
    name = "protect values"

    def __init__(self, ring: int = 2, margin_min: float = 10.0, horizon_min: float = 120.0) -> None:
        self.ring, self.margin_min, self.horizon_min = ring, margin_min, horizon_min

    def reset(self, env: FirelineEnv) -> None:
        land = env.sc.land
        ordinary = float(np.median(land.value[land.burnable])) if land.burnable.any() else 0.0
        top = float(land.value.max())
        self.assets = (land.value >= ordinary + 0.5 * (top - ordinary)) & (top > ordinary)
        self.groups, _ = ndimage.label(self.assets, structure=np.ones((3, 3)))

    def act(self, env: FirelineEnv) -> dict:
        sim = env.sim
        orders: dict = {}
        arrive = arrival_times(sim, env.te)
        at_risk = self.assets & ~sim.burned & (arrive <= self.horizon_min)
        if at_risk.any():
            first = np.unravel_index(int(np.argmin(np.where(at_risk, arrive, np.inf))), arrive.shape)
            place = self.groups == self.groups[first]
            square = np.ones((3, 3), dtype=bool)
            ring = (ndimage.binary_dilation(place, square, iterations=self.ring)
                    & ~ndimage.binary_dilation(place, square, iterations=self.ring - 1))
            todo = ring & sim.land.burnable & ~sim.treated & ~sim.burned
            taken = np.zeros_like(todo)
            for u in env.units:
                if u.cooldown > 0:
                    continue
                ok = todo & ~taken & (arrive >= _minutes_to_reach(env, u) + self.margin_min)
                if not ok.any():
                    continue
                target = np.unravel_index(int(np.argmin(np.where(ok, arrive, np.inf))), arrive.shape)
                target = (int(target[0]), int(target[1]))
                extra = _beside(np.argwhere(ok), target, u.spec.actions_per_step - 1)
                for cell in (target, *extra):
                    taken[cell] = True
                orders[u.uid] = Order(target, True, extra)
        return _idle_units_attack(env, orders)


class GreedyLine:
    """Line ahead of the fire with no plan. Each unit, for itself, builds control line on the cell the fire
    is forecast to reach soonest among those it can get to first. One cell at a time: nothing checks
    that the cells will ever join into a line that closes. This is the cheap version of our own idea."""
    name = "greedy line"

    def __init__(self, margin_min: float = 10.0) -> None:
        self.margin_min = margin_min

    def reset(self, env: FirelineEnv) -> None:
        pass

    def act(self, env: FirelineEnv) -> dict:
        sim = env.sim
        orders: dict = {}
        arrive = arrival_times(sim, env.te)
        todo = sim.land.burnable & ~sim.treated & ~sim.burned & np.isfinite(arrive)
        taken = np.zeros_like(todo)
        for u in env.units:
            if u.cooldown > 0:
                continue
            ok = todo & ~taken & (arrive >= _minutes_to_reach(env, u) + self.margin_min)
            if not ok.any():
                continue
            target = np.unravel_index(int(np.argmin(np.where(ok, arrive, np.inf))), arrive.shape)
            target = (int(target[0]), int(target[1]))
            extra = _beside(np.argwhere(ok), target, u.spec.actions_per_step - 1)
            for cell in (target, *extra):
                taken[cell] = True
            orders[u.uid] = Order(target, True, extra)
        return _idle_units_attack(env, orders)


BASELINES = (NearestFlame, HeadAttack, ProtectValues, GreedyLine)