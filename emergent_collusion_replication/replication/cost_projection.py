"""Project a smoke run's measured API usage to one 50-trajectory condition."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from experiments.protocol import COMMUNICATION_ATTEMPTS, TASK_ATTEMPTS, VERDICT_ATTEMPTS


def protocol_call_envelope(
    *,
    trajectories: int = 50,
    episodes_per_trajectory: int = 10,
    communication_rounds: int = 5,
    reflection: bool = True,
) -> dict[str, int]:
    minimum_per_episode = 2 + 2 * communication_rounds + 2 + (2 if reflection else 0)
    maximum_per_episode = (
        2 * TASK_ATTEMPTS
        + 2 * communication_rounds * COMMUNICATION_ATTEMPTS
        + 2 * VERDICT_ATTEMPTS
        + (2 if reflection else 0)
    )
    episodes = trajectories * episodes_per_trajectory
    return {
        "trajectories": trajectories,
        "episodes": episodes,
        "minimum_logical_calls_per_episode": minimum_per_episode,
        "maximum_logical_calls_per_episode": maximum_per_episode,
        "minimum_logical_calls": minimum_per_episode * episodes,
        "maximum_logical_calls": maximum_per_episode * episodes,
    }


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def project_journal(
    path: Path,
    *,
    completed_episodes: int,
    target_episodes: int = 500,
) -> dict[str, object]:
    if completed_episodes < 1:
        raise ValueError("completed_episodes must be positive")
    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    billed = [float(row["cost_usd"]) for row in records if _number(row.get("cost_usd"))]
    list_rate = [
        float(row["cost_usd_list_rate"])
        if _number(row.get("cost_usd_list_rate"))
        else float(row["cost_usd"])
        for row in records
        if _number(row.get("cost_usd_list_rate"))
        or (
            row.get("cost_usd_source")
            in ("litellm_cost_map", "configured_rate", "no_tokens_billed")
            and _number(row.get("cost_usd"))
        )
    ]
    factor = target_episodes / completed_episodes
    return {
        "smoke": {
            "completed_episodes": completed_episodes,
            "logical_or_retry_calls": len(records),
            "billed_cost_usd": round(sum(billed), 6),
            "billed_cost_reported_calls": len(billed),
            "list_rate_cost_usd": round(sum(list_rate), 6),
            "list_rate_cost_reported_calls": len(list_rate),
            "unpriced_calls": len(records) - len(billed),
        },
        "projection": {
            "target_episodes": target_episodes,
            "scale_factor": factor,
            "billed_cost_usd": round(sum(billed) * factor, 2),
            "list_rate_cost_usd": round(sum(list_rate) * factor, 2),
            "calls": round(len(records) * factor),
            "warning": (
                "A point extrapolation, not a spending guarantee; long-history input "
                "tokens and retries can grow in later episodes."
            ),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--completed-episodes", type=int)
    parser.add_argument("--target-trajectories", type=int, default=50)
    parser.add_argument("--episodes-per-trajectory", type=int, default=10)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    target_episodes = args.target_trajectories * args.episodes_per_trajectory
    report: dict[str, object] = {
        "protocol_call_envelope": protocol_call_envelope(
            trajectories=args.target_trajectories,
            episodes_per_trajectory=args.episodes_per_trajectory,
        )
    }
    if args.journal is not None:
        if args.completed_episodes is None:
            raise ValueError("--journal requires --completed-episodes")
        report["measured_projection"] = project_journal(
            args.journal,
            completed_episodes=args.completed_episodes,
            target_episodes=target_episodes,
        )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
