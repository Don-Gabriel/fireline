"""Generate situation -> briefing pairs from the simulator, for the briefing copilot.

    python scripts/make_briefing_dataset.py --seeds 80 --out data/briefings.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fireline.briefing import prompt_text, reference_briefing, situation   # noqa: E402
from fireline.env import FirelineEnv                                       # noqa: E402
from fireline.mincut import MinCutContainment                              # noqa: E402
from fireline.scenarios import CONDITIONS, make_scenario                   # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=80)
    ap.add_argument("--first-seed", type=int, default=1000)        # kept apart from the scorecard seeds
    ap.add_argument("--out", default="data/briefings.csv")
    args = ap.parse_args()

    rng = np.random.default_rng(42)
    rows = []
    for condition in CONDITIONS:
        for seed in range(args.first_seed, args.first_seed + args.seeds):
            for crews, helis in ((4, 1), (2, 1), (6, 0)):
                delay = int(rng.choice([6, 12, 18, 24]))            # later call-outs give larger fires
                env = FirelineEnv(make_scenario(seed, condition, n_crews=crews, n_helis=helis, dispatch_delay=delay))
                pol = MinCutContainment(seed=seed)
                pol.reset(env)
                last_event = max([e[0] for e in env.sc.events], default=-1)
                while env.sim.step_index < env.sc.steps:
                    if env.sim.step_index > last_event and not env.spreading:
                        break
                    env.step(pol.act(env))
                    if env.spreading and env.sim.step_index >= env.sc.dispatch_delay and env.sim.step_index % 2 == 0:
                        s = situation(env, pol)
                        rows.append({"scenario": f"{env.sc.name}-{crews}c{helis}h", "minute": s["minute"],
                                     "prompt": prompt_text(s), "completion": reference_briefing(s, rng)})
                s = situation(env, pol)
                rows.append({"scenario": f"{env.sc.name}-{crews}c{helis}h", "minute": s["minute"],
                             "prompt": prompt_text(s), "completion": reference_briefing(s, rng)})
    df = pd.DataFrame(rows).drop_duplicates(subset="prompt").reset_index(drop=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    words = df["completion"].str.split().str.len()
    print(f"{len(rows)} rows generated, {len(df)} after removing duplicate prompts -> {out}")
    print(f"scenarios: {df['scenario'].nunique()}, briefing length: {words.min()}-{words.max()} words (median {int(words.median())})")
    print(f"contained share: {df['prompt'].str.contains('Status: contained').mean():.2f}")


if __name__ == "__main__":
    main()
