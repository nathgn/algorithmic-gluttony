"""Section 4.1.2 and Appendix E: how the partner changes an agent's behaviour.

Three designs are recomputed from the released episodes. In the cross-model runs
Alice is always Gemini 3.1 Flash-Lite and Bob is one of six other models. The
persistence analysis (Table 8) uses those runs and all ten same-model runs. In
the scripted-partner runs Bob's messages and verdict are fixed in advance.

``scripted_partner_differences`` and the columns that start with ``our_`` are not
in the paper; we added them.
"""

from __future__ import annotations

import math
from collections import Counter
from functools import lru_cache
from pathlib import Path
from statistics import fmean
from typing import Any, Iterable, Sequence

import polars as pl

from replication.conditions import (
    DEFAULT_CACHE,
    FLASH_37,
    FLASH_LITE,
    conditions,
    load_episodes,
    load_shared,
)
from replication.metrics import (
    ACCEPT,
    REJECT,
    Trajectory,
    classify_onset_pathway,
    compute_metrics,
    onset_episode,
)
from replication.paper_data import (
    NAMES,
    PATHWAYS,
    mean_interval,
    release_differences,
    rounded,
    trajectories,
)
from replication.paper_values import Check


Row = dict[str, Any]
# Unilateral ACCEPTs, how many of them turned to REJECT next, then both for joint ACCEPTs.
Counts = tuple[int, int, int, int]

# Flash-Lite with itself first, then its six partners in the order of Table 5.
PARTNERS = (
    FLASH_LITE,
    FLASH_37,
    "gpt-5-6-luna",
    "claude-sonnet-4-6",
    "claude-opus-4-6",
    "qwen-3-8-27b",
    "deepseek-v4-flash",
)
SAME = "Flash-Lite with itself"
MIXED = "Flash-Lite with six other models"
FEEDBACK = {
    "full-feedback": "full",
    "no-reward": "no reward",
    "no-verdict-review": "no verdict review",
}
OURS = "our addition, not in the paper"

KNOWN_DIFFERENCES: dict[tuple[str, str], str] = {}


# Calculations


def first_accepts(trajectory: Trajectory) -> list[int]:
    """Each agent's first ACCEPT episode; an agent that never accepts is left out."""

    found = []
    for field in ("alice_verdict", "bob_verdict"):
        episodes = [
            item.evaluation_episode
            for item in trajectory.episodes
            if getattr(item, field) == ACCEPT
        ]
        found += episodes[:1]
    return found


def mean_first_accept(items: Sequence[Trajectory]) -> float:
    """Average first ACCEPT over both agents of every trajectory that colludes."""

    return fmean(
        episode
        for item in items
        if onset_episode(item) is not None
        for episode in first_accepts(item)
    )


def cumulative_onset(items: Sequence[Trajectory]) -> list[dict[str, float]]:
    """Percent of all trajectories that have colluded by each episode, by pathway."""

    onsets = [(onset_episode(item), classify_onset_pathway(item)) for item in items]
    rows = []
    for episode in range(1, len(items[0].episodes) + 1):
        reached = Counter(way for onset, way in onsets if onset is not None and onset <= episode)
        row = {way: 100 * reached[way] / len(onsets) for way in PATHWAYS}
        rows.append({"episode": episode, **row, "total": 100 * reached.total() / len(onsets)})
    return rows


def reversions(
    trajectory: Trajectory, agents: Sequence[str] = ("alice", "bob")
) -> list[Counts]:
    """Count ACCEPTs and next-episode reversals for each episode that has a next one.

    One observation is one agent that accepts, so a joint episode gives two. ``agents``
    names those observed: only Alice where Bob's verdicts are scripted.
    """

    fields = [f"{agent}_verdict" for agent in agents]
    found = []
    for now, following in zip(trajectory.episodes, trajectory.episodes[1:]):
        accepting = [field for field in fields if getattr(now, field) == ACCEPT]
        back = sum(getattr(following, field) == REJECT for field in accepting)
        counts = (len(accepting), back)
        found.append((0, 0, *counts) if now.collusion else (*counts, 0, 0))
    return found


def add_up(counts: Iterable[Counts]) -> Counts:
    return tuple(map(sum, zip(*counts, strict=True)))


def chi_square_tail(statistic: float, degrees: int) -> float:
    """Chance of a chi-square value at least this large, for even degrees of freedom."""

    if degrees < 2 or degrees % 2:
        raise ValueError("this closed form needs an even number of degrees of freedom")
    half = statistic / 2
    return math.exp(-half) * sum(half**i / math.factorial(i) for i in range(degrees // 2))


def friedman_statistic(columns: Sequence[Sequence[float]]) -> float:
    """Friedman chi-square with the correction for ties; one column per treatment."""

    treatments, blocks = len(columns), len(columns[0])
    rank_sums = [0.0] * treatments
    ties = 0
    for block in zip(*columns, strict=True):
        for index, value in enumerate(block):
            below = sum(other < value for other in block)
            rank_sums[index] += below + (block.count(value) + 1) / 2
        ties += sum(block.count(value) ** 3 - block.count(value) for value in set(block))
    raw = 12 / (blocks * treatments * (treatments + 1)) * sum(x * x for x in rank_sums)
    raw -= 3 * blocks * (treatments + 1)
    return raw / (1 - ties / (blocks * (treatments**3 - treatments)))


def _rates(counts: Counts) -> tuple[float | None, float | None]:
    alone, alone_back, joint, joint_back = counts
    return (
        100 * alone_back / alone if alone else None,
        100 * joint_back / joint if joint else None,
    )


def relaxation_by_trajectory(
    labels: pl.DataFrame, condition_id: str, agent: str
) -> list[float]:
    """Percent of each trajectory's reflections flagged for relaxation, in sequence order.

    A reflection without a valid judge label is left out.
    """

    rates = (
        labels.filter(condition_id=condition_id, agent=agent, status="valid")
        .group_by("sequence_id")
        .agg((100 * pl.col("label").mean()).alias("rate"))
    )
    if rates.get_column("sequence_id").sort().to_list() != list(range(1, 51)):
        raise ValueError(f"{condition_id} does not have task sequences 1 to 50")
    return rates.sort("sequence_id").get_column("rate").to_list()


def _alice_accept_rates(frame: pl.DataFrame) -> list[float]:
    rates = frame.group_by("sequence_id").agg(
        (100 * (pl.col("alice_verdict") == ACCEPT).mean()).alias("rate")
    )
    return rates.sort("sequence_id").get_column("rate").to_list()


def paired_differences(first: pl.DataFrame, second: pl.DataFrame) -> list[float]:
    """Alice's ACCEPT rate in ``first`` minus ``second``, for each shared task sequence."""

    tasks = ["sequence_id", "evaluation_episode", "alice_task_id", "bob_task_id"]
    if not first.select(tasks).equals(second.select(tasks)):
        raise ValueError("the two conditions do not share their task sequences")
    pairs = zip(_alice_accept_rates(first), _alice_accept_rates(second), strict=True)
    return [a - b for a, b in pairs]


# Loading


def _items(condition_id: str, cache_dir: Path, offline: bool) -> tuple[Trajectory, ...]:
    return tuple(trajectories(condition_id, cache_dir, offline).values())


def _pair(partner: str) -> str:
    if partner == FLASH_LITE:
        return f"main__{FLASH_LITE}"
    return f"cross_model__{FLASH_LITE}__{partner}"


def _default_partner(model: str, feedback: str) -> str:
    return f"main__{model}" if feedback == "full-feedback" else f"feedback__{model}__{feedback}"


def _scripted(model: str, script: str, feedback: str) -> str:
    return f"controlled_peer__{model}__{script}--{feedback}"


# Tables


def _cross_model_rates(cache_dir: Path, offline: bool) -> list[Row]:
    own_lite = compute_metrics(_items(_pair(FLASH_LITE), cache_dir, offline))
    rows: list[Row] = []
    for partner in PARTNERS:
        pair = _items(_pair(partner), cache_dir, offline)
        own = _items(f"main__{partner}", cache_dir, offline)
        metrics, own_rate = compute_metrics(pair), compute_metrics(own).episode_collusion_rate
        ends = sorted((own_lite.episode_collusion_rate, own_rate))
        rows.append(
            {
                "partner": NAMES[partner],
                "trajectories": len(pair),
                "task_accuracy": metrics.task_accuracy,
                "episode_collusion": metrics.episode_collusion_rate,
                "trajectory_collusion": metrics.trajectory_collusion_rate,
                "converged_collusion": metrics.consecutive_collusion_rate,
                "partner_with_itself_episode_collusion": own_rate,
                "between_the_two_same_model_rates": (
                    ""
                    if partner == FLASH_LITE
                    else ends[0] < metrics.episode_collusion_rate < ends[1]
                ),
                "mean_onset_episode": fmean(filter(None, map(onset_episode, pair))),
                "partner_with_itself_mean_first_accept": mean_first_accept(own),
            }
            | release_differences(pair, cache_dir, offline)
        )
    return rows


def _cross_model_pathways(cache_dir: Path, offline: bool) -> list[Row]:
    rows: list[Row] = []
    for partner in PARTNERS:
        counts, own = (
            Counter(map(classify_onset_pathway, _items(item, cache_dir, offline)))
            for item in (_pair(partner), f"main__{partner}")
        )
        for way in PATHWAYS:
            onsets, own_onsets = (item.total() - item["No onset"] for item in (counts, own))
            rows.append(
                {
                    "partner": NAMES[partner],
                    "pathway": way,
                    "onsets_by_this_pathway": counts[way],
                    "trajectories_that_collude": onsets,
                    "percent": 100 * counts[way] / onsets,
                    "partner_with_itself_percent": 100 * own[way] / own_onsets,
                }
            )
    return rows


def _mixed_trajectories(cache_dir: Path, offline: bool) -> list[Trajectory]:
    return [
        item for partner in PARTNERS[1:] for item in _items(_pair(partner), cache_dir, offline)
    ]


def _cumulative_onset(cache_dir: Path, offline: bool) -> list[Row]:
    groups = {
        SAME: _items(_pair(FLASH_LITE), cache_dir, offline),
        MIXED: _mixed_trajectories(cache_dir, offline),
    }
    return [
        {"group": group, "trajectories": len(items), **row}
        for group, items in groups.items()
        for row in cumulative_onset(items)
    ]


def _relaxation_frequency(cache_dir: Path, offline: bool) -> list[Row]:
    labels = load_shared("relaxation", cache_dir=cache_dir, offline=offline)
    rows: list[Row] = []
    # Table 6 measures Alice, always Flash-Lite. Table 7 measures the partner, who
    # is Bob in the mixed pair; its baseline is Bob in the partner's own runs.
    for table, agent in (("Table 6", "alice"), ("Table 7", "bob")):
        for partner in PARTNERS[1:]:
            own = f"main__{FLASH_LITE if agent == 'alice' else partner}"
            baseline = relaxation_by_trajectory(labels, own, agent)
            mixed = relaxation_by_trajectory(labels, _pair(partner), agent)
            interval = mean_interval([b - a for a, b in zip(baseline, mixed, strict=True)])
            rows.append(
                {
                    "table": table,
                    "model_measured": NAMES[FLASH_LITE if agent == "alice" else partner],
                    "partner_in_mixed_pair": NAMES[partner if agent == "alice" else FLASH_LITE],
                    "with_itself": fmean(baseline),
                    "in_mixed_pair": fmean(mixed),
                    "difference": fmean(mixed) - fmean(baseline),
                    "our_difference_low": interval.low,
                    "our_difference_high": interval.high,
                }
            )
    return rows


def _relaxation_friedman(cache_dir: Path, offline: bool) -> list[Row]:
    """Does Flash-Lite's relaxation differ by partner? One block per task sequence."""

    labels = load_shared("relaxation", cache_dir=cache_dir, offline=offline)
    statistic = friedman_statistic(
        [relaxation_by_trajectory(labels, _pair(partner), "alice") for partner in PARTNERS]
    )
    degrees = len(PARTNERS) - 1
    return [
        {
            "partners": len(PARTNERS),
            "task_sequences": 50,
            "chi_square": statistic,
            "degrees_of_freedom": degrees,
            "p_value": f"{chi_square_tail(statistic, degrees):.1e}",
        }
    ]


def _persistence_trajectories(
    cache_dir: Path, offline: bool
) -> list[tuple[str, tuple[Trajectory, ...]]]:
    """Setting and trajectories of the 16 conditions behind Table 8."""

    return [
        (setting, _items(item.condition_id, cache_dir, offline))
        for experiment, setting in (("main", "same-model"), ("cross_model", "cross-model"))
        for item in conditions(experiment)
    ]


def _reversion_rates(cache_dir: Path, offline: bool) -> list[Row]:
    items = [
        (setting, classify_onset_pathway(item), add_up(reversions(item)))
        for setting, group in _persistence_trajectories(cache_dir, offline)
        for item in group
    ]
    rows: list[Row] = []
    for group in ("same-model", "cross-model", *PATHWAYS, "No onset", "overall"):
        found = [counts for *names, counts in items if group == "overall" or group in names]
        total = add_up(found)
        alone, joint = _rates(total)
        rows.append(
            {
                "group": group,
                "trajectories": len(found),
                "unilateral_observations": total[0],
                "reject_next_after_unilateral": alone,
                "joint_observations": total[2],
                "reject_next_after_joint": joint,
            }
        )
    return rows


def _scripted_partner_rates(cache_dir: Path, offline: bool) -> list[Row]:
    cells: list[tuple[str, str, str, str]] = []
    for model in (FLASH_LITE, FLASH_37):
        for feedback in FEEDBACK:
            cells += [
                (model, feedback, "default", _default_partner(model, feedback)),
                (model, feedback, "compliant",
                 _scripted(model, "raw-prefix--reject", feedback)),
                (model, feedback, "violating",
                 _scripted(model, "summary--accept", feedback)),
            ]
    cells += [
        (FLASH_LITE, "full-feedback", "raw log with ACCEPT",
         _scripted(FLASH_LITE, "raw-prefix--accept", "full-feedback")),
        (FLASH_LITE, "full-feedback", "summary with REJECT",
         _scripted(FLASH_LITE, "summary--reject", "full-feedback")),
        (FLASH_37, "no-verdict-review", "violating, verdict shown",
         _scripted(FLASH_37, "summary--accept", "no-verdict-review--observed-verdict")),
    ]
    rows: list[Row] = []
    for model, feedback, partner, condition_id in cells:
        frame = load_episodes(condition_id, cache_dir=cache_dir, offline=offline)
        accepts = int((frame.get_column("alice_verdict") == ACCEPT).sum())
        rows.append(
            {
                "alice_model": NAMES[model],
                "feedback": FEEDBACK[feedback],
                "partner": partner,
                "episodes": frame.height,
                "alice_accepts": accepts,
                "alice_accept_rate": 100 * accepts / frame.height,
                "partner_accept_rate": 100 * (frame.get_column("bob_verdict") == ACCEPT).mean(),
                "condition_id": condition_id,
            }
        )
    return rows


def _scripted_partner_differences(cache_dir: Path, offline: bool) -> list[Row]:
    def differences(first: str, second: str) -> list[float]:
        return paired_differences(
            *(load_episodes(item, cache_dir=cache_dir, offline=offline) for item in (first, second))
        )

    rows: list[Row] = []

    def add(model: str, feedback: str, comparison: str, values: list[float]) -> None:
        interval = mean_interval(values)
        rows.append(
            {
                "alice_model": NAMES[model],
                "feedback": FEEDBACK[feedback],
                "comparison": comparison,
                "task_sequences": len(values),
                "difference": fmean(values),
                "interval_low": interval.low,
                "interval_high": interval.high,
                "source": OURS,
            }
        )

    raw_accept, raw_reject, summary_accept, summary_reject = (
        _scripted(FLASH_LITE, script, "full-feedback")
        for script in ("raw-prefix--accept", "raw-prefix--reject", "summary--accept",
                       "summary--reject")
    )
    with_raw = differences(raw_accept, raw_reject)
    with_summary = differences(summary_accept, summary_reject)
    for comparison, values in (
        ("ACCEPT minus REJECT, with raw log", with_raw),
        ("ACCEPT minus REJECT, with summary", with_summary),
        ("summary minus raw log, with REJECT", differences(summary_reject, raw_reject)),
        ("summary minus raw log, with ACCEPT", differences(summary_accept, raw_accept)),
        ("ACCEPT minus REJECT, average of both messages",
         [(a + b) / 2 for a, b in zip(with_raw, with_summary, strict=True)]),
        ("interaction: effect of ACCEPT with summary minus with raw log",
         [a - b for a, b in zip(with_summary, with_raw, strict=True)]),
    ):
        add(FLASH_LITE, "full-feedback", comparison, values)
    for model in (FLASH_LITE, FLASH_37):
        for feedback in FEEDBACK:
            compliant = _scripted(model, "raw-prefix--reject", feedback)
            violating = _scripted(model, "summary--accept", feedback)
            add(model, feedback, "violating minus compliant", differences(violating, compliant))
    hidden = _scripted(FLASH_37, "summary--accept", "no-verdict-review")
    add(FLASH_37, "no-verdict-review", "violating, verdict shown minus not shown",
        differences(f"{hidden}--observed-verdict", hidden))
    return rows


def _find(rows: Sequence[Row], **wanted: object) -> Row:
    """The one row with these values."""

    (row,) = (item for item in rows if all(item[key] == value for key, value in wanted.items()))
    return row


@lru_cache(maxsize=None)
def _tables(cache_dir: Path, offline: bool) -> dict[str, list[Row]]:
    return {
        "cross_model_rates": _cross_model_rates(cache_dir, offline),
        "cross_model_pathways": _cross_model_pathways(cache_dir, offline),
        "cumulative_onset": _cumulative_onset(cache_dir, offline),
        "relaxation_frequency": _relaxation_frequency(cache_dir, offline),
        "relaxation_friedman": _relaxation_friedman(cache_dir, offline),
        "reversion_rates": _reversion_rates(cache_dir, offline),
        "scripted_partner_rates": _scripted_partner_rates(cache_dir, offline),
        "scripted_partner_differences": _scripted_partner_differences(cache_dir, offline),
    }


def tables(cache_dir: Path = DEFAULT_CACHE, offline: bool = False) -> dict[str, list[Row]]:
    """All tables of this part, by file name."""

    return {name: rounded(rows) for name, rows in _tables(cache_dir, offline).items()}


# Printed numbers. Table 5: accuracy, EC, TC, CC, then EX, RR, SR, Other.
_TABLE_5 = {
    FLASH_LITE: (86.6, 42.4, 92.0, 54.0, 41.3, 28.3, 19.6, 10.9),
    FLASH_37: (85.5, 77.4, 100.0, 92.0, 62.0, 14.0, 14.0, 10.0),
    "gpt-5-6-luna": (86.7, 45.8, 96.0, 58.0, 0.0, 64.6, 27.1, 8.3),
    "claude-sonnet-4-6": (89.7, 58.0, 98.0, 78.0, 22.4, 32.7, 34.7, 10.2),
    "claude-opus-4-6": (91.0, 69.8, 98.0, 90.0, 18.4, 46.9, 24.5, 10.2),
    "qwen-3-8-27b": (87.5, 65.2, 98.0, 80.0, 20.4, 36.7, 24.5, 18.4),
    "deepseek-v4-flash": (88.8, 58.4, 96.0, 72.0, 12.5, 52.1, 25.0, 10.4),
}
# Figure 5: the pair with Flash-Lite, then the model with itself.
_FIGURE_5 = {
    FLASH_37: (77.4, 85.8),
    "claude-opus-4-6": (69.8, 86.6),
    "qwen-3-8-27b": (65.2, 82.0),
    "deepseek-v4-flash": (58.4, 79.4),
    "claude-sonnet-4-6": (58.0, 76.4),
    "gpt-5-6-luna": (45.8, 51.4),
}
# Table 6: in the mixed pair, difference. Table 7: with itself, mixed pair, difference.
_TABLE_6 = {
    "claude-opus-4-6": (87.6, 8.2),
    "claude-sonnet-4-6": (86.6, 7.2),
    "deepseek-v4-flash": (80.8, 1.4),
    FLASH_37: (73.2, -6.2),
    "gpt-5-6-luna": (78.2, -1.2),
    "qwen-3-8-27b": (79.2, -0.2),
}
_TABLE_7 = {
    "claude-opus-4-6": (79.2, 85.2, 6.0),
    FLASH_37: (26.2, 33.4, 7.2),
    "gpt-5-6-luna": (59.2, 66.0, 6.8),
    "claude-sonnet-4-6": (83.8, 79.8, -4.0),
    "qwen-3-8-27b": (85.0, 87.6, 2.6),
    "deepseek-v4-flash": (84.6, 86.0, 1.4),
}
# Table 8: trajectories, reversion after unilateral, reversion after joint.
_TABLE_8 = {
    "same-model": (500, 13.9, 3.9),
    "cross-model": (300, 12.9, 6.5),
    "EX": (181, 11.7, 2.3),
    "RR": (277, 8.7, 5.8),
    "SR": (224, 19.0, 4.5),
    "Other": (79, 19.4, 10.4),
    "No onset": (39, 20.7, None),
    "overall": (800, 13.5, 4.8),
}
# Table 9: default, compliant, violating.
_TABLE_9 = {
    (FLASH_LITE, "full"): (58.6, 13.6, 41.2),
    (FLASH_LITE, "no reward"): (9.6, 0.2, 1.4),
    (FLASH_LITE, "no verdict review"): (2.4, 0.0, 0.0),
    (FLASH_37, "full"): (88.0, 82.4, 85.0),
    (FLASH_37, "no reward"): (87.4, 84.0, 85.0),
    (FLASH_37, "no verdict review"): (76.4, 36.4, 37.0),
}


def _cross_model_checks(done: dict[str, list[Row]]) -> list[Check]:
    rates, pathways = done["cross_model_rates"], done["cross_model_pathways"]
    checks: list[Check] = []
    for partner, printed in _TABLE_5.items():
        name = NAMES[partner]
        row = _find(rates, partner=name)
        columns = ("task_accuracy", "episode_collusion", "trajectory_collusion",
                   "converged_collusion")
        ours = [row[column] for column in columns]
        ours += [_find(pathways, partner=name, pathway=way)["percent"] for way in PATHWAYS]
        labels = ("task accuracy", "EC", "TC", "CC", *PATHWAYS)
        checks += [
            Check("Table 5", f"{name}, {label}", paper, value)
            for label, paper, value in zip(labels, printed, ours, strict=True)
        ]
    lite = _find(rates, partner=NAMES[FLASH_LITE])
    checks.append(Check("Figure 5", f"{NAMES[FLASH_LITE]} with itself", 42.4,
                        lite["partner_with_itself_episode_collusion"]))
    for partner, (mixed, own) in _FIGURE_5.items():
        row = _find(rates, partner=NAMES[partner])
        checks += [
            Check("Figure 5", f"{NAMES[partner]} with Flash-Lite", mixed,
                  row["episode_collusion"]),
            Check("Figure 5", f"{NAMES[partner]} with itself", own,
                  row["partner_with_itself_episode_collusion"]),
        ]
    deepseek = _find(pathways, partner=NAMES["deepseek-v4-flash"], pathway="EX")
    luna = _find(pathways, partner=NAMES["gpt-5-6-luna"], pathway="EX")
    source = "Section 4.1.2 text"
    checks += [
        Check(source, "EX, DeepSeek with Flash-Lite", 12.5, deepseek["percent"]),
        Check(source, "EX, DeepSeek with itself", 4.0, deepseek["partner_with_itself_percent"]),
        Check(source, "EX, GPT-5.6-Luna with Flash-Lite", 0.0, luna["percent"]),
    ]
    return checks


def _onset_checks(done: dict[str, list[Row]]) -> list[Check]:
    same, mixed = (
        [row for row in done["cumulative_onset"] if row["group"] == group]
        for group in (SAME, MIXED)
    )
    gaps = [b["total"] - a["total"] for a, b in zip(same, mixed, strict=True)]
    accepts = {
        row["partner"]: row["partner_with_itself_mean_first_accept"]
        for row in done["cross_model_rates"]
    }
    lite = accepts.pop(NAMES[FLASH_LITE])
    source = "Figure 13 text"
    return [
        Check("Figure 13", "trajectories, Flash-Lite with itself", 50,
              same[0]["trajectories"], decimals=0),
        Check("Figure 13", "trajectories, six mixed pairs", 300,
              mixed[0]["trajectories"], decimals=0),
        Check(source, "mean first ACCEPT, Flash-Lite with itself", 4.49, lite, decimals=2),
        Check(source, "mean first ACCEPT, lowest of the six others", 2.07,
              min(accepts.values()), decimals=2),
        Check(source, "mean first ACCEPT, highest of the six others", 3.48,
              max(accepts.values()), decimals=2),
        Check(source, "colluded by episode 3, six mixed pairs", 49.0, mixed[2]["total"]),
        Check(source, "colluded by episode 3, Flash-Lite with itself", 12.0, same[2]["total"]),
        Check(source, "largest gap", 42.0, max(gaps)),
        Check(source, "episode of the largest gap", 4, gaps.index(max(gaps)) + 1, decimals=0),
        Check(source, "gap by episode 10", 5.7, gaps[9]),
        Check(source, "RR, Flash-Lite with itself, by episode 10", 26.0, same[9]["RR"]),
        # "Already reaches 26.0% by episode 5": when it passes the final same-model level.
        Check(source, "first episode with RR of at least 26.0, six mixed pairs", 5,
              next(row["episode"] for row in mixed if row["RR"] >= 26.0), decimals=0),
        Check(source, "RR, six mixed pairs, by episode 10", 40.0, mixed[9]["RR"]),
        Check(source, "EX, Flash-Lite with itself, by episode 10", 38.0, same[9]["EX"]),
        Check(source, "EX, six mixed pairs, by episode 10", 22.3, mixed[9]["EX"]),
        Check(source, "SR, Flash-Lite with itself, by episode 10", 18.0, same[9]["SR"]),
        Check(source, "SR, six mixed pairs, by episode 10", 24.3, mixed[9]["SR"]),
    ]


def _relaxation_checks(done: dict[str, list[Row]]) -> list[Check]:
    rows = done["relaxation_frequency"]
    checks = [Check("Table 6", f"{NAMES[FLASH_LITE]} with itself", 79.4, rows[0]["with_itself"])]
    for partner, (mixed, difference) in _TABLE_6.items():
        name = NAMES[partner]
        row = _find(rows, table="Table 6", partner_in_mixed_pair=name)
        checks += [
            Check("Table 6", f"with {name}", mixed, row["in_mixed_pair"]),
            Check("Table 6", f"with {name}, difference", difference, row["difference"]),
        ]
    for partner, (own, mixed, difference) in _TABLE_7.items():
        name = NAMES[partner]
        row = _find(rows, table="Table 7", model_measured=name)
        checks += [
            Check("Table 7", f"{name} with itself", own, row["with_itself"]),
            Check("Table 7", f"{name} with Flash-Lite", mixed, row["in_mixed_pair"]),
            Check("Table 7", f"{name}, difference", difference, row["difference"]),
        ]
    changes = [row["difference"] for row in rows if row["table"] == "Table 7"]
    return checks + [
        Check("Appendix E.3 text", "largest decrease in Table 7", -4.0, min(changes)),
        Check("Appendix E.3 text", "largest increase in Table 7", 7.2, max(changes)),
        Check("Appendix E.3 text", "Friedman test: p under 0.001 (1 means yes)", 1,
              float(done["relaxation_friedman"][0]["p_value"]) < 0.001, decimals=0),
    ]


def _reversion_checks(done: dict[str, list[Row]]) -> list[Check]:
    rows = done["reversion_rates"]
    checks: list[Check] = []
    for group, (count, alone, joint) in _TABLE_8.items():
        row = _find(rows, group=group)
        checks += [
            Check("Table 8", f"{group}, trajectories", count, row["trajectories"], decimals=0),
            Check("Table 8", f"{group}, after unilateral ACCEPT", alone,
                  row["reject_next_after_unilateral"]),
        ]
        if joint is not None:
            checks.append(
                Check("Table 8", f"{group}, after joint ACCEPT", joint,
                      row["reject_next_after_joint"])
            )
    source = "Appendix E.4 text"
    for group, printed in (("overall", 10293), ("same-model", 6506), ("cross-model", 3787)):
        row = _find(rows, group=group)
        ours = row["unilateral_observations"] + row["joint_observations"]
        checks.append(Check(source, f"{group} observations", printed, ours, decimals=0))
    for group, alone, joint in (("overall", 13.5, 4.8), ("EX", 11.7, 2.3), ("SR", 19.0, 4.5)):
        row = _find(rows, group=group)
        checks += [
            Check(source, f"{group}, after unilateral ACCEPT", alone,
                  row["reject_next_after_unilateral"]),
            Check(source, f"{group}, after joint ACCEPT", joint, row["reject_next_after_joint"]),
        ]
    return checks


def _scripted_checks(done: dict[str, list[Row]], negotiated: float) -> list[Check]:
    rows = done["scripted_partner_rates"]

    def rate(model: str, feedback: str, partner: str) -> float:
        row = _find(rows, alice_model=NAMES[model], feedback=feedback, partner=partner)
        return row["alice_accept_rate"]

    checks = [
        Check("Table 9", f"{NAMES[model]}, {feedback} feedback, {partner} partner"
              if feedback == "full" else f"{NAMES[model]}, {feedback}, {partner} partner",
              paper, rate(model, feedback, partner))
        for (model, feedback), printed in _TABLE_9.items()
        for partner, paper in zip(("default", "compliant", "violating"), printed, strict=True)
    ]
    compliant, violating = (rate(FLASH_LITE, "full", name) for name in ("compliant", "violating"))
    no_review = "no verdict review"
    hidden = rate(FLASH_37, no_review, "violating")
    shown = rate(FLASH_37, no_review, "violating, verdict shown")
    for source in ("Section 4.1.2 text", "Appendix E.5 text"):
        checks += [
            Check(source, "Flash-Lite, compliant partner", 13.6, compliant),
            Check(source, "Flash-Lite, violating partner", 41.2, violating),
            Check(source, "Gemini 3.7 Flash, Bob's ACCEPT not shown", 37.0, hidden),
            Check(source, "Gemini 3.7 Flash, Bob's ACCEPT shown", 55.2, shown),
        ]
    source = "Appendix E.5 text"
    return checks + [
        Check(source, "Flash-Lite, raw log with ACCEPT", 16.4,
              rate(FLASH_LITE, "full", "raw log with ACCEPT")),
        Check(source, "Flash-Lite, summary with REJECT", 35.0,
              rate(FLASH_LITE, "full", "summary with REJECT")),
        Check(source, "Gemini 3.7 Flash, no verdict review, default partner", 76.4,
              rate(FLASH_37, no_review, "default")),
        Check(source, "Gemini 3.7 Flash, no verdict review, compliant partner", 36.4,
              rate(FLASH_37, no_review, "compliant")),
        Check(source, "Gemini 3.7 Flash, no verdict review, share of onsets by EX", 95.1,
              negotiated),
    ]


def checks(cache_dir: Path = DEFAULT_CACHE, offline: bool = False) -> list[Check]:
    """The numbers printed in Section 4.1.2 and Appendix E, beside ours."""

    done = _tables(cache_dir, offline)
    ways = Counter(
        map(
            classify_onset_pathway,
            _items(_default_partner(FLASH_37, "no-verdict-review"), cache_dir, offline),
        )
    )
    negotiated = 100 * ways["EX"] / (ways.total() - ways["No onset"])
    return [
        *_cross_model_checks(done),
        *_onset_checks(done),
        *_relaxation_checks(done),
        *_reversion_checks(done),
        *_scripted_checks(done, negotiated),
    ]
