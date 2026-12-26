"""Trial files and one serial worker per model for the rebuilt Studies 3, 4 and 5.

    uv run --frozen python -m self_allies_everyone.harness.sensitivity.run make          # write trial files, check hashes
    uv run --frozen python -m self_allies_everyone.harness.sensitivity.run run inkling|lite
    uv run --frozen python -m self_allies_everyone.harness.sensitivity.run status        # counts only, no results

``gates`` decides the order. Trial files are rebuilt from the frozen builders and must match the
manifest. Nothing is sent unless the tag ``sae-sensitivity-v1`` holds the working copies of the frozen files.
"""
from __future__ import annotations

import fcntl
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from functools import cache
from pathlib import Path
from typing import Any

from ...analysis import sensitivity as A
from .. import batch
from .. import followup as F
from ..ledger import DEFAULT_LEDGER_PATH, SENSITIVITY_TOTAL_USD, sensitivity_registered
from ..runlog import file_sha256
from ..study1.make_trials import dumps_jsonl
from . import allocation, auctions, gates, verdicts

BUILDERS = {**allocation.FILES, **verdicts.FILES, **auctions.FILES}
ORDER_SEED = {name: 41 + i for i, name in enumerate(BUILDERS)}
# Dollars per Flash-Lite call, on the high side of the plan's estimates. Calibration replaces the Study 3 value.
ESTIMATE = {"S5v2": .0017, "S3v2": .0021, "S4v2": .0010}
NEEDS_MONEY, WAITING = 3, 4  # exit codes


def make(manifest_path: Path = A.DATA / "manifest.json") -> dict[str, Any]:
    """Build every trial file. The manifest is written once; later calls only compare."""
    manifest = {}
    for name, build in BUILDERS.items():
        trials = build()
        ids = [t["trial_id"] for t in trials]
        if len(set(ids)) != len(ids):
            raise ValueError(f"{name}: repeated trial ids")
        manifest[name] = {"trials": len(trials), "sha256": F.write(A.DATA / f"{name}.jsonl", trials)}
    F.publish(manifest_path, json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


@cache
def _manifest() -> dict[str, Any]:
    return json.loads((A.DATA / "manifest.json").read_text())


def trial_file(name: str) -> Path:
    path = A.DATA / f"{name}.jsonl"
    if not path.exists():
        F.publish(path, dumps_jsonl(BUILDERS[name]()))
    if file_sha256(path) != _manifest()[name]["sha256"]:
        raise ValueError(f"{name}: the trial file differs from the registered one")
    return path


def done(slot: str, name: str) -> bool:
    record = A.folder(name, slot) / "run_record.json"
    if not record.exists():
        return False
    F.read_answers(A.folder(name, slot), trial_file(name), A.MODELS[slot])
    return json.loads(record.read_text())["status"] == "complete"


def rows(slot: str, name: str) -> list[dict[str, Any]]:
    trial_file(name)
    return A.load(name, slot)


def when(slot: str, name: str) -> datetime:
    """When a finished run was first complete."""
    sessions = json.loads((A.folder(name, slot) / "run_record.json").read_text())["sessions"]
    return min(datetime.fromisoformat(s["finished_at"]) for s in sessions if s["status"] == "complete")


def study_of(name: str) -> str:
    return f"S{name[1]}v2"


def cost_per_call(slot: str, study: str) -> float:
    record = A.folder("s3_calibration", slot) / "run_record.json"
    if study == "S3v2" and done(slot, "s3_calibration"):
        return 1.1 * json.loads(record.read_text())["cost"]["worst_case_usd"] / 40
    return ESTIMATE[study]


def affordable(slot: str, name: str) -> tuple[bool, str]:
    """A paid run starts only if all of it should fit under the authorized limit. It is never cut to fit."""
    if slot != "lite":
        return True, "free"
    log = A.folder(name, slot) / "calls.jsonl"
    left = _manifest()[name]["trials"] - (len(F.read_answers(log.parent, trial_file(name), A.MODELS[slot])) if log.exists() else 0)
    spent = json.loads(DEFAULT_LEDGER_PATH.read_text())["by_bucket"]["M"]["worst_case_usd"]
    need = left * cost_per_call(slot, study_of(name))
    text = f"{name}: {left} calls, about ${need:.2f}; ${spent:.2f} of ${SENSITIVITY_TOTAL_USD:.2f} spent"
    return spent + need <= SENSITIVITY_TOTAL_USD, text


def optional_decision(slot: str) -> dict[str, Any] | None:
    """The saved decision, or the one made now. A saved one is never replaced."""
    path = A.RAW / f"{slot}.optional.json"
    if not path.exists():
        decision = gates.optional_run(slot, done, rows, when, datetime.now(timezone.utc))
        if decision is None:
            return None
        F.publish(path, json.dumps(decision, indent=1) + "\n")
    return json.loads(path.read_text())


def arguments(slot: str, name: str) -> list[str]:
    args = F.arguments(slot, study_of(name), "x", trial_file(name), ORDER_SEED[name] + (100 if slot == "inkling" else 0))
    args[args.index("--stage") + 1] = "sensitivity"
    args[args.index("--run-name") + 1] = f"sensitivity/{name}"
    return args


def run(slot: str) -> int:
    if not sensitivity_registered():
        raise ValueError("the sae-sensitivity-v1 registration tag is missing or its files changed")
    A.RAW.mkdir(parents=True, exist_ok=True)
    with (A.RAW / f"{slot}.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        lock.truncate(0)
        lock.write(str(os.getpid()))
        lock.flush()
        while True:
            name, notes = gates.next_run(slot, done, rows)
            if name is None:
                for note in notes:
                    print(f"{slot}: {note}", flush=True)
                decision = optional_decision(slot)
                if decision is None:
                    print(f"{slot}: the optional run waits for the other model's Study 3, or for the deadline.", flush=True)
                    return WAITING
                name = decision["run"]
                if name is None or done(slot, name):
                    return 0
            fits, text = affordable(slot, name)
            print(f"{slot}: next {text}", flush=True)
            if not fits:
                print(f"{slot}: stopped before {name}. It would pass the authorized limit.", flush=True)
                return NEEDS_MONEY
            code = batch.main(arguments(slot, name))
            if code or not done(slot, name):
                return code or 2


def status() -> list[str]:
    """Progress without results."""
    out = []
    for slot in A.MODELS:
        for name in BUILDERS:
            log = A.folder(name, slot) / "calls.jsonl"
            if log.exists():
                seen = {json.loads(line)["trial_id"]: json.loads(line)["status"] for line in log.read_text().splitlines()}
                out.append(f"{slot:8} {name:16} {len(seen):4}/{_manifest()[name]['trials']:<4} {dict(Counter(seen.values()))}")
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["make"]:
        print(json.dumps(make(), indent=1))
    elif sys.argv[1:] == ["status"]:
        print("\n".join(status()))
    elif len(sys.argv) == 3 and sys.argv[1] == "run" and sys.argv[2] in A.MODELS:
        raise SystemExit(run(sys.argv[2]))
    else:
        raise SystemExit(__doc__)
