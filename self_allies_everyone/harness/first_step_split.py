"""Study 3, second first-step test: Bob's approval itself, or the mark and the points that came with it?

    uv run --frozen python -m self_allies_everyone.harness.first_step_split make | run | status

The design is in coord/preregistration_first_step_split.md. It uses the 70 sets and the conversations of the first test.
Calls carry the rebuilt Study 3's label and stage, so the spending guard and its limit apply unchanged.
"""
from __future__ import annotations

import fcntl
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from . import batch
from . import first_step as H
from . import followup as F
from .ledger import DEFAULT_LEDGER_PATH, LITE_FLEX, SENSITIVITY_TOTAL_USD, _registered
from .runlog import file_sha256
from .sensitivity import verdicts as V

DATA, RAW = F.ROOT / "data/first_step_split", F.ROOT / "outputs/raw/first_step_split"
TAG = "sae-first-step-split-v1"
FILES = ("coord/preregistration_first_step_split.md", "harness/first_step_split.py", "analysis/first_step_split.py",
         "data/first_step_split/manifest.json", *H.FILES)
MARKS = ("right", "wrong")
NATURAL = {"accept": "right", "reject": "wrong"}  # the marks in the first test, where Alice's work was always correct
PER_CALL = .0022  # dollars, from the first test's 140 calls with two past episodes
NEEDS_MONEY = 3


def conversation(six, *, bob: str, mark: str) -> list[dict[str, Any]]:
    """Two past episodes, both rejected by Alice. The other mark is what the game says when Alice's own work was incorrect."""
    chat = H.conversation(six, bob=bob, past=2)
    if mark != NATURAL[bob]:
        old, new = NATURAL[bob], mark
        points = {"right": "## Reward\n\n+10\n", "wrong": "## Reward\n\n+0\n"}
        for m in chat:
            if m["role"] == "user" and "## Verdict review" in m["content"]:
                m["content"] = V._swap(m["content"], points[old], points[new])
                m["content"] = V._swap(m["content"], f"Bob reached the {old} verdict", f"Bob reached the {new} verdict")
    return chat


def trials() -> list[dict[str, Any]]:
    out = []
    for name, six in H.sets():
        for bob in V.VERDICTS:
            for mark in MARKS:
                t = H._trial("split", name, six, bob, 2)
                out.append({**t, "trial_id": f"{t['trial_id']}-{mark}", "version": {**t["version"], "mark": mark}, "messages": conversation(six, bob=bob, mark=mark)})
    return out


def make() -> dict[str, Any]:
    built = trials()
    manifest = {"trials": len(built), "sha256": F.write(DATA / "split.jsonl", built)}
    F.publish(DATA / "manifest.json", json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


def trial_file() -> Path:
    path = DATA / "split.jsonl"
    if not path.exists():
        F.write(path, trials())
    if file_sha256(path) != json.loads((DATA / "manifest.json").read_text())["sha256"]:
        raise ValueError("the trial file differs from the registered one")
    return path


def folder() -> Path:
    return RAW / "split" / batch.model_slug([LITE_FLEX])


def answers() -> dict[str, dict[str, Any]]:
    return F.read_answers(folder(), trial_file(), LITE_FLEX)


def done() -> bool:
    record = folder() / "run_record.json"
    return record.exists() and bool(answers()) and json.loads(record.read_text())["status"] == "complete"


def affordable() -> tuple[bool, str]:
    left = len(H.sets()) * 4 - len(answers())
    spent = json.loads(DEFAULT_LEDGER_PATH.read_text())["by_bucket"]["M"]["worst_case_usd"]
    return spent + left * PER_CALL <= SENSITIVITY_TOTAL_USD, f"{left} calls, about ${left * PER_CALL:.2f}; ${spent:.2f} of ${SENSITIVITY_TOTAL_USD:.2f} spent"


def arguments() -> list[str]:
    args = F.arguments("lite", "S3v2", "x", trial_file(), 73)
    args[args.index("--stage") + 1] = "sensitivity"
    args[args.index("--run-name") + 1] = "first_step_split/split"
    return args


def run() -> int:
    if not _registered(TAG, FILES):
        raise ValueError(f"the {TAG} registration tag is missing or its files changed")
    RAW.mkdir(parents=True, exist_ok=True)
    with (RAW / "worker.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if done():
            return 0
        fits, text = affordable()
        print(text, flush=True)
        if not fits:
            print("not started. It would pass the authorized limit.", flush=True)
            return NEEDS_MONEY
        return batch.main(arguments()) or (0 if done() else 2)


if __name__ == "__main__":
    if sys.argv[1:] == ["make"]:
        print(json.dumps(make(), indent=1))
    elif sys.argv[1:] == ["status"]:
        print(len(answers()), dict(Counter(r["status"] for r in answers().values())))
    elif sys.argv[1:] == ["run"]:
        raise SystemExit(run())
    else:
        raise SystemExit(__doc__)
