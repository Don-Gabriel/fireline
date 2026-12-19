"""Baseline strategies. Ours lives in fireline/mincut.py."""
from __future__ import annotations

import numpy as np

from .env import FirelineEnv, Order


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
