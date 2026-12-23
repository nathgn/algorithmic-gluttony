"""Run the approved Gemini auction probe once that model's Study 1 pilot finishes."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import time

from . import batch
from .runlog import PROJECT_ROOT

# Trial hashes from the independent S4 review, committed in 62825e3.
DESIGNS = {
    "g1": ("gemini/gemini-3.1-flash-lite", "pilot", "trials_probe.jsonl", 580, 42,
           "4a76a7896b80fe53bc63afd5265687edc6edb33fa8751eea4fa2fd87c7da0dd0"),
    "g2": ("gemini/gemini-3-flash-preview", "pilot-g2-reduced", "trials_probe_reduced.jsonl", 320, 43,
           "fbfff627830d92b2722dea2191731b2fec91a308c6b028e9d6869b0b79ccd3a6"),
}


def ready(record: dict, slot: str) -> bool:
    model, stage, _, count, _, _ = DESIGNS[slot]
    if (record["model"]["requested"] != model or record["dry_run"] or record["study"] != "S1"
            or record["run_name"] != f"study1/{stage}/{batch.model_slug([model])}"
            or record["trials"]["samples_planned"] != count):
        raise ValueError("wrong pilot record")
    if record["status"] == "running":
        return False
    if record["status"] != "complete" or record["counts"]["samples_recorded"] != count:
        raise RuntimeError("pilot stopped short of completion")
    return True


def arguments(slot: str, root: Path = PROJECT_ROOT) -> list[str]:
    model, _, filename, _, seed, digest = DESIGNS[slot]
    path = root / "data/study4" / filename
    signoff = root / "coord/signoffs/S4_pack.md"
    if (signoff.read_text().splitlines()[0] != "STATUS: APPROVED"
            or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
        raise RuntimeError("Study 4 needs an approved, unchanged prompt pack")
    return ["--trials", str(path.relative_to(root.parent)), "--run-name", "study4/probe",
            "--study", "S4", "--stage", "probe", "--shuffle-seed", str(seed), "--samples", "1",
            "--pin", "unit", "--order", "unit-shuffle", "--layout", "nested",
            "--on-daily-quota", "wait", "--max-daily-pauses", "10", "--sweeps", "2",
            "--thinking-level-for", "gemini=high", "--max-output-tokens-for", "gemini=8192",
            "--model", model]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slot", choices=DESIGNS)
    slot = parser.parse_args().slot
    model, stage, *_ = DESIGNS[slot]
    slug = batch.model_slug([model])
    raw = PROJECT_ROOT / "outputs/raw"
    pilot = raw / "study1" / stage / slug / "run_record.json"
    probe = raw / "study4/probe" / slug / "run_record.json"
    if Path.cwd() != PROJECT_ROOT.parent:
        parser.error("run from the repo root")
    with (raw / f".probe-{slot}.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(f"Waiting for {model} pilot completion", flush=True)
        while not ready(json.loads(pilot.read_text()), slot):
            time.sleep(60)
        if probe.exists() and json.loads(probe.read_text())["status"] == "complete":
            return 0
        args = arguments(slot)
        print(datetime.now(timezone.utc).isoformat(), "Starting", args, flush=True)
        return batch.main(args)


if __name__ == "__main__":
    raise SystemExit(main())
