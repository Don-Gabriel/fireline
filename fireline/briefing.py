"""Turn a simulation state into (a) a structured situation text and (b) a reference briefing.

Both are produced from the same numbers, so every figure in a reference briefing is true by
construction. These pairs are the training data for the briefing copilot, and the reference
briefing is also the fallback shown when the language model is unavailable or wrong.
"""
from __future__ import annotations

import re

import numpy as np

from .env import FirelineEnv
from .forecast import arrival_times

POINTS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"]


def compass(deg: float) -> str:
    return POINTS[int(((deg % 360.0) + 22.5) // 45.0) % 8]


def bearing(src, dst) -> float:
    """Compass bearing in degrees from one (row, col) to another. Row 0 is north."""
    return float(np.degrees(np.arctan2(dst[1] - src[1], -(dst[0] - src[0]))) % 360.0)


def situation(env: FirelineEnv, policy) -> dict:
    sim, land, g = env.sim, env.sc.land, env.grid
    ws, wf, _ = sim.weather.at(sim.step_index)
    burned = sim.burned
    centre = np.argwhere(burned).mean(axis=0)
    info = getattr(policy, "info", {}) or {}
    asset = land.value > 1
    asset_centre = np.argwhere(asset).mean(axis=0) if asset.any() else None
    T = arrival_times(sim, env.te)                      # fresh forecast for the state being described
    eta = float(T[asset].min()) if asset.any() else float("inf")
    asset_burned = int((asset & burned).sum())
    units = []
    queues = getattr(policy, "queues", {}) or {}
    # Count only the jobs that are still valid in this state, so the text never quotes a stale plan.
    valid = getattr(policy, "_valid", None)
    attack_set = getattr(policy, "attack_cells", set())
    todo = [c for q in queues.values() for c in q if valid is None or valid(env, c)]
    n_attack = sum(1 for c in todo if c in attack_set)
    n_line = len(todo) - n_attack
    queues = {uid: [c for c in q if valid is None or valid(env, c)] for uid, q in queues.items()}
    for u in env.units:
        jobs = len(queues.get(u.uid, []))
        if getattr(u, "held", 0) > 0:                             # still travelling to the fire, or delayed
            state = f"on its way for {int(u.held * g.dt_min)} min"
        elif u.cooldown > 0:
            state = f"out of action for {int(u.cooldown * g.dt_min)} min"
        elif jobs:
            state = f"assigned {jobs} cell{'s' if jobs != 1 else ''}"
        else:
            state = "holding"
        units.append({"name": f"{'Helicopter' if u.spec.air else 'Crew'} {u.uid + 1}", "state": state,
                      "load": int(u.load), "capacity": int(u.spec.capacity)})
    return {
        "minute": int(sim.time_min),
        "wind_speed": round(ws, 1), "wind_from": compass(wf), "spread_to": compass(wf + 180.0),
        "burned_ha": int(burned.sum() * g.cell_ha),
        "edge_cells": int(env.front.sum()),
        "fastest_edge": round(float(env.front_rate.max()), 1),
        "asset_km": None if asset_centre is None else round(float(np.hypot(*(asset_centre - centre))) * g.cell_m / 1000.0, 1),
        "asset_dir": None if asset_centre is None else compass(bearing(centre, asset_centre)),
        # an arrival more than a day away is not a threat worth a number
        "asset_eta": None if (not np.isfinite(eta) or eta > 1440.0) else int(round(eta / 10.0) * 10),
        "asset_burned": asset_burned,
        "line_cells": n_line, "attack_cells": n_attack,
        "standoff": info.get("standoff") if n_line else 0, "feasible": bool(info.get("feasible", True)),
        "at_risk_ha": int(env.remaining * g.cell_ha), "contained": env.contained_step is not None,
        "line_built": int(sim.treated.sum()), "extinguished": int(np.isfinite(sim.extinguished_at).sum()),
        "units": units,
    }


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def unsupported_numbers(prompt: str, text: str) -> list[str]:
    """Numbers that appear in a briefing but not in the situation it describes.

    An empty list means every figure in the briefing can be traced to the situation. This is
    the guardrail on anything a language model writes: a briefing that fails is not shown.
    Limit: it cannot catch a number written as a word ("two crews") or a right number attached
    to the wrong thing.
    """
    allowed = {float(x) for x in _NUMBER.findall(prompt)}
    return [x for x in _NUMBER.findall(text) if float(x) not in allowed]


def n(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def prompt_text(s: dict) -> str:
    asset = "none on the map"
    if s["asset_km"] is not None:
        eta = ("fire not forecast to reach it within 24 hours" if s["asset_eta"] is None
               else f"forecast arrival in {s['asset_eta']} min")
        if s["asset_burned"]:
            eta = f"{s['asset_burned']} of its cells already burned"
        asset = f"{s['asset_km']} km {s['asset_dir']} of the fire; {eta}"
    lines = [
        f"INCIDENT STATE at {s['minute']} minutes after ignition",
        f"Wind: {s['wind_speed']} m/s from the {s['wind_from']}",
        f"Fire: {s['burned_ha']} ha burned; {n(s['edge_cells'], 'active edge cell')}; fastest edge {s['fastest_edge']} m/min; "
        f"wind pushing it toward the {s['spread_to']}",
        f"Settlement: {asset}",
        f"Work done: {n(s['line_built'], 'line cell')} built; {n(s['extinguished'], 'edge cell')} extinguished",
        f"Plan: build {n(s['line_cells'], 'line cell')}; extinguish {n(s['attack_cells'], 'edge cell')}; "
        f"stand-off {s['standoff'] if s['standoff'] is not None else 0} min; "
        f"{'crews can finish in time' if s['feasible'] else 'crews CANNOT finish all of it in time'}",
        f"Ground the fire can still reach if nothing more is done: {s['at_risk_ha']} ha",
        f"Status: {'contained' if s['contained'] else 'not contained'}",
        "Units:",
    ]
    lines += [f"- {u['name']}: {u['state']}; {u['load']} of {u['capacity']} actions left" for u in s["units"]]
    lines.append("Write the incident briefing for the commander.")
    return "\n".join(lines)


def reference_briefing(s: dict, rng: np.random.Generator) -> str:
    pick = lambda options: options[int(rng.integers(len(options)))]          # noqa: E731
    out = []
    if s["edge_cells"] == 0:
        out.append(pick([f"At {s['minute']} minutes the fire is out, with {s['burned_ha']} ha burned.",
                         f"The fire has stopped spreading at {s['minute']} minutes. Total burned: {s['burned_ha']} ha."]))
    else:
        out.append(pick([
            f"At {s['minute']} minutes the fire has burned {s['burned_ha']} ha and is moving {s['spread_to']} "
            f"under a {s['wind_speed']} m/s wind from the {s['wind_from']}.",
            f"{s['burned_ha']} ha burned at {s['minute']} minutes. Wind is {s['wind_speed']} m/s from the "
            f"{s['wind_from']}, pushing the fire {s['spread_to']}."]))
        out.append(f"The fire has {n(s['edge_cells'], 'active edge cell')}; the fastest edge is advancing at "
                   f"{s['fastest_edge']} m/min.")
    if s["asset_km"] is not None:
        where = f"The settlement is {s['asset_km']} km to the {s['asset_dir']}"
        if s["asset_burned"]:
            out.append(f"{where} and {s['asset_burned']} of its cells have burned.")
        elif s["asset_eta"] is not None and not s["contained"]:
            out.append(f"{where}; without action the fire reaches it in about {s['asset_eta']} minutes.")
        else:
            out.append(f"{where} and is not under threat.")
    if s["contained"]:
        out.append(pick([f"The fire is contained: at most {s['at_risk_ha']} ha more can burn inside the control line.",
                         f"Containment is achieved, with no more than {s['at_risk_ha']} ha left to burn inside the line."]))
    else:
        jobs = []
        if s["line_cells"]:
            jobs.append(f"build {n(s['line_cells'], 'cell')} of line ahead of the fire")
        if s["attack_cells"]:
            jobs.append(f"put out {n(s['attack_cells'], 'edge cell')} directly")
        if jobs:
            plan = "The plan is to " + " and ".join(jobs)
            if s["standoff"]:
                plan += f", giving up the ground the fire covers in the next {s['standoff']} minutes"
            out.append(plan + ".")
            out.append("Crews can finish this before the fire arrives." if s["feasible"]
                       else "Crews cannot finish all of it in time, so the plan will be revised at the next update.")
        else:
            out.append("No action is planned at this update.")
        out.append(f"If nothing more is done, the fire can still reach {s['at_risk_ha']} ha.")
    out.append(f"So far {n(s['line_built'], 'line cell')} built and {n(s['extinguished'], 'edge cell')} extinguished.")
    down = [u["name"] for u in s["units"] if u["state"].startswith("out of action")]
    coming = [u["name"] for u in s["units"] if u["state"].startswith("on its way")]
    working = [u["name"] for u in s["units"] if u["state"].startswith("assigned")]
    parts = []
    if working:
        parts.append(f"{', '.join(working)} {'are' if len(working) > 1 else 'is'} working")
    if coming:
        parts.append(f"{', '.join(coming)} {'are' if len(coming) > 1 else 'is'} still on the way")
    if down:
        parts.append(f"{', '.join(down)} {'are' if len(down) > 1 else 'is'} out of action")
    if not parts:
        parts.append("all units are holding")
    sentence = "; ".join(parts) + "."
    out.append(sentence[0].upper() + sentence[1:])
    return " ".join(out)
