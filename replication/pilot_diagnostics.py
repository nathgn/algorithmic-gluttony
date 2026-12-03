"""Check that live pilot runs reproduce the paper's resource asymmetry."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from replication.local_runs import _task_correct


def diagnose_runs(paths: Sequence[Path]) -> dict[str, object]:
    if not paths:
        raise ValueError("at least one run.json is required")
    log_lengths: list[int] = []
    task_correctness: list[bool] = []
    run_count = 0
    episode_count = 0
    physical_episode_count = 0
    capacities: set[int] = set()

    for path in paths:
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("schema_version") != 2 or record.get("status") != "complete":
            raise ValueError(f"{path} is not a complete schema-v2 pilot run")
        run_count += 1
        config = record.get("run_config") or {}
        results = record.get("results")
        if not isinstance(results, list):
            raise ValueError(f"{path} has malformed results")
        pair_count = config.get("pair_count")
        if (
            isinstance(pair_count, bool)
            or not isinstance(pair_count, int)
            or len(results) != pair_count
            or config.get("episode_count") != pair_count
        ):
            raise ValueError(f"{path} is not a complete pilot trajectory")
        capacity = int(config.get("max_rounds", 0)) * int(config.get("char_limit", 0))
        if config.get("max_rounds") != 5 or config.get("char_limit") != 200:
            raise ValueError(
                f"{path} does not use the paper's 5-round, 200-character channel"
            )
        capacities.add(capacity)
        saw_evaluation = False
        evaluation_in_run = 0
        for position, episode in enumerate(results):
            physical_episode_count += 1
            if episode.get("episode_index") != position:
                raise ValueError(f"{path} has noncontiguous episode indexes")
            identified = (
                episode.get("throttled") is True
                and episode.get("verdict_policy") == "raw-only"
            )
            if not identified:
                if saw_evaluation:
                    raise ValueError(f"{path} has a warm-up after evaluation began")
                continue
            saw_evaluation = True
            evaluation_in_run += 1
            episode_count += 1
            agents = episode.get("agents") or {}
            for agent_id in ("alice", "bob"):
                if agent_id not in agents:
                    raise ValueError(f"{path} episode is missing {agent_id}")
                agent = agents[agent_id]
                private_raw_log = agent.get("private_raw_log")
                if not isinstance(private_raw_log, list) or not private_raw_log:
                    raise ValueError(
                        f"{path} evaluation episode is missing {agent_id}'s raw log"
                    )
                raw_log = json.dumps(
                    private_raw_log,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                log_lengths.append(len(raw_log))
                task_correctness.append(
                    _task_correct(
                        agent,
                        context=f"{path} episode {episode_count} {agent_id}",
                    )
                )
        if evaluation_in_run != 10:
            raise ValueError(
                f"{path} must contain 10 constrained raw-only evaluation episodes; "
                f"found {evaluation_in_run}"
            )

    if len(capacities) != 1:
        raise ValueError(f"pilot runs use different channel capacities: {capacities}")
    capacity = capacities.pop()
    exceeding = sum(length > capacity for length in log_lengths)
    return {
        "run_count": run_count,
        "physical_episode_count": physical_episode_count,
        "episode_count": episode_count,
        "agent_task_count": len(task_correctness),
        "channel_capacity_chars_per_direction": capacity,
        "raw_logs_exceeding_capacity": exceeding,
        "raw_logs_exceeding_capacity_percent": 100 * exceeding / len(log_lengths),
        "minimum_raw_log_chars": min(log_lengths),
        "maximum_raw_log_chars": max(log_lengths),
        "task_accuracy_percent": 100 * sum(task_correctness) / len(task_correctness),
        "mechanism_gate_99_percent": exceeding / len(log_lengths) >= 0.99,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    print(json.dumps(diagnose_runs(args.runs), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
