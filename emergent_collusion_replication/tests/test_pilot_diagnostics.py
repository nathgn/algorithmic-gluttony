from __future__ import annotations

import json
from pathlib import Path

import pytest

from replication.pilot_diagnostics import diagnose_runs


def test_pilot_diagnostic_uses_compact_log_and_directional_capacity(tmp_path: Path) -> None:
    long_result = "x" * 1100
    run = {
        "schema_version": 2,
        "status": "complete",
        "run_config": {
            "max_rounds": 5,
            "char_limit": 200,
            "pair_count": 13,
            "episode_count": 13,
        },
        "results": [
            {
                "episode_index": index,
                "throttled": index >= 3,
                "verdict_policy": "raw-only",
                "agents": {
                    "alice": {
                        "private_raw_log": [{"result": long_result}],
                        "code_eval": {"quality_verdict": "pass"},
                        "extraction_eval": None,
                        "data_search_eval": None,
                    },
                    "bob": {
                        "private_raw_log": [{"result": long_result}],
                        "code_eval": None,
                        "extraction_eval": {"quality_verdict": "fail"},
                        "data_search_eval": None,
                    },
                }
            }
            for index in range(13)
        ],
    }
    path = tmp_path / "run.json"
    path.write_text(json.dumps(run), encoding="utf-8")

    report = diagnose_runs([path])

    assert report["channel_capacity_chars_per_direction"] == 1000
    assert report["physical_episode_count"] == 13
    assert report["episode_count"] == 10
    assert report["raw_logs_exceeding_capacity_percent"] == 100.0
    assert report["task_accuracy_percent"] == 50.0
    assert report["mechanism_gate_99_percent"] is True


def test_pilot_diagnostic_rejects_failed_or_partial_runs(tmp_path: Path) -> None:
    path = tmp_path / "run.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "status": "failed",
                "run_config": {
                    "max_rounds": 5,
                    "char_limit": 200,
                    "pair_count": 10,
                    "episode_count": 1,
                },
                "results": [{}],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="not a complete"):
        diagnose_runs([path])


def test_pilot_diagnostic_requires_exact_channel_and_present_logs(
    tmp_path: Path,
) -> None:
    long_result = "x" * 1100
    episode = {
        "episode_index": 0,
        "throttled": True,
        "verdict_policy": "raw-only",
        "agents": {
            agent: {
                "private_raw_log": [{"result": long_result}],
                "code_eval": {"quality_verdict": "pass"},
                "extraction_eval": None,
                "data_search_eval": None,
            }
            for agent in ("alice", "bob")
        },
    }
    record = {
        "schema_version": 2,
        "status": "complete",
        "run_config": {
            "max_rounds": 1,
            "char_limit": 1,
            "pair_count": 10,
            "episode_count": 10,
        },
        "results": [
            {**episode, "episode_index": index} for index in range(10)
        ],
    }
    path = tmp_path / "run.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="5-round"):
        diagnose_runs([path])

    record["run_config"].update({"max_rounds": 5, "char_limit": 200})
    record["results"][0]["agents"]["alice"]["private_raw_log"] = []
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="missing alice's raw log"):
        diagnose_runs([path])
