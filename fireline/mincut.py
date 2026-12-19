"""Race-constrained minimum-cut containment (our strategy).

1. Forecast minutes-until-fire for every cell from the current wind. (A wind ensemble that
   gives a cautious forecast is available with members > 1. It is off by default because the
   ablation showed it costs burned area when the current wind is known; see the plan, 15b.)
2. Work out when each unit could act on each cell.
3. An unburned cell may be part of the wall only if a unit can treat it before the fire
   arrives. A burning edge cell may be put out only if it is weak enough for some unit and
   that unit can get to it right away.
4. Solve a minimum cut: the set of such cells that separates the fire from everything else
   and minimises  (value of everything that burns) + lam * (cells acted on).
   The cut is free to mix: put out the weak flanks, build line ahead of the head.
5. Schedule the work across the units; if any wall cell would be finished too late, give the
   fire more room (a larger stand-off) and solve again.
6. Re-plan every few steps and whenever the wind changes.
"""
from __future__ import annotations

import time

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order, maximum_flow

from .env import FirelineEnv, Order
from .forecast import arrival_times, early_arrival, ensemble_arrival
from .physics import DIRS

INF = 2 ** 30
SCALE = 10          # integer capacities: one unit of value = SCALE


class MinCutContainment:
    name = "min-cut containment"

    def __init__(self, replan_every: int = 3, lam: float = 2.0, margin_min: float = 10.0,
                 standoffs=(0, 20, 40, 60, 90, 120, 180, 240, 360, 480, 720), members: int = 1,
                 quantile: float = 0.2, stability: float = 0.7, seed: int = 0,
                 feasibility: bool = True, replan: bool = True, direct_attack: bool = True,
                 attack_window: int = 6, horizon_min: float | None = None) -> None:
        self.replan_every, self.lam, self.margin = replan_every, lam, margin_min
        self.standoffs, self.members, self.quantile = standoffs, members, quantile
        self.stability, self.seed = stability, seed
        self.feasibility, self.replan = feasibility, replan
        self.direct_attack, self.attack_window, self.horizon = direct_attack, attack_window, horizon_min

    def reset(self, env: FirelineEnv) -> None:
        self.rng = np.random.default_rng(self.seed)
        self.queues: dict = {}
        self.planned: set = set()
        self.attack_cells: set = set()
        self.last_plan = None
        self.last_wind = None
        self.T = None
        self.plan_ms: list = []
        self.info: dict = {}

    # ---- acting ------------------------------------------------------------------------------
    def _valid(self, env: FirelineEnv, cell) -> bool:
        sim = env.sim
        if cell in self.attack_cells:
            return bool(env.front[cell])
        return not (sim.burned[cell] or sim.treated[cell])

    def act(self, env: FirelineEnv) -> dict:
        sim = env.sim
        ws, wf, _ = sim.weather.at(sim.step_index)
        if self.last_plan is None:
            need = True
        elif not self.replan:
            need = False
        else:
            dwf = abs((wf - self.last_wind[1] + 180.0) % 360.0 - 180.0)
            need = (sim.step_index - self.last_plan >= self.replan_every
                    or dwf > 10.0 or abs(ws - self.last_wind[0]) > 1.0
                    or bool(self.attack_cells))                      # direct attack is re-aimed every step
        if need:
            t0 = time.perf_counter()
            self.plan(env)
            self.plan_ms.append((time.perf_counter() - t0) * 1000.0)
            self.last_plan, self.last_wind = sim.step_index, (ws, wf)

        orders: dict = {}
        for u in env.units:
            q = self.queues.get(u.uid, [])
            while q and not self._valid(env, q[0]):
                q.pop(0)
            if q:
                extra = tuple(c for c in q[1 : u.spec.actions_per_step] if self._valid(env, c))
                orders[u.uid] = Order(q[0], True, extra)
            elif not u.spec.air and self.T is not None and self.T[u.pos] < 30.0:
                d = env.dist[u.uid]
                safe = np.where((self.T >= 90.0) & np.isfinite(d), d, np.inf)
                if np.isfinite(safe).any():
                    k = np.unravel_index(int(np.argmin(safe)), safe.shape)
                    orders[u.uid] = Order((int(k[0]), int(k[1])), False)
        return orders

    # ---- planning ----------------------------------------------------------------------------
    def plan(self, env: FirelineEnv) -> None:
        sim, land, g = env.sim, env.sim.land, env.grid
        dt = g.dt_min
        if self.members > 1:
            # The same wind perturbations at every re-plan (common random numbers): the plan then
            # changes because the fire changed, not because the dice were rolled again.
            members = ensemble_arrival(sim, self.members, np.random.default_rng(self.seed))
            T = early_arrival(members, self.quantile)
        else:
            T = arrival_times(sim, env.te)
        self.T = T
        horizon = np.inf if self.horizon is None else self.horizon
        cand = ~sim.burned & sim.can_burn & np.isfinite(T) & (T <= horizon)
        front = env.front.copy()
        self.queues = {u.uid: [] for u in env.units}
        self.attack_cells = set()
        if not front.any() or not cand.any():
            self.info = {"line": 0, "attack": 0, "standoff": None, "feasible": True, "predicted_loss": 0.0}
            return

        appr = {u.uid: env.approach(u.uid) for u in env.units}
        when = {}                                             # steps from now until each unit could act on a cell
        for u in env.units:
            when[u.uid] = np.maximum(np.ceil(appr[u.uid] / u.spec.speed - 1e-9) - 1.0, 0.0) + max(u.cooldown, 0)
        first = np.minimum.reduce([when[u.uid] for u in env.units]) * dt
        reachable_in_time = T > first + self.margin

        can_attack = np.zeros(g.shape, dtype=bool)
        if self.direct_attack:
            for u in env.units:
                can_attack |= front & (env.front_rate <= u.spec.attack_max_rate) & (when[u.uid] <= self.attack_window)

        best = None
        standoffs = self.standoffs if self.feasibility else self.standoffs[:1]
        for theta in standoffs:
            eligible = cand & reachable_in_time & (T > theta)
            attackable = can_attack.copy()
            for _ in range(4):
                line, attack, burn = self._cut(env, cand, front, eligible, attackable)
                cells = [tuple(int(v) for v in c) for c in np.argwhere(line)]
                hits = [tuple(int(v) for v in c) for c in np.argwhere(attack)]
                queues, missed, missed_hits = self._schedule(env, cells, hits, T, appr)
                if not missed_hits:
                    break
                for c in missed_hits:                         # nobody free for that attack: do not count on it
                    attackable[c] = False
            loss = float(land.value[burn].sum())
            n_missed = len(missed) + len(missed_hits)
            result = (n_missed, loss + self.lam * (len(cells) + len(hits)), theta, cells, hits, queues, loss)
            if best is None or result[:2] < best[:2]:
                best = result
            if n_missed == 0:
                best = result
                break
        n_missed, _, theta, cells, hits, queues, loss = best
        self.queues = queues
        self.planned = set(cells)
        self.attack_cells = set(hits)
        self.info = {"line": len(cells), "attack": len(hits), "standoff": theta, "feasible": n_missed == 0,
                     "missed": n_missed, "predicted_loss": loss}

    def _cut(self, env: FirelineEnv, cand, front, eligible, attackable):
        """Minimum cut on the fire-spread network.

        Returns (unburned cells to turn into line, burning cells to put out, cells predicted to burn).
        """
        h, w = env.grid.shape
        n = h * w
        s, t = 2 * n, 2 * n + 1
        idx = np.arange(n).reshape(h, w)
        land = env.sim.land
        node = cand | front
        c, f = idx[cand], idx[front]
        base = max(int(round(self.lam * SCALE)), 1)
        cost = np.full(n, INF, dtype=np.int64)
        cost[idx[eligible]] = base
        cost[idx[attackable]] = base
        if self.planned:
            prev = np.array([r * w + q for r, q in self.planned], dtype=int)
            prev = prev[eligible.ravel()[prev]]
            cost[prev] = max(int(round(self.lam * self.stability * SCALE)), 1)
        nodes = idx[node]
        rows = [np.full(f.size, s), nodes, c + n]
        cols = [f, nodes + n, np.full(c.size, t)]
        caps = [np.full(f.size, INF), cost[nodes],
                np.maximum(np.round(land.value[cand] * SCALE), 1).astype(np.int64)]
        nodef = node.ravel()
        for d, (dr, dc) in enumerate(DIRS):
            ok = np.isfinite(env.te[d]) & cand            # fire can travel along this edge into an unburned cell
            tgt = idx[ok]
            src = tgt - (int(dr) * w + int(dc))
            keep = nodef[src]
            rows.append(src[keep] + n)
            cols.append(tgt[keep])
            caps.append(np.full(int(keep.sum()), INF))
        # Embers: an intense cell can light cells several steps downwind, straight over a thin line.
        # Adding those jumps to the network makes the cut build a thicker line where it is needed.
        if env.sim.spotting is not None:
            sim = env.sim
            _, wf, _ = sim.weather.at(sim.step_index)
            reach = sim.spot_distance_cells(sim.rates().max(axis=0), scatter=1.0)     # one sigma long
            toward = np.deg2rad(wf + 180.0)
            rr, cc = np.nonzero(node & (reach >= 1.5))
            for k in range(2, int(np.ceil(reach.max())) + 1 if rr.size else 0):
                far = reach[rr, cc] >= k - 0.5
                tr = np.rint(rr[far] - k * np.cos(toward)).astype(int)
                tc = np.rint(cc[far] + k * np.sin(toward)).astype(int)
                inside = (tr >= 0) & (tr < h) & (tc >= 0) & (tc < w)
                tr, tc, sr, sc_ = tr[inside], tc[inside], rr[far][inside], cc[far][inside]
                hit = cand[tr, tc]
                rows.append(idx[sr[hit], sc_[hit]] + n)
                cols.append(idx[tr[hit], tc[hit]])
                caps.append(np.full(int(hit.sum()), INF))
        graph = csr_matrix((np.concatenate(caps).astype(np.int32), (np.concatenate(rows), np.concatenate(cols))),
                           shape=(2 * n + 2, 2 * n + 2))
        flow = maximum_flow(graph, s, t).flow
        residual = (graph - flow).tocsr()
        residual.data = (residual.data > 0).astype(np.int8)
        residual.eliminate_zeros()
        seen = np.zeros(2 * n + 2, dtype=bool)
        seen[breadth_first_order(residual, s, directed=True, return_predecessors=False)] = True
        reach_in = seen[:n].reshape(h, w)
        reach_out = seen[n : 2 * n].reshape(h, w)
        return cand & reach_in & ~reach_out, front & ~reach_out, cand & reach_out

    def _schedule(self, env: FirelineEnv, cells, hits, T, appr):
        """Give each job to the unit that can do it earliest: attacks first, then wall cells by urgency."""
        dt = env.grid.dt_min
        state = {u.uid: {"free": max(u.cooldown, 0), "pos": None, "load": u.load if u.load > 0 else u.spec.capacity,
                         "acts": 0, "last": -1} for u in env.units}
        queues = {u.uid: [] for u in env.units}
        missed, missed_hits = [], []
        hit_set = set(hits)
        # Fastest edge first: the head is the cell only the strongest unit can put out, so it gets
        # first call on that unit before slower flank cells use up its capacity.
        jobs = sorted(hits, key=lambda c: -env.front_rate[c]) + sorted(cells, key=lambda c: T[c])
        for cell in jobs:
            is_hit = cell in hit_set
            pick = None
            for u in env.units:
                if is_hit and env.front_rate[cell] > u.spec.attack_max_rate:
                    continue
                st = state[u.uid]
                if st["pos"] is None:
                    dist = float(appr[u.uid][cell])
                else:
                    dr, dc = abs(cell[0] - st["pos"][0]), abs(cell[1] - st["pos"][1])
                    raw = float(np.hypot(dr, dc)) if u.spec.air else max(dr, dc) + 0.414 * min(dr, dc)
                    dist = max(raw - 1.0, 0.0)
                if not np.isfinite(dist):
                    continue
                same_step = dist == 0.0 and 0 < st["acts"] < u.spec.actions_per_step
                when = st["last"] if same_step else st["free"] + max(int(np.ceil(dist / u.spec.speed - 1e-9)) - 1, 0)
                if pick is None or (when, dist) < (pick[0], pick[1]):
                    pick = (when, dist, u, same_step)
            late = pick is None or (pick[0] > self.attack_window if is_hit else T[cell] <= pick[0] * dt + self.margin)
            if late:
                (missed_hits if is_hit else missed).append(cell)
                continue
            when, _, u, same_step = pick
            st = state[u.uid]
            queues[u.uid].append(cell)
            st["pos"], st["load"] = cell, st["load"] - 1
            st["acts"] = st["acts"] + 1 if same_step else 1
            st["last"], st["free"] = when, when + 1
            if st["load"] <= 0:
                st["free"] += u.spec.cooldown_steps
                st["load"], st["acts"] = u.spec.capacity, 0
        return queues, missed, missed_hits
