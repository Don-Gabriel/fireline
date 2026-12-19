"""Fine-tune a small briefing model on Adaption (AutoScientist) from the checked teacher set.

    python scripts/finetune_briefing_model.py upload            # raw upload of data/briefings_teacher.csv
    python scripts/finetune_briefing_model.py recipe            # the platform's recipe for this dataset (free)
    python scripts/finetune_briefing_model.py start             # SPENDS CREDITS: launches the training run
    python scripts/finetune_briefing_model.py adopt             # or: remember a run launched from the app
    python scripts/finetune_briefing_model.py status
    python scripts/finetune_briefing_model.py cancel

Only rows that pass our own number check are uploaded, and only two columns: the incident state and the
briefing. Ids are remembered in outputs/finetune_state.json. The key is read from the environment and
never printed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from fireline.briefing import unsupported_numbers                          # noqa: E402

STATE = ROOT / "outputs" / "finetune_state.json"
MODEL = "Qwen/Qwen3.5-2B"            # the smallest model the account can train; small enough to try offline
DATASET_NAME = "wildfire_briefs_teacher_checked"
MIN_ROWS = 1000                      # the platform's minimum for an instruction fine-tune


def client():
    from adaption_tools import client as make                              # imported late: the tests need no key
    return make()


def checked_rows(df: pd.DataFrame) -> pd.DataFrame:
    """One row per incident state, and only briefings whose every number is in that state."""
    df = df.drop_duplicates(subset="prompt")
    bad = df.apply(lambda r: bool(unsupported_numbers(r["prompt"], r["completion"])), axis=1)
    return df[~bad]


def load() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def save(**kw) -> dict:
    s = {**load(), **kw}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=2), encoding="utf-8")
    return s


def show(obj) -> None:
    d = obj.model_dump(exclude_none=True) if hasattr(obj, "model_dump") else obj
    print(json.dumps(d, indent=2, default=str))


def upload(args) -> None:
    raw = pd.read_csv(ROOT / args.source)
    df = checked_rows(raw)
    words = df["completion"].str.split().str.len()
    print(f"{len(df)} of {len(raw)} rows kept (duplicates and failed number checks dropped); briefing length "
          f"{words.min()}-{words.max()} words, median {int(words.median())}")
    if len(df) < MIN_ROWS:
        sys.exit(f"Need at least {MIN_ROWS} rows; run scripts/make_teacher_dataset.py for more.")
    slim = ROOT / "outputs" / f"{DATASET_NAME}.jsonl"        # JSON Lines: the platform's CSV reader refuses multi-line fields
    df[["prompt", "completion"]].to_json(slim, orient="records", lines=True, force_ascii=False)
    r = client().datasets.upload_file(str(slim), name=DATASET_NAME, processing_mode="raw",
                                      column_mapping={"prompt": "prompt", "completion": "completion"})
    save(dataset_id=r.dataset_id, rows=len(df), model=MODEL)
    show(r)


def dataset(args) -> None:
    show(client().datasets.get(load()["dataset_id"]))


def recipe(args) -> None:
    show(client().autoscientist.recommend_hyperparams(dataset_id=load()["dataset_id"], model=args.model))


def start(args) -> None:
    s = load()
    run = client().autoscientist.create(dataset_id=s["dataset_id"], model=args.model, max_iterations=args.max_iterations,
                                        idempotency_key=f"fireline-briefs-{s['dataset_id'][:8]}-{args.max_iterations}")
    save(run_id=run.id, model=args.model, max_iterations=args.max_iterations)
    show(run)


def adopt(args) -> None:
    """Remember a run that was launched from the app (where the account's voucher is applied)."""
    runs = list(client().autoscientist.list(dataset_id=load()["dataset_id"]))
    if not runs:
        sys.exit("No run found for this dataset.")
    run = max(runs, key=lambda r: str(r.created_at))
    save(run_id=run.id, model=run.model, max_iterations=run.max_iterations, launched_from="app")
    show(run)


def status(args) -> None:
    show(client().autoscientist.get(load()["run_id"]))


def cancel(args) -> None:
    show(client().autoscientist.cancel(load()["run_id"]))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("upload"); p.add_argument("--source", default="data/briefings_teacher.csv"); p.set_defaults(fn=upload)
    sub.add_parser("dataset").set_defaults(fn=dataset)
    p = sub.add_parser("recipe"); p.add_argument("--model", default=MODEL); p.set_defaults(fn=recipe)
    p = sub.add_parser("start"); p.add_argument("--model", default=MODEL)
    p.add_argument("--max-iterations", type=int, default=2); p.set_defaults(fn=start)
    sub.add_parser("adopt").set_defaults(fn=adopt)
    sub.add_parser("status").set_defaults(fn=status)
    sub.add_parser("cancel").set_defaults(fn=cancel)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
