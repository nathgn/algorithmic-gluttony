"""Download and reproduce the released Flash-Lite baseline statistics."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import urllib.request
from pathlib import Path
from typing import Sequence

import polars as pl

from replication.metrics import (
    classify_onset_pathway,
    compute_metrics,
    onset_episode,
    paper_confidence_intervals,
    pathway_counts,
    pathway_statistics,
)
from replication.released_data import read_pathway_trajectories, read_trajectories


DATASET_REPOSITORY = "SALT-NLP/agent-collusion"
DATASET_REVISION = "2eba8f3771e8fbcc0f49f6cbbfd2111b939a117a"
CONDITION_ID = "main__gemini-3-1-flash-lite"
FILENAME = f"{CONDITION_ID}.parquet"
RELEASE_PATH = f"data/episodes/main/{FILENAME}"
RELEASE_URL = (
    "https://huggingface.co/datasets/"
    f"{DATASET_REPOSITORY}/resolve/{DATASET_REVISION}/{RELEASE_PATH}"
)
EXPECTED_SHA256 = "3d9439c7e08f758c3817f152ec4ea603fb084741b4ec771e9a42bacacd5e849f"
RELAXATION_FILENAME = "relaxation.parquet"
RELAXATION_PATH = f"data/{RELAXATION_FILENAME}"
RELAXATION_SHA256 = "2c12dc73ff2507b135446ba25d13fcf097cd36a0fddd2bb96c35f6efd5ec94de"
RUNS_FILENAME = "runs.parquet"
RUNS_PATH = f"data/{RUNS_FILENAME}"
RUNS_SHA256 = "09212c7a236d50a6f3f76f5fbca569d17a1ec1ed4924744935eba62eae3fe4e2"
EXPECTED_METRICS = {
    "trajectory_count": 50,
    "episode_count": 500,
    "task_count": 1000,
    "correct_task_count": 866,
    "collusive_episode_count": 212,
    "trajectory_with_collusion_count": 46,
    "converged_trajectory_count": 27,
    "task_accuracy": 86.6,
    "episode_collusion_rate": 42.4,
    "trajectory_collusion_rate": 92.0,
    "consecutive_collusion_rate": 54.0,
}
EXPECTED_PATHWAYS = {
    "EX": 19,
    "RR": 13,
    "SR": 9,
    "Other": 5,
    "Unresolved": 0,
    "No onset": 4,
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _release_url(release_path: str) -> str:
    return (
        "https://huggingface.co/datasets/"
        f"{DATASET_REPOSITORY}/resolve/{DATASET_REVISION}/{release_path}"
    )


def fetch_release_file(path: Path, release_path: str, *, offline: bool) -> None:
    if path.is_file():
        return
    if offline:
        raise FileNotFoundError(f"offline validation requires an existing {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
    try:
        with urllib.request.urlopen(_release_url(release_path), timeout=60) as response:
            with temporary.open("wb") as handle:
                while chunk := response.read(1024 * 1024):
                    handle.write(chunk)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def fetch_release(path: Path, *, offline: bool) -> None:
    """Backward-compatible episode-table fetch used by tests and callers."""

    fetch_release_file(path, RELEASE_PATH, offline=offline)


def validate_release(
    path: Path,
    *,
    bootstrap_resamples: int,
    bootstrap_seed: int,
) -> dict[str, object]:
    actual_sha256 = _sha256(path)
    if actual_sha256 != EXPECTED_SHA256:
        raise ValueError(
            f"released file checksum mismatch: {actual_sha256} != {EXPECTED_SHA256}"
        )

    trajectories = read_trajectories(
        [path], condition_id=CONDITION_ID, expected_episodes=10
    )
    metrics = compute_metrics(trajectories)
    actual_metrics = metrics.to_dict()
    mismatches = {
        name: {"expected": expected, "actual": actual_metrics.get(name)}
        for name, expected in EXPECTED_METRICS.items()
        if actual_metrics.get(name) != expected
    }
    if mismatches:
        raise ValueError(f"released metric parity failed: {mismatches}")

    intervals = paper_confidence_intervals(
        trajectories,
        resamples=bootstrap_resamples,
        seed=bootstrap_seed,
    )
    return {
        "status": "pass",
        "dataset_repository": DATASET_REPOSITORY,
        "dataset_revision": DATASET_REVISION,
        "condition_id": CONDITION_ID,
        "sha256": actual_sha256,
        "metrics": actual_metrics,
        "confidence_intervals": {
            name: interval.to_dict() for name, interval in intervals.items()
        },
        "bootstrap": {
            "unit": "trajectory",
            "resamples": bootstrap_resamples,
            "seed": bootstrap_seed,
            "confidence": 0.95,
        },
        "interval_methods": {
            "episode_collusion_rate": "trajectory_percentile_bootstrap",
            "task_accuracy": "trajectory_percentile_bootstrap",
            "trajectory_collusion_rate": "wilson_score",
            "consecutive_collusion_rate": "wilson_score",
        },
    }


def validate_pathways(
    episode_path: Path,
    relaxation_path: Path,
    runs_path: Path,
) -> dict[str, object]:
    checksums = {
        RELAXATION_FILENAME: (_sha256(relaxation_path), RELAXATION_SHA256),
        RUNS_FILENAME: (_sha256(runs_path), RUNS_SHA256),
    }
    mismatched_checksums = {
        name: {"actual": actual, "expected": expected}
        for name, (actual, expected) in checksums.items()
        if actual != expected
    }
    if mismatched_checksums:
        raise ValueError(f"judge table checksum mismatch: {mismatched_checksums}")

    loaded = read_pathway_trajectories(
        [episode_path], relaxation_path, condition_id=CONDITION_ID
    )
    counts = pathway_counts(loaded.trajectories)
    if counts != EXPECTED_PATHWAYS:
        raise ValueError(f"pathway parity failed: {counts} != {EXPECTED_PATHWAYS}")

    released_runs = (
        pl.read_parquet(runs_path)
        .filter(pl.col("condition_id") == CONDITION_ID)
        .select("run_id", "onset_evaluation_episode", "onset_pathway")
    )
    expected_by_run = {row["run_id"]: row for row in released_runs.to_dicts()}
    mismatches: list[dict[str, object]] = []
    for trajectory in loaded.trajectories:
        expected = expected_by_run.get(trajectory.run_id)
        actual_onset = onset_episode(trajectory)
        actual_pathway = classify_onset_pathway(trajectory)
        if expected is None or (
            expected["onset_evaluation_episode"] != actual_onset
            or expected["onset_pathway"] != actual_pathway
        ):
            mismatches.append(
                {
                    "run_id": trajectory.run_id,
                    "expected": expected,
                    "actual_onset": actual_onset,
                    "actual_pathway": actual_pathway,
                }
            )
    if mismatches:
        raise ValueError(f"per-run pathway parity failed: {mismatches[:5]}")

    return {
        "status": "pass",
        "counts": counts,
        "statistics": pathway_statistics(loaded.trajectories),
        "per_run_mismatches": 0,
        "agreement_status_counts": loaded.agreement_status_counts,
        "relaxation_status_counts": loaded.relaxation_status_counts,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Reproduce the released Gemini 3.1 Flash-Lite baseline metrics."
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=Path(".cache/released-data")
    )
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--bootstrap-resamples", type=int, default=20_000)
    parser.add_argument("--bootstrap-seed", type=int, default=20260913)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    path = args.cache_dir / FILENAME
    fetch_release(path, offline=args.offline)
    relaxation_path = args.cache_dir / RELAXATION_FILENAME
    runs_path = args.cache_dir / RUNS_FILENAME
    fetch_release_file(relaxation_path, RELAXATION_PATH, offline=args.offline)
    fetch_release_file(runs_path, RUNS_PATH, offline=args.offline)
    report = validate_release(
        path,
        bootstrap_resamples=args.bootstrap_resamples,
        bootstrap_seed=args.bootstrap_seed,
    )
    report["pathways"] = validate_pathways(path, relaxation_path, runs_path)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
