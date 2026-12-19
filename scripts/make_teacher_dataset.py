"""Build the fine-tuning set: a hosted model writes each briefing, the number check decides what is kept.

    python scripts/make_teacher_dataset.py --rows 1200

The incident states come from data/briefings.csv (our own simulator). Each state is sent to the hosted
teacher model (fireline.copilot); an answer is kept only if every number in it is in the state. A small
model fine-tuned on the kept pairs learns the teacher's wording without ever seeing a wrong number.

Needs a connection and an Adaption key. The service allows about 25 requests a minute, so the script
paces itself and can be stopped and restarted: rows already written are not asked for again.
"""
from __future__ import annotations

import argparse
import csv
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fireline import copilot                                               # noqa: E402

FIELDS = ["scenario", "minute", "prompt", "completion", "teacher", "seconds", "credits"]


class Pace:
    """Lets one request start every `gap` seconds, across threads."""

    def __init__(self, per_minute: float):
        self.gap, self.next, self.lock = 60.0 / per_minute, time.monotonic(), threading.Lock()

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next)
            self.next = start + self.gap
        time.sleep(max(0.0, start - now))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=1200)
    ap.add_argument("--source", default="data/briefings.csv")
    ap.add_argument("--out", default="data/briefings_teacher.csv")
    ap.add_argument("--per-minute", type=float, default=23.0)
    ap.add_argument("--threads", type=int, default=3)
    args = ap.parse_args()
    if not copilot.configured():
        sys.exit("No Adaption key on this machine.")

    src = pd.read_csv(ROOT / args.source).sample(frac=1.0, random_state=7).reset_index(drop=True)   # fixed shuffle
    out = ROOT / args.out
    done = set(pd.read_csv(out)["prompt"]) if out.exists() else set()
    todo = src[~src["prompt"].isin(done)].head(max(0, args.rows - len(done)))
    print(f"{len(done)} rows already written, asking for {len(todo)} more", flush=True)
    if todo.empty:
        return

    pace, lock, t0 = Pace(args.per_minute), threading.Lock(), time.perf_counter()
    stats = {"kept": 0, "rejected": 0, "no_answer": 0, "credits": 0.0}
    new_file = not out.exists()
    fh = open(out, "a", newline="", encoding="utf-8")
    writer = csv.DictWriter(fh, fieldnames=FIELDS)
    if new_file:
        writer.writeheader()

    def one(row) -> None:
        r = {}
        for _ in range(6):
            pace.wait()
            r = copilot.rewrite(row.prompt)
            if r.get("text") or "RateLimit" not in r.get("reason", ""):
                break
            time.sleep((r.get("retry_after_s") or 20) + 2)
        with lock:
            stats["credits"] += r.get("credits", 0.0)
            if r.get("ok"):
                stats["kept"] += 1
                writer.writerow({"scenario": row.scenario, "minute": row.minute, "prompt": row.prompt,
                                 "completion": r["text"], "teacher": r["model"], "seconds": r["seconds"],
                                 "credits": r["credits"]})
                fh.flush()
            elif r.get("text"):
                stats["rejected"] += 1                              # an answer with a number that is not in the state
            else:
                stats["no_answer"] += 1
            n = stats["kept"] + stats["rejected"] + stats["no_answer"]
            if n % 50 == 0:
                print(f"{n} asked: {stats}  {time.perf_counter() - t0:.0f} s", flush=True)

    with ThreadPoolExecutor(args.threads) as pool:
        list(pool.map(one, todo.itertuples(index=False)))
    fh.close()
    total = len(pd.read_csv(out))
    print(f"finished: {stats}; {total} rows in {out}; {time.perf_counter() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
