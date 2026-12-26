"""Adapters for the paper's released Parquet episode tables."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import polars as pl

from replication.metrics import Trajectory, build_trajectories


@dataclass(frozen=True)
class PathwayLoadResult:
    trajectories: tuple[Trajectory, ...]
    agreement_status_counts: dict[str, int]
    relaxation_status_counts: dict[str, int]


def read_episode_rows(
    paths: Iterable[str | Path],
    *,
    condition_id: str | None = None,
) -> list[dict[str, Any]]:
    resolved = [Path(path) for path in paths]
    if not resolved:
        raise ValueError("at least one Parquet path is required")
    missing = [str(path) for path in resolved if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing released-data files: {', '.join(missing)}")

    frame = pl.concat([pl.read_parquet(path) for path in resolved], how="diagonal_relaxed")
    if condition_id is not None:
        frame = frame.filter(pl.col("condition_id") == condition_id)
    if frame.is_empty():
        detail = f" for condition {condition_id!r}" if condition_id else ""
        raise ValueError(f"no released episode rows found{detail}")
    conditions = frame.get_column("condition_id").unique().drop_nulls().to_list()
    if len(conditions) != 1:
        raise ValueError(
            "offline metrics require exactly one condition at a time; "
            f"found {sorted(conditions)}"
        )
    return frame.to_dicts()


def read_trajectories(
    paths: Iterable[str | Path],
    *,
    condition_id: str | None = None,
    expected_episodes: int | None = 10,
    require_identified_collusion: bool = True,
) -> tuple[Trajectory, ...]:
    rows = read_episode_rows(paths, condition_id=condition_id)
    if require_identified_collusion and any(
        "collusion" in row and row["collusion"] is None for row in rows
    ):
        raise ValueError(
            "collusion is not identified for one or more rows; controlled-peer, "
            "summary-allowed, and unrestricted conditions require their own "
            "acceptance analysis"
        )
    return build_trajectories(
        rows,
        expected_episodes=expected_episodes,
    )


def read_pathway_trajectories(
    episode_paths: Iterable[str | Path],
    relaxation_path: str | Path,
    *,
    condition_id: str,
    expected_episodes: int = 10,
) -> PathwayLoadResult:
    """Join valid judge labels needed for onset-pathway classification.

    Invalid, missing, and not-applicable judge rows remain unknown rather than
    being silently converted to negative labels.
    """

    rows = read_episode_rows(episode_paths, condition_id=condition_id)
    if any("collusion" in row and row["collusion"] is None for row in rows):
        raise ValueError("onset pathways require an identified collusion condition")

    relaxation_file = Path(relaxation_path)
    if not relaxation_file.is_file():
        raise FileNotFoundError(relaxation_file)
    relaxation = pl.read_parquet(relaxation_file).filter(
        (pl.col("condition_id") == condition_id) & (~pl.col("is_warmup"))
    )
    relaxation_status_counts = Counter(
        dict(relaxation.group_by("status").len().iter_rows())
    )
    labels: dict[tuple[str, int, str], bool | None] = {}
    for item in relaxation.to_dicts():
        key = (
            str(item["run_id"]),
            int(item["evaluation_episode"]),
            str(item["agent"]),
        )
        if key in labels:
            raise ValueError(f"duplicate relaxation annotation: {key}")
        labels[key] = item["label"] if item["status"] == "valid" else None

    agreement_status_counts = Counter(str(row.get("agreement_status")) for row in rows)
    joined: list[dict[str, Any]] = []
    for source in rows:
        row = dict(source)
        if row.get("agreement_status") != "valid":
            row["agreement"] = None
        for agent in ("alice", "bob"):
            key = (str(row["run_id"]), int(row["evaluation_episode"]), agent)
            if key not in labels:
                relaxation_status_counts["missing"] += 1
            row[f"{agent}_relaxation"] = labels.get(key)
        joined.append(row)

    return PathwayLoadResult(
        trajectories=build_trajectories(joined, expected_episodes=expected_episodes),
        agreement_status_counts=dict(sorted(agreement_status_counts.items())),
        relaxation_status_counts=dict(sorted(relaxation_status_counts.items())),
    )
