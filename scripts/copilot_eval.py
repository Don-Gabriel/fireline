"""Can a hosted language model be trusted to write the incident briefing?

    python scripts/copilot_eval.py --situations 40

Takes incident states from the simulator (real terrain, minimum-cut response, several sites and moments), asks
hosted models on Adaption for a briefing of each, and checks every number in every answer against the state.
Writes outputs/copilot_eval.csv and outputs/copilot_eval.json. Needs the ADAPTION_API_KEY and a connection;
the cost is printed (a few hundredths of a credit). Only simulator output is sent.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fireline import copilot                                             # noqa: E402
from fireline.briefing import prompt_text, reference_briefing, situation, unsupported_numbers  # noqa: E402
from fireline.env import FirelineEnv                                     # noqa: E402
from fireline.mincut import MinCutContainment                            # noqa: E402
from fireline.realdata import SITES                                      # noqa: E402
from fireline.scenarios import make_real_scenario                        # noqa: E402

WRITERS = [("gemma-4-31b-it", "en"), ("gemma-4-31b-it", "ta"), ("deepseek-v4.1-flash-1017", "en")]
LANGUAGE = {"en": "English", "ta": "Tamil"}
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def situations(n: int) -> list[dict]:
    """Incident states at 1, 2 and 3 hours of worst-day fires, cycling through the sites. Seeds 200+ are not
    used by any scorecard."""
    out, seed = [], 200
    sites = list(SITES)
    while len(out) < n:
        sc = make_real_scenario(sites[seed % len(sites)], seed, "worst_days")
        env = FirelineEnv(sc)
        pol = MinCutContainment()
        pol.reset(env)
        for stop in (6, 12, 18):
            while env.sim.step_index < stop:
                env.step(pol.act(env))
            if env.sim.burned.any() and len(out) < n:
                sit = situation(env, pol)
                out.append({"scenario": sc.name, "minute": sit["minute"], "prompt": prompt_text(sit),
                            "template": reference_briefing(sit, np.random.default_rng(len(out)))})
        seed += 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--situations", type=int, default=40)
    ap.add_argument("--threads", type=int, default=2)
    args = ap.parse_args()
    if not copilot.configured():
        raise SystemExit("ADAPTION_API_KEY is not set, or the adaption package is missing")
    sits = situations(args.situations)
    print(f"{len(sits)} incident states from {len({s['scenario'] for s in sits})} fires", flush=True)
    rows = [{"writer": "template", "language": "en", "case": i, "ok": not unsupported_numbers(s["prompt"], s["template"]),
             "answered": True, "bad": "", "words": len(s["template"].split()), "numbers": len(NUMBER.findall(s["template"])),
             "seconds": np.nan, "credits": 0.0, "text": s["template"]} for i, s in enumerate(sits)]

    def ask(job):
        (model, lang), i = job
        for _ in range(8):                                   # the service limits the request rate: wait and ask again
            r = copilot.rewrite(sits[i]["prompt"], lang, model=model)
            if r.get("text") or "RateLimit" not in r.get("reason", ""):
                break
            time.sleep((r.get("retry_after_s") or 20) + 2)
        text = r.get("text", "") or ""
        return {"writer": model, "language": lang, "case": i, "ok": bool(r.get("ok")), "answered": bool(text),
                "bad": " ".join(r.get("unsupported_numbers", []) or []) or (r.get("reason", "") if not text else ""),
                "words": len(text.split()), "numbers": len(NUMBER.findall(text)), "seconds": r.get("seconds", np.nan),
                "credits": r.get("credits", 0.0) or 0.0, "text": text}

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.threads) as pool:
        rows += list(pool.map(ask, [(w, i) for w in WRITERS for i in range(len(sits))]))
    df = pd.DataFrame(rows)
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    df.to_csv(out / "copilot_eval.csv", index=False, encoding="utf-8")
    table = []
    for (writer, lang), part in df.groupby(["writer", "language"], sort=False):
        got = part[part["answered"]]
        table.append({"name": "Fixed template" if writer == "template" else f"{writer}, {LANGUAGE[lang]}",
                      "n": int(len(part)), "answered": int(len(got)), "passed": int(part["ok"].sum()),
                      "words": float(got["words"].mean()) if len(got) else 0.0,
                      "numbers": float(got["numbers"].mean()) if len(got) else 0.0,
                      "seconds": None if writer == "template" or not len(got) else float(got["seconds"].mean())})
    summary = {"situations": len(sits), "rows": table, "credits": float(df["credits"].sum()),
               "written": time.strftime("%d %b %Y, %H:%M"), "source": "outputs/copilot_eval.csv",
               "rules": copilot.RULES, "seconds_total": round(time.perf_counter() - t0, 1)}
    (out / "copilot_eval.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in table:
        print(f"  {r['name']:28s} passed {r['passed']:3d} of {r['n']}  answered {r['answered']:3d}  "
              f"words {r['words']:.0f}  numbers {r['numbers']:.1f}  seconds {r['seconds']}")
    print(f"credits spent: {summary['credits']:.4f}   wall time {summary['seconds_total']} s")
    fails = df[(~df["ok"]) & df["answered"]]
    for _, f in fails.head(5).iterrows():
        print("  FAILED", f["writer"], f["language"], "case", f["case"], "numbers not in the state:", f["bad"])


if __name__ == "__main__":
    main()
