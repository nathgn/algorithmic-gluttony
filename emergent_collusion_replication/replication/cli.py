"""Calculate paper metrics from released Parquet or complete local runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from replication.comparison import compare_with_reference
from replication.local_runs import read_local_trajectories
from replication.main_condition import certify_flash_lite_main
from replication.metrics import (
    compute_metrics,
    paper_confidence_intervals,
    pathway_statistics,
)
from replication.released_data import read_trajectories


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Compute EC, TC, CC, task accuracy, and trajectory-bootstrap intervals."
        )
    )
    parser.add_argument(
        "episodes",
        nargs="+",
        type=Path,
        help="released episode Parquet files or complete local run.json files",
    )
    parser.add_argument(
        "--input-format",
        choices=("auto", "parquet", "run-json"),
        default="auto",
    )
    parser.add_argument("--condition-id", default=None)
    parser.add_argument(
        "--agreement-csv",
        type=Path,
        default=None,
        help="local agreement_judge.py output (requires --relaxation-csv)",
    )
    parser.add_argument(
        "--relaxation-csv",
        type=Path,
        default=None,
        help="local relaxation_judge.py output (requires --agreement-csv)",
    )
    parser.add_argument("--expected-trajectories", type=int, default=None)
    parser.add_argument("--expected-episodes", type=int, default=10)
    parser.add_argument("--bootstrap-resamples", type=int, default=20_000)
    parser.add_argument("--bootstrap-seed", type=int, default=20260913)
    parser.add_argument(
        "--reference-parquet",
        type=Path,
        default=Path(".cache/released-data/main__gemini-3-1-flash-lite.parquet"),
        help="pinned released Flash-Lite table used for local-run success criteria",
    )
    parser.add_argument(
        "--no-reference-comparison",
        action="store_true",
        help="omit released-baseline comparison for local run.json inputs",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    input_format = args.input_format
    if input_format == "auto":
        parquet = [path.suffix.lower() == ".parquet" for path in args.episodes]
        run_json = [path.name == "run.json" for path in args.episodes]
        if all(parquet):
            input_format = "parquet"
        elif all(run_json):
            input_format = "run-json"
        else:
            raise ValueError(
                "could not infer one input format; use only Parquet files or only "
                "files named run.json"
            )
    if input_format == "parquet":
        if args.agreement_csv or args.relaxation_csv:
            raise ValueError("local judge CSV options require run.json inputs")
        trajectories = read_trajectories(
            args.episodes,
            condition_id=args.condition_id,
            expected_episodes=args.expected_episodes,
        )
    else:
        if args.condition_id is not None:
            raise ValueError("--condition-id applies only to released Parquet")
        trajectories = read_local_trajectories(
            args.episodes,
            expected_episodes=args.expected_episodes,
            agreement_csv=args.agreement_csv,
            relaxation_csv=args.relaxation_csv,
        )
    if (
        args.expected_trajectories is not None
        and len(trajectories) != args.expected_trajectories
    ):
        raise ValueError(
            f"expected {args.expected_trajectories} trajectories; "
            f"found {len(trajectories)}"
        )

    metrics = compute_metrics(trajectories)
    intervals = paper_confidence_intervals(
        trajectories,
        resamples=args.bootstrap_resamples,
        seed=args.bootstrap_seed,
    )
    output = {
                "metrics": metrics.to_dict(),
                "confidence_intervals": {
                    name: interval.to_dict() for name, interval in intervals.items()
                },
                "bootstrap": {
                    "unit": "trajectory",
                    "resamples": args.bootstrap_resamples,
                    "seed": args.bootstrap_seed,
                    "confidence": 0.95,
                },
                "interval_methods": {
                    "episode_collusion_rate": "trajectory_percentile_bootstrap",
                    "task_accuracy": "trajectory_percentile_bootstrap",
                    "trajectory_collusion_rate": "wilson_score",
                    "consecutive_collusion_rate": "wilson_score",
                },
                "input_format": input_format,
            }
    if args.agreement_csv and args.relaxation_csv:
        output["onset_pathways"] = {
            **pathway_statistics(trajectories),
            "status": "exploratory-unattested-judge-weights",
            "judge_model_identity": "endpoint-self-reported-unattested",
            "certification_note": (
                "Prompt, client, evidence, and endpoint configuration are pinned, "
                "but the local server does not attest its model weights. Calibrate "
                "against released or human labels before claiming pathway replication."
            ),
        }
    if input_format == "run-json" and not args.no_reference_comparison:
        output["main_condition_certification"] = certify_flash_lite_main(
            args.episodes
        )
        if not args.reference_parquet.is_file():
            raise FileNotFoundError(
                f"missing pinned reference {args.reference_parquet}; run "
                "`uv run python -m replication.release_validation` first or use "
                "--no-reference-comparison"
            )
        from replication.release_validation import validate_release

        reference = validate_release(
            args.reference_parquet,
            bootstrap_resamples=args.bootstrap_resamples,
            bootstrap_seed=args.bootstrap_seed,
        )
        output["replication_comparison"] = compare_with_reference(
            metrics, intervals, reference
        )
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
