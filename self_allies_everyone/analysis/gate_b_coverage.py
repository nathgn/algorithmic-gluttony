"""Recover both deployments' coverage at the archived first Study 1 Gate B timestamp.

Run offline from the repository root with
python -m self_allies_everyone.analysis.gate_b_coverage

The original first look used the deployment that finished core A first. This audit
also uses complete matched contrasts then available on the other deployment. It
only writes outputs/tables/gate_b_coverage and never refreshes the first look.
"""
from __future__ import annotations

import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path

from . import study1
from ..harness import batch


STAMP = "2026-12-24T10:04:33.303259+00:00"
PARTS = {
    "k10_pairs_k4": ("7f67c78e7b50cc2ea2146801ae8b216b9e768043d0f502b7c8659fd2607c20bf", 25),
    "core_a_k4": ("03578f2c93549f5cb9625f6fcdc5eceb2db80b00a02d39a2c2d5bd3a260446cb", 21),
}
FROZEN = {
    "study1_pilot_summary.json": "57ce5c94f336416575f19b2a1c73301794867eb614fa52e60370274218e7a290",
    "study1_pilot_estimands.csv": "a5188077aa094c3f2e28fcbb5460eeca4279e39af32dc2be88ebd86738e4d24b",
}
FIRST_SHA = "bcb09c100fcd1875ef0b3cc842a66b3ddf134c4f49e00ad2c41bde770f341265"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_hash(path, expected):
    require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, f"Source changed: {path}")


def latest_at(rows, cutoff):
    """Never let retries or a resumed batch after the cutoff overwrite this snapshot."""
    latest = {}
    for row in rows:
        when = datetime.fromisoformat(row["recorded_at"])
        if when > cutoff:
            continue
        key = row["trial_id"], row["sample_index"]
        if key not in latest or when >= latest[key][0]:
            latest[key] = when, row
    return [latest[key][1] for key in sorted(latest)]


def snapshot(root, part, model, slot, cutoff):
    digest, seed = PARTS[part]
    path = root / f"data/study1/trials_conf_{part}.jsonl"
    check_hash(path, digest)
    trials = {t.trial_id: t for t in batch.load_trials(path)}
    name = f"study1/confirmatory/{part}/{batch.model_slug([model])}"
    folder = root / "outputs/raw" / name
    run = json.loads((folder / "run_record.json").read_text())
    settings = run["settings"]
    require(not run["dry_run"] and run["model"]["requested"] == model and run["run_name"] == name
            and run["trials"]["sha256"] == digest and settings["shuffle_seed"] == seed + 100 * slot
            and settings["pin"] == "unit" and settings["order"] == "unit-shuffle", f"Wrong run: {name}")
    with (folder / "calls.jsonl").open() as stream:
        rows = latest_at(map(json.loads, stream), cutoff)
    for row in rows:
        tid = row["trial_id"]
        trial = trials.get(tid)
        require(trial is not None and row["sample_index"] == 0 and row["key"] == f"{tid}::0"
                and row["record_type"] == "sample" and row["stage"] == "confirmatory"
                and row["run_name"] == name and row["requested_model"] == row["served_model"] == model
                and row["settings_sha256"] == settings["settings_sha256"]
                and row["prompt_sha256"] == trial.prompt_sha256 and row["trial"] == trial.meta
                and row["unit_id"] == trial.meta["matched_set_id"], f"Unexpected sample: {name}/{tid}")
        parsed, _ = batch.parse_reply(trial, row["text"])
        require(row["status"] == "ok" and parsed.ok and row["choice"] == parsed.choice
                and row["choice_label"] == trial.labels_by_id[parsed.choice]
                and row["correct"] == batch._is_correct(trial, parsed), f"Invalid response: {name}/{tid}")
    responses = study1.responses_from_records([t.meta for t in trials.values()], rows)
    audit = {
        "run": name, "scheduled": len(trials), "recorded": len(rows),
        "latest_recorded_at": max(r["recorded_at"] for r in rows),
        "trials_sha256": digest,
        "snapshot_sha256": hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
    }
    return responses, audit


def main(root: Path = study1.PROJECT_ROOT):
    tables = root / "outputs/tables"
    registered = tables / "registered_lite"
    for name, digest in FROZEN.items():
        check_hash(registered / name, digest)
    check_hash(tables / "gate_b_first/study1_confirmatory_gate_b.csv", FIRST_SHA)
    first = (root / "reports/study1_gate_b.md").read_text().split("## First look\n\n", 1)[1].splitlines()[0]
    require(first == STAMP, "First-look timestamp changed")
    cutoff = datetime.fromisoformat(first)
    frozen = json.loads((registered / "study1_pilot_summary.json").read_text())
    models = [frozen["primary_model"], frozen["replication_model"]]
    with (registered / "study1_pilot_estimands.csv").open(newline="") as stream:
        pilots = list(csv.DictReader(stream))
    responses, sources = [], []
    for slot, model in enumerate(models):
        for part in PARTS:
            samples, source = snapshot(root, part, model, slot, cutoff)
            responses.extend(samples)
            sources.append(source)
    require([s["recorded"] for s in sources] == [160, 1040, 160, 36], "Unexpected first-look coverage")
    require(len({(r.model, r.trial_id, r.sample_index) for r in responses}) == len(responses),
            "Duplicate sample across shards")
    estimates = study1.estimate_all(responses, estimands=[
        study1.mutual(4), study1.mutual(10), study1.received_main(10),
    ])
    passed, looks = study1.gate_b_look(estimates, models, pilots)
    for row in looks:
        key = row["model"], row["estimand"]
        if row["source"] == "confirmatory":
            row["n_sets"] = estimates[key[0]][key[1]].n_sets
        else:
            row["n_sets"] = int(next(p["n_sets"] for p in pilots if (p["model"], p["estimand"]) == key))
    expected = {(m, "mut_k4"): ("confirmatory", n) for m, n in zip(models, (80, 3))}
    expected.update({(m, "mut_k10"): ("confirmatory", 80) for m in models})
    expected.update({(m, "R_k10"): ("pilot", 40) for m in models})
    actual = {(r["model"], r["estimand"]): (r["source"], r["n_sets"]) for r in looks}
    require(len(looks) == 6 and actual == expected, "Unexpected contrast coverage")
    out = tables / "gate_b_coverage"
    out.mkdir(exist_ok=True)
    study1.write_csv(out / "contrasts.csv", looks)
    summary = dict(first_look_utc=first, archived_gate_b_sha256=FIRST_SHA, sources=sources,
                   confirmatory_responses=len(responses), gate_b_passes=passed,
                   bootstrap_resamples=study1.DEFAULT_RESAMPLES, analysis_seed=study1.DEFAULT_SEED)
    (out / "coverage.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"{len(responses)} responses at {first}, Gate B passes = {passed}")


if __name__ == "__main__":
    main()
