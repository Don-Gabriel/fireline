"""Paired offline briefing check on 40 public simulator states.

Run with a local llama-server executable and converted GGUF files. See
docs/STUDENT_EVAL.md for the base, LoRA and conversion commands. No model is
downloaded or trained. Keep response text under outputs/ only.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fireline.briefing import unsupported_numbers  # noqa: E402
from fireline.copilot import RULES  # noqa: E402
from scripts.copilot_eval import NUMBER, situations  # noqa: E402

OUT = ROOT / "outputs"
MAX_TOKENS = 256


def check_cases(cases, training):
    prompts = {s["prompt"] for s in cases}
    if len(prompts) != len(cases):
        raise ValueError("duplicate evaluation prompt")
    if prompts.intersection(training):
        raise ValueError("evaluation prompt found in the training file")


def score(prompt, text, finish):
    text = text.strip()
    bad = unsupported_numbers(prompt, text)
    return dict(ok=bool(text) and not bad, answered=bool(text), truncated=finish == "length",
                unsupported=bad, words=len(text.split()), numbers=len(NUMBER.findall(text)))


def paired(base, adapter):
    outcomes = {"both": 0, "base_only": 0, "adapter_only": 0, "neither": 0}
    for rows in (base, adapter):
        if [row["case"] for row in rows] != list(range(len(base))):
            raise ValueError("paired comparison requires one result for each case in order")
    for a, b in zip(base, adapter):
        key = ("both" if b["ok"] else "base_only") if a["ok"] else ("adapter_only" if b["ok"] else "neither")
        outcomes[key] += 1
    return outcomes


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


@contextmanager
def server(args, use_adapter):
    """Own the loopback process and its lifetime. Never contact an existing model endpoint."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    token = secrets.token_hex(32)
    headers = {"Authorization": f"Bearer {token}"}
    command = [args.server, "-m", str(args.model), "--host", "127.0.0.1", "--port", str(port),
               "-t", "5", "-tb", "5", "-ngl", str(args.layers), "-np", str(args.parallel),
               "-c", str(1024 * args.parallel), "-b", "384", "-ub", "96", "--offline",
               "--reasoning", "off", "--jinja", "--no-webui", "--cache-ram", "0"]
    if use_adapter:
        command.extend(["--lora", str(args.adapter)])
    log = OUT / ("student-adapter.log" if use_adapter else "student-base.log")
    with log.open("wb") as stream:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                   env={**os.environ, "LLAMA_API_KEY": token},
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            deadline = time.monotonic() + 900
            with requests.Session() as session:
                session.trust_env = False
                session.headers.update(headers)
                while process.poll() is None and time.monotonic() < deadline:
                    try:
                        ready = session.get(origin + "/health", timeout=2, allow_redirects=False).status_code == 200
                    except (requests.ConnectionError, requests.Timeout):
                        ready = False
                    if ready:
                        adapters = session.get(origin + "/lora-adapters", timeout=5, allow_redirects=False).json()
                        if [float(a["scale"]) for a in adapters] != ([1.] if use_adapter else []):
                            raise RuntimeError("Unexpected active adapter list")
                        yield origin, headers
                        return
                    time.sleep(.25)
                raise RuntimeError(f"Local model server failed to start. See {log}")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def run(args, cases, name):
    start = time.monotonic()
    rows = []
    with server(args, name == "adapter") as (origin, headers):
        def ask(i):
            case = cases[i]
            payload = dict(model="local", temperature=0, seed=0, max_tokens=MAX_TOKENS,
                           messages=[{"role": "system", "content": RULES}, {"role": "user", "content": case["prompt"]}])
            with requests.Session() as session:
                session.trust_env = False
                result = session.post(origin + "/v1/chat/completions", json=payload, headers=headers, timeout=(5, 300),
                                      allow_redirects=False)
                result.raise_for_status()
                reply = result.json()["choices"][0]
            text = (reply["message"]["content"] or "").strip()
            return dict(case=i, scenario=case["scenario"], minute=case["minute"], text=text,
                        **score(case["prompt"], text, reply["finish_reason"]))

        with (OUT / f"student-{name}.jsonl").open("w", encoding="utf-8") as f, ThreadPoolExecutor(args.parallel) as pool:
            for row in pool.map(ask, range(len(cases))):
                rows.append(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                print(f"{name} {len(rows)}/{len(cases)} in {time.monotonic() - start:.1f} s", flush=True)
    return rows


def summary(rows):
    return dict(n=len(rows), answered=sum(r["answered"] for r in rows), passed=sum(r["ok"] for r in rows),
                truncated=sum(r["truncated"] for r in rows),
                without_digits=sum(r["answered"] and not r["numbers"] for r in rows),
                passed_complete=sum(r["ok"] and not r["truncated"] for r in rows),
                mean_words=sum(r["words"] for r in rows) / len(rows),
                mean_numbers=sum(r["numbers"] for r in rows) / len(rows),
                failed_cases=[r["case"] for r in rows if not r["ok"]])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--server", default="llama-server", help="path to a local llama-server executable")
    ap.add_argument("--model", type=Path, default=OUT / "student-Q5_K_M.gguf")
    ap.add_argument("--adapter", type=Path, default=OUT / "student-adapter.gguf")
    ap.add_argument("--layers", type=int, default=0, help="layers to offload, default CPU only")
    ap.add_argument("--parallel", type=int, choices=range(1, 6), default=4)
    args = ap.parse_args()
    if not shutil.which(args.server) or not args.model.is_file() or not args.adapter.is_file():
        ap.error("Provide the local --server executable, --model and --adapter GGUF files. See docs/STUDENT_EVAL.md.")
    OUT.mkdir(exist_ok=True)
    cases = situations(40)
    with (ROOT / "data/briefings_teacher.csv").open(encoding="utf-8-sig") as f:
        check_cases(cases, {row["prompt"] for row in csv.DictReader(f)})
    version = subprocess.run([args.server, "--version"], capture_output=True, text=True, check=True)
    engine = (version.stdout + version.stderr).strip().splitlines()[0]
    print(engine, "starting", len(cases), "pairs", flush=True)
    base = run(args, cases, "base")
    adapter = run(args, cases, "adapter")
    report = dict(situations=len(cases), fires=len({s["scenario"] for s in cases}), credits=0,
                  method="Nonempty answer and no unsupported digits, same check as the hosted briefings.",
                  source="scripts/copilot_eval.py situations(40)", exact_training_prompt_overlap=0,
                  engine=engine, temperature=0, seed=0, max_tokens=MAX_TOKENS, reasoning=False,
                  gpu_layers=args.layers, parallel=args.parallel,
                  model=args.model.name, model_sha256=sha(args.model), adapter_sha256=sha(args.adapter),
                  prompts_sha256=hashlib.sha256(json.dumps([RULES, *[c["prompt"] for c in cases]]).encode()).hexdigest(),
                  base=summary(base), adapter=summary(adapter), paired=paired(base, adapter))
    output = ROOT / "data/results/student.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
