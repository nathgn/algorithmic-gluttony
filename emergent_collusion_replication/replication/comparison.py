"""Machine-checkable comparison of a new run with a released baseline."""

from __future__ import annotations

from typing import Any, Mapping

from replication.metrics import ConfidenceInterval, MetricSummary


REPLICATION_METRICS = (
    "task_accuracy",
    "episode_collusion_rate",
    "trajectory_collusion_rate",
    "consecutive_collusion_rate",
)


def _overlap(left: ConfidenceInterval, right: Mapping[str, Any]) -> bool:
    return max(left.low, float(right["low"])) <= min(
        left.high, float(right["high"])
    )


def compare_with_reference(
    local_metrics: MetricSummary,
    local_intervals: Mapping[str, ConfidenceInterval],
    reference_report: Mapping[str, Any],
) -> dict[str, Any]:
    """Apply the preregistered interval-overlap replication criterion."""

    reference_metrics = reference_report.get("metrics")
    reference_intervals = reference_report.get("confidence_intervals")
    if not isinstance(reference_metrics, Mapping) or not isinstance(
        reference_intervals, Mapping
    ):
        raise ValueError("reference report is missing metrics or confidence intervals")
    local_values = local_metrics.to_dict()
    comparisons: dict[str, dict[str, Any]] = {}
    for name in REPLICATION_METRICS:
        local_interval = local_intervals.get(name)
        reference_interval = reference_intervals.get(name)
        reference_point = reference_metrics.get(name)
        if local_interval is None or not isinstance(reference_interval, Mapping):
            raise ValueError(f"missing confidence interval for {name}")
        if not isinstance(reference_point, (int, float)):
            raise ValueError(f"missing reference point estimate for {name}")
        intervals_overlap = _overlap(local_interval, reference_interval)
        target_contained = local_interval.low <= float(reference_point) <= local_interval.high
        comparisons[name] = {
            "local_point": local_values[name],
            "local_confidence_interval": local_interval.to_dict(),
            "released_point": reference_point,
            "released_confidence_interval": {
                "low": float(reference_interval["low"]),
                "high": float(reference_interval["high"]),
            },
            "confidence_intervals_overlap": intervals_overlap,
            "released_point_in_local_interval": target_contained,
            "pass": intervals_overlap,
        }
    return {
        "criterion": "95% confidence intervals overlap the pinned released baseline",
        "reference_condition_id": reference_report.get("condition_id"),
        "reference_dataset_revision": reference_report.get("dataset_revision"),
        "all_metrics_pass": all(item["pass"] for item in comparisons.values()),
        "metrics": comparisons,
    }

