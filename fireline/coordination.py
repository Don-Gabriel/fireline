"""How well a response uses its units: time spent idle, units sent to the same cell, area saved per action.

A run is watched step by step. From the step the units are allowed to set out until the fire is contained
(or the run ends, if it never is), each unit's step is put in one of four classes:

  acting       it treated at least one cell
  travelling   it did not act but ended the step somewhere else
  resting      it did neither, and could not have acted: it was in its rest or refill, or held back
  idle         it did neither, and was free to

Idle time is the waste: a free unit that the response gave nothing to do, or sent nowhere.

A doubled order is a unit told to treat a cell that another unit was told to treat in the same step. A ground
crew does one action a step and a cell needs one, so the second unit's step is spent on nothing.

The watching changes nothing: the run is the same run `FirelineEnv.run` makes, and its results are returned too.
"""
from __future__ import annotations

from collections import Counter

from .env import FirelineEnv, Scenario

CLASSES = ("acting", "travelling", "resting", "idle")


def measure(sc: Scenario, policy) -> dict:
    env = FirelineEnv(sc)
    policy.reset(env)
    last_event = max([e[0] for e in sc.events], default=-1)
    steps: list = []                      # one entry a step: (step, {uid: class}, doubled orders)
    while env.sim.step_index < sc.steps:
        if env.sim.step_index > last_event and env.remaining == 0:
            break
        step = env.sim.step_index
        orders = policy.act(env)
        before = {u.uid: (u.pos, u.actions, u.cooldown, u.held) for u in env.units}
        env.step(orders)
        if step < sc.dispatch_delay:      # the engine ignores orders before the call-out
            continue
        kinds = {}
        for u in env.units:               # a unit withdrawn during this step is not counted for it
            pos, actions, cooldown, held = before[u.uid]
            if u.actions > actions:
                kinds[u.uid] = "acting"
            elif u.pos != pos:
                kinds[u.uid] = "travelling"
            elif cooldown > 0 or held > 0:
                kinds[u.uid] = "resting"
            else:
                kinds[u.uid] = "idle"
        able = {uid for uid, (_, _, cooldown, held) in before.items() if cooldown == 0 and held == 0}
        aimed = Counter(tuple(o.target) for uid, o in orders.items() if o.treat and uid in able)
        steps.append((step, kinds, sum(n - 1 for n in aimed.values() if n > 1)))

    m = env.metrics()
    end = env.contained_step if env.contained_step is not None else env.sim.step_index
    dt = env.grid.dt_min
    counts = Counter(kind for step, kinds, _ in steps if step < end for kind in kinds.values())
    m.update({f"{kind}_min": counts[kind] * dt for kind in CLASSES})
    m["unit_min"] = sum(counts.values()) * dt                 # unit-minutes from call-out to containment
    m["doubled_orders"] = sum(d for step, _, d in steps if step < end)
    m["doubled_steps"] = sum(1 for step, _, d in steps if step < end and d)
    m["end_min"] = end * dt
    return m
