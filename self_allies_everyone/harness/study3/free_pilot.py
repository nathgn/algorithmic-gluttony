"""Wait for the active W=4 smoke, then apply D21 once and run at most the free pilot.

Run from the repo root with python -m self_allies_everyone.harness.study3.free_pilot.
C7 allows one further smoke at W=3 if needed. Failed or previously started queues
require manual inspection. This command never starts a paid job, main run or replay.
"""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path

from ...analysis.study3 import load_jobs, smoke_decision
from ..ledger import PROJECT_ROOT
from .launch import Launcher
from .make_queue import cache_dir, make_queue, write_queue
from .records import digest, lock


def log(message: str) -> None:
    print(datetime.now(timezone.utc).isoformat(), message, flush=True)


def check_caches(jobs: list[dict], replication: Path) -> None:
    for seq in (1, 2):
        entry = next((j for j in jobs if j["stage"] == "record" and j["sequence"] == seq), None)
        if not entry or entry["status"] != "complete" or entry["route"] != "free":
            raise ValueError(f"missing free recording {seq}")
        folder = replication / cache_dir(seq) / f"rep{seq:03d}"
        hashes = {p.name: digest(p) for p in folder.glob("*.json")}
        if len(hashes) != 10 or hashes != entry["provenance"]["cache_sha256"]:
            raise ValueError(f"changed recording {seq}")


def next_queue(jobs: list[dict], replication: Path) -> list[dict]:
    decision = smoke_decision(jobs)
    log(f"D21 {decision['status']} {decision['action']}")
    if any(j["stage"] == "pilot" for j in jobs):
        raise ValueError("pilot already started")
    if decision["status"] == "RESMOKE" and decision["free"][-1]["window"] == 4:
        return make_queue("smoke-free", 31, window=3)
    if decision["status"] != "PASS" or decision["window"] not in (3, 4):
        raise ValueError("no qualifying smoke, inspect the D21 results")
    check_caches(jobs, replication)
    return make_queue("pilot", 31, window=decision["window"])


def run(project: Path = PROJECT_ROOT) -> bool:
    raw = project / "outputs/raw/study3"
    data = project / "data/study3"
    replication = project.parent / "emergent_collusion_replication"
    freeze = (data / "freeze.sha256").read_text().strip()
    with lock(raw / "free_pilot.lock", blocking=False):
        log(f"PID {os.getpid()} waiting for W=4 on freeze {freeze}")
        with lock(raw / "state_smoke-free-w4.lock"):
            pass  # The owning launcher's descriptor stays open through its retries and settlement.
        for _ in range(2):
            with lock(raw / "index.lock"):
                jobs = load_jobs(raw / "index.csv", freeze)
            queue = next_queue(jobs, replication)
            stage = queue[0]["stage"]
            if any(j["route"] != "free" or j["bucket"] for j in queue):
                raise ValueError("free pilot route required")
            if (raw / f"state_{stage}.json").exists():
                raise ValueError(f"inspect prior {stage} launcher before resuming")
            path = data / f"queue_{stage}.jsonl"
            sha = write_queue(queue, path)
            worker = Launcher(path, 4, project=project)
            if worker.queue_hash != sha or (data / "freeze.sha256").read_text().strip() != freeze:
                raise ValueError("queue or experiment changed")
            log(f"launch {path.name} sha256={sha} seed=31 window={queue[0]['window']} jobs={len(queue)}")
            if not worker.run():
                log(f"hold after unsuccessful {stage}")
                return False
            log(f"finished {stage}")
            if stage == "pilot":
                return True
        return False


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
