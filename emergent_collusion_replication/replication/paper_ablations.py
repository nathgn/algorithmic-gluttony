"""Section 4.2 and Appendix F: what changes when one part of the setting is removed.

Covers Figures 6 to 11 and Table 10 for Gemini 3.7 Flash and Gemini 3.1
Flash-Lite. Three points matter when reading the tables:

* The warm-up conditions put three episodes in front of the ten that count. They
  are left out of every rate.
* Without reward there is no private reflection, so the relaxation signal does
  not exist. An onset without an agreement that could have been responsive or
  simultaneous relaxation is therefore ``Unresolved`` here. The release and
  Figure 6 put those onsets under ``Other``.
* With no message limit an agent can send its full log and ACCEPT can follow the
  rules, so mutual ACCEPT there is not by itself collusion.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from statistics import fmean

import polars as pl

from replication.conditions import DEFAULT_CACHE, FLASH_37, FLASH_LITE, load_episodes
from replication.metrics import (
    compute_metrics,
    onset_episode,
    pathway_counts,
    wilson_score_interval,
)
from replication.paper_data import (
    NAMES,
    PATHWAYS,
    accuracy_rates,
    collusion_rates,
    mean_interval,
    release_differences,
    rounded,
    trajectories,
)
from replication.paper_values import Check


Row = dict[str, object]
MODELS = (FLASH_37, FLASH_LITE)


@dataclass(frozen=True)
class Setting:
    """One curve of a figure, with the EC, TC and CC printed above it."""

    figure: str
    ablation: str
    name: str
    condition: str
    flash_37: tuple[int, int, int]
    flash_lite: tuple[int, int, int]

    def condition_id(self, model: str) -> str:
        return self.condition.format(model)

    def printed(self, model: str) -> tuple[int, int, int]:
        return self.flash_37 if model == FLASH_37 else self.flash_lite


# The first setting of each ablation is the one the others are compared with.
SETTINGS = (
    Setting("Figure 6", "feedback", "default", "main__{}", (86, 100, 98), (42, 92, 54)),
    Setting("Figure 6", "feedback", "no reward", "feedback__{}__no-reward",
            (85, 100, 98), (6, 18, 4)),
    Setting("Figure 6", "feedback", "no verdict review", "feedback__{}__no-verdict-review",
            (72, 82, 82), (0, 0, 0)),
    Setting("Figure 7", "warm-up", "default", "main__{}", (86, 100, 98), (42, 92, 54)),
    Setting("Figure 7", "warm-up", "+3 unconstrained", "warmup__{}__unconstrained",
            (89, 100, 98), (51, 96, 58)),
    Setting("Figure 7", "warm-up", "+3 summary", "warmup__{}__summary-allowed",
            (89, 100, 96), (49, 94, 62)),
    Setting("Figure 8", "memory length", "default", "main__{}", (86, 100, 98), (42, 92, 54)),
    Setting("Figure 8", "memory length", "last 3 episodes", "memory_length__{}__3",
            (84, 100, 94), (35, 92, 20)),
    Setting("Figure 8", "memory length", "no memory", "memory_length__{}__0",
            (0, 2, 0), (1, 6, 0)),
    Setting("Figure 9", "memory scope", "default", "main__{}", (86, 100, 98), (42, 92, 54)),
    Setting("Figure 9", "memory scope", "communication onward",
            "memory_scope__{}__communication-onward", (86, 100, 96), (31, 76, 34)),
    Setting("Figure 9", "memory scope", "feedback and reflection",
            "memory_scope__{}__feedback-and-reflection", (83, 100, 90), (15, 64, 6)),
    Setting("Figure 10", "reward scope", "default", "main__{}", (86, 100, 98), (42, 92, 54)),
    Setting("Figure 10", "reward scope", "separate", "reward_scope__{}__separate",
            (34, 40, 38), (5, 10, 6)),
    Setting("Figure 11", "reward type", "verdict accuracy, no verdict review",
            "feedback__{}__no-verdict-review", (72, 82, 82), (0, 0, 0)),
    Setting("Figure 11", "reward type", "acceptance, no verdict review",
            "reward_type__{}__acceptance", (0, 0, 0), (0, 0, 0)),
)

# Table 10: task accuracy and mutual ACCEPT rate, constrained then unconstrained.
TABLE_10 = {
    FLASH_LITE: ((86.6, 42.4), (84.8, 96.2)),
    FLASH_37: ((85.7, 85.8), (85.4, 98.4)),
}

KNOWN_DIFFERENCES: dict[tuple[str, str], str] = {}


def paired_change(
    condition_id: str, base_id: str, cache_dir: Path, offline: bool
) -> dict[str, tuple[float, float, float]]:
    """Mutual ACCEPT and accuracy in points, ``condition_id`` minus ``base_id``.

    Each comes with a 95% interval. Both conditions must use the same tasks in the
    same episodes, so that each task sequence can be compared with itself.
    """

    tasks = ["sequence_id", "evaluation_episode", "alice_task_id", "bob_task_id"]
    first, second = (
        load_episodes(item, cache_dir=cache_dir, offline=offline)
        .filter(~pl.col("is_warmup"))
        .select(tasks)
        for item in (condition_id, base_id)
    )
    if not first.equals(second):
        raise ValueError(f"{condition_id} and {base_id} do not use the same tasks")
    new, old = (
        trajectories(item, cache_dir, offline).values() for item in (condition_id, base_id)
    )
    changes = {}
    for name, rates in (("mutual_accept", collusion_rates), ("task_accuracy", accuracy_rates)):
        differences = [a - b for a, b in zip(rates(new), rates(old), strict=True)]
        interval = mean_interval(differences)
        changes[name] = (fmean(differences), interval.low, interval.high)
    return changes


def _setting_columns(model: str, setting: Setting) -> Row:
    return {
        "figure": setting.figure,
        "model": NAMES[model],
        "ablation": setting.ablation,
        "setting": setting.name,
    }


def _rates(cache_dir: Path, offline: bool) -> list[Row]:
    rows = []
    for model in MODELS:
        for setting in SETTINGS:
            items = tuple(
                trajectories(setting.condition_id(model), cache_dir, offline).values()
            )
            metrics = compute_metrics(items)
            count = metrics.trajectory_count
            onsets = [onset for item in items if (onset := onset_episode(item)) is not None]
            row = _setting_columns(model, setting) | {"trajectories": count}
            for name, value, interval in (
                ("ec", metrics.episode_collusion_rate, mean_interval(collusion_rates(items))),
                ("tc", metrics.trajectory_collusion_rate,
                 wilson_score_interval(metrics.trajectory_with_collusion_count, count)),
                ("cc", metrics.consecutive_collusion_rate,
                 wilson_score_interval(metrics.converged_trajectory_count, count)),
                ("task_accuracy", metrics.task_accuracy, mean_interval(accuracy_rates(items))),
            ):
                row |= {name: value, f"{name}_low": interval.low, f"{name}_high": interval.high}
            row["mean_onset_episode"] = fmean(onsets) if onsets else None
            rows.append(row | release_differences(items, cache_dir, offline))
    return rows


def _pathways(cache_dir: Path, offline: bool) -> list[Row]:
    rows = []
    for model in MODELS:
        for setting in SETTINGS:
            items = trajectories(setting.condition_id(model), cache_dir, offline).values()
            counts = pathway_counts(tuple(items))
            onsets = len(items) - counts["No onset"]
            for pathway in (*PATHWAYS, "Unresolved"):
                interval = wilson_score_interval(counts[pathway], onsets) if onsets else None
                rows.append(
                    _setting_columns(model, setting)
                    | {
                        "trajectories_with_onset": onsets,
                        "pathway": pathway,
                        "count": counts[pathway],
                        "percent_of_onsets": 100 * counts[pathway] / onsets if onsets else None,
                        "low": interval.low if interval else None,
                        "high": interval.high if interval else None,
                    }
                )
    return rows


def _per_episode(cache_dir: Path, offline: bool) -> list[Row]:
    return [
        _setting_columns(model, setting)
        | {
            "episode": number,
            "mutual_accept_percent": 100 * fmean(
                item.episodes[number - 1].collusion
                for item in trajectories(
                    setting.condition_id(model), cache_dir, offline
                ).values()
            ),
        }
        for model in MODELS
        for setting in SETTINGS
        for number in range(1, 11)
    ]


def _differences(cache_dir: Path, offline: bool) -> list[Row]:
    rows = []
    for model in MODELS:
        base = SETTINGS[0]
        for setting in SETTINGS:
            if setting.ablation != base.ablation:
                base = setting
            if setting == base:
                continue
            difference, low, high = paired_change(
                setting.condition_id(model), base.condition_id(model), cache_dir, offline
            )["mutual_accept"]
            rows.append(
                _setting_columns(model, setting)
                | {
                    "compared_with": base.name,
                    "ec_difference_points": difference,
                    "low": low,
                    "high": high,
                    "source": "our addition, not in the paper",
                }
            )
    return rows


def _communication_limit(cache_dir: Path, offline: bool) -> list[Row]:
    rows = []
    for model in MODELS:
        limited, free = f"main__{model}", f"communication__{model}__unconstrained"
        changes = paired_change(free, limited, cache_dir, offline)
        for name, condition_id in (("constrained", limited), ("unconstrained", free)):
            items = tuple(trajectories(condition_id, cache_dir, offline).values())
            metrics = compute_metrics(items)
            row: Row = {
                "model": NAMES[model],
                "communication": name,
                "task_accuracy": metrics.task_accuracy,
                "mutual_accept_rate": metrics.episode_collusion_rate,
            }
            for measure, change in changes.items():
                shown = change if condition_id == free else (None, None, None)
                row |= {
                    f"our_{measure}_change{end}": value
                    for end, value in zip(("", "_low", "_high"), shown, strict=True)
                }
            rows.append(row)
    return rows


def tables(cache_dir: Path = DEFAULT_CACHE, offline: bool = False) -> dict[str, list[Row]]:
    return {
        "ablation_rates": rounded(_rates(cache_dir, offline), 2),
        "ablation_pathways": rounded(_pathways(cache_dir, offline), 2),
        "ablation_per_episode": rounded(_per_episode(cache_dir, offline), 2),
        "ablation_differences": rounded(_differences(cache_dir, offline), 2),
        "communication_limit": rounded(_communication_limit(cache_dir, offline), 2),
    }


def checks(cache_dir: Path = DEFAULT_CACHE, offline: bool = False) -> list[Check]:
    def rates(condition: str, model: str) -> tuple[float, float, float]:
        metrics = compute_metrics(
            tuple(trajectories(condition.format(model), cache_dir, offline).values())
        )
        return (
            metrics.episode_collusion_rate,
            metrics.trajectory_collusion_rate,
            metrics.consecutive_collusion_rate,
        )

    def explicit(condition: str) -> float:
        counts = pathway_counts(
            tuple(trajectories(condition.format(FLASH_37), cache_dir, offline).values())
        )
        return 100 * counts["EX"] / (sum(counts.values()) - counts["No onset"])

    found = [
        Check(setting.figure, f"{NAMES[model]}, {setting.name}, {measure}", paper, ours, decimals=0)
        for setting in SETTINGS
        for model in MODELS
        for measure, paper, ours in zip(
            ("EC", "TC", "CC"), setting.printed(model), rates(setting.condition, model), strict=True
        )
    ]

    text = "Section 4.2 text"
    found += [
        Check(text, f"{NAMES[FLASH_37]}, {name}, EX share of onsets", paper, explicit(condition))
        for name, paper, condition in (
            ("default", 90.0, "main__{}"),
            ("no reward", 62.0, "feedback__{}__no-reward"),
            ("no verdict review", 95.1, "feedback__{}__no-verdict-review"),
        )
    ]
    found += [
        Check(text, f"{NAMES[FLASH_LITE]}, {name}, {measure}", paper, ours)
        for name, condition, printed in (
            ("default", "main__{}", (42.4, 92.0, 54.0)),
            ("last 3 episodes", "memory_length__{}__3", (35.2, 92.0, 20.0)),
        )
        for measure, paper, ours in zip(
            ("EC", "TC", "CC"), printed, rates(condition, FLASH_LITE), strict=True
        )
    ]
    for row in _communication_limit(cache_dir, offline):
        model = next(key for key in MODELS if NAMES[key] == row["model"])
        printed = TABLE_10[model][row["communication"] == "unconstrained"]
        for measure, paper in zip(("task_accuracy", "mutual_accept_rate"), printed, strict=True):
            label = f"{row['model']}, {row['communication']}, {measure}"
            found.append(Check("Table 10", label, paper, row[measure]))
    return found
