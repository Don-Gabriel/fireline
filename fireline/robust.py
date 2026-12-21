"""Test one dispatch order against faster spread, with no re-planning or future reports."""
from __future__ import annotations

from copy import copy
from dataclasses import replace

from .env import FirelineEnv
from .landscape import Weather
from .mincut import MinCutContainment
from .sim import FireSim

RATES = (1.0, 1.2, 1.4, 1.6, 1.8, 2.0)


def projection(env: FirelineEnv, factor: float) -> FirelineEnv:
    """Branch at the observed fire, retaining partial edge progress, roads and unit state.

    Freeze today's weather and use one independent, repeatable ember draw for all candidates.
    Looking ahead at the scenario events, wind changes or actual ember draws would leak answers.
    """
    now = env.sim
    weather = Weather.constant(1, *now.weather.at(now.step_index))
    fuel = replace(now.fuel, r_ref=now.fuel.r_ref * factor)
    trial = copy(env)
    trial.sc = replace(env.sc, fuel=fuel, weather=weather, events=[], seed=81273)
    trial.units = [replace(u) for u in env.units]
    trial.counts, trial.track = env.counts.copy(), []
    sim = FireSim(now.land, weather, [], fuel, now.residence_min, now.spotting, trial.sc.seed)
    sim.time_min, sim.step_index = now.time_min, now.step_index
    sim.ign, sim.frac, sim.active = now.ign.copy(), now.frac.copy(), now.active.copy()
    sim.treated, sim.treated_at = now.treated.copy(), now.treated_at.copy()
    sim.extinguished_at = now.extinguished_at.copy()
    trial.sim = sim
    trial.refresh()
    return trial


def holds(env: FirelineEnv, plan: MinCutContainment, factor: float) -> bool:
    """Replay just the assigned queues. A missed line cell, failed attack or burnover fails the check."""
    if not plan.info.get("feasible") or not any(plan.queues.values()):
        return False
    trial = projection(env, factor)
    fixed = copy(plan)
    fixed.queues = {uid: jobs.copy() for uid, jobs in plan.queues.items()}
    fixed.replan, fixed.last_plan = False, trial.sim.step_index
    line = {cell for jobs in fixed.queues.values() for cell in jobs if cell not in fixed.attack_cells}
    before = sum(u.burnovers for u in trial.units)
    while trial.sim.step_index < trial.sc.steps:
        orders = fixed.act(trial)
        if not any(o.treat for o in orders.values()) and trial.contained_step is None:
            return False  # no remaining intervention could close the line
        trial.step(orders)
        if (trial.counts["failed_attack"] > env.counts["failed_attack"]
                or sum(u.burnovers for u in trial.units) > before):
            return False
        burned = trial.sim.burned
        if any(burned[c] for c in line):
            return False
        if not trial.remaining:
            return True
    return trial.contained_step is not None and all(trial.sim.treated[c] for c in line)


def stronger_plan(env: FirelineEnv, plan: MinCutContainment) -> tuple[bool, MinCutContainment | None]:
    """Return whether the original passed 2x, plus a tested alternative only on failure."""
    if holds(env, plan, 2.0):
        return True, None
    if not env.units or not env.spreading or env.sim.step_index >= env.sc.steps:
        return False, None
    fast = projection(env, 2.0)
    # First try the cut with double-rate deadlines. Then move the line out and avoid direct attack.
    for direct, start in ((True, 0), (False, 0), (False, 40), (False, 120)):
        candidate = MinCutContainment(direct_attack=direct)
        candidate.standoffs = tuple(t for t in candidate.standoffs if t >= start)
        candidate.reset(fast)
        candidate.act(fast)
        if candidate.planned and holds(env, candidate, 2.0) and holds(env, candidate, 1.0):
            return False, candidate
    return False, None


def check_order(env: FirelineEnv, plan: MinCutContainment) -> dict:
    """Report a contiguous sequence of passing sampled rates, never an interpolated threshold."""
    doubled, candidate = stronger_plan(env, plan)
    through = None
    for rate in RATES:
        if not (doubled if rate == 2.0 else holds(env, plan, rate)):
            break
        through = rate
    alternative = None
    if candidate is not None:
        units = [{"uid": uid, "jobs": [[r, c, "attack" if (r, c) in candidate.attack_cells else "line"]
                                       for r, c in jobs]} for uid, jobs in candidate.queues.items() if jobs]
        alternative = {"line_cells": len(candidate.planned), "attack_cells": len(candidate.attack_cells),
                       "units": units}
    return {"held_through": through, "held_double": doubled, "alternative": alternative}
