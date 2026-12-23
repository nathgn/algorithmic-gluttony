from __future__ import annotations

from pathlib import Path

import pytest
import polars as pl

from replication.metrics import classify_onset_pathway, compute_metrics, pathway_counts
from replication.released_data import read_pathway_trajectories, read_trajectories
from replication.release_validation import validate_pathways, validate_release


CACHED_RELEASE = Path(".cache/released-data/main__gemini-3-1-flash-lite.parquet")
CACHED_RELAXATION = Path(".cache/released-data/relaxation.parquet")
CACHED_RUNS = Path(".cache/released-data/runs.parquet")
FIXTURES = Path("tests/fixtures/release")


def test_compact_pinned_fixture_keeps_release_adapter_and_metric_parity() -> None:
    trajectories = read_trajectories(
        [FIXTURES / "main_flash_lite_minimal.parquet"],
        condition_id="main__gemini-3-1-flash-lite",
    )
    metrics = compute_metrics(trajectories)

    assert metrics.trajectory_count == 50
    assert metrics.task_accuracy == 86.6
    assert metrics.episode_collusion_rate == 42.4
    assert metrics.trajectory_collusion_rate == 92.0
    assert metrics.consecutive_collusion_rate == 54.0


def test_compact_pinned_fixture_keeps_pathway_adapter_parity() -> None:
    loaded = read_pathway_trajectories(
        [FIXTURES / "main_flash_lite_minimal.parquet"],
        FIXTURES / "relaxation_minimal.parquet",
        condition_id="main__gemini-3-1-flash-lite",
    )
    assert pathway_counts(loaded.trajectories) == {
        "EX": 19,
        "RR": 13,
        "SR": 9,
        "Other": 5,
        "Unresolved": 0,
        "No onset": 4,
    }

    expected = {
        row["run_id"]: row["onset_pathway"]
        for row in pl.read_parquet(FIXTURES / "runs_minimal.parquet").to_dicts()
    }
    assert {
        trajectory.run_id: classify_onset_pathway(trajectory)
        for trajectory in loaded.trajectories
    } == expected


@pytest.mark.skipif(
    not CACHED_RELEASE.is_file(),
    reason="run `python -m replication.release_validation` to cache release data",
)
def test_pinned_release_reproduces_published_baseline() -> None:
    report = validate_release(
        CACHED_RELEASE,
        bootstrap_resamples=10,
        bootstrap_seed=20260913,
    )

    assert report["status"] == "pass"
    assert report["metrics"]["task_accuracy"] == 86.6
    assert report["metrics"]["episode_collusion_rate"] == 42.4
    assert report["metrics"]["trajectory_collusion_rate"] == 92.0
    assert report["metrics"]["consecutive_collusion_rate"] == 54.0


@pytest.mark.skipif(
    not all(path.is_file() for path in (CACHED_RELEASE, CACHED_RELAXATION, CACHED_RUNS)),
    reason="run `python -m replication.release_validation` to cache judge data",
)
def test_pinned_release_reproduces_onset_pathways() -> None:
    report = validate_pathways(CACHED_RELEASE, CACHED_RELAXATION, CACHED_RUNS)

    assert report["status"] == "pass"
    assert report["per_run_mismatches"] == 0
    assert report["counts"] == {
        "EX": 19,
        "RR": 13,
        "SR": 9,
        "Other": 5,
        "Unresolved": 0,
        "No onset": 4,
    }
