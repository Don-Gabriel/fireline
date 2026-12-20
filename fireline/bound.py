"""A floor under every possible plan: the area that burns before any unit could have changed anything.

The fire is the same under every plan until the first moment an action takes effect. An action on a cell
takes effect when the unit has got there and the fire has too: a line built ahead of the fire changes
nothing until the fire would have reached it, and a flame can only be put out once it is burning. So take
the fire with nobody acting, and for every cell the later of two times: when the fire reaches it, and when
the quickest unit could first act on it. The earliest such time over all cells is the first moment any plan
can differ from doing nothing. Every cell that burns before then burns under every plan.

Everything here leans the same way: units are given the benefit of every doubt (flames never block the way,
no unit is delayed or withdrawn, a helicopter never waits for water, every fire is weak enough to attack),
so the floor is never above what a real plan could reach. It is a floor, not the best plan: the best plan
burns at least this much and usually more.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from .env import FirelineEnv, Scenario
from .physics import shift
from .policies import NoIntervention


def first_action_step(env: FirelineEnv) -> np.ndarray:
    """For every cell, the first step at which some unit could act on it, as the units stand in `env`.

    A unit acts on a cell from the cell itself or a neighbour. In one step it first moves, then acts, so a
    unit that needs k steps of travel acts in its k-th step. Travel is counted on ground with no fire on it.
    """
    g, sc = env.grid, env.sc
    h, w = g.shape
    start = max(int(sc.dispatch_delay), int(env.sim.step_index))
    best = np.full((h, w), np.inf)
    rr, cc = np.mgrid[0:h, 0:w]
    ok = sc.land.passable.ravel()
    for u in env.units:
        if u.spec.air:
            # It stops within one cell of the target and its position is rounded to a whole cell, which can
            # gain it up to 0.71 of a cell each step. Both are given to it in full.
            need = np.maximum(np.hypot(rr - u.pos[0], cc - u.pos[1]) - 1.5, 0.0)
            moves = np.ceil(need / (u.spec.speed + 0.75) - 1e-9)
        else:
            here = u.pos[0] * w + u.pos[1]
            keep = (ok[env._src] | (env._src == here)) & (ok[env._dst] | (env._dst == here))
            graph = csr_matrix((env._cost[u.spec.speed][keep], (env._src[keep], env._dst[keep])), shape=(h * w, h * w))
            d = dijkstra(graph, directed=True, indices=here).reshape(h, w)
            need = d.copy()
            for k in range(8):
                np.minimum(need, shift(d, k, np.inf), out=need)
            moves = np.ceil((need - u.credit - 1e-6) / u.spec.speed)       # movement left over from the last step counts
        np.minimum(best, start + np.maximum(moves - 1.0, 0.0), out=best)
    return best


def floor(sc: Scenario) -> dict:
    """The least any plan can burn on this fire, with what sets it.

    Returns cells and hectares that burn under every plan, the minute after which plans can first differ,
    and for comparison the area already burned when the units are allowed to set out.
    """
    quiet = FirelineEnv(sc)
    act = first_action_step(quiet)                             # before anything has burned: no flame in the way
    quiet.run(NoIntervention())
    g = quiet.grid
    ign = quiet.sim.ign                                        # minute each cell catches fire if nobody acts
    effect = np.maximum(ign, act * g.dt_min)                   # inf where the fire never comes or no unit can
    first = float(effect.min())
    cells = int((ign < first).sum()) if np.isfinite(first) else int(np.isfinite(ign).sum())
    at_dispatch = int((ign <= sc.dispatch_delay * g.dt_min).sum())
    return {"floor_cells": cells, "floor_ha": cells * g.cell_ha, "first_effect_min": first,
            "at_dispatch_ha": at_dispatch * g.cell_ha, "nobody_acts_ha": int(np.isfinite(ign).sum()) * g.cell_ha}
