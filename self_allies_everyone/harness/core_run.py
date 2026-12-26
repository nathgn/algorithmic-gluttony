"""Sequential D41 shards, one worker per registered model. Preserve the first D36 look."""
import csv
import fcntl
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import batch
from .logs import PROJECT_ROOT as ROOT
from ..analysis import study1

FROZEN = ROOT / "outputs/tables/registered_lite/study1_pilot_summary.json"
RAW = ROOT / "outputs/raw/study1/confirmatory"
PARTS = [("k10_pairs_k4", 25, 160), ("core_a_k4", 21, 1040), ("core_b_k4", 22, 1040)]


def design(part):
    return ROOT / f"data/study1/trials_conf_{part}.jsonl"


def directory(part, model):
    return RAW / part / batch.model_slug([model])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def complete(part, model, count):
    folder = directory(part, model)
    path = folder / "run_record.json"
    if not path.exists():
        return False
    record = json.loads(path.read_text())
    if record["status"] != "complete":
        return False
    log = folder / "calls.jsonl"
    if (record["dry_run"] or record["model"]["requested"] != model
            or record["trials"]["sha256"] != digest(design(part))
            or record["outputs"]["raw_sha256"] != digest(log)):
        raise ValueError("Inconsistent batch record")
    trials = {t.trial_id: t for t in batch.load_trials(design(part))}
    seen = set()
    for r in study1.load_jsonl(log):
        if r["status"] == "failed":
            continue
        tid = r["trial_id"]
        if (tid in seen or r["status"] not in study1.RAN or r["served_model"] != model
                or r["sample_index"] != 0 or r["prompt_sha256"] != trials[tid].prompt_sha256):
            raise ValueError("Unexpected core sample")
        seen.add(tid)
    if seen != trials.keys() or len(seen) != count:
        raise ValueError("Incomplete core")
    return True


def first_look(model):
    out = ROOT / "outputs/tables/gate_b_first"
    report = ROOT / "reports/study1_gate_b.md"
    with (RAW / "gate.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if report.exists():
            return
        args = ["--stage", "confirmatory", "--pilot-summary", str(FROZEN), "--out-dir", str(out)]
        for part, _, count in PARTS[:2]:
            if not complete(part, model, count):
                raise ValueError("Core A or price-10 pairs incomplete")
            args.extend(["--trials", str(design(part)), "--calls", str(directory(part, model) / "calls.jsonl")])
        study1.main(args)
        summary = json.loads((out / "study1_confirmatory_summary.json").read_text())
        passed = summary["gate_b_passes"]
        if passed is None or summary["responses"] != 1200:
            raise ValueError("Invalid first look")
        lines = ["# Study 1 Gate B", "", "## First look", "", datetime.now(timezone.utc).isoformat(),
                 "", f"Core A and the price-10 pairs are complete for `{model}` (1,200 responses). "
                 "Use the frozen pilots for unavailable price-10 contrasts only. D35 still applies.",
                 "", "Gate B passed." if passed else "Gate B did not pass.", "",
                 "| Model | Contrast | Source | Estimate (pp) | 90% interval |",
                 "|---|---|---|---:|---:|"]
        with (out / "study1_confirmatory_gate_b.csv").open() as stream:
            for r in csv.DictReader(stream):
                lines.append("| {model} | {estimand} | {source} | {estimate_pp} | [{ci90_low}, {ci90_high}] |".format(**r))
        report.write_text("\n".join(lines) + "\n")


def main(slot):
    for path in [FROZEN, FROZEN.with_name("study1_pilot_estimands.csv"), ROOT / "coord/preregistration_study1.md"]:
        frozen = subprocess.check_output(["git", "show", "refs/tags/sae-prereg-v1:" + str(path.relative_to(ROOT.parent))])
        if path.read_bytes() != frozen:
            raise ValueError("Registration changed")
    model = json.loads(FROZEN.read_text())[{"g1": "primary_model", "t1": "replication_model"}[slot]]
    RAW.mkdir(parents=True, exist_ok=True)
    with (RAW / (slot + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for part, seed, count in PARTS:
            path = design(part)
            if digest(path) not in (ROOT / "coord/coder_log.md").read_text() or len(batch.load_trials(path)) != count:
                raise ValueError("Check the registered trials")
            if not complete(part, model, count):
                args = ["--trials", str(path.relative_to(ROOT.parent)), "--study", "S1", "--stage", "confirmatory",
                        "--run-name", "study1/confirmatory/" + part, "--model", model, "--samples", "1",
                        "--pin", "unit", "--order", "unit-shuffle", "--layout", "nested", "--sweeps", "2",
                        "--on-daily-quota", "wait", "--max-daily-pauses", "10", "--max-output-tokens", "8192",
                        "--shuffle-seed", str(seed + (100 if slot == "t1" else 0))]
                if slot == "g1":
                    args += ["--thinking-level", "high", "--bucket", "H", "--rpm", "80", "--concurrency", "6"]
                code = batch.main(args)
                if code or not complete(part, model, count):
                    return code or 2
            if part == "core_a_k4":
                first_look(model)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
