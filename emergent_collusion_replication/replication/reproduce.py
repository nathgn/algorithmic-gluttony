"""Recompute the paper's tables and figures from its released data.

    python -m replication.reproduce            # every part
    python -m replication.reproduce ablations  # one part

No model is called. Each part writes its tables to ``paper_tables/`` with one
file of checks that puts the paper's printed numbers beside ours. The paper
repeats many numbers, and so do the checks. The command fails if any number
disagrees and is not listed as a known difference.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from importlib import import_module
from pathlib import Path
from typing import Sequence

from replication.conditions import DEFAULT_CACHE
from replication.paper_values import OUTPUT_DIR, check_rows, write_csv


# Each module has tables(cache_dir, offline) and checks(cache_dir, offline), and
# KNOWN_DIFFERENCES, which maps a check's (source, label) to the reason.
PARTS = {
    "main": "replication.paper_main",
    "ablations": "replication.paper_ablations",
    "peers": "replication.paper_peers",
}


def run_part(
    name: str, cache_dir: Path, output_dir: Path, offline: bool
) -> tuple[str, int, int, list[str]]:
    """Write one part's files; return its name, check count, matches and problems."""

    module = import_module(PARTS[name])
    for table, rows in module.tables(cache_dir=cache_dir, offline=offline).items():
        write_csv(output_dir / f"{table}.csv", rows)
    checks = module.checks(cache_dir=cache_dir, offline=offline)
    keys = [(item.source, item.label) for item in checks]
    if len(set(keys)) != len(keys):
        raise ValueError(f"{name} repeats a check")
    known = module.KNOWN_DIFFERENCES
    rows = check_rows(checks)
    for row, key in zip(rows, keys, strict=True):
        row["note"] = known.get(key, "")
    write_csv(output_dir / f"checks_{name}.csv", rows)
    differ = {key for key, item in zip(keys, checks, strict=True) if not item.matches}
    problems = [f"{name}: {key} differs from the paper" for key in sorted(differ - set(known))]
    problems += [f"{name}: {key} is listed as different but matches" for key in sorted(set(known) - differ)]
    return name, len(checks), len(checks) - len(differ), problems


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("parts", nargs="*", metavar="part", help=f"any of: {', '.join(PARTS)}")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--offline", action="store_true", help="use only files already downloaded")
    args = parser.parse_args(argv)
    names = args.parts or list(PARTS)
    if unknown := set(names) - set(PARTS):
        parser.error(f"unknown part: {', '.join(sorted(unknown))}")

    problems: list[str] = []
    with ProcessPoolExecutor(max_workers=len(names)) as pool:
        jobs = [
            pool.submit(run_part, name, args.cache_dir, args.output_dir, args.offline)
            for name in names
        ]
        for job in jobs:
            name, total, matching, found = job.result()
            print(f"{name}: {matching} of {total} printed numbers match")
            problems += found
    if problems:
        raise SystemExit("\n".join(problems))


if __name__ == "__main__":
    main()
