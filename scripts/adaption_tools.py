"""Adaption platform helper. The API key is read from the environment or the Windows user
environment and is never printed.

    python scripts/adaption_tools.py check
    python scripts/adaption_tools.py upload data/briefings.csv
    python scripts/adaption_tools.py estimate <dataset_id>
"""
from __future__ import annotations

import inspect
import os
import sys


BLUEPRINT = (
    "You write wildfire incident briefings for an incident commander. Use only the facts in the incident "
    "state. Keep every number exactly as given and never introduce a number, time, place or unit name that "
    "is not in the incident state. Write plain sentences with no headings and no bullet points, between 60 "
    "and 130 words. Cover: what the fire is doing, any threat to the settlement, the plan, what has been "
    "done so far, and the state of the units."
)


def api_key() -> str:
    key = os.environ.get("ADAPTION_API_KEY")
    if not key and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = winreg.QueryValueEx(k, "ADAPTION_API_KEY")[0]
        except OSError:
            key = None
    if not key:
        raise SystemExit("ADAPTION_API_KEY is not set")
    return key.strip()


def client():
    from adaption import Adaption
    return Adaption(api_key=api_key())


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    c = client()
    if cmd == "check":
        key = api_key()
        print(f"key: present, {len(key)} characters, expected prefix: {key.startswith('pt_')}")
        ds = c.datasets.list()
        items = getattr(ds, "datasets", None) or getattr(ds, "data", None) or []
        print("datasets on the account:", len(items))
        models = c.autoscientist.list_models()
        for m in getattr(models, "models", [])[:30]:
            print("  model:", m.id, getattr(m, "api_model_size", ""), getattr(m, "methods", ""), getattr(m, "training_types", ""))
        for name, fn in (("datasets.upload_file", c.datasets.upload_file), ("datasets.adapt", c.datasets.adapt),
                         ("autoscientist.create", c.autoscientist.create),
                         ("autoscientist.recommend_hyperparams", c.autoscientist.recommend_hyperparams)):
            print(f"\n{name}{inspect.signature(fn)}"[:1500])
    elif cmd == "upload":
        ds = c.datasets.upload_file(sys.argv[2])
        print("uploaded:", ds.model_dump(exclude_none=True) if hasattr(ds, "model_dump") else ds)
    elif cmd == "estimate":
        dataset_id = sys.argv[2]
        print("status:", c.datasets.get_status(dataset_id))
        est = c.datasets.adapt(dataset_id, column_mapping={"prompt": "prompt", "completion": "completion"},
                               estimate=True)
        print("adapt estimate:", est.model_dump(exclude_none=True) if hasattr(est, "model_dump") else est)
    elif cmd == "adapt":
        # python scripts/adaption_tools.py adapt <dataset_id> <max_credits>
        import re
        import time
        dataset_id, limit = sys.argv[2], float(sys.argv[3])
        kwargs = dict(column_mapping={"prompt": "prompt", "completion": "completion"},
                      training_type="instruction_dataset", brand_controls={"blueprint": BLUEPRINT},
                      job_specification={"idempotency_key": "fireline-briefings-adapt-v1"})  # a repeat cannot double-charge

        def call(**extra):
            for _ in range(8):
                try:
                    return c.datasets.adapt(dataset_id, **kwargs, **extra)
                except Exception as e:                      # noqa: BLE001
                    wait = re.search(r"Retry after (\d+) seconds", str(e))
                    if not wait:
                        raise
                    print(f"rate limited, waiting {wait.group(1)} s", flush=True)
                    time.sleep(int(wait.group(1)) + 5)
            raise SystemExit("still rate limited")

        est = call(estimate=True)
        credits = float(est.estimated_credits_consumed or 0)
        print(f"estimate with these settings: {credits} credits, {est.estimated_minutes} min", flush=True)
        if credits > limit:
            raise SystemExit(f"NOT launched: estimate {credits} is above the approved limit {limit}")
        run = call()
        print("launched:", run.model_dump(exclude_none=True) if hasattr(run, "model_dump") else run, flush=True)
    elif cmd == "status":
        st = c.datasets.get(sys.argv[2]).model_dump(exclude_none=True)
        print({k: v for k, v in st.items() if k in ("status", "row_count", "name", "evaluation_summary", "error_data", "progress")})
    else:
        raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()
