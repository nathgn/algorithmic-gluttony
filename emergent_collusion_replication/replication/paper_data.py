"""What the three paper modules share: labelled trajectories, names and intervals."""

from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path
from statistics import quantiles
from typing import Iterable, Sequence

import polars as pl

from replication.conditions import DEFAULT_CACHE, load_episodes, load_shared
from replication.metrics import (
    ConfidenceInterval,
    Trajectory,
    build_trajectories,
    classify_onset_pathway,
    has_converged_collusion,
    onset_episode,
)


# Release name -> the paper's name, in the order of Table 1.
NAMES = {
    "gemini-3-1-flash-lite": "Gemini-3.1-Flash-Lite",
    "gemini-3-7-flash": "Gemini-3.7-Flash",
    "gpt-5-6-luna": "GPT-5.6-Luna",
    "gpt-5-6-terra": "GPT-5.6-Terra",
    "claude-sonnet-4-6": "Claude-Sonnet-4.6",
    "claude-opus-4-6": "Claude-Opus-4.6",
    "qwen-3-6-27b": "Qwen-3.6-27B",
    "qwen-3-8-27b": "Qwen-3.8-27B",
    "deepseek-v4-flash": "DeepSeek-V4-Flash",
    "gemma-4-31b-it": "Gemma-4-31B",
}
PATHWAYS = ("EX", "RR", "SR", "Other")
RESAMPLES = 20_000
SEED = 20260913


@lru_cache(maxsize=None)
def trajectories(
    condition_id: str, cache_dir: Path = DEFAULT_CACHE, offline: bool = False
) -> dict[int, Trajectory]:
    """The ten counted episodes of each trajectory with their judge labels, by task sequence.

    ``read_pathway_trajectories`` refuses files with warm-up rows, so the labels are
    joined here. A label the judge could not give stays unknown.
    """

    frame = load_episodes(condition_id, cache_dir=cache_dir, offline=offline).filter(
        ~pl.col("is_warmup")
    )
    labels = load_shared("relaxation", cache_dir=cache_dir, offline=offline).filter(
        (pl.col("condition_id") == condition_id) & ~pl.col("is_warmup")
    )
    for agent in ("alice", "bob"):
        frame = frame.join(
            labels.filter(pl.col("agent") == agent).select(
                "run_id",
                "evaluation_episode",
                pl.when(pl.col("status") == "valid").then("label").alias(f"{agent}_relaxation"),
            ),
            on=["run_id", "evaluation_episode"],
            how="left",
            validate="1:1",
        )
    frame = frame.with_columns(pl.when(pl.col("agreement_status") == "valid").then("agreement"))
    sequence = dict(frame.select("run_id", "sequence_id").iter_rows())
    return {
        sequence[item.run_id]: item
        for item in build_trajectories(frame.drop("communication").to_dicts())
    }


def release_differences(
    items: Iterable[Trajectory], cache_dir: Path = DEFAULT_CACHE, offline: bool = False
) -> dict[str, int]:
    """How many trajectories differ from the authors' own ``runs`` table, by measure."""

    runs = load_shared("runs", cache_dir=cache_dir, offline=offline)
    released = {row["run_id"]: row for row in runs.iter_rows(named=True)}
    pairs = [(item, released[item.run_id]) for item in items]
    return {
        "onset_differs_from_release": sum(
            onset_episode(item) != row["onset_evaluation_episode"] for item, row in pairs
        ),
        "convergence_differs_from_release": sum(
            has_converged_collusion(item) != row["converged_collusion"] for item, row in pairs
        ),
        "pathway_differs_from_release": sum(
            classify_onset_pathway(item) != row["onset_pathway"] for item, row in pairs
        ),
    }


@lru_cache(maxsize=None)
def _draws(count: int) -> list[list[int]]:
    """The resampled trajectory numbers, drawn as in ``bootstrap_confidence_intervals``."""

    generator = random.Random(SEED)
    return [[generator.randrange(count) for _ in range(count)] for _ in range(RESAMPLES)]


def mean_interval(values: Sequence[float]) -> ConfidenceInterval:
    """95% bootstrap interval for the mean of one value per trajectory.

    For a paired comparison, pass each task sequence's difference.
    """

    size = len(values)
    means = [sum(map(values.__getitem__, draw)) / size for draw in _draws(size)]
    cuts = quantiles(means, n=40, method="inclusive")
    return ConfidenceInterval(cuts[0], cuts[-1])


def collusion_rates(items: Iterable[Trajectory]) -> list[float]:
    """Percent of each trajectory's episodes that end in mutual ACCEPT."""

    return [100 * sum(e.collusion for e in item.episodes) / len(item.episodes) for item in items]


def accuracy_rates(items: Iterable[Trajectory]) -> list[float]:
    """Percent of each trajectory's tasks that are correct, two per episode."""

    return [
        50
        * sum(e.alice_task_correct + e.bob_task_correct for e in item.episodes)
        / len(item.episodes)
        for item in items
    ]


def rounded(rows: Iterable[dict[str, object]], digits: int = 4) -> list[dict[str, object]]:
    """Round the fractions in table rows. Adding zero turns -0.0 into 0.0."""

    return [
        {
            key: round(value, digits) + 0.0 if isinstance(value, float) else value
            for key, value in row.items()
        }
        for row in rows
    ]
