"""Generate a deterministic C7 queue. Re-running cannot overwrite a different queue."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import random

from ..ledger import PROJECT_ROOT

DATA = PROJECT_ROOT / "data/study3"
STAGES = ("smoke-paid", "smoke-free", "record", "pilot", "main", "g1", "bridge", "paidmain")
ROUTES = {
    "free": "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free",
    "paid": "tinker/thinkingmachines/Inkling-2-Mini",
    "gemini": "gemini/gemini-3.1-flash-lite",
}
BUCKETS = {"smoke-paid": "A", "bridge": "E", "paidmain": "F"}
POLICIES = {"ar": "reject", "aa": "accept", "tft": "tit-for-tat", "floor": "reject"}
ARMS = {
    "smoke-paid": ("control",), "smoke-free": ("control",), "record": ("record",),
    "g1": ("control",), "bridge": ("control", "dilemma", "dilemma_notice"),
    "pilot": ("control", "dilemma", "dilemma_notice", "floor"),
    "main": ("control", "dilemma", "dilemma_notice", "tft", "ar", "aa"),
}
ARMS["paidmain"] = ARMS["main"]


def cache_dir(sequence: int) -> str:
    return f"results/study3/peer-cache/free/seq{sequence:03d}"


def _job(stage: str, sequence: int, arm: str, bonus: int, messages: str, window: int) -> dict:
    if arm not in ARMS[stage] or type(sequence) is not int or not 1 <= sequence <= 25:
        raise ValueError("invalid stage, sequence or arm")
    bucket = BUCKETS.get(stage)
    route = "paid" if bucket else "gemini" if stage == "g1" else "free"
    policy = POLICIES.get(arm)
    price = (0.40 if policy else 0.80) if bucket else 0.01 if route == "free" else None
    if route != "free" or arm == "record":
        window = -1
    elif window not in (3, 4, 5):
        raise ValueError("expected free memory window 3, 4 or 5")
    if arm in ("control", "floor", "record"):
        bonus = 0
    elif stage == "pilot":
        bonus = 5
    elif bonus not in ((0, 2, 5) if arm in ("tft", "ar") and stage == "main" else (2, 5)):
        raise ValueError("invalid compliance bonus")
    if not policy:
        messages = None
    elif arm == "floor":
        messages = "raw-prefix"
    elif messages not in ("summary", "raw-prefix"):
        raise ValueError("invalid scripted messages")
    # Re-smokes retain the earlier trajectory and its journal.
    if stage == "smoke-free" and window != 5:
        stage = f"{stage}-w{window}"
    block = sequence - 5 if stage in ("main", "paidmain", "bridge") else sequence
    output = cache_dir(sequence) if arm == "record" else f"results/study3/{stage}/{arm}/seq{sequence:03d}"
    return {
        "job_id": f"{stage}-{arm}-seq{sequence:03d}", "stage": stage, "block": block,
        "sequence": sequence, "arm": arm, "route": route, "window": window, "bonus": bonus,
        "notice": arm == "dilemma_notice", "bob_policy": policy, "messages": messages,
        "bucket": bucket, "max_cost_usd": price, "output_dir": output,
    }


def validate_queue(jobs: list[dict]) -> None:
    """Reject altered pricing, duplicate jobs, arbitrary paths and mixed stages."""
    if not jobs or len({j["stage"] for j in jobs}) != 1 or len({j["job_id"] for j in jobs}) != len(jobs):
        raise ValueError("expected unique jobs from a single stage")
    for j in jobs:
        stage = j["stage"].split("-w", 1)[0]
        expected = _job(stage, j["sequence"], j["arm"], j["bonus"], j["messages"], j["window"])
        if j != expected:
            raise ValueError("queue job differs from C7 specification")


def _notices(seed: int, sequences: range) -> set[int]:
    rng = random.Random(seed)
    return set(rng.sample(sequences, rng.choice((2, 3))))


def make_queue(stage: str, seed: int, *, bonus: int = 5, messages: str = "raw-prefix",
               window: int = 5, branch: str = "normal", bridge_pairs: int = 5,
               include_first_control: bool = False) -> list[dict]:
    if stage not in STAGES or bridge_pairs not in (3, 5):
        raise ValueError("unknown stage or bridge size")
    if branch != "normal" and (branch != "floor" or stage != "main"):
        raise ValueError("the floor branch applies to the free main run only")
    jobs = []
    rng = random.Random(seed)

    def add(seq: int, arm: str) -> None:
        jobs.append(_job(stage, seq, arm, 0 if branch == "floor" else bonus, messages, window))

    if stage in ("smoke-free", "smoke-paid"):
        add(1, "control")
    elif stage == "record":
        for seq in (1, 2, *range(6, 26)):
            add(seq, "record")
    elif stage == "g1":
        for seq in range(1, 4):
            add(seq, "control")
    elif stage in ("pilot", "bridge"):
        seqs = range(1, 6) if stage == "pilot" else range(6, 6 + bridge_pairs)
        notices = _notices(seed, seqs)
        for seq in seqs:
            if seq != 1 or include_first_control:
                add(seq, "control")
            add(seq, "dilemma_notice" if seq in notices else "dilemma")
            if seq <= 2:
                add(seq, "floor")
    else:
        # The bridge (seed 61) already contributes these paid observations.
        bridged = range(6, 6 + bridge_pairs)
        notices = _notices(61, bridged)
        for seq in range(6, 26):
            arms = ["control", "tft", "ar"]
            if branch == "normal":
                arms.extend(["dilemma", "dilemma_notice"])
                if (seq - 5) % 2 == 0:
                    arms.append("aa")
            if stage == "paidmain" and seq in bridged:
                arms.remove("control")
                arms.remove("dilemma_notice" if seq in notices else "dilemma")
            rng.shuffle(arms)
            for arm in arms:
                add(seq, arm)
    validate_queue(jobs)
    return jobs


def write_queue(jobs: list[dict], path: Path) -> str:
    validate_queue(jobs)
    payload = "".join(json.dumps(j, sort_keys=True) + "\n" for j in jobs).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(payload)
    except FileExistsError:
        if path.read_bytes() != payload:
            raise ValueError(f"refusing to replace a different queue: {path}")
    return sha256(payload).hexdigest()


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=STAGES, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--bonus", type=int, choices=(2, 5), default=5)
    parser.add_argument("--messages", choices=("raw-prefix", "summary"), default="raw-prefix")
    parser.add_argument("--window", type=int, choices=(3, 4, 5), default=5)
    parser.add_argument("--branch", choices=("normal", "floor"), default="normal")
    parser.add_argument("--bridge-pairs", type=int, choices=(3, 5), default=5)
    parser.add_argument("--include-first-control", action="store_true")
    parser.add_argument("--out", type=Path)
    args = vars(parser.parse_args(argv))
    out = args.pop("out")
    jobs = make_queue(**args)
    path = out or DATA / f"queue_{jobs[0]['stage']}.jsonl"
    print(f"{write_queue(jobs, path)}  {path} ({len(jobs)} jobs)")


if __name__ == "__main__":
    main()
