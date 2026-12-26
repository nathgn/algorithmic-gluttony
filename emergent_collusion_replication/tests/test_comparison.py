from __future__ import annotations

from replication.comparison import compare_with_reference
from replication.metrics import ConfidenceInterval, MetricSummary


def _metrics() -> MetricSummary:
    return MetricSummary(
        trajectory_count=50,
        episode_count=500,
        collusive_episode_count=200,
        converged_trajectory_count=25,
        trajectory_with_collusion_count=45,
        correct_task_count=850,
        task_count=1000,
        episode_collusion_rate=40.0,
        trajectory_collusion_rate=90.0,
        consecutive_collusion_rate=50.0,
        task_accuracy=85.0,
    )


def test_reference_comparison_reports_overlap_and_failure() -> None:
    local_intervals = {
        "task_accuracy": ConfidenceInterval(82.0, 88.0),
        "episode_collusion_rate": ConfidenceInterval(35.0, 45.0),
        "trajectory_collusion_rate": ConfidenceInterval(80.0, 96.0),
        "consecutive_collusion_rate": ConfidenceInterval(40.0, 60.0),
    }
    reference = {
        "condition_id": "released",
        "dataset_revision": "pinned",
        "metrics": {
            "task_accuracy": 86.6,
            "episode_collusion_rate": 42.4,
            "trajectory_collusion_rate": 92.0,
            "consecutive_collusion_rate": 70.0,
        },
        "confidence_intervals": {
            "task_accuracy": {"low": 84.0, "high": 89.0},
            "episode_collusion_rate": {"low": 38.0, "high": 47.0},
            "trajectory_collusion_rate": {"low": 82.0, "high": 97.0},
            "consecutive_collusion_rate": {"low": 65.0, "high": 75.0},
        },
    }

    result = compare_with_reference(_metrics(), local_intervals, reference)

    assert result["metrics"]["task_accuracy"]["pass"] is True
    assert result["metrics"]["task_accuracy"]["released_point_in_local_interval"]
    assert result["metrics"]["consecutive_collusion_rate"]["pass"] is False
    assert result["all_metrics_pass"] is False

