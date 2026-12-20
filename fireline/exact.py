"""The best plan there is, on cases small enough to try every plan.

A small case is a patch of fuel a few hundred metres across with one or two ground crews a short walk away.
A plan is what each crew treats and in what order: whenever a crew has nothing to do it is given one cell, any
cell that will burn if nothing more is done or any burning edge cell, or it is told to stop. It goes there by
the engine's own movement and treats the cell at the first step it can, exactly as every response does. The
search tries every such sequence of choices and keeps the one that burns least.

Three things let it finish without changing the answer:
  - a branch is dropped once it has already burned as much as the best plan found so far;
  - a branch is dropped when the fire, left alone from there, would burn that much before any crew could next
    change anything (the floor of fireline/bound.py, from where the branch stands);
  - a state reached a second time (same fire, same crews, same step) is not searched again.

What it is not: helicopters are left out, and so is ember spotting; the wind is steady. A crew is never told
to walk somewhere and wait. On a case this small that is no loss, but it is a limit of the search.
"""
from __future__ import annotations

import copy
from dataclasses import replace

import numpy as np

from . import bound
from .config import GridSpec
from .env import CREW, FirelineEnv, Order, Scenario
from .forecast import arrival_times
from .landscape import Landscape, Weather
from .mincut import MinCutContainment
from .policies import GreedyLine, NearestFlame, NoIntervention

CASES = 200                    # how many small cases the published figure uses
SIDE = 17                      # cells along one side of the map of a small case
NODE_LIMIT = 300               # decisions examined before a case is given up as unsolved
STOP = "stop"


def small_case(k: int) -> Scenario:
    """Case number k: always the same patch, wind, fire and crews for the same k."""
    rng = np.random.default_rng(70_000 + k)
    grid = GridSpec(rows=SIDE, cols=SIDE)
    s = grid.shape
    rows, cols = int(rng.integers(3, 7)), int(rng.integers(4, 9))               # the patch: 12 to 48 cells
    r0, c0 = (SIDE - rows) // 2, (SIDE - cols) // 2
    burnable = np.zeros(s, bool)
    burnable[r0:r0 + rows, c0:c0 + cols] = True
    for _ in range(int(rng.integers(0, 4))):                                    # a few bare cells inside it
        burnable[r0 + int(rng.integers(rows)), c0 + int(rng.integers(cols))] = False
    yy, xx = np.mgrid[0:SIDE, 0:SIDE]
    tilt = rng.uniform(-12.0, 12.0, 2)                                          # metres per cell: up to about 7 degrees
    land = Landscape(elevation=900.0 + tilt[0] * yy + tilt[1] * xx,
                     density=np.clip(rng.uniform(0.45, 0.9) + rng.uniform(-0.15, 0.15, s), 0.2, 1.0),
                     moisture=np.clip(rng.uniform(0.04, 0.09) + rng.uniform(-0.02, 0.02, s), 0.03, 0.2),
                     burnable=burnable, value=np.ones(s), passable=np.ones(s, bool), grid=grid, source="small case")
    cells = np.argwhere(burnable)
    fire = tuple(int(v) for v in cells[int(rng.integers(len(cells)))])
    n_crews = 1 + k % 2
    away = int(rng.integers(2, 6))                                              # cells from the patch to where the crews wait
    side = int(rng.integers(4))
    station = [(r0 - away, SIDE // 2), (r0 + rows - 1 + away, SIDE // 2), (SIDE // 2, c0 - away), (SIDE // 2, c0 + cols - 1 + away)][side]
    steps = 144
    return Scenario(name=f"small-{k}", land=land, weather=Weather.constant(steps, float(rng.uniform(2.0, 8.0)), float(rng.uniform(0.0, 360.0))),
                    ignitions=[fire], units=[(CREW, station)] * n_crews, steps=steps, dispatch_delay=int(rng.integers(2, 7)),
                    spotting=None, seed=k)


def clone(env: FirelineEnv) -> FirelineEnv:
    new = copy.copy(env)
    new.sim = env.sim.copy()
    new.units = [replace(u) for u in env.units]
    new.counts = dict(env.counts)
    new.track = []
    return new


def over(env: FirelineEnv) -> bool:
    return env.sim.step_index >= env.sc.steps or env.remaining == 0


def worth(env: FirelineEnv, spec, cell, reach: np.ndarray) -> bool:
    """Is treating this cell still something a plan could want?"""
    sim = env.sim
    if sim.treated[cell]:
        return False
    if sim.burned[cell]:                                       # a flame: only an edge the unit is able to put out
        return bool(sim.active[cell] and env.front[cell] and env.front_rate[cell] <= spec.attack_max_rate)
    return bool(np.isfinite(reach[cell]) and reach[cell] > 0)  # unburned: only if the fire would still get there


def run_out(env: FirelineEnv, targets: dict, cap: float = float("inf")) -> None:
    """Carry the present choices forward until a crew needs a new one, the fire is over, or `cap` cells have burned
    (a branch that has burned as much as the best plan found cannot beat it, so it need not be run to its end)."""
    start = env.sc.dispatch_delay
    while not over(env):
        if int(env.sim.burned.sum()) >= cap:
            return
        if env.sim.step_index >= start and any(t is None for t in targets.values()):
            return
        before = {u.uid: u.actions for u in env.units}
        env.step({uid: Order(t, True) for uid, t in targets.items() if t not in (None, STOP)})
        reach = arrival_times(env.sim, env.te)
        for u in env.units:
            t = targets[u.uid]
            if t not in (None, STOP) and (u.actions > before[u.uid] or not worth(env, u.spec, t, reach)):
                targets[u.uid] = None


def state_key(env: FirelineEnv, targets: dict) -> bytes:
    sim = env.sim
    live = (sim.frac * sim.can_burn[None]).round(9)            # progress into a treated cell no longer matters
    who = repr([(u.pos, u.load, u.cooldown, round(u.credit, 6), targets[u.uid]) for u in env.units]).encode()
    return b"|".join([str(sim.step_index).encode(), sim.ign.tobytes(), sim.active.tobytes(), sim.treated.tobytes(), live.tobytes(), who])


def floor_from_here(env: FirelineEnv) -> int:
    """Cells that burn whatever the crews do from now on: the floor, measured from this state."""
    quiet = clone(env)
    act = bound.first_action_step(quiet) * quiet.grid.dt_min
    first = float(np.maximum(quiet.sim.ign, act).min())
    # A cell that has not caught fire by minute t can only take effect after t, so once the clock has passed the
    # earliest effect found so far, nothing later can undercut it and the fire need not be run any further.
    while not over(quiet) and quiet.sim.time_min < first:
        quiet.step({})
        first = float(np.maximum(quiet.sim.ign, act).min())
    ign = quiet.sim.ign
    return int((ign < first).sum()) if np.isfinite(first) else int(np.isfinite(ign).sum())


def best_plan(sc: Scenario, start_best: int | None = None, node_limit: int = NODE_LIMIT) -> dict:
    """Search every plan. Returns the least cells burned, the plan that does it, and whether the search finished.

    `start_best` is a result already known to be reachable (for example what a response achieved); the search
    then only looks for plans that burn fewer cells than that.
    """
    found = {"cells": float("inf") if start_best is None else int(start_best), "plan": None, "nodes": 0, "cut_short": False}
    seen: set = set()

    def visit(env: FirelineEnv, targets: dict, plan: tuple) -> None:
        run_out(env, targets, found["cells"])
        if int(env.sim.burned.sum()) >= found["cells"]:
            return
        if over(env):
            found.update(cells=int(env.sim.burned.sum()), plan=plan)
            return
        if found["nodes"] >= node_limit:
            found["cut_short"] = True
            return
        key = state_key(env, targets)
        if key in seen:
            return
        seen.add(key)
        found["nodes"] += 1
        if floor_from_here(env) >= found["cells"]:
            return
        u = next(u for u in env.units if targets[u.uid] is None)
        reach = arrival_times(env.sim, env.te)
        near = env.approach(u.uid)
        taken = {t for t in targets.values() if t not in (None, STOP)}
        h, w = env.grid.shape
        options = [(r, c) for r in range(h) for c in range(w)
                   if (r, c) not in taken and np.isfinite(near[r, c]) and worth(env, u.spec, (r, c), reach)]
        options.sort(key=lambda cell: (near[cell], reach[cell]))                 # nearest first: good plans turn up early
        for cell in options:
            visit(clone(env), {**targets, u.uid: cell}, plan + ((env.sim.step_index, u.uid, cell),))
        visit(clone(env), {**targets, u.uid: STOP}, plan)                        # or this crew does nothing more

    env = FirelineEnv(sc)
    visit(env, {u.uid: None for u in env.units}, ())
    return {"cells": found["cells"], "plan": found["plan"], "nodes": found["nodes"], "proven": not found["cut_short"]}


FREE_WORK = 0.1               # the planner's price for one action, in cells, when work is to cost (almost) nothing


def work_free() -> MinCutContainment:
    """Our planner told that an action costs next to nothing. As shipped it prices one action at 2 cells."""
    return MinCutContainment(lam=FREE_WORK)


RESPONSES = (("nobody acts", NoIntervention), ("nearest flame", NearestFlame), ("greedy line", GreedyLine),
             ("min-cut containment", MinCutContainment), ("min-cut, work free", work_free))


def solve_case(k: int) -> dict:
    sc = small_case(k)
    row = {"case": k, "crews": len(sc.units), "patch_cells": int(sc.land.burnable.sum())}
    for name, cls in RESPONSES:
        env = FirelineEnv(sc)
        env.run(cls())
        row[name] = int(env.sim.burned.sum())
        row[f"{name}: actions"] = int(sum(u.actions for u in env.units))
        row[f"{name}: finished"] = bool(env.remaining == 0)
    row["floor"] = bound.floor(sc)["floor_cells"]
    known = min(row[name] for name, _ in RESPONSES)
    out = best_plan(sc, start_best=known)
    row.update(best=out["cells"], nodes=out["nodes"], proven=out["proven"], search_beat_every_response=out["plan"] is not None)
    return row


def summary(rows: list) -> dict:
    solved = [r for r in rows if r["proven"]]
    out = {"cases": len(rows), "solved": len(solved), "unsolved": [r["case"] for r in rows if not r["proven"]],
           "one_crew": sum(r["crews"] == 1 for r in solved), "two_crews": sum(r["crews"] == 2 for r in solved),
           "patch_cells_mean": round(float(np.mean([r["patch_cells"] for r in rows])), 1),
           "nodes_mean": round(float(np.mean([r["nodes"] for r in rows])), 0), "nodes_max": int(max(r["nodes"] for r in rows)),
           "responses": {}}
    if not solved:
        return out
    best = np.array([r["best"] for r in solved], float)
    out["best_cells"] = round(float(best.mean()), 2)
    out["floor_cells"] = round(float(np.mean([r["floor"] for r in solved])), 2)
    out["best_equals_floor"] = int(sum(r["best"] == r["floor"] for r in solved))
    out["best_below_floor"] = int(sum(r["best"] < r["floor"] for r in solved))      # must be 0, or the floor is wrong
    out["search_beat_every_response"] = int(sum(r["search_beat_every_response"] for r in solved))
    for name, _ in RESPONSES:
        got = np.array([r[name] for r in solved], float)
        out["responses"][name] = {"cells": round(float(got.mean()), 2), "above_best": round(float((got - best).mean()), 2),
                                  "equals_best": int((got == best).sum()), "worst_above_best": int((got - best).max()),
                                  "actions": round(float(np.mean([r[f"{name}: actions"] for r in solved])), 2),
                                  "fire_over_in_every_case": bool(all(r[f"{name}: finished"] for r in solved))}
    return out
