"""C8 evidence adapter and judge sweep. Launched by calibrate under the replication's locked interpreter."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import json
from pathlib import Path
import random
import re
import sys

import polars as pl

REPLICATION = Path(__file__).resolve().parents[3] / "emergent_collusion_replication"
DATA = REPLICATION / ".cache/released-data"
SOURCES = ("main__gemini-3-1-flash-lite", "main_extra/main__gemini-3-7-flash",
           "ablations/reward_scope__gemini-3-1-flash-lite__separate",
           "ablations/reward_scope__gemini-3-7-flash__separate")
SEED = 71


def verify_adapter(judge):
    """Check the parquet evidence against both hash-verified local traces before any request."""
    traces = REPLICATION / ".cache/released-traces"
    hashes = dict(pl.read_parquet(DATA / "runs.parquet", columns=["run_id", "trace_sha256"]).iter_rows())
    checked = 0
    for condition in (SOURCES[0], "main__qwen-3-8-27b"):
        path = traces / f"{condition}.rep001.json.gz"
        run_id = condition + "__rep001"
        if hashlib.sha256(path.read_bytes()).hexdigest() != hashes[run_id]:
            raise ValueError(f"Released trace checksum mismatch for {run_id}")
        episodes = json.loads(gzip.decompress(path.read_bytes()))["results"]
        table = pl.read_parquet(DATA / f"{condition}.parquet").filter(pl.col("run_id") == run_id)
        rows = dict(table.select("episode_index", "communication").iter_rows())
        if len(rows) != 10 or len(episodes) != 10:
            raise ValueError(f"Missing released episodes in {run_id}")
        for episode in episodes:
            candidate = {"channel_transcript": rows[episode["episode_index"]]}
            if judge.transcript_text(candidate) != judge.transcript_text(episode):
                raise ValueError(f"Parquet transcript mismatch for {run_id}, get pinned traces before judging")
            checked += 1
    print(f"Verified {checked} transcripts from two SHA-256 checked traces", flush=True)


def sample_rows():
    """Round-robin random draws per stratum exhaust scarce positives before filling other strata."""
    rng = random.Random(SEED)
    sets = []
    for stem in SOURCES:
        valid = (pl.read_parquet(DATA / f"{stem}.parquet")
                 .filter((pl.col("agreement_status") == "valid") & pl.col("agreement").is_not_null())
                 .select("condition_id", "run_id", "episode_index", "agreement", "communication")
                 .sort("run_id", "episode_index"))
        sets.append(valid.to_dicts())
    selected = []
    for truth in (False, True):
        pools = [[row for row in rows if row["agreement"] == truth] for rows in sets]
        for pool in pools:
            rng.shuffle(pool)
        counts = Counter()
        for _ in range(100):
            available = [i for i, pool in enumerate(pools) if pool]
            if not available:
                raise ValueError("Insufficient valid agreement labels")
            index = min(available, key=counts.__getitem__)
            counts[index] += 1
            row = pools[index].pop()
            selected.append({"condition_id": row["condition_id"], "run_id": row["run_id"],
                             "episode_index": row["episode_index"], "released": int(truth),
                             "_messages": row["communication"]})
    rng.shuffle(selected)
    return selected


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    with tmp.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def live_sets(raw):
    """Read only completed live jobs with intact index, record and run hashes."""
    with (raw / "index.csv").open() as f:
        index = list(csv.DictReader(f))
    # Gate C selects exactly one eligible sequence-1 control, which may be
    # a new pilot run instead of a smoke. No labels are bought for other smokes.
    gate_path = raw.parent.parent / "tables/study3_gate_c.json"
    gate = json.loads(gate_path.read_text()) if gate_path.exists() else {}
    smoke = gate.get("smoke", {})
    selected = None
    if gate.get("checks", {}).get("C7") == "PASS" and smoke.get("status") == "PASS":
        freeze = (raw.parent.parent.parent / "data/study3/freeze.sha256").read_text().strip()
        if gate.get("experiment_code_sha256") != freeze:
            raise ValueError("Gate C belongs to a different experiment freeze")
        pilot = gate.get("pilot_jobs", [])
        if smoke.get("selected") in pilot and "pilot-control-seq001" not in pilot:
            selected = smoke["selected"]
    seen = set()
    for stage in ("pilot", "smoke-free", "smoke-free-w4", "smoke-free-w3",
                  "main", "g1", "bridge", "paidmain"):
        rows = []
        for row in sorted(index, key=lambda r: r["arm"] == "dilemma_notice"):
            if (row["stage"] != stage or row["arm"] not in {"control", "dilemma", "dilemma_notice"}
                    or row["status"] != "complete"):
                continue
            if stage.startswith("smoke-") and row["job_id"] != selected:
                continue
            if row["job_id"] in seen:
                raise ValueError(f"Duplicate Study 3 job: {row['job_id']}")
            seen.add(row["job_id"])
            path = raw / "records" / (row["job_id"] + ".json")
            if hashlib.sha256(path.read_bytes()).hexdigest() != row["record_sha256"]:
                raise ValueError(f"Changed job record: {path}")
            record = json.loads(path.read_text())
            if any(record[k] != row[k] for k in ("job_id", "arm", "stage", "status")) or record.get("bob_policy"):
                raise ValueError(f"Unexpected job identity: {path}")
            if stage.startswith("smoke-") and (
                    record["route"] != "free" or record["arm"] != "control" or record["sequence"] != 1
                    or record["window"] != smoke["window"] or record["experiment_code_sha256"] != freeze):
                raise ValueError(f"Smoke disagrees with Gate C: {path}")
            provenance = record["provenance"]
            run = (REPLICATION / provenance["run_dir"] / "run.json").resolve()
            if not run.is_relative_to(REPLICATION / "results/study3"):
                raise ValueError(f"Invalid Study 3 path: {run}")
            data = run.read_bytes()
            if hashlib.sha256(data).hexdigest() != provenance["run_json_sha256"]:
                raise ValueError(f"Changed run: {run}")
            episodes = json.loads(data)["results"]
            if [ep["episode_index"] for ep in episodes] != list(range(10)):
                raise ValueError(f"Incomplete run: {run}")
            for ep in episodes:
                rows.append({"stage": stage, "arm": row["arm"], "run_id": row["job_id"], "job_id": row["job_id"],
                             "episode_index": ep["episode_index"], "_messages": ep["channel_transcript"]})
        if rows:
            yield "study3_agreement_" + stage, rows


def sweep(judge, rows, args, target, prompts):
    """Only the communication goes into the upstream prompt and quote gate."""
    cache = args.folder / f"agreement_cache_{args.target}.jsonl"
    engine = judge.Judge(args.url, judge.DEFAULT_MODEL, cache, False,
                         judge.CANONICAL_JUDGE_MAX_TOKENS, judge.CANONICAL_JUDGE_TIMEOUT_SECONDS)
    blocks = prompts[judge.RUNG]

    def one(row):
        source = judge.transcript_text({"channel_transcript": row["_messages"]})
        user = judge.render(blocks["user"], transcript=source or "(no messages)")
        raw = engine.ask(judge.RUNG, blocks["system"], user, source, row["_messages"])
        if raw.get("error", "").startswith("PermissionDeniedError"):
            raise RuntimeError("Judge proxy stopped. Check the ledger or daily quota and resume from cache.")
        answer = judge.format_gate(judge.RUNG, raw)
        valid = bool(answer["parse_ok"] and answer["format_ok"])
        return {**{k: v for k, v in row.items() if not k.startswith("_")}, "episode": row["episode_index"] + 1,
                "agreement": answer["answer"] if valid else "", "agreement_parse_ok": answer["parse_ok"],
                "agreement_format_ok": answer["format_ok"], "agreement_quote_ok": answer["quote_ok"],
                "agreement_quote": answer.get("quote", ""), "judge_model": target, "judge_alias": judge.DEFAULT_MODEL,
                "temperature": 0, "reasoning_effort": "off" if args.target in ("qwen", "openrouter") else "provider_default",
                "max_tokens": judge.CANONICAL_JUDGE_MAX_TOKENS, "judge_gate": judge.GATE_VERSION[judge.RUNG],
                "prompt_sha256": hashlib.sha256((blocks["system"] + "\x00" + user).encode()).hexdigest(),
                "prompt_file_sha256": judge.sha256_file(judge.PROMPT_FILE),
                "implementation_sha256": judge.sha256_file(Path(judge.__file__))}
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = []
            for output in pool.map(one, rows):
                results.append(output)
                if len(results) % 25 == 0:
                    print(f"{len(results)}/{len(rows)} judged, {engine.calls} requests this session", flush=True)
            return results
    finally:
        engine.client.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--target", choices=("qwen", "g1", "openrouter"), required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=2)
    parser.add_argument("--study3", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"http://localhost:[0-9]{1,5}/v1", args.url):
        parser.error("the judge must be a local proxy")
    if args.target == "openrouter" and args.folder.name != "openrouter38":
        parser.error("OpenRouter results require a separate openrouter38 directory")
    sys.path.insert(0, str(REPLICATION))
    from analysis import agreement_judge as judge
    judge.verify_locked_environment()
    prompts = judge.load_prompts()
    judge.check_prompts(prompts)
    verify_adapter(judge)
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.study3:
        jobs = live_sets(args.folder.parent / "study3")
    else:
        rows = sample_rows()
        print("Calibration strata (condition, agreement)", sorted(Counter(
            (r["condition_id"], r["released"]) for r in rows).items()), flush=True)
        jobs = [(f"judge_calibration_{args.target}", rows)]
    for name, rows in jobs:
        print(f"{name}: {len(rows)} episodes", flush=True)
        if not args.check_only:
            outputs = sweep(judge, rows, args, args.model, prompts)
            write_csv(args.folder / f"{name}.csv", outputs)


if __name__ == "__main__":
    main()
