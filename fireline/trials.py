"""Closed-loop synthetic experiments. Ground truth only enters observations and scoring."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from . import blackout as b, trial_forecast
from .blackout_dispatch import Dispatcher
from .blackout_run import Forecaster, preserve
from .config import FuelBed, Spotting
from .landscape import Weather, synthetic_landscape
from .realdata import real_landscape
from .sim import FireSim

SHIFT, FIRST, END = 12, 18, 48
DECISIONS = (FIRST, 30, 42)
SITES = ("masinagudi", "ooty", "coonoor", "mukurthi", "hills")
SOURCES = ("DRONE_A", "DRONE_B", "SAT_A", "GROUND_A")


@dataclass
class Calibration:
    models: list
    resources: pd.DataFrame
    sources: tuple

    def __post_init__(self):
        if len(self.sources) != len(SOURCES) or set(self.sources) != set(SOURCES):
            raise ValueError("Unexpected sensor identifiers for this experiment")


def calibrate(archive):
    """Fit the unchanged CAL01 component for command-line trials, without blind inference."""
    data, _ = b.load_archive(archive)
    land = b.terrain_features(data["terrain"])
    xs = [b.features(data, land, "CAL01", t)[0] for t in b.STEPS]
    ys = [b.labels(data, t, land[-1]) for t in b.STEPS]
    models = b.fit(np.vstack(xs), np.vstack(ys), np.tile(land[-1].ravel(), len(xs)))
    return Calibration(models, data["resources"], tuple(data["sensor_sources"].source_id))


def _flip(index):
    """The simulator counts rows southward. Blackout's positive y axis points north."""
    return (63 - index // 64) * 64 + index % 64


def _fleet(calibration, burnable):
    if calibration is None:
        starts = [0, 63, 4032, 4095, 32, 4064]
        fleet = pd.DataFrame(dict(unit_id=[f"U{i+1}" for i in range(6)],
                                  start_cell=b.CELLS[starts], speed_m_per_min=80,
                                  capacity_cells=8, cooldown_min=30))
    else:
        fleet = calibration.resources.copy()
    # A supplied staging cell can be water on a new map. Move both fleets identically.
    valid = np.flatnonzero(burnable)
    starts = []
    for name in fleet.start_cell:
        y, x = divmod(int(name[1:]), 64)
        nearest = np.argmin((valid // 64 - y)**2 + (valid % 64 - x)**2)
        starts.append(b.CELLS[valid[nearest]])
    fleet["start_cell"] = starts
    return fleet


def _scenario(site, seed, turn, factor):
    land = synthetic_landscape(seed) if site == "hills" else real_landscape(site)
    rand = np.random.default_rng([seed, SITES.index(site), 167])
    possible = np.flatnonzero(land.burnable & (land.density >= .5) & (land.value < 2)
                              & (b.X >= 12) & (b.Y >= 12) & (b.X < 52) & (b.Y < 52))
    ignition = int(rand.choice(possible))
    direction = int(rand.integers(360))
    weather = Weather.constant(END+1, 8, direction, -.04).with_change(SHIFT, from_deg=(direction+turn) % 360)
    fuel = FuelBed()
    sim = FireSim(land, weather, [divmod(ignition, 64)], replace(fuel, r_ref=factor*fuel.r_ref),
                  spotting=Spotting(), seed=seed)
    return sim, ignition


class Sensors:
    """Draw sampling locations, dropouts, noise and latency independently of any strategy."""

    def __init__(self, seed, outage, sources, ignition, weather):
        rng = np.random.default_rng([seed, 7001])
        n = 64
        steps = np.arange(DECISIONS[-1]+1)
        events = np.repeat(steps, n * 4)
        source = np.tile(np.repeat(sources, n), len(steps))
        self.cells = rng.integers(4096, size=len(events))
        self.noise = rng.normal(0., .12, len(events))
        self.errors = rng.random(len(events)) < .04
        delay = rng.choice([0, 1, 2, 3, 6], len(events), p=[.35, .30, .2, .1, .05])
        keep = np.ones(len(events), dtype=bool)
        if outage == "partial":
            keep &= ~((events >= SHIFT) & (source == "DRONE_A"))
            delay += 3 * ((events >= SHIFT) & (source == "SAT_A"))
        elif outage in ("thermal", "total"):
            keep = events < SHIFT
        self.kept = np.flatnonzero(keep)
        self.thermal = pd.DataFrame(dict(
            scenario_id="TRIAL", packet_id=np.arange(len(events)), event_step=events,
            available_step=events + delay, source_id=source, cell_id=b.CELLS[_flip(self.cells)],
            thermal_unit="fraction", quality_hint=rng.uniform(.5, 1, len(events)))).iloc[self.kept]
        t = np.repeat(steps, 4)
        wind = pd.DataFrame(dict(scenario_id="TRIAL", packet_id=np.arange(len(t)), event_step=t,
                                available_step=t + rng.integers(0, 3, len(t)), speed_unit="m/s",
                                wind_speed=weather.wind_speed[t] + rng.normal(0, .5, len(t)),
                                wind_from_deg=(weather.wind_from[t] + rng.normal(0, 6, len(t))) % 360,
                                temp_c=28., humidity_pct=35.))
        self.inputs = dict(thermal_packets=self.thermal.copy(),
                           weather_packets=wind.loc[t < SHIFT] if outage == "total" else wind,
                           sensor_sources=pd.DataFrame({"source_id": sources}),
                           scenario_catalog=pd.DataFrame({"scenario_id": ["TRIAL"],
                                                          "initial_ignition_cell": [b.CELLS[_flip(ignition)]]}))
        self.heat = np.full(len(events), np.nan)

    def observe(self, sim):
        step = sim.step_index
        if step > DECISIONS[-1]:
            return
        sl = slice(step * 256, (step+1) * 256)
        cells = self.cells[sl]
        mean = np.where(sim.flaming.ravel()[cells], .85, np.where(sim.burned.ravel()[cells], .28, .12))
        signal = np.where(self.errors[sl], 1 - mean, mean) + self.noise[sl]
        self.heat[sl] = np.clip(signal, 0, 1)
        if step in DECISIONS:
            self.inputs["thermal_packets"]["thermal_value"] = self.heat[self.kept]


def build_line(sim, cell):
    """A planned barrier never becomes an unrequested direct attack."""
    position = divmod(cell, 64)
    return not sim.burned[position] and sim.treat(position) == "line"


def _indices(mask):
    return np.flatnonzero(mask).tolist()


def _arm(sim, ignition, seed, outage, calibration, method, frames, *, policy="legacy", full_initial=False):
    terrain = sim.land
    land = tuple(np.flipud(a) for a in (terrain.elevation, terrain.density, terrain.moisture, terrain.burnable))
    fleet = Dispatcher(_fleet(calibration, land[-1]), policy=policy)
    sensors = Sensors(seed, outage, calibration.sources if calibration else SOURCES, ignition, sim.weather)
    predictor = Forecaster(sensors.inputs, land, "TRIAL")
    positions = [_flip(u.pos) for u in fleet.units]
    attempts, stop, issue = 0, None, -10
    preceding = None
    sequence = []
    for t in range(END+1):
        if t:
            sim.step()
        # Fire advances first. Only work completed by this time can change the next interval.
        for i, unit in enumerate(fleet.units):
            for when, cell, work in unit.schedule:
                if when == t:
                    positions[i] = _flip(cell)
                    if work:
                        attempts += 1
                        build_line(sim, _flip(cell))
        sensors.observe(sim)
        if t in DECISIONS:
            _, new, _, _ = predictor.forecast(t, calibration.models if calibration else None)
            prob = predictor.fallback if method == "previous" else new
            if method == "terrain":
                physical = trial_forecast.estimate(sensors.inputs, terrain, ignition, t)
                if physical is not None:
                    prob = preserve(.8*physical + .2*new, preceding)
                elif preceding is not None:
                    prob = preserve(new.copy(), preceding)
                preceding = prob
            fleet.plan(t, prob, land[-1])
            issue = t
            risk = np.flipud(prob[2]).ravel()
            if t == FIRST:
                # Dispatch comparisons require every layer. Forecast AP uses only the 30-minute grid.
                initial = prob.copy() if full_initial else risk
        if t == SHIFT:
            # Weather is constant hereafter and only unburned destinations can be treated.
            edge_times = sim.edge_times()
        if t >= SHIFT and stop is None and not (sim.spreading_edges(edge_times) & ~sim.treated).any():
            stop = 10*t
        if frames:
            targets = [next((_flip(c) for when, c, work in unit.schedule if work and when > t), None)
                       for unit in fleet.units]
            sequence.append(dict(area=int(sim.burned.sum()), flames=_indices(sim.flaming),
                                 burned=_indices(sim.burned), lines=_indices(sim.treated),
                                 units=positions.copy(), targets=targets, attempts=attempts,
                                 prob30=np.rint(risk * 100).astype(int).tolist() if t-issue < 3 else [],
                                 contained_min=stop))
    return sequence, initial, dict(ha=int(sim.burned.sum()), attempts=attempts,
                                   lines=int(sim.treated.sum()), stop=stop)


def run_trial(site, seed, turn, outage, factor, calibration=None, *, frames=True, method="edge"):
    """Return interactive paired trajectories or one small row for the audit."""
    sim, ignition = _scenario(site, seed, turn, factor)
    control, old_p, old = _arm(sim.copy(), ignition, seed, outage, calibration, "previous", frames)
    changed, new_p, new = _arm(sim.copy(), ignition, seed, outage, calibration, method, frames)
    arms = [("previous", old, old_p), ("updated", new, new_p)]
    if method == "all":
        _, p, extra = _arm(sim.copy(), ignition, seed, outage, calibration, "terrain", False)
        arms.append(("terrain", extra, p))
    for t in range(1, END+1):
        sim.step()
        if t == FIRST:
            before = sim.burned
        if t == FIRST + 3:
            future = (sim.burned & ~before).ravel()
    result = dict(site=site, seed=seed, turn=turn, outage=outage, factor=factor,
                  baseline_ha=int(sim.burned.sum()))
    result["positives"] = int(future.sum())
    for name, arm, p in arms:
        result[f"{name}_ap"] = float(average_precision_score(future, p)) if result["positives"] else None
        if not frames:
            result.update({f"{name}_{k}": value for k, value in arm.items()})
    if not frames:
        return result
    steps = [dict(step=t, wind_from=float(sim.weather.wind_from[t]), wind_ms=8.,
                  previous=control[t], updated=changed[t]) for t in range(END+1)]
    cover = np.where(sim.land.burnable, np.maximum(1, np.rint(100*sim.land.density)), 0)
    return dict(**result, method=method, steps=steps, mode="CAL01" if calibration else "practice",
                terrain=cover.astype(int).ravel().tolist(), ignition=ignition, shift_step=SHIFT,
                start_step=FIRST, end_step=END, source_count={"none": 4, "partial": 3}.get(outage, 0))
