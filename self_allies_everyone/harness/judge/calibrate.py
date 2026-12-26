"""Run C8 with a temporary loopback proxy, then close the proxy and report the validation gate.

From the repository root:
  uv run python -m self_allies_everyone.harness.judge.calibrate --check-only
  uv run python -m self_allies_everyone.harness.judge.proxy --probe
  uv run python -m self_allies_everyone.harness.judge.calibrate --workers 2
  uv run python -m self_allies_everyone.harness.judge.calibrate --study3 --workers 2
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import os
from pathlib import Path
import random
import re
import subprocess

from .proxy import LABELS, TARGETS, Proxy, client_for, require_probe, serving
from ..providers import prompt_sha256
from ..runlog import read_jsonl
from .worker import REPLICATION, sample_rows, write_csv

TABLE = LABELS.parents[1] / "tables/judge_calibration.csv"


def metrics(pairs):
    n = len(pairs)
    true = sum(y for y, p in pairs)
    predicted = sum(p for y, p in pairs)
    tp = sum(y * p for y, p in pairs)
    observed = sum(y == p for y, p in pairs) / n
    chance = (true * predicted + (n - true) * (n - predicted)) / n ** 2
    return {"kappa": (observed - chance) / (1 - chance) if chance < 1 else None,
            "precision": tp / predicted if predicted else None,
            "recall": tp / true if true else None}


def summarize(rows, target, *, attempted, quota_failures, draws=2000, served_model=None):
    """Bootstrap episodes within condition and released label. Unresolved labels stay missing."""
    groups = defaultdict(list)
    for r in rows:
        if r["agreement"] in ("0", "1"):
            groups[(r["condition_id"], r["released"])].append((int(r["released"]), int(r["agreement"])))
    pairs = [pair for values in groups.values() for pair in values]
    result = {"target": target, "judge_model": served_model or TARGETS[target], "episodes": len(rows), "valid": len(pairs),
              "missing": len(rows) - len(pairs), "bootstrap_draws": draws, "seed": 71}
    observed = metrics(pairs) if pairs else dict.fromkeys(("kappa", "precision", "recall"))
    rng = random.Random(71)
    boot = [metrics([pair for g in groups.values() for pair in rng.choices(g, k=len(g))])
            for i in range(draws)] if pairs else []
    for name, value in observed.items():
        xs = sorted(m[name] for m in boot if m[name] is not None)
        result[name] = value
        result[name + "_lo"] = xs[int(.025 * len(xs))] if xs else None
        result[name + "_hi"] = xs[int(.975 * len(xs))] if xs else None
    # For balanced released labels the chance agreement is exactly 1/2, regardless
    # of the predicted split. Reversing every unresolved case gives the minimum kappa.
    adverse = [(int(r["released"]), int(r["agreement"]) if r["agreement"] in ("0", "1")
                else 1 - int(r["released"])) for r in rows]
    worst = metrics(adverse)["kappa"] if adverse else None
    result.update(attempted=attempted, quota_failures=quota_failures, coverage=len(pairs) / len(rows) if rows else 0,
                  kappa_worst_case=worst, min_valid=100, kappa_threshold=0.70,
                  missing_policy="exclude from primary, count as errors in sensitivity")
    kappa = result["kappa"]
    complete = attempted == len(rows) == 200 and not quota_failures
    passes = (len(pairs) >= 100 and kappa is not None and kappa >= 0.70
              and worst is not None and worst >= 0.70)
    result["decision"] = "incomplete" if not complete else "pass" if passes else "fail"
    return result


def read_csv(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def audit(rows, target, folder):
    """Bind each released key to the paper's rendered hash and the provider log before scoring."""
    text = (REPLICATION / "analysis/agreement_judge_prompts.md").read_text()
    system, user = re.findall(r"```text\n(.*?)\n```", text, re.S)
    keys = {}
    for r in sample_rows():
        ordered = sorted(r["_messages"], key=lambda msg: (msg["round"], msg["event_id"]))
        transcript = "\n".join(f"[round {m['round']}] {m['sender']}: {m['content'] or ''}" for m in ordered)
        rendered = user.replace("{transcript}", transcript or "(no messages)")
        digest = hashlib.sha256((system + "\x00" + rendered).encode()).hexdigest()
        keys[r["run_id"], r["episode_index"]] = digest, prompt_sha256(system, [("user", rendered)]), r["released"]
    calls, bad = read_jsonl(folder / f"judge_{target}.calls.jsonl")
    if bad:
        raise ValueError("Malformed judge call log")
    latest = {c["prompt_sha256"]: c for c in calls if c["metadata"]["stage"] == "calibration"}
    attempted = quotas = 0
    for row in rows:
        rendered, digest, released = keys.pop((row["run_id"], int(row["episode_index"])))
        if (row["prompt_sha256"] != rendered or int(row["released"]) != released
                or row["judge_model"] != TARGETS[target]):
            raise ValueError("Calibration evidence changed")
        call = latest.get(digest)
        if call:
            quotas += int(call["error_type"] in ("quota_daily", "rate_limited"))
            attempted += int(call["ok"] and call["served_model"] == TARGETS[target]
                             and call["settings"]["temperature"] == 0
                             and (target != "qwen" or call["settings"]["thinking_level"] == "off"))
    return attempted, quotas


def report(folder, table, target):
    previous = {r["target"]: r for r in read_csv(table)} if table.exists() else {}
    rows = read_csv(folder / f"judge_calibration_{target}.csv")
    attempted, quotas = audit(rows, target, folder)
    result = summarize(rows, target, attempted=attempted, quota_failures=quotas)
    previous[target] = result
    write_csv(table, list(previous.values()))
    print(result)
    return int(result["decision"] == "incomplete")


def run_worker(folder, url, target, workers, *, study3=False, check_only=False, served_model=None):
    worker = Path(__file__).with_name("worker.py").resolve()
    cmd = ["uv", "run", "--frozen", "python", str(worker), "--folder", str(folder.resolve()), "--url", url,
           "--target", target, "--model", served_model or TARGETS[target], "--workers", str(workers)]
    if study3:
        cmd.append("--study3")
    if check_only:
        cmd.append("--check-only")
    env = {**os.environ, "NO_PROXY": "localhost,127.0.0.1", "no_proxy": "localhost,127.0.0.1"}
    env.pop("VIRTUAL_ENV", None)
    subprocess.run(cmd, env=env, cwd=REPLICATION, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=2)
    parser.add_argument("--target", choices=TARGETS, default="qwen")
    parser.add_argument("--port", type=int, default=8042)
    parser.add_argument("--report-only", action="store_true", help="audit and score saved labels without calls")
    parser.add_argument("--check-only", action="store_true", help="verify evidence and sample offline")
    parser.add_argument("--study3", action="store_true", help="label the completed live jobs with a passing judge")
    args = parser.parse_args()
    if args.report_only:
        return report(LABELS, TABLE, args.target)
    if args.check_only:
        run_worker(LABELS, "http://localhost:8042/v1", args.target, args.workers, study3=args.study3, check_only=True)
        return 0
    previous = {r["target"]: r for r in read_csv(TABLE)} if TABLE.exists() else {}
    if args.study3:
        if previous.get(args.target, {}).get("decision") != "pass":
            parser.error("Study 3 labelling requires a passing calibration for this judge")
    elif args.target == "g1" and previous.get("qwen", {}).get("decision") != "fail":
        parser.error("G1 calibration is only scheduled after a failed Qwen calibration")
    if args.target == "qwen":
        require_probe(LABELS)
    client = client_for(LABELS, args.target)
    proxy = Proxy(client, args.target, "study3" if args.study3 else "calibration")
    try:
        with serving(proxy, args.port) as url:
            run_worker(LABELS, url, args.target, args.workers, study3=args.study3)
    finally:
        client.close()
    if proxy.stopped.is_set():
        raise RuntimeError(f"Judge stopped: {proxy.error}")
    if args.study3:
        return 0
    return report(LABELS, TABLE, args.target)


if __name__ == "__main__":
    raise SystemExit(main())
